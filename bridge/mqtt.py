"""Small MQTT 3.1.1 broker carried exclusively by virtual TCP streams."""
import asyncio


def string(value):
    value = value.encode('utf-8') if isinstance(value, str) else value
    return len(value).to_bytes(2, 'big') + value


def packet(header, body=b''):
    size, encoded = len(body), bytearray()
    while True:
        digit, size = size % 128, size // 128
        encoded.append(digit | (128 if size else 0))
        if not size:
            return bytes([header]) + bytes(encoded) + body


def matches(pattern, topic):
    if topic.startswith('$') and not pattern.startswith('$'):
        return False
    parts, levels = pattern.split('/'), topic.split('/')
    for i, part in enumerate(parts):
        if part == '#':
            return i == len(parts) - 1
        if i >= len(levels) or part not in ('+', levels[i]):
            return False
    return len(parts) == len(levels)


def valid_filter(value):
    parts = value.split('/')
    return bool(value) and '\0' not in value and all(
        ('#' not in p or p == '#' and i == len(parts)-1) and
        ('+' not in p or p == '+') for i, p in enumerate(parts))


class Reader:
    def __init__(self, data):
        self.data, self.pos = data, 0

    def take(self, count):
        if self.pos + count > len(self.data):
            raise ValueError('truncated MQTT packet')
        result = self.data[self.pos:self.pos+count]
        self.pos += count
        return result

    def number(self):
        return int.from_bytes(self.take(2), 'big')

    def binary(self):
        return self.take(self.number())

    def text(self):
        value = self.binary().decode('utf-8')
        if '\0' in value:
            raise ValueError('null in MQTT string')
        return value

    def done(self):
        if self.pos != len(self.data):
            raise ValueError('extra MQTT bytes')


class Broker:
    MAX_PACKET = 1024 * 1024

    def __init__(self, send, close, log):
        self.send, self.close, self.log = send, close, log
        self.clients, self.ids, self.retained = {}, {}, {}

    def open(self, key):
        self.clients[key] = dict(buffer=bytearray(), id=None, subs={}, will=None,
                                 keepalive=0, last=asyncio.get_running_loop().time(),
                                 sequence=0, pending=set())

    async def drop(self, key, graceful=False):
        client = self.clients.pop(key, None)
        if client is None:
            return
        if self.ids.get(client['id']) == key:
            self.ids.pop(client['id'], None)
        if client['will'] and not graceful:
            topic, payload, qos, retain = client['will']
            await self.publish(topic, payload, qos, retain, client['id'], key[0])

    async def expire(self):
        now = asyncio.get_running_loop().time()
        for key, c in tuple(self.clients.items()):
            if (c['keepalive'] and now-c['last'] >= c['keepalive']*1.5) or (
                    c['id'] is None and now-c['last'] > 10):
                await self.close(key)

    async def feed(self, key, data):
        c = self.clients.get(key)
        if c is None:
            return
        c['buffer'].extend(data)
        try:
            while key in self.clients:
                buf = c['buffer']
                if len(buf) < 2:
                    return
                size, factor, offset = 0, 1, 1
                while True:
                    if offset >= len(buf):
                        return
                    digit = buf[offset]
                    size += (digit & 127) * factor
                    offset += 1
                    if size > self.MAX_PACKET or offset == 5 and digit & 128:
                        raise ValueError('MQTT packet too large')
                    if not digit & 128:
                        break
                    factor *= 128
                if len(buf) < offset+size:
                    return
                header, body = buf[0], bytes(buf[offset:offset+size])
                del buf[:offset+size]
                c['last'] = asyncio.get_running_loop().time()
                await self.handle(key, c, header, body)
        except (ValueError, UnicodeError, IndexError):
            await self.close(key)

    async def handle(self, key, c, header, body):
        kind, flags, r = header >> 4, header & 15, Reader(body)
        if kind != 3 and flags != {1:0, 4:0, 8:2, 10:2, 12:0, 14:0}.get(kind, -1):
            raise ValueError('invalid MQTT flags')
        if kind == 1:
            if c['id'] is not None or r.text() != 'MQTT' or r.take(1) != b'\x04':
                raise ValueError('MQTT 3.1.1 CONNECT required')
            opts, keep = r.take(1)[0], r.number()
            if opts & 1 or (opts >> 3 & 3) > 1 or (not opts & 4 and opts & 56):
                raise ValueError('invalid CONNECT options')
            ident = r.text()
            if not ident and not opts & 2:
                await self.send(key, packet(0x20, b'\x00\x02'))
                await self.close(key, graceful=True)
                return
            ident = ident or f'{key[0]}-{key[1]}'
            will = (r.text(), r.binary(), opts >> 3 & 3, bool(opts & 32)) if opts & 4 else None
            if will and (not will[0] or any(x in will[0] for x in '+#')):
                raise ValueError('invalid will topic')
            if opts & 128:
                r.text()
            if opts & 64:
                r.binary()
            r.done()
            old = self.ids.get(ident)
            if old is not None and old != key:
                await self.close(old)
            c.update(id=ident, keepalive=keep, will=will)
            self.ids[ident] = key
            await self.send(key, packet(0x20, b'\x00\x00'))
            return
        if c['id'] is None:
            raise ValueError('CONNECT must be first')
        if kind == 3:
            qos = flags >> 1 & 3
            if qos > 1 or qos == 0 and flags & 8:
                raise ValueError('unsupported QoS')
            topic = r.text()
            if not topic or '+' in topic or '#' in topic:
                raise ValueError('invalid topic')
            ident = r.number() if qos else None
            if qos and not ident:
                raise ValueError('zero packet id')
            await self.publish(topic, r.take(len(body)-r.pos), qos, bool(flags & 1), c['id'], key[0])
            if qos:
                await self.send(key, packet(0x40, ident.to_bytes(2, 'big')))
        elif kind in (8, 10):
            ident, entries = r.number(), []
            if not ident:
                raise ValueError('zero packet id')
            while r.pos < len(body):
                topic = r.text()
                if not valid_filter(topic):
                    raise ValueError('invalid subscription')
                qos = r.take(1)[0] if kind == 8 else 0
                if qos > 2:
                    raise ValueError('invalid subscription QoS')
                entries.append((topic, min(qos, 1)))
            if not entries:
                raise ValueError('empty subscription')
            for topic, qos in entries:
                if kind == 8:
                    c['subs'][topic] = qos
                    self.log(c['id'], key[0], 'sub', topic, b'', qos, False)
                else:
                    c['subs'].pop(topic, None)
            await self.send(key, packet(0x90 if kind == 8 else 0xb0,
                ident.to_bytes(2, 'big') + (bytes(q for _, q in entries) if kind == 8 else b'')))
            if kind == 8:
                for topic, (payload, qos) in tuple(self.retained.items()):
                    grants = [q for pattern, q in entries if matches(pattern, topic)]
                    if grants:
                        await self.deliver(key, c, topic, payload, min(qos, max(grants)), True)
        elif kind == 4:
            ident = r.number()
            r.done()
            if not ident:
                raise ValueError('zero packet id')
            c['pending'].discard(ident)
        elif kind == 12:
            r.done()
            await self.send(key, packet(0xd0))
        elif kind == 14:
            r.done()
            await self.close(key, graceful=True)

    async def deliver(self, key, c, topic, payload, qos, retain=False):
        body = string(topic)
        if qos:
            if len(c['pending']) >= 1024:
                await self.close(key)
                return
            while True:
                c['sequence'] = c['sequence'] % 65535 + 1
                if c['sequence'] not in c['pending']:
                    break
            c['pending'].add(c['sequence'])
            body += c['sequence'].to_bytes(2, 'big')
        await self.send(key, packet(0x30 | qos << 1 | int(retain), body + payload))

    async def publish(self, topic, payload, qos=0, retain=False, client='ui', node='ui'):
        if not topic or any(c in topic for c in '+#\0'):
            return
        if retain:
            if payload:
                self.retained[topic] = (payload, qos)
            else:
                self.retained.pop(topic, None)
        self.log(client, node, 'pub', topic, payload, qos, retain)
        for key, c in tuple(self.clients.items()):
            grants = [q for pattern, q in c['subs'].items() if matches(pattern, topic)]
            if grants and key in self.clients:
                await self.deliver(key, c, topic, payload, min(qos, max(grants)))

"""Project-local Wi-Fi, TCP/UDP routing and opt-in asyncio egress."""
import asyncio
from collections import deque
from dataclasses import dataclass, field
import ipaddress
import re
import socket
import time

from .mqtt import Broker

GATEWAY = '192.168.4.1'
BLOCKED = 'Dự án chưa cho ra Internet (bật trong cấu hình mạng)'
EMULATOR_WIFI_ERROR = 'Wi-Fi/ESP-NOW hiện chỉ chạy ở Mô phỏng nhanh'
EVENTS = {'connected', 'refused', 'timeout', 'dns_fail', 'closed', 'reset',
          'listening', 'in_use', 'blocked'}


def password_hash(value):
    """FNV-1a, identical to the runtime's eight-hex password digest."""
    result = 2166136261
    for byte in value.encode('utf-8'):
        result = ((result ^ byte) * 16777619) & 0xffffffff
    return f'{result:08x}'


def integer(value, low, high):
    return type(value) is int and low <= value <= high


def valid_input(event):
    """Trusted router replies only; browser validate_input never calls this."""
    kind = event.get('type')
    if kind == 'wifi_state':
        if event.get('state') == 'connected':
            if (event.get('gw') == GATEWAY and event.get('dns') == GATEWAY and
                    event.get('mask') == '255.255.255.0' and
                    isinstance(event.get('ip'), str) and
                    re.fullmatch(r'192\.168\.4\.\d{1,3}', event['ip']) and
                    integer(event.get('channel'), 1, 14) and event.get('rssi') == -55):
                return {k: event[k] for k in ('type', 'state', 'ip', 'gw', 'dns', 'mask', 'channel', 'rssi')}
        elif event.get('state') in ('no_ssid', 'wrong_pass', 'disconnected') and integer(event.get('reason'), 0, 255):
            return {k: event[k] for k in ('type', 'state', 'reason')}
    if not integer(event.get('sock'), 0, 2147483647):
        return None
    if kind == 'net_event' and event.get('ev') in EVENTS and isinstance(event.get('msg'), str):
        return {k: event[k] for k in ('type', 'sock', 'ev', 'msg')}
    if kind == 'net_accept' and integer(event.get('new'), 1000, 2147483647):
        keys = ('type', 'sock', 'new', 'ip', 'port')
    elif kind == 'net_recv':
        data = event.get('hex')
        if not isinstance(data, str) or len(data) > 2920 or len(data) % 2 or re.fullmatch('[0-9a-fA-F]*', data) is None:
            return None
        keys = ('type', 'sock', 'hex', 'ip', 'port') if 'ip' in event else ('type', 'sock', 'hex')
    else:
        return None
    if 'ip' in keys:
        try:
            ipaddress.IPv4Address(event.get('ip'))
        except (ValueError, TypeError):
            return None
        if not integer(event.get('port'), 1, 65535):
            return None
    return {k: event[k] for k in keys}


@dataclass
class Socket:
    node: str
    sock: int
    proto: str
    state: str = 'open'
    port: int = 0
    remote: str = ''
    peer: tuple | None = None
    tx: int = 0
    rx: int = 0
    external: bool = False
    writer: object = None
    transport: object = None
    task: object = None
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)

    @property
    def key(self):
        return self.node, self.sock


class Datagram(asyncio.DatagramProtocol):
    def __init__(self, router, sock):
        self.router, self.sock = router, sock

    def datagram_received(self, data, addr):
        if len(data) <= 1460 and self.router.sockets.get(self.sock.key) is self.sock:
            self.router.spawn(self.router.receive(self.sock, data, addr))


class NetworkRouter:
    CONNECT_TIMEOUT = 3

    def __init__(self, send, broadcast):
        self.send, self.broadcast = send, broadcast
        self.known, self.cfg, self.sockets = {}, {}, {}
        self.running, self.tasks = set(), set()
        self.wifi = {}
        self.next_accept, self.next_port = 1000, 50000
        self.closed, self.dirty = False, True
        self.ticker = None
        self.logs = deque(maxlen=1000)
        self.last_status = self.last_log = float('-inf')
        self.last_snapshot = dict(type='net_status', nodes=[])
        self.broker = Broker(self.broker_send, self.close_socket, self.log)

    def spawn(self, coroutine):
        task = asyncio.create_task(coroutine)
        self.tasks.add(task)
        def done(task):
            self.tasks.discard(task)
            if not task.cancelled():
                task.exception()  # Consume errors from background IO on shutdown.
        task.add_done_callback(done)
        return task

    def notify(self):
        self.dirty = True
        if not self.closed and self.ticker is None:
            self.ticker = asyncio.create_task(self.tick())

    async def configure(self, system):
        known = {n['id']: n.get('ip') or f'192.168.4.{10+i}'
                 for i, n in enumerate((system or {}).get('nodes', []), 1)}
        wifi = (system or {}).get('wifi') or {}
        for node in tuple(self.known):
            if known.get(node) != self.known[node] or wifi != self.wifi:
                await self.begin(node)
        self.known, self.wifi = known, wifi
        self.notify()

    async def begin(self, node, *, forget=False):
        self.running.discard(node)
        self.cfg.pop(node, None)
        for key in tuple(self.sockets):
            if key[0] == node:
                await self.close_socket(key)
        if forget:
            self.known.pop(node, None)
        self.notify()

    async def deliver(self, node, event):
        try:
            return await asyncio.wait_for(self.send(node, event), .5)
        except (asyncio.TimeoutError, OSError):
            return False

    async def event(self, sock, ev, msg=''):
        sock.state = ev
        self.notify()
        await self.deliver(sock.node, dict(type='net_event', sock=sock.sock, ev=ev, msg=msg))

    async def receive(self, sock, data, source=None):
        if self.sockets.get(sock.key) is not sock:
            return
        for offset in range(0, max(len(data), 1 if source else 0), 1460):
            chunk = data[offset:offset+1460]
            e = dict(type='net_recv', sock=sock.sock, hex=chunk.hex())
            if source:
                e.update(ip=source[0], port=source[1])
            if not await self.deliver(sock.node, e):
                await self.close_socket(sock.key)
                return
            sock.rx += len(chunk)
        self.notify()

    async def broker_send(self, key, data):
        sock = self.sockets.get(key)
        if sock:
            await self.receive(sock, data)

    async def close_socket(self, key, graceful=False):
        sock = self.sockets.pop(key, None)
        if sock is None:
            return
        if sock.task and sock.task is not asyncio.current_task():
            sock.task.cancel()
            await asyncio.gather(sock.task, return_exceptions=True)
        if sock.writer:
            sock.writer.close()
            try:
                await asyncio.wait_for(sock.writer.wait_closed(), .5)
            except (OSError, asyncio.TimeoutError):
                pass
        if sock.transport:
            sock.transport.close()
        peer = self.sockets.get(sock.peer)
        if peer:
            peer.peer = None
            await self.event(peer, 'closed')
        await self.broker.drop(key, graceful)
        await self.event(sock, 'closed')

    async def handle(self, node, e):
        kind = e.get('type')
        if kind in ('status', 'ready'):
            if kind == 'ready' or e.get('state') == 'running':
                self.running.add(node)
                self.notify()
            else:
                await self.begin(node)
            return
        if kind == 'wifi_cfg':
            await self.join(node, e)
            return
        if not isinstance(kind, str) or not kind.startswith('net_'):
            return
        ident = e.get('sock')
        if not integer(ident, 0, 2147483647) or self.cfg.get(node, {}).get('state') != 'connected':
            return
        key = node, ident
        if kind == 'net_open':
            if e.get('proto') not in ('tcp', 'udp') or ident >= 1000:
                return
            if key in self.sockets:
                await self.deliver(node, dict(type='net_event', sock=ident, ev='in_use', msg=''))
            elif sum(k[0] == node for k in self.sockets) < 128:
                self.sockets[key] = Socket(node, ident, e['proto'])
                self.notify()
            return
        sock = self.sockets.get(key)
        if sock is None:
            return
        if kind == 'net_close':
            await self.close_socket(key)
        elif kind in ('net_listen', 'net_bind'):
            port = e.get('port')
            if not integer(port, 1, 65535) or (kind == 'net_listen') != (sock.proto == 'tcp'):
                return
            if any(s is not sock and s.node == node and s.proto == sock.proto and s.port == port
                   for s in self.sockets.values()):
                await self.event(sock, 'in_use')
            elif sock.state in ('open', 'refused', 'in_use'):
                sock.port = port
                await self.event(sock, 'listening')
        elif kind in ('net_connect', 'net_sendto'):
            host, port = e.get('host'), e.get('port')
            if (not isinstance(host, str) or not 0 < len(host) <= 253 or '\0' in host or
                    not integer(port, 1, 65535)):
                return
            if kind == 'net_connect' and sock.state not in ('open', 'refused', 'timeout', 'dns_fail', 'blocked'):
                return
            data = self.decode(e) if kind == 'net_sendto' else None
            if kind == 'net_sendto' and (sock.proto != 'udp' or data is None):
                return
            if kind == 'net_connect':
                sock.state = 'connecting'
                sock.task = self.spawn(self.connect(sock, host, port))
            else:
                # Serialize DNS/egress sends without blocking firmware output.
                self.spawn(self.sendto(sock, host, port, data))
        elif kind == 'net_send':
            data = self.decode(e)
            if data is None or sock.proto != 'tcp' or sock.state != 'connected':
                return
            async with sock.lock:
                sock.tx += len(data)
                if sock.key in self.broker.clients:
                    await self.broker.feed(sock.key, data)
                elif sock.peer in self.sockets:
                    await self.receive(self.sockets[sock.peer], data)
                elif sock.writer:
                    try:
                        sock.writer.write(data)
                        await asyncio.wait_for(sock.writer.drain(), 3)
                    except (OSError, asyncio.TimeoutError):
                        await self.close_socket(sock.key)
                self.notify()

    @staticmethod
    def decode(e):
        value = e.get('hex')
        if isinstance(value, str) and len(value) <= 2920 and not len(value) % 2 and re.fullmatch('[a-fA-F0-9]*', value):
            return bytes.fromhex(value)
        return None

    async def join(self, node, e):
        if e.get('mode') == 'off':
            await self.begin(node)
            await self.deliver(node, dict(type='wifi_state', state='disconnected', reason=0))
            return
        if e.get('mode') != 'sta' or not isinstance(e.get('ssid'), str):
            return
        try:
            if not 1 <= len(e['ssid'].encode('utf-8')) <= 32:
                return
        except UnicodeError:
            return
        digest = e.get('pass')
        if not isinstance(digest, str) or re.fullmatch('[a-fA-F0-9]{8}', digest) is None:
            return
        await self.begin(node)
        self.running.add(node)
        aps = self.wifi.get('aps', [])
        default = self.wifi.get('default', not aps)
        ap = next((a for a in aps if a['ssid'] == e['ssid']), None)
        state, reason = 'connected', 0
        if not default and ap is None:
            state, reason = 'no_ssid', 201
        elif ap and digest.lower() != password_hash(ap.get('password', '')):
            state, reason = 'wrong_pass', 15
        self.cfg[node] = dict(state=state, ssid=e['ssid'], internet=bool(ap and ap.get('internet')),
                              channel=ap.get('channel', 1) if ap else 1)
        if state == 'connected':
            self.known.setdefault(node, f'192.168.4.{11+len(self.known)}')
            await self.deliver(node, dict(type='wifi_state', state=state, ip=self.known[node],
                gw=GATEWAY, dns=GATEWAY, mask='255.255.255.0', rssi=-55, channel=self.cfg[node]['channel']))
        else:
            await self.deliver(node, dict(type='wifi_state', state=state, reason=reason))
        self.notify()

    def resolve(self, host):
        host = host.lower().rstrip('.')
        if host in ('broker.local', 'gateway.local'):
            return GATEWAY
        for node, ip in self.known.items():
            if host == node.lower()+'.local':
                return ip
        if host == 'host.local':
            return '127.0.0.1'
        return None if host.endswith('.local') else host

    def permission(self, sock, host):
        return self.cfg.get(sock.node, {}).get('internet', False) or (
            self.wifi.get('allow_host', False) and host.lower().rstrip('.') in ('host.local', 'localhost', '127.0.0.1', '::1'))

    def ephemeral(self, sock):
        if not sock.port:
            # Cổng tạm 50000–64999, tăng tuần tự (công thức cũ `% 15000 + 50000` chỉ quay vòng 3 giá trị -> treo).
            for _ in range(15000):
                self.next_port = 50000 + (max(self.next_port, 49999) - 50000 + 1) % 15000
                if not any(s.node == sock.node and s.proto == sock.proto and s.port == self.next_port
                           for s in self.sockets.values()):
                    sock.port = self.next_port
                    break

    async def connect(self, sock, host, port):
        address = self.resolve(host)
        if address is None:
            await self.event(sock, 'dns_fail')
            return
        sock.remote = f'{address}:{port}'
        self.ephemeral(sock)
        target = next((n for n, ip in self.known.items() if ip == address), None)
        if target:
            if target not in self.running or self.cfg.get(target, {}).get('state') != 'connected':
                await asyncio.sleep(self.CONNECT_TIMEOUT)
                await self.event(sock, 'timeout')
                return
            listener = next((s for s in self.sockets.values() if s.node == target and s.proto == 'tcp'
                             and s.port == port and s.state == 'listening'), None)
            if not listener or sock.proto != 'tcp' or sum(k[0] == target for k in self.sockets) >= 128:
                await self.event(sock, 'refused')
                return
            while (target, self.next_accept) in self.sockets:
                self.next_accept += 1
            new = Socket(target, self.next_accept, 'tcp', state='connected', port=port,
                         remote=f'{self.known[sock.node]}:{sock.port}', peer=sock.key)
            self.next_accept += 1
            self.sockets[new.key] = new
            sock.peer = new.key
            delivered = await self.deliver(target, dict(type='net_accept', sock=listener.sock, new=new.sock,
                                                       ip=self.known[sock.node], port=sock.port))
            if not delivered:
                await self.close_socket(new.key)
                return
            if self.sockets.get(new.key) is not new or sock.peer != new.key:
                return
            await self.event(sock, 'connected')
        elif address == GATEWAY:
            if port == 1883 and sock.proto == 'tcp':
                self.broker.open(sock.key)
                await self.event(sock, 'connected')
            else:
                await self.event(sock, 'refused')
        elif not self.permission(sock, host):
            await self.event(sock, 'blocked', BLOCKED)
        elif not self.reserve_external(sock):
            await self.event(sock, 'blocked', 'Tối đa 16 kết nối thật/node')
        elif sock.proto == 'udp':
            await self.event(sock, 'connected')
        else:
            try:
                reader, writer = await asyncio.wait_for(asyncio.open_connection(address, port), self.CONNECT_TIMEOUT)
                sock.writer = writer
                await self.event(sock, 'connected')
                while True:
                    data = await reader.read(1460)
                    if not data:
                        break
                    await self.receive(sock, data)
                await self.close_socket(sock.key)
            except asyncio.TimeoutError:
                sock.external = False
                await self.event(sock, 'timeout')
            except OSError as exc:
                sock.external = False
                if sock.writer:
                    await self.close_socket(sock.key)
                else:
                    await self.event(sock, 'dns_fail' if isinstance(exc, socket.gaierror) else 'refused')
            except (UnicodeError, ValueError):
                sock.external = False
                await self.event(sock, 'dns_fail')

    def reserve_external(self, sock):
        if sock.external:
            return True
        if sum(s.node == sock.node and s.external for s in self.sockets.values()) >= 16:
            return False
        sock.external = True
        return True

    async def sendto(self, sock, host, port, data):
        async with sock.lock:
            if self.sockets.get(sock.key) is not sock:
                return
            address = self.resolve(host)
            self.ephemeral(sock)
            if address is None:
                await self.event(sock, 'dns_fail')
                return
            targets = [n for n, ip in self.known.items() if ip == address or (
                address == '192.168.4.255' and n != sock.node)]
            if targets or address in (GATEWAY, '192.168.4.255'):
                for target in tuple(self.sockets.values()):
                    if (target.node in targets and target.proto == 'udp' and target.port == port and
                            self.cfg.get(target.node, {}).get('state') == 'connected'):
                        await self.receive(target, data, (self.known[sock.node], sock.port))
            elif not self.permission(sock, host):
                await self.event(sock, 'blocked', BLOCKED)
                return
            elif not self.reserve_external(sock):
                await self.event(sock, 'blocked', 'Tối đa 16 kết nối thật/node')
                return
            else:
                try:
                    loop = asyncio.get_running_loop()
                    addresses = await asyncio.wait_for(loop.getaddrinfo(address, port, family=socket.AF_INET,
                                                                       type=socket.SOCK_DGRAM), 3)
                    if self.sockets.get(sock.key) is not sock:
                        return
                    if sock.transport is None:
                        transport, _ = await loop.create_datagram_endpoint(lambda: Datagram(self, sock),
                                                                          local_addr=('0.0.0.0', 0))
                        if self.sockets.get(sock.key) is not sock:
                            transport.close()
                            return
                        sock.transport = transport
                    sock.transport.sendto(data, addresses[0][4])
                except (OSError, asyncio.TimeoutError, UnicodeError, ValueError):
                    if sock.transport is None:
                        sock.external = False
                    await self.event(sock, 'dns_fail')
                    return
            sock.tx += len(data)
            sock.remote = f'{address}:{port}'
            self.notify()

    def snapshot(self):
        # IP dành riêng cho node vẫn giữ trong self.known (vào lại cùng IP), nhưng chỉ hiện khi đang vào mạng.
        on = lambda n: self.cfg.get(n, {}).get('state') == 'connected'  # noqa: E731
        return dict(type='net_status', nodes=[dict(node=n, state=self.cfg.get(n, {}).get('state', 'disconnected'),
            ssid=self.cfg.get(n, {}).get('ssid', ''), ip=ip if on(n) else '', rssi=-55 if on(n) else 0,
            socks=[dict(sock=s.sock, proto=s.proto, local=f'{ip}:{s.port}', remote=s.remote,
                        state=s.state, tx=s.tx, rx=s.rx) for s in self.sockets.values() if s.node == n])
            for n, ip in self.known.items()])

    def log(self, client, node, direction, topic, payload, qos, retain):
        self.logs.append(dict(t=time.time(), client=client, node=node, dir=direction, topic=topic,
                              payload=payload.decode('utf-8', errors='replace'), qos=qos, retain=retain))
        self.notify()

    async def ui_publish(self, e):
        topic, payload, retain = e.get('topic'), e.get('payload'), e.get('retain', False)
        if not isinstance(topic, str) or not isinstance(payload, str) or type(retain) is not bool:
            return
        try:
            encoded_topic, encoded_payload = topic.encode('utf-8'), payload.encode('utf-8')
        except UnicodeError:
            return
        if 0 < len(encoded_topic) <= 65535 and len(encoded_payload) <= 65536:
            await self.broker.publish(topic, encoded_payload, retain=retain)

    async def tick(self):
        while not self.closed:
            await self.broker.expire()
            now = asyncio.get_running_loop().time()
            if self.dirty and now-self.last_status >= .5:
                self.dirty = False
                snapshot = self.snapshot()
                if snapshot != self.last_snapshot:  # như radio: không đổi thì không phát
                    self.last_snapshot = snapshot
                    self.last_status = now
                    await self.broadcast(snapshot)
            if self.logs and now-self.last_log >= .1:
                items = list(self.logs)
                self.logs.clear()
                self.last_log = now
                await self.broadcast(dict(type='mqtt_log', items=items))
            await asyncio.sleep(.05)

    async def close(self):
        self.closed = True
        if self.ticker:
            self.ticker.cancel()
            await asyncio.gather(self.ticker, return_exceptions=True)
        for key in tuple(self.sockets):
            await self.close_socket(key, graceful=True)
        for task in tuple(self.tasks):
            task.cancel()
        await asyncio.gather(*tuple(self.tasks), return_exceptions=True)

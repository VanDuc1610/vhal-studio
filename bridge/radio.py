"""Virtual ESP-NOW stations. Packet replies never wait for UI publication."""
import asyncio
import re

from .buses import valid_hex


EMULATOR_RADIO_ERROR = "Wi-Fi/ESP-NOW hiện chỉ chạy ở Mô phỏng nhanh"
BROADCAST = "FF:FF:FF:FF:FF:FF"


def mac(value):
    return value.upper() if isinstance(value, str) and re.fullmatch(
        r"(?:[0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2}", value) else None


def digest(value):
    return value is None or (isinstance(value, str) and
                             re.fullmatch(r"[0-9a-fA-F]{8}", value) is not None)


def valid_input(event):
    """Only Runner.send_link may use this validator; browser input stays denied."""
    if event.get('type') == 'espnow_sent':
        if type(event.get('id')) is int and type(event.get('ok')) is bool:
            return {k: event[k] for k in ('type', 'id', 'ok')}
    elif event.get('type') == 'espnow_rx':
        if (mac(event.get('src')) and mac(event.get('dst')) and
                valid_hex(event.get('hex'), 500) and event.get('rssi') == -40):
            return dict(type='espnow_rx', src=mac(event['src']), dst=mac(event['dst']),
                        hex=event['hex'], rssi=-40)
    return None


class RadioRouter:
    INTERVAL = .2
    # Bound a stopped/full firmware pipe independently of its one-second writer
    # timeout. Unicast delivery plus reply has a nominal four-ms IO budget.
    IO_TIMEOUT = .002

    def __init__(self, send, broadcast, buses):
        self.send, self.broadcast, self.buses = send, broadcast, buses
        self.known, self.cfg, self.stats = {}, {}, {}
        self.running = set()
        self.locks = {}
        self.dirty = self.closed = False
        self.task = None
        self.last_time = float('-inf')
        self.last_snapshot = dict(type='radio_status', nodes=[])

    def configure(self, system):
        known = {n['id']: mac(n.get('mac')) for n in (system or {}).get('nodes', [])
                 if mac(n.get('mac'))}
        for node in set(self.known):
            if node not in known or self.known[node] != known[node]:
                self.begin(node, forget=True)
        self.known = known
        self.notify()

    def begin(self, node, *, forget=False):
        self.running.discard(node)
        self.cfg.pop(node, None)
        self.stats.pop(node, None)
        if forget:
            self.known.pop(node, None)
        self.notify()

    def stat(self, node):
        return self.stats.setdefault(node, dict(tx=0, rx=0, fail=0, last_fail=''))

    def snapshot(self):
        nodes = []
        for node in sorted(set(self.known) | set(self.cfg)):
            cfg = self.cfg.get(node, {})
            nodes.append(dict(node=node, mac=cfg.get('mac', self.known.get(node)),
                              on=node in self.running and cfg.get('on', False),
                              channel=cfg.get('channel', 1), peers=len(cfg.get('peers', [])),
                              **self.stats.get(node, dict(tx=0, rx=0, fail=0, last_fail=''))))
        return dict(type='radio_status', nodes=nodes)

    def notify(self):
        if self.closed:
            return
        self.dirty = True
        if self.task is None:
            self.task = asyncio.create_task(self.flush())

    async def flush(self):
        try:
            while self.dirty:
                loop = asyncio.get_running_loop()
                await asyncio.sleep(max(0, self.last_time + self.INTERVAL - loop.time()))
                self.dirty = False
                snapshot = self.snapshot()
                if snapshot != self.last_snapshot:
                    self.last_snapshot = snapshot
                    self.last_time = loop.time()
                    await self.broadcast(snapshot)
        finally:
            self.task = None

    async def deliver(self, node, event):
        try:
            return await asyncio.wait_for(self.send(node, event), self.IO_TIMEOUT)
        except asyncio.TimeoutError:
            return False

    def configuration(self, node, event):
        peers = event.get('peers')
        if (not mac(event.get('mac')) or type(event.get('on')) is not bool or
                type(event.get('channel')) is not int or not 1 <= event['channel'] <= 14 or
                not isinstance(peers, list) or len(peers) > 20 or not digest(event.get('pmk'))):
            return
        normalized = []
        for peer in peers:
            if (not isinstance(peer, dict) or not mac(peer.get('mac')) or
                    type(peer.get('enc')) is not bool or
                    (peer['enc'] and (not digest(peer.get('lmk')) or peer.get('lmk') is None))):
                return
            normalized.append(dict(mac=mac(peer['mac']), enc=peer['enc'],
                                   lmk=peer.get('lmk', '').lower() if peer['enc'] else None))
        if len({p['mac'] for p in normalized}) != len(normalized) or sum(p['enc'] for p in normalized) > 6:
            return
        self.cfg[node] = dict(mac=mac(event['mac']), on=event['on'], channel=event['channel'],
                              peers=normalized, pmk=(event.get('pmk') or '').lower() or None)
        self.stat(node)
        self.notify()

    def failure(self, source, target, enc):
        a, b = self.cfg[source], self.cfg.get(target)
        if target not in self.running:
            return f'{target} đang dừng'
        if not b or not b['on']:
            return f'{target} chưa bật ESP-NOW'
        if a['channel'] != b['channel']:
            return f"{target} ở kênh {b['channel']}, {source} ở kênh {a['channel']}"
        if enc:
            pa = next((p for p in a['peers'] if p['mac'] == b['mac'] and p['enc']), None)
            pb = next((p for p in b['peers'] if p['mac'] == a['mac'] and p['enc']), None)
            if not pa or not pb or pa['lmk'] != pb['lmk']:
                return f'khóa LMK của {source} ≠ {target}'
            if a['pmk'] != b['pmk']:
                return f'khóa PMK của {source} ≠ {target}'
        return ''

    async def handle(self, node, event):
        kind = event.get('type')
        if kind == 'status':
            if event.get('state') == 'running':
                self.running.add(node)
            else:
                self.running.discard(node)
            self.notify()
        elif kind == 'ready':
            self.running.add(node)
            self.notify()
        elif kind == 'espnow_cfg':
            self.configuration(node, event)
        elif kind == 'espnow_tx':
            if (type(event.get('id')) is not int or not mac(event.get('dst')) or
                    not valid_hex(event.get('hex'), 500) or type(event.get('enc')) is not bool):
                return
            async with self.locks.setdefault(node, asyncio.Lock()):
                await self.transmit(node, event)

    async def transmit(self, node, event):
        cfg = self.cfg.get(node)
        dst, enc = mac(event['dst']), event['enc']
        targets, reason = [], ''
        stat = self.stat(node)
        stat['tx'] += 1
        packet = dict(type='espnow_rx', src=cfg['mac'] if cfg else self.known.get(node),
                      dst=dst, hex=event['hex'], rssi=-40)
        broadcast = dst == BROADCAST
        if not cfg or not cfg['on'] or node not in self.running:
            reason = f'{node} chưa bật ESP-NOW hoặc đang dừng'
        elif broadcast:
            if not enc:
                targets = [n for n, c in self.cfg.items() if n != node and n in self.running
                           and c['on'] and c['channel'] == cfg['channel']]
        else:
            target = next((n for n in sorted(set(self.known) | set(self.cfg)) if
                           self.cfg.get(n, {}).get('mac', self.known.get(n)) == dst), None)
            if target is None:
                reason = f'không có board nào ở MAC {dst}'
            else:
                reason = self.failure(node, target, enc)
                if not reason:
                    if await self.deliver(target, packet):
                        targets = [target]
                        self.stat(target)['rx'] += 1
                    else:
                        reason = f'{target} đang dừng hoặc không nhận được gói ESP-NOW'
        ok = broadcast or not reason
        if not ok:
            stat['fail'] += 1
            stat['last_fail'] = reason
        # Broadcast has no receiver ACK: reply before fan-out, even for enc.
        await self.deliver(node, dict(type='espnow_sent', id=event['id'], ok=ok))
        if broadcast:
            delivered = []
            for target in targets:
                if await self.deliver(target, packet):
                    self.stat(target)['rx'] += 1
                    delivered.append(target)
            targets = delivered
        self.buses.log({'id': 'espnow'}, {'from': node, 'dst': dst, 'to': targets,
                                        'hex': event['hex'], 'enc': enc, 'ok': ok})
        self.notify()

    async def close(self):
        self.closed = True
        if self.task:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)
            self.task = None

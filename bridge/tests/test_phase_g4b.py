"""G4b: real Runner pipes with fake firmware and byte-level MQTT clients.

No public network services are used. Runtime integration is availability-gated.
"""
import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
import json
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import projects, server
from bridge.boards import ROOT
from bridge.mqtt import matches
from bridge.network import NetworkRouter, BLOCKED, EMULATOR_WIFI_ERROR, password_hash, valid_input
from bridge.runner import Runner, validate_input
from bridge.tests.test_server import receive_until


NODES = ('sensor', 'fan', 'display')
INFO = dict(nodes=[dict(id=n, dir=n, wifi=True, ip=f'192.168.4.{11+i}')
                   for i, n in enumerate(NODES)], links=[])
SCRIPT = r'''
import json,sys
sys.stdin.reconfigure(encoding='utf-8');sys.stdout.reconfigure(encoding='utf-8')
def emit(e): print(json.dumps(e),flush=True)
emit(dict(type='ready'))
for line in sys.stdin:
    e=json.loads(line)
    if e['type']=='uart_rx':
        command=json.loads(e['text'])
        for event in command['events']: emit(event)
        emit(dict(type='barrier',token=command['token']))
    elif e['type']=='wifi_state' or e['type'].startswith('net_'):
        emit(dict(type='received',event=e))
'''


def string(value):
    raw = value.encode('utf-8') if isinstance(value, str) else value
    return len(raw).to_bytes(2, 'big') + raw


def packet(header, body=b''):
    # Independent wire encoder: do not use the broker's packet builder in tests.
    length = len(body)
    output = bytearray([header])
    while length >= 128:
        output.append((length & 127) | 128)
        length >>= 7
    output.append(length)
    output.extend(body)
    return bytes(output)


async def wait(predicate, timeout=4):
    async def poll():
        while not predicate():
            await asyncio.sleep(.002)
    await asyncio.wait_for(poll(), timeout)


@asynccontextmanager
async def harness(tmp_path, wifi=None):
    h = SimpleNamespace(events=[], published=[], runners={}, token=0)
    async def send(node, event):
        return await h.runners[node].send_link(event)
    async def publish(event):
        h.published.append((time.monotonic(), deepcopy(event)))
    h.net = NetworkRouter(send, publish)
    await h.net.configure(dict(INFO, wifi=wifi))
    script = tmp_path/'fake_network.py'
    script.write_text(SCRIPT, encoding='utf-8')
    try:
        for node in NODES:
            async def receive(event, node=node):
                h.events.append((node, deepcopy(event)))
                await h.net.handle(node, event)
            h.runners[node] = Runner(receive)
            await h.runners[node].start([sys.executable, '-u', str(script)])
            await wait(lambda: h.runners[node]._ready.is_set())
        yield h
    finally:
        for runner in h.runners.values():
            await runner.stop()
        await h.net.close()


async def command(h, node, *events):
    h.token += 1
    token = h.token
    assert await h.runners[node].send(dict(type='uart_rx', text=json.dumps(dict(events=events, token=token))))
    await wait(lambda: any(n == node and e.get('token') == token for n, e in h.events))


def replies(h, node, kind=None, sock=None):
    return [e['event'] for n, e in h.events if n == node and e.get('type') == 'received'
            and (kind is None or e['event']['type'] == kind)
            and (sock is None or e['event'].get('sock') == sock)]


async def join(h, node, ssid='Lab', password='12345678'):
    before = len(replies(h, node, 'wifi_state'))
    await command(h, node, dict(type='wifi_cfg', mode='sta', ssid=ssid, **{'pass':password_hash(password)}))
    await wait(lambda: len(replies(h, node, 'wifi_state')) > before)


async def online(h):
    for node in NODES:
        await join(h, node)


async def open_sock(h, node, sock=1, proto='tcp'):
    await command(h, node, dict(type='net_open', sock=sock, proto=proto))


async def connect(h, node, sock=1, host='broker.local', port=1883, expected='connected'):
    before = len(replies(h, node, 'net_event', sock))
    await command(h, node, dict(type='net_connect', sock=sock, host=host, port=port))
    await wait(lambda: any(e['ev'] == expected for e in replies(h, node, 'net_event', sock)[before:]), 5)


async def write(h, node, data, sock=1):
    for i in range(0, len(data), 600):
        await command(h, node, dict(type='net_send', sock=sock, hex=data[i:i+600].hex()))


def stream(h, node, sock=1):
    return b''.join(bytes.fromhex(e['hex']) for e in replies(h, node, 'net_recv', sock))


def mqtt_packets(data):
    result, pos = [], 0
    while pos+2 <= len(data):
        header, size, factor, offset = data[pos], 0, 1, pos+1
        while offset < len(data):
            digit = data[offset]
            offset += 1
            size += (digit & 127)*factor
            factor *= 128
            if not digit & 128:
                break
        else:
            break
        if len(data) < offset+size:
            break
        result.append((header, data[offset:offset+size]))
        pos = offset+size
    return result


async def mqtt_client(h, node, ident, sock=1, will=None, keep=0):
    await open_sock(h, node, sock)
    await connect(h, node, sock)
    opts = 2 | (4 if will else 0)
    body = string('MQTT') + bytes([4, opts]) + keep.to_bytes(2, 'big') + string(ident)
    if will:
        body += string(will[0]) + string(will[1])
    # Deliberate TCP fragmentation, including the MQTT remaining-length field.
    data = packet(0x10, body)
    await write(h, node, data[:1], sock)
    await write(h, node, data[1:], sock)
    await wait(lambda: (0x20, b'\x00\x00') in mqtt_packets(stream(h, node, sock)))


async def subscribe(h, node, topic='lab/#', qos=1, sock=1):
    await write(h, node, packet(0x82, b'\x00\x01'+string(topic)+bytes([qos])), sock)
    await wait(lambda: any(header == 0x90 for header, _ in mqtt_packets(stream(h, node, sock))))


def publications(h, node, sock=1):
    result = []
    for header, body in mqtt_packets(stream(h, node, sock)):
        if header >> 4 == 3:
            size = int.from_bytes(body[:2], 'big')
            offset = 2+size
            ident = int.from_bytes(body[offset:offset+2], 'big') if header & 6 else None
            result.append((body[2:offset].decode(), body[offset+(2 if ident else 0):], header, ident))
    return result


def test_wifi_default_credentials_dns_and_restart(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await online(h)
            for i, node in enumerate(NODES):
                assert replies(h, node, 'wifi_state')[-1] == dict(type='wifi_state', state='connected',
                    ip=f'192.168.4.{11+i}', gw='192.168.4.1', dns='192.168.4.1',
                    mask='255.255.255.0', rssi=-55, channel=1)
            assert h.net.resolve('fan.local') == '192.168.4.12'
            assert h.net.resolve('gateway.local') == h.net.resolve('broker.local') == '192.168.4.1'
            assert h.net.resolve('host.local') == '127.0.0.1'
            await command(h, 'sensor', dict(type='wifi_cfg', mode='off'))
            await join(h, 'sensor')
            assert replies(h, 'sensor', 'wifi_state')[-1]['ip'] == '192.168.4.11'
        wifi = dict(default=False, aps=[dict(ssid='Lab', password='12345678', channel=6, internet=False)])
        async with harness(tmp_path, wifi) as h:
            await join(h, 'sensor', 'Other')
            assert replies(h, 'sensor', 'wifi_state')[-1] == dict(type='wifi_state', state='no_ssid', reason=201)
            await join(h, 'sensor', password='badwrong')
            await wait(lambda: replies(h, 'sensor', 'wifi_state')[-1]['state'] == 'wrong_pass')
            assert replies(h, 'sensor', 'wifi_state')[-1]['reason'] == 15
            await join(h, 'sensor')
            await wait(lambda: replies(h, 'sensor', 'wifi_state')[-1]['state'] == 'connected')
            assert replies(h, 'sensor', 'wifi_state')[-1]['channel'] == 6
    asyncio.run(run())


def test_tcp_order_echo_refused_timeout_and_closed(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await online(h)
            await open_sock(h, 'fan', 4)
            await command(h, 'fan', dict(type='net_listen', sock=4, port=8080))
            await open_sock(h, 'sensor')
            await connect(h, 'sensor', host='fan.local', port=8080)
            await wait(lambda: bool(replies(h, 'fan', 'net_accept')))
            accepted = replies(h, 'fan', 'net_accept')[0]
            assert accepted['new'] >= 1000 and accepted['ip'] == '192.168.4.11'
            payload = bytes(range(256))*40
            await write(h, 'sensor', payload)
            await wait(lambda: len(stream(h, 'fan', accepted['new'])) == len(payload))
            assert stream(h, 'fan', accepted['new']) == payload
            await write(h, 'fan', stream(h, 'fan', accepted['new']), accepted['new'])
            await wait(lambda: len(stream(h, 'sensor')) == len(payload))
            assert stream(h, 'sensor') == payload
            await command(h, 'fan', dict(type='net_close', sock=accepted['new']))
            await wait(lambda: any(e['ev'] == 'closed' for e in replies(h, 'sensor', 'net_event', 1)))
            await open_sock(h, 'sensor', 2)
            await connect(h, 'sensor', 2, host='fan.local', port=8099, expected='refused')
            await open_sock(h, 'sensor', 3)
            await connect(h, 'sensor', 3, host='fan.local', port=8080)
            await h.runners['fan'].stop()
            await wait(lambda: any(e['ev'] == 'closed' for e in replies(h, 'sensor', 'net_event', 3)))
            await open_sock(h, 'sensor', 5)
            start = time.monotonic()
            await connect(h, 'sensor', 5, host='fan.local', port=8080, expected='timeout')
            assert time.monotonic()-start >= 2.9
            await open_sock(h, 'sensor', 6)
            await connect(h, 'sensor', 6, host='missing.local', expected='dns_fail')
    asyncio.run(run())


def test_udp_unicast_broadcast_source_and_port_conflict(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await online(h)
            for node in NODES:
                await open_sock(h, node, 5, 'udp')
                await command(h, node, dict(type='net_bind', sock=5, port=4210))
            await command(h, 'sensor', dict(type='net_sendto', sock=5, host='fan.local', port=4210, hex='00ff'))
            await wait(lambda: bool(replies(h, 'fan', 'net_recv')))
            assert replies(h, 'fan', 'net_recv')[-1] == dict(type='net_recv', sock=5, hex='00ff', ip='192.168.4.11', port=4210)
            await command(h, 'sensor', dict(type='net_sendto', sock=5, host='192.168.4.255', port=4210, hex='abcd'))
            await wait(lambda: len(replies(h, 'fan', 'net_recv')) == 2 and len(replies(h, 'display', 'net_recv')) == 1)
            assert not replies(h, 'sensor', 'net_recv')
            await open_sock(h, 'fan', 6, 'udp')
            await command(h, 'fan', dict(type='net_bind', sock=6, port=4210))
            await wait(lambda: any(e['ev'] == 'in_use' for e in replies(h, 'fan', 'net_event', 6)))
    asyncio.run(run())


def test_mqtt_qos_retain_ui_will_duplicate_and_keepalive(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await online(h)
            await mqtt_client(h, 'fan', 'subscriber')
            await subscribe(h, 'fan')
            await mqtt_client(h, 'sensor', 'publisher', will=('lab/offline', b'lost'))
            await write(h, 'sensor', packet(0x33, string('lab/temp')+b'\x00\x07'+b'35'))
            await wait(lambda: (0x40, b'\x00\x07') in mqtt_packets(stream(h, 'sensor')))
            await wait(lambda: bool(publications(h, 'fan')))
            pub = publications(h, 'fan')[0]
            assert pub[:2] == ('lab/temp', b'35') and pub[2] & 6 == 2 and not pub[2] & 1
            await write(h, 'fan', packet(0x40, pub[3].to_bytes(2, 'big')))
            await mqtt_client(h, 'display', 'late')
            await subscribe(h, 'display')
            await wait(lambda: bool(publications(h, 'display')))
            assert publications(h, 'display')[0][2] & 1
            await h.net.ui_publish(dict(topic='lab/fan/cmd', payload='OFF', retain=False))
            await wait(lambda: any(t == 'lab/fan/cmd' and p == b'OFF' for t,p,_,_ in publications(h, 'fan')))
            await mqtt_client(h, 'display', 'publisher', sock=2)
            await wait(lambda: any(e['ev'] == 'closed' for e in replies(h, 'sensor', 'net_event', 1)))
            await wait(lambda: any(t == 'lab/offline' and p == b'lost' for t,p,_,_ in publications(h, 'fan')))
            # Graceful disconnect must suppress the will.
            await mqtt_client(h, 'sensor', 'graceful', sock=2, will=('lab/no-will', b'bad'))
            await write(h, 'sensor', packet(0xe0), 2)
            await wait(lambda: ('sensor', 2) not in h.net.broker.clients)
            assert not any(t == 'lab/no-will' for t,_,_,_ in publications(h, 'fan'))
            await mqtt_client(h, 'sensor', 'short-lived', sock=3, will=('lab/timeout', b'lost'), keep=1)
            await wait(lambda: ('sensor', 3) not in h.net.broker.clients, 3)
            await wait(lambda: any(t == 'lab/timeout' for t,_,_,_ in publications(h, 'fan')))
            await mqtt_client(h, 'sensor', 'lost-pipe', sock=4, will=('lab/stopped', b'lost'))
            await h.runners['sensor'].stop()
            await wait(lambda: any(t == 'lab/stopped' for t,_,_,_ in publications(h, 'fan')))
            await asyncio.sleep(.6)
            for kind, interval in (('net_status', .5), ('mqtt_log', .1)):
                stamps = [t for t,e in h.published if e['type'] == kind]
                assert all(b-a >= interval-.01 for a,b in zip(stamps, stamps[1:]))
            assert any(item['client'] == 'ui' for _,e in h.published if e['type'] == 'mqtt_log' for item in e['items'])
    asyncio.run(run())


def test_mqtt_unsubscribe_ping_retain_clear_and_wildcards(tmp_path):
    assert matches('lab/#', 'lab') and matches('lab/+', 'lab/temp')
    assert not matches('lab/+', 'lab/temp/value') and not matches('#', '$SYS/status')
    async def run():
        async with harness(tmp_path) as h:
            await online(h)
            await mqtt_client(h, 'fan', 'fan')
            await subscribe(h, 'fan', 'lab/+')
            await write(h, 'fan', packet(0xc0)+packet(0xa2, b'\x00\x02'+string('lab/+')))
            await wait(lambda: (0xd0, b'') in mqtt_packets(stream(h, 'fan')) and (0xb0,b'\x00\x02') in mqtt_packets(stream(h, 'fan')))
            await h.net.ui_publish(dict(topic='lab/temp', payload='old', retain=True))
            await h.net.ui_publish(dict(topic='lab/temp', payload='', retain=True))
            assert not h.net.broker.retained and not publications(h, 'fan')
            await mqtt_client(h, 'sensor', 'bad')
            await write(h, 'sensor', b'\x82\x80\x80\x80\x80')
            await wait(lambda: ('sensor',1) not in h.net.broker.clients)
    asyncio.run(run())


def test_external_blocked_tcp_localhost_and_connection_limit(tmp_path):
    async def run():
        async def echo(reader, writer):
            try:
                while data := await reader.read(1460):
                    writer.write(data)
                    await writer.drain()
            finally:
                writer.close()
                await writer.wait_closed()
        listener = await asyncio.start_server(echo, '127.0.0.1', 0)
        port = listener.sockets[0].getsockname()[1]
        try:
            async with harness(tmp_path) as h:
                await online(h)
                await open_sock(h, 'sensor')
                await connect(h, 'sensor', host='host.local', port=port, expected='blocked')
                assert replies(h, 'sensor', 'net_event')[-1]['msg'] == BLOCKED
                assert not any(s.external for s in h.net.sockets.values())
                await open_sock(h, 'sensor', 2, 'udp')
                await command(h, 'sensor', dict(type='net_sendto', sock=2, host='host.local', port=port, hex='00'))
                await wait(lambda: any(e['ev'] == 'blocked' for e in replies(h, 'sensor', 'net_event', 2)))
                assert replies(h, 'sensor', 'net_event', 2)[-1]['msg'] == BLOCKED
            for wifi in (dict(allow_host=True), dict(default=False, aps=[dict(ssid='Lab', password='12345678', channel=1, internet=True)])):
                async with harness(tmp_path, wifi) as h:
                    await online(h)
                    for ident in range(1, 17):
                        await open_sock(h, 'sensor', ident)
                        await connect(h, 'sensor', ident, host='host.local', port=port)
                    await write(h, 'sensor', b'localhost echo')
                    await wait(lambda: stream(h, 'sensor') == b'localhost echo')
                    await open_sock(h, 'sensor', 17)
                    await connect(h, 'sensor', 17, host='host.local', port=port, expected='blocked')
                    await command(h, 'sensor', dict(type='net_close', sock=1))
                    await connect(h, 'sensor', 17, host='host.local', port=port)
        finally:
            listener.close()
            await listener.wait_closed()
    asyncio.run(run())


def test_external_udp_local_echo(tmp_path):
    class Echo(asyncio.DatagramProtocol):
        def connection_made(self, transport):
            self.transport = transport
        def datagram_received(self, data, addr):
            self.transport.sendto(data, addr)
    async def run():
        transport, _ = await asyncio.get_running_loop().create_datagram_endpoint(Echo, local_addr=('127.0.0.1',0))
        port = transport.get_extra_info('sockname')[1]
        try:
            async with harness(tmp_path, dict(allow_host=True)) as h:
                await online(h)
                await open_sock(h, 'sensor', 1, 'udp')
                await command(h, 'sensor', dict(type='net_sendto', sock=1, host='host.local', port=port, hex='00fe'))
                await wait(lambda: bool(replies(h, 'sensor', 'net_recv')))
                assert replies(h, 'sensor', 'net_recv')[-1] == dict(type='net_recv', sock=1, hex='00fe', ip='127.0.0.1', port=port)
        finally:
            transport.close()
    asyncio.run(run())


def test_browser_allowlist_ui_publish_and_wifi_409(monkeypatch):
    monkeypatch.setattr(server, 'select_node', lambda files,node: (files,None))
    monkeypatch.setattr(server, 'project_system', lambda files: dict(nodes=[dict(id='main',wifi=True)]))
    monkeypatch.setattr(server, 'runtime', lambda: SimpleNamespace(files_from_code=lambda board,code: {'main.cpp':code}))
    with TestClient(server.create_app(warm_pool=False)) as http:
        for route in ('run', 'grade'):
            for source in (dict(code='WiFi.begin();'),dict(files=[dict(path='main.cpp',content='x')])):
                response = http.post('/api/'+route, json=dict(**source,board='esp32',engine='emulator',lab='lab01_blink'))
                assert response.status_code == 409 and response.json()['error'] == EMULATOR_WIFI_ERROR
        with http.websocket_connect('/ws') as ws:
            ws.send_json(dict(type='mqtt_publish', topic='lab/ui', payload='hello', retain=True))
            event = receive_until(ws, lambda e: e['type'] == 'mqtt_log')
            assert event['items'][0]['client'] == 'ui'
            for e in (dict(type='wifi_state',state='connected'),dict(type='net_event',sock=1,ev='connected'),
                      dict(type='net_recv',sock=1,hex='00'),dict(type='net_open',sock=1,proto='tcp'),
                      dict(type='wifi_cfg',mode='off')):
                assert validate_input(e) is None
                ws.send_json(e)
            assert not http.app.state.network_router.sockets
    assert valid_input(dict(type='net_recv',sock=1,hex='00')) is not None
    assert valid_input(dict(type='net_recv',sock=True,hex='00')) is None
    assert valid_input(dict(type='net_recv',sock=1,hex='gg')) is None


def native_files():
    folder = ROOT/'c-runtime/examples_multi/06_wifi_mqtt'
    return [dict(path=p.relative_to(folder).as_posix(),content=p.read_text(encoding='utf-8'))
            for p in folder.rglob('*') if p.is_file() and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())]


def native_ready():
    # Example + project metadata alone are insufficient; the socket implementation
    # must exist as well while runtime work is being developed in parallel.
    folder = ROOT/'c-runtime/examples_multi/06_wifi_mqtt'
    source = ROOT/'c-runtime/boards/esp32/src'
    return folder.is_dir() and any('net_connect' in p.read_text(encoding='utf-8') for p in source.glob('*.[cC]'))


@pytest.mark.skipif(not native_ready(), reason='runtime G4b chưa có')
def test_native_wifi_mqtt_when_available():
    files = native_files()
    info = projects.system(files)
    assert info['ok']
    with TestClient(server.create_app(warm_pool=False)) as http:
        for node in reversed(info['nodes']):
            response = http.post('/api/run',json=dict(files=files,node=node['id'],board=node['board']))
            assert response.json()['ok'], response.text
        async def activity():
            await wait(lambda: bool(http.app.state.network_router.broker.ids) and
                       bool(http.app.state.network_router.broker.clients), 20)
            await wait(lambda: any(c['subs'] for c in http.app.state.network_router.broker.clients.values()), 10)
        http.portal.call(activity)

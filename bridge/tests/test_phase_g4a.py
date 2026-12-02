"""G4a fake firmware over real Runner pipes; runtime example is availability-gated."""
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
from bridge.links import LinkRouter
from bridge.radio import BROADCAST, EMULATOR_RADIO_ERROR, RadioRouter, valid_input
from bridge.runner import Runner, validate_input
from bridge.tests.test_server import receive_until


NODES = ('remote', 'hub', 'sensor')
MACS = {n: f'24:0A:C4:00:00:{i:02X}' for i, n in enumerate(NODES, 1)}
INFO = dict(ok=True, nodes=[dict(id=n, dir=n, mac=MACS[n], radio=True) for n in NODES], links=[])
SCRIPT = r'''
import json,sys
sys.stdin.reconfigure(encoding='utf-8');sys.stdout.reconfigure(encoding='utf-8')
def emit(e): print(json.dumps(e),flush=True)
emit({'type':'ready'})
for line in sys.stdin:
    e=json.loads(line)
    if e['type']=='uart_rx':
        c=json.loads(e['text'])
        events=c.get('events',[])
        if 'burst' in c:
            events=[dict(type='espnow_tx',id=i,dst=c['dst'],hex=i.to_bytes(2,'big').hex(),enc=False) for i in range(c['burst'])]
        for event in events: emit(event)
        emit(dict(type='barrier',token=c['token']))
    elif e['type'] in ('espnow_rx','espnow_sent'):
        emit(dict(type='received',event=e))
'''


def cfg(node, channel=1, on=True, encrypted=False, lmk='12345678', pmk='aabbccdd'):
    return dict(type='espnow_cfg', mac=MACS[node], on=on, channel=channel, pmk=pmk,
                peers=[dict(mac=MACS[n], enc=encrypted, **({'lmk': lmk} if encrypted else {}))
                       for n in NODES if n != node])


def tx(ident=1, dst=None, enc=False, data='00017fff'):
    return dict(type='espnow_tx', id=ident, dst=dst or MACS['hub'], hex=data, enc=enc)


@asynccontextmanager
async def harness(tmp_path):
    events, published, runners = [], [], {}
    async def publish(event):
        published.append((time.perf_counter(), deepcopy(event)))
    async def send(node, event):
        return await runners[node].send_link(event)
    links = LinkRouter(send, publish)
    radio = RadioRouter(send, publish, links.buses)
    radio.configure(INFO)
    script = tmp_path / 'fake_radio.py'
    script.write_text(SCRIPT, encoding='utf-8')
    h = SimpleNamespace(radio=radio, links=links, runners=runners, events=events,
                        published=published, token=0)
    try:
        for node in NODES:
            async def receive(event, node=node):
                events.append((time.perf_counter(), node, deepcopy(event)))
                await radio.handle(node, event)
            runners[node] = Runner(receive)
            await runners[node].start([sys.executable, '-u', str(script)])
            await wait(h, lambda: any(n == node and e['type'] == 'ready' for _, n, e in events))
            await command(h, node, [cfg(node)])
        yield h
    finally:
        await asyncio.gather(*(r.stop() for r in runners.values()))
        await radio.close()
        await links.close()


async def wait(h, predicate, timeout=3):
    async def poll():
        while not predicate():
            await asyncio.sleep(.001)
    await asyncio.wait_for(poll(), timeout)


async def command(h, node, events=(), **kwargs):
    h.token += 1
    token = h.token
    assert await h.runners[node].send(dict(type='uart_rx', text=json.dumps(
        dict(token=token, events=events, **kwargs))))
    await wait(h, lambda: any(n == node and e.get('token') == token for _, n, e in h.events))


def received(h, node, kind):
    return [(stamp, e['event']) for stamp, n, e in h.events
            if n == node and e.get('event', {}).get('type') == kind]


async def packet(h, ident=1, **kwargs):
    await command(h, 'remote', [tx(ident, **kwargs)])
    await wait(h, lambda: any(e['id'] == ident for _, e in received(h, 'remote', 'espnow_sent')))
    stamp, event = next((t, e) for t, e in received(h, 'remote', 'espnow_sent') if e['id'] == ident)
    emitted = next(t for t, n, e in h.events if n == 'remote' and e['type'] == 'espnow_tx' and e['id'] == ident)
    return event, (stamp - emitted) * 1000


def status(h, node='remote'):
    return next(n for n in h.radio.snapshot()['nodes'] if n['node'] == node)


def test_unicast_payload_and_reply_latency(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            latencies = []
            for ident in range(20):
                event, ms = await packet(h, ident)
                assert event == dict(type='espnow_sent', id=ident, ok=True)
                latencies.append(ms)
            await wait(h, lambda: len(received(h, 'hub', 'espnow_rx')) == 20)
            assert received(h, 'hub', 'espnow_rx')[0][1] == dict(
                type='espnow_rx', src=MACS['remote'], dst=MACS['hub'], hex='00017fff', rssi=-40)
            assert not received(h, 'sensor', 'espnow_rx')
            assert not received(h, 'remote', 'espnow_rx')
            assert status(h)['tx'] == status(h, 'hub')['rx'] == 20
            print('ESPNOW_LATENCY_MS', json.dumps(dict(min=min(latencies), max=max(latencies),
                  mean=sum(latencies)/len(latencies), samples=len(latencies))))
            assert max(latencies) < 10
    asyncio.run(run())


def test_stopped_channel_unknown_mac_and_deinit(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await h.runners['hub'].stop()
            event, _ = await packet(h, 1)
            assert not event['ok'] and status(h)['last_fail'] == 'hub đang dừng'
            await h.runners['hub'].start([sys.executable, '-u', str(tmp_path/'fake_radio.py')])
            await wait(h, lambda: h.runners['hub']._ready.is_set())
            await command(h, 'hub', [cfg('hub', channel=6)])
            event, _ = await packet(h, 2)
            assert not event['ok'] and status(h)['last_fail'] == 'hub ở kênh 6, remote ở kênh 1'
            event, _ = await packet(h, 3, dst='24:0A:C4:AA:BB:CC')
            assert not event['ok'] and status(h)['last_fail'] == 'không có board nào ở MAC 24:0A:C4:AA:BB:CC'
            await command(h, 'hub', [cfg('hub', on=False)])
            event, _ = await packet(h, 4)
            assert not event['ok'] and status(h)['last_fail'] == 'hub chưa bật ESP-NOW'
            assert status(h)['fail'] == 4
            assert not received(h, 'hub', 'espnow_rx')
    asyncio.run(run())


def test_broadcast_fanout_no_echo_and_encrypted_broadcast(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            event, _ = await packet(h, dst=BROADCAST)
            assert event['ok']
            await wait(h, lambda: all(len(received(h, n, 'espnow_rx')) == 1 for n in NODES[1:]))
            assert not received(h, 'remote', 'espnow_rx')
            event, _ = await packet(h, 2, dst=BROADCAST, enc=True)
            assert event['ok']
            await command(h, 'hub', [cfg('hub', channel=6)])
            await command(h, 'sensor', [cfg('sensor', on=False)])
            event, _ = await packet(h, 3, dst=BROADCAST)
            assert event['ok']
            await asyncio.sleep(.02)
            assert all(len(received(h, n, 'espnow_rx')) == 1 for n in NODES[1:])
    asyncio.run(run())


def test_encryption_requires_reciprocal_peer_lmk_and_pmk(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            for n in ('remote', 'hub'):
                await command(h, n, [cfg(n, encrypted=True)])
            event, _ = await packet(h, 1, enc=True)
            assert event['ok']
            await wait(h, lambda: len(received(h, 'hub', 'espnow_rx')) == 1)
            for ident, configuration, message in (
                (2, cfg('hub', encrypted=True, lmk='deadbeef'), 'khóa LMK của remote ≠ hub'),
                (3, cfg('hub', encrypted=True, pmk='deadbeef'), 'khóa PMK của remote ≠ hub'),
                (4, dict(cfg('hub', encrypted=True), peers=[]), 'khóa LMK của remote ≠ hub')):
                await command(h, 'hub', [configuration])
                event, _ = await packet(h, ident, enc=True)
                assert not event['ok'] and status(h)['last_fail'] == message
            await asyncio.sleep(.02)
            assert len(received(h, 'hub', 'espnow_rx')) == 1
    asyncio.run(run())


def test_order_100_packets_and_shared_bus_log_limits(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            await command(h, 'remote', burst=100, dst=MACS['hub'])
            await wait(h, lambda: len(received(h, 'hub', 'espnow_rx')) == 100
                       and len(received(h, 'remote', 'espnow_sent')) == 100)
            assert [int(e['hex'], 16) for _, e in received(h, 'hub', 'espnow_rx')] == list(range(100))
            assert [e['id'] for _, e in received(h, 'remote', 'espnow_sent')] == list(range(100))
            await asyncio.sleep(.25)
            logs = [e for _, e in h.published if e['type'] == 'bus_log' and e['bus'] == 'espnow']
            assert sum(len(e['items']) for e in logs) == 100
            assert all({'t', 'from', 'dst', 'to', 'hex', 'enc', 'ok'} <= set(item)
                       for e in logs for item in e['items'])
            assert all(item['to'] == ['hub'] and item['ok'] for e in logs for item in e['items'])
            # Exercise exactly the G3 limiter without subprocess timing changing
            # which side of the rolling one-second window a flood lands on.
            h.links.buses.logs.clear()
            for i in range(400):
                h.links.buses.log({'id': 'espnow'}, {'from': 'remote', 'dst': BROADCAST,
                    'to': [], 'hex': '', 'enc': False, 'ok': True})
            await asyncio.sleep(.15)
            batch = [e for _, e in h.published if e['type'] == 'bus_log'][-1]
            assert len(batch['items']) == 200 and batch['dropped'] == 200
    asyncio.run(run())


def test_pacing_reset_project_change_and_slow_ui(tmp_path):
    async def run():
        async with harness(tmp_path) as h:
            async def slow(event):
                await asyncio.sleep(.2)
            h.radio.broadcast = h.links.buses.broadcast = slow
            event, ms = await packet(h)
            assert event['ok'] and ms < 10
            h.radio.broadcast = lambda e: publish(h, e)
            for i in range(2, 12):
                await packet(h, i)
                await asyncio.sleep(.03)
            await asyncio.sleep(.25)
            stamps = [t for t, e in h.published if e['type'] == 'radio_status']
            assert all(b-a >= .199 for a, b in zip(stamps, stamps[1:]))
            h.radio.begin('hub')
            assert not status(h, 'hub')['on'] and status(h, 'hub')['rx'] == 0
            event, _ = await packet(h, 20)
            assert not event['ok'] and status(h)['last_fail'] == 'hub đang dừng'
            h.radio.begin('remote')
            assert status(h)['tx'] == status(h)['fail'] == 0
            h.radio.configure(dict(nodes=[INFO['nodes'][0]], links=[]))
            assert [n['node'] for n in h.radio.snapshot()['nodes']] == ['remote']
    asyncio.run(run())


async def publish(h, event):
    h.published.append((time.perf_counter(), deepcopy(event)))


def test_api_409_system_metadata_snapshot_and_browser_guard(monkeypatch):
    monkeypatch.setattr(server, 'select_node', lambda files, node: (files, INFO))
    monkeypatch.setattr(server, 'project_system', lambda files: INFO)
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        for route in ('run', 'grade'):
            response = http.post('/api/'+route, json=dict(code='void setup(){}',
                board='esp32', node='remote', engine='emulator', lab='lab01_blink'))
            assert response.status_code == 409
            assert response.json() == dict(ok=False, error=EMULATOR_RADIO_ERROR)
        result = http.post('/api/project/system', json=dict(files=[])).json()['system']
        assert result['nodes'][0]['mac'] == MACS['remote'] and result['nodes'][0]['radio'] is True
        assert http.get('/api/project/system').json()['system'] == result
        async def seed():
            radio = app.state.radio_router
            radio.configure(INFO)
            await radio.handle('remote', dict(type='ready'))
            await radio.handle('remote', cfg('remote'))
        http.portal.call(seed)
        with http.websocket_connect('/ws') as ws:
            event = receive_until(ws, lambda e: e['type'] == 'radio_status')
            assert event['nodes'][1]['node'] == 'remote' and event['nodes'][1]['on']
    for event in (dict(type='espnow_rx', src=MACS['remote'], dst=MACS['hub'], hex='01', rssi=-40),
                  dict(type='espnow_sent', id=1, ok=True)):
        assert valid_input(event) is not None
        assert validate_input(event) is None
    assert valid_input(dict(type='espnow_sent', id=True, ok=True)) is None
    assert valid_input(dict(type='espnow_rx', src='bad', dst=BROADCAST, hex='00', rssi=-40)) is None


def test_single_board_radio_409(monkeypatch):
    monkeypatch.setattr(server, 'select_node', lambda files, node: (files, None))
    monkeypatch.setattr(server, 'project_system', lambda files: dict(
        nodes=[dict(id='main', mac=MACS['remote'], radio=True)]))
    monkeypatch.setattr(server, 'runtime', lambda: SimpleNamespace(
        files_from_code=lambda board, code: {'main.cpp': code}))
    with TestClient(server.create_app(warm_pool=False)) as http:
        for route in ('run', 'grade'):
            for source in (dict(files=[dict(path='main.cpp', content='x')]), dict(code='esp_now_init();')):
                response = http.post('/api/'+route, json=dict(**source,
                    board='esp32', engine='emulator', lab='lab01_blink'))
                assert response.status_code == 409 and response.json()['error'] == EMULATOR_RADIO_ERROR


def test_invalid_firmware_messages_are_ignored_and_slow_peer_is_bounded():
    async def run():
        sent = []
        async def send(node, event):
            if node == 'hub':
                await asyncio.sleep(.2)
            sent.append((node, event))
            return True
        async def publish(event):
            pass
        links = LinkRouter(send, publish)
        radio = RadioRouter(send, publish, links.buses)
        try:
            radio.configure(INFO)
            for node in NODES:
                await radio.handle(node, dict(type='ready'))
                await radio.handle(node, cfg(node))
            before = deepcopy(radio.cfg)
            for bad in (dict(cfg('remote'), channel=True), dict(cfg('remote'), mac='bad'),
                        dict(cfg('remote'), peers=[None]), dict(cfg('remote'), pmk='raw secret')):
                await radio.handle('remote', bad)
            assert radio.cfg == before
            for bad in (tx(data='0'), tx(data='gg'), tx(data='00'*251), dict(tx(), id=True)):
                await radio.handle('remote', bad)
            assert not sent and radio.stat('remote')['tx'] == 0
            start = time.perf_counter()
            await radio.handle('remote', tx())
            assert time.perf_counter() - start < .04
            assert sent == [('remote', dict(type='espnow_sent', id=1, ok=False))]
            assert radio.stat('remote')['last_fail'].startswith('hub đang dừng')
        finally:
            await radio.close()
            await links.close()
    asyncio.run(run())


def native_ready():
    folder = ROOT/'c-runtime/examples_multi/05_espnow'
    if not folder.is_dir():
        return False
    try:
        info = projects.system(native_files())
        return info.get('ok') and any(n.get('radio') and n.get('mac') for n in info['nodes'])
    except (ValueError, OSError, KeyError):
        return False


def native_files():
    folder = ROOT/'c-runtime/examples_multi/05_espnow'
    return [dict(path=p.relative_to(folder).as_posix(), content=p.read_text(encoding='utf-8'))
            for p in folder.rglob('*') if p.is_file()
            and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())]


@pytest.mark.skipif(not native_ready(), reason='runtime G4a chưa có')
def test_native_05_espnow_when_available():
    files = native_files()
    info = projects.system(files)
    with TestClient(server.create_app(warm_pool=False)) as http, http.websocket_connect('/ws') as ws:
        for node in reversed(info['nodes']):
            response = http.post('/api/run', json=dict(files=files, node=node['id'], board=node['board']))
            assert response.json()['ok'], response.text
        # Check activity with an async deadline before reading queued WS logs.
        async def activity():
            async def poll():
                while not any(n['rx'] for n in http.app.state.radio_router.snapshot()['nodes']):
                    await asyncio.sleep(.02)
            await asyncio.wait_for(poll(), 15)
        http.portal.call(activity)
        # Ba firmware phát nhiều tin (uart/power/radio_status): đọc tới 1000 tin thay vì 50 của receive_until.
        event = None
        for _ in range(1000):
            e = ws.receive_json()
            if e['type'] == 'bus_log' and e['bus'] == 'espnow' and any(i['ok'] and i['to'] for i in e['items']):
                event = e
                break
        assert event is not None, 'không thấy bus_log espnow có gói OK'

        assert any(item['ok'] and item['to'] for item in event['items'])

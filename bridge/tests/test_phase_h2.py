"""H2 transport tests use fake runtime policy until the parallel runtime lands."""
import asyncio
from copy import deepcopy
import io
import json
import sys
import threading
import time
from types import SimpleNamespace
import zipfile

import pytest
from fastapi.testclient import TestClient

from bridge import projects, server
from bridge.boards import ROOT
from bridge.configuration import ConfigTracker
from bridge.runner import validate_input
from bridge.tests.conftest import install_manifest
from bridge.tests.test_server import ScriptProgram, receive_until


RUNTIME_H2 = hasattr(projects.runtime(), 'config_report')
BOARD = 'nucleo_f446re'


def source():
    return {'main.c': 'int main(void){return 0;}\n',
            'vhal.json': json.dumps({'board': BOARD}),
            'pinout.json': json.dumps({'version': 1, 'board': BOARD, 'pins': {}})}


def envelope(files):
    return [dict(path=p, content=c) for p, c in files.items()]


@pytest.fixture
def policy(monkeypatch):
    calls = []

    def record(name, *args):
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()  # All runtime operations must be off-loop.
        calls.append((name, deepcopy(args)))

    def report(files, measured=None):
        record('report', files, measured)
        nodes = projects.system(files)['nodes']
        return dict(nodes=[dict(id=n['id'], board=n['board'], source='pinout',
                    pins=[], clock=(measured or {}).get(n['id'], {}).get('clock', {}),
                    periph=[], issues=[], measured=(measured or {}).get(n['id']))
                    for n in nodes], errors=[], issues=[], summary=dict(error=0, warning=0, info=0))

    def codegen(files, node, style=None):
        record('codegen', files, node, style)
        return dict(style=style or 'hal', files=[dict(path='main.h', content='// generated')], snippet='// generated')

    def choices(board):
        record('choices', board)
        return {'PA5': [dict(func='gpio_out', signal=None, ok=True)]}

    def clock(board, clock):
        record('clock', board, clock)
        return dict(sysclk=180000000, hclk=180000000, pclk1=45000000,
                    pclk2=90000000, timclk1=90000000, timclk2=180000000, max={}, errors=[])

    for name, function in [('config_report', report), ('config_codegen', codegen),
                           ('pin_choices', choices), ('clock_tree', clock)]:
        monkeypatch.setattr(projects.runtime(), name, function, raising=False)
    return calls


def test_apis_and_current_project(policy):
    files = source()
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        assert http.get('/api/project/config').status_code == 400
        assert http.post('/api/project/system', json={'files': files}).json()['ok']
        response = http.post('/api/project/config', json={'files': envelope(files)})
        assert response.status_code == 200
        assert response.json()['nodes'][0]['id'] == 'main'
        assert response.json()['errors'] == []
        assert http.get('/api/project/config').json() == response.json()
        node = http.post('/api/project/config', json={'files': files, 'node': 'main'})
        assert node.json() == response.json()['nodes'][0]
        assert http.get('/api/project/config?node=main').json() == node.json()
        result = http.post('/api/project/config/codegen', json={'files': files, 'node': 'main', 'style': 'hal'})
        assert result.json() == dict(style='hal', files=[dict(path='main.h', content='// generated')], snippet='// generated')
        assert http.get('/api/project/pin_choices', params={'board': BOARD}).json()['PA5'][0]['ok']
        tree = http.post('/api/project/clock_tree', json={'board': BOARD, 'clock': {'sysclk_mhz': 180}})
        assert tree.json()['sysclk'] == 180000000
        assert ('report', (files, {})) in policy
        assert ('codegen', (files, 'main', 'hal')) in policy
        assert ('clock', (BOARD, {'sysclk_mhz': 180})) in policy


def test_node_filter_keeps_complete_project(policy):
    files = {'system.json': json.dumps(dict(schema_version=1, nodes=[
        dict(id='a', dir='a'), dict(id='b', dir='b')], links=[]))}
    for node in ('a', 'b'):
        files.update({node + '/' + p: c for p, c in source().items()})
    with TestClient(server.create_app(warm_pool=False)) as http:
        result = http.post('/api/project/config', json={'files': files, 'node': 'b'})
        assert result.status_code == 200 and result.json()['id'] == 'b'
        assert policy[-1] == ('report', (files, {}))


@pytest.mark.parametrize('path,payload,status', [
    ('config', {}, 400), ('config', {'files': 3}, 400),
    ('config', {'files': source(), 'node': []}, 400),
    ('config', {'files': source(), 'node': 'missing'}, 404),
    ('config/codegen', {'files': source()}, 400),
    ('config/codegen', {'files': source(), 'node': 'main', 'style': []}, 400),
    ('config/codegen', {'files': source(), 'node': 'missing'}, 404),
    ('clock_tree', {'board': BOARD, 'clock': []}, 400),
    ('clock_tree', {'clock': {}}, 400),
    ('clock_tree', {'board': 'missing', 'clock': {}}, 404),
])
def test_bad_input_has_vietnamese(policy, path, payload, status):
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/' + path, json=payload)
        assert response.status_code == status, response.text
        assert any(ord(c) > 127 for c in response.json()['error'])


@pytest.mark.parametrize('path', ['config', 'config/codegen', 'clock_tree'])
@pytest.mark.parametrize('body', ['[]', 'null', '{broken'])
def test_invalid_body_is_vietnamese(policy, path, body):
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/' + path, content=body, headers={'content-type': 'application/json'})
        assert 400 <= response.status_code < 500
        assert 'không hợp lệ' in response.json()['error']


def test_pin_choices_unknown_and_missing_board(policy):
    with TestClient(server.create_app(warm_pool=False)) as http:
        for query, status in [('', 400), ('?board=missing', 404)]:
            response = http.get('/api/project/pin_choices' + query)
            assert response.status_code == status
            assert any(ord(c) > 127 for c in response.json()['error'])


MESSAGES = [dict(type='gpio_cfg', pin='PA5', mode='out', pull='none', ts=1),
            dict(type='clock', sysclk=180000000, hclk=180000000, pclk1=45000000, pclk2=90000000, ts=2),
            dict(type='pwm_cfg', pin='PC8', timer='TIM3', ch=3, hz=1000., ts=3),
            dict(type='uart_cfg', port='USART2', tx='PA2', rx='PA3', frame='8N1', baud=115200, ts=4),
            dict(type='i2c_cfg', port='I2C1', sda='PB7', scl='PB6', hz=100000, addr=None, local=[], ts=5)]


def test_tracker_pacing_overwrite_stop_reset_and_node_isolation(policy):
    async def scenario():
        events = []
        async def emit(event): events.append((time.monotonic(), event))
        tracker = ConfigTracker(emit)
        tracker.configure(source())
        tracker.begin('main')
        tracker.begin('hardware', emulator=True)
        try:
            for event in MESSAGES:
                tracker.receive('main', event)
                tracker.receive('hardware', event)
            await asyncio.wait_for(asyncio.gather(*list(tracker.tasks.values())), 3)
            measured = tracker.measured()
            assert set(measured) == {'main'}
            assert measured['main']['gpio']['PA5']['mode'] == 'out'
            assert measured['main']['clock']['sysclk'] == 180000000
            assert measured['main']['pwm']['PC8']['hz'] == 1000
            assert measured['main']['uart']['USART2']['baud'] == 115200
            assert measured['main']['i2c']['I2C1']['hz'] == 100000
            assert len(events) == 1
            # Timestamp-only repeats cannot create a new status/report call.
            count = len(policy)
            for event in MESSAGES:
                tracker.receive('main', dict(event, ts=100))
            assert not tracker.tasks and len(policy) == count
            for baud in range(9600, 9650):
                tracker.receive('main', dict(MESSAGES[3], baud=baud))
            await asyncio.wait_for(asyncio.gather(*list(tracker.tasks.values())), 3)
            assert len(events) == 2
            assert events[1][0] - events[0][0] >= .5 - .001
            assert tracker.measured()['main']['uart']['USART2']['baud'] == 9649
            tracker.stop('main')
            before = tracker.measured()
            tracker.receive('main', dict(MESSAGES[3], baud=1))
            assert tracker.measured() == before
            assert tracker.snapshots() == [events[-1][1]]
            tracker.begin('hardware', emulator=True)
            assert tracker.measured() == before
            tracker.begin('main')
            assert tracker.measured() == {} and tracker.snapshots() == []
            tracker.begin('peer')
            tracker.receive('peer', MESSAGES[0])
            tracker.begin('main')
            assert set(tracker.measured()) == {'peer'}
            assert tracker.measured()['peer']['gpio']['PA5']['mode'] == 'out'
        finally:
            await tracker.close()
    asyncio.run(scenario())


def test_unchanged_report_is_suppressed_and_runtime_does_not_block(monkeypatch):
    async def scenario():
        events, ticks = [], []
        async def emit(e): events.append(e)
        def report(files, measured=None):
            with pytest.raises(RuntimeError): asyncio.get_running_loop()
            time.sleep(.05)
            assert ticks, 'Configuration calculation blocked the event loop'
            return dict(nodes=[dict(id='main', pins=[], issues=[])])
        monkeypatch.setattr(projects.runtime(), 'config_report', report, raising=False)
        tracker = ConfigTracker(emit)
        tracker.configure(source())
        tracker.begin('main')
        try:
            tracker.receive('main', MESSAGES[0])
            async def heartbeat():
                for _ in range(5):
                    await asyncio.sleep(.005)
                    ticks.append(1)
            await asyncio.gather(heartbeat(), *list(tracker.tasks.values()))
            assert len(ticks) == 5 and len(events) == 1
            tracker.receive('main', dict(MESSAGES[0], mode='in'))
            await asyncio.gather(*list(tracker.tasks.values()))
            assert len(events) == 1
        finally:
            await tracker.close()
    asyncio.run(scenario())


def test_reset_discards_inflight_report(monkeypatch):
    async def scenario():
        entered, release = threading.Event(), threading.Event()
        events = []
        def report(files, measured=None):
            entered.set()
            assert release.wait(2)
            return dict(nodes=[dict(id='main', pins=[], issues=[])])
        monkeypatch.setattr(projects.runtime(), 'config_report', report, raising=False)
        async def emit(e): events.append(e)
        tracker = ConfigTracker(emit)
        tracker.configure(source())
        tracker.begin('main')
        try:
            tracker.receive('main', MESSAGES[0])
            task = tracker.tasks['main']
            assert await asyncio.to_thread(entered.wait, 2)
            tracker.begin('main')
            release.set()
            await asyncio.gather(task, return_exceptions=True)
            assert events == [] and tracker.snapshots() == [] and tracker.measured() == {}
        finally:
            release.set()
            await tracker.close()
    asyncio.run(scenario())


def fake_compiler(tmp_path, messages=None):
    script = tmp_path / 'config_firmware.py'
    script.write_text('''import json,sys
messages=json.loads(sys.argv[1])
print(json.dumps({'type':'ready'}),flush=True)
for line in sys.stdin:
 e=json.loads(line)
 if e['type']=='sync':
  for message in messages: print(json.dumps(message),flush=True)
 else: print(json.dumps({'type':'echo','event':e}),flush=True)
''', encoding='utf-8')
    return lambda *a, **kw: ScriptProgram([sys.executable, '-u', str(script), json.dumps(MESSAGES if messages is None else messages)])


def test_fake_firmware_http_measurements_ws_forward_and_replay(policy, tmp_path):
    compiler = fake_compiler(tmp_path)
    builds = []
    def build(*args, **kwargs):
        artifact = compiler(*args, **kwargs)
        if builds:
            artifact.command[-1] = '[]'  # Next Run has no configuration yet.
        builds.append(artifact)
        return artifact
    app = server.create_app(compiler=build, warm_pool=False)
    with TestClient(app) as http, http.websocket_connect('/ws') as ws:
        assert ws.receive_json()['type'] == 'status'
        assert app.state.configuration.snapshots() == []
        assert http.post('/api/run', json=dict(files=envelope(source()), board=BOARD)).json()['ok']
        # Collect both ordinary telemetry and reports without assuming order.
        seen, status = set(), None
        for _ in range(60):
            event = ws.receive_json()
            seen.add(event['type'])
            if event['type'] == 'config_status': status = event
            if all(e['type'] in seen for e in MESSAGES) and status and status['report']['measured']['uart']:
                break
        else: pytest.fail('Missing configuration telemetry/status')
        assert status['node'] == 'main'
        report = http.post('/api/project/config', json={'files': source(), 'node': 'main'}).json()
        assert report['measured']['uart']['USART2']['baud'] == 115200
        assert report['clock']['sysclk'] == 180000000
        if status['report'] != report:
            status = receive_until(ws, lambda e: e['type'] == 'config_status' and e['report'] == report)
        assert http.post('/api/stop').json()['ok']
        assert http.get('/api/project/config?node=main').json() == report
        with http.websocket_connect('/ws') as other:
            replay = receive_until(other, lambda e: e['type'] == 'config_status')
            assert replay == status
        assert http.post('/api/run', json=dict(files=envelope(source()), board=BOARD)).json()['ok']
        receive_until(ws, lambda e: e['type'] == 'ready')
        # Browser cannot inject firmware/bridge configuration messages.
        for kind in ('config_status', 'gpio_cfg', 'clock', 'pwm_cfg'):
            assert validate_input(dict(type=kind, pin='PA5', sysclk=1)) is None
            ws.send_json(dict(type=kind, pin='PA5', sysclk=1))
        ws.send_json(dict(type='uart_rx', text='barrier'))
        echo = receive_until(ws, lambda e: e['type'] == 'echo')
        assert echo['event'] == dict(type='uart_rx', text='barrier')
        assert app.state.configuration.measured() == {}
        assert app.state.configuration.snapshots() == []
        with http.websocket_connect('/ws') as other:
            assert other.receive_json()['type'] == 'status'
            # A browser input echoed after connection bounds the replay list.
            other.send_json(dict(type='uart_rx', text='empty replay barrier'))
            replay = []
            def is_echo(event):
                replay.append(event)
                return event['type'] == 'echo'
            echo = receive_until(other, is_echo)
            assert echo['event'] == dict(type='uart_rx', text='empty replay barrier')
            assert not any(event['type'] == 'config_status' for event in replay)


@pytest.mark.parametrize('rx', ['PA3', ''])
def test_fake_firmware_empty_uart_pins_measured_without_changing_links(policy, tmp_path, rx):
    wired = dict(MESSAGES[3])
    unwired = dict(wired, tx='', rx=rx, baud=9600, ts=6)
    files = {'system.json': json.dumps(dict(schema_version=1, nodes=[
        dict(id='main', dir='main'), dict(id='peer', dir='peer')], links=[
        dict(id='uart', a=dict(node='main', pin='PA2'), b=dict(node='peer', pin='PA3')),
        dict(id='gnd', a=dict(node='main', pin='GND'), b=dict(node='peer', pin='GND'))]))}
    for node in ('main', 'peer'):
        files.update({node + '/' + p: c for p, c in source().items()})
    app = server.create_app(compiler=fake_compiler(tmp_path, [wired, unwired]), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect('/ws') as ws:
        for node in ('peer', 'main'):
            result = http.post('/api/run', json=dict(files=envelope(files), board=BOARD, node=node))
            assert result.json()['ok'], result.text
            # The ordinary forwarded event follows both measurement and G2 handling.
            receive_until(ws, lambda e: e.get('node') == node and e['type'] == 'uart_cfg'
                          and e.get('tx') == '' and e.get('baud') == 9600)
        for node in ('main', 'peer'):
            report = http.get('/api/project/config', params={'node': node}).json()
            assert report['measured']['uart']['USART2']['baud'] == 9600
            assert report['measured']['uart']['USART2']['tx'] == ''
            assert report['measured']['uart']['USART2']['rx'] == rx
            # The unwired re-init must not replace the existing wired G2 port.
            assert app.state.link_router.uarts[node]['USART2'] == {
                k: wired[k] for k in ('port', 'tx', 'rx', 'baud', 'frame')}
        link = next(w for w in app.state.link_router.snapshot()['links'] if w['id'] == 'uart')
        assert link['kind'] == 'uart' and link['state'] == 'ok'
        assert link['from'] == dict(node='main', pin='PA2', port='USART2')
        assert link['to'] == dict(node='peer', pin='PA3', port='USART2')
        assert link['baud'] == [115200, 115200]


def test_emulator_static_report_without_measurements_or_409(policy, tmp_path):
    backend = SimpleNamespace(validate=lambda *a, **kw: {'emulator': 'renode'},
                              build=fake_compiler(tmp_path))
    app = server.create_app(emulator_backend=backend, warm_pool=False)
    with TestClient(app) as http, http.websocket_connect('/ws') as ws:
        result = http.post('/api/run', json=dict(files=envelope(source()), board=BOARD, engine='emulator'))
        assert result.status_code == 200 and result.json()['ok'], result.text
        receive_until(ws, lambda e: e['type'] == 'i2c_cfg')
        assert app.state.configuration.measured() == {}
        assert app.state.configuration.snapshots() == []
        result = http.post('/api/project/config', json={'files': source()})
        assert result.status_code == 200 and result.json()['nodes'][0]['measured'] is None


def test_examples_preserve_pinout_even_before_runtime_h2(tmp_path):
    install_manifest(tmp_path)
    from bridge.boards import load_manifest
    board = next(b for b in load_manifest(tmp_path)['boards'] if b['id'] == BOARD)
    folder = tmp_path / 'c-runtime' / board['examples_dir'] / 'h2_test'
    folder.mkdir(parents=True)
    for path, content in source().items():
        (folder / path).write_text(content, encoding='utf-8')
    with TestClient(server.create_app(root=tmp_path, warm_pool=False)) as http:
        example = next(e for e in http.get('/api/examples').json() if e['name'] == 'h2_test/')
        assert {f['path']: f['content'] for f in example['files']} == source()


@pytest.mark.skipif(not RUNTIME_H2, reason='runtime H2 chưa có')
def test_pinout_zip_directory_transport_and_plan():
    files = source()
    archive = io.BytesIO()
    with zipfile.ZipFile(archive, 'w') as output:
        for path, content in files.items(): output.writestr('upload/' + path, content)
    archive.seek(0)
    with zipfile.ZipFile(archive) as uploaded:
        incoming = [dict(path=p, content=uploaded.read(p).decode('utf-8')) for p in uploaded.namelist()]
    kept = projects.normalized_files(incoming)
    assert kept['pinout.json'] == files['pinout.json']
    directory = envelope({'upload/' + p: c for p, c in files.items()})
    assert projects.normalized_files(directory) == kept
    plan = projects.prepare(BOARD, files=incoming)
    assert not any('pinout.json' in str(unit) for unit in plan['units'])


@pytest.mark.skipif(not RUNTIME_H2, reason='runtime H2 chưa có')
def test_native_cubemx_config_status():
    def contains(value, key, expected):
        if isinstance(value, dict):
            return value.get(key) == expected or any(contains(v, key, expected) for v in value.values())
        if isinstance(value, list):
            return any(contains(v, key, expected) for v in value)
        return False
    folder = ROOT / 'c-runtime/examples/nucleo_f446re/05_cubemx_uart_adc_dma'
    files = {p.relative_to(folder).as_posix(): p.read_text(encoding='utf-8')
             for p in folder.rglob('*') if p.is_file()
             and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())}
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http, http.websocket_connect('/ws') as ws:
        result = http.post('/api/run', json=dict(files=envelope(files), board=BOARD))
        assert result.json()['ok'], result.text
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            measured = app.state.configuration.measured().get('main', {})
            snapshots = app.state.configuration.snapshots()
            if (measured.get('clock', {}).get('sysclk') == 180000000
                    and measured.get('uart', {}).get('USART2', {}).get('baud') == 115200
                    and snapshots):
                break
            time.sleep(.02)
        else: pytest.fail('Missing native H2 clock/UART configuration')
        while time.monotonic() < deadline:
            event = ws.receive_json()
            assert event.get('state') != 'error', event
            if event['type'] != 'config_status': continue
            measured = app.state.configuration.measured().get('main', {})
            if measured.get('clock', {}).get('sysclk') == 180000000 and measured.get('uart', {}).get('USART2', {}).get('baud') == 115200:
                if not (contains(event['report'], 'sysclk', 180000000) and contains(event['report'], 'baud', 115200)):
                    continue
                assert event['report']['issues'] == []
                break
        else: pytest.fail('Missing native H2 clock/UART configuration')
        assert http.post('/api/stop').json()['ok']

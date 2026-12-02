"""H1 uses the real runtime model, subprocess telemetry and native examples."""
import asyncio
import json
import sys
import time

import pytest
from fastapi.testclient import TestClient

from bridge import projects, server
from bridge.boards import ROOT
from bridge.power import PowerTracker
from bridge.runner import Runner, validate_input
from bridge.tests.test_server import ScriptProgram, receive_until


def example(battery=False):
    folder = ROOT / 'c-runtime/examples' / ('esp32_arduino/11_h1_battery' if battery else 'nucleo_f446re/10_h1_power_demo')
    return {p.relative_to(folder).as_posix(): p.read_text(encoding='utf-8')
            for p in folder.rglob('*') if p.is_file()
            and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())}


def envelope(files):
    return [dict(path=p, content=c) for p, c in files.items()]


def rails(event):
    return {r['rail']: r for r in event['rails']}


def test_current_peaks_pacing_and_time_weighted_average():
    async def run():
        now = [0.]
        events = []
        async def emit(e): events.append((now[0], e))
        tracker = PowerTracker(emit, lambda: now[0])
        tracker.configure(projects.electrical(example()))
        tracker.begin('main')
        try:
            tracker.receive('main', dict(ma={'mcu': 50, 'servo.0': 650, 'servo.1': 10}))
            await tracker.flush()
            assert rails(events[-1][1])['5V']['ma'] == 710
            assert rails(events[-1][1])['3V3']['ma'] == 50
            assert rails(events[-1][1])['5V']['state'] == 'over'
            now[0] = .1
            tracker.receive('main', dict(ma={'mcu': 50, 'servo.0': 10, 'servo.1': 10}))
            for _ in range(100): await tracker.flush()
            assert len(events) == 1
            now[0] = .2
            await tracker.flush()
            assert rails(events[-1][1])['5V']['state'] == 'peak_over'
            assert rails(events[-1][1])['5V']['peak_ma'] == 710
            assert tracker.measured()['main']['rails']['5V']['avg_ma'] == pytest.approx(390)
            before = tracker.measured()
            for bad in ({'mcu': -1}, {'mcu': float('nan')}, {'mcu': True}, []):
                tracker.receive('main', dict(ma=bad))
            assert tracker.measured() == before
            for i in range(3, 16):
                now[0] = i / 10
                await tracker.flush()
            assert all(b[0] - a[0] >= .2 - 1e-9 for a, b in zip(events, events[1:]))
            tracker.stop('main')
            stopped = tracker.measured()
            now[0] += 100
            assert tracker.measured() == stopped
            tracker.begin('main')
            assert tracker.measured() == {}
        finally:
            await tracker.close()
    asyncio.run(run())


def test_battery_integrates_constant_load_and_run_resets():
    async def run():
        now = [0.]
        async def emit(e): pass
        tracker = PowerTracker(emit, lambda: now[0])
        tracker.configure(projects.electrical(example(True)))
        tracker.begin('main')
        try:
            tracker.receive('main', dict(ma={'mcu': 100, 'leds.0': 4}))
            now[0] = 3600
            first = tracker.snapshot('main')['battery']
            assert first['used_mah'] == pytest.approx(104)
            assert first['avg_ma'] == pytest.approx(104)
            now[0] = 7200
            second = tracker.snapshot('main')['battery']
            assert second['used_mah'] == pytest.approx(208)
            assert second['hours_left'] == pytest.approx(first['hours_left'] - 1)
            tracker.stop('main')
            now[0] += 1000
            assert tracker.snapshot('main')['battery'] == second
            tracker.begin('main')
            tracker.receive('main', dict(ma={'mcu': 100}))
            assert tracker.snapshot('main')['battery']['used_mah'] == 0
            assert tracker.snapshot('main')['battery']['hours_left'] == 16
        finally:
            await tracker.close()
    asyncio.run(run())


def test_link_load_propagates_and_stop_removes_load():
    async def run():
        files = example()
        child = example(True)
        # Keep a real child LED on 3V3 (the original battery example uses a relay).
        child.pop('scene.json', None)
        config = json.loads(child['vhal.json'])
        config['power'] = {'source': 'link'}
        child['vhal.json'] = json.dumps(config)
        files.update({'child/' + p: c for p, c in child.items()})
        link = dict(id='supply', kind='power', a=dict(node='main', pin='5V'), b=dict(node='child', pin='5V'))
        files['system.json'] = json.dumps(dict(schema_version=1, nodes=[dict(id='main', dir=''), dict(id='child', dir='child')], links=[link]))
        info = projects.system(files)
        assert info['ok'], info
        async def emit(e): pass
        tracker = PowerTracker(emit)
        tracker.configure(info['electrical'], info['links'])
        try:
            tracker.begin('main')
            tracker.begin('child')
            tracker.receive('main', dict(ma={'mcu': 50}))
            tracker.receive('child', dict(ma={'mcu': 100, 'leds.0': 4}))
            assert rails(tracker.snapshot('main'))['5V']['ma'] == 154
            tracker.receive('child', dict(ma={'mcu': 100, 'leds.0': 4}))
            assert rails(tracker.snapshot('main'))['5V']['ma'] == 154
            tracker.stop('child')
            assert rails(tracker.snapshot('main'))['5V']['ma'] == 50
        finally:
            await tracker.close()
    asyncio.run(run())


def test_api_real_model_fake_firmware_and_markdown(tmp_path):
    script = tmp_path / 'power_firmware.py'
    script.write_text('''import json,sys
print(json.dumps({'type':'ready'}),flush=True)
for line in sys.stdin:
 e=json.loads(line)
 if e['type']=='sync':print(json.dumps({'type':'power','ma':{'mcu':50,'servo.0':650,'servo.1':10}}),flush=True)
 else:print(json.dumps({'type':'echo','event':e}),flush=True)
''', encoding='utf-8')
    def compiler(*args, **kwargs): return ScriptProgram([sys.executable, '-u', str(script)])
    files = envelope(example())
    app = server.create_app(compiler=compiler, warm_pool=False)
    with TestClient(app) as http, http.websocket_connect('/ws') as ws:
        assert http.post('/api/run', json=dict(files=files, board='nucleo_f446re')).json()['ok']
        event = receive_until(ws, lambda e: e['type'] == 'power_status')
        assert event['node'] == 'main' and rails(event)['5V']['ma'] == 710
        assert http.post('/api/stop').json()['ok']
        report = http.post('/api/project/feasibility', json={'files': files}).json()
        assert report['verdict'] in ('ok', 'risky') and report['items']
        measured = report['electrical']['nodes'][0]['rails'][0]['measured']
        assert measured and measured['peak_ma'] == 710
        md = http.post('/api/project/feasibility?format=md', json={'files': files})
        assert md.status_code == 200
        assert md.headers['content-type'] == 'text/markdown; charset=utf-8'
        assert 'bao_cao_kha_thi.md' in md.headers['content-disposition']
        assert '# Báo cáo khả thi' in md.text
        assert http.post('/api/project/feasibility', json={}).status_code == 400
        analysis = http.post('/api/project/analyze', json={'files': files}).json()
        assert analysis['analysis']['electrical'] == projects.runtime().analyze(example())['electrical']
        assert http.post('/api/project/system', json={'files': files}).json()['system']['electrical'] == projects.system(example())['electrical']
        boards = http.get('/api/boards').json()
        board = next(b for b in boards if b['id'] == 'nucleo_f446re')
        assert board['power'] and all('ft' in pin for pin in board['pins'])
        assert all('elec' in p for p in http.get('/api/parts').json()['parts'])
    for kind in ('power', 'power_status'):
        assert validate_input(dict(type=kind, ma={'mcu': 100})) is None


def test_emulator_has_no_live_measurements():
    async def run():
        events = []
        async def emit(e): events.append(e)
        tracker = PowerTracker(emit)
        tracker.configure(projects.electrical(example()))
        tracker.begin('main', emulator=True)
        try:
            tracker.receive('main', dict(ma={'mcu': 50}))
            await tracker.flush()
            assert events == [] and tracker.measured() == {}
        finally:
            await tracker.close()
    asyncio.run(run())


def test_legacy_generic_board_without_electrical_model():
    async def run():
        events = []
        async def emit(e): events.append(e)
        tracker = PowerTracker(emit)
        files = projects.runtime().files_from_code('generic', 'int main(void) { return 0; }')
        tracker.configure(projects.electrical(files))
        try:
            tracker.begin('main')
            tracker.receive('main', dict(ma={'mcu': 50}))
            await tracker.flush()
            assert events == [] and tracker.measured() == {}
        finally:
            await tracker.close()
    asyncio.run(run())


@pytest.mark.parametrize('battery', [False, True])
def test_native_h1_examples(battery):
    files = envelope(example(battery))
    board = 'esp32_arduino' if battery else 'nucleo_f446re'
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http, http.websocket_connect('/ws') as ws:
        result = http.post('/api/run', json=dict(files=files, board=board))
        assert result.json()['ok'], result.text
        deadline = time.monotonic() + 12
        while time.monotonic() < deadline:
            event = ws.receive_json()
            assert event.get('state') != 'error', event
            if event['type'] == 'power_status':
                if battery:
                    if event['battery']['used_mah'] > 0:
                        assert event['battery']['hours_left'] > 0
                        break
                elif rails(event)['5V']['state'] == 'over':
                    break
        else:
            pytest.fail('Missing native H1 power activity')
        assert http.post('/api/stop').json()['ok']
        report = http.post('/api/project/feasibility', json={'files': files}).json()
        assert report['electrical']['nodes'][0]['rails'][0]['measured']

"""M3 bridge protocol tests; real runtime/toolchain cases are separate below."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from pathlib import Path
import threading
from types import SimpleNamespace

import anyio
import pytest
from fastapi.testclient import TestClient

from bridge import avr, compiler, grade, projects, server
from bridge.boards import ROOT, get_board, load_manifest, list_examples
from bridge.build_cache import runtime_key
from bridge.clients import Client
from bridge.emulator import EmulatorBackend, EngineError
from bridge.links import LinkRouter
from bridge.runner import Runner


BOARDS = ('uno_r3', 'nano_v3', 'mega2560_r3')
LABS = ('lab01_blink', 'lab02_button', 'lab03_adc_pwm')


def payload(status='ok'):
    return dict(status=status, reason='missing tools' if status == 'unavailable' else None,
                tool='avr-gcc test', flash=dict(used=1488, max=32256),
                ram=dict(used=200, max=2048), diagnostics=[dict(file='firmware.ino',
                line=5, col=15, level='warning', code='avr_int16', message='overflow', raw='gcc')],
                ms=42, cached=False, future_field={'preserve': True})


async def eventually(predicate):
    async def poll():
        while not predicate():
            await asyncio.sleep(0.005)
    await asyncio.wait_for(poll(), 3)


@pytest.mark.parametrize('status', ['ok', 'warn', 'error', 'unavailable'])
def test_check_snapshot_envelope_replay_and_unknown_fields(monkeypatch, status):
    result = payload(status)
    received = []
    def backend(board, files, *, timeout, cancel):
        received.append((board, deepcopy(files), timeout, cancel))
        return result
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace(avr_check=backend))
    async def scenario():
        events = []
        async def emit(event):
            events.append(event)
        owner = avr.Checks(emit)
        source = {'firmware.ino': 'void setup() {}'}
        run = owner.start('left', 'uno_r3', source, {'fqbn': 'arduino:avr:uno'})
        assert run.response()['avr_check_state'] == 'pending'
        source['firmware.ino'] = 'changed'
        await run.task
        assert received[0][:2] == ('uno_r3', {'firmware.ino': 'void setup() {}'})
        assert 0 < received[0][2] <= 30
        assert events == owner.snapshots() == [dict(type='avr_check', node='left',
            board='uno_r3', build_id=run.build_id, avr_check=result)]
        assert run.response() == dict(build_id=run.build_id, avr_check=result, avr_check_state='done')
        owner.snapshots()[0]['avr_check']['future_field']['preserve'] = False
        assert run.result['future_field']['preserve'] is True
        owner.invalidate('left', forget=False)
        assert owner.snapshots()[0]['build_id'] == run.build_id  # Stop preserves completed checks.
        await owner.close()
    asyncio.run(scenario())


def test_cancelled_old_worker_cannot_replace_new_result(monkeypatch):
    entered = threading.Event()
    cancelled = threading.Event()
    def backend(board, files, *, timeout, cancel):
        if files['revision'] == 'A':
            entered.set()
            assert cancel.wait(3)
            cancelled.set()
        return payload('error' if files['revision'] == 'A' else 'ok')
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace(avr_check=backend))
    async def scenario():
        events = []
        async def emit(event):
            events.append(event)
        owner = avr.Checks(emit)
        old = owner.start('main', 'uno_r3', {'revision': 'A'}, {})
        await eventually(entered.is_set)
        new = owner.start('main', 'mega2560_r3', {'revision': 'B'}, {})
        await asyncio.gather(old.task, new.task)
        assert cancelled.is_set() and old.build_id != new.build_id
        assert [e['build_id'] for e in events] == [new.build_id]
        assert owner.snapshots()[0]['board'] == 'mega2560_r3'
        await owner.close()
    asyncio.run(scenario())


def test_two_compilers_limit_shutdown_drains_and_cancels_queued(monkeypatch):
    active = 0
    maximum = 0
    lock = threading.Lock()
    def backend(board, files, *, timeout, cancel):
        nonlocal active, maximum
        with lock:
            active += 1
            maximum = max(active, maximum)
        try:
            assert cancel.wait(3)
            return payload()
        finally:
            with lock:
                active -= 1
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace(avr_check=backend))
    async def scenario():
        async def emit(event):
            pytest.fail('Cancelled check was published')
        owner = avr.Checks(emit)
        for node in ('a', 'b', 'c', 'd'):
            owner.start(node, 'uno_r3', {}, {})
        await eventually(lambda: active == 2)
        await owner.close()
        assert active == 0 and maximum == 2 and not owner.tasks
        assert not owner.snapshots()
    asyncio.run(scenario())


def test_pending_stop_forgets_result_and_errors_are_unavailable(monkeypatch):
    def backend(*args, **kwargs):
        raise TimeoutError()
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace(avr_check=backend))
    assert avr.check('uno_r3', {}) == avr.unavailable('timeout')
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace())
    assert avr.check('uno_r3', {})['status'] == 'unavailable'
    async def scenario():
        async def emit(event):
            pytest.fail('Stopped check was published')
        owner = avr.Checks(emit)
        run = owner.start('main', 'uno_r3', {}, {})
        owner.invalidate('main', forget=False)
        await run.task
        assert not owner.snapshots() and not owner.current
        await owner.close()
    asyncio.run(scenario())


def test_check_is_control_event_under_uart_flood():
    client = Client(None)
    event = dict(type='avr_check', node='main', build_id='test', avr_check=payload())
    client.enqueue(event)
    for index in range(2 * client.MAX_PENDING):
        client.enqueue(dict(type='uart_tx', node='main', text=str(index)))
        client.enqueue(dict(type='gpio', node='main', pin=index, val=1))
    assert event in client.pending and not client.overflow


def test_analyze_passes_hint_preserves_runtime_precedence_and_extra_keys(monkeypatch):
    calls = []
    def analyze(files, board_hint=None):
        calls.append(board_hint)
        return dict(board='nano_v3', errors=[], board_conflict={'selected': board_hint})
    policy = SimpleNamespace(analyze=analyze, ProjectError=ValueError,
        plan=lambda board, files: dict(board=board, units=[], ignored=[], warnings=[], wiring={}, libraries=[]))
    monkeypatch.setattr(projects, 'runtime', lambda: policy)
    result = projects.analyze({'firmware.ino': 'x'}, 'uno_r3')
    assert calls == ['uno_r3']
    assert result['analysis']['board'] == result['plan']['board'] == 'nano_v3'
    assert result['analysis']['board_conflict'] == {'selected': 'uno_r3'}


@pytest.fixture
def fake_run(monkeypatch):
    # Synthetic AVR profile: protocol tests run before runtime M3 is installed.
    manifest = deepcopy(load_manifest())
    get_board(manifest, 'generic')['family'] = 'avr'
    monkeypatch.setattr(server, 'load_manifest', lambda root: manifest)
    def prepare(board, code, files, **kwargs):
        return dict(board=board, files=deepcopy(files or {'firmware.c': code}), env={}, wiring={})
    monkeypatch.setattr(server, 'prepare', prepare)
    monkeypatch.setattr(server, 'electrical', lambda files: {'nodes': []})
    async def start(self, command, **kwargs):
        await self.set_status('running', 'test')
    monkeypatch.setattr(Runner, 'start', start)
    def compile(code, **kwargs):
        return SimpleNamespace(command=['unused'], env={}, stderr='', cleanup=lambda: None)
    app = server.create_app(compiler=compile, warm_pool=False)
    return app


def test_run_starts_without_waiting_check_reconnect_and_firmware_spoof(monkeypatch, fake_run):
    async def receive_check(ws):
        with anyio.fail_after(3):
            while True:
                event = await anyio.to_thread.run_sync(ws.receive_json, abandon_on_cancel=True)
                if event['type'] == 'avr_check':
                    return event

    entered, release = threading.Event(), threading.Event()
    def backend(board, files, *, timeout, cancel):
        entered.set()
        while not release.wait(.01):
            if cancel.is_set():
                return avr.unavailable('cancelled')
        return payload('error')
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace(avr_check=backend))
    with TestClient(fake_run) as http:
        result = http.post('/api/run', json={'code': 'int main() {}'}).json()
        assert result['ok'] and result['avr_check_state'] == 'pending'
        assert entered.wait(2) and fake_run.state.runner.state == 'running'
        with http.websocket_connect('/ws') as ws:
            assert ws.receive_json()['type'] == 'status'
            http.portal.call(fake_run.state.runner.broadcast,
                             dict(type='avr_check', build_id='spoof', avr_check=payload()))
            release.set()
            event = http.portal.call(receive_check, ws)
            assert event['type'] == 'avr_check' and event['build_id'] == result['build_id']
            assert event['avr_check'] == payload('error')
        with http.websocket_connect('/ws') as ws:
            assert ws.receive_json()['type'] == 'status'
            assert http.portal.call(receive_check, ws) == event
        http.post('/api/stop')
        assert fake_run.state.avr_checks.snapshots() == [event]


def test_labs_api_preserves_base_and_board_wiring(fake_run):
    _, metadata, _ = grade.load_lab('lab03_adc_pwm')
    with TestClient(fake_run) as http:
        response = http.get('/api/labs')
        assert response.status_code == 200
        lab = next(item for item in response.json() if item['id'] == 'lab03_adc_pwm')
    assert lab['wiring'] == metadata.get('wiring')
    assert lab['wiring_by_board'] == metadata['wiring_by_board']
    for board in BOARDS:
        override = metadata['wiring_by_board'].get(board)
        expected = ({**(metadata.get('wiring') or {}), **override}
                    if override is not None else metadata.get('wiring'))
        assert projects.runtime().lab_wiring(lab, board) == expected


def test_run_native_failure_keeps_check_identity_and_diagnostics(monkeypatch, fake_run):
    # create_app captures its compiler argument; create a second app with failure.
    diagnostic = dict(code='avr_reg_unsupported', file='firmware.ino', line=3, col=1)
    def fail(*args, **kwargs):
        raise compiler.CompilationError('unsupported', diagnostics=[diagnostic])
    monkeypatch.setattr(avr, 'runtime', lambda: SimpleNamespace(avr_check=lambda *a, **k: payload()))
    app = server.create_app(compiler=fail, warm_pool=False)
    with TestClient(app) as http:
        result = http.post('/api/run', json={'code': 'x'}).json()
        assert not result['ok'] and result['diagnostics'] == [diagnostic]
        assert result['build_id'] and result['avr_check_state'] in ('pending', 'done')


def test_non_avr_run_has_no_check(monkeypatch, fake_run):
    monkeypatch.setattr(server, 'load_manifest', load_manifest)
    def forbidden(*args, **kwargs):
        pytest.fail('Non-AVR requested an AVR check')
    monkeypatch.setattr(avr, 'check', forbidden)
    with TestClient(fake_run) as http:
        result = http.post('/api/run', json={'code': 'x'}).json()
        assert result['ok'] and result['avr_check_state'] == 'none'
        assert result['avr_check'] is None and not fake_run.state.avr_checks.current


@pytest.fixture
def parallel_run(monkeypatch):
    nodes = ('main', 'stm32_1', 'esp32_1')
    boards = dict(zip(nodes, ('nucleo_f446re', 'nucleo_l476rg', 'esp32_arduino')))
    directories = {node: '' if node == 'main' else node for node in nodes}
    paths = {node: (directory + '/' if directory else '') + 'firmware.c'
             for node, directory in directories.items()}
    info = dict(ok=True, nodes=[dict(id=node, dir=directories[node]) for node in nodes],
                links=[], errors=[], warnings=[], electrical={'nodes': []})
    control = SimpleNamespace(wait=lambda source: None, built=[])

    def files(revision):
        return [dict(path=paths[node], content=f'{node}:{revision}') for node in nodes]

    def select(source, node):
        raw = {item['path']: item['content'] for item in source}
        return {'firmware.c': raw[paths[node]]}, deepcopy(info)

    def prepare(board, code, source, **kwargs):
        control.wait(source['firmware.c'])
        return dict(files=deepcopy(source), env={}, wiring={})

    def compile(code, **kwargs):
        control.built.append(kwargs['plan']['files']['firmware.c'])
        return SimpleNamespace(command=['unused'], env={}, stderr='', cleanup=lambda: None)

    async def start(self, command, **kwargs):
        await self.set_status('running', 'test')

    # Keep the transport, revision tracking, project signature and runner cleanup
    # real; no compiler tools or firmware processes are needed for this race.
    monkeypatch.setattr(server, 'select_node', select)
    monkeypatch.setattr(server, 'prepare', prepare)
    monkeypatch.setattr(Runner, 'start', start)
    app = server.create_app(compiler=compile, warm_pool=False)
    with TestClient(app) as http:
        def run(node, revision):
            response = http.post('/api/run', json=dict(node=node, board=boards[node], files=files(revision)))
            assert response.status_code == 200, response.text
            return response.json()
        for node in nodes:
            assert run(node, 'old')['ok']
        yield SimpleNamespace(app=app, run=run, nodes=nodes, control=control)


def test_parallel_run_all_preserves_same_project_preparations(parallel_run):
    h = parallel_run
    old_runners = dict(h.app.state.runners)
    barrier = threading.Barrier(3)
    h.control.wait = lambda source: barrier.wait(timeout=5)
    with ThreadPoolExecutor(max_workers=3) as workers:
        pending = [workers.submit(h.run, node, 'new') for node in h.nodes]
        results = [future.result(timeout=10) for future in pending]
    assert all(result['ok'] for result in results), results
    assert set(h.app.state.runners) == set(h.nodes)
    assert all(item.state == 'running' for item in h.app.state.runners.values())
    assert all(old_runners[node] is not h.app.state.runners[node] for node in h.nodes)
    assert all(item.state == 'stopped' for item in old_runners.values())
    assert set(h.control.built) == {f'{node}:{revision}'
                                  for node in h.nodes for revision in ('old', 'new')}


def test_new_project_cancels_other_nodes_old_preparation(parallel_run):
    h = parallel_run
    entered, release = threading.Event(), threading.Event()

    def wait(source):
        if source == 'main:old':
            entered.set()
            assert release.wait(5)

    h.control.wait = wait
    with ThreadPoolExecutor(max_workers=1) as workers:
        pending = workers.submit(h.run, 'main', 'old')
        try:
            assert entered.wait(3)
            assert h.run('esp32_1', 'new')['ok']
        finally:
            release.set()
        result = pending.result(timeout=10)
    assert result == dict(ok=False, error='Run đã được thay bằng yêu cầu mới')
    assert h.control.built.count('main:old') == 1  # Only the seeded Run compiled.
    assert h.app.state.runners['esp32_1'].state == 'running'


def test_emulator_rejected_before_compile_for_run_and_grade(monkeypatch, fake_run):
    manifest = deepcopy(load_manifest())
    get_board(manifest, 'generic')['family'] = 'avr'
    monkeypatch.setattr('bridge.emulator.load_manifest', lambda root: manifest)
    reason = 'AVR chỉ hỗ trợ Mô phỏng nhanh trong M3'
    monkeypatch.setattr(EmulatorBackend, 'engines', lambda self: {
        'generic': dict(available=False, emulator=None, reason=reason, features=[])})
    monkeypatch.setattr(server, 'prepare', lambda *a, **k: pytest.fail('Prepared emulator build'))
    with TestClient(fake_run) as http:
        for endpoint, extra in (('/api/run', {}), ('/api/grade', {'lab': 'lab01_blink'})):
            result = http.post(endpoint, json=dict(board='generic', code='x', engine='emulator', **extra)).json()
            assert not result['ok'] and result['error'] == reason
        assert not fake_run.state.avr_checks.current


def test_uart_activity_serial_monitor_and_g2_use_uart0_only(monkeypatch, fake_run):
    async def sent(*args):
        return True
    monkeypatch.setattr(Runner, 'send', sent)
    monkeypatch.setattr(Runner, 'send_link', sent)
    with TestClient(fake_run) as http:
        with http.websocket_connect('/ws') as ws:
            assert ws.receive_json()['type'] == 'status'
            async def firmware_events():
                emit = fake_run.state.runner.broadcast
                await emit(dict(type='uart_tx', text='raw', raw=True))
                await emit(dict(type='uart_tx', port='UART1', text='other serial'))
                await emit(dict(type='uart_activity', port='UART0', dir='rx'))  # Spoof is ignored.
                await emit(dict(type='uart_tx', text='bytes'))
                await emit(dict(type='status', state='running', message='barrier'))
            http.portal.call(firmware_events)
            observed = []
            while True:
                event = ws.receive_json()
                observed.append(event)
                if event.get('message') == 'barrier':
                    break
            activity = [e for e in observed if e['type'] == 'uart_activity']
            assert activity == [dict(type='uart_activity', node='main', port='UART0', dir='tx')]
            http.portal.call(asyncio.sleep, .055)
            ws.send_json(dict(type='uart_rx', text='serial monitor'))
            assert ws.receive_json() == dict(type='uart_activity', node='main', port='UART0', dir='rx')
            http.portal.call(asyncio.sleep, .055)
            http.portal.call(fake_run.state.link_router.send, 'main', dict(type='link_rx', port='UART1', hex='41'))
            http.portal.call(fake_run.state.link_router.send, 'main', dict(type='link_rx', port='UART0', hex='41'))
            assert ws.receive_json() == dict(type='uart_activity', node='main', port='UART0', dir='rx')


def test_uart0_activity_rate_limit_and_direction():
    async def scenario():
        events = []
        async def emit(event):
            events.append(event)
        activity = avr.UartActivity(emit)
        for _ in range(100):
            await activity.emit('a', 'tx')
        await activity.emit('b', 'rx')
        assert [(e['node'], e['dir'], e['port']) for e in events] == [('a', 'tx', 'UART0'), ('b', 'rx', 'UART0')]
        await asyncio.sleep(.055)
        await activity.emit('a', 'rx')
        assert events[-1]['dir'] == 'rx' and len(events) == 3
    asyncio.run(scenario())


def test_mega_serial1_routes_to_uno_uart0_without_serial_monitor_echo():
    async def scenario():
        delivered, events = [], []
        async def send(node, event):
            delivered.append((node, event))
            return True
        async def emit(event):
            events.append(event)
        router = LinkRouter(send, emit)
        def wire(name, kind, pa, pb):
            return dict(id=name, kind=kind, a=dict(node='mega', pin=pa), b=dict(node='uno', pin=pb))
        try:
            await router.configure(dict(nodes=[], warnings=[], links=[
                wire('tx', 'signal', 'D18', 'D0'), wire('rx', 'signal', 'D19', 'D1'),
                wire('gnd', 'gnd', 'GND', 'GND')]))
            for node, port, tx, rx in (('mega', 'UART1', 'D18', 'D19'), ('uno', 'UART0', 'D1', 'D0')):
                await router.handle(node, dict(type='ready'))
                await router.handle(node, dict(type='uart_cfg', port=port, tx=tx, rx=rx, baud=9600, frame='8N1'))
            await router.handle('mega', dict(type='link_tx', port='UART1', hex='4142'))
            await router.handle('uno', dict(type='link_tx', port='UART0', hex='43'))
            assert delivered == [('uno', dict(type='link_rx', port='UART0', hex='4142')),
                                 ('mega', dict(type='link_rx', port='UART1', hex='43'))]
            assert not any(e['type'] == 'uart_tx' for e in events)
        finally:
            await router.close()
    asyncio.run(scenario())


def test_native_register_diagnostic_locations(tmp_path):
    root = tmp_path / 'project'
    log = f"{root.as_posix()}/firmware.ino:5:3: error: ‘TCCR1A’ was not declared in this scope\n"
    log += 'other.cpp:8:1: error: ‘typo’ was not declared in this scope\n'
    diagnostics = compiler.native_diagnostics(log, root)
    assert len(diagnostics) == 1
    assert diagnostics[0]['file'] == 'firmware.ino'
    assert (diagnostics[0]['line'], diagnostics[0]['col'], diagnostics[0]['symbol']) == (5, 3, 'TCCR1A')


@pytest.mark.parametrize('status', ['ok', 'warn', 'error', 'unavailable'])
def test_grade_checks_once_and_does_not_change_native_score(monkeypatch, status):
    manifest = deepcopy(load_manifest())
    get_board(manifest, 'generic')['family'] = 'avr'
    monkeypatch.setattr(grade, 'load_manifest', lambda root: manifest)
    calls = []
    def check(board, files, **kwargs):
        calls.append(deepcopy(files))
        return payload(status)
    monkeypatch.setattr(grade, 'check_avr', check)
    monkeypatch.setattr(grade, 'prepare', lambda *a, **k: dict(files={'firmware.c': 'source'}, wiring={}))
    monkeypatch.setattr(grade, 'compile_code', lambda *a, **k: SimpleNamespace(
        executable=Path('unused'), env={}, stdout='', stderr='', cleanup=lambda: None))
    monkeypatch.setattr(grade, 'run_test', lambda executable, env, test, timeout, **kwargs:
        dict(name=test['name'], earned=test.get('points', 1)))
    scenario = dict(tests=[dict(name='a', steps=[], points=2), dict(name='b', steps=[], points=3)])
    monkeypatch.setattr(grade, 'validate_scenario', lambda value: value)
    report = grade.grade_code('source', scenario=scenario)
    assert calls == [{'firmware.c': 'source'}]
    assert report['ok'] and report['score'] == report['max_score'] == 5
    assert report['engine'] == 'native' and report['avr_check'] == payload(status)


def test_cache_hash_includes_avr_shim_and_entire_profile(tmp_path):
    shim = tmp_path / 'c-runtime/boards/avr/Arduino.h'
    shim.parent.mkdir(parents=True)
    shim.write_text('first', encoding='utf-8')
    keys = [runtime_key(tmp_path, dict(id=board, family='avr', fqbn=board), {}, [], []) for board in BOARDS]
    assert len(set(keys)) == 3
    shim.write_text('second', encoding='utf-8')
    assert runtime_key(tmp_path, dict(id=BOARDS[0], family='avr', fqbn=BOARDS[0]), {}, [], []) != keys[0]


# Integration tests intentionally require the runtime contract, rather than
# skipping absent boards. Only missing real tools/core may skip real tool work.
@pytest.mark.parametrize('board', BOARDS)
def test_real_manifest_examples_and_engine_reason(board):
    profile = get_board(load_manifest(), board)
    assert profile['family'] == 'avr' and profile['logic_v'] == 5
    assert profile['fqbn'] and profile['specs']['adc_bits'] == 10
    # P4.0 (spec 42.6) them vi du 17_p4_spi_matrix_adc cho uno_r3: dem rieng cac vi du M3
    assert len([e for e in list_examples(ROOT) if e['board'] == board and not e['name'].startswith('17_p4_')]) == 4
    backend = EmulatorBackend()
    assert backend.validate(board, 'native') is None
    info = backend.engines()[board]
    assert info['available'] is False and info['reason']
    with pytest.raises(EngineError, match='') as caught:
        backend.validate(board, 'emulator')
    assert str(caught.value) == info['reason']


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('lab', LABS)
def test_real_avr_lab_solution_native_grade(board, lab):
    directory, metadata, _ = grade.load_lab(lab)
    assert metadata['starters'][board] and metadata['solutions'][board]
    source = (directory / metadata['solutions'][board]).read_text(encoding='utf-8')
    report = grade.grade_code(source, board=board, lab=lab)
    assert report['ok'] and report['score'] == report['max_score'] > 0, report
    assert report['engine'] == 'native' and report['avr_check']['status'] in ('ok', 'warn', 'error', 'unavailable')


@pytest.mark.parametrize('board', BOARDS)
def test_real_check_ram_overflow_and_int16(board):
    policy = projects.runtime()
    files = {'firmware.ino': 'volatile char buf[3000];\nvoid setup() { buf[0]=1; }\nvoid loop() { buf[1]=buf[0]; }\n'}
    result = policy.avr_check(board, files, timeout=30)
    if result['status'] == 'unavailable':
        pytest.skip(result['reason'])
    codes = {d['code'] for d in result['diagnostics']}
    if result['ram'] is not None:
        assert result['ram']['used'] >= 3000, result
        assert ('avr_ram_full' in codes) == (board != 'mega2560_r3'), result
    else:
        assert board != 'mega2560_r3' and result['status'] == 'error' and codes & {'avr_compile', 'avr_ram_full'}, result
    result = policy.avr_check(board, {'firmware.ino': 'void setup() { volatile int x=300*300; (void)x; }\nvoid loop() {}\n'}, timeout=30)
    assert any(d['code'] == 'avr_int16' and d['file'] == 'firmware.ino' and d['line'] == 1
               for d in result['diagnostics']), result


@pytest.mark.parametrize('board', BOARDS)
def test_real_plain_ino_import_keeps_hint_and_fixed_clock(board):
    result = projects.analyze({'firmware.ino': 'void setup() {}\nvoid loop() {}'}, board)
    assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == board
    clock = projects.clock_tree(board, {})
    assert clock['fixed'] is True and clock['sysclk'] == 16000000


@pytest.mark.parametrize('board,fqbn,pio', [
    ('uno_r3', 'arduino:avr:uno', 'uno'),
    ('nano_v3', 'arduino:avr:nano', 'nanoatmega328new'),
    ('mega2560_r3', 'arduino:avr:mega:cpu=atmega2560', 'megaatmega2560')])
def test_real_import_explicit_metadata_beats_hint(board, fqbn, pio):
    sketch = 'void setup() {}\nvoid loop() {}'
    for config in ({'vhal.json': '{"board":"' + board + '"}'},
                   {'sketch.yaml': f'default_fqbn: {fqbn}\n'},
                   {'platformio.ini': f'[env:target]\nplatform = atmelavr\nboard = {pio}\nframework = arduino\n'}):
        result = projects.analyze(dict(config, **{'firmware.ino': sketch}), 'esp32_arduino')
        assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == board, result
        assert all(not u['path'].endswith('sketch.yaml') for u in result['plan']['units'])


@pytest.mark.parametrize('marker', ['#include <avr/io.h>', '/* PORTB */', ''])
def test_real_family_only_import_preserves_avr_hint(marker):
    result = projects.analyze({'firmware.ino': marker + '\nvoid setup() {}\nvoid loop() {}'}, 'mega2560_r3')
    assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == 'mega2560_r3', result


@pytest.mark.parametrize('board', BOARDS)
def test_real_native_unsupported_register_diagnostic(board):
    with pytest.raises(compiler.CompilationError) as caught:
        compiler.compile_code(files={'firmware.ino': 'void setup() { TCCR1A = 0; }\nvoid loop() {}'}, board=board)
    assert any(d['code'] == 'avr_reg_unsupported' and d['file'] == 'firmware.ino' and d['line'] == 1
               for d in caught.value.diagnostics), caught.value


def test_real_nano_analog_only_pins_and_default_wiring():
    for board in BOARDS:
        plan = projects.prepare(board, files={'firmware.ino': 'void setup() {}\nvoid loop() {}'})
        assert plan['wiring']['serial'] == 'UART0'
        assert plan['wiring']['adc'][:2] == ['A0', 'A1']
    wiring = deepcopy(get_board(load_manifest(), 'nano_v3')['wiring'])
    wiring['adc'] = ['A6', 'A7']
    assert projects.check_wiring('nano_v3', wiring)['ok']
    wiring['leds'][0] = 'A6'
    assert not projects.check_wiring('nano_v3', wiring)['ok']


@pytest.mark.parametrize('board', BOARDS)
def test_real_native_adc_keeps_ws_scale_4095(board):
    files = {'firmware.ino': 'void setup() { Serial.begin(9600); }\n'
             'void loop() { Serial.println(analogRead(A0)); delay(20); }\n'}
    plan = projects.prepare(board, files=files)
    artifact = compiler.compile_code(files=files, board=board, plan=plan)
    async def scenario():
        events = []
        async def emit(event):
            events.append(event)
        runner = Runner(emit)
        try:
            await runner.configure_inputs(board, plan['wiring'])
            await runner.start(artifact.command, env=artifact.env)
            await eventually(runner._ready.is_set)
            for value, expected in ((0, 0), (2048, 512), (4095, 1023)):
                events.clear()
                assert await runner.send(dict(type='adc', ch=0, val=value))
                await eventually(lambda: str(expected) in ''.join(e.get('text', '') for e in events
                                 if e.get('type') == 'uart_tx' and not e.get('raw')).splitlines())
        finally:
            await runner.stop()
    try:
        asyncio.run(scenario())
    finally:
        artifact.cleanup()

"""M4: fake transport tests and real runtime/native integration tests."""

import asyncio
from copy import deepcopy
import json
from types import SimpleNamespace

import anyio
from fastapi.testclient import TestClient
import pytest

from bridge import avr, compiler, grade, projects, server
from bridge.boards import ROOT, get_board, list_examples, load_manifest
from bridge.build_cache import runtime_key
from bridge.emulator import EmulatorBackend, EngineError
from bridge.runner import Runner, validate_input
from bridge.tests.conftest import install_manifest


# Contract expectations only; production resolves profiles from the manifest.
BOARDS = {
    'pico_sdk': ('rp2040', 'pico_sdk', 125, 133),
    'pico_arduino': ('rp2040', 'arduino', 133, 133),
    'pico2_sdk': ('rp2350', 'pico_sdk', 150, 150),
    'pico2_arduino': ('rp2350', 'arduino', 150, 150),
}
LABS = ('lab01_blink', 'lab02_button', 'lab03_adc_pwm')
SDK = '#include "pico/stdlib.h"\nint main(void) { stdio_init_all(); while (1) sleep_ms(10); }\n'
INO = 'void setup() {}\nvoid loop() {}\n'


def source(board):
    return {'main.c' if board.endswith('_sdk') else 'firmware.ino':
            SDK if board.endswith('_sdk') else INO,
            'vhal.json': json.dumps({'board': board})}


def envelope(files):
    return [dict(path=path, content=content) for path, content in files.items()]


async def eventually(predicate, timeout=8):
    async def poll():
        while not predicate():
            await asyncio.sleep(.005)
    await asyncio.wait_for(poll(), timeout)


def ws_until(http, ws, predicate):
    async def receive():
        with anyio.fail_after(10):
            while True:
                event = await anyio.to_thread.run_sync(ws.receive_json, abandon_on_cancel=True)
                if predicate(event):
                    return event
    return http.portal.call(receive)


def uart_text(events):
    return ''.join(e.get('text', '') for e in events
                   if e.get('type') == 'uart_tx' and not e.get('raw')).replace('\r\n', '\n')


# Fake protocol tests: no native compiler or emulator process.
@pytest.mark.parametrize('endpoint,method', [('config/codegen', 'config_codegen'),
                                          ('pin_defines', 'pin_defines')])
def test_fake_pico_style_passes_unchanged_and_runtime_errors_surface(monkeypatch, endpoint, method):
    calls = []
    files = source('pico_sdk')
    def generate(raw, node, style=None):
        calls.append((raw, node, style))
        if len(calls) == 2:
            raise ValueError('Lỗi cấu hình từ runtime M4')
        return dict(style=style, snippet='#define LED_PIN 25', future={'keep': True})
    monkeypatch.setattr(projects.runtime(), method, generate)
    with TestClient(server.create_app(warm_pool=False)) as http:
        payload = dict(files=files, node='main', style='pico_sdk')
        response = http.post('/api/project/' + endpoint, json=payload)
        assert response.status_code == 200, response.text
        assert response.json() == dict(style='pico_sdk', snippet='#define LED_PIN 25', future={'keep': True})
        response = http.post('/api/project/' + endpoint, json=payload)
        assert response.status_code == 400 and 'Lỗi cấu hình từ runtime M4' in response.json()['error']
        assert calls == [(files, 'main', 'pico_sdk')] * 2
        payload['style'] = 'unsupported'
        assert http.post('/api/project/' + endpoint, json=payload).status_code == (422 if method == 'pin_defines' else 400)
        assert len(calls) == 2


@pytest.mark.parametrize('board', BOARDS)
def test_fake_engine_reason_rejects_run_and_grade_before_plan_build_spawn(monkeypatch, board):
    reason = 'Lý do riêng từ runtime: Firmware thật thuộc M4b'
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: {
        board: dict(emulator=None, available=False, features=[], reason=reason)}))
    def forbidden(*args, **kwargs):
        pytest.fail('Rejected engine reached planning/build/spawn/AVR check')
    monkeypatch.setattr(server, 'prepare', forbidden)
    monkeypatch.setattr(backend, 'build', forbidden)
    monkeypatch.setattr(Runner, 'start', forbidden)
    monkeypatch.setattr(grade, 'prepare', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    monkeypatch.setattr(avr.Checks, 'start', forbidden)
    with TestClient(server.create_app(compiler=forbidden, emulator_backend=backend, warm_pool=False)) as http:
        for endpoint, extra in [('run', {}), ('grade', {'lab': LABS[0]})]:
            response = http.post('/api/' + endpoint, json=dict(board=board, code='unused', engine='emulator', **extra))
            assert response.json() == dict(ok=False, error=reason)
    with pytest.raises(EngineError) as caught:
        grade.grade_code('unused', board=board, lab=LABS[0], engine='emulator', emulator_backend=backend)
    assert str(caught.value) == reason


def test_fake_manifest_added_profile_is_not_whitelisted(tmp_path):
    install_manifest(tmp_path)
    manifest = load_manifest(tmp_path)
    profile = deepcopy(get_board(manifest, 'pico_sdk'))
    profile.update(id='custom_m4_probe', name='Custom M4', examples_dir='examples/custom_m4_probe')
    manifest['boards'].append(profile)
    (tmp_path / 'c-runtime/boards/boards.json').write_text(json.dumps(manifest), encoding='utf-8')
    info = dict(emulator=None, available=False, features=[], reason='Custom reason M4b')
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: {profile['id']: info}))
    with TestClient(server.create_app(tmp_path, emulator_backend=backend, warm_pool=False)) as http:
        assert next(p for p in http.get('/api/boards').json() if p['id'] == profile['id']) == dict(profile, emulator=info)
    assert backend.validate(profile['id'], 'native') is None
    with pytest.raises(EngineError, match='Custom reason M4b'):
        backend.validate(profile['id'], 'emulator')


@pytest.mark.parametrize('board', BOARDS)
def test_fake_native_run_and_grade_never_request_avr_check(monkeypatch, board):
    def forbidden(*args, **kwargs):
        pytest.fail('Pico invoked avr_check')
    monkeypatch.setattr(avr.Checks, 'start', forbidden)
    monkeypatch.setattr(grade, 'check_avr', forbidden)
    async def start(self, command, **kwargs):
        await self.set_status('running', 'M4 fake')
    monkeypatch.setattr(Runner, 'start', start)
    artifact = SimpleNamespace(command=['unused'], executable='unused', env={}, stdout='', stderr='', cleanup=lambda: None)
    monkeypatch.setattr(grade, 'compile_code', lambda *a, **k: artifact)
    monkeypatch.setattr(grade, 'run_test', lambda executable, env, test, timeout, **kw:
                        dict(name=test['name'], passed=True, earned=test.get('points', 1)))
    with TestClient(server.create_app(compiler=lambda *a, **k: artifact, warm_pool=False)) as http:
        result = http.post('/api/run', json=dict(board=board, files=envelope(source(board)))).json()
        assert result['ok'] and result['avr_check_state'] == 'none' and result['avr_check'] is None
    report = grade.grade_code(files=source(board), board=board,
                              scenario=dict(version=1, tests=[dict(name='fake', steps=[dict(wait=1)], points=2)]))
    assert report['ok'] and report['score'] == report['max_score'] == 2 and 'avr_check' not in report


def test_fake_console_input_preserves_utf8_without_required_port():
    text = 'Tiếng Việt: µ Pico\n'
    assert validate_input(dict(type='uart_rx', text=text)) == dict(type='uart_rx', text=text)


def test_cache_key_separates_chip_framework_defines_and_shim(tmp_path):
    shim = tmp_path / 'c-runtime/boards/rp2/pico/stdlib.h'
    shim.parent.mkdir(parents=True)
    shim.write_text('first', encoding='utf-8')
    manifest = load_manifest()
    profiles = [get_board(manifest, b) for b in BOARDS]
    keys = [runtime_key(tmp_path, p, manifest['build'], [], []) for p in profiles]
    assert len(set(keys)) == 4
    for field, value in [('chip', 'different_chip'), ('framework', 'different_framework'),
                         ('defines', profiles[0]['defines'] + ['M4_CACHE_PROBE'])]:
        changed = deepcopy(profiles[0])
        changed[field] = value
        assert runtime_key(tmp_path, changed, manifest['build'], [], []) != keys[0]
    shim.write_text('second', encoding='utf-8')
    for profile, key in zip(profiles, keys):
        assert runtime_key(tmp_path, profile, manifest['build'], [], []) != key


# Real policy/native tests: real compilers/runners; no skips for absent boards.
def test_real_boards_and_labs_api_preserve_runtime_metadata():
    manifest = load_manifest()
    engines = EmulatorBackend().engines()
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.get('/api/boards')
        assert response.status_code == 200
        assert response.json() == [dict(p, emulator=engines.get(p['id'])) for p in manifest['boards']]
        labs = http.get('/api/labs').json()
        examples = http.get('/api/examples').json()
    for board, (chip, framework, _, maximum) in BOARDS.items():
        p = get_board(manifest, board)
        assert (p['family'], p['chip'], p['framework']) == ('rp2', chip, framework)
        assert p['specs']['adc_bits'] == 12 and p['specs']['clock_mhz'] == maximum
        assert p['specs']['unsimulated'] and p['layout']['castellated'] is True
        assert p['power_rails'] == dict(VBUS='5V', VSYS='5V', **{'3V3': '3V3'}, GND='GND', AGND='GND')
        info = engines[board]
        assert info['emulator'] is None and info['available'] is False and info['features'] == []
        assert 'M4b' in info['reason']
        assert {lab['id'] for lab in labs if board in lab['boards']} == set(LABS)
        assert all(lab['starters'][board].strip() for lab in labs if board in lab['boards'])
        items = [e for e in examples if e['board'] == board and not e['name'].startswith('17_p4_')]  # P4.0 them vi du 17
        assert len(items) == 3 and {e['name'][:2] for e in items} == {'01', '02', '03'}


@pytest.mark.parametrize('files,hint,expected,note', [
    ({'main.c': SDK}, None, 'pico_sdk', 'board_guess'),
    ({'main.c': SDK}, 'pico2_sdk', 'pico2_sdk', None),
    ({'main.c': SDK}, 'pico2_arduino', 'pico2_sdk', 'board_conflict'),
    ({'main.c': SDK, 'CMakeLists.txt': '# set(PICO_BOARD pico2)\npico_sdk_init()\n'}, None, 'pico_sdk', 'board_guess'),
    ({'main.c': SDK, 'CMakeLists.txt': 'set(PICO_BOARD "pico2" CACHE STRING "board")\npico_sdk_init()\n'}, 'pico_sdk', 'pico2_sdk', None),
    ({'main.c': SDK, 'CMakeLists.txt': 'set(PICO_PLATFORM rp2350)\npico_sdk_init()\n'}, None, 'pico2_sdk', None),
    ({'main.c': SDK, 'CMakeLists.txt': 'set(PICO_BOARD pico2)\npico_sdk_init()\n',
      'vhal.json': '{"board":"pico_sdk"}'}, None, 'pico_sdk', 'board_conflict'),
    ({'firmware.ino': INO}, 'pico_arduino', 'pico_arduino', None),
    ({'firmware.ino': INO}, 'pico2_arduino', 'pico2_arduino', None),
    ({'firmware.ino': INO}, 'pico2_sdk', 'pico2_arduino', 'board_conflict'),
    ({'firmware.ino': INO + 'void setup1() {}\nvoid loop1() {}\n'}, None, 'pico_arduino', 'board_guess'),
    ({'firmware.ino': INO, 'sketch.yaml': 'default_fqbn: rp2040:rp2040:rpipico\n'}, 'esp32_arduino', 'pico_arduino', None),
    ({'firmware.ino': INO, 'sketch.yaml': 'default_fqbn: rp2040:rp2040:rpipico2\n'}, None, 'pico2_arduino', None),
    ({'firmware.ino': INO, 'sketch.yaml': 'default_fqbn: rp2040:rp2040:rpipico2\n',
      'vhal.json': '{"board":"pico_arduino"}'}, None, 'pico_arduino', 'board_conflict'),
    ({'firmware.ino': INO}, 'uno_r3', 'uno_r3', None),
    ({'firmware.ino': INO}, 'esp32s3_arduino', 'esp32s3_arduino', None),
    ({'main/main.c': 'void app_main(void) {}\n', 'CMakeLists.txt': 'include($ENV{IDF_PATH}/tools/cmake/project.cmake)\nproject(test)\n'},
     'esp32s3_idf', 'esp32s3_idf', None),
])
def test_real_import_priority_and_notes(files, hint, expected, note):
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/analyze', json=dict(files=files, **({'board': hint} if hint else {})))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == expected, result
    codes = {n['code'] for n in result['analysis']['board_notes']}
    if note:
        assert note in codes
    else:
        assert not codes
    assert not any(u['path'].endswith(('CMakeLists.txt', '.yaml', '.ini')) for u in result['plan']['units'])


@pytest.mark.parametrize('pio,board', [('rpipico', 'pico_arduino'), ('pico', 'pico_arduino'), ('rpipico2', 'pico2_arduino')])
def test_real_platformio_import(pio, board):
    files = {'src/main.cpp': '#include <Arduino.h>\n' + INO,
             'platformio.ini': f'[env:pico]\nplatform = raspberrypi\nboard = {pio}\nframework = arduino\n'}
    result = projects.analyze(files, 'esp32_arduino')
    assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == board, result


def test_real_cmake_usb_console_and_metadata_warnings():
    files = {'main.c': SDK, 'CMakeLists.txt': 'pico_sdk_init()\npico_enable_stdio_usb(t 1)\npico_enable_stdio_uart(t 0)\n'
             'target_compile_definitions(t PRIVATE IGNORED=1)\ntarget_include_directories(t PRIVATE outside)\n'}
    plan = projects.prepare('pico_sdk', files=files)
    assert plan['env']['VHAL_RP2_CONSOLE'] == 'USB'
    assert any('stdio USB' in w for w in plan['warnings'])
    assert 'IGNORED=1' not in plan['defines']
    assert 'outside' not in plan['include_dirs']


@pytest.mark.parametrize('board', BOARDS)
def test_real_clock_range_wiring_and_pin_choices(board):
    _, _, reset, maximum = BOARDS[board]
    with TestClient(server.create_app(warm_pool=False)) as http:
        def clock(value):
            response = http.post('/api/project/clock_tree', json=dict(board=board, clock=value))
            assert response.status_code == 200, response.text
            return response.json()
        tree = clock({})
        assert tree['mode'] == 'range' and tree['fixed'] is False
        assert tree['sysclk'] == reset * 1e6 and tree['max']['sysclk'] == maximum * 1e6
        assert clock({'sysclk_mhz': 48})['sysclk'] == 48e6
        assert any(e['code'] == 'clock_over' for e in clock({'sysclk_mhz': maximum + 1})['errors'])
        choices = http.get('/api/project/pin_choices', params={'board': board}).json()['pins']
        assert any(c['func'] == 'pwm' and c['signal'] == 'PWM7_B' and c['ok'] for c in choices['GP15'])
    for sda, scl, bus in [('GP4', 'GP5', 'I2C0'), ('GP2', 'GP3', 'I2C1')]:
        check = projects.check_wiring(board, {'i2c': dict(sda=sda, scl=scl, lm75=72)})
        assert check['ok'] and check['wiring']['i2c']['bus'] == bus, check
    assert not projects.check_wiring(board, {'leds': ['GP23']})['ok']
    assert not projects.check_wiring(board, {'i2c': dict(sda='GP4', scl='GP7', lm75=72)})['ok']


@pytest.mark.parametrize('board', ['pico_sdk', 'pico2_sdk'])
def test_real_h2_codegen_pico_sdk(board):
    files = source(board)
    files['pinout.json'] = json.dumps(dict(version=1, board=board, pins={
        'GP25': dict(func='gpio_out', label='LED'),
        'GP15': dict(func='pwm', signal='PWM7_B', hz=1000),
        'GP4': dict(func='i2c', signal='I2C0_SDA'), 'GP5': dict(func='i2c', signal='I2C0_SCL')}))
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/config/codegen', json=dict(files=files, node='main', style='pico_sdk'))
    assert response.status_code == 200, response.text
    result = response.json()
    text = '\n'.join(f['content'] for f in result['files'])
    assert result['style'] == 'pico_sdk'
    assert all(token in text for token in ['#define LED_PIN 25', 'gpio_init(LED_PIN)', 'i2c_init(i2c0', 'vhal_board_init();'])


@pytest.mark.parametrize('board', ['pico_sdk', 'pico2_sdk'])
def test_real_h1_pin_defines_pico_sdk(board):
    # Keep this contract test strict: runtime must accept pico_sdk and emit numbers.
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/pin_defines', json=dict(files=source(board), node='main', style='pico_sdk'))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['style'] == 'pico_sdk' and result['lines']
    assert any(line.endswith(' 25') for line in result['lines'])
    assert not any(' GP' in line for line in result['lines'])


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('number', ['01', '02', '03'])
def test_real_all_twelve_examples_native(board, number):
    examples = [e for e in list_examples(ROOT) if e['board'] == board and e['name'].startswith(number + '_')]
    assert len(examples) == 1
    example = examples[0]
    args = {'files': example['files']} if 'files' in example else {'code': example['code']}
    plan = projects.prepare(board, **args)
    artifact = compiler.compile_code(board=board, plan=plan, **args)

    async def run():
        events = []
        async def emit(event):
            events.append(event)
        def console():
            return uart_text(events)
        runner = Runner(emit)
        try:
            await runner.configure_inputs(board, plan['wiring'])
            await runner.start(artifact.command, env=artifact.env)
            await eventually(runner._ready.is_set)
            if number == '01':
                await eventually(lambda: 'tick ' in console())
                # GPIO messages use logical wiring slots: slot zero maps to GP25.
                assert any(e.get('type') == 'gpio' and e.get('pin') == 0 and e.get('val') == 1 for e in events)
                assert any(e.get('type') == 'gpio' and e.get('pin') == 0 and e.get('val') == 0 for e in events)
            elif number == '02':
                for value, expected in [(2048, 2048 if board.endswith('_sdk') else 512),
                                        (4095, 4095 if board.endswith('_sdk') else 1023)]:
                    events.clear()
                    assert await runner.send(dict(type='adc', ch=0, val=value))
                    await eventually(lambda: f'ADC={expected}\n' in console())
                assert any(e.get('type') == 'pwm' and e.get('duty', 0) >= 250 for e in events)
                assert await runner.send(dict(type='btn', id=0, state=1))
                await eventually(lambda: 'LED GP14 ON\n' in console())
                assert any(e.get('type') == 'gpio' and e.get('pin') == 2 and e.get('val') == 1 for e in events)
            else:
                await eventually(lambda: 'LM75: 25.0 C\n' in console())
                assert 'NACK' not in console()
                if board.endswith('_sdk'):
                    await eventually(lambda: 'Chip: 2' in console())
            assert not any('port' in e for e in events if e.get('type') == 'uart_tx' and not e.get('raw'))
        finally:
            await runner.stop()
    try:
        asyncio.run(run())
    finally:
        artifact.cleanup()


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('lab', LABS)
def test_real_all_twelve_lab_solutions_native_full_score(board, lab):
    directory, metadata, _ = grade.load_lab(lab)
    assert metadata['starters'][board] and metadata['solutions'][board]
    code = (directory / metadata['solutions'][board]).read_text(encoding='utf-8')
    report = grade.grade_code(code, board=board, lab=lab, engine='native')
    assert report['ok'] and report['score'] == report['max_score'] > 0, report
    assert report['engine'] == 'native' and 'avr_check' not in report


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('lab', LABS)
def test_real_lab_behavior_mutant_cannot_earn_full_score(board, lab):
    # A compiling program with no GPIO/ADC behavior must fail the scenario.
    report = grade.grade_code(SDK if board.endswith('_sdk') else INO,
                              board=board, lab=lab, engine='native')
    assert report['ok'] and report['score'] < report['max_score'], report
    assert any(not test['passed'] for test in report['tests']), report
    assert 'avr_check' not in report


SDK_ECHO = '''#include "pico/stdlib.h"
#include "hardware/uart.h"
int main(void) {
    char line[256];
    unsigned n = 0;
    stdio_init_all();
    uart_init(uart1, 9600);
    gpio_set_function(8, GPIO_FUNC_UART);
    gpio_set_function(9, GPIO_FUNC_UART);
    uart_puts(uart1, "PHYSICAL_ONLY\\n");
    printf("CONSOLE_READY\\n");
    while (1) {
        int c = getchar_timeout_us(1000);
        if (c >= 0 && n < sizeof(line) - 1) {
            line[n++] = (char)c;
            if (c == '\\n') { line[n] = 0; printf("%s", line); n = 0; }
        }
        sleep_ms(1);
    }
}
'''
ARDUINO_ECHO = '''char line[256];
unsigned n = 0;
void setup() {
    Serial.begin(115200);
    Serial1.begin(9600);
    Serial2.begin(9600);
    Serial1.println("PHYSICAL_ONLY");
    Serial2.println("PHYSICAL_ONLY");
    Serial.println("CONSOLE_READY");
}
void loop() {
    while (Serial.available()) {
        int c = Serial.read();
        if (c >= 0 && n < sizeof(line) - 1) {
            line[n++] = (char)c;
            if (c == '\\n') { line[n] = 0; Serial.print(line); n = 0; }
        }
    }
    delay(1);
}
'''


@pytest.mark.parametrize('board', BOARDS)
def test_real_console_sdk_uart0_and_arduino_usb_tx_rx_over_ws(board):
    files = source(board)
    files['main.c' if board.endswith('_sdk') else 'firmware.ino'] = SDK_ECHO if board.endswith('_sdk') else ARDUINO_ECHO
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                result = http.post('/api/run', json=dict(board=board, files=envelope(files))).json()
                assert result['ok'] and result['avr_check_state'] == 'none', result
                tx = []
                def ready(event):
                    if event.get('type') == 'uart_tx' and not event.get('raw'):
                        tx.append(event)
                    return 'CONSOLE_READY\n' in uart_text(tx)
                ws_until(http, ws, ready)
                assert 'PHYSICAL_ONLY' not in uart_text(tx)
                tx.clear()
                fragments = ['Pico ', 'Tiếng Việt ', 'µ\n']
                for fragment in fragments:
                    ws.send_json(dict(type='uart_rx', text=fragment))
                def echoed(event):
                    if event.get('type') == 'uart_tx' and not event.get('raw'):
                        tx.append(event)
                    return ''.join(fragments) in uart_text(tx)
                ws_until(http, ws, echoed)
                assert all('port' not in e for e in tx)
                assert 'PHYSICAL_ONLY' not in uart_text(tx)
        finally:
            assert http.post('/api/stop').json()['ok']
        assert app.state.runner.process is None


@pytest.mark.parametrize('board', BOARDS)
def test_real_core1_warning_reaches_run_response_and_core1_does_not_execute(board):
    sdk = board.endswith('_sdk')
    code = ('''#include "pico/stdlib.h"
#include "pico/multicore.h"
void core1(void) { printf("FORBIDDEN_CORE1\\n"); }
int main(void) {
    stdio_init_all();
    multicore_launch_core1(core1);
    printf("CORE0_ALIVE pop=%lu\\n", (unsigned long)multicore_fifo_pop_blocking());
    while (1) sleep_ms(10);
}
''' if sdk else '''void setup1() { Serial.println("FORBIDDEN_CORE1"); }
void loop1() { Serial.println("FORBIDDEN_CORE1"); }
void setup() { Serial.begin(115200); Serial.println("CORE0_ALIVE"); }
void loop() { delay(10); }
''')
    plan = projects.prepare(board, code)
    assert any('[rp2_core1_unsupported]' in w and ':' in w for w in plan['warnings'])
    with TestClient(server.create_app(warm_pool=False)) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                result = http.post('/api/run', json=dict(board=board, code=code)).json()
                assert result['ok'] and '[rp2_core1_unsupported]' in result['message'], result
                uart = []
                def alive(event):
                    if event.get('type') == 'uart_tx' and not event.get('raw'):
                        uart.append(event['text'])
                    return 'CORE0_ALIVE' in ''.join(uart)
                ws_until(http, ws, alive)
                assert 'FORBIDDEN_CORE1' not in ''.join(uart)
                if sdk:
                    assert 'pop=0' in ''.join(uart)
        finally:
            assert http.post('/api/stop').json()['ok']


def test_real_native_cache_reuse_keeps_profiles_and_new_user_source_separate(tmp_path, monkeypatch):
    monkeypatch.delenv('VHAL_BUILD_CACHE', raising=False)
    cache = tmp_path / 'm4-cache'
    for board in BOARDS:
        for hit, word in [(False, 'FIRST'), (True, 'SECOND')]:
            code = ('#include "pico/stdlib.h"\nint main(void) { stdio_init_all(); '
                    f'printf("{word}\\n"); while(1) sleep_ms(10); }}\n' if board.endswith('_sdk') else
                    f'void setup() {{ Serial.begin(115200); Serial.println("{word}"); }}\nvoid loop() {{ delay(10); }}\n')
            plan = projects.prepare(board, code)
            artifact = compiler.compile_code(code, board=board, plan=plan, cache_root=cache)
            async def run():
                events = []
                async def emit(event):
                    events.append(event)
                runner = Runner(emit)
                try:
                    await runner.configure_inputs(board, plan['wiring'])
                    await runner.start(artifact.command, env=artifact.env)
                    await eventually(lambda: word + '\n' in uart_text(events))
                    if hit:
                        assert 'FIRST' not in uart_text(events)
                finally:
                    await runner.stop()
            try:
                assert artifact.cache_hit is hit, board
                asyncio.run(run())
            finally:
                artifact.cleanup()


@pytest.mark.parametrize('board', ['pico_arduino', 'pico2_arduino'])
def test_real_usb_console_alone_does_not_claim_uart_pins_or_emit_link(board):
    code = 'void setup() { Serial.begin(115200); Serial.println("USB_ONLY"); }\nvoid loop() { delay(10); }\n'
    plan = projects.prepare(board, code)
    artifact = compiler.compile_code(code, board=board, plan=plan)
    async def run():
        events = []
        async def emit(event):
            events.append(event)
        runner = Runner(emit)
        try:
            await runner.configure_inputs(board, plan['wiring'])
            await runner.start(artifact.command, env=artifact.env)
            await eventually(lambda: 'USB_ONLY\n' in uart_text(events))
            assert not any(e.get('type') == 'uart_cfg' or e.get('type', '').startswith('link_') for e in events)
        finally:
            await runner.stop()
    try:
        asyncio.run(run())
    finally:
        artifact.cleanup()

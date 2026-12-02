"""M5: giao thức fake tách khỏi runtime/native và Renode thật."""
import asyncio
from contextlib import asynccontextmanager
from copy import deepcopy
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import anyio
from fastapi.testclient import TestClient
import pytest

from bridge import compiler, grade, projects, server
from bridge.boards import ROOT, get_board, list_examples, load_manifest
from bridge.build_cache import runtime_key
from bridge.buses import BusRouter, valid_input
from bridge.emulator import EmulatorBackend, EngineError
from bridge.links import LinkRouter, EMULATOR_LINK_ERROR
from bridge.runner import Runner, validate_input
from bridge.tests.conftest import install_manifest


BOARDS = {
    'nucleo_g071rb': ('stm32g0', 'STM32G071xx', 'USART2', True, 64),
    'nucleo_g431rb': ('stm32g4', 'STM32G431xx', 'LPUART1', False, 170),
    'nucleo_g474re': ('stm32g4', 'STM32G474xx', 'LPUART1', False, 170),
}
LABS = ('lab01_blink', 'lab02_button', 'lab03_adc_pwm')
COMMON = ('01_blink.c', '02_button_exti.c', '03_adc_pwm.c', '04_uart_i2c_lm75.c')


def names(board):
    return COMMON + (('05_clock_64mhz.c',) if board == 'nucleo_g071rb' else
                     ('05_clock_170mhz.c',)) + (('06_fdcan_loopback.c',) if board == 'nucleo_g474re' else ())


def example(board, name):
    return next(e for e in list_examples() if e['board'] == board and e['name'] == name)['code']


def source(board, code=None, wiring=None):
    config = dict(board=board)
    if wiring is not None:
        config['wiring'] = wiring
    return {'main.c': code or f'#include "{BOARDS[board][0]}xx_hal.h"\nint main(void) {{ HAL_Init(); while(1) HAL_Delay(10); }}\n',
            'vhal.json': json.dumps(config)}


def uart_text(events):
    return ''.join(e.get('text', '') for e in events if e.get('type') == 'uart_tx'
                   and not e.get('raw')).replace('\r\n', '\n')


async def eventually(predicate, timeout=10):
    async def poll():
        while not predicate():
            await asyncio.sleep(.005)
    await asyncio.wait_for(poll(), timeout)


def ws_until(http, ws, predicate):
    async def receive():
        with anyio.fail_after(12):
            while True:
                event = await anyio.to_thread.run_sync(ws.receive_json, abandon_on_cancel=True)
                if predicate(event):
                    return event
    return http.portal.call(receive)


@asynccontextmanager
async def native(board, code=None, files=None, env=None):
    args = dict(files=files) if files is not None else dict(code=code)
    plan = projects.prepare(board, **args)
    artifact = compiler.compile_code(board=board, plan=plan, **args)
    events = []
    async def emit(event):
        events.append(event)
    runner = Runner(emit)
    try:
        await runner.configure_inputs(board, plan['wiring'])
        await runner.start(artifact.command, env=dict(artifact.env, **(env or {})))
        await eventually(runner._ready.is_set)
        yield runner, events, plan
    finally:
        try:
            await runner.stop()
        finally:
            artifact.cleanup()


# Fake: không gọi compiler / emulator thật.
@pytest.mark.parametrize('board', BOARDS)
def test_fake_engine_metadata_errors_and_runtime_reason(board):
    info = dict(emulator='renode', available=True, features=['virtual_clock', 'btn', 'exti'])
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: {board: info}))
    assert backend.validate(board, 'native') is None
    assert backend.validate(board, 'emulator', grading=True) == info
    with pytest.raises(EngineError, match='Engine không hợp lệ'):
        backend.validate(board, 'renode')
    info.update(available=False, reason='Lý do riêng từ runtime M5')
    with pytest.raises(EngineError, match='Lý do riêng từ runtime M5'):
        backend.validate(board, 'emulator')
    info.pop('reason')
    with pytest.raises(EngineError) as error:
        backend.validate(board, 'emulator')
    assert 'HAL F4' not in str(error.value) and 'ESP32' not in str(error.value)
    info.update(available=True, features=[])
    with pytest.raises(EngineError) as error:
        backend.validate(board, 'emulator', grading=True)
    assert 'đồng hồ ảo' in str(error.value) and 'QEMU' not in str(error.value)
    info['reason'] = 'Runtime chưa cung cấp clock cho board này'
    with pytest.raises(EngineError, match=info['reason']):
        backend.validate(board, 'emulator', grading=True)


def test_fake_added_manifest_profile_is_not_whitelisted(tmp_path):
    install_manifest(tmp_path)
    manifest = load_manifest(tmp_path)
    profile = deepcopy(get_board(manifest, 'nucleo_g431rb'))
    profile.update(id='future_m5_probe', family='future_family', examples_dir='examples/future_m5_probe')
    manifest['boards'].append(profile)
    (tmp_path / 'c-runtime/boards/boards.json').write_text(json.dumps(manifest), encoding='utf-8')
    folder = tmp_path / 'c-runtime' / profile['examples_dir']
    folder.mkdir(parents=True)
    (folder / 'probe.c').write_text('int main(void) {}', encoding='utf-8')
    info = dict(emulator='future_emulator', available=True, features=['virtual_clock'])
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: {profile['id']: info}))
    with TestClient(server.create_app(tmp_path, emulator_backend=backend, warm_pool=False)) as http:
        assert next(p for p in http.get('/api/boards').json() if p['id'] == profile['id']) == dict(profile, emulator=info)
        assert any(e['board'] == profile['id'] and e['name'] == 'probe.c' for e in http.get('/api/examples').json())
    assert backend.validate(profile['id'], 'native') is None
    assert backend.validate(profile['id'], 'emulator', grading=True) == info


@pytest.mark.parametrize('available,features', [(False, []), (True, ['btn'])])
def test_fake_engine_rejection_before_planning_and_build(monkeypatch, available, features):
    board = 'nucleo_g431rb'
    reason = 'M5 runtime reason'
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: {
        board: dict(emulator='renode', available=available, features=features, reason=reason)}))
    def forbidden(*args, **kwargs):
        pytest.fail('Engine bị từ chối vẫn đi đến prepare/build/spawn')
    monkeypatch.setattr(grade, 'prepare', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    monkeypatch.setattr(backend, 'build', forbidden)
    monkeypatch.setattr(Runner, 'start', forbidden)
    with pytest.raises(EngineError, match=reason):
        grade.grade_code('unused', board=board, lab=LABS[0], engine='emulator', emulator_backend=backend)
    if not available:
        monkeypatch.setattr(server, 'prepare', forbidden)
        with TestClient(server.create_app(compiler=forbidden, emulator_backend=backend, warm_pool=False)) as http:
            result = http.post('/api/run', json=dict(board=board, code='unused', engine='emulator'))
            assert result.json() == dict(ok=False, error=reason)


def can_wires(left='can.0', right='can.0'):
    return [dict(id=role, kind='can', a=dict(node='a', part=left, pin=role),
                 b=dict(node='b', part=right, pin=role)) for role in ('CANH', 'CANL')]


def test_fake_fdcan_slots_env_cfg_rx_snapshot_logs_and_restart():
    async def run():
        sent, published = [], []
        async def send(node, event):
            sent.append((node, event))
            return True
        async def broadcast(event):
            published.append(event)
        bus = BusRouter(send, broadcast, lambda: None)
        try:
            # FDCAN3 is slot zero; FDCAN1 is slot one despite env ordering.
            bus.set_wiring('a', {'can': [dict(tx='PA15', rx='PA8'), dict(tx='PA12', rx='PA11')]})
            bus.set_wiring('b', {'can': [dict(tx='PB13', rx='PB12')]})
            system = dict(nodes=[dict(id='a', env={'VHAL_LINK_CAN': 'FDCAN1:PA12:PA11;FDCAN3:PA15:PA8'}),
                                 dict(id='b', env={'VHAL_LINK_CAN': 'FDCAN2:PB13:PB12'})],
                          links=can_wires())
            await bus.configure(system)
            for node, port, tx, rx in [('a', 'FDCAN1', 'PA12', 'PA11'), ('a', 'FDCAN3', 'PA15', 'PA8'),
                                       ('b', 'FDCAN2', 'PB13', 'PB12')]:
                await bus.handle(node, dict(type='can_cfg', port=port, tx=tx, rx=rx, bitrate=500000, mode='normal'))
                await bus.handle(node, dict(type='ready'))
            assert bus.endpoint('can', ('a', 'FDCAN3'), 'CANH') == ('a', 'can.0', 'CANH')
            assert bus.endpoint('can', ('a', 'FDCAN1'), 'CANH') == ('a', 'can.1', 'CANH')
            frame = dict(type='can_tx', port='FDCAN3', id=0x123, ext=False, rtr=False, dlc=2, hex='abcd')
            await bus.handle('a', frame)
            assert sent == [('b', dict(frame, type='can_rx', port='FDCAN2'))]
            assert valid_input(sent[0][1]) == sent[0][1]
            assert validate_input(sent[0][1]) is None  # Browser cannot inject bus frames.
            await eventually(lambda: any(e['type'] == 'bus_log' for e in published))
            log = next(e for e in published if e['type'] == 'bus_log')['items'][0]
            assert log['from'] == 'a' and log['to'] == ['b'] and log['hex'] == 'abcd'
            assert any(g['members'] == {('a', 'FDCAN3'), ('b', 'FDCAN2')} and g['stat']['frames'] == 1 for g in bus.groups)
            # A changed pin pair cannot silently inherit can.0 by port order.
            await bus.handle('a', dict(type='can_cfg', port='FDCAN3', tx='PB4', rx='PB3', bitrate=500000, mode='normal'))
            assert bus.endpoint('can', ('a', 'FDCAN3'), 'CANH') is None
            sent.clear()
            await bus.handle('a', frame)
            assert not any(n == 'b' for n, e in sent)
            await bus.begin('a')
            assert bus.endpoint('can', ('a', 'FDCAN3'), 'CANH') == ('a', 'can.0', 'CANH')
            await bus.handle('a', dict(type='ready'))
            await bus.handle('a', dict(type='can_cfg', port='FDCAN3', tx='PA15', rx='PA8', bitrate=500000, mode='normal'))
            sent.clear()
            await bus.handle('a', frame)
            assert ('b', dict(frame, type='can_rx', port='FDCAN2')) in sent
        finally:
            await bus.close()
    asyncio.run(run())


@pytest.mark.parametrize('peer', ['FDCAN1', 'FDCAN2', 'FDCAN3', 'CAN1', 'TWAI'])
def test_fake_fdcan_interop_classic_extended_remote_and_bus_errors(peer):
    async def run():
        sent = []
        async def send(node, event):
            sent.append((node, event))
            return True
        async def broadcast(event):
            pass
        bus = BusRouter(send, broadcast, lambda: None)
        cfg_a = dict(type='can_cfg', port='FDCAN3', tx='TX', rx='RX', bitrate=500000, mode='normal')
        cfg_b = dict(cfg_a, port=peer)
        frame = dict(type='can_tx', port='FDCAN3', id=0x1abcde, ext=True, rtr=False, dlc=8, hex='0011223344556677')
        try:
            for node in ('a', 'b'):
                bus.set_wiring(node, {'can': [dict(tx='TX', rx='RX')]})
            await bus.configure(dict(links=can_wires()))
            await bus.handle('a', cfg_a)
            await bus.handle('b', cfg_b)
            for node in ('a', 'b'):
                await bus.handle(node, dict(type='ready'))
            for event in (frame, dict(frame, rtr=True, hex='')):
                sent.clear()
                await bus.handle('a', event)
                assert sent == [('b', dict(event, type='can_rx', port=peer))]
                sent.clear()
                await bus.handle('b', dict(event, port=peer))
                assert sent == [('a', dict(event, type='can_rx'))]
            await bus.handle('b', dict(cfg_b, bitrate=250000))
            assert any(g['state'] == 'bitrate_mismatch' for g in bus.groups)
            sent.clear()
            await bus.handle('a', frame)
            assert not any(n == 'b' for n, e in sent)
            await bus.handle('b', dict(cfg_b, mode='silent'))
            sent.clear()
            await bus.handle('a', frame)
            assert ('b', dict(frame, type='can_rx', port=peer)) in sent
            assert ('a', dict(type='can_err', port='FDCAN3', what='no_ack')) in sent
            # This is bridge routing status; runtime owns FDCAN error handling.
            await bus.configure(dict(links=can_wires()[:1]))
            assert all(g['state'] == 'incomplete' for g in bus.groups)
            sent.clear()
            await bus.handle('a', frame)
            assert not any(n == 'b' for n, e in sent)
        finally:
            await bus.close()
    asyncio.run(run())


def test_real_cache_profiles_defines_and_shared_shim_headers_are_isolated(tmp_path):
    directory = tmp_path / 'c-runtime'
    directory.mkdir()
    header = directory / 'stm32_shared.h'
    header.write_text('/* first */', encoding='utf-8')
    manifest = load_manifest()
    profiles = [get_board(manifest, b) for b in BOARDS]
    keys = [runtime_key(tmp_path, p, manifest['build'], [], []) for p in profiles]
    assert len(set(keys)) == 3
    changed = deepcopy(profiles[0])
    changed['defines'] = changed['defines'] + ['M5_CACHE_PROBE']
    assert runtime_key(tmp_path, changed, manifest['build'], [], []) != keys[0]
    header.write_text('/* changed G0/G4 shim */', encoding='utf-8')
    assert all(runtime_key(tmp_path, p, manifest['build'], [], []) != key for p, key in zip(profiles, keys))


# Runtime thật: không bỏ qua khi thiếu profile / ví dụ / lab M5.
@pytest.mark.parametrize('board', BOARDS)
def test_real_manifest_boards_examples_labs_and_engines(board):
    manifest = load_manifest()
    profile = get_board(manifest, board)
    family, define, serial, active_low, maximum = BOARDS[board]
    assert sum(p['id'] == board for p in manifest['boards']) == 1
    assert profile['family'] == family and profile['lang'] == 'c'
    assert {define, 'USE_HAL_DRIVER', 'VHAL_BOARD_' + board.upper()} <= set(profile['defines'])
    assert profile['specs']['clock_mhz'] == maximum and profile['specs']['adc_bits'] == 12
    assert profile['specs']['unsimulated'] and profile['layout']['model'] == 'nucleo64'
    assert profile['wiring']['serial'] == serial and serial in profile['uarts']
    assert profile['wiring']['buttons'][0] == dict(pin='PC13', active_low=active_low)
    assert profile['buttons'][0]['default_active_low'] is active_low
    assert set(profile['cans']) == (set() if family == 'stm32g0' else
                                  {'FDCAN1'} if board == 'nucleo_g431rb' else {'FDCAN1', 'FDCAN2', 'FDCAN3'})
    engines = EmulatorBackend().engines()
    info = engines[board]
    assert info['emulator'] == 'renode'
    assert {'virtual_clock', 'btn', 'exti', 'adc', 'i2c', 'ds18b20'} <= set(info['features'])
    assert not {'ws2812', 'can'} & set(info['features'])
    with TestClient(server.create_app(warm_pool=False)) as http:
        assert next(p for p in http.get('/api/boards').json() if p['id'] == board) == dict(profile, emulator=info)
        examples = [e for e in http.get('/api/examples').json() if e['board'] == board]
        assert {e['name'] for e in examples} == set(names(board))
        assert len(examples) == len(names(board)) and all(e['code'].strip() for e in examples)
        labs = [l for l in http.get('/api/labs').json() if board in l['boards']]
        assert {l['id'] for l in labs} == set(LABS)
        assert all(l['starters'][board].strip() for l in labs)


@pytest.mark.parametrize('board', BOARDS)
def test_real_lab04_rejected_before_compile(monkeypatch, board):
    def forbidden(*a, **kw):
        pytest.fail('Lab04 không hỗ trợ board M5 vẫn đến prepare/compile')
    monkeypatch.setattr(grade, 'prepare', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    code = source(board)['main.c']
    with pytest.raises(ValueError, match='không thuộc lab'):
        grade.grade_code(code, board=board, lab='lab04_uart_cmd')
    with TestClient(server.create_app(compiler=forbidden, warm_pool=False)) as http:
        response = http.post('/api/grade', json=dict(code=code, board=board, lab='lab04_uart_cmd'))
        assert response.status_code == 200 and response.json()['ok'] is False
        assert 'không thuộc lab' in response.json()['error']


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('lab', LABS)
def test_real_native_lab_solutions_and_behavior_mutants(board, lab):
    directory, metadata, _ = grade.load_lab(lab)
    code = (directory / metadata['solutions'][board]).read_text(encoding='utf-8')
    report = grade.grade_code(code, board=board, lab=lab, engine='native')
    assert report['ok'] and report['score'] == report['max_score'] > 0, report
    assert 'avr_check' not in report
    mutant = grade.grade_code(source(board)['main.c'], board=board, lab=lab, engine='native')
    assert mutant['ok'] and mutant['score'] < mutant['max_score'], mutant
    assert any(not t['passed'] for t in mutant['tests'])


@pytest.mark.parametrize('board,name', [(b, n) for b in BOARDS for n in names(b)])
def test_real_all_sixteen_examples_native(board, name):
    async def run():
        async with native(board, example(board, name)) as (runner, events, plan):
            text = lambda: uart_text(events)
            if name.startswith('01'):
                await eventually(lambda: 'LED ON' in text() and 'LED OFF' in text())
                assert {e['val'] for e in events if e.get('type') == 'gpio' and e.get('pin') == 0} == {0, 1}
            elif name.startswith('02'):
                await eventually(lambda: '02_button_exti:' in text())
                for count in (1, 2):
                    assert await runner.send(dict(type='btn', id=0, state=1))
                    await eventually(lambda: f'PRESS {count} LED=' in text())
                    await asyncio.sleep(.05)
                    assert f'PRESS {count + 1} LED=' not in text()
                    assert await runner.send(dict(type='btn', id=0, state=0))
                    await asyncio.sleep(.05)
                    assert f'PRESS {count + 1} LED=' not in text()
                assert 'PRESS 1 LED=ON' in text() and 'PRESS 2 LED=OFF' in text()
            elif name.startswith('03'):
                for value in (0, 2048, 4095):
                    assert await runner.send(dict(type='adc', ch=0, val=value))
                    await eventually(lambda: f'ADC={value} DUTY={value * 1000 // 4096}' in text())
                assert any(e.get('type') == 'pwm' and e.get('duty', 0) >= 250 for e in events)
            elif name.startswith('04'):
                await eventually(lambda: 'T=25.0' in text())
                assert await runner.send(dict(type='temp', val=35000))
                await eventually(lambda: 'T=35.0' in text())
                assert any(e.get('type') == 'gpio' and e.get('pin') == 0 and e.get('val') == 1 for e in events)
            elif name.startswith('05'):
                await eventually(lambda: f'SYSCLK={BOARDS[board][4] * 1000000}' in text())
            else:
                await eventually(lambda: 'RX id=0x123 len=8' in text())
            assert plan['wiring']['serial'] == BOARDS[board][2]
    asyncio.run(run())


@pytest.mark.parametrize('board', BOARDS)
def test_real_button_physical_polarity_and_g0_both_exti_edges(board):
    family, _, _, active_low, _ = BOARDS[board]
    callbacks = ('''void HAL_GPIO_EXTI_Rising_Callback(uint16_t p) { printf("EDGE=RISE\\n"); }
void HAL_GPIO_EXTI_Falling_Callback(uint16_t p) { printf("EDGE=FALL\\n"); }
''' if active_low else 'void HAL_GPIO_EXTI_Callback(uint16_t p) { printf("EDGE=ANY\\n"); }\n')
    code = f'''#include "{family}xx_hal.h"
#include <stdio.h>
UART_HandleTypeDef monitor;
int __io_putchar(int c) {{ HAL_UART_Transmit(&monitor,(uint8_t*)&c,1,100); return c; }}
{callbacks}
int main(void) {{
 HAL_Init(); GPIO_InitTypeDef g = {{0}};
 monitor.Instance={BOARDS[board][2]}; monitor.Init.BaudRate=115200; monitor.Init.Mode=UART_MODE_TX_RX;
 HAL_UART_Init(&monitor);
 g.Pin=GPIO_PIN_13; g.Mode=GPIO_MODE_IT_RISING_FALLING; g.Pull=GPIO_NOPULL;
 HAL_GPIO_Init(GPIOC,&g);
 HAL_NVIC_EnableIRQ({'EXTI4_15_IRQn' if active_low else 'EXTI15_10_IRQn'});
 printf("BUTTON_READY\\n");
 int old=-1;
 while(1) {{ int v=HAL_GPIO_ReadPin(GPIOC,GPIO_PIN_13);
  if(v!=old) {{printf("LEVEL=%d\\n",v);old=v;}} HAL_Delay(1);
 }}
}}
'''
    async def run():
        async with native(board, code) as (runner, events, _):
            await eventually(lambda: 'BUTTON_READY' in uart_text(events))
            await eventually(lambda: f'LEVEL={int(active_low)}' in uart_text(events))
            for state in (1, 0):
                events.clear()
                assert await runner.send(dict(type='btn', id=0, state=state))
                level = (1 - state) if active_low else state
                await eventually(lambda: f'LEVEL={level}' in uart_text(events))
                if active_low and state == 1:
                    await eventually(lambda: 'EDGE=FALL' in uart_text(events))
            if active_low:
                await eventually(lambda: 'EDGE=RISE' in uart_text(events))
    asyncio.run(run())


@pytest.mark.parametrize('board', BOARDS)
def test_real_console_priority_and_ws_tx_rx(board):
    family, _, port, _, _ = BOARDS[board]
    code = f'''#include "{family}xx_hal.h"
UART_HandleTypeDef console, other;
int main(void) {{
 HAL_Init();
 console.Instance={port}; console.Init.BaudRate=115200; console.Init.Mode=UART_MODE_TX_RX;
 other.Instance=USART1; other.Init.BaudRate=9600; other.Init.Mode=UART_MODE_TX_RX;
 HAL_UART_Init(&console); HAL_UART_Init(&other);
 HAL_UART_Transmit(&other,(uint8_t*)"PHYSICAL_ONLY\\n",14,100);
 HAL_UART_Transmit(&console,(uint8_t*)"CONSOLE_READY\\n",14,100);
 while(1) {{ uint8_t c;
  if(HAL_UART_Receive(&console,&c,1,10)==HAL_OK) HAL_UART_Transmit(&console,&c,1,100);
  HAL_Delay(1);
 }}
}}
'''
    # Zero, one secondary UART, and two UARTs cannot displace profile defaults.
    for body in ('', 'UART_HandleTypeDef h; h.Instance=USART1; HAL_UART_Init(&h);',
                 'UART_HandleTypeDef h,k; h.Instance=USART1; k.Instance=USART2; HAL_UART_Init(&h); HAL_UART_Init(&k);'):
        plan = projects.prepare(board, f'#include "{family}xx_hal.h"\nint main(void) {{ HAL_Init(); {body} while(1) HAL_Delay(1); }}')
        assert plan['wiring']['serial'] == port
        serial_settings = [s for s in plan['env']['VHAL_WIRING'].split(';') if s.startswith('ser=')]
        assert serial_settings == ([] if port == 'USART2' else ['ser=6'])
    explicit = projects.prepare(board, files=source(board, code, {'serial': 'USART1'}))
    assert explicit['wiring']['serial'] == 'USART1' and 'ser=1' in explicit['env']['VHAL_WIRING'].split(';')
    with pytest.raises(ValueError, match='serial'):
        projects.prepare(board, files=source(board, code, {'serial': 'INVALID'}))
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                result = http.post('/api/run', json=dict(board=board, code=code)).json()
                assert result['ok'], result
                events = []
                def ready(e):
                    events.append(e)
                    return 'CONSOLE_READY\n' in uart_text(events)
                ws_until(http, ws, ready)
                assert 'PHYSICAL_ONLY' not in uart_text(events)
                fragments = ['G0/G4 ', 'Tiếng Việt ', 'µ\n']
                for fragment in fragments:
                    ws.send_json(dict(type='uart_rx', text=fragment))
                def echoed(e):
                    events.append(e)
                    return ''.join(fragments) in uart_text(events)
                ws_until(http, ws, echoed)
                assert all('port' not in e for e in events if e.get('type') == 'uart_tx' and not e.get('raw'))
                assert 'PHYSICAL_ONLY' not in uart_text(events)
                config = http.get('/api/project/config').json()
                node = next(n for n in config['nodes'] if n['id'] == 'main')
                assert any(p['name'] == port and p.get('measured') for p in node['periph'])
                def measured(e):
                    return (e.get('type') == 'config_status' and e.get('node') == 'main'
                            and any(p['name'] == port and p.get('measured')
                                    for p in e['report']['periph']))
                if not any(measured(e) for e in events):
                    ws_until(http, ws, measured)
                with http.websocket_connect('/ws') as replay:
                    ws_until(http, replay, measured)
        finally:
            assert http.post('/api/stop').json()['ok']
        assert app.state.runner.process is None


@pytest.mark.parametrize('files,expected,note', [
    ({'main.c': '#include "stm32g0xx_hal.h"\nint main(void){HAL_Init();}',
      'test.ioc': 'Mcu.Name=STM32G071RBTx\n'}, 'nucleo_g071rb', None),
    ({'main.c': '#include "stm32g4xx_hal.h"\nint main(void){HAL_Init();}',
      'test.ioc': 'Mcu.Name=STM32G431RBTx\n'}, 'nucleo_g431rb', None),
    ({'main.c': '#include "stm32g4xx_hal.h"\nint main(void){HAL_Init();}',
      'test.ioc': 'Mcu.Name=STM32G474RETx\n'}, 'nucleo_g474re', None),
    ({'main.c': '#include "stm32g0xx_hal.h"\nint main(void){HAL_Init();}'}, 'nucleo_g071rb', None),
    ({'main.c': '#include "stm32g4xx_hal.h"\nint main(void){HAL_Init();}'}, 'nucleo_g431rb', 'board_guess'),
    ({'main.c': '#include "stm32g4xx_hal.h"\nint main(void){HAL_Init(); (void)FDCAN2;}'}, 'nucleo_g474re', None),
    ({'main.c': '#include "stm32g4xx_hal.h"\nint main(void){HAL_Init(); (void)FDCAN3;}'}, 'nucleo_g474re', None),
    ({'main.c': '#include "stm32g4xx_hal.h"\n/* STM32G474 */\nint main(void){HAL_Init();}'}, 'nucleo_g474re', None),
    ({'main.c': '#include "stm32g4xx_hal.h"\nint main(void){HAL_Init();}',
      'test.ioc': 'Mcu.Name=STM32G474RETx\n', 'vhal.json': '{"board":"nucleo_g431rb"}'},
     'nucleo_g431rb', 'board_conflict'),
])
def test_real_import_ioc_headers_and_config_conflict(files, expected, note):
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/analyze', json=dict(files=files))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == expected, result
    if note:
        assert note in {n['code'] for n in result['analysis']['board_notes']}


def pll(mhz, boost=False):
    # G4 HSI16 /4 *N /2; G0 uses its own explicit preset below.
    return dict(source='pll', pll_src='hsi', m=4, n=mhz // 2, p=2,
                ahb=1, apb1=1, apb2=1, boost=boost)


@pytest.mark.parametrize('board', BOARDS)
def test_real_h2_reset_boost_overclock_and_codegen_compiles(board):
    g0 = board == 'nucleo_g071rb'
    with TestClient(server.create_app(warm_pool=False)) as http:
        def tree(clock):
            response = http.post('/api/project/clock_tree', json=dict(board=board, clock=clock))
            assert response.status_code == 200, response.text
            return response.json()
        reset = tree({})
        assert reset['chip'] == ('g0' if g0 else 'g4') and reset['reset_mhz'] == 16
        assert reset['sysclk'] == 16000000
        if g0:
            assert reset['pclk2'] is None and reset['timclk2'] is None
            clock = dict(source='pll', pll_src='hsi', m=1, n=8, p=2, ahb=1, apb1=1)
            assert tree(clock)['sysclk'] == 64000000
            over = dict(clock, n=10)
        else:
            clock = pll(170)
            assert tree(clock)['sysclk'] == 170000000
            assert any(e['code'] == 'clock_boost' and e['level'] == 'error' for e in tree(clock)['errors'])
            assert not any(e['code'] == 'clock_boost' for e in tree(pll(150))['errors'])
            assert not any(e['code'] == 'clock_boost' for e in tree(pll(170, True))['errors'])
            short = tree({'sysclk_mhz': 170})
            assert short['config']['boost'] is True and short['sysclk'] == 170000000
            over = pll(180)
        assert any(e['code'] == 'clock_over' for e in tree(over)['errors'])
        files = source(board)
        files['pinout.json'] = json.dumps(dict(version=1, board=board, clock=clock,
                                               pins={'PA5': dict(func='gpio_out', label='LED')}))
        report = http.post('/api/project/config', json=dict(files=files)).json()
        if not g0:
            assert any(i['code'] == 'clock_boost' and i['from'] == 'config' and i['level'] == 'error'
                       for i in report['issues']), report
        response = http.post('/api/project/config/codegen', json=dict(files=files, node='main', style='hal'))
        assert response.status_code == 200, response.text
        generated = {f['path']: f['content'] for f in response.json()['files']}
        assert any(p.endswith(BOARDS[board][0] + 'xx_hal_msp.c') for p in generated)
        text = '\n'.join(generated.values())
        assert ('FLASH_LATENCY_2' if g0 else 'FLASH_LATENCY_4') in text
        assert ('HSIDiv' if g0 else 'PWR_REGULATOR_VOLTAGE_SCALE1_BOOST') in text
        generated['vhal.json'] = files['vhal.json']
        artifact = compiler.compile_code(board=board, files=generated)
        artifact.cleanup()
        if not g0:
            code = example(board, '05_clock_170mhz.c').replace('PWR_REGULATOR_VOLTAGE_SCALE1_BOOST', 'PWR_REGULATOR_VOLTAGE_SCALE1')
            report = http.post('/api/project/config', json=dict(files=source(board, code))).json()
            assert any(i['code'] == 'clock_boost' and i['from'] == 'code' and i['level'] == 'error'
                       for i in report['issues']), report
            try:
                result = http.post('/api/run', json=dict(board=board, code=code))
                assert result.status_code == 200 and result.json()['ok'], result.text
            finally:
                http.post('/api/stop')


def test_real_fdcan_wiring_limits_controller_pairs_and_g071_rejection():
    xcvr = lambda tx, rx: dict(tx=tx, rx=rx, chip='sn65hvd230')
    # Disable unrelated default peripherals occupying FDCAN pins.
    wiring = dict(leds=[], servo=[], rgb=False, hcsr04=False, buzzer=False,
                  can=[xcvr('PA15', 'PA8'), xcvr('PB13', 'PB12')])
    result = projects.check_wiring('nucleo_g474re', wiring)
    assert result['ok'], result
    assert [c['port'] for c in result['wiring']['can']] == ['FDCAN3', 'FDCAN2']
    for slots in ([xcvr('PA12', 'PB12')],
                  [xcvr('PA12', 'PA11'), xcvr('PB9', 'PB8')],
                  [xcvr('PA12', 'PA11'), xcvr('PB13', 'PB12'), xcvr('PA15', 'PA8')]):
        assert not projects.check_wiring('nucleo_g474re', dict(wiring, can=slots))['ok']
    assert projects.slot_limit('can') == 2
    result = projects.check_wiring('nucleo_g071rb', dict(wiring, can=[xcvr('PA12', 'PA11')]))
    assert not result['ok'] and 'không có bộ CAN' in json.dumps(result, ensure_ascii=False)


@pytest.mark.parametrize('board,peripheral', [('nucleo_g071rb', 'FDCAN1'), ('nucleo_g431rb', 'FDCAN2')])
def test_real_unsupported_peripheral_compile_and_run_fail(board, peripheral):
    code = f'#include "{BOARDS[board][0]}xx_hal.h"\nint main(void) {{ HAL_Init(); (void){peripheral}; while(1) HAL_Delay(1); }}'
    with pytest.raises(compiler.CompilationError) as error:
        compiler.compile_code(code, board=board)
    assert peripheral in error.value.stderr
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            response = http.post('/api/run', json=dict(board=board, code=code))
            assert response.json()['ok'] is False and peripheral in response.text
            assert app.state.runner.process is None
        finally:
            http.post('/api/stop')


def fdcan_project(peer_board='nucleo_g474re'):
    board = 'nucleo_g474re'
    code = example(board, '06_fdcan_loopback.c').replace('FDCAN_MODE_INTERNAL_LOOPBACK', 'FDCAN_MODE_NORMAL')
    # Keep only the transceiver and console so no peripheral shares PA11/PA12.
    wiring = dict(leds=[], buttons=[], adc=[], servo=[], buzzer=False, seg7=False,
                  hcsr04=False, rgb=False, i2c=False, dht=False,
                  can=[dict(tx='PA12', rx='PA11', chip='sn65hvd230')])
    files = {}
    for node in ('a', 'b'):
        files.update({node + '/' + p: c for p, c in source(board, code, wiring).items()})
    if peer_board == 'nucleo_l476rg':
        files['b/vhal.json'] = json.dumps(dict(board=peer_board, wiring=wiring))
        files['b/main.c'] = '''#include "stm32l4xx_hal.h"
#include <stdio.h>
CAN_HandleTypeDef hcan;
UART_HandleTypeDef uart;
int __io_putchar(int c) { HAL_UART_Transmit(&uart,(uint8_t*)&c,1,100); return c; }
int main(void) {
 HAL_Init();
 uart.Instance=USART2; uart.Init.BaudRate=115200; uart.Init.Mode=UART_MODE_TX_RX;
 HAL_UART_Init(&uart);
 hcan.Instance=CAN1; hcan.Init.Mode=CAN_MODE_NORMAL;
 hcan.Init.Prescaler=1; hcan.Init.SyncJumpWidth=CAN_SJW_1TQ;
 hcan.Init.TimeSeg1=CAN_BS1_5TQ; hcan.Init.TimeSeg2=CAN_BS2_2TQ;
 HAL_CAN_Init(&hcan);
 CAN_FilterTypeDef filter={0};
 filter.FilterMode=CAN_FILTERMODE_IDMASK; filter.FilterScale=CAN_FILTERSCALE_32BIT;
 filter.FilterFIFOAssignment=CAN_RX_FIFO0; filter.FilterActivation=ENABLE;
 HAL_CAN_ConfigFilter(&hcan,&filter); HAL_CAN_Start(&hcan);
 while(1) {
  if(HAL_CAN_GetRxFifoFillLevel(&hcan,CAN_RX_FIFO0)) {
   CAN_RxHeaderTypeDef rx; uint8_t data[8];
   if(HAL_CAN_GetRxMessage(&hcan,CAN_RX_FIFO0,&rx,data)==HAL_OK) {
    printf("RX id=0x%03lX len=%lu\\n",(unsigned long)rx.StdId,(unsigned long)rx.DLC);
    CAN_TxHeaderTypeDef tx={0}; uint32_t mailbox;
    tx.StdId=rx.StdId; tx.IDE=CAN_ID_STD; tx.RTR=CAN_RTR_DATA; tx.DLC=rx.DLC;
    HAL_CAN_AddTxMessage(&hcan,&tx,data,&mailbox);
   }
  }
  HAL_Delay(5);
 }
}
'''
    links = can_wires() + [dict(id='ground', a=dict(node='a', pin='GND'), b=dict(node='b', pin='GND'))]
    # Runtime derives link kinds from endpoints, as in examples_multi/04_can_bus.
    files['system.json'] = json.dumps(dict(schema_version=1,
        nodes=[dict(id=n, dir=n) for n in ('a', 'b')], links=[{k: v for k, v in w.items() if k != 'kind'} for w in links]))
    return files


@pytest.mark.parametrize('peer_board', ['nucleo_g474re', 'nucleo_l476rg'])
def test_real_fdcan_native_transceivers_two_g474_and_bxcan_interop(peer_board):
    files = fdcan_project(peer_board)
    info = projects.system(files)
    assert info['ok'], info
    board_by_node = dict(a='nucleo_g474re', b=peer_board)
    port_by_node = dict(a='FDCAN1', b='FDCAN1' if peer_board == 'nucleo_g474re' else 'CAN1')
    assert all(port_by_node[n['id']] + ':PA12:PA11' in n['env']['VHAL_LINK_CAN'] for n in info['nodes'])
    async def run():
        runners, artifacts, events, delivered, published = {}, [], [], [], []
        async def send(node, event):
            delivered.append((node, event))
            return await runners[node].send_link(event)
        async def broadcast(event):
            published.append(event)
        router = LinkRouter(send, broadcast)
        try:
            await router.configure(info)
            for node in ('a', 'b'):
                selected, _ = projects.select_node(files, node)
                plan = projects.prepare(board_by_node[node], files=selected)
                artifact = compiler.compile_code(board=board_by_node[node], files=selected, plan=plan)
                artifacts.append(artifact)
                async def receive(event, node=node):
                    events.append((node, event))
                    await router.handle(node, event)
                runner = runners[node] = Runner(receive)
                await runner.configure_inputs(board_by_node[node], plan['wiring'])
                router.buses.set_wiring(node, plan['wiring'])
                await router.begin(node)
                env = dict(artifact.env, **next(n['env'] for n in info['nodes'] if n['id'] == node))
                await runner.start(artifact.command, env=env)
                await eventually(runner._ready.is_set)
            await eventually(lambda: all('RX id=0x123 len=8' in uart_text([e for n, e in events if n == node])
                                         for node in ('a', 'b')))
            for node in ('a', 'b'):
                cfg = [e for n, e in events if n == node and e.get('type') == 'can_cfg']
                assert any(e['port'] == port_by_node[node] and e['bitrate'] == 500000 and e['mode'] == 'normal' for e in cfg)
                received = [e for n, e in delivered if n == node and e.get('type') == 'can_rx']
                assert any(e['port'] == port_by_node[node] and e['id'] == 0x123 and e['ext'] is False
                           and e['rtr'] is False and e['dlc'] == 8 and len(e['hex']) == 16 for e in received)
            assert any(w.get('kind') == 'can' and w['bus']['frames'] > 0 and w['state'] == 'ok'
                       for w in router.snapshot()['links'])
            await eventually(lambda: any(e.get('type') == 'bus_log' for e in published))
        finally:
            try:
                await asyncio.gather(*(r.stop() for r in runners.values()), return_exceptions=True)
                await router.close()
            finally:
                for artifact in artifacts:
                    artifact.cleanup()
    asyncio.run(run())


@pytest.mark.parametrize('replacement', [
    ('tx.FDFormat = FDCAN_CLASSIC_CAN;', 'tx.FDFormat = FDCAN_FD_CAN;'),
    ('tx.BitRateSwitch = FDCAN_BRS_OFF;', 'tx.BitRateSwitch = FDCAN_BRS_ON;'),
    ('tx.DataLength = FDCAN_DLC_BYTES_8;', 'tx.DataLength = FDCAN_DLC_BYTES_12;'),
])
def test_real_fd_brs_and_large_dlc_warn_on_stderr_without_sending(replacement):
    board = 'nucleo_g474re'
    code = example(board, '06_fdcan_loopback.c').replace('FDCAN_MODE_INTERNAL_LOOPBACK', 'FDCAN_MODE_NORMAL')
    code = code.replace(*replacement).replace('uint8_t data[8] = {0};', 'uint8_t data[64] = {0};')
    files = source(board, code, dict(servo=[], can=[dict(tx='PA12', rx='PA11', chip='sn65hvd230')]))
    async def run():
        # Link env prevents the no-wire branch from masking FD rejection.
        async with native(board, files=files, env={'VHAL_LINK_CAN': 'FDCAN1:PA12:PA11'}) as (runner, events, _):
            await eventually(lambda: '[fdcan_fd_unsupported]' in runner.stderr)
            await asyncio.sleep(.6)
            assert any(e.get('raw') and '[fdcan_fd_unsupported]' in e.get('text', '') for e in events)
            assert '[vhal] WARN' in runner.stderr
            assert not any(e.get('type') == 'can_tx' for e in events)
    asyncio.run(run())


@pytest.mark.parametrize('endpoint', ['run', 'grade'])
def test_real_firmware_can_wires_http409_before_build(monkeypatch, endpoint):
    files = fdcan_project()
    assert projects.system(files)['ok']
    def forbidden(*a, **kw):
        pytest.fail('Firmware thật có dây CAN vẫn gọi build')
    backend = EmulatorBackend()
    monkeypatch.setattr(backend, 'build', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    with TestClient(server.create_app(compiler=forbidden, emulator_backend=backend, warm_pool=False)) as http:
        request_files = [dict(path=path, content=content) for path, content in files.items()]
        response = http.post('/api/' + endpoint, json=dict(files=request_files, board='nucleo_g474re', node='a',
                            engine='emulator', lab=LABS[0]))
        assert response.status_code == 409 and response.json()['error'] == EMULATOR_LINK_ERROR


@pytest.fixture
def renode_lock():
    lock = ROOT / '.agent_tmp/TEST_LOCK'
    lock.parent.mkdir(exist_ok=True)
    try:
        handle = lock.open('x', encoding='utf-8')
    except FileExistsError:
        pytest.skip('TEST_LOCK đang có chủ; chạy lại nhóm Renode tuần tự sau khi nhả khóa')
    with handle:
        handle.write('Codex M5 pytest Renode ' + datetime.now(timezone.utc).isoformat())
    try:
        yield
    finally:
        lock.unlink()


@pytest.mark.parametrize('board', BOARDS)
def test_real_renode_lab01_full_score_jobs_one(board, request):
    info = EmulatorBackend().engines()[board]
    if not info['available']:
        pytest.skip(info.get('reason') or 'Renode/toolchain chưa sẵn sàng')
    request.getfixturevalue('renode_lock')
    directory, metadata, _ = grade.load_lab(LABS[0])
    code = (directory / metadata['solutions'][board]).read_text(encoding='utf-8')
    report = grade.grade_code(code, board=board, lab=LABS[0], engine='emulator', jobs=1)
    assert report['ok'] and report['score'] == report['max_score'] > 0, report

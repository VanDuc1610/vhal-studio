"""M6: giao thức giả tách khỏi native và Renode thật."""
import asyncio
from contextlib import asynccontextmanager
from datetime import datetime, timezone
import json
from types import SimpleNamespace

import anyio
from fastapi.testclient import TestClient
import pytest

from bridge import compiler, grade, projects, server
from bridge.boards import ROOT, get_board, list_examples, load_manifest
from bridge.buses import BusRouter
from bridge.emulator import EmulatorBackend, EngineError
from bridge.links import LinkRouter, EMULATOR_LINK_ERROR
from bridge.runner import Runner, validate_input

H7, H5 = 'nucleo_h743zi2', 'nucleo_h563zi'
BOARDS = {H7: ('stm32h7', 16, 480), H5: ('stm32h5', 12, 250)}
LABS = ('lab01_blink', 'lab02_button', 'lab03_adc_pwm')
H5_REASON = 'Renode 1.17 chưa hỗ trợ STM32H5 — chỉ Mô phỏng nhanh ở M6.'


def names(board):
    return {'01_blink.c', '02_button_exti.c', '03_adc_pwm.c', '04_uart_i2c_lm75.c',
            '06_fdcan_loopback.c'} | ({'05_clock_480mhz.c', '07_cache_mpu.c'} if board == H7
                                     else {'05_clock_250mhz.c'})


def example(board, name):
    return next(e['code'] for e in list_examples() if e['board'] == board and e['name'] == name)


def source(board, code=None, wiring=None):
    config = dict(board=board)
    if wiring is not None:
        config['wiring'] = wiring
    family = BOARDS.get(board, ('stm32g4',))[0]
    if code is None:
        code = f'#include "{family}xx_hal.h"\nint main(void) {{HAL_Init(); while(1) HAL_Delay(10);}}\n'
    return {'main.c': code, 'vhal.json': json.dumps(config)}


def uart_text(events):
    return ''.join(e.get('text', '') for e in events if e.get('type') == 'uart_tx'
                   and not e.get('raw')).replace('\r\n', '\n')


async def eventually(predicate, timeout=12):
    async def poll():
        while not predicate():
            await asyncio.sleep(.005)
    await asyncio.wait_for(poll(), timeout)


def ws_until(http, ws, predicate):
    async def receive():
        with anyio.fail_after(20):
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


# Giao thức giả: không compile/spawn khi engine bị từ chối.
@pytest.mark.parametrize('board,emulator,reason', [
    (H7, 'renode', 'Thiếu HAL STM32H7 — lý do nguyên văn từ runtime'), (H5, None, H5_REASON)])
def test_fake_engine_rejected_before_prepare_build_spawn(monkeypatch, board, emulator, reason):
    info = dict(emulator=emulator, available=False, features=[], reason=reason)
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: {board: info}))
    def forbidden(*args, **kwargs):
        pytest.fail('Engine chưa sẵn sàng vẫn đi đến prepare/build/spawn')
    monkeypatch.setattr(server, 'prepare', forbidden)
    monkeypatch.setattr(grade, 'prepare', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    monkeypatch.setattr(backend, 'build', forbidden)
    monkeypatch.setattr(Runner, 'start', forbidden)
    assert backend.validate(board, 'native') is None
    with pytest.raises(EngineError) as error:
        grade.grade_code('unused', board=board, lab=LABS[0], engine='emulator', emulator_backend=backend)
    assert str(error.value) == reason
    with TestClient(server.create_app(compiler=forbidden, emulator_backend=backend, warm_pool=False)) as http:
        for endpoint in ('run', 'grade'):
            result = http.post('/api/' + endpoint, json=dict(board=board, code='unused',
                               engine='emulator', lab=LABS[0])).json()
            assert result['ok'] is False and result['error'] == reason


def test_fake_h7_available_renode_uses_runtime_features():
    info = dict(emulator='renode', available=True, features=['virtual_clock', 'adc', 'btn', 'exti'])
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: {H7: info}))
    assert backend.validate(H7, 'emulator', grading=True) == info
    info['features'] = ['adc']
    with pytest.raises(EngineError, match='đồng hồ ảo'):
        backend.validate(H7, 'emulator', grading=True)


def test_fake_fdcan_slots_follow_pins_despite_environment_order_and_restart():
    async def run():
        sent = []
        async def send(node, event):
            sent.append((node, event))
            return True
        async def broadcast(event):
            pass
        bus = BusRouter(send, broadcast, lambda: None)
        try:
            bus.set_wiring('a', can_wiring([('PB13', 'PB12'), ('PD1', 'PD0')]))
            bus.set_wiring('b', can_wiring([('PA12', 'PA11')]))
            await bus.configure(dict(nodes=[
                dict(id='a', env={'VHAL_LINK_CAN': 'FDCAN1:PD1:PD0;FDCAN2:PB13:PB12'}),
                dict(id='b', env={'VHAL_LINK_CAN': 'FDCAN1:PA12:PA11'})],
                links=[dict(w, kind='can') for w in can_wires()]))
            cfg = dict(type='can_cfg', port='FDCAN2', tx='PB13', rx='PB12', bitrate=500000, mode='normal')
            await bus.handle('a', cfg)
            await bus.handle('b', dict(cfg, port='FDCAN1', tx='PA12', rx='PA11'))
            for node in ('a', 'b'):
                await bus.handle(node, dict(type='ready'))
            frame = dict(type='can_tx', port='FDCAN2', id=0x123, ext=False, rtr=False, dlc=2, hex='abcd')
            await bus.handle('a', frame)
            assert sent == [('b', dict(frame, type='can_rx', port='FDCAN1'))]
            assert bus.endpoint('can', ('a', 'FDCAN2'), 'CANH') == ('a', 'can.0', 'CANH')
            await bus.begin('a')
            await bus.handle('a', dict(type='ready'))
            await bus.handle('a', cfg)
            sent.clear()
            await bus.handle('a', frame)
            assert sent == [('b', dict(frame, type='can_rx', port='FDCAN1'))]
            await bus.handle('a', dict(cfg, tx='PB9', rx='PB8'))
            sent.clear()
            await bus.handle('a', frame)
            assert not any(n == 'b' for n, e in sent)
        finally:
            await bus.close()
    asyncio.run(run())


@pytest.mark.parametrize('board,ioc', [(H7, 'STM32H743ZITx'), (H5, 'STM32H563ZITx')])
@pytest.mark.parametrize('with_ioc', [False, True])
def test_real_import_header_and_ioc_choose_board(board, ioc, with_ioc):
    files = {'main.c': source(board)['main.c']}
    if with_ioc:
        files['test.ioc'] = 'Mcu.Name=' + ioc + '\n'
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post('/api/project/analyze', json=dict(files=files))
    assert response.status_code == 200, response.text
    result = response.json()
    assert result['ok'] and result['analysis']['board'] == result['plan']['board'] == board, result


@pytest.mark.parametrize('board', BOARDS)
def test_fake_adc_scale_cache_keeps_wire_units(board):
    async def run():
        async def emit(event):
            pass
        runner = Runner(emit)
        await runner.configure_inputs(board, get_board(load_manifest(), board)['wiring'])
        for value in (0, 2048, 4095):
            event = dict(type='adc', ch=0, val=value)
            assert validate_input(event) == event
            await runner.send(event)
            assert runner.input_state()['adcs'][0] == value
        for value in (-1, 4096, 65535, True):
            assert validate_input(dict(type='adc', ch=0, val=value)) is None
    asyncio.run(run())


# Runtime thật: thiếu profile/ví dụ/lab là lỗi, không skip.
@pytest.mark.parametrize('board', BOARDS)
def test_real_manifest_http_examples_labs_engines(board):
    manifest = load_manifest()
    profile = get_board(manifest, board)
    family, bits, mhz = BOARDS[board]
    assert sum(p['id'] == board for p in manifest['boards']) == 1
    assert profile['family'] == family and profile['lang'] == 'c'
    assert profile['layout']['model'] == 'nucleo144'
    assert profile['specs']['adc_bits'] == bits and profile['specs']['clock_mhz'] == mhz
    assert isinstance(profile['adc'], list)
    assert profile['wiring']['serial'] == 'USART3'
    assert profile['buttons'][0]['default_active_low'] is False
    assert profile['wiring']['buttons'][0] == dict(pin='PC13', active_low=False)
    chip = 'STM32H743xx' if board == H7 else 'STM32H563xx'
    assert {chip, 'USE_HAL_DRIVER', 'VHAL_BOARD_' + board.upper()} <= set(profile['defines'])
    with TestClient(server.create_app(warm_pool=False)) as http:
        public = next(p for p in http.get('/api/boards').json() if p['id'] == board)
        assert public == dict(profile, emulator=EmulatorBackend().engines()[board])
        if board == H5:
            assert public['emulator'] == dict(emulator=None, available=False, features=[], reason=H5_REASON)
        else:
            assert public['emulator']['emulator'] == 'renode'
        examples = [e for e in http.get('/api/examples').json() if e['board'] == board]
        assert {e['name'] for e in examples} == names(board) and len(examples) == len(names(board))
        labs = [l for l in http.get('/api/labs').json() if board in l['boards']]
        assert {l['id'] for l in labs} == set(LABS)
        assert all(l['starters'][board].strip() for l in labs)


@pytest.mark.parametrize('board', BOARDS)
def test_real_lab04_rejected_before_compile(monkeypatch, board):
    def forbidden(*args, **kwargs):
        pytest.fail('Lab04 không hỗ trợ board M6 vẫn đến prepare/compile')
    monkeypatch.setattr(grade, 'prepare', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    with pytest.raises(ValueError, match='không thuộc lab'):
        grade.grade_code(source(board)['main.c'], board=board, lab='lab04_uart_cmd')
    with TestClient(server.create_app(compiler=forbidden, warm_pool=False)) as http:
        result = http.post('/api/grade', json=dict(code=source(board)['main.c'], board=board,
                                                 lab='lab04_uart_cmd')).json()
        assert result['ok'] is False and 'không thuộc lab' in result['error']


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('lab', LABS)
def test_real_native_lab_full_score(board, lab):
    directory, metadata, _ = grade.load_lab(lab)
    code = (directory / metadata['solutions'][board]).read_text(encoding='utf-8')
    report = grade.grade_code(code, board=board, lab=lab, engine='native', jobs=1)
    assert report['ok'] and report['score'] == report['max_score'] > 0, report


@pytest.mark.parametrize('board,name', [(b, n) for b in BOARDS for n in sorted(names(b))])
def test_real_all_thirteen_examples_native(board, name):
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
                    assert await runner.send(dict(type='btn', id=0, state=0))
                    await asyncio.sleep(.05)
                    assert f'PRESS {count + 1} LED=' not in text()
            elif name.startswith('03'):
                for value in (0, 2048, 4095):
                    raw = (value << 4) | (value >> 8) if board == H7 else value
                    assert await runner.send(dict(type='adc', ch=0, val=value))
                    await eventually(lambda: f'ADC={raw} ' in text())
                await eventually(lambda: 'DUTY=999' in text())
            elif name.startswith('04'):
                await eventually(lambda: 'T=25.0' in text())
                assert await runner.send(dict(type='temp', val=35000))
                await eventually(lambda: 'T=35.0' in text())
            elif name.startswith('05'):
                await eventually(lambda: f'SYSCLK={BOARDS[board][2] * 1000000}' in text())
            elif name.startswith('06'):
                await eventually(lambda: 'RX id=0x123 len=8' in text())
            else:
                await eventually(lambda: 'CACHE OK' in text())
            assert plan['wiring']['serial'] == 'USART3'
    asyncio.run(run())


@pytest.mark.parametrize('board', [H7, H5, 'nucleo_g474re'])
@pytest.mark.parametrize('value', [0, 2048, 4095])
def test_real_ws_adc_cache_reconnect_restart_and_firmware(board, value):
    raw = (value << 4) | (value >> 8) if board == H7 else value
    code = example(board, '03_adc_pwm.c')
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                # ADC không phát input_state riêng; chờ cache làm mốc xử lý WS.
                ws.send_json(dict(type='adc', ch=0, val=1))
                http.portal.call(eventually, lambda: app.state.runner.input_state()['adcs'][0] == 1)
                ws.send_json(dict(type='adc', ch=0, val=value))
                http.portal.call(eventually, lambda: app.state.runner.input_state()['adcs'][0] == value)
            for _ in range(2):
                # Kết nối lại rồi Run: cache giữ đơn vị WS và replay vào firmware.
                with http.websocket_connect('/ws') as ws:
                    initial = ws.receive_json()
                    assert initial['input_state']['adcs'][0] == value
                    result = http.post('/api/run', json=dict(board=board, code=code)).json()
                    assert result['ok'], result
                    events = []
                    def seen(event):
                        events.append(event)
                        return f'ADC={raw} ' in uart_text(events)
                    ws_until(http, ws, seen)
                    assert app.state.runner.input_state()['adcs'][0] == value
                assert http.post('/api/stop').json()['ok']
        finally:
            http.post('/api/stop')
        assert app.state.runner.process is None


def button_code(board):
    callback = ('void HAL_GPIO_EXTI_Rising_Callback(uint16_t p){printf("RISE\\n");}\n'
                'void HAL_GPIO_EXTI_Falling_Callback(uint16_t p){printf("FALL\\n");}' if board == H5 else
                'void HAL_GPIO_EXTI_Callback(uint16_t p){printf("EDGE\\n");}')
    irq = 'EXTI13_IRQn' if board == H5 else 'EXTI15_10_IRQn'
    return f'''#include "{BOARDS[board][0]}xx_hal.h"
#include <stdio.h>
UART_HandleTypeDef u;
int __io_putchar(int c){{HAL_UART_Transmit(&u,(uint8_t*)&c,1,100);return c;}}
{callback}
int main(void){{
 HAL_Init(); u.Instance=USART3; u.Init.BaudRate=115200; u.Init.Mode=UART_MODE_TX_RX; HAL_UART_Init(&u);
 GPIO_InitTypeDef g={{0}}; g.Pin=GPIO_PIN_13;g.Mode=GPIO_MODE_IT_RISING_FALLING;
 g.Pull=GPIO_NOPULL;HAL_GPIO_Init(GPIOC,&g);HAL_NVIC_EnableIRQ({irq});
 printf("BUTTON_READY\\n"); int old=-1;
 while(1){{int v=HAL_GPIO_ReadPin(GPIOC,GPIO_PIN_13);if(v!=old){{printf("LEVEL=%d\\n",v);old=v;}}HAL_Delay(1);}}
}}
'''


@pytest.mark.parametrize('board', BOARDS)
def test_real_ws_button_active_high_edges_and_replay(board):
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                assert http.post('/api/run', json=dict(board=board, code=button_code(board))).json()['ok']
                def wait_text(marker):
                    events = []
                    def seen(event):
                        events.append(event)
                        return marker in uart_text(events)
                    ws_until(http, ws, seen)
                    return events
                wait_text('LEVEL=0')
                for state in (1, 0):
                    ws.send_json(dict(type='btn', id=0, state=state))
                    events = wait_text(f'LEVEL={state}')
                    edge = ('RISE' if state else 'FALL') if board == H5 else 'EDGE'
                    if edge not in uart_text(events):
                        wait_text(edge)
                ws.send_json(dict(type='btn', id=0, state=1))
                wait_text('LEVEL=1')
            assert http.post('/api/stop').json()['ok']
            with http.websocket_connect('/ws') as replay:
                assert replay.receive_json()['input_state']['buttons'][0] == 1
                assert http.post('/api/run', json=dict(board=board, code=button_code(board))).json()['ok']
                events = []
                def held(event):
                    events.append(event)
                    return 'LEVEL=1' in uart_text(events)
                ws_until(http, replay, held)
        finally:
            http.post('/api/stop')


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('port', ['USART3', 'USART1'])
def test_real_serial_ws_echo_override_restart(board, port):
    other = 'USART1' if port == 'USART3' else 'USART3'
    code = f'''#include "{BOARDS[board][0]}xx_hal.h"
UART_HandleTypeDef u,v;
int main(void){{HAL_Init();
 u.Instance={port};u.Init.BaudRate=115200;u.Init.Mode=UART_MODE_TX_RX;HAL_UART_Init(&u);
 v.Instance={other};v.Init.BaudRate=9600;v.Init.Mode=UART_MODE_TX_RX;HAL_UART_Init(&v);
 HAL_UART_Transmit(&v,(uint8_t*)"PHYSICAL_ONLY\\n",14,100);
 HAL_UART_Transmit(&u,(uint8_t*)"CONSOLE_READY\\n",14,100);
 while(1){{uint8_t c;if(HAL_UART_Receive(&u,&c,1,10)==HAL_OK)HAL_UART_Transmit(&u,&c,1,100);HAL_Delay(1);}}
}}
'''
    files = source(board, code, None if port == 'USART3' else {'serial': port})
    plan = projects.prepare(board, files=files)
    assert f'ser={3 if port == "USART3" else 1}' in plan['env']['VHAL_WIRING'].split(';')
    assert projects.prepare(board, source(board)['main.c'])['wiring']['serial'] == 'USART3'
    with TestClient(server.create_app(warm_pool=False)) as http:
        try:
            for _ in range(2):
                with http.websocket_connect('/ws') as ws:
                    result = http.post('/api/run', json=dict(board=board, files=envelope(files))).json()
                    assert result['ok'], result
                    events = []
                    def text_has(marker):
                        def seen(event):
                            events.append(event)
                            return marker in uart_text(events)
                        ws_until(http, ws, seen)
                    text_has('CONSOLE_READY\n')
                    for fragment in ('M6 ', 'Tiếng Việt ', 'µ\n'):
                        ws.send_json(dict(type='uart_rx', text=fragment))
                    text_has('M6 Tiếng Việt µ\n')
                    assert 'PHYSICAL_ONLY' not in uart_text(events)
                    assert all('port' not in e for e in events if e.get('type') == 'uart_tx' and not e.get('raw'))
                assert http.post('/api/stop').json()['ok']
        finally:
            http.post('/api/stop')


def envelope(files):
    return [dict(path=p, content=c) for p, c in files.items()]


def clock_config(board, vos=0):
    return dict(source='pll', pll_src='hsi', m=4 if board == H7 else 8,
                n=60 if board == H7 else 125, p=2, q=2, vos=vos,
                ahb=2 if board == H7 else 1, apb1=2 if board == H7 else 1,
                apb2=2 if board == H7 else 1, apb3=2 if board == H7 else 1,
                **({'apb4': 2} if board == H7 else {'hsidiv': 2}))


def can_wires(slot=0):
    return [dict(id=role, a=dict(node='a', part=f'can.{slot}', pin=role),
                 b=dict(node='b', part='can.0', pin=role)) for role in ('CANH', 'CANL')]


def can_wiring(slots):
    return dict(leds=[], buttons=[], adc=[], servo=[], buzzer=False, seg7=False,
                hcsr04=False, rgb=False, i2c=False, dht=False,
                can=[dict(tx=tx, rx=rx, chip='sn65hvd230') for tx, rx in slots])


def fdcan_project(board, port='FDCAN1', reverse=False):
    code = example(board, '06_fdcan_loopback.c').replace('FDCAN_MODE_INTERNAL_LOOPBACK', 'FDCAN_MODE_NORMAL')
    if board == H7:
        # HSE 8 MHz chạy trước Start; G474 giữ PCLK1 16 MHz / prescaler 2.
        code = code.replace('RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;',
                            'RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSE;\n'
                            '  RCC_OscInitStruct.HSEState = RCC_HSE_BYPASS;')
        assert 'RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSE;' in code
        assert 'RCC_OscInitStruct.HSEState = RCC_HSE_BYPASS;' in code
    if port == 'FDCAN2':
        code = code.replace('.Instance = FDCAN1;', '.Instance = FDCAN2;')
    slots = [('PD1', 'PD0')] if port == 'FDCAN1' else [('PB13', 'PB12')]
    if reverse:
        slots = [('PB13', 'PB12'), ('PD1', 'PD0')]
    peer = 'nucleo_g474re'
    peer_code = example(peer, '06_fdcan_loopback.c').replace('FDCAN_MODE_INTERNAL_LOOPBACK', 'FDCAN_MODE_NORMAL')
    assert 'NominalPrescaler = 1;' in code and 'NominalPrescaler = 2;' in peer_code
    files = {}
    for node, selected, text, wires in (
            ('a', board, code, can_wiring(slots)),
            ('b', peer, peer_code, can_wiring([('PA12', 'PA11')]))):
        files.update({node + '/' + p: c for p, c in source(selected, text, wires).items()})
    links = can_wires(1 if reverse and port == 'FDCAN1' else 0)
    links.append(dict(id='ground', a=dict(node='a', pin='GND'), b=dict(node='b', pin='GND')))
    files['system.json'] = json.dumps(dict(schema_version=1, nodes=[dict(id=n, dir=n) for n in ('a', 'b')], links=links))
    return files


@pytest.mark.parametrize('board', BOARDS)
def test_real_fdcan_wiring_invalid_pair_duplicate_controller_and_slots(board):
    wiring = can_wiring([('PB13', 'PB12'), ('PD1', 'PD0')])
    result = projects.check_wiring(board, wiring)
    assert result['ok'], result
    assert [c['port'] for c in result['wiring']['can']] == ['FDCAN2', 'FDCAN1']
    for slots in ([('PD1', 'PB12')], [('PD1', 'PD0'), ('PB9', 'PB8')],
                  [('PD1', 'PD0'), ('PB13', 'PB12'), ('PB6', 'PB5')]):
        assert not projects.check_wiring(board, can_wiring(slots))['ok']


@pytest.mark.parametrize('board,port,reverse', [
    (H7, 'FDCAN1', False), (H7, 'FDCAN2', True), (H7, 'FDCAN1', True),
    (H5, 'FDCAN1', False), (H5, 'FDCAN2', True)])
def test_real_fdcan_native_two_kernel_clocks_transceivers(board, port, reverse):
    files = fdcan_project(board, port, reverse)
    info = projects.system(files)
    assert info['ok'], info
    async def run():
        runners, artifacts, events, delivered = {}, [], [], []
        async def send(node, event):
            delivered.append((node, event))
            return await runners[node].send_link(event)
        async def broadcast(event):
            pass
        router = LinkRouter(send, broadcast)
        try:
            await router.configure(info)
            for node, selected_board in (('a', board), ('b', 'nucleo_g474re')):
                selected, _ = projects.select_node(files, node)
                plan = projects.prepare(selected_board, files=selected)
                artifact = compiler.compile_code(board=selected_board, files=selected, plan=plan)
                artifacts.append(artifact)
                async def receive(event, node=node):
                    events.append((node, event))
                    await router.handle(node, event)
                runner = runners[node] = Runner(receive)
                await runner.configure_inputs(selected_board, plan['wiring'])
                router.buses.set_wiring(node, plan['wiring'])
                await router.begin(node)
                env = dict(artifact.env, **next(n['env'] for n in info['nodes'] if n['id'] == node))
                await runner.start(artifact.command, env=env)
                await eventually(runner._ready.is_set)
            await eventually(lambda: all('RX id=0x123 len=8' in uart_text([e for n, e in events if n == node])
                                         for node in ('a', 'b')))
            for node, controller in (('a', port), ('b', 'FDCAN1')):
                assert any(n == node and e.get('type') == 'can_cfg' and e['port'] == controller
                           and e['bitrate'] == 500000 and e['mode'] == 'normal' for n, e in events)
                assert any(n == node and e.get('type') == 'can_rx' and e['port'] == controller
                           and e['id'] == 0x123 and e['dlc'] == 8 and len(e['hex']) == 16 for n, e in delivered)
            assert any(w.get('kind') == 'can' and w['bus']['frames'] > 0 and w['state'] == 'ok'
                       for w in router.snapshot()['links'])
        finally:
            try:
                await asyncio.gather(*(r.stop() for r in runners.values()), return_exceptions=True)
                await router.close()
            finally:
                for artifact in artifacts:
                    artifact.cleanup()
    asyncio.run(run())


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('endpoint', ['run', 'grade'])
def test_real_firmware_can_wires_http409_before_build(monkeypatch, board, endpoint):
    files = fdcan_project(board)
    assert projects.system(files)['ok']
    def forbidden(*args, **kwargs):
        pytest.fail('Firmware thật có dây CAN vẫn gọi build')
    backend = EmulatorBackend()
    monkeypatch.setattr(backend, 'build', forbidden)
    monkeypatch.setattr(grade, 'compile_code', forbidden)
    with TestClient(server.create_app(compiler=forbidden, emulator_backend=backend, warm_pool=False)) as http:
        response = http.post('/api/' + endpoint, json=dict(files=envelope(files), board=board,
                             node='a', engine='emulator', lab=LABS[0]))
        assert response.status_code == 409 and response.json()['error'] == EMULATOR_LINK_ERROR


@pytest.mark.parametrize('board', BOARDS)
def test_real_h2_http_save_reload_vos_overclock_codegen(board):
    clock = clock_config(board)
    with TestClient(server.create_app(warm_pool=False)) as http:
        def tree(config):
            response = http.post('/api/project/clock_tree', json=dict(board=board, clock=config))
            assert response.status_code == 200, response.text
            return response.json()
        reset = tree({})
        assert reset['chip'] == ('h7' if board == H7 else 'h5')
        assert reset['sysclk'] == (64000000 if board == H7 else 32000000)
        buses = ['apb1', 'apb2', 'apb3'] + (['apb4'] if board == H7 else [])
        assert reset['buses'] == buses
        if board == H5:
            assert reset['pclk4'] is None and 'apb4' not in reset['config']
        maximum = tree(clock)
        assert maximum['sysclk'] == BOARDS[board][2] * 1000000
        assert not maximum['errors'], maximum
        short = tree(dict(sysclk_mhz=BOARDS[board][2]))
        assert short['config']['vos'] == 0
        assert short['sysclk'] == maximum['sysclk']
        for key in buses + ['vos', 'q'] + (['hsidiv'] if board == H5 else []):
            assert maximum['config'][key] == clock[key]
        bad = dict(clock, vos=1)
        assert any(i['code'] == 'clock_vos' and i['level'] == 'error' for i in tree(bad)['errors'])
        over = dict(clock, n=64 if board == H7 else 128)
        assert any(i['code'] == 'clock_over' for i in tree(over)['errors'])
        files = source(board)
        files['pinout.json'] = json.dumps(dict(version=1, board=board, clock=clock, pins={}))
        saved = http.post('/api/project/system', json=dict(files=files))
        assert saved.status_code == 200 and saved.json()['ok'], saved.text
        report = http.post('/api/project/config', json=dict(files=files))
        assert report.status_code == 200, report.text
        assert http.get('/api/project/config').json() == report.json()
        node = report.json()['nodes'][0]
        for key in buses + ['vos'] + (['hsidiv'] if board == H5 else []):
            assert node['clock']['config']['config'][key] == clock[key]
        response = http.post('/api/project/config/codegen', json=dict(files=files, node='main', style='hal'))
        assert response.status_code == 200, response.text
        generated = {f['path']: f['content'] for f in response.json()['files']}
        assert any(p.endswith(BOARDS[board][0] + 'xx_hal_msp.c') for p in generated)
        generated['vhal.json'] = files['vhal.json']
        artifact = compiler.compile_code(board=board, files=generated)
        artifact.cleanup()
        files['pinout.json'] = json.dumps(dict(version=1, board=board, clock=bad, pins={}))
        report = http.post('/api/project/config', json=dict(files=files)).json()
        assert any(i['code'] == 'clock_vos' and i['from'] == 'config' and i['level'] == 'error'
                   for i in report['issues']), report
        code = example(board, '05_clock_480mhz.c' if board == H7 else '05_clock_250mhz.c')
        code = code.replace('PWR_REGULATOR_VOLTAGE_SCALE0', 'PWR_REGULATOR_VOLTAGE_SCALE1')
        vos_files = source(board, code)
        # config_status đọc code từ dự án đã lưu, không từ payload /api/run.
        saved = http.post('/api/project/system', json=dict(files=vos_files))
        assert saved.status_code == 200 and saved.json()['ok'], saved.text
        report = http.post('/api/project/config', json=dict(files=vos_files)).json()
        assert any(i['code'] == 'clock_vos' and i['from'] == 'code' and i['level'] == 'error'
                   for i in report['issues']), report
        try:
            with http.websocket_connect('/ws') as ws:
                result = http.post('/api/run', json=dict(board=board, code=code)).json()
                assert result['ok'], result
                def vos_status(e):
                    return (e.get('type') == 'config_status' and
                            any(i['code'] == 'clock_vos' for i in e['report']['issues']) and
                            all(k in e['report']['clock']['code']['config']
                                for k in buses + ['vos'] + (['hsidiv'] if board == H5 else [])))
                ws_until(http, ws, vos_status)
                http.portal.call(eventually, lambda: '[clock_vos]' in http.app.state.runner.stderr)
                with http.websocket_connect('/ws') as replay:
                    ws_until(http, replay, vos_status)
        finally:
            http.post('/api/stop')


@pytest.mark.parametrize('board', BOARDS)
@pytest.mark.parametrize('field,value', [
    ('FDFormat', 'FDCAN_FD_CAN'), ('BitRateSwitch', 'FDCAN_BRS_ON'), ('DataLength', 'FDCAN_DLC_BYTES_12')])
def test_real_fdcan_rejects_fd_brs_and_large_dlc(board, field, value):
    code = example(board, '06_fdcan_loopback.c')
    original = dict(FDFormat='FDCAN_CLASSIC_CAN', BitRateSwitch='FDCAN_BRS_OFF', DataLength='FDCAN_DLC_BYTES_8')[field]
    needle = f'tx.{field} = {original};'
    assert needle in code
    code = code.replace(needle, f'tx.{field} = {value};')
    code = code.replace('FDCAN_MODE_INTERNAL_LOOPBACK', 'FDCAN_MODE_NORMAL')
    code = code.replace('uint8_t data[8] = {0};', 'uint8_t data[64] = {0};')
    if board == H7:
        code = code.replace('RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI;',
                            'RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSE;\n'
                            '  RCC_OscInitStruct.HSEState = RCC_HSE_BYPASS;')
    files = source(board, code, can_wiring([('PD1', 'PD0')]))
    async def run():
        async with native(board, files=files, env={'VHAL_LINK_CAN': 'FDCAN1:PD1:PD0'}) as (runner, events, _):
            await eventually(lambda: '[fdcan_fd_unsupported]' in runner.stderr)
            await asyncio.sleep(.6)
            assert not any(e.get('type') == 'can_tx' for e in events)
    asyncio.run(run())


@pytest.mark.parametrize('board', BOARDS)
def test_real_fdcan_unpowered_kernel_reports_clock_off_without_frames(board):
    code = example(board, '06_fdcan_loopback.c').replace('FDCAN_MODE_INTERNAL_LOOPBACK', 'FDCAN_MODE_NORMAL')
    code = code.replace(' | RCC_OSCILLATORTYPE_HSE', '')
    hse_state = 'RCC_HSE_BYPASS' if board == H7 else 'RCC_HSE_BYPASS_DIGITAL'
    assert hse_state + ';' in code
    code = code.replace(hse_state + ';', 'RCC_HSE_OFF;')
    files = source(board, code, can_wiring([('PD1', 'PD0')]))
    async def run():
        async with native(board, files=files, env={'VHAL_LINK_CAN': 'FDCAN1:PD1:PD0'}) as (runner, events, _):
            await eventually(lambda: '[fdcan_clock_off]' in runner.stderr)
            await asyncio.sleep(.6)
            assert not any(e.get('type') == 'can_tx' for e in events)
    asyncio.run(run())


@pytest.fixture
def renode_lock():
    lock = ROOT / '.agent_tmp/TEST_LOCK'
    lock.parent.mkdir(exist_ok=True)
    try:
        handle = lock.open('x', encoding='utf-8')
    except FileExistsError:
        pytest.skip('TEST_LOCK đang có chủ; chạy lại nhóm Renode sau khi nhả khóa')
    with handle:
        handle.write('Codex M6 pytest Renode ' + datetime.now(timezone.utc).isoformat())
    try:
        yield
    finally:
        lock.unlink()


def require_renode(request):
    info = EmulatorBackend().engines()[H7]
    if not info['available']:
        pytest.skip(info.get('reason') or 'Renode/HAL H7 chưa sẵn sàng')
    request.getfixturevalue('renode_lock')


def test_real_renode_h7_blink_ld1_and_usart3(request):
    require_renode(request)
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                result = http.post('/api/run', json=dict(board=H7, engine='emulator', code=example(H7, '01_blink.c'))).json()
                assert result['ok'], result
                events = []
                def blink(event):
                    events.append(event)
                    values = {e['val'] for e in events if e.get('type') == 'gpio' and e.get('pin') == 0}
                    return values == {0, 1} and 'LED ON' in uart_text(events) and 'LED OFF' in uart_text(events)
                ws_until(http, ws, blink)
        finally:
            http.post('/api/stop')
        assert app.state.runner.process is None


def test_real_renode_h7_adc_wire_values_and_replay(request):
    require_renode(request)
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        try:
            with http.websocket_connect('/ws') as ws:
                result = http.post('/api/run', json=dict(board=H7, engine='emulator', code=example(H7, '03_adc_pwm.c'))).json()
                assert result['ok'], result
                for value, raw in ((0, 0), (2048, 32776), (4095, 65535)):
                    ws.send_json(dict(type='adc', ch=0, val=value))
                    events = []
                    def readback(event):
                        events.append(event)
                        return f'ADC={raw} ' in uart_text(events)
                    ws_until(http, ws, readback)
                    assert app.state.runner.input_state()['adcs'][0] == value
            assert http.post('/api/stop').json()['ok']
            with http.websocket_connect('/ws') as ws:
                assert ws.receive_json()['input_state']['adcs'][0] == 4095
                assert http.post('/api/run', json=dict(board=H7, engine='emulator', code=example(H7, '03_adc_pwm.c'))).json()['ok']
                events = []
                def replayed(event):
                    events.append(event)
                    return 'ADC=65535 ' in uart_text(events)
                ws_until(http, ws, replayed)
        finally:
            http.post('/api/stop')
        assert app.state.runner.process is None


def test_real_renode_lab01_full_score_jobs_one(request):
    require_renode(request)
    directory, metadata, _ = grade.load_lab(LABS[0])
    code = (directory / metadata['solutions'][H7]).read_text(encoding='utf-8')
    report = grade.grade_code(code, board=H7, lab=LABS[0], engine='emulator', jobs=1)
    assert report['ok'] and report['score'] == report['max_score'] > 0, report

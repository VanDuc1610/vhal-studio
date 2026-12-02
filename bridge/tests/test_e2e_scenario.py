"""Run the three unmodified C labs; all event waits have finite deadlines."""

import asyncio
import re

import pytest

from bridge.compiler import CompilationError, compile_code
from bridge.runner import Runner
from bridge.tests.test_runner import until


def pixel(frame, x, y):
    index = y * 16 + (x >> 3)
    return (int(frame["data"][2 * index:2 * index + 2], 16) >> (7 - (x & 7))) & 1


async def uart_contains(queue, text):
    async def collect():
        received = ""
        while text not in received:
            received += (await until(queue, lambda e: e["type"] == "uart_tx"))["text"]
        return received
    return await asyncio.wait_for(collect(), 10)


def test_lab01_button_toggle_debounce_heartbeat_and_replay(compiled_labs):
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        program = compiled_labs["01"]
        try:
            # Held input is cached even before a firmware exists.
            await runner.send({"type": "btn", "id": 1, "state": 1})
            await runner.start(program.command, env=program.env)
            assert await until(queue, lambda e: e["type"] == "ready") == {"type": "ready", "ts": 0}
            await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 0)
            await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 2 and e["val"] == 1)
            await runner.send({"type": "btn", "id": 0, "state": 1})
            await asyncio.sleep(0.1)
            await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1)
            await runner.send({"type": "btn", "id": 0, "state": 0})
            await asyncio.sleep(0.1)
            await runner.send({"type": "btn", "id": 0, "state": 1})
            await asyncio.sleep(0.1)
            await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 0)
            beat = await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 1 and e["val"] == 1)
            assert 450 <= beat["ts"] <= 1500
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_lab02_traffic_phases_and_pedestrian(compiled_labs):
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        program = compiled_labs["02"]
        try:
            await runner.start(program.command, env=program.env)
            await until(queue, lambda e: e["type"] == "ready")
            await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1)
            await uart_contains(queue, "[boot]")
            green = await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 2 and e["val"] == 1)
            assert 4900 <= green["ts"] <= 7000
            await runner.send({"type": "btn", "id": 0, "state": 1})
            await uart_contains(queue, "pedestrian request accepted")
            yellow = await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 1 and e["val"] == 1)
            assert 1400 <= yellow["ts"] - green["ts"] < 4000
            await uart_contains(queue, "[pedestrian]")
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_lab03_adc_pixels_uart_pwm_and_restart_replay(compiled_labs):
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        program = compiled_labs["03"]
        try:
            await runner.send({"type": "adc", "ch": 0, "val": 4095})
            await runner.start(program.command, env=program.env)
            await until(queue, lambda e: e["type"] == "ready")
            first_frame = await until(queue, lambda e: e["type"] == "oled")
            assert pixel(first_frame, 100, 42) == 1
            await runner.send({"type": "adc", "ch": 0, "val": 2048})
            await asyncio.wait_for(until(queue, lambda e: e["type"] == "oled" and pixel(e, 40, 42) and not pixel(e, 100, 42)), 0.5)
            await runner.send({"type": "adc", "ch": 1, "val": 4095})
            await until(queue, lambda e: e["type"] == "pwm" and e["pin"] == 0 and e["duty"] == 255)
            await runner.send({"type": "uart_rx", "text": "status\n"})
            await uart_contains(queue, "ADC0=2048 ADC1=4095")
            await runner.send({"type": "uart_rx", "text": "bogus\n"})
            await uart_contains(queue, "ERR unknown command 'bogus'")
            await runner.stop()
            while not queue.empty():
                queue.get_nowait()
            await runner.start(program.command, env=program.env)
            await until(queue, lambda e: e["type"] == "ready")
            async def restored_outputs():
                pwm = oled = False
                while not (pwm and oled):
                    event = await queue.get()
                    pwm |= event["type"] == "pwm" and event.get("duty") == 255
                    oled |= event["type"] == "oled" and pixel(event, 40, 42) == 1 and pixel(event, 100, 42) == 0
            await asyncio.wait_for(restored_outputs(), 3)
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_real_warning_error_line_number_and_printf(compiled_labs):
    # The fixture ensures the real compiler/runtime are available.
    code = '#include "vhal.h"\n#include <stdio.h>\nint main(void) { int unused_variable; vhal_init(); printf("hello printf\\n"); fprintf(stderr,"stderr log\\n"); return 0; }'
    program = compile_code(code)
    try:
        assert "unused_variable" in program.stderr
        async def scenario():
            queue = asyncio.Queue()
            runner = Runner(queue.put)
            try:
                await runner.start(program.command, env=program.env)
                logs = []
                while True:
                    event = await until(queue, lambda e: True)
                    if event.get("state") == "stopped":
                        break
                    if event["type"] == "uart_tx":
                        logs.append(event)
                assert any(e["text"] == "hello printf\n" and not e.get("raw") for e in logs)
                assert any(e["text"] == "stderr log\n" and e.get("raw") for e in logs)
            finally:
                await runner.stop()
        asyncio.run(scenario())
    finally:
        program.cleanup()
    with pytest.raises(CompilationError) as error:
        compile_code("int main(void) { oops }")
    assert re.search(r"firmware.c:1:", error.value.stderr)

"""Phase C protocol, interpreter, retry and real HTTP/WebSocket integration."""

import asyncio
import json
import os
from pathlib import Path
import socket
import sys
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
import websockets

from bridge import grade, launch
from bridge.boards import ROOT, list_examples
from bridge.compiler import CompiledProgram, CompilationError, find_compiler
from bridge.runner import Runner, validate_input
from bridge.server import create_app
from bridge.tests.test_runner import until


@pytest.mark.parametrize("value", [-55001, 125001, 31.5, True, False, "31500", None])
def test_temp_ws_rejects_invalid_values(value):
    assert validate_input({"type": "temp", "val": value}) is None


@pytest.mark.parametrize("value", [-55000, 0, 31500, 125000])
def test_temp_ws_accepts_integer_millicelsius(value):
    assert validate_input({"type": "temp", "val": value}) == {"type": "temp", "val": value}


@pytest.mark.parametrize("step", [
    {"temp": True}, {"temp": "31.5"}, {"temp": -55.001}, {"temp": 125.001},
    {"temp": float("nan")}, {"temp": float("inf")},
    {"expect": {"tone": -1}}, {"expect": {"tone": True}}, {"expect": {"tone": 1.5}},
    {"hold": {"tone": {"min": -1, "max": 2000}}, "for": 1},
    {"expect": {"tone": {"min": 0, "max": 1.5}}},
    {"expect": {"tone": {"min": 0}}}, {"expect": {"tone": {"min": 0, "max": 1, "extra": 2}}},
    {"expect": {"seg7": 315}}, {"hold": {"seg7": None}, "for": 1},
])
def test_phase_c_validator_rejects_invalid_step(step):
    with pytest.raises(grade.ScenarioError) as error:
        grade.validate_scenario({"version": 1, "tests": [{"name": "C", "steps": [step]}]})
    assert "test 1" in str(error.value) and "bước 1" in str(error.value)


@pytest.mark.parametrize("value", [True, "25", -56, 126, float("nan")])
def test_initial_temp_validator(value):
    with pytest.raises(grade.ScenarioError, match="initial.temp"):
        grade.validate_scenario({"version": 1, "tests": [{"name": "C", "initial": {"temp": value}, "steps": [{"wait": 1}]}]})


@pytest.mark.parametrize("data,on,text", [
    ("004f866d", 1, " 31.5"), ("005bdb3f", 1, " 22.0"),
    ("06db4f66", 1, "12:34"), ("01000000", 1, "?   "),
    ("004f866d", 0, ""), (None, 1, ""), ("e3000000", 1, "°.   "),
])
def test_seg7_decoder(data, on, text):
    assert grade.seg7_text(bytes.fromhex(data) if data else None, on) == text


def test_tone_seg7_hold_and_temp_rounding_match_reference():
    fw = SimpleNamespace(tone=2000, seg7=bytes.fromhex("004f866d"), seg7_on=1)
    assert grade.check(fw, {"all": [{"tone": {"min": 1900, "max": 2100}}, {"seg7": " 31.5 "}]})[0]
    assert not grade.check(fw, {"tone": 0})[0]
    fw.seg7_on = 0
    assert grade.check(fw, {"seg7": ""})[0]
    grade.validate_scenario({"version": 1, "tests": [{"name": "C", "initial": {"temp": -55}, "steps": [
        {"temp": 125}, {"hold": {"all": [{"tone": 0}, {"seg7": ""}]}, "for": 1}]}]})
    sent = []
    for temperature in (-5.5, 0.0005, 31.5005, 125):
        grade.run_step(SimpleNamespace(send=sent.append), {"temp": temperature})
    assert sent == [{"type": "temp", "val": int(round(t * 1000))} for t in (-5.5, 0.0005, 31.5005, 125)]
    assert grade.describe({"temp": 31.5}) == "Đặt nhiệt độ = 31.5 °C"
    assert grade.cond_text({"tone": 0}) == "buzzer tắt"


def test_runner_replays_btn_adc_temp_sync_and_preserves_zero(tmp_path):
    script = tmp_path / "record.py"
    script.write_text('''
import sys,json
print('{"type":"ready","ts":0}',flush=True)
events=[]
for line in sys.stdin:
    event=json.loads(line)
    events.append(event)
    if event.get("type")=="sync":
        print(json.dumps({"type":"record","events":events}),flush=True)
        events=[]
''', encoding="utf-8")
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.send({"type": "temp", "val": 31500})
            await runner.send({"type": "adc", "ch": 1, "val": 100})
            await runner.send({"type": "btn", "id": 2, "state": 1})
            for value in (31500, 0):
                await runner.send({"type": "temp", "val": value})
                await runner.start([sys.executable, "-u", str(script)])
                recorded = await until(queue, lambda e: e["type"] == "record")
                assert recorded["events"] == [
                    {"type": "btn", "id": 2, "state": 1},
                    {"type": "adc", "ch": 1, "val": 100},
                    {"type": "temp", "val": value}, {"type": "sync"},
                ]
                await runner.stop()
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_launch_retry_exhaustion_and_other_errors(monkeypatch):
    calls, delays = [], []
    monkeypatch.setattr(launch.time, "sleep", delays.append)
    def locked():
        calls.append(1)
        raise PermissionError("locked")
    with pytest.raises(PermissionError):
        launch.retry_launch(locked)
    assert len(calls) == 40 and delays == [0.25] * 39
    calls.clear()
    def missing():
        calls.append(1)
        raise FileNotFoundError("missing")
    with pytest.raises(FileNotFoundError):
        launch.retry_launch(missing)
    assert len(calls) == 1


def test_async_launch_retry_is_bounded(monkeypatch):
    async def scenario():
        delays = []
        async def sleep(delay):
            delays.append(delay)
        async def locked():
            raise PermissionError("locked")
        monkeypatch.setattr(launch.asyncio, "sleep", sleep)
        with pytest.raises(PermissionError):
            await launch.retry_launch_async(locked)
        assert delays == [0.25] * 39
    asyncio.run(scenario())


def test_runner_recovers_from_permission_error(mock_script, monkeypatch):
    original = asyncio.create_subprocess_exec
    attempts = []
    async def transient(*args, **kwargs):
        attempts.append(1)
        if len(attempts) < 3:
            raise PermissionError("transient lock")
        return await original(*args, **kwargs)
    monkeypatch.setattr(asyncio, "create_subprocess_exec", transient)
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.start(mock_script)
            process = runner.process
            await until(queue, lambda e: e["type"] == "ready")
            await runner.stop()
            assert process.returncode is not None and len(attempts) == 3
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_grader_retries_launch_and_initial_temp_conversion(tmp_path, monkeypatch):
    script = tmp_path / "grade-input.py"
    script.write_text('''
import json,sys
print('{"type":"ready","ts":0,"clock":"virtual"}',flush=True)
temperature=None
for line in sys.stdin:
    event=json.loads(line)
    if event["type"]=="temp": temperature=event["val"]
    if event["type"]=="run":
        print(json.dumps({"type":"uart_tx","text":str(temperature),"ts":0}),flush=True)
        print(json.dumps({"type":"time","t":event["until"]}),flush=True)
''', encoding="utf-8")
    original = grade.subprocess.Popen
    attempts = []
    def transient(*args, **kwargs):
        attempts.append(1)
        if len(attempts) < 3:
            raise PermissionError("transient lock")
        return original(*args, **kwargs)
    monkeypatch.setattr(grade.subprocess, "Popen", transient)
    result = grade.run_test([sys.executable, "-u", str(script)], dict(os.environ), {
        "name": "C", "initial": {"temp": -5.5}, "steps": [
            {"wait": 1}, {"expect": {"uart": "-5500"}}]}, 1)
    assert result["passed"] and len(attempts) == 3, result


def test_cleanup_ignores_executable_lock():
    def locked():
        raise PermissionError("AV still holds file after process exit")
    CompiledProgram(Path("unused.exe"), _directory=SimpleNamespace(cleanup=locked)).cleanup()


@pytest.fixture
def native_server():
    try:
        find_compiler()
    except CompilationError as exc:
        pytest.skip(str(exc))
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    app = create_app(warm_pool=False)
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False, lifespan="on"))
    thread = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True)
    thread.start()
    end = time.monotonic() + 10
    while not server.started and thread.is_alive() and time.monotonic() < end:
        time.sleep(0.01)
    try:
        assert server.started
        yield f"http://127.0.0.1:{port}", f"ws://127.0.0.1:{port}/ws"
    finally:
        server.should_exit = True
        thread.join(timeout=15)
        sock.close()
        assert not thread.is_alive()


async def ws_until(ws, predicate, timeout=2):
    async def receive():
        while True:
            event = json.loads(await ws.recv())
            assert not (event.get("type") == "status" and event.get("state") == "error"), event
            if predicate(event):
                return event
    return await asyncio.wait_for(receive(), timeout)


# Multi-board examples are exercised by test_phase_g1; these cases compile one board.
EXAMPLES = [e for e in list_examples() if not e.get("multi")]


@pytest.mark.parametrize("example", [e for e in EXAMPLES if "thermo" in e["name"]], ids=lambda e: e["board"])
def test_real_temperature_examples_over_http_ws(native_server, example):
    board = example["board"]
    async def scenario():
        base, url = native_server
        async with httpx.AsyncClient(base_url=base, timeout=60) as http, websockets.connect(url) as ws:
            try:
                result = (await http.post("/api/run", json={"code": example["code"], "board": board})).json()
                assert result["ok"], result
                await ws_until(ws, lambda e: e["type"] == "ready", 5)
                for temperature, data, frequency in ((31500, "004f866d", 2000), (22000, "005bdb3f", 0)):
                    await ws.send(json.dumps({"type": "temp", "val": temperature}))
                    seen_seg7 = seen_tone = False
                    deadline = asyncio.get_running_loop().time() + 2
                    while not (seen_seg7 and seen_tone):
                        event = await ws_until(ws, lambda e: e["type"] in ("tone", "seg7"), deadline - asyncio.get_running_loop().time())
                        assert "ts" in event
                        seen_seg7 |= event["type"] == "seg7" and event.get("data") == data and event.get("on") == 1
                        seen_tone |= event["type"] == "tone" and event.get("freq") == frequency
            finally:
                assert (await http.post("/api/stop")).json() == {"ok": True}
    asyncio.run(scenario())


def test_real_temp_replay_first_read_over_http_ws(native_server):
    async def scenario():
        base, url = native_server
        async with httpx.AsyncClient(base_url=base, timeout=60) as http, websockets.connect(url) as ws:
            try:
                await ws.send(json.dumps({"type": "temp", "val": 31500}))
                await ws.send(json.dumps({"type": "temp", "val": True}))
                await ws.send(json.dumps({"type": "temp", "val": 125001}))
                # A short transport barrier lets the server cache the WS input before HTTP run.
                await asyncio.sleep(0.05)
                code = '#include "vhal.h"\nint main(void) {vhal_init();printf("first=%d\\n",vhal_temp_read_mc());for(;;)vhal_delay_ms(100);}'
                result = (await http.post("/api/run", json={"code": code})).json()
                assert result["ok"], result
                event = await ws_until(ws, lambda e: e["type"] == "uart_tx" and "first=" in e.get("text", ""), 5)
                assert event["text"] == "first=31500\n"
            finally:
                await http.post("/api/stop")
    asyncio.run(scenario())


def test_real_nucleo_registers_systick_over_http_ws(native_server):
    example = next(e for e in EXAMPLES if e["board"] == "nucleo_f446re" and "registers_systick" in e["name"])
    async def scenario():
        base, url = native_server
        async with httpx.AsyncClient(base_url=base, timeout=60) as http, websockets.connect(url) as ws:
            try:
                result = (await http.post("/api/run", json={"code": example["code"], "board": "nucleo_f446re"})).json()
                assert result["ok"], result
                await ws_until(ws, lambda e: e["type"] == "ready", 5)
                first = await ws_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 0)
                await ws_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] != first["val"])
                await ws.send(json.dumps({"type": "btn", "id": 0, "state": 1}))
                await ws_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 1 and e["val"] == 1)
                await ws.send(json.dumps({"type": "btn", "id": 0, "state": 0}))
                await asyncio.sleep(0.05)
                await ws.send(json.dumps({"type": "btn", "id": 0, "state": 1}))
                await ws_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 1 and e["val"] == 0)
            finally:
                await http.post("/api/stop")
    asyncio.run(scenario())

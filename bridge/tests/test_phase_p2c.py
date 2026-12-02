"""P2c: slot-based expander output, lost pulses and MCP button identity."""
import asyncio
from copy import deepcopy
import os
import queue
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import grade, projects, server
from bridge.boards import ROOT
from bridge.runner import Runner, validate_input
from bridge.tests.test_phase_g1 import files, run
from bridge.tests.test_server import ScriptProgram, receive_until


def firmware_state():
    fw = grade.VFirmware.__new__(grade.VFirmware)
    fw.servo = [None] * projects.slot_limit("servo")
    fw.gpio = [0] * projects.slot_limit("leds")
    fw.gpio_changed = [0] * projects.slot_limit("leds")
    fw.edges = [[] for _ in fw.gpio]
    fw.pwm = [0] * len(fw.gpio)
    return fw


@pytest.mark.parametrize("us", [0, -1, -1500])
@pytest.mark.parametrize("index", [0, 2, 17])
def test_lost_servo_pulse_clears_angle(us, index):
    fw = firmware_state()
    condition = dict(servo=index, min=85, max=95)
    event = dict(type="servo", id=index, us=1500, ts=1)
    if index >= 2:
        event["endpoint"] = f"PCA0:{index - 2}"
    fw._apply(event)
    assert grade.check(fw, condition)[0]
    fw._apply(dict(event, us=us, ts=2))
    assert fw.servo[index] is None
    assert not grade.check(fw, dict(servo=index, min=0, max=180))[0]
    fw._apply(dict(event, ts=3))
    assert grade.check(fw, condition)[0]


def test_servo_last_slot_and_rejected_ids():
    assert projects.slot_limit("servo") == projects.runtime().LIMITS["servo"]
    assert projects.slot_limit("servo") >= 18
    fw = firmware_state()
    grade.validate_cond(dict(servo=17, min=0, max=180), "P2c")
    fw._apply(dict(type="servo", id=17, endpoint="PCA0:15", us=2500))
    assert fw.servo[17] == 180
    before = list(fw.servo)
    for index in (18, -1, True, "17"):
        with pytest.raises(grade.ScenarioError):
            grade.validate_cond(dict(servo=index, min=0, max=180), "P2c")
        fw._apply(dict(type="servo", id=index, us=1500))
        assert fw.servo == before


@pytest.mark.parametrize("endpoint", [None, "MCP0:GPB7", "PCA0:15"])
def test_gpio_and_pwm_use_slot_not_endpoint(endpoint):
    fw = firmware_state()
    extra = {} if endpoint is None else dict(endpoint=endpoint)
    fw._apply(dict(type="gpio", pin=1, val=1, ts=12, **extra))
    fw._apply(dict(type="pwm", pin=2, duty=127, ts=13, **extra))
    assert grade.check(fw, {"gpio": 1, "is": 1})[0]
    assert fw.edges[1] == [12] and fw.gpio_changed[1] == 12
    assert fw.gpio[0] == 0 and fw.pwm[0] == 0
    assert grade.check(fw, {"pwm": 2, "is": 127})[0]


def button_wiring():
    return {"buttons": [{"pin": "MCP0:GPA0", "active_low": True},
                        {"pin": "PA1", "active_low": False},
                        {"pin": "MCP0:GPA1", "active_low": True}],
            "i2c": {"bus": "I2C1", "mcp23017": 32, "pca9685": 64}}


@pytest.mark.parametrize("change,expected", [
    ("address", [0, 1, 0]), ("remove_module", [0, 1, 0]),
    ("interrupt", [1, 1, 1]), ("pca_address", [1, 1, 1]),
    ("led", [1, 1, 1]), ("polarity", [0, 1, 1]),
    ("pin", [0, 1, 1]), ("remove_button", [1, 1, 0]),
])
def test_button_cache_identity(change, expected):
    async def check():
        r = Runner(asyncio.Queue().put)
        wiring = button_wiring()
        await r.configure_inputs("nucleo_f446re", wiring)
        # Live inputs must not acquire the offline pending-input exception.
        r.process = SimpleNamespace(returncode=None)
        for index in range(3):
            await r.send(dict(type="btn", id=index, state=1))
        changed = deepcopy(wiring)
        if change == "address":
            changed["i2c"]["mcp23017"] = 33
        elif change == "remove_module":
            changed["i2c"].pop("mcp23017")
        elif change == "interrupt":
            changed["i2c"]["mcp_int"] = dict(inta="PA0", intb="PA2")
        elif change == "pca_address":
            changed["i2c"]["pca9685"] = 65
        elif change == "led":
            changed["leds"] = ["MCP0:GPB0"]
        elif change == "polarity":
            changed["buttons"][0]["active_low"] = False
        elif change == "pin":
            changed["buttons"][0]["pin"] = "MCP0:GPA2"
        else:
            changed["buttons"].pop()
        assert await r.configure_inputs("nucleo_f446re", changed) == (expected != [1, 1, 1])
        assert r.buttons[:3] == expected
        # The stored identity is a copy of the resolved wiring.
        changed["i2c"]["mcp23017"] = 39
        assert r._input_wiring != changed
    asyncio.run(check())


def test_normalized_button_identity_ignores_spelling_and_interrupts():
    async def check():
        r = Runner(asyncio.Queue().put)
        wiring = dict.fromkeys(projects.runtime().WIRING_KEYS, False) | button_wiring()
        wiring["buttons"][0]["pin"] = "mcp00:gpa00"
        first = projects.prepare("nucleo_f446re", "int main(void){return 0;}", wiring=wiring)["wiring"]
        assert first["buttons"][0]["pin"] == "MCP0:GPA0"
        await r.configure_inputs("nucleo_f446re", first)
        r.process = SimpleNamespace(returncode=None)
        await r.send(dict(type="btn", id=0, state=1))
        wiring["buttons"][0]["pin"] = "MCP0:GPA0"
        wiring["i2c"]["mcp23017"] = dict(addr=32, inta="PA0")
        second = projects.prepare("nucleo_f446re", "int main(void){return 0;}", wiring=wiring)["wiring"]
        assert not await r.configure_inputs("nucleo_f446re", second)
        assert r.buttons[0] == 1
    asyncio.run(check())


def test_mcp_address_change_preserves_only_explicit_offline_inputs():
    async def check():
        r = Runner(asyncio.Queue().put)
        wiring = button_wiring()
        await r.configure_inputs("nucleo_f446re", wiring)
        r.process = SimpleNamespace(returncode=None)
        for index in range(3):
            await r.send(dict(type="btn", id=index, state=1))
        r.process = None
        await r.send(dict(type="btn", id=0, state=1))
        wiring["i2c"]["mcp23017"] = 33
        await r.configure_inputs("nucleo_f446re", wiring)
        assert r.buttons[:3] == [1, 1, 0]
        assert validate_input(dict(type="btn", id=0, state=True)) is None
    asyncio.run(check())


@pytest.fixture
def output_script(tmp_path):
    events = [dict(type="gpio", pin=1, endpoint="MCP0:GPB0", val=1, ts=12),
              dict(type="pwm", pin=2, endpoint="PCA0:5", duty=127, ts=13),
              dict(type="servo", id=17, endpoint="PCA0:15", us=1500, ts=14)]
    script = tmp_path / "p2c_output.py"
    script.write_text('''import json, sys
print(json.dumps(dict(type="ready", clock="virtual", ts=0)), flush=True)
events = ''' + repr(events) + '''
for line in sys.stdin:
    event = json.loads(line)
    if event["type"] == "sync":
        for output in events:
            print(json.dumps(output), flush=True)
    elif event["type"] == "run":
        print(json.dumps(dict(type="time", t=event["until"])), flush=True)
''', encoding="utf-8")
    return [sys.executable, "-u", str(script)], events


@pytest.mark.parametrize("node", ["main", "esp32_1"])
def test_endpoint_reaches_browser_with_node(output_script, files, node):
    command, events = output_script
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(command), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert run(http, files, node).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready" and e["node"] == node)
        for expected in events:
            actual = receive_until(ws, lambda e: e["type"] == expected["type"])
            assert actual == dict(expected, node=node)


def test_grading_allocates_policy_capacity_and_applies_expander_outputs(output_script):
    command, _ = output_script
    fw = grade.VFirmware(command, dict(os.environ), {}, 2)
    try:
        assert len(fw.servo) == projects.slot_limit("servo")
        fw.run_to(1)
        assert grade.check(fw, dict(servo=17, min=89, max=91))[0]
        assert grade.check(fw, {"gpio": 1, "is": 1})[0]
        assert grade.check(fw, {"pwm": 2, "is": 127})[0]
    finally:
        fw.kill()


def test_resolved_plan_keeps_all_eighteen_servo_slots():
    wiring = dict.fromkeys(projects.runtime().WIRING_KEYS, False) | {
        "servo": ["PA8", "PA9"] + [f"PCA0:{i}" for i in range(16)],
        "i2c": {"bus": "I2C1", "pca9685": 64}}
    plan = projects.prepare("nucleo_f446re", "int main(void){return 0;}", wiring=wiring)
    assert plan["wiring"]["servo"] == wiring["servo"]
    assert plan["wiring"]["servo"][17] == "PCA0:15"


P2C_EXAMPLE = ROOT / "c-runtime/examples/nucleo_f446re/17_p2c_expanders"


@pytest.mark.skipif(not P2C_EXAMPLE.is_dir(), reason="runtime P2c example chưa có")
def test_native_mcp_button_and_gpio_endpoint():
    source = [{"path": p.relative_to(P2C_EXAMPLE).as_posix(), "content": p.read_text(encoding="utf-8")}
              for p in sorted(P2C_EXAMPLE.rglob("*")) if p.is_file()]
    app = server.create_app(warm_pool=False)
    observations = queue.Queue()
    original = app.state.runner.broadcast
    async def observe(event):
        observations.put(deepcopy(event))
        await original(event)
    app.state.runner.broadcast = observe
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        result = http.post("/api/run", json=dict(files=source, board="nucleo_f446re")).json()
        assert result["ok"], result
        receive_until(ws, lambda e: e["type"] == "ready")
        # Wait until firmware configures pull-ups and interrupt baseline.
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                event = observations.get(timeout=max(.001, deadline - time.monotonic()))
            except queue.Empty:
                pytest.fail("PCA chưa phát xung sau khởi tạo")
            if event.get("type") == "servo" and event.get("us", 0) > 0:
                break
        else:
            pytest.fail("PCA chưa phát xung sau khởi tạo")
        ws.send_json(dict(type="btn", id=0, state=1))
        text, gpio = "", False
        deadline = time.monotonic() + 15
        while time.monotonic() < deadline:
            try:
                event = observations.get(timeout=max(.001, deadline - time.monotonic()))
            except queue.Empty:
                break
            if event.get("type") == "uart_tx":
                text += event.get("text", "")
            if event.get("type") == "gpio" and event.get("endpoint") == "MCP0:GPB0":
                gpio = event.get("pin") == 0 and event.get("val") == 1
            if "BTN0=1" in text and gpio:
                break
        assert "BTN0=1" in text, text
        assert gpio, "Không có gpio slot 0, endpoint MCP0:GPB0, val 1"
        assert http.post("/api/stop").json()["ok"]

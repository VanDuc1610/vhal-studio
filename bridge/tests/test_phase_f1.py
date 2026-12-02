"""F1 thin runtime APIs, resolved wiring identities, and scene transparency."""
from bridge.projects import slot_limit
import asyncio
import copy
import json
import threading
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import grade, projects, server
from bridge.boards import ROOT
from bridge.runner import Runner
from bridge.tests.conftest import install_manifest
from bridge.tests.test_server import ScriptProgram, receive_until


WIRING = {"buttons": [{"pin": "PC13", "active_low": True}], "adc": ["PA0"],
          "hx711": [{"sck": "PC0", "dt": "PC1", "scale": 420}, {"sck": "PC2", "dt": "PC3", "scale": 420}],
          "dht": {"pin": "PC10", "type": "DHT22"}, "hcsr04": {"trig": "PB12", "echo": "PB13"},
          "i2c": {"bus": "I2C1", "sda": "PB9", "scl": "PB8", "lm75": 72, "ds3231": 104}}


async def seed(runner):
    for event in ({"type": "btn", "id": 0, "state": 1}, {"type": "adc", "ch": 0, "val": 1234},
                  {"type": "weight", "ch": 0, "mg": 500000}, {"type": "weight", "ch": 1, "mg": 50000},
                  {"type": "temp", "val": 31500}, {"type": "dht", "temp": 20000, "hum": 50000},
                  {"type": "distance", "mm": 200}, {"type": "rtc", "time": "2026-01-01T00:00:00"}):
        await runner.send(event)


@pytest.mark.parametrize("key,value,cleared", [
    ("buttons", [], ["buttons"]), ("adc", ["PA1"], ["adcs"]),
    ("hx711", [WIRING["hx711"][1]], ["weight"]),
    ("dht", {"pin": "PC11", "type": "DHT22"}, ["dht"]),
    ("hcsr04", None, ["distance"]),
    ("i2c", dict(WIRING["i2c"], lm75=73), ["temp_mc"]),
    ("i2c", dict(WIRING["i2c"], ds3231=105), ["rtc"]),
    ("i2c", dict(WIRING["i2c"], ds1307=104), ["rtc"]),
    ("i2c", dict(WIRING["i2c"], bus="I2C2"), ["temp_mc", "rtc"]),
    ("i2c", dict(WIRING["i2c"], sda="PB7"), ["temp_mc", "rtc"]),
])
def test_only_changed_input_slots_are_invalidated(key, value, cleared, mock_script):
    async def scenario():
        runner = Runner(asyncio.Queue().put, monotonic=lambda: 100)
        await seed(runner)
        before = runner.input_state()
        assert not await runner.configure_inputs("nucleo_f446re", WIRING)
        assert runner.input_state() == before
        await runner.start(mock_script)
        await runner.stop()
        changed = copy.deepcopy(WIRING)
        changed[key] = value
        assert await runner.configure_inputs("nucleo_f446re", changed)
        after = runner.input_state()
        for field in before:
            if field not in cleared:
                assert after[field] == before[field]
        for field in cleared:
            assert after[field] in (None, [0] * slot_limit("buttons"), [0] * slot_limit("adc"), {"0": 0, "1": 0})
    asyncio.run(scenario())


def test_calibration_changes_preserve_cache_but_board_change_clears_all(mock_script):
    async def scenario():
        runner = Runner(asyncio.Queue().put, monotonic=lambda: 100)
        original = copy.deepcopy(WIRING)
        await runner.configure_inputs("nucleo_f446re", original)
        await seed(runner)
        await runner.start(mock_script)
        await runner.stop()
        before = runner.input_state()
        original["hx711"][0]["sck"] = "PA9"  # Stored identity must be a deep copy.
        changed = copy.deepcopy(WIRING)
        changed["hx711"][0].update(scale=123, offset=12, rate=80)
        assert not await runner.configure_inputs("nucleo_f446re", changed)
        assert runner.input_state() == before
        assert await runner.configure_inputs("nucleo_l476rg", changed)
        assert runner.buttons == [0] * slot_limit("buttons") and runner.adcs == [0] * slot_limit("adc")
        assert runner.weights == {} and runner._rtc is None
        assert runner.temp_mc is runner.dht is runner.distance is None
    asyncio.run(scenario())


def test_run_reindexes_hx711_before_ready_replay(tmp_path, mock_script, monkeypatch):
    install_manifest(tmp_path)
    plans = [copy.deepcopy(WIRING) for _ in range(3)]
    plans[1]["hx711"][0]["scale"] = 100
    plans[2]["hx711"] = [plans[2]["hx711"][1]]
    monkeypatch.setattr(server, "prepare", lambda *a, **kw: {"wiring": plans.pop(0)})
    app = server.create_app(tmp_path, lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        ws.receive_json()
        assert http.post("/api/run", json={"code": "mock"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        for ch, mg in ((0, 500000), (1, 50000)):
            ws.send_json({"type": "weight", "ch": ch, "mg": mg})
            receive_until(ws, lambda e: e["type"] == "input_state")
        assert http.post("/api/stop").json()["ok"]
        assert http.post("/api/run", json={"code": "calibration"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        assert app.state.runner.weights == {0: 500000, 1: 50000}
        assert http.post("/api/run", json={"code": "remove first"}).json()["ok"]
        state = receive_until(ws, lambda e: e["type"] == "input_state")
        assert state["weight"] == {"0": 0, "1": 0}
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json({"type": "uart_rx", "text": "barrier"})
        # Any remaining replayed weight would arrive before this barrier.
        while True:
            event = ws.receive_json()
            if event["type"] == "echo":
                assert event["event"]["type"] != "weight"
                if event["event"]["type"] == "uart_rx":
                    break


def test_new_apis_forward_runtime_without_changing_result(monkeypatch):
    catalog = {"version": 123, "parts": [{"future": [1, 2]}]}
    result = {"ok": False, "issues": [{"opaque": True}], "connections": [{"new": None}]}
    def check(board, wiring):
        assert threading.current_thread() is not threading.main_thread()
        assert (board, wiring) == ("anything", {"new": 1})
        return result
    limits = projects.runtime().LIMITS
    monkeypatch.setattr(projects, "runtime", lambda: SimpleNamespace(parts=lambda: catalog, check_wiring=check, LIMITS=limits))
    with TestClient(server.create_app(warm_pool=False)) as http:
        assert http.get("/api/parts").json() == catalog
        assert http.post("/api/wiring/check", json={"board": "anything", "wiring": {"new": 1}}).json() == result


F1 = pytest.mark.skipif(not hasattr(projects.runtime(), "parts"), reason="runtime F1 chưa có")


@F1
def test_real_parts_check_and_analysis_forwarded():
    policy = projects.runtime()
    files = [{"path": "main.c", "content": "int main(void){return 0;}"},
             {"path": "scene.json", "content": "{broken"}]
    with TestClient(server.create_app(warm_pool=False)) as http:
        assert http.get("/api/parts").json() == policy.parts()
        for wiring in ({}, {"leds": ["PA5", "PA5"]}):
            assert http.post("/api/wiring/check", json={"board": "nucleo_f446re", "wiring": wiring}).json() == policy.check_wiring("nucleo_f446re", wiring)
        for board, wiring in (("missing", {}), ("nucleo_f446re", []), ("nucleo_f446re", None),
                              ([], {}), (True, {}), (None, {})):
            error = http.post("/api/wiring/check", json={"board": board, "wiring": wiring}).json()
            assert error["ok"] is False and error["error"]
        expected = policy.analyze(files, board_hint="nucleo_f446re")
        actual = http.post("/api/project/analyze", json={"board": "nucleo_f446re", "files": files}).json()["analysis"]
        for key in ("issues", "connections", "scene"):
            assert actual[key] == expected[key]


@F1
@pytest.mark.parametrize("scene", ["{broken", json.dumps({"schema_version": 1, "instances": [], "wires": []})])
def test_scene_does_not_change_real_run_or_grade(scene):
    code = '#include "vhal.h"\nint main(void){vhal_init();for(;;)vhal_delay_ms(10);}'
    files = [{"path": "main.c", "content": code}, {"path": "scene.json", "content": scene}]
    with TestClient(server.create_app(warm_pool=False)) as http:
        assert http.post("/api/run", json={"files": files}).json()["ok"]
        assert http.post("/api/stop").json()["ok"]
    scenario = {"version": 1, "tests": [{"name": "scene transparent", "steps": [{"wait": 10}]}]}
    result = grade.grade_code(files=files, scenario=scenario)
    assert result["ok"] and result["score"] == result["max_score"] == 1, result


def test_grade_does_not_invalidate_interactive_cache(tmp_path, mock_script, monkeypatch):
    install_manifest(tmp_path)
    lab = tmp_path / "c-runtime/labs/fake"
    lab.mkdir(parents=True)
    (lab / "lab.json").write_text(json.dumps({"id": "fake", "solutions": {"generic": "x.c"}}))
    (lab / "scenario.json").write_text(json.dumps({"version": 1, "tests": [{"name": "T", "steps": [{"wait": 1}]}]}))
    monkeypatch.setattr(server, "prepare", lambda *a, **kw: {"wiring": {}})
    monkeypatch.setattr(grade, "compile_code", lambda *a, **kw: SimpleNamespace(stdout="", stderr="", executable="unused", env={}, cleanup=lambda: None))
    monkeypatch.setattr(grade, "run_test", lambda *a, **kw: {"passed": True, "earned": 1})
    app = server.create_app(tmp_path, lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http:
        async def configure():
            await app.state.runner.configure_inputs("nucleo_f446re", WIRING)
            await seed(app.state.runner)
        asyncio.run(configure())
        before = app.state.runner.input_state()
        result = http.post("/api/grade", json={"board": "generic", "lab": "fake", "code": "mock"}).json()
        assert result["ok"]
        assert app.state.runner.input_state()["weight"] == before["weight"]
        assert app.state.runner._input_board == "nucleo_f446re"
        assert app.state.runner._input_wiring == WIRING

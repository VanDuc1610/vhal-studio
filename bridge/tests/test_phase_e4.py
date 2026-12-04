"""E4 inputs and grading run independently of the runtime's E4 implementation."""

import asyncio
import copy
import json
import os
import sys
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import grade
from bridge.runner import Runner, validate_input
from bridge.server import create_app
from bridge.tests.conftest import install_manifest
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_until


@pytest.mark.parametrize("ch,mg", [(0, -5000000), (1, 50000000), (0, 0), (1, 125500)])
def test_weight_input_valid(ch, mg):
    event = {"type": "weight", "ch": ch, "mg": mg}
    assert validate_input(dict(event, extra="discard")) == event


@pytest.mark.parametrize("patch", [
    {"ch": -1}, {"ch": 2}, {"ch": True}, {"ch": 0.0}, {"ch": "0"},
    {"mg": -5000001}, {"mg": 50000001}, {"mg": True}, {"mg": 125.5},
    {"mg": "0"}, {"mg": None}, {"mg": float("nan")}, {"mg": float("inf")},
])
def test_weight_input_invalid(patch):
    assert validate_input({"type": "weight", "ch": 0, "mg": 0} | patch) is None


@pytest.mark.parametrize("value", [
    "2000-02-29T00:00:00", "2099-12-31T23:59:59", "2026-11-21T07:59:55",
])
def test_rtc_input_valid(value):
    assert validate_input({"type": "rtc", "time": value, "ts": 123}) == {"type": "rtc", "time": value}


BAD_TIMES = [
    None, 2026, True, "", "1999-12-31T23:59:59", "2100-01-01T00:00:00",
    "2026-02-29T00:00:00", "2024-02-30T00:00:00", "2026-13-01T00:00:00",
    "2026-01-00T00:00:00", "2026-01-01T24:00:00", "2026-01-01T00:60:00",
    "2026-01-01T00:00:60", "2026-1-01T00:00:00", "2026-01-01 00:00:00",
    "2026-01-01T00:00:00Z", "2026-01-01T00:00:00+07:00",
    "2026-01-01T00:00:00.000", "２０２６-01-01T00:00:00", "2026-01-01T00:00:00\n",
]


@pytest.mark.parametrize("value", BAD_TIMES)
def test_rtc_input_invalid(value):
    assert validate_input({"type": "rtc", "time": value}) is None


@pytest.fixture
def sensor_script(tmp_path):
    script = tmp_path / "cân và đồng hồ.py"
    script.write_text('''
import json, sys
print('{"type":"ready","ts":0,"clock":"virtual"}', flush=True)
# Firmware output is forwarded but must never replace the user's cached clock.
print('{"type":"rtc","time":"2031-01-01T00:00:00","ts":0}', flush=True)
events = []
for line in sys.stdin:
    event = json.loads(line)
    events.append(event)
    print(json.dumps({"type":"record","event":event}), flush=True)
    if event["type"] == "sync":
        print(json.dumps({"type":"batch","events":events}), flush=True)
        events = []
''', encoding="utf-8")
    return [sys.executable, "-u", str(script)]


def test_runner_cache_replay_rtc_ticks_and_only_user_can_set_clock(sensor_script):
    async def scenario():
        queue = asyncio.Queue()
        clock = [100.0]
        runner = Runner(queue.put, monotonic=lambda: clock[0])
        async def start():
            await runner.start(sensor_script)
            firmware_rtc = await until(queue, lambda e: e["type"] == "rtc")
            assert firmware_rtc == {"type": "rtc", "time": "2031-01-01T00:00:00", "ts": 0}
            return (await until(queue, lambda e: e["type"] == "batch"))["events"]
        try:
            # Even explicit zero is replayed; untouched channel 0 is absent.
            assert not await runner.send({"type": "weight", "ch": 1, "mg": 0})
            assert await start() == [{"type": "weight", "ch": 1, "mg": 0}, {"type": "sync"}]
            await runner.stop()
            await runner.send({"type": "rtc", "time": "2024-02-28T23:59:59"})
            await runner.send({"type": "weight", "ch": 0, "mg": -125500})
            await runner.send({"type": "weight", "ch": 0, "mg": True})
            await runner.send({"type": "rtc", "time": "2026-02-29T00:00:00"})
            clock[0] = 102.75
            expected = [{"type": "weight", "ch": 0, "mg": -125500},
                        {"type": "weight", "ch": 1, "mg": 0}]
            assert await start() == expected + [{"type": "rtc", "time": "2024-02-29T00:00:01"}, {"type": "sync"}]
            # Active input is delivered immediately without elapsed-time adjustment.
            clock[0] = 110
            event = {"type": "rtc", "time": "2026-12-31T23:59:59"}
            assert await runner.send(event)
            assert (await until(queue, lambda e: e["type"] == "record"))["event"] == event
            weight = {"type": "weight", "ch": 1, "mg": 50000000}
            assert await runner.send(weight)
            assert (await until(queue, lambda e: e["type"] == "record"))["event"] == weight
            expected[1] = weight
            await runner.stop()
            clock[0] = 111.9
            assert await start() == expected + [{"type": "rtc", "time": "2027-01-01T00:00:00"}, {"type": "sync"}]
            await runner.stop()
            # Replay must not reset the original receipt instant or lose fractions.
            clock[0] = 112.1
            assert await start() == expected + [{"type": "rtc", "time": "2027-01-01T00:00:01"}, {"type": "sync"}]
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_sensors_through_api_websocket_and_l476_manifest(tmp_path, sensor_script):
    install_manifest(tmp_path)
    path = tmp_path / "c-runtime/boards/boards.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    if not any(board["id"] == "nucleo_l476rg" for board in manifest["boards"]):
        board = copy.deepcopy(next(b for b in manifest["boards"] if b["id"] == "nucleo_f446re"))
        board.update(id="nucleo_l476rg", family="stm32l4", name="NUCLEO-L476RG")
        manifest["boards"].append(board)
        path.write_text(json.dumps(manifest), encoding="utf-8")
    app = create_app(tmp_path, lambda *a, **kw: ScriptProgram(sensor_script), warm_pool=False)
    clock = [100.0]
    app.state.runner._monotonic = lambda: clock[0]
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert ws.receive_json()["state"] == "stopped"
        boards = http.get("/api/boards").json()
        assert next(b for b in boards if b["id"] == "nucleo_l476rg")["emulator"] is None
        for endpoint in ("/api/run", "/api/grade"):
            result = http.post(endpoint, json={"code": "mock", "lab": "lab07_pet_feeder",
                                              "board": "nucleo_l476rg", "engine": "emulator"}).json()
            assert result == {"ok": False, "error": "Board nucleo_l476rg chưa có chế độ firmware thật"}
        assert http.post("/api/run", json={"code": "mock"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "rtc")
        receive_until(ws, lambda e: e["type"] == "batch")
        inputs = [{"type": "weight", "ch": 0, "mg": 123456},
                  {"type": "rtc", "time": "2026-01-01T07:59:55"}]
        for event in inputs:
            ws.send_json(event)
            assert receive_until(ws, lambda e: e["type"] == "record")["event"] == event
        # An invalid input followed by a valid barrier must produce only the barrier.
        for event in ({"type": "weight", "ch": 2, "mg": 0}, {"type": "rtc", "time": "bad"}):
            ws.send_json(event)
        ws.send_json({"type": "uart_rx", "text": "barrier"})
        assert receive_until(ws, lambda e: e["type"] == "record")["event"]["type"] == "uart_rx"
        assert http.post("/api/stop").json()["ok"]
        clock[0] = 107.5
        assert http.post("/api/run", json={"code": "again"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "rtc")
        assert receive_until(ws, lambda e: e["type"] == "batch")["events"] == [
            inputs[0], {"type": "rtc", "time": "2026-01-01T08:00:02"}, {"type": "sync"}]


def scenario(initial=None, steps=None):
    return {"version": 1, "tests": [{"name": "Cân và giờ", "initial": initial or {},
                                      "steps": steps or [{"wait": 1}]}]}


@pytest.mark.parametrize("value", [None, True, "120", -5000.001, 50000.001, float("nan"), float("inf")])
def test_scenario_weight_invalid_number(value):
    for data in (scenario({"weight": {"0": value}}), scenario(steps=[{"weight": {"ch": 0, "g": value}}])):
        with pytest.raises(grade.ScenarioError, match="khối lượng"):
            grade.validate_scenario(data)


@pytest.mark.parametrize("value", [None, {}, {"g": 1}, {"ch": 0}, {"ch": 2, "g": 0},
                                        {"ch": True, "g": 0}, {"ch": "0", "g": 0}, {"ch": 0, "g": 0, "extra": 1}])
def test_scenario_weight_invalid_step(value):
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario(steps=[{"weight": value}]))


@pytest.mark.parametrize("value", [[], None, {}, {"2": 1}, {"-1": 1}, {"x": 1}, {0: 1}])
def test_scenario_weight_invalid_initial(value):
    with pytest.raises(grade.ScenarioError, match="initial.weight"):
        grade.validate_scenario(scenario({"weight": value}))


@pytest.mark.parametrize("value", BAD_TIMES)
def test_scenario_rtc_invalid(value):
    for data in (scenario({"rtc": value}), scenario(steps=[{"rtc": value}])):
        with pytest.raises(grade.ScenarioError, match="rtc.*giờ hợp lệ"):
            grade.validate_scenario(data)


def test_grader_initial_and_steps_send_exact_time_with_rounded_mg(tmp_path):
    script = tmp_path / "grade-sensors.py"
    script.write_text('''
import json, sys
print('{"type":"ready","ts":0,"clock":"virtual"}', flush=True)
for line in sys.stdin:
    event = json.loads(line)
    if event["type"] == "run":
        print(json.dumps({"type":"time","t":event["until"]}), flush=True)
    else:
        print(json.dumps({"type":"uart_tx","text":json.dumps(event,sort_keys=True)+"\\n","ts":0}),flush=True)
''', encoding="utf-8")
    initial = {"weight": {"1": 50.0005, "0": 0}, "rtc": "2026-01-01T07:59:55"}
    steps = [{"wait": 1}, {"weight": {"ch": 0, "g": -1.2345}},
             {"weight": {"ch": 1, "g": 120.0005}}, {"rtc": "2000-02-29T23:59:59"}, {"wait": 1}]
    data = grade.validate_scenario(scenario(initial, steps))
    result = grade.run_test([sys.executable, "-u", str(script)], dict(os.environ), data["tests"][0], 2)
    assert result["passed"], result
    events = [json.loads(line) for line in result["uart"].splitlines()]
    assert events == [{"type": "weight", "ch": 0, "mg": 0},
                      {"type": "weight", "ch": 1, "mg": round(50.0005 * 1000)},
                      {"type": "rtc", "time": initial["rtc"]}, {"type": "sync"},
                      {"type": "weight", "ch": 0, "mg": round(-1.2345 * 1000)},
                      {"type": "weight", "ch": 1, "mg": round(120.0005 * 1000)},
                      {"type": "rtc", "time": "2000-02-29T23:59:59"}]
    assert grade.describe(steps[1]) == "Đặt cân 0 = -1.2345 g"
    assert grade.describe(steps[3]) == "Đặt đồng hồ DS3231 = 2000-02-29T23:59:59"
    assert grade.describe(dict(steps[3], desc="Giờ ăn")) == "Giờ ăn"


def test_scenario_accepts_weight_limits_and_leap_day():
    data = scenario({"weight": {"0": -5000, "1": 50000}, "rtc": "2000-02-29T00:00:00"},
                    [{"weight": {"ch": 0, "g": 50000}}, {"rtc": "2099-12-31T23:59:59"}])
    assert grade.validate_scenario(data) is data
    with pytest.raises(grade.ScenarioError, match="1 hành động"):
        grade.validate_scenario(scenario(steps=[{"rtc": "2026-01-01T00:00:00", "weight": {"ch": 0, "g": 0}}]))


@pytest.mark.parametrize("project", [False, True], ids=["single-code", "project-vhal"])
def test_lab_wiring_in_api_and_direct_grading_preserves_project(tmp_path, monkeypatch, project):
    install_manifest(tmp_path)
    lab = tmp_path / "c-runtime/labs/wired"
    lab.mkdir(parents=True)
    wiring = {"hx711": [{"sck": "PC0", "dt": "PC1", "scale": 420}], "i2c": {"ds3231": 104}}
    metadata = {"id": "wired", "title": "Cân", "solutions": {"nucleo_f446re": "main.c"}, "wiring": wiring}
    (lab / "lab.json").write_text(json.dumps(metadata), encoding="utf-8")
    (lab / "scenario.json").write_text(json.dumps(scenario()), encoding="utf-8")
    (lab / "README.md").write_text("Đấu dây lab", encoding="utf-8")
    code = "int main(void) { return 0; }"
    custom = {"hx711": [{"sck": "PC2", "dt": "PC3", "scale": 100}]}
    source = {"files": [{"path": "main.c", "content": code},
                        {"path": "vhal.json", "content": json.dumps({"wiring": custom})}]} if project else {"code": code}
    plans = []
    def build(*args, plan=None, **kwargs):
        # Code without a lab plan still uses the ordinary project planner.
        if plan is None:
            from bridge.projects import prepare
            plan = prepare("nucleo_f446re", args[0], kwargs.get("files"))
        plans.append(plan)
        return SimpleNamespace(executable="unused", stdout="", stderr="", env={}, cleanup=lambda: None)
    monkeypatch.setattr(grade, "compile_code", build)
    monkeypatch.setattr(grade, "run_test", lambda *a, **kw: {"passed": True, "earned": 1})
    app = create_app(tmp_path, warm_pool=False)
    with TestClient(app) as http:
        assert http.get("/api/labs").json()[0]["wiring"] == wiring
        result = http.post("/api/grade", json=dict(source, board="nucleo_f446re", lab="wired")).json()
        assert result["ok"], result
    result = grade.grade_code(**source, board="nucleo_f446re", lab="wired", root=tmp_path)
    assert result["ok"]
    assert len(plans) == 2
    for plan in plans:
        hx = plan["wiring"]["hx711"][0]
        assert hx["sck"] == ("PC2" if project else "PC0")
        assert hx["scale"] == (100 if project else 420)
        configuration = json.loads(plan["files"]["vhal.json"])
        # Runtime M6 may add the optional "board" key (spec 41.10); wiring must be preserved.
        assert configuration["wiring"] == (custom if project else wiring)
        assert set(configuration) <= {"wiring", "board"}
        assert configuration.get("board", "nucleo_f446re") == "nucleo_f446re"

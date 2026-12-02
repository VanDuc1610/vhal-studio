"""P1: atomic joystick input, per-axis replay, node state and grading."""
import asyncio
from copy import deepcopy
import json
import os
import queue
import re
import sys
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import grade, projects, server
from bridge.boards import ROOT
from bridge.runner import Runner, validate_input
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_next, receive_until
from bridge.tests.test_phase_g1 import files, policy, run


P1 = pytest.mark.skipif(projects.slot_limit("joysticks") == 0, reason="runtime P1 chưa có joysticks")


@pytest.fixture
def capacities(monkeypatch):
    # More than the production limit proves the bridge reads runtime policy.
    monkeypatch.setattr(projects.runtime(), "LIMITS", dict(projects.runtime().LIMITS, joysticks=3))


@pytest.mark.parametrize("fields", [
    {"x": 0}, {"y": 4095}, {"sw": 0}, {"sw": 1},
    {"x": 4095, "y": 0, "sw": 1}, {"x": 2048, "y": 2048},
])
def test_validate_payload_allowlist_and_runtime_limit(capacities, fields):
    payload = dict(type="joystick", id=2, **fields)
    assert validate_input(dict(payload, node="other", extra="ignored")) == payload
    assert validate_input(dict(payload, id=3)) is None


@pytest.mark.parametrize("patch", [
    {"id": -1}, {"id": 3}, {"id": True}, {"id": "0"}, {"id": 0.0},
    {"x": -1}, {"x": 4096}, {"x": True}, {"x": 1.5}, {"x": "2"}, {"x": None},
    {"y": -1}, {"y": 4096}, {"y": False}, {"y": 2.0}, {"y": None},
    {"sw": -1}, {"sw": 2}, {"sw": True}, {"sw": 1.0}, {"sw": "1"}, {"sw": None},
])
def test_invalid_event_is_atomic(capacities, patch):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.send(dict(type="joystick", id=0, x=100, y=200))
        before = r.input_state()
        sent = []
        async def write(process, events):
            sent.extend(events)
            return True
        r._write = write
        r._ready.set()
        assert not await r.send(dict(type="joystick", id=0, x=99, y=88, sw=1) | patch)
        assert r.input_state() == before
        assert not sent
    asyncio.run(check())


def test_empty_missing_id_and_unknown_fields(capacities):
    for event in ({"type": "joystick", "id": 0}, {"type": "joystick", "x": 1},
                  {"type": "joystick", "id": 0, "extra": 1}):
        assert validate_input(event) is None


def test_partial_axes_merge_and_snapshot_copy(capacities):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.send(dict(type="joystick", id=0, sw=1))
        assert r.input_state()["joysticks"] == {}
        await r.send(dict(type="joystick", id=0, x=0))
        assert r.input_state()["joysticks"] == {"0": {"x": 0, "y": 2048}}
        await r.send(dict(type="joystick", id=0, y=4095, sw=1))
        snap = r.input_state()
        assert snap["joysticks"] == {"0": {"x": 0, "y": 4095}}
        snap["joysticks"]["0"]["x"] = 123
        assert r.joysticks == {0: {"x": 0, "y": 4095}}
    asyncio.run(check())


@pytest.fixture
def joystick_script(tmp_path):
    script = tmp_path / "p1_echo.py"
    script.write_text('''import json,sys
states = {}
repeated = False
print('{"type":"ready","clock":"virtual"}', flush=True)
for line in sys.stdin:
    e = json.loads(line)
    if e['type'] == 'joystick':
        state = states.setdefault(e['id'], dict(x=2048,y=2048,sw=0))
        state.update({k:e[k] for k in ('x','y','sw') if k in e})
    if e['type'] == 'run':
        print(json.dumps({'type':'time','t':e['until']}), flush=True)
    else:
        print(json.dumps({'type':'echo','event':e,'states':states}), flush=True)
    if e['type'] == 'sync' and not repeated:
        repeated = True
        print('{"type":"ready","clock":"virtual"}', flush=True)
''', encoding="utf-8")
    return [sys.executable, "-u", str(script)]


def test_run_stop_run_replay_order_zero_sw_and_single_ready(capacities, joystick_script):
    async def check():
        q = asyncio.Queue()
        r = Runner(q.put)
        try:
            await r.send(dict(type="joystick", id=2, y=0, sw=1))
            await r.send(dict(type="joystick", id=0, x=4095, y=0))
            for cycle in range(2):
                await r.start(joystick_script)
                await until(q, lambda e: e["type"] == "ready")
                events = []
                while True:
                    echo = await until(q, lambda e: e["type"] == "echo")
                    events.append(echo["event"])
                    if echo["event"]["type"] == "sync":
                        break
                assert events == [dict(type="joystick", id=0, x=4095, y=0),
                                  dict(type="joystick", id=2, y=0), {"type": "sync"}]
                assert echo["states"]["0"] == dict(x=4095, y=0, sw=0)
                assert echo["states"]["2"] == dict(x=2048, y=0, sw=0)
                assert not r._pending_joystick_axes
                await until(q, lambda e: e["type"] == "ready")
                live = dict(type="joystick", id=0, sw=1)
                assert await r.send(dict(live, node="main", ignored=123))
                echo = await until(q, lambda e: e["type"] == "echo")
                # A repeated ready must not have queued a second replay/sync.
                assert echo["event"] == live
                assert echo["states"]["0"] == dict(x=4095, y=0, sw=1)
                await r.stop()
        finally:
            await r.stop()
    asyncio.run(check())


WIRING = {"joysticks": [{"x": "PA0", "y": "PA1", "sw": "PB0"},
                         {"x": "PC0", "y": "PC1"}]}


@pytest.mark.parametrize("field", ["x", "y", "sw", "removed"])
def test_wiring_change_clears_only_changed_slot(capacities, field):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        for i in (0, 1):
            await r.send(dict(type="joystick", id=i, x=10+i, y=20+i))
        changed = deepcopy(WIRING)
        if field == "removed":
            changed["joysticks"] = changed["joysticks"][:1]
            cleared, kept = 1, 0
        else:
            changed["joysticks"][0][field] = "PC2"
            cleared, kept = 0, 1
        assert await r.configure_inputs("board", changed)
        assert cleared not in r.joysticks
        assert r.joysticks == {kept: {"x": 10+kept, "y": 20+kept}}
        assert not await r.configure_inputs("board", changed)
    asyncio.run(check())


def test_optional_sw_metadata_and_slot_compaction(capacities):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        await r.send(dict(type="joystick", id=1, x=0))
        changed = deepcopy(WIRING)
        changed["joysticks"][1].update(sw=None, extra="metadata")
        assert not await r.configure_inputs("board", changed)
        assert r.joysticks == {1: {"x": 0}}
        changed["joysticks"] = changed["joysticks"][1:]
        assert await r.configure_inputs("board", changed)
        assert r.joysticks == {}  # Never move slot 1's value to slot 0.
    asyncio.run(check())


@pytest.mark.parametrize("board_change", [False, True])
@pytest.mark.parametrize("axis", ["x", "y"])
def test_only_stopped_axis_survives_identity_change(capacities, board_change, axis):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        for i in (0, 1):
            await r.send(dict(type="joystick", id=i, x=111, y=222))
        r.process = None
        await r.send(dict(type="joystick", id=0, **{axis: 0}))
        await r.send(dict(type="joystick", id=0, sw=1))
        changed = deepcopy(WIRING)
        changed["joysticks"][0]["sw"] = "PB2"
        assert await r.configure_inputs("other" if board_change else "board", changed)
        assert r.joysticks[0] == {axis: 0}
        assert (1 in r.joysticks) is (not board_change)
        expected = {"x": 2048, "y": 2048, axis: 0}
        assert r.input_state()["joysticks"]["0"] == expected
    asyncio.run(check())


def test_failed_spawn_does_not_consume_stopped_axis(capacities, monkeypatch):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        await r.send(dict(type="joystick", id=0, x=0))
        async def fail(*args, **kwargs):
            raise OSError("P1 expected launch failure")
        monkeypatch.setattr("bridge.runner.retry_launch_async", fail)
        with pytest.raises(OSError, match="P1 expected"):
            await r.start(["unused"])
        await r.configure_inputs("other", {})
        assert r.joysticks == {0: {"x": 0}}
    asyncio.run(check())


def test_stopped_sw_does_not_protect_old_axes(capacities):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        await r.send(dict(type="joystick", id=0, x=12, y=34))
        r.process = None
        await r.send(dict(type="joystick", id=0, sw=1))
        assert await r.configure_inputs("other", WIRING)
        assert r.joysticks == {}
        assert not r._pending_joystick_axes
    asyncio.run(check())


def test_ws_nodes_stopped_live_reconnect_and_invalid(capacities, policy, files, mock_script):
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        with http.websocket_connect("/ws") as ws, http.websocket_connect("/ws") as other:
            for sock in (ws, other):
                assert {sock.receive_json()["node"] for _ in range(2)} == {"main", "esp32_1"}
            for node, fields in (("main", {"x": 0}), ("esp32_1", {"y": 4095}),
                                 ("esp32_1", {"sw": 1})):
                event = dict(type="joystick", id=0, **fields)
                if node != "main":
                    event["node"] = node
                ws.send_json(event)
                a = receive_until(ws, lambda e: e["type"] == "input_state")
                b = receive_until(other, lambda e: e["type"] == "input_state")
                assert a == b and a["node"] == node
            assert app.state.runners["main"].joysticks == {0: {"x": 0}}
            assert app.state.runners["esp32_1"].joysticks == {0: {"y": 4095}}
            assert run(http, files, "esp32_1").json()["ok"]
            receive_until(ws, lambda e: e["type"] == "ready")
            assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="joystick", id=0, y=4095)
            ws.send_json(dict(type="joystick", node="esp32_1", id=0, x=100, sw=1))
            updates = [receive_until(ws, lambda e: e["type"] in ("input_state", "echo")) for _ in range(2)]
            updates = {e["type"]: e for e in updates}
            assert updates["input_state"]["joysticks"] == {"0": {"x": 100, "y": 4095}}
            assert updates["echo"]["event"] == dict(type="joystick", id=0, x=100, sw=1)
            # Invalid and unknown-node messages yield no echo/state. A UART
            # barrier proves the WS handler has processed both before asserting.
            ws.send_json(dict(type="joystick", node="esp32_1", id=0, x=200, y=True))
            ws.send_json(dict(type="joystick", node="missing", id=0, x=300))
            ws.send_json(dict(type="uart_rx", node="esp32_1", text="barrier"))
            barrier = receive_next(ws)
            assert barrier == dict(type="echo", node="esp32_1", event=dict(type="uart_rx", text="barrier"))
        with http.websocket_connect("/ws") as fresh:
            snapshots = {e["node"]: e["input_state"] for e in (fresh.receive_json(), fresh.receive_json())}
            assert snapshots["main"]["joysticks"] == {"0": {"x": 0, "y": 2048}}
            assert snapshots["esp32_1"]["joysticks"] == {"0": {"x": 100, "y": 4095}}
            assert "missing" not in app.state.runners


@pytest.mark.parametrize("change", ["slot", "board"])
def test_run_broadcasts_cache_invalidation(capacities, monkeypatch, mock_script, change):
    # Substitute only the resolved wiring, so this server contract runs even
    # before the runtime planner understands the new joystick family.
    resolved = deepcopy(WIRING)
    original_prepare = server.prepare
    def prepare(*args, **kwargs):
        plan = original_prepare(*args, **kwargs)
        plan["wiring"] = deepcopy(resolved)
        return plan
    monkeypatch.setattr(server, "prepare", prepare)
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert http.post("/api/run", json={"code": "mock", "board": "nucleo_f446re"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        for i in (0, 1):
            ws.send_json(dict(type="joystick", id=i, x=10+i, y=20+i))
            updates = [receive_until(ws, lambda e: e["type"] in ("input_state", "echo")) for _ in range(2)]
            assert {e["type"] for e in updates} == {"input_state", "echo"}
        assert http.post("/api/stop").json()["ok"]
        resolved["joysticks"][0]["x"] = "PA2"
        board = "nucleo_f411re" if change == "board" else "nucleo_f446re"
        assert http.post("/api/run", json={"code": "mock", "board": board}).json()["ok"]
        state = receive_until(ws, lambda e: e["type"] == "input_state")
        expected = {} if change == "board" else {"1": {"x": 11, "y": 21}}
        assert state["node"] == "main" and state["joysticks"] == expected
        receive_until(ws, lambda e: e["type"] == "ready")
        if change == "slot":
            assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="joystick", id=1, x=11, y=21)
        ws.send_json(dict(type="uart_rx", text="barrier"))
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="uart_rx", text="barrier")


def scenario(steps, initial=None):
    return {"version": 1, "tests": [{"name": "P1", "steps": steps, "initial": initial or {}}]}


@pytest.mark.parametrize("step", [
    {"joystick": 0, "x": 1}, {"joystick": None}, {"joystick": []},
    {"joystick": {}}, {"joystick": {"id": 0}}, {"joystick": {"x": 1}},
    {"joystick": {"id": True, "x": 1}}, {"joystick": {"id": 3, "x": 1}},
    {"joystick": {"id": 0, "x": 4096}}, {"joystick": {"id": 0, "x": 1, "y": True}},
    {"joystick": {"id": 0, "sw": False}}, {"joystick": {"id": 0, "sw": 2}},
    {"joystick": {"id": 0, "x": 1, "extra": 0}},
    {"joystick": {"id": 0, "x": 1}, "y": 1},
])
def test_bad_grading_steps_vietnamese(capacities, step):
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario([step]))


def test_grading_step_sends_once_without_wait_or_release(capacities):
    sent = []
    fw = SimpleNamespace(now=37, send=sent.append)
    step = {"joystick": {"id": 2, "x": 0, "y": 4095, "sw": 1}}
    grade.validate_scenario(scenario([step]))
    assert grade.run_step(fw, step) is None
    assert fw.now == 37
    assert sent == [dict(type="joystick", id=2, x=0, y=4095, sw=1)]
    assert "joystick2" in grade.describe(step)
    assert grade.describe(dict(step, desc="Nhấn cần")) == "Nhấn cần"
    with pytest.raises(grade.ScenarioError, match="initial"):
        grade.validate_scenario(scenario([step], {"joystick": {"id": 0, "x": 1}}))


def test_each_grading_test_has_fresh_defaults_and_partial_merge(capacities, tmp_path):
    script = tmp_path / "p1_grade.py"
    script.write_text('''import json,sys
state = dict(x=2048,y=2048,sw=0)
print('{"type":"ready","clock":"virtual"}', flush=True)
for line in sys.stdin:
    e = json.loads(line)
    if e['type'] == 'joystick':
        state.update({k:e[k] for k in ('x','y','sw') if k in e})
    if e['type'] in ('sync','joystick'):
        print(json.dumps({'type':'uart_tx','text':json.dumps(state)+'\\n'}),flush=True)
    if e['type'] == 'run':
        print(json.dumps({'type':'time','t':e['until']}),flush=True)
''', encoding="utf-8")
    steps = [{"joystick": {"id": 0, "x": 0, "sw": 1}},
             {"joystick": {"id": 0, "y": 4095}}, {"wait": 1}]
    sc = grade.validate_scenario(scenario(steps))
    for _ in range(2):
        report = grade.run_test([sys.executable, "-u", str(script)], dict(os.environ), sc["tests"][0], 2)
        assert report["passed"], report
        assert report["t_end"] == 1
        assert [json.loads(s) for s in report["uart"].splitlines()] == [
            dict(x=2048, y=2048, sw=0), dict(x=0, y=2048, sw=1), dict(x=0, y=4095, sw=1)]


def test_v3_project_still_runs_with_empty_joysticks(mock_script):
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    source = [{"path": "main.c", "content": "int main(void){return 0;}"},
              {"path": "vhal.json", "content": json.dumps({"board": "nucleo_f446re", "wiring": "default"})}]
    before = deepcopy(source)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert ws.receive_json()["input_state"]["joysticks"] == {}
        assert http.post("/api/run", json={"files": source, "board": "nucleo_f446re"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type="adc", ch=0, val=0))
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="adc", ch=0, val=0)
        assert app.state.runner.input_state()["joysticks"] == {}
    assert source == before


@P1
def test_native_p1_example_x_measurement_changes():
    path = ROOT / "c-runtime/examples/nucleo_f446re/13_p1_inputs_mix"
    if path.is_dir():
        source = {"files": [{"path": p.relative_to(path).as_posix(), "content": p.read_text(encoding="utf-8")}
                            for p in sorted(path.rglob("*")) if p.is_file()]}
    else:
        source = {"code": path.with_suffix(".c").read_text(encoding="utf-8")}
    app = server.create_app(warm_pool=False)
    observations = queue.Queue()
    original = app.state.runner.broadcast
    async def observe(event):
        observations.put(event)
        await original(event)
    app.state.runner.broadcast = observe
    def wait_for(predicate):
        deadline = time.monotonic() + 15
        seen = []
        while time.monotonic() < deadline:
            try:
                event = observations.get(timeout=max(.001, deadline-time.monotonic()))
            except queue.Empty:
                break
            seen.append(event)
            if predicate(event):
                return event
        pytest.fail(f"Không thấy số đo X mong đợi: {seen}")
    def wait_measurement(pan):
        # The example prints PAN = X*180/4095 and TILT = Y*180/4095.
        # Join UART fragments because HAL may transmit one character at a time.
        text = []
        def measured(event):
            if event.get("type") == "uart_tx":
                text.append(event.get("text", ""))
            return re.search(rf"\bPAN\s+{pan}\s+TILT\s+90\b", "".join(text))
        return wait_for(measured)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        result = http.post("/api/run", json=dict(source, board="nucleo_f446re")).json()
        assert result["ok"], result
        wait_for(lambda e: e["type"] == "ready")
        wait_measurement(90)
        ws.send_json(dict(type="joystick", id=0, x=4095))
        wait_measurement(180)
        assert http.post("/api/stop").json()["ok"]

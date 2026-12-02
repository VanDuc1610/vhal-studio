"""P2b: atomic measurement inputs, sparse replay, node state and grading."""
import asyncio
from copy import deepcopy
import json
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
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_next, receive_until
from bridge.tests.test_phase_g1 import files, policy, run


LIMITS = [("ads1115", f"a{i}", -300, 6000) for i in range(4)] + [
    ("ina219", "bus_mv", 0, 26000), ("ina219", "current_ma", -3200, 3200)]
WIRING = {"i2c": {"bus": "I2C1", "ads1115": 72, "ina219": 64}}
DEFAULTS = dict(ads1115=dict(a0=0, a1=0, a2=0, a3=0),
                ina219=dict(bus_mv=5000, current_ma=0))
VALUES = dict(ads1115=dict(a0=1234, a1=-300, a2=6000, a3=42),
              ina219=dict(bus_mv=12000, current_ma=-500))
P2B = pytest.mark.skipif(
    not {"ads1115", "ina219"}.issubset({p["type"] for p in projects.parts()["parts"]}),
    reason="runtime P2b chưa có ads1115/ina219")


@pytest.mark.parametrize("kind,field,low,high", LIMITS)
def test_valid_limits_and_payload_allowlist(kind, field, low, high):
    for value in (low, 0, high):
        payload = {"type": kind, field: value}
        assert validate_input(dict(payload, node="other", extra=123, id=99)) == payload


@pytest.mark.parametrize("kind,field,low,high", LIMITS)
@pytest.mark.parametrize("bad", ["low", "high", True, False, 1.0, "1", None, [], {}])
def test_invalid_field_rejects_entire_message(kind, field, low, high, bad):
    if bad == "low":
        bad = low - 1
    elif bad == "high":
        bad = high + 1
    async def check():
        r = Runner(asyncio.Queue().put)
        valid = VALUES[kind]
        await r.send(dict(valid, type=kind))
        before = r.input_state()
        pending = set(r._pending_i2c_fields)
        sent = []
        async def write(process, events):
            sent.extend(events)
            return True
        r._write = write
        r._ready.set()
        assert not await r.send(dict(valid, type=kind) | {field: bad})
        assert r.input_state() == before
        assert r._pending_i2c_fields == pending
        assert sent == []
    asyncio.run(check())


@pytest.mark.parametrize("kind", ["ads1115", "ina219"])
def test_at_least_one_known_field(kind):
    assert validate_input({"type": kind}) is None
    assert validate_input(dict(type=kind, extra=1)) is None


def test_sparse_field_merge_zero_and_snapshot_copy():
    async def check():
        r = Runner(asyncio.Queue().put)
        assert r.input_state()["ads1115"] == r.input_state()["ina219"] == {}
        await r.send(dict(type="ads1115", a0=0))
        assert r.input_state()["ads1115"] == dict(a0=0)
        await r.send(dict(type="ads1115", a1=-300, a2=6000, a3=0))
        await r.send(dict(type="ads1115", a2=1234))
        await r.send(dict(type="ina219", bus_mv=26000))
        await r.send(dict(type="ina219", current_ma=0))
        snap = r.input_state()
        assert snap["ads1115"] == dict(a0=0, a1=-300, a2=1234, a3=0)
        assert snap["ina219"] == dict(bus_mv=26000, current_ma=0)
        snap["ads1115"]["a0"] = 55
        snap["ina219"].clear()
        assert r.input_state()["ads1115"]["a0"] == 0
        assert r.input_state()["ina219"] == dict(bus_mv=26000, current_ma=0)
    asyncio.run(check())


@pytest.fixture
def sensor_script(tmp_path):
    script = tmp_path / "p2b_echo.py"
    script.write_text('''import json,sys
states = dict(ads1115=dict(a0=0,a1=0,a2=0,a3=0),ina219=dict(bus_mv=5000,current_ma=0))
repeated = False
print('{"type":"ready","clock":"virtual"}', flush=True)
for line in sys.stdin:
    e = json.loads(line)
    kind = e['type']
    if kind in states:
        states[kind].update({k:v for k,v in e.items() if k != 'type'})
    if kind in ('sync','ads1115','ina219'):
        print(json.dumps({'type':'uart_tx','text':json.dumps(states)+'\\n'}),flush=True)
    if kind == 'run':
        print(json.dumps({'type':'time','t':e['until']}),flush=True)
    else:
        print(json.dumps({'type':'echo','event':e,'states':states}),flush=True)
    if kind == 'sync' and not repeated:
        repeated = True
        print('{"type":"ready","clock":"virtual"}', flush=True)
''', encoding="utf-8")
    return [sys.executable, "-u", str(script)]


def test_run_stop_run_replays_before_sync_once_and_sanitizes_live(sensor_script):
    async def check():
        q = asyncio.Queue()
        r = Runner(q.put)
        try:
            await r.send(dict(type="ads1115", a0=1234))
            await r.send(dict(type="ads1115", a3=0))
            await r.send(dict(type="ina219", current_ma=0))
            for _ in range(2):
                await r.start(sensor_script)
                await until(q, lambda e: e["type"] == "ready")
                events = []
                while True:
                    echo = await until(q, lambda e: e["type"] == "echo")
                    events.append(echo["event"])
                    if echo["event"]["type"] == "sync":
                        break
                assert events == [dict(type="ads1115", a0=1234, a3=0),
                                  dict(type="ina219", current_ma=0), dict(type="sync")]
                assert echo["states"]["ads1115"] == dict(a0=1234, a1=0, a2=0, a3=0)
                assert echo["states"]["ina219"] == DEFAULTS["ina219"]
                assert not r._pending_i2c_fields
                await until(q, lambda e: e["type"] == "ready")
                assert await r.send(dict(type="ina219", current_ma=0, node="main", ignored=True))
                assert (await until(q, lambda e: e["type"] == "echo"))["event"] == dict(type="ina219", current_ma=0)
                await r.stop()
        finally:
            await r.stop()
    asyncio.run(check())


@pytest.mark.parametrize("change", ["ads1115", "ina219", "remove_ads", "remove_ina", "bus", "sda", "scl", "board"])
def test_identity_change_clears_only_affected_device(change):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        for kind, values in VALUES.items():
            await r.send(dict(type=kind, **values))
        assert not await r.configure_inputs("board", deepcopy(WIRING))
        changed = deepcopy(WIRING)
        affected = set(VALUES)
        if change.startswith("remove_"):
            affected = {"ads1115" if change == "remove_ads" else "ina219"}
            del changed["i2c"][next(iter(affected))]
        elif change in VALUES:
            affected = {change}
            changed["i2c"][change] = 73 if change == "ads1115" else 65
        elif change != "board":
            changed["i2c"][change] = "I2C2" if change == "bus" else "PB9"
        board = "other" if change == "board" else "board"
        assert await r.configure_inputs(board, changed)
        for kind, values in VALUES.items():
            assert r.input_state()[kind] == ({} if kind in affected else values)
        assert not await r.configure_inputs(board, changed)
    asyncio.run(check())


@pytest.mark.parametrize("board_change", [False, True])
@pytest.mark.parametrize("kind,field,low,high", LIMITS)
def test_only_fields_set_while_stopped_survive_identity_change(board_change, kind, field, low, high):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        for device, values in VALUES.items():
            await r.send(dict(type=device, **values))
        r.process = None
        await r.send({"type": kind, field: 0})
        changed = deepcopy(WIRING)
        changed["i2c"].update(ads1115=73, ina219=65)
        await r.configure_inputs("other" if board_change else "board", changed)
        assert r.input_state()[kind] == {field: 0}
        assert r.input_state()["ina219" if kind == "ads1115" else "ads1115"] == {}
    asyncio.run(check())


def test_failed_spawn_preserves_next_run_fields(monkeypatch):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        await r.send(dict(type="ads1115", a0=0, a3=-300))
        await r.send(dict(type="ina219", bus_mv=0, current_ma=0))
        async def fail(*args, **kwargs):
            raise OSError("P2b expected launch failure")
        monkeypatch.setattr("bridge.runner.retry_launch_async", fail)
        with pytest.raises(OSError, match="P2b expected"):
            await r.start(["unused"])
        await r.configure_inputs("other", {})
        assert r.input_state()["ads1115"] == dict(a0=0, a3=-300)
        assert r.input_state()["ina219"] == dict(bus_mv=0, current_ma=0)
    asyncio.run(check())


def test_ws_nodes_stopped_live_reconnect_and_invalid(policy, files, mock_script):
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        with http.websocket_connect("/ws") as ws, http.websocket_connect("/ws") as other:
            for sock in (ws, other):
                assert {sock.receive_json()["node"] for _ in range(2)} == {"main", "esp32_1"}
            for node, kind, fields in [("main", "ads1115", dict(a0=0)),
                                       ("esp32_1", "ads1115", dict(a1=-300)),
                                       ("esp32_1", "ina219", dict(current_ma=0))]:
                event = dict(type=kind, **fields)
                if node != "main":
                    event["node"] = node
                ws.send_json(event)
                a = receive_until(ws, lambda e: e["type"] == "input_state")
                b = receive_until(other, lambda e: e["type"] == "input_state")
                assert a == b and a["node"] == node
                assert a[kind] == fields
            assert run(http, files, "esp32_1").json()["ok"]
            receive_until(ws, lambda e: e["type"] == "ready")
            for payload in [dict(type="ads1115", a1=-300), dict(type="ina219", current_ma=0)]:
                assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == payload
            ws.send_json(dict(type="ads1115", node="esp32_1", a0=1234, extra=1))
            updates = [receive_until(ws, lambda e: e["type"] in ("input_state", "echo")) for _ in range(2)]
            updates = {e["type"]: e for e in updates}
            assert updates["input_state"]["ads1115"] == dict(a0=1234, a1=-300)
            assert updates["echo"]["event"] == dict(type="ads1115", a0=1234)
            ws.send_json(dict(type="ina219", node="esp32_1", bus_mv=26000, current_ma=-3200, extra=1))
            updates = [receive_until(ws, lambda e: e["type"] in ("input_state", "echo")) for _ in range(2)]
            updates = {e["type"]: e for e in updates}
            assert updates["input_state"]["ina219"] == dict(bus_mv=26000, current_ma=-3200)
            assert updates["echo"]["event"] == dict(type="ina219", bus_mv=26000, current_ma=-3200)
            ws.send_json(dict(type="ads1115", node="esp32_1", a0=1, a3=True))
            ws.send_json(dict(type="ina219", node="missing", current_ma=10))
            ws.send_json(dict(type="ina219", node="esp32_1", bus_mv=100, current_ma=3201))
            ws.send_json(dict(type="uart_rx", node="esp32_1", text="barrier"))
            barrier = receive_next(ws)
            assert barrier == dict(type="echo", node="esp32_1", event=dict(type="uart_rx", text="barrier"))
        with http.websocket_connect("/ws") as fresh:
            snapshots = {e["node"]: e["input_state"] for e in (fresh.receive_json(), fresh.receive_json())}
            assert snapshots["main"]["ads1115"] == dict(a0=0)
            assert snapshots["main"]["ina219"] == {}
            assert snapshots["esp32_1"]["ads1115"] == dict(a0=1234, a1=-300)
            assert snapshots["esp32_1"]["ina219"] == dict(bus_mv=26000, current_ma=-3200)
            assert "missing" not in app.state.runners


@pytest.mark.parametrize("kind,address", [("ads1115", 73), ("ina219", 65)])
def test_run_broadcasts_address_cache_invalidation(monkeypatch, mock_script, kind, address):
    resolved = deepcopy(WIRING)
    original_prepare = server.prepare
    def prepare(*args, **kwargs):
        plan = original_prepare(*args, **kwargs)
        plan["wiring"] = deepcopy(resolved)
        return plan
    monkeypatch.setattr(server, "prepare", prepare)
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        request = dict(code="mock", board="nucleo_f446re")
        assert http.post("/api/run", json=request).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type=kind, **VALUES[kind]))
        for _ in range(2):
            receive_until(ws, lambda e: e["type"] in ("input_state", "echo"))
        assert http.post("/api/stop").json()["ok"]
        resolved["i2c"][kind] = address
        assert http.post("/api/run", json=request).json()["ok"]
        state = receive_until(ws, lambda e: e["type"] == "input_state")
        assert state["node"] == "main" and state[kind] == {}
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type="uart_rx", text="barrier"))
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="uart_rx", text="barrier")


def scenario(steps):
    return {"version": 1, "tests": [{"name": "P2b", "steps": steps}]}


@pytest.mark.parametrize("kind", ["ads1115", "ina219"])
@pytest.mark.parametrize("value", [None, [], {}, 1, "1", {"extra": 1}])
def test_bad_grading_shapes_vietnamese(kind, value):
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario([{kind: value}]))


@pytest.mark.parametrize("kind,field,low,high", LIMITS)
@pytest.mark.parametrize("bad", ["low", "high", True, False, 1.0, "1", None, [], {}])
def test_bad_grading_fields_vietnamese(kind, field, low, high, bad):
    if bad == "low":
        bad = low - 1
    elif bad == "high":
        bad = high + 1
    fields = dict(VALUES[kind])
    fields[field] = bad
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario([{kind: fields}]))


@pytest.mark.parametrize("step", [
    {"ads1115": {"a0": 1, "extra": 2}}, {"ads1115": {"a0": 1}, "a1": 2},
    {"ina219": {"current_ma": 1, "node": "main"}}, {"ina219": {"bus_mv": 1}, "current_ma": 2},
    {"ads1115": {"a0": 1}, "ina219": {"bus_mv": 1}},
])
def test_bad_grading_unknown_keys_and_multiple_actions(step):
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario([step]))


@pytest.mark.parametrize("kind,field,low,high", LIMITS)
def test_grading_step_sends_once_without_time_change(kind, field, low, high):
    for value in (low, 0, high):
        sent = []
        fw = SimpleNamespace(now=37, send=sent.append)
        step = {kind: {field: value}}
        grade.validate_scenario(scenario([step]))
        assert grade.run_step(fw, step) is None
        assert sent == [{"type": kind, field: value}]
        assert fw.now == 37
        assert kind in grade.describe(step)
        assert grade.describe(dict(step, desc="Đặt cảm biến")) == "Đặt cảm biến"


def test_each_grading_test_starts_with_defaults_and_merges_partial_fields(sensor_script):
    steps = [{"ads1115": {"a0": 1234}}, {"ads1115": {"a1": -300, "a2": 6000, "a3": 0}},
             {"ina219": {"bus_mv": 0}}, {"ina219": {"current_ma": -3200}}, {"wait": 1}]
    tests = grade.validate_scenario({"version": 1, "tests": [
        {"name": "changed", "steps": steps}, {"name": "fresh", "steps": [{"wait": 1}]}]})["tests"]
    for test in tests:
        report = grade.run_test(sensor_script, dict(os.environ), test, 2)
        assert report["passed"], report
        assert report["t_end"] == 1
        observed = [json.loads(s) for s in report["uart"].splitlines()]
        expected = [deepcopy(DEFAULTS)]
        if test["name"] == "changed":
            for step in steps[:-1]:
                state = deepcopy(expected[-1])
                kind = next(iter(step))
                state[kind].update(step[kind])
                expected.append(state)
        assert observed == expected


@pytest.mark.parametrize("change", ["ads1115", "ina219", "bme280", "bh1750"])
def test_p2a_and_p2b_caches_are_independent(change):
    async def check():
        r = Runner(asyncio.Queue().put)
        wiring = deepcopy(WIRING)
        wiring["i2c"].update(bme280=118, bh1750=35)
        await r.configure_inputs("board", wiring)
        r.process = SimpleNamespace(returncode=None)
        values = dict(VALUES, bme280=dict(temp=30000), bh1750=dict(lux=0))
        for kind, fields in values.items():
            await r.send(dict(type=kind, **fields))
        wiring["i2c"][change] = dict(ads1115=73, ina219=65, bme280=119, bh1750=92)[change]
        await r.configure_inputs("board", wiring)
        for kind, fields in values.items():
            assert r.input_state()[kind] == ({} if kind == change else fields)
    asyncio.run(check())


def test_v5_project_still_runs_with_empty_measurement_state(mock_script):
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    source = [{"path": "main.c", "content": "int main(void){return 0;}"},
              {"path": "vhal.json", "content": json.dumps({"board": "nucleo_f446re", "wiring": "default"})}]
    before = deepcopy(source)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        snap = ws.receive_json()["input_state"]
        assert snap["ads1115"] == snap["ina219"] == {}
        assert http.post("/api/run", json=dict(files=source, board="nucleo_f446re")).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type="adc", ch=0, val=0))
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="adc", ch=0, val=0)
        assert app.state.runner.input_state()["ads1115"] == {}
        assert app.state.runner.input_state()["ina219"] == {}
    assert source == before


@P2B
def test_native_p2b_example_a0_changes():
    path = ROOT / "c-runtime/examples/nucleo_f446re/15_p2b_measure"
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
    def wait_measurement(expected):
        deadline = time.monotonic() + 15
        text = ""
        while time.monotonic() < deadline:
            try:
                event = observations.get(timeout=max(.001, deadline - time.monotonic()))
            except queue.Empty:
                break
            if event.get("type") == "uart_tx":
                text += event.get("text", "")
                if expected in text:
                    return
        pytest.fail(f"Không thấy {expected}: {text}")
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        result = http.post("/api/run", json=dict(source, board="nucleo_f446re")).json()
        assert result["ok"], result
        wait_measurement("A0=0mV")
        ws.send_json(dict(type="ads1115", a0=1234))
        wait_measurement("A0=1234mV")
        assert http.post("/api/stop").json()["ok"]

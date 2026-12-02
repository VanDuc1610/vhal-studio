"""P2a: atomic I2C sensor inputs, sparse replay, node state and grading."""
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


LIMITS = [("bme280", "temp", -40000, 85000), ("bme280", "hum", 0, 100000),
          ("bme280", "press", 30000, 110000), ("bh1750", "lux", 0, 100000)]
WIRING = {"i2c": {"bus": "I2C1", "bme280": 118, "bh1750": 35}}
P2A = pytest.mark.skipif(
    not any(p["type"] == "bme280" for p in projects.parts()["parts"]),
    reason="runtime P2a chưa có bme280")


@pytest.mark.parametrize("kind,field,low,high", LIMITS)
def test_valid_limits_and_payload_allowlist(kind, field, low, high):
    for value in (low, high):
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
        valid = dict(temp=25000, hum=50000, press=101325) if kind == "bme280" else dict(lux=100)
        await r.send(dict(valid, type=kind))
        before = r.input_state()
        sent = []
        async def write(process, events):
            sent.extend(events)
            return True
        r._write = write
        r._ready.set()
        assert not await r.send(dict(valid, type=kind) | {field: bad})
        assert r.input_state() == before
        assert sent == []
    asyncio.run(check())


@pytest.mark.parametrize("kind", ["bme280", "bh1750"])
def test_at_least_one_known_field(kind):
    assert validate_input({"type": kind}) is None
    assert validate_input(dict(type=kind, extra=1)) is None


def test_sparse_field_merge_zero_and_snapshot_copy():
    async def check():
        r = Runner(asyncio.Queue().put)
        assert r.input_state()["bme280"] == r.input_state()["bh1750"] == {}
        await r.send(dict(type="bme280", temp=0))
        assert r.input_state()["bme280"] == {"temp": 0}
        await r.send(dict(type="bme280", hum=0, press=110000))
        await r.send(dict(type="bh1750", lux=0))
        snap = r.input_state()
        assert snap["bme280"] == dict(temp=0, hum=0, press=110000)
        assert snap["bh1750"] == dict(lux=0)
        snap["bme280"]["temp"] = 55
        snap["bh1750"].clear()
        assert r.input_state()["bme280"]["temp"] == 0
        assert r.input_state()["bh1750"] == dict(lux=0)
    asyncio.run(check())


@pytest.fixture
def sensor_script(tmp_path):
    script = tmp_path / "p2a_echo.py"
    script.write_text('''import json,sys
states = dict(bme280=dict(temp=25000,hum=50000,press=101325),bh1750=dict(lux=100))
repeated = False
print('{"type":"ready","clock":"virtual"}', flush=True)
for line in sys.stdin:
    e = json.loads(line)
    kind = e['type']
    if kind in states:
        states[kind].update({k:v for k,v in e.items() if k != 'type'})
    if kind in ('sync','bme280','bh1750'):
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
            await r.send(dict(type="bme280", temp=30000))
            await r.send(dict(type="bme280", hum=0))
            await r.send(dict(type="bh1750", lux=0))
            for _ in range(2):
                await r.start(sensor_script)
                await until(q, lambda e: e["type"] == "ready")
                events = []
                while True:
                    echo = await until(q, lambda e: e["type"] == "echo")
                    events.append(echo["event"])
                    if echo["event"]["type"] == "sync":
                        break
                assert events == [dict(type="bme280", temp=30000, hum=0),
                                  dict(type="bh1750", lux=0), dict(type="sync")]
                assert echo["states"]["bme280"] == dict(temp=30000, hum=0, press=101325)
                assert not r._pending_i2c_fields
                await until(q, lambda e: e["type"] == "ready")
                assert await r.send(dict(type="bh1750", lux=0, node="main", ignored=True))
                assert (await until(q, lambda e: e["type"] == "echo"))["event"] == dict(type="bh1750", lux=0)
                await r.stop()
        finally:
            await r.stop()
    asyncio.run(check())


@pytest.mark.parametrize("change", ["bme280", "bh1750", "removed", "bus", "sda", "board"])
def test_identity_change_clears_only_affected_device(change):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        await r.send(dict(type="bme280", temp=30000, hum=60000, press=100000))
        await r.send(dict(type="bh1750", lux=5))
        assert not await r.configure_inputs("board", deepcopy(WIRING))
        changed = deepcopy(WIRING)
        if change == "removed":
            del changed["i2c"]["bme280"]
        elif change in ("bme280", "bh1750"):
            changed["i2c"][change] = 119 if change == "bme280" else 92
        elif change != "board":
            changed["i2c"][change] = "I2C2" if change == "bus" else "PB9"
        assert await r.configure_inputs("other" if change == "board" else "board", changed)
        snap = r.input_state()
        assert snap["bme280"] == (dict(temp=30000, hum=60000, press=100000) if change == "bh1750" else {})
        assert snap["bh1750"] == (dict(lux=5) if change in ("bme280", "removed") else {})
        assert not await r.configure_inputs("other" if change == "board" else "board", changed)
    asyncio.run(check())


@pytest.mark.parametrize("board_change", [False, True])
@pytest.mark.parametrize("kind,field,value", [("bme280", "temp", 0), ("bme280", "hum", 0),
                                             ("bme280", "press", 30000), ("bh1750", "lux", 0)])
def test_only_fields_set_while_stopped_survive_identity_change(board_change, kind, field, value):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = SimpleNamespace(returncode=None)
        await r.send(dict(type="bme280", temp=30000, hum=60000, press=100000))
        await r.send(dict(type="bh1750", lux=5))
        r.process = None
        await r.send({"type": kind, field: value})
        changed = deepcopy(WIRING)
        changed["i2c"].update(bme280=119, bh1750=92)
        await r.configure_inputs("other" if board_change else "board", changed)
        assert r.input_state()[kind] == {field: value}
        assert r.input_state()["bh1750" if kind == "bme280" else "bme280"] == {}
    asyncio.run(check())


def test_failed_spawn_preserves_next_run_fields(monkeypatch):
    async def check():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        await r.send(dict(type="bme280", temp=0))
        await r.send(dict(type="bh1750", lux=0))
        async def fail(*args, **kwargs):
            raise OSError("P2a expected launch failure")
        monkeypatch.setattr("bridge.runner.retry_launch_async", fail)
        with pytest.raises(OSError, match="P2a expected"):
            await r.start(["unused"])
        await r.configure_inputs("other", {})
        assert r.input_state()["bme280"] == dict(temp=0)
        assert r.input_state()["bh1750"] == dict(lux=0)
    asyncio.run(check())


def test_ws_nodes_stopped_live_reconnect_and_invalid(policy, files, mock_script):
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        with http.websocket_connect("/ws") as ws, http.websocket_connect("/ws") as other:
            for sock in (ws, other):
                assert {sock.receive_json()["node"] for _ in range(2)} == {"main", "esp32_1"}
            for node, kind, fields in [("main", "bme280", dict(temp=0)),
                                       ("esp32_1", "bme280", dict(hum=100000)),
                                       ("esp32_1", "bh1750", dict(lux=0))]:
                event = dict(type=kind, **fields)
                if node != "main":
                    event["node"] = node
                ws.send_json(event)
                a = receive_until(ws, lambda e: e["type"] == "input_state")
                b = receive_until(other, lambda e: e["type"] == "input_state")
                assert a == b and a["node"] == node
            assert run(http, files, "esp32_1").json()["ok"]
            receive_until(ws, lambda e: e["type"] == "ready")
            for payload in [dict(type="bme280", hum=100000), dict(type="bh1750", lux=0)]:
                assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == payload
            ws.send_json(dict(type="bme280", node="esp32_1", temp=30000, extra=1))
            updates = [receive_until(ws, lambda e: e["type"] in ("input_state", "echo")) for _ in range(2)]
            updates = {e["type"]: e for e in updates}
            assert updates["input_state"]["bme280"] == dict(temp=30000, hum=100000)
            assert updates["echo"]["event"] == dict(type="bme280", temp=30000)
            ws.send_json(dict(type="bme280", node="esp32_1", temp=1, hum=True))
            ws.send_json(dict(type="bh1750", node="missing", lux=10))
            ws.send_json(dict(type="bh1750", node="esp32_1", lux=100001))
            ws.send_json(dict(type="uart_rx", node="esp32_1", text="barrier"))
            barrier = receive_next(ws)
            assert barrier == dict(type="echo", node="esp32_1", event=dict(type="uart_rx", text="barrier"))
        with http.websocket_connect("/ws") as fresh:
            snapshots = {e["node"]: e["input_state"] for e in (fresh.receive_json(), fresh.receive_json())}
            assert snapshots["main"]["bme280"] == dict(temp=0)
            assert snapshots["main"]["bh1750"] == {}
            assert snapshots["esp32_1"]["bme280"] == dict(temp=30000, hum=100000)
            assert snapshots["esp32_1"]["bh1750"] == dict(lux=0)
            assert "missing" not in app.state.runners


@pytest.mark.parametrize("kind,address", [("bme280", 119), ("bh1750", 92)])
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
        ws.send_json(dict(type=kind, **({"temp": 30000} if kind == "bme280" else {"lux": 5})))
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
    return {"version": 1, "tests": [{"name": "P2a", "steps": steps}]}


@pytest.mark.parametrize("step", [
    {"bme280": None}, {"bme280": []}, {"bme280": {}}, {"bme280": 1},
    {"bme280": {"temp": True}}, {"bme280": {"temp": -40001}},
    {"bme280": {"temp": 85001}}, {"bme280": {"hum": 100001}},
    {"bme280": {"press": 29999}}, {"bme280": {"press": 110001}},
    {"bme280": {"temp": 0, "hum": False}}, {"bme280": {"temp": 1.0}},
    {"bme280": {"temp": 1, "extra": 2}}, {"bme280": {"temp": 1}, "hum": 2},
    {"bh1750": {}}, {"bh1750": "1"}, {"bh1750": {"lux": -1}},
    {"bh1750": {"lux": 100001}}, {"bh1750": {"lux": True}},
    {"bh1750": {"lux": None}}, {"bh1750": {"lux": "1"}},
    {"bh1750": {"lux": 1, "node": "main"}},
])
def test_bad_grading_steps_vietnamese(step):
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario([step]))


@pytest.mark.parametrize("kind,fields", [("bme280", dict(temp=-40000)),
    ("bme280", dict(hum=100000, press=110000)), ("bh1750", dict(lux=0))])
def test_grading_step_sends_once_without_time_change(kind, fields):
    sent = []
    fw = SimpleNamespace(now=37, send=sent.append)
    step = {kind: fields}
    grade.validate_scenario(scenario([step]))
    assert grade.run_step(fw, step) is None
    assert sent == [dict(type=kind, **fields)]
    assert fw.now == 37
    assert kind in grade.describe(step)
    assert grade.describe(dict(step, desc="Đặt cảm biến")) == "Đặt cảm biến"


def test_each_grading_test_starts_with_defaults_and_merges_partial_fields(sensor_script):
    steps = [{"bme280": {"temp": 30000}}, {"bme280": {"hum": 0, "press": 110000}},
             {"bh1750": {"lux": 0}}, {"wait": 1}]
    tests = grade.validate_scenario({"version": 1, "tests": [
        {"name": "changed", "steps": steps}, {"name": "fresh", "steps": [{"wait": 1}]}]})["tests"]
    defaults = dict(bme280=dict(temp=25000, hum=50000, press=101325), bh1750=dict(lux=100))
    for test in tests:
        report = grade.run_test(sensor_script, dict(os.environ), test, 2)
        assert report["passed"], report
        assert report["t_end"] == 1
        observed = [json.loads(s) for s in report["uart"].splitlines()]
        assert observed[0] == defaults
        if test["name"] == "fresh":
            assert observed == [defaults]
        else:
            assert observed[1] == dict(bme280=dict(temp=30000, hum=50000, press=101325), bh1750=dict(lux=100))
            assert observed[2] == dict(bme280=dict(temp=30000, hum=0, press=110000), bh1750=dict(lux=100))
            assert observed[3] == dict(bme280=dict(temp=30000, hum=0, press=110000), bh1750=dict(lux=0))


def test_v4_project_still_runs_with_empty_sensor_state(mock_script):
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    source = [{"path": "main.c", "content": "int main(void){return 0;}"},
              {"path": "vhal.json", "content": json.dumps({"board": "nucleo_f446re", "wiring": "default"})}]
    before = deepcopy(source)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        snap = ws.receive_json()["input_state"]
        assert snap["bme280"] == snap["bh1750"] == {}
        assert http.post("/api/run", json=dict(files=source, board="nucleo_f446re")).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type="adc", ch=0, val=0))
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == dict(type="adc", ch=0, val=0)
        assert app.state.runner.input_state()["bme280"] == {}
        assert app.state.runner.input_state()["bh1750"] == {}
    assert source == before


@P2A
def test_native_p2a_example_temperature_changes():
    path = ROOT / "c-runtime/examples/nucleo_f446re/14_p2a_env_light"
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
        wait_measurement("T=25.00C")
        ws.send_json(dict(type="bme280", temp=30000))
        wait_measurement("T=30.00C")
        assert http.post("/api/stop").json()["ok"]

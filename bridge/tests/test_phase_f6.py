"""F6 events, reload snapshots and real runtime integration."""
import asyncio
import json
import os
import queue
import sys
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import grade, projects, server
from bridge.boards import ROOT
from bridge.emulator import EmulatorBackend
from bridge.runner import Runner, validate_input
from bridge.tests.conftest import install_manifest
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_until

F6 = pytest.mark.skipif(projects.runtime().parts()["version"] < 3, reason="runtime F6 chưa có")


@pytest.fixture
def capacities(monkeypatch):
    monkeypatch.setattr(projects.runtime(), "LIMITS", dict(projects.runtime().LIMITS,
        motors=3, steppers=3, sr595=3, encoders=3, keypad=1))


@pytest.mark.parametrize("event", [
    {"type": "encoder", "id": 2, "steps": -100}, {"type": "encoder", "id": 2, "steps": 100},
    {"type": "encoder", "id": 2, "sw": 0}, {"type": "keypad", "key": "#", "state": 1},
])
def test_valid_inputs(capacities, event):
    assert validate_input(event) == event


@pytest.mark.parametrize("patch", [
    {"id": 3}, {"id": -1}, {"id": True}, {"steps": 0}, {"steps": 101}, {"steps": -101},
    {"steps": 1.5}, {"steps": True}, {"steps": "1"}, {"sw": 1},
])
def test_invalid_encoder(capacities, patch):
    assert validate_input(dict(type="encoder", id=0, steps=1) | patch) is None


@pytest.mark.parametrize("event", [
    {"type": "encoder", "id": 0, "sw": True}, {"type": "encoder", "id": 0, "sw": 2},
    {"type": "encoder", "id": 0}, {"type": "keypad", "key": "a", "state": 1},
    {"type": "keypad", "key": "12", "state": 1}, {"type": "keypad", "key": [], "state": 1},
    {"type": "keypad", "key": "A", "state": False}, {"type": "keypad", "key": "A", "state": 2},
])
def test_invalid_other_inputs(capacities, event):
    assert validate_input(event) is None


def test_only_held_keys_replayed(capacities, mock_script):
    async def run():
        q = asyncio.Queue()
        r = Runner(q.put)
        await r.send({"type": "encoder", "id": 2, "steps": 3})
        await r.send({"type": "encoder", "id": 2, "sw": 1})
        for key in ("1", "2", "A"):
            await r.send({"type": "keypad", "key": key, "state": 1})
        await r.send({"type": "keypad", "key": "2", "state": 0})
        try:
            for _ in range(2):
                await r.start(mock_script)
                await until(q, lambda e: e["type"] == "ready")
                marker = {"type": "uart_rx", "text": "barrier"}
                await r.send(marker)
                events = []
                while True:
                    e = (await until(q, lambda e: e["type"] == "echo"))["event"]
                    if e == marker: break
                    events.append(e)
                assert events == [{"type": "keypad", "key": k, "state": 1} for k in ("1", "A")]
                live = {"type": "encoder", "id": 2, "steps": -3}
                assert await r.send(live)
                assert (await until(q, lambda e: e["type"] == "echo"))["event"] == live
                await r.stop()
        finally:
            await r.stop()
    asyncio.run(run())


def test_outputs_survive_reload_and_clear_on_run(capacities, tmp_path):
    install_manifest(tmp_path)
    events = [{"type": "motor", "id": 0, "dir": -1, "duty": 200, "brake": False, "ts": 7},
              {"type": "stepper", "id": 2, "pos": -1024, "deg": -90.0, "extra": [1]},
              {"type": "sr595", "id": 1, "q": 165},
              {"type": "motor", "id": 2, "dir": 0, "duty": 255, "brake": True},
              {"type": "motor", "id": 0, "dir": 1, "duty": 100, "brake": False}]
    script = tmp_path / "output.py"
    script.write_text("import json,sys\nprint(json.dumps({'type':'ready'}),flush=True)\n"
        + f"events={events!r}\n" + "\nfor e in events: print(json.dumps(e),flush=True)\nfor line in sys.stdin: pass\n", encoding="utf-8")
    quiet = tmp_path / "quiet.py"
    quiet.write_text("import sys\nprint('{\"type\":\"ready\"}',flush=True)\nfor line in sys.stdin: pass\n", encoding="utf-8")
    programs = iter([script, quiet])
    app = server.create_app(tmp_path, lambda *a, **kw: ScriptProgram([sys.executable, "-u", str(next(programs))]), warm_pool=False)
    with TestClient(app) as c:
        with c.websocket_connect("/ws") as ws:
            assert c.post("/api/run", json={"code": "first"}).json()["ok"]
            for event in events:
                assert receive_until(ws, lambda e: e["type"] in ("motor", "stepper", "sr595")) == dict(event, node="main")
        with c.websocket_connect("/ws") as ws:
            ws.receive_json()
            expected = {(e["type"], e["id"]): dict(e, node="main") for e in events}
            cached = [ws.receive_json() for _ in expected]
            assert {(e["type"], e["id"]): e for e in cached} == expected
        assert c.post("/api/run", json={"code": "next"}).json()["ok"]
        assert app.state.runner.output_events() == []


def scenario(steps, initial=None):
    return {"version": 1, "tests": [{"name": "F6", "initial": initial or {}, "steps": steps}]}


def test_new_grading_protocol(capacities, tmp_path):
    # Real pipe/virtual-clock interpreter: records initial keys and step ordering,
    # emits the actual new output messages for expect/hold/all/any.
    script = tmp_path / "grade_f6.py"
    script.write_text('''import json,sys
print('{"type":"ready","clock":"virtual","ts":0}',flush=True)
for line in sys.stdin:
 e=json.loads(line)
 if e['type']=='run':
  for out in [{'type':'motor','id':2,'dir':-1,'duty':200,'brake':False},
              {'type':'stepper','id':2,'pos':-1024,'deg':-90}, {'type':'sr595','id':2,'q':165}]:
   print(json.dumps(out),flush=True)
  print(json.dumps({'type':'time','t':e['until']}),flush=True)
 else: print(json.dumps({'type':'uart_tx','text':json.dumps(e)+'\\n'}),flush=True)
''', encoding="utf-8")
    cond = {"all": [{"motor": 2, "dir": -1, "min": 199}, {"stepper": 2, "min": -1024, "max": -1024}, {"sr595": 2, "is": 165}]}
    steps = [{"expect": {"all": [{"motor": 2, "min": 0, "max": 0},
              {"stepper": 2, "min": 0, "max": 0}, {"sr595": 2, "is": 0}]}},
             {"encoder": 2, "steps": -100}, {"encoder_sw": 2, "state": 1},
             {"key": "#", "ms": 150}, {"key": "A", "state": 0},
             {"expect": cond, "within": 1}, {"hold": cond, "for": 10}]
    sc = grade.validate_scenario(scenario(steps, {"keypad": ["1", "A"]}))
    result = grade.run_test([sys.executable, "-u", str(script)], dict(os.environ), sc["tests"][0], 2)
    assert result["passed"], result
    sent = [json.loads(line) for line in result["uart"].splitlines()]
    assert sent == [{"type": "keypad", "key": k, "state": 1} for k in ("1", "A")] + [
        {"type": "sync"}, {"type": "encoder", "id": 2, "steps": -100},
        {"type": "encoder", "id": 2, "sw": 1}, {"type": "keypad", "key": "#", "state": 1},
        {"type": "keypad", "key": "#", "state": 0}, {"type": "keypad", "key": "A", "state": 0}]
    assert result["t_end"] == 160
    fw = SimpleNamespace(outputs={})
    assert not grade.check(fw, cond)[0]
    for e in ({"type": "motor", "id": 2, "dir": 1, "duty": 0}, {"type": "stepper", "id": 2, "pos": 0}, {"type": "sr595", "id": 2, "q": 0}):
        grade.VFirmware._apply(fw, e)
    assert not grade.check(fw, cond)[0]
    assert all(grade.describe(s) for s in steps)


@pytest.mark.parametrize("step", [
    {"encoder": 3, "steps": 1}, {"encoder": 0, "steps": 0}, {"encoder": 0, "steps": True},
    {"encoder_sw": 0, "state": 2}, {"key": "Z", "ms": 10}, {"key": "1"},
    {"key": "1", "state": 1, "ms": 10}, {"key": "1", "ms": 0},
    {"expect": {"motor": 3, "dir": 1}}, {"expect": {"motor": 0, "dir": 2}},
    {"expect": {"motor": 0, "dir": 1, "min": 256}},
    {"expect": {"motor": 0, "dir": 1, "min": 200, "max": 100}},
    {"expect": {"stepper": 0, "min": 1.5, "max": 2}}, {"expect": {"stepper": 0, "min": 2, "max": 1}},
    {"expect": {"sr595": 0, "is": 256}}, {"expect": {"sr595": 0, "is": True}},
])
def test_bad_scenarios(capacities, step):
    with pytest.raises(grade.ScenarioError, match="bước 1"):
        grade.validate_scenario(scenario([step]))


@pytest.mark.parametrize("keys", ["1", ["Z"], [1], ["AB"], [None]])
def test_bad_initial_keypad(capacities, keys):
    with pytest.raises(grade.ScenarioError, match="initial.keypad"):
        grade.validate_scenario(scenario([{"wait": 1}], {"keypad": keys}))


@F6
@pytest.mark.parametrize("board", ["nucleo_f446re", "esp32_arduino"])
def test_real_conveyor(board):
    path = ROOT / "c-runtime/examples" / board / "09_conveyor"
    if path.is_dir():
        source = {"files": [{"path": p.relative_to(path).as_posix(), "content": p.read_text(encoding="utf-8")}
                            for p in sorted(path.rglob("*")) if p.is_file()]}
    else:
        source = {"code": path.with_suffix(".ino" if board == "esp32_arduino" else ".c").read_text(encoding="utf-8")}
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
            try: event = observations.get(timeout=max(.001, deadline-time.monotonic()))
            except queue.Empty: break
            seen.append(event)
            if predicate(event): return event
        pytest.fail(f"Không thấy sự kiện runtime mong đợi: {seen}")
    with TestClient(app) as c, c.websocket_connect("/ws") as ws:
        result = c.post("/api/run", json=dict(source, board=board)).json()
        assert result["ok"], result
        wait_for(lambda e: e["type"] == "ready")
        ws.send_json({"type": "encoder", "id": 0, "steps": 5})
        wait_for(lambda e: e["type"] == "motor" and e["duty"] > 0)
        assert c.post("/api/stop").json()["ok"]
    sc = scenario([{"wait": 100}, {"encoder": 0, "steps": 5},
        {"expect": {"motor": 0, "dir": 1, "min": 120, "max": 135}, "within": 1000},
        {"encoder_sw": 0, "state": 1},
        {"expect": {"motor": 0, "dir": -1, "min": 120, "max": 135}, "within": 100},
        {"encoder_sw": 0, "state": 0}, {"key": "5", "state": 0},
        *({"key": k, "ms": 100} for k in "12#"),
        {"expect": {"stepper": 0, "min": 512, "max": 512}, "within": 4000},
        {"expect": {"sr595": 0, "is": 255}, "within": 1000}], {"keypad": ["5"]})
    report = grade.grade_code(**source, board=board, scenario=sc)
    print(json.dumps(report, ensure_ascii=False))
    assert report["ok"] and report["score"] == report["max_score"], report


@F6
def test_engine_features_forwarded():
    backend = EmulatorBackend()
    expected = backend._api().engines()
    with TestClient(server.create_app(warm_pool=False)) as c:
        for board in c.get("/api/boards").json():
            assert board["emulator"] == expected.get(board["id"])
    for board, info in expected.items():
        if info.get("available"):
            assert {"motor", "stepper", "sr595", "encoder", "keypad"} <= set(info["features"]), (board, info)


@F6
@pytest.mark.parametrize("board", ["nucleo_f446re", "nucleo_f411re"])
@pytest.mark.parametrize("engine", ["native", "emulator"])
def test_lab09(board, engine):
    lab = ROOT / "c-runtime/labs/lab09_door_lock"
    assert (lab / "lab.json").is_file(), "parts v3 cần cung cấp lab09_door_lock"
    if engine == "emulator":
        info = EmulatorBackend().engines().get(board, {})
        if not info.get("available") or not {"motor", "stepper", "sr595", "encoder", "keypad", "virtual_clock"} <= set(info.get("features", [])):
            pytest.skip("engine chưa đủ feature F6")
    metadata = json.loads((lab / "lab.json").read_text(encoding="utf-8"))
    assert len(metadata.get("mutants", [])) >= 2, metadata
    solution = metadata["solutions"][board]
    for filename in [solution] + [m["file"] for m in metadata["mutants"] if m["board"] == board]:
        report = grade.grade_code(code=(lab / filename).read_text(encoding="utf-8"), board=board, engine=engine, lab=lab.name)
        print(json.dumps(report, ensure_ascii=False))
        assert report["ok"], report
        if filename == solution: assert report["score"] == report["max_score"] == 10, report
        else: assert report["score"] < 10, report

"""P3 contract: bus identity, replay, RGB frames, pacing and grading."""
import asyncio
from copy import deepcopy
import json
import queue
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import grade, server
from bridge.boards import ROOT
from bridge.clients import Client
from bridge.runner import Runner, validate_input, validate_ws2812
from bridge.tests.test_server import ScriptProgram, receive_until


WIRING = {"onewire": {"pin": "PA1", "sensors": 2, "pullup": True},
          "ws2812": {"pin": "PA7", "count": 8}}


def frame(rgb="ff0000", count=8, ts=1):
    return {"type": "ws2812", "pixels": " ".join([rgb] * count), "ts": ts}


def scenario(steps, initial=None):
    return {"version": 1, "tests": [{"name": "P3", "initial": initial or {}, "steps": steps}]}


class Writer:
    def __init__(self):
        self.events = []

    def write(self, payload):
        self.events.append(json.loads(payload))

    async def drain(self):
        pass


def process():
    return SimpleNamespace(returncode=None, stdin=Writer())


@pytest.mark.parametrize("field,value", [
    ("id", True), ("id", False), ("id", 1.0), ("id", "1"), ("id", -1), ("id", 4),
    ("temp", True), ("temp", False), ("temp", 25000.0), ("temp", "25000"),
    ("temp", -55001), ("temp", 125001), ("temp", None),
])
def test_ds18b20_validation(field, value):
    event = {"type": "ds18b20", "id": 1, "temp": 25000}
    event[field] = value
    assert validate_input(event) is None


@pytest.mark.parametrize("temp", [-55000, 25000, 125000])
def test_ds18b20_wiring_boundaries(temp):
    for index in range(4):
        event = dict(type="ds18b20", id=index, temp=temp, node="other")
        assert validate_input(event) == dict(type="ds18b20", id=index, temp=temp)
        assert (validate_input(event, WIRING) is not None) == (index < 2)
        assert validate_input(event, {}) is None


def test_cache_invalid_input_never_touches_stdin_or_state():
    async def run():
        r = Runner(asyncio.Queue().put)
        assert r.input_state()["ds18b20"] == []
        assert not await r.send(dict(type="ds18b20", id=0, temp=1))
        await r.configure_inputs("board", WIRING)
        r.process = process()
        r._ready.set()
        assert await r.send(dict(type="ds18b20", id=1, temp=-55000))
        before = deepcopy(r.input_state())
        for index in (2, 3, True, 1.0, "1"):
            assert not await r.send(dict(type="ds18b20", id=index, temp=30000))
        assert r.input_state() == before
        assert r.process.stdin.events == [dict(type="ds18b20", id=1, temp=-55000)]
        assert not r._pending_inputs
    asyncio.run(run())


@pytest.mark.parametrize("change", ["pin", "sensors", "board", "remove"])
def test_bus_identity_resets_even_offline(change):
    async def run():
        r = Runner(asyncio.Queue().put)
        wiring = deepcopy(WIRING)
        await r.configure_inputs("board", wiring)
        await r.send(dict(type="ds18b20", id=1, temp=30000))
        assert r.input_state()["ds18b20"] == [25000, 30000]
        assert not await r.configure_inputs("board", wiring)
        wiring["onewire"]["pullup"] = False
        assert not await r.configure_inputs("board", wiring)
        board = "other" if change == "board" else "board"
        if change == "remove":
            wiring.pop("onewire")
        elif change in ("pin", "sensors"):
            wiring["onewire"][change] = "PA2" if change == "pin" else 3
        assert await r.configure_inputs(board, wiring)
        assert r.ds18b20 == ([] if change == "remove" else [25000] * (3 if change == "sensors" else 2))
        assert not any(name == "ds18b20" for name, _ in r._pending_inputs)
    asyncio.run(run())


def test_ready_replays_every_sensor_before_sync():
    async def run():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        await r.send(dict(type="ds18b20", id=1, temp=30000))
        p = process()
        p.stdout = asyncio.StreamReader()
        p.stdout.feed_data(b'{"type":"ready"}\n')
        p.stdout.feed_eof()
        await r._stdout(p)
        assert p.stdin.events == [dict(type="ds18b20", id=0, temp=25000),
                                  dict(type="ds18b20", id=1, temp=30000), {"type": "sync"}]
    asyncio.run(run())


@pytest.mark.parametrize("pixels", ["", "FF0000", "ff0000 ", " ff0000", "ff0000  00ff00",
                                   "ff0000\n00ff00", "ff0000\t00ff00", "ff000g", "ffffff\n",
                                   None, [], 123, "ff0000 00ff00"])
def test_bad_pixels(pixels):
    assert validate_ws2812(dict(type="ws2812", pixels=pixels, ts=0), 1) is None


@pytest.mark.parametrize("ts", [True, 1.0, "1", -1, None])
def test_bad_timestamp(ts):
    assert validate_ws2812(frame(ts=ts), 8) is None


def test_maximum_frame_and_warning_rate():
    async def run():
        events = []
        async def sink(event):
            events.append(event)
        r = Runner(sink, monotonic=lambda: 10)
        await r.configure_inputs("board", WIRING)
        valid = frame()
        await r._receive_ws2812(valid)
        for _ in range(100):
            await r._receive_ws2812(frame(count=7))
        assert r.ws2812 == valid
        assert len([e for e in events if e["type"] == "warning"]) == 1
        assert len(frame(count=64)["pixels"]) == 447
        assert validate_ws2812(frame(count=64), 64)
        assert validate_ws2812(frame(count=65), 65) is None
    asyncio.run(run())


def test_thirty_fps_monotonic_and_latest_snapshot():
    async def run():
        now, events = [100.0], []
        async def sink(event):
            events.append(deepcopy(event))
        r = Runner(sink, monotonic=lambda: now[0])
        await r.configure_inputs("board", WIRING)
        await r._receive_ws2812(frame("ff0000", ts=900000))
        await r._receive_ws2812(frame("00ff00", ts=0))
        await r._receive_ws2812(frame("000000", ts=1))
        assert len(events) == 1
        assert r.output_events()[0] == frame("000000")
        r._ws_timer.cancel()
        now[0] += .02
        await r._flush_ws2812(r._ws_generation)
        assert len(events) == 1
        r._ws_timer.cancel()
        now[0] += .014
        await r._flush_ws2812(r._ws_generation)
        assert events == [frame("ff0000", ts=900000), frame("000000")]
        now[0] += 1
        await r._receive_ws2812(frame("000000", ts=200))
        assert len(events) == 2
        assert r.output_events()[0]["ts"] == 200
    asyncio.run(run())


def test_real_timer_sends_final_black_without_more_stdout():
    async def run():
        events, done = [], asyncio.Event()
        async def sink(event):
            events.append((time.monotonic(), event))
            if event == frame("000000"):
                done.set()
        r = Runner(sink)
        await r.configure_inputs("board", WIRING)
        await r._receive_ws2812(frame())
        await r._receive_ws2812(frame("000000"))
        await asyncio.wait_for(done.wait(), 1)
        assert events[1][0] - events[0][0] >= 1 / 30 - .001
        assert r._ws_timer is None and r._ws_pending is None
    asyncio.run(run())


def test_stop_and_generation_cancel_pending():
    async def run():
        events = []
        async def sink(event):
            events.append(event)
        r = Runner(sink)
        await r.configure_inputs("board", WIRING)
        await r._receive_ws2812(frame())
        await r._receive_ws2812(frame("00ff00"))
        generation = r._ws_generation
        await r.stop()
        before = deepcopy(events)
        await r._flush_ws2812(generation)
        await asyncio.sleep(.05)
        assert events == before
        assert r.ws2812 == frame("00ff00")
        changed = deepcopy(WIRING)
        changed["ws2812"]["count"] = 1
        await r.configure_inputs("board", changed)
        assert r.ws2812 is None
    asyncio.run(run())


def test_client_coalesces_per_node_and_control_boundary():
    c = Client(None)
    c.enqueue(dict(frame(), node="a"))
    c.enqueue(dict(frame(), node="b"))
    c.enqueue(dict(frame("00ff00"), node="a"))
    assert len(c.pending) == 2
    c.enqueue(dict(type="status", node="a"))
    c.enqueue(dict(frame("000000"), node="a"))
    assert len(c.pending) == 4


@pytest.mark.parametrize("change", ["pin", "count", "board", "remove"])
def test_strip_identity_clears_snapshot_and_timer(change):
    async def run():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        await r._receive_ws2812(frame())
        await r._receive_ws2812(frame("00ff00"))
        timer, generation = r._ws_timer, r._ws_generation
        wiring = deepcopy(WIRING)
        if change == "remove":
            wiring.pop("ws2812")
        elif change in ("pin", "count"):
            wiring["ws2812"][change] = "PA2" if change == "pin" else 64
        await r.configure_inputs("other" if change == "board" else "board", wiring)
        assert r.ws2812 is None and r._ws_pending is None
        assert timer.cancelled() and r._ws_generation != generation
        await r._flush_ws2812(generation)
        assert r.output_events() == []
    asyncio.run(run())


def test_snapshot_includes_latest_pending_frame_after_status():
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        r = app.state.runner
        http.portal.call(r.configure_inputs, "board", WIRING)
        r._monotonic = lambda: 10
        http.portal.call(r._receive_ws2812, frame())
        http.portal.call(r._receive_ws2812, frame("00ff00"))
        assert r._ws_pending == frame("00ff00")
        with http.websocket_connect("/ws") as ws:
            assert ws.receive_json()["type"] == "status"
            assert ws.receive_json() == dict(frame("00ff00"), node="main")


def test_failed_stdin_still_updates_valid_ds18b20_cache():
    async def run():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        r.process = process()
        def broken(payload):
            raise BrokenPipeError()
        r.process.stdin.write = broken
        r._ready.set()
        assert not await r.send(dict(type="ds18b20", id=1, temp=30000))
        assert r.input_state()["ds18b20"] == [25000, 30000]
    asyncio.run(run())


def test_run_black_snapshot_after_status_and_offline_broadcast(monkeypatch, mock_script):
    original = server.prepare
    def prepare(*args, **kwargs):
        plan = original(*args, **kwargs)
        plan["wiring"] = deepcopy(WIRING)
        return plan
    monkeypatch.setattr(server, "prepare", prepare)
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        request = dict(code="mock", board="nucleo_f446re")
        assert http.post("/api/run", json=request).json()["ok"]
        black = receive_until(ws, lambda e: e["type"] == "ws2812")
        assert black == dict(frame("000000", ts=0), node="main")
        receive_until(ws, lambda e: e["type"] == "ready")
        assert http.post("/api/stop").json()["ok"]
        with http.websocket_connect("/ws") as other:
            assert other.receive_json()["type"] == "status"
            assert other.receive_json() == black
            ws.send_json(dict(type="ds18b20", id=1, temp=30000))
            state = receive_until(other, lambda e: e["type"] == "input_state")
            assert state["ds18b20"] == [25000, 30000]
        assert http.post("/api/run", json=request).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        assert app.state.runner.ds18b20 == [25000, 30000]


def test_grade_rgb_channels_tol_and_no_frame():
    fw = grade.VFirmware.__new__(grade.VFirmware)
    fw.wiring, fw.ws2812 = deepcopy(WIRING), None
    assert not grade.check(fw, dict(ws2812=0, rgb="000000"))[0]
    for rgb, expected in [("ff0000", True), ("00ff00", False), ("f70708", True), ("f60708", False)]:
        fw._apply(frame(rgb))
        assert grade.check(fw, dict(ws2812=0, rgb="ff0000", tol=8))[0] == expected
    previous = fw.ws2812[:]
    fw._apply(frame(count=7))
    assert fw.ws2812 == previous


@pytest.mark.parametrize("condition", [dict(ws2812=True, rgb="000000"), dict(ws2812=64, rgb="000000"),
    dict(ws2812=0, rgb="xyzxyz"), dict(ws2812=0, rgb=[0, 0, 0]),
    dict(ws2812=0, rgb="ffffff", tol=True), dict(ws2812=0, rgb="ffffff", tol=256),
    dict(ws2812=0, rgb="ffffff", tol=-1), dict(ws2812=0, rgb="ffffff", tol=1.0)])
def test_invalid_grade_condition(condition):
    with pytest.raises(grade.ScenarioError):
        grade.validate_scenario(scenario([{"expect": condition}]))


def test_grade_validation_initial_step_and_wiring():
    sc = scenario([{"ds18b20": {"id": 1, "temp": 30000}},
                   {"expect": {"all": [{"ws2812": 7, "rgb": "ffffff", "tol": 255}]}}],
                  {"ds18b20": {"0": -55000, "1": 125000}})
    grade.validate_scenario(sc)
    assert grade.validate_p3_test(sc["tests"][0], WIRING)
    for wiring in ({}, {"onewire": {"pin": "PA1", "sensors": 1}}):
        with pytest.raises(grade.ScenarioError):
            grade.validate_p3_test(sc["tests"][0], wiring)
    for initial in ({"ds18b20": {"1": True}}, {"ds18b20": {1: 25000}}, {"ds18b20": []}):
        with pytest.raises(grade.ScenarioError):
            grade.validate_scenario(scenario([{"wait": 1}], initial))


def test_grader_reads_all_frames_without_browser_pacing():
    fw = grade.VFirmware.__new__(grade.VFirmware)
    fw.wiring, fw.ws2812 = deepcopy(WIRING), None
    for i in range(200):
        rgb = f"{i:02x}0000"
        fw._apply(frame(rgb, ts=0))
        assert grade.check(fw, dict(ws2812=0, rgb=rgb))[0]


def test_grade_initial_before_sync_and_fresh_process(monkeypatch):
    sent, launched = [], []
    class Child:
        def __init__(self):
            self.stdin = Writer()
            self.pid = 123
            launched.append(self)
    monkeypatch.setattr(grade, "retry_launch", lambda *a, **kw: Child())
    monkeypatch.setattr(grade, "ProcessTree", lambda **kw: SimpleNamespace(attach=lambda pid: None))
    monkeypatch.setattr(grade.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    monkeypatch.setattr(grade.VFirmware, "_next", lambda *a: dict(type="ready", clock="virtual"))
    monkeypatch.setattr(grade.VFirmware, "send", lambda fw, event: sent.append(event))
    for initial in ({"ds18b20": {"1": 30000}}, {}):
        sent.clear()
        fw = grade.VFirmware("unused", {}, initial, 1, wiring=WIRING)
        assert fw.ws2812 is None
        assert sent == [dict(type="ds18b20", id=0, temp=25000),
                        dict(type="ds18b20", id=1, temp=initial.get("ds18b20", {}).get("1", 25000)),
                        dict(type="sync")]
    assert len(launched) == 2


def test_grading_unsupported_is_explicit_and_does_not_run(monkeypatch):
    info = dict(features=["virtual_clock", "ds18b20"])
    program = SimpleNamespace(stdout="", stderr="", cleanup=lambda: None)
    backend = SimpleNamespace(validate=lambda *a, **kw: info, build=lambda *a, **kw: program)
    monkeypatch.setattr(grade, "run_test", lambda *a, **kw: pytest.fail("Unsupported test launched"))
    sc = scenario([{"expect": {"any": [{"ws2812": 0, "rgb": "000000"}]}}])
    result = grade.grade_code("mock", board="nucleo_f446re", engine="emulator", scenario=sc,
                              plan={"wiring": deepcopy(WIRING)}, emulator_backend=backend)
    assert result["tests"][0]["unsupported"]
    assert "không hỗ trợ" in result["tests"][0]["failure"]["message"]


def test_flood_64_leds_keeps_every_input_under_100ms():
    async def run():
        async def sink(event):
            pass
        r = Runner(sink)
        wiring = deepcopy(WIRING)
        wiring["ws2812"]["count"] = 64
        await r.configure_inputs("board", wiring)
        r.process = p = process()
        r._ready.set()
        p.stdout = asyncio.StreamReader()
        async def produce():
            for batch in range(100):
                p.stdout.feed_data(b"".join((json.dumps(frame(f"{i % 256:02x}0000", 64, i)) + "\n").encode()
                                           for i in range(batch * 50, batch * 50 + 50)))
                await asyncio.sleep(0)
            p.stdout.feed_eof()
        async def inputs():
            start = time.monotonic()
            for i in range(50):
                due = start + i * .002
                await asyncio.sleep(max(0, due - time.monotonic()))
                event = dict(type="ds18b20", id=1, temp=25000 + i)
                assert await r.send(event)
                assert p.stdin.events[-1] == event
                # Include event-loop scheduling delay, not just send() time.
                assert time.monotonic() - due <= .1
        await asyncio.gather(produce(), r._stdout(p), inputs())
        r._cancel_ws2812()
    asyncio.run(run())


NATIVE = ROOT / "c-runtime/examples/nucleo_f446re/18_p3_onewire_neopixel"


@pytest.mark.skipif(not NATIVE.is_dir(), reason="runtime chưa có ví dụ P3")
def test_native_ds18b20_id1_and_eight_leds():
    source = [{"path": p.relative_to(NATIVE).as_posix(), "content": p.read_text(encoding="utf-8")}
              for p in sorted(NATIVE.rglob("*")) if p.is_file()]
    app, observations = server.create_app(warm_pool=False), queue.Queue()
    original = app.state.runner.broadcast
    async def observe(event):
        observations.put(event)
        await original(event)
    app.state.runner.broadcast = observe
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        result = http.post("/api/run", json=dict(files=source, board="nucleo_f446re")).json()
        assert result["ok"], result
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type="ds18b20", id=1, temp=30000))
        deadline, text, pixels = time.monotonic() + 20, "", False
        while time.monotonic() < deadline:
            try:
                event = observations.get(timeout=max(.001, deadline - time.monotonic()))
            except queue.Empty:
                break
            if event.get("type") == "uart_tx":
                text += event.get("text", "")
            if event.get("type") == "ws2812" and event.get("ts", 0) > 0:
                pixels = validate_ws2812(event, 8) is not None
            if "T1=30.00" in text and pixels:
                break
        assert "T1=30.00" in text, text
        assert pixels

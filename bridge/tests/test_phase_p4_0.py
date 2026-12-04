"""P4.0: SPI input identity, history, display pacing and grader contract."""
import asyncio
from copy import deepcopy
import json
import queue
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import grade, projects, server
from bridge.boards import ROOT
from bridge.clients import Client
from bridge.runner import Runner, validate_input
from bridge.spi import matrix_count, validate_max7219, validate_spi_item
from bridge.tests.test_phase_p3 import Writer, process, scenario
from bridge.tests.test_phase_g1 import files
from bridge.tests.test_server import ScriptProgram, receive_until


WIRING = {"spi": {"bus": "SPI1", "sck": "PA5", "miso": "PA6", "mosi": "PA7",
                  "max7219": {"cs": "PB6", "count": 1},
                  "mcp3008": {"cs": "PB5", "vref_mv": 3300}}}


def frame(rows="f0f0f0f0f0f0f0f0", count=1, ts=1, intensity=8):
    return {"type": "max7219", "mods": [{"rows": rows, "intensity": intensity}
                                           for _ in range(count)], "ts": ts}


def log(items=None, **changes):
    return dict({"type": "spi_log", "bus": "SPI1", "items": [item()] if items is None else items,
                 "dropped": 0, "ts": 1300}, **changes)


def item(**changes):
    return dict({"t": 1234, "dev": "max7219", "cs": "PB6", "tx": "0c01",
                 "rx": "ffff", "mode": 0, "hz": 1000000}, **changes)


async def stdout(r, events):
    p = process()
    p.stdout = asyncio.StreamReader()
    p.stdout.feed_data(b"".join((json.dumps(e) + "\n").encode() for e in events))
    p.stdout.feed_eof()
    await r._stdout(p)
    return p


@pytest.mark.parametrize("bad", [True, False, 1.0, "1", -1, 5501, None, [], {}])
def test_adc_rejects_whole_packet(bad):
    assert validate_input(dict(type="mcp3008", ch0=1650, ch7=bad)) is None
    with pytest.raises(grade.ScenarioError):
        grade.validate_scenario(scenario([{"mcp3008": {"ch0": 1650, "ch7": bad}}]))


@pytest.mark.parametrize("mv", [0, 1650, 5500])
def test_adc_boundaries_sparse_unknown_fields_and_allowlist(mv):
    e = dict(type="mcp3008", ch7=mv, node="other", ignored=True)
    assert validate_input(e) == dict(type="mcp3008", ch7=mv)
    assert validate_input(e, WIRING) == dict(type="mcp3008", ch7=mv)
    assert validate_input(e, {}) is None
    assert validate_input(dict(type="mcp3008")) is None
    assert validate_input(dict(type="mcp3008", ch8=1)) is None
    assert validate_input(dict(type="spi_log", ch0=mv)) is None
    assert validate_input(frame()) is None


def test_adc_stopped_sparse_zero_replay_once_before_sync():
    async def run():
        r = Runner(asyncio.Queue().put)
        assert not await r.send(dict(type="mcp3008", ch0=1650))
        assert r.mcp3008 == {}
        await r.configure_inputs("board", WIRING)
        assert not await r.send(dict(type="mcp3008", ch0=1650, ch7=5500))
        assert not await r.send(dict(type="mcp3008", ch0=0))
        assert r.input_state()["mcp3008"] == {"ch0": 0, "ch7": 5500}
        snapshot = r.input_state()
        snapshot["mcp3008"]["ch0"] = 1
        assert r.mcp3008["ch0"] == 0
        p = await stdout(r, [{"type": "ready"}, {"type": "ready"}])
        assert p.stdin.events == [dict(type="mcp3008", ch0=0, ch7=5500), {"type": "sync"}]
        r.process = p
        assert await r.send(dict(type="mcp3008", ch1=825, node="forged"))
        assert p.stdin.events[-1] == dict(type="mcp3008", ch1=825)
        before = deepcopy(r.mcp3008)
        assert not await r.send(dict(type="mcp3008", ch1=True, ch0=1))
        assert r.mcp3008 == before
    asyncio.run(run())


@pytest.mark.parametrize("change", ["board", "bus", "sck", "miso", "mosi", "cs", "remove"])
def test_adc_identity_revokes_offline_values(change):
    async def run():
        r = Runner(asyncio.Queue().put)
        wiring = deepcopy(WIRING)
        await r.configure_inputs("board", wiring)
        await r.send(dict(type="mcp3008", **{f"ch{i}": i for i in range(8)}))
        board = "other" if change == "board" else "board"
        if change == "remove":
            wiring["spi"]["mcp3008"] = None
        elif change == "cs":
            wiring["spi"]["mcp3008"]["cs"] = "PB8"
        elif change != "board":
            wiring["spi"][change] = "SPI2" if change == "bus" else "PB8"
        assert await r.configure_inputs(board, wiring)
        assert r.input_state()["mcp3008"] == {}
        p = await stdout(r, [{"type": "ready"}])
        assert p.stdin.events == [{"type": "sync"}]
    asyncio.run(run())


def test_adc_count_and_vref_keep_physical_sources():
    async def run():
        r = Runner(asyncio.Queue().put)
        wiring = deepcopy(WIRING)
        await r.configure_inputs("board", wiring)
        await r.send(dict(type="mcp3008", ch0=5500, ch1=0))
        wiring["spi"]["max7219"]["count"] = 4
        wiring["spi"]["mcp3008"]["vref_mv"] = 1000
        assert not await r.configure_inputs("board", wiring)
        assert r.mcp3008 == {"ch0": 5500, "ch1": 0}
    asyncio.run(run())


def test_spi_log_mapping_null_selected_len_and_node_ownership():
    async def run():
        events = []
        async def sink(e):
            events.append(deepcopy(e))
        for node in ("left", "right"):
            r = Runner(sink, node=node)
            selected = [{"dev": "max7219", "cs": "PB6"}, {"dev": "mcp3008", "cs": "PB5"}]
            first = item(tx="ab" * 64, rx="ff" * 64, len=100, lsb=True, selected=selected)
            await stdout(r, [dict(log([first, item(dev=None, cs=None)]), node="forged", dropped=7)])
        logs = [e for e in events if e["type"] == "bus_log"]
        assert [e["bus"] for e in logs] == ["spi-left-SPI1", "spi-right-SPI1"]
        for node, e in zip(("left", "right"), logs):
            assert e["dropped"] == 7
            assert e["items"][0] == {"t": 1234, "from": node, "to": "max7219", "cs": "PB6",
                                     "hex": "ab" * 64, "rx": "ff" * 64, "mode": 0, "hz": 1000000,
                                     "len": 100, "lsb": True, "selected": selected}
            assert e["items"][1]["to"] is None and e["items"][1]["cs"] is None
        assert not any(e["type"] in ("spi_log", "link_status") for e in events)
    asyncio.run(run())


@pytest.mark.parametrize("change", [dict(tx="gg"), dict(rx="f"), dict(tx="ab" * 65),
    dict(t=True), dict(t=-1), dict(mode=True), dict(mode=4), dict(hz=1.0), dict(hz=-1),
    dict(dev=[]), dict(cs={}), dict(dev=None), dict(len=True), dict(len=1), dict(lsb=1),
    dict(selected={}), dict(selected=[None]), dict(selected=[dict(dev="other", cs="PB6")])])
def test_spi_item_bad_schema(change):
    assert validate_spi_item(item(**change), "node") is None


def test_spi_drop_accounting_order_sliding_limit_ports_and_new_run():
    async def run():
        now, events = [10.0], []
        async def sink(e):
            events.append(deepcopy(e))
        r = Runner(sink, monotonic=lambda: now[0])
        await r._receive_spi_log(log([item(t=1), item(tx="zz"), item(t=3)], dropped=4))
        assert events[0]["dropped"] == 5
        assert [v["t"] for v in events[0]["items"]] == [1, 3]
        await r._receive_spi_log(log([item(t=i) for i in range(250)], dropped=2))
        assert len(events[-1]["items"]) == 198 and events[-1]["dropped"] == 54
        await r._receive_spi_log(log([], dropped=9))
        assert events[-1]["items"] == [] and events[-1]["dropped"] == 9
        await r._receive_spi_log(log([item()], bus="SPI2"))
        assert len(events[-1]["items"]) == 1
        now[0] += 1
        await r._receive_spi_log(log([item()]))
        assert events[-1]["dropped"] == 0
        for _ in range(200):
            await r._receive_spi_log(log([item(tx="xx")]))
        assert len([e for e in events if e["type"] == "warning"]) == 2
        # Immediate history delivery means no deferred log buffer can survive Run.
        await r._begin_spi()
        assert not r._spi_times
        before = deepcopy(events)
        await asyncio.sleep(.11)
        assert events == before
        await r._receive_spi_log(log([item()]))
        assert events[-1]["dropped"] == 0 and len(events[-1]["items"]) == 1
    asyncio.run(run())


def test_spi_client_history_is_not_coalesced_and_i2c_can_unchanged():
    client = Client(None)
    events = [{"type": "bus_log", "bus": bus, "items": [{"t": t}], "dropped": t}
              for bus in ("spi-main-SPI1", "i2c-main", "can-main") for t in range(2)]
    for e in events:
        client.enqueue(e)
    assert list(client.pending) == events


@pytest.mark.parametrize("count", [1, 4])
def test_matrix_count_validated(count):
    assert validate_max7219(frame(count=count), count) == frame(count=count)
    assert validate_max7219(frame(count=count), 5 - count) is None


@pytest.mark.parametrize("bad", [dict(mods=[]), dict(mods=[None]), dict(ts=True), dict(ts=1.0),
    dict(ts=-1), dict(mods=[dict(rows="F0" * 8, intensity=8)]),
    dict(mods=[dict(rows="0" * 15, intensity=8)]),
    dict(mods=[dict(rows="0" * 16 + "\n", intensity=8)]),
    dict(mods=[dict(rows="0" * 16, intensity=True)]),
    dict(mods=[dict(rows="0" * 16, intensity=16)])])
def test_matrix_rejects_entire_frame(bad):
    assert validate_max7219(dict(frame(), **bad), 1) is None


def test_matrix_burst_latest_snapshot_timer_and_warning_limit():
    async def run():
        now, events = [10.0], []
        async def sink(e):
            events.append(deepcopy(e))
        r = Runner(sink, monotonic=lambda: now[0])
        await r.configure_inputs("board", WIRING)
        await r._receive_max7219(frame(ts=1000000))
        await r._receive_max7219(frame("ff" * 8, ts=0))
        await r._receive_max7219(frame("00" * 8, ts=1))
        assert len(events) == 1
        assert r.output_events()[0] == frame("00" * 8)
        for _ in range(100):
            await r._receive_max7219(frame(count=4))
        assert len([e for e in events if e["type"] == "warning"]) == 1
        assert r.max7219 == frame("00" * 8)
        r._matrix_timer.cancel()
        now[0] += .02
        await r._flush_matrix(r._matrix_generation)
        assert len([e for e in events if e["type"] == "max7219"]) == 1
        r._matrix_timer.cancel()
        now[0] += .014
        await r._flush_matrix(r._matrix_generation)
        assert events[-1] == frame("00" * 8)
        now[0] += 1
        await r._receive_max7219(frame("00" * 8, ts=99))
        assert r.max7219["ts"] == 99 and events[-1]["ts"] == 1
        await r._receive_max7219(frame("00" * 8, intensity=9))
        assert events[-1]["mods"][0]["intensity"] == 9
        r._cancel_matrix()
    asyncio.run(run())


def test_matrix_real_trailing_timer_and_stop_generation():
    async def run():
        events, done = [], asyncio.Event()
        async def sink(e):
            events.append((time.monotonic(), deepcopy(e)))
            if e == frame("00" * 8):
                done.set()
        r = Runner(sink)
        await r.configure_inputs("board", WIRING)
        await r._receive_max7219(frame())
        await r._receive_max7219(frame("00" * 8))
        await asyncio.wait_for(done.wait(), 1)
        assert events[1][0] - events[0][0] >= 1 / 30 - .001
        await r._receive_max7219(frame("ff" * 8))
        generation = r._matrix_generation
        await r.stop()
        before = deepcopy(events)
        await r._flush_matrix(generation)
        await asyncio.sleep(.05)
        assert events == before and r.max7219 == frame("ff" * 8)
        await r._begin_spi()
        assert r.max7219 == frame("00" * 8, ts=0, intensity=0)
        r._cancel_matrix()
    asyncio.run(run())


def test_matrix_new_run_cancels_timer_task_already_in_broadcast():
    async def run():
        entered, release, events = asyncio.Event(), asyncio.Event(), []
        async def sink(e):
            if e == frame("ff" * 8):
                entered.set()
                await release.wait()
            events.append(deepcopy(e))
        r = Runner(sink)
        await r.configure_inputs("board", WIRING)
        await r._receive_max7219(frame())
        await r._receive_max7219(frame("ff" * 8))
        await asyncio.wait_for(entered.wait(), 1)
        await r._begin_spi()
        release.set()
        await asyncio.sleep(.05)
        assert events == [frame(), frame("00" * 8, ts=0, intensity=0)]
        assert r._matrix_task is None
    asyncio.run(run())


@pytest.mark.parametrize("change", ["board", "bus", "cs", "count", "remove"])
def test_matrix_identity_cancels_image_and_timer(change):
    async def run():
        r = Runner(asyncio.Queue().put)
        wiring = deepcopy(WIRING)
        await r.configure_inputs("board", wiring)
        await r._receive_max7219(frame())
        await r._receive_max7219(frame("ff" * 8))
        if change == "remove":
            wiring["spi"]["max7219"] = None
        elif change == "bus":
            wiring["spi"]["bus"] = "SPI2"
        elif change in ("cs", "count"):
            wiring["spi"]["max7219"][change] = 4 if change == "count" else "PB8"
        await r.configure_inputs("other" if change == "board" else "board", wiring)
        assert r.max7219 is None and r._matrix_timer is None and r._matrix_pending is None
    asyncio.run(run())


def test_grade_latest_raw_frame_no_frame_black_and_exact_bytes():
    fw = grade.VFirmware.__new__(grade.VFirmware)
    fw.wiring, fw.max7219 = deepcopy(WIRING), None
    cond = {"max7219": {"mod": 0, "rows": "00" * 8}}
    assert not grade.check(fw, cond)[0]
    for i in range(200):
        rows = f"{i:02x}" * 8
        fw._apply(frame(rows))
        assert grade.check(fw, {"max7219": {"mod": 0, "rows": rows.upper()}})[0]
    previous = deepcopy(fw.max7219)
    fw._apply(frame(count=4))
    assert fw.max7219 == previous
    assert not grade.check(fw, cond)[0]


@pytest.mark.parametrize("value", [None, {}, {"mod": True, "rows": "00" * 8},
    {"mod": -1, "rows": "00" * 8}, {"mod": 4, "rows": "00" * 8},
    {"mod": 0, "rows": "x" * 16}, {"mod": 0, "rows": "0" * 15},
    {"mod": 0, "bar": 4}])
def test_grade_bad_matrix_condition(value):
    with pytest.raises(grade.ScenarioError):
        grade.validate_scenario(scenario([{"expect": {"max7219": value}}]))


def test_grade_scenario_input_validator_and_wiring_count():
    sc = scenario([{"mcp3008": {"ch7": 5500, "extra": True}},
                   {"expect": {"all": [{"max7219": {"mod": 0, "rows": "00" * 8}}]}}],
                  {"mcp3008": {"ch0": 0}})
    grade.validate_scenario(sc)
    assert grade.p4_features(sc["tests"][0], WIRING) == {"mcp3008", "max7219"}
    with pytest.raises(grade.ScenarioError):
        grade.p4_features(sc["tests"][0], {})
    sc["tests"][0]["steps"][1]["expect"]["all"][0]["max7219"]["mod"] = 1
    with pytest.raises(grade.ScenarioError):
        grade.p4_features(sc["tests"][0], WIRING)
    for initial in ({"mcp3008": {}}, {"mcp3008": {"ch1": True}}, {"mcp3008": []}):
        with pytest.raises(grade.ScenarioError):
            grade.validate_scenario(scenario([{"wait": 1}], initial))


def test_grade_initial_and_steps_fresh_process_before_sync(monkeypatch):
    sent, children = [], []
    class Child:
        def __init__(self):
            self.stdin, self.pid = Writer(), 123
            children.append(self)
    monkeypatch.setattr(grade, "retry_launch", lambda *a, **kw: Child())
    monkeypatch.setattr(grade, "ProcessTree", lambda **kw: SimpleNamespace(attach=lambda pid: None))
    monkeypatch.setattr(grade.threading, "Thread", lambda **kw: SimpleNamespace(start=lambda: None))
    monkeypatch.setattr(grade.VFirmware, "_next", lambda *a: dict(type="ready", clock="virtual"))
    monkeypatch.setattr(grade.VFirmware, "send", lambda fw, event: sent.append(event))
    for initial in ({"mcp3008": {"ch0": 0, "ch7": 5500}}, {}):
        sent.clear()
        fw = grade.VFirmware("unused", {}, initial, 1, wiring=WIRING)
        assert fw.max7219 is None
        assert sent == ([dict(type="mcp3008", ch0=0, ch7=5500)] if initial else []) + [{"type": "sync"}]
        grade.run_step(fw, {"mcp3008": {"ch1": 825, "extra": 1}})
        assert sent[-1] == dict(type="mcp3008", ch1=825)
    assert len(children) == 2


@pytest.mark.parametrize("steps,initial", [
    ([{"expect": {"max7219": {"mod": 0, "rows": "00" * 8}}}], {}),
    ([{"mcp3008": {"ch1": 0}}], {}), ([{"wait": 1}], {"mcp3008": {"ch0": 1650}})])
def test_grade_engine_missing_feature_is_unsupported(monkeypatch, steps, initial):
    program = SimpleNamespace(stdout="", stderr="", cleanup=lambda: None)
    backend = SimpleNamespace(validate=lambda *a, **kw: dict(features=["virtual_clock"]),
                              build=lambda *a, **kw: program)
    monkeypatch.setattr(grade, "run_test", lambda *a, **kw: pytest.fail("Unsupported test launched"))
    result = grade.grade_code("mock", board="nucleo_f446re", engine="emulator",
                              scenario=scenario(steps, initial), plan={"wiring": deepcopy(WIRING)},
                              emulator_backend=backend)
    assert result["tests"][0]["unsupported"]
    assert "không hỗ trợ" in result["tests"][0]["failure"]["message"]


def test_ws_run_stop_replay_reset_broadcast_and_reconnect(monkeypatch, mock_script):
    original, wiring = server.prepare, deepcopy(WIRING)
    def prepare(*args, **kwargs):
        plan = original(*args, **kwargs)
        plan["wiring"] = deepcopy(wiring)
        return plan
    monkeypatch.setattr(server, "prepare", prepare)
    app = server.create_app(compiler=lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    request = dict(code="mock", board="nucleo_f446re")
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert http.post("/api/run", json=request).json()["ok"]
        black = receive_until(ws, lambda e: e["type"] == "max7219")
        assert black == dict(frame("00" * 8, ts=0, intensity=0), node="main")
        receive_until(ws, lambda e: e["type"] == "ready")
        assert http.post("/api/stop").json()["ok"]
        ws.send_json(dict(type="mcp3008", ch0=0, ch7=5500))
        state = receive_until(ws, lambda e: e["type"] == "input_state" and e["mcp3008"])
        assert state["mcp3008"] == {"ch0": 0, "ch7": 5500}
        assert http.post("/api/run", json=request).json()["ok"]
        echoed = receive_until(ws, lambda e: e["type"] == "echo" and e["event"]["type"] == "mcp3008")
        assert echoed["event"] == dict(type="mcp3008", ch0=0, ch7=5500)
        r = app.state.runner
        r._monotonic = lambda: 10
        http.portal.call(r._receive_max7219, frame())
        http.portal.call(r._receive_max7219, frame("ff" * 8))
        with http.websocket_connect("/ws") as other:
            status = other.receive_json()
            assert status["type"] == "status" and status["input_state"]["mcp3008"] == {"ch0": 0, "ch7": 5500}
            assert other.receive_json() == dict(frame("ff" * 8), node="main")
        wiring["spi"]["mcp3008"]["cs"] = "PB8"
        # Drain earlier input states by waiting for the identity-reset state.
        assert http.post("/api/run", json=request).json()["ok"]
        reset = receive_until(ws, lambda e: e["type"] == "input_state" and e["mcp3008"] == {})
        assert reset["node"] == "main" and r.mcp3008 == {}
        assert http.post("/api/stop").json()["ok"]


def test_multi_node_ws_cache_log_and_removed_node_generation(files):
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        for r in app.state.runners.values():
            http.portal.call(r.configure_inputs, "board", WIRING)
        with http.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.receive_json()
            ws.send_json(dict(type="mcp3008", node="missing", ch0=1))
            ws.send_json(dict(type="mcp3008", node=[], ch0=1))
            ws.send_json(dict(type="mcp3008", node="esp32_1", ch0=1650))
            state = receive_until(ws, lambda e: e["type"] == "input_state")
            assert state["node"] == "esp32_1" and state["mcp3008"] == {"ch0": 1650}
            assert app.state.runners["main"].mcp3008 == {}
            for node, r in app.state.runners.items():
                http.portal.call(r._receive_spi_log, log())
                event = receive_until(ws, lambda e: e["type"] == "bus_log")
                assert event["bus"] == f"spi-{node}-SPI1"
                assert event["items"][0]["from"] == node
        old = app.state.runners["esp32_1"]
        http.portal.call(old._receive_max7219, frame())
        http.portal.call(old._receive_max7219, frame("ff" * 8))
        generation = old._matrix_generation
        reduced = [dict(f, content=json.dumps({"schema_version": 1,
                    "nodes": [{"id": "main", "dir": ""}], "links": []}))
                   if f["path"] == "system.json" else f for f in files if not f["path"].startswith("esp32_1/")]
        assert http.post("/api/project/analyze", json={"files": reduced}).json()["ok"]
        assert old._matrix_timer is None and old._matrix_pending is None
        http.portal.call(old._flush_matrix, generation)
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        replacement = app.state.runners["esp32_1"]
        assert replacement is not old and replacement.mcp3008 == {} and replacement._spi_times == {}


def test_boards_spis_exact_passthrough_including_absence(monkeypatch):
    manifest = {"boards": [{"id": "with", "spis": {"SPI0": {"sck": ["GP2"], "miso": [], "mosi": ["GP3"]}}},
                           {"id": "without"}]}
    monkeypatch.setattr(server, "load_manifest", lambda *a: deepcopy(manifest))
    backend = SimpleNamespace(engines=lambda: {})
    with TestClient(server.create_app(emulator_backend=backend, warm_pool=False)) as http:
        boards = http.get("/api/boards").json()
    assert boards[0]["spis"] == manifest["boards"][0]["spis"]
    assert "spis" not in boards[1]


def test_v8_no_spi_roundtrip_keeps_every_byte():
    raw = {"main.c": '#include "stm32f4xx_hal.h"\r\nint main(void){HAL_Init();while(1){HAL_Delay(10);}}\r\n',
           "vhal.json": '{ "board": "nucleo_f446re", "wiring": "default" }\r\n',
           "README.md": "Dự án v8 — không có thiết bị SPI.\r\n"}
    before = {p: text.encode("utf-8") for p, text in raw.items()}
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": raw}).json()["ok"]
        saved = projects.normalized_files(app.state.project_files)
    assert {p: text.encode("utf-8") for p, text in saved.items()} == before
    assert "spi" not in json.loads(saved["vhal.json"])
    assert projects.parts()["version"] >= 9


def test_adc_serialization_during_ready_replay():
    async def run():
        r = Runner(asyncio.Queue().put)
        await r.configure_inputs("board", WIRING)
        await r.send(dict(type="mcp3008", ch0=0))
        entered, release = asyncio.Event(), asyncio.Event()
        p = process()
        async def drain():
            entered.set()
            await release.wait()
        p.stdin.drain = drain
        p.stdout = asyncio.StreamReader()
        p.stdout.feed_data(b'{"type":"ready"}\n')
        p.stdout.feed_eof()
        r.process = p
        reading = asyncio.create_task(r._stdout(p))
        await asyncio.wait_for(entered.wait(), 1)
        sending = asyncio.create_task(r.send(dict(type="mcp3008", ch1=825)))
        await asyncio.sleep(0)
        assert not sending.done()
        release.set()
        await asyncio.wait_for(asyncio.gather(reading, sending), 1)
        assert p.stdin.events == [dict(type="mcp3008", ch0=0), {"type": "sync"},
                                  dict(type="mcp3008", ch1=825)]
    asyncio.run(run())


NATIVE = ROOT / "c-runtime/examples/nucleo_f446re/17_p4_spi_matrix_adc"


@pytest.mark.skipif(not NATIVE.is_dir(), reason="runtime chưa có ví dụ P4.0")
def test_native_half_scale_serial_and_matrix():
    source = [{"path": p.relative_to(NATIVE).as_posix(), "content": p.read_text(encoding="utf-8")}
              for p in sorted(NATIVE.rglob("*")) if p.is_file()]
    app, observations = server.create_app(warm_pool=False), queue.Queue()
    original = app.state.runner.broadcast
    async def observe(event):
        observations.put(deepcopy(event))
        await original(event)
    app.state.runner.broadcast = observe
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        result = http.post("/api/run", json=dict(files=source, board="nucleo_f446re")).json()
        assert result["ok"], result
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json(dict(type="mcp3008", ch0=1650))
        deadline, text, matrix = time.monotonic() + 20, "", False
        while time.monotonic() < deadline:
            try:
                event = observations.get(timeout=max(.001, deadline - time.monotonic()))
            except queue.Empty:
                break
            if event.get("type") == "uart_tx":
                text += event.get("text", "")
            if event.get("type") == "max7219":
                matrix |= any(m["rows"] == "f0f0f0f0f0f0f0f0" for m in event["mods"])
            if "CH0=512" in text and matrix:
                break
        assert "CH0=512" in text, text
        assert matrix
        assert http.post("/api/stop").json()["ok"]

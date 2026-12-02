"""F5 limits, page reload, real firmware and runtime policy forwarding."""
import asyncio
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import grade, projects, server
from bridge.boards import ROOT
from bridge.emulator import EmulatorBackend
from bridge.runner import Runner, validate_input
from bridge.tests.test_runner import until
from bridge.tests.test_server import receive_until, ScriptProgram

F5 = pytest.mark.skipif(projects.runtime().parts()["version"] < 2, reason="runtime F5 chưa có")


def test_limits_are_runtime_policy(monkeypatch, mock_script):
    # Deliberately use non-F5 capacities: catches replacement with new constants.
    monkeypatch.setattr(projects.runtime(), "LIMITS", dict(projects.runtime().LIMITS, buttons=9, adc=5))
    async def check():
        queue = asyncio.Queue()
        r = Runner(queue.put)
        events = [{"type": "btn", "id": 8, "state": 1}, {"type": "adc", "ch": 4, "val": 4095}]
        for e in events:
            assert validate_input(e) == e
            await r.send(e)
        assert validate_input({"type": "btn", "id": 9, "state": 1}) is None
        assert validate_input({"type": "adc", "ch": 5, "val": 0}) is None
        try:
            await r.configure_inputs("first", {})
            await r.start(mock_script)
            await until(queue, lambda e: e["type"] == "ready")
            for e in events:
                assert (await until(queue, lambda e: e["type"] == "echo"))["event"] == e
            await r.stop()
            await r.configure_inputs("second", {})
            assert r.buttons == [0] * 9 and r.adcs == [0] * 5
        finally:
            await r.stop()
    asyncio.run(check())
    sc = {"version": 1, "tests": [{"name": "dynamic limits", "initial": {"btn": {"8": 1}, "adc": {"4": 4095}},
        "steps": [{"btn": 8, "state": 0}, {"press": 8}, {"adc": 4, "val": 0}]}]}
    assert grade.validate_scenario(sc) is sc
    for step in ({"btn": 9, "state": 1}, {"adc": 5, "val": 0}, {"adc": 4, "val": 4096}):
        with pytest.raises(grade.ScenarioError):
            grade.validate_step(step, "boundary")


@F5
def test_lcd_four_rows_survive_websocket_reload(tmp_path):
    from bridge.tests.conftest import install_manifest
    install_manifest(tmp_path)
    event = {"type": "lcd", "rows": [f"row {i}".ljust(20).encode().hex() for i in range(4)],
             "cols": 20, "on": 1, "ts": 42}
    script = tmp_path / "lcd.py"
    script.write_text("import json,sys\nprint(json.dumps({'type':'ready'}),flush=True)\n"
                      + f"print(json.dumps({event!r}),flush=True)\nfor line in sys.stdin: pass\n", encoding="utf-8")
    import sys
    app = server.create_app(tmp_path, lambda *a, **kw: ScriptProgram([sys.executable, "-u", str(script)]), warm_pool=False)
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            assert client.post("/api/run", json={"code": "mock"}).json()["ok"]
            assert receive_until(ws, lambda e: e["type"] == "lcd") == dict(event, node="main")
        with client.websocket_connect("/ws") as ws:
            assert receive_until(ws, lambda e: e["type"] == "lcd") == dict(event, node="main")
        assert client.post("/api/stop").json()["ok"]
    fw = SimpleNamespace(lcd=None)
    grade.VFirmware._apply(fw, event)
    assert grade.check(fw, {"lcd": 3, "is": "row 3"})[0]
    grade.VFirmware._apply(fw, dict(event, on=0))
    assert fw.lcd == [""] * 4
    assert grade.check(SimpleNamespace(lcd=["", ""]), {"lcd": 3, "is": ""})[0]


DIGITAL = [4, 5, 12, 13, 14, 16, 17, 18]
ANALOG = [32, 33, 34, 35]
WIRING = {"buttons": [{"pin": p, "active_low": False} for p in DIGITAL], "adc": ANALOG,
          "servo": False, "buzzer": False, "rgb": False, "seg7": False, "dht": False, "hcsr04": False, "hx711": False,
          "leds": [19], "i2c": {"sda": 21, "scl": 22, "lcd1602": False, "ds3231": False,
                                  "oled": False, "lm75": False, "lcd2004": 39, "ds1307": 104}}
SOURCE = '''#include <Arduino.h>
#include <stdio.h>
int pins[] = {4,5,12,13,14,16,17,18};
void setup() { Serial.begin(115200); for(int i=0;i<8;i++) pinMode(pins[i], INPUT); }
void loop() {
 char s[160];
 snprintf(s,sizeof(s),"D:%d%d%d%d%d%d%d%d A:%d,%d,%d,%d\\n",
 digitalRead(4),digitalRead(5),digitalRead(12),digitalRead(13),digitalRead(14),digitalRead(16),digitalRead(17),digitalRead(18),
 analogRead(32),analogRead(33),analogRead(34),analogRead(35));
 Serial.print(s); delay(10);
}
'''


def all_parts_files():
    types = ["pir", "line", "obstacle", "reed"] * 2 + ["ldr", "soil", "mq2", "rain", "relay", "lcd2004", "ds1307"]
    instances = []
    for i, t in enumerate(types):
        slot = f"buttons.{i}" if i < 8 else f"adc.{i-8}" if i < 12 else "leds.0" if i == 12 else f"i2c.{t}"
        instances.append({"id": f"p{i}", "type": t, "slot": slot})
    return [{"path": "main.ino", "content": SOURCE},
            {"path": "vhal.json", "content": json.dumps({"board": "esp32_arduino", "wiring": WIRING})},
            {"path": "scene.json", "content": json.dumps({"schema_version": 1, "instances": instances})}]


@F5
def test_all_new_parts_real_run_analyze_grade_and_replay():
    files = all_parts_files()
    initial = {"btn": {str(i): i % 2 for i in range(8)}, "adc": {str(i): 100 * (i+1) for i in range(4)}}
    expected = "D:01010101 A:100,200,300,400"
    with TestClient(server.create_app(warm_pool=False)) as client:
        result = client.post("/api/project/analyze", json={"files": files}).json()
        assert result["ok"], result
        assert result["analysis"] == projects.runtime().analyze(files)
        assert result["analysis"]["scene"]["ok"], result
        with client.websocket_connect("/ws") as ws:
            ws.receive_json()
            for i in range(8): ws.send_json({"type": "btn", "id": i, "state": i % 2})
            for i in range(4): ws.send_json({"type": "adc", "ch": i, "val": 100*(i+1)})
            # A valid RTC event acknowledges all earlier input messages on this socket.
            ws.send_json({"type": "rtc", "time": "2026-01-01T00:00:00"})
            state = receive_until(ws, lambda e: e["type"] == "input_state")
            assert state["buttons"] == [i % 2 for i in range(8)]
            assert state["adcs"] == [100, 200, 300, 400]
            run_expected = expected
            for run in range(2):
                result = client.post("/api/run", json={"board": "esp32_arduino", "files": files}).json()
                assert result["ok"], result
                receive_until(ws, lambda e: e["type"] == "ready")
                text = ""
                for _ in range(100):
                    e = ws.receive_json()
                    if e["type"] == "uart_tx": text += e["text"]
                    if run_expected in text: break
                assert run_expected in text, text
                if run == 0:
                    for i in range(8): ws.send_json({"type": "btn", "id": i, "state": (i+1) % 2})
                    for i in range(4): ws.send_json({"type": "adc", "ch": i, "val": 1000+i})
                    run_expected = "D:10101010 A:1000,1001,1002,1003"
                    text = ""
                    for _ in range(100):
                        e = ws.receive_json()
                        if e["type"] == "uart_tx": text += e["text"]
                        if run_expected in text: break
                    assert run_expected in text, text
                assert client.post("/api/stop").json()["ok"]
    sc = {"version": 1, "tests": [{"name": "all channels", "initial": initial, "steps": [
        {"expect": {"uart": expected}, "within": 100}, {"btn": 7, "state": 0}, {"adc": 3, "val": 4095},
        {"expect": {"uart": "D:01010100 A:100,200,300,4095"}, "within": 100}]}]}
    report = grade.grade_code(files=files, board="esp32_arduino", scenario=sc)
    assert report["ok"] and report["score"] == report["max_score"], report


@F5
@pytest.mark.parametrize("pair", [("lcd1602", "lcd2004"), ("ds3231", "ds1307")])
def test_i2c_conflicts_report_both_slots(pair):
    wiring = {"i2c": {pair[0]: 39 if pair[0] == "lcd1602" else 104,
                      pair[1]: 39 if pair[1] == "lcd2004" else 104}}
    expected = projects.runtime().check_wiring("nucleo_f446re", wiring)
    with TestClient(server.create_app(warm_pool=False)) as client:
        result = client.post("/api/wiring/check", json={"board": "nucleo_f446re", "wiring": wiring}).json()
    assert result == expected
    assert not result["ok"]
    for name in pair:
        assert any(name in json.dumps(issue) for issue in result["issues"]), result


@F5
def test_real_smart_home_lcd_reload():
    path = ROOT / "c-runtime/examples/nucleo_f446re/08_smart_home"
    files = [{"path": p.relative_to(path).as_posix(), "content": p.read_text(encoding="utf-8")}
             for p in sorted(path.rglob("*")) if p.is_file()]
    assert files, "runtime thiếu ví dụ smart_home"
    with TestClient(server.create_app(warm_pool=False)) as client:
        with client.websocket_connect("/ws") as ws:
            result = client.post("/api/run", json={"board": "nucleo_f446re", "files": files}).json()
            assert result["ok"], result
            event = receive_until(ws, lambda e: e["type"] == "lcd")
            assert event["cols"] == 20 and len(event["rows"]) == 4
            assert all(len(bytes.fromhex(row)) == 20 for row in event["rows"])
        with client.websocket_connect("/ws") as ws:
            event = receive_until(ws, lambda e: e["type"] == "lcd")
            assert event["cols"] == 20 and len(event["rows"]) == 4
        assert client.post("/api/stop").json()["ok"]


@F5
def test_engines_and_parts_forward_runtime():
    backend = EmulatorBackend()
    expected = backend._api().engines()
    assert backend.engines() == expected
    for board, info in expected.items():
        if info.get("available"):
            assert {"lcd2004", "ds1307"} <= set(info["features"]), (board, info)
    blue = expected["bluepill_f103"]
    if not blue["available"]:
        assert blue.get("reason"), blue
    with TestClient(server.create_app(warm_pool=False)) as client:
        assert client.get("/api/parts").json() == projects.runtime().parts()
        boards = client.get("/api/boards").json()
        for board in boards:
            assert board["emulator"] == expected.get(board["id"])


@F5
@pytest.mark.parametrize("name", ["01_blink_uart.c", "02_pir_relay_ldr"])
def test_bluepill_real_example_run_and_grade(name):
    path = ROOT / "c-runtime/examples/bluepill_f103" / name
    if path.is_dir():
        source = {"files": [{"path": p.relative_to(path).as_posix(), "content": p.read_text(encoding="utf-8")}
                            for p in sorted(path.rglob("*")) if p.is_file()]}
    else:
        if not path.is_file(): path = path.with_suffix(".c")
        source = {"code": path.read_text(encoding="utf-8")}
    with TestClient(server.create_app(warm_pool=False)) as client, client.websocket_connect("/ws") as ws:
        result = client.post("/api/run", json=dict(source, board="bluepill_f103")).json()
        assert result["ok"], result
        receive_until(ws, lambda e: e["type"] == "ready")
        receive_until(ws, lambda e: e["type"] == "uart_tx" and e.get("text"))
        assert client.post("/api/stop").json()["ok"]
    sc = {"version": 1, "tests": [{"name": "example UART", "steps": [{"expect": {"uart_re": "."}, "within": 2000}]}]}
    report = grade.grade_code(**source, board="bluepill_f103", scenario=sc)
    assert report["ok"] and report["score"] == report["max_score"], report


@F5
@pytest.mark.parametrize("board", ["nucleo_f446re", "nucleo_f411re"])
@pytest.mark.parametrize("engine", ["native", "emulator"])
def test_lab08_solutions_and_wrong_programs(board, engine):
    lab = ROOT / "c-runtime/labs/lab08_smart_home"
    if not (lab / "lab.json").is_file(): pytest.skip("lab08 runtime chưa có")
    if engine == "emulator":
        info = EmulatorBackend().engines().get(board, {})
        if not info.get("available") or not {"virtual_clock", "lcd2004", "ds1307"} <= set(info.get("features", [])):
            pytest.skip("engine chưa đủ feature lab08")
    metadata = json.loads((lab / "lab.json").read_text(encoding="utf-8"))
    solution = lab / metadata["solutions"][board]
    report = grade.grade_code(code=solution.read_text(encoding="utf-8"), board=board, lab=lab.name, engine=engine)
    print(json.dumps({"board": board, "engine": engine, "report": report}, ensure_ascii=False))
    assert report["ok"] and report["score"] == report["max_score"] == 10, report
    wrong = [lab / m["file"] for m in metadata.get("mutants", []) if m["board"] == board]
    assert len(metadata.get("mutants", [])) >= 2
    for source in wrong:
        report = grade.grade_code(code=source.read_text(encoding="utf-8"), board=board, lab=lab.name, engine=engine)
        assert report["ok"] and report["score"] < 10, report

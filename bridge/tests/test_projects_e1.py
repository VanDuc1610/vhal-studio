from bridge.projects import runtime
import asyncio
import json
import os
from pathlib import Path
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

from fastapi.testclient import TestClient
import httpx
import pytest
import websockets

from bridge.boards import ROOT
from bridge.compiler import compile_code
from bridge.grade import VFirmware, check, run_step, validate_scenario, ScenarioError, grade_code
from bridge.runner import Runner, validate_input
from bridge.emulator import EmulatorBackend
from bridge.server import create_app
from bridge.tests.test_server import receive_until
from bridge.tests.test_server import ScriptProgram
from bridge.tests.test_emulator_live import live, require, event_until


def project_files(board="nucleo_f446re", name="05_cubemx_uart_adc_dma"):
    folder = ROOT / "c-runtime/examples" / board / name
    return [{"path": folder.name + "/" + p.relative_to(folder).as_posix(), "content": p.read_text(encoding="utf-8")}
            for p in sorted(folder.rglob("*")) if p.is_file()]


def test_analyze_metadata_errors_and_request_limit():
    with TestClient(create_app(warm_pool=False)) as http:
        files = project_files() + [{"path": "05_cubemx_uart_adc_dma/Drivers/ignored.c", "content": "ignored"}]
        result = http.post("/api/project/analyze", json={"files": files}).json()
        assert result["ok"] and result["analysis"]["kind"] == "cubemx"
        assert result["plan"]["board"] == "nucleo_f446re"
        assert any("Drivers/" in i["path"] for i in result["plan"]["ignored"])
        for path in ("../x.c", "C:/x.c"):
            result = http.post("/api/run", json={"files": [{"path": path, "content": "x"}]}).json()
            assert not result["ok"] and "hợp lệ" in result["error"]
        assert not http.post("/api/run", json={"code": "x", "files": files}).json()["ok"]
        bad = [{"path": "main.c", "content": "int main(void){}"}, {"path": "vhal.json", "content": json.dumps({"wiring": {"leds": ["PA5"], "servo": ["PA5"]}})}]
        result = http.post("/api/run", json={"board": "nucleo_f446re", "files": bad}).json()
        assert not result["ok"] and "PA5" in result["error"]
        assert http.post("/api/run", content=b" " * (6 * 1024 * 1024 + 1)).status_code == 413
        examples = http.get("/api/examples").json()
        assert any(e["name"] == "05_cubemx_uart_adc_dma/" and e["files"] for e in examples)
        boards = {b["id"]: b for b in http.get("/api/boards").json()}
        assert all(k in boards["nucleo_f446re"] for k in ("pins", "wiring", "i2c_buses"))


def test_native_project_and_arduino_prototypes():
    for board, files, banner, command, reply in [
        ("nucleo_f446re", project_files(), "@ 180 MHz", "adc\n", "ADC0=4095 ADC1=1000"),
        ("esp32_arduino", project_files("esp32_arduino", "04_multi_file_sketch"), "", "ping\n", "pong"),
    ]:
        started = time.perf_counter()
        with TestClient(create_app(warm_pool=False)) as http, http.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.send_json({"type": "adc", "ch": 0, "val": 4095})
            ws.send_json({"type": "adc", "ch": 1, "val": 1000})
            result = http.post("/api/run", json={"board": board, "files": files}).json()
            assert result["ok"], result
            print(f"PROJECT BUILD {board}: {time.perf_counter()-started:.3f}s", flush=True)
            receive_until(ws, lambda e: e["type"] == "ready")
            uart, pwm, gpio = "", False, set()
            ws.send_json({"type": "uart_rx", "text": command})
            while not (reply in uart and banner in uart and (pwm if board.startswith("nucleo") else len(gpio) == 2)):
                event = ws.receive_json()
                uart += event.get("text", "") if event["type"] == "uart_tx" else ""
                pwm |= event["type"] == "pwm" and event["pin"] == 1 and event["duty"] >= 250
                if event["type"] == "gpio" and event["pin"] == 1:
                    gpio.add(event["val"])
            if board.startswith("nucleo"):
                # EXTI can arrive before the UART reply, so trigger a fresh edge.
                ws.send_json({"type": "btn", "id": 0, "state": 0})
                ws.send_json({"type": "btn", "id": 0, "state": 1})
                receive_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1)
            assert http.post("/api/stop").json()["ok"]
    program = compile_code("void setup(){ helper(); }\nvoid loop(){}\nvoid helper(){}\n", board="esp32_arduino")
    program.cleanup()


def test_emulator_cubemx(live):
    require(live, "nucleo_f446re")
    async def scenario():
        async with httpx.AsyncClient(base_url=live["base"], timeout=240) as http, websockets.connect(live["ws"]) as ws:
            for ch, val in ((0, 4095), (1, 1000)):
                await ws.send(json.dumps({"type": "adc", "ch": ch, "val": val}))
            result = (await http.post("/api/run", json={"board": "nucleo_f446re", "engine": "emulator", "files": project_files()})).json()
            assert result["ok"], result
            await event_until(ws, lambda e: e.get("state") == "compiling", check_errors=False)
            await event_until(ws, lambda e: e["type"] == "ready")
            await ws.send(json.dumps({"type": "uart_rx", "text": "adc\n"}))
            uart, pwm = "", False
            async def outputs():
                nonlocal uart, pwm
                while not ("@ 180 MHz" in uart and "ADC0=4095 ADC1=1000" in uart and pwm):
                    e = json.loads(await ws.recv())
                    uart += e.get("text", "") if e["type"] == "uart_tx" else ""
                    pwm |= e["type"] == "pwm" and e["pin"] == 1 and e["duty"] >= 250
            await asyncio.wait_for(outputs(), 30)
            await ws.send(json.dumps({"type": "btn", "id": 0, "state": 1}))
            await event_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1, 10)
            await http.post("/api/stop")
    asyncio.run(scenario())


def test_new_inputs_and_grading_mock(tmp_path):
    for event in ({"type": "dht", "temp": True, "hum": 0}, {"type": "distance", "mm": 19}, {"type": "distance", "mm": 1.5}):
        assert validate_input(event) is None
    code = '''import json,sys
print(json.dumps({"type":"ready","clock":"virtual"}),flush=True)
values={}
for line in sys.stdin:
 e=json.loads(line)
 if e['type'] in ('dht','distance'): values[e['type']]=e
 if e['type']=='run':
  if values.get('dht',{}).get('temp')==30500 and values.get('distance',{}).get('mm')==150:
   for v in [{"type":"lcd","rows":["54656d703a2033302e35df002020202020","20202020202020202020202020202020"],"on":1},{"type":"servo","id":1,"us":1500},{"type":"rgb","r":250,"g":0,"b":4}]: print(json.dumps(v),flush=True)
  print(json.dumps({'type':'time','t':e['until']}),flush=True)
'''
    script = tmp_path / "mock.py"
    script.write_text(code, encoding="utf-8")
    fw = VFirmware([sys.executable, "-u", str(script)], os.environ, {"dht": {"temp": 30.5, "hum": 65}, "distance": 150}, 2)
    try:
        fw.run_to(1)
        for condition in ({"lcd": 0, "is": "Temp: 30.5°\x00"}, {"lcd": 0, "re": "30\\.5"}, {"servo": 1, "min": 89, "max": 91}, {"rgb": [255, 0, 0]}):
            validate_scenario({"version": 1, "tests": [{"name": "x", "steps": [{"hold": condition, "for": 1}]}]})
            assert check(fw, condition)[0]
        for condition in ({"lcd": 0, "is": "wrong"}, {"servo": 1, "min": 0, "max": 10}, {"rgb": [0, 255, 0]}):
            assert not check(fw, condition)[0]
        assert run_step(fw, {"dht": {"temp": 30.5, "hum": 65}}) is None
        assert run_step(fw, {"distance": 150}) is None
        assert run_step(fw, {"hold": {"all": [{"servo": 1, "min": 85, "max": 95}, {"rgb": [255, 0, 0]}]}, "for": 2}) is None
        assert run_step(fw, {"hold": {"lcd": 0, "is": "wrong"}, "for": 1}) is not None
    finally:
        fw.kill()
    for condition in ({"lcd": 4 if runtime().parts()["version"] >= 2 else 2, "is": "x"}, {"servo": runtime().LIMITS["servo"], "min": 0, "max": 180}, {"rgb": [0,0,0], "unknown": 1}):
        with pytest.raises(ScenarioError):
            validate_scenario({"version": 1, "tests": [{"name": "x", "steps": [{"expect": condition}]}]})


def test_ws_replay_and_forward_new_peripherals(tmp_path):
    script = tmp_path / "echo.py"
    script.write_text('''import json,sys
print(json.dumps({"type":"ready"}),flush=True)
for line in sys.stdin:
 event=json.loads(line)
 print(json.dumps({"type":"echo","event":event}),flush=True)
 if event['type']=='sync':
  for kind in ('lcd','servo','rgb'): print(json.dumps({'type':kind,'payload':'unchanged'}),flush=True)
''', encoding="utf-8")
    app = create_app(compiler=lambda *a, **kw: ScriptProgram([sys.executable, "-u", str(script)]), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        ws.receive_json()
        inputs = [{"type": "dht", "temp": -40000, "hum": 100000}, {"type": "distance", "mm": 0}]
        for event in inputs + [{"type": "distance", "mm": 19}]:
            ws.send_json(event)
        assert http.post("/api/run", json={"code": "x"}).json()["ok"]
        echoes = [receive_until(ws, lambda e: e["type"] == "echo")["event"] for _ in range(3)]
        assert echoes == inputs + [{"type": "sync"}]
        for kind in ("lcd", "servo", "rgb"):
            assert receive_until(ws, lambda e: e["type"] == kind) == {"type": kind, "payload": "unchanged", "node": "main"}


def test_grade_files_and_optional_lab06():
    directory = ROOT / "c-runtime/labs/lab01_blink"
    metadata = json.loads((directory / "lab.json").read_text(encoding="utf-8"))
    code = (directory / metadata["solutions"]["generic"]).read_text(encoding="utf-8")
    with TestClient(create_app(warm_pool=False)) as http:
        report = http.post("/api/grade", json={"files": [{"path": "folder/main.c", "content": code}], "board": "generic", "lab": "lab01_blink"}).json()
    assert report["ok"] and report["score"] == report["max_score"], report


def test_lab06_when_available():
    directory = ROOT / "c-runtime/labs/lab06_lcd_dht"
    if not directory.is_dir():
        pytest.skip("Runtime chưa cung cấp lab06_lcd_dht")
    metadata = json.loads((directory / "lab.json").read_text(encoding="utf-8"))
    for board, source in metadata["solutions"].items():
        report = grade_code((directory / source).read_text(encoding="utf-8"), board=board, lab="lab06_lcd_dht")
        assert report["ok"] and report["score"] == report["max_score"], report


def test_emulator_receives_original_tree_and_env():
    files = [{"path": "Sketch/Sketch.ino", "content": "void setup(){ f(); }\nvoid loop(){}\n"},
             {"path": "Sketch/extra.ino", "content": "void f(){}\n"}]
    class BuildError(Exception):
        pass
    def build(board, source, out):
        assert (source / "Sketch/Sketch.ino").read_text(encoding="utf-8") == files[0]["content"]
        assert not list(source.rglob("*.ino.cpp"))
        return "", ["fake"]
    api = SimpleNamespace(engines=lambda: {"esp32_arduino": {"available": True}}, build=build, BuildError=BuildError)
    artifact = EmulatorBackend(api=api).build(files=files, board="esp32_arduino")
    try:
        assert artifact.env["VHAL_WIRING"]
    finally:
        artifact.cleanup()


def test_mixed_c_cpp_project_links_cxx_and_includes_headers():
    files = [{"path": "main.c", "content": '#include "helper.h"\nint main(void){return value();}\n'},
             {"path": "inc/helper.h", "content": '#ifdef __cplusplus\nextern "C" {\n#endif\nint value(void);\n#ifdef __cplusplus\n}\n#endif\n'},
             {"path": "helper.cpp", "content": '#include "helper.h"\n#include <string>\nint value(void){return std::string("seven").size();}\n'}]
    program = compile_code(files=files)
    program.cleanup()


@pytest.mark.parametrize("step", [
    {"dht": {"temp": True, "hum": 50}}, {"dht": {"temp": 30, "hum": 101}},
    {"dht": {"temp": 20, "hum": 50, "extra": 1}}, {"distance": 19}, {"distance": 4001},
    {"expect": {"servo": 0, "min": 90, "max": 20}}, {"expect": {"lcd": 0, "re": "["}},
])
def test_new_scenario_validation(step):
    with pytest.raises(ScenarioError):
        validate_scenario({"version": 1, "tests": [{"name": "bad", "steps": [step]}]})

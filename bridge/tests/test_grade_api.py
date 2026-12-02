from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time

from fastapi.testclient import TestClient
import pytest

from bridge import grade as grader
from bridge import server
from bridge.boards import ROOT
from bridge.compiler import CompilationError, find_compiler
from bridge.tests.conftest import install_manifest
from bridge.tests.test_server import receive_until


def test_labs_are_sorted_public_metadata_without_steps():
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.get("/api/labs")
        assert response.status_code == 200
        labs = response.json()
    assert len(labs) == len([p for p in (ROOT / "c-runtime/labs").iterdir() if (p / "lab.json").is_file()])
    assert any(lab["id"] == "lab05_thermo_alarm" for lab in labs)
    assert [lab["order"] for lab in labs] == sorted(lab["order"] for lab in labs)
    def no_steps(value):
        if isinstance(value, dict):
            assert "steps" not in value
            for child in value.values():
                no_steps(child)
        elif isinstance(value, list):
            for child in value:
                no_steps(child)
    no_steps(labs)
    for lab in labs:
        assert set(lab) - {"wiring_by_board"} == {"id", "title", "summary", "order", "boards", "readme", "starters", "tests", "max_score", "requires", "wiring"}
        metadata = json.loads((ROOT / "c-runtime/labs" / lab["id"] / "lab.json").read_text(encoding="utf-8"))
        assert lab["wiring"] == metadata.get("wiring")
        if "wiring_by_board" in lab:
            assert lab["wiring_by_board"] == metadata.get("wiring_by_board")
        assert lab["readme"] and lab["starters"]
        assert lab["max_score"] == sum(test["points"] for test in lab["tests"])
        assert all(set(test) == {"name", "points"} for test in lab["tests"])
        assert "solutions" not in lab


def test_board_outside_lab_and_path_traversal_rejected(tmp_path):
    install_manifest(tmp_path)
    lab = tmp_path / "c-runtime" / "labs" / "restricted"
    lab.mkdir(parents=True)
    (lab / "lab.json").write_text(json.dumps({"id": "restricted", "solutions": {"nucleo_f446re": "solution.c"}}), encoding="utf-8")
    (lab / "scenario.json").write_text(json.dumps({"version": 1, "tests": [{"name": "T", "steps": [{"wait": 1}]}]}), encoding="utf-8")
    with TestClient(server.create_app(tmp_path)) as http:
        report = http.post("/api/grade", json={"code": "x", "board": "generic", "lab": "restricted"}).json()
        assert report["ok"] is False and "không thuộc lab" in report["error"]
        report = http.post("/api/grade", json={"code": "x", "board": "generic", "lab": "../../boards"}).json()
        assert report["ok"] is False and "không hợp lệ" in report["error"]


@pytest.fixture
def real_compiler():
    try:
        find_compiler()
    except CompilationError as exc:
        pytest.skip(str(exc))


def test_three_grades_queue_to_two_active_and_all_complete(monkeypatch, real_compiler):
    active = peak = 0
    lock = threading.Lock()
    original = grader.grade_code
    def measured(*args, **kwargs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            time.sleep(0.1)
            return original(*args, **kwargs)
        finally:
            with lock:
                active -= 1
    monkeypatch.setattr(server, "grade_code", measured)
    directory, metadata, _ = grader.load_lab("lab03_adc_pwm")
    code = (directory / metadata["solutions"]["generic"]).read_text(encoding="utf-8")
    with TestClient(server.create_app(warm_pool=False)) as http, ThreadPoolExecutor(max_workers=3) as pool:
        futures = [pool.submit(http.post, "/api/grade", json={"code": code, "board": "generic", "lab": "lab03_adc_pwm"}) for _ in range(3)]
        reports = [future.result(timeout=60).json() for future in futures]
    assert peak == 2 and active == 0
    assert all(report["ok"] and report["score"] == report["max_score"] for report in reports), reports


def test_interactive_ws_runs_during_grade_without_virtual_events(monkeypatch, real_compiler):
    started = threading.Event()
    original = grader.grade_code
    def signal(*args, **kwargs):
        started.set()
        return original(*args, **kwargs)
    monkeypatch.setattr(server, "grade_code", signal)
    directory, metadata, _ = grader.load_lab("lab02_button")
    private_code = (directory / metadata["solutions"]["generic"]).read_text(encoding="utf-8")
    private_code = private_code.replace("vhal_init();", 'vhal_init(); vhal_uart_print("PRIVATE-GRADER-OUTPUT\\n");')
    interactive_code = '''
#include "vhal.h"
int main(void) {
    vhal_init();
    unsigned val = 0;
    for (;;) {
        vhal_gpio_write(0, val ^= 1);
        if (vhal_uart_available()) {
            while (vhal_uart_available()) vhal_uart_read();
            vhal_uart_print("interactive reply\\n");
        }
        vhal_delay_ms(20);
    }
}
'''
    app = server.create_app(warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws, ThreadPoolExecutor(max_workers=1) as pool:
        assert ws.receive_json()["state"] == "stopped"
        assert http.post("/api/run", json={"code": interactive_code}).json()["ok"]
        assert "clock" not in receive_until(ws, lambda e: e["type"] == "ready")
        process = app.state.runner.process
        future = pool.submit(http.post, "/api/grade", json={"code": private_code, "board": "generic", "lab": "lab02_button"})
        assert started.wait(5)
        ws.send_json({"type": "uart_rx", "text": "hello"})
        events = []
        while not future.done() or not any("interactive reply" in e.get("text", "") for e in events):
            event = ws.receive_json()
            events.append(event)
            assert event["type"] != "time"
            assert "PRIVATE-GRADER-OUTPUT" not in event.get("text", "")
        report = future.result(timeout=60).json()
        assert report["ok"] and report["score"] == report["max_score"], report
        assert process is app.state.runner.process and process.returncode is None
        assert any(e["type"] == "gpio" for e in events)
        assert any("PRIVATE-GRADER-OUTPUT" in test["uart"] for test in report["tests"])
        assert http.post("/api/stop").json() == {"ok": True}

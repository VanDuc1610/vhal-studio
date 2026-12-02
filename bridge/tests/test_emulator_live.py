"""Firmware built by the runtime API and exercised through real HTTP/WS."""

import asyncio
from contextlib import suppress
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import socket
import sys
import threading
import tempfile
import time

import httpx
import pytest
import uvicorn
import websockets

from bridge.boards import ROOT
from bridge.emulator import EmulatorBackend
from bridge.server import create_app


def emulator_processes():
    if os.name != "nt":
        return {}  # PID ownership assertions on the Windows dev host.
    class Entry(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("usage", wintypes.DWORD), ("pid", wintypes.DWORD),
                    ("heap", ctypes.c_size_t), ("module", wintypes.DWORD), ("threads", wintypes.DWORD),
                    ("parent", wintypes.DWORD), ("priority", wintypes.LONG), ("flags", wintypes.DWORD),
                    ("exe", wintypes.WCHAR * 260)]
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.argtypes = [wintypes.DWORD, wintypes.DWORD]
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.Process32FirstW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.Process32NextW.argtypes = [wintypes.HANDLE, ctypes.POINTER(Entry)]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    snapshot = kernel.CreateToolhelp32Snapshot(2, 0)
    entry = Entry()
    entry.size = ctypes.sizeof(entry)
    result = {}
    try:
        success = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while success:
            if entry.exe.lower() in ("renode.exe", "qemu-system-xtensa.exe"):
                result[entry.pid] = (entry.exe, entry.parent)
            success = kernel.Process32NextW(snapshot, ctypes.byref(entry))
    finally:
        kernel.CloseHandle(snapshot)
    return result


@pytest.fixture(scope="module")
def live():
    class MeasuredBackend(EmulatorBackend):
        def __init__(self):
            super().__init__()
            self.timings = []
        def build(self, code, **kwargs):
            started = time.perf_counter()
            result = super().build(code, **kwargs)
            self.timings.append((kwargs["board"], time.perf_counter() - started))
            return result
    backend = MeasuredBackend()
    infos = backend.engines()
    if not any(info.get("available") for info in infos.values()):
        pytest.skip("emu/api.engines(): toolchain Renode/QEMU chưa sẵn sàng")
    before = emulator_processes()
    app = create_app(emulator_backend=backend)
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    port = sock.getsockname()[1]
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False, lifespan="on"))
    thread = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True)
    thread.start()
    end = time.monotonic() + 25
    while not server.started and thread.is_alive() and time.monotonic() < end:
        time.sleep(0.02)
    try:
        assert server.started
        if any(info.get("available") and info["emulator"] == "renode" for info in infos.values()):
            assert app.state.emulator_pool.port
            print("EMU POOL: advertised port; warming both STM32 boards for 40s", flush=True)
            time.sleep(40)
        yield dict(base=f"http://127.0.0.1:{port}", ws=f"ws://127.0.0.1:{port}/ws",
                   app=app, backend=backend, infos=infos)
    finally:
        # Other agents/users may start their own pools during this long test.
        # Retain only instances in our pool's Windows job before it is closed.
        owned = set()
        guard = app.state.emulator_pool.tree
        if os.name == "nt" and guard and guard.job:
            kernel = guard.kernel
            kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
            for pid in emulator_processes():
                handle = kernel.OpenProcess(0x1000, False, pid)
                if handle:
                    try:
                        member = wintypes.BOOL()
                        if kernel.IsProcessInJob(handle, guard.job, ctypes.byref(member)) and member.value:
                            owned.add(pid)
                    finally:
                        kernel.CloseHandle(handle)
        server.should_exit = True
        thread.join(timeout=30)
        sock.close()
        assert not thread.is_alive(), "server/pool did not shut down"
        time.sleep(0.2)
        remaining = {pid: info for pid, info in emulator_processes().items() if pid in owned}
        print(f"EMU SHUTDOWN: new orphan processes={remaining}", flush=True)
        assert not remaining


def require(live, board):
    if not live["infos"].get(board, {}).get("available"):
        pytest.skip(f"emu/api.engines(): {board} unavailable")


async def event_until(ws, predicate, timeout=60, *, check_errors=True):
    async def collect():
        while True:
            event = json.loads(await ws.recv())
            if check_errors:
                assert not (event.get("type") == "status" and event.get("state") == "error"), event
            if predicate(event):
                return event
    return await asyncio.wait_for(collect(), timeout)


async def run_code(live, http, ws, board, code):
    result = (await http.post("/api/run", json={"board": board, "engine": "emulator", "code": code})).json()
    assert result["ok"], result
    # A new WS first receives the status left by the previous request (including
    # intentional compiler-error tests). Synchronize with this Run's boundary.
    await event_until(ws, lambda event: event.get("type") == "status" and event.get("state") == "compiling", check_errors=False)
    started = time.perf_counter()
    ready = await event_until(ws, lambda event: event["type"] == "ready")
    print(f"EMU BENCH {board}/{ready['emulator']}: build={live['backend'].timings[-1][1]:.3f}s ready={time.perf_counter()-started:.3f}s", flush=True)
    return ready


def example(board, name):
    return (ROOT / "c-runtime" / "examples" / board / name).read_text(encoding="utf-8")


def test_renode_run_uart_and_button(live):
    board = "nucleo_f446re"
    require(live, board)
    async def scenario():
        async with httpx.AsyncClient(base_url=live["base"], timeout=240) as http, websockets.connect(live["ws"], max_size=None) as ws:
            try:
                ready = await run_code(live, http, ws, board, example(board, "01_blink_button_hal.c"))
                assert ready["emulator"] == "renode"
                text = ""
                while "NUCLEO-F446RE" not in text:
                    text += (await event_until(ws, lambda event: event["type"] == "uart_tx", 10))["text"]
                await ws.send(json.dumps({"type": "btn", "id": 0, "state": 1}))
                await event_until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1, 10)
                await ws.send(json.dumps({"type": "btn", "id": 0, "state": 0}))
            finally:
                assert (await http.post("/api/stop")).json() == {"ok": True}
    asyncio.run(scenario())


def test_renode_i2c_oled_temperature_tone(live):
    board = "nucleo_f446re"
    require(live, board)
    async def scenario():
        async with httpx.AsyncClient(base_url=live["base"], timeout=240) as http, websockets.connect(live["ws"], max_size=None) as ws:
            try:
                await run_code(live, http, ws, board, example(board, "04_timer_i2c_thermo.c"))
                await ws.send(json.dumps({"type": "temp", "val": 31500}))
                async def outputs():
                    oled = tone = False
                    while not (oled and tone):
                        event = await event_until(ws, lambda e: e["type"] in ("oled", "tone"), 15)
                        oled |= event["type"] == "oled" and len(event.get("data", "")) == 2048
                        tone |= event["type"] == "tone" and event["freq"] == 2000
                await asyncio.wait_for(outputs(), 20)
            finally:
                await http.post("/api/stop")
    asyncio.run(scenario())


def test_qemu_idf_adc_pwm(live):
    board = "esp32_idf"
    require(live, board)
    async def scenario():
        async with httpx.AsyncClient(base_url=live["base"], timeout=240) as http, websockets.connect(live["ws"], max_size=None) as ws:
            try:
                ready = await run_code(live, http, ws, board, example(board, "02_tasks_queue_adc.c"))
                assert ready["emulator"] == "qemu"
                await ws.send(json.dumps({"type": "adc", "ch": 0, "val": 3000}))
                await event_until(ws, lambda e: e["type"] == "pwm" and e["pin"] == 0 and abs(e["duty"] - 187) <= 3, 20)
            finally:
                await http.post("/api/stop")
    asyncio.run(scenario())


@pytest.mark.parametrize("board,code", [
    ("nucleo_f446re", 'int main(void) { int missing = ; }'),
    ("esp32_idf", 'void app_main(void) { int missing = ; }'),
])
def test_real_emulator_build_error_has_compiler_log(live, board, code):
    require(live, board)
    response = httpx.post(live["base"] + "/api/run", json={"code": code, "board": board, "engine": "emulator"}, timeout=240).json()
    assert response["ok"] is False and "error:" in response["error"]


def test_ten_consecutive_run_stop_no_orphan(live):
    board = "esp32_idf"
    require(live, board)
    async def scenario():
        async with httpx.AsyncClient(base_url=live["base"], timeout=240) as http, websockets.connect(live["ws"], max_size=None) as ws:
            for index in range(10):
                current = "nucleo_f446re" if index % 2 == 0 and live["infos"].get("nucleo_f446re", {}).get("available") else board
                name = "01_blink_button_hal.c" if current.startswith("nucleo") else "02_tasks_queue_adc.c"
                await run_code(live, http, ws, current, example(current, name))
                runner = live["app"].state.runner
                process = runner.process
                owned = {}
                if os.name == "nt":
                    tree = runner._tree
                    assert tree and tree.job
                    kernel = tree.kernel
                    kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
                    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
                    kernel.WaitForSingleObject.restype = wintypes.DWORD
                    for pid, (exe, _) in emulator_processes().items():
                        if exe.lower() != "qemu-system-xtensa.exe":
                            continue
                        handle = kernel.OpenProcess(0x1000 | 0x100000, False, pid)
                        if handle:
                            member = wintypes.BOOL()
                            if kernel.IsProcessInJob(handle, tree.job, ctypes.byref(member)) and member.value:
                                owned[pid] = handle
                            else:
                                kernel.CloseHandle(handle)
                    if current == board:
                        assert owned, "Không xác định được QEMU trong Job của runner đang thử"
                try:
                    assert (await http.post("/api/stop")).json() == {"ok": True}
                    assert process.returncode is not None
                    # Hold handles across Stop: no PID-reuse ambiguity and no
                    # false orphan reports from other agents' QEMU processes.
                    remaining = [pid for pid, handle in owned.items()
                                 if kernel.WaitForSingleObject(handle, 0) != 0]
                    assert not remaining, remaining
                finally:
                    for handle in owned.values():
                        kernel.CloseHandle(handle)
                print(f"EMU STOP LOOP {index+1}/10: {current}, runner exit={process.returncode}, qemu orphans=0", flush=True)
    asyncio.run(scenario())


def test_grade_qemu_rejected(live):
    require(live, "esp32_idf")
    if "virtual_clock" in live["infos"]["esp32_idf"].get("features", []):
        pytest.skip("QEMU đã có đồng hồ ảo; kiểm đường chấm ở test_qemu_grading_live")
    response = httpx.post(live["base"] + "/api/grade", json={"code": "x", "board": "esp32_idf",
                         "lab": "lab05_thermo_alarm", "engine": "emulator"}, timeout=10).json()
    assert not response["ok"] and "QEMU chưa hỗ trợ" in response["error"]


def test_grade_lab05_renode_full_score(live):
    require(live, "nucleo_f446re")
    code = (ROOT / "c-runtime" / "labs" / "lab05_thermo_alarm" / "solutions" / "nucleo.c").read_text(encoding="utf-8")
    started = time.perf_counter()
    report = httpx.post(live["base"] + "/api/grade", json={"code": code, "board": "nucleo_f446re",
                        "lab": "lab05_thermo_alarm", "engine": "emulator"}, timeout=900).json()
    print(f"EMU GRADE lab05 solution: {time.perf_counter()-started:.3f}s score={report.get('score')}/{report.get('max_score')}", flush=True)
    print("EMU GRADE REPORT " + json.dumps(report, ensure_ascii=True), flush=True)
    (Path(tempfile.gettempdir()) / "bridge-emulator-grade.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    assert report["ok"] and report["score"] == report["max_score"] == 10, report


@pytest.mark.skipif("dht" not in EmulatorBackend().engines().get("nucleo_f446re", {}).get("features", []),
                    reason="Renode chưa có dht (E2)")
def test_grade_lab06_renode_matches_native(live):
    require(live, "nucleo_f446re")
    code = (ROOT / "c-runtime/labs/lab06_lcd_dht/solutions/nucleo.c").read_text(encoding="utf-8")
    reports = []
    for engine in ("native", "emulator"):
        started = time.perf_counter()
        report = httpx.post(live["base"] + "/api/grade", json={"code": code, "board": "nucleo_f446re",
                            "lab": "lab06_lcd_dht", "engine": engine}, timeout=900).json()
        print(f"E2 GRADE lab06/{engine}: {time.perf_counter()-started:.3f}s score={report.get('score')}/{report.get('max_score')}", flush=True)
        assert report["ok"] and report["score"] == report["max_score"] == 10, report
        reports.append(report)
    signature = lambda report: [(t["name"], t["passed"]) for t in report["tests"]]
    assert signature(reports[0]) == signature(reports[1]), reports


@pytest.mark.parametrize("mutation", ["unsigned_temp", "threshold_ge"])
def test_grade_lab05_hal_mutants_match_native(live, mutation):
    require(live, "nucleo_f446re")
    # Provided wrong/*.c targets generic VHAL, which real ARM firmware cannot
    # include. Port only the same bug onto the supplied real-HAL solution here;
    # production bridge never rewrites student code or substitutes a shim.
    code = (ROOT / "c-runtime" / "labs" / "lab05_thermo_alarm" / "solutions" / "nucleo.c").read_text(encoding="utf-8")
    if mutation == "unsigned_temp":
        changed = code.replace("int16_t raw = (int16_t)", "uint16_t raw = (uint16_t)")
    else:
        changed = code.replace("t > 300 ?", "t >= 300 ?")
    assert changed != code
    reports = []
    for engine in ("native", "emulator"):
        started = time.perf_counter()
        report = httpx.post(live["base"] + "/api/grade", json={"code": changed, "board": "nucleo_f446re",
                            "lab": "lab05_thermo_alarm", "engine": engine}, timeout=900).json()
        print(f"EMU MUTANT {mutation}/{engine}: {time.perf_counter()-started:.3f}s score={report.get('score')}/{report.get('max_score')}", flush=True)
        assert report["ok"], report
        reports.append(report)
    signature = lambda report: [(test["name"], test["passed"]) for test in report["tests"]]
    (Path(tempfile.gettempdir()) / f"bridge-emulator-mutant-{mutation}.json").write_text(
        json.dumps(reports, ensure_ascii=False, indent=2), encoding="utf-8")
    assert signature(reports[0]) == signature(reports[1]), reports
    assert reports[0]["score"] == reports[1]["score"] == (7 if mutation == "unsigned_temp" else 9)

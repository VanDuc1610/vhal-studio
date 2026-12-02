import asyncio
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
from types import SimpleNamespace

import httpx
import pytest
import uvicorn
import websockets
from concurrent.futures import ThreadPoolExecutor

from bridge import grade, server
from bridge.compiler import CompilationError
from bridge.emulator import EmulatorBackend
from bridge.grading_control import CANCELLED
from bridge.emulator import LeaseProxy
from bridge.process_control import ProcessTree, spawn_options
from bridge.tests.conftest import install_manifest


SCRIPT = '''import json,os,pathlib,subprocess,sys,time
pid_dir=pathlib.Path(sys.argv[1]); spawn=sys.argv[2]=='child'
(pid_dir/str(os.getpid())).touch()
if spawn:
 code="import os,pathlib,time; (pathlib.Path("+repr(str(pid_dir))+")/str(os.getpid())).touch(); time.sleep(60)"
 subprocess.Popen([sys.executable,'-c',code],stdout=sys.stdout,stderr=sys.stderr)
ready={'type':'ready','emulator':'qemu'}
if os.environ.get('VHAL_CLOCK')=='virtual': ready['clock']='virtual'
print(json.dumps(ready),flush=True)
delay=0
for line in sys.stdin:
 e=json.loads(line)
 if e['type']=='adc': delay=e['val']/1000
 if e['type']=='uart_rx': print(json.dumps({'type':'uart_tx','text':'interactive alive'}),flush=True)
 if e['type']=='run':
  gates=pid_dir.parent/'gates'
  while gates.is_dir() and not (gates/str(round(delay*1000))).exists(): time.sleep(.01)
  time.sleep(delay)
  print(json.dumps({'type':'uart_tx','text':'PRIVATE-GRADER'}),flush=True)
  print(json.dumps({'type':'gpio','pin':0,'val':1,'ts':e['until']}),flush=True)
  print(json.dumps({'type':'time','t':e['until']}),flush=True)
'''


@pytest.fixture
def grading_app(tmp_path, monkeypatch):
    install_manifest(tmp_path)
    script = tmp_path / "runner.py"
    script.write_text(SCRIPT, encoding="utf-8")
    pids = tmp_path / "pids"
    pids.mkdir()
    lab = tmp_path / "c-runtime/labs/fake"
    lab.mkdir(parents=True)
    (lab / "lab.json").write_text(json.dumps({"id": "fake", "solutions": {"generic": "x.c", "esp32_idf": "x.c"}}))
    def scenario(delays):
        (lab / "scenario.json").write_text(json.dumps({"version": 1, "tests": [
            {"name": f"test-{i}", "points": 1, "initial": {"adc": {"0": delay}},
             "steps": [{"wait": 1}, {"expect": {"gpio": 0, "is": 1}}]} for i, delay in enumerate(delays)]}))
    scenario([700, 10, 250])
    built, started = [], threading.Event()
    class Program:
        def __init__(self, code):
            self.directory = tempfile.TemporaryDirectory(prefix="e3-build-", dir=tmp_path)
            self.path = Path(self.directory.name)
            self.command = [sys.executable, "-u", str(script), str(pids), "child" if code == "children" else "plain"]
            self.executable = self.command
            self.stdout = self.stderr = ""
            self.env = dict(os.environ)
            built.append(self)
        def cleanup(self):
            self.directory.cleanup()
    def compile_(code, **kwargs):
        started.set()
        if code == "bad":
            raise CompilationError("compiler error", stderr="bad syntax")
        if code == "slow_build":
            time.sleep(0.6)
        return Program(code)
    monkeypatch.setattr(grade, "compile_code", compile_)
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: {
        "esp32_idf": {"available": True, "emulator": "qemu", "features": ["virtual_clock"]}}))
    backend.build = compile_
    app = server.create_app(tmp_path, compiler=compile_, emulator_backend=backend, warm_pool=False)
    @contextmanager
    def running():
        sock = socket.socket()
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
        uv = uvicorn.Server(uvicorn.Config(app, log_level="critical", access_log=False, timeout_graceful_shutdown=2))
        thread = threading.Thread(target=lambda: asyncio.run(uv.serve(sockets=[sock])), daemon=True)
        thread.start()
        deadline = time.monotonic() + 10
        while not uv.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert uv.started
        try:
            yield f"http://127.0.0.1:{port}", f"ws://127.0.0.1:{port}/ws"
        finally:
            uv.should_exit = True
            thread.join(20)
            sock.close()
            assert not thread.is_alive()
    return SimpleNamespace(running=running, pids=pids, built=built, scenario=scenario, started=started, app=app)


async def event(ws, predicate):
    async def collect():
        while True:
            value = json.loads(await ws.recv())
            assert "PRIVATE-GRADER" not in value.get("text", "")
            if predicate(value):
                return value
    return await asyncio.wait_for(collect(), 10)


async def progress(ws, grade_id, phase, done=None):
    return await event(ws, lambda e: e.get("grade_id") == grade_id and e.get("phase") == phase
                       and (done is None or e.get("done") == done))


def payload(grade_id=None, **kwargs):
    body = dict(code="good", board="generic", lab="fake")
    body.update(kwargs)
    if grade_id is not None:
        body["grade_id"] = grade_id
    return body


def alive(pid):
    if os.name == "nt":
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
        kernel.OpenProcess.restype = wintypes.HANDLE
        kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
        kernel.CloseHandle.argtypes = [wintypes.HANDLE]
        handle = kernel.OpenProcess(0x100000, False, pid)
        if not handle:
            return False
        try:
            return kernel.WaitForSingleObject(handle, 0) == 258
        finally:
            kernel.CloseHandle(handle)
    try:
        stat = Path(f"/proc/{pid}/stat")
        if stat.exists() and stat.read_text().split(")", 1)[1].split()[0] == "Z":
            return False
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False


def test_progress_completion_order_and_anonymous_and_build_error(grading_app):
    gates = grading_app.pids.parent / "gates"
    gates.mkdir()
    (gates / "10").touch()
    async def check(base, url):
        async with httpx.AsyncClient(base_url=base, timeout=15) as http, websockets.connect(url) as ws:
            await ws.recv()
            task = asyncio.create_task(http.post("/api/grade", json=payload("ordered")))
            assert (await progress(ws, "ordered", "build")) == {"type": "grade_progress", "grade_id": "ordered", "phase": "build"}
            assert (await progress(ws, "ordered", "tests", 0))["total"] == 3
            finished = [await progress(ws, "ordered", "tests", 1)]
            (gates / "250").touch()
            finished.append(await progress(ws, "ordered", "tests", 2))
            (gates / "700").touch()
            finished.append(await progress(ws, "ordered", "tests", 3))
            assert [e["index"] for e in finished] == [1, 2, 0]
            assert all(e["test"] == f"test-{e['index']}" and e["passed"] is True for e in finished)
            report = (await task).json()
            assert report["score"] == 3 and [t["name"] for t in report["tests"]] == ["test-0", "test-1", "test-2"]
            assert (await http.post("/api/grade", json=payload())).json()["ok"]
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(ws.recv(), 0.15)
            failed = (await http.post("/api/grade", json=payload("bad", code="bad"))).json()
            expected = {
                "ok": False, "error": "compiler error\nbad syntax", "lab": "fake", "board": "generic", "score": 0, "max_score": 3, "tests": []}
            assert {key: failed[key] for key in expected} == expected
            await progress(ws, "bad", "build")
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(ws.recv(), 0.15)
    with grading_app.running() as addresses:
        asyncio.run(check(*addresses))


def test_parallel_ids_queue_cancel_and_validation(grading_app):
    grading_app.scenario([1200])
    async def check(base, url):
        async with httpx.AsyncClient(base_url=base, timeout=15) as http, websockets.connect(url) as ws:
            await ws.recv()
            first = asyncio.create_task(http.post("/api/grade", json=payload("one")))
            second = asyncio.create_task(http.post("/api/grade", json=payload("two")))
            seen = [await event(ws, lambda e: e.get("phase") == "tests" and e.get("done") == 0) for _ in range(2)]
            assert {e["grade_id"] for e in seen} == {"one", "two"}
            assert (await http.post("/api/grade", json=payload("one"))).json() == {"ok": False, "error": "grade_id đang được dùng"}
            third = asyncio.create_task(http.post("/api/grade", json=payload("queued")))
            await progress(ws, "queued", "queued")
            for _ in range(2):
                assert (await http.post("/api/grade/cancel", json={"grade_id": "queued"})).json() == {"ok": True}
            assert (await third).json() == CANCELLED
            assert len(grading_app.built) == 2
            reports = await asyncio.gather(first, second)
            assert all(r.json()["ok"] and r.json()["score"] == 1 for r in reports)
            completions = [await event(ws, lambda e: e.get("done") == 1) for _ in range(2)]
            assert {e["grade_id"] for e in completions} == {"one", "two"}
            assert all(e["passed"] is True for e in completions)
            for invalid in ("", "!", "é", "x" * 65, 123):
                assert not (await http.post("/api/grade", json=payload(invalid))).json()["ok"]
            assert (await http.post("/api/grade/cancel", json={"grade_id": "unknown"})).json()["ok"]
    with grading_app.running() as addresses:
        asyncio.run(check(*addresses))


@pytest.mark.parametrize("engine", ["native", "emulator"])
def test_cancel_running_kills_tree_releases_slots_and_preserves_interactive(grading_app, engine):
    grading_app.scenario([4000] * 5)
    async def check(base, url):
        async with httpx.AsyncClient(base_url=base, timeout=15) as http, websockets.connect(url) as ws:
            await ws.recv()
            assert (await http.post("/api/run", json={"code": "interactive"})).json()["ok"]
            await event(ws, lambda e: e.get("type") == "ready")
            interactive = grading_app.app.state.runner.process
            initial_pids = {int(p.name) for p in grading_app.pids.iterdir()}
            task = asyncio.create_task(http.post("/api/grade", json=payload("cancel", code="children",
                engine=engine, board="esp32_idf" if engine == "emulator" else "generic")))
            await progress(ws, "cancel", "tests", 0)
            deadline = time.monotonic() + 5
            while len(list(grading_app.pids.iterdir())) < (5 if engine == "emulator" else 9):
                assert time.monotonic() < deadline
                await asyncio.sleep(0.02)
            grade_pids = {int(p.name) for p in grading_app.pids.iterdir()} - initial_pids
            initial = grading_app.built[0]
            assert (await http.post("/api/grade/cancel", json={"grade_id": "cancel"})).json()["ok"]
            assert (await task).json() == CANCELLED
            assert interactive.returncode is None and initial.path.exists()
            assert all(not p.path.exists() for p in grading_app.built[1:])
            assert all(not alive(pid) for pid in grade_pids)
            assert {int(p.name) for p in grading_app.pids.iterdir()} == grade_pids | initial_pids
            await ws.send(json.dumps({"type": "uart_rx", "text": "ping"}))
            await event(ws, lambda e: e.get("text") == "interactive alive")
            grading_app.scenario([10])
            response = (await http.post("/api/grade", json=payload("next", engine=engine,
                board="esp32_idf" if engine == "emulator" else "generic"))).json()
            assert response["ok"] and response["score"] == 1
            await http.post("/api/stop")
            assert all(not alive(int(p.name)) for p in grading_app.pids.iterdir())
    with grading_app.running() as addresses:
        asyncio.run(check(*addresses))


def test_cancel_during_build_never_starts_test(grading_app):
    async def check(base, url):
        async with httpx.AsyncClient(base_url=base, timeout=15) as http, websockets.connect(url) as ws:
            await ws.recv()
            task = asyncio.create_task(http.post("/api/grade", json=payload("building", code="slow_build")))
            await progress(ws, "building", "build")
            assert (await http.post("/api/grade/cancel", json={"grade_id": "building"})).json()["ok"]
            assert (await task).json() == CANCELLED
            assert not list(grading_app.pids.iterdir())
            assert all(not p.path.exists() for p in grading_app.built)
            with pytest.raises(asyncio.TimeoutError):
                await asyncio.wait_for(ws.recv(), 0.15)
            assert (await http.post("/api/grade", json=payload("new"))).json()["ok"]
    with grading_app.running() as addresses:
        asyncio.run(check(*addresses))


def test_fake_qemu_grades_without_pool_or_lease_proxy(grading_app, monkeypatch):
    from bridge import emulator
    def no_proxy(*args, **kwargs):
        raise AssertionError("QEMU must not use LeaseProxy")
    monkeypatch.setattr(grade, "LeaseProxy", no_proxy)
    calls = []
    def build(board, source, directory):
        calls.append(board)
        return "", [sys.executable, "-u", str(grading_app.pids.parent / "runner.py"), str(grading_app.pids), "plain"]
    class BuildError(Exception):
        pass
    backend = EmulatorBackend(grading_app.pids.parent, SimpleNamespace(engines=lambda: {
        "esp32_idf": {"available": True, "emulator": "qemu", "features": ["virtual_clock"]}},
        build=build, BuildError=BuildError))
    original = grade._run_test
    lock = threading.Lock()
    active = peak = 0
    def measured(*args, **kwargs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            return original(*args, **kwargs)
        finally:
            with lock:
                active -= 1
    monkeypatch.setattr(grade, "_run_test", measured)
    scenario = {"version": 1, "tests": [{"name": str(i), "initial": {"adc": {"0": 100}},
                "steps": [{"wait": 1}, {"expect": {"gpio": 0, "is": 1}}]} for i in range(5)]}
    report = grade.grade_code("void app_main(void){}", board="esp32_idf", scenario=scenario,
                              engine="emulator", emulator_backend=backend, pool_port=12345, jobs=8)
    assert report["ok"] and report["score"] == report["max_score"] == 5, report
    assert peak == 2 and active == 0 and calls == ["esp32_idf"]
    assert all(not alive(int(p.name)) for p in grading_app.pids.iterdir())


def test_cancel_waits_for_late_renode_checkout():
    cleanup = ProcessTree()
    process = subprocess.Popen([sys.executable, "-u", "-c", "import os,time; print(os.getpid(),flush=True); time.sleep(60)"],
                               stdout=subprocess.PIPE, **spawn_options())
    cleanup.attach(process.pid)
    actual = int(process.stdout.readline())
    started, release = threading.Event(), threading.Event()
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.rfile.readline()
            started.set()
            release.wait(3)
            self.wfile.write(f"OK 12345 {actual} temp\n".encode())
    upstream = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=upstream.serve_forever, daemon=True)
    thread.start()
    tree = ProcessTree()
    proxy = LeaseProxy(upstream.server_address[1], tree)
    def checkout():
        with socket.create_connection(("127.0.0.1", proxy.server.server_address[1]), timeout=5) as client:
            client.sendall(b"GET nucleo_f446re\n")
            return client.recv(4096)
    try:
        with ThreadPoolExecutor(max_workers=2) as workers:
            request = workers.submit(checkout)
            assert started.wait(2)
            tree.close()  # cancelled before the pool hands over its instance
            closing = workers.submit(proxy.close)
            try:
                time.sleep(0.15)
                assert not closing.done(), "Cancellation returned before checkout completed"
            finally:
                release.set()
            closing.result(timeout=3)
            request.result(timeout=3)
        process.wait(timeout=3)
        assert not alive(actual)
    finally:
        release.set()
        tree.close()
        proxy.close()
        upstream.shutdown()
        upstream.server_close()
        thread.join(2)
        cleanup.close()
        process.wait(timeout=5)
        process.stdout.close()

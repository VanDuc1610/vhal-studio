import asyncio
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import socket
import socketserver
import subprocess
import sys
import threading
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import grade
from bridge import runner as runner_module
from bridge.emulator import EmulatorBackend, EngineError, RenodePool
from bridge.process_control import ProcessTree, stop_async
from bridge.runner import Runner
from bridge.server import create_app
from bridge.tests.conftest import install_manifest
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_until


@pytest.fixture
def fake_backend(tmp_path):
    install_manifest(tmp_path)
    script = tmp_path / "emulator.py"
    script.write_text('''
import json,os,sys
ready={"type":"ready","ts":0,"emulator":sys.argv[1]}
if os.environ.get("VHAL_CLOCK")=="virtual": ready["clock"]="virtual"
print(json.dumps(ready),flush=True)
for line in sys.stdin:
    event=json.loads(line)
    if event["type"]=="run":
        print(json.dumps({"type":"gpio","pin":0,"val":1,"ts":0}),flush=True)
        print(json.dumps({"type":"time","t":event["until"]}),flush=True)
    elif event["type"]!="sync": print(json.dumps({"type":"echo","event":event}),flush=True)
''', encoding="utf-8")
    class BuildError(Exception):
        def __init__(self, log):
            self.log = log
    calls = []
    infos = {
        "nucleo_f446re": {"emulator": "renode", "available": True, "features": ["virtual_clock"]},
        "nucleo_f411re": {"emulator": "renode", "available": False, "features": ["virtual_clock"]},
        "esp32_idf": {"emulator": "qemu", "available": True, "features": ["gpio"]},
    }
    def build(board, source, out):
        assert str(out).isascii()
        assert threading.current_thread() is not threading.main_thread()
        assert Path(source).is_dir()
        code = next(p for p in Path(source).rglob("*") if p.suffix in (".c", ".ino")).read_text(encoding="utf-8")
        calls.append((board, code, Path(out)))
        if code == "bad":
            raise BuildError("firmware.c:1: error: missing ';'")
        return "warning: sample", [sys.executable, "-u", str(script), infos[board]["emulator"]]
    api = SimpleNamespace(engines=lambda: infos, build=build, BuildError=BuildError)
    return EmulatorBackend(tmp_path, api), calls


def test_engine_validation_boards_run_errors_and_preserves_native(tmp_path, fake_backend, mock_script):
    backend, calls = fake_backend
    app = create_app(tmp_path, lambda *a, **k: ScriptProgram(mock_script), emulator_backend=backend, warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert ws.receive_json()["state"] == "stopped"
        boards = {board["id"]: board for board in http.get("/api/boards").json()}
        assert boards["generic"]["emulator"] is None
        assert boards["nucleo_f446re"]["emulator"]["emulator"] == "renode"
        assert http.post("/api/run", json={"code": "native"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        native = app.state.runner.process
        for board, engine, text in [
            ("generic", "emulator", "chưa có"),
            ("nucleo_f411re", "emulator", "không sẵn sàng"),
            ("nucleo_f446re", "unknown", "Engine không hợp lệ"),
        ]:
            result = http.post("/api/run", json={"code": "code", "board": board, "engine": engine}).json()
            assert result["ok"] is False and text in result["error"]
            assert app.state.runner.process is native and native.returncode is None
        for board in ("nucleo_f446re", "esp32_idf"):
            result = http.post("/api/run", json={"code": "bad", "board": board, "engine": "emulator"}).json()
            assert not result["ok"] and "firmware.c:1:" in result["error"]
        assert http.post("/api/run", json={"code": "good", "board": "nucleo_f446re", "engine": "emulator"}).json()["ok"]
        assert receive_until(ws, lambda e: e["type"] == "ready")["emulator"] == "renode"
        assert app.state.runner._active_ready_timeout == 60
        ws.send_json({"type": "temp", "val": 31500})
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == {"type": "temp", "val": 31500}
        process = app.state.runner.process
        assert http.post("/api/stop").json() == {"ok": True}
        assert process.returncode == 0
    assert all(not directory.exists() for _, _, directory in calls)


def test_emulator_grade_build_once_limit_two_order_and_qemu_error(tmp_path, fake_backend, monkeypatch):
    backend, calls = fake_backend
    scenario = {"version": 1, "tests": [{"name": str(i), "steps": [{"wait": 1}, {"expect": {"gpio": 0, "is": 1}}]} for i in range(4)]}
    active = peak = 0
    lock = threading.Lock()
    original = grade._run_test
    def measured(*args, **kwargs):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        try:
            assert args[3] == 60
            time.sleep(0.02)
            return original(*args, **kwargs)
        finally:
            with lock:
                active -= 1
    monkeypatch.setattr(grade, "_run_test", measured)
    with ThreadPoolExecutor(max_workers=1) as worker:
        report = worker.submit(grade.grade_code, "good", board="nucleo_f446re", scenario=scenario,
                               engine="emulator", root=tmp_path, emulator_backend=backend, jobs=8).result(timeout=15)
    assert report["score"] == 4 and report["ok"], report
    assert [test["name"] for test in report["tests"]] == [str(i) for i in range(4)]
    assert len(calls) == 1 and peak == 2 and active == 0
    with TestClient(create_app(tmp_path, emulator_backend=backend, warm_pool=False)) as http:
        result = http.post("/api/grade", json={"code": "x", "board": "esp32_idf", "lab": "anything", "engine": "emulator"}).json()
        assert not result["ok"] and "chưa hỗ trợ đồng hồ ảo" in result["error"]


@pytest.mark.parametrize("fallback", [False, True])
def test_pool_advertisement_env_and_eof_cleanup(tmp_path, monkeypatch, fallback):
    if fallback:
        async def unsupported(*args, **kwargs):
            raise NotImplementedError("Selector loop")
        monkeypatch.setattr(asyncio, "create_subprocess_exec", unsupported)
    marker = tmp_path / "pool-eof"
    script = tmp_path / "pool.py"
    script.write_text("import sys,pathlib\nprint('VHAL_RENODE_POOL 45678',flush=True)\nsys.stdin.read()\npathlib.Path(sys.argv[1]).write_text('EOF')\n", encoding="utf-8")
    backend = SimpleNamespace(engines=lambda: {"b": {"available": True, "emulator": "renode"}},
                              _api=lambda: SimpleNamespace(pool_cmd=lambda: [sys.executable, "-u", str(script), str(marker)]))
    async def scenario():
        pool = RenodePool(backend)
        await pool.start()
        process = pool.process
        try:
            assert pool.port == 45678 and process.returncode is None
        finally:
            await pool.close()
        assert process.returncode == 0 and marker.read_text() == "EOF"
    asyncio.run(scenario())


def test_no_tools_skips_pool_and_server_still_starts(tmp_path):
    install_manifest(tmp_path)
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: {}))
    with TestClient(create_app(tmp_path, emulator_backend=backend)) as http:
        assert http.get("/api/boards").status_code == 200
        assert http.post("/api/stop").json() == {"ok": True}


def test_emulator_build_does_not_block_http_event_loop(tmp_path, fake_backend):
    backend, _ = fake_backend
    started, release = threading.Event(), threading.Event()
    original = backend.api.build
    def slow(*args):
        started.set()
        release.wait(timeout=2)
        return original(*args)
    backend.api.build = slow
    with TestClient(create_app(tmp_path, emulator_backend=backend, warm_pool=False)) as http, ThreadPoolExecutor(max_workers=1) as worker:
        future = worker.submit(http.post, "/api/run", json={"code": "good", "board": "nucleo_f446re", "engine": "emulator"})
        assert started.wait(2)
        try:
            before = time.perf_counter()
            assert http.get("/api/examples").status_code == 200
            assert time.perf_counter() - before < 0.5
        finally:
            release.set()
        assert future.result(timeout=5).json()["ok"]


def test_shutdown_drains_cancelled_grade_before_closing_pool(tmp_path, monkeypatch):
    from bridge import server
    install_manifest(tmp_path)
    # Grade now reads lab wiring during preflight; keep this shutdown test's
    # mocked grader but provide the metadata a real request must have.
    lab = tmp_path / "c-runtime/labs/fake"
    lab.mkdir(parents=True)
    (lab / "lab.json").write_text(json.dumps({"id": "fake", "solutions": {"generic": "unused.c"}}))
    (lab / "scenario.json").write_text(json.dumps({"version": 1, "tests": [{"name": "fake", "steps": [{"wait": 1}]}]}))
    started, release = threading.Event(), threading.Event()
    order = []
    def grading(*args, **kwargs):
        started.set()
        assert release.wait(5)
        order.append("grade-finished")
        return {"ok": True}
    monkeypatch.setattr(server, "grade_code", grading)
    app = server.create_app(tmp_path, warm_pool=False)
    async def close_pool():
        order.append("pool-closed")
    monkeypatch.setattr(app.state.emulator_pool, "close", close_pool)
    endpoint = next(route.endpoint for route in app.routes if getattr(route, "path", None) == "/api/grade")
    async def scenario():
        lifetime = app.router.lifespan_context(app)
        await lifetime.__aenter__()
        request = asyncio.create_task(endpoint(server.GradeRequest(code="x", board="generic", lab="fake")))
        assert await asyncio.to_thread(started.wait, 2)
        request.cancel()
        shutdown = asyncio.create_task(lifetime.__aexit__(None, None, None))
        try:
            await asyncio.sleep(0.05)
            assert not shutdown.done() and not order
        finally:
            release.set()
            await asyncio.gather(request, return_exceptions=True)
            await asyncio.wait_for(shutdown, 3)
        assert order == ["grade-finished", "pool-closed"]
    asyncio.run(scenario())


def test_force_stop_kills_descendant_and_borrowed_pool_lease(tmp_path, monkeypatch):
    # Borrowed instance intentionally has a different parent, just like a warm
    # Renode. An unrelated process must survive; no global process-name kill.
    borrowed = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(60)"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    unrelated = subprocess.Popen([sys.executable, "-c", "import time;time.sleep(60)"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    class Handler(socketserver.StreamRequestHandler):
        def handle(self):
            self.rfile.readline()
            self.wfile.write(f"OK 12345 {borrowed.pid} C:/temp\n".encode())
    pool = socketserver.ThreadingTCPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=pool.serve_forever, daemon=True)
    thread.start()
    script = tmp_path / "stubborn.py"
    script.write_text('''
import os,socket,subprocess,sys,json,time
with socket.create_connection(("127.0.0.1",int(os.environ["VHAL_RENODE_POOL"]))) as c:
    c.sendall(b"GET nucleo_f446re\\n")
    c.recv(4096)
child=subprocess.Popen([sys.executable,"-c","import time;time.sleep(60)"],stdout=sys.stdout,stderr=sys.stderr)
print(json.dumps({"type":"ready","ts":0}),flush=True)
print(json.dumps({"type":"child","pid":child.pid}),flush=True)
time.sleep(60)
''', encoding="utf-8")
    async def quick(process, tree):
        return await stop_async(process, tree, grace=0.1)
    monkeypatch.setattr(runner_module, "stop_async", quick)
    child_pid = None
    async def scenario():
        nonlocal child_pid
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.start([sys.executable, "-u", str(script)], emulator=True,
                               env=dict(os.environ, VHAL_RENODE_POOL=str(pool.server_address[1])))
            child_pid = (await until(queue, lambda e: e["type"] == "child"))["pid"]
            await asyncio.wait_for(runner.stop(), 10)
            assert borrowed.wait(timeout=2) is not None
            assert unrelated.poll() is None
            if os.name == "nt":
                out = subprocess.run(["tasklist", "/FI", f"PID eq {child_pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
                assert f'"{child_pid}"' not in out
        finally:
            await runner.stop()
    try:
        asyncio.run(scenario())
    finally:
        pool.shutdown()
        pool.server_close()
        thread.join(timeout=2)
        for process in (borrowed, unrelated):
            if process.poll() is None:
                process.kill()
            process.wait()


@pytest.mark.skipif(os.name != "nt", reason="Windows job kill-on-close guarantee")
def test_job_kills_children_even_when_owner_exits_without_cleanup():
    code = '''
import json,os,subprocess,sys
from bridge.process_control import ProcessTree, spawn_options
child=subprocess.Popen([sys.executable,"-u","-c","import os,time;print(os.getpid(),flush=True);time.sleep(60)"],stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,**spawn_options())
tree=ProcessTree()
tree.attach(child.pid)
actual=int(child.stdout.readline())
print(json.dumps({"pid":actual,"wrapper":child.pid,"guarded":bool(tree.job)}),flush=True)
sys.stdin.readline()
os._exit(0)
'''
    owner = subprocess.Popen([sys.executable, "-u", "-c", code], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    cleanup = ProcessTree()
    child_pid = None
    try:
        info = json.loads(owner.stdout.readline())
        child_pid = info["pid"]
        cleanup.lease(child_pid)
        cleanup.lease(info["wrapper"])
        assert info["guarded"], "Windows rejected nested job assignment"
        owner.stdin.write(b"exit\n")
        owner.stdin.flush()
        owner.wait(timeout=5)
        output = subprocess.run(["tasklist", "/FI", f"PID eq {child_pid}", "/FO", "CSV", "/NH"], capture_output=True, text=True).stdout
        assert f'"{child_pid}"' not in output
    finally:
        if owner.poll() is None:
            owner.kill()
        owner.wait()
        owner.stdin.close()
        owner.stdout.close()
        cleanup.close()

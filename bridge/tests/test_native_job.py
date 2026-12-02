"""Kill the bridge host without lifespan/finally and observe OS-owned children."""
import ctypes
import asyncio
from ctypes import wintypes
import json
import os
import queue
import subprocess
import sys
import threading
import time

import httpx
import pytest

from bridge.boards import ROOT
from bridge.compiler import CompilationError, compile_code, find_compiler
from bridge.process_control import ProcessTree, spawn_options

pytestmark = pytest.mark.skipif(os.name != "nt", reason="Windows Job Object lifecycle")

WORKER = '''
import asyncio,json,os,socket,sys
import uvicorn
from bridge.server import create_app
from bridge.grade import VFirmware
async def main():
    if sys.argv[1]=='grade':
        fw=VFirmware(sys.argv[2],os.environ,{},2)
        print(json.dumps({'host':os.getpid(),'firmware':fw.p.pid}),flush=True)
        await asyncio.Event().wait()
    else:
        app=create_app(warm_pool=False)
        @app.get('/_test/child')
        async def child():
            r=app.state.runner
            return {'pid':r.process.pid,'job':bool(r._tree.job),'ready':r._ready.is_set(),
                    'fallback':type(r.process).__name__=='_ThreadProcess','slot':r._slot}
        app.router.routes.insert(0,app.router.routes.pop())
        sock=socket.socket()
        sock.bind(('127.0.0.1',0))
        server=uvicorn.Server(uvicorn.Config(app,log_level='critical',access_log=False))
        task=asyncio.create_task(server.serve(sockets=[sock]))
        while not server.started: await asyncio.sleep(.01)
        print(json.dumps({'host':os.getpid(),'port':sock.getsockname()[1]}),flush=True)
        await task
if sys.argv[1]=='fallback':
    asyncio.set_event_loop_policy(asyncio.WindowsSelectorEventLoopPolicy())
asyncio.run(main())
'''


def process_handle(pid):
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel.OpenProcess.restype = wintypes.HANDLE
    kernel.WaitForSingleObject.argtypes = [wintypes.HANDLE, wintypes.DWORD]
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel.OpenProcess(0x100000, False, pid)  # SYNCHRONIZE; stable identity
    assert handle, f"Process {pid} did not exist"
    return kernel, handle


@pytest.fixture(scope="module")
def native_firmware():
    if not (ROOT / "c-runtime/src/vhal.c").is_file():
        pytest.skip("Real C runtime not installed")
    try:
        find_compiler()
    except CompilationError as exc:
        pytest.skip(str(exc))
    program = compile_code('#include "vhal.h"\nint main(void){vhal_init(); for(;;)vhal_delay_ms(10);}')
    yield program
    program.cleanup()


@pytest.mark.parametrize("mode", ["asyncio", "fallback", "grade"])
@pytest.mark.parametrize("attempt", range(2))
def test_native_dies_when_bridge_is_hard_killed(mode, attempt, native_firmware):
    # A separate job is only an emergency test cleanup guard. It stays open
    # throughout the assertion, so it cannot cause the observed child death.
    cleanup = ProcessTree(require_job=True)
    command = [sys.executable, "-u", "-c", WORKER, mode, str(native_firmware.executable)]
    owner = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                             env=native_firmware.env, **spawn_options())
    cleanup.attach(owner.pid)
    handle = kernel = None
    try:
        messages = queue.Queue()
        threading.Thread(target=lambda: messages.put(owner.stdout.readline()), daemon=True).start()
        info = json.loads(messages.get(timeout=15))
        if mode != "grade":
            base = f"http://127.0.0.1:{info['port']}"
            with httpx.Client(base_url=base, timeout=45) as http:
                response = http.post("/api/run", json={"code": '#include "vhal.h"\nint main(void){vhal_init();for(;;)vhal_delay_ms(10);}'}).json()
                assert response["ok"], response
                deadline = time.monotonic() + 5
                while True:
                    child = http.get("/_test/child").json()
                    if child["ready"]:
                        break
                    assert time.monotonic() < deadline, "Native firmware did not become ready"
                    time.sleep(0.01)
                assert child["job"] and not child["slot"]
                assert child["fallback"] == (mode == "fallback")
                info["firmware"] = child["pid"]
        kernel, handle = process_handle(info["firmware"])
        assert kernel.WaitForSingleObject(handle, 0) == 258  # alive
        subprocess.run(["taskkill", "/PID", str(info["host"]), "/F"], capture_output=True, check=True, timeout=10)
        assert kernel.WaitForSingleObject(handle, 5000) == 0, "Native firmware survived bridge hard kill"
        owner.wait(timeout=5)
    finally:
        if handle:
            kernel.CloseHandle(handle)
        cleanup.close()
        owner.wait(timeout=10)
        owner.stdout.close()


def test_failed_assignment_never_resumes_child(tmp_path):
    marker = tmp_path / "should-not-exist"
    tree = ProcessTree(require_job=True)
    process = subprocess.Popen([sys.executable, "-c", f"from pathlib import Path; Path({str(marker)!r}).touch()"], **spawn_options())
    tree.kernel.AssignProcessToJobObject = lambda *args: False
    try:
        with pytest.raises(OSError, match="assign"):
            tree.attach(process.pid)
        assert not marker.exists()
    finally:
        process.kill()
        process.wait(timeout=5)
        tree.close()


def test_runner_cleans_suspended_child_when_job_assignment_fails(tmp_path, monkeypatch):
    from bridge import runner as module
    from bridge.process_control import stop_async
    marker = tmp_path / "must-not-run"
    trees = []
    def rejected_job(**kwargs):
        tree = ProcessTree(**kwargs)
        tree.kernel.AssignProcessToJobObject = lambda *args: False
        trees.append(tree)
        return tree
    async def immediate_stop(process, tree):
        await stop_async(process, tree, grace=0)
    monkeypatch.setattr(module, "ProcessTree", rejected_job)
    monkeypatch.setattr(module, "stop_async", immediate_stop)
    async def scenario():
        async def event(_):
            pass
        runner = module.Runner(event)
        with pytest.raises(OSError, match="assign"):
            await runner.start([sys.executable, "-c", f"from pathlib import Path; Path({str(marker)!r}).touch()"])
        assert runner.process is None and runner._tree is None and not runner._slot
        assert trees[0].closed and not marker.exists()
        await runner.stop()
    asyncio.run(scenario())

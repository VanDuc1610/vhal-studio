from concurrent.futures import ThreadPoolExecutor
import json
import threading
import time
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import compiler, grade, server
from bridge.emulator import EmulatorBackend
from bridge.projects import prepare
from bridge.tests.test_compiler import runtime


@pytest.mark.parametrize("endpoint", ["run", "grade"])
@pytest.mark.parametrize("source", [{"code": "int main(void){}"},
                                   {"files": [{"path": "main.c", "content": "int main(void){}"}]}])
def test_slow_prepare_does_not_block_boards_and_plan_is_forwarded(tmp_path, monkeypatch, endpoint, source):
    runtime(tmp_path)
    lab = tmp_path / "c-runtime/labs/example"
    lab.mkdir(parents=True)
    (lab / "lab.json").write_text(json.dumps({"id": "example", "solutions": {"generic": "unused.c"}}))
    (lab / "scenario.json").write_text(json.dumps({"version": 1, "tests": [{"name": "x", "steps": [{"wait": 1}]}]}))
    started, finished = threading.Event(), threading.Event()
    plans, consumed = [], []
    def slow_prepare(*args, **kwargs):
        started.set()
        try:
            time.sleep(1)
            plan = prepare(*args, **kwargs)
            plans.append(plan)
            return plan
        finally:
            finished.set()
    monkeypatch.setattr(server, "prepare", slow_prepare)
    def build(code, *, plan, **kwargs):
        consumed.append(plan)
        return SimpleNamespace(stdout="", stderr="", executable="unused", env={}, command=["unused"], cleanup=lambda: None)
    monkeypatch.setattr(grade, "compile_code", build)
    monkeypatch.setattr(grade, "run_test", lambda *a, **kw: {"passed": True, "earned": 1})
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: {}))
    app = server.create_app(tmp_path, compiler=build, emulator_backend=backend, warm_pool=False)
    async def start(*args, **kwargs):
        pass
    monkeypatch.setattr(app.state.runner, "start", start)
    body = dict(source, board="generic")
    if endpoint == "grade":
        body["lab"] = "example"
    with TestClient(app) as http, ThreadPoolExecutor(max_workers=1) as executor:
        # Warm the metadata path so the measurement isolates the slow planner.
        assert http.get("/api/boards").status_code == 200
        future = executor.submit(http.post, f"/api/{endpoint}", json=body)
        assert started.wait(2)
        began = time.perf_counter()
        response = http.get("/api/boards")
        elapsed = time.perf_counter() - began
        assert response.status_code == 200 and elapsed < 0.2
        assert not finished.is_set(), "GET only completed after prepare finished"
        assert future.result(timeout=5).json()["ok"]
    assert len(plans) == 1 and len(consumed) == 1
    assert consumed[0] == plans[0]
    if endpoint == "grade":
        assert consumed[0] is plans[0]
    # /api/run chụp snapshot sâu cho native và avr_check (M3).
    print(f"E2 {endpoint}/{next(iter(source))}: boards={elapsed*1000:.2f} ms during 1s prepare", flush=True)


def test_compiler_reuses_prepared_plan(tmp_path, monkeypatch):
    runtime(tmp_path)
    monkeypatch.setenv("VHAL_BUILD_CACHE", "0")
    monkeypatch.setattr(compiler, "find_compiler", lambda: "gcc")
    plans = []
    def counted(*args, **kwargs):
        plan = prepare(*args, **kwargs)
        plans.append(plan)
        return plan
    monkeypatch.setattr(compiler, "prepare", counted)
    def invoke(command, **kwargs):
        (kwargs["cwd"] / command[command.index("-o") + 1]).write_bytes(b"object")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(compiler.subprocess, "run", invoke)
    first = compiler.compile_code("int main(void){}", root=tmp_path)
    second = compiler.compile_code(plan=plans[0], root=tmp_path)
    try:
        assert len(plans) == 1 and first.executable.exists() and second.executable.exists()
    finally:
        first.cleanup()
        second.cleanup()

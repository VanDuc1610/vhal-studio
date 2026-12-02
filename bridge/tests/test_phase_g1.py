"""G1 bridge contract. Runtime policy is substituted only while G1 is absent."""
import json
import os
import sys
import re
import time
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from bridge import projects, server
from bridge.boards import ROOT
from bridge.clients import Client
from bridge.emulator import EmulatorBackend
from bridge.tests.test_server import ScriptProgram, receive_until

RUNTIME_G1 = hasattr(projects.runtime(), "system") and hasattr(projects.runtime(), "node_files")
CONFLICT = "Hiện chỉ một board chạy Firmware thật cùng lúc; board khác hãy dùng Mô phỏng nhanh"


@pytest.fixture
def policy(monkeypatch):
    runtime = projects.runtime()
    if RUNTIME_G1:
        return

    def manifest(files):
        raw = runtime._as_dict(files)
        try:
            value = json.loads(raw["system.json"])
            nodes = value["nodes"]
            assert value.get("schema_version") == 1 and isinstance(nodes, list) and 1 <= len(nodes) <= 4
            assert isinstance(value.get("links", []), list)
            ids, dirs = set(), set()
            for n in nodes:
                key, directory = n["id"], n["dir"]
                assert isinstance(key, str) and re.fullmatch(r"[a-z][a-z0-9_]{0,15}", key) and key not in ids
                assert isinstance(directory, str) and (not directory or re.fullmatch(r"[A-Za-z0-9_-]{1,32}", directory))
                assert directory not in dirs and directory not in runtime.IGNORE_DIRS
                assert "name" not in n or isinstance(n["name"], str) and len(n["name"]) <= 40
                ids.add(key)
                dirs.add(directory)
            return raw, nodes
        except (ValueError, KeyError, TypeError, AssertionError):
            raise runtime.ProjectError("system.json không hợp lệ")

    def node_files(files, node):
        raw, nodes = manifest(files)
        match = next((n for n in nodes if n["id"] == node), None)
        if match is None:
            raise runtime.ProjectError("Node không tồn tại: " + node)
        prefix = match["dir"] + "/" if match["dir"] else ""
        prefixes = tuple(n["dir"] + "/" for n in nodes if n["dir"])
        return {p[len(prefix):]: c for p, c in raw.items()
                if p not in ("system.json", "scene.json") and
                (p.startswith(prefix) if prefix else not p.startswith(prefixes))
                and p[len(prefix):] != "scene.json"}

    def system(files):
        raw, nodes = manifest(files)
        items = []
        for n in nodes:
            selected = node_files(raw, n["id"])
            info = runtime.analyze(selected)
            items.append(dict(n, files=len(selected), board=info["board"], kind=info["kind"], errors=info["errors"]))
        return dict(ok=all(not n["errors"] for n in items), multi=True, nodes=items, links=[], errors=[], warnings=[])

    monkeypatch.setattr(runtime, "system", system, raising=False)
    monkeypatch.setattr(runtime, "node_files", node_files, raising=False)


@pytest.fixture
def files():
    return [
        {"path": "system.json", "content": json.dumps({"schema_version": 1, "nodes": [
            {"id": "main", "dir": ""}, {"id": "esp32_1", "dir": "esp32_1"}], "links": []})},
        {"path": "main.c", "content": '#include "stm32f4xx_hal.h"\nint main(void){HAL_Init();while(1){HAL_Delay(10);}}'},
        {"path": "vhal.json", "content": json.dumps({"board": "nucleo_f446re", "wiring": "default"})},
        {"path": "esp32_1/main.ino", "content": "void setup(){Serial.begin(115200);} void loop(){Serial.println(digitalRead(0));delay(50);}"},
        {"path": "esp32_1/vhal.json", "content": json.dumps({"board": "esp32_arduino", "wiring": "default"})},
    ]


@pytest.fixture
def mock_app(policy, mock_script):
    artifacts = []
    def compiler(code, **kwargs):
        item = ScriptProgram(mock_script)
        artifacts.append(item)
        return item
    app = server.create_app(compiler=compiler, warm_pool=False)
    return app, artifacts


def run(http, files, node="main", engine="native"):
    return http.post("/api/run", json=dict(files=files, node=node, engine=engine,
        board="esp32_arduino" if node == "esp32_1" else "nucleo_f446re"))


def test_parallel_route_replay_stop_and_shutdown(mock_app, files):
    app, artifacts = mock_app
    processes = []
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        with http.websocket_connect("/ws") as ws:
            initial = [ws.receive_json(), ws.receive_json()]
            assert {e["node"] for e in initial} == {"main", "esp32_1"}
            assert all(e["type"] == "status" and "buttons" in e["input_state"] for e in initial)
            for node in ("main", "esp32_1"):
                assert run(http, files, node).json()["ok"]
                raw = receive_until(ws, lambda e: e["type"] == "uart_tx" and e.get("raw") and e["node"] == node)
                assert "debug output" in raw["text"]
                event = receive_until(ws, lambda e: e["type"] == "ready" and e["node"] == node)
                assert event["node"] == node
                processes.append(app.state.runners[node].process)
            assert all(p.returncode is None for p in processes)
            ws.send_json({"node": "esp32_1", "type": "btn", "id": 0, "state": 1})
            echo = receive_until(ws, lambda e: e["type"] == "echo")
            assert echo == {"node": "esp32_1", "type": "echo", "event": {"type": "btn", "id": 0, "state": 1}}
            assert app.state.runners["main"].buttons[0] == 0
            assert http.post("/api/stop", json={"node": "esp32_1"}).json()["ok"]
            assert processes[0].returncode is None and processes[1].returncode is not None
            ws.send_json({"type": "uart_rx", "text": "alive"})
            assert receive_until(ws, lambda e: e["type"] == "echo")["node"] == "main"
            assert run(http, files, "esp32_1").json()["ok"]
            replay = receive_until(ws, lambda e: e["type"] == "echo" and e["node"] == "esp32_1")
            assert replay["event"] == {"type": "btn", "id": 0, "state": 1}
            old = app.state.runners["main"].process
            assert run(http, files).json()["ok"]
            assert old.returncode is not None
            assert app.state.runners["esp32_1"].process.returncode is None
            processes.extend(r.process for r in app.state.runners.values())
        assert http.post("/api/stop").json()["ok"]
        assert all(p.returncode is not None for p in processes)
        for node in ("main", "esp32_1"):
            assert run(http, files, node).json()["ok"]
        processes.extend(r.process for r in app.state.runners.values())
    assert all(p.returncode is not None for p in processes)
    assert all(a.cleaned for a in artifacts)


@pytest.mark.parametrize("endpoint", ["run", "grade", "project/analyze", "wiring/check"])
@pytest.mark.parametrize("source", ["legacy", "unknown", "broken"])
def test_bad_nodes_are_4xx(mock_app, files, endpoint, source):
    app, _ = mock_app
    if source == "legacy":
        files = [f for f in files if f["path"] != "system.json"]
    elif source == "broken":
        files = [dict(f, content="{") if f["path"] == "system.json" else f for f in files]
    with TestClient(app) as http:
        response = http.post("/api/" + endpoint, json=dict(files=files, node="missing", board="nucleo_f446re", lab="lab01_blink", wiring={}))
        assert 400 <= response.status_code < 500
        assert response.json()["ok"] is False
        assert "node" in response.text.lower() or "system.json" in response.text


def test_system_analyze_and_single_node_grading(mock_app, files, monkeypatch):
    app, _ = mock_app
    seen = []
    def grade(code, **kwargs):
        seen.append(kwargs)
        return {"ok": True}
    monkeypatch.setattr(server, "grade_code", grade)
    with TestClient(app) as http:
        info = http.post("/api/project/system", json={"files": files}).json()
        assert info["ok"] and len(info["system"]["nodes"]) == 2
        result = http.post("/api/project/analyze", json={"files": files, "node": "esp32_1"}).json()
        assert result["ok"] and result["plan"]["board"] == "nucleo_f446re"
        assert result["nodes"]["esp32_1"]["plan"]["board"] == "esp32_arduino"
        response = http.post("/api/grade", json=dict(files=files, node="esp32_1", board="esp32_arduino", lab="lab01_blink"))
        assert response.json()["ok"]
        assert {f["path"] for f in seen[0]["files"]} == {"main.ino", "vhal.json"}


def test_emulator_conflict_keeps_first_node(mock_app, files, monkeypatch):
    app, _ = mock_app
    backend = SimpleNamespace(validate=lambda *a, **k: {"emulator": "renode"})
    # Use a fresh app with a real process behind a synthetic emulator artifact.
    from sys import executable
    def build(*a, **k):
        return ScriptProgram([executable, "-u", "-c", "import time; print('{\"type\":\"ready\"}',flush=True); time.sleep(120)"])
    backend.build = build
    app = server.create_app(emulator_backend=backend, warm_pool=False)
    with TestClient(app) as http:
        assert run(http, files, engine="emulator").json()["ok"]
        first = app.state.runners["main"].process
        response = run(http, files, "esp32_1", "emulator")
        assert response.status_code == 409 and response.json() == {"ok": False, "error": CONFLICT}
        assert app.state.runners["main"].process is first and first.returncode is None
    assert first.returncode is not None


def test_output_flood_is_partitioned_by_node():
    client = Client(None)
    other = {"type": "gpio", "node": "esp32_1", "pin": "PA5", "val": 1}
    client.enqueue(other)
    for i in range(2000):
        client.enqueue({"type": "gpio", "node": "main", "pin": "PA5", "val": i})
        client.enqueue({"type": "uart_tx", "node": "main", "text": "x"})
        client.enqueue({"type": "sample", "node": "main", "val": i})
    assert other in client.pending
    assert sum(e.get("node") == "main" for e in client.pending) <= client.MAX_PENDING
    client = Client(None)
    for node in ("main", "esp32_1"):
        client.enqueue({"type": "uart_tx", "node": node, "text": node})
    assert len(client.pending) == 2


@pytest.mark.skipif(not RUNTIME_G1, reason="runtime G1 chưa có")
def test_runtime_g1_contract(files):
    info = projects.system(files)
    assert info["ok"]
    assert len(projects.select_node(files, "esp32_1")[0]) == 2


@pytest.fixture
def multi_example_files():
    folder = ROOT / "c-runtime/examples_multi/01_two_boards"
    assert folder.is_dir(), "Runtime G1 phải cung cấp examples_multi/01_two_boards"
    return [{"path": p.relative_to(folder).as_posix(), "content": p.read_text(encoding="utf-8")}
            for p in sorted(folder.rglob("*")) if p.is_file()
            and not projects.runtime().ignore_reason(p.relative_to(folder).as_posix())]


def test_examples_api_includes_multi_board_project(multi_example_files):
    with TestClient(server.create_app(warm_pool=False)) as http:
        entries = http.get("/api/examples").json()
        entry = next(e for e in entries if e.get("multi") and e["name"] == "01_two_boards/")
        assert entry == {"name": "01_two_boards/", "board": None, "multi": True, "files": multi_example_files}
        paths = {f["path"] for f in entry["files"]}
        assert {"system.json", "scene.json", "vhal.json", "main.c", "esp32_1/esp32_1.ino", "esp32_1/vhal.json"} <= paths
        assert projects.system(entry["files"])["ok"]
        assert any(e.get("board") == "generic" and not e.get("multi") for e in entries)


def test_examples_multi_ignore_policy_preserves_node_paths(tmp_path):
    from bridge.tests.conftest import install_manifest
    install_manifest(tmp_path)
    folder = tmp_path / "c-runtime/examples_multi/demo"
    kept = {"main.c": "int main(void){}", "system.json": "{}", "scene.json": "{}",
            "vhal.json": "{}", "esp32_1/app.ino": "void setup(){} void loop(){}",
            "esp32_1/vhal.json": "{}"}
    ignored = {"Drivers/hal.c": "ignored", "build/generated.c": "ignored", "image.png": "ignored"}
    for name, content in (kept | ignored).items():
        path = folder / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    with TestClient(server.create_app(tmp_path, warm_pool=False)) as http:
        assert http.get("/api/examples").json() == [{
            "name": "demo/", "board": None, "multi": True,
            "files": [{"path": name, "content": kept[name]} for name in sorted(kept)]}]


def test_native_two_boards(multi_example_files):
    files = multi_example_files
    app = server.create_app(warm_pool=False)
    processes = []
    seen = []
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        with http.websocket_connect("/ws") as ws:
            def wait(predicate):
                deadline = time.monotonic() + 12
                for _ in range(1000):
                    event = ws.receive_json()
                    seen.append(event)
                    if event.get("type") in ("radio_status", "net_status", "link_status"):
                        continue  # trạng thái chung của bridge (G4: ESP32 có MAC), không thuộc node nào
                    assert event.get("node") in ("main", "esp32_1"), event
                    assert event.get("state") != "error", event
                    if predicate(event):
                        return event
                    assert time.monotonic() < deadline, seen[-10:]
                pytest.fail("Không nhận được sự kiện mong đợi: " + repr(seen[-10:]))

            for node in ("main", "esp32_1"):
                response = run(http, files, node)
                assert response.json()["ok"], response.text
                wait(lambda e: e["type"] == "ready" and e["node"] == node)
                processes.append(app.state.runners[node].process)
            assert all(p.returncode is None for p in processes)
            wait(lambda e: e["node"] == "esp32_1" and e["type"] == "servo" and abs(e.get("us", 0) - 500) <= 20)
            ws.send_json({"type": "dht", "node": "main", "temp": 31500, "hum": 65000})
            lcd = wait(lambda e: e["node"] == "main" and e["type"] == "lcd" and
                       any("TEMP: 31.5 C" in bytes.fromhex(row).decode("latin1") for row in e.get("rows", [])))
            assert lcd["node"] == "main"
            assert app.state.runners["esp32_1"].dht is None
            ws.send_json({"type": "btn", "node": "esp32_1", "id": 0, "state": 1})
            wait(lambda e: e["node"] == "esp32_1" and e["type"] == "servo" and abs(e.get("us", 0) - 1500) <= 20)
            assert app.state.runners["esp32_1"].buttons[0] == 1
            assert not any(app.state.runners["main"].buttons)
            assert http.post("/api/stop", json={"node": "esp32_1"}).json()["ok"]
            assert processes[1].returncode is not None and processes[0].returncode is None
            wait(lambda e: e["node"] == "esp32_1" and e["type"] == "status" and e.get("state") == "stopped")
            wait(lambda e: e["node"] == "main" and e["type"] == "uart_tx" and e.get("text"))
            assert run(http, files, "esp32_1").json()["ok"]
            wait(lambda e: e["node"] == "esp32_1" and e["type"] == "ready")
            wait(lambda e: e["node"] == "esp32_1" and e["type"] == "servo" and abs(e.get("us", 0) - 1500) <= 20)
            assert app.state.runners["main"].process is processes[0]
            assert processes[0].returncode is None
            processes.append(app.state.runners["esp32_1"].process)
    assert all(p.returncode is not None for p in processes)


def test_live_renode_conflict(policy, files):
    from bridge.tests.test_emulator_live import emulator_processes
    import ctypes
    from ctypes import wintypes
    backend = EmulatorBackend()
    if not backend.engines().get("nucleo_f446re", {}).get("available"):
        pytest.skip("Renode chưa sẵn sàng")
    app = server.create_app(emulator_backend=backend, warm_pool=False)
    owned = {}
    kernel = None
    try:
        with TestClient(app) as http, http.websocket_connect("/ws") as ws:
            assert run(http, files, engine="emulator").json()["ok"]
            def ready(node):
                def matches(event):
                    if event.get("node") == node and event.get("state") == "error":
                        pytest.fail(event["message"])
                    return event["type"] == "ready" and event["node"] == node
                return receive_until(ws, matches)
            ready("main")
            process = app.state.runners["main"].process
            if os.name == "nt":
                tree = app.state.runners["main"]._tree
                kernel = tree.kernel
                kernel.IsProcessInJob.argtypes = [wintypes.HANDLE, wintypes.HANDLE, ctypes.POINTER(wintypes.BOOL)]
                for pid in emulator_processes():
                    handle = kernel.OpenProcess(0x1000 | 0x100000, False, pid)
                    if handle:
                        member = wintypes.BOOL()
                        if kernel.IsProcessInJob(handle, tree.job, ctypes.byref(member)) and member.value:
                            owned[pid] = handle
                        else:
                            kernel.CloseHandle(handle)
                assert owned, "Không tìm thấy Renode trong Job của runner main"
            assert run(http, files, "esp32_1").json()["ok"]
            ready("esp32_1")
            fast = app.state.runners["esp32_1"].process
            response = run(http, files, "esp32_1", "emulator")
            assert response.status_code == 409 and response.json()["error"] == CONFLICT
            assert process.returncode is None and fast.returncode is None
        assert process.returncode is not None and fast.returncode is not None
        assert sum(kernel.WaitForSingleObject(handle, 5000) != 0 for handle in owned.values()) == 0
    finally:
        for handle in owned.values():
            kernel.CloseHandle(handle)


def test_removed_node_cache_and_unknown_ws_input(mock_app, files):
    app, _ = mock_app
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        with http.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.receive_json()
            ws.send_json({"node": "missing", "type": "weight", "ch": 0, "mg": 99})
            ws.send_json({"node": [], "type": "weight", "ch": 0, "mg": 99})
            ws.send_json({"node": "esp32_1", "type": "weight", "ch": 0, "mg": 42})
            state = receive_until(ws, lambda e: e["type"] == "input_state")
            assert state["node"] == "esp32_1" and state["weight"]["0"] == 42
            assert app.state.runners["main"].weights == {}
        original_main = app.state.runners["main"]
        reduced = [dict(f, content=json.dumps({"schema_version": 1, "nodes": [{"id": "main", "dir": ""}], "links": []}))
                   if f["path"] == "system.json" else f for f in files if not f["path"].startswith("esp32_1/")]
        assert http.post("/api/project/analyze", json={"files": reduced}).json()["ok"]
        assert set(app.state.runners) == {"main"}
        assert app.state.runners["main"] is original_main
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        assert app.state.runners["esp32_1"].weights == {}


def test_first_node_analysis_without_main(mock_app, files):
    app, _ = mock_app
    updated = []
    for f in files:
        if f["path"] == "system.json":
            info = json.loads(f["content"])
            info["nodes"][0]["id"] = "controller"
            f = dict(f, content=json.dumps(info))
        updated.append(f)
    with TestClient(app) as http:
        result = http.post("/api/project/analyze", json={"files": updated})
        assert result.json()["ok"], result.text
        assert set(app.state.runners) == {"controller", "esp32_1"}


@pytest.mark.parametrize("node", [None, [], 4, ""])
def test_invalid_node_transport_is_4xx(mock_app, node):
    app, _ = mock_app
    with TestClient(app) as http:
        response = http.post("/api/run", json={"code": "x", "node": node})
        assert 400 <= response.status_code < 500 and response.json()["ok"] is False


def test_wrapped_project_and_source_cache_identity(mock_app, files):
    app, _ = mock_app
    wrapped = [dict(f, path="Demo/" + f["path"]) for f in files]
    with TestClient(app) as http:
        response = http.post("/api/project/analyze", json={"files": wrapped})
        assert response.json()["ok"], response.text
        main = app.state.runners["main"]
        with http.websocket_connect("/ws") as ws:
            ws.receive_json()
            ws.receive_json()
            ws.send_json({"node": "esp32_1", "type": "weight", "ch": 0, "mg": 42})
            receive_until(ws, lambda e: e["type"] == "input_state")
        assert run(http, wrapped, "esp32_1").json()["ok"]
        assert app.state.runners["esp32_1"].weights == {0: 42}
        changed = [dict(f, content=f["content"] + "\n// another project")
                   if f["path"] == "esp32_1/main.ino" else f for f in files]
        assert http.post("/api/project/analyze", json={"files": changed}).json()["ok"]
        assert app.state.runners["esp32_1"].weights == {}
        assert app.state.runners["main"] is main


def test_four_nodes_and_reject_fifth(mock_app, files):
    app, _ = mock_app
    nodes = [{"id": "main", "dir": ""}] + [{"id": f"board{i}", "dir": f"board{i}"} for i in range(1, 4)]
    source = next(f["content"] for f in files if f["path"] == "main.c")
    def tree(nodes):
        result = [{"path": "system.json", "content": json.dumps({"schema_version": 1, "nodes": nodes, "links": []})}]
        for n in nodes:
            prefix = n["dir"] + "/" if n["dir"] else ""
            result.extend([{"path": prefix + "main.c", "content": source},
                           {"path": prefix + "vhal.json", "content": '{"board":"nucleo_f446re","wiring":"default"}'}])
        return result
    files = tree(nodes)
    with TestClient(app) as http:
        for n in nodes:
            response = run(http, files, n["id"])
            assert response.json()["ok"], response.text
        assert len(app.state.runners) == 4
        assert all(r.process.returncode is None for r in app.state.runners.values())
        rejected = run(http, tree(nodes + [{"id": "board4", "dir": "board4"}]), "board4")
        assert 400 <= rejected.status_code < 500 and not rejected.json()["ok"]
        assert all(r.process.returncode is None for r in app.state.runners.values())


def test_same_node_grade_is_allowed_but_other_emulator_node_is_rejected(policy, files, monkeypatch):
    backend = SimpleNamespace(validate=lambda *a, **k: {"emulator": "renode"})
    backend.build = lambda *a, **k: ScriptProgram([sys.executable, "-u", "-c",
        "import time; print('{\"type\":\"ready\"}',flush=True); time.sleep(120)"])
    monkeypatch.setattr(server, "grade_code", lambda *a, **k: {"ok": True})
    app = server.create_app(emulator_backend=backend, warm_pool=False)
    with TestClient(app) as http:
        assert run(http, files, engine="emulator").json()["ok"]
        process = app.state.runners["main"].process
        for node in ("main", "esp32_1"):
            response = http.post("/api/grade", json=dict(files=files, node=node, engine="emulator",
                board="esp32_arduino" if node == "esp32_1" else "nucleo_f446re", lab="lab01_blink"))
            if node == "main":
                assert response.json()["ok"], response.text
            else:
                assert response.status_code == 409 and response.json()["error"] == CONFLICT
        assert process.returncode is None


def test_snapshot_labels_cached_outputs_for_each_node(mock_app, files):
    app, _ = mock_app
    with TestClient(app) as http:
        assert http.post("/api/project/analyze", json={"files": files}).json()["ok"]
        for node, runner in app.state.runners.items():
            runner.lcd = {"type": "lcd", "rows": [node], "node": "forged"}
            runner.outputs[("motor", 0)] = {"type": "motor", "id": 0, "node": "forged"}
        with http.websocket_connect("/ws") as ws:
            statuses = [ws.receive_json(), ws.receive_json()]
            assert all(e["type"] == "status" for e in statuses)
            events = [ws.receive_json() for _ in range(4)]
            assert {(e["node"], e["type"]) for e in events} == {
                (n, t) for n in ("main", "esp32_1") for t in ("lcd", "motor")}


@pytest.mark.parametrize("endpoint", ["run", "grade", "project/analyze", "project/system"])
def test_deep_system_json_returns_4xx(mock_app, files, endpoint):
    app, _ = mock_app
    files = [dict(f, content="[" * 2000 + "0" + "]" * 2000) if f["path"] == "system.json" else f for f in files]
    with TestClient(app) as http:
        response = http.post("/api/" + endpoint, json=dict(files=files, board="nucleo_f446re", lab="lab01_blink"))
        assert 400 <= response.status_code < 500 and response.json()["ok"] is False


@pytest.mark.skipif(os.name != "nt", reason="Windows Job Object descendants")
def test_all_node_children_die_on_stop_all_and_shutdown(policy, files):
    from bridge.tests.test_native_job import process_handle
    script = """import subprocess,sys,json
p=subprocess.Popen([sys.executable,'-c','import time; time.sleep(120)'])
print(json.dumps({'type':'child','pid':p.pid}),flush=True)
print(json.dumps({'type':'ready'}),flush=True)
for line in sys.stdin: pass
"""
    app = server.create_app(compiler=lambda *a, **k: ScriptProgram([sys.executable, "-u", "-c", script]), warm_pool=False)
    handles = []
    try:
        with TestClient(app) as http, http.websocket_connect("/ws") as ws:
            for attempt in range(2):
                current = []
                for node in ("main", "esp32_1"):
                    assert run(http, files, node).json()["ok"]
                    event = receive_until(ws, lambda e: e["type"] == "child" and e["node"] == node)
                    handle = process_handle(event["pid"])
                    handles.append(handle)
                    current.append(handle)
                assert all(kernel.WaitForSingleObject(handle, 0) == 258 for kernel, handle in current)
                if attempt == 0:
                    assert http.post("/api/stop").json()["ok"]
                    assert sum(kernel.WaitForSingleObject(handle, 5000) != 0 for kernel, handle in current) == 0
        assert sum(kernel.WaitForSingleObject(handle, 5000) != 0 for kernel, handle in handles) == 0
    finally:
        for kernel, handle in handles:
            kernel.CloseHandle(handle)

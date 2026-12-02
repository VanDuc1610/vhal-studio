from dataclasses import dataclass

from fastapi.testclient import TestClient

from bridge.compiler import CompilationError
from bridge.server import create_app
from bridge.tests.conftest import install_manifest


@dataclass
class ScriptProgram:
    command: list[str]
    cleaned: bool = False
    stderr: str = ""

    def cleanup(self):
        self.cleaned = True


def receive_until(ws, predicate):
    for _ in range(50):
        event = ws.receive_json()
        if predicate(event):
            return event
    raise AssertionError("Expected event not received")


def receive_next(ws, ignored_types=("uart_activity", "net_status")):
    """Chỉ bỏ qua sự kiện phụ; echo/input_state bất ngờ vẫn phải làm test lỗi."""
    for _ in range(50):
        event = ws.receive_json()
        if event.get("type") not in ignored_types:
            return event
    raise AssertionError("Không nhận được sự kiện chính sau 50 sự kiện phụ")


def test_api_websocket_headless_mock_shutdown(tmp_path, mock_script):
    install_manifest(tmp_path)
    examples = tmp_path / "c-runtime" / "examples"
    examples.mkdir(parents=True)
    (examples / "02_demo.c").write_text("// tiếng Việt", encoding="utf-8")
    (examples / "01_demo.c").write_text("int main(void) {}", encoding="utf-8")
    artifacts = []

    def compiler(code, *, root, board, plan=None):
        assert root == tmp_path
        assert board == "generic"
        if code == "invalid":
            raise CompilationError("compiler error", "output", "bad syntax")
        program = ScriptProgram(mock_script)
        artifacts.append(program)
        return program

    app = create_app(tmp_path, compiler)
    with TestClient(app) as client:
        assert client.get("/").status_code == 200
        assert client.get("/api/examples").json() == [
            {"name": "01_demo.c", "board": "generic", "code": "int main(void) {}"},
            {"name": "02_demo.c", "board": "generic", "code": "// tiếng Việt"},
        ]
        assert client.post("/api/run", json={}).status_code == 422
        assert client.post("/api/run", json={"code": ""}).status_code == 422
        with client.websocket_connect("/ws") as ws, client.websocket_connect("/ws") as other:
            assert ws.receive_json()["state"] == "stopped"
            assert other.receive_json()["state"] == "stopped"
            assert client.post("/api/run", json={"code": "mock"}).json()["ok"]
            # net_status có thể phát trong lúc chờ compiler; vẫn kiểm thứ tự status.
            for state in ("stopped", "compiling", "running"):
                event = receive_next(ws, ignored_types=("uart_activity", "net_status", "avr_check"))
                assert event["type"] == "status" and event["state"] == state
            receive_until(ws, lambda e: e["type"] == "ready")
            receive_until(other, lambda e: e["type"] == "ready")
            ws.send_text("invalid JSON")
            ws.send_text("[]")
            ws.send_text('{"val":NaN}')
            ws.send_bytes(b"\xff")
            for event in [
                {"type": "btn", "id": 0, "state": 1},
                {"type": "adc", "ch": 1, "val": 2048},
                {"type": "uart_rx", "text": 'Tiếng Việt\n\r\t"\\'},
            ]:
                ws.send_json(event)
                assert receive_next(ws) == {"type": "echo", "event": event, "node": "main"}
                assert receive_next(other) == {"type": "echo", "event": event, "node": "main"}

            first = app.state.runner.process
            assert client.post("/api/run", json={"code": "mock again"}).json()["ok"]
            assert first.returncode is not None
            assert artifacts[0].cleaned
            receive_until(ws, lambda e: e["type"] == "ready")
            result = client.post("/api/run", json={"code": "invalid"}).json()
            assert result["ok"] is False
            assert "bad syntax" in result["error"] and "output" in result["error"]
            assert artifacts[1].cleaned
            assert app.state.runner.process is None
            assert receive_until(ws, lambda e: e.get("state") == "error")["message"] == result["error"]
            assert client.post("/api/stop").json() == {"ok": True}
            assert client.post("/api/stop").json() == {"ok": True}
        assert client.post("/api/run", json={"code": "shutdown"}).json()["ok"]
        process = app.state.runner.process
    assert process.returncode is not None
    assert artifacts[-1].cleaned
    assert app.state.runner.process is None


def test_static_mount_and_empty_examples(tmp_path):
    web = tmp_path / "web-ui"
    web.mkdir()
    (web / "index.html").write_text("<h1>Board</h1>", encoding="utf-8")
    (web / "app.js").write_text("// app", encoding="utf-8")
    with TestClient(create_app(tmp_path)) as client:
        assert client.get("/").text == "<h1>Board</h1>"
        assert client.get("/app.js").text == "// app"
        assert client.get("/api/examples").json() == []
        assert client.post("/api/stop").json() == {"ok": True}

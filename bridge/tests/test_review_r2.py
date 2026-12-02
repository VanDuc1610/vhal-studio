from bridge.projects import slot_limit
import asyncio
import sys

import pytest
from fastapi.testclient import TestClient

from bridge.clients import Client
from bridge.runner import LINE_LIMIT, Runner, validate_input
from bridge.server import create_app
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_until
from bridge.tests.conftest import install_manifest


@pytest.mark.parametrize("event", [
    {}, {"type": "stop"}, {"type": ["btn"]},
    {"type": "btn", "id": True, "state": 1},
    {"type": "btn", "id": 0, "state": False},
    {"type": "btn", "id": slot_limit("buttons"), "state": 1},
    {"type": "btn", "id": 0, "state": 2},
    {"type": "adc", "ch": 0.0, "val": 1},
    {"type": "adc", "ch": slot_limit("adc"), "val": 1},
    {"type": "adc", "ch": 0, "val": -1},
    {"type": "adc", "ch": 0, "val": 4096},
    {"type": "adc", "ch": 0, "val": "123"},
    {"type": "uart_rx", "text": 123},
    {"type": "uart_rx", "text": "x" * 2049},
    {"type": "uart_rx", "text": "\ud800"},
])
def test_input_rejects_wrong_types_ranges_and_oversized_text(event):
    assert validate_input(event) is None


def test_replay_all_inputs_before_run_restart_and_during_startup(mock_script):
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        expected = [
            *({"type": "btn", "id": i, "state": 1} for i in range(slot_limit("buttons"))),
            *({"type": "adc", "ch": i, "val": 4095 - i} for i in range(slot_limit("adc"))),
        ]
        for event in expected:
            await runner.send(event)
        await runner.send({"type": "uart_rx", "text": "must not replay"})
        try:
            for _ in range(2):
                await runner.start(mock_script)
                await until(queue, lambda e: e["type"] == "ready")
                actual = []
                for _ in expected:
                    actual.append((await until(queue, lambda e: e["type"] == "echo"))["event"])
                assert actual == expected
                assert queue.empty()  # UART wasn't replayed
            await runner.stop()
            await runner.send({"type": "btn", "id": 0, "state": 0})
            await runner.send({"type": "adc", "ch": 0, "val": 0})
            assert runner.buttons[0] == runner.adcs[0] == 0
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_raw_logs_and_oversized_line_recovery():
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        script = (
            "import sys; "
            f"sys.stdout.write('x'*{LINE_LIMIT + 1}+'\\n'); "
            "print('hello printf'); print('[]'); "
            "sys.stderr.write('on stderr\\nlast partial'); "
            "print('{\"type\":\"ready\",\"ts\":0}')"
        )
        try:
            await runner.start([sys.executable, "-u", "-c", script])
            logs = []
            while True:
                event = await until(queue, lambda e: True)
                if event.get("state") == "stopped":
                    break
                if event.get("raw"):
                    assert event["ts"] is None
                    logs.append(event["text"])
            assert "hello printf\n" in logs and "[]\n" in logs
            assert "on stderr\n" in logs and "last partial\n" in logs
            assert all(len(text) < 100 for text in logs)
            assert runner.stderr.replace("\r\n", "\n") == "on stderr\nlast partial"
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_missing_ready_kills_and_reports_error():
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put, ready_timeout=0.1)
        try:
            await runner.start([sys.executable, "-c", "import time; time.sleep(60)"])
            process = runner.process
            event = await until(queue, lambda e: e.get("state") == "error")
            assert "vhal_init()?" in event["message"]
            assert process.returncode is not None
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_inputs_updated_during_startup_use_latest_cache():
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        code = (
            "import sys,time,json; time.sleep(0.2); "
            "print('{\"type\":\"ready\",\"ts\":0}',flush=True); "
            "print(json.dumps({'type':'echo','event':json.loads(sys.stdin.readline())}),flush=True)"
        )
        try:
            await runner.send({"type": "adc", "ch": 0, "val": 1})
            await runner.start([sys.executable, "-u", "-c", code])
            await runner.send({"type": "adc", "ch": 0, "val": 2048})
            await runner.send({"type": "uart_rx", "text": "never replay"})
            await until(queue, lambda e: e["type"] == "ready")
            assert (await until(queue, lambda e: e["type"] == "echo"))["event"] == {"type": "adc", "ch": 0, "val": 2048}
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_popen_fallback_with_real_io_and_stop(mock_script, monkeypatch):
    async def unsupported(*args, **kwargs):
        raise NotImplementedError
    monkeypatch.setattr(asyncio, "create_subprocess_exec", unsupported)

    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.start(mock_script)
            process = runner.process
            await until(queue, lambda e: e["type"] == "ready")
            event = {"type": "uart_rx", "text": "fallback tiếng Việt\n"}
            assert await runner.send(event)
            assert (await until(queue, lambda e: e["type"] == "echo"))["event"] == event
            await runner.stop()
            assert process.returncode is not None
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_websocket_validates_caches_and_exposes_warning(tmp_path, mock_script):
    install_manifest(tmp_path)
    def compiler(code, **kwargs):
        return ScriptProgram(mock_script, stderr="warning: unused variable")

    app = create_app(tmp_path, compiler)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert ws.receive_json()["state"] == "stopped"
        ws.send_json({"type": "adc", "ch": 0, "val": 4095})
        ws.send_json({"type": "btn", "id": 2, "state": 1})
        # Same WS FIFO: the UART sentinel is consumed after the cached inputs.
        ws.send_json({"type": "uart_rx", "text": "no replay"})
        # Execute a barrier on the app loop before starting the HTTP run.
        async def barrier():
            for _ in range(100):
                if app.state.runner.adcs[0] == 4095 and app.state.runner.buttons[2] == 1:
                    return
                await asyncio.sleep(0.01)
            raise AssertionError("WS inputs were not cached")
        http.portal.call(barrier)
        result = http.post("/api/run", json={"code": "mock"}).json()
        assert result["ok"] and "unused variable" in result["message"]
        status = receive_until(ws, lambda e: e.get("state") == "running")
        assert "unused variable" in status["message"]
        receive_until(ws, lambda e: e["type"] == "ready")
        for expected in [
            {"type": "btn", "id": 2, "state": 1},
            {"type": "adc", "ch": 0, "val": 4095},
        ]:
            assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == expected
        for invalid in [
            {"type": "adc", "ch": 0, "val": -1},
            {"type": "btn", "id": 2, "state": True},
            {"type": "uart_rx", "text": "x" * 2049},
            {"type": "other"},
        ]:
            ws.send_json(invalid)
        valid = {"type": "uart_rx", "text": "x" * 2048}
        ws.send_json(valid)
        assert receive_until(ws, lambda e: e["type"] == "echo")["event"] == valid


class Socket:
    def __init__(self, slow=False):
        self.sent = []
        self.code = None
        self.slow = slow

    async def send_json(self, event):
        if self.slow:
            await asyncio.sleep(60)
        self.sent.append(event)

    async def close(self, code):
        self.code = code


def test_bounded_queue_coalesces_oled_uart_preserves_controls():
    async def scenario():
        socket = Socket()
        client = Client(socket)
        client.enqueue({"type": "status", "state": "running"})
        client.enqueue({"type": "ready", "ts": 0})
        for i in range(10000):
            client.enqueue({"type": "oled", "data": str(i)})
        for i in range(10000):
            client.enqueue({"type": "uart_tx", "text": "a"})
        assert len(client.pending) <= client.MAX_PENDING
        assert [e["data"] for e in client.pending if e["type"] == "oled"] == ["9999"]
        assert max(len(e.get("text", "")) for e in client.pending) <= client.UART_LIMIT
        writer = asyncio.create_task(client.run())
        await asyncio.sleep(0.1)
        await client.close(1000)
        await writer
        assert socket.sent[0]["type"] == "status"
        assert socket.sent[1]["type"] == "ready"
        assert len(socket.sent) < 100
        assert "".join(e["text"] for e in socket.sent if e["type"] == "uart_tx") == "a" * 8192
    asyncio.run(scenario())


def test_slow_socket_is_closed_1013_without_stalling_healthy_socket():
    async def scenario():
        slow, healthy = Client(Socket(slow=True)), Client(Socket())
        slow.SEND_TIMEOUT = 0.05
        tasks = [asyncio.create_task(client.run()) for client in (slow, healthy)]
        for client in (slow, healthy):
            client.enqueue({"type": "ready", "ts": 0})
        await asyncio.sleep(0.15)
        assert slow.websocket.code == 1013
        assert healthy.websocket.sent == [{"type": "ready", "ts": 0}]
        await healthy.close(1000)
        await asyncio.gather(*tasks)
    asyncio.run(scenario())


def test_control_only_overflow_disconnects_instead_of_silent_drop():
    async def scenario():
        client = Client(Socket())
        for i in range(client.MAX_PENDING + 1):
            client.enqueue({"type": "status", "message": str(i)})
        assert len(client.pending) == client.MAX_PENDING
        await client.run()
        assert client.websocket.code == 1013
    asyncio.run(scenario())


def test_mixed_overflow_preserves_control_events():
    client = Client(Socket())
    client.enqueue({"type": "status", "state": "running"})
    client.enqueue({"type": "ready", "ts": 0})
    for i in range(10000):
        client.enqueue({"type": "custom", "value": i})
    assert len(client.pending) == client.MAX_PENDING
    assert [e["type"] for e in list(client.pending)[:2]] == ["status", "ready"]
    assert client.pending[-1]["value"] == 9999

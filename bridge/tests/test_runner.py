import asyncio
import sys

import pytest

from bridge.runner import Runner, parse_object


async def until(queue, predicate):
    async def receive():
        while True:
            event = await queue.get()
            if predicate(event):
                return event
    return await asyncio.wait_for(receive(), timeout=10)


def test_json_lines_unicode_restart_stop(mock_script):
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            assert not await runner.send({"type": "btn"})
            await runner.start(mock_script)
            first = runner.process
            assert (await queue.get())["state"] == "running"
            await until(queue, lambda e: e["type"] == "ready")
            event = {"type": "uart_rx", "text": 'Tiếng Việt\n\r\t"\\'}
            assert await runner.send(event)
            assert (await until(queue, lambda e: e["type"] == "echo"))["event"] == event
            await runner.start(mock_script)
            assert first.returncode is not None
            second = runner.process
            await until(queue, lambda e: e["type"] == "ready")
            await runner.stop()
            assert second.returncode is not None
            assert runner.process is None
            assert runner.state == "stopped"
            await runner.stop()
        finally:
            await runner.stop()
    asyncio.run(scenario())


@pytest.mark.parametrize("code,state", [(0, "stopped"), (7, "error")])
def test_natural_exit_and_stderr_draining(code, state):
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.start([sys.executable, "-c", f"import sys; sys.stderr.write('x'*200000); sys.exit({code})"])
            event = await until(queue, lambda e: e.get("state") == state)
            assert len(runner.stderr) == 8192
            if code:
                assert "(7)" in event["message"]
            assert runner.process.returncode == code
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_start_failure():
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        with pytest.raises(OSError):
            await runner.start(["definitely-no-such-vhal-executable"])
        assert runner.state == "error"
        await runner.stop()
    asyncio.run(scenario())


@pytest.mark.parametrize("text", ["garbage", "{", "[]", "null", '{"val":NaN}', '{"val":Infinity}'])
def test_ignore_invalid_protocol_object(text):
    assert parse_object(text) is None

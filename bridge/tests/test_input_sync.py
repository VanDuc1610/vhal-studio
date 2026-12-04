"""Shared weight/RTC state survives page replacement without hidden defaults."""
from bridge.projects import slot_limit

import asyncio
from contextlib import contextmanager
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
import threading
import time

from fastapi.testclient import TestClient
import httpx
import pytest
import uvicorn
import websockets

from bridge.boards import ROOT
from bridge.clients import Client
from bridge.process_control import ProcessTree, spawn_options, stop_sync
from bridge.runner import Runner
from bridge.server import create_app
from bridge.tests.conftest import install_manifest
from bridge.tests.test_server import ScriptProgram, receive_next, receive_until


def input_state(weight=None, rtc=None):
    return {"buttons": [0] * slot_limit("buttons"), "adcs": [0] * slot_limit("adc"), "temp_mc": None,
            "joysticks": {}, "bme280": {}, "bh1750": {}, "ads1115": {}, "ina219": {},
            "dht": None, "distance": None, "ds18b20": [], "mcp3008": {},
            "weight": weight or {"0": 0, "1": 0}, "rtc": rtc}


def test_snapshot_clock_and_default_channels_do_not_mutate_cache():
    async def scenario():
        clock = [10.0]
        runner = Runner(asyncio.Queue().put, monotonic=lambda: clock[0])
        assert runner.input_state() == input_state()
        assert runner.weights == {} and runner._rtc is None
        await runner.send({"type": "weight", "ch": 1, "mg": -125500})
        await runner.send({"type": "rtc", "time": "2026-12-31T23:59:59"})
        clock[0] = 12.9
        snapshot = runner.input_state()
        assert snapshot == input_state({"0": 0, "1": -125500}, "2027-01-01T00:00:01")
        snapshot["weight"]["1"] = 0
        clock[0] = 13.1
        assert runner.input_state()["rtc"] == "2027-01-01T00:00:02"
        assert runner.weights == {1: -125500}
    asyncio.run(scenario())


def test_tabs_reconnect_and_invalid_input_keep_shared_cache(tmp_path, mock_script):
    install_manifest(tmp_path)
    app = create_app(tmp_path, lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    clock = [100.0]
    app.state.runner._monotonic = lambda: clock[0]
    with TestClient(app) as http:
        with http.websocket_connect("/ws") as first, http.websocket_connect("/ws") as second:
            assert first.receive_json()["input_state"] == input_state()
            assert second.receive_json()["input_state"]["weight"] == {"0": 0, "1": 0}
            for event in ({"type": "weight", "ch": 0, "mg": 1199000},
                          {"type": "rtc", "time": "2026-01-01T07:59:55"}):
                first.send_json(event)
                a = receive_until(first, lambda e: e["type"] == "input_state")
                b = receive_until(second, lambda e: e["type"] == "input_state")
                assert a == b
            assert app.state.runner.process is None
        # No remaining clients: cache must survive and RTC must keep advancing.
        clock[0] = 107.8
        with http.websocket_connect("/ws") as fresh:
            initial = fresh.receive_json()
            assert initial["input_state"] == input_state({"0": 1199000, "1": 0}, "2026-01-01T08:00:02")
            assert http.post("/api/run", json={"code": "mock"}).json()["ok"]
            receive_until(fresh, lambda e: e["type"] == "ready")
            replay = [receive_next(fresh), receive_next(fresh)]
            assert [e["event"] for e in replay] == [
                {"type": "weight", "ch": 0, "mg": 1199000}, {"type": "rtc", "time": "2026-01-01T08:00:02"}]
            # Invalid updates produce neither cache mutation nor input_state.
            fresh.send_json({"type": "weight", "ch": 0, "mg": True})
            fresh.send_json({"type": "rtc", "time": "bad"})
            fresh.send_json({"type": "uart_rx", "text": "barrier"})
            assert receive_next(fresh) == {"type": "echo", "event": {"type": "uart_rx", "text": "barrier"}, "node": "main"}
            assert app.state.runner.input_state() == initial["input_state"]


def test_input_state_is_preserved_under_firmware_flood():
    client = Client(None)
    state = {"type": "input_state", "weight": {"0": 120000, "1": 0}, "rtc": None}
    client.enqueue(state)
    for i in range(1000):
        client.enqueue({"type": "uart_tx", "text": str(i)})
        client.enqueue({"type": "gpio", "pin": i % 8, "val": i % 2})
    assert state in client.pending
    assert len(client.pending) <= client.MAX_PENDING


@contextmanager
def shared_server(tmp_path):
    script = tmp_path / "tare.py"
    script.write_text('''
import json, sys
print('{"type":"ready","ts":0}', flush=True)
weight = 0
baseline = None
for line in sys.stdin:
    e = json.loads(line)
    if e['type'] == 'weight' and e['ch'] == 0:
        weight = e['mg']
        if baseline is not None:
            print(json.dumps({'type':'uart_tx','text':'delta='+str(weight-baseline)+'\\n','ts':0}),flush=True)
    if e['type'] == 'sync':
        baseline = weight
        print(json.dumps({'type':'uart_tx','text':'baseline='+str(baseline)+'\\n','ts':0}),flush=True)
''', encoding="utf-8")
    app = create_app(ROOT, lambda *a, **kw: ScriptProgram([sys.executable, "-u", str(script)]), warm_pool=False)
    clock = [100.0]
    app.state.runner._monotonic = lambda: clock[0]
    incoming = []
    original = app.state.runner.send
    async def record(event):
        incoming.append(event)
        return await original(event)
    app.state.runner.send = record
    sock = socket.socket()
    sock.bind(("127.0.0.1", 0))
    base = f"http://127.0.0.1:{sock.getsockname()[1]}"
    server = uvicorn.Server(uvicorn.Config(app, log_level="critical", lifespan="on", timeout_graceful_shutdown=2))
    thread = threading.Thread(target=lambda: asyncio.run(server.serve(sockets=[sock])), daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 10
        while not server.started and thread.is_alive() and time.monotonic() < deadline:
            time.sleep(0.02)
        assert server.started
        yield base, clock, incoming
    finally:
        server.should_exit = True
        thread.join(15)
        sock.close()
        assert not thread.is_alive()


CHROME = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Google/Chrome/Application/chrome.exe"


@pytest.mark.skipif(not CHROME.is_file(), reason="Chrome headless chưa cài")
def test_new_page_and_reload_show_cached_values_without_retaring(tmp_path):
    async def scenario(base, clock, incoming, profile):
        ws_url = base.replace("http:", "ws:") + "/ws"
        async with websockets.connect(ws_url) as seed:
            await seed.recv()
            for event in ({"type": "weight", "ch": 0, "mg": 1199000},
                          {"type": "rtc", "time": "2026-01-01T07:59:55"}):
                await seed.send(json.dumps(event))
                assert json.loads(await seed.recv())["type"] == "input_state"
        clock[0] = 107.0
        port, browser_ws = None, None
        deadline = time.monotonic() + 15
        active = profile / "DevToolsActivePort"
        while time.monotonic() < deadline:
            if active.is_file():
                try:
                    port = active.read_text(encoding="utf-8").splitlines()[0]
                    async with httpx.AsyncClient() as http:
                        targets = (await http.get(f"http://127.0.0.1:{port}/json")).json()
                    browser_ws = next(t["webSocketDebuggerUrl"] for t in targets if t["type"] == "page")
                    break
                except (OSError, httpx.HTTPError, StopIteration, IndexError):
                    pass
            await asyncio.sleep(0.05)
        assert browser_ws
        async with websockets.connect(browser_ws, max_size=None) as cdp:
            sequence = 0
            async def command(method, **params):
                nonlocal sequence
                sequence += 1
                await cdp.send(json.dumps({"id": sequence, "method": method, "params": params}))
                while True:
                    message = json.loads(await cdp.recv())
                    if message.get("id") == sequence:
                        assert "error" not in message, message
                        return message.get("result", {})
            async def js(expression):
                result = await command("Runtime.evaluate", expression=expression, awaitPromise=True, returnByValue=True)
                assert "exceptionDetails" not in result, result
                return result["result"].get("value")
            async def wait_for(expression):
                deadline = time.monotonic() + 20
                while time.monotonic() < deadline:
                    if await js(expression):
                        return
                    await asyncio.sleep(0.05)
                raise AssertionError(expression)
            await command("Page.enable")
            await command("Page.navigate", url=base + "/")
            await wait_for("document.querySelector('#hx711-input-0')?.value === '1199.0'")
            assert await js("document.querySelector('#ds3231-clock').dataset.rtcTime") == "2026-01-01T08:00:02"
            # Opening a new page must not send its default 0 back to bridge.
            assert len(incoming) == 2, incoming
            clock[0] = 110.0
            await command("Page.reload", ignoreCache=True)
            await wait_for("document.querySelector('#hx711-input-0')?.value === '1199.0' && document.querySelector('#ds3231-clock').dataset.rtcTime === '2026-01-01T08:00:05'")
            assert len(incoming) == 2, incoming
            # The user explicitly clears the scale before starting a new firmware.
            await js("(() => {const x=document.querySelector('#hx711-input-0');x.value='0';x.dispatchEvent(new Event('change'));})()")
            await wait_for("document.querySelector('#hx711-input-0').value === '0.0'")
            deadline = time.monotonic() + 5
            while not any(e.get("type") == "weight" and e.get("mg") == 0 for e in incoming):
                assert time.monotonic() < deadline
                await asyncio.sleep(0.01)
            async with websockets.connect(ws_url) as observer, httpx.AsyncClient(base_url=base, timeout=30) as http:
                assert json.loads(await observer.recv())["input_state"]["weight"]["0"] == 0
                assert (await http.post("/api/run", json={"code": "mock"})).json()["ok"]
                async def uart(text):
                    while True:
                        event = json.loads(await observer.recv())
                        if event.get("type") == "uart_tx" and text in event.get("text", ""):
                            return
                await asyncio.wait_for(uart("baseline=0"), 5)
                await js("(() => {const x=document.querySelector('#hx711-input-0');x.value='120';x.dispatchEvent(new Event('change'));})()")
                await asyncio.wait_for(uart("delta=120000"), 5)
                count_before_reload = len(incoming)
                await command("Page.reload", ignoreCache=True)
                await wait_for("document.querySelector('#hx711-input-0')?.value === '120.0'")
                assert len(incoming) == count_before_reload, incoming
                # A remote tab updates this already-open page, including values
                # outside the slider's 0..5000 g range and negative weights.
                await observer.send(json.dumps({"type": "weight", "ch": 0, "mg": -125500}))
                await wait_for("document.querySelector('#hx711-input-0').value === '-125.5'")
                await observer.send(json.dumps({"type": "weight", "ch": 1, "mg": 50000000}))
                await wait_for("document.querySelector('#hx711-input-1').value === '50000.0'")

    with shared_server(tmp_path) as (base, clock, incoming):
        profile = tmp_path / "chrome-profile"
        tree = ProcessTree(require_job=os.name == "nt")
        browser = subprocess.Popen([str(CHROME), "--headless=new", "--no-first-run", "--disable-gpu",
                                    "--remote-debugging-port=0", f"--user-data-dir={profile}", "about:blank"],
                                   stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **spawn_options())
        try:
            tree.attach(browser.pid)
            asyncio.run(scenario(base, clock, incoming, profile))
        finally:
            stop_sync(browser, tree, grace=0)

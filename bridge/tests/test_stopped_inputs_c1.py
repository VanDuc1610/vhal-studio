"""Offline edits belong to the upcoming Run, not the previous wiring."""
from bridge.projects import slot_limit
import asyncio
import copy
import sys

from fastapi.testclient import TestClient
import pytest

from bridge import server
from bridge.runner import Runner
from bridge.tests.conftest import install_manifest
from bridge.tests.test_phase_f1 import WIRING, seed
from bridge.tests.test_server import ScriptProgram, receive_until


@pytest.mark.parametrize("event,field,index", [
    ({"type": "btn", "id": 0, "state": 1}, "buttons", 0),
    ({"type": "adc", "ch": 1, "val": 2048}, "adcs", 1),
    ({"type": "weight", "ch": 0, "mg": 120000}, "weight", "0"),
    ({"type": "temp", "val": -5000}, "temp_mc", None),
    ({"type": "dht", "temp": 30500, "hum": 65000}, "dht", None),
    ({"type": "distance", "mm": 150}, "distance", None),
    ({"type": "rtc", "time": "2026-12-31T23:59:59"}, "rtc", None),
])
def test_offline_edit_survives_board_change_only_for_edited_slot(event, field, index, mock_script):
    async def scenario():
        queue = asyncio.Queue()
        clock = [100.0]
        runner = Runner(queue.put, monotonic=lambda: clock[0])
        try:
            await runner.configure_inputs("nucleo_f446re", WIRING)
            await runner.start(mock_script)
            await seed(runner)  # These belong to the old running firmware.
            await runner.stop()
            await runner.send(event)
            expected = runner.input_state()[field]
            clock[0] = 103
            await runner.configure_inputs("nucleo_l476rg", {})
            state = runner.input_state()
            if index is not None:
                assert state[field][index] == expected[index]
            elif field == "rtc":
                assert state[field] == "2027-01-01T00:00:02"
            else:
                assert state[field] == expected
            for name in ("temp_mc", "dht", "distance", "rtc"):
                if name != field:
                    assert state[name] is None
            if field != "weight":
                assert state["weight"] == {"0": 0, "1": 0}
            # A successful Run consumes the exception. Stop alone must not
            # reclassify the old values as edits for another configuration.
            await runner.start(mock_script)
            await runner.stop()
            await runner.configure_inputs("nucleo_f411re", {})
            assert runner.input_state() == {"buttons": [0] * slot_limit("buttons"), "adcs": [0] * slot_limit("adc"),
                "temp_mc": None, "dht": None, "distance": None, "rtc": None, "joysticks": {},
                "bme280": {}, "bh1750": {}, "ads1115": {}, "ina219": {}, "ds18b20": [], "mcp3008": {},
                "weight": {"0": 0, "1": 0}}
        finally:
            await runner.stop()
    asyncio.run(scenario())


@pytest.mark.parametrize("change_board", [False, True])
def test_ws_offline_dht_distance_replay_and_running_weight_is_cleared(tmp_path, mock_script, monkeypatch, change_board):
    install_manifest(tmp_path)
    changed = copy.deepcopy(WIRING)
    changed.update(hx711=[WIRING["hx711"][1]], dht={"pin": "PC11", "type": "DHT22"}, hcsr04=None)
    plans = [WIRING, changed, WIRING]
    monkeypatch.setattr(server, "prepare", lambda *a, **kw: {"wiring": plans.pop(0)})
    app = server.create_app(tmp_path, lambda *a, **kw: ScriptProgram(mock_script), warm_pool=False)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        ws.receive_json()
        assert http.post("/api/run", json={"board": "nucleo_f446re", "code": "old"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json({"type": "weight", "ch": 0, "mg": 500000})
        receive_until(ws, lambda e: e["type"] == "input_state")
        assert http.post("/api/stop").json()["ok"]
        receive_until(ws, lambda e: e.get("state") == "stopped")
        dht = {"type": "dht", "temp": 30500, "hum": 65000}
        distance = {"type": "distance", "mm": 150}
        ws.send_json(dht)
        ws.send_json(distance)
        # RTC acknowledgement is a WS ordering barrier for offline input.
        ws.send_json({"type": "rtc", "time": "2026-01-01T00:00:00"})
        receive_until(ws, lambda e: e["type"] == "input_state")
        target = "nucleo_f411re" if change_board else "nucleo_f446re"
        assert http.post("/api/run", json={"board": target, "code": "new"}).json()["ok"]
        state = receive_until(ws, lambda e: e["type"] == "input_state")
        assert state["dht"] == dht and state["distance"] == distance
        assert state["weight"] == {"0": 0, "1": 0}
        receive_until(ws, lambda e: e["type"] == "ready")
        ws.send_json({"type": "uart_rx", "text": "barrier"})
        replay = []
        while True:
            e = ws.receive_json()
            if e["type"] == "echo":
                if e["event"]["type"] == "uart_rx":
                    break
                replay.append(e["event"])
        assert dht in replay and distance in replay
        assert not any(e["type"] == "weight" for e in replay)
        assert http.post("/api/stop").json()["ok"]
        assert http.post("/api/run", json={"board": "nucleo_l476rg", "code": "third"}).json()["ok"]
        assert app.state.runner.dht is app.state.runner.distance is None


def test_failed_spawn_and_invalid_input_do_not_consume_or_refresh_offline_edit(mock_script):
    async def scenario():
        runner = Runner(asyncio.Queue().put)
        try:
            await runner.configure_inputs("nucleo_f446re", WIRING)
            await runner.send({"type": "dht", "temp": 30500, "hum": 65000})
            with pytest.raises(OSError):
                await runner.start(["nonexistent-c1-firmware"])
            await runner.configure_inputs("nucleo_f411re", {})
            assert runner.dht["temp"] == 30500
            await runner.start(mock_script)
            await runner.stop()
            assert not await runner.send({"type": "dht", "temp": True, "hum": 65000})
            await runner.configure_inputs("nucleo_l476rg", {})
            assert runner.dht is None
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_edit_after_natural_exit_is_for_next_run(mock_script):
    async def scenario():
        runner = Runner(asyncio.Queue().put)
        try:
            await runner.configure_inputs("nucleo_f446re", WIRING)
            await runner.start([sys.executable, "-c", "pass"])
            await runner.process.wait()
            await runner._monitor
            await runner.send({"type": "distance", "mm": 150})
            await runner.configure_inputs("nucleo_f411re", {})
            assert runner.distance == {"type": "distance", "mm": 150}
        finally:
            await runner.stop()
    asyncio.run(scenario())

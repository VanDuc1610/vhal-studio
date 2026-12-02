"""U1 bridge transport; runtime-only cases wait for the parallel U1 runtime."""
import asyncio
import json

import pytest
from fastapi.testclient import TestClient

from bridge import projects, server


ENDPOINTS = ("code_pins", "pin_defines")
RUNTIME_U1 = hasattr(projects.runtime(), "code_pins")


@pytest.fixture
def http():
    with TestClient(server.create_app(warm_pool=False)) as client:
        yield client


@pytest.fixture
def files():
    return {
        "main.ino": "#define PIR_PIN 4\nvoid setup(){}\nvoid loop(){}\n",
        "vhal.json": json.dumps({"board": "esp32_arduino", "wiring": "default"}),
    }


@pytest.fixture
def multi_files(files):
    return {
        "system.json": json.dumps({"schema_version": 1, "nodes": [
            {"id": "sensor", "dir": "sensor"},
            {"id": "control", "dir": "control"}], "links": []}),
        **{"sensor/" + p: c for p, c in files.items()},
        **{"control/" + p: c.replace("PIR_PIN 4", "PIR_PIN 13") for p, c in files.items()},
    }


@pytest.fixture
def pin_policy(monkeypatch):
    calls = []
    responses = {
        "code_pins": {"constants": [{"name": "PIR_PIN", "pin": "GPIO4",
            "file": "main.ino", "line": 1, "guess": {"type": "pir", "role": "out"}}],
            "unresolved": []},
        "pin_defines": {"style": "arduino", "lines": ["#define PIR_PIN 4"],
            "snippet": "#define PIR_PIN 4\n"},
    }

    def record(operation, files, node, style=None):
        # Runtime policy must never execute on the HTTP event loop.
        with pytest.raises(RuntimeError):
            asyncio.get_running_loop()
        calls.append((operation, files, node, style))
        return responses[operation]

    monkeypatch.setattr(projects.runtime(), "code_pins",
        lambda files, node: record("code_pins", files, node), raising=False)
    monkeypatch.setattr(projects.runtime(), "pin_defines",
        lambda files, node, style=None: record("pin_defines", files, node, style), raising=False)
    return calls, responses


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("as_list", [False, True])
def test_response_and_default_node(http, files, pin_policy, endpoint, as_list):
    calls, responses = pin_policy
    source = [{"path": p, "content": c} for p, c in files.items()] if as_list else files
    response = http.post("/api/project/" + endpoint, json={"files": source})
    assert response.status_code == 200
    assert response.json() == responses[endpoint]
    assert calls == [(endpoint, files, "main", None)]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("node", [None, "sensor", "control"])
def test_multi_board_node_and_complete_project(http, multi_files, pin_policy, endpoint, node):
    payload = {"files": multi_files}
    if node is not None:
        payload["node"] = node
    response = http.post("/api/project/" + endpoint, json=payload)
    assert response.status_code == 200, response.text
    # Keep prefixes/system.json: runtime owns extracting the requested board.
    assert pin_policy[0] == [(endpoint, multi_files, node or "sensor", None)]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("multi", [False, True])
def test_unknown_node_is_404(http, files, multi_files, pin_policy, endpoint, multi):
    response = http.post("/api/project/" + endpoint,
        json={"files": multi_files if multi else files, "node": "missing"})
    assert response.status_code == 404
    assert response.json() == {"ok": False, "error": "Node không tồn tại trong dự án: missing"}
    assert not pin_policy[0]


@pytest.mark.parametrize("style", ["arduino", "idf", "hal", None])
def test_style_forwarding(http, files, pin_policy, style):
    response = http.post("/api/project/pin_defines", json={"files": files, "style": style})
    assert response.status_code == 200
    assert pin_policy[0][0] == ("pin_defines", files, "main", style)


@pytest.mark.parametrize("style", ["bad", "", "HAL", 1, [], {}])
def test_invalid_style_is_422(http, files, pin_policy, style):
    response = http.post("/api/project/pin_defines", json={"files": files, "style": style})
    assert response.status_code == 422
    assert "style phải là" in response.json()["error"]
    assert not pin_policy[0]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("node", ["", " ", 5, [], {}])
def test_invalid_node_is_4xx(http, files, pin_policy, endpoint, node):
    response = http.post("/api/project/" + endpoint, json={"files": files, "node": node})
    assert response.status_code == 400
    assert "node phải là" in response.json()["error"]
    assert not pin_policy[0]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("source", [None, "bad", 7, [{"path": "main.ino"}], {"main.ino": 4}])
def test_bad_files_are_4xx(http, pin_policy, endpoint, source):
    response = http.post("/api/project/" + endpoint, json={"files": source})
    assert response.status_code == 400
    assert response.json()["ok"] is False
    assert not pin_policy[0]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_missing_files_are_4xx(http, pin_policy, endpoint):
    response = http.post("/api/project/" + endpoint, json={})
    assert response.status_code == 400
    assert response.json()["ok"] is False
    assert not pin_policy[0]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_broken_system_is_400(http, multi_files, pin_policy, endpoint):
    multi_files["system.json"] = "{"
    response = http.post("/api/project/" + endpoint, json={"files": multi_files})
    assert response.status_code == 400
    assert "Dự án không hợp lệ" in response.json()["error"]
    assert not pin_policy[0]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
@pytest.mark.parametrize("error_type", [ValueError, projects.runtime().ProjectError])
def test_runtime_errors_are_vietnamese_4xx(http, files, monkeypatch, endpoint, error_type):
    def fail(*args, **kwargs):
        raise error_type("invalid pin")
    monkeypatch.setattr(projects.runtime(), endpoint, fail, raising=False)
    response = http.post("/api/project/" + endpoint, json={"files": files})
    assert response.status_code == 400
    assert response.json()["ok"] is False
    assert "Không" in response.json()["error"]
    assert "invalid pin" in response.json()["error"]


@pytest.mark.parametrize("endpoint", ENDPOINTS)
def test_missing_runtime_is_4xx(http, files, monkeypatch, endpoint):
    monkeypatch.delattr(projects.runtime(), endpoint, raising=False)
    response = http.post("/api/project/" + endpoint, json={"files": files})
    assert response.status_code == 400
    assert "Runtime U1 chưa có" in response.json()["error"]


@pytest.mark.parametrize("enriched", [False, True])
def test_parts_passthrough(http, monkeypatch, enriched):
    part = {"type": "pir", "name": "Cảm biến chuyển động — PIR", "category": "sensor"}
    if enriched:
        part.update(group="sense", tags=["chuyển động", "motion"], popular=True)
    catalogue = {"version": 1, "parts": [part]}
    monkeypatch.setattr(projects.runtime(), "parts", lambda: catalogue)
    response = http.get("/api/parts")
    assert response.status_code == 200
    assert response.json() == catalogue
    assert ("group" in response.json()["parts"][0]) == enriched


@pytest.mark.skipif(not RUNTIME_U1, reason="runtime U1 chưa có")
def test_real_parts_metadata(http):
    response = http.get("/api/parts")
    assert response.status_code == 200
    parts = response.json()["parts"]
    assert parts
    for part in parts:
        assert part["group"] in {"board", "sense", "input", "display", "actuator", "comm", "material", "visual"}
        assert isinstance(part["tags"], list)
        assert isinstance(part["popular"], bool)


@pytest.mark.skipif(not RUNTIME_U1, reason="runtime U1 chưa có")
def test_real_arduino_pir(http, files):
    response = http.post("/api/project/code_pins", json={"files": files})
    assert response.status_code == 200, response.text
    constant = response.json()["constants"][0]
    assert constant["pin"] == "GPIO4"
    assert constant["guess"]["type"] == "pir"


@pytest.mark.skipif(not RUNTIME_U1, reason="runtime U1 chưa có")
def test_real_hal_led(http):
    files = {
        "main.c": '#include "stm32f4xx_hal.h"\n#define LED_Pin GPIO_PIN_5\n'
            '#define LED_GPIO_Port GPIOA\nint main(void){HAL_Init();while(1){}}\n',
        "vhal.json": json.dumps({"board": "nucleo_f446re", "wiring": "default"}),
    }
    response = http.post("/api/project/code_pins", json={"files": files})
    assert response.status_code == 200, response.text
    led = next(c for c in response.json()["constants"] if c["name"] in ("LED", "LED_Pin"))
    assert led["pin"] == "PA5"


@pytest.mark.skipif(not hasattr(projects.runtime(), "pin_defines"), reason="runtime U1 chưa có")
@pytest.mark.parametrize("style", ["arduino", "idf", "hal"])
def test_real_pin_defines(http, files, style):
    if style == "hal":
        files = {
            "main.c": "int main(void){}\n",
            "vhal.json": json.dumps({"board": "nucleo_f446re", "wiring": "default"}),
        }
    response = http.post("/api/project/pin_defines", json={"files": files, "style": style})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["style"] == style
    assert isinstance(result["lines"], list)
    assert result["lines"]
    assert all(isinstance(line, str) for line in result["lines"])
    assert isinstance(result["snippet"], str)


@pytest.mark.skipif(not RUNTIME_U1, reason="runtime U1 chưa có")
def test_real_multi_board_pins(http, multi_files):
    default = http.post("/api/project/code_pins", json={"files": multi_files})
    selected = http.post("/api/project/code_pins", json={"files": multi_files, "node": "control"})
    assert default.status_code == selected.status_code == 200
    assert default.json()["constants"][0]["pin"] == "GPIO4"
    assert selected.json()["constants"][0]["pin"] == "GPIO13"

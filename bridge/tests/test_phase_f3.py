"""Scene v2 remains runtime policy and never changes executable behavior."""

import copy
import json
import struct

from fastapi.testclient import TestClient
import pytest

from bridge import grade, projects, server
from bridge.tests.test_server import receive_until


F3 = pytest.mark.skipif(
    getattr(projects.runtime(), "SCENE_VERSION", 1) < 2,
    reason="runtime F3 chưa có",
)

SOURCE = '''#include "vhal.h"
int main(void) {
    vhal_init();
    vhal_gpio_write(0, 1);
    printf("F3 scene transparent\\n");
    for (;;) vhal_delay_ms(10);
}
'''
SCENE = {
    "schema_version": 2,
    "board": {"pos": [0, 0, 0], "rot": 0,
              "attach": {"object": "o1", "mount": "mount_board"}},
    "objects": [{"id": "o1", "model": "feeder", "name": "Máy cho ăn",
                 "pos": [0, 0], "rot": 0,
                 "anim": {"pivot_door": {"follow": {
                     "inst": "servo1", "map": [[1000, 0], [2000, -90]],
                 }}}}],
    "instances": [{"id": "servo1", "type": "servo", "slot": "servo.0",
                   "pos": [0, 0, 0], "rot": 0,
                   "attach": {"object": "o1", "mount": "mount_servo"}}],
    "wires": [], "view": {},
}
SCENARIO = {"version": 1, "tests": [{"name": "scene transparent", "steps": [
    {"expect": {"all": [{"gpio": 0, "is": 1},
                         {"uart": "F3 scene transparent"}]}, "within": 20},
    {"hold": {"gpio": 0, "is": 1}, "for": 20},
]}]}


def scene_cases():
    cases = [pytest.param(json.dumps(SCENE, ensure_ascii=False), True, id="valid")]
    for name, edit in (
        ("objects-type", lambda s: s.update(objects={})),
        ("attach-target", lambda s: s["board"]["attach"].update(object="missing")),
        ("anim-map", lambda s: s["objects"][0]["anim"]["pivot_door"]["follow"].update(
            map=[[2000, 0], [1000, -90]])),
    ):
        scene = copy.deepcopy(SCENE)
        edit(scene)
        cases.append(pytest.param(json.dumps(scene), False, id=name))
    cases.append(pytest.param('{"schema_version":2,"objects":[', False, id="broken-json"))
    return cases


def files_with_scene(scene=None):
    files = [{"path": "main.c", "content": SOURCE}]
    if scene is not None:
        files.append({"path": "scene.json", "content": scene})
    return files


@F3
@pytest.mark.parametrize("scene,valid", scene_cases())
def test_analyze_forwards_runtime_scene_v2(scene, valid):
    files = files_with_scene(scene)
    expected = projects.runtime().analyze(files)["scene"]
    assert expected["ok"] is valid
    assert isinstance(expected["warnings"], list)
    if not valid:
        assert expected["warnings"]
    with TestClient(server.create_app(warm_pool=False)) as client:
        response = client.post("/api/project/analyze", json={"board": "generic", "files": files})
    assert response.status_code == 200
    assert response.json()["ok"], response.json()
    assert response.json()["analysis"]["scene"] == expected


def run_and_observe(client, files):
    with client.websocket_connect("/ws") as ws:
        result = client.post("/api/run", json={"board": "generic", "files": files}).json()
        assert result["ok"], result
        receive_until(ws, lambda event: event["type"] == "ready")
        uart, gpio = "", None
        for _ in range(50):
            event = ws.receive_json()
            if event["type"] == "uart_tx":
                uart += event["text"]
            if event["type"] == "gpio" and event["pin"] == 0:
                gpio = event["val"]
            if gpio == 1 and "F3 scene transparent" in uart:
                break
        assert gpio == 1 and "F3 scene transparent" in uart
        assert client.post("/api/stop").json() == {"ok": True}
    return gpio, uart


@pytest.fixture(scope="module")
def baseline():
    with TestClient(server.create_app(warm_pool=False)) as client:
        observed = run_and_observe(client, files_with_scene())
    report = grade.grade_code(files=files_with_scene(), scenario=SCENARIO)
    assert report["ok"] and report["score"] == report["max_score"] == 1, report
    return observed, report


@F3
@pytest.mark.parametrize("scene,valid", scene_cases())
def test_scene_v2_does_not_change_real_run_or_grade(scene, valid, baseline):
    files = files_with_scene(scene)
    observed, expected = baseline
    with TestClient(server.create_app(warm_pool=False)) as client:
        assert run_and_observe(client, files) == observed
    report = grade.grade_code(files=files, scenario=SCENARIO)
    assert report["ok"] and report["score"] == expected["score"], report
    assert report["max_score"] == expected["max_score"]
    assert report["tests"] == expected["tests"]


def test_static_glb_preserves_binary_and_mime(tmp_path):
    models = tmp_path / "web-ui" / "models"
    models.mkdir(parents=True)
    document = json.dumps({"asset": {"version": "2.0"},
                           "buffers": [{"byteLength": 256}]}).encode("utf-8")
    document += b" " * (-len(document) % 4)
    binary = bytes(range(256))
    chunks = (struct.pack("<I4s", len(document), b"JSON") + document
              + struct.pack("<I4s", len(binary), b"BIN\x00") + binary)
    content = struct.pack("<4sII", b"glTF", 2, 12 + len(chunks)) + chunks
    (models / "feeder.glb").write_bytes(content)

    with TestClient(server.create_app(tmp_path, warm_pool=False)) as client:
        response = client.get("/models/feeder.glb")
    assert response.status_code == 200
    assert response.content == content
    assert int(response.headers["content-length"]) == len(content)
    mime = response.headers["content-type"].split(";", 1)[0].strip()
    assert mime in {"model/gltf-binary", "application/octet-stream"}
    print(f"F3 GLB MIME: {mime}; bytes={len(content)}")

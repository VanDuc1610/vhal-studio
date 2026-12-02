"""Schema 3 is runtime policy; even broken scenes cannot change execution."""

import copy
import json

from fastapi.testclient import TestClient
import pytest

from bridge import grade, projects, server
from bridge.tests.test_server import receive_until


pytestmark = pytest.mark.skipif(
    getattr(projects.runtime(), "SCENE_VERSION", 1) < 3,
    reason="runtime F4 chưa có",
)

SOURCE = '''#include "vhal.h"
int main(void) {
    vhal_init();
    vhal_gpio_write(0, 1);
    vhal_uart_print("F4 scene transparent\\n");
    for (;;) vhal_delay_ms(10);
}
'''
SCENARIO = {"version": 1, "tests": [{"name": "scene transparent", "steps": [
    {"expect": {"all": [{"gpio": 0, "is": 1},
                         {"uart": "F4 scene transparent"}]}, "within": 20},
    {"hold": {"gpio": 0, "is": 1}, "for": 20},
]}]}


def surface(parent="base"):
    return {"object": parent, "at": [0, 5, 0], "normal": [0, 1, 0], "spin": 90}


SCENE = {
    "schema_version": 3,
    "board": {"pos": [0, 0, 0], "rot": 0, "attach": surface()},
    "objects": [
        {"id": "base", "name": "Đế fomex", "pos": [0, 0], "rot": 0,
         "prim": {"type": "panel", "size": [250, 180], "thick": 5,
                  "material": "foam", "color": "#ffffff"}},
        {"id": "wall", "tilt": 90, "attach": surface(),
         "prim": {"type": "panel", "size": [250, 80], "thick": 5,
                  "material": "acrylic"}},
        {"id": "arm", "attach": {"inst": "sv", "mount": "horn"},
         "prim": {"type": "bar", "size": [150, 15], "thick": 3,
                  "material": "plastic"}},
        {"id": "block", "attach": surface("wall"),
         "prim": {"type": "block", "size": [50, 50, 50], "material": "mdf"}},
        {"id": "visual", "attach": surface(),
         "prim": {"type": "visual", "ref": "breadboard_830",
                  "size": [165, 10, 55], "label": "Breadboard"}},
        {"id": "unknown", "prim": {"type": "visual", "ref": "xyz_unknown"}},
        {"id": "model", "model": "feeder", "attach": surface()},
    ],
    "instances": [
        {"id": "sv", "type": "servo", "slot": "servo.0", "attach": surface()},
        {"id": "led", "type": "led", "slot": "leds.0", "attach": surface("wall")},
    ],
    "wires": [], "view": {},
}


def scene_cases():
    cases = [pytest.param(json.dumps(SCENE, ensure_ascii=False), True, id="valid-all-features")]
    for name, edit in (
        ("model-and-prim", lambda s: s["objects"][0].update(model="feeder")),
        ("no-model-or-prim", lambda s: s["objects"][0].pop("prim")),
        ("prim-type", lambda s: s["objects"][0]["prim"].update(type="sphere")),
        ("panel-size-length", lambda s: s["objects"][0]["prim"].update(size=[250])),
        ("panel-size-range", lambda s: s["objects"][0]["prim"].update(size=[1001, 180])),
        ("panel-thick", lambda s: s["objects"][0]["prim"].update(thick=21)),
        ("block-size-length", lambda s: s["objects"][3]["prim"].update(size=[50, 50])),
        ("block-size-range", lambda s: s["objects"][3]["prim"].update(size=[1, 50, 50])),
        ("bar-thick", lambda s: s["objects"][2]["prim"].update(thick=0)),
        ("material", lambda s: s["objects"][0]["prim"].update(material="gold")),
        ("color", lambda s: s["objects"][0]["prim"].update(color="white")),
        ("visual-ref", lambda s: s["objects"][4]["prim"].update(ref="Bread Board")),
        ("visual-size-length", lambda s: s["objects"][4]["prim"].update(size=[165, 10])),
        ("visual-size-range", lambda s: s["objects"][4]["prim"].update(size=[0, 10, 55])),
        ("visual-label", lambda s: s["objects"][4]["prim"].update(label="x" * 41)),
        ("tilt", lambda s: s["objects"][1].update(tilt="đứng")),
        ("surface-at", lambda s: s["board"]["attach"].update(at=[0, 5])),
        ("surface-normal-length", lambda s: s["board"]["attach"].update(normal=[0, 1])),
        ("surface-normal-unit", lambda s: s["board"]["attach"].update(normal=[0, 2, 0])),
        ("surface-spin", lambda s: s["board"]["attach"].update(spin="90")),
        ("surface-mount-and-at", lambda s: s["board"]["attach"].update(mount="mount_board")),
        ("surface-missing-parent", lambda s: s["board"]["attach"].update(object="missing")),
        ("horn-missing-servo", lambda s: s["objects"][2]["attach"].update(inst="missing")),
        ("horn-not-servo", lambda s: s["objects"][2]["attach"].update(inst="led")),
        ("horn-board", lambda s: s["board"].update(attach={"inst": "sv", "mount": "horn"})),
        ("horn-instance", lambda s: s["instances"][1].update(attach={"inst": "sv", "mount": "horn"})),
        ("object-cycle", lambda s: s["objects"][0].update(attach=surface("wall"))),
        ("servo-cycle", lambda s: s["instances"][0].update(attach=surface("arm"))),
    ):
        scene = copy.deepcopy(SCENE)
        edit(scene)
        cases.append(pytest.param(json.dumps(scene, ensure_ascii=False), False, id=name))
    for count, valid in ((9, True), (10, False)):
        scene = {"schema_version": 3, "objects": [
            {"id": f"d{i}", "prim": {"type": "block"},
             **({"attach": surface(f"d{i - 1}")} if i else {})}
            for i in range(count)
        ]}
        cases.append(pytest.param(json.dumps(scene), valid, id=f"depth-{count - 1}"))
    for count, valid in ((200, True), (201, False)):
        scene = {"schema_version": 3, "objects": [
            {"id": f"p{i}", "prim": {"type": "panel"}} for i in range(count)
        ]}
        cases.append(pytest.param(json.dumps(scene), valid, id=f"objects-{count}"))
    cases.append(pytest.param('{"schema_version":3,"objects":[', False, id="broken-json"))
    return cases


def files_with_scene(scene=None):
    files = [{"path": "main.c", "content": SOURCE}]
    if scene is not None:
        files.append({"path": "scene.json", "content": scene})
    return files


@pytest.mark.parametrize("scene,valid", scene_cases())
def test_analyze_forwards_runtime_scene_v3(scene, valid):
    files = files_with_scene(scene)
    expected = projects.runtime().analyze(files)["scene"]
    assert expected["ok"] is valid, expected
    assert isinstance(expected["warnings"], list)
    if not valid:
        assert expected["warnings"]
    with TestClient(server.create_app(warm_pool=False)) as client:
        response = client.post("/api/project/analyze", json={"board": "generic", "files": files})
    assert response.status_code == 200
    body = response.json()
    assert body["ok"], body
    assert body["analysis"]["scene"] == expected


def run_and_observe(client, files):
    with client.websocket_connect("/ws") as ws:
        try:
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
                if gpio == 1 and "F4 scene transparent\n" in uart:
                    break
            assert gpio == 1 and "F4 scene transparent\n" in uart
            return gpio, uart
        finally:
            assert client.post("/api/stop").json() == {"ok": True}


@pytest.fixture(scope="module")
def baseline():
    with TestClient(server.create_app(warm_pool=False)) as client:
        observed = run_and_observe(client, files_with_scene())
    report = grade.grade_code(files=files_with_scene(), scenario=SCENARIO)
    assert report["ok"] and report["score"] == report["max_score"] == 1, report
    return observed, report


@pytest.mark.parametrize("scene,valid", scene_cases())
def test_scene_v3_does_not_change_real_run_or_grade(scene, valid, baseline):
    files = files_with_scene(scene)
    observed, expected = baseline
    with TestClient(server.create_app(warm_pool=False)) as client:
        assert run_and_observe(client, files) == observed
    report = grade.grade_code(files=files, scenario=SCENARIO)
    assert report["ok"] and report["score"] == expected["score"], report
    assert report["max_score"] == expected["max_score"]
    assert report["tests"] == expected["tests"]

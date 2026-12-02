"""F2 transport contracts: board geometry and locally served ES modules."""

import mimetypes
import json

from fastapi.testclient import TestClient

from bridge.boards import load_manifest
from bridge.server import create_app
from bridge.tests.conftest import install_manifest


def test_boards_forward_nested_layout_without_filtering(tmp_path):
    install_manifest(tmp_path)
    manifest = load_manifest(tmp_path)
    layout = {
        "size": [70.0, 82.5], "thickness": 1.6, "color": "#ffffff",
        "headers": [{"name": "CN7", "origin": [3.0, 10.0],
                     "rows": 2, "cols": 2, "pitch": 2.54,
                     "pins": ["PA5", "GND", "NC", None]}],
        "parts": [{"name": "LD2", "pos": [40, 30], "size": [2, 1.2],
                   "pin": "PA5", "label": "đèn trên board"}],
    }
    profile = next(b for b in manifest["boards"] if b["id"] == "nucleo_f446re")
    profile["layout"] = layout
    path = tmp_path / "c-runtime" / "boards" / "boards.json"
    path.write_text(json.dumps(manifest, ensure_ascii=False), encoding="utf-8")

    with TestClient(create_app(tmp_path, warm_pool=False)) as client:
        response = client.get("/api/boards")
    assert response.status_code == 200
    boards = {board["id"]: board for board in response.json()}
    assert boards["nucleo_f446re"]["layout"] == layout
    assert "layout" not in boards["generic"]


def test_boards_preserve_manifest_layout(tmp_path):
    install_manifest(tmp_path)
    profiles = load_manifest(tmp_path)["boards"]
    expected = {board["id"]: board for board in profiles}
    assert "layout" not in expected["generic"]
    for board_id, board in expected.items():
        if board_id != "generic":
            assert isinstance(board.get("layout"), dict), board_id
            assert board["layout"], board_id

    # The copied runtime manifest keeps this an HTTP transport test without
    # launching an emulator or duplicating runtime's geometry validation.
    with TestClient(create_app(tmp_path, warm_pool=False)) as client:
        response = client.get("/api/boards")
    assert response.status_code == 200
    actual = {board["id"]: board for board in response.json()}
    assert actual.keys() == expected.keys()
    assert "layout" not in actual["generic"]
    for board_id, board in expected.items():
        if board_id != "generic":
            assert actual[board_id]["layout"] == board["layout"]


def test_static_javascript_module_mime(tmp_path, monkeypatch):
    # Reproduce a host MIME registration that must not change the HTTP contract.
    mimetypes.init()
    monkeypatch.setitem(mimetypes.types_map, ".js", "application/javascript")
    web = tmp_path / "web-ui"
    vendor = web / "vendor" / "three"
    vendor.mkdir(parents=True)
    (web / "index.html").write_text(
        '<script type="module" src="/vendor/three/three.module.min.js"></script>',
        encoding="utf-8",
    )
    source = 'export const label = "bàn làm việc 3D";\n'
    (vendor / "three.module.min.js").write_bytes(source.encode("utf-8"))

    with TestClient(create_app(tmp_path, warm_pool=False)) as client:
        assert client.get("/").status_code == 200
        response = client.get("/vendor/three/three.module.min.js")
    assert response.status_code == 200
    assert response.text == source
    assert response.headers["content-type"].split(";", 1)[0].strip() == "text/javascript"

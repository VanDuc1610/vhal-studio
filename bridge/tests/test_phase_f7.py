"""F7 grouped catalog passthrough and empty-workbench HTTP errors."""
import json

from fastapi.testclient import TestClient
import pytest

from bridge import projects, server


@pytest.fixture
def http(monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("A project without a board must not prepare/build/run/grade")

    monkeypatch.setattr(server, "prepare", unexpected)
    monkeypatch.setattr(server, "grade_code", unexpected)
    app = server.create_app(compiler=unexpected, warm_pool=False)
    with TestClient(app) as client:
        # Restore stop before lifespan cleanup; guard it during requests.
        with monkeypatch.context() as guard:
            guard.setattr(app.state.runner, "stop", unexpected)
            yield client


def test_grouped_parts_catalog_is_forwarded_unchanged(http):
    response = http.get("/api/parts")
    assert response.status_code == 200
    catalog = response.json()
    assert catalog == projects.runtime().parts()
    assert catalog["version"] >= 3   # P1 lên 4, P2a lên 5
    assert set(catalog["categories"]) == {"input", "sensor", "display", "actuator", "module"}
    assert catalog["parts"]
    assert all(part["category"] in catalog["categories"] for part in catalog["parts"])


@pytest.mark.parametrize("endpoint", ["run", "grade", "project/analyze", "wiring/check"])
@pytest.mark.parametrize("board", [None, "", "   "])
@pytest.mark.parametrize("source", [
    {"code": "int main(void){return 0;}"},
    {"files": [{"path": "main.c", "content": "int main(void){return 0;}"}]},
])
def test_explicitly_missing_board_returns_clear_4xx(http, endpoint, board, source):
    payload = dict(source, board=board, lab="lab01_blink", wiring={})
    response = http.post(f"/api/{endpoint}", json=payload)
    assert 400 <= response.status_code < 500
    assert "board" in response.text.lower()
    assert "chưa có board" in response.text


@pytest.mark.parametrize("endpoint", ["grade", "project/analyze", "wiring/check"])
def test_omitted_board_without_detection_returns_4xx(http, endpoint):
    payload = {"files": [{"path": "main.c", "content": "int main(void){return 0;}"}],
               "lab": "lab01_blink", "wiring": {}}
    response = http.post(f"/api/{endpoint}", json=payload)
    assert 400 <= response.status_code < 500
    assert "board" in response.text.lower()


def test_empty_workbench_files_return_4xx(http):
    files = [{"path": "scene.json", "content": json.dumps({"schema_version": 3, "objects": []})}]
    response = http.post("/api/project/analyze", json={"files": files})
    assert response.status_code == 400
    assert not response.json()["ok"]
    assert "board" in response.json()["error"]


def test_analysis_still_detects_board_in_existing_project(http):
    files = [{"path": "main.c", "content": '#include "vhal.h"\nint main(void){return 0;}'}]
    response = http.post("/api/project/analyze", json={"files": files})
    assert response.status_code == 200
    assert response.json()["plan"]["board"] == "generic"


def test_legacy_run_default_is_still_generic():
    assert server.RunRequest(code="legacy").board == "generic"

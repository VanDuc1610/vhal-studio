"""M2: ESP32 chip/framework metadata flows through the bridge unchanged."""

import asyncio
import copy
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import compiler, grade, projects, server
from bridge.boards import get_board, load_manifest
from bridge.build_cache import runtime_key
from bridge.emulator import EmulatorBackend, EngineError
from bridge.runner import Runner
from bridge.tests.conftest import install_manifest
from bridge.tests.test_runner import until


# Expected contract values, never a production board registry.
M2 = {
    "esp32s3_arduino": ("esp32s3", "arduino"),
    "esp32s3_idf": ("esp32s3", "idf"),
    "esp32c3_arduino": ("esp32c3", "arduino"),
    "esp32c3_idf": ("esp32c3", "idf"),
}
ESP32 = dict(esp32_arduino=("esp32", "arduino"), esp32_idf=("esp32", "idf"), **M2)
LABS = {"lab01_blink", "lab02_button", "lab03_adc_pwm"}


def test_boards_api_preserves_chip_framework_and_runtime_engines():
    manifest = load_manifest()
    backend = EmulatorBackend()
    engines = backend.engines()
    with TestClient(server.create_app(emulator_backend=backend, warm_pool=False)) as http:
        response = http.get("/api/boards")
    assert response.status_code == 200
    boards = response.json()
    assert boards == [dict(profile, emulator=engines.get(profile["id"]))
                      for profile in manifest["boards"]]
    profiles = {profile["id"]: profile for profile in boards}
    assert len(profiles) == len(boards), "duplicate board id"
    for board, (chip, framework) in ESP32.items():
        profile = profiles[board]
        assert (profile["family"], profile["chip"], profile["framework"]) == ("esp32", chip, framework)
        assert "features" not in profile  # Native retains the existing schema.
        assert backend.validate(board, "native") is None
        info = profile["emulator"]
        assert info is not None and info["emulator"] == "qemu"
        assert isinstance(info["available"], bool)
        assert info["features"] == engines[board]["features"]
        if info["available"]:
            assert backend.validate(board, "emulator") == info
            if "virtual_clock" in info["features"]:
                assert backend.validate(board, "emulator", grading=True) == info
            else:
                with pytest.raises(EngineError, match="(?i)chấm bài"):
                    backend.validate(board, "emulator", grading=True)


@pytest.mark.parametrize("missing_chip", ["esp32s3", "esp32c3"])
def test_per_chip_availability_and_virtual_clock_are_not_promoted(missing_chip):
    # Deliberately asymmetric API responses expose accidental family-wide gating
    # or adding virtual_clock just because the engine is QEMU.
    engines = {board: {"emulator": "qemu", "available": chip != missing_chip,
                       "features": ["gpio"] + (["virtual_clock"] if chip == "esp32s3" else [])}
               for board, (chip, _) in M2.items()}
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: engines))
    with TestClient(server.create_app(emulator_backend=backend, warm_pool=False)) as http:
        boards = {item["id"]: item for item in http.get("/api/boards").json()}
    for board, (chip, _) in M2.items():
        assert boards[board]["emulator"] == engines[board]
        assert backend.validate(board, "native") is None
        if chip == missing_chip:
            with pytest.raises(EngineError, match="không sẵn sàng"):
                backend.validate(board, "emulator")
        elif "virtual_clock" in engines[board]["features"]:
            assert backend.validate(board, "emulator", grading=True) == engines[board]
        else:
            assert backend.validate(board, "emulator") == engines[board]
            with pytest.raises(EngineError, match="(?i)chấm bài"):
                backend.validate(board, "emulator", grading=True)


def test_manifest_added_board_with_unrelated_name_uses_profile(tmp_path, monkeypatch):
    install_manifest(tmp_path)
    manifest = load_manifest(tmp_path)
    original = "esp32s3_idf"
    profile = copy.deepcopy(get_board(manifest, original))
    profile.update(id="custom_m2_probe", name="Custom M2", examples_dir="examples/custom_m2")
    manifest["boards"].append(profile)
    (tmp_path / "c-runtime/boards/boards.json").write_text(json.dumps(manifest), encoding="utf-8")
    examples = tmp_path / "c-runtime" / profile["examples_dir"]
    examples.mkdir(parents=True)
    (examples / "probe.c").write_text("void app_main(void) {}", encoding="utf-8")
    info = {"emulator": "qemu", "available": True, "features": ["gpio"]}
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: {profile["id"]: info}))
    with TestClient(server.create_app(tmp_path, emulator_backend=backend, warm_pool=False)) as http:
        boards = http.get("/api/boards").json()
        assert next(item for item in boards if item["id"] == profile["id"]) == dict(profile, emulator=info)
        assert http.get("/api/examples").json() == [
            {"board": profile["id"], "name": "probe.c", "code": "void app_main(void) {}"}]
    assert backend.validate(profile["id"], "emulator") == info
    assert backend.validate(profile["id"], "native") is None
    with pytest.raises(EngineError, match="(?i)chấm bài"):
        backend.validate(profile["id"], "emulator", grading=True)

    # Runtime project policy owns its own manifest. Inject only the bridge's
    # manifest and a resolved plan; do not edit runtime-owned files for the test.
    commands = []
    monkeypatch.setattr(compiler, "load_manifest", lambda root: manifest)
    monkeypatch.setattr(compiler, "find_compiler", lambda: "/tools/gcc")
    monkeypatch.setattr(compiler, "check_toolchain", lambda *args: None)
    def invoke(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(compiler.subprocess, "run", invoke)
    program = compiler.compile_code("void app_main(void) {}", board=profile["id"],
                                    plan=projects.prepare(original, "void app_main(void) {}"), use_cache=False)
    try:
        assert len(commands) == len(profile["sources"]) + 2
        for command in commands[:-1]:
            assert all("-D" + define in command for define in profile["defines"])
    finally:
        program.cleanup()


def lab_case(board, lab):
    _, metadata, _ = grade.load_lab(lab)
    return pytest.param(board, lab, marks=pytest.mark.skipif(
        board not in metadata["solutions"], reason=f"runtime chưa khai báo {board} trong {lab}"))


def labs_pending(board):
    return any(board not in grade.load_lab(lab)[1]["solutions"] for lab in LABS)


@pytest.mark.parametrize("board", [pytest.param(board, marks=pytest.mark.skipif(
    labs_pending(board), reason=f"runtime đang bổ sung lab01–03 cho {board}")) for board in M2])
def test_labs_api_exact_support_and_nonempty_starters(board):
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.get("/api/labs")
    assert response.status_code == 200
    supported = [lab for lab in response.json() if board in lab["boards"]]
    assert {lab["id"] for lab in supported} == LABS
    for lab in supported:
        assert lab["starters"][board].strip()
        directory, metadata, _ = grade.load_lab(lab["id"])
        assert (directory / metadata["solutions"][board]).is_file()


@pytest.fixture
def native_toolchain():
    try:
        compiler.find_compiler()
    except compiler.CompilationError as exc:
        pytest.skip(str(exc))


@pytest.mark.parametrize("engine", ["native", "emulator"])
@pytest.mark.parametrize("board,lab", [lab_case(board, lab) for board in M2 for lab in sorted(LABS)])
def test_real_lab_solutions_score_all_slots(board, lab, engine, request):
    if engine == "native":
        request.getfixturevalue("native_toolchain")
    else:
        info = EmulatorBackend().engines().get(board, {})
        if not info.get("available") or "virtual_clock" not in info.get("features", []):
            pytest.skip(f"QEMU/toolchain + virtual_clock chưa sẵn sàng cho {board}")
    directory, metadata, _ = grade.load_lab(lab)
    code = (directory / metadata["solutions"][board]).read_text(encoding="utf-8")
    report = grade.grade_code(code, board=board, lab=lab, engine=engine)
    assert report["ok"] and report["score"] == report["max_score"] > 0, report


@pytest.mark.parametrize("board", M2)
def test_import_without_board_config_preserves_selected_framework(board):
    framework = get_board(load_manifest(), board)["framework"]
    files = ({"sketch.ino": "void setup() {}\nvoid loop() {}\n"} if framework == "arduino"
             else {"main/main.c": "void app_main(void) {}\n"})
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post("/api/project/analyze", json={"board": board, "files": files})
    assert response.status_code == 200, response.text
    result = response.json()
    assert result["ok"] and result["plan"]["board"] == board, result
    assert result["plan"]["units"]
    assert result["plan"]["wiring"] == projects.prepare(board, files=files)["wiring"]


@pytest.mark.parametrize("board", M2)
def test_examples_api_has_three_examples_for_each_new_profile(board):
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.get("/api/examples")
    assert response.status_code == 200
    examples = [item for item in response.json() if item["board"] == board]
    assert len(examples) == len({item["name"] for item in examples}) == 3
    assert {item["name"][:2] for item in examples} == {"01", "02", "03"}
    assert all(item.get("code") or item.get("files") for item in examples)


def test_runtime_cache_key_includes_chip_and_framework(tmp_path):
    (tmp_path / "c-runtime").mkdir()
    manifest = load_manifest()
    profiles = [get_board(manifest, board) for board in ESP32]
    keys = [runtime_key(tmp_path, profile, manifest["build"], [], []) for profile in profiles]
    assert len(set(keys)) == len(profiles)
    # Even an identical id, sources and flags must not alias different metadata.
    for field, value in (("chip", "cache_probe_chip"), ("framework", "cache_probe_framework")):
        changed = copy.deepcopy(profiles[0])
        changed[field] = value
        assert runtime_key(tmp_path, changed, manifest["build"], [], []) != keys[0]


@pytest.mark.parametrize("framework", ["arduino", "idf"])
def test_native_compile_cache_does_not_restore_objects_from_another_chip(tmp_path, monkeypatch, framework):
    monkeypatch.delenv("VHAL_BUILD_CACHE", raising=False)
    monkeypatch.setattr(compiler, "find_compiler", lambda: "/tools/gcc")
    monkeypatch.setattr(compiler, "find_cxx", lambda cc: "/tools/g++")
    monkeypatch.setattr(compiler, "check_toolchain", lambda *args: None)
    commands = []
    def invoke(command, **kwargs):
        if "--version" in command:
            return SimpleNamespace(returncode=0, stdout="M2 mock compiler", stderr="")
        commands.append(command)
        (kwargs["cwd"] / command[command.index("-o") + 1]).write_bytes(b"mock object/binary")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(compiler.subprocess, "run", invoke)
    boards = [board for board, (_, fw) in ESP32.items() if fw == framework]
    code = "void setup() {}\nvoid loop() {}" if framework == "arduino" else "void app_main(void) {}"
    cache = tmp_path / "cache"
    for expected_hit in (False, True):
        for board in boards:
            commands.clear()
            program = compiler.compile_code(code, board=board, cache_root=cache)
            try:
                assert program.cache_hit is expected_hit, board
                runtime_commands = [cmd for cmd in commands if "-c" in cmd and
                                    cmd[cmd.index("-c") + 1].startswith("c-runtime/")]
                assert len(runtime_commands) == (0 if expected_hit else
                                                len(get_board(load_manifest(), board)["sources"]))
                assert len(commands) == len(runtime_commands) + 2  # user source + link
            finally:
                program.cleanup()


@pytest.mark.parametrize("framework", ["arduino", "idf"])
def test_switch_esp32_to_s3_to_c3_resets_inputs_and_ws2812(mock_script, framework):
    async def check():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        boards = [board for board, (_, fw) in ESP32.items() if fw == framework]
        try:
            for index, board in enumerate(boards):
                wiring = projects.prepare(board, "// mock")["wiring"]
                await runner.configure_inputs(board, wiring)
                assert runner.input_state() == Runner(queue.put).input_state()
                assert runner.ws2812 is None and runner._ws_pending is None
                assert runner.output_events() == []
                await runner.start(mock_script)
                await until(queue, lambda event: event["type"] == "ready")
                for event in ({"type": "btn", "id": 0, "state": 1},
                              {"type": "adc", "ch": 0, "val": 1234},
                              {"type": "temp", "val": 31000}):
                    await runner.send(event)
                    assert (await until(queue, lambda e: e["type"] == "echo"))["event"] == event
                count = (wiring.get("ws2812") or {}).get("count", 0)
                if index:
                    assert count == 1  # Onboard RGB is the default WS2812 bus.
                if count:
                    frame = {"type": "ws2812", "pixels": " ".join(["ff0000"] * count), "ts": 1}
                    await runner._receive_ws2812(frame)
                    assert runner.ws2812 == frame
                await runner.stop()
                assert runner.buttons[0] == 1 and runner.adcs[0] == 1234
                if count:
                    assert runner.ws2812 == frame  # Stop retains the last frame.
                assert not await runner.configure_inputs(board, wiring)
        finally:
            await runner.stop()
    asyncio.run(check())

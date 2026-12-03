"""M1: manifest-driven boards, slot grading and opposite button polarities."""

import asyncio
import copy
import json
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import compiler, grade, projects, server
from bridge.boards import ROOT, get_board, load_manifest
from bridge.build_cache import runtime_key
from bridge.emulator import EmulatorBackend, EngineError
from bridge.runner import Runner
from bridge.tests.conftest import install_manifest
from bridge.tests.test_runner import until


F401 = "nucleo_f401re"
F407 = "stm32f407g_disc1"
DISCOVERY_LABS = {"lab01_blink", "lab02_button", "lab03_adc_pwm"}


def test_manifest_and_boards_api_preserve_profiles_and_engine_metadata():
    manifest = load_manifest()
    profiles = {board["id"]: board for board in manifest["boards"]}
    assert len(profiles) == len(manifest["boards"]), "duplicate board id"
    assert {F401, F407, "nucleo_f446re", "nucleo_f411re", "bluepill_f103"} <= profiles.keys()
    assert profiles[F401]["layout"]["model"] == "nucleo64"
    discovery = profiles[F407]
    assert discovery["layout"]["model"] == "stm32f4_discovery"
    assert discovery["wiring"]["leds"] == ["PD12", "PD13", "PD14", "PD15"]
    assert discovery["wiring"]["buttons"] == [{"pin": "PA0", "active_low": False}]
    assert discovery["wiring"]["adc"] == ["PC1", "PC2"]
    assert all(led.get("color") for led in discovery["leds"])
    assert any(pin.get("onboard") for pin in discovery["pins"])
    backend = EmulatorBackend()
    expected = backend.engines()
    with TestClient(server.create_app(emulator_backend=backend, warm_pool=False)) as http:
        response = http.get("/api/boards")
    assert response.status_code == 200
    assert response.json() == [dict(board, emulator=expected.get(board["id"]))
                               for board in manifest["boards"]]
    for board in (F401, F407):
        assert backend.validate(board, "native") is None
        assert "features" not in profiles[board]
        info = expected[board]
        assert info["emulator"] == "renode"
        assert isinstance(info["available"], bool)
        assert {"virtual_clock", "ds18b20"} <= set(info["features"])
        assert "ws2812" not in info["features"]


def test_unknown_board_name_is_driven_by_manifest_and_runtime_api(tmp_path, monkeypatch):
    install_manifest(tmp_path)
    path = tmp_path / "c-runtime/boards/boards.json"
    manifest = load_manifest(tmp_path)
    profile = copy.deepcopy(get_board(manifest, F407))
    profile.update(id="custom_m1_board", name="Custom board", examples_dir="examples/custom_m1")
    manifest["boards"].append(profile)
    path.write_text(json.dumps(manifest), encoding="utf-8")
    examples = tmp_path / "c-runtime" / profile["examples_dir"]
    examples.mkdir(parents=True)
    (examples / "custom.c").write_text("// custom example", encoding="utf-8")
    info = {"emulator": "renode", "available": True, "features": ["virtual_clock"]}
    engines = {profile["id"]: info}
    backend = EmulatorBackend(tmp_path, SimpleNamespace(engines=lambda: engines))
    assert backend.validate(profile["id"], "native") is None
    assert backend.validate(profile["id"], "emulator", grading=True) == info
    with TestClient(server.create_app(tmp_path, emulator_backend=backend, warm_pool=False)) as http:
        boards = http.get("/api/boards").json()
        assert next(b for b in boards if b["id"] == profile["id"]) == dict(profile, emulator=info)
        assert http.get("/api/examples").json() == [
            {"board": profile["id"], "name": "custom.c", "code": "// custom example"}]

    # The compiler also accepts a manifest-added id. Supply a resolved plan so
    # this test does not mutate the runtime-owned project policy/manifest.
    commands = []
    monkeypatch.setattr(compiler, "find_compiler", lambda: "/tools/gcc")
    monkeypatch.setattr(compiler, "check_toolchain", lambda *args: None)
    def invoke(command, **kwargs):
        commands.append(command)
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(compiler.subprocess, "run", invoke)
    monkeypatch.setattr(compiler, "load_manifest", lambda root: manifest)
    program = compiler.compile_code("// custom", board=profile["id"],
                                    plan=projects.prepare(F407, "// custom"), use_cache=False)
    try:
        assert commands
        for command in commands[:-1]:
            assert all("-D" + define in command for define in profile["defines"])
    finally:
        program.cleanup()
    info["features"] = []
    with pytest.raises(EngineError, match="(?i)chấm bài"):
        backend.validate(profile["id"], "emulator", grading=True)
    info["available"] = False
    with pytest.raises(EngineError, match="không sẵn sàng"):
        backend.validate(profile["id"], "emulator")
    assert backend.validate(profile["id"], "native") is None
    engines.clear()
    with pytest.raises(EngineError, match="chưa có"):
        backend.validate(profile["id"], "emulator")
    with pytest.raises(EngineError, match="Engine không hợp lệ"):
        backend.validate(profile["id"], "renode")
    with pytest.raises(ValueError, match="Unknown board"):
        backend.validate("not_in_manifest", "native")


def test_labs_api_declares_exact_support_and_starters():
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.get("/api/labs")
    assert response.status_code == 200
    labs = response.json()
    supported = lambda board: {lab["id"] for lab in labs if board in lab["boards"]}
    assert supported(F401) == supported("nucleo_f411re")
    assert "lab01_blink" in supported(F401)
    assert supported(F407) == DISCOVERY_LABS
    for lab in labs:
        for board in (F401, F407):
            if board in lab["boards"]:
                assert lab["starters"][board].strip(), (lab["id"], board)
                directory, metadata, _ = grade.load_lab(lab["id"])
                assert (directory / metadata["solutions"][board]).is_file()


def test_discovery_lab04_rejected_before_compilation(monkeypatch):
    def forbidden(*args, **kwargs):
        pytest.fail("unsupported lab must not compile")
    monkeypatch.setattr(grade, "compile_code", forbidden)
    with pytest.raises(grade.ScenarioError, match="không thuộc lab"):
        grade.grade_code("// unsupported", board=F407, lab="lab04_uart_cmd")
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.post("/api/grade", json={"board": F407, "lab": "lab04_uart_cmd",
                                                 "code": "// unsupported"})
    assert not response.json()["ok"]
    assert "không thuộc lab" in response.json()["error"]


def lab_case(board, lab):
    _, metadata, _ = grade.load_lab(lab)
    return pytest.param(board, lab, marks=pytest.mark.skipif(
        board not in metadata["solutions"], reason=f"runtime chưa khai báo {board} trong {lab}"))


@pytest.fixture
def native_toolchain():
    try:
        compiler.find_compiler()
    except compiler.CompilationError as exc:
        pytest.skip(str(exc))


def require_engine(board, engine):
    if engine == "emulator":
        info = EmulatorBackend().engines().get(board, {})
        if not info.get("available") or "virtual_clock" not in info.get("features", []):
            pytest.skip(f"Renode/toolchain + virtual_clock chưa sẵn sàng cho {board}")


@pytest.mark.parametrize("engine", ["native", "emulator"])
@pytest.mark.parametrize("board,lab", [lab_case(F401, "lab01_blink"),
    *(lab_case(F407, lab) for lab in sorted(DISCOVERY_LABS))])
def test_real_lab_solutions_score_all_slots(board, lab, engine, request):
    require_engine(board, engine)
    if engine == "native":
        request.getfixturevalue("native_toolchain")
    directory, metadata, _ = grade.load_lab(lab)
    code = (directory / metadata["solutions"][board]).read_text(encoding="utf-8")
    report = grade.grade_code(code, board=board, lab=lab, engine=engine)
    assert report["ok"] and report["score"] == report["max_score"] > 0, report


@pytest.mark.parametrize("board,port,pin,led_port,led_pin,active_low", [
    (F401, "GPIOC", 13, "GPIOA", 5, True),
    (F407, "GPIOA", 0, "GPIOD", 12, False),
])
@pytest.mark.parametrize("engine", ["native", "emulator"])
def test_btn_state_means_pressed_for_both_electrical_polarities(
        board, port, pin, led_port, led_pin, active_low, engine, request):
    require_engine(board, engine)
    if engine == "native":
        request.getfixturevalue("native_toolchain")
    button = get_board(load_manifest(), board)["wiring"]["buttons"][0]
    assert button == {"pin": f"P{port[-1]}{pin}", "active_low": active_low}
    code = f'''#include "main.h"
int main(void) {{
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();
    __HAL_RCC_GPIOD_CLK_ENABLE();
    GPIO_InitTypeDef g = {{0}};
    g.Pin = GPIO_PIN_{pin}; g.Mode = GPIO_MODE_INPUT;
    g.Pull = {"GPIO_PULLUP" if active_low else "GPIO_PULLDOWN"};
    HAL_GPIO_Init({port}, &g);
    g.Pin = GPIO_PIN_{led_pin}; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL;
    HAL_GPIO_Init({led_port}, &g);
    for (;;) {{
        HAL_GPIO_WritePin({led_port}, GPIO_PIN_{led_pin}, HAL_GPIO_ReadPin({port}, GPIO_PIN_{pin}));
        HAL_Delay(1);
    }}
}}
'''
    idle = int(active_low)
    scenario = {"version": 1, "tests": [{"name": "electrical level via LED slot 0",
        "initial": {"btn": {"0": 0}}, "steps": [
            {"expect": {"gpio": 0, "is": idle}, "within": 30},
            {"btn": 0, "state": 1},
            {"expect": {"gpio": 0, "is": 1 - idle}, "within": 30},
            {"btn": 0, "state": 0},
            {"expect": {"gpio": 0, "is": idle}, "within": 30}]}]}
    report = grade.grade_code(code, board=board, scenario=scenario, engine=engine)
    assert report["ok"] and report["score"] == report["max_score"] == 1, report


def test_examples_api_has_six_f401_and_five_discovery_examples():
    with TestClient(server.create_app(warm_pool=False)) as http:
        response = http.get("/api/examples")
    assert response.status_code == 200
    examples = response.json()
    for board, count in ((F401, 6), (F407, 5)):
        selected = [example for example in examples if example["board"] == board]
        assert len(selected) == count
        assert len({example["name"] for example in selected}) == count
        assert {example["name"][:2] for example in selected} == {f"{i:02}" for i in range(1, count + 1)}
        assert all(example.get("code") or example.get("files") for example in selected)


def test_switch_nucleo_to_discovery_resets_consumed_inputs(mock_script):
    async def check():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        before = projects.prepare(F401, "// mock")["wiring"]
        after = projects.prepare(F407, "// mock")["wiring"]
        try:
            await runner.configure_inputs(F401, before)
            await runner.start(mock_script)
            await until(queue, lambda event: event["type"] == "ready")
            for event in ({"type": "btn", "id": 0, "state": 1},
                          {"type": "adc", "ch": 0, "val": 1234},
                          {"type": "temp", "val": 31000},
                          {"type": "weight", "ch": 0, "mg": 150000},
                          {"type": "rtc", "time": "2026-12-01T12:00:00"}):
                await runner.send(event)
                assert (await until(queue, lambda e: e["type"] == "echo"))["event"] == event
            await runner.stop()
            assert runner.buttons[0] == 1 and runner.adcs[0] == 1234
            assert not await runner.configure_inputs(F401, before)
            assert await runner.configure_inputs(F407, after)
            assert runner.input_state() == Runner(queue.put).input_state()
        finally:
            await runner.stop()
    asyncio.run(check())


def test_runtime_cache_separates_f411_f401_and_discovery(tmp_path):
    (tmp_path / "c-runtime").mkdir()
    manifest = load_manifest()
    profiles = [get_board(manifest, board) for board in ("nucleo_f411re", F401, F407)]
    keys = [runtime_key(tmp_path, profile, manifest["build"], [], []) for profile in profiles]
    assert len(set(keys)) == len(profiles)
    changed = copy.deepcopy(profiles[1])
    changed["defines"].append("M1_CACHE_PROBE=1")
    assert runtime_key(tmp_path, changed, manifest["build"], [], []) != keys[1]


def test_f401_tim6_is_a_compilation_error(native_toolchain):
    code = '#include "main.h"\nint main(void) { TIM_HandleTypeDef timer = {0}; timer.Instance = TIM6; return timer.Instance == 0; }\n'
    with pytest.raises(compiler.CompilationError) as error:
        program = compiler.compile_code(code, board=F401, use_cache=False)
        program.cleanup()  # Also clean up if the negative compilation test regresses.
    assert "TIM6" in error.value.stderr

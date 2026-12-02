"""Manifest-driven build/API contracts and real firmware for all board profiles."""

import asyncio
from pathlib import Path
import re
from types import SimpleNamespace

from fastapi.testclient import TestClient
import pytest

from bridge import compiler
from bridge.boards import ROOT, list_examples, load_manifest
from bridge.runner import Runner
from bridge.server import create_app
from bridge.tests.conftest import install_manifest
from bridge.tests.test_e2e_scenario import uart_contains
from bridge.tests.test_runner import until
from bridge.tests.test_server import ScriptProgram, receive_until


PROFILES = load_manifest()["boards"]
# Multi-board examples are exercised by test_phase_g1; these cases compile one board.
EXAMPLES = [e for e in list_examples() if not e.get("multi")]


@pytest.mark.parametrize("profile", PROFILES, ids=lambda b: b["id"])
def test_manifest_build_commands_per_board(profile, monkeypatch):
    monkeypatch.setenv("VHAL_BUILD_CACHE", "0")
    monkeypatch.setattr(compiler, "find_compiler", lambda: "/tool/gcc")
    monkeypatch.setattr(compiler, "find_cxx", lambda cc: "/cpp-tool/g++")
    monkeypatch.setattr(compiler, "check_toolchain", lambda *args: None)
    commands = []

    def run(command, **kwargs):
        commands.append(command)
        assert kwargs["timeout"] <= 120
        assert kwargs["env"]["PATH"].startswith(str(Path("/tool").resolve()))
        assert kwargs["cwd"].is_dir()
        return SimpleNamespace(returncode=0, stdout="", stderr="warning\n")

    monkeypatch.setattr(compiler.subprocess, "run", run)
    program = compiler.compile_code("// user", board=profile["id"])
    try:
        assert len(commands) == len(profile["sources"]) + 2
        for index, command in enumerate(commands[:-1]):
            user = index == len(profile["sources"])
            source = command[command.index("-c") + 1]
            if user:
                expected_name = "firmware.ino.cpp" if profile["lang"] == "cpp" else profile["user_file"]
                assert Path(source).name == expected_name and Path(source).is_file()
            else:
                assert source == "c-runtime/" + profile["sources"][index]
            cpp = source.endswith(".cpp")
            assert command[0] == ("/cpp-tool/g++" if cpp else "/tool/gcc")
            assert command[1] == ("-std=gnu++17" if cpp else "-std=c11")
            assert "-Wall" in command and "-Wextra" in command
            for directory in profile["include_dirs"]:
                assert "-Ic-runtime/" + directory in command
            for define in profile["defines"]:
                assert "-D" + define in command
            included = [command[i + 1] for i, value in enumerate(command) if value == "-include"]
            assert included == (profile["force_include"] if user else [])
            assert command[command.index("-o") + 1].endswith(".o")
        linker = commands[-1]
        assert linker[0] == ("/cpp-tool/g++" if profile["lang"] == "cpp" else "/tool/gcc")
        assert "-include" not in linker and "-c" not in linker
        expected_libs = load_manifest()["build"]["libs_windows" if compiler.sys.platform == "win32" else "libs_posix"]
        assert linker[-len(expected_libs):] == expected_libs
        assert program.stderr.endswith("warning\n" * len(commands))
    finally:
        program.cleanup()


@pytest.mark.parametrize("cc,expected", [
    ("/tools/gcc.exe", "/tools/g++.exe"),
    ("/tools/clang", "/tools/clang++"),
    ("/tools/gcc-16", "/tools/g++-16"),
    ("/tools/x86_64-w64-mingw32-gcc.exe", "/tools/x86_64-w64-mingw32-g++.exe"),
])
def test_cxx_derived_beside_cc(cc, expected, monkeypatch):
    monkeypatch.delenv("VHAL_CXX", raising=False)
    monkeypatch.setattr(compiler.shutil, "which", lambda path: path)
    assert Path(compiler.find_cxx(cc)) == Path(expected)


def test_explicit_missing_and_unrecognized_cxx(monkeypatch):
    monkeypatch.setenv("VHAL_CXX", "/custom/clang++")
    monkeypatch.setattr(compiler.shutil, "which", lambda path: path)
    assert compiler.find_cxx("/tools/gcc") == "/custom/clang++"
    monkeypatch.setattr(compiler.shutil, "which", lambda path: None)
    with pytest.raises(compiler.CompilationError, match="VHAL_CXX compiler not found"):
        compiler.find_cxx("/tools/gcc")
    monkeypatch.delenv("VHAL_CXX")
    with pytest.raises(compiler.CompilationError, match="beside CC"):
        compiler.find_cxx("/tools/gcc")
    with pytest.raises(compiler.CompilationError, match="Cannot derive"):
        compiler.find_cxx("/tools/custom-driver")


def test_legacy_gcc_rejected_for_non_generic(monkeypatch):
    monkeypatch.setattr(compiler.sys, "platform", "win32")
    monkeypatch.setattr(compiler.subprocess, "run", lambda *a, **kw: SimpleNamespace(stdout="6.3.0\n", stderr="", returncode=0))
    compiler.check_toolchain("gcc.exe", {"id": "generic"}, {}, 1)
    with pytest.raises(compiler.CompilationError, match="mingw-w64 GCC >= 8"):
        compiler.check_toolchain("gcc.exe", {"id": "nucleo_f446re"}, {}, 1)


def test_boards_examples_and_run_api(tmp_path, mock_script):
    install_manifest(tmp_path)
    expected = []
    for board in PROFILES:
        directory = tmp_path / "c-runtime" / board["examples_dir"]
        directory.mkdir(parents=True, exist_ok=True)
        for name in ("02_demo.cpp", "01_demo.c", "03_demo.ino", "ignored.txt"):
            (directory / name).write_text(name, encoding="utf-8")
        nested = directory / "nested"
        nested.mkdir()
        (nested / "skip.c").write_text("skip", encoding="utf-8")
        expected.extend({"name": name, "board": board["id"], "code": name} for name in ("01_demo.c", "02_demo.cpp", "03_demo.ino"))
        expected.append({"name": "nested/", "board": board["id"], "files": [{"path": "skip.c", "content": "skip"}]})
    calls = []

    def compile_mock(code, *, root, board, plan=None):
        calls.append((code, root, board))
        return ScriptProgram(mock_script)

    app = create_app(tmp_path, compile_mock)
    with TestClient(app) as http, http.websocket_connect("/ws") as ws:
        assert http.get("/api/boards").json() == [dict(board, emulator=None) for board in PROFILES]
        assert http.get("/api/examples").json() == expected
        assert ws.receive_json()["state"] == "stopped"
        assert http.post("/api/run", json={"code": "default"}).json()["ok"]
        receive_until(ws, lambda e: e["type"] == "ready")
        process = app.state.runner.process
        assert http.post("/api/run", json={"code": "x", "board": "unknown"}).json() == {"ok": False, "error": "Unknown board unknown"}
        assert app.state.runner.process is process and process.returncode is None
        result = http.post("/api/run", json={"code": "arduino", "board": "esp32_arduino"}).json()
        assert result["ok"] and "esp32_arduino" in result["message"]
        assert calls == [("default", tmp_path, "generic"), ("arduino", tmp_path, "esp32_arduino")]


@pytest.mark.parametrize("cached", [False, True])
def test_replay_then_sync_always_sent(tmp_path, cached):
    script = tmp_path / "handshake.py"
    script.write_text('''
import json, sys
print('{"type":"ready","ts":0}', flush=True)
events = []
for line in sys.stdin:
    event = json.loads(line)
    events.append(event)
    if event.get("type") == "sync":
        print(json.dumps({"type":"received","events":events}), flush=True)
        break
''', encoding="utf-8")

    async def scenario():
        import sys
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            if cached:
                await runner.send({"type": "adc", "ch": 0, "val": 4095})
            await runner.start([sys.executable, "-u", str(script)])
            events = (await until(queue, lambda e: e["type"] == "received"))["events"]
            assert events == ([{"type": "adc", "ch": 0, "val": 4095}] if cached else []) + [{"type": "sync"}]
        finally:
            await runner.stop()
    asyncio.run(scenario())


@pytest.fixture(scope="session")
def board_programs():
    try:
        compiler.find_compiler()
    except compiler.CompilationError as exc:
        pytest.skip(str(exc))
    programs = {}

    def build(example):
        key = (example["board"], example["name"])
        if key not in programs:
            source = {"files": example["files"]} if "files" in example else {"code": example["code"]}
            programs[key] = compiler.compile_code(board=example["board"], **source)
        return programs[key]
    yield build
    for program in programs.values():
        program.cleanup()


@pytest.mark.parametrize("example", EXAMPLES, ids=lambda e: e["board"] + "/" + e["name"])
def test_every_real_board_example_ready_and_stable(example, board_programs):
    program = board_programs(example)

    async def scenario():
        events = []
        queue = asyncio.Queue()
        async def capture(event):
            events.append(event)
            await queue.put(event)
        runner = Runner(capture)
        try:
            await runner.start(program.command, env=program.env)
            ready = await asyncio.wait_for(until(queue, lambda e: e["type"] == "ready"), 3)
            assert ready == {"type": "ready", "ts": 0}
            await asyncio.sleep(1)
            assert not any(e.get("state") == "error" for e in events), events
            assert runner.process.returncode is None
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_real_nucleo_active_low_button_toggles_pa5(board_programs):
    example = next(e for e in EXAMPLES if e["board"] == "nucleo_f446re" and e["name"].startswith("01_"))
    program = board_programs(example)
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.start(program.command, env=program.env)
            await until(queue, lambda e: e["type"] == "ready")
            await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 0)
            for value in (1, 0):
                await runner.send({"type": "btn", "id": 0, "state": 1})
                await until(queue, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == value)
                await runner.send({"type": "btn", "id": 0, "state": 0})
                await asyncio.sleep(0.1)
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_real_arduino_uart_ping_pong(board_programs):
    example = next(e for e in EXAMPLES if e["board"] == "esp32_arduino" and e["name"].startswith("01_"))
    program = board_programs(example)
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.start(program.command, env=program.env)
            await until(queue, lambda e: e["type"] == "ready")
            await runner.send({"type": "uart_rx", "text": "ping\n"})
            await uart_contains(queue, "pong")
        finally:
            await runner.stop()
    asyncio.run(scenario())


def test_real_sync_first_read_after_init_is_cached_adc(board_programs):
    code = '#include "vhal.h"\nint main(void) { vhal_init(); unsigned first = vhal_adc_read(0); printf("first=%u\\n", first); return 0; }'
    program = compiler.compile_code(code)
    async def scenario():
        queue = asyncio.Queue()
        runner = Runner(queue.put)
        try:
            await runner.send({"type": "adc", "ch": 0, "val": 4095})
            await runner.start(program.command, env=program.env)
            await until(queue, lambda e: e["type"] == "ready")
            await uart_contains(queue, "first=4095\n")
        finally:
            await runner.stop()
    try:
        asyncio.run(scenario())
    finally:
        program.cleanup()


def test_real_cpp_error_points_to_user_file(board_programs):
    with pytest.raises(compiler.CompilationError) as error:
        compiler.compile_code("void setup() { this is invalid; }\nvoid loop() {}", board="esp32_arduino")
    assert re.search(r"firmware.ino:1:", error.value.stderr)

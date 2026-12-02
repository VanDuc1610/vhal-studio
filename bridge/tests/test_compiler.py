from pathlib import Path
import subprocess
from types import SimpleNamespace

import pytest

from bridge import compiler
from bridge.tests.conftest import install_manifest


@pytest.fixture(autouse=True)
def isolated_compiler_environment(monkeypatch):
    monkeypatch.setenv("VHAL_BUILD_CACHE", "0")
    monkeypatch.delenv("VHAL_CC", raising=False)
    monkeypatch.delenv("VHAL_CXX", raising=False)


def runtime(root):
    install_manifest(root)
    path = root / "c-runtime" / "src" / "vhal.c"
    path.parent.mkdir(parents=True)
    path.write_text("", encoding="utf-8")
    (root / "c-runtime" / "include").mkdir()
    return root


@pytest.mark.parametrize("platform,flags,suffix", [
    ("win32", ["-lm"], ".exe"),
    ("linux", ["-lpthread", "-lm"], ""),
    ("darwin", ["-lpthread", "-lm"], ""),
])
def test_compile_success_and_platform_flags(tmp_path, monkeypatch, platform, flags, suffix):
    root = runtime(tmp_path / "vọc_code có dấu")
    monkeypatch.setattr(compiler.sys, "platform", platform)
    monkeypatch.setattr(compiler.shutil, "which", lambda name: "compiler path/gcc")
    commands = []

    def fake_run(command, **kwargs):
        commands.append(command)
        if "-c" in command and command[command.index("-c") + 1] == "firmware.c":
            assert (kwargs["cwd"] / "firmware.c").read_text(encoding="utf-8") == "/* tiếng Việt */"
        (kwargs["cwd"] / command[command.index("-o") + 1]).write_bytes(b"binary")
        assert (kwargs["cwd"] / "c-runtime" / "src" / "vhal.c").is_file()
        assert kwargs["encoding"] == "utf-8"
        return SimpleNamespace(returncode=0, stdout="output", stderr="warning")

    monkeypatch.setattr(compiler.subprocess, "run", fake_run)
    program = compiler.compile_code("/* tiếng Việt */", root=root)
    try:
        assert program.executable.suffix == suffix
        assert program.executable.exists()
        count = len(compiler.load_manifest(root)["boards"][0]["sources"]) + 2
        assert program.stderr == "warning" * count
        command = commands[-1]
        assert command[-len(flags):] == flags
        assert ("-lpthread" in command) == (platform != "win32")
        for compile_command in commands[:-1]:
            assert "-Ic-runtime/include" in compile_command
            assert compile_command[1:4] == ["-std=c11", "-Wall", "-Wextra"]
    finally:
        program.cleanup()
    assert not program.executable.parent.exists()


def test_compiler_error_has_both_streams_and_cleans_build(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    monkeypatch.setattr(compiler, "find_compiler", lambda: "gcc")
    sources = []

    def fail(command, **kwargs):
        sources.append(kwargs["cwd"] / command[command.index("-c") + 1])
        return SimpleNamespace(returncode=1, stdout="compiler stdout", stderr="syntax error")

    monkeypatch.setattr(compiler.subprocess, "run", fail)
    with pytest.raises(compiler.CompilationError) as error:
        compiler.compile_code("bad C", root=root)
    assert error.value.stdout == "compiler stdout"
    assert error.value.stderr == "syntax error"
    assert "syntax error" in str(error.value)
    assert not sources[0].parent.exists()


def test_find_compiler_fallback_and_missing(monkeypatch):
    monkeypatch.setattr(compiler.shutil, "which", lambda name: "/clang" if name == "clang" else None)
    assert compiler.find_compiler() == "/clang"
    monkeypatch.setattr(compiler.shutil, "which", lambda name: None)
    with pytest.raises(compiler.CompilationError, match="No C compiler"):
        compiler.find_compiler()


def test_missing_runtime(tmp_path, monkeypatch):
    monkeypatch.setattr(compiler, "find_compiler", lambda: "gcc")
    with pytest.raises(compiler.CompilationError, match="Could not load board profile"):
        compiler.compile_code("int main(void) {}", root=tmp_path)


def test_timeout_cleans_build(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    monkeypatch.setattr(compiler, "find_compiler", lambda: "gcc")
    sources = []

    def timeout(command, **kwargs):
        sources.append(kwargs["cwd"] / command[command.index("-c") + 1])
        raise subprocess.TimeoutExpired(command, 1, output=b"partial", stderr=b"diagnostic")

    monkeypatch.setattr(compiler.subprocess, "run", timeout)
    with pytest.raises(compiler.CompilationError, match="timed out") as error:
        compiler.compile_code("int main(void) {}", root=root)
    assert error.value.stdout == "partial"
    assert error.value.stderr == "diagnostic"
    assert not sources[0].parent.exists()


def test_configured_compiler_and_path(tmp_path, monkeypatch):
    root = runtime(tmp_path)
    executable = str(tmp_path / "compiler có dấu" / "gcc.exe")
    monkeypatch.setenv("VHAL_CC", executable)
    monkeypatch.setenv("PATH", "original-path")
    monkeypatch.setattr(compiler.shutil, "which", lambda name: executable if name == executable else None)
    assert compiler.find_compiler() == executable

    def run(command, **kwargs):
        assert command[0] == executable
        assert kwargs["env"]["PATH"] == str(Path(executable).parent) + compiler.os.pathsep + "original-path"
        return SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(compiler.subprocess, "run", run)
    program = compiler.compile_code("int main(void) {}", root=root)
    assert program.env["PATH"].endswith("original-path")
    program.cleanup()
    monkeypatch.setenv("VHAL_CC", "missing")
    with pytest.raises(compiler.CompilationError, match="VHAL_CC"):
        compiler.find_compiler()

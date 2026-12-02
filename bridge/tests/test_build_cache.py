from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import shutil
import time
from types import SimpleNamespace

import pytest

from bridge import compiler
from bridge.boards import ROOT
from bridge.build_cache import RuntimeCache, runtime_key
from bridge.tests.conftest import install_manifest


def test_cache_restores_runtime_only_invalidates_headers_flags_versions_and_compiler(tmp_path, monkeypatch):
    install_manifest(tmp_path)
    runtime = tmp_path / "c-runtime"
    (runtime / "src").mkdir()
    (runtime / "src" / "vhal.c").write_text("runtime", encoding="utf-8")
    data = json.loads((runtime / "boards" / "boards.json").read_text(encoding="utf-8"))
    for source in data["boards"][0]["sources"]:
        path = runtime / source
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("runtime", encoding="utf-8")
    (runtime / "include").mkdir()
    header = runtime / "include" / "vhal.h"
    header.write_text("header v1", encoding="utf-8")
    monkeypatch.delenv("VHAL_BUILD_CACHE", raising=False)
    monkeypatch.setattr(compiler, "find_compiler", lambda: "/tools/gcc")
    calls = []
    version = ["gcc version A"]

    def compile_mock(command, **kwargs):
        if "--version" in command:
            return SimpleNamespace(returncode=0, stdout=version[0], stderr="")
        calls.append(command)
        output = kwargs["cwd"] / command[command.index("-o") + 1]
        output.write_bytes(b"object or binary")
        return SimpleNamespace(returncode=0, stdout="", stderr="runtime warning\n" if "c-runtime/src/vhal.c" in command else "")

    monkeypatch.setattr(compiler.subprocess, "run", compile_mock)
    cache = tmp_path / "cache"

    def build(code="student A"):
        program = compiler.compile_code(code, root=tmp_path, cache_root=cache)
        hit = program.cache_hit
        assert program.stderr == "runtime warning\n"
        program.cleanup()
        return hit

    assert not build()
    calls.clear()
    assert build("completely different student")
    assert len(calls) == 2  # always compile student and link, never reuse student .o
    assert all("c-runtime/src/vhal.c" not in cmd for cmd in calls)
    old_mtime = header.stat().st_mtime_ns
    header.write_text("header v2", encoding="utf-8")
    os.utime(header, ns=(old_mtime, old_mtime))  # hash, not mtime, is authoritative
    assert not build()
    assert build()
    version[0] = "gcc version B"
    assert not build()
    manifest = runtime / "boards" / "boards.json"
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["boards"][0]["defines"] = ["SOMETHING=1"]
    manifest.write_text(json.dumps(data), encoding="utf-8")
    assert not build()
    monkeypatch.setattr(compiler, "find_compiler", lambda: "/other-tools/gcc")
    assert not build()
    (runtime / "include" / "new_peripheral.h").write_text("new header", encoding="utf-8")
    assert not build()
    assert build()
    (runtime / "src" / "new_peripheral.c").write_text("new source", encoding="utf-8")
    assert not build()  # adding a file invalidates the staged-runtime fingerprint
    for entry in cache.iterdir():
        assert sorted(path.name for path in entry.glob("*.o")) == [f"source{i}.o" for i in range(len(data["boards"][0]["sources"]))]
        assert not list(entry.glob("firmware.*"))


def test_atomic_publication_parallel_and_corruption_recovery(tmp_path):
    source = tmp_path / "build"
    source.mkdir()
    (source / "source0.o").write_bytes(b"complete object")
    cache = RuntimeCache(tmp_path / "cache")
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(lambda _: cache.publish("same-key", source, ["source0.o"], "out", "err"), range(2)))
    target = tmp_path / "target"
    target.mkdir()
    assert cache.restore("same-key", target, ["source0.o"])["stderr"] == "err"
    assert (target / "source0.o").read_bytes() == b"complete object"
    assert not list(cache.root.glob(".pending-*"))
    (cache.root / "same-key" / "source0.o").write_bytes(b"corrupt")
    assert cache.restore("same-key", target, ["source0.o"]) is None


def test_real_cold_warm_build_and_two_parallel_builds(tmp_path):
    try:
        compiler.find_compiler()
    except compiler.CompilationError as exc:
        pytest.skip(str(exc))
    cache = tmp_path / "cache"
    # Board with multiple runtime sources gives a useful cold/warm comparison.
    code = (ROOT / "c-runtime" / "examples" / "nucleo_f446re" / "01_blink_button_hal.c").read_text(encoding="utf-8")
    timings = []
    for expected_hit in (False, True):
        start = time.perf_counter()
        program = compiler.compile_code(code, board="nucleo_f446re", cache_root=cache)
        timings.append(time.perf_counter() - start)
        assert program.cache_hit is expected_hit
        program.cleanup()
    print(f"CACHE BENCH cold={timings[0]:.3f}s warm={timings[1]:.3f}s ratio={timings[1]/timings[0]:.3f}")
    assert timings[1] < timings[0]
    parallel_cache = tmp_path / "parallel-cache"
    def build(_):
        program = compiler.compile_code(code, board="nucleo_f446re", cache_root=parallel_cache)
        assert program.executable.is_file()
        program.cleanup()
    with ThreadPoolExecutor(max_workers=2) as pool:
        list(pool.map(build, range(2)))
    program = compiler.compile_code(code, board="nucleo_f446re", cache_root=parallel_cache)
    assert program.cache_hit
    program.cleanup()


def test_default_cache_is_outside_repository():
    assert not RuntimeCache().root.resolve().is_relative_to(ROOT.resolve())

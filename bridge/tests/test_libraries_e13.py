import copy
import asyncio
import json
from pathlib import Path
import time
from types import SimpleNamespace

import httpx
import pytest
import websockets

from bridge import compiler
from bridge.boards import ROOT
from bridge.emulator import EmulatorBackend
from bridge.grade import grade_code, ScenarioError
from bridge.tests.test_emulator_live import live, require, event_until


def test_library_flags_absolute_paths_cache_and_invalidation(tmp_path, monkeypatch):
    external = tmp_path / "external-library"
    external.mkdir()
    source, header = external / "lib.cpp", external / "lib.h"
    source.write_text("int library(){return 1;}")
    header.write_text("#define VALUE 1")
    plan = {"files": {"main.c": "int main(void){return 0;}", "cfg.h": "#define CFG 1"},
            "generated": {}, "env": {}, "warnings": [], "defines": [],
            "include_dirs": [".", str(external)], "units": [
                {"path": "main.c", "lang": "c", "force_include": [], "user": True},
                {"path": str(source), "lang": "cpp", "force_include": [], "user": False, "library": "Sample"}]}
    monkeypatch.setattr(compiler, "prepare", lambda *a, **kw: copy.deepcopy(plan))
    monkeypatch.setattr(compiler, "find_compiler", lambda: "gcc")
    monkeypatch.setattr(compiler, "find_cxx", lambda _: "g++")
    calls, version = [], ["toolchain A"]
    def run(command, **kwargs):
        if "--version" in command:
            return SimpleNamespace(returncode=0, stdout=version[0], stderr="")
        calls.append(command)
        assert kwargs["timeout"] <= 120
        (kwargs["cwd"] / command[command.index("-o") + 1]).write_bytes(b"object")
        return SimpleNamespace(returncode=0, stdout="", stderr="")
    monkeypatch.setattr(compiler.subprocess, "run", run)
    def build(**options):
        calls.clear()
        program = compiler.compile_code("ignored", cache_root=tmp_path / "cache", **options)
        program.cleanup()
        return [c for c in calls if str(source) in c]
    first = build()
    assert len(first) == 1 and "-w" in first[0]
    assert "-I" + str(external.resolve()) in first[0]
    assert first[0].index("-I" + str(external.resolve())) < first[0].index("-Ic-runtime/include")
    assert all("-w" not in c for c in calls if str(source) not in c)
    assert calls[-1][0] == "g++"
    assert not build()
    plan["files"]["main.c"] += "\n// different student code"
    assert not build()  # student object always rebuilt, library object reused
    assert any("-c" in c and c[c.index("-c") + 1].endswith("main.c") for c in calls)
    header.write_text("#define VALUE 22")
    assert build()
    source.write_text("int library(){return 22;}")
    assert build()
    plan["files"]["cfg.h"] = "#define CFG 2"
    assert build()
    plan["defines"] = ["LIB_MODE=2"]
    assert build()
    version[0] = "toolchain B"
    assert build()
    assert build(use_cache=False)
    monkeypatch.setenv("VHAL_BUILD_CACHE", "0")
    assert build()


def test_lab_requires_and_qemu_clock_checked_first():
    # Exercise missing features independently of the runtime's current E2 stage.
    backend = EmulatorBackend(api=SimpleNamespace(engines=lambda: {
        "nucleo_f446re": {"available": True, "features": ["virtual_clock", "lcd"]},
        "esp32_arduino": {"available": True, "features": ["lcd", "dht"]},
    }))
    with pytest.raises(ScenarioError, match="dht"):
        grade_code("unused", board="nucleo_f446re", lab="lab06_lcd_dht", engine="emulator", emulator_backend=backend)
    with pytest.raises(ValueError, match="(?i)chấm bài|đồng hồ ảo"):
        grade_code("unused", board="esp32_arduino", lab="lab06_lcd_dht", engine="emulator", emulator_backend=backend)


def test_real_arduino_libraries_native_and_qemu(live):
    require(live, "esp32_arduino")
    code = (ROOT / "c-runtime/examples/esp32_arduino/05_thu_vien_lcd_dht_servo.ino").read_text(encoding="utf-8")
    async def scenario():
        async with httpx.AsyncClient(base_url=live["base"], timeout=240) as http, websockets.connect(live["ws"], max_size=None) as ws:
            for event in ({"type": "dht", "temp": 30500, "hum": 65000}, {"type": "distance", "mm": 150}):
                await ws.send(json.dumps(event))
            try:
                for engine in ("native", "native", "emulator"):
                    started = time.perf_counter()
                    response = (await http.post("/api/run", json={"code": code, "board": "esp32_arduino", "engine": engine})).json()
                    elapsed = time.perf_counter() - started
                    assert response["ok"], response
                    print(f"E13 BUILD {engine}: {elapsed:.3f}s", flush=True)
                    await event_until(ws, lambda e: e.get("state") == "compiling", check_errors=False)
                    await event_until(ws, lambda e: e["type"] == "ready")
                    def weather(event):
                        if event["type"] != "lcd":
                            return False
                        rows = [bytes.fromhex(r).decode("latin1").rstrip() for r in event["rows"]]
                        return rows == ["T:30.5\xdfC H:65%", "D:15.0cm"]
                    await event_until(ws, weather, 60)
                    assert (await http.post("/api/stop")).json()["ok"]
            finally:
                await http.post("/api/stop")
    asyncio.run(scenario())

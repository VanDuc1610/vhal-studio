import sys
from pathlib import Path

# Also support invoking pytest directly, not only python -m pytest.
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

import pytest
import tempfile
import os

os.environ.setdefault("BRIDGE_PYTEST_CACHE", str(Path(tempfile.gettempdir()) / "bridge-pytest-cache"))


def pytest_addoption(parser, pluginmanager):
    if not pluginmanager.hasplugin("cacheprovider"):
        # Keep the TEMP override valid even with -p no:cacheprovider. The
        # disabled plugin creates no cache; this only declares its ini key.
        parser.addini("cache_dir", "Cache directory (unused when cacheprovider is disabled)", default="")


@pytest.hookimpl(tryfirst=True)
def pytest_configure(config):
    # Use a fresh location per invocation; never recursively clear a shared TEMP.
    if config.option.basetemp is None:
        config.option.basetemp = Path(tempfile.mkdtemp(prefix="bridge-pytest-"))


def install_manifest(root):
    from bridge.boards import ROOT
    destination = root / "c-runtime" / "boards" / "boards.json"
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes((ROOT / "c-runtime" / "boards" / "boards.json").read_bytes())


@pytest.fixture(scope="session")
def compiled_labs():
    from bridge.compiler import ROOT, CompilationError, compile_code, find_compiler
    if not (ROOT / "c-runtime" / "src" / "vhal.c").is_file():
        pytest.skip("Real C runtime not installed")
    try:
        find_compiler()
    except CompilationError as exc:
        pytest.skip(str(exc))
    artifacts = {}
    try:
        for name in ("01_blink_button.c", "02_traffic_fsm.c", "03_oled_adc_uart.c"):
            code = (ROOT / "c-runtime" / "examples" / name).read_text(encoding="utf-8")
            artifacts[name[:2]] = compile_code(code)
        yield artifacts
    finally:
        for program in artifacts.values():
            program.cleanup()


@pytest.fixture
def mock_script(tmp_path):
    script = tmp_path / "firmware giả lập.py"
    script.write_text('''
import json, sys
sys.stdin.reconfigure(encoding="utf-8")
sys.stdout.reconfigure(encoding="utf-8")
print("debug output", flush=True)
print("{broken", flush=True)
print("[]", flush=True)
sys.stdout.buffer.write(b"\\xff\\n")
sys.stdout.buffer.flush()
print(json.dumps({"type": "ready", "ts": 0}), flush=True)
for line in sys.stdin:
    event = json.loads(line)
    if event.get("type") == "sync":
        continue
    print(json.dumps({"type": "echo", "event": event}, ensure_ascii=False), flush=True)
''', encoding="utf-8")
    return [sys.executable, "-u", str(script)]

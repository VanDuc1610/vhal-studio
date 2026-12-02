"""Run the unchanged ui_check with G2 disabled in served JS, never on disk.

Usage: python -m bridge.tests.run_ui_check_c1
The ui_check child command is redirected only to this test ASGI app. All
assertions, cases, browser actions, compiler and firmware are the original ones.
"""
import hashlib
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
G2 = {
    "else if (shouldResyncSensorsOnReady)": "else if (false /* C1: G2 disabled */)",
    "shouldResyncSensorsOnReady = lastRunKey !== null && lastRunKey !== currentRunKey;":
        "shouldResyncSensorsOnReady = false;",
    "if (isRunInFlight || shouldResyncSensorsOnReady)": "if (false /* C1: G2 disabled */)",
    " && !isRunInFlight && !shouldResyncSensorsOnReady": "",
}


def without_g2(text):
    for old, new in G2.items():
        if text.count(old) != 1:
            raise RuntimeError(f"UI G2 source changed: expected exactly one {old!r}")
        text = text.replace(old, new)
    return text


if __name__ != "__main__":
    from starlette.responses import Response
    from bridge.server import app
    _APP_JS = without_g2((ROOT / "web-ui/app.js").read_text(encoding="utf-8"))

    @app.middleware("http")
    async def disable_g2(request, call_next):
        if request.url.path == "/app.js":
            return Response(_APP_JS, media_type="application/javascript",
                            headers={"X-C1-G2-Disabled": "1", "Cache-Control": "no-store"})
        return await call_next(request)


def main():
    import runpy
    import subprocess
    import sys
    import time
    from unittest.mock import patch
    import httpx

    source = ROOT / "web-ui/app.js"
    without_g2(source.read_text(encoding="utf-8"))  # Fail before launching tools.
    print("C1: G2 disabled only in served app.js; source SHA256=" + hashlib.sha256(source.read_bytes()).hexdigest(), flush=True)
    original = subprocess.Popen

    def launch(command, *args, **kwargs):
        command = list(command)
        redirected = "bridge.server:app" in command
        if redirected:
            command[command.index("bridge.server:app")] = "bridge.tests.run_ui_check_c1:app"
        process = original(command, *args, **kwargs)
        if redirected:
            try:
                deadline = time.monotonic() + 30
                while time.monotonic() < deadline:
                    try:
                        response = httpx.get("http://127.0.0.1:8767/app.js", timeout=1)
                        assert response.headers.get("X-C1-G2-Disabled") == "1", "Another server owns ui_check port"
                        assert "C1: G2 disabled" in response.text
                        return process
                    except httpx.HTTPError:
                        if process.poll() is not None:
                            raise RuntimeError("C1 ui_check server exited")
                        time.sleep(0.1)
                raise RuntimeError("C1 ui_check server did not start")
            except BaseException:
                process.terminate()
                process.wait(timeout=10)
                raise
        return process

    script = ROOT / "coordination/ui_check.py"
    sys.argv = [str(script), str(ROOT)]
    with patch("subprocess.Popen", launch):
        namespace = runpy.run_path(str(script), run_name="__main__")
    if len(namespace["results"]) != 58 or not all(namespace["results"]):
        raise SystemExit(1)


if __name__ == "__main__":
    main()

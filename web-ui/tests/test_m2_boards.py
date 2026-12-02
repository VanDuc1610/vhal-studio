"""Phase M2 ESP32-S3 & ESP32-C3 Acceptance Test (PROJECT_SPEC.md §37).

Verifies M2 boards and UI behaviors in U1 layout at 1366x768 via CDP:
  M2-1: #board-select ESP32 <optgroup> contains 3 chips x 2 frameworks (6 options),
        Part Library has 1 item per ESP32 chip (esp32, esp32s3, esp32c3) without breaking
        U1b/M1 ([data-board-item="esp32"] == 1), decorative esp32_s3_devkit hidden,
        and Ctrl+K keywords (s3, c3, riscv).
  M2-2: Select all 4 new boards (esp32s3_arduino, esp32s3_idf, esp32c3_arduino, esp32c3_idf),
        verify boardModelId() (esp32s3_devkitc / esp32c3_devkitm), firmware.ino / app_main,
        and dynamic #inspector-esp32-lang switching per chip.
  M2-3: 3D DevKitC-1 (S3) & DevKitM-1 (C3) + native 01_blink_rgb run:
        onboardLeds() returns kind="ws2812" with live RGB color (#400000 / #004000 / #000040),
        Virtual Board #ws2812-module reflects pixel 0, stopped keeps last frame, 2D mode matches,
        and compiling resets onboard RGB to #000000.
  M2-4: Rewiring ws2812 to another pin (e.g. GPIO12) turns onboard RGB LED off
        (color="#000000", on=false, brightness=0); removing external strip restores onboard RGB.
  M2-5: Board specs from boards.json (Flash/RAM/Clock), pins[].onboard badges (GPIO48/GPIO0 on S3,
        GPIO8/GPIO9 on C3), H2 Clock choices (C3 max 160 MHz, S3 max 240 MHz), and 0 JS errors.
"""
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

REPO = Path(__file__).resolve().parents[2]
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 8040
CDP_PORT = 9500
URL = f"http://127.0.0.1:{PORT}/"


def wait_http(url: str, timeout: float = 20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}")


class Page:
    def __init__(self, ws):
        self.ws = ws
        self.mid = 0
        self.errors = []

    async def cmd(self, method: str, params=None):
        self.mid += 1
        cid = self.mid
        await self.ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result", {})
            self._handle_event(msg)

    def _handle_event(self, msg: dict):
        m = msg.get("method")
        if m == "Runtime.exceptionThrown":
            d = msg.get("params", {}).get("exceptionDetails", {})
            self.errors.append(d.get("exception", {}).get("description") or d.get("text") or str(d))
        elif m == "Runtime.consoleAPICalled" and msg.get("params", {}).get("type") == "error":
            args = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"].get("args", []))
            self.errors.append("console.error: " + args)

    async def js(self, expr: str):
        r = await self.cmd(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS error: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def down_xy(self, x: float, y: float, modifiers: int = 0):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "modifiers": modifiers, "buttons": 0})
        await self.cmd(
            "Input.dispatchMouseEvent",
            {"type": "mousePressed", "x": x, "y": y, "button": "left", "buttons": 1, "clickCount": 1, "modifiers": modifiers},
        )

    async def up_xy(self, x: float, y: float, modifiers: int = 0):
        await self.cmd(
            "Input.dispatchMouseEvent",
            {"type": "mouseReleased", "x": x, "y": y, "button": "left", "buttons": 0, "clickCount": 1, "modifiers": modifiers},
        )

    async def click_xy(self, x: float, y: float, modifiers: int = 0):
        await self.down_xy(x, y, modifiers=modifiers)
        await self.up_xy(x, y, modifiers=modifiers)

    async def rect(self, sel: str):
        return await self.js(f"""(() => {{
            const el = document.querySelector({json.dumps(sel)});
            if (!el) return null;
            el.scrollIntoView?.({{ block: 'center', inline: 'center' }});
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0
                ? {{ x: r.left, y: r.top, w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2, right: r.right, bottom: r.bottom }}
                : null;
        }})()""")

    async def click_sel(self, sel: str):
        r = await self.rect(sel)
        if not r:
            raise AssertionError(f"Element not visible/clickable: {sel}")
        await self.click_xy(r["cx"], r["cy"])
        return r

    async def press_key(self, key: str, code: str = "", key_code: int = 0, modifiers: int = 0):
        base = {"key": key, "modifiers": modifiers}
        if code:
            base["code"] = code
        if key_code:
            base["windowsVirtualKeyCode"] = key_code
            base["nativeVirtualKeyCode"] = key_code
        await self.cmd("Input.dispatchKeyEvent", {"type": "keyDown", **base})
        await self.cmd("Input.dispatchKeyEvent", {"type": "keyUp", **base})

    async def type_text(self, text: str):
        await self.cmd("Input.insertText", {"text": text})

    async def wait_for(self, js_expr: str, timeout: float = 15.0, step: float = 0.12):
        deadline = time.time() + timeout
        while time.time() < deadline:
            val = await self.js(js_expr)
            if val:
                return val
            await asyncio.sleep(step)
        raise TimeoutError(f"Timed out waiting for: {js_expr}")


async def reset_overlays(p: Page):
    for _ in range(2):
        await p.press_key("Escape", code="Escape", key_code=27)
        await asyncio.sleep(0.06)
    await p.js("""(() => {
        window.confirm = () => true;
        window.__vhalStudio?.closeCommandPalette?.();
        const ids = [
            'command-palette-modal', 'part-info-modal', 'feasibility-modal',
            'sample-gallery-modal', 'board-add-modal',
            'samples-menu-dropdown', 'tools-menu-dropdown', 'open-menu-dropdown',
        ];
        for (const id of ids) {
            const el = document.getElementById(id);
            if (el && !el.hidden) el.hidden = true;
        }
    })()""")


async def stop_if_running(p: Page):
    await p.js("""(() => {
        const stopBtn = document.getElementById('btn-stop');
        if (stopBtn && !stopBtn.disabled) stopBtn.click();
    })()""")
    await asyncio.sleep(0.35)


async def select_board_via_dropdown(p: Page, board_id: str):
    ok = await p.js(f"""(() => {{
        const sel = document.getElementById('board-select');
        if (!sel) return false;
        const hasOpt = [...sel.options].some(o => o.value === {json.dumps(board_id)});
        if (!hasOpt) return false;
        sel.value = {json.dumps(board_id)};
        sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
        return true;
    }})()""")
    if not ok:
        raise AssertionError(f"Board {board_id!r} not found in #board-select")
    await p.wait_for(f"window.__vhalStudio.getActiveBoardId() === {json.dumps(board_id)}", timeout=10.0)
    await asyncio.sleep(0.25)


async def select_example_by_substr(p: Page, substr: str):
    found = await p.js(f"""(() => {{
        const sel = document.getElementById('example-select');
        if (!sel) return null;
        const opt = [...sel.options].find(o => o.textContent.includes({json.dumps(substr)}));
        if (!opt) return null;
        sel.value = opt.value;
        sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
        return opt.textContent;
    }})()""")
    if not found:
        opts = await p.js("[...(document.getElementById('example-select')?.options || [])].map(o => o.textContent)")
        raise AssertionError(f"Example matching {substr!r} not found. Available: {opts}")
    await asyncio.sleep(0.25)
    return found


async def fail_diag(p: Page) -> str:
    try:
        info = await p.js("""(() => {
            const serial = document.getElementById('serial-output')?.textContent || '';
            return {
                board: window.__vhalStudio?.getActiveBoardId?.() || '',
                model: window.__vhalScene3d?.boardModelId?.() || null,
                mode: window.__vhalScene3d?.mode || '2d',
                leds: window.__vhalScene3d?.onboardLeds?.() || [],
                serialTail: serial.slice(-240),
                errors: [],
            };
        })()""")
        info["errors"] = p.errors[:4]
        return json.dumps(info, ensure_ascii=False)
    except Exception as e:
        return f"diag_err={e}"


async def run_suite():
    lock_path = REPO / ".agent_tmp" / "TEST_LOCK"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_deadline = time.time() + 900.0
    while lock_path.exists():
        if time.time() >= lock_deadline:
            holder = ""
            try:
                holder = lock_path.read_text(encoding="utf-8").strip()
            except Exception:
                pass
            raise TimeoutError(f"Timed out waiting 900s for {lock_path} (held by: {holder or 'unknown'})")
        await asyncio.sleep(1.0)
    lock_path.write_text("gemini-m2\n", encoding="utf-8")

    bridge = None
    chrome = None
    user_dir = None
    results = []

    def record(name: str, ok: bool, detail: str = ""):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}{(' — ' + detail) if detail else ''}", flush=True)

    try:
        bridge = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=str(REPO),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{PORT}/api/boards")

        user_dir = tempfile.mkdtemp(prefix="cdp-m2-", dir=str(REPO / ".agent_tmp"))
        chrome = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={user_dir}",
                "--window-size=1366,768",
                "--no-first-run",
                "--no-default-browser-check",
                URL,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{CDP_PORT}/json/list")

        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list") as r:
            targets = json.loads(r.read().decode("utf-8"))
        ws_url = next(t["webSocketDebuggerUrl"] for t in targets if t.get("type") == "page")

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Runtime.enable")
            await p.cmd("Page.enable")
            await p.cmd("DOM.enable")
            await p.cmd(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False},
            )

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBoards?.length >= 13)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # M2-1: ESP32 <optgroup> (6 ids), Part Library (3 chips), Ctrl+K
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await asyncio.sleep(0.15)

                grp_info = await p.js("""(() => {
                    const sel = document.getElementById('board-select');
                    const espOg = sel.querySelector('optgroup[data-board-family="esp32"]');
                    const espVals = espOg ? [...espOg.querySelectorAll('option')].map(o => o.value) : [];
                    const espClassic = document.querySelectorAll('#part-library .palette-item[data-board-item="esp32"]').length;
                    const espS3 = document.querySelector('#part-library .palette-item[data-board-item="esp32s3"]');
                    const espC3 = document.querySelector('#part-library .palette-item[data-board-item="esp32c3"]');
                    const dupVisualS3 = Boolean(document.querySelector('#part-library .palette-item[data-visual-ref="esp32_s3_devkit"]'));
                    return {
                        espVals,
                        espClassic,
                        s3BoardId: espS3?.dataset.boardId || '',
                        c3BoardId: espC3?.dataset.boardId || '',
                        dupVisualS3,
                    };
                })()""")

                expected_esp = [
                    "esp32_arduino", "esp32_idf",
                    "esp32s3_arduino", "esp32s3_idf",
                    "esp32c3_arduino", "esp32c3_idf",
                ]
                for bid in expected_esp:
                    assert bid in grp_info["espVals"], f"Missing {bid} in ESP32 optgroup: {grp_info['espVals']}"
                assert grp_info["espClassic"] == 1, f"Classic ESP32 item count must stay 1 (U1b/M1): {grp_info['espClassic']}"
                assert grp_info["s3BoardId"] == "esp32s3_arduino", f"Unexpected S3 palette boardId: {grp_info}"
                assert grp_info["c3BoardId"] == "esp32c3_arduino", f"Unexpected C3 palette boardId: {grp_info}"
                assert not grp_info["dupVisualS3"], "Decorative esp32_s3_devkit should be hidden from Part Library"

                # Ctrl+K search for s3, c3, riscv
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false", timeout=4.0)
                for q, must_match in [("s3", "S3"), ("c3", "C3"), ("riscv", "C3")]:
                    await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                    await p.type_text(q)
                    await asyncio.sleep(0.15)
                    hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                    assert any(must_match in h.upper() for h in hits), f"Ctrl+K {q!r} missed {must_match}: {hits}"
                await reset_overlays(p)

                record("M2-1: ESP32 optgroup (6 IDs), Part Library (3 chips) & Ctrl+K (s3/c3/riscv)", True)
            except Exception as exc:
                record("M2-1: ESP32 optgroup (6 IDs), Part Library (3 chips) & Ctrl+K (s3/c3/riscv)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M2-2: Select all 4 new boards, boardModelId() & language switch
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                # Place ESP32-S3 from palette
                await p.click_sel('#part-library .palette-item[data-board-item="esp32s3"]')
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'esp32s3_arduino'", timeout=10.0)
                await asyncio.sleep(0.25)

                s3_ar = await p.js("""(() => {
                    window.__vhalStudio.openRightDrawer?.('inspector');
                    const sel = document.getElementById('inspector-esp32-lang');
                    const opts = sel ? [...sel.options].map(o => o.value) : [];
                    const tabs = [...document.querySelectorAll('#editor-tabs .editor-tab')].map(el => el.textContent.trim());
                    return {
                        boardId: window.__vhalStudio.getActiveBoardId(),
                        modelId: window.__vhalScene3d.boardModelId(),
                        langOpts: opts,
                        tabs,
                        code: document.getElementById('code-editor')?.value || '',
                    };
                })()""")
                assert s3_ar["modelId"] == "esp32s3_devkitc", f"S3 model mismatch: {s3_ar}"
                assert set(s3_ar["langOpts"]) == {"esp32s3_arduino", "esp32s3_idf"}, f"S3 lang switcher wrong options: {s3_ar['langOpts']}"
                assert any("firmware.ino" in t for t in s3_ar["tabs"]), f"S3 Arduino expected firmware.ino tab: {s3_ar['tabs']}"
                assert "setup()" in s3_ar["code"], f"S3 Arduino blank starter missing setup(): {s3_ar['code'][:120]!r}"

                # Switch S3 Arduino -> S3 IDF via #inspector-esp32-lang
                await p.js("""(() => {
                    const sel = document.getElementById('inspector-esp32-lang');
                    sel.value = 'esp32s3_idf';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'esp32s3_idf'", timeout=8.0)
                await asyncio.sleep(0.2)
                s3_idf = await p.js("""(() => ({
                    modelId: window.__vhalScene3d.boardModelId(),
                    code: document.getElementById('code-editor')?.value || '',
                }))()""")
                assert s3_idf["modelId"] == "esp32s3_devkitc", f"S3 IDF model mismatch: {s3_idf}"
                assert "app_main" in s3_idf["code"], f"S3 IDF starter missing app_main: {s3_idf['code'][:120]!r}"

                # Select ESP32-C3 Arduino (replace)
                await p.js("window.__vhalStudio.placeBoard('esp32c3_arduino', { mode: 'replace' })")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'esp32c3_arduino'", timeout=10.0)
                await asyncio.sleep(0.25)
                c3_ar = await p.js("""(() => {
                    window.__vhalStudio.openRightDrawer?.('inspector');
                    const sel = document.getElementById('inspector-esp32-lang');
                    const opts = sel ? [...sel.options].map(o => o.value) : [];
                    return {
                        modelId: window.__vhalScene3d.boardModelId(),
                        langOpts: opts,
                    };
                })()""")
                assert c3_ar["modelId"] == "esp32c3_devkitm", f"C3 model mismatch: {c3_ar}"
                assert set(c3_ar["langOpts"]) == {"esp32c3_arduino", "esp32c3_idf"}, f"C3 lang switcher wrong options: {c3_ar['langOpts']}"

                # Switch C3 Arduino -> C3 IDF via #inspector-esp32-lang
                await p.js("""(() => {
                    const sel = document.getElementById('inspector-esp32-lang');
                    sel.value = 'esp32c3_idf';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'esp32c3_idf'", timeout=8.0)
                c3_idf_model = await p.js("window.__vhalScene3d.boardModelId()")
                assert c3_idf_model == "esp32c3_devkitm", f"C3 IDF model mismatch: {c3_idf_model}"

                record("M2-2: Select all 4 boards, boardModelId() & per-chip Arduino/IDF switcher", True)
            except Exception as exc:
                record("M2-2: Select all 4 boards, boardModelId() & per-chip Arduino/IDF switcher", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M2-3: 3D DevKitC-1 & DevKitM-1 + native 01_blink_rgb live RGB LED
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "esp32s3_arduino")
                await p.click_sel("#btn-view-3d")
                await p.wait_for("window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", timeout=12.0)
                await asyncio.sleep(0.35)

                s3_init = await p.js("""(() => {
                    const leds = window.__vhalScene3d.onboardLeds();
                    const wsInsts = (window.__vhalStore?.scene?.instances || []).filter(i => i.type === 'ws2812').length;
                    const wsMod = document.getElementById('ws2812-module');
                    const wsLbl = document.getElementById('ws2812-label')?.textContent || '';
                    const pin48Pos = window.__vhalScene3d.screenPos({ board: 'GPIO48' });
                    return {
                        modelId: window.__vhalScene3d.boardModelId(),
                        leds,
                        wsInsts,
                        wsModHidden: wsMod ? wsMod.hidden : true,
                        wsOnboardAttr: wsMod?.dataset.onboardRgb || '',
                        wsLbl,
                        pin48Visible: Boolean(pin48Pos && pin48Pos.visible),
                    };
                })()""")
                assert s3_init["modelId"] == "esp32s3_devkitc", f"3D S3 model mismatch: {s3_init}"
                assert s3_init["wsInsts"] == 0, f"Onboard RGB must not auto-spawn external ws2812 strip: {s3_init}"
                assert not s3_init["wsModHidden"], f"Virtual Board #ws2812-module should show onboard RGB: {s3_init}"
                assert "GPIO48" in s3_init["wsLbl"], f"Virtual Board label missing GPIO48: {s3_init['wsLbl']!r}"
                assert any(
                    l.get("kind") == "ws2812" and l.get("pin") == "GPIO48" and l.get("color") == "#000000" and not l.get("on")
                    for l in s3_init["leds"]
                ), f"Initial S3 onboardLeds() mismatch: {s3_init['leds']}"

                # Run native 01_blink_rgb on S3 and verify RGB colors (#400000 / #004000 / #000040)
                await select_example_by_substr(p, "01_blink_rgb")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)

                seen_colors = set()
                deadline = time.time() + 10.0
                while time.time() < deadline and len(seen_colors) < 2:
                    cur = await p.js("""(() => {
                        const l = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                        const pix = document.querySelector('#ws2812-grid .ws2812-pixel[data-led-index="0"]')?.dataset.rgb || '';
                        return { l, pix };
                    })()""")
                    led = cur.get("l") or {}
                    if led.get("on") and isinstance(led.get("color"), str) and "40" in led["color"].lower():
                        seen_colors.add(led["color"].lower())
                    await asyncio.sleep(0.18)

                assert len(seen_colors) >= 2, f"Expected S3 RGB LED to cycle #40... colors, saw: {sorted(seen_colors)}"
                assert any(c.startswith("#40") or c in ("#400000", "#004000", "#000040") for c in seen_colors), f"Unexpected RGB colors: {seen_colors}"

                # Stop -> frame MUST be preserved on stopped (both 3D and 2D!)
                await stop_if_running(p)
                after_stop_3d = await p.js("""(() => {
                    const l = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                    const pix = document.querySelector('#ws2812-grid .ws2812-pixel[data-led-index="0"]')?.dataset.rgb || '';
                    return { l, pix };
                })()""")
                assert after_stop_3d["l"] and after_stop_3d["l"].get("on") and after_stop_3d["l"].get("color") != "#000000", f"Frame not preserved on stopped (3D): {after_stop_3d}"
                assert after_stop_3d["pix"] and after_stop_3d["pix"] != "000000", f"Virtual Board lost RGB color on stopped: {after_stop_3d}"

                # Switch to 2D -> onboardLeds() must still report same kept frame
                await p.click_sel("#btn-view-2d")
                await asyncio.sleep(0.2)
                after_stop_2d = await p.js("(window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812')")
                assert after_stop_2d and after_stop_2d.get("on") and after_stop_2d.get("color") == after_stop_3d["l"].get("color"), f"2D onboardLeds() mismatch: {after_stop_2d} vs {after_stop_3d}"

                # Also verify C3 IDF 01_blink_rgb (GPIO8) + compiling clears previous frame
                await select_board_via_dropdown(p, "esp32c3_idf")
                c3_init_led = await p.js("(window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812')")
                assert c3_init_led and c3_init_led.get("pin") == "GPIO8" and c3_init_led.get("color") == "#000000" and not c3_init_led.get("on"), f"C3 initial RGB not cleared: {c3_init_led}"

                await select_example_by_substr(p, "01_blink_rgb")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                c3_lit = await p.wait_for("""(() => {
                    const l = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                    return (l && l.on && l.pin === 'GPIO8' && l.color && l.color.includes('40')) ? l : null;
                })()""", timeout=10.0)
                await stop_if_running(p)

                # Simulate compiling reset clears onboard RGB to #000000
                cleared_on_compile = await p.js("""(() => {
                    window.__vhalScene3d?._instance?.onHardwareState?.({ type: 'reset', keepWs2812: false, node: 'main' });
                    return (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                })()""")
                assert cleared_on_compile and cleared_on_compile.get("color") == "#000000" and not cleared_on_compile.get("on"), f"Compiling reset failed to clear RGB: {cleared_on_compile}"

                record("M2-3: 3D DevKitC/M + native 01_blink_rgb RGB LED, stopped keep & compiling clear", True, f"s3={sorted(seen_colors)} c3={c3_lit['color']}")
            except Exception as exc:
                record("M2-3: 3D DevKitC/M + native 01_blink_rgb RGB LED, stopped keep & compiling clear", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M2-4: Rewiring ws2812 to another pin turns onboard RGB LED off
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "esp32s3_arduino")
                await select_example_by_substr(p, "01_blink_rgb")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for("""(() => {
                    const l = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                    return l && l.on && l.color !== '#000000';
                })()""", timeout=15.0)
                await stop_if_running(p)

                # Wire an external ws2812 strip to GPIO12 (different from onboard GPIO48), then remove it
                rewire_res = await p.js("""(() => {
                    const st = window.__vhalStore;
                    const inst = st.addInstance('ws2812', { pins: { pin: 'GPIO12' }, props: { count: 8 } });
                    const wiringMove = st.getWiringObject().ws2812 || null;
                    const ledAfterMove = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                    const wsLblMove = document.getElementById('ws2812-label')?.textContent || '';
                    if (inst) st.removeInstance(inst.id);
                    const wiringBack = st.getWiringObject().ws2812 || null;
                    const vhalDocBack = JSON.parse(st.serializeVhalJson() || '{}');
                    const ledAfterDel = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                    const wsLblBack = document.getElementById('ws2812-label')?.textContent || '';
                    return {
                        instId: inst?.id || null,
                        wiringMove,
                        ledAfterMove,
                        wsLblMove,
                        wiringBack,
                        vhalWsBack: vhalDocBack?.wiring?.ws2812 || null,
                        ledAfterDel,
                        wsLblBack,
                    };
                })()""")

                assert rewire_res["instId"], f"Failed to add external ws2812 strip: {rewire_res}"
                assert rewire_res["wiringMove"] and rewire_res["wiringMove"].get("pin") == "GPIO12", (
                    f"wiring.ws2812 did not move to GPIO12: {rewire_res['wiringMove']}"
                )
                assert rewire_res["ledAfterMove"] and not rewire_res["ledAfterMove"].get("on") and rewire_res["ledAfterMove"].get("color") == "#000000", (
                    f"Onboard RGB LED must turn OFF when ws2812 moved to GPIO12: {rewire_res['ledAfterMove']}"
                )
                assert "GPIO12" in rewire_res["wsLblMove"], f"Virtual Board label did not switch to GPIO12: {rewire_res['wsLblMove']!r}"
                assert rewire_res["wiringBack"] == {"pin": "GPIO48", "count": 1}, (
                    f"wiring.ws2812 must return to onboard GPIO48/count=1 after deleting external strip: {rewire_res['wiringBack']}"
                )
                assert rewire_res["vhalWsBack"] == {"pin": "GPIO48", "count": 1}, (
                    f"vhal.json wiring.ws2812 must return to onboard GPIO48/count=1: {rewire_res['vhalWsBack']}"
                )
                assert rewire_res["ledAfterDel"] and rewire_res["ledAfterDel"].get("pin") == "GPIO48" and rewire_res["ledAfterDel"].get("kind") == "ws2812", (
                    f"onboardLeds() missing GPIO48 ws2812 entry after deleting external strip: {rewire_res['ledAfterDel']}"
                )
                assert "GPIO48" in rewire_res["wsLblBack"], f"Virtual Board label did not restore GPIO48: {rewire_res['wsLblBack']!r}"

                # Re-run 01_blink_rgb to verify firmware rgbLedWrite(RGB_BUILTIN, ...) drives onboard RGB again
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                lit_again = await p.wait_for("""(() => {
                    const l = (window.__vhalScene3d.onboardLeds() || []).find(x => x.kind === 'ws2812');
                    return (l && l.on && l.pin === 'GPIO48' && l.color && l.color.includes('40')) ? l : null;
                })()""", timeout=15.0)
                await stop_if_running(p)

                record("M2-4: Moving ws2812 to GPIO12 turns onboard RGB off; deleting restores bus & lights on re-run", True, f"rerun={lit_again['color']}")
            except Exception as exc:
                await stop_if_running(p)
                record("M2-4: Moving ws2812 to GPIO12 turns onboard RGB off; deleting restores bus & lights on re-run", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M2-5: Board specs, pins[].onboard badges, H2 clock & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # Check S3 specs + onboard badges + clock options (80/160/240)
                await select_board_via_dropdown(p, "esp32s3_arduino")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.getElementById('config-board-specs'))", timeout=6.0)
                s3_cfg = await p.js("""(() => {
                    const specs = document.getElementById('config-board-specs')?.textContent || '';
                    const ob48 = document.querySelector('.config-pin-btn[data-config-pin="GPIO48"]')?.dataset.onboard || '';
                    const ob0 = document.querySelector('.config-pin-btn[data-config-pin="GPIO0"]')?.dataset.onboard || '';
                    return { specs, ob48, ob0 };
                })()""")
                assert "4 MB" in s3_cfg["specs"] and "512 KB" in s3_cfg["specs"] and "240 MHz" in s3_cfg["specs"], f"S3 specs incomplete: {s3_cfg}"
                assert "WS2812" in s3_cfg["ob48"] or "RGB" in s3_cfg["ob48"], f"S3 GPIO48 missing onboard badge: {s3_cfg}"
                assert "BOOT" in s3_cfg["ob0"], f"S3 GPIO0 missing onboard badge: {s3_cfg}"

                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-esp-mhz'))", timeout=6.0)
                s3_clks = await p.js("[...document.getElementById('cfg-clock-esp-mhz').options].map(o => Number(o.value))")
                assert s3_clks == [80, 160, 240], f"S3 clock choices mismatch: {s3_clks}"

                # Check C3 specs + onboard badges + clock options (80/160 ONLY, no 240!)
                await select_board_via_dropdown(p, "esp32c3_arduino")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.click_sel('button.config-subtab[data-config-tab="pins"]')
                await p.wait_for("Boolean(document.querySelector('.config-pin-btn[data-config-pin=\"GPIO8\"]'))", timeout=6.0)
                c3_cfg = await p.js("""(() => {
                    const specs = document.getElementById('config-board-specs')?.textContent || '';
                    const ob8 = document.querySelector('.config-pin-btn[data-config-pin="GPIO8"]')?.dataset.onboard || '';
                    const ob9 = document.querySelector('.config-pin-btn[data-config-pin="GPIO9"]')?.dataset.onboard || '';
                    return { specs, ob8, ob9 };
                })()""")
                assert "4 MB" in c3_cfg["specs"] and "400 KB" in c3_cfg["specs"] and "160 MHz" in c3_cfg["specs"], f"C3 specs incomplete: {c3_cfg}"
                assert "WS2812" in c3_cfg["ob8"] or "RGB" in c3_cfg["ob8"], f"C3 GPIO8 missing onboard badge: {c3_cfg}"
                assert "BOOT" in c3_cfg["ob9"], f"C3 GPIO9 missing onboard badge: {c3_cfg}"

                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-esp-mhz'))", timeout=6.0)
                c3_clk_info = await p.js("""(() => {
                    const sel = document.getElementById('cfg-clock-esp-mhz');
                    return { opts: [...sel.options].map(o => Number(o.value)), val: Number(sel.value) };
                })()""")
                assert c3_clk_info["opts"] == [80, 160], f"C3 clock choices must not include 240 MHz: {c3_clk_info}"
                assert c3_clk_info["val"] == 160, f"C3 default clock should be 160 MHz: {c3_clk_info}"

                await reset_overlays(p)
                assert len(p.errors) == 0, f"Console/Runtime JS errors: {p.errors[:5]}"
                record("M2-5: Specs (Flash/RAM/Clock), pins[].onboard, H2 clock (C3 160MHz) & 0 JS errors", True)
            except Exception as exc:
                record("M2-5: Specs (Flash/RAM/Clock), pins[].onboard, H2 clock (C3 160MHz) & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

    finally:
        for proc in (chrome, bridge):
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        if user_dir:
            shutil.rmtree(user_dir, ignore_errors=True)
        try:
            if lock_path.exists():
                lock_path.unlink()
        except Exception:
            pass
        passed = sum(1 for _, ok, _ in results if ok)
        total = len(results)
        print(f"\nSUMMARY: {passed}/{total} passed", flush=True)
        if passed < total:
            sys.exit(1)


if __name__ == "__main__":
    asyncio.run(run_suite())

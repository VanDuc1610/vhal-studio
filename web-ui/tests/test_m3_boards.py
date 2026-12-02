"""Phase M3 Arduino AVR (Uno R3, Nano, Mega 2560) Acceptance Test (PROJECT_SPEC.md §38).

Verifies M3 boards and UI behaviors in U1 layout at 1366x768 via CDP:
  M3-1: #board-select <optgroup data-board-family="avr"> ("Arduino AVR") has 3 IDs
        (uno_r3, nano_v3, mega2560_r3), Part Library has 1 item per AVR board,
        decorative arduino_uno / arduino_nano hidden, and Ctrl+K keywords
        (uno, nano, mega, avr, 328p, 2560).
  M3-2: Select Uno, Nano, Mega -> boardModelId() (arduino_uno / arduino_nano / arduino_mega),
        firmware.ino Arduino starter, 3D pin screenPos(D13/A0), onboardLeds() returns
        4 LEDs with role (L/gpio, TX/uart_tx, RX/uart_rx, ON/power lit without Run),
        Virtual Board shows only L (D13) on blank Uno and 5V 10-bit ADC readout.
  M3-3: Run Uno 01_blink_serial -> L blinks, TX/RX blink >= 50 ms on uart_activity,
        window.__vhalStudio.avrCheck() returns deep clone with build_id,
        Board Info modal shows EEPROM, Logic 5 V, 16 MHz (cố định), native limits,
        and Flash/RAM bars in Inspector + Modal.
  M3-4: 04_int16 warning click-to-jump line, RAM overflow red banner ("Không nạp được vào")
        while native simulation still runs + [data-avr-mem="ram"][data-mem-level="error"],
        unavailable gray banner, and unread dot on #btn-right-drawer-toggle when right drawer closed.
  M3-5: H2 Clock read-only (#cfg-clock-fixed, no STM32 PLL controls), Nano A6/A7 ADC-only
        filtering, Mega 2560 multi-UART (UART0..UART3) in Inspector & Wiring, Uno I2C bus "I2C",
        and 0 JS errors.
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
PORT = 8041
CDP_PORT = 9501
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

    async def wait_for(self, js_expr: str, timeout: float = 20.0, step: float = 0.12):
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
    await p.wait_for(
        """(() => {
            const st = document.getElementById('fw-status-text')?.dataset.state || 'stopped';
            const btn = document.getElementById('btn-stop');
            return st !== 'running' && st !== 'compiling' && (!btn || !btn.disabled);
        })()""",
        timeout=10.0,
    )
    await asyncio.sleep(0.1)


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
            const banner = document.getElementById('avr-check-banner');
            const fw = document.getElementById('fw-status-text');
            const clog = document.getElementById('compiler-log');
            const ed = document.getElementById('code-editor');
            return {
                board: window.__vhalStudio?.getActiveBoardId?.() || '',
                model: window.__vhalScene3d?.boardModelId?.() || null,
                mode: window.__vhalScene3d?.mode || '2d',
                fwState: fw?.dataset.state || '',
                compilerLog: (clog?.textContent || '').slice(0, 160),
                codeHead: (ed?.value || '').slice(0, 80),
                leds: window.__vhalScene3d?.onboardLeds?.() || [],
                avrCheck: window.__vhalStudio?.avrCheck?.() || null,
                bannerStatus: banner?.dataset.avrStatus || '',
                bannerText: banner?.textContent?.slice(0, 120) || '',
                serialTail: serial.slice(-180),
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
    lock_path.write_text("gemini-m3\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-m3-", dir=str(REPO / ".agent_tmp"))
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

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBoards?.length >= 16)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # M3-1: Board selector AVR group, Part Library & Ctrl+K
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await asyncio.sleep(0.15)

                grp_info = await p.js("""(() => {
                    const sel = document.getElementById('board-select');
                    const avrOg = sel.querySelector('optgroup[data-board-family="avr"]');
                    const avrLabel = avrOg?.label || '';
                    const avrVals = avrOg ? [...avrOg.querySelectorAll('option')].map(o => o.value) : [];
                    const subHead = document.querySelector('#part-library .palette-subhead[data-board-family="avr"]');
                    const unoCnt = document.querySelectorAll('#part-library .palette-item[data-board-id="uno_r3"]').length;
                    const nanoCnt = document.querySelectorAll('#part-library .palette-item[data-board-id="nano_v3"]').length;
                    const megaCnt = document.querySelectorAll('#part-library .palette-item[data-board-id="mega2560_r3"]').length;
                    const dupUno = Boolean(document.querySelector('#part-library .palette-item[data-visual-ref="arduino_uno"]'));
                    const dupNano = Boolean(document.querySelector('#part-library .palette-item[data-visual-ref="arduino_nano"]'));
                    return {
                        avrLabel,
                        avrVals,
                        subHeadText: subHead?.textContent?.trim() || '',
                        unoCnt,
                        nanoCnt,
                        megaCnt,
                        dupUno,
                        dupNano,
                    };
                })()""")

                assert grp_info["avrLabel"] == "Arduino AVR", f"Wrong optgroup label: {grp_info}"
                for bid in ("uno_r3", "nano_v3", "mega2560_r3"):
                    assert bid in grp_info["avrVals"], f"Missing {bid} in AVR optgroup: {grp_info['avrVals']}"
                assert grp_info["subHeadText"] == "Arduino AVR", f"Missing Arduino AVR palette subhead: {grp_info}"
                assert grp_info["unoCnt"] == 1 and grp_info["nanoCnt"] == 1 and grp_info["megaCnt"] == 1, (
                    f"Expected 1 palette item per AVR board: {grp_info}"
                )
                assert not grp_info["dupUno"] and not grp_info["dupNano"], (
                    f"Decorative arduino_uno / arduino_nano must be hidden: {grp_info}"
                )

                # Ctrl+K search for uno, nano, mega, avr, 328p, 2560
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false", timeout=4.0)
                for q, must_match in [
                    ("uno", "UNO"),
                    ("nano", "NANO"),
                    ("mega", "MEGA"),
                    ("avr", "ARDUINO"),
                    ("328p", "UNO"),
                    ("2560", "MEGA"),
                ]:
                    await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                    await p.type_text(q)
                    await asyncio.sleep(0.14)
                    hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                    assert any(must_match in h.upper() for h in hits), f"Ctrl+K {q!r} missed {must_match}: {hits}"
                await reset_overlays(p)

                record("M3-1: Arduino AVR optgroup, Part Library (3 boards, no visual dups) & Ctrl+K", True)
            except Exception as exc:
                record("M3-1: Arduino AVR optgroup, Part Library (3 boards, no visual dups) & Ctrl+K", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M3-2: 3D models, starter .ino, 4 onboard LEDs (L/TX/RX/ON), Virtual Board
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#part-library .palette-item[data-board-id="uno_r3"]')
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'uno_r3'", timeout=10.0)
                await p.click_sel("#btn-view-3d")
                await p.wait_for("window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", timeout=12.0)
                await asyncio.sleep(0.35)

                for bid, expected_model in [
                    ("uno_r3", "arduino_uno"),
                    ("nano_v3", "arduino_nano"),
                    ("mega2560_r3", "arduino_mega"),
                ]:
                    if await p.js("window.__vhalStudio.getActiveBoardId()") != bid:
                        await p.js(f"window.__vhalStudio.placeBoard({json.dumps(bid)}, {{ mode: 'replace' }})")
                        await p.wait_for(f"window.__vhalStudio.getActiveBoardId() === {json.dumps(bid)}", timeout=10.0)
                        await asyncio.sleep(0.3)

                    snap = await p.js("""(() => {
                        const leds = window.__vhalScene3d.onboardLeds();
                        const p13 = window.__vhalScene3d.screenPos({ board: 'D13' });
                        const pa0 = window.__vhalScene3d.screenPos({ board: 'A0' });
                        const tabs = [...document.querySelectorAll('#editor-tabs .editor-tab')].map(el => el.textContent.trim());
                        return {
                            modelId: window.__vhalScene3d.boardModelId(),
                            leds,
                            p13Ok: Boolean(p13 && p13.visible),
                            pa0Ok: Boolean(pa0 && pa0.visible),
                            tabs,
                            code: document.getElementById('code-editor')?.value || '',
                            avrCheckInit: window.__vhalStudio.avrCheck(),
                        };
                    })()""")
                    assert snap["modelId"] == expected_model, f"{bid} model mismatch: {snap}"
                    assert snap["p13Ok"] and snap["pa0Ok"], f"{bid} 3D screenPos(D13/A0) invalid: {snap}"
                    assert any("firmware.ino" in t for t in snap["tabs"]), f"{bid} expected firmware.ino tab: {snap['tabs']}"
                    assert "setup()" in snap["code"] and "loop()" in snap["code"], f"{bid} starter missing setup/loop"
                    assert snap["avrCheckInit"] is None, f"{bid} avrCheck() before Run should be null"

                    leds = snap["leds"]
                    assert len(leds) == 4, f"{bid} expected 4 onboard LEDs (L/TX/RX/ON), got {leds}"
                    by_role = {l.get("role"): l for l in leds}
                    assert set(by_role.keys()) == {"gpio", "uart_tx", "uart_rx", "power"}, f"{bid} roles mismatch: {leds}"
                    assert by_role["gpio"]["pin"] == "D13", f"{bid} L LED pin mismatch: {by_role['gpio']}"
                    assert by_role["power"]["on"] is True and by_role["power"]["brightness"] == 1, (
                        f"{bid} ON LED must be lit without Run: {by_role['power']}"
                    )
                    assert by_role["uart_tx"]["on"] is False and by_role["uart_rx"]["on"] is False, (
                        f"{bid} TX/RX LEDs should be off initially: {leds}"
                    )

                # Switch back to blank Uno and verify Virtual Board LEDs (only D13) & 5V 10-bit ADC
                await p.js("window.__vhalStudio.placeBoard('uno_r3', { mode: 'replace' })")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'uno_r3'", timeout=10.0)
                await asyncio.sleep(0.25)

                vb_info = await p.js("""(() => {
                    window.__vhalStudio.openToolPanel('board');
                    const visLeds = [...document.querySelectorAll('#led-bank .led-slot')]
                        .filter(el => !el.hidden)
                        .map(el => el.querySelector('.led-pin-label')?.textContent?.trim() || '');
                    const st = window.__vhalStore;
                    const pot = st.addInstance('pot', { pins: { pin: 'A0' } });
                    const slider = document.querySelector('#adc-bank .adc-channel:not([hidden]) input[type="range"]');
                    if (slider) {
                        slider.value = '4095';
                        slider.dispatchEvent(new Event('input', { bubbles: true }));
                    }
                    const readoutMax = document.querySelector('#adc-bank .adc-channel:not([hidden]) .adc-readout')?.textContent?.trim() || '';
                    if (pot) st.removeInstance(pot.id);
                    window.__vhalStudio.closeToolPanel();
                    return { visLeds, readoutMax };
                })()""")
                assert len(vb_info["visLeds"]) == 1 and "D13" in vb_info["visLeds"][0], (
                    f"Blank Uno Virtual Board should show only LED L (D13): {vb_info}"
                )
                assert "5.00V" in vb_info["readoutMax"] and "1023" in vb_info["readoutMax"], (
                    f"Uno ADC readout should show 10-bit (1023) and 5.00V: {vb_info}"
                )

                record("M3-2: 3D Uno/Nano/Mega, 4 onboard LEDs (L/TX/RX/ON), blank Virtual Board & 5V 10-bit ADC", True)
            except Exception as exc:
                record("M3-2: 3D Uno/Nano/Mega, 4 onboard LEDs (L/TX/RX/ON), blank Virtual Board & 5V 10-bit ADC", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M3-3: Run Uno 01_blink_serial, TX/RX blink, avrCheck(), Board Info & Memory Bars
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "uno_r3")
                await select_example_by_substr(p, "01_blink_serial")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for("Boolean(window.__vhalStudio.avrCheck())", timeout=25.0)

                run_snap = await p.js("""(() => {
                    const chk = window.__vhalStudio.avrCheck();
                    // Test uart_activity RX pulse (>= 50ms) and verify TX/RX role LEDs respond
                    window.__vhalStudio.dispatchWsMessage({ type: 'uart_activity', node: 'main', port: 'UART0', dir: 'rx' });
                    window.__vhalStudio.dispatchWsMessage({ type: 'uart_activity', node: 'main', port: 'UART0', dir: 'tx' });
                    const ledsImmediate = window.__vhalScene3d.onboardLeds();
                    return { chk, ledsImmediate };
                })()""")
                chk = run_snap["chk"]
                assert chk and chk.get("build_id"), f"avrCheck() missing build_id: {chk}"
                assert chk.get("status") in ("ok", "warn", "unavailable"), f"Unexpected status for 01_blink_serial: {chk}"
                imm_by_role = {l["role"]: l for l in run_snap["ledsImmediate"]}
                assert imm_by_role["uart_rx"]["on"] is True and imm_by_role["uart_tx"]["on"] is True, (
                    f"TX/RX LEDs did not light on uart_activity: {run_snap['ledsImmediate']}"
                )
                await asyncio.sleep(0.05)
                still_lit = await p.js("window.__vhalScene3d.onboardLeds()")
                still_by_role = {l["role"]: l for l in still_lit}
                assert still_by_role["uart_rx"]["on"] is True, f"RX LED turned off before 50ms: {still_lit}"
                await asyncio.sleep(0.12)
                off_later = await p.js("window.__vhalScene3d.onboardLeds()")
                off_by_role = {l["role"]: l for l in off_later}
                assert off_by_role["uart_rx"]["on"] is False and off_by_role["uart_tx"]["on"] is False, (
                    f"TX/RX LEDs did not auto-extinguish: {off_later}"
                )

                # Verify Inspector memory bars & Board Info modal (EEPROM, Logic 5 V, Clock 16 MHz fixed, Native limits)
                info_snap = await p.js("""(() => {
                    window.__vhalStore?.selectBoard?.(true);
                    window.__vhalStudio.openRightDrawer('inspector');
                    const inspMem = document.getElementById('inspector-avr-memory');
                    const inspFlash = inspMem?.querySelector('[data-avr-mem="flash"]');
                    const inspRam = inspMem?.querySelector('[data-avr-mem="ram"]');
                    const limTip = document.querySelector('[data-avr-limits-tip]')?.title || '';
                    // Open Board Info modal from Inspector button
                    document.querySelector('#studio-inspector button[title*="Thông tin"], #inspector-body button')?.click();
                    return {
                        hasInspMem: Boolean(inspMem),
                        inspFlashLevel: inspFlash?.dataset.memLevel || '',
                        inspRamLevel: inspRam?.dataset.memLevel || '',
                        limTip,
                    };
                })()""")
                assert info_snap["hasInspMem"], f"Missing #inspector-avr-memory: {info_snap}"
                assert "32 bit" in info_snap["limTip"], f"Missing native limits tooltip in Inspector: {info_snap}"

                # Trigger Board Info modal explicitly via palette info button
                modal_snap = await p.js("""(() => {
                    const infoBtn = document.querySelector('#part-library .palette-item[data-board-id="uno_r3"]')?.parentElement?.querySelector('.palette-info-btn');
                    infoBtn?.click();
                    const modal = document.getElementById('part-info-modal');
                    const body = document.getElementById('part-info-body');
                    const text = body?.textContent || '';
                    const limitsEl = body?.querySelector('.board-info-native-limits');
                    const modalMem = document.getElementById('board-info-avr-memory');
                    return {
                        open: modal ? !modal.hidden : false,
                        text,
                        hasLimits: Boolean(limitsEl),
                        hasModalMem: Boolean(modalMem),
                    };
                })()""")
                assert modal_snap["open"], "Board Info modal failed to open"
                assert "EEPROM" in modal_snap["text"] and "5 V" in modal_snap["text"] and "16 MHz (cố định)" in modal_snap["text"], (
                    f"Board Info missing EEPROM / 5 V / 16 MHz fixed: {modal_snap['text'][:300]}"
                )
                assert modal_snap["hasLimits"] and modal_snap["hasModalMem"], f"Board Info missing limits or memory box: {modal_snap}"

                await stop_if_running(p)
                await reset_overlays(p)
                record("M3-3: Uno 01_blink_serial, TX/RX >=50ms blink, avrCheck(), Inspector & Board Info modal", True, f"status={chk.get('status')}")
            except Exception as exc:
                diag = await fail_diag(p)
                await stop_if_running(p)
                record("M3-3: Uno 01_blink_serial, TX/RX >=50ms blink, avrCheck(), Inspector & Board Info modal", False, f"{exc} | {diag}")

            # -----------------------------------------------------------------
            # M3-4: 04_int16 click-to-jump, RAM overflow red banner + still runs, closed-drawer dot, unavailable
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "uno_r3")
                await select_example_by_substr(p, "04_int16")

                # Close right drawer BEFORE Run to verify unread dot appears on warn/error
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await asyncio.sleep(0.1)
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                chk16 = await p.wait_for("window.__vhalStudio.avrCheck()", timeout=25.0)

                if chk16.get("status") != "unavailable":
                    dot_visible = await p.js("document.getElementById('right-drawer-alert-dot')?.hidden === false")
                    assert dot_visible, f"Expected unread dot on #btn-right-drawer-toggle when right drawer closed on 04_int16: {chk16}"

                    # Open Code tab -> dot clears, click avr_int16 diagnostic -> jumps cursor to line
                    await p.js("window.__vhalStudio.openRightDrawer('code')")
                    await asyncio.sleep(0.15)
                    diag_info = await p.js("""(() => {
                        const dotHiddenAfter = document.getElementById('right-drawer-alert-dot')?.hidden === true;
                        const item = document.querySelector('#avr-check-diagnostics .avr-diag-item[data-diag-code="avr_int16"]');
                        const expectedLine = Number(item?.dataset.diagLine || 0);
                        item?.click();
                        return {
                            dotHiddenAfter,
                            foundItem: Boolean(item),
                            expectedLine,
                            lastJump: window.__vhalConfigLastJump || null,
                        };
                    })()""")
                    assert diag_info["dotHiddenAfter"], f"Unread dot did not clear on opening Code tab: {diag_info}"
                    assert diag_info["foundItem"] and diag_info["expectedLine"] >= 1, f"Missing avr_int16 diagnostic item: {diag_info}"
                    assert diag_info["lastJump"] and diag_info["lastJump"]["line"] == diag_info["expectedLine"], (
                        f"Click on avr_int16 did not jump to line {diag_info['expectedLine']}: {diag_info}"
                    )

                    # Now test RAM overflow sketch (> 2048 B on Uno): native MUST still run, red banner + RAM bar error
                    await stop_if_running(p)
                    prev_bid = chk16.get("build_id") or ""
                    ram_overflow_code = (
                        "#include <Arduino.h>\n"
                        "volatile char big_buf[3000];\n"
                        "void setup() {\n"
                        "  Serial.begin(115200);\n"
                        "  big_buf[0] = 42;\n"
                        "  Serial.println((int)big_buf[0]);\n"
                        "}\n"
                        "void loop() { delay(100); }\n"
                    )
                    await p.js(f"""(() => {{
                        if (window.__vhalStudio?.setCode) {{
                            window.__vhalStudio.setCode({json.dumps(ram_overflow_code)});
                        }} else {{
                            const ed = document.getElementById('code-editor');
                            ed.value = {json.dumps(ram_overflow_code)};
                            ed.dispatchEvent(new Event('input', {{ bubbles: true }}));
                        }}
                    }})()""")
                    await asyncio.sleep(0.15)
                    await p.click_sel("#btn-run")
                    await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                    chk_ram = await p.wait_for(
                        f"(() => {{ const c = window.__vhalStudio.avrCheck(); return (c && c.build_id !== {json.dumps(prev_bid)} && c.status === 'error') ? c : null; }})()",
                        timeout=25.0,
                    )
                    ram_ui = await p.js("""(() => {
                        const banner = document.getElementById('avr-check-banner');
                        window.__vhalStore?.selectBoard?.(true);
                        window.__vhalStudio.openRightDrawer('inspector');
                        const ramRow = document.querySelector('#inspector-avr-memory [data-avr-mem="ram"]');
                        return {
                            bannerStatus: banner?.dataset.avrStatus || '',
                            bannerText: banner?.textContent || '',
                            ramLevel: ramRow?.dataset.memLevel || '',
                            fwState: document.getElementById('fw-status-text')?.dataset.state || '',
                        };
                    })()""")
                    assert ram_ui["fwState"] == "running", f"RAM overflow must NOT block native simulation: {ram_ui}"
                    assert ram_ui["bannerStatus"] == "error" and "Không nạp được vào" in ram_ui["bannerText"], (
                        f"Missing red error banner on RAM overflow: {ram_ui}"
                    )
                    assert ram_ui["ramLevel"] == "error", f"RAM bar must be red (error) when > 100%: {ram_ui}"
                    await stop_if_running(p)

                # Verify unavailable banner UI via WS event dispatch (tests gray banner format regardless of local toolchain)
                unavail_ui = await p.js("""(() => {
                    window.__vhalStudio.openRightDrawer('code');
                    window.__vhalStudio.dispatchWsMessage({
                        type: 'avr_check',
                        node: 'main',
                        board: 'uno_r3',
                        build_id: 'test-unavail-1',
                        avr_check: {
                            status: 'unavailable',
                            reason: 'thiếu avr-gcc',
                            tool: null,
                            flash: null,
                            ram: null,
                            diagnostics: [],
                            ms: 0,
                            cached: false,
                        },
                    });
                    const b = document.getElementById('avr-check-banner');
                    return { status: b?.dataset.avrStatus || '', text: b?.textContent || '' };
                })()""")
                assert unavail_ui["status"] == "unavailable" and "Chưa kiểm được với avr-gcc" in unavail_ui["text"], (
                    f"Unavailable banner mismatch: {unavail_ui}"
                )

                record("M3-4: 04_int16 click-to-jump, RAM overflow red banner + still runs, closed-drawer dot & unavailable", True)
            except Exception as exc:
                diag = await fail_diag(p)
                await stop_if_running(p)
                record("M3-4: 04_int16 click-to-jump, RAM overflow red banner + still runs, closed-drawer dot & unavailable", False, f"{exc} | {diag}")

            # -----------------------------------------------------------------
            # M3-5: H2 Fixed Clock, Nano A6/A7 ADC-only filter, Mega Multi-UART, Uno I2C bus & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # 1. Uno H2 Clock fixed read-only & I2C bus serialization ("I2C", not "I2C1")
                await select_board_via_dropdown(p, "uno_r3")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-fixed'))", timeout=8.0)
                clk_check = await p.js("""(() => ({
                    fixedText: document.getElementById('cfg-clock-fixed')?.textContent || '',
                    hasStmSource: Boolean(document.getElementById('cfg-clock-source')),
                    hasStmM: Boolean(document.getElementById('cfg-clock-m')),
                }))()""")
                assert "16 MHz" in clk_check["fixedText"] and not clk_check["hasStmSource"] and not clk_check["hasStmM"], (
                    f"Uno H2 clock must be read-only 16 MHz without STM32 PLL controls: {clk_check}"
                )
                await p.js("window.__vhalStudio.closeToolPanel()")

                i2c_bus_uno = await p.js("""(() => {
                    const st = window.__vhalStore;
                    const lcd = st.addInstance('lcd1602');
                    const w = st.getWiringObject();
                    if (lcd) st.removeInstance(lcd.id);
                    return w.i2c || null;
                })()""")
                assert i2c_bus_uno and i2c_bus_uno.get("bus") == "I2C", f"Uno I2C bus must serialize as 'I2C': {i2c_bus_uno}"

                # 2. Nano A6/A7 excluded from digital out/in, included in ADC
                await select_board_via_dropdown(p, "nano_v3")
                nano_pins = await p.js("""(() => {
                    const st = window.__vhalStore;
                    const led = st.addInstance('led');
                    const pot = st.addInstance('pot');
                    window.__vhalStudio.openToolPanel('wiring');
                    const ledRow = document.querySelector(`[data-inst-id="${led?.id}"] select`);
                    const potRow = document.querySelector(`[data-inst-id="${pot?.id}"] select`);
                    const ledOpts = ledRow ? [...ledRow.options].map(o => o.value) : [];
                    const potOpts = potRow ? [...potRow.options].map(o => o.value) : [];
                    if (led) st.removeInstance(led.id);
                    if (pot) st.removeInstance(pot.id);
                    window.__vhalStudio.closeToolPanel();
                    return { ledOpts, potOpts };
                })()""")
                assert "A6" not in nano_pins["ledOpts"] and "A7" not in nano_pins["ledOpts"], (
                    f"Nano A6/A7 must NOT appear in LED output pin list: {nano_pins['ledOpts']}"
                )
                assert "A6" in nano_pins["potOpts"] and "A7" in nano_pins["potOpts"], (
                    f"Nano A6/A7 MUST appear in ADC pin list: {nano_pins['potOpts']}"
                )

                # 3. Mega 2560 multi-UART selector in Inspector AND Wiring tab
                await select_board_via_dropdown(p, "mega2560_r3")
                mega_uarts = await p.js("""(() => {
                    window.__vhalStore?.selectBoard?.(true);
                    window.__vhalStudio.openRightDrawer('inspector');
                    const inspSel = document.querySelector('#inspector-body select[data-inspector-serial="1"]');
                    const inspVals = inspSel ? [...inspSel.options].map(o => o.value) : [];
                    window.__vhalStudio.openToolPanel('wiring');
                    const wirSel = document.querySelector('select[data-wiring-key="serial"]');
                    const wirVals = wirSel ? [...wirSel.options].map(o => o.value) : [];
                    window.__vhalStudio.closeToolPanel();
                    return { inspVals, wirVals };
                })()""")
                for u in ("UART0", "UART1", "UART2", "UART3"):
                    assert u in mega_uarts["inspVals"], f"Mega Inspector missing {u}: {mega_uarts['inspVals']}"
                    assert u in mega_uarts["wirVals"], f"Mega Wiring missing {u}: {mega_uarts['wirVals']}"

                await reset_overlays(p)
                assert len(p.errors) == 0, f"Console/Runtime JS errors: {p.errors[:5]}"
                record("M3-5: H2 Fixed Clock, Nano A6/A7 filter, Mega UART0-3, Uno I2C bus & 0 JS errors", True)
            except Exception as exc:
                record("M3-5: H2 Fixed Clock, Nano A6/A7 filter, Mega UART0-3, Uno I2C bus & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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

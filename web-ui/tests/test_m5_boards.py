"""Phase M5 STM32 G0 & G4 (NUCLEO-G071RB, NUCLEO-G431RB, NUCLEO-G474RE) Acceptance Test (PROJECT_SPEC.md §40).

Verifies M5 boards and UI behaviors in U1 layout at 1366x768 via CDP:
  M5-1: #board-select <optgroup data-board-family="stm32g0"|"stm32g4"> placed after stm32f1,
        Part Library subheads/items/badges (G0/G4), and Ctrl+K keywords
        (g0, g071, stm32g0, g4, g431, g474, stm32g4, nucleo, fdcan, lpuart).
  M5-2: Starter code (#include "stm32g0xx_hal.h"/"stm32g4xx_hal.h" + HSI16 SystemClock_Config),
        3D/2D hooks boardModelId() === "nucleo64" & onboardLeds() (1 LED: G071 LD4 PA5, G4 LD2 PA5),
        Virtual Board B1 [data-active-low] (G071 "true", G431/G474 "false"),
        and Board Info modal (Flash, SRAM, Clock max, specs.unsimulated).
  M5-3: Default Serial UART (USART2 on G071, LPUART1 on G431/G474 in Inspector & Wiring),
        H2 Periph default UART button (+ Bật LPUART1) and LPUART1_TX signal inference.
  M5-4: H2 Clock: #cfg-clock-p[data-pll-role="pllr"] ("PLL R (PLLR)"), G0 hides APB2/PCLK2/TIMCLK2
        (64 MHz valid, 70 MHz -> clock_over), G4 #cfg-clock-boost (170 MHz no boost -> clock_boost,
        enable boost -> clears, 180 MHz -> clock_over).
  M5-5: Run 01_blink on nucleo_g071rb -> Serial prints 01_blink & LED LD4 (PA5) blinks on.
  M5-6: CAN transceiver (can_xcvr) on nucleo_g474re: filters link:true (CANH/CANL) from dropdowns,
        TXD/RXD labels show PA12 (FDCAN1_TX) / PA11 (FDCAN1_RX), auto-wire picks FDCAN1 pair,
        formatPinFunction PA12 -> FDCAN1 TX, Part Info notes FDCAN & G071 no CAN, 0 JS errors.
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
PORT = 8043
CDP_PORT = 9503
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
            'sample-gallery-modal', 'board-add-modal', 'pinout-create-modal',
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
            const fw = document.getElementById('fw-status-text');
            const clog = document.getElementById('compiler-log');
            const ed = document.getElementById('code-editor');
            return {
                board: window.__vhalStudio?.getActiveBoardId?.() || '',
                model: window.__vhalScene3d?.boardModelId?.() || null,
                mode: window.__vhalScene3d?.mode || '2d',
                fwState: fw?.dataset.state || '',
                compilerLog: (clog?.textContent || '').slice(0, 180),
                codeHead: (ed?.value || '').slice(0, 100),
                leds: window.__vhalScene3d?.onboardLeds?.() || [],
                serialTail: serial.slice(-200),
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
    lock_path.write_text("gemini-m5\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-m5-", dir=str(REPO / ".agent_tmp"))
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

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBoards?.length >= 23)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # M5-1: #board-select optgroups (after stm32f1), Part Library & Ctrl+K
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await asyncio.sleep(0.15)

                grp = await p.js("""(() => {
                    const sel = document.getElementById('board-select');
                    const ogs = [...(sel?.querySelectorAll('optgroup') || [])];
                    const order = ogs.map(o => o.dataset.boardFamily || '');
                    const g0Og = sel?.querySelector('optgroup[data-board-family="stm32g0"]');
                    const g4Og = sel?.querySelector('optgroup[data-board-family="stm32g4"]');
                    const g0Vals = g0Og ? [...g0Og.querySelectorAll('option')].map(o => o.value) : [];
                    const g4Vals = g4Og ? [...g4Og.querySelectorAll('option')].map(o => o.value) : [];
                    const subG0 = document.querySelector('#part-library .palette-subhead[data-board-family="stm32g0"]');
                    const subG4 = document.querySelector('#part-library .palette-subhead[data-board-family="stm32g4"]');
                    const itemG071 = document.querySelector('#part-library .palette-item[data-board-id="nucleo_g071rb"]');
                    const itemG431 = document.querySelector('#part-library .palette-item[data-board-id="nucleo_g431rb"]');
                    const itemG474 = document.querySelector('#part-library .palette-item[data-board-id="nucleo_g474re"]');
                    return {
                        order,
                        g0Label: g0Og?.label || '',
                        g4Label: g4Og?.label || '',
                        g0Vals,
                        g4Vals,
                        subG0: subG0?.textContent?.trim() || '',
                        subG4: subG4?.textContent?.trim() || '',
                        badgeG071: itemG071?.querySelector('.palette-thumb')?.textContent?.trim() || '',
                        badgeG431: itemG431?.querySelector('.palette-thumb')?.textContent?.trim() || '',
                        badgeG474: itemG474?.querySelector('.palette-thumb')?.textContent?.trim() || '',
                    };
                })()""")

                assert grp["g0Label"] == "STM32G0" and "nucleo_g071rb" in grp["g0Vals"], f"Bad G0 optgroup: {grp}"
                assert grp["g4Label"] == "STM32G4" and "nucleo_g431rb" in grp["g4Vals"] and "nucleo_g474re" in grp["g4Vals"], (
                    f"Bad G4 optgroup: {grp}"
                )
                assert grp["order"].index("stm32f1") < grp["order"].index("stm32g0") < grp["order"].index("stm32g4"), (
                    f"STM32G0/G4 must appear after STM32F1: {grp['order']}"
                )
                assert grp["subG0"] == "STM32G0" and grp["subG4"] == "STM32G4", f"Missing palette subheads: {grp}"
                assert grp["badgeG071"] == "G0" and grp["badgeG431"] == "G4" and grp["badgeG474"] == "G4", (
                    f"Wrong G0/G4 palette badges: {grp}"
                )

                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false", timeout=4.0)
                for q, must_match in [
                    ("g0", "G071"),
                    ("g071", "NUCLEO-G071RB"),
                    ("g4", "G431"),
                    ("g431", "NUCLEO-G431RB"),
                    ("g474", "NUCLEO-G474RE"),
                    ("fdcan", "G474"),
                    ("lpuart", "G431"),
                    ("nucleo", "G071"),
                ]:
                    await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                    await p.type_text(q)
                    await asyncio.sleep(0.12)
                    hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                    assert any(must_match in h.upper() for h in hits), f"Ctrl+K {q!r} missed {must_match}: {hits}"
                await reset_overlays(p)

                record("M5-1: STM32G0/G4 optgroups (after F1), Part Library badges & Ctrl+K", True)
            except Exception as exc:
                record("M5-1: STM32G0/G4 optgroups (after F1), Part Library badges & Ctrl+K", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M5-2: Starter code, boardModelId/onboardLeds hooks, B1 active_low & Board Info
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                board_checks = [
                    ("nucleo_g071rb", "stm32g0xx_hal.h", "LD4", "true", "128 KB", "36 KB", "64 MHz", "UCPD"),
                    ("nucleo_g431rb", "stm32g4xx_hal.h", "LD2", "false", "128 KB", "32 KB", "170 MHz", "CORDIC"),
                    ("nucleo_g474re", "stm32g4xx_hal.h", "LD2", "false", "512 KB", "128 KB", "170 MHz", "HRTIM"),
                ]
                for bid, exp_hdr, exp_led, exp_alow, exp_flash, exp_ram, exp_clk, exp_unsim in board_checks:
                    await p.js(f"window.__vhalStudio.placeBoard({json.dumps(bid)}, {{ mode: 'replace' }})")
                    await p.wait_for(f"window.__vhalStudio.getActiveBoardId() === {json.dumps(bid)}", timeout=10.0)
                    await asyncio.sleep(0.25)

                    snap = await p.js(f"""(() => {{
                        const code = document.getElementById('code-editor')?.value || '';
                        const modelId = window.__vhalScene3d?.boardModelId?.() || null;
                        const leds = window.__vhalScene3d?.onboardLeds?.() || [];
                        window.__vhalStudio.openToolPanel('board');
                        const b1 = document.querySelector('.tactile-btn[data-btn-id="0"]');
                        const b1ActiveLow = b1 ? b1.dataset.activeLow : null;
                        window.__vhalStudio.closeToolPanel();
                        const infoBtn = document.querySelector('#part-library .palette-item[data-board-id="{bid}"]')?.parentElement?.querySelector('.part-info-btn');
                        infoBtn?.click();
                        const modalOpen = document.getElementById('part-info-modal')?.hidden === false;
                        const modalText = document.getElementById('part-info-body')?.textContent || '';
                        window.VhalClosePartInfo?.();
                        return {{ code, modelId, leds, b1ActiveLow, modalOpen, modalText }};
                    }})()""")

                    assert exp_hdr in snap["code"] and "SystemClock_Config" in snap["code"] and "RCC_PLL_NONE" in snap["code"], (
                        f"{bid} starter code invalid: {snap['code'][:220]!r}"
                    )
                    assert snap["modelId"] == "nucleo64", f"{bid} boardModelId must be nucleo64: {snap['modelId']}"
                    assert len(snap["leds"]) == 1, f"{bid} onboardLeds must have 1 LED: {snap['leds']}"
                    led0 = snap["leds"][0]
                    assert led0["name"] == exp_led and led0["pin"] == "PA5" and led0["role"] == "gpio", (
                        f"{bid} onboardLed mismatch (expected {exp_led}/PA5): {led0}"
                    )
                    assert snap["b1ActiveLow"] == exp_alow, (
                        f"{bid} B1 data-active-low expected {exp_alow!r}, got {snap['b1ActiveLow']!r}"
                    )
                    assert snap["modalOpen"], f"{bid} Board Info modal did not open"
                    for needle in (exp_flash, exp_ram, exp_clk, exp_unsim):
                        assert needle in snap["modalText"], (
                            f"{bid} Board Info missing {needle!r}: {snap['modalText'][:360]}"
                        )

                record("M5-2: Starter code (HSI16), hooks (nucleo64/LD4/LD2), B1 active_low & Board Info", True)
            except Exception as exc:
                record("M5-2: Starter code (HSI16), hooks (nucleo64/LD4/LD2), B1 active_low & Board Info", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M5-3: Default Serial (USART2 on G071, LPUART1 on G431/G474) & H2 Periph LPUART1
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                for bid, exp_ser in [("nucleo_g071rb", "USART2"), ("nucleo_g431rb", "LPUART1"), ("nucleo_g474re", "LPUART1")]:
                    await select_board_via_dropdown(p, bid)
                    ser_snap = await p.js("""(() => {
                        window.__vhalStore?.selectBoard?.(true);
                        window.__vhalStudio.openRightDrawer('inspector');
                        const inspSel = document.querySelector('[data-inspector-serial]');
                        const inspOpts = inspSel ? [...inspSel.options].map(o => ({ v: o.value, t: o.textContent.trim() })) : [];
                        window.__vhalStudio.openToolPanel('wiring');
                        const wireSel = document.querySelector('[data-wiring-key="serial"]');
                        const wireOpts = wireSel ? [...wireSel.options].map(o => ({ v: o.value, t: o.textContent.trim() })) : [];
                        window.__vhalStudio.closeToolPanel();
                        return { inspOpts, wireOpts };
                    })()""")
                    assert any(o["v"] == "" and exp_ser in o["t"] for o in ser_snap["inspOpts"]), (
                        f"{bid} Inspector serial default should mention {exp_ser}: {ser_snap['inspOpts']}"
                    )
                    assert any(o["v"] == exp_ser for o in ser_snap["inspOpts"]), (
                        f"{bid} Inspector serial missing option {exp_ser}: {ser_snap['inspOpts']}"
                    )
                    assert any(o["v"] == "" and exp_ser in o["t"] for o in ser_snap["wireOpts"]), (
                        f"{bid} Wiring serial default should mention {exp_ser}: {ser_snap['wireOpts']}"
                    )

                # On G474: with 01_blink.c (already configures MX_LPUART1_UART_Init), H2 Periph detects LPUART1 from code
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"periph\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="periph"]')
                await p.wait_for(
                    "Boolean(document.querySelector('.config-card[data-periph-name=\"LPUART1\"][data-periph-kind=\"uart\"]'))",
                    timeout=8.0,
                )
                await p.js("window.__vhalStudio.closeToolPanel()")

                # On a fresh blank project with G474 (no UART in starter code yet), H2 Periph shows "+ Bật LPUART1 (115200 baud)"
                await p.js("window.confirm = () => true;")
                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)
                await p.js("window.__vhalStudio.placeBoard('nucleo_g474re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_g474re'", timeout=10.0)
                await asyncio.sleep(0.25)

                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"periph\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="periph"]')
                await p.wait_for("Boolean(document.getElementById('btn-cfg-add-default-uart'))", timeout=8.0)
                btn_txt = await p.js("document.getElementById('btn-cfg-add-default-uart')?.textContent?.trim() || ''")
                assert "LPUART1" in btn_txt, f"Expected + Bật LPUART1 button on G474, got {btn_txt!r}"
                await p.click_sel("#btn-cfg-add-default-uart")
                await p.wait_for(
                    "document.getElementById('pinout-create-modal')?.hidden === false || Boolean(document.querySelector('.config-card[data-periph-name=\"LPUART1\"][data-periph-kind=\"uart\"]'))",
                    timeout=6.0,
                )
                if await p.js("document.getElementById('pinout-create-modal')?.hidden === false"):
                    await p.click_sel("#btn-pinout-create-yes")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-card[data-periph-name=\"LPUART1\"][data-periph-kind=\"uart\"]')) && window.__vhalConfig?.pinout?.()?.periph?.LPUART1?.baud === 115200",
                    timeout=8.0,
                )
                await p.js("window.__vhalStudio.closeToolPanel()")

                record("M5-3: Default Serial (USART2/LPUART1) & H2 Periph LPUART1", True)
            except Exception as exc:
                record("M5-3: Default Serial (USART2/LPUART1) & H2 Periph LPUART1", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M5-4: H2 Clock (PLLR, G0 hides APB2, G4 boost/clock_boost, clock_over)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # 1. G071: PLLR label, no APB2/PCLK2/TIMCLK2, 64 valid, 70 -> clock_over
                await select_board_via_dropdown(p, "nucleo_g071rb")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-p') && document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]'))", timeout=10.0)

                g0_clk = await p.js("""(() => {
                    const pInp = document.getElementById('cfg-clock-p');
                    const pLbl = pInp?.closest('label')?.querySelector('span')?.textContent?.trim() || '';
                    return {
                        pllRole: pInp?.dataset.pllRole || '',
                        pLbl,
                        hasApb2Input: Boolean(document.getElementById('cfg-clock-apb2')),
                        hasBoost: Boolean(document.getElementById('cfg-clock-boost')),
                        hasPclk2Box: Boolean(document.querySelector('.config-clock-box[data-clock-metric="pclk2"]')),
                        hasTimclk2Box: Boolean(document.querySelector('.config-clock-box[data-clock-metric="timclk2"]')),
                    };
                })()""")
                assert g0_clk["pllRole"] == "pllr" and "PLLR" in g0_clk["pLbl"], f"G071 PLLR label/role wrong: {g0_clk}"
                assert not g0_clk["hasApb2Input"] and not g0_clk["hasPclk2Box"] and not g0_clk["hasTimclk2Box"], (
                    f"G071 must hide APB2/PCLK2/TIMCLK2: {g0_clk}"
                )
                assert not g0_clk["hasBoost"], f"G071 must not show G4 boost checkbox: {g0_clk}"

                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '64';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "(document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('64')",
                    timeout=8.0,
                )
                await reset_overlays(p)
                err_64 = await p.js("document.querySelectorAll('.config-clock-err[data-clock-error=\"clock_over\"]').length")
                assert err_64 == 0, f"64 MHz must be valid on G071, got clock_over={err_64}"

                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '70';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeToolPanel()")

                # 2. G431: PLLR label, has APB2 & #cfg-clock-boost, 170 MHz w/o boost -> clock_boost, enable boost -> clear, 180 -> clock_over
                await select_board_via_dropdown(p, "nucleo_g431rb")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-p') && document.getElementById('cfg-clock-boost') && document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]'))", timeout=10.0)

                g4_clk = await p.js("""(() => {
                    const pInp = document.getElementById('cfg-clock-p');
                    const pLbl = pInp?.closest('label')?.querySelector('span')?.textContent?.trim() || '';
                    return {
                        pllRole: pInp?.dataset.pllRole || '',
                        pLbl,
                        hasApb2Input: Boolean(document.getElementById('cfg-clock-apb2')),
                        hasBoost: Boolean(document.getElementById('cfg-clock-boost')),
                        hasPclk2Box: Boolean(document.querySelector('.config-clock-box[data-clock-metric="pclk2"]')),
                    };
                })()""")
                assert g4_clk["pllRole"] == "pllr" and "PLLR" in g4_clk["pLbl"], f"G431 PLLR label/role wrong: {g4_clk}"
                assert g4_clk["hasApb2Input"] and g4_clk["hasBoost"] and g4_clk["hasPclk2Box"], (
                    f"G431 missing APB2/PCLK2/boost controls: {g4_clk}"
                )

                # Configure 170 MHz (HSI /4 *85 /2) with boost OFF -> clock_boost
                await p.js("""(() => {
                    document.getElementById('cfg-clock-source').value = 'pll';
                    document.getElementById('cfg-clock-pll-src').value = 'hsi';
                    document.getElementById('cfg-clock-m').value = '4';
                    document.getElementById('cfg-clock-n').value = '85';
                    document.getElementById('cfg-clock-p').value = '2';
                    document.getElementById('cfg-clock-boost').checked = false;
                    document.getElementById('btn-cfg-clock-apply-pll').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_boost\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # Enable #cfg-clock-boost -> clock_boost clears
                await p.js("""(() => {
                    const cb = document.getElementById('cfg-clock-boost');
                    cb.checked = true;
                    cb.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for(
                    "document.querySelectorAll('.config-clock-err[data-clock-error=\"clock_boost\"]').length === 0 && (document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('170')",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # Set 180 MHz -> clock_over
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '180';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeToolPanel()")

                record("M5-4: H2 Clock PLLR, G0 hides APB2, G4 clock_boost toggle & clock_over", True)
            except Exception as exc:
                record("M5-4: H2 Clock PLLR, G0 hides APB2, G4 clock_boost toggle & clock_over", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M5-5: Run 01_blink on nucleo_g071rb -> LED LD4 (PA5) blinks
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                await select_board_via_dropdown(p, "nucleo_g071rb")
                await select_example_by_substr(p, "01_blink")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('01_blink')",
                    timeout=12.0,
                )
                led_on = await p.wait_for(
                    "window.__vhalScene3d.onboardLeds().some(l => l.name === 'LD4' && l.pin === 'PA5' && l.on === true)",
                    timeout=6.0,
                )
                assert led_on, "G071 LD4 (PA5) never lit during 01_blink"
                await stop_if_running(p)

                record("M5-5: Run 01_blink on nucleo_g071rb -> LD4 (PA5) blinks & Serial output", True)
            except Exception as exc:
                diag = await fail_diag(p)
                await stop_if_running(p)
                record("M5-5: Run 01_blink on nucleo_g071rb -> LD4 (PA5) blinks & Serial output", False, f"{exc} | {diag}")

            # -----------------------------------------------------------------
            # M5-6: CAN transceiver (can_xcvr) on nucleo_g474re & FDCAN labels
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "nucleo_g474re")

                inst_id = await p.js("""(() => {
                    const st = window.__vhalStore;
                    const inst = st.addInstance('can_xcvr');
                    st.selectInstance(inst.id);
                    window.__vhalStudio.openRightDrawer('inspector');
                    window.__vhalStudio.openToolPanel('wiring');
                    return inst.id;
                })()""")
                await p.wait_for(
                    f"Boolean(document.querySelector('[data-inspector-pin=\"txd\"]') && document.querySelector('.wiring-row[data-inst-id=\"{inst_id}\"]'))",
                    timeout=8.0,
                )

                # Inspect default addInstance assignment + Inspector/Wiring labels, then test draft auto-wire button
                can_init = await p.js(f"""(() => {{
                    const st = window.__vhalStore;
                    const id = {json.dumps(inst_id)};
                    const cur = st.getInstance(id);
                    const afterAddTx = st.getInstancePinValue(cur, 'txd') || '';
                    const afterAddRx = st.getInstancePinValue(cur, 'rxd') || '';

                    const inspRoles = [...document.querySelectorAll('[data-inspector-pin]')].map(el => el.dataset.inspectorPin);
                    const txdSel = document.querySelector('[data-inspector-pin="txd"]');
                    const rxdSel = document.querySelector('[data-inspector-pin="rxd"]');
                    const pa12Opt = txdSel ? [...txdSel.options].find(o => o.value === 'PA12')?.textContent?.trim() || '' : '';
                    const pb13Opt = txdSel ? [...txdSel.options].find(o => o.value === 'PB13')?.textContent?.trim() || '' : '';
                    const pa15Opt = txdSel ? [...txdSel.options].find(o => o.value === 'PA15')?.textContent?.trim() || '' : '';
                    const pa11Opt = rxdSel ? [...rxdSel.options].find(o => o.value === 'PA11')?.textContent?.trim() || '' : '';

                    const wireRow = document.querySelector(`.wiring-row[data-inst-id="${{id}}"]`);
                    const wireRoles = wireRow ? [...wireRow.querySelectorAll('select[data-pin-role]')].map(el => el.dataset.pinRole) : [];
                    const wirePa12 = wireRow ? [...(wireRow.querySelector('select[data-pin-role="txd"]')?.options || [])].find(o => o.value === 'PA12')?.textContent?.trim() || '' : '';

                    // Unwire rxd to make draft so Wiring table 'Tự nối tín hiệu' button renders
                    st.setInstancePin(id, 'rxd', '');
                    return {{
                        afterAddTx, afterAddRx,
                        inspRoles, wireRoles,
                        pa12Opt, pb13Opt, pa15Opt, pa11Opt, wirePa12,
                    }};
                }})()""")

                auto_btn_sel = f'.wiring-row[data-inst-id="{inst_id}"] button[data-wiring-action="autowire-{inst_id}"]'
                await p.wait_for(f"Boolean(document.querySelector({json.dumps(auto_btn_sel)}))", timeout=8.0)

                can_after = await p.js(f"""(() => {{
                    const st = window.__vhalStore;
                    const id = {json.dumps(inst_id)};
                    const autoBtn = document.querySelector({json.dumps(auto_btn_sel)});
                    autoBtn?.click();
                    const afterAutoTx = st.getInstancePinValue(st.getInstance(id), 'txd') || '';
                    const afterAutoRx = st.getInstancePinValue(st.getInstance(id), 'rxd') || '';

                    // Miswire rxd to non-CAN PB1, then click Inspector '⚡ Tự nối tín hiệu' to verify mismatch repair
                    st.setInstancePin(id, 'rxd', 'PB1');
                    const badRx = st.getInstancePinValue(st.getInstance(id), 'rxd') || '';
                    const inspAutoBtn = document.querySelector('button[data-inspector-action="autowire"]');
                    inspAutoBtn?.click();
                    const afterRepairTx = st.getInstancePinValue(st.getInstance(id), 'txd') || '';
                    const afterRepairRx = st.getInstancePinValue(st.getInstance(id), 'rxd') || '';
                    window.__vhalStudio.closeToolPanel();

                    const pinFuncPa12 = st.formatPinFunction('main', 'PA12', null, 'can');
                    const pinFuncPa12Default = st.formatPinFunction('main', 'PA12');
                    const pinFuncPa11 = st.formatPinFunction('main', 'PA11', null, 'can');
                    st.removeInstance(id);

                    window.VhalOpenPartInfo?.('can_xcvr');
                    const piText = document.getElementById('part-info-body')?.textContent || '';
                    window.VhalClosePartInfo?.();

                    return {{
                        afterAutoTx, afterAutoRx,
                        badRx, afterRepairTx, afterRepairRx,
                        pinFuncPa12, pinFuncPa12Default, pinFuncPa11, piText,
                    }};
                }})()""")

                can_snap = {**can_init, **can_after}

                assert can_snap["afterAddTx"] == "PA12" and can_snap["afterAddRx"] == "PA11", (
                    f"can_xcvr addInstance default should pick FDCAN1 PA12/PA11: {can_snap}"
                )
                assert set(can_snap["inspRoles"]) == {"txd", "rxd"}, (
                    f"Inspector can_xcvr must only expose txd/rxd (filter link:true CANH/CANL): {can_snap['inspRoles']}"
                )
                assert set(can_snap["wireRoles"]) == {"txd", "rxd"}, (
                    f"Wiring can_xcvr must only expose txd/rxd (filter link:true CANH/CANL): {can_snap['wireRoles']}"
                )
                assert "FDCAN1_TX" in can_snap["pa12Opt"] and "FDCAN1_TX" in can_snap["wirePa12"], (
                    f"PA12 TXD option must show FDCAN1_TX: {can_snap}"
                )
                assert "FDCAN2_TX" in can_snap["pb13Opt"] and "FDCAN3_TX" in can_snap["pa15Opt"], (
                    f"G474 TXD options must show FDCAN2_TX / FDCAN3_TX: {can_snap}"
                )
                assert "FDCAN1_RX" in can_snap["pa11Opt"], f"PA11 RXD option must show FDCAN1_RX: {can_snap}"
                assert can_snap["pinFuncPa12"] == "PA12 · FDCAN1 TX", f"formatPinFunction(PA12, can) wrong: {can_snap['pinFuncPa12']}"
                assert can_snap["pinFuncPa12Default"] == "PA12 · FDCAN1 TX", f"formatPinFunction(PA12) wrong: {can_snap['pinFuncPa12Default']}"
                assert can_snap["pinFuncPa11"] == "PA11 · FDCAN1 RX", f"formatPinFunction(PA11, can) wrong: {can_snap['pinFuncPa11']}"
                assert can_snap["afterAutoTx"] == "PA12" and can_snap["afterAutoRx"] == "PA11", (
                    f"can_xcvr Wiring auto-wire should pick FDCAN1 PA12/PA11: {can_snap}"
                )
                assert can_snap["badRx"] == "PB1" and can_snap["afterRepairTx"] == "PA12" and can_snap["afterRepairRx"] == "PA11", (
                    f"can_xcvr Inspector auto-wire should repair PA12/PB1 -> PA12/PA11: {can_snap}"
                )
                assert "FDCAN" in can_snap["piText"] and "G071" in can_snap["piText"], (
                    f"Part Info can_xcvr must mention FDCAN and G071: {can_snap['piText'][:300]}"
                )
                assert len(p.errors) == 0, f"Console/Runtime JS errors: {p.errors[:5]}"

                record("M5-6: can_xcvr link:true filter, FDCAN1..3 labels, auto-wire, partinfo & 0 JS errors", True)
            except Exception as exc:
                record("M5-6: can_xcvr link:true filter, FDCAN1..3 labels, auto-wire, partinfo & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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

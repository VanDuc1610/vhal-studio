"""Phase M6 STM32 H7 & H5 (NUCLEO-H743ZI2, NUCLEO-H563ZI) Acceptance Test (PROJECT_SPEC.md §41).

Verifies M6 boards and UI behaviors in U1 layout at 1366x768 via CDP:
  M6-1: #board-select <optgroup data-board-family="stm32h7"|"stm32h5"> placed after stm32g4,
        Part Library subheads/items/badges (H7/H5), and Ctrl+K keywords
        (h7, h743, stm32h7, nucleo144, 480mhz, cortex-m7, h5, h563, stm32h5, 250mhz, cortex-m33),
        plus regression check that searching "nucleo64" does NOT match Nucleo-144 boards.
  M6-2: Starter code (H743 stm32h7xx_hal.h + HAL_PWREx_ConfigSupply + SystemClock_Config;
        H563 stm32h5xx_hal.h + SystemClock_Config without HAL_PWREx_ConfigSupply),
        3D/2D hooks boardModelId() === "nucleo144", .wb2d-board[data-board-model="nucleo144"],
        onboardLeds() (3 LEDs: H743 PB0/PE1/PB14, H563 PB0/PF4/PG4, green/yellow/red),
        B1 data-active-low="false", Serial USART3 default, and Board Info modal (Flash/RAM/clock/ADC/unsimulated).
  M6-3: ADC 16-bit on H743 (slider max=4095, readout 65535 (3.30V) at max with data-adc-bits="16"
        and data-adc-val="65535", H2 Periph ADC dropdown has 16 & 14) vs ADC 12-bit on H563
        (readout 4095 (3.30V) with data-adc-bits="12"), plus Part Info can_xcvr & pot updates.
  M6-4: H2 Clock:
        - H743: reset 64 MHz, csi in source/pll_src, #cfg-clock-apb3/#cfg-clock-apb4/#cfg-clock-vos
          (labels from vos_limits), pclk3/pclk4 metrics, 480 MHz VOS0 valid, VOS1 -> clock_vos,
          VOS0 -> clears, >480 MHz -> clock_over.
        - H563: reset 32 MHz, #cfg-clock-apb3/#cfg-clock-vos/#cfg-clock-hsidiv, NO #cfg-clock-apb4
          and NO pclk4, 250 MHz VOS0 valid, VOS1 -> clock_vos, VOS0 -> clears, >250 MHz -> clock_over.
  M6-5: Engine toggle & emulator.reason:
        - H743: available:true shows #engine-toggle-wrap; simulated available:false + reason hides
          toggle and displays reason in Inspector & Board Info modal (restored afterward).
        - H563: #engine-toggle-wrap hidden, Inspector & Board Info modal display emulator.reason.
  M6-6: Run 01_blink on nucleo_h743zi2 and nucleo_h563zi -> Serial output & LD1 (PB0) blinks on;
        0 console/runtime JS errors across the suite.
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
PORT = 8044
CDP_PORT = 9504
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
                codeHead: (ed?.value || '').slice(0, 120),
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
    lock_path.write_text("gemini-m6\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-m6-", dir=str(REPO / ".agent_tmp"))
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

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBoards?.length >= 25)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # M6-1: STM32H7 / STM32H5 optgroups (after STM32G4), Part Library & Ctrl+K
            #       (including nucleo64 NOT matching Nucleo-144 boards)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await asyncio.sleep(0.15)

                grp = await p.js("""(() => {
                    const sel = document.getElementById('board-select');
                    const ogs = [...(sel?.querySelectorAll('optgroup') || [])];
                    const order = ogs.map(o => o.dataset.boardFamily || '');
                    const h7Og = sel?.querySelector('optgroup[data-board-family="stm32h7"]');
                    const h5Og = sel?.querySelector('optgroup[data-board-family="stm32h5"]');
                    const h7Vals = h7Og ? [...h7Og.querySelectorAll('option')].map(o => o.value) : [];
                    const h5Vals = h5Og ? [...h5Og.querySelectorAll('option')].map(o => o.value) : [];
                    const subH7 = document.querySelector('#part-library .palette-subhead[data-board-family="stm32h7"]');
                    const subH5 = document.querySelector('#part-library .palette-subhead[data-board-family="stm32h5"]');
                    const itemH7 = document.querySelector('#part-library .palette-item[data-board-id="nucleo_h743zi2"]');
                    const itemH5 = document.querySelector('#part-library .palette-item[data-board-id="nucleo_h563zi"]');
                    return {
                        order,
                        h7Label: h7Og?.label || '',
                        h5Label: h5Og?.label || '',
                        h7Vals,
                        h5Vals,
                        subH7: subH7?.textContent?.trim() || '',
                        subH5: subH5?.textContent?.trim() || '',
                        badgeH7: itemH7?.querySelector('.palette-thumb')?.textContent?.trim() || '',
                        badgeH5: itemH5?.querySelector('.palette-thumb')?.textContent?.trim() || '',
                    };
                })()""")

                assert grp["h7Label"] == "STM32H7" and "nucleo_h743zi2" in grp["h7Vals"], f"Bad H7 optgroup: {grp}"
                assert grp["h5Label"] == "STM32H5" and "nucleo_h563zi" in grp["h5Vals"], f"Bad H5 optgroup: {grp}"
                assert grp["order"].index("stm32g4") < grp["order"].index("stm32h7") < grp["order"].index("stm32h5"), (
                    f"STM32H7/H5 must appear after STM32G4: {grp['order']}"
                )
                assert grp["subH7"] == "STM32H7" and grp["subH5"] == "STM32H5", f"Missing palette subheads: {grp}"
                assert grp["badgeH7"] == "H7" and grp["badgeH5"] == "H5", f"Wrong H7/H5 palette badges: {grp}"

                # Part Library search "nucleo64" must NOT include H743 or H563
                pal_n64 = await p.js("""(() => {
                    const inp = document.getElementById('palette-search');
                    if (!inp) return null;
                    inp.value = 'nucleo64';
                    inp.dispatchEvent(new Event('input', { bubbles: true }));
                    const ids = [...document.querySelectorAll('#part-library .palette-item[data-board-id]')].map(el => el.dataset.boardId);
                    inp.value = '';
                    inp.dispatchEvent(new Event('input', { bubbles: true }));
                    return ids;
                })()""")
                assert pal_n64 is not None and "nucleo_f446re" in pal_n64, f"Palette nucleo64 missing F446: {pal_n64}"
                assert "nucleo_h743zi2" not in pal_n64 and "nucleo_h563zi" not in pal_n64, (
                    f"Palette nucleo64 leaked Nucleo-144 boards: {pal_n64}"
                )

                # Ctrl+K keywords
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false", timeout=4.0)
                for q, must_match in [
                    ("h7", "H743"),
                    ("h743", "NUCLEO-H743ZI2"),
                    ("stm32h7", "H743"),
                    ("480mhz", "H743"),
                    ("cortex-m7", "H743"),
                    ("nucleo144", "H743"),
                    ("nucleo144", "H563"),
                    ("h5", "H563"),
                    ("h563", "NUCLEO-H563ZI"),
                    ("stm32h5", "H563"),
                    ("250mhz", "H563"),
                    ("cortex-m33", "H563"),
                ]:
                    await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                    await p.type_text(q)
                    await asyncio.sleep(0.1)
                    hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                    assert any(must_match in h.upper() for h in hits), f"Ctrl+K {q!r} missed {must_match}: {hits}"

                # Ctrl+K "nucleo64" must NOT match H743 or H563
                await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                await p.type_text("nucleo64")
                await asyncio.sleep(0.12)
                n64_hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                assert any("F446" in h.upper() or "G474" in h.upper() for h in n64_hits), (
                    f"Ctrl+K 'nucleo64' should match Nucleo-64 boards: {n64_hits}"
                )
                assert not any("H743" in h.upper() or "H563" in h.upper() for h in n64_hits), (
                    f"Ctrl+K 'nucleo64' must NOT match Nucleo-144 boards: {n64_hits}"
                )
                await reset_overlays(p)

                record("M6-1: STM32H7/H5 optgroups (after G4), Part Library badges & Ctrl+K (nucleo64 fixed)", True)
            except Exception as exc:
                record("M6-1: STM32H7/H5 optgroups (after G4), Part Library badges & Ctrl+K (nucleo64 fixed)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M6-2: Starter code, nucleo144 3D/2D model, 3 LEDs, B1 active_low,
            #       Serial USART3 & Board Info (H743 & H563)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                board_checks = [
                    (
                        "nucleo_h743zi2",
                        "stm32h7xx_hal.h",
                        True,
                        [("LD1", "PB0", "#22c55e"), ("LD2", "PE1", "#eab308"), ("LD3", "PB14", "#ef4444")],
                        ("2 MB", "1 MB", "480 MHz", "16-bit", "Ethernet"),
                    ),
                    (
                        "nucleo_h563zi",
                        "stm32h5xx_hal.h",
                        False,
                        [("LD1", "PB0", "#22c55e"), ("LD2", "PF4", "#eab308"), ("LD3", "PG4", "#ef4444")],
                        ("2 MB", "640 KB", "250 MHz", "12-bit", "Ethernet"),
                    ),
                ]
                for bid, exp_hdr, expect_ldo_supply, exp_leds, exp_info_tokens in board_checks:
                    await p.js(f"window.__vhalStudio.placeBoard({json.dumps(bid)}, {{ mode: 'replace' }})")
                    await p.wait_for(f"window.__vhalStudio.getActiveBoardId() === {json.dumps(bid)}", timeout=10.0)
                    await asyncio.sleep(0.25)

                    snap = await p.js(f"""(() => {{
                        const code = document.getElementById('code-editor')?.value || '';
                        const modelId = window.__vhalScene3d?.boardModelId?.() || null;
                        const leds = window.__vhalScene3d?.onboardLeds?.() || [];

                        // Check 2D board model attribute as well
                        const btn2d = document.getElementById('btn-view-2d');
                        const btn3d = document.getElementById('btn-view-3d');
                        const was3d = btn3d?.classList.contains('active');
                        btn2d?.click();
                        const wb2dModel = document.querySelector('.wb2d-board')?.dataset.boardModel || '';
                        if (was3d) btn3d?.click();

                        // Virtual Board B1 active_low
                        window.__vhalStudio.openToolPanel('board');
                        const b1 = document.querySelector('.tactile-btn[data-btn-id="0"]');
                        const b1ActiveLow = b1 ? b1.dataset.activeLow : null;
                        window.__vhalStudio.closeToolPanel();

                        // Serial default USART3 in Inspector & Wiring
                        window.__vhalStore?.selectBoard?.(true);
                        window.__vhalStudio.openRightDrawer('inspector');
                        const inspSel = document.querySelector('[data-inspector-serial]');
                        const inspOpts = inspSel ? [...inspSel.options].map(o => ({{ v: o.value, t: o.textContent.trim() }})) : [];
                        const inspSpecs = document.querySelector('.inspector-board-specs')?.textContent?.trim() || '';
                        window.__vhalStudio.openToolPanel('wiring');
                        const wireSel = document.querySelector('[data-wiring-key="serial"]');
                        const wireOpts = wireSel ? [...wireSel.options].map(o => ({{ v: o.value, t: o.textContent.trim() }})) : [];
                        window.__vhalStudio.closeToolPanel();

                        // Board Info modal
                        const infoBtn = document.querySelector('#part-library .palette-item[data-board-id="{bid}"]')?.parentElement?.querySelector('.part-info-btn');
                        infoBtn?.click();
                        const modalOpen = document.getElementById('part-info-modal')?.hidden === false;
                        const modalText = document.getElementById('part-info-body')?.textContent || '';
                        window.VhalClosePartInfo?.();

                        return {{
                            code, modelId, wb2dModel, leds, b1ActiveLow,
                            inspOpts, inspSpecs, wireOpts, modalOpen, modalText,
                        }};
                    }})()""")

                    assert exp_hdr in snap["code"] and "SystemClock_Config" in snap["code"] and "RCC_PLL_NONE" in snap["code"], (
                        f"{bid} starter code invalid: {snap['code'][:260]!r}"
                    )
                    if expect_ldo_supply:
                        assert "HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY)" in snap["code"], (
                            f"{bid} starter missing HAL_PWREx_ConfigSupply"
                        )
                    else:
                        assert "HAL_PWREx_ConfigSupply" not in snap["code"], (
                            f"{bid} starter must NOT contain HAL_PWREx_ConfigSupply"
                        )

                    assert snap["modelId"] == "nucleo144", f"{bid} 3D boardModelId must be nucleo144: {snap['modelId']}"
                    assert snap["wb2dModel"] == "nucleo144", f"{bid} 2D data-board-model must be nucleo144: {snap['wb2dModel']}"
                    assert len(snap["leds"]) == 3, f"{bid} onboardLeds must have 3 LEDs: {snap['leds']}"
                    got_leds = [(l.get("name"), l.get("pin"), str(l.get("color", "")).lower()) for l in snap["leds"]]
                    assert got_leds == exp_leds, f"{bid} onboardLeds mismatch: expected {exp_leds}, got {got_leds}"

                    assert snap["b1ActiveLow"] == "false", (
                        f"{bid} B1 data-active-low expected 'false', got {snap['b1ActiveLow']!r}"
                    )
                    assert any(o["v"] == "" and "USART3" in o["t"] for o in snap["inspOpts"]), (
                        f"{bid} Inspector serial default should mention USART3: {snap['inspOpts']}"
                    )
                    assert any(o["v"] == "" and "USART3" in o["t"] for o in snap["wireOpts"]), (
                        f"{bid} Wiring serial default should mention USART3: {snap['wireOpts']}"
                    )
                    assert snap["modalOpen"], f"{bid} Board Info modal did not open"
                    for needle in exp_info_tokens:
                        assert needle in snap["modalText"], (
                            f"{bid} Board Info missing {needle!r}: {snap['modalText'][:400]}"
                        )
                    if bid == "nucleo_h743zi2":
                        assert "ADC 16-bit" in snap["inspSpecs"], f"H743 Inspector specs missing ADC 16-bit: {snap['inspSpecs']}"

                record("M6-2: Starter, nucleo144 3D/2D, 3 LEDs, B1 active_low=false, USART3 & Board Info", True)
            except Exception as exc:
                record("M6-2: Starter, nucleo144 3D/2D, 3 LEDs, B1 active_low=false, USART3 & Board Info", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M6-3: ADC 16-bit (H743) vs 12-bit (H563), H2 Periph ADC dropdown & Part Info
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # H743 03_adc_pwm -> ADC 16-bit readout & H2 Periph ADC dropdown
                await select_board_via_dropdown(p, "nucleo_h743zi2")
                await select_example_by_substr(p, "03_adc_pwm")
                await asyncio.sleep(0.2)

                h7_adc = await p.js("""(() => {
                    window.__vhalStudio.openToolPanel('board');
                    const sub = document.getElementById('adc-subtitle')?.textContent?.trim() || '';
                    const slider = document.querySelector('#adc-bank .adc-slider');
                    const readout = document.querySelector('#adc-bank .adc-readout');
                    const sliderMax = slider?.max || '';

                    slider.value = '4095';
                    slider.dispatchEvent(new Event('input', { bubbles: true }));
                    const maxText = readout?.textContent?.trim() || '';
                    const maxBits = readout?.dataset.adcBits || '';
                    const maxVal = readout?.dataset.adcVal || '';

                    slider.value = '2048';
                    slider.dispatchEvent(new Event('input', { bubbles: true }));
                    const midVal = readout?.dataset.adcVal || '';

                    slider.value = '0';
                    slider.dispatchEvent(new Event('input', { bubbles: true }));
                    const minVal = readout?.dataset.adcVal || '';
                    window.__vhalStudio.closeToolPanel();

                    return { sub, sliderMax, maxText, maxBits, maxVal, midVal, minVal };
                })()""")

                assert "16-bit (0..65535" in h7_adc["sub"], f"H743 #adc-subtitle wrong: {h7_adc}"
                assert h7_adc["sliderMax"] == "4095", f"H743 ADC slider max must stay 4095: {h7_adc}"
                assert h7_adc["maxBits"] == "16" and h7_adc["maxVal"] == "65535" and "65535 (3.30V)" in h7_adc["maxText"], (
                    f"H743 ADC max readout wrong: {h7_adc}"
                )
                assert h7_adc["midVal"] == "32776" and h7_adc["minVal"] == "0", f"H743 ADC formula mismatch: {h7_adc}"

                # H2 Periph ADC dropdown on H743 must include 16 and 14
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"periph\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="periph"]')
                await p.wait_for("Boolean(document.querySelector('.config-card[data-periph-kind=\"adc\"] select[data-periph-field=\"bits\"]'))", timeout=8.0)
                h7_adc_opts = await p.js("""(() => {
                    const sel = document.querySelector('.config-card[data-periph-kind="adc"] select[data-periph-field="bits"]');
                    const specsTxt = document.getElementById('config-board-specs')?.textContent || '';
                    window.__vhalStudio.closeToolPanel();
                    return {
                        opts: sel ? [...sel.options].map(o => o.value) : [],
                        specsTxt,
                    };
                })()""")
                assert "16" in h7_adc_opts["opts"] and "14" in h7_adc_opts["opts"], (
                    f"H743 H2 ADC resolution dropdown missing 16/14: {h7_adc_opts}"
                )
                assert "ADC 16-bit" in h7_adc_opts["specsTxt"], f"#config-board-specs missing ADC 16-bit: {h7_adc_opts}"

                # H563 03_adc_pwm -> ADC 12-bit readout 4095 (3.30V)
                await select_board_via_dropdown(p, "nucleo_h563zi")
                await select_example_by_substr(p, "03_adc_pwm")
                await asyncio.sleep(0.2)

                h5_adc = await p.js("""(() => {
                    window.__vhalStudio.openToolPanel('board');
                    const sub = document.getElementById('adc-subtitle')?.textContent?.trim() || '';
                    const slider = document.querySelector('#adc-bank .adc-slider');
                    const readout = document.querySelector('#adc-bank .adc-readout');
                    slider.value = '4095';
                    slider.dispatchEvent(new Event('input', { bubbles: true }));
                    const maxText = readout?.textContent?.trim() || '';
                    const maxBits = readout?.dataset.adcBits || '';
                    const maxVal = readout?.dataset.adcVal || '';
                    slider.value = '0';
                    slider.dispatchEvent(new Event('input', { bubbles: true }));
                    window.__vhalStudio.closeToolPanel();

                    window.VhalOpenPartInfo?.('can_xcvr');
                    const canPi = document.getElementById('part-info-body')?.textContent || '';
                    window.VhalClosePartInfo?.();
                    window.VhalOpenPartInfo?.('pot');
                    const potPi = document.getElementById('part-info-body')?.textContent || '';
                    window.VhalClosePartInfo?.();

                    return { sub, maxText, maxBits, maxVal, canPi, potPi };
                })()""")
                assert "12-bit (0..4095" in h5_adc["sub"], f"H563 #adc-subtitle wrong: {h5_adc}"
                assert h5_adc["maxBits"] == "12" and h5_adc["maxVal"] == "4095" and "4095 (3.30V)" in h5_adc["maxText"], (
                    f"H563 ADC 12-bit max readout wrong: {h5_adc}"
                )
                assert "STM32H7" in h5_adc["canPi"] and "FDCAN1–2" in h5_adc["canPi"], (
                    f"Part Info can_xcvr must mention STM32H7 FDCAN1–2: {h5_adc['canPi'][:320]}"
                )
                assert "16-bit" in h5_adc["potPi"] and "65535" in h5_adc["potPi"], (
                    f"Part Info pot must mention 16-bit / 65535: {h5_adc['potPi'][:320]}"
                )

                record("M6-3: ADC 16-bit (H743 65535 + H2 16/14) vs 12-bit (H563 4095) & Part Info", True)
            except Exception as exc:
                record("M6-3: ADC 16-bit (H743 65535 + H2 16/14) vs 12-bit (H563 4095) & Part Info", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M6-4: H2 Clock (H743 apb3/apb4/vos/csi/clock_vos/clock_over &
            #                 H563 no apb4, hsidiv, reset 32 MHz, 250 MHz VOS1 -> clock_vos)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # 1. H743
                await select_board_via_dropdown(p, "nucleo_h743zi2")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for(
                    "Boolean(document.getElementById('cfg-clock-vos') && document.getElementById('cfg-clock-apb4') && document.querySelector('.config-clock-box[data-clock-metric=\"pclk4\"]'))",
                    timeout=10.0,
                )

                h7_clk = await p.js("""(() => {
                    const srcOpts = [...(document.getElementById('cfg-clock-source')?.options || [])].map(o => o.value);
                    const pllSrcOpts = [...(document.getElementById('cfg-clock-pll-src')?.options || [])].map(o => o.value);
                    const vosOpts = [...(document.getElementById('cfg-clock-vos')?.options || [])].map(o => ({ v: o.value, t: o.textContent.trim() }));
                    const pInp = document.getElementById('cfg-clock-p');
                    const qInp = document.getElementById('cfg-clock-q');
                    const sysBox = document.querySelector('.config-clock-box[data-clock-metric="sysclk"]')?.textContent || '';
                    return {
                        srcOpts, pllSrcOpts, vosOpts,
                        pMin: pInp?.min, pMax: pInp?.max,
                        hasQ: Boolean(qInp),
                        hasApb3: Boolean(document.getElementById('cfg-clock-apb3')),
                        hasApb4: Boolean(document.getElementById('cfg-clock-apb4')),
                        hasPclk3: Boolean(document.querySelector('.config-clock-box[data-clock-metric="pclk3"]')),
                        hasPclk4: Boolean(document.querySelector('.config-clock-box[data-clock-metric="pclk4"]')),
                        sysBox,
                    };
                })()""")

                assert "csi" in h7_clk["srcOpts"] and "csi" in h7_clk["pllSrcOpts"], f"H743 missing CSI source: {h7_clk}"
                assert h7_clk["hasApb3"] and h7_clk["hasApb4"] and h7_clk["hasPclk3"] and h7_clk["hasPclk4"], (
                    f"H743 missing APB3/APB4/PCLK3/PCLK4: {h7_clk}"
                )
                assert h7_clk["pMin"] == "1" and h7_clk["pMax"] == "128" and h7_clk["hasQ"], f"H743 DIVP1/Q wrong: {h7_clk}"
                assert any(o["v"] == "0" and "480" in o["t"] for o in h7_clk["vosOpts"]) and any(
                    o["v"] == "1" and "400" in o["t"] for o in h7_clk["vosOpts"]
                ), f"H743 VOS labels not populated from vos_limits: {h7_clk['vosOpts']}"
                assert "64" in h7_clk["sysBox"], f"H743 reset SYSCLK should show 64 MHz: {h7_clk['sysBox']}"

                # Apply 480 MHz (valid at VOS0)
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '480';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "(document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('480') && document.getElementById('cfg-clock-vos')?.value === '0'",
                    timeout=8.0,
                )
                await reset_overlays(p)
                err_480_vos0 = await p.js("document.querySelectorAll('.config-clock-err').length")
                assert err_480_vos0 == 0, f"H743 480 MHz VOS0 should have 0 errors, got {err_480_vos0}"

                # Switch #cfg-clock-vos to 1 (VOS1) -> clock_vos error
                await p.js("""(() => {
                    const sel = document.getElementById('cfg-clock-vos');
                    sel.value = '1';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_vos\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # Switch #cfg-clock-vos back to 0 (VOS0) -> clock_vos clears
                await p.js("""(() => {
                    const sel = document.getElementById('cfg-clock-vos');
                    sel.value = '0';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for(
                    "document.querySelectorAll('.config-clock-err[data-clock-error=\"clock_vos\"]').length === 0 && (document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('480')",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # > 480 MHz -> clock_over
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '500';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeToolPanel()")

                # 2. H563: reset 32 MHz, no apb4/pclk4, has hsidiv & apb3/pclk3, 250 MHz VOS1 -> clock_vos, VOS0 -> clears, >250 -> clock_over
                await select_board_via_dropdown(p, "nucleo_h563zi")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for(
                    "Boolean(document.getElementById('cfg-clock-vos') && document.getElementById('cfg-clock-apb3') && document.querySelector('.config-clock-box[data-clock-metric=\"pclk3\"]'))",
                    timeout=10.0,
                )

                h5_clk = await p.js("""(() => {
                    const vosOpts = [...(document.getElementById('cfg-clock-vos')?.options || [])].map(o => ({ v: o.value, t: o.textContent.trim() }));
                    const hsidivEl = document.getElementById('cfg-clock-hsidiv');
                    const sysBox = document.querySelector('.config-clock-box[data-clock-metric="sysclk"]')?.textContent || '';
                    return {
                        vosOpts,
                        hasHsidiv: Boolean(hsidivEl),
                        hsidivVal: hsidivEl?.value || '',
                        hasApb3: Boolean(document.getElementById('cfg-clock-apb3')),
                        hasApb4: Boolean(document.getElementById('cfg-clock-apb4')),
                        hasPclk3: Boolean(document.querySelector('.config-clock-box[data-clock-metric="pclk3"]')),
                        hasPclk4: Boolean(document.querySelector('.config-clock-box[data-clock-metric="pclk4"]')),
                        sysBox,
                    };
                })()""")

                assert h5_clk["hasApb3"] and h5_clk["hasPclk3"], f"H563 missing APB3/PCLK3: {h5_clk}"
                assert not h5_clk["hasApb4"] and not h5_clk["hasPclk4"], f"H563 must hide APB4/PCLK4: {h5_clk}"
                assert h5_clk["hasHsidiv"] and h5_clk["hsidivVal"] == "2", f"H563 HSIDIV should exist with default 2: {h5_clk}"
                assert "32" in h5_clk["sysBox"], f"H563 reset SYSCLK should show 32 MHz: {h5_clk['sysBox']}"
                assert any(o["v"] == "0" and "250" in o["t"] for o in h5_clk["vosOpts"]) and any(
                    o["v"] == "1" and "200" in o["t"] for o in h5_clk["vosOpts"]
                ), f"H563 VOS labels not populated from vos_limits: {h5_clk['vosOpts']}"

                # Apply 250 MHz (valid at VOS0)
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '250';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "(document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('250') && document.getElementById('cfg-clock-vos')?.value === '0'",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # Switch #cfg-clock-vos to 1 -> clock_vos
                await p.js("""(() => {
                    const sel = document.getElementById('cfg-clock-vos');
                    sel.value = '1';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_vos\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # Switch #cfg-clock-vos back to 0 -> clears
                await p.js("""(() => {
                    const sel = document.getElementById('cfg-clock-vos');
                    sel.value = '0';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for(
                    "document.querySelectorAll('.config-clock-err[data-clock-error=\"clock_vos\"]').length === 0",
                    timeout=8.0,
                )
                await reset_overlays(p)

                # > 250 MHz -> clock_over
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '260';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))",
                    timeout=8.0,
                )
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeToolPanel()")

                record("M6-4: H2 Clock H743 (apb3/4, csi, VOS, clock_vos, >480) & H563 (no apb4, hsidiv, 32 MHz, VOS)", True)
            except Exception as exc:
                record("M6-4: H2 Clock H743 (apb3/4, csi, VOS, clock_vos, >480) & H563 (no apb4, hsidiv, 32 MHz, VOS)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M6-5: Engine toggle (available:true vs available:false + reason on H743 & H563)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # H743: check real state, then simulate available:false + reason, then restore
                await select_board_via_dropdown(p, "nucleo_h743zi2")
                h7_eng = await p.js("""(() => {
                    const prof = window.__vhalStore?.profile;
                    const origEmu = prof?.emulator ? JSON.parse(JSON.stringify(prof.emulator)) : null;
                    const realAvailable = Boolean(origEmu?.available);
                    const realHidden = document.getElementById('engine-toggle-wrap')?.hidden;

                    // Test simulated available:true first if host lacks HAL, or verify real true
                    prof.emulator = { emulator: 'renode', available: true, features: ['gpio', 'uart'] };
                    window.__vhalStudio.refreshEngineUI();
                    const trueHidden = document.getElementById('engine-toggle-wrap')?.hidden;

                    // Simulate available:false + reason
                    const fakeReason = 'Chưa có HAL STM32H7 (giả lập kiểm thử M6).';
                    prof.emulator = { emulator: 'renode', available: false, features: [], reason: fakeReason };
                    window.__vhalStudio.refreshEngineUI();
                    window.__vhalStore?.selectBoard?.(true);
                    window.__vhalStudio.openRightDrawer('inspector');
                    const falseHidden = document.getElementById('engine-toggle-wrap')?.hidden;
                    const inspReason = document.querySelector('[data-engine-reason]')?.textContent || '';
                    const infoBtn = document.querySelector('#part-library .palette-item[data-board-id="nucleo_h743zi2"]')?.parentElement?.querySelector('.part-info-btn');
                    infoBtn?.click();
                    const modalReason = document.getElementById('part-info-body')?.textContent || '';
                    window.VhalClosePartInfo?.();

                    // Restore original emulator metadata
                    prof.emulator = origEmu;
                    window.__vhalStudio.refreshEngineUI();
                    const restoredHidden = document.getElementById('engine-toggle-wrap')?.hidden;

                    return {
                        realAvailable, realHidden, trueHidden, falseHidden,
                        inspReason, modalReason, fakeReason, restoredHidden,
                    };
                })()""")

                assert h7_eng["trueHidden"] is False, f"H743 toggle must be visible when available:true: {h7_eng}"
                assert h7_eng["falseHidden"] is True, f"H743 toggle must hide when available:false: {h7_eng}"
                assert h7_eng["fakeReason"] in h7_eng["inspReason"], (
                    f"H743 Inspector must show emulator.reason: {h7_eng['inspReason']!r}"
                )
                assert h7_eng["fakeReason"] in h7_eng["modalReason"], (
                    f"H743 Board Info modal must show emulator.reason: {h7_eng['modalReason'][:360]!r}"
                )
                assert h7_eng["restoredHidden"] == (not h7_eng["realAvailable"]), (
                    f"H743 toggle state mismatch after restore: {h7_eng}"
                )

                # H563: always native-only (available:false + reason)
                await select_board_via_dropdown(p, "nucleo_h563zi")
                h5_eng = await p.js("""(() => {
                    const prof = window.__vhalStore?.profile;
                    const toggleHidden = document.getElementById('engine-toggle-wrap')?.hidden;
                    window.__vhalStore?.selectBoard?.(true);
                    window.__vhalStudio.openRightDrawer('inspector');
                    const inspReason = document.querySelector('[data-engine-reason]')?.textContent || '';
                    const infoBtn = document.querySelector('#part-library .palette-item[data-board-id="nucleo_h563zi"]')?.parentElement?.querySelector('.part-info-btn');
                    infoBtn?.click();
                    const modalText = document.getElementById('part-info-body')?.textContent || '';
                    window.VhalClosePartInfo?.();
                    return {
                        available: Boolean(prof?.emulator?.available),
                        reason: String(prof?.emulator?.reason || ''),
                        toggleHidden,
                        inspReason,
                        modalText,
                    };
                })()""")

                assert h5_eng["available"] is False and h5_eng["toggleHidden"] is True, (
                    f"H563 must hide engine toggle: {h5_eng}"
                )
                assert h5_eng["reason"] and h5_eng["reason"] in h5_eng["inspReason"] and h5_eng["reason"] in h5_eng["modalText"], (
                    f"H563 must display emulator.reason in Inspector and Board Info modal: {h5_eng}"
                )

                record("M6-5: Engine toggle (H743 available:true / simulated false+reason & H563 native-only reason)", True)
            except Exception as exc:
                record("M6-5: Engine toggle (H743 available:true / simulated false+reason & H563 native-only reason)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M6-6: Run 01_blink on H743 & H563 -> LD1 (PB0) blinks & Serial output; 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                for bid, exp_serial_tag in [("nucleo_h743zi2", "NUCLEO-H743ZI2"), ("nucleo_h563zi", "NUCLEO-H563ZI")]:
                    await select_board_via_dropdown(p, bid)
                    await select_example_by_substr(p, "01_blink")
                    await p.click_sel("#btn-run")
                    await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                    await p.wait_for(
                        f"(document.getElementById('serial-output')?.textContent || '').includes({json.dumps(exp_serial_tag)})",
                        timeout=12.0,
                    )
                    led_on = await p.wait_for(
                        "window.__vhalScene3d.onboardLeds().some(l => l.name === 'LD1' && l.pin === 'PB0' && l.on === true)",
                        timeout=6.0,
                    )
                    assert led_on, f"{bid} LD1 (PB0) never lit during 01_blink"
                    await stop_if_running(p)

                assert len(p.errors) == 0, f"Console/Runtime JS errors: {p.errors[:5]}"
                record("M6-6: Run 01_blink on H743 & H563 -> LD1 (PB0) blinks, Serial output & 0 JS errors", True)
            except Exception as exc:
                diag = await fail_diag(p)
                await stop_if_running(p)
                record("M6-6: Run 01_blink on H743 & H563 -> LD1 (PB0) blinks, Serial output & 0 JS errors", False, f"{exc} | {diag}")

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

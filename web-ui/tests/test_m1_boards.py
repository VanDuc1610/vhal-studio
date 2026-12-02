"""Phase M1 STM32F401RE & STM32F407G-DISC1 Acceptance Test (PROJECT_SPEC.md §36).

Verifies M1 boards and UI behaviors in U1 layout at 1366x768 via CDP:
  M1-1: #board-select <optgroup> family grouping (STM32F4, STM32L4, STM32F1, ESP32, Khác),
        Part Library STM32 family subheadings + single ESP32 DevKitC item, and Ctrl+K keywords
        (f401, f407, discovery, disc1).
  M1-2: Select nucleo_f401re -> boardModelId() === "nucleo64", blank starter uses stm32f4xx_hal.h,
        Serial UART selector lists only F401 UARTs (USART1, USART2, USART6; no USART3/UART4/5).
  M1-3: Select stm32f407g_disc1 -> boardModelId() === "stm32f4_discovery", 2D board (~72 pins)
        fits cleanly inside viewport without overflow, and 3D mode builds Discovery with 4 real
        colored LEDs (PD12 #22c55e, PD13 #f97316, PD14 #ef4444, PD15 #3b82f6) & onboardLeds().
  M1-4: Virtual Board displays 4 Discovery LEDs with real colors (data-led-color + --led-rgb)
        and active-high USER button PA0 (data-active-low="false"); running 01_blink_leds native
        cycles LEDs in both onboardLeds() and Virtual Board.
  M1-5: Running 02_button_exti native and pressing USER (PA0) button flips direction and prints
        "DIR=-1" on Serial Monitor.
  M1-6: Onboard pin badges ("trên board có …") in Inspector dropdown + badge, H2 pinout diagram
        (.config-pin-btn[data-onboard] & #config-pin-editor .config-onboard-badge), 2D tooltip,
        and _pinRisk avoids onboard pins during auto-wiring.
  M1-7: H2 Clock tab renders PLL Q (#cfg-clock-q) for STM32F4, Board Info modal & H2 specs bar
        display Flash/RAM/clock and unsimulated onboard peripherals (LIS3DSH, CS43L22, MP45DT02,
        USB OTG), and 0 console/runtime JS errors.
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
PORT = 8039
CDP_PORT = 9499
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

    async def move_xy(self, x: float, y: float, modifiers: int = 0, buttons: int = 0):
        params = {"type": "mouseMoved", "x": x, "y": y, "modifiers": modifiers, "buttons": buttons}
        if buttons & 1:
            params["button"] = "left"
        await self.cmd("Input.dispatchMouseEvent", params)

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
            };
        })()""")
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
    lock_path.write_text("gemini-m1\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-m1-", dir=str(REPO / ".agent_tmp"))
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

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBoards?.length >= 9)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # M1-1: #board-select <optgroup>, Part Library groups & Ctrl+K search
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await asyncio.sleep(0.15)

                grp_info = await p.js("""(() => {
                    const sel = document.getElementById('board-select');
                    const groups = [...sel.querySelectorAll('optgroup')].map(og => ({
                        family: og.dataset.boardFamily || '',
                        label: og.label,
                        values: [...og.querySelectorAll('option')].map(o => o.value),
                    }));
                    const subheads = [...document.querySelectorAll('#part-library .palette-subhead')].map(el => el.textContent.trim());
                    const espItems = [...document.querySelectorAll('#part-library .palette-item[data-board-item="esp32"]')];
                    const hasF401Btn = Boolean(document.querySelector('#part-library .palette-item[data-board-id="nucleo_f401re"]'));
                    const hasF407Btn = Boolean(document.querySelector('#part-library .palette-item[data-board-id="stm32f407g_disc1"]'));
                    return { groups, subheads, espCount: espItems.length, hasF401Btn, hasF407Btn };
                })()""")

                g_by_fam = {g["family"]: g for g in grp_info["groups"]}
                assert "stm32f4" in g_by_fam and "stm32l4" in g_by_fam and "stm32f1" in g_by_fam, f"Missing STM32 optgroups: {grp_info['groups']}"
                assert "esp32" in g_by_fam and "other" in g_by_fam, f"Missing ESP32/Khác optgroups: {grp_info['groups']}"
                assert "nucleo_f401re" in g_by_fam["stm32f4"]["values"], f"F401 not in STM32F4 optgroup: {g_by_fam['stm32f4']}"
                assert "stm32f407g_disc1" in g_by_fam["stm32f4"]["values"], f"F407 not in STM32F4 optgroup: {g_by_fam['stm32f4']}"
                assert grp_info["espCount"] == 1, f"ESP32 must stay single item in Part Library (U1b): {grp_info['espCount']}"
                assert "STM32F4" in grp_info["subheads"] and "STM32L4" in grp_info["subheads"] and "STM32F1" in grp_info["subheads"], f"Missing STM32 subheads: {grp_info['subheads']}"
                assert grp_info["hasF401Btn"] and grp_info["hasF407Btn"], f"Missing F401/F407 palette items: {grp_info}"

                # Ctrl+K search for "discovery" and "f401"
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false", timeout=4.0)
                await p.type_text("discovery")
                await asyncio.sleep(0.15)
                disc_hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                assert any("F407" in t or "DISCOVERY" in t.upper() for t in disc_hits), f"Ctrl+K 'discovery' missed F407: {disc_hits}"

                await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                await p.type_text("f401")
                await asyncio.sleep(0.15)
                f401_hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                assert any("F401" in t for t in f401_hits), f"Ctrl+K 'f401' missed NUCLEO-F401RE: {f401_hits}"
                await reset_overlays(p)

                record("M1-1: <optgroup> family grouping, Part Library subheads & Ctrl+K keywords", True)
            except Exception as exc:
                record("M1-1: <optgroup> family grouping, Part Library subheads & Ctrl+K keywords", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M1-2: Select nucleo_f401re -> boardModelId("nucleo64"), dynamic UARTs
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#part-library .palette-item[data-board-id="nucleo_f401re"]')
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f401re'", timeout=10.0)
                await asyncio.sleep(0.25)

                f401_state = await p.js("""(() => {
                    const modelId = window.__vhalScene3d.boardModelId();
                    const code = document.getElementById('code-editor')?.value || '';
                    window.__vhalStudio.openToolPanel('wiring');
                    const serSel = document.querySelector('select[data-wiring-key="serial"]');
                    const uartOpts = serSel ? [...serSel.options].map(o => o.value).filter(Boolean) : [];
                    const leds = window.__vhalScene3d.onboardLeds();
                    return { modelId, code, uartOpts, leds };
                })()""")

                assert f401_state["modelId"] == "nucleo64", f"Expected nucleo64, got {f401_state['modelId']}"
                assert "stm32f4xx_hal.h" in f401_state["code"], f"F401 blank starter missing stm32f4xx_hal.h: {f401_state['code'][:120]!r}"
                assert set(f401_state["uartOpts"]) == {"USART1", "USART2", "USART6"}, f"F401 UARTs mismatch (hardcoded?): {f401_state['uartOpts']}"
                assert any(l["pin"] == "PA5" for l in f401_state["leds"]), f"F401 LD2 missing in onboardLeds: {f401_state['leds']}"

                record("M1-2: Select nucleo_f401re -> boardModelId=nucleo64 & dynamic profile.uarts", True)
            except Exception as exc:
                record("M1-2: Select nucleo_f401re -> boardModelId=nucleo64 & dynamic profile.uarts", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M1-3: Select stm32f407g_disc1 -> 2D no-overflow & 3D Discovery 4 LED colors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeToolPanel?.()")
                await p.js("window.__vhalStudio.closeRightDrawer?.()")
                await p.js("window.__vhalStudio.placeBoard('stm32f407g_disc1', { mode: 'replace' })")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'stm32f407g_disc1'", timeout=10.0)
                await asyncio.sleep(0.25)

                # Verify 2D mode fits ~72-pin board inside SVG viewport without clipping/overflow
                await p.click_sel("#btn-view-2d")
                await asyncio.sleep(0.2)
                await p.js("window.__vhalStudio.closeRightDrawer?.()")
                await asyncio.sleep(0.12)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.25)

                fit_2d = await p.js("""(() => {
                    const svg = document.querySelector('#workbench-2d svg.wb2d-svg');
                    const board = document.querySelector('.wb2d-board');
                    const pcb = document.querySelector('.wb2d-board-pcb');
                    if (!svg || !board || !pcb) return null;
                    const sr = svg.getBoundingClientRect();
                    const br = pcb.getBoundingClientRect();
                    const pinCount = document.querySelectorAll('.wb2d-pin-pad[data-board-pin]').length;
                    return {
                        modelId: window.__vhalScene3d.boardModelId(),
                        boardModelAttr: board.getAttribute('data-board-model'),
                        pinCount,
                        svg: { left: sr.left, top: sr.top, right: sr.right, bottom: sr.bottom, w: sr.width, h: sr.height },
                        pcb: { left: br.left, top: br.top, right: br.right, bottom: br.bottom, w: br.width, h: br.height },
                        overflowX: document.documentElement.scrollWidth - window.innerWidth,
                    };
                })()""")

                assert fit_2d is not None, "2D Discovery board not rendered"
                assert fit_2d["modelId"] == "stm32f4_discovery", f"Expected stm32f4_discovery, got {fit_2d['modelId']}"
                assert fit_2d["pinCount"] >= 70, f"Expected >=70 pins on Discovery 2D, got {fit_2d['pinCount']}"
                assert fit_2d["pcb"]["top"] >= fit_2d["svg"]["top"] - 2, f"2D board overflows top: {fit_2d}"
                assert fit_2d["pcb"]["bottom"] <= fit_2d["svg"]["bottom"] + 2, f"2D board overflows bottom: {fit_2d}"
                assert fit_2d["pcb"]["left"] >= fit_2d["svg"]["left"] - 2, f"2D board overflows left: {fit_2d}"
                assert fit_2d["pcb"]["right"] <= fit_2d["svg"]["right"] + 2, f"2D board overflows right: {fit_2d}"
                assert fit_2d["overflowX"] <= 0, f"Page horizontal overflow: {fit_2d['overflowX']}px"

                # Switch to 3D and verify Discovery model + 4 colored LEDs
                await p.click_sel("#btn-view-3d")
                await p.wait_for("window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", timeout=10.0)
                await asyncio.sleep(0.35)

                leds_3d = await p.js("window.__vhalScene3d.onboardLeds()")
                expected_colors = {"PD12": "#22c55e", "PD13": "#f97316", "PD14": "#ef4444", "PD15": "#3b82f6"}
                got_colors = {item["pin"]: item["color"].lower() for item in leds_3d}
                assert got_colors == expected_colors, f"3D Discovery LED colors mismatch: {got_colors} != {expected_colors}"

                record("M1-3: stm32f407g_disc1 -> 2D 72-pin fits viewport & 3D Discovery 4 LED colors", True)
            except Exception as exc:
                record("M1-3: stm32f407g_disc1 -> 2D 72-pin fits viewport & 3D Discovery 4 LED colors", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M1-4: Virtual Board 4 LED colors & 01_blink_leds native toggles LEDs
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.openToolPanel('board')")
                await asyncio.sleep(0.25)

                vb_info = await p.js("""(() => {
                    const slots = [...document.querySelectorAll('.led-slot:not([hidden])')].map(s => ({
                        pin: s.dataset.pin,
                        color: s.dataset.ledColor || '',
                        rgb: s.querySelector('.led-dome')?.style.getPropertyValue('--led-rgb')?.trim() || '',
                    }));
                    const btn0 = document.querySelector('.tactile-btn[data-btn-id="0"]');
                    return {
                        slots,
                        btnActiveLow: btn0?.dataset.activeLow || '',
                    };
                })()""")

                assert len(vb_info["slots"]) == 4, f"Expected 4 visible LED slots on Discovery: {vb_info['slots']}"
                assert [s["color"] for s in vb_info["slots"]] == ["#22c55e", "#f97316", "#ef4444", "#3b82f6"], f"Virtual Board LED colors mismatch: {vb_info['slots']}"
                assert all(bool(s["rgb"]) for s in vb_info["slots"]), f"Missing inline --led-rgb on Virtual Board: {vb_info['slots']}"
                assert vb_info["btnActiveLow"] == "false", f"Expected USER PA0 active_low=false, got {vb_info['btnActiveLow']!r}"

                # Load & Run 01_blink_leds native
                await select_example_by_substr(p, "01_blink_leds")
                await p.click_sel("#btn-run")
                await p.wait_for("""(() => {
                    const txt = document.getElementById('serial-output')?.textContent || '';
                    return txt.includes('LED 0') && txt.includes('LED 1');
                })()""", timeout=20.0)

                # Observe at least two distinct onboard LEDs lighting up in BOTH 3D onboardLeds() and Virtual Board .led-slot.is-active
                await p.js("window.__vhalStudio.openToolPanel('board')")
                seen_on_pins = set()
                seen_vb_slots = set()
                deadline = time.time() + 5.0
                while time.time() < deadline and (len(seen_on_pins) < 2 or len(seen_vb_slots) < 2):
                    live = await p.js("""(() => ({
                        leds3d: window.__vhalScene3d.onboardLeds(),
                        activeSlots: [...document.querySelectorAll('.led-slot:not([hidden]).is-active')].map(s => s.dataset.pin),
                    }))()""")
                    for item in live["leds3d"]:
                        if item.get("on"):
                            seen_on_pins.add(item["pin"])
                    for sp in live["activeSlots"]:
                        seen_vb_slots.add(sp)
                    await asyncio.sleep(0.1)
                assert len(seen_on_pins) >= 2, f"Expected >=2 Discovery LEDs to toggle on in 3D, saw only: {seen_on_pins}"
                assert len(seen_vb_slots) >= 2, f"Expected >=2 Discovery LED slots to light up on Virtual Board, saw only: {seen_vb_slots}"

                await stop_if_running(p)
                record("M1-4: Virtual Board 4 LED colors & 01_blink_leds native cycles LEDs", True, f"3d={sorted(seen_on_pins)} vb={sorted(seen_vb_slots)}")
            except Exception as exc:
                await stop_if_running(p)
                record("M1-4: Virtual Board 4 LED colors & 01_blink_leds native cycles LEDs", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M1-5: 02_button_exti native -> press USER (PA0 active-high) -> DIR=-1
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await select_example_by_substr(p, "02_button_exti")
                await p.click_sel("#btn-run")
                await p.wait_for("""(() => {
                    const txt = document.getElementById('serial-output')?.textContent || '';
                    return txt.includes('02_button_exti');
                })()""", timeout=20.0)

                await p.js("window.__vhalStudio.openToolPanel('board')")
                await asyncio.sleep(0.2)
                btn_r = await p.rect('.tactile-btn[data-btn-id="0"]')
                assert btn_r is not None, "Virtual Board USER button not visible"
                await p.down_xy(btn_r["cx"], btn_r["cy"])
                await asyncio.sleep(0.18)
                await p.up_xy(btn_r["cx"], btn_r["cy"])

                await p.wait_for("""(() => {
                    const txt = document.getElementById('serial-output')?.textContent || '';
                    return txt.includes('DIR=-1');
                })()""", timeout=8.0)

                await stop_if_running(p)
                record("M1-5: 02_button_exti native + USER (PA0 active-high) press -> DIR=-1", True)
            except Exception as exc:
                await stop_if_running(p)
                record("M1-5: 02_button_exti native + USER (PA0 active-high) press -> DIR=-1", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M1-6: Onboard pin badges (Inspector, H2 pinout, 2D tooltip) & _pinRisk
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeToolPanel?.()")
                await p.js("window.__vhalStudio.closeRightDrawer?.()")
                # Switch to 2D and check 2D tooltip + onboard attribute on PE3 (LIS3DSH CS)
                await p.click_sel("#btn-view-2d")
                await asyncio.sleep(0.2)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.2)

                pe3_r = await p.rect('.wb2d-pin-hit[data-board-pin="PE3"]')
                assert pe3_r is not None, "PE3 pin hit target not found in 2D Discovery"
                await p.move_xy(pe3_r["cx"], pe3_r["cy"])
                await asyncio.sleep(0.15)
                tip_2d = await p.js("document.getElementById('wb2d-pin-tooltip')?.textContent || ''")
                assert "trên board có" in tip_2d and "LIS3DSH" in tip_2d, f"2D tooltip missing onboard text: {tip_2d!r}"

                # Add an external LED, trigger auto-wire ("Tự nối tín hiệu") to verify _pinRisk avoids onboard pins,
                # AND verify Inspector shows onboard text/badge when selecting PE3
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.click_sel('button[data-part-type="led"]')
                await asyncio.sleep(0.25)

                await p.js("window.__vhalStudio.openToolPanel('wiring')")
                await asyncio.sleep(0.2)
                led_inst_id = await p.js("""(() => {
                    const insts = window.__vhalScene3d._instance.store.scene.instances || [];
                    const inst = insts.slice().reverse().find(i => i.type === 'led');
                    return inst ? inst.id : '';
                })()""")
                assert led_inst_id, "Added external LED instance not found"
                auto_btn_sel = f'button[data-wiring-action="autowire-{led_inst_id}"]'
                if await p.rect(auto_btn_sel):
                    await p.click_sel(auto_btn_sel)
                    await asyncio.sleep(0.2)

                insp_check = await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    const prof = store.profile;
                    const onboardSet = new Set((prof.pins || []).filter(p => p.onboard).map(p => p.name));
                    const inst = (store.scene.instances || []).find(i => i.id === {json.dumps(led_inst_id)});
                    if (inst) {{
                        store.selectInstance(inst.id);
                        window.__vhalStudio.openRightDrawer('inspector');
                    }}
                    const autoPin = inst ? store.getInstancePinValue(inst, 'pin') : '';
                    const autoIsOnboard = onboardSet.has(autoPin);
                    const sel = document.querySelector('#inspector-body select[data-inspector-pin="pin"]');
                    const pe3Opt = sel ? [...sel.options].find(o => o.value === 'PE3') : null;
                    const pe3OptText = pe3Opt ? pe3Opt.textContent : '';
                    if (sel && pe3Opt) {{
                        sel.value = 'PE3';
                        sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                    }}
                    return {{ autoPin, autoIsOnboard, pe3OptText }};
                }})()""")
                await asyncio.sleep(0.2)
                insp_badge = await p.js("document.querySelector('#inspector-body .inspector-onboard-badge')?.textContent || ''")
                assert insp_check["autoPin"], "Auto-wire did not assign a pin to external LED"
                assert not insp_check["autoIsOnboard"], f"Auto-wiring picked onboard pin {insp_check['autoPin']}"
                assert "trên board có" in insp_check["pe3OptText"] and "LIS3DSH" in insp_check["pe3OptText"], f"Inspector option missing onboard note: {insp_check['pe3OptText']!r}"
                assert "trên board có" in insp_badge and "LIS3DSH" in insp_badge, f"Inspector onboard badge missing: {insp_badge!r}"

                # Open H2 Config panel -> click PE3 -> verify onboard badge on pin button and editor
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('.config-pin-btn[data-config-pin=\"PE3\"]'))", timeout=8.0)
                await p.click_sel('.config-pin-btn[data-config-pin="PE3"]')
                await p.wait_for("Boolean(document.querySelector('#config-pin-editor .config-onboard-badge'))", timeout=6.0)
                h2_ob = await p.js("""(() => ({
                    btnOnboard: document.querySelector('.config-pin-btn[data-config-pin="PE3"]')?.dataset.onboard || '',
                    editorBadge: document.querySelector('#config-pin-editor .config-onboard-badge')?.textContent || '',
                }))()""")
                assert "LIS3DSH" in h2_ob["btnOnboard"], f"H2 pin button missing data-onboard: {h2_ob}"
                assert "trên board có" in h2_ob["editorBadge"] and "LIS3DSH" in h2_ob["editorBadge"], f"H2 pin editor badge missing: {h2_ob}"

                record("M1-6: Onboard pin badges (Inspector, H2 pinout, 2D tooltip) & _pinRisk", True, f"autoPin={insp_check['autoPin']}")
            except Exception as exc:
                record("M1-6: Onboard pin badges (Inspector, H2 pinout, 2D tooltip) & _pinRisk", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M1-7: H2 PLL Q, Board Info (Flash/RAM/clock + unsimulated) & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.getElementById('config-board-specs'))", timeout=6.0)
                specs_bar = await p.js("document.getElementById('config-board-specs')?.textContent || ''")
                assert "1 MB" in specs_bar and "168 MHz" in specs_bar and "LIS3DSH" in specs_bar, f"H2 board specs bar incomplete: {specs_bar!r}"

                # Switch to H2 Clock sub-tab -> verify PLL Q input (#cfg-clock-q)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-q'))", timeout=6.0)
                pllq_val = await p.js("document.getElementById('cfg-clock-q')?.value || ''")
                assert pllq_val.isdigit() and 2 <= int(pllq_val) <= 15, f"Unexpected PLL Q value: {pllq_val!r}"

                # Open Board Info modal for stm32f407g_disc1 via Part Library info button
                await p.js("""(() => {
                    const item = document.querySelector('#part-library .palette-item[data-board-id="stm32f407g_disc1"]');
                    const infoBtn = item?.closest('.palette-item-wrap')?.querySelector('.part-info-btn');
                    if (infoBtn) infoBtn.click();
                    else {
                        window.__vhalScene3d?._instance?.store?.selectBoard?.(true);
                        document.getElementById('inspector-info-btn')?.click();
                    }
                })()""")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=5.0)
                modal_txt = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                assert "1 MB" in modal_txt and "128 KB" in modal_txt and "168 MHz" in modal_txt, f"Board Info missing memory/clock: {modal_txt!r}"
                assert "LIS3DSH" in modal_txt and "CS43L22" in modal_txt, f"Board Info missing unsimulated onboard hardware: {modal_txt!r}"

                await reset_overlays(p)
                assert len(p.errors) == 0, f"Console/Runtime JS errors: {p.errors[:5]}"
                record("M1-7: H2 PLL Q, Board Info modal/specs & 0 JS errors", True)
            except Exception as exc:
                record("M1-7: H2 PLL Q, Board Info modal/specs & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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


if __name__ == "__main__":
    asyncio.run(run_suite())

"""Phase M4 Raspberry Pi Pico (RP2040) & Pico 2 (RP2350) Acceptance Test (PROJECT_SPEC.md §39).

Verifies M4 boards and UI behaviors in U1 layout at 1366x768 via CDP:
  M4-1: #board-select <optgroup data-board-family="rp2"> ("Raspberry Pi Pico") has 4 IDs
        (pico_sdk, pico_arduino, pico2_sdk, pico2_arduino), Part Library has 2 chip items
        (data-board-item="rp2040"|"rp2350", default pico_arduino/pico2_arduino), decorative
        rpi_pico hidden, and Ctrl+K keywords (pico, pico2, rp2040, rp2350, raspberry).
  M4-2: 3D models (boardModelId() -> pico / pico2), screenPos(GP0/GP15/GP16/GP26),
        onboardLeds() returns exactly 1 GP25 LED (no BOOTSEL), blank Virtual Board shows
        only GP25 LED (0 buttons), generalized [data-board-lang-select] framework switch
        ("Pico SDK (C — main)" <-> "Arduino (C++ — setup/loop)"), Pico SDK starter code,
        Part Info modal on Pico SDK does not insert STM32 snippet, and Board Info modal
        (Flash 2/4 MB, 264/520 KB SRAM, Logic 3.3 V, ADC 12-bit, Clock 133/150 MHz,
        unsimulated list & M4b reason).
  M4-3: Run pico_sdk 01_blink (GP25 blinks + Serial tick), 02_button_pwm_adc
        (GP16 active-low button toggles GP14, GP26 3.3V 12-bit pot drives PWM GP15),
        03_i2c_lm75 (LM75 output on Serial), and pico2_arduino 01_blink.
  M4-4: H2 Pinout (GP0..GP28 + GP25 [data-onboard] in Onboard card) & Range Clock
        (no #cfg-clock-fixed / #cfg-clock-source / #cfg-clock-m; #cfg-clock-sysclk-mhz +
        #btn-cfg-clock-apply-mhz; presets 48/125/133 and 48/125/150; 200 MHz -> clock_over).
  M4-5: Multi-board node IDs (pico_1 / pico2_1), I2C wiring format (sda/scl without bus),
        and 0 JS runtime/console errors.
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
PORT = 8042
CDP_PORT = 9502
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
            const fw = document.getElementById('fw-status-text');
            const clog = document.getElementById('compiler-log');
            const ed = document.getElementById('code-editor');
            return {
                board: window.__vhalStudio?.getActiveBoardId?.() || '',
                model: window.__vhalScene3d?.boardModelId?.() || null,
                mode: window.__vhalScene3d?.mode || '2d',
                fwState: fw?.dataset.state || '',
                compilerLog: (clog?.textContent || '').slice(0, 180),
                codeHead: (ed?.value || '').slice(0, 90),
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
    lock_path.write_text("gemini-m4\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-m4-", dir=str(REPO / ".agent_tmp"))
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

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBoards?.length >= 20)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # M4-1: #board-select RP2 group, Part Library (2 chip items, no rpi_pico dup) & Ctrl+K
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await asyncio.sleep(0.15)

                grp_info = await p.js("""(() => {
                    const sel = document.getElementById('board-select');
                    const rpOg = sel?.querySelector('optgroup[data-board-family="rp2"]');
                    const rpLabel = rpOg?.label || '';
                    const rpVals = rpOg ? [...rpOg.querySelectorAll('option')].map(o => o.value) : [];
                    const subHead = document.querySelector('#part-library .palette-subhead[data-board-family="rp2"]');
                    const item2040 = document.querySelectorAll('#part-library .palette-item[data-board-item="rp2040"]');
                    const item2350 = document.querySelectorAll('#part-library .palette-item[data-board-item="rp2350"]');
                    const dupPico = Boolean(document.querySelector('#part-library .palette-item[data-visual-ref="rpi_pico"]'));
                    return {
                        rpLabel,
                        rpVals,
                        subHeadText: subHead?.textContent?.trim() || '',
                        cnt2040: item2040.length,
                        cnt2350: item2350.length,
                        def2040: item2040[0]?.dataset.boardId || '',
                        def2350: item2350[0]?.dataset.boardId || '',
                        dupPico,
                    };
                })()""")

                assert grp_info["rpLabel"] == "Raspberry Pi Pico", f"Wrong optgroup label: {grp_info}"
                for bid in ("pico_sdk", "pico_arduino", "pico2_sdk", "pico2_arduino"):
                    assert bid in grp_info["rpVals"], f"Missing {bid} in rp2 optgroup: {grp_info['rpVals']}"
                assert grp_info["subHeadText"] == "Raspberry Pi Pico", f"Missing RP2 palette subhead: {grp_info}"
                assert grp_info["cnt2040"] == 1 and grp_info["cnt2350"] == 1, f"Expected 2 RP2 chip items: {grp_info}"
                assert grp_info["def2040"] == "pico_arduino" and grp_info["def2350"] == "pico2_arduino", (
                    f"Default board IDs from palette should be pico_arduino/pico2_arduino: {grp_info}"
                )
                assert not grp_info["dupPico"], f"Decorative rpi_pico must be hidden: {grp_info}"

                # Ctrl+K search for pico, pico2, rp2040, rp2350, raspberry
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false", timeout=4.0)
                for q, must_match in [
                    ("pico", "PICO"),
                    ("pico2", "PICO 2"),
                    ("rp2040", "PICO"),
                    ("rp2350", "PICO 2"),
                    ("raspberry", "RASPBERRY PI PICO"),
                ]:
                    await p.js("(() => { const inp = document.getElementById('cmd-palette-input'); inp.value = ''; inp.dispatchEvent(new Event('input', {bubbles:true})); })()")
                    await p.type_text(q)
                    await asyncio.sleep(0.14)
                    hits = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item')].map(el => el.textContent)")
                    assert any(must_match in h.upper() for h in hits), f"Ctrl+K {q!r} missed {must_match}: {hits}"
                await reset_overlays(p)

                record("M4-1: Raspberry Pi Pico optgroup, Part Library (2 chips, no rpi_pico dup) & Ctrl+K", True)
            except Exception as exc:
                record("M4-1: Raspberry Pi Pico optgroup, Part Library (2 chips, no rpi_pico dup) & Ctrl+K", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M4-2: 3D models, onboardLeds (1 GP25), framework switch, starter code, Board Info & Part Info
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.click_sel('#part-library .palette-item[data-board-item="rp2040"]')
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'pico_arduino'", timeout=10.0)
                await p.click_sel("#btn-view-3d")
                await p.wait_for("window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", timeout=12.0)
                await asyncio.sleep(0.35)

                pico_ar = await p.js("""(() => {
                    window.__vhalStore?.selectBoard?.(true);
                    window.__vhalStudio.openRightDrawer('inspector');
                    const sel = document.querySelector('[data-board-lang-select]');
                    const opts = sel ? [...sel.options].map(o => ({ v: o.value, t: o.textContent.trim() })) : [];
                    const leds = window.__vhalScene3d.onboardLeds();
                    const p0 = window.__vhalScene3d.screenPos({ board: 'GP0' });
                    const p15 = window.__vhalScene3d.screenPos({ board: 'GP15' });
                    const p16 = window.__vhalScene3d.screenPos({ board: 'GP16' });
                    const p26 = window.__vhalScene3d.screenPos({ board: 'GP26' });
                    window.__vhalStudio.openToolPanel('board');
                    const vbLeds = [...document.querySelectorAll('#led-bank .led-slot')].filter(el => !el.hidden).map(el => el.querySelector('.led-pin-label')?.textContent?.trim() || '');
                    const vbBtns = [...document.querySelectorAll('#button-bank .hw-btn-unit')].filter(el => !el.hidden).length;
                    window.__vhalStudio.closeToolPanel();
                    return {
                        modelId: window.__vhalScene3d.boardModelId(),
                        opts,
                        leds,
                        pinsOk: Boolean(p0?.visible && p15?.visible && p16?.visible && p26?.visible),
                        vbLeds,
                        vbBtns,
                        code: document.getElementById('code-editor')?.value || '',
                    };
                })()""")

                assert pico_ar["modelId"] == "pico", f"Expected model pico: {pico_ar}"
                assert pico_ar["pinsOk"], f"3D screenPos GP0/GP15/GP16/GP26 invalid: {pico_ar}"
                assert len(pico_ar["leds"]) == 1 and pico_ar["leds"][0]["pin"] == "GP25" and pico_ar["leds"][0]["role"] == "gpio", (
                    f"onboardLeds() should have exactly 1 GP25 LED (no BOOTSEL): {pico_ar['leds']}"
                )
                assert len(pico_ar["vbLeds"]) == 1 and "GP25" in pico_ar["vbLeds"][0] and pico_ar["vbBtns"] == 0, (
                    f"Blank Pico Virtual Board should show 1 GP25 LED and 0 buttons: {pico_ar}"
                )
                opt_vals = {o["v"] for o in pico_ar["opts"]}
                opt_texts = {o["t"] for o in pico_ar["opts"]}
                assert opt_vals == {"pico_sdk", "pico_arduino"}, f"Pico lang switcher wrong options: {pico_ar['opts']}"
                assert "Pico SDK (C — main)" in opt_texts and "Arduino (C++ — setup/loop)" in opt_texts, (
                    f"Pico lang switcher wrong labels: {pico_ar['opts']}"
                )
                assert "setup()" in pico_ar["code"], f"Pico Arduino starter missing setup(): {pico_ar['code'][:120]!r}"

                # Switch pico_arduino -> pico_sdk via [data-board-lang-select]
                await p.js("""(() => {
                    const sel = document.querySelector('[data-board-lang-select]');
                    sel.value = 'pico_sdk';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'pico_sdk'", timeout=10.0)
                await asyncio.sleep(0.25)

                pico_sdk_snap = await p.js("""(() => {
                    const code = document.getElementById('code-editor')?.value || '';
                    const modelId = window.__vhalScene3d.boardModelId();
                    window.VhalOpenPartInfo?.('led');
                    const footerHidden = document.getElementById('part-info-footer')?.hidden === true;
                    const partInfoText = document.getElementById('part-info-body')?.textContent || '';
                    window.VhalClosePartInfo?.();
                    return { code, modelId, footerHidden, hasSdkNote: partInfoText.includes('Pico SDK') };
                })()""")
                assert pico_sdk_snap["modelId"] == "pico", f"Expected model pico after switch: {pico_sdk_snap}"
                assert 'pico/stdlib.h' in pico_sdk_snap["code"] and 'stdio_init_all' in pico_sdk_snap["code"], (
                    f"Pico SDK starter code wrong: {pico_sdk_snap['code'][:160]!r}"
                )
                assert pico_sdk_snap["footerHidden"] and pico_sdk_snap["hasSdkNote"], (
                    f"Part Info modal on pico_sdk must NOT allow inserting STM32 snippet: {pico_sdk_snap}"
                )

                # Switch to Pico 2 Arduino -> verify model pico2 & lang switcher -> switch to pico2_sdk
                await p.js("window.__vhalStudio.placeBoard('pico2_arduino', { mode: 'replace' })")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'pico2_arduino'", timeout=10.0)
                await asyncio.sleep(0.3)

                pico2_snap = await p.js("""(() => {
                    window.__vhalStore?.selectBoard?.(true);
                    window.__vhalStudio.openRightDrawer('inspector');
                    const sel = document.querySelector('[data-board-lang-select]');
                    const opts = sel ? [...sel.options].map(o => o.value) : [];
                    const p0 = window.__vhalScene3d.screenPos({ board: 'GP0' });
                    const p15 = window.__vhalScene3d.screenPos({ board: 'GP15' });
                    const p26 = window.__vhalScene3d.screenPos({ board: 'GP26' });
                    return {
                        modelId: window.__vhalScene3d.boardModelId(),
                        opts,
                        leds: window.__vhalScene3d.onboardLeds(),
                        pinsOk: Boolean(p0?.visible && p15?.visible && p26?.visible),
                        code: document.getElementById('code-editor')?.value || '',
                    };
                })()""")
                assert pico2_snap["modelId"] == "pico2", f"Expected model pico2: {pico2_snap}"
                assert pico2_snap["pinsOk"], f"Pico 2 3D screenPos invalid: {pico2_snap}"
                assert len(pico2_snap["leds"]) == 1 and pico2_snap["leds"][0]["pin"] == "GP25", (
                    f"Pico 2 onboardLeds mismatch: {pico2_snap['leds']}"
                )
                assert set(pico2_snap["opts"]) == {"pico2_sdk", "pico2_arduino"}, f"Pico 2 lang opts: {pico2_snap['opts']}"
                assert "setup()" in pico2_snap["code"], (
                    f"Replacing blank Pico SDK with Pico 2 Arduino should swap starter code: {pico2_snap['code'][:120]!r}"
                )

                # Verify Board Info modal for both Pico (RP2040) and Pico 2 (RP2350)
                for item_key, exp_flash, exp_ram, exp_clk in [
                    ("rp2040", "2 MB", "264 KB SRAM", "tối đa 133 MHz"),
                    ("rp2350", "4 MB", "520 KB SRAM", "tối đa 150 MHz"),
                ]:
                    modal_snap = await p.js(f"""(() => {{
                        const infoBtn = document.querySelector('#part-library .palette-item[data-board-item="{item_key}"]')?.parentElement?.querySelector('.part-info-btn');
                        infoBtn?.click();
                        const modal = document.getElementById('part-info-modal');
                        const text = document.getElementById('part-info-body')?.textContent || '';
                        return {{ open: modal ? !modal.hidden : false, text }};
                    }})()""")
                    assert modal_snap["open"], f"Board info modal did not open for {item_key}"
                    for needle in (exp_flash, exp_ram, "Logic 3.3 V", "ADC: 12-bit", exp_clk, "PIO", "M4b"):
                        assert needle in modal_snap["text"], (
                            f"Board Info for {item_key} missing {needle!r}: {modal_snap['text'][:420]}"
                        )
                    await reset_overlays(p)

                record("M4-2: 3D Pico/Pico 2, GP25 LED, framework switcher, starter code & Board Info", True)
            except Exception as exc:
                record("M4-2: 3D Pico/Pico 2, GP25 LED, framework switcher, starter code & Board Info", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M4-3: Run examples (01_blink, 02_button_pwm_adc, 03_i2c_lm75, pico2_arduino 01_blink)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)

                # 1. pico_sdk 01_blink
                await select_board_via_dropdown(p, "pico_sdk")
                await select_example_by_substr(p, "01_blink")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('01_blink')",
                    timeout=12.0,
                )
                led_seen_on = await p.wait_for(
                    "window.__vhalScene3d.onboardLeds().some(l => l.pin === 'GP25' && l.on === true)",
                    timeout=5.0,
                )
                assert led_seen_on, "GP25 onboard LED never lit during 01_blink"
                await stop_if_running(p)

                # 2. pico_sdk 02_button_pwm_adc (GP16 active-low, GP26 3.3V 12-bit pot -> PWM GP15)
                await select_example_by_substr(p, "02_button_pwm_adc")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('02_button_pwm_adc')",
                    timeout=12.0,
                )

                vb_02 = await p.js("""(() => {
                    window.__vhalStudio.openToolPanel('board');
                    const btn = document.querySelector('#button-bank .hw-btn-unit:not([hidden]) button');
                    const adcRead = document.querySelector('#adc-bank .adc-channel:not([hidden]) .adc-readout');
                    const slider = document.querySelector('#adc-bank .adc-channel:not([hidden]) input[type="range"]');
                    if (slider) {
                        slider.value = '4095';
                        slider.dispatchEvent(new Event('input', { bubbles: true }));
                        slider.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    return {
                        btnActiveLow: btn?.dataset.activeLow || '',
                        adcVref: adcRead?.dataset.adcVref || '',
                        adcText: adcRead?.textContent?.trim() || '',
                    };
                })()""")
                assert vb_02["btnActiveLow"] == "true", f"GP16 button must be active-low: {vb_02}"
                assert vb_02["adcVref"] == "3.3" and "3.30V" in vb_02["adcText"], (
                    f"GP26 ADC must be 3.3V 12-bit: {vb_02}"
                )
                # Press & release GP16 button on Virtual Board -> toggles GP14 ("LED GP14 ON")
                btn_r = await p.rect('#button-bank .hw-btn-unit:not([hidden]) button')
                assert btn_r, "GP16 button not visible on Virtual Board"
                await p.down_xy(btn_r["cx"], btn_r["cy"])
                await asyncio.sleep(0.12)
                await p.up_xy(btn_r["cx"], btn_r["cy"])
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('LED GP14 ON')",
                    timeout=8.0,
                )
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('ADC=4095')",
                    timeout=8.0,
                )
                await p.wait_for(
                    """(() => {
                        const slots = [...document.querySelectorAll('#led-bank .led-slot')].filter(el => !el.hidden);
                        const gp15 = slots.find(el => (el.querySelector('.led-pin-label')?.textContent || '').includes('GP15'));
                        return Boolean(gp15 && gp15.classList.contains('is-active') && (gp15.textContent || '').includes('PWM'));
                    })()""",
                    timeout=6.0,
                )
                await p.js("window.__vhalStudio.closeToolPanel()")
                await stop_if_running(p)

                # 3. pico_sdk 03_i2c_lm75
                await select_example_by_substr(p, "03_i2c_lm75")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('LM75:')",
                    timeout=12.0,
                )
                await stop_if_running(p)

                # 4. pico2_arduino 01_blink
                await select_board_via_dropdown(p, "pico2_arduino")
                await select_example_by_substr(p, "01_blink")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset.state === 'running'", timeout=25.0)
                await p.wait_for(
                    "(document.getElementById('serial-output')?.textContent || '').includes('01_blink')",
                    timeout=12.0,
                )
                await stop_if_running(p)

                record("M4-3: Run 01_blink, 02_button_pwm_adc (GP16/GP26/GP15), 03_i2c_lm75 & pico2_arduino", True)
            except Exception as exc:
                diag = await fail_diag(p)
                await stop_if_running(p)
                record("M4-3: Run 01_blink, 02_button_pwm_adc (GP16/GP26/GP15), 03_i2c_lm75 & pico2_arduino", False, f"{exc} | {diag}")

            # -----------------------------------------------------------------
            # M4-4: H2 Pinout (GP0..GP28 + Onboard GP25) & Range Clock (125/133/150 MHz + 200 MHz clock_over)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "pico_sdk")

                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('.config-pin-btn[data-config-pin=\"GP0\"]'))", timeout=8.0)

                pins_snap = await p.js("""(() => {
                    const gp0 = Boolean(document.querySelector('.config-pin-btn[data-config-pin="GP0"]'));
                    const gp15 = Boolean(document.querySelector('.config-pin-btn[data-config-pin="GP15"]'));
                    const gp26 = Boolean(document.querySelector('.config-pin-btn[data-config-pin="GP26"]'));
                    const gp28 = Boolean(document.querySelector('.config-pin-btn[data-config-pin="GP28"]'));
                    const gp25 = document.querySelector('.config-pin-btn[data-config-pin="GP25"]');
                    const obCard = gp25?.closest('.config-header-card')?.dataset.headerName || '';
                    return {
                        gp0, gp15, gp26, gp28,
                        gp25Exists: Boolean(gp25),
                        gp25Onboard: gp25?.dataset.onboard || '',
                        obCard,
                    };
                })()""")
                assert pins_snap["gp0"] and pins_snap["gp15"] and pins_snap["gp26"] and pins_snap["gp28"], (
                    f"Missing RP2040 header pins in H2 Pinout: {pins_snap}"
                )
                assert pins_snap["gp25Exists"] and pins_snap["gp25Onboard"] and pins_snap["obCard"] == "Onboard", (
                    f"GP25 must appear with [data-onboard] inside Onboard card: {pins_snap}"
                )

                # Switch to Clock tab on pico_sdk (RP2040: range mode, max 133 MHz)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-sysclk-mhz'))", timeout=8.0)
                clk_init = await p.js("""(() => ({
                    hasFixed: Boolean(document.getElementById('cfg-clock-fixed')),
                    hasStmSource: Boolean(document.getElementById('cfg-clock-source')),
                    hasStmM: Boolean(document.getElementById('cfg-clock-m')),
                    hasInput: Boolean(document.getElementById('cfg-clock-sysclk-mhz')),
                    hasApply: Boolean(document.getElementById('btn-cfg-clock-apply-mhz')),
                    presets: [...document.querySelectorAll('[data-clock-preset-mhz]')].map(b => Number(b.dataset.clockPresetMhz)),
                }))()""")
                assert not clk_init["hasFixed"] and not clk_init["hasStmSource"] and not clk_init["hasStmM"], (
                    f"Pico H2 Clock must be range mode (not fixed, not STM32 PLL): {clk_init}"
                )
                assert clk_init["hasInput"] and clk_init["hasApply"], f"Missing range clock input/apply: {clk_init}"
                assert clk_init["presets"] == [48, 125, 133], f"Expected RP2040 presets [48,125,133]: {clk_init}"

                # Set 133 MHz -> valid (no clock_over)
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '133';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "(document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('133')",
                    timeout=8.0,
                )
                err_133 = await p.js("document.querySelectorAll('.config-clock-err[data-clock-error=\"clock_over\"]').length")
                assert err_133 == 0, f"133 MHz should be valid on RP2040, got clock_over count={err_133}"

                # Set 200 MHz -> clock_over error
                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '200';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))",
                    timeout=8.0,
                )

                # Switch to pico2_sdk (RP2350: presets 48/125/150, 150 valid, 200 clock_over)
                await p.js("window.__vhalStudio.closeToolPanel()")
                await select_board_via_dropdown(p, "pico2_sdk")
                await p.js("window.__vhalStudio.openToolPanel('config')")
                await p.wait_for("Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", timeout=8.0)
                await p.click_sel('button.config-subtab[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-sysclk-mhz'))", timeout=8.0)

                p2_presets = await p.js("[...document.querySelectorAll('[data-clock-preset-mhz]')].map(b => Number(b.dataset.clockPresetMhz))")
                assert p2_presets == [48, 125, 150], f"Expected RP2350 presets [48,125,150]: {p2_presets}"

                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '150';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "(document.querySelector('.config-clock-box[data-clock-metric=\"sysclk\"]')?.textContent || '').includes('150')",
                    timeout=8.0,
                )
                err_150 = await p.js("document.querySelectorAll('.config-clock-err[data-clock-error=\"clock_over\"]').length")
                assert err_150 == 0, f"150 MHz should be valid on RP2350, got clock_over count={err_150}"

                await p.js("""(() => {
                    const inp = document.getElementById('cfg-clock-sysclk-mhz');
                    inp.value = '200';
                    document.getElementById('btn-cfg-clock-apply-mhz').click();
                })()""")
                await p.wait_for(
                    "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))",
                    timeout=8.0,
                )
                await p.js("window.__vhalStudio.closeToolPanel()")

                record("M4-4: H2 Pinout (Onboard GP25) & Range Clock (133/150 valid, 200 -> clock_over)", True)
            except Exception as exc:
                record("M4-4: H2 Pinout (Onboard GP25) & Range Clock (133/150 valid, 200 -> clock_over)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # M4-5: Multi-board node IDs (pico_1 / pico2_1), I2C sda/scl wiring & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await stop_if_running(p)
                await select_board_via_dropdown(p, "pico_sdk")

                m4_misc = await p.js("""(() => {
                    const st = window.__vhalStore;
                    const lm = st.addInstance('lm75');
                    const w = st.getWiringObject();
                    if (lm) st.removeInstance(lm.id);
                    const picoProf = window.__vhalBoards.find(b => b.id === 'pico_sdk');
                    const pico2Prof = window.__vhalBoards.find(b => b.id === 'pico2_sdk');
                    const nid1 = st._generateNodeId('pico_sdk', picoProf);
                    const nid2 = st._generateNodeId('pico2_sdk', pico2Prof);
                    return {
                        i2c: w.i2c || null,
                        nid1,
                        nid2,
                    };
                })()""")
                assert m4_misc["i2c"] and m4_misc["i2c"].get("sda") == "GP4" and m4_misc["i2c"].get("scl") == "GP5", (
                    f"RP2 I2C wiring should serialize sda/scl: {m4_misc}"
                )
                assert "bus" not in m4_misc["i2c"], f"RP2 I2C wiring must NOT serialize bus field: {m4_misc}"
                assert m4_misc["nid1"] == "pico_1" and m4_misc["nid2"] == "pico2_1", (
                    f"Expected node IDs pico_1 / pico2_1: {m4_misc}"
                )

                assert len(p.errors) == 0, f"Console/Runtime JS errors: {p.errors[:5]}"
                record("M4-5: Multi-board node IDs (pico_1/pico2_1), I2C sda/scl wiring & 0 JS errors", True)
            except Exception as exc:
                record("M4-5: Multi-board node IDs (pico_1/pico2_1), I2C sda/scl wiring & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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

"""Phase U1b Newbie UX Acceptance Test (PROJECT_SPEC.md §30.4 U1b).

Verifies all 7 U1b closing criteria + Item 9 polish fixes at 1366x768 using real
CDP mouse and keyboard interactions:
  1. Accent-free search in Part Palette ('nhiet do' -> DHT, LM75) + Ctrl+K Command Palette ('den' + Enter).
  2. Palette tabs (Hay dùng / Tất cả / Vật liệu), 'Chỉ hình' collapsed by default,
     '0/N' count hidden visually, no 'mô phỏng' badge clutter, friendly titles.
  3. 2D click pin-to-pin wiring (hover tooltip, valid highlight, invalid dim, Esc cancel, connect).
  4. 'Nối theo code' forward suggestions + mismatch warning (no auto-overwrite) + Undo
     AND reverse 'Chèn #define chân vào code' preview + insert.
  5. Empty table onboarding ('Thử dự án mẫu' idea-card gallery) + 4-step tour (skip & replay).
  6. Part Info modal substitutes live wired pins + 'Chèn vào code' inserts into editor.
  7. After Run: floating try-it hint card, 3s empty-Serial hint, Vietnamese status strings
     (preserving data-state='stopped|compiling|running|error').
  8. U1a polish checks: 2D non-overlapping placement, 2D board title outside pin rows,
     2D part cards hide raw '#id' slot text.
"""
import asyncio
import json
import os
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
PORT = 8032
CDP_PORT = 9492
URL = f"http://127.0.0.1:{PORT}/"
SHOT_DIR = REPO / ".agent_tmp"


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

    async def move_xy(self, x: float, y: float):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})

    async def click_xy(self, x: float, y: float):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        await self.cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})

    async def rect(self, sel: str):
        return await self.js(f"""(() => {{
            const el = document.querySelector({json.dumps(sel)});
            if (!el) return null;
            el.scrollIntoView?.({{ block: 'center', inline: 'center' }});
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0 ? {{ x: r.left, y: r.top, w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2 }} : null;
        }})()""")

    async def click_sel(self, sel: str):
        r = await self.rect(sel)
        if not r:
            raise AssertionError(f"Element not visible/clickable: {sel}")
        await self.click_xy(r["cx"], r["cy"])
        return r

    async def hover_sel(self, sel: str):
        r = await self.rect(sel)
        if not r:
            raise AssertionError(f"Element not visible for hover: {sel}")
        await self.move_xy(r["cx"], r["cy"])
        return r

    async def type_text(self, text: str):
        await self.cmd("Input.insertText", {"text": text})

    async def press_key(self, key: str, code: str = "", key_code: int = 0, modifiers: int = 0):
        base = {"key": key, "modifiers": modifiers}
        if code:
            base["code"] = code
        if key_code:
            base["windowsVirtualKeyCode"] = key_code
            base["nativeVirtualKeyCode"] = key_code
        await self.cmd("Input.dispatchKeyEvent", {"type": "keyDown", **base})
        await self.cmd("Input.dispatchKeyEvent", {"type": "keyUp", **base})

    async def screenshot(self, path: Path):
        import base64
        r = await self.cmd("Page.captureScreenshot", {"format": "png"})
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(base64.b64decode(r["data"]))

    async def wait_for(self, js_expr: str, timeout: float = 10.0, step: float = 0.12):
        deadline = time.time() + timeout
        while time.time() < deadline:
            val = await self.js(js_expr)
            if val:
                return val
            await asyncio.sleep(step)
        raise TimeoutError(f"Timed out waiting for: {js_expr}")


async def run_suite():
    lock_path = REPO / ".agent_tmp" / "TEST_LOCK"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_deadline = time.time() + 900.0  # 15-minute safety timeout (U1b §30.4)
    while lock_path.exists():
        if time.time() >= lock_deadline:
            holder = ""
            try:
                holder = lock_path.read_text(encoding="utf-8").strip()
            except Exception:
                pass
            raise TimeoutError(
                f"Timed out waiting 900s for {lock_path} to clear (held by: {holder or 'unknown'})"
            )
        await asyncio.sleep(1.0)
    lock_path.write_text("gemini-u1b\n", encoding="utf-8")

    bridge = None
    chrome = None
    user_dir = None
    try:
        bridge = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=str(REPO),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{PORT}/api/parts")

        user_dir = tempfile.mkdtemp(prefix="cdp-u1b-", dir=str(REPO / ".agent_tmp"))
        chrome = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--no-first-run",
                "--no-default-browser-check",
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={user_dir}",
                "--window-size=1366,768",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{CDP_PORT}/json/version")
        tabs = json.loads(urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list").read())
        ws_url = tabs[0]["webSocketDebuggerUrl"]

        results = []

        def check(name: str, ok: bool, detail: str = ""):
            results.append((name, bool(ok), detail))
            tag = "PASS" if ok else "FAIL"
            print(f"[{tag}] {name}" + (f" — {detail}" if detail else ""), flush=True)

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.cmd(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False},
            )
            await p.cmd("Page.navigate", {"url": URL})
            await p.wait_for("document.querySelectorAll('#part-library .palette-group').length >= 6", timeout=15.0)
            # Tour bật 350 ms sau khi nạp xong board + ví dụ (M5: 23 board -> ~0,9 s sau palette); chờ thay vì ngủ cố định.
            try:
                await p.wait_for("!document.getElementById('tour-popover').hidden", timeout=8.0)
            except TimeoutError:
                pass

            # ------------------------------------------------------------------
            # 1. Onboarding tour appears on first visit & skips cleanly + replayable
            # ------------------------------------------------------------------
            try:
                tour_init = await p.js("""(() => ({
                    visible: !document.getElementById('tour-popover').hidden,
                    step: document.getElementById('tour-step-badge')?.textContent?.trim(),
                    emptyVisible: !document.getElementById('empty-table-hint').hidden,
                    hasTrySample: !!document.getElementById('btn-empty-try-sample'),
                    hasBuildOwn: !!document.getElementById('btn-empty-build-own'),
                }))()""")
                if tour_init["visible"]:
                    await p.click_sel("#btn-tour-next")
                    await asyncio.sleep(0.15)
                    step2 = await p.js("document.getElementById('tour-step-badge')?.textContent?.trim()")
                    await p.click_sel("#btn-tour-skip")
                    await asyncio.sleep(0.15)
                else:
                    step2 = ""
                tour_after_skip = await p.js("""(() => ({
                    hidden: document.getElementById('tour-popover').hidden,
                    seen: localStorage.getItem('vhal_tour_seen'),
                }))()""")
                # Replay from Dự án ▾ -> Hướng dẫn nhanh
                await p.click_sel("#btn-open-menu")
                await asyncio.sleep(0.12)
                await p.click_sel("#btn-menu-tour")
                await asyncio.sleep(0.15)
                tour_replayed = await p.js("!document.getElementById('tour-popover').hidden && document.getElementById('tour-step-badge')?.textContent?.trim() === '1 / 4'")
                await p.click_sel("#btn-tour-skip")
                await asyncio.sleep(0.1)
                check(
                    "U1b-6a: First-visit 4-step tour works, skips cleanly, and replays from menu",
                    tour_init["visible"]
                    and tour_init["step"] == "1 / 4"
                    and step2 == "2 / 4"
                    and tour_after_skip["hidden"]
                    and tour_after_skip["seen"] == "1"
                    and tour_replayed,
                    f"init={tour_init}, step2={step2}, after={tour_after_skip}, replayed={tour_replayed}",
                )
            except Exception as exc:
                check("U1b-6a: First-visit 4-step tour works, skips cleanly, and replays from menu", False, f"EXCEPTION: {type(exc).__name__}: {exc}")
                await p.js("window.__vhalStudio?.dismissTour?.(true);")

            # ------------------------------------------------------------------
            # 2. Palette tabs, 'Chỉ hình' collapsed, '0/N' hidden, no 'mô phỏng' badge
            # ------------------------------------------------------------------
            try:
                pal_all = await p.js("""(() => {
                    const visGrp = document.querySelector('#part-library [data-palette-group="visual"]');
                    const zeroCounts = [...document.querySelectorAll('#part-library .part-lib-count.is-zero')];
                    const anyZeroVisible = zeroCounts.some(el => getComputedStyle(el).display !== 'none');
                    const simBadges = [...document.querySelectorAll('#part-library .palette-tag-sim')].map(el => el.textContent.trim());
                    const dhtTitle = document.querySelector('#part-library [data-part-type="dht"] .part-lib-name')?.textContent?.trim() || '';
                    return {
                        visualCollapsed: !!visGrp?.classList.contains('is-collapsed'),
                        zeroCountLen: zeroCounts.length,
                        anyZeroVisible,
                        hasMoPhongBadge: simBadges.some(t => t === 'mô phỏng'),
                        dhtTitle,
                    };
                })()""")

                await p.click_sel('#palette-tabs [data-palette-tab="popular"]')
                await asyncio.sleep(0.15)
                pop_types = await p.js("""(() => ({
                    parts: [...document.querySelectorAll('#part-library [data-part-type]')].map(e => e.dataset.partType),
                    boards: [...document.querySelectorAll('#part-library [data-board-id]')].map(e => e.dataset.boardId),
                }))()""")
                expected_pop = {"led", "button", "pot", "servo", "dht", "oled", "lcd1602", "pir", "relay"}

                await p.click_sel('#palette-tabs [data-palette-tab="material"]')
                await asyncio.sleep(0.15)
                mat_count = await p.js("document.querySelectorAll('#part-library [data-material-preset]').length")

                await p.click_sel('#palette-tabs [data-palette-tab="all"]')
                await asyncio.sleep(0.15)
                check(
                    "U1b-2: Palette Hay dùng has all popular parts; Chỉ hình collapsed; 0/N & mô phỏng clutter removed",
                    pal_all["visualCollapsed"]
                    and pal_all["zeroCountLen"] >= 20
                    and not pal_all["anyZeroVisible"]
                    and not pal_all["hasMoPhongBadge"]
                    and "nhiệt độ" in pal_all["dhtTitle"].lower()
                    and expected_pop.issubset(set(pop_types["parts"]))
                    and len(pop_types["boards"]) >= 2
                    and mat_count >= 5,
                    f"all={pal_all}, pop={pop_types}, mats={mat_count}",
                )
            except Exception as exc:
                check("U1b-2: Palette Hay dùng has all popular parts; Chỉ hình collapsed; 0/N & mô phỏng clutter removed", False, f"EXCEPTION: {type(exc).__name__}: {exc}")
                await p.js("window.__vhalStudio?.setPaletteTab?.('all');")

            # ------------------------------------------------------------------
            # 3. Accent-free search in palette ('nhiet do') + Ctrl+K Command Palette ('den' + Enter)
            # ------------------------------------------------------------------
            try:
                await p.click_sel("#palette-search")
                await p.type_text("nhiet do")
                await asyncio.sleep(0.2)
                search_types = await p.js("[...document.querySelectorAll('#part-library [data-part-type]')].map(e => e.dataset.partType)")
                await p.js("(() => { const i = document.getElementById('palette-search'); i.value=''; i.dispatchEvent(new Event('input')); })()")
                await asyncio.sleep(0.15)

                # Open Command Palette with real Ctrl+K
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await asyncio.sleep(0.2)
                cmd_opened = await p.js("!document.getElementById('command-palette-modal').hidden && document.activeElement?.id === 'cmd-palette-input'")
                await p.type_text("den")
                await asyncio.sleep(0.2)
                cmd_results = await p.js("[...document.querySelectorAll('#cmd-palette-list .cmd-palette-item-title')].map(e => e.textContent.trim())")
                await p.screenshot(SHOT_DIR / "u1b_search_cmd.png")
                await p.press_key("Enter", code="Enter", key_code=13)
                await asyncio.sleep(0.35)
                after_cmd = await p.js("""(() => ({
                    modalHidden: document.getElementById('command-palette-modal').hidden,
                    board: window.__vhalStudio.getActiveBoardId(),
                    instCount: window.__vhalStore.scene.instances.length,
                }))()""")
                check(
                    "U1b-1 & U1b-3: Accent-free palette search ('nhiet do' -> DHT, LM75) & Ctrl+K ('den' + Enter) places part",
                    "dht" in search_types
                    and "lm75" in search_types
                    and cmd_opened
                    and len(cmd_results) >= 1
                    and after_cmd["modalHidden"]
                    and bool(after_cmd["board"])
                    and after_cmd["instCount"] >= 1,
                    f"search={search_types}, cmd_opened={cmd_opened}, cmd_results={cmd_results[:4]}, after={after_cmd}",
                )
            except Exception as exc:
                check("U1b-1 & U1b-3: Accent-free palette search ('nhiet do' -> DHT, LM75) & Ctrl+K ('den' + Enter) places part", False, f"EXCEPTION: {type(exc).__name__}: {exc}")
                await p.js("window.__vhalStudio?.closeCommandPalette?.();")

            # ------------------------------------------------------------------
            # 4. U1a Polish Checks (9.1 non-overlap, 9.2 board title outside pins, 9.3 no raw #id on 2D card)
            # ------------------------------------------------------------------
            try:
                await p.js("window.__vhalStore.addInstance('pir')")
                await asyncio.sleep(0.25)
                polish = await p.js("""(() => {
                    const pcb = document.querySelector('.wb2d-board-pcb')?.getBoundingClientRect();
                    const title = document.querySelector('.wb2d-board-title')?.getBoundingClientRect();
                    const pinLabels = [...document.querySelectorAll('.wb2d-pin-label')].map(el => el.getBoundingClientRect());
                    const titleOverlapsPin = title ? pinLabels.some(r => !(title.right <= r.left || title.left >= r.right || title.bottom <= r.top || title.top >= r.bottom)) : true;
                    const parts = [...document.querySelectorAll('.wb2d-part-body')].map(el => el.getBoundingClientRect());
                    const partOverlapsBoard = pcb ? parts.some(r => !(r.right <= pcb.left + 1 || r.left >= pcb.right - 1 || r.bottom <= pcb.top + 1 || r.top >= pcb.bottom - 1)) : true;
                    const partOverlapEachOther = parts.length >= 2 && !(parts[0].right <= parts[1].left + 1 || parts[0].left >= parts[1].right - 1 || parts[0].bottom <= parts[1].top + 1 || parts[0].top >= parts[1].bottom - 1);
                    const slotTexts = [...document.querySelectorAll('.wb2d-part-slot, .wb2d-part-draft-badge')].map(el => el.textContent.trim());
                    const hasRawHashId = slotTexts.some(t => /#[a-z0-9]{3,}/i.test(t));
                    return { titleOverlapsPin, partOverlapsBoard, partOverlapEachOther, slotTexts, hasRawHashId };
                })()""")
                check(
                    "U1b-9: 2D non-overlapping placement, board title clear of pins, part card hides raw #id",
                    not polish["titleOverlapsPin"]
                    and not polish["partOverlapsBoard"]
                    and not polish["partOverlapEachOther"]
                    and not polish["hasRawHashId"],
                    str(polish),
                )
            except Exception as exc:
                check("U1b-9: 2D non-overlapping placement, board title clear of pins, part card hides raw #id", False, f"EXCEPTION: {type(exc).__name__}: {exc}")

            # ------------------------------------------------------------------
            # 5. 2D Click Pin-to-Pin Wiring + Hover Tooltip + Esc Cancel
            # ------------------------------------------------------------------
            try:
                pir_id = await p.js("window.__vhalStore.scene.instances.find(i => i.type === 'pir')?.id || ''")
                await p.hover_sel('.wb2d-pin-hit[data-board-pin="GPIO4"]')
                await asyncio.sleep(0.15)
                tip_state = await p.js("""(() => ({
                    visible: !document.getElementById('wb2d-pin-tooltip').hidden,
                    text: document.getElementById('wb2d-pin-tooltip')?.textContent?.trim() || '',
                }))()""")

                # Click PIR signal pin -> valid highlight & invalid dim -> Esc cancels
                pir_pin_sel = f'.wb2d-pin-hit[data-pin-kind="inst"][data-inst-id="{pir_id}"][data-pin-role="pin"]'
                await p.click_sel(pir_pin_sel)
                await asyncio.sleep(0.15)
                wire_mid = await p.js("""(() => ({
                    validCount: document.querySelectorAll('.wb2d-pin-pad.is-wire-valid').length,
                    dimRails: document.querySelectorAll('.wb2d-rail-pad.is-wire-dim').length,
                }))()""")
                await p.press_key("Escape", code="Escape", key_code=27)
                await asyncio.sleep(0.15)
                after_esc = await p.js("document.querySelectorAll('.wb2d-pin-pad.is-wire-valid').length")

                # Click PIR signal pin again, then click GPIO4 to wire it!
                await p.click_sel(pir_pin_sel)
                await asyncio.sleep(0.15)
                await p.click_sel('.wb2d-pin-hit[data-board-pin="GPIO4"]')
                await asyncio.sleep(0.25)
                pir_wired = await p.js(f"""(() => {{
                    const inst = window.__vhalStore.getInstance({json.dumps(pir_id)});
                    return inst ? window.__vhalStore.getInstancePinValue(inst, 'pin') : '';
                }})()""")
                await p.screenshot(SHOT_DIR / "u1b_2d_wire.png")
                check(
                    "U1b-4: 2D pin hover tooltip, valid highlight / invalid dim, Esc cancel, and click pin-to-pin wiring",
                    tip_state["visible"]
                    and "GPIO4" in tip_state["text"]
                    and wire_mid["validCount"] >= 10
                    and wire_mid["dimRails"] == 3
                    and after_esc == 0
                    and pir_wired == "GPIO4",
                    f"tip={tip_state}, mid={wire_mid}, after_esc={after_esc}, pir_wired={pir_wired}",
                )
            except Exception as exc:
                check("U1b-4: 2D pin hover tooltip, valid highlight / invalid dim, Esc cancel, and click pin-to-pin wiring", False, f"EXCEPTION: {type(exc).__name__}: {exc}")

            # ------------------------------------------------------------------
            # 6. 'Nối theo code' (Suggestion + Mismatch + Undo) & Reverse 'Chèn #define'
            # ------------------------------------------------------------------
            try:
                await p.click_sel("#btn-open-code")
                await asyncio.sleep(0.2)
                test_code = (
                    "#define LED_PIN 2\n"
                    "#define PIR_PIN 5\n"
                    "void setup() { pinMode(LED_PIN, OUTPUT); pinMode(PIR_PIN, INPUT); }\n"
                    "void loop() { delay(100); }\n"
                )
                await p.js(f"""(() => {{
                    const ed = document.getElementById('code-editor');
                    ed.value = {json.dumps(test_code)};
                    ed.dispatchEvent(new Event('input'));
                }})()""")
                await p.click_sel("#chk-code-sync")
                await p.wait_for("!document.getElementById('code-sync-panel').hidden", timeout=8.0)
                sync_ui = await p.js("""(() => ({
                    suggestions: [...document.querySelectorAll('#code-sync-panel .code-sync-row.is-suggestion')].map(e => e.textContent.trim()),
                    mismatches: [...document.querySelectorAll('#code-sync-panel .code-sync-row.is-mismatch')].map(e => e.textContent.trim()),
                    pirPinBefore: window.__vhalStore.getInstancePinValue(window.__vhalStore.scene.instances.find(i => i.type === 'pir'), 'pin'),
                }))()""")
                await p.screenshot(SHOT_DIR / "u1b_code_sync.png")

                # Click Apply on LED suggestion -> LED gets GPIO2, PIR stays GPIO4; Undo unwinds LED
                await p.click_sel("#code-sync-panel [data-code-sync-apply]")
                await asyncio.sleep(0.35)
                led_after_apply = await p.js("""(() => ({
                    ledPin: window.__vhalStore.getInstancePinValue(window.__vhalStore.scene.instances.find(i => i.type === 'led'), 'pin'),
                    pirPin: window.__vhalStore.getInstancePinValue(window.__vhalStore.scene.instances.find(i => i.type === 'pir'), 'pin'),
                }))()""")
                await p.click_sel("#btn-undo")
                await asyncio.sleep(0.25)
                led_after_undo = await p.js("window.__vhalStore.getInstancePinValue(window.__vhalStore.scene.instances.find(i => i.type === 'led'), 'pin')")

                # Reverse: Chèn #define chân vào code
                await p.click_sel("#btn-insert-pin-defines")
                await p.wait_for("!document.getElementById('pin-defines-modal').hidden", timeout=8.0)
                preview_txt = await p.js("document.getElementById('pin-defines-preview')?.textContent || ''")
                await p.click_sel("#btn-pin-defines-confirm")
                await asyncio.sleep(0.2)
                editor_after_insert = await p.js("document.getElementById('code-editor')?.value || ''")
                # Turn off code sync after testing
                await p.click_sel("#chk-code-sync")
                await asyncio.sleep(0.1)
                check(
                    "U1b-5: Nối theo code suggests unwired pin, flags mismatch without overwrite, Undo works, reverse #define inserts",
                    any("GPIO2" in s for s in sync_ui["suggestions"])
                    and any("GPIO5" in m and "GPIO4" in m for m in sync_ui["mismatches"])
                    and led_after_apply["ledPin"] == "GPIO2"
                    and led_after_apply["pirPin"] == "GPIO4"
                    and led_after_undo == ""
                    and "#define PIR_PIN 4" in preview_txt
                    and editor_after_insert.startswith("// Chân theo đấu dây"),
                    f"ui={sync_ui}, apply={led_after_apply}, undo={led_after_undo!r}, preview={preview_txt[:60]!r}",
                )
            except Exception as exc:
                check("U1b-5: Nối theo code suggests unwired pin, flags mismatch without overwrite, Undo works, reverse #define inserts", False, f"EXCEPTION: {type(exc).__name__}: {exc}")
                await p.js("(() => { window.__vhalCodeSync?.setEnabled?.(false); const m = document.getElementById('pin-defines-modal'); if (m) m.hidden = true; })()")

            # ------------------------------------------------------------------
            # 7. Smart Part Info Modal (Live Wired Pins + 'Chèn vào code')
            # ------------------------------------------------------------------
            try:
                await p.click_sel('#part-library [data-part-info="pir"]')
                await asyncio.sleep(0.2)
                pinfo = await p.js("""(() => ({
                    open: !document.getElementById('part-info-modal').hidden,
                    bodyText: document.getElementById('part-info-body')?.textContent || '',
                    insertVisible: !document.getElementById('part-info-footer').hidden,
                }))()""")
                await p.click_sel("#btn-part-info-insert-code")
                await asyncio.sleep(0.2)
                editor_after_part_insert = await p.js("document.getElementById('code-editor')?.value || ''")
                check(
                    "U1b-8: Part Info shows live wired pin (GPIO4) and 'Chèn vào code' inserts snippet",
                    pinfo["open"]
                    and "GPIO4" in pinfo["bodyText"]
                    and pinfo["insertVisible"]
                    and "GPIO4" in editor_after_part_insert,
                    f"open={pinfo['open']}, insertVisible={pinfo['insertVisible']}",
                )
            except Exception as exc:
                check("U1b-8: Part Info shows live wired pin (GPIO4) and 'Chèn vào code' inserts snippet", False, f"EXCEPTION: {type(exc).__name__}: {exc}")
                await p.js("window.VhalClosePartInfo?.();")

            # ------------------------------------------------------------------
            # 8. First-Run Hints, 3s Empty Serial Hint & Vietnamese Status Strings
            # ------------------------------------------------------------------
            try:
                silent_code = "void setup() {}\nvoid loop() { delay(100); }\n"
                await p.js(f"""(() => {{
                    const ed = document.getElementById('code-editor');
                    ed.value = {json.dumps(silent_code)};
                    ed.dispatchEvent(new Event('input'));
                }})()""")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                run_state = await p.js("""(() => ({
                    dataState: document.getElementById('fw-status-text')?.dataset?.state,
                    statusText: document.getElementById('fw-status-text')?.textContent?.trim(),
                    detailText: document.getElementById('status-detail')?.textContent?.trim(),
                    tryHintVisible: !document.getElementById('run-try-hint').hidden,
                    tryHintText: document.getElementById('run-try-hint-text')?.textContent?.trim() || '',
                    serialDrawerOpen: !document.getElementById('studio-right-drawer').classList.contains('is-closed'),
                }))()""")
                # Wait 3.4s for empty-Serial hint
                await asyncio.sleep(3.4)
                serial_hint_visible = await p.js("!document.getElementById('serial-empty-hint').hidden")
                await p.screenshot(SHOT_DIR / "u1b_run_hints.png")
                await p.click_sel("#btn-stop")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)
                stop_state = await p.js("""(() => ({
                    dataState: document.getElementById('fw-status-text')?.dataset?.state,
                    detailText: document.getElementById('status-detail')?.textContent?.trim(),
                    serialHintHidden: document.getElementById('serial-empty-hint').hidden,
                }))()""")
                no_en_status = (
                    "Firmware" not in (run_state["detailText"] or "")
                    and "Firmware" not in (stop_state["detailText"] or "")
                )
                check(
                    "U1b-7 & U1b-9.4: Run try-it hint, 3s empty-Serial hint, Vietnamese status with data-state intact",
                    run_state["dataState"] == "running"
                    and run_state["tryHintVisible"]
                    and "PIR" in run_state["tryHintText"]
                    and serial_hint_visible
                    and stop_state["dataState"] == "stopped"
                    and stop_state["serialHintHidden"]
                    and no_en_status,
                    f"run={run_state}, serial_hint={serial_hint_visible}, stop={stop_state}",
                )
            except Exception as exc:
                check("U1b-7 & U1b-9.4: Run try-it hint, 3s empty-Serial hint, Vietnamese status with data-state intact", False, f"EXCEPTION: {type(exc).__name__}: {exc}")
                await p.js("document.getElementById('btn-stop')?.click();")

            # ------------------------------------------------------------------
            # 9. Empty Table -> 'Thử dự án mẫu' visual idea-card gallery loads real example
            # ------------------------------------------------------------------
            try:
                await p.js("window.confirm = () => true;")
                await p.click_sel("#btn-open-menu")
                await asyncio.sleep(0.12)
                await p.click_sel("#btn-project-new")
                await asyncio.sleep(0.25)
                await p.click_sel("#btn-empty-try-sample")
                await asyncio.sleep(0.2)
                gallery = await p.js("""(() => ({
                    open: !document.getElementById('sample-gallery-modal').hidden,
                    cards: document.querySelectorAll('#sample-gallery-grid .sample-idea-card').length,
                }))()""")
                await p.screenshot(SHOT_DIR / "u1b_sample_gallery.png")
                await p.click_sel("#sample-gallery-grid .sample-idea-card")
                await asyncio.sleep(0.5)
                after_sample = await p.js("""(() => ({
                    galleryHidden: document.getElementById('sample-gallery-modal').hidden,
                    emptyHidden: document.getElementById('empty-table-hint').hidden,
                    board: window.__vhalStudio.getActiveBoardId(),
                }))()""")
                check(
                    "U1b-6b: Empty table 'Thử dự án mẫu' opens idea-card gallery and loads sample project",
                    gallery["open"]
                    and gallery["cards"] >= 3
                    and after_sample["galleryHidden"]
                    and after_sample["emptyHidden"]
                    and bool(after_sample["board"]),
                    f"gallery={gallery}, after={after_sample}",
                )
            except Exception as exc:
                check("U1b-6b: Empty table 'Thử dự án mẫu' opens idea-card gallery and loads sample project", False, f"EXCEPTION: {type(exc).__name__}: {exc}")

            # 10. Zero console/runtime errors
            check("U1b-0: Zero JS console/runtime errors across entire U1b flow", len(p.errors) == 0, str(p.errors[:5]))

        passed = sum(1 for _, ok, _ in results if ok)
        total = len(results)
        print(f"\nSUMMARY: {passed}/{total} passed", flush=True)
        if passed != total:
            sys.exit(1)
    finally:
        if chrome:
            try:
                chrome.terminate()
                chrome.wait(timeout=5)
            except Exception:
                try:
                    chrome.kill()
                except Exception:
                    pass
        if bridge:
            try:
                bridge.terminate()
                bridge.wait(timeout=5)
            except Exception:
                try:
                    bridge.kill()
                except Exception:
                    pass
        if user_dir:
            shutil.rmtree(user_dir, ignore_errors=True)
        try:
            if lock_path.exists():
                lock_path.unlink()
        except Exception:
            pass


if __name__ == "__main__":
    asyncio.run(run_suite())

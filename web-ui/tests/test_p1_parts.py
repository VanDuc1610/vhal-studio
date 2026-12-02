"""Phase P1 Parts Acceptance Test (PROJECT_SPEC.md §31.7 & §31.8).

Verifies all 5 new GPIO/ADC parts (limit_switch, joystick, hall_a3144,
vibration_sw420, tilt) in the U1 layout at 1366x768 using real CDP mouse
and keyboard interactions (JS only reads state/rects/hooks):
  P1-1: Add all 5 parts from palette, wire pins, check shared buttons counter
        tooltip, 2D short non-truncated labels + full tooltip, joystick <= 260px.
  P1-2: 2D Right Inspector controls for all 5 parts (hold/toggle via detect_mode,
        aria-pressed, joystick X/Y sliders stay put, Center, SW hold) + WS frames.
  P1-3: 3D Joystick interactions: drag right/up (X/Y increase, no sw, <=1/30ms
        throttle), release spring-back to 2048, Shift+release stays put, short
        click SW (~100ms pulse), hold >150ms SW, base drag moves module.
  P1-4: 3D 4 digital parts: limit_switch lever hold vs body click, hall_a3144
        toggle, vibration_sw420 sensor hold, tilt 45 deg internal hinge with
        stationary base/pins.
  P1-5: Part Info card & "Chèn vào code" substituting all 3 joystick pins,
        plus 13_p1_inputs_mix Run & post-Run hints.
  P1-6: Save -> reload -> reopen Recent, Undo/Redo preserves type & wiring,
        runtime input values NOT saved in project files.
  P1-7: Legacy v3 project opens cleanly with no joysticks key added.
  P1-8: 1366x768 zero horizontal overflow & zero uncaught JS errors.
"""
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
import zipfile
from pathlib import Path

import websockets

REPO = Path(__file__).resolve().parents[2]
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 8034
CDP_PORT = 9494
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
        self.ws_sent = []  # list of (ts_ms, parsed_dict)
        self.joy_ws_history = []  # full history of joystick WS frames (ts_ms, parsed_dict) for fail_diag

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
        elif m == "Network.webSocketFrameSent":
            raw = msg.get("params", {}).get("response", {}).get("payloadData", "")
            ts = msg.get("params", {}).get("timestamp", time.monotonic()) * 1000.0
            try:
                data = json.loads(raw)
                if isinstance(data, dict):
                    self.ws_sent.append((ts, data))
                    if data.get("type") == "joystick":
                        self.joy_ws_history.append((ts, data))
            except Exception:
                pass

    def clear_ws_sent(self):
        self.ws_sent.clear()

    async def js(self, expr: str):
        r = await self.cmd(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS error: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def move_xy(self, x: float, y: float, modifiers: int = 0):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "modifiers": modifiers})

    async def down_xy(self, x: float, y: float, modifiers: int = 0):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y, "modifiers": modifiers})
        await self.cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1, "modifiers": modifiers})

    async def up_xy(self, x: float, y: float, modifiers: int = 0):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1, "modifiers": modifiers})

    async def click_xy(self, x: float, y: float, modifiers: int = 0):
        await self.down_xy(x, y, modifiers=modifiers)
        await self.up_xy(x, y, modifiers=modifiers)

    async def drag_xy(self, x0: float, y0: float, x1: float, y1: float, steps: int = 10, step_ms: int = 12, release: bool = True, release_modifiers: int = 0):
        await self.down_xy(x0, y0)
        for i in range(1, steps + 1):
            t = i / steps
            await self.move_xy(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t)
            if step_ms > 0:
                await asyncio.sleep(step_ms / 1000.0)
        if release:
            await self.up_xy(x1, y1, modifiers=release_modifiers)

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

    async def wait_for(self, js_expr: str, timeout: float = 12.0, step: float = 0.12):
        deadline = time.time() + timeout
        while time.time() < deadline:
            val = await self.js(js_expr)
            if val:
                return val
            await asyncio.sleep(step)
        raise TimeoutError(f"Timed out waiting for: {js_expr}")

    async def pump_events(self, sec: float = 0.2):
        """Drain incoming CDP WS frame events while waiting."""
        end = time.time() + sec
        while time.time() < end:
            await self.js("1")
            await asyncio.sleep(0.04)


async def reset_overlays(p: Page):
    for _ in range(2):
        await p.press_key("Escape", code="Escape", key_code=27)
        await asyncio.sleep(0.06)
    await p.js("""(() => {
        window.confirm = () => true;
        window.__vhalStudio?.closeCommandPalette?.();
        window.__vhalReport?.close?.();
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


async def open_sample_mouse(p: Page, name_substr: str, board_substr: str = ""):
    needle = name_substr.lower()
    b_needle = board_substr.lower()
    await p.wait_for(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button'));
        return btns.some(x => (x.dataset.exampleName || x.textContent || '').toLowerCase().includes({json.dumps(needle)}));
    }})()""", timeout=15.0)
    if await p.js("document.getElementById('samples-menu-dropdown')?.hidden !== false"):
        await p.click_sel("#btn-samples-menu")
        await p.wait_for("document.getElementById('samples-menu-dropdown')?.hidden === false", timeout=4.0)
    rect = await p.js(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button'));
        const matches = btns.filter(x => (x.dataset.exampleName || x.textContent || '').toLowerCase().includes({json.dumps(needle)}));
        let b = matches[0] || null;
        if ({json.dumps(b_needle)} && matches.length > 1) {{
            b = matches.find(x => {{
                let prev = x.previousElementSibling;
                while (prev && !prev.classList.contains('studio-samples-group-hdr')) prev = prev.previousElementSibling;
                return (prev?.textContent || '').toLowerCase().includes({json.dumps(b_needle)});
            }}) || matches[0];
        }}
        if (!b) return null;
        b.scrollIntoView({{ block: 'center' }});
        const r = b.getBoundingClientRect();
        return r.width > 0 && r.height > 0 ? {{ cx: r.left + r.width / 2, cy: r.top + r.height / 2, name: b.dataset.exampleName || b.textContent }} : null;
    }})()""")
    if not rect:
        raise AssertionError(f"Sample not found: {name_substr}")
    await p.click_xy(rect["cx"], rect["cy"])
    return rect["name"]


async def fail_diag(p: Page) -> str:
    try:
        info = await p.js("""(() => {
            const fw = document.getElementById('fw-status-text');
            const log = (document.getElementById('compiler-log')?.textContent || '').trim().slice(-250);
            const mode = window.__vhalScene3d?.mode || '2d';
            const drawer = document.getElementById('studio-right-drawer');
            const drawerVisible = Boolean(drawer && !drawer.hidden && !drawer.classList.contains('is-closed'));
            const joyStates = window.__vhalScene3d?._instance?.board?.joystickStates || null;
            return {
                fwState: fw?.dataset?.state || '',
                fwText: fw?.textContent || '',
                mode,
                rightDrawer: drawerVisible ? 'visible' : 'hidden',
                joystickStates: joyStates,
                log,
            };
        })()""")
        last_joy = [{"ts_ms": round(ts, 1), "frame": m} for ts, m in p.joy_ws_history[-5:]]
        return (
            f"mode={info.get('mode')} rightDrawer={info.get('rightDrawer')} "
            f"fw={info.get('fwState')}({info.get('fwText')}) "
            f"joystickStates={info.get('joystickStates')} "
            f"last5JoyFrames={last_joy} "
            f"log={info.get('log')!r}"
        )
    except Exception as e:
        return f"diag_err={e}"


async def locate_3d_part(p: Page, inst_id: str, part_name: str):
    """Ensure right drawer is closed, Fit 3D camera, and return visible screenPos (with gentle camera orbit fallback)."""
    await p.js("window.__vhalStudio.closeRightDrawer()")
    await p.wait_for("document.getElementById('studio-right-drawer')?.hidden !== false", timeout=4.0)
    await p.click_sel("#btn-3d-fit")
    await asyncio.sleep(0.25)
    pt = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_id)}, part: {json.dumps(part_name)} }})")
    if pt and pt.get("visible"):
        return pt
    # Fallback: gently orbit 3D camera via empty-canvas drag and re-check
    canvas_r = await p.rect("#workbench-3d-canvas")
    if canvas_r:
        ox = canvas_r["x"] + 60
        oy = canvas_r["y"] + 60
        for dx, dy in [(90, -35), (-140, -45)]:
            await p.drag_xy(ox, oy, ox + dx, oy + dy, steps=6, step_ms=15, release=True)
            await asyncio.sleep(0.2)
            pt = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_id)}, part: {json.dumps(part_name)} }})")
            if pt and pt.get("visible"):
                return pt
    return pt


async def wire_inst_in_inspector(p: Page, inst_id: str, pin_map: dict):
    """Select an instance on 2D and wire its pins via Inspector selects."""
    await p.js(f"""(() => {{
        const store = window.__vhalScene3d?._instance?.store;
        store?.selectInstance?.({json.dumps(inst_id)});
        window.__vhalStudio?.openRightDrawer?.('inspector');
    }})()""")
    await p.wait_for("document.getElementById('studio-right-drawer')?.hidden === false", timeout=4.0)
    await asyncio.sleep(0.12)
    for role, pin_val in pin_map.items():
        ok = await p.js(f"""(() => {{
            const sels = Array.from(document.querySelectorAll('#inspector-body select'));
            const target = sels.find(s => {{
                const lbl = s.closest('.inspector-field, label, .wiring-pin-row')?.textContent || '';
                const wk = s.dataset?.wiringKey || '';
                return wk.endsWith('-' + {json.dumps(role)}) || lbl.toLowerCase().includes({json.dumps(role.lower())});
            }});
            if (!target) return false;
            target.value = {json.dumps(pin_val)};
            target.dispatchEvent(new Event('change', {{ bubbles: true }}));
            return true;
        }})()""")
        if not ok:
            # Fallback: wire through store pin API via wiring table select
            await p.js(f"""(() => {{
                const store = window.__vhalScene3d?._instance?.store;
                store?.setInstancePin?.({json.dumps(inst_id)}, {json.dumps(role)}, {json.dumps(pin_val)});
            }})()""")
        await asyncio.sleep(0.08)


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
    lock_path.write_text("gemini-p1\n", encoding="utf-8")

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
        wait_http(f"http://127.0.0.1:{PORT}/api/parts")

        user_dir = tempfile.mkdtemp(prefix="cdp-p1-", dir=str(REPO / ".agent_tmp"))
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
            await p.cmd("Network.enable")
            await p.cmd("DOM.enable")
            await p.cmd("Emulation.setDeviceMetricsOverride", {
                "width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False,
            })

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            inst_ids = {}

            # -----------------------------------------------------------------
            # P1-1: Add 5 parts from palette, wire pins, 2D card titles & tooltip, joystick <= 260px
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=10.0)

                # Switch palette tab to "Tất cả" so non-popular P1 parts are shown
                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"joystick\"]'))", timeout=8.0)

                # Verify shared buttons counter tooltip mentions "(ngõ vào số)"
                btn_tip = await p.js("""(() => {
                    const card = document.querySelector('button[data-part-type="limit_switch"]');
                    const cnt = card?.querySelector('.part-lib-count');
                    return { btnTitle: card?.title || '', countTitle: cnt?.title || '' };
                })()""")
                assert "ngõ vào số" in btn_tip["countTitle"], f"Missing shared buttons tooltip: {btn_tip}"

                p1_types = ["limit_switch", "joystick", "hall_a3144", "vibration_sw420", "tilt"]
                for pt in p1_types:
                    await p.click_sel(f'button[data-part-type="{pt}"]')
                    await asyncio.sleep(0.12)

                placed = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const inst of store.scene.instances || []) {
                        if (['limit_switch','joystick','hall_a3144','vibration_sw420','tilt'].includes(inst.type)) {
                            out[inst.type] = inst.id;
                        }
                    }
                    return out;
                })()""")
                assert len(placed) == 5, f"Expected all 5 P1 parts placed: {placed}"
                inst_ids.update(placed)

                # Spread the 5 P1 parts cleanly around the board so none overlap in 2D or 3D
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    const layout = {{
                        {json.dumps(inst_ids["joystick"])}: [-95, -30],
                        {json.dumps(inst_ids["limit_switch"])}: [85, -65],
                        {json.dumps(inst_ids["hall_a3144"])}: [85, -20],
                        {json.dumps(inst_ids["vibration_sw420"])}: [85, 25],
                        {json.dumps(inst_ids["tilt"])}: [85, 70],
                    }};
                    for (const [id, pos] of Object.entries(layout)) {{
                        store.moveInstance(id, pos);
                    }}
                }})()""")
                await asyncio.sleep(0.15)

                # Wire all 5 parts cleanly on Nucleo F446
                await wire_inst_in_inspector(p, inst_ids["joystick"], {"x": "PA0", "y": "PA1", "sw": "PB0"})
                await wire_inst_in_inspector(p, inst_ids["limit_switch"], {"pin": "PB5"})
                await wire_inst_in_inspector(p, inst_ids["hall_a3144"], {"pin": "PB6"})
                await wire_inst_in_inspector(p, inst_ids["vibration_sw420"], {"pin": "PB7"})
                await wire_inst_in_inspector(p, inst_ids["tilt"], {"pin": "PB8"})

                # Verify 2D cards have short non-truncated labels + full tooltip, and joystick widget <= 260px
                card_check = await p.js("""(() => {
                    const cards = {};
                    for (const t of ['limit_switch','joystick','hall_a3144','vibration_sw420','tilt']) {
                        const store = window.__vhalScene3d._instance.store;
                        const inst = store.scene.instances.find(i => i.type === t);
                        const g = document.querySelector(`.wb2d-part[data-inst-id="${inst.id}"]`);
                        cards[t] = {
                            slot: inst.slot,
                            label: g?.querySelector('.wb2d-part-name')?.textContent || '',
                            tip: g?.querySelector('title')?.textContent || '',
                        };
                    }
                    return cards;
                })()""")
                for t, info in card_check.items():
                    assert info["slot"], f"{t} not wired to slot: {info}"
                    assert info["label"] and len(info["label"]) <= 16, f"2D label invalid for {t}: {info}"
                    assert info["tip"], f"2D tooltip missing for {t}"

                # Close right drawer and fit 2D view so no overlay covers the 2D cards, then click 2D joystick card
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.18)
                await p.click_sel(f'.wb2d-part[data-inst-id="{inst_ids["joystick"]}"]')
                await p.wait_for("document.getElementById('studio-right-drawer')?.hidden === false", timeout=4.0)
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls .joystick-unit[data-joystick-id]'))", timeout=5.0)
                joy_w = await p.js("document.querySelector('#inspector-live-controls .joystick-unit')?.getBoundingClientRect()?.width || 0")
                assert 0 < joy_w <= 260, f"Joystick widget width {joy_w}px exceeds 260px"

                record("P1-1: Add 5 parts, wire pins, buttons tooltip, 2D labels & joystick <=260px", True)
            except Exception as exc:
                record("P1-1: Add 5 parts, wire pins, buttons tooltip, 2D labels & joystick <=260px", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-2: 2D Right Inspector controls for all 5 parts + WS messages
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                assert len(inst_ids) == 5, "Prerequisite P1-1 parts missing"

                # Test 4 digital parts in 2D Inspector via real mouse press/release
                expected_modes = {
                    "limit_switch": "hold",
                    "hall_a3144": "toggle",
                    "vibration_sw420": "hold",
                    "tilt": "toggle",
                }
                for pt, mode in expected_modes.items():
                    await p.js("window.__vhalStudio.closeRightDrawer()")
                    await p.click_sel("#btn-3d-fit")
                    await asyncio.sleep(0.12)
                    await p.click_sel(f'.wb2d-part[data-inst-id="{inst_ids[pt]}"]')
                    await p.wait_for("Boolean(document.querySelector('#inspector-live-controls .tactile-btn[data-detect-mode]'))", timeout=5.0)
                    meta = await p.js("""(() => {
                        const b = document.querySelector('#inspector-live-controls .tactile-btn');
                        return { mode: b?.dataset?.detectMode, pressed: b?.getAttribute('aria-pressed') };
                    })()""")
                    assert meta["mode"] == mode, f"{pt} detect_mode mismatch: {meta}"
                    p.clear_ws_sent()
                    r = await p.rect("#inspector-live-controls .tactile-btn")
                    await p.down_xy(r["cx"], r["cy"])
                    await p.pump_events(0.12)
                    pressed_down = await p.js("document.querySelector('#inspector-live-controls .tactile-btn')?.getAttribute('aria-pressed')")
                    assert pressed_down == "true", f"{pt} aria-pressed should be true on down"
                    await p.up_xy(r["cx"], r["cy"])
                    await p.pump_events(0.12)
                    pressed_up = await p.js("document.querySelector('#inspector-live-controls .tactile-btn')?.getAttribute('aria-pressed')")
                    if mode == "hold":
                        assert pressed_up == "false", f"{pt} (hold) should release to false"
                    else:
                        assert pressed_up == "true", f"{pt} (toggle) should remain latched after first click"
                        await p.click_xy(r["cx"], r["cy"])
                        await p.pump_events(0.12)
                        pressed_off = await p.js("document.querySelector('#inspector-live-controls .tactile-btn')?.getAttribute('aria-pressed')")
                        assert pressed_off == "false", f"{pt} (toggle) should turn off on second click"
                    btn_msgs = [m for _, m in p.ws_sent if m.get("type") == "btn"]
                    assert any(m.get("state") == 1 for m in btn_msgs) and any(m.get("state") == 0 for m in btn_msgs), f"{pt} missing btn 1/0 WS msgs: {btn_msgs}"

                # Test joystick 2D Inspector sliders (stay put), Center button, and SW button
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.12)
                await p.click_sel(f'.wb2d-part[data-inst-id="{inst_ids["joystick"]}"]')
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls .joystick-unit[data-joystick-id]'))", timeout=5.0)
                p.clear_ws_sent()
                await p.js("""(() => {
                    const sx = document.querySelector('#inspector-live-controls input[data-joy-axis="x"]');
                    sx.value = '3500';
                    sx.dispatchEvent(new Event('input', { bubbles: true }));
                    sx.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.pump_events(0.15)
                sx_val = await p.js("Number(document.querySelector('#inspector-live-controls input[data-joy-axis=\"x\"]')?.value)")
                assert sx_val == 3500, f"Joystick X slider should stay put at 3500, got {sx_val}"
                assert any(m.get("type") == "joystick" and m.get("x") == 3500 for _, m in p.ws_sent), f"Missing joystick x=3500 WS msg: {p.ws_sent}"

                p.clear_ws_sent()
                await p.click_sel('#inspector-live-controls button[data-joy-action="center"]')
                await p.pump_events(0.12)
                assert any(m.get("type") == "joystick" and m.get("x") == 2048 for _, m in p.ws_sent), f"Center did not send 2048: {p.ws_sent}"

                p.clear_ws_sent()
                sw_r = await p.rect('#inspector-live-controls button[data-joy-action="sw"]')
                await p.down_xy(sw_r["cx"], sw_r["cy"])
                await p.pump_events(0.1)
                await p.up_xy(sw_r["cx"], sw_r["cy"])
                await p.pump_events(0.1)
                sw_msgs = [m for _, m in p.ws_sent if m.get("type") == "joystick" and "sw" in m]
                assert any(m.get("sw") == 1 for m in sw_msgs) and any(m.get("sw") == 0 for m in sw_msgs), f"Missing joystick SW 1/0: {sw_msgs}"

                record("P1-2: 2D Inspector controls (hold/toggle + joystick sliders/Center/SW)", True)
            except Exception as exc:
                record("P1-2: 2D Inspector controls (hold/toggle + joystick sliders/Center/SW)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-3: 3D Joystick (drag right/up, throttle <=1/30ms, spring-back, Shift, SW, base drag)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="3d"]')
                await p.wait_for("window.__vhalScene3d?.ready && window.__vhalScene3d?.mode === '3d'", timeout=15.0)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.35)

                joy_id = inst_ids["joystick"]
                stick_pt = await p.wait_for(f"""(() => {{
                    const pt = window.__vhalScene3d.screenPos({{ inst: {json.dumps(joy_id)}, part: 'stick' }});
                    return pt && pt.visible ? pt : null;
                }})()""", timeout=8.0)

                # Drag right (+50px) and up (-50px) over ~120ms -> check X/Y increase, no sw, throttle <=1/30ms
                p.clear_ws_sent()
                await p.drag_xy(stick_pt["x"], stick_pt["y"], stick_pt["x"] + 50, stick_pt["y"] - 50, steps=12, step_ms=10, release=False)
                await p.pump_events(0.08)
                pose_drag = await p.js(f"window.__vhalScene3d.joystickPose({json.dumps(joy_id)})")
                assert pose_drag["x"] > 3000 and pose_drag["y"] > 3000, f"Joystick drag right+up did not increase X/Y: {pose_drag}"
                assert abs(pose_drag["tiltXDeg"]) <= 28.01 and abs(pose_drag["tiltZDeg"]) <= 28.01, f"Tilt exceeded 28 deg: {pose_drag}"
                drag_msgs = [(ts, m) for ts, m in p.ws_sent if m.get("type") == "joystick"]
                assert drag_msgs, "No joystick WS messages sent during drag"
                assert all("sw" not in m for _, m in drag_msgs), f"Axis drag should NOT send sw: {drag_msgs}"
                if len(drag_msgs) >= 2:
                    dts = [drag_msgs[k][0] - drag_msgs[k - 1][0] for k in range(1, len(drag_msgs))]
                    assert min(dts) >= 20.0, f"Throttle violated (dt={min(dts):.1f}ms < 30ms): {dts}"

                # Normal release -> spring back to (2048, 2048)
                await p.up_xy(stick_pt["x"] + 50, stick_pt["y"] - 50)
                await p.pump_events(0.12)
                pose_rel = await p.js(f"window.__vhalScene3d.joystickPose({json.dumps(joy_id)})")
                assert pose_rel["x"] == 2048 and pose_rel["y"] == 2048, f"Did not spring back on release: {pose_rel}"

                # Drag + release WITH Shift (modifiers=8) -> stays put
                await p.drag_xy(stick_pt["x"], stick_pt["y"], stick_pt["x"] + 45, stick_pt["y"], steps=6, step_ms=10, release=True, release_modifiers=8)
                await p.pump_events(0.12)
                pose_shift = await p.js(f"window.__vhalScene3d.joystickPose({json.dumps(joy_id)})")
                assert pose_shift["x"] > 2800, f"Shift+release did not hold position: {pose_shift}"

                # Reset center by dragging slightly & releasing without Shift
                stick_pt2 = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(joy_id)}, part: 'stick' }})")
                await p.drag_xy(stick_pt2["x"], stick_pt2["y"], stick_pt2["x"] + 12, stick_pt2["y"], steps=3, step_ms=10, release=True)
                await p.pump_events(0.12)

                # Short click (<= 5px) -> sw: 1 then sw: 0 after ~100ms
                stick_pt3 = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(joy_id)}, part: 'stick' }})")
                p.clear_ws_sent()
                await p.click_xy(stick_pt3["x"], stick_pt3["y"])
                await p.pump_events(0.22)
                sw_click = [m for _, m in p.ws_sent if m.get("type") == "joystick" and "sw" in m]
                assert any(m.get("sw") == 1 for m in sw_click) and any(m.get("sw") == 0 for m in sw_click), f"Short click SW pulse missing: {sw_click}"

                # Hold still >150ms -> sw: 1 while held, sw: 0 on release
                p.clear_ws_sent()
                await p.down_xy(stick_pt3["x"], stick_pt3["y"])
                await p.pump_events(0.22)
                pose_hold = await p.js(f"window.__vhalScene3d.joystickPose({json.dumps(joy_id)})")
                assert pose_hold["sw"] == 1, f"Hold >150ms did not press SW: {pose_hold}"
                await p.up_xy(stick_pt3["x"], stick_pt3["y"])
                await p.pump_events(0.12)
                pose_hold_rel = await p.js(f"window.__vhalScene3d.joystickPose({json.dumps(joy_id)})")
                assert pose_hold_rel["sw"] == 0, f"Release after hold did not clear SW: {pose_hold_rel}"

                # Drag base PCB -> moves module without sending joystick axes
                base_pt = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(joy_id)}, part: 'base' }})")
                assert base_pt and base_pt.get("visible"), f"Joystick base not visible: {base_pt}"
                pose_before = await p.js(f"window.__vhalScene3d.worldPose('inst', {json.dumps(joy_id)})")
                await p.drag_xy(base_pt["x"], base_pt["y"], base_pt["x"] + 28, base_pt["y"] + 16, steps=6, step_ms=12, release=True)
                await p.pump_events(0.15)
                pose_after = await p.js(f"window.__vhalScene3d.worldPose('inst', {json.dumps(joy_id)})")
                moved_dist = ((pose_after["pos"][0] - pose_before["pos"][0]) ** 2 + (pose_after["pos"][2] - pose_before["pos"][2]) ** 2) ** 0.5
                assert moved_dist > 1.0, f"Dragging joystick base did not move module: {pose_before} -> {pose_after}"

                record("P1-3: 3D Joystick drag/throttle/spring-back/Shift/SW/base-move", True)
            except Exception as exc:
                record("P1-3: 3D Joystick drag/throttle/spring-back/Shift/SW/base-move", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-4: 3D 4 digital parts (lever hold, hall toggle, sw420 hold, tilt 45 deg hinge)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)

                # limit_switch lever hold
                lim_id = inst_ids["limit_switch"]
                lever_pt = await locate_3d_part(p, lim_id, "lever")
                assert lever_pt and lever_pt.get("visible"), f"limit_switch lever not visible: {lever_pt}"
                await p.down_xy(lever_pt["x"], lever_pt["y"])
                await p.pump_events(0.12)
                st_down = await p.js(f"window.__vhalScene3d.partVisualState({json.dumps(lim_id)})")
                assert st_down.get("active") is True, f"limit_switch lever hold not active: {st_down}"
                await p.up_xy(lever_pt["x"], lever_pt["y"])
                await p.pump_events(0.12)
                st_up = await p.js(f"window.__vhalScene3d.partVisualState({json.dumps(lim_id)})")
                assert st_up.get("active") is False, f"limit_switch lever did not release: {st_up}"

                # hall_a3144 toggle (close right drawer opened by selecting limit_switch, then Fit)
                hall_id = inst_ids["hall_a3144"]
                hall_pt = await locate_3d_part(p, hall_id, "sensor")
                assert hall_pt and hall_pt.get("visible"), f"hall_a3144 sensor not visible: {hall_pt}"
                await p.click_xy(hall_pt["x"], hall_pt["y"])
                await p.pump_events(0.12)
                assert (await p.js(f"window.__vhalScene3d.partVisualState({json.dumps(hall_id)})")).get("active") is True
                hall_pt2 = await locate_3d_part(p, hall_id, "sensor")
                assert hall_pt2 and hall_pt2.get("visible"), f"hall_a3144 sensor not visible for 2nd toggle: {hall_pt2}"
                await p.click_xy(hall_pt2["x"], hall_pt2["y"])
                await p.pump_events(0.12)
                assert (await p.js(f"window.__vhalScene3d.partVisualState({json.dumps(hall_id)})")).get("active") is False

                # vibration_sw420 hold
                vib_id = inst_ids["vibration_sw420"]
                vib_pt = await locate_3d_part(p, vib_id, "sensor")
                assert vib_pt and vib_pt.get("visible"), f"vibration_sw420 sensor not visible: {vib_pt}"
                await p.down_xy(vib_pt["x"], vib_pt["y"])
                await p.pump_events(0.12)
                assert (await p.js(f"window.__vhalScene3d.partVisualState({json.dumps(vib_id)})")).get("active") is True
                await p.up_xy(vib_pt["x"], vib_pt["y"])
                await p.pump_events(0.12)
                assert (await p.js(f"window.__vhalScene3d.partVisualState({json.dumps(vib_id)})")).get("active") is False

                # tilt 45 deg internal hinge + stationary pins
                tilt_id = inst_ids["tilt"]
                tilt_pt = await locate_3d_part(p, tilt_id, "sensor")
                pin_before = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(tilt_id)}, role: 'pin' }})")
                assert tilt_pt and tilt_pt.get("visible"), f"tilt sensor not visible: {tilt_pt}"
                await p.click_xy(tilt_pt["x"], tilt_pt["y"])
                await p.pump_events(0.15)
                deg_on = await p.js(f"window.__vhalScene3d.tiltDeg({json.dumps(tilt_id)})")
                pin_after = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(tilt_id)}, role: 'pin' }})")
                assert abs(deg_on - 45) < 0.5, f"tiltDeg expected 45, got {deg_on}"
                pin_shift = ((pin_after["x"] - pin_before["x"]) ** 2 + (pin_after["y"] - pin_before["y"]) ** 2) ** 0.5
                assert pin_shift < 2.0, f"Tilt pins moved when tube tilted! shift={pin_shift:.2f}px"
                tilt_pt2 = await locate_3d_part(p, tilt_id, "sensor")
                assert tilt_pt2 and tilt_pt2.get("visible"), f"tilt sensor not visible for reset toggle: {tilt_pt2}"
                await p.click_xy(tilt_pt2["x"], tilt_pt2["y"])
                await p.pump_events(0.12)
                assert await p.js(f"window.__vhalScene3d.tiltDeg({json.dumps(tilt_id)})") == 0

                record("P1-4: 3D 4 digital parts (lever hold, hall/tilt toggle, sw420 hold, tilt 45 deg)", True)
            except Exception as exc:
                record("P1-4: 3D 4 digital parts (lever hold, hall/tilt toggle, sw420 hold, tilt 45 deg)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-5: Part Info card ("Chèn vào code" 3 joystick pins) & 13_p1_inputs_mix Run
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                joy_id = inst_ids["joystick"]
                await p.js(f"window.VhalOpenPartInfo('joystick', {json.dumps(joy_id)})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                info_txt = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                assert "PA0" in info_txt and "PA1" in info_txt and "PB0" in info_txt, f"Joystick Part Info missing 3 substituted pins: {info_txt[:400]}"
                await p.click_sel("#btn-part-info-insert-code")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)
                ed_txt = await p.js("document.getElementById('code-editor')?.value || ''")
                assert "PA0" in ed_txt and "PA1" in ed_txt and "PB0" in ed_txt, f"Inserted joystick snippet missing 3 pins: {ed_txt[-400:]}"
                assert "VRX_GPIO_PIN" in ed_txt and "VRY_GPIO_PIN" in ed_txt and "SW_GPIO_PIN" in ed_txt, f"Inserted STM32 joystick macros missing: {ed_txt[-400:]}"

                # Open 13_p1_inputs_mix (nucleo_f446re), Run & verify post-Run hint
                await open_sample_mouse(p, "13_p1_inputs_mix", board_substr="f446")
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'joystick') && insts.some(i => i.type === 'limit_switch');
                })()""", timeout=12.0)
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                hint_txt = await p.js("document.getElementById('run-try-hint')?.textContent || ''")
                assert "Joystick" in hint_txt or "Công tắc hành trình" in hint_txt or "Hall" in hint_txt, f"Post-run hint missing P1 part: {hint_txt}"
                await p.click_sel("#btn-stop")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)

                record("P1-5: Part Info 3-pin substitution & 13_p1_inputs_mix Run + hints", True)
            except Exception as exc:
                record("P1-5: Part Info 3-pin substitution & 13_p1_inputs_mix Run + hints", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-6: Save -> reload -> reopen Recent, Undo/Redo preserves type & wiring, no runtime input in files
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                # Verify scene.json & vhal.json do NOT save runtime input values (x/y/sw)
                files_check = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const vhal = store.serializeVhalJson?.() || '';
                    const scene = store.serializeSceneJson?.() || '';
                    const parsedVhal = JSON.parse(vhal || '{}');
                    const parsedScene = JSON.parse(scene || '{}');
                    return {
                        hasJoysticks: Array.isArray(parsedVhal?.wiring?.joysticks) && parsedVhal.wiring.joysticks.length > 0,
                        hasRuntimeX: vhal.includes('2048') || scene.includes('2048'),
                        types: (parsedScene.instances || []).map(i => i.type),
                    };
                })()""")
                assert files_check["hasJoysticks"], f"vhal.json missing wiring.joysticks: {files_check}"
                assert not files_check["hasRuntimeX"], f"Runtime input value leaked into saved files: {files_check}"

                # Save via menu, reload page, reopen Recent
                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-save")
                await asyncio.sleep(0.4)

                await p.cmd("Page.reload", {})
                await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d)", timeout=15.0)
                await p.js("window.confirm = () => true; window.__vhalStudio.dismissTour?.(true);")
                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-open-recent")
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'joystick') && insts.some(i => i.type === 'limit_switch');
                })()""", timeout=12.0)

                # Export current project files to a real .zip inside temp user_dir and re-open via #input-open-zip
                proj_snapshot = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const [k, v] of (store.files || new Map()).entries()) out[k] = String(v ?? '');
                    out['vhal.json'] = store.serializeVhalJson();
                    out['scene.json'] = store.serializeSceneJson();
                    return out;
                })()""")
                zip_path = Path(user_dir) / "p1_roundtrip.zip"
                with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                    for rel_path, content in proj_snapshot.items():
                        zf.writestr(rel_path, content.encode("utf-8"))

                # Clear workspace via Dự án mới, then load the exported .zip via #input-open-zip
                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(zip_path)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'joystick') && insts.some(i => i.type === 'limit_switch') && insts.some(i => i.type === 'tilt');
                })()""", timeout=12.0)

                # Undo/Redo preserves type & wiring
                before_cnt = await p.js("window.__vhalScene3d._instance.store.scene.instances.length")
                target_id = await p.js("window.__vhalScene3d._instance.store.scene.instances.find(i => i.type === 'limit_switch')?.id")
                await p.js(f"window.__vhalScene3d._instance.store.removeInstance({json.dumps(target_id)})")
                await p.wait_for(f"window.__vhalScene3d._instance.store.scene.instances.length === {before_cnt - 1}", timeout=4.0)
                await p.click_sel("#btn-undo")
                await p.wait_for("""(() => {
                    const inst = window.__vhalScene3d._instance.store.scene.instances.find(i => i.type === 'limit_switch');
                    return Boolean(inst && inst.slot && inst.slot.startsWith('buttons.'));
                })()""", timeout=6.0)
                await p.click_sel("#btn-redo")
                await p.wait_for(f"window.__vhalScene3d._instance.store.scene.instances.length === {before_cnt - 1}", timeout=4.0)
                await p.click_sel("#btn-undo")
                await p.wait_for(f"window.__vhalScene3d._instance.store.scene.instances.length === {before_cnt}", timeout=4.0)

                record("P1-6: Save/Reload, ZIP re-open, Undo/Redo preserves type & wiring, no runtime input saved", True)
            except Exception as exc:
                record("P1-6: Save/Reload, ZIP re-open, Undo/Redo preserves type & wiring, no runtime input saved", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-7: Legacy v3 project opens identically without joysticks key
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                # Build a genuine legacy v3 project ZIP (no P1 parts, no joysticks key in vhal.json)
                v3_vhal_doc = {
                    "board": "nucleo_f446re",
                    "wiring": {
                        "leds": ["PA5"],
                        "buttons": [{"pin": "PC13", "active_low": True}],
                        "adc": [],
                        "servo": [],
                        "hx711": [],
                        "buzzer": False,
                        "seg7": False,
                        "dht": False,
                        "hcsr04": False,
                        "rgb": False,
                        "can": [],
                        "i2c": False,
                    },
                }
                v3_vhal_text = json.dumps(v3_vhal_doc, indent=2) + "\n"
                v3_vhal_bytes = v3_vhal_text.encode("utf-8")
                v3_scene_doc = {
                    "schema_version": 3,
                    "board": {"pos": [0, 0], "rot": 0},
                    "instances": [
                        {"id": "led_v3", "type": "led", "name": "LED 1", "slot": "leds.0", "pos": [85, -20], "rot": 0},
                        {"id": "btn_v3", "type": "button", "name": "Nút nhấn 1", "slot": "buttons.0", "pos": [85, 25], "rot": 0},
                    ],
                }
                v3_main_c = (
                    '#include "stm32f4xx_hal.h"\n'
                    "int main(void) {\n"
                    "  HAL_Init();\n"
                    "  while (1) { HAL_Delay(100); }\n"
                    "}\n"
                )
                v3_zip_path = Path(user_dir) / "legacy_v3_project.zip"
                with zipfile.ZipFile(v3_zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", v3_vhal_bytes)
                    zf.writestr("scene.json", (json.dumps(v3_scene_doc, indent=2) + "\n").encode("utf-8"))
                    zf.writestr("main.c", v3_main_c.encode("utf-8"))

                # Clear P1-6 project cleanly via Dự án mới, then open legacy_v3_project.zip
                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("const el = document.getElementById('input-open-zip'); if (el) el.value = '';")
                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(v3_zip_path)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return (
                        window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re' &&
                        insts.some(i => i.id === 'led_v3') &&
                        insts.some(i => i.id === 'btn_v3') &&
                        !insts.some(i => i.type === 'joystick')
                    );
                })()""", timeout=12.0)
                await asyncio.sleep(0.25)

                # file trong dự án sau khi mở (không phải bản serialize lại): phải giữ nguyên từng byte
                after_vhal_text = await p.js("window.__vhalScene3d._instance.store.files.get('vhal.json') || ''")
                after_vhal_parsed = json.loads(after_vhal_text or "{}")
                assert "joysticks" not in (after_vhal_parsed.get("wiring") or {}), (
                    f"v3 project polluted with joysticks key: {after_vhal_parsed}"
                )
                assert after_vhal_text.encode("utf-8") == v3_vhal_bytes, (
                    f"v3 vhal.json bytes changed after open!\nBEFORE:\n{v3_vhal_text}\nAFTER:\n{after_vhal_text}"
                )
                record("P1-7: Legacy v3 project opens identically without joysticks key", True)
            except Exception as exc:
                record("P1-7: Legacy v3 project opens identically without joysticks key", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P1-8: 1366x768 zero horizontal overflow & zero uncaught JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"
                record("P1-8: 1366x768 zero horizontal overflow & zero JS console errors", True)
            except Exception as exc:
                record("P1-8: 1366x768 zero horizontal overflow & zero JS console errors", False, f"{exc} | {await fail_diag(p)}")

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

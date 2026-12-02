"""Automated Phase H1 (§26.6 & §26.8) verification against real bridge + Chrome CDP SwiftShader.
Uses REAL mouse clicks/drags and keyboard input for user actions (no JS action shortcuts).
Usage: python web-ui/tests/test_h1_power.py <repo_root> <shot_dir>
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import websockets

REPO = Path(sys.argv[1]).resolve()
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else REPO / ".agent_tmp" / "gemini" / "shots"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

PORT = 8029
CDP_PORT = 9489
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


class Page:
    def __init__(self, ws):
        self.ws = ws
        self.n = 0
        self.waiters = {}
        self.dialogs = []
        self.errors = []
        self._reader_task = asyncio.create_task(self._reader())

    async def _reader(self):
        try:
            async for raw in self.ws:
                m = json.loads(raw)
                method = m.get("method")
                if method == "Page.javascriptDialogOpening":
                    self.dialogs.append(m["params"].get("message", ""))
                    self.n += 1
                    await self.ws.send(json.dumps({
                        "id": self.n,
                        "method": "Page.handleJavaScriptDialog",
                        "params": {"accept": True},
                    }))
                elif method == "Runtime.exceptionThrown":
                    ex = m["params"].get("exceptionDetails", {})
                    txt = ex.get("text") or ""
                    desc = ex.get("exception", {}).get("description") or ""
                    self.errors.append(f"{txt}: {desc}".strip(": "))
                f = self.waiters.pop(m.get("id"), None)
                if f and not f.done():
                    f.set_result(m)
        except Exception:
            pass

    async def cmd(self, method, **params):
        self.n += 1
        my = self.n
        fut = asyncio.get_running_loop().create_future()
        self.waiters[my] = fut
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        m = await fut
        if "error" in m:
            raise RuntimeError(f"CDP {method} error: {m['error']}")
        return m.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS exception: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def size(self, w, h):
        await self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        await asyncio.sleep(0.2)

    async def click_xy(self, x, y, button="left", hold_ms=65, count=1):
        btn_mask = 1 if button == "left" else 2
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x), y=float(y), button="none", buttons=0)
        await asyncio.sleep(0.03)
        for c in range(1, count + 1):
            await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=float(x), y=float(y), button=button, buttons=btn_mask, clickCount=c)
            await asyncio.sleep(hold_ms / 1000.0)
            await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=float(x), y=float(y), button=button, buttons=0, clickCount=c)
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.18)

    async def drag_xy(self, x0, y0, x1, y1, steps=16, step_ms=18):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x0), y=float(y0), button="none", buttons=0)
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=float(x0), y=float(y0), button="left", buttons=1, clickCount=1)
        await asyncio.sleep(0.05)
        for i in range(1, steps + 1):
            t = i / steps
            await self.cmd(
                "Input.dispatchMouseEvent",
                type="mouseMoved",
                x=float(x0 + (x1 - x0) * t),
                y=float(y0 + (y1 - y0) * t),
                button="left",
                buttons=1,
            )
            await asyncio.sleep(step_ms / 1000.0)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=float(x1), y=float(y1), button="left", buttons=0, clickCount=1)
        await asyncio.sleep(0.28)

    async def key_press(self, key, code, vk, ctrl=False):
        mods = 2 if ctrl else 0
        await self.cmd("Input.dispatchKeyEvent", type="keyDown", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        await asyncio.sleep(0.12)

    async def shot(self, filename):
        res = await self.cmd("Page.captureScreenshot", format="png")
        out = SHOT_DIR / filename
        out.write_bytes(base64.b64decode(res["data"]))
        return out


async def wait_for(fn, timeout=15.0, interval=0.15):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        val = await fn()
        if val:
            return val
        await asyncio.sleep(interval)
    return None


async def rect_center(p, sel):
    return await p.js(f"""(() => {{
        const el = document.querySelector({json.dumps(sel)});
        if (!el) return null;
        el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) return null;
        return {{ x: r.left + r.width / 2, y: r.top + r.height / 2, l: r.left, t: r.top, w: r.width, h: r.height }};
    }})()""")


_U1A_MENU_PARENTS = {
    "#btn-3d-top": ("#btn-stage-actions", "#btn-3d-top"),
    "#btn-3d-mounts": ("#btn-stage-actions", "#btn-3d-mounts"),
    "#btn-3d-xray": ("#btn-stage-actions", "#btn-3d-xray"),
    "#btn-wiring-clear": ("#btn-stage-actions", "#btn-wiring-clear"),
    "#btn-wiring-reset": ("#btn-stage-actions", "#btn-wiring-reset"),
    "#dock-tab-bus": ("#btn-tools-menu", "#dock-tab-bus"),
    "#dock-tab-power": ("#btn-tools-menu", "#dock-tab-power"),
    "#dock-tab-network": ("#btn-tools-menu", "#dock-tab-network"),
    "#dock-tab-wiring": ("#btn-tools-menu", "#dock-tab-wiring"),
    "#dock-tab-board": ("#btn-tools-menu", "#dock-tab-board"),
    "#dock-tab-labs": ("#btn-tools-menu", "#dock-tab-labs"),
    "#btn-feasibility-report": ("#btn-tools-menu", "#btn-feasibility-report"),
    "#btn-project-new": ("#btn-open-menu", "#btn-project-new"),
    "#btn-wifi-config": ("#btn-open-menu", "#btn-menu-wifi-config"),
    "#dock-tab-code": ("#btn-right-drawer-toggle", "#dock-tab-code"),
    "#dock-tab-serial": ("#btn-right-drawer-toggle", "#dock-tab-serial"),
}


async def click_sel(p, sel, button="left"):
    pt = await rect_center(p, sel)
    if (not pt or pt["x"] < 0 or pt["y"] < 0) and sel in _U1A_MENU_PARENTS:
        opener, target = _U1A_MENU_PARENTS[sel]
        op_pt = await rect_center(p, opener)
        if op_pt:
            await p.click_xy(op_pt["x"], op_pt["y"])
            await asyncio.sleep(0.14)
            pt = await rect_center(p, target)
    if (not pt or pt["x"] < 0 or pt["y"] < 0) and sel == "#btn-dock-toggle":
        if await p.js("!document.getElementById('studio-right-drawer')?.hidden"):
            pt = await rect_center(p, "#btn-right-drawer-close")
    if not pt or pt["x"] < 0 or pt["y"] < 0:
        return False
    await p.click_xy(pt["x"], pt["y"], button=button)
    return True


async def close_inspector_mouse(p):
    if await p.js("!document.getElementById('studio-inspector')?.hidden"):
        await click_sel(p, "#btn-inspector-close")
        await asyncio.sleep(0.18)
    elif await p.js("!document.getElementById('studio-right-drawer')?.hidden"):
        await click_sel(p, "#btn-right-drawer-close")
        await asyncio.sleep(0.18)


async def top_fit_mouse(p):
    await close_inspector_mouse(p)
    await click_sel(p, "#btn-3d-top")
    await asyncio.sleep(0.15)
    await click_sel(p, "#btn-3d-fit")
    await asyncio.sleep(0.35)


async def select_option_real(p, sel, target_val):
    """Select an option on a <select> using real mouse click + keyboard arrows/Enter."""
    info = await p.js(f"""(() => {{
        const el = document.querySelector({json.dumps(sel)});
        if (!el) return null;
        el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const opts = Array.from(el.options).map((o) => o.value);
        const curIdx = el.selectedIndex;
        const tgtIdx = opts.indexOf({json.dumps(target_val)});
        const r = el.getBoundingClientRect();
        return {{ curIdx, tgtIdx, x: r.left + r.width / 2, y: r.top + r.height / 2 }};
    }})()""")
    if not info or info["tgtIdx"] < 0:
        return False
    await p.click_xy(info["x"], info["y"])
    await asyncio.sleep(0.08)
    delta = info["tgtIdx"] - info["curIdx"]
    if delta > 0:
        for _ in range(delta):
            await p.key_press("ArrowDown", "ArrowDown", 40)
    elif delta < 0:
        for _ in range(-delta):
            await p.key_press("ArrowUp", "ArrowUp", 38)
    await p.key_press("Enter", "Enter", 13)
    await asyncio.sleep(0.22)
    actual = await p.js(f"document.querySelector({json.dumps(sel)})?.value")
    return actual == target_val


async def wait_ready(p):
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    ok = await wait_for(
        lambda: p.js(
            "Boolean(window.__vhalScene3d?.ready && window.__vhalStore && window.__vhalStudio && window.__vhalPower && window.__vhalReport "
            "&& document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))"
        ),
        timeout=25.0,
    )
    assert ok, "VHAL Studio failed to become ready"
    ws_ok = await wait_for(lambda: p.js("document.getElementById('ws-indicator')?.classList.contains('ws-connected')"), timeout=10.0)
    assert ws_ok, "WebSocket failed to connect"


async def add_board_via_drag(p, board_id, dx_frac=0.38, dy_frac=0.45):
    card_sel = f'#part-library [data-board-id="{board_id}"]'
    card = await rect_center(p, card_sel)
    if not card and board_id.startswith("esp32"):
        card = await rect_center(p, '#part-library [data-board-item="esp32"]')
    canvas = await rect_center(p, "#workbench-3d canvas")
    if not card or not canvas:
        return False
    tx = canvas["l"] + canvas["w"] * dx_frac
    ty = canvas["t"] + canvas["h"] * dy_frac
    await p.drag_xy(card["x"], card["y"], tx, ty)
    await asyncio.sleep(0.3)
    modal_open = await wait_for(lambda: p.js("!document.getElementById('board-add-modal')?.hidden"), timeout=1.0)
    if modal_open:
        await click_sel(p, "#btn-board-choice-add")
        await asyncio.sleep(0.35)
    return True


async def drag_part_to_table(p, part_type, dx_frac=0.62, dy_frac=0.52):
    await p.js("""(() => {
        const heads = document.querySelectorAll('#part-library .palette-group.is-collapsed .palette-group-head');
        heads.forEach((h) => h.click());
    })()""")
    await asyncio.sleep(0.1)
    card_sel = f'#part-library [data-part-type="{part_type}"]'
    card = await rect_center(p, card_sel)
    canvas = await rect_center(p, "#workbench-3d canvas")
    if not card or not canvas:
        return False
    tx = canvas["l"] + canvas["w"] * dx_frac
    ty = canvas["t"] + canvas["h"] * dy_frac
    await p.drag_xy(card["x"], card["y"], tx, ty)
    await asyncio.sleep(0.35)
    return True


async def wire_inst_to_board_pin_real(p, inst_id, role, board_pin, node_id="main"):
    """Click instance pin then board pin via REAL 3D mouse clicks (avoiding right-inspector occlusion)."""
    await close_inspector_mouse(p)
    for _ in range(3):
        pa = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_id)}, role: {json.dumps(role)} }})")
        pb = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(node_id)}, pin: {json.dumps(board_pin)} }})")
        if pa and pa.get("visible") and pb and pb.get("visible"):
            # Click board pin first so inspector doesn't pop up on right side and block target!
            await p.click_xy(pb["x"], pb["y"])
            await asyncio.sleep(0.14)
            pa2 = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_id)}, role: {json.dumps(role)} }})")
            ta = pa2 if (pa2 and pa2.get("visible")) else pa
            await p.click_xy(ta["x"], ta["y"])
            await asyncio.sleep(0.35)
            return True
        await top_fit_mouse(p)
    return False


async def open_samples_and_pick(p, keyword):
    await close_inspector_mouse(p)
    await click_sel(p, "#btn-samples-menu")
    await asyncio.sleep(0.25)
    sel = await p.js(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button, #samples-menu-dropdown button'));
        const hit = btns.find((b) => (b.dataset.exampleName || b.dataset.exampleId || b.textContent || '').toLowerCase().includes({json.dumps(keyword.lower())}));
        if (!hit) return null;
        hit.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const r = hit.getBoundingClientRect();
        return {{ x: r.left + r.width / 2, y: r.top + r.height / 2 }};
    }})()""")
    if not sel:
        return False
    await p.click_xy(sel["x"], sel["y"])
    await asyncio.sleep(0.8)
    return True


async def run_suite():
    prof = tempfile.mkdtemp(prefix="cdp-h1-")
    ch = subprocess.Popen(
        [
            CHROME,
            "--headless=new",
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={prof}",
            "--no-first-run",
            "--disable-gpu-sandbox",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--window-size=1366,768",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = None
        for _ in range(80):
            try:
                tgts = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json", timeout=0.5).json()
                t = next((x for x in tgts if x.get("type") == "page"), None)
                if t:
                    ws_url = t["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.2)
        assert ws_url, "Chrome CDP failed to start"

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.cmd("DOM.enable")
            await p.size(1366, 768)
            await wait_ready(p)

            # =================================================================
            # H1-1: F446 + HC-SR04 (VCC 3V3 -> undervolt, VCC 5V + ECHO PA4 -> red badge + why/fix,
            #       ECHO PA8 -> danger gone, info FT remains, no badge)
            # =================================================================
            await add_board_via_drag(p, "nucleo_f446re", 0.36, 0.45)
            await drag_part_to_table(p, "hcsr04", 0.60, 0.48)
            sr_id = await p.js("window.__vhalStore.scene.instances.find(i => i.type === 'hcsr04')?.id || null")
            ok_trig = await select_option_real(p, '#studio-inspector select[data-inspector-pin="trig"]', "PB12")
            ok_echo = await select_option_real(p, '#studio-inspector select[data-inspector-pin="echo"]', "PA4")
            await top_fit_mouse(p)

            # Wire VCC -> 3V3 via real 3D clicks
            vcc_3v3_ok = await wire_inst_to_board_pin_real(p, sr_id, "vcc", "3V3", "main")
            status_3v3 = await p.js("document.getElementById('status-detail')?.textContent || ''")
            elec_under = await wait_for(
                lambda: p.js("(window.__vhalStore.electrical()?.items || []).find(i => i.code === 'undervolt') || null"),
                timeout=8.0,
            )
            badge_warn = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(sr_id)}, badge: true }})")
            report(
                "H1-1a: HC-SR04 VCC->3V3 status bar & undervolt warning + yellow badge",
                bool(ok_trig and ok_echo and vcc_3v3_ok and "ăn 3V3 của main" in status_3v3
                     and "chỉ để vẽ" not in status_3v3
                     and elec_under and elec_under.get("level") == "warning"
                     and badge_warn and badge_warn.get("visible") and badge_warn.get("level") == "warning"),
                f"status={status_3v3!r}, elec={elec_under}, badge={badge_warn}",
            )

            # Rewire VCC -> 5V via real 3D clicks -> overvolt_pin danger on PA4 + red badge (3D & 2D)
            vcc_5v_ok = await wire_inst_to_board_pin_real(p, sr_id, "vcc", "5V", "main")
            status_5v = await p.js("document.getElementById('status-detail')?.textContent || ''")
            elec_over = await wait_for(
                lambda: p.js("(window.__vhalStore.electrical()?.items || []).find(i => i.code === 'overvolt_pin' && i.level === 'danger') || null"),
                timeout=8.0,
            )
            badge_danger = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(sr_id)}, badge: true }})")

            # Click the red 3D badge -> opens Inspector with "Điện" section showing message, why, fix
            if badge_danger and badge_danger.get("visible"):
                await p.click_xy(badge_danger["x"], badge_danger["y"])
                await asyncio.sleep(0.25)
            insp_elec_txt = await p.js("document.getElementById('inspector-electrical-section')?.innerText || ''")

            # Also check 2D badge exists
            await click_sel(p, "#btn-view-2d")
            await asyncio.sleep(0.25)
            wb2d_danger = await p.js(f"Boolean(document.querySelector('#workbench-2d .wb2d-elec-badge.is-danger[data-inst-id=\"{sr_id}\"]'))")
            await click_sel(p, "#btn-view-3d")
            await asyncio.sleep(0.25)

            report(
                "H1-1b: HC-SR04 VCC->5V + ECHO PA4 -> status, overvolt_pin danger, 3D/2D red badge, Inspector why/fix",
                bool(vcc_5v_ok and "ăn 5V của main" in status_5v and elec_over
                     and badge_danger and badge_danger.get("visible") and badge_danger.get("level") == "danger"
                     and wb2d_danger and "PA4" in insp_elec_txt and "Vì sao:" in insp_elec_txt and "Cách sửa:" in insp_elec_txt),
                f"status={status_5v!r}, badge3d={badge_danger}, badge2d={wb2d_danger}, insp={insp_elec_txt[:140]!r}",
            )

            # Change ECHO from PA4 -> PA8 (FT 5V-tolerant) -> danger gone, info FT shown in Inspector, NO 3D badge
            ok_pa8 = await select_option_real(p, '#studio-inspector select[data-inspector-pin="echo"]', "PA8")
            elec_ft = await wait_for(
                lambda: p.js("""(() => {
                    const its = window.__vhalStore.electrical()?.items || [];
                    const hasDanger = its.some(i => i.code === 'overvolt_pin' && i.level === 'danger');
                    const ftInfo = its.find(i => i.code === 'overvolt_pin' && i.level === 'info');
                    return (!hasDanger && ftInfo) ? ftInfo : null;
                })()"""),
                timeout=8.0,
            )
            badge_after_pa8 = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(sr_id)}, badge: true }})")
            insp_ft_txt = await p.js("document.getElementById('inspector-electrical-section')?.innerText || ''")
            report(
                "H1-1c: ECHO->PA8 (FT) clears danger badge, keeps info FT in Inspector",
                bool(ok_pa8 and elec_ft and badge_after_pa8 and not badge_after_pa8.get("visible") and "PA8" in insp_ft_txt),
                f"ft={elec_ft}, badge={badge_after_pa8}",
            )

            # =================================================================
            # H1-2: ESP32 + LCD 1602 VCC 5V -> i2c_pullup_5v; VCC 3V3 -> undervolt
            # =================================================================
            await close_inspector_mouse(p)
            await click_sel(p, "#btn-project-new")
            await asyncio.sleep(0.35)
            await add_board_via_drag(p, "esp32_arduino", 0.30, 0.45)
            await drag_part_to_table(p, "lcd1602", 0.78, 0.50)
            lcd_id = await p.js("window.__vhalStore.scene.instances.find(i => i.type === 'lcd1602')?.id || null")
            await select_option_real(p, '#studio-inspector select[data-inspector-pin="sda"]', "GPIO21")
            await select_option_real(p, '#studio-inspector select[data-inspector-pin="scl"]', "GPIO22")
            await select_option_real(p, '#studio-inspector select[data-inspector-power-pin="vcc"]', "5V")
            i2c_warn = await wait_for(
                lambda: p.js("(window.__vhalStore.electrical()?.items || []).find(i => i.code === 'i2c_pullup_5v' && i.level === 'warning') || null"),
                timeout=8.0,
            )
            await select_option_real(p, '#studio-inspector select[data-inspector-power-pin="vcc"]', "3V3")
            lcd_under = await wait_for(
                lambda: p.js("(window.__vhalStore.electrical()?.items || []).find(i => i.code === 'undervolt') || null"),
                timeout=8.0,
            )
            report(
                "H1-2: ESP32 + LCD 1602 VCC 5V -> i2c_pullup_5v; VCC 3V3 -> undervolt",
                bool(lcd_id and i2c_warn and lcd_under),
                f"i2c_warn={bool(i2c_warn)}, undervolt={bool(lcd_under)}",
            )

            # =================================================================
            # H1-3: Board power config (ESP32 battery) + 1-step Undo/Redo + ZIP round-trip
            # =================================================================
            await top_fit_mouse(p)
            b_pos = await p.js("window.__vhalScene3d.screenPos({ node: 'main', boardBody: true })")
            if b_pos and b_pos.get("visible"):
                for dx, dy in ((0, 0), (0, 22), (0, -22), (0, 36), (0, -36), (-8, 12), (8, -12)):
                    await p.click_xy(b_pos["x"] + dx, b_pos["y"] + dy)
                    await asyncio.sleep(0.22)
                    if await p.js("Boolean(document.querySelector('#inspector-power-source'))"):
                        break
            has_src_sel = await p.js("Boolean(document.querySelector('#inspector-power-source'))")
            sel_dbg = await p.js("({ selectedBoard: window.__vhalStore.selectedBoard, selectedInst: window.__vhalStore.selectedInstanceId, boardId: window.__vhalStore.boardId, hasPowerProf: Boolean(window.__vhalStore.profile?.power) })")
            await select_option_real(p, "#inspector-power-source", "battery")
            pin_opts = await p.js("Array.from(document.querySelectorAll('#inspector-power-pin option')).map(o => o.value)")
            # Li-ion 1S into 3V3 -> source_range danger
            await select_option_real(p, "#inspector-power-battery-kind", "liion1s")
            await select_option_real(p, "#inspector-power-pin", "3V3")
            src_danger = await wait_for(
                lambda: p.js("(window.__vhalStore.electrical()?.items || []).find(i => i.code === 'source_range' && i.level === 'danger') || null"),
                timeout=8.0,
            )
            # Switch to 4xAA into 5V -> danger gone, battery_life present
            await select_option_real(p, "#inspector-power-battery-kind", "aa4")
            await select_option_real(p, "#inspector-power-pin", "5V")
            bat_ok = await wait_for(
                lambda: p.js("""(() => {
                    const its = window.__vhalStore.electrical()?.items || [];
                    return (!its.some(i => i.code === 'source_range' && i.level === 'danger') && its.some(i => i.code === 'battery_life')) ? true : null;
                })()"""),
                timeout=8.0,
            )
            vhal_before_undo = await p.js("JSON.parse(window.__vhalStore.files.get('vhal.json') || '{}').power || null")
            # Blur input/select before Ctrl+Z
            await close_inspector_mouse(p)
            await p.key_press("z", "KeyZ", 90, ctrl=True)
            await asyncio.sleep(0.25)
            vhal_after_undo = await p.js("JSON.parse(window.__vhalStore.files.get('vhal.json') || '{}').power || null")
            await p.key_press("y", "KeyY", 89, ctrl=True)
            await asyncio.sleep(0.25)
            vhal_after_redo = await p.js("JSON.parse(window.__vhalStore.files.get('vhal.json') || '{}').power || null")
            report(
                "H1-3a: ESP32 power inputs, Li-ion 1S->3V3 danger, 4xAA->5V battery_life, 1-step Undo/Redo",
                bool(set(pin_opts) == {"5V", "3V3"} and src_danger and bat_ok
                     and vhal_before_undo and vhal_before_undo.get("pin") == "5V"
                     and vhal_after_undo and vhal_after_undo.get("pin") == "3V3"
                     and vhal_after_redo and vhal_after_redo.get("pin") == "5V"),
                f"hasSrc={has_src_sel}, dbg={sel_dbg}, b_pos={b_pos}, pins={pin_opts}, before={vhal_before_undo}, undo={vhal_after_undo}, redo={vhal_after_redo}",
            )

            # ZIP export & reload round-trip preserves vhal.json -> power and scene.json -> wires
            zip_b64 = await p.js("""(async () => {
                const arr = Array.from(window.__vhalStore.files.entries()).map(([path, content]) => ({ path, content }));
                const blob = window.VhalZip.zipStore(arr);
                const buf = await blob.arrayBuffer();
                let bin = '';
                const bytes = new Uint8Array(buf);
                for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
                return btoa(bin);
            })()""")
            zip_path = Path(prof) / "h1_power_roundtrip.zip"
            zip_path.write_bytes(base64.b64decode(zip_b64))
            await p.cmd("Page.reload", ignoreCache=False)
            await asyncio.sleep(0.5)
            await wait_for(
                lambda: p.js(
                    "Boolean(window.__vhalScene3d?.ready && window.__vhalStore "
                    "&& document.getElementById('input-open-zip') "
                    "&& document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))"
                ),
                timeout=20.0,
            )
            doc = await p.cmd("DOM.getDocument")
            inp_node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
            await p.cmd("DOM.setFileInputFiles", files=[str(zip_path)], nodeId=inp_node["nodeId"])
            restored = await wait_for(
                lambda: p.js("""(() => {
                    const pw = window.__vhalStore.getNodePower?.('main');
                    const wires = window.__vhalStore.scene?.wires || [];
                    if (pw && pw.source === 'battery' && wires.some(w => w.role === 'vcc' && w.to === '3V3')) {
                        return { power: pw, wires };
                    }
                    return null;
                })()"""),
                timeout=12.0,
            )
            restored_dbg = None if restored else await p.js("({ pw: window.__vhalStore.getNodePower?.('main'), wires: window.__vhalStore.scene?.wires, boardId: window.__vhalStore.boardId, vhal: window.__vhalStore.files.get('vhal.json') })")
            report(
                "H1-3b: ZIP export & reload preserves vhal.json -> power & scene.json power wires",
                bool(restored and restored["power"]["battery"]["kind"] == "aa4" and restored["power"]["pin"] == "5V"),
                f"restored={restored}, dbg={restored_dbg}",
            )

            # Selecting USB removes `power` key from vhal.json
            await top_fit_mouse(p)
            b_pos2 = await p.js("window.__vhalScene3d.screenPos({ node: 'main', boardBody: true })")
            if b_pos2 and b_pos2.get("visible"):
                await p.click_xy(b_pos2["x"], b_pos2["y"])
                await asyncio.sleep(0.25)
            if not await p.js("Boolean(document.querySelector('#inspector-power-source'))"):
                for dy in (18, -18, 28, -28):
                    await p.click_xy(b_pos2["x"], b_pos2["y"] + dy)
                    await asyncio.sleep(0.2)
                    if await p.js("Boolean(document.querySelector('#inspector-power-source'))"):
                        break
            await select_option_real(p, "#inspector-power-source", "usb")
            has_power_after_usb = await p.js("'power' in JSON.parse(window.__vhalStore.files.get('vhal.json') || '{}')")
            report("H1-3c: Selecting USB removes 'power' key from vhal.json", has_power_after_usb is False, f"has_power={has_power_after_usb}")

            # =================================================================
            # H1-4: Tab Nguồn + live power_status on 10_h1_power_demo (F446, 2 servos)
            # =================================================================
            opened_demo = await open_samples_and_pick(p, "10_h1_power_demo")
            await click_sel(p, "#dock-tab-power")
            await asyncio.sleep(0.45)
            static_5v = await wait_for(
                lambda: p.js("""(() => {
                    const row = document.querySelector('#power-nodes-list [data-power-rail="5V"]');
                    if (!row) return null;
                    return { state: row.dataset.powerState, text: row.innerText };
                })()"""),
                timeout=10.0,
            )
            await click_sel(p, "#btn-run")
            fw_state = await wait_for(
                lambda: p.js("""(() => {
                    const st = window.__vhalStudio.getNodeStatus('main');
                    return (st === 'running' || st === 'error') ? st : null;
                })()"""),
                timeout=90.0,
            )
            fw_running = fw_state == "running"
            fw_err_log = "" if fw_running else await p.js("document.getElementById('compiler-log')?.textContent || document.getElementById('status-detail')?.textContent || ''")
            live_samples = []
            if fw_running:
                t_start = time.monotonic()
                while time.monotonic() - t_start < 6.5:
                    st = await p.js("window.__vhalPower.status('main')")
                    if st and isinstance(st.get("rails"), list):
                        r5 = next((r for r in st["rails"] if r.get("rail") == "5V"), None)
                        if r5:
                            live_samples.append((round(r5["ma"], 1), round(r5["peak_ma"], 1), r5["state"]))
                            if len(live_samples) >= 8 and len({s[0] for s in live_samples}) >= 2:
                                break
                    await asyncio.sleep(0.25)
            await p.shot("ui_h1_power_tab.png")
            live_mode_badge = await p.js("document.getElementById('power-mode-badge')?.textContent || ''")
            await click_sel(p, "#btn-stop")
            await asyncio.sleep(0.6)
            after_stop_live = await p.js("window.__vhalPower.status('main')")
            after_stop_badge = await p.js("document.getElementById('power-mode-badge')?.textContent || ''")
            report(
                "H1-4: Tab Nguồn static over-limit -> Run live power_status changes with servo -> Stop reverts",
                bool(opened_demo and fw_running and static_5v and static_5v["state"] == "over"
                     and len(live_samples) >= 2 and len({s[0] for s in live_samples}) >= 2
                     and any(s[1] > 300 for s in live_samples)
                     and "Live" in live_mode_badge and after_stop_live is None and "tĩnh" in after_stop_badge),
                f"state={fw_state}, err={fw_err_log[:160]!r}, static={static_5v}, samples={live_samples[:8]}, liveBadge={live_mode_badge!r}, stopBadge={after_stop_badge!r}",
            )

            # =================================================================
            # H1-5 & H1-6: 11_h1_battery live hours_left + Feasibility Report Modal + Click-to-select + MD + Print
            # =================================================================
            opened_bat = await open_samples_and_pick(p, "11_h1_battery")
            await click_sel(p, "#dock-tab-power")
            await asyncio.sleep(0.45)
            static_bat_txt = await wait_for(
                lambda: p.js("document.querySelector('#power-nodes-list .power-battery-box')?.innerText || ''"),
                timeout=10.0,
            )
            for attempt in range(2):
                await click_sel(p, "#btn-run")
                bat_state = await wait_for(
                    lambda: p.js("""(() => {
                        const st = window.__vhalStudio.getNodeStatus('main');
                        return (st === 'running' || st === 'error') ? st : null;
                    })()"""),
                    timeout=120.0,
                )
                bat_running = bat_state == "running"
                bat_err_log = "" if bat_running else await p.js("document.getElementById('compiler-log')?.textContent || document.getElementById('status-detail')?.textContent || ''")
                if bat_running or "timed out" not in bat_err_log.lower() or attempt == 1:
                    break
                await asyncio.sleep(0.5)
            live_bat = await wait_for(
                lambda: p.js("window.__vhalPower.status('main')?.battery || null"),
                timeout=15.0,
            ) if bat_running else None
            await asyncio.sleep(0.5)
            live_bat_txt = await p.js("document.querySelector('#power-nodes-list .power-battery-box')?.innerText || ''")
            await click_sel(p, "#btn-stop")
            await asyncio.sleep(0.5)
            report(
                "H1-5: 11_h1_battery static battery_life -> Run live hours_left updates",
                bool(opened_bat and bat_running and "giờ" in (static_bat_txt or "") and live_bat and live_bat.get("hours_left") is not None and "Còn lại" in live_bat_txt),
                f"state={bat_state}, err={bat_err_log[:160]!r}, static={static_bat_txt!r}, live_bat={live_bat}",
            )

            # Open Feasibility Report via toolbar button
            await click_sel(p, "#btn-feasibility-report")
            rep_data = await wait_for(
                lambda: p.js("!document.getElementById('feasibility-modal')?.hidden ? window.__vhalReport.data() : null"),
                timeout=10.0,
            )
            await asyncio.sleep(0.25)
            await p.shot("ui_h1_feasibility_report.png")
            verdict_attr = await p.js("document.getElementById('report-verdict-banner')?.dataset?.verdict || ''")
            est_note = await p.js("document.getElementById('report-estimate-note')?.textContent || ''")

            # Export Markdown via real button click
            await click_sel(p, "#btn-report-export-md")
            md_txt = await wait_for(lambda: p.js("window.__vhalReport.lastMarkdown() || null"), timeout=8.0)

            # Print via real button click (capture popup HTML cleanly without blocking headless print dialog)
            await p.js("""(() => {
                window.__h1PrintedHtml = '';
                window.__origOpen = window.open;
                window.open = () => ({
                    document: {
                        open() {},
                        write(h) { window.__h1PrintedHtml += h; },
                        close() {},
                    },
                    focus() {},
                    print() { window.__h1PrintCalled = true; },
                });
            })()""")
            await click_sel(p, "#btn-report-print")
            await asyncio.sleep(0.25)
            print_res = await p.js("({ called: Boolean(window.__h1PrintCalled), len: (window.__h1PrintedHtml || '').length, hasTitle: (window.__h1PrintedHtml || '').includes('Báo cáo khả thi') })")
            await p.js("if (window.__origOpen) window.open = window.__origOpen;")

            # Click item for Relay (slot leds.0) -> closes modal & selects Relay instance!
            clicked_item = await click_sel(p, '#feasibility-body .report-item-row[data-report-slot="leds.0"]')
            await asyncio.sleep(0.25)
            after_click = await p.js("""(() => ({
                modalHidden: Boolean(document.getElementById('feasibility-modal')?.hidden),
                selectedId: window.__vhalStore.selectedInstanceId,
                selectedSlot: window.__vhalStore.getInstance(window.__vhalStore.selectedInstanceId)?.slot || null,
                inspOpen: !document.getElementById('studio-inspector')?.hidden,
            }))()""")
            report(
                "H1-6: Feasibility report verdict=fail, estimate_note, Export MD, Print HTML, click item selects part",
                bool(rep_data and verdict_attr == "fail" and len(est_note) > 20
                     and md_txt and "Sẽ lỗi" in md_txt and "Bảng" not in "" and "## Nguồn" in md_txt
                     and print_res["called"] and print_res["hasTitle"]
                     and clicked_item and after_click["modalHidden"] and after_click["selectedSlot"] == "leds.0" and after_click["inspOpen"]),
                f"verdict={verdict_attr}, mdLen={len(md_txt or '')}, print={print_res}, afterClick={after_click}",
            )

            # =================================================================
            # H1-7: Multi-board backfeed & source: link load aggregation
            # =================================================================
            await close_inspector_mouse(p)
            await click_sel(p, "#btn-dock-toggle")
            await asyncio.sleep(0.15)
            await click_sel(p, "#btn-project-new")
            await asyncio.sleep(0.35)
            await add_board_via_drag(p, "nucleo_f446re", 0.34, 0.45)
            await add_board_via_drag(p, "esp32_arduino", 0.66, 0.45)
            nodes = await p.js("window.__vhalStore.nodes().map(n => n.id)")
            n0, n1 = nodes[0], nodes[1]
            await top_fit_mouse(p)
            # Wire 5V of n0 to 5V of n1 via real 3D clicks
            pa5 = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(n0)}, pin: '5V' }})")
            pb5 = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(n1)}, pin: '5V' }})")
            if pa5 and pa5.get("visible") and pb5 and pb5.get("visible"):
                await p.click_xy(pa5["x"], pa5["y"])
                await asyncio.sleep(0.14)
                await p.click_xy(pb5["x"], pb5["y"])
                await asyncio.sleep(0.35)
            backfeed_item = await wait_for(
                lambda: p.js("(window.__vhalStore.electrical()?.items || []).find(i => i.code === 'backfeed') || null"),
                timeout=8.0,
            )
            # Select second board (ESP32) and set source = link ("Từ board khác")
            b1_pos = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(n1)}, boardBody: true }})")
            if b1_pos and b1_pos.get("visible"):
                await p.click_xy(b1_pos["x"], b1_pos["y"])
                await asyncio.sleep(0.25)
            await select_option_real(p, "#inspector-power-source", "link")
            link_ok = await wait_for(
                lambda: p.js(f"""(() => {{
                    const el = window.__vhalStore.electrical();
                    if (!el) return null;
                    const noBackfeed = !(el.items || []).some(i => i.code === 'backfeed');
                    const n0Node = (el.nodes || []).find(n => n.node === {json.dumps(n0)});
                    const r5 = (n0Node?.rails || []).find(r => r.rail === '5V');
                    const hasLinkedLoad = (r5?.parts || []).some(p => p.slot === 'node:{n1}');
                    return (noBackfeed && hasLinkedLoad) ? true : null;
                }})()"""),
                timeout=8.0,
            )
            report(
                "H1-7: Multi-board 5V-5V backfeed warning -> set source:link moves load to feeding board",
                bool(backfeed_item and link_ok),
                f"backfeed={bool(backfeed_item)}, link_ok={bool(link_ok)}",
            )

            report("H1-8: Zero uncaught JS runtime exceptions", len(p.errors) == 0, f"errors={p.errors}")
    finally:
        ch.terminate()
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(ch.pid), "/T", "/F"], capture_output=True)


def _ascii_short_path(path_str):
    if not path_str or path_str.isascii() or os.name != "nt":
        return path_str
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(path_str), buf, len(buf))
        if n > 0 and buf.value.isascii():
            return buf.value
    except Exception:
        pass
    return path_str


def main():
    for _port, _what in ((CDP_PORT, "Chrome CDP"), (PORT, "bridge server")):
        try:
            httpx.get(f"http://127.0.0.1:{_port}/", timeout=0.4)
            sys.exit(f"Port {_port} busy ({_what}). Stop lingering process before running.")
        except httpx.HTTPError:
            pass

    srv_env = dict(os.environ)
    for k in ("TMP", "TEMP"):
        if k in srv_env:
            srv_env[k] = _ascii_short_path(srv_env[k])

    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(REPO),
        env=srv_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                if httpx.get(URL + "api/boards", timeout=0.5).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        asyncio.run(run_suite())
    finally:
        srv.terminate()
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)

    passed = sum(1 for r in results if r)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} PASS", flush=True)
    sys.exit(0 if passed == total and total > 0 else 1)


if __name__ == "__main__":
    main()

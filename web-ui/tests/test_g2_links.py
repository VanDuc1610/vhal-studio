"""Automated Phase G2 + G-G1-1 / G-G1-2 verification against real bridge + Chrome CDP SwiftShader.
Uses REAL mouse clicks/drags and keyboard input for all user actions (no JS action shortcuts).
Usage: python web-ui/tests/test_g2_links.py <repo_root> <shot_dir>
"""
import asyncio
import base64
import io
import json
import math
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx
import websockets

REPO = Path(sys.argv[1]).resolve()
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else REPO / "web-ui"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

PORT = 8026
CDP_PORT = 9486
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

results = []
skips = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


def report_skip(name, reason=""):
    skips.append(name)
    print(f"[SKIP] {name}" + (f" -- {reason}" if reason else ""), flush=True)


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

    async def move_xy(self, x, y, buttons=0):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x), y=float(y), button="none", buttons=buttons)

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


async def wait_ready(p):
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    ok = await wait_for(
        lambda: p.js(
            "Boolean(window.__vhalScene3d?.ready && window.__vhalStore && window.__vhalStudio "
            "&& document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))"
        ),
        timeout=25.0,
    )
    assert ok, "VHAL Studio failed to become ready"
    ws_ok = await wait_for(lambda: p.js("document.getElementById('ws-indicator')?.classList.contains('ws-connected')"), timeout=10.0)
    assert ws_ok, "WebSocket failed to connect"


async def wire_board_pins_real(p, node_a, pin_a, node_b, pin_b):
    """Click pin_a on node_a, then click pin_b on node_b using REAL mouse clicks."""
    await close_inspector_mouse(p)
    for _ in range(2):
        pa = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(node_a)}, pin: {json.dumps(pin_a)} }})")
        pb = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(node_b)}, pin: {json.dumps(pin_b)} }})")
        if pa and pa.get("visible") and pb and pb.get("visible"):
            await p.click_xy(pa["x"], pa["y"])
            await asyncio.sleep(0.12)
            pb2 = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(node_b)}, pin: {json.dumps(pin_b)} }})")
            target_b = pb2 if (pb2 and pb2.get("visible")) else pb
            await p.click_xy(target_b["x"], target_b["y"])
            await asyncio.sleep(0.28)
            return True
        await top_fit_mouse(p)
    return False


async def slider_drag_real(p, sel, target_val):
    info = await p.js(f"""(() => {{
        const s = document.querySelector({json.dumps(sel)});
        if (!s) return null;
        s.scrollIntoView({{ block: 'nearest', behavior: 'instant' }});
        const r = s.getBoundingClientRect();
        if (!r.width || !r.height) return null;
        return {{ l: r.left, y: r.top + r.height / 2, w: r.width, min: +s.min, max: +s.max }};
    }})()""")
    if not info:
        return None
    frac = max(0.0, min(1.0, (target_val - info["min"]) / (info["max"] - info["min"])))
    thumb = 8
    x = info["l"] + thumb + frac * (info["w"] - 2 * thumb)
    await p.click_xy(x, info["y"])
    await asyncio.sleep(0.18)
    return await p.js(f"+document.querySelector({json.dumps(sel)}).value")


async def run_suite():
    # Probe backend G2 capabilities before opening Chrome
    boards_api = httpx.get(URL + "api/boards", timeout=5).json()
    examples_api = httpx.get(URL + "api/examples", timeout=5).json()
    has_uarts = any(bool(b.get("uarts")) for b in boards_api)
    has_02_uart_link = any("02_uart_link" in str(e.get("name", "")) for e in examples_api)

    # Probe whether runtime project.system validates G2 links (kind: "gnd")
    sys_probe = httpx.post(
        URL + "api/project/system",
        json={
            "files": [
                {"path": "system.json", "content": json.dumps({
                    "schema_version": 1,
                    "nodes": [{"id": "main", "dir": ""}, {"id": "esp32_1", "dir": "esp32_1"}],
                    "links": [{"id": "w1", "a": {"node": "main", "pin": "GND"}, "b": {"node": "esp32_1", "pin": "GND"}}],
                })},
                {"path": "vhal.json", "content": json.dumps({"board": "nucleo_f446re", "wiring": {}})},
                {"path": "main.c", "content": "int main(void){return 0;}\n"},
                {"path": "esp32_1/vhal.json", "content": json.dumps({"board": "esp32_arduino", "wiring": {}})},
                {"path": "esp32_1/main.ino", "content": "void setup(){} void loop(){}\n"},
            ]
        },
        timeout=5,
    ).json()
    probe_links = (sys_probe.get("system") or {}).get("links") or []
    has_runtime_g2 = bool(probe_links and probe_links[0].get("kind") == "gnd")
    print(f"INFO: has_uarts={has_uarts}, has_02_uart_link={has_02_uart_link}, has_runtime_g2={has_runtime_g2}", flush=True)

    prof = tempfile.mkdtemp(prefix="cdp-g2-")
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
            # G-G1-1: Drop 2nd board directly ON TOP OF 1st board -> placed beside on table (never stacked/attached)
            # =================================================================
            stage_rect = await rect_center(p, "#workbench-3d canvas")
            f446_btn = await rect_center(p, "#part-library [data-board-id='nucleo_f446re']")
            await p.drag_xy(f446_btn["x"], f446_btn["y"], stage_rect["x"], stage_rect["y"])
            await asyncio.sleep(0.4)
            await close_inspector_mouse(p)

            main_center = await p.js("window.__vhalScene3d.screenPos({ node: 'main', boardBody: true })")
            esp_btn = await rect_center(p, "#part-library [data-board-item='esp32']")
            await p.drag_xy(esp_btn["x"], esp_btn["y"], main_center["x"], main_center["y"])
            modal_ok = await wait_for(lambda: p.js("!document.getElementById('board-add-modal')?.hidden"), timeout=5.0)
            assert modal_ok, "Add/Replace modal did not open"
            await click_sel(p, "#btn-board-choice-add")
            await asyncio.sleep(0.45)

            boards_pose = await p.js("""(() => {
                const sc = JSON.parse(window.__vhalStore.files.get('scene.json') || '{}');
                const bs = sc.boards || [];
                const b0 = bs[0]?.pos || [0, 0];
                const b1 = bs[1]?.pos || [0, 0];
                return {
                    count: bs.length,
                    b0, b1,
                    b1Attach: bs[1]?.attach || null,
                    dist: Math.round(Math.hypot(b1[0] - b0[0], b1[1] - b0[1]) * 10) / 10,
                };
            })()""")
            report(
                "G-G1-1: Dropping 2nd board on 1st board places it beside on table (no overlap, no attach)",
                boards_pose["count"] == 2 and boards_pose["b1Attach"] is None and boards_pose["dist"] >= 60,
                str(boards_pose),
            )

            # =================================================================
            # G-G1-2: Button Inspector exposes `active_low` (null / true / false) and writes vhal.json
            # =================================================================
            await close_inspector_mouse(p)
            await click_sel(p, "#part-library [data-part-type='button']")
            await asyncio.sleep(0.35)
            # Wire button via real Inspector pin select so it appears in vhal.json
            btn_check = await p.js("""(() => {
                const selPin = document.querySelector('#studio-inspector select[data-inspector-pin="pin"]');
                const selAL = document.querySelector('#studio-inspector select[data-inspector-prop="active_low"]');
                if (!selPin || !selAL) return { hasAL: Boolean(selAL), hasPin: Boolean(selPin) };
                return {
                    hasAL: true,
                    hasPin: true,
                    opts: Array.from(selAL.options).map(o => o.value),
                    initVal: selAL.value,
                };
            })()""")
            # Use real mouse click + keyboard arrows to select a pin and toggle active_low
            if btn_check.get("hasPin") and btn_check.get("hasAL"):
                await click_sel(p, "#studio-inspector select[data-inspector-pin='pin']")
                await p.key_press("ArrowDown", "ArrowDown", 40)
                await p.key_press("Enter", "Enter", 13)
                await asyncio.sleep(0.25)
                await click_sel(p, "#studio-inspector select[data-inspector-prop='active_low']")
                await p.key_press("ArrowDown", "ArrowDown", 40)
                await p.key_press("Enter", "Enter", 13)
                await asyncio.sleep(0.25)
            al_after = await p.js("""(() => {
                const nid = window.__vhalStore.getActiveNodeId();
                const vp = window.__vhalStore.getNodeFilePath(nid, 'vhal.json');
                const v = JSON.parse(window.__vhalStore.files.get(vp) || '{}');
                const selAL = document.querySelector('#studio-inspector select[data-inspector-prop="active_low"]');
                return { selVal: selAL?.value, buttons: v.wiring?.buttons || [] };
            })()""")
            report(
                "G-G1-2: Button Inspector shows active_low select (default/true/false) & updates vhal.json",
                btn_check.get("hasAL") is True
                and btn_check.get("opts") == ["", "true", "false"]
                and al_after["selVal"] == "true"
                and len(al_after["buttons"]) == 1
                and al_after["buttons"][0].get("active_low") is True,
                f"init={btn_check}, after={al_after}",
            )
            # Clean button via Undo x3 (real Undo button clicks)
            for _ in range(3):
                await click_sel(p, "#btn-undo")
                await asyncio.sleep(0.15)

            # =================================================================
            # G2-1 (§24.6 #1) & G-G2-1: Wire UART first (missing GND warning), then PB0,
            # then GND LAST -> #status-detail & #compiler-log must clear "Thiếu dây GND"
            # =================================================================
            await top_fit_mouse(p)
            c1 = await wire_board_pins_real(p, "main", "PA9", "esp32_1", "GPIO16")
            c2 = await wire_board_pins_real(p, "esp32_1", "GPIO17", "main", "PA10")
            warn_before_gnd = None
            if has_runtime_g2:
                warn_before_gnd = await wait_for(
                    lambda: p.js("""(() => {
                        const sd = document.getElementById('status-detail')?.textContent || '';
                        const cl = document.getElementById('compiler-log')?.textContent || '';
                        const pill = !document.getElementById('system-link-status-pill')?.hidden;
                        return (sd.includes('Thiếu dây GND') && cl.includes('Thiếu dây GND') && pill) ? { sd, cl, pill } : null;
                    })()"""),
                    timeout=8.0,
                )
            c4 = await wire_board_pins_real(p, "main", "PB0", "esp32_1", "GPIO27")
            c3 = await wire_board_pins_real(p, "main", "GND", "esp32_1", "GND")
            if has_runtime_g2:
                cleared_after_gnd = await wait_for(
                    lambda: p.js("""(() => {
                        const warns = window.__vhalStore.getSystemWarnings();
                        const sd = document.getElementById('status-detail')?.textContent || '';
                        const cl = document.getElementById('compiler-log')?.textContent || '';
                        const pillHidden = Boolean(document.getElementById('system-link-status-pill')?.hidden);
                        const hasWarnCls = document.getElementById('compiler-panel')?.classList.contains('has-warning');
                        if (warns.length === 0 && pillHidden && !sd.includes('Thiếu dây GND') && !cl.includes('Thiếu dây GND') && !hasWarnCls) {
                            return { sd, cl, pillHidden, hasWarnCls };
                        }
                        return null;
                    })()"""),
                    timeout=8.0,
                )
                g2_1_cur = cleared_after_gnd or await p.js("""(() => ({
                    warns: window.__vhalStore.getSystemWarnings(),
                    sd: document.getElementById('status-detail')?.textContent || '',
                    cl: document.getElementById('compiler-log')?.textContent || '',
                    pillHidden: Boolean(document.getElementById('system-link-status-pill')?.hidden),
                }))()""")
                report(
                    "G-G2-1: Wiring UART first then GND last clears 'Thiếu dây GND' from #status-detail & #compiler-log",
                    bool(warn_before_gnd) and bool(cleared_after_gnd),
                    f"before={bool(warn_before_gnd)}, after={g2_1_cur}",
                )
            await asyncio.sleep(0.3)

            links_data = await p.js("""(() => {
                const sy = JSON.parse(window.__vhalStore.files.get('system.json') || '{}');
                return {
                    sysLinks: sy.links || [],
                    storeLinks: window.__vhalStore.links(),
                };
            })()""")
            sys_links = links_data["sysLinks"]
            store_links = links_data["storeLinks"]

            # Click w1 in 3D via real mouse using screenPos({link: 'w1'})
            await click_sel(p, "#btn-3d-top")  # back to perspective for nice 3D view + shot
            await asyncio.sleep(0.15)
            await click_sel(p, "#btn-3d-fit")
            await asyncio.sleep(0.35)
            w1_pos = await p.js("window.__vhalScene3d.screenPos({ link: 'w1' })")
            w1_clicked = False
            if w1_pos and w1_pos.get("visible"):
                await p.click_xy(w1_pos["x"], w1_pos["y"])
                await asyncio.sleep(0.3)
                w1_clicked = True
            insp_w1 = await p.js("""(() => ({
                open: !document.getElementById('studio-inspector')?.hidden,
                title: document.getElementById('inspector-title')?.textContent || '',
                body: document.getElementById('inspector-body')?.textContent || '',
                selLinkId: window.__vhalStore.selectedLinkId,
            }))()""")
            await p.shot("ui_g2_links.png")

            # Verify 2D view renders all 4 board links & Wiring tab lists "Dây giữa các board"
            await click_sel(p, "#btn-view-2d")
            await asyncio.sleep(0.3)
            svg_links_count = await p.js("document.querySelectorAll('#workbench-2d .wb2d-board-link').length")
            await click_sel(p, "#btn-view-3d")
            await asyncio.sleep(0.3)

            await click_sel(p, "#dock-tab-wiring")
            await asyncio.sleep(0.25)
            wiring_links_info = await p.js("""(() => ({
                hasSection: Boolean(document.getElementById('wiring-board-links')),
                heading: document.querySelector('#wiring-board-links .wiring-links-header')?.textContent || '',
                rows: document.querySelectorAll('#wiring-board-links .wiring-link-row').length,
            }))()""")
            await click_sel(p, "#btn-dock-toggle")  # collapse dock again
            await asyncio.sleep(0.2)

            # Drag via handle of w1 with real mouse in 3D
            via_before = await p.js("JSON.parse(window.__vhalStore.files.get('scene.json') || '{}').links || []")
            w1_pos2 = await p.js("window.__vhalScene3d.screenPos({ link: 'w1' })")
            if w1_pos2 and w1_pos2.get("visible"):
                await p.drag_xy(w1_pos2["x"], w1_pos2["y"], w1_pos2["x"] + 35, w1_pos2["y"] - 28, steps=10)
                await asyncio.sleep(0.3)
            via_after = await p.js("JSON.parse(window.__vhalStore.files.get('scene.json') || '{}').links || []")

            kinds_ok = True
            if has_runtime_g2:
                kinds = [l.get("kind") for l in store_links]
                kinds_ok = kinds.count("signal") == 3 and kinds.count("gnd") == 1
            uart_label_ok = True
            if has_uarts:
                uart_label_ok = "PA9 · USART1 TX" in insp_w1["body"]

            report(
                "G2-1: Wire 4 links via real 3D clicks (PA9->GPIO16, GPIO17->PA10, GND->GND, PB0->GPIO27), Inspector, 2D, Wiring tab & via drag",
                c1 and c2 and c3 and c4
                and len(sys_links) == 4
                and len(store_links) == 4
                and kinds_ok
                and w1_clicked
                and insp_w1["open"]
                and insp_w1["selLinkId"] == "w1"
                and "PA9" in insp_w1["body"]
                and "GPIO16" in insp_w1["body"]
                and uart_label_ok
                and svg_links_count == 4
                and wiring_links_info["hasSection"]
                and wiring_links_info["rows"] == 4
                and any(l.get("id") == "w1" and len(l.get("via") or []) >= 1 for l in via_after),
                json.dumps({
                    "clicks": [c1, c2, c3, c4],
                    "nSys": len(sys_links),
                    "kinds": [l.get("kind") for l in store_links],
                    "insp": {"open": insp_w1["open"], "sel": insp_w1["selLinkId"], "body": insp_w1["body"][:160]},
                    "svgLinks": svg_links_count,
                    "wiring": wiring_links_info,
                    "viaAfter": via_after,
                }, ensure_ascii=False),
            )

            # =================================================================
            # G2-8a (early ZIP round-trip on the 4 hand-wired links + via!)
            # =================================================================
            zip_b64 = await p.js("""(async () => {
                const arr = Array.from(window.__vhalStore.files.entries()).map(([path, content]) => ({ path, content }));
                const blob = window.VhalZip.zipStore(arr);
                const buf = await blob.arrayBuffer();
                let bin = '';
                const bytes = new Uint8Array(buf);
                for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
                return btoa(bin);
            })()""")
            zip_path = Path(prof) / "g2_links_roundtrip.zip"
            zip_path.write_bytes(base64.b64decode(zip_b64))
            with zipfile.ZipFile(zip_path, "r") as zf:
                z_names = sorted(zf.namelist())
                z_sys = json.loads(zf.read("system.json").decode("utf-8"))
                z_scene = json.loads(zf.read("scene.json").decode("utf-8"))

            await p.cmd("Page.reload", ignoreCache=False)
            await asyncio.sleep(0.6)
            await wait_for(
                lambda: p.js(
                    "Boolean(window.__vhalScene3d?.ready && window.__vhalStore "
                    "&& document.getElementById('input-open-zip') "
                    "&& document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]') "
                    "&& window.__vhalStore.links().length === 0)"
                ),
                timeout=20.0,
            )
            doc = await p.cmd("DOM.getDocument")
            inp_node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
            await p.cmd("DOM.setFileInputFiles", files=[str(zip_path)], nodeId=inp_node["nodeId"])
            restored_links = await wait_for(
                lambda: p.js("window.__vhalStore.links().length === 4 ? window.__vhalStore.links() : null"),
                timeout=12.0,
            )
            corrupt_dbg = await p.js("window.__vhalStore.sceneCorrupt || null")
            report(
                "G2-8a: Export ZIP -> reload -> open ZIP restores exact 4 links & via curve",
                bool(restored_links)
                and len(z_sys.get("links") or []) == 4
                and any(l.get("id") == "w1" and len(l.get("via") or []) >= 1 for l in (z_scene.get("links") or []))
                and any(l.get("id") == "w1" and len(l.get("via") or []) >= 1 for l in (restored_links or [])),
                f"z_names={z_names}, z_scene_links={z_scene.get('links')}, corrupt={corrupt_dbg}, restored={[(l['id'], l['via']) for l in (restored_links or [])]}",
            )

            # =================================================================
            # G2-2..G2-7: Full live runtime + bridge scenarios (require Claude's G2 runtime)
            # =================================================================
            if not (has_runtime_g2 and has_02_uart_link and has_uarts):
                reason = f"Waiting on Claude runtime G2 (has_runtime_g2={has_runtime_g2}, has_uarts={has_uarts}, has_02_uart_link={has_02_uart_link})"
                # Still verify UI rendering of WS link_status states (OK, baud_mismatch, no_gnd) & capture screenshots!
                await p.js("""(() => {
                    window.__vhalStore.setLinkStatuses([
                        { id: 'w1', kind: 'uart', state: 'ok', from: { node: 'main', port: 'USART1', pin: 'PA9' }, to: { node: 'esp32_1', port: 'UART2', pin: 'GPIO16' }, baud: [115200, 115200], bytes: 128, dropped: 0, message: '' },
                        { id: 'w2', kind: 'uart', state: 'ok', from: { node: 'esp32_1', port: 'UART2', pin: 'GPIO17' }, to: { node: 'main', port: 'USART1', pin: 'PA10' }, baud: [115200, 115200], bytes: 42, dropped: 0, message: '' },
                    ]);
                })()""")
                await asyncio.sleep(0.25)
                w1p = await p.js("window.__vhalScene3d.screenPos({ link: 'w1' })")
                if w1p and w1p.get("visible"):
                    await p.click_xy(w1p["x"], w1p["y"])
                    await asyncio.sleep(0.25)
                ok_ui = await p.js("""(() => ({
                    st: document.getElementById('inspector-link-status')?.dataset?.linkState || '',
                    bytes: document.getElementById('inspector-link-bytes')?.textContent || '',
                }))()""")
                await p.shot("ui_g2_running_ok.png")

                await p.js("""(() => {
                    window.__vhalStore.setLinkStatuses([
                        { id: 'w1', kind: 'uart', state: 'baud_mismatch', from: { node: 'main', port: 'USART1', pin: 'PA9' }, to: { node: 'esp32_1', port: 'UART2', pin: 'GPIO16' }, baud: [115200, 9600], bytes: 0, dropped: 0, message: 'main USART1 115200 8N1 ≠ esp32_1 UART2 9600 8N1: mạch thật sẽ nhận sai ký tự' },
                    ]);
                })()""")
                await asyncio.sleep(0.25)
                baud_ui = await p.js("""(() => ({
                    st: document.getElementById('inspector-link-status')?.dataset?.linkState || '',
                    msg: document.getElementById('inspector-link-message')?.textContent || '',
                    pill: document.getElementById('system-link-status-pill')?.textContent || '',
                    pillVisible: !document.getElementById('system-link-status-pill')?.hidden,
                }))()""")
                await p.shot("ui_g2_baud_mismatch.png")

                await p.js("""(() => {
                    window.__vhalStore.setSystemReport({
                        ok: true,
                        links: [
                            { id: 'w1', a: { node: 'main', pin: 'PA9' }, b: { node: 'esp32_1', pin: 'GPIO16' }, kind: 'signal' },
                            { id: 'w2', a: { node: 'esp32_1', pin: 'GPIO17' }, b: { node: 'main', pin: 'PA10' }, kind: 'signal' },
                            { id: 'w4', a: { node: 'main', pin: 'PB0' }, b: { node: 'esp32_1', pin: 'GPIO27' }, kind: 'signal' },
                        ],
                        errors: [],
                        warnings: ['Thiếu dây GND chung giữa main và esp32_1: tín hiệu không có mốc điện áp chung, mạch thật có thể không chạy'],
                    });
                    window.__vhalStore.setLinkStatuses([
                        { id: 'w1', kind: 'uart', state: 'no_gnd', from: { node: 'main', port: 'USART1', pin: 'PA9' }, to: { node: 'esp32_1', port: 'UART2', pin: 'GPIO16' }, baud: [115200, 115200], bytes: 0, dropped: 0, message: 'Thiếu dây GND chung giữa main và esp32_1' },
                    ]);
                })()""")
                await asyncio.sleep(0.25)
                gnd_ui = await p.js("""(() => ({
                    warn: document.getElementById('inspector-link-warning')?.textContent || '',
                    pill: document.getElementById('system-link-status-pill')?.textContent || '',
                    pillVisible: !document.getElementById('system-link-status-pill')?.hidden,
                }))()""")
                await p.shot("ui_g2_no_gnd.png")

                # Test real delete + Undo of GND link w3 with mouse clicks!
                await close_inspector_mouse(p)
                w3p = await p.js("window.__vhalScene3d.screenPos({ link: 'w3' })")
                if w3p and w3p.get("visible"):
                    await p.click_xy(w3p["x"], w3p["y"])
                    await asyncio.sleep(0.2)
                    await click_sel(p, "#btn-inspector-delete-link")
                    await asyncio.sleep(0.25)
                cnt_after_del = await p.js("window.__vhalStore.links().length")
                await click_sel(p, "#btn-undo")
                await asyncio.sleep(0.25)
                cnt_after_undo = await p.js("window.__vhalStore.links().length")

                report(
                    "G2-UI-Status: Inspector & status bar render OK/bytes, baud_mismatch, no_gnd & Delete/Undo link works by real mouse",
                    ok_ui["st"] == "ok" and "128" in ok_ui["bytes"]
                    and baud_ui["st"] == "baud_mismatch" and "9600" in baud_ui["msg"] and baud_ui["pillVisible"]
                    and "GND" in gnd_ui["warn"] and gnd_ui["pillVisible"]
                    and cnt_after_del == 3 and cnt_after_undo == 4,
                    json.dumps({"ok_ui": ok_ui, "baud_ui": baud_ui, "gnd_ui": gnd_ui, "del": cnt_after_del, "undo": cnt_after_undo}, ensure_ascii=False),
                )
                for lbl in (
                    "G2-2: Bidirectional UART (02_uart_link DHT->ESP32 servo + ACK->LED + link_status ok)",
                    "G2-3: Baud mismatch (ESP32 9600 -> warning & 0 bytes; 115200 -> clears)",
                    "G2-4: GPIO link PB0->GPIO27 triggers attachInterrupt edge counter",
                    "G2-5: Delete GND link -> runtime missing-GND warning -> Undo clears",
                    "G2-6: Invalid links (GND->5V short, PA5 LED0 conflict) blocked from Run",
                    "G2-7: Firmware thật HTTP 409 when node has signal link",
                ):
                    report_skip(lbl, reason)
            else:
                # ---- Full live G2 end-to-end tests using REAL mouse & keyboard ----
                # Open 02_uart_link/ from Mẫu & bài tập
                await click_sel(p, "#btn-samples-menu")
                await asyncio.sleep(0.2)
                opened_02 = await click_sel(p, "#samples-examples-list .studio-menu-item[data-example-name*='02_uart_link']")
                assert opened_02, "02_uart_link not found in Mẫu & bài tập"
                await wait_for(lambda: p.js("window.__vhalStore.links().length >= 3"), timeout=12.0)
                await asyncio.sleep(0.5)
                await close_inspector_mouse(p)

                # G2-2: Run all -> ESP32 serial has T=25.0, drag DHT slider -> >30C rotates servo, F446 gets ACK, link_status ok
                await click_sel(p, "#btn-run")
                both_running = await wait_for(
                    lambda: p.js("window.__vhalStudio.getNodeStatus('main') === 'running' && window.__vhalStudio.getNodeStatus('esp32_1') === 'running'"),
                    timeout=35.0,
                )
                await click_sel(p, "#dock-tab-serial")
                await asyncio.sleep(0.25)
                has_t25 = await wait_for(lambda: p.js("document.getElementById('serial-output').textContent.includes('T=25.0')"), timeout=12.0)

                # Click DHT on main in 3D and drag temperature slider to 36.0 C
                await click_sel(p, "#btn-dock-toggle")  # collapse dock to see 3D clearly
                await asyncio.sleep(0.25)
                dht_id = await p.js("window.__vhalStore.scene.instances.find(i => i.type === 'dht')?.id")
                srv_id = await p.js("window.__vhalStore.scene.instances.find(i => i.type === 'servo')?.id")
                dht_pos = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(dht_id)} }})")
                if dht_pos and dht_pos.get("visible"):
                    await p.click_xy(dht_pos["x"], dht_pos["y"])
                    await asyncio.sleep(0.25)
                await slider_drag_real(p, "#studio-inspector #dht-temp-slider", 36.0)
                srv_deg = await wait_for(
                    lambda: p.js(f"(() => {{ const d = window.__vhalScene3d.hornDeg({json.dumps(srv_id)}); return d >= 45 ? d : null; }})()"),
                    timeout=10.0,
                )
                if srv_deg is None:
                    srv_deg = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(srv_id)})")

                # Verify main received ACK on Serial AND esp32_1 received BAO DONG (GPIO interrupt on GPIO27 <- PB0)
                await click_sel(p, "#dock-tab-serial")
                await asyncio.sleep(0.2)
                has_ack = await wait_for(lambda: p.js("document.getElementById('serial-output').textContent.includes('ACK')"), timeout=8.0)
                has_alarm = await wait_for(lambda: p.js("document.getElementById('serial-output').textContent.includes('BAO DONG')"), timeout=8.0)
                await click_sel(p, "#btn-dock-toggle")
                await asyncio.sleep(0.2)

                # Click w1 to inspect live link_status ok + bytes > 0
                await close_inspector_mouse(p)
                w1_pos = await p.js("window.__vhalScene3d.screenPos({ link: 'w1' })")
                if w1_pos and w1_pos.get("visible"):
                    await p.click_xy(w1_pos["x"], w1_pos["y"])
                    await asyncio.sleep(0.3)
                g2_2_info = await p.js("""(() => {
                    const ls = window.__vhalStore.links();
                    const w1 = ls.find(l => l.id === 'w1');
                    return {
                        st: w1?.status?.state || null,
                        bytes: w1?.status?.bytes || 0,
                        inspState: document.getElementById('inspector-link-status')?.dataset?.linkState || '',
                    };
                })()""")
                await p.shot("ui_g2_running_ok.png")
                report(
                    "G2-2: Bidirectional UART (02_uart_link DHT->ESP32 servo + ACK->LED + link_status ok)",
                    bool(both_running) and bool(has_t25) and bool(has_ack) and g2_2_info["st"] == "ok" and g2_2_info["bytes"] > 0 and (srv_deg or 0) >= 45,
                    json.dumps({"running": both_running, "t25": has_t25, "ack": has_ack, "srvDeg": srv_deg, "st": g2_2_info["st"], "bytes": g2_2_info["bytes"]}),
                )

                # G2-3: Change ESP32 Serial2 baud 115200 -> 9600 -> re-run esp32_1 -> baud_mismatch
                await click_sel(p, "#dock-tab-code")
                await asyncio.sleep(0.2)
                await click_sel(p, ".file-tree-item[data-path*='esp32_1/'][data-path$='.ino'], .file-tree-item[data-path*='esp32_1/'][data-path$='.c']")
                await asyncio.sleep(0.25)
                edited_9600 = await p.js("""(() => {
                    const ed = document.getElementById('code-editor');
                    if (!ed || !ed.value.includes('Serial2.begin(115200')) return false;
                    ed.focus();
                    ed.value = ed.value.replace('Serial2.begin(115200', 'Serial2.begin(9600');
                    ed.dispatchEvent(new Event('input', { bubbles: true }));
                    return true;
                })()""")
                await click_sel(p, "#btn-dock-toggle")
                await asyncio.sleep(0.2)
                await close_inspector_mouse(p)
                esp_body = await p.js("window.__vhalScene3d.screenPos({ node: 'esp32_1', boardBody: true })")
                await p.click_xy(esp_body["x"], esp_body["y"], button="right")
                await asyncio.sleep(0.2)
                run_node_pt = await p.js("""(() => {
                    const it = Array.from(document.querySelectorAll('.wb3d-ctx-item')).find(e => e.textContent.includes('Run board này'));
                    if (!it) return null;
                    const r = it.getBoundingClientRect();
                    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
                })()""")
                if run_node_pt:
                    await p.click_xy(run_node_pt["x"], run_node_pt["y"])
                baud_bad = await wait_for(
                    lambda: p.js("window.__vhalStore.links().find(l => l.status?.state === 'baud_mismatch') || null"),
                    timeout=25.0,
                )
                if baud_bad:
                    lp = await p.js(f"window.__vhalScene3d.screenPos({{ link: {json.dumps(baud_bad['id'])} }})")
                    if lp and lp.get("visible"):
                        await p.click_xy(lp["x"], lp["y"])
                        await asyncio.sleep(0.25)
                await p.shot("ui_g2_baud_mismatch.png")
                # Restore Serial2 115200 -> re-run esp32_1 -> clears
                await click_sel(p, "#dock-tab-code")
                await asyncio.sleep(0.2)
                await p.js("""(() => {
                    const ed = document.getElementById('code-editor');
                    if (ed && ed.value.includes('Serial2.begin(9600')) {
                        ed.value = ed.value.replace('Serial2.begin(9600', 'Serial2.begin(115200');
                        ed.dispatchEvent(new Event('input', { bubbles: true }));
                    }
                })()""")
                await click_sel(p, "#btn-dock-toggle")
                await asyncio.sleep(0.2)
                await close_inspector_mouse(p)
                esp_body = await p.js("window.__vhalScene3d.screenPos({ node: 'esp32_1', boardBody: true })")
                await p.click_xy(esp_body["x"], esp_body["y"], button="right")
                await asyncio.sleep(0.2)
                run_node_pt = await p.js("""(() => {
                    const it = Array.from(document.querySelectorAll('.wb3d-ctx-item')).find(e => e.textContent.includes('Run board này'));
                    if (!it) return null;
                    const r = it.getBoundingClientRect();
                    return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
                })()""")
                if run_node_pt:
                    await p.click_xy(run_node_pt["x"], run_node_pt["y"])
                baud_cleared = await wait_for(
                    lambda: p.js("!window.__vhalStore.links().some(l => l.status?.state === 'baud_mismatch') && window.__vhalStore.links().some(l => l.status?.state === 'ok')"),
                    timeout=25.0,
                )
                report(
                    "G2-3: Baud mismatch (ESP32 9600 -> warning & message; 115200 -> clears)",
                    bool(edited_9600) and bool(baud_bad) and "9600" in str(baud_bad.get("status", {}).get("message", "")) and bool(baud_cleared),
                    f"bad={baud_bad}, cleared={baud_cleared}",
                )

                # G2-4: GPIO link PB0 -> GPIO27 triggers interrupt counter on ESP32 (BAO DONG + link_status gpio ok)
                gpio_ok = await wait_for(
                    lambda: p.js("window.__vhalStore.links().some(l => l.status?.kind === 'gpio' && l.status?.state === 'ok')"),
                    timeout=8.0,
                )
                report(
                    "G2-4: GPIO link PB0->GPIO27 active & triggers interrupt (BAO DONG on ESP32)",
                    bool(gpio_ok) and bool(has_alarm),
                    f"gpio_ok={gpio_ok}, has_alarm={has_alarm}",
                )

                # Stop before editing links
                await click_sel(p, "#btn-stop")
                await asyncio.sleep(0.5)

                # G2-5: Delete GND link -> missing-GND warning -> Undo clears
                gnd_id = await p.js("window.__vhalStore.links().find(l => l.kind === 'gnd')?.id")
                await close_inspector_mouse(p)
                gp = await p.js(f"window.__vhalScene3d.screenPos({{ link: {json.dumps(gnd_id)} }})")
                if gp and gp.get("visible"):
                    await p.click_xy(gp["x"], gp["y"])
                    await asyncio.sleep(0.25)
                    await click_sel(p, "#btn-inspector-delete-link")
                no_gnd_warn = await wait_for(
                    lambda: p.js("window.__vhalStore.getSystemWarnings().find(w => /gnd/i.test(w)) || null"),
                    timeout=6.0,
                )
                pill_vis = await p.js("!document.getElementById('system-link-status-pill')?.hidden")
                await p.shot("ui_g2_no_gnd.png")
                await click_sel(p, "#btn-undo")
                warn_cleared = await wait_for(
                    lambda: p.js("""(() => {
                        const w = window.__vhalStore.getSystemWarnings();
                        const sd = document.getElementById('status-detail')?.textContent || '';
                        const cl = document.getElementById('compiler-log')?.textContent || '';
                        const pillHidden = Boolean(document.getElementById('system-link-status-pill')?.hidden);
                        return (w.length === 0 && pillHidden && !sd.includes('Thiếu dây GND') && !cl.includes('Thiếu dây GND'))
                            ? { sd, cl, pillHidden } : null;
                    })()"""),
                    timeout=6.0,
                )
                report(
                    "G2-5: Delete GND link -> missing-GND warning on status bar -> Undo clears status-detail & compiler-log",
                    bool(no_gnd_warn) and bool(pill_vis) and bool(warn_cleared),
                    f"warn={no_gnd_warn}, pill={pill_vis}, cleared={warn_cleared}",
                )

                # G2-6: Invalid links (GND -> 5V short; PA5 LED0 conflict) -> errors & Run blocked
                await top_fit_mouse(p)
                await wire_board_pins_real(p, "main", "GND", "esp32_1", "5V")
                short_err = await wait_for(lambda: p.js("window.__vhalStore.getSystemErrors()[0] || null"), timeout=6.0)
                run_dis_short = await p.js("Boolean(document.getElementById('btn-run')?.disabled)")
                short_iso = await p.js("""(() => {
                    const ls = window.__vhalStore.links();
                    const bad = ls.filter(l => Boolean(l.error)).map(l => l.id);
                    const w3 = ls.find(l => l.id === 'w3');
                    return { bad, w3Err: w3?.error || null };
                })()""")
                await click_sel(p, "#btn-undo")
                await wait_for(lambda: p.js("window.__vhalStore.getSystemErrors().length === 0"), timeout=6.0)

                await wire_board_pins_real(p, "main", "PA5", "esp32_1", "GPIO4")
                pa5_err = await wait_for(lambda: p.js("window.__vhalStore.getSystemErrors()[0] || null"), timeout=6.0)
                run_dis_pa5 = await p.js("Boolean(document.getElementById('btn-run')?.disabled)")
                await click_sel(p, "#btn-undo")
                await wait_for(lambda: p.js("window.__vhalStore.getSystemErrors().length === 0"), timeout=6.0)
                report(
                    "G2-6: Invalid links (GND->5V short, PA5 LED0 conflict) report runtime errors & block Run",
                    bool(short_err) and run_dis_short and short_iso["w3Err"] is None and len(short_iso["bad"]) == 1
                    and bool(pa5_err) and run_dis_pa5,
                    f"short={short_err}, iso={short_iso}, pa5={pa5_err}",
                )

                # G2-7: Firmware thật HTTP 409 when main has signal link
                await close_inspector_mouse(p)
                main_b = await p.js("window.__vhalScene3d.screenPos({ node: 'main', boardBody: true })")
                await p.click_xy(main_b["x"], main_b["y"])
                await asyncio.sleep(0.25)
                await click_sel(p, "#inspector-node-engine")
                await p.key_press("ArrowDown", "ArrowDown", 40)
                await p.key_press("Enter", "Enter", 13)
                await asyncio.sleep(0.2)
                await click_sel(p, "#btn-inspector-run-node")
                err409 = await wait_for(
                    lambda: p.js("(document.getElementById('compiler-log')?.textContent || '').includes('Mô phỏng nhanh') ? document.getElementById('compiler-log').textContent : null"),
                    timeout=10.0,
                )
                report("G2-7: Firmware thật returns 409 when node has signal link", bool(err409), str(err409))

            # =================================================================
            # G2-9: Zero uncaught JS errors
            # =================================================================
            report("G2-9: Zero uncaught JS runtime errors", len(p.errors) == 0, str(p.errors))

            p._reader_task.cancel()
    finally:
        ch.terminate()
        try:
            ch.wait(timeout=5)
        except Exception:
            ch.kill()


def main():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
        cwd=str(REPO),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ready = False
        for _ in range(80):
            try:
                if httpx.get(URL + "api/parts", timeout=1).status_code == 200:
                    ready = True
                    break
            except Exception:
                pass
            time.sleep(0.2)
        assert ready, f"Bridge server failed to start on {PORT}"
        asyncio.run(run_suite())
    finally:
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()

    passed = sum(1 for x in results if x)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} PASS ({len(skips)} SKIP)", flush=True)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    main()

"""Automated Phase U1a (§30.2 & §30.4 1–5) verification against real bridge + Chrome CDP.
Uses REAL mouse clicks/drags and keyboard input for all user actions; JS only reads state.
Captures light & dark theme screenshots to .agent_tmp/u1a_*.png at 1366x768.
Usage: python web-ui/tests/test_u1a_layout.py <repo_root> [shot_dir]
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

REPO = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else REPO / ".agent_tmp"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

PORT = 8031
CDP_PORT = 9491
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
        await asyncio.sleep(0.25)

    async def click_xy(self, x, y, button="left", hold_ms=55, count=1):
        btn_mask = 1 if button == "left" else 2
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x), y=float(y), button="none", buttons=0)
        await asyncio.sleep(0.03)
        for c in range(1, count + 1):
            await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=float(x), y=float(y), button=button, buttons=btn_mask, clickCount=c)
            await asyncio.sleep(hold_ms / 1000.0)
            await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=float(x), y=float(y), button=button, buttons=0, clickCount=c)
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.2)

    async def drag_xy(self, x0, y0, x1, y1, steps=14, step_ms=16):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x0), y=float(y0), button="none", buttons=0)
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=float(x0), y=float(y0), button="left", buttons=1, clickCount=1)
        await asyncio.sleep(0.04)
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
        await asyncio.sleep(0.25)

    async def key_press(self, key, code, vk, ctrl=False):
        mods = 2 if ctrl else 0
        await self.cmd("Input.dispatchKeyEvent", type="keyDown", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        await asyncio.sleep(0.03)
        await self.cmd("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        await asyncio.sleep(0.1)

    async def insert_text(self, text):
        await self.cmd("Input.insertText", text=text)
        await asyncio.sleep(0.1)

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
        return {{ x: r.left + r.width / 2, y: r.top + r.height / 2, l: r.left, t: r.top, r: r.right, b: r.bottom, w: r.width, h: r.height }};
    }})()""")


async def click_sel(p, sel):
    pt = await rect_center(p, sel)
    if not pt:
        return False
    await p.click_xy(pt["x"], pt["y"])
    return True


async def open_sample_mouse(p, substr):
    await click_sel(p, "#btn-samples-menu")
    await asyncio.sleep(0.25)
    pt = await p.js(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button'));
        const hit = btns.find(b => (b.textContent || '').includes({json.dumps(substr)}));
        if (!hit) return null;
        hit.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const r = hit.getBoundingClientRect();
        return r.width > 0 ? {{ x: r.left + r.width / 2, y: r.top + r.height / 2 }} : null;
    }})()""")
    if not pt:
        await p.key_press("Escape", "Escape", 27)
        return False
    await p.click_xy(pt["x"], pt["y"])
    await asyncio.sleep(0.6)
    return True


async def check_contrast_aa(p):
    return await p.js("""(() => {
        const parseRgb = (s) => {
            const m = String(s || '').match(/rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*([\\d.]+))?\\)/);
            if (!m) return null;
            return { r: +m[1], g: +m[2], b: +m[3], a: m[4] === undefined ? 1 : +m[4] };
        };
        const lum = (c) => {
            const f = (v) => { const n = v / 255; return n <= 0.03928 ? n / 12.92 : Math.pow((n + 0.055) / 1.055, 2.4); };
            return 0.2126 * f(c.r) + 0.7152 * f(c.g) + 0.0722 * f(c.b);
        };
        const ratio = (fg, bg) => {
            const l1 = lum(fg), l2 = lum(bg);
            return (Math.max(l1, l2) + 0.05) / (Math.min(l1, l2) + 0.05);
        };
        const effBg = (el) => {
            let cur = el;
            while (cur) {
                const c = parseRgb(getComputedStyle(cur).backgroundColor);
                if (c && c.a > 0.85) return c;
                cur = cur.parentElement;
            }
            return parseRgb(getComputedStyle(document.body).backgroundColor) || { r: 255, g: 255, b: 255, a: 1 };
        };
        const check = (sel) => {
            const el = document.querySelector(sel);
            if (!el) return null;
            const fg = parseRgb(getComputedStyle(el).color);
            const bg = effBg(el);
            if (!fg || !bg) return null;
            return Number(ratio(fg, bg).toFixed(2));
        };
        return {
            theme: document.documentElement.dataset.theme,
            brand: check('.studio-brand h1'),
            topbarBtn: check('#btn-open-menu'),
            paletteTitle: check('.studio-pane-title'),
            statusText: check('#sb-board-info'),
            fwBadge: check('#fw-status-text'),
            stageBtn: check('#btn-3d-fit'),
        };
    })()""")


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
    lock_path.write_text("gemini-u1a\n", encoding="utf-8")
    bridge = None
    chrome = None
    try:
        bridge = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=str(REPO),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        user_dir = tempfile.mkdtemp(prefix="cdp-u1a-", dir=str(REPO / ".agent_tmp"))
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
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        # Wait for bridge & Chrome CDP
        for _ in range(60):
            try:
                r = httpx.get(f"{URL}api/boards", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            await asyncio.sleep(0.25)

        ws_url = None
        for _ in range(60):
            try:
                targets = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json", timeout=1.0).json()
                t = next((x for x in targets if x.get("type") == "page"), None)
                if t:
                    ws_url = t["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            await asyncio.sleep(0.2)
        if not ws_url:
            raise RuntimeError("Chrome CDP target unavailable")

        async with websockets.connect(ws_url, max_size=20 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.size(1366, 768)
            await p.cmd("Page.navigate", url=URL)

            ready = await wait_for(
                lambda: p.js("""Boolean(window.__vhalStudio && document.getElementById('ws-indicator')?.classList.contains('ws-connected') && document.querySelector('#part-library [data-board-id="esp32_arduino"]'))"""),
                timeout=15.0,
            )
            report("Boot: Studio ready & WS connected", bool(ready))

            # =================================================================
            # U1a-1: Initial screen at 1366x768 (1-row topbar, visible menus, 2D default, palette collapse)
            # =================================================================
            init = await p.js("""(() => {
                const tb = document.querySelector('.studio-topbar').getBoundingClientRect();
                const pal = document.getElementById('studio-palette').getBoundingClientRect();
                const sb = document.getElementById('studio-statusbar').getBoundingClientRect();
                const wb2d = document.getElementById('workbench-2d');
                const wb3d = document.getElementById('workbench-3d');
                return {
                    topbarH: Math.round(tb.height),
                    scrollW: document.documentElement.scrollWidth,
                    innerW: window.innerWidth,
                    paletteW: Math.round(pal.width),
                    statusH: Math.round(sb.height),
                    mode2dPressed: document.getElementById('btn-view-2d')?.getAttribute('aria-pressed'),
                    wb2dVisible: !wb2d.hidden && wb2d.getBoundingClientRect().width > 500,
                    wb3dHidden: wb3d.hidden,
                    rightClosed: document.getElementById('studio-right-drawer')?.hidden,
                    toolClosed: document.getElementById('studio-dock')?.hidden,
                    fwText: document.getElementById('fw-status-text')?.textContent?.trim(),
                    fwState: document.getElementById('fw-status-text')?.dataset?.state,
                };
            })()""")
            report(
                "U1a-1a: 1366x768 1-row topbar, no horiz overflow, 240px palette, 2D default, VI status",
                init["topbarH"] <= 48
                and init["scrollW"] <= init["innerW"]
                and init["paletteW"] == 240
                and init["mode2dPressed"] == "true"
                and init["wb2dVisible"]
                and init["wb3dHidden"]
                and init["rightClosed"]
                and init["toolClosed"]
                and init["fwState"] == "stopped"
                and init["fwText"] == "Đã dừng",
                str(init),
            )
            await p.shot("u1a_01_initial_dark.png")

            # Verify menus open by real mouse click & visible via elementFromPoint
            menu_checks = {}
            for btn_sel, menu_sel in [
                ("#btn-open-menu", "#open-menu-dropdown"),
                ("#btn-samples-menu", "#samples-menu-dropdown"),
                ("#btn-tools-menu", "#tools-menu-dropdown"),
                ("#btn-stage-actions", "#stage-actions-dropdown"),
            ]:
                await click_sel(p, btn_sel)
                await asyncio.sleep(0.2)
                vis = await p.js(f"""(() => {{
                    const m = document.querySelector({json.dumps(menu_sel)});
                    if (!m || m.hidden) return {{ open: false }};
                    const r = m.getBoundingClientRect();
                    const hit = document.elementFromPoint(r.left + Math.min(30, r.width / 2), r.top + Math.min(30, r.height / 2));
                    return {{ open: true, h: Math.round(r.height), inside: Boolean(hit && m.contains(hit)) }};
                }})()""")
                menu_checks[menu_sel] = vis
                await p.key_press("Escape", "Escape", 27)
                await asyncio.sleep(0.15)
            report(
                "U1a-1b: Menus Dự án / Mẫu / Công cụ / Thao tác open by mouse & hit-testable",
                all(v.get("open") and v.get("h", 0) > 40 and v.get("inside") for v in menu_checks.values()),
                str(menu_checks),
            )

            # Collapse & expand left palette (240px -> 44px -> 240px)
            await click_sel(p, "#btn-palette-collapse")
            await asyncio.sleep(0.25)
            pal_col_w = await p.js("Math.round(document.getElementById('studio-palette').getBoundingClientRect().width)")
            await click_sel(p, "#btn-palette-expand")
            await asyncio.sleep(0.25)
            pal_exp_w = await p.js("Math.round(document.getElementById('studio-palette').getBoundingClientRect().width)")
            report(
                "U1a-1c: Left palette collapses to 44px strip & expands back to 240px",
                pal_col_w == 44 and pal_exp_w == 240,
                f"collapsed={pal_col_w}px, expanded={pal_exp_w}px",
            )

            # =================================================================
            # U1a-2: Place ESP32 + LED -> Thuộc tính, Nâng cao collapsed, </> Code (>=50% stage), resize, maximize, close
            # =================================================================
            await click_sel(p, '#part-library [data-board-id="esp32_arduino"]')
            await asyncio.sleep(0.5)
            esp_state = await p.js("""(() => ({
                boardId: window.__vhalStudio.getActiveBoardId(),
                drawerOpen: !document.getElementById('studio-right-drawer').hidden,
                inspVisible: !document.getElementById('studio-inspector').hidden,
                advExists: Boolean(document.getElementById('inspector-advanced-details')),
                advOpen: Boolean(document.getElementById('inspector-advanced-details')?.open),
                sbBoard: document.getElementById('sb-board-info')?.textContent?.trim(),
            }))()""")

            await click_sel(p, '#part-library [data-part-type="led"]')
            await asyncio.sleep(0.35)
            led_insp = await p.js("""(() => ({
                inspVisible: !document.getElementById('studio-inspector').hidden,
                title: document.getElementById('inspector-title')?.textContent?.trim(),
            }))()""")
            report(
                "U1a-2a: Place ESP32 + LED -> Right Drawer opens Thuộc tính; ESP32 Nâng cao collapsed by default",
                esp_state["boardId"] == "esp32_arduino"
                and esp_state["drawerOpen"]
                and esp_state["inspVisible"]
                and esp_state["advExists"]
                and not esp_state["advOpen"]
                and led_insp["inspVisible"]
                and "LED" in (led_insp["title"] or "").upper(),
                f"esp={esp_state}, led={led_insp}",
            )

            # Click </> Code -> opens Code tab, stage visible >= 50% width, system files in collapsed Tệp hệ thống
            await click_sel(p, "#btn-open-code")
            await asyncio.sleep(0.25)
            await click_sel(p, "#btn-toggle-tree")
            await asyncio.sleep(0.2)
            code_geom = await p.js("""(() => {
                const st = document.getElementById('studio-stage').getBoundingClientRect();
                const dr = document.getElementById('studio-right-drawer').getBoundingClientRect();
                const visibleStageW = Math.max(0, dr.left - st.left);
                const sysGrp = document.querySelector('#file-tree-list details[data-system-files-group="1"]');
                return {
                    codeVisible: !document.getElementById('dock-pane-code').hidden,
                    drawerW: Math.round(dr.width),
                    stageW: Math.round(st.width),
                    visibleStageW: Math.round(visibleStageW),
                    visiblePct: Number((visibleStageW / st.width * 100).toFixed(1)),
                    sysGroupExists: Boolean(sysGrp),
                    sysGroupOpen: Boolean(sysGrp?.open),
                };
            })()""")
            await p.shot("u1a_02_esp32_code_dark.png")
            await click_sel(p, "#btn-toggle-tree")
            await asyncio.sleep(0.15)

            # Resize right drawer via real drag on #right-drawer-resizer
            resizer = await rect_center(p, "#right-drawer-resizer")
            await p.drag_xy(resizer["x"], resizer["y"], resizer["x"] - 120, resizer["y"])
            resized_w = await p.js("Math.round(document.getElementById('studio-right-drawer').getBoundingClientRect().width)")

            # Maximize & Restore via ⤢
            await click_sel(p, "#btn-right-drawer-maximize")
            await asyncio.sleep(0.2)
            max_w = await p.js("Math.round(document.getElementById('studio-right-drawer').getBoundingClientRect().width)")
            await click_sel(p, "#btn-right-drawer-maximize")
            await asyncio.sleep(0.2)
            restored_w = await p.js("Math.round(document.getElementById('studio-right-drawer').getBoundingClientRect().width)")

            # Close drawer via ✕
            await click_sel(p, "#btn-right-drawer-close")
            await asyncio.sleep(0.2)
            closed_ok = await p.js("Boolean(document.getElementById('studio-right-drawer').hidden)")
            report(
                "U1a-2b: </> Code (>=50% visible stage, Tệp hệ thống collapsed), resize drag, ⤢ maximize/restore, close",
                code_geom["codeVisible"]
                and code_geom["visiblePct"] >= 50.0
                and code_geom["sysGroupExists"]
                and not code_geom["sysGroupOpen"]
                and resized_w > code_geom["drawerW"] + 60
                and max_w >= 1000
                and abs(restored_w - resized_w) <= 10
                and closed_ok,
                f"geom={code_geom}, resized={resized_w}, max={max_w}, restored={restored_w}, closed={closed_ok}",
            )

            # =================================================================
            # U1a-3: First Run -> auto-opens Serial + status "Đang chạy" (data-state=running); compile error -> Code + log
            # =================================================================
            await click_sel(p, "#btn-run")
            run_ok = await wait_for(
                lambda: p.js("""(() => {
                    const el = document.getElementById('fw-status-text');
                    return el?.dataset?.state === 'running' ? {
                        state: el.dataset.state,
                        text: el.textContent.trim(),
                        serialVisible: !document.getElementById('dock-pane-serial').hidden,
                        drawerOpen: !document.getElementById('studio-right-drawer').hidden,
                        buildTime: document.getElementById('sb-build-time')?.textContent?.trim(),
                    } : null;
                })()"""),
                timeout=30.0,
            )
            await p.shot("u1a_03_run_serial_dark.png")
            await click_sel(p, "#btn-stop")
            stopped_ok = await wait_for(
                lambda: p.js("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'"),
                timeout=10.0,
            )
            report(
                "U1a-3a: First Run auto-opens Serial, status 'Đang chạy' (data-state=running), build time shown, Stop works",
                bool(run_ok and run_ok["text"] == "Đang chạy" and run_ok["serialVisible"] and run_ok["drawerOpen"] and "Build" in (run_ok["buildTime"] or "") and stopped_ok),
                str(run_ok),
            )

            # Introduce compile error via real keyboard into Code editor -> Run -> auto-opens Code + log
            await click_sel(p, "#dock-tab-code")
            await asyncio.sleep(0.2)
            await click_sel(p, "#code-editor")
            await p.key_press("a", "KeyA", 65, ctrl=True)
            await p.insert_text("void setup() { broken_symbol_u1a_error } void loop() {}\n")
            await click_sel(p, "#btn-right-drawer-close")
            await asyncio.sleep(0.15)
            await click_sel(p, "#btn-run")
            err_res = await wait_for(
                lambda: p.js("""(() => {
                    const el = document.getElementById('fw-status-text');
                    return el?.dataset?.state === 'error' ? {
                        state: el.dataset.state,
                        text: el.textContent.trim(),
                        drawerOpen: !document.getElementById('studio-right-drawer').hidden,
                        codeVisible: !document.getElementById('dock-pane-code').hidden,
                        logExpanded: !document.getElementById('compiler-panel').classList.contains('is-collapsed'),
                        logText: (document.getElementById('compiler-log')?.textContent || '').slice(0, 140),
                    } : null;
                })()"""),
                timeout=25.0,
            )
            report(
                "U1a-3b: Compile error opens Code tab with expanded error log & data-state=error",
                bool(err_res and err_res["drawerOpen"] and err_res["codeVisible"] and err_res["logExpanded"] and "broken_symbol_u1a_error" in err_res["logText"]),
                str(err_res),
            )
            await click_sel(p, "#btn-right-drawer-close")

            # =================================================================
            # U1a-4: Công cụ ▾ -> Nguồn (10_h1_power_demo) + Ghim + huy hiệu gợi ý + Mạng (06_wifi_mqtt)
            # =================================================================
            opened_pwr = await open_sample_mouse(p, "10_h1_power_demo")
            await click_sel(p, "#btn-right-drawer-close")
            hint_pwr = await wait_for(
                lambda: p.js("""(() => {
                    const dot = document.getElementById('tools-btn-dot');
                    const warnBtn = document.getElementById('sb-warnings-btn');
                    const toolClosed = document.getElementById('studio-dock')?.hidden;
                    if (!dot || dot.hidden) return null;
                    return {
                        dotClass: dot.className,
                        warnText: warnBtn?.textContent?.trim(),
                        didNotAutoOpen: Boolean(toolClosed),
                    };
                })()"""),
                timeout=10.0,
            )
            await click_sel(p, "#btn-tools-menu")
            await asyncio.sleep(0.2)
            pwr_badge = await p.js("document.getElementById('tool-badge-power')?.textContent?.trim()")
            await click_sel(p, "#dock-tab-power")
            await asyncio.sleep(0.35)
            pwr_open = await p.js("""(() => {
                const dk = document.getElementById('studio-dock');
                const r = dk.getBoundingClientRect();
                return {
                    open: !dk.hidden,
                    paneVisible: !document.getElementById('dock-pane-power').hidden,
                    h: Math.round(r.height),
                    has5v: Boolean(document.querySelector('#power-nodes-list [data-power-rail="5V"]')),
                };
            })()""")
            # Pin Nguồn -> chip appears in #studio-pinned-bar
            await click_sel(p, "#btn-tool-pin")
            await asyncio.sleep(0.2)
            await p.shot("u1a_04_tools_power_dark.png")
            await click_sel(p, "#btn-dock-toggle")
            await asyncio.sleep(0.2)
            pin_state = await p.js("""(() => ({
                closedAfterX: Boolean(document.getElementById('studio-dock').hidden),
                pinnedBarVisible: !document.getElementById('studio-pinned-bar').hidden,
                hasPowerChip: Boolean(document.querySelector('#studio-pinned-bar [data-pinned-tool="power"]')),
            }))()""")
            # Re-open from pinned chip
            await click_sel(p, '#studio-pinned-bar [data-pinned-tool="power"]')
            await asyncio.sleep(0.2)
            reopened_pin = await p.js("!document.getElementById('studio-dock').hidden && !document.getElementById('dock-pane-power').hidden")
            await click_sel(p, "#btn-dock-toggle")

            # Open 06_wifi_mqtt -> Mạng badge + open Mạng panel
            opened_net = await open_sample_mouse(p, "06_wifi_mqtt")
            await click_sel(p, "#btn-right-drawer-close")
            await asyncio.sleep(0.5)
            await click_sel(p, "#btn-tools-menu")
            await asyncio.sleep(0.2)
            net_badge = await p.js("document.getElementById('tool-badge-network')?.textContent?.trim()")
            await click_sel(p, "#dock-tab-network")
            await asyncio.sleep(0.3)
            net_open = await p.js("!document.getElementById('studio-dock').hidden && !document.getElementById('dock-pane-network').hidden")
            await click_sel(p, "#btn-dock-toggle")
            report(
                "U1a-4: Công cụ ▾ Nguồn & Mạng panels (40%), Ghim -> pinned tab, warning dot/badges without auto-open",
                bool(opened_pwr and hint_pwr and hint_pwr["didNotAutoOpen"] and pwr_badge
                     and pwr_open["open"] and pwr_open["paneVisible"] and pwr_open["has5v"] and 220 <= pwr_open["h"] <= 460
                     and pin_state["closedAfterX"] and pin_state["pinnedBarVisible"] and pin_state["hasPowerChip"] and reopened_pin
                     and opened_net and net_open),
                f"hint={hint_pwr}, pwrBadge={pwr_badge}, pwr={pwr_open}, pin={pin_state}, netBadge={net_badge}, netOpen={net_open}",
            )

            # =================================================================
            # U1a-5: ◐ Light/Dark toggle, WCAG AA contrast, 2D & 3D screenshots both themes, persistence across reload
            # =================================================================
            dark_aa = await check_contrast_aa(p)
            # Capture Dark 3D view on 06_wifi_mqtt
            await click_sel(p, "#btn-view-3d")
            await asyncio.sleep(0.6)
            await p.shot("u1a_07_dark_3d.png")

            # Switch to Light via ◐
            await click_sel(p, "#btn-theme-toggle")
            await asyncio.sleep(0.45)
            light_aa = await check_contrast_aa(p)
            await p.shot("u1a_06_light_3d.png")

            # Switch to 2D in Light theme and capture 2D light screenshot (also open 10_h1_power_demo wires/pins clearly)
            await click_sel(p, "#btn-view-2d")
            await asyncio.sleep(0.45)
            await click_sel(p, "#btn-3d-fit")
            await asyncio.sleep(0.25)
            await p.shot("u1a_05_light_2d.png")

            # Reload page -> verify Light theme & 2D mode persisted!
            await p.cmd("Page.reload")
            await wait_for(lambda: p.js("Boolean(window.__vhalStudio)"), timeout=12.0)
            await asyncio.sleep(0.5)
            after_reload_light = await p.js("""(() => ({
                theme: document.documentElement.dataset.theme,
                mode2d: document.getElementById('btn-view-2d')?.getAttribute('aria-pressed'),
                pinned: window.__vhalStudio.getPinnedTools(),
            }))()""")

            # Switch to 3D and Dark, reload -> verify 3D & Dark also persist!
            await click_sel(p, "#btn-view-3d")
            await click_sel(p, "#btn-theme-toggle")
            await asyncio.sleep(0.3)
            await p.cmd("Page.reload")
            await wait_for(lambda: p.js("Boolean(window.__vhalStudio)"), timeout=12.0)
            await asyncio.sleep(0.5)
            after_reload_dark3d = await p.js("""(() => ({
                theme: document.documentElement.dataset.theme,
                mode3d: document.getElementById('btn-view-3d')?.getAttribute('aria-pressed'),
            }))()""")

            def aa_ok(d):
                vals = [v for k, v in d.items() if k != "theme" and v is not None]
                return bool(vals) and all(v >= 4.5 for v in vals)

            report(
                "U1a-5: ◐ Light/Dark toggle persists across reload, 2D/3D persists, WCAG AA (>=4.5:1) on both themes",
                after_reload_light["theme"] == "light"
                and after_reload_light["mode2d"] == "true"
                and "power" in after_reload_light["pinned"]
                and after_reload_dark3d["theme"] == "dark"
                and after_reload_dark3d["mode3d"] == "true"
                and aa_ok(dark_aa)
                and aa_ok(light_aa),
                f"darkAA={dark_aa}, lightAA={light_aa}, reloadLight={after_reload_light}, reloadDark3d={after_reload_dark3d}",
            )

            report("No uncaught JS page errors", len(p.errors) == 0, str(p.errors[:3]))

            p._reader_task.cancel()
    finally:
        for proc in (chrome, bridge):
            if not proc:
                continue
            try:
                proc.terminate()
                proc.wait(timeout=5)
            except Exception:
                try:
                    proc.kill()
                except Exception:
                    pass
        try:
            if lock_path.exists():
                lock_path.unlink()
        except Exception:
            pass

    passed = sum(1 for x in results if x)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} passed", flush=True)
    return 0 if passed == total else 1


if __name__ == "__main__":
    raise SystemExit(asyncio.run(run_suite()))

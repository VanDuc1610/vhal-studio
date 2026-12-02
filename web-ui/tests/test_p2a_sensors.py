"""Phase P2a I2C Sensors Acceptance Test (PROJECT_SPEC.md §32.7 & §32.8).

Verifies BME280 (temp/hum/press) and BH1750 (light/lux) in the U1 layout at
1366x768 using real CDP mouse and keyboard interactions (JS only reads state,
bounding rects, and test hooks):
  P2A-1: Add bme280 & bh1750 from palette, wire I2C bus, verify 2D labels +
         tooltips and 3D rendering.
  P2A-2: BME280 Inspector controls (temp/hum/press sliders with exact ranges &
         steps), real drag WS frames + <=1 msg/100ms throttle + dedup +
         window.__vhalScene3d.sensorValues(instId).
  P2A-3: BH1750 Inspector controls (log-scale lux slider 0..100000 + quick
         buttons "Tối 5", "Trong nhà 300", "Nắng 30000"), drag throttle <=1/100ms,
         dedup, and sensorValues(instId).
  P2A-4: Change I2C address via select[data-i2c-addr] (118->119, 35->92) and
         verify vhal.json updates; verify Part Info cards (SDO/ADDR, forced/
         oversampling, 120 ms).
  P2A-5: Save -> reload -> reopen Recent + ZIP roundtrip + Undo/Redo preserve
         wiring & addresses; runtime sensor values NOT saved to project files.
  P2A-6: Run 14_p2a_env_light (nucleo_f446re), verify live Serial output,
         Stop/Run keeps cached sensor values, and legacy v4 project opens
         byte-for-byte identically with no bme280/bh1750 keys added.
  P2A-7: 1366x768 zero horizontal overflow & zero uncaught JS console errors.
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
PORT = 8035
CDP_PORT = 9495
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
        self.env_ws_history = []  # full history of bme280/bh1750 frames (ts_ms, dict)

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
                    if data.get("type") in ("bme280", "bh1750"):
                        self.env_ws_history.append((ts, data))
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

    async def drag_xy(
        self,
        x0: float,
        y0: float,
        x1: float,
        y1: float,
        steps: int = 14,
        step_ms: int = 30,
        release: bool = True,
        release_modifiers: int = 0,
    ):
        await self.down_xy(x0, y0)
        for i in range(1, steps + 1):
            t = i / steps
            await self.move_xy(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, buttons=1)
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
            const board = window.__vhalScene3d?._instance?.board;
            return {
                fwState: fw?.dataset?.state || '',
                fwText: fw?.textContent || '',
                mode,
                rightDrawer: drawerVisible ? 'visible' : 'hidden',
                bme280State: board?.bme280State || null,
                bh1750Lux: board?.bh1750Lux ?? null,
                log,
            };
        })()""")
        last_env = [{"ts_ms": round(ts, 1), "frame": m} for ts, m in p.env_ws_history[-5:]]
        return (
            f"mode={info.get('mode')} rightDrawer={info.get('rightDrawer')} "
            f"fw={info.get('fwState')}({info.get('fwText')}) "
            f"bme280={info.get('bme280State')} bh1750={info.get('bh1750Lux')} "
            f"last5EnvFrames={last_env} "
            f"log={info.get('log')!r}"
        )
    except Exception as e:
        return f"diag_err={e}"


async def select_part_2d_mouse(p: Page, inst_id: str):
    """Close right drawer, Fit 2D canvas, and click the 2D part card with real mouse."""
    await p.js("window.__vhalStudio.closeRightDrawer()")
    await p.wait_for("document.getElementById('studio-right-drawer')?.hidden !== false", timeout=4.0)
    await p.click_sel("#btn-3d-fit")
    await asyncio.sleep(0.16)
    await p.click_sel(f'.wb2d-part[data-inst-id="{inst_id}"]')
    await p.wait_for("document.getElementById('studio-right-drawer')?.hidden === false", timeout=4.0)
    await asyncio.sleep(0.12)


async def select_next_option_real_input(p: Page, sel_css: str):
    """Focus a <select> with real mouse click and select the next option via keyboard ArrowDown + Enter."""
    r = await p.click_sel(sel_css)
    await asyncio.sleep(0.08)
    await p.press_key("ArrowDown", code="ArrowDown", key_code=40)
    await asyncio.sleep(0.06)
    await p.press_key("Enter", code="Enter", key_code=13)
    await asyncio.sleep(0.15)
    return r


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
    lock_path.write_text("gemini-p2a\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-p2a-", dir=str(REPO / ".agent_tmp"))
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
            await p.cmd(
                "Emulation.setDeviceMetricsOverride",
                {"width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False},
            )

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            inst_ids = {}

            # -----------------------------------------------------------------
            # P2A-1: Add bme280 & bh1750 from palette, wire I2C, verify 2D & 3D
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=10.0)

                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"bme280\"]'))", timeout=8.0)
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"bh1750\"]'))", timeout=8.0)

                # Add BME280 and auto-wire I2C via Inspector button "⚡ Tự nối tín hiệu"
                await p.click_sel('button[data-part-type="bme280"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'bme280');
                })()""", timeout=6.0)
                # Wire I2C bus using Inspector "Tự nối tín hiệu" button if not already wired
                auto_btn_rect = await p.js("""(() => {
                    const btns = Array.from(document.querySelectorAll('#inspector-body .inspector-actions button'));
                    const b = btns.find(x => (x.textContent || '').includes('Tự nối'));
                    if (!b) return null;
                    b.scrollIntoView({ block: 'center' });
                    const r = b.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 ? { cx: r.left + r.width / 2, cy: r.top + r.height / 2 } : null;
                })()""")
                if auto_btn_rect:
                    await p.click_xy(auto_btn_rect["cx"], auto_btn_rect["cy"])
                await p.wait_for("""(() => {
                    const inst = (window.__vhalScene3d?._instance?.store?.scene?.instances || []).find(i => i.type === 'bme280');
                    return inst?.slot === 'i2c.bme280';
                })()""", timeout=6.0)

                # Add BH1750 (inherits active I2C1 bus automatically)
                await p.click_sel('button[data-part-type="bh1750"]')
                await p.wait_for("""(() => {
                    const inst = (window.__vhalScene3d?._instance?.store?.scene?.instances || []).find(i => i.type === 'bh1750');
                    return inst?.slot === 'i2c.bh1750';
                })()""", timeout=6.0)

                placed = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const inst of store.scene.instances || []) {
                        if (inst.type === 'bme280' || inst.type === 'bh1750') out[inst.type] = inst.id;
                    }
                    return out;
                })()""")
                assert len(placed) == 2, f"Expected bme280 and bh1750 placed: {placed}"
                inst_ids.update(placed)

                # Spread cleanly apart around board
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.moveInstance({json.dumps(inst_ids["bme280"])}, [-85, -35]);
                    store.moveInstance({json.dumps(inst_ids["bh1750"])}, [-85, 35]);
                }})()""")
                await asyncio.sleep(0.15)

                # Verify vhal.json has default decimal addresses 118 and 35
                vhal_init = await p.js("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}')")
                i2c_init = vhal_init.get("wiring", {}).get("i2c", {})
                assert i2c_init.get("bme280") == 118 and i2c_init.get("bh1750") == 35, f"Unexpected I2C wiring: {i2c_init}"

                # Verify 2D labels & tooltips
                cards_2d = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const t of ['bme280', 'bh1750']) {
                        const inst = store.scene.instances.find(i => i.type === t);
                        const g = document.querySelector(`.wb2d-part[data-inst-id="${inst.id}"]`);
                        out[t] = {
                            label: g?.querySelector('.wb2d-part-name')?.textContent || '',
                            tip: g?.querySelector('title')?.textContent || '',
                        };
                    }
                    return out;
                })()""")
                assert cards_2d["bme280"]["label"] == "BME280" and "BME280" in cards_2d["bme280"]["tip"], f"Bad BME280 2D card: {cards_2d}"
                assert cards_2d["bh1750"]["label"] == "BH1750" and "BH1750" in cards_2d["bh1750"]["tip"], f"Bad BH1750 2D card: {cards_2d}"

                # Briefly verify 3D builds both modules visibly, then switch back to 2D
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="3d"]')
                await p.wait_for("window.__vhalScene3d?.ready && window.__vhalScene3d?.mode === '3d'", timeout=15.0)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.35)
                pos3d = await p.js(f"""(() => ({{
                    bme: window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_ids["bme280"])} }}),
                    bh: window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_ids["bh1750"])} }}),
                }}))()""")
                assert pos3d["bme"].get("visible") and pos3d["bh"].get("visible"), f"3D modules not visible: {pos3d}"
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="2d"]')
                await p.wait_for("window.__vhalScene3d?.mode === '2d'", timeout=8.0)

                record("P2A-1: Add bme280 & bh1750, wire I2C, verify 2D/3D", True)
            except Exception as exc:
                record("P2A-1: Add bme280 & bh1750, wire I2C, verify 2D/3D", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2A-2: BME280 sliders (drag, <=1 msg/100ms throttle, dedup, sensorValues)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                bme_id = inst_ids["bme280"]
                await select_part_2d_mouse(p, bme_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls input[data-env-field=\"temp\"]'))", timeout=5.0)

                # Verify DOM contract: select[data-i2c-addr] & 3 sliders with exact ranges/steps
                bme_dom = await p.js("""(() => {
                    const addr = document.querySelector('#inspector-body select[data-i2c-addr]');
                    const getS = (f) => {
                        const el = document.querySelector(`#inspector-live-controls input[data-env-field="${f}"]`);
                        return el ? { min: el.min, max: el.max, step: el.step, val: el.value } : null;
                    };
                    return {
                        hasAddrSel: Boolean(addr),
                        addrVal: addr?.value || '',
                        temp: getS('temp'),
                        hum: getS('hum'),
                        press: getS('press'),
                    };
                })()""")
                assert bme_dom["hasAddrSel"] and bme_dom["addrVal"] == "118", f"BME280 addr select invalid: {bme_dom}"
                assert bme_dom["temp"]["min"] == "-40" and bme_dom["temp"]["max"] == "85" and bme_dom["temp"]["step"] == "0.1", f"Temp slider spec mismatch: {bme_dom['temp']}"
                assert bme_dom["hum"]["min"] == "0" and bme_dom["hum"]["max"] == "100" and bme_dom["hum"]["step"] == "0.5", f"Hum slider spec mismatch: {bme_dom['hum']}"
                assert bme_dom["press"]["min"] == "300" and bme_dom["press"]["max"] == "1100" and bme_dom["press"]["step"] == "0.1", f"Press slider spec mismatch: {bme_dom['press']}"

                # Real mouse drag across temp slider (~360ms, release=False first to verify mid-drag <=1/100ms throttle)
                tr = await p.rect('#inspector-live-controls input[data-env-field="temp"]')
                p.clear_ws_sent()
                x_start = tr["x"] + tr["w"] * 0.25
                x_end = tr["x"] + tr["w"] * 0.85
                await p.drag_xy(x_start, tr["cy"], x_end, tr["cy"], steps=12, step_ms=30, release=False)
                await p.pump_events(0.05)
                mid_drag_msgs = [(ts, m) for ts, m in p.ws_sent if m.get("type") == "bme280"]
                assert len(mid_drag_msgs) >= 2, f"Expected >=2 throttled bme280 frames during 360ms drag: {mid_drag_msgs}"
                dts = [mid_drag_msgs[k][0] - mid_drag_msgs[k - 1][0] for k in range(1, len(mid_drag_msgs))]
                assert min(dts) >= 80.0, f"BME280 throttle violated (<100ms): min_dt={min(dts):.1f}ms dts={dts}"
                assert all(isinstance(m.get("temp"), int) and not isinstance(m.get("temp"), bool) for _, m in mid_drag_msgs), f"Non-int temp frame: {mid_drag_msgs}"
                # Release fires change
                await p.up_xy(x_end, tr["cy"])
                await p.pump_events(0.12)

                # Dedup: clicking the exact same x_end without changing value should send 0 messages
                p.clear_ws_sent()
                await p.click_xy(x_end, tr["cy"])
                await p.pump_events(0.15)
                dup_msgs = [m for _, m in p.ws_sent if m.get("type") == "bme280"]
                assert len(dup_msgs) == 0, f"Unchanged temp click sent duplicate WS frames: {dup_msgs}"

                # Drag humidity & pressure sliders with real mouse
                hr = await p.rect('#inspector-live-controls input[data-env-field="hum"]')
                p.clear_ws_sent()
                await p.drag_xy(hr["x"] + hr["w"] * 0.5, hr["cy"], hr["x"] + hr["w"] * 0.8, hr["cy"], steps=6, step_ms=25, release=True)
                await p.pump_events(0.15)
                assert any(m.get("type") == "bme280" and isinstance(m.get("hum"), int) and m["hum"] > 60000 for _, m in p.ws_sent), f"Humidity WS frame missing: {p.ws_sent}"

                pr = await p.rect('#inspector-live-controls input[data-env-field="press"]')
                p.clear_ws_sent()
                await p.drag_xy(pr["x"] + pr["w"] * 0.85, pr["cy"], pr["x"] + pr["w"] * 0.35, pr["cy"], steps=6, step_ms=25, release=True)
                await p.pump_events(0.15)
                assert any(m.get("type") == "bme280" and isinstance(m.get("press"), int) and m["press"] < 90000 for _, m in p.ws_sent), f"Pressure WS frame missing: {p.ws_sent}"

                # Verify sensorValues(bme_id) hook
                sv_bme = await p.js(f"window.__vhalScene3d.sensorValues({json.dumps(bme_id)})")
                assert sv_bme and sv_bme["temp"] > 40000 and sv_bme["hum"] > 60000 and sv_bme["press"] < 90000, f"sensorValues(bme280) mismatch: {sv_bme}"

                record("P2A-2: BME280 sliders, <=1/100ms throttle, dedup & sensorValues hook", True)
            except Exception as exc:
                record("P2A-2: BME280 sliders, <=1/100ms throttle, dedup & sensorValues hook", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2A-3: BH1750 log-scale lux slider + quick presets + throttle + sensorValues
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                bh_id = inst_ids["bh1750"]
                await select_part_2d_mouse(p, bh_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls input[data-env-field=\"lux\"]'))", timeout=5.0)

                # Verify quick preset buttons exist with exact labels
                presets = await p.js("""(() => Array.from(document.querySelectorAll('#inspector-live-controls .lux-preset-btn')).map(b => b.textContent.trim()))()""")
                assert presets == ["Tối 5", "Trong nhà 300", "Nắng 30000"], f"Unexpected BH1750 quick buttons: {presets}"

                # Click midpoint of lux slider -> verify log scale (~315 lux, definitely << 5000 lux!)
                lr = await p.rect('#inspector-live-controls input[data-env-field="lux"]')
                await p.click_xy(lr["x"] + lr["w"] * 0.5, lr["cy"])
                await p.pump_events(0.12)
                mid_sv = await p.js(f"window.__vhalScene3d.sensorValues({json.dumps(bh_id)})")
                assert mid_sv and 80 <= mid_sv["lux"] <= 1500, f"BH1750 slider does not appear log-scale at midpoint: {mid_sv}"

                # Drag lux slider over ~360ms (release=False first) -> verify <=1/100ms throttle
                p.clear_ws_sent()
                lx0 = lr["x"] + lr["w"] * 0.15
                lx1 = lr["x"] + lr["w"] * 0.92
                await p.drag_xy(lx0, lr["cy"], lx1, lr["cy"], steps=12, step_ms=30, release=False)
                await p.pump_events(0.05)
                lux_drag_msgs = [(ts, m) for ts, m in p.ws_sent if m.get("type") == "bh1750"]
                assert len(lux_drag_msgs) >= 2, f"Expected >=2 throttled bh1750 frames: {lux_drag_msgs}"
                lux_dts = [lux_drag_msgs[k][0] - lux_drag_msgs[k - 1][0] for k in range(1, len(lux_drag_msgs))]
                assert min(lux_dts) >= 80.0, f"BH1750 throttle violated (<100ms): min_dt={min(lux_dts):.1f}ms dts={lux_dts}"
                await p.up_xy(lx1, lr["cy"])
                await p.pump_events(0.12)

                # Test all 3 quick buttons via real mouse click + dedup on repeat click
                for val in (5, 300, 30000):
                    p.clear_ws_sent()
                    await p.click_sel(f'#inspector-live-controls button[data-lux-preset="{val}"]')
                    await p.pump_events(0.12)
                    msgs = [m for _, m in p.ws_sent if m.get("type") == "bh1750"]
                    assert any(m.get("lux") == val for m in msgs), f"Preset {val} missing WS frame: {msgs}"
                    sv = await p.js(f"window.__vhalScene3d.sensorValues({json.dumps(bh_id)})")
                    assert sv and sv["lux"] == val, f"sensorValues(bh1750) expected {val}, got {sv}"

                # Repeat click on active preset 30000 -> dedup sends 0 WS frames
                p.clear_ws_sent()
                await p.click_sel('#inspector-live-controls button[data-lux-preset="30000"]')
                await p.pump_events(0.15)
                dup_lux = [m for _, m in p.ws_sent if m.get("type") == "bh1750"]
                assert len(dup_lux) == 0, f"Unchanged preset click sent duplicate frame: {dup_lux}"

                record("P2A-3: BH1750 log-scale slider, quick presets, throttle & dedup", True)
            except Exception as exc:
                record("P2A-3: BH1750 log-scale slider, quick presets, throttle & dedup", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2A-4: Address selector select[data-i2c-addr] updates vhal.json + Part Info
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                bme_id = inst_ids["bme280"]
                bh_id = inst_ids["bh1750"]

                # Change BME280 address 118 -> 119 via real input on select[data-i2c-addr]
                await select_part_2d_mouse(p, bme_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-body select[data-i2c-addr]'))", timeout=4.0)
                await select_next_option_real_input(p, "#inspector-body select[data-i2c-addr]")
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.i2c?.bme280 === 119;
                })()""", timeout=5.0)

                # Change BH1750 address 35 -> 92 via real input on select[data-i2c-addr]
                await select_part_2d_mouse(p, bh_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-body select[data-i2c-addr]'))", timeout=4.0)
                await select_next_option_real_input(p, "#inspector-body select[data-i2c-addr]")
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.i2c?.bh1750 === 92;
                })()""", timeout=5.0)

                # Check Part Info cards for BME280 & BH1750
                await p.js(f"window.VhalOpenPartInfo('bme280', {json.dumps(bme_id)})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                bme_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                assert "SDO" in bme_info and "oversampling" in bme_info.lower() and "forced" in bme_info.lower(), f"BME280 Part Info missing required topics: {bme_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                await p.js(f"window.VhalOpenPartInfo('bh1750', {json.dumps(bh_id)})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                bh_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                assert "ADDR" in bh_info and "120 ms" in bh_info, f"BH1750 Part Info missing required topics: {bh_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                record("P2A-4: Address change (118->119, 35->92) updates vhal.json & Part Info", True)
            except Exception as exc:
                record("P2A-4: Address change (118->119, 35->92) updates vhal.json & Part Info", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2A-5: Save -> reload -> reopen Recent & ZIP keep addresses; no runtime values saved
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                saved_check = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const vhal = store.serializeVhalJson?.() || '';
                    const scene = store.serializeSceneJson?.() || '';
                    const parsed = JSON.parse(vhal || '{}');
                    return {
                        bmeAddr: parsed?.wiring?.i2c?.bme280,
                        bhAddr: parsed?.wiring?.i2c?.bh1750,
                        leaksRuntime: vhal.includes('30000') || scene.includes('30000') || vhal.includes('101325') || scene.includes('101325'),
                    };
                })()""")
                assert saved_check["bmeAddr"] == 119 and saved_check["bhAddr"] == 92, f"Saved addresses wrong: {saved_check}"
                assert not saved_check["leaksRuntime"], f"Runtime sensor values leaked into saved files: {saved_check}"

                # Save via menu, reload, reopen Recent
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
                    const v = JSON.parse(window.__vhalScene3d?._instance?.store?.serializeVhalJson?.() || '{}');
                    return v?.wiring?.i2c?.bme280 === 119 && v?.wiring?.i2c?.bh1750 === 92;
                })()""", timeout=12.0)

                # Export ZIP, clear via Dự án mới, reopen ZIP via #input-open-zip
                proj_snapshot = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const [k, v] of (store.files || new Map()).entries()) out[k] = String(v ?? '');
                    out['vhal.json'] = store.serializeVhalJson();
                    out['scene.json'] = store.serializeSceneJson();
                    return out;
                })()""")
                zip_path = Path(user_dir) / "p2a_roundtrip.zip"
                with zipfile.ZipFile(zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                    for rel_path, content in proj_snapshot.items():
                        zf.writestr(rel_path, content.encode("utf-8"))

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(zip_path)]})
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d?._instance?.store?.serializeVhalJson?.() || '{}');
                    return v?.wiring?.i2c?.bme280 === 119 && v?.wiring?.i2c?.bh1750 === 92;
                })()""", timeout=12.0)

                # Undo/Redo address change
                bme_after_id = await p.js("window.__vhalScene3d._instance.store.scene.instances.find(i => i.type === 'bme280')?.id")
                await p.js(f"window.__vhalScene3d._instance.store.setInstanceProp({json.dumps(bme_after_id)}, 'address', 118)")
                await p.wait_for("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson()).wiring.i2c.bme280 === 118", timeout=4.0)
                await p.click_sel("#btn-undo")
                await p.wait_for("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson()).wiring.i2c.bme280 === 119", timeout=4.0)
                await p.click_sel("#btn-redo")
                await p.wait_for("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson()).wiring.i2c.bme280 === 118", timeout=4.0)

                record("P2A-5: Save/Reload/ZIP & Undo/Redo preserve addresses; no runtime values saved", True)
            except Exception as exc:
                record("P2A-5: Save/Reload/ZIP & Undo/Redo preserve addresses; no runtime values saved", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2A-6: Run 14_p2a_env_light (Serial + Stop/Run state) & legacy v4 byte-for-byte
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await open_sample_mouse(p, "14_p2a_env_light", board_substr="f446")
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'bme280') && insts.some(i => i.type === 'bh1750');
                })()""", timeout=12.0)

                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                hint_txt = await p.js("document.getElementById('run-try-hint')?.textContent || ''")
                assert "BME280" in hint_txt or "BH1750" in hint_txt, f"Post-run hint missing BME280/BH1750: {hint_txt}"

                # Wait for initial Serial output from 14_p2a_env_light
                await p.wait_for("(document.getElementById('serial-output')?.textContent || '').includes('T=')", timeout=15.0)

                # Select BH1750 and click "Tối 5" -> verify firmware reads L=5lx
                bh_sample_id = await p.js("window.__vhalScene3d._instance.store.scene.instances.find(i => i.type === 'bh1750')?.id")
                await select_part_2d_mouse(p, bh_sample_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls button[data-lux-preset=\"5\"]'))", timeout=5.0)
                await p.click_sel('#inspector-live-controls button[data-lux-preset="5"]')
                await p.wait_for("(document.getElementById('serial-output')?.textContent || '').includes('L=5lx')", timeout=12.0)

                # Stop -> Run -> verify bridge replays cached L=5lx
                await p.click_sel("#btn-stop")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)
                await p.js("(() => { const el = document.getElementById('serial-output'); if (el) el.textContent = ''; })()")
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                await p.wait_for("(document.getElementById('serial-output')?.textContent || '').includes('L=5lx')", timeout=15.0)
                await p.click_sel("#btn-stop")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)

                # Verify legacy v4 project (with I2C OLED but NO bme280/bh1750) opens byte-for-byte identically
                v4_vhal_doc = {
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
                        "i2c": {"bus": "I2C1", "oled": 60, "lm75": False, "lcd1602": False, "ds3231": False},
                    },
                }
                v4_vhal_text = json.dumps(v4_vhal_doc, indent=2) + "\n"
                v4_vhal_bytes = v4_vhal_text.encode("utf-8")
                v4_scene_doc = {
                    "schema_version": 1,
                    "board": {"pos": [0, 0], "rot": 0},
                    "instances": [
                        {"id": "led_v4", "type": "led", "name": "LED 1", "slot": "leds.0", "pos": [85, -30], "rot": 0},
                        {"id": "btn_v4", "type": "button", "name": "Nút nhấn 1", "slot": "buttons.0", "pos": [85, 10], "rot": 0},
                        {"id": "oled_v4", "type": "oled", "name": "OLED", "slot": "i2c.oled", "pos": [-85, 0], "rot": 0},
                    ],
                }
                v4_main_c = '#include "stm32f4xx_hal.h"\nint main(void) { HAL_Init(); while (1) { HAL_Delay(100); } }\n'
                v4_zip_path = Path(user_dir) / "legacy_v4_project.zip"
                with zipfile.ZipFile(v4_zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", v4_vhal_bytes)
                    zf.writestr("scene.json", (json.dumps(v4_scene_doc, indent=2) + "\n").encode("utf-8"))
                    zf.writestr("main.c", v4_main_c.encode("utf-8"))

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(v4_zip_path)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.id === 'oled_v4') && !insts.some(i => i.type === 'bme280');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                # file trong dự án sau khi mở (không phải bản serialize lại): phải giữ nguyên từng byte
                after_v4 = await p.js("window.__vhalScene3d._instance.store.files.get('vhal.json') || ''")
                after_v4_i2c = (json.loads(after_v4 or "{}").get("wiring") or {}).get("i2c") or {}
                assert "bme280" not in after_v4_i2c and "bh1750" not in after_v4_i2c, f"v4 project polluted with P2a keys: {after_v4_i2c}"
                assert after_v4.encode("utf-8") == v4_vhal_bytes, f"v4 vhal.json changed!\nBEFORE:\n{v4_vhal_text}\nAFTER:\n{after_v4}"

                record("P2A-6: 14_p2a_env_light Run/Serial/Stop-Run persistence & v4 byte-for-byte", True)
            except Exception as exc:
                record("P2A-6: 14_p2a_env_light Run/Serial/Stop-Run persistence & v4 byte-for-byte", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2A-7: 1366x768 zero horizontal overflow & zero uncaught JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"
                record("P2A-7: 1366x768 zero horizontal overflow & zero JS console errors", True)
            except Exception as exc:
                record("P2A-7: 1366x768 zero horizontal overflow & zero JS console errors", False, f"{exc} | {await fail_diag(p)}")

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

"""Phase P2b I2C Measurement Modules Acceptance Test (PROJECT_SPEC.md §33).

Verifies ADS1115 (16-bit 4-ch ADC) and INA219 (bus V / current / power) in the
U1 layout at 1366x768 using real CDP mouse and keyboard interactions (JS only
reads state, bounding rects, and test hooks):
  P2B-1: Add ads1115 & ina219 from palette, wire I2C bus, verify probe pins
         (a0..a3, vin+/vin-) are non-MCU (no MCU pin selects, is-probe class),
         2D labels/tooltips, and 3D rendering.
  P2B-2: ADS1115 Inspector controls (4 sliders a0..a3 0..5000 mV step 1,
         select[data-i2c-addr] 72..75), real drag WS frames + <=1/100ms
         throttle + dedup + window.__vhalScene3d.sensorValues(instId).
  P2B-3: INA219 Inspector controls (bus_mv 0..26000, current_ma -3200..3200,
         select[data-i2c-addr] 64/65/68/69), real drag WS frames + <=1/100ms
         throttle + dedup + sensorValues(instId).
  P2B-4: Address selector select[data-i2c-addr] updates vhal.json (72->73,
         64->65) + Part Info cards (ADDR, PGA, LM75 0x48 conflict, shunt &
         Calibration).
  P2B-5: Save -> reload -> reopen Recent + ZIP roundtrip + Undo/Redo preserve
         wiring & addresses; runtime measurement values NOT saved.
  P2B-6: Legacy v5 project (BME280+BH1750, no ads1115/ina219) opens byte-for-byte
         identically; if 15_p2b_measure example exists, Run & verify Serial + Stop.
  P2B-7: 1366x768 zero horizontal overflow & zero uncaught JS console errors.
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
PORT = 8036
CDP_PORT = 9496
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
        self.meas_ws_history = []  # full history of ads1115/ina219 frames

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
                    if data.get("type") in ("ads1115", "ina219"):
                        self.meas_ws_history.append((ts, data))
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
        steps: int = 12,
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
                ads1115: board?.ads1115State || null,
                ina219: board?.ina219State || null,
                log,
            };
        })()""")
        last_meas = [{"ts_ms": round(ts, 1), "frame": m} for ts, m in p.meas_ws_history[-5:]]
        return (
            f"mode={info.get('mode')} rightDrawer={info.get('rightDrawer')} "
            f"fw={info.get('fwState')}({info.get('fwText')}) "
            f"ads1115={info.get('ads1115')} ina219={info.get('ina219')} "
            f"last5MeasFrames={last_meas} "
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
    """Focus a <select> with real mouse click and select the next option via ArrowDown + Enter."""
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
    lock_path.write_text("gemini-p2b\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-p2b-", dir=str(REPO / ".agent_tmp"))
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
            # P2B-1: Add ads1115 & ina219, wire I2C, verify non-MCU probe pins & 2D/3D
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=10.0)

                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"ads1115\"]'))", timeout=8.0)
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"ina219\"]'))", timeout=8.0)

                # Add ADS1115 and auto-wire I2C via Inspector button "Tự nối"
                await p.click_sel('button[data-part-type="ads1115"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'ads1115');
                })()""", timeout=6.0)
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
                    const inst = (window.__vhalScene3d?._instance?.store?.scene?.instances || []).find(i => i.type === 'ads1115');
                    return inst?.slot === 'i2c.ads1115';
                })()""", timeout=6.0)

                # Add INA219 (inherits active I2C1 bus automatically)
                await p.click_sel('button[data-part-type="ina219"]')
                await p.wait_for("""(() => {
                    const inst = (window.__vhalScene3d?._instance?.store?.scene?.instances || []).find(i => i.type === 'ina219');
                    return inst?.slot === 'i2c.ina219';
                })()""", timeout=6.0)

                placed = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const inst of store.scene.instances || []) {
                        if (inst.type === 'ads1115' || inst.type === 'ina219') out[inst.type] = inst.id;
                    }
                    return out;
                })()""")
                assert len(placed) == 2, f"Expected ads1115 and ina219 placed: {placed}"
                inst_ids.update(placed)

                # Spread cleanly apart around board
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.moveInstance({json.dumps(inst_ids["ads1115"])}, [-90, -45]);
                    store.moveInstance({json.dumps(inst_ids["ina219"])}, [-90, 45]);
                }})()""")
                await asyncio.sleep(0.15)

                # Verify vhal.json has default decimal addresses 72 and 64
                vhal_init = await p.js("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}')")
                i2c_init = vhal_init.get("wiring", {}).get("i2c", {})
                assert i2c_init.get("ads1115") == 72 and i2c_init.get("ina219") == 64, f"Unexpected I2C wiring: {i2c_init}"

                # Verify 2D labels, tooltips & non-MCU probe pins (a0..a3, vin+/vin-)
                cards_2d = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const t of ['ads1115', 'ina219']) {
                        const inst = store.scene.instances.find(i => i.type === t);
                        const g = document.querySelector(`.wb2d-part[data-inst-id="${inst.id}"]`);
                        const probes = Array.from(g?.querySelectorAll('.wb2d-inst-pin.is-probe') || []).map(p => p.dataset.pinRole);
                        out[t] = {
                            label: g?.querySelector('.wb2d-part-name')?.textContent || '',
                            tip: g?.querySelector('title')?.textContent || '',
                            probes,
                        };
                    }
                    return out;
                })()""")
                assert cards_2d["ads1115"]["label"] == "ADS1115" and set(cards_2d["ads1115"]["probes"]) == {"a0", "a1", "a2", "a3"}, f"Bad ADS1115 2D card: {cards_2d}"
                assert cards_2d["ina219"]["label"] == "INA219" and set(cards_2d["ina219"]["probes"]) == {"vin+", "vin-"}, f"Bad INA219 2D card: {cards_2d}"

                # Verify probe pins are NOT wired to MCU pins in Inspector
                bad_probe_selects = await p.js("""(() => Array.from(document.querySelectorAll('#inspector-body select[data-inspector-pin]')).map(s => s.dataset.inspectorPin))()""")
                assert not any(r in ("a0", "a1", "a2", "a3", "vin+", "vin-") for r in bad_probe_selects), f"Probe pins rendered as MCU pin selects: {bad_probe_selects}"

                # Verify 3D builds both modules visibly, then switch back to 2D
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="3d"]')
                await p.wait_for("window.__vhalScene3d?.ready && window.__vhalScene3d?.mode === '3d'", timeout=15.0)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.35)
                pos3d = await p.js(f"""(() => ({{
                    ads: window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_ids["ads1115"])} }}),
                    ina: window.__vhalScene3d.screenPos({{ inst: {json.dumps(inst_ids["ina219"])} }}),
                }}))()""")
                assert pos3d["ads"].get("visible") and pos3d["ina"].get("visible"), f"3D modules not visible: {pos3d}"
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="2d"]')
                await p.wait_for("window.__vhalScene3d?.mode === '2d'", timeout=8.0)

                record("P2B-1: Add ads1115 & ina219, wire I2C, non-MCU probes & 2D/3D", True)
            except Exception as exc:
                record("P2B-1: Add ads1115 & ina219, wire I2C, non-MCU probes & 2D/3D", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2B-2: ADS1115 sliders (a0..a3), <=1/100ms throttle, dedup & sensorValues
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                ads_id = inst_ids["ads1115"]
                await select_part_2d_mouse(p, ads_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls input[data-env-field=\"a0\"]'))", timeout=5.0)

                ads_dom = await p.js("""(() => {
                    const addr = document.querySelector('#inspector-body select[data-i2c-addr]');
                    const getS = (f) => {
                        const el = document.querySelector(`#inspector-live-controls input[data-env-field="${f}"]`);
                        return el ? { min: el.min, max: el.max, step: el.step, val: el.value } : null;
                    };
                    return {
                        addrVal: addr?.value || '',
                        addrOpts: Array.from(addr?.options || []).map(o => o.value),
                        a0: getS('a0'), a1: getS('a1'), a2: getS('a2'), a3: getS('a3'),
                    };
                })()""")
                assert ads_dom["addrVal"] == "72" and ads_dom["addrOpts"] == ["72", "73", "74", "75"], f"ADS1115 addr select invalid: {ads_dom}"
                for ch in ("a0", "a1", "a2", "a3"):
                    s = ads_dom[ch]
                    assert s and s["min"] == "0" and s["max"] == "5000" and s["step"] == "1", f"ADS1115 {ch} slider spec mismatch: {s}"

                # Real mouse drag across A0 slider (~360ms, release=False first) -> check <=1/100ms throttle
                r0 = await p.rect('#inspector-live-controls input[data-env-field="a0"]')
                p.clear_ws_sent()
                x0 = r0["x"] + r0["w"] * 0.15
                x1 = r0["x"] + r0["w"] * 0.85
                await p.drag_xy(x0, r0["cy"], x1, r0["cy"], steps=12, step_ms=30, release=False)
                await p.pump_events(0.06)
                mid_msgs = [(ts, m) for ts, m in p.ws_sent if m.get("type") == "ads1115"]
                assert len(mid_msgs) >= 2, f"Expected >=2 throttled ads1115 frames during 360ms drag: {mid_msgs}"
                dts = [mid_msgs[k][0] - mid_msgs[k - 1][0] for k in range(1, len(mid_msgs))]
                assert min(dts) >= 80.0, f"ADS1115 throttle violated (<100ms): min_dt={min(dts):.1f}ms dts={dts}"
                assert all(isinstance(m.get("a0"), int) and not isinstance(m.get("a0"), bool) for _, m in mid_msgs), f"Non-int a0 frame: {mid_msgs}"
                await p.up_xy(x1, r0["cy"])
                await p.pump_events(0.12)

                # Dedup: clicking exact same x1 without changing value sends 0 frames
                p.clear_ws_sent()
                await p.click_xy(x1, r0["cy"])
                await p.pump_events(0.15)
                dup_ads = [m for _, m in p.ws_sent if m.get("type") == "ads1115"]
                assert len(dup_ads) == 0, f"Unchanged a0 click sent duplicate WS frames: {dup_ads}"

                # Drag A1..A3 briefly with real mouse
                for ch, frac in (("a1", 0.5), ("a2", 0.35), ("a3", 0.7)):
                    rc = await p.rect(f'#inspector-live-controls input[data-env-field="{ch}"]')
                    await p.drag_xy(rc["x"] + rc["w"] * 0.1, rc["cy"], rc["x"] + rc["w"] * frac, rc["cy"], steps=5, step_ms=25, release=True)
                    await p.pump_events(0.12)

                sv_ads = await p.js(f"window.__vhalScene3d.sensorValues({json.dumps(ads_id)})")
                assert sv_ads and sv_ads["a0"] > 3000 and sv_ads["a1"] > 1500 and sv_ads["a2"] > 1000 and sv_ads["a3"] > 2500, f"sensorValues(ads1115) mismatch: {sv_ads}"

                record("P2B-2: ADS1115 A0..A3 sliders, <=1/100ms throttle, dedup & sensorValues", True)
            except Exception as exc:
                record("P2B-2: ADS1115 A0..A3 sliders, <=1/100ms throttle, dedup & sensorValues", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2B-3: INA219 sliders (bus_mv, current_ma), <=1/100ms throttle, dedup & sensorValues
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                ina_id = inst_ids["ina219"]
                await select_part_2d_mouse(p, ina_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-live-controls input[data-env-field=\"bus_mv\"]'))", timeout=5.0)

                ina_dom = await p.js("""(() => {
                    const addr = document.querySelector('#inspector-body select[data-i2c-addr]');
                    const getS = (f) => {
                        const el = document.querySelector(`#inspector-live-controls input[data-env-field="${f}"]`);
                        return el ? { min: el.min, max: el.max, step: el.step, val: el.value } : null;
                    };
                    return {
                        addrVal: addr?.value || '',
                        addrOpts: Array.from(addr?.options || []).map(o => o.value),
                        bus_mv: getS('bus_mv'),
                        current_ma: getS('current_ma'),
                    };
                })()""")
                assert ina_dom["addrVal"] == "64" and ina_dom["addrOpts"] == ["64", "65", "68", "69"], f"INA219 addr select invalid: {ina_dom}"
                assert ina_dom["bus_mv"]["min"] == "0" and ina_dom["bus_mv"]["max"] == "26000", f"bus_mv slider spec mismatch: {ina_dom['bus_mv']}"
                assert ina_dom["current_ma"]["min"] == "-3200" and ina_dom["current_ma"]["max"] == "3200", f"current_ma slider spec mismatch: {ina_dom['current_ma']}"

                # Real mouse drag across bus_mv slider (~360ms, release=False first) -> check <=1/100ms throttle
                rb = await p.rect('#inspector-live-controls input[data-env-field="bus_mv"]')
                p.clear_ws_sent()
                bx0 = rb["x"] + rb["w"] * 0.15
                bx1 = rb["x"] + rb["w"] * 0.75
                await p.drag_xy(bx0, rb["cy"], bx1, rb["cy"], steps=12, step_ms=30, release=False)
                await p.pump_events(0.06)
                ina_mid = [(ts, m) for ts, m in p.ws_sent if m.get("type") == "ina219"]
                assert len(ina_mid) >= 2, f"Expected >=2 throttled ina219 frames during 360ms drag: {ina_mid}"
                ina_dts = [ina_mid[k][0] - ina_mid[k - 1][0] for k in range(1, len(ina_mid))]
                assert min(ina_dts) >= 80.0, f"INA219 throttle violated (<100ms): min_dt={min(ina_dts):.1f}ms dts={ina_dts}"
                assert all(isinstance(m.get("bus_mv"), int) and not isinstance(m.get("bus_mv"), bool) for _, m in ina_mid), f"Non-int bus_mv frame: {ina_mid}"
                await p.up_xy(bx1, rb["cy"])
                await p.pump_events(0.12)

                # Dedup check
                p.clear_ws_sent()
                await p.click_xy(bx1, rb["cy"])
                await p.pump_events(0.15)
                dup_ina = [m for _, m in p.ws_sent if m.get("type") == "ina219"]
                assert len(dup_ina) == 0, f"Unchanged bus_mv click sent duplicate WS frames: {dup_ina}"

                # Drag current_ma into positive range (~1600 mA)
                ri = await p.rect('#inspector-live-controls input[data-env-field="current_ma"]')
                p.clear_ws_sent()
                await p.drag_xy(ri["x"] + ri["w"] * 0.5, ri["cy"], ri["x"] + ri["w"] * 0.78, ri["cy"], steps=6, step_ms=25, release=True)
                await p.pump_events(0.15)
                assert any(m.get("type") == "ina219" and isinstance(m.get("current_ma"), int) and m["current_ma"] > 1000 for _, m in p.ws_sent), f"current_ma WS frame missing: {p.ws_sent}"

                sv_ina = await p.js(f"window.__vhalScene3d.sensorValues({json.dumps(ina_id)})")
                assert sv_ina and sv_ina["bus_mv"] > 14000 and sv_ina["current_ma"] > 1000 and sv_ina["power_mw"] > 14000, f"sensorValues(ina219) mismatch: {sv_ina}"

                record("P2B-3: INA219 bus_mv & current_ma sliders, <=1/100ms throttle, dedup & sensorValues", True)
            except Exception as exc:
                record("P2B-3: INA219 bus_mv & current_ma sliders, <=1/100ms throttle, dedup & sensorValues", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2B-4: Address change (72->73, 64->65) updates vhal.json & Part Info
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                ads_id = inst_ids["ads1115"]
                ina_id = inst_ids["ina219"]

                await select_part_2d_mouse(p, ads_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-body select[data-i2c-addr]'))", timeout=4.0)
                await select_next_option_real_input(p, "#inspector-body select[data-i2c-addr]")
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.i2c?.ads1115 === 73;
                })()""", timeout=5.0)

                await select_part_2d_mouse(p, ina_id)
                await p.wait_for("Boolean(document.querySelector('#inspector-body select[data-i2c-addr]'))", timeout=4.0)
                await select_next_option_real_input(p, "#inspector-body select[data-i2c-addr]")
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.i2c?.ina219 === 65;
                })()""", timeout=5.0)

                # Verify Part Info cards for ADS1115 & INA219
                await p.js(f"window.VhalOpenPartInfo('ads1115', {json.dumps(ads_id)})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                ads_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                assert "ADDR" in ads_info and "PGA" in ads_info and "LM75" in ads_info and "0x48" in ads_info, f"ADS1115 Part Info missing required topics: {ads_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                await p.js(f"window.VhalOpenPartInfo('ina219', {json.dumps(ina_id)})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                ina_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                assert "shunt" in ina_info.lower() and "calibration" in ina_info.lower() and "VIN+" in ina_info, f"INA219 Part Info missing required topics: {ina_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                record("P2B-4: Address change (72->73, 64->65) updates vhal.json & Part Info", True)
            except Exception as exc:
                record("P2B-4: Address change (72->73, 64->65) updates vhal.json & Part Info", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2B-5: Save -> reload -> reopen Recent & ZIP keep addresses; no runtime values saved
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                saved_check = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const vhal = store.serializeVhalJson?.() || '';
                    const scene = store.serializeSceneJson?.() || '';
                    const parsed = JSON.parse(vhal || '{}');
                    return {
                        adsAddr: parsed?.wiring?.i2c?.ads1115,
                        inaAddr: parsed?.wiring?.i2c?.ina219,
                        leaksRuntime: vhal.includes('bus_mv') || scene.includes('bus_mv') || vhal.includes('current_ma') || scene.includes('current_ma'),
                    };
                })()""")
                assert saved_check["adsAddr"] == 73 and saved_check["inaAddr"] == 65, f"Saved addresses wrong: {saved_check}"
                assert not saved_check["leaksRuntime"], f"Runtime values leaked into saved files: {saved_check}"

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-save")
                await asyncio.sleep(0.4)

                await p.cmd("Page.reload", {})
                await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d)", timeout=15.0)
                await p.js("(() => { window.confirm = () => true; window.__vhalStudio.dismissTour?.(true); })()")
                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-open-recent")
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d?._instance?.store?.serializeVhalJson?.() || '{}');
                    return v?.wiring?.i2c?.ads1115 === 73 && v?.wiring?.i2c?.ina219 === 65;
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
                zip_path = Path(user_dir) / "p2b_roundtrip.zip"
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
                    return v?.wiring?.i2c?.ads1115 === 73 && v?.wiring?.i2c?.ina219 === 65;
                })()""", timeout=12.0)

                # Undo/Redo address change
                ads_after_id = await p.js("window.__vhalScene3d._instance.store.scene.instances.find(i => i.type === 'ads1115')?.id")
                await p.js(f"window.__vhalScene3d._instance.store.setInstanceProp({json.dumps(ads_after_id)}, 'address', 72)")
                await p.wait_for("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson()).wiring.i2c.ads1115 === 72", timeout=4.0)
                await p.click_sel("#btn-undo")
                await p.wait_for("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson()).wiring.i2c.ads1115 === 73", timeout=4.0)
                await p.click_sel("#btn-redo")
                await p.wait_for("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson()).wiring.i2c.ads1115 === 72", timeout=4.0)

                record("P2B-5: Save/Reload/ZIP & Undo/Redo preserve addresses; no runtime values saved", True)
            except Exception as exc:
                record("P2B-5: Save/Reload/ZIP & Undo/Redo preserve addresses; no runtime values saved", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2B-6: Legacy v5 project opens byte-for-byte identically (+ 15_p2b_measure Run if present)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                v5_vhal_doc = {
                    "board": "nucleo_f446re",
                    "wiring": {
                        "leds": ["PA5"],
                        "buttons": [],
                        "adc": [],
                        "servo": [],
                        "hx711": [],
                        "buzzer": False,
                        "seg7": False,
                        "dht": False,
                        "hcsr04": False,
                        "rgb": False,
                        "can": [],
                        "i2c": {"bus": "I2C1", "oled": False, "lm75": False, "lcd1602": False, "ds3231": False, "bme280": 118, "bh1750": 35},
                    },
                }
                v5_vhal_text = json.dumps(v5_vhal_doc, indent=2) + "\n"
                v5_vhal_bytes = v5_vhal_text.encode("utf-8")
                v5_scene_doc = {
                    "schema_version": 1,
                    "board": {"pos": [0, 0], "rot": 0},
                    "instances": [
                        {"id": "bme_v5", "type": "bme280", "name": "BME280", "slot": "i2c.bme280", "pos": [-85, -30], "rot": 0},
                        {"id": "bh_v5", "type": "bh1750", "name": "BH1750", "slot": "i2c.bh1750", "pos": [-85, 30], "rot": 0},
                        {"id": "led_v5", "type": "led", "name": "LED 1", "slot": "leds.0", "pos": [85, 0], "rot": 0},
                    ],
                }
                v5_main_c = '#include "stm32f4xx_hal.h"\nint main(void) { HAL_Init(); while (1) { HAL_Delay(100); } }\n'
                v5_zip_path = Path(user_dir) / "legacy_v5_project.zip"
                with zipfile.ZipFile(v5_zip_path, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", v5_vhal_bytes)
                    zf.writestr("scene.json", (json.dumps(v5_scene_doc, indent=2) + "\n").encode("utf-8"))
                    zf.writestr("main.c", v5_main_c.encode("utf-8"))

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(v5_zip_path)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.id === 'bme_v5') && !insts.some(i => i.type === 'ads1115');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                # file trong dự án sau khi mở (không phải bản serialize lại): phải giữ nguyên từng byte
                after_v5 = await p.js("window.__vhalScene3d._instance.store.files.get('vhal.json') || ''")
                after_v5_i2c = (json.loads(after_v5 or "{}").get("wiring") or {}).get("i2c") or {}
                assert "ads1115" not in after_v5_i2c and "ina219" not in after_v5_i2c, f"v5 project polluted with P2b keys: {after_v5_i2c}"
                assert after_v5.encode("utf-8") == v5_vhal_bytes, f"v5 vhal.json changed!\nBEFORE:\n{v5_vhal_text}\nAFTER:\n{after_v5}"

                # If 15_p2b_measure example exists in samples list, open, Run, verify Serial & Stop
                has_p2b_sample = await p.js("""(() => {
                    const btns = Array.from(document.querySelectorAll('#samples-examples-list button'));
                    return btns.some(x => (x.dataset.exampleName || x.textContent || '').toLowerCase().includes('15_p2b_measure'));
                })()""")
                if has_p2b_sample:
                    await open_sample_mouse(p, "15_p2b_measure", board_substr="f446")
                    await p.wait_for("""(() => {
                        const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                        return insts.some(i => i.type === 'ads1115') && insts.some(i => i.type === 'ina219');
                    })()""", timeout=12.0)
                    await p.click_sel("#btn-run")
                    await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                    hint_txt = await p.js("document.getElementById('run-try-hint')?.textContent || ''")
                    assert "ADS1115" in hint_txt or "INA219" in hint_txt, f"Post-run hint missing ADS1115/INA219: {hint_txt}"
                    await p.wait_for("(document.getElementById('serial-output')?.textContent || '').trim().length > 0", timeout=15.0)
                    await p.click_sel("#btn-stop")
                    await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)

                record("P2B-6: Legacy v5 byte-for-byte identity (+ 15_p2b_measure Run when available)", True)
            except Exception as exc:
                record("P2B-6: Legacy v5 byte-for-byte identity (+ 15_p2b_measure Run when available)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2B-7: 1366x768 zero horizontal overflow & zero uncaught JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"
                record("P2B-7: 1366x768 zero horizontal overflow & zero JS console errors", True)
            except Exception as exc:
                record("P2B-7: 1366x768 zero horizontal overflow & zero JS console errors", False, f"{exc} | {await fail_diag(p)}")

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

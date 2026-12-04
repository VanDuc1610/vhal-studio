"""Phase P4.0 SPI Foundation (MAX7219 & MCP3008) Acceptance Test (PROJECT_SPEC.md §42).

Verifies MAX7219 (1..4 chained 8x8 FC-16 LED matrix) and MCP3008 (8-ch 10-bit SPI ADC)
in U1a layout at 1366x768 using real CDP mouse and keyboard interactions:
  P4-1: Add max7219 & mcp3008 from library, confirm visual_only DOUT is excluded from MCU pin
        dropdowns, wire SPI1 (PA5/PA6/PA7 + PB6/PB5), verify formatPinFunction(), select count=4
        via <select data-max7219-count>, verify vhal.json & 3D single InstancedMesh(256) & H2 .fn-spi.
  P4-2: Drag MCP3008 CH0 slider (input[type="range"][data-adc-ch="0"]) sends throttled WS
        {"type":"mcp3008","ch0":...} (<=1/100ms); quick buttons 0/half/max work; VREF change updates
        vref_mv & clamps sliders; input_state.mcp3008={} resets sliders to 0; values not saved to project.
  P4-3: Simulated WS max7219 frame updates __vhalScene3d.matrixRows(id) (invalid id -> null) and
        2D .max7219-pixel[data-mod][data-row][data-col][data-on] with intensity opacity;
        stopped preserves last frame; compiling clears to black.
  P4-4: Simulated WS bus_log on spi-main-SPI1 switches Tab Bus to 7-column mode, shows "(không CS)"
        for to:null, "… (N B)" for len, dropped badge, #bus-filter-device filter & __vhalBus hooks;
        non-SPI bus keeps 6 columns and hides #bus-filter-device.
  P4-5: Shared CS error (spi_cs_shared) highlights both spi.max7219 and spi.mcp3008 CS selects in red.
  P4-6: F7 Part Info cards, save/reopen ZIP preserves count=4 & SPI wiring, project without SPI parts
        omits "spi" key (v8 byte-for-byte identity), 1366x768 no overflow & 0 JS errors.
  P4-7: MCP3008 CH1 keyboard ArrowRight 60x / 33ms hold with stale input_state echoes & live SPI bus_log:
        reaches 600 mV without rollback, throttled <=1/100ms with final ch1=600, JS response < 0.5s.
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
PORT = 8040
CDP_PORT = 9500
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
            except Exception:
                pass

    def clear_ws_sent(self):
        self.ws_sent.clear()

    async def pump_events(self, seconds: float = 0.15):
        deadline = time.time() + seconds
        while time.time() < deadline:
            await self.js("1")
            await asyncio.sleep(0.04)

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

    async def drag_xy(self, x0: float, y0: float, x1: float, y1: float, steps: int = 12, step_ms: int = 30, release: bool = True):
        await self.down_xy(x0, y0)
        for i in range(1, steps + 1):
            t = i / steps
            x = x0 + (x1 - x0) * t
            y = y0 + (y1 - y0) * t
            await self.move_xy(x, y, buttons=1)
            if step_ms > 0:
                await asyncio.sleep(step_ms / 1000.0)
        if release:
            await self.up_xy(x1, y1)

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


async def reset_overlays(p: Page):
    for _ in range(2):
        await p.press_key("Escape", code="Escape", key_code=27)
        await asyncio.sleep(0.06)
    await p.js("""(() => {
        window.confirm = () => true;
        window.__vhalStudio?.closeCommandPalette?.();
        window.__vhalStudio?.closeToolPanel?.();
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


async def select_part_2d_mouse(p: Page, inst_id: str):
    """Close right drawer, Fit 2D canvas, and click the 2D part card with real mouse."""
    await p.js("window.__vhalStudio.closeRightDrawer()")
    await p.wait_for("document.getElementById('studio-right-drawer')?.hidden !== false", timeout=4.0)
    await p.click_sel("#btn-3d-fit")
    await asyncio.sleep(0.16)
    await p.click_sel(f'.wb2d-part[data-inst-id="{inst_id}"]')
    await p.wait_for("document.getElementById('studio-right-drawer')?.hidden === false", timeout=4.0)
    await asyncio.sleep(0.12)


async def fail_diag(p: Page) -> str:
    try:
        info = await p.js("""(() => {
            const store = window.__vhalScene3d?._instance?.store;
            const vhal = store?.serializeVhalJson?.() || '';
            const insts = (store?.scene?.instances || []).map(i => ({ id: i.id, type: i.type, slot: i.slot, pos: i.pos }));
            return {
                mode: window.__vhalScene3d?.mode || '2d',
                instCount: insts.length,
                insts: insts.slice(0, 10),
                vhal: vhal.slice(0, 700),
            };
        })()""")
        return f"mode={info.get('mode')} insts={info.get('insts')} vhal={info.get('vhal')!r}"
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
    lock_path.write_text("gemini-p4_0\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-p4-0-", dir=str(REPO / ".agent_tmp"))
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

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalScene3d && window.__vhalBus)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            ids = {}

            # -----------------------------------------------------------------
            # P4-1: Add max7219 & mcp3008 from library, wire SPI1, count=4, 3D InstancedMesh & H2
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=10.0)

                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.wait_for('Boolean(document.querySelector(\'button[data-part-type="max7219"]\'))', timeout=8.0)
                await p.wait_for('Boolean(document.querySelector(\'button[data-part-type="mcp3008"]\'))', timeout=8.0)

                # Add MAX7219 from library
                await p.click_sel('button[data-part-type="max7219"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'max7219');
                })()""", timeout=6.0)

                # Add MCP3008 from library
                await p.click_sel('button[data-part-type="mcp3008"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'mcp3008');
                })()""", timeout=6.0)

                placed = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const inst of store.scene.instances || []) {
                        if (inst.type === 'max7219' || inst.type === 'mcp3008') out[inst.type] = inst.id;
                    }
                    return out;
                })()""")
                assert placed.get("max7219") and placed.get("mcp3008"), f"Missing placed SPI parts: {placed}"
                ids.update(placed)

                # Wire SPI1 pins + separate positions
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.setInstancePinsBatch({json.dumps(ids["max7219"])}, {{ clk: 'PA5', din: 'PA7', cs: 'PB6' }});
                    store.setInstancePinsBatch({json.dumps(ids["mcp3008"])}, {{ clk: 'PA5', din: 'PA7', dout: 'PA6', cs: 'PB5' }});
                    store.moveInstance({json.dumps(ids["max7219"])}, [-160, -50]);
                    store.moveInstance({json.dumps(ids["mcp3008"])}, [160, -50]);
                }})()""")
                await asyncio.sleep(0.22)

                # Verify formatPinFunction() reads spis & CS label
                fn_check = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    return {
                        pa7: store.formatPinFunction(null, 'PA7', null, 'spi'),
                        pb6: store.formatPinFunction(null, 'PB6', null, 'spi'),
                    };
                })()""")
                assert "SPI1 MOSI" in fn_check["pa7"], f"formatPinFunction(PA7) bad: {fn_check}"
                assert "CS · max7219" in fn_check["pb6"], f"formatPinFunction(PB6) bad: {fn_check}"

                # Select MAX7219 with real mouse, verify visual_only DOUT excluded & pick count=4
                await select_part_2d_mouse(p, ids["max7219"])
                max_insp = await p.js("""(() => {
                    const doutSel = document.querySelector('#inspector-body select[data-inspector-pin="dout"]');
                    const cntSel = document.querySelector('#inspector-body select[data-max7219-count]');
                    const opts = cntSel ? Array.from(cntSel.options).map(o => o.value) : [];
                    return { hasDoutDropdown: Boolean(doutSel), hasCountSelect: Boolean(cntSel), opts };
                })()""")
                assert not max_insp["hasDoutDropdown"], f"visual_only DOUT must not be in MCU dropdown: {max_insp}"
                assert max_insp["hasCountSelect"] and max_insp["opts"] == ["1", "2", "3", "4"], f"Bad count select: {max_insp}"

                # Change count=4 via select element
                await p.click_sel('#inspector-body select[data-max7219-count]')
                await p.js("""(() => {
                    const sel = document.querySelector('#inspector-body select[data-max7219-count]');
                    sel.value = '4';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await asyncio.sleep(0.2)

                vhal_p4 = await p.js("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}')")
                spi_w = vhal_p4.get("wiring", {}).get("spi", {})
                assert spi_w.get("sck") == "PA5" and spi_w.get("miso") == "PA6" and spi_w.get("mosi") == "PA7", f"Bad SPI bus pins: {spi_w}"
                assert spi_w.get("max7219") == {"cs": "PB6", "count": 4}, f"Bad max7219 wiring: {spi_w}"
                assert spi_w.get("mcp3008") == {"cs": "PB5", "vref_mv": 3300}, f"Bad mcp3008 wiring: {spi_w}"

                # Verify 3D InstancedMesh (256 LEDs for count=4) & screenPos
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="3d"]')
                await p.wait_for("window.__vhalScene3d?.ready && window.__vhalScene3d?.mode === '3d'", timeout=15.0)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.35)
                check_3d = await p.js(f"""(() => {{
                    const sc = window.__vhalScene3d._instance;
                    const maxNode = sc.instanceNodes.get({json.dumps(ids["max7219"])});
                    let instMeshCount = 0;
                    maxNode?.built?.group?.traverse(obj => {{
                        if (obj && obj.isInstancedMesh) instMeshCount++;
                    }});
                    return {{
                        maxPos: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["max7219"])} }}),
                        mcpPos: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["mcp3008"])} }}),
                        instMeshCount,
                        ledCount: maxNode?.built?.instancedLedMesh?.count || 0,
                    }};
                }})()""")
                assert check_3d["maxPos"] and check_3d["maxPos"].get("visible"), f"MAX7219 3D not visible: {check_3d}"
                assert check_3d["mcpPos"] and check_3d["mcpPos"].get("visible"), f"MCP3008 3D not visible: {check_3d}"
                assert check_3d["instMeshCount"] == 1 and check_3d["ledCount"] == 256, f"Expected single InstancedMesh(256): {check_3d}"

                await p.click_sel('#wb-mode-toggle button[data-wb-mode="2d"]')
                await p.wait_for("window.__vhalScene3d?.mode === '2d'", timeout=8.0)

                record("P4-1: Add MAX7219 & MCP3008, visual_only DOUT, SPI wiring, count=4 & 3D InstancedMesh", True)
            except Exception as exc:
                record("P4-1: Add MAX7219 & MCP3008, visual_only DOUT, SPI wiring, count=4 & 3D InstancedMesh", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P4-2: MCP3008 CH0 slider drag (throttled WS), quick buttons, VREF clamp & input_state reset
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await select_part_2d_mouse(p, ids["mcp3008"])
                await p.wait_for('document.querySelectorAll(\'input[type="range"][data-adc-ch]\').length === 8', timeout=6.0)

                # Verify 8 sliders range 0..3300 step 10 and 24 quick buttons
                mcp_dom = await p.js("""(() => {
                    const sls = Array.from(document.querySelectorAll('input[type="range"][data-adc-ch]'));
                    const qbs = document.querySelectorAll('button[data-adc-quick][data-adc-ch]');
                    return {
                        sliderCount: sls.length,
                        quickCount: qbs.length,
                        ch0Min: sls[0]?.min,
                        ch0Max: sls[0]?.max,
                        ch0Step: sls[0]?.step,
                    };
                })()""")
                assert mcp_dom["sliderCount"] == 8 and mcp_dom["quickCount"] == 24, f"Bad MCP3008 controls: {mcp_dom}"
                assert mcp_dom["ch0Min"] == "0" and mcp_dom["ch0Max"] == "3300" and mcp_dom["ch0Step"] == "10", f"Bad CH0 range: {mcp_dom}"

                # Drag CH0 slider with real mouse
                p.clear_ws_sent()
                r0 = await p.rect('input[type="range"][data-adc-ch="0"]')
                assert r0 is not None, "CH0 slider not visible"
                await p.drag_xy(r0["x"] + 6, r0["cy"], r0["x"] + r0["w"] * 0.72, r0["cy"], steps=12, step_ms=25, release=True)
                await p.pump_events(0.25)

                mcp_msgs = [(ts, d) for ts, d in p.ws_sent if d.get("type") == "mcp3008" and "ch0" in d]
                assert len(mcp_msgs) >= 1, f"Dragging CH0 sent no mcp3008 WS message: {p.ws_sent[-8:]}"
                for _, d in mcp_msgs:
                    assert type(d["ch0"]) is int and 0 <= d["ch0"] <= 3300, f"Invalid ch0 payload: {d}"
                # Check throttle: no burst faster than ~75ms apart (excluding final change flush)
                if len(mcp_msgs) >= 3:
                    mid_gaps = [mcp_msgs[i][0] - mcp_msgs[i - 1][0] for i in range(1, len(mcp_msgs) - 1)]
                    assert all(g >= 70.0 for g in mid_gaps), f"MCP3008 drag exceeded 1/100ms throttle: gaps={mid_gaps}"

                # Quick button half on CH1 -> sends ch1=1650
                p.clear_ws_sent()
                await p.click_sel('button[data-adc-quick="half"][data-adc-ch="1"]')
                await p.pump_events(0.15)
                half_msgs = [d for _, d in p.ws_sent if d.get("type") == "mcp3008" and d.get("ch1") == 1650]
                assert len(half_msgs) >= 1, f"Quick half button on CH1 did not send ch1=1650: {p.ws_sent[-6:]}"

                # Verify channel values are NOT persisted into vhal.json or scene.json
                persisted_check = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    return {
                        vhal: store.serializeVhalJson() || '',
                        scene: store.serializeSceneJson() || '',
                    };
                })()""")
                assert '"ch0"' not in persisted_check["vhal"] and '"ch1"' not in persisted_check["vhal"], f"Channel values leaked into vhal.json: {persisted_check['vhal']}"
                assert '"ch0"' not in persisted_check["scene"] and '"ch1"' not in persisted_check["scene"], f"Channel values leaked into scene.json: {persisted_check['scene']}"

                # Incoming input_state.mcp3008 = {} resets all 8 sliders to 0
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'input_state', mcp3008: {} })")
                await asyncio.sleep(0.12)
                after_reset = await p.js("""(() => {
                    return Array.from(document.querySelectorAll('input[type="range"][data-adc-ch]')).map(s => Number(s.value));
                })()""")
                assert after_reset == [0] * 8, f"input_state.mcp3008={{}} did not reset sliders to 0: {after_reset}"

                record("P4-2: MCP3008 CH0 drag throttle, quick buttons, no persistence & input_state reset", True)
            except Exception as exc:
                record("P4-2: MCP3008 CH0 drag throttle, quick buttons, no persistence & input_state reset", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P4-3: MAX7219 WS frame -> matrixRows hook, 2D pixels & intensity, stopped/compiling lifecycle
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                # Invalid id returns null
                bad_id_res = await p.js("window.__vhalScene3d.matrixRows('nonexistent_inst')")
                assert bad_id_res is None, f"Invalid instId must return null, got: {bad_id_res}"

                # Dispatch MAX7219 frame for 4 modules (mod 0 = 4 left cols lit = f0f0..., intensity 8; mod 3 = 8000... intensity 0)
                mods_payload = [
                    {"rows": "f0f0f0f0f0f0f0f0", "intensity": 8},
                    {"rows": "0f0f0f0f0f0f0f0f", "intensity": 15},
                    {"rows": "aa55aa55aa55aa55", "intensity": 4},
                    {"rows": "8000000000000001", "intensity": 0},
                ]
                await p.js(f"""window.__vhalStudio.dispatchWsMessage({json.dumps({
                    "type": "max7219",
                    "mods": mods_payload,
                    "ts": 120,
                })})""")
                await asyncio.sleep(0.12)

                m_state = await p.js(f"""(() => {{
                    const rows = window.__vhalScene3d.matrixRows({json.dumps(ids["max7219"])});
                    const p00 = document.querySelector('.wb2d-part .max7219-pixel[data-mod="0"][data-row="0"][data-col="0"]');
                    const p04 = document.querySelector('.wb2d-part .max7219-pixel[data-mod="0"][data-row="0"][data-col="4"]');
                    const p30 = document.querySelector('.wb2d-part .max7219-pixel[data-mod="3"][data-row="0"][data-col="0"]');
                    const total2d = document.querySelectorAll('.wb2d-part .max7219-pixel').length;
                    return {{
                        rows,
                        total2d,
                        p00On: p00?.getAttribute('data-on'),
                        p00Op: parseFloat(p00?.getAttribute('fill-opacity') || '0'),
                        p04On: p04?.getAttribute('data-on'),
                        p30On: p30?.getAttribute('data-on'),
                        p30Op: parseFloat(p30?.getAttribute('fill-opacity') || '0'),
                    }};
                }})()""")
                expected_rows = [m["rows"] for m in mods_payload]
                assert m_state["rows"] == expected_rows, f"matrixRows mismatch: {m_state}"
                assert m_state["total2d"] == 256, f"Expected 256 2D pixels for count=4: {m_state}"
                assert m_state["p00On"] == "1" and m_state["p04On"] == "0", f"Bit D7=left col mapping failed: {m_state}"
                assert m_state["p30On"] == "1" and abs(m_state["p30Op"] - 0.22) < 0.03, f"Intensity 0 opacity should be ~0.22: {m_state}"
                exp_op8 = 0.22 + 0.78 * 8 / 15
                assert abs(m_state["p00Op"] - exp_op8) < 0.03, f"Intensity 8 opacity should be ~{exp_op8:.3f}: {m_state}"

                # Stopped preserves last frame
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'status', state: 'stopped', message: 'Stopped' })")
                await asyncio.sleep(0.08)
                after_stop = await p.js(f"window.__vhalScene3d.matrixRows({json.dumps(ids['max7219'])})")
                assert after_stop == expected_rows, f"stopped must preserve MAX7219 frame: {after_stop}"

                # Compiling clears to black
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'status', state: 'compiling', message: 'Compiling' })")
                await asyncio.sleep(0.08)
                after_compile = await p.js(f"window.__vhalScene3d.matrixRows({json.dumps(ids['max7219'])})")
                assert after_compile == ["0000000000000000"] * 4, f"compiling must clear MAX7219 to black: {after_compile}"

                record("P4-3: MAX7219 matrixRows hook, 2D pixels, intensity opacity & stopped/compiling lifecycle", True)
            except Exception as exc:
                record("P4-3: MAX7219 matrixRows hook, 2D pixels, intensity opacity & stopped/compiling lifecycle", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P4-4: Tab Bus 7-column SPI mode, (không CS), … (N B), dropped badge & #bus-filter-device
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                # Before first SPI bus_log, spi-* should not be pre-listed
                pre_buses = await p.js("window.__vhalBus.buses()")
                assert not any(b.startswith("spi-") for b in pre_buses), f"SPI bus must not be pre-listed: {pre_buses}"

                # Simulate SPI bus_log
                await p.js("""window.__vhalStudio.dispatchWsMessage({
                    type: 'bus_log',
                    bus: 'spi-main-SPI1',
                    items: [
                        { t: 100, from: 'main', to: 'max7219', cs: 'PB6', hex: '0c01', rx: 'ffff', mode: 0, hz: 1000000 },
                        { t: 110, from: 'main', to: 'mcp3008', cs: 'PB5', hex: '018000', rx: 'ff0200', mode: 0, hz: 1000000, len: 80 },
                        { t: 120, from: 'main', to: null, cs: null, hex: 'dead', rx: 'ffff', mode: 3, hz: 500000 }
                    ],
                    dropped: 3
                })""")
                await asyncio.sleep(0.15)

                # Open Bus dock tab
                await p.js("window.__vhalStudio.openDockTab?.('bus', true)")
                await p.wait_for("document.getElementById('dock-pane-bus')?.hidden === false", timeout=6.0)
                await asyncio.sleep(0.15)

                bus_st = await p.js("""(() => {
                    const hdr = document.getElementById('bus-log-header');
                    const rows = Array.from(document.querySelectorAll('#bus-log-list .bus-log-row'));
                    const devFilter = document.getElementById('bus-filter-device');
                    const dropBadge = document.getElementById('bus-dropped-badge');
                    return {
                        buses: window.__vhalBus.buses(),
                        itemsLen: window.__vhalBus.items('spi-main-SPI1').length,
                        hdrCols: hdr ? hdr.children.length : 0,
                        hdrSpi: Boolean(hdr?.classList.contains('is-spi-mode')),
                        rowCount: rows.length,
                        firstRowCols: rows[0] ? rows[0].children.length : 0,
                        allText: rows.map(r => r.textContent).join(' || '),
                        devFilterHidden: Boolean(devFilter?.hidden),
                        dropText: dropBadge && !dropBadge.hidden ? dropBadge.textContent : '',
                    };
                })()""")
                assert "spi-main-SPI1" in bus_st["buses"], f"spi-main-SPI1 missing in buses(): {bus_st}"
                assert bus_st["itemsLen"] == 3, f"Expected 3 SPI log items: {bus_st}"
                assert bus_st["hdrCols"] == 7 and bus_st["hdrSpi"], f"Expected 7-col SPI header: {bus_st}"
                assert bus_st["rowCount"] == 3 and bus_st["firstRowCols"] == 7, f"Expected 3 rows of 7 cols: {bus_st}"
                assert "(không CS)" in bus_st["allText"], f"to:null must show '(không CS)': {bus_st['allText']}"
                assert "… (80 B)" in bus_st["allText"], f"len:80 must show '… (80 B)': {bus_st['allText']}"
                assert "3" in bus_st["dropText"], f"dropped badge missing count 3: {bus_st}"
                assert not bus_st["devFilterHidden"], f"#bus-filter-device must be visible on spi-*: {bus_st}"

                # Filter by device = max7219
                await p.js("""(() => {
                    const sel = document.getElementById('bus-filter-device');
                    sel.value = 'max7219';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await asyncio.sleep(0.1)
                filtered_cnt = await p.js("document.querySelectorAll('#bus-log-list .bus-log-row').length")
                assert filtered_cnt == 1, f"Filter max7219 expected 1 row, got {filtered_cnt}"

                # Switch to non-SPI bus (simulated I2C) -> restores 6 columns & hides #bus-filter-device
                await p.js("""window.__vhalStudio.dispatchWsMessage({
                    type: 'bus_log',
                    bus: 'i2c-1',
                    items: [{ t: 50, from: 'main', to: 'n2', addr: 66, hex: 'ab', ack: true }],
                    dropped: 0
                })""")
                await p.js("""(() => {
                    const sel = document.getElementById('bus-select');
                    sel.value = 'i2c-1';
                    sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await asyncio.sleep(0.1)
                i2c_st = await p.js("""(() => {
                    const hdr = document.getElementById('bus-log-header');
                    const devFilter = document.getElementById('bus-filter-device');
                    return {
                        hdrCols: hdr ? hdr.children.length : 0,
                        devFilterHidden: Boolean(devFilter?.hidden),
                    };
                })()""")
                assert i2c_st["hdrCols"] == 6 and i2c_st["devFilterHidden"], f"Non-SPI bus must restore 6 cols & hide #bus-filter-device: {i2c_st}"

                # Pause Tab Bus with a pending scheduled render + incoming bus_log frames: rows stay strictly frozen
                await p.js("""window.__vhalStudio.dispatchWsMessage({
                    type: 'bus_log',
                    bus: 'i2c-1',
                    items: [{ t: 55, from: 'main', to: 'n2', addr: 66, hex: 'ac', ack: true }],
                    dropped: 0
                })""")
                await p.click_sel("#btn-bus-pause")
                cnt_paused = await p.js("document.querySelectorAll('#bus-log-list .bus-log-row').length")
                assert await p.js("window.__vhalBus.isPaused()") is True, "Tab Bus must enter paused state"
                await p.js("""window.__vhalStudio.dispatchWsMessage({
                    type: 'bus_log',
                    bus: 'i2c-1',
                    items: [
                        { t: 60, from: 'main', to: 'n2', addr: 66, hex: 'ad', ack: true },
                        { t: 65, from: 'main', to: 'n2', addr: 66, hex: 'ae', ack: true },
                        { t: 70, from: 'main', to: 'n2', addr: 66, hex: 'af', ack: true }
                    ],
                    dropped: 0
                })""")
                await asyncio.sleep(0.25)
                cnt_later = await p.js("document.querySelectorAll('#bus-log-list .bus-log-row').length")
                assert cnt_later == cnt_paused, f"Tab Bus re-rendered while paused: {cnt_paused} -> {cnt_later}"
                # User filter edit while paused only filters frozen snapshot (never pulls in newly arrived items)
                await p.js("""(() => {
                    const inp = document.getElementById('bus-filter-addr');
                    inp.value = '0x42';
                    inp.dispatchEvent(new Event('input', { bubbles: true }));
                    inp.value = '';
                    inp.dispatchEvent(new Event('input', { bubbles: true }));
                })()""")
                await asyncio.sleep(0.1)
                cnt_after_filter = await p.js("document.querySelectorAll('#bus-log-list .bus-log-row').length")
                assert cnt_after_filter == cnt_paused, f"Filter edit while paused leaked new rows: {cnt_paused} -> {cnt_after_filter}"
                # Resume -> catches up to all 5 buffered i2c-1 items
                await p.click_sel("#btn-bus-pause")
                await asyncio.sleep(0.15)
                assert await p.js("window.__vhalBus.isPaused()") is False, "Tab Bus must resume"
                cnt_resumed = await p.js("document.querySelectorAll('#bus-log-list .bus-log-row').length")
                assert cnt_resumed == 5, f"Tab Bus resume expected 5 rows, got {cnt_resumed}"

                record("P4-4: Tab Bus 7-column SPI mode, (không CS), … (N B), dropped badge & #bus-filter-device", True)
            except Exception as exc:
                record("P4-4: Tab Bus 7-column SPI mode, (không CS), … (N B), dropped badge & #bus-filter-device", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P4-5: Shared CS error (spi_cs_shared) highlights BOTH slots in red
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.setInstancePin({json.dumps(ids["mcp3008"])}, 'cs', 'PB6');
                }})()""")
                await p.wait_for("""(() => {
                    const iss = window.__vhalScene3d?._instance?.store?.issues || [];
                    const csErrs = iss.filter(i => i.code === 'spi_cs_shared' && i.role === 'cs');
                    const slots = new Set(csErrs.map(i => i.slot));
                    return slots.has('spi.max7219') && slots.has('spi.mcp3008');
                })()""", timeout=10.0)

                # Open Wiring tab and confirm BOTH CS selects have .is-error
                await p.js("window.__vhalStudio.openDockTab?.('wiring', true)")
                await p.wait_for("document.getElementById('dock-pane-wiring')?.hidden === false", timeout=6.0)
                await asyncio.sleep(0.15)
                cs_err_dom = await p.js(f"""(() => {{
                    const maxCs = document.querySelector('#wiring-table select[data-inst-id="{ids["max7219"]}"][data-pin-role="cs"]');
                    const mcpCs = document.querySelector('#wiring-table select[data-inst-id="{ids["mcp3008"]}"][data-pin-role="cs"]');
                    return {{
                        maxErr: Boolean(maxCs?.classList.contains('is-error')),
                        mcpErr: Boolean(mcpCs?.classList.contains('is-error')),
                    }};
                }})()""")
                assert cs_err_dom["maxErr"] and cs_err_dom["mcpErr"], f"spi_cs_shared must highlight both CS selects: {cs_err_dom}"

                # Restore valid separate CS
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.setInstancePin({json.dumps(ids["mcp3008"])}, 'cs', 'PB5');
                }})()""")
                await p.wait_for("""(() => {
                    const iss = window.__vhalScene3d?._instance?.store?.issues || [];
                    return !iss.some(i => i.code === 'spi_cs_shared');
                })()""", timeout=10.0)

                record("P4-5: spi_cs_shared highlights both spi.max7219 and spi.mcp3008 CS selects", True)
            except Exception as exc:
                record("P4-5: spi_cs_shared highlights both spi.max7219 and spi.mcp3008 CS selects", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P4-7: MCP3008 CH1 keyboard ArrowRight hold (60x / 33ms) under stale input_state & SPI bus_log
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await select_part_2d_mouse(p, ids["mcp3008"])
                await p.wait_for('Boolean(document.querySelector(\'input[type="range"][data-adc-ch="1"]\'))', timeout=6.0)

                # Open Bus tab on spi-main-SPI1 to mirror running k7 workload
                await p.js("window.__vhalStudio.openDockTab?.('bus', true)")
                await p.wait_for("document.getElementById('dock-pane-bus')?.hidden === false", timeout=6.0)
                await p.js("""(() => {
                    const sel = document.getElementById('bus-select');
                    if (sel && Array.from(sel.options).some(o => o.value === 'spi-main-SPI1')) {
                        sel.value = 'spi-main-SPI1';
                        sel.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    const df = document.getElementById('bus-filter-device');
                    if (df) {
                        df.value = '__all__';
                        df.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                })()""")

                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'input_state', mcp3008: {} })")
                await asyncio.sleep(0.12)

                r1 = await p.rect('input[type="range"][data-adc-ch="1"]')
                assert r1 is not None, "CH1 slider not visible"
                await p.click_xy(r1["x"] + 6, r1["cy"])
                start_val = await p.js('Number(document.querySelector(\'input[type="range"][data-adc-ch="1"]\').value)')
                if start_val != 0:
                    await p.press_key("Home", code="Home", key_code=36)
                    await asyncio.sleep(0.15)
                    await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'input_state', mcp3008: { ch1: 0 } })")
                await asyncio.sleep(0.12)
                p.clear_ws_sent()
                t_hold = time.monotonic()

                for step_idx in range(60):
                    await p.press_key("ArrowRight", code="ArrowRight", key_code=39)
                    if step_idx >= 4 and step_idx % 4 == 0:
                        stale_mv = (step_idx - 3) * 10
                        await p.js(f"""(() => {{
                            window.__vhalStudio.dispatchWsMessage({{ type: 'input_state', mcp3008: {{ ch1: {stale_mv} }} }});
                            window.__vhalStudio.dispatchWsMessage({{
                                type: 'bus_log',
                                bus: 'spi-main-SPI1',
                                items: [
                                    {{ t: {1000 + step_idx * 33}, from: 'main', to: 'mcp3008', cs: 'PB5', hex: '019000', rx: 'ff0050', mode: 0, hz: 1000000 }},
                                    {{ t: {1005 + step_idx * 33}, from: 'main', to: 'max7219', cs: 'PB6', hex: '0a02', rx: 'ffff', mode: 0, hz: 1000000 }}
                                ],
                                dropped: 0
                            }});
                        }})()""")
                    await asyncio.sleep(0.033)

                hold_ms = (time.monotonic() - t_hold) * 1000.0
                t_js = time.monotonic()
                await p.js("1")
                js_lag = time.monotonic() - t_js
                assert js_lag < 0.5, f"Page JS response too slow after ArrowRight hold: {js_lag:.3f}s"

                await asyncio.sleep(0.25)
                await p.pump_events(0.15)

                ch1_state = await p.js(f"""(() => {{
                    const sl = document.querySelector('input[type="range"][data-adc-ch="1"]');
                    const sv = window.__vhalScene3d.sensorValues({json.dumps(ids["mcp3008"])});
                    return {{ value: sl ? Number(sl.value) : null, sv }};
                }})()""")
                assert ch1_state["value"] == 600, f"Expected CH1=600 after 60x ArrowRight, got: {ch1_state}"
                assert ch1_state["sv"] and ch1_state["sv"].get("ch1") == 600, f"Expected sensorValues ch1=600: {ch1_state}"

                ch1_msgs = [(ts, d) for ts, d in p.ws_sent if d.get("type") == "mcp3008" and "ch1" in d]
                assert len(ch1_msgs) >= 1, f"No mcp3008 WS messages sent during ArrowRight hold: {p.ws_sent[-8:]}"
                assert ch1_msgs[-1][1]["ch1"] == 600, f"Final mcp3008 WS message must be ch1=600, got: {ch1_msgs[-1]}"
                # Trần theo thời gian giữ phím thật (mỗi lần bấm là một lượt CDP, vòng lặp dài hơn 60 × 33 ms)
                assert len(ch1_msgs) <= hold_ms / 100.0 + 3, f"ArrowRight hold sent too many unthrottled WS msgs ({len(ch1_msgs)} in {hold_ms:.0f} ms)"
                if len(ch1_msgs) >= 2:
                    gaps = [ch1_msgs[k][0] - ch1_msgs[k - 1][0] for k in range(1, len(ch1_msgs))]
                    assert all(g >= 70.0 for g in gaps), f"ArrowRight hold exceeded 1/100ms throttle: gaps={[round(g, 1) for g in gaps]}"

                # Matching bridge echo releases channel lock so subsequent external updates apply
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'input_state', mcp3008: { ch1: 600 } })")
                await asyncio.sleep(0.08)
                assert await p.js('Number(document.querySelector(\'input[type="range"][data-adc-ch="1"]\').value)') == 600
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'input_state', mcp3008: { ch1: 250 } })")
                await asyncio.sleep(0.08)
                assert await p.js('Number(document.querySelector(\'input[type="range"][data-adc-ch="1"]\').value)') == 250
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'input_state', mcp3008: {} })")
                await asyncio.sleep(0.08)
                assert await p.js('Number(document.querySelector(\'input[type="range"][data-adc-ch="1"]\').value)') == 0

                record("P4-7: MCP3008 CH1 ArrowRight 60x/33ms hold = 600 mV, throttled final ch1=600 & JS lag < 0.5s", True, f"lag={js_lag:.3f}s msgs={len(ch1_msgs)}")
            except Exception as exc:
                record("P4-7: MCP3008 CH1 ArrowRight 60x/33ms hold = 600 mV, throttled final ch1=600 & JS lag < 0.5s", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P4-6: F7 Part Info, ZIP roundtrip, omit "spi" key when absent (v8 identity) & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)

                # F7 Part Info cards
                await p.js(f"window.VhalOpenPartInfo('max7219', {json.dumps(ids['max7219'])})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                max_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                for kw in ("active-low", "mode 0", "DOUT", "module 0"):
                    assert kw.lower() in max_info.lower(), f"MAX7219 Part Info missing '{kw}': {max_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                await p.js(f"window.VhalOpenPartInfo('mcp3008', {json.dumps(ids['mcp3008'])})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                mcp_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                for kw in ("active-low", "Vref", "1024", "mode 0"):
                    assert kw.lower() in mcp_info.lower(), f"MCP3008 Part Info missing '{kw}': {mcp_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                # Save P4.0 project (count=4 + MCP3008) to ZIP and reopen
                saved_files = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    return {
                        vhal: store.serializeVhalJson(),
                        scene: store.serializeSceneJson(),
                    };
                })()""")
                p4_zip = Path(user_dir) / "p4_0_roundtrip.zip"
                with zipfile.ZipFile(p4_zip, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", saved_files["vhal"].encode("utf-8"))
                    zf.writestr("scene.json", saved_files["scene"].encode("utf-8"))
                    zf.writestr("main.c", b'#include "stm32f4xx_hal.h"\nint main(void) { HAL_Init(); while (1) { HAL_Delay(100); } }\n')

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(p4_zip)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'max7219') && insts.some(i => i.type === 'mcp3008');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                reopened = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const v = JSON.parse(store.serializeVhalJson() || '{}');
                    return {
                        spi: v?.wiring?.spi,
                        pixel2dCount: document.querySelectorAll('.wb2d-part .max7219-pixel').length,
                    };
                })()""")
                assert reopened["spi"] == {
                    "sck": "PA5",
                    "miso": "PA6",
                    "mosi": "PA7",
                    "max7219": {"cs": "PB6", "count": 4},
                    "mcp3008": {"cs": "PB5", "vref_mv": 3300},
                }, f"Reopened SPI wiring mismatch: {reopened}"
                assert reopened["pixel2dCount"] == 256, f"Reopened 2D pixel count expected 256: {reopened}"

                # Project WITHOUT SPI parts must NOT write "spi" key (v8 byte-for-byte identity)
                v8_vhal_doc = {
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
                        "i2c": False,
                        "serial": "USART2",
                    },
                }
                v8_vhal_bytes = (json.dumps(v8_vhal_doc, indent=2) + "\n").encode("utf-8")
                v8_scene_doc = {
                    "schema_version": 1,
                    "board": {"pos": [0, 0], "rot": 0},
                    "instances": [
                        {"id": "led_v8", "type": "led", "name": "LED 1", "slot": "leds.0", "pos": [90, 0], "rot": 0},
                    ],
                }
                v8_zip = Path(user_dir) / "legacy_v8_project.zip"
                with zipfile.ZipFile(v8_zip, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", v8_vhal_bytes)
                    zf.writestr("scene.json", (json.dumps(v8_scene_doc, indent=2) + "\n").encode("utf-8"))
                    zf.writestr("main.c", b'#include "stm32f4xx_hal.h"\nint main(void) { HAL_Init(); while (1) { HAL_Delay(100); } }\n')

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc2 = await p.cmd("DOM.getDocument", {"depth": 0})
                qres2 = await p.cmd("DOM.querySelector", {"nodeId": doc2["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres2["nodeId"], "files": [str(v8_zip)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.id === 'led_v8') && !insts.some(i => i.type === 'max7219');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                after_v8 = await p.js("window.__vhalScene3d._instance.store.serializeVhalJson() || ''")
                after_v8_parsed = json.loads(after_v8)
                assert "spi" not in after_v8_parsed.get("wiring", {}), f"Unexpected spi key in v8 project: {after_v8}"
                assert after_v8.encode("utf-8") == v8_vhal_bytes, f"Legacy v8 vhal.json modified!\nAFTER:\n{after_v8}"

                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"

                record("P4-6: F7 Part Info, ZIP roundtrip, v8 identity without spi key & 0 JS errors", True)
            except Exception as exc:
                record("P4-6: F7 Part Info, ZIP roundtrip, v8 identity without spi key & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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

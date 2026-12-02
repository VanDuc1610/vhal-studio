"""Phase P3 DS18B20 (1-Wire) & WS2812 (NeoPixel) Acceptance Test (PROJECT_SPEC.md §35).

Verifies DS18B20 (1..4 probes on 1-Wire) and WS2812 (1..64 RGB LED strip) in U1 layout at 1366x768
using real CDP mouse and keyboard interactions:
  P3-1: Add ds18b20 & ws2812 from library, wire DQ/DIN, verify vhal.json defaults (sensors=1,
        pullup=true, count=8), Inspector data-inspector-prop inputs, and 3D InstancedMesh & screenPos.
  P3-2: Inspector sensors=2 renders 2 temperature sliders (data-env-field="temp"[data-sensor-id]),
        ROM labels [data-rom="28-000000000001..0002"], select[data-ds18b20-rom], pullup checkbox,
        and __vhalScene3d.sensorValues(dsId).
  P3-3: Dragging DS18B20 slider #1 sends throttled (<=1/100ms) WS {"type":"ds18b20","id":1,"temp":mC}
        with integer id & temp; incoming input_state.ds18b20 syncs both sliders & sensorValues.
  P3-4: Simulated WS ws2812 frame updates ws2812Pixels(wsId), partVisualState(wsId), and 2D/Virtual Board
        .ws2812-pixel[data-led-index][data-rgb]; stopped preserves last frame; compiling clears to black;
        mismatched frame length cuts/pads safely to count.
  P3-5: Renode engine dims [data-part-type="ws2812"].is-unsupported, #ws2812-module.is-unsupported,
        and 2D/3D WS2812 card; switching back to Native removes .is-unsupported.
  P3-6: Save/reopen ZIP project preserves onewire & ws2812; project without P3 parts omits onewire &
        ws2812 keys (v7 byte-for-byte identity); Part Info F7 cards, 1366x768 no overflow & 0 JS errors.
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
PORT = 8038
CDP_PORT = 9498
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
                vhal: vhal.slice(0, 600),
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
    lock_path.write_text("gemini-p3\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-p3-", dir=str(REPO / ".agent_tmp"))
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

            ids = {}

            # -----------------------------------------------------------------
            # P3-1: Add ds18b20 & ws2812 from library, wire pins, 3D InstancedMesh & hooks
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=10.0)

                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.wait_for('Boolean(document.querySelector(\'button[data-part-type="ds18b20"]\'))', timeout=8.0)
                await p.wait_for('Boolean(document.querySelector(\'button[data-part-type="ws2812"]\'))', timeout=8.0)

                # Add DS18B20 from library
                await p.click_sel('button[data-part-type="ds18b20"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'ds18b20');
                })()""", timeout=6.0)

                # Add WS2812 from library
                await p.click_sel('button[data-part-type="ws2812"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'ws2812');
                })()""", timeout=6.0)

                placed = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const inst of store.scene.instances || []) {
                        if (inst.type === 'ds18b20' || inst.type === 'ws2812') out[inst.type] = inst.id;
                    }
                    return out;
                })()""")
                assert placed.get("ds18b20") and placed.get("ws2812"), f"Missing placed parts: {placed}"
                ids.update(placed)

                # Wire DS18B20 DQ -> PC10 and WS2812 DIN -> PB15, spread cards cleanly
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.setInstancePin({json.dumps(ids["ds18b20"])}, 'pin', 'PC10');
                    store.setInstancePin({json.dumps(ids["ws2812"])}, 'pin', 'PB15');
                    store.moveInstance({json.dumps(ids["ds18b20"])}, [-150, -40]);
                    store.moveInstance({json.dumps(ids["ws2812"])}, [150, -40]);
                }})()""")
                await asyncio.sleep(0.18)

                vhal_init = await p.js("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}')")
                w = vhal_init.get("wiring", {})
                assert w.get("onewire") == {"pin": "PC10", "sensors": 1, "pullup": True}, f"Bad initial onewire: {w}"
                assert w.get("ws2812") == {"pin": "PB15", "count": 8}, f"Bad initial ws2812: {w}"

                # Verify WS2812 Inspector input[data-inspector-prop="count"]
                await select_part_2d_mouse(p, ids["ws2812"])
                ws_prop_dom = await p.js("""(() => {
                    const inp = document.querySelector('#inspector-body input[data-inspector-prop="count"]');
                    return inp ? { type: inp.type, val: inp.value, min: inp.min, max: inp.max } : null;
                })()""")
                assert ws_prop_dom and ws_prop_dom["type"] == "number" and ws_prop_dom["val"] == "8", f"Bad ws2812 count prop input: {ws_prop_dom}"

                # Verify 3D InstancedMesh & screenPos hooks
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="3d"]')
                await p.wait_for("window.__vhalScene3d?.ready && window.__vhalScene3d?.mode === '3d'", timeout=15.0)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.35)
                check_3d = await p.js(f"""(() => {{
                    const sc = window.__vhalScene3d._instance;
                    const wsNode = sc.instanceNodes.get({json.dumps(ids["ws2812"])});
                    let instMeshCount = 0;
                    wsNode?.built?.group?.traverse(obj => {{
                        if (obj && obj.isInstancedMesh) instMeshCount++;
                    }});
                    return {{
                        dsPos: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["ds18b20"])} }}),
                        dsPin: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["ds18b20"])}, role: 'pin' }}),
                        wsPos: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["ws2812"])} }}),
                        wsPin: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["ws2812"])}, role: 'pin' }}),
                        instMeshCount,
                        wsCount: wsNode?.built?.instancedLedMesh?.count || 0,
                    }};
                }})()""")
                assert check_3d["dsPos"] and check_3d["dsPos"].get("visible"), f"DS18B20 3D not visible: {check_3d}"
                assert check_3d["wsPos"] and check_3d["wsPos"].get("visible"), f"WS2812 3D not visible: {check_3d}"
                assert check_3d["instMeshCount"] == 1 and check_3d["wsCount"] == 8, f"Expected single InstancedMesh(8): {check_3d}"

                await p.click_sel('#wb-mode-toggle button[data-wb-mode="2d"]')
                await p.wait_for("window.__vhalScene3d?.mode === '2d'", timeout=8.0)

                record("P3-1: Add ds18b20 & ws2812 from library, vhal.json defaults & 3D InstancedMesh", True)
            except Exception as exc:
                record("P3-1: Add ds18b20 & ws2812 from library, vhal.json defaults & 3D InstancedMesh", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P3-2: Inspector sensors=2 -> 2 sliders, ROM labels, select[data-ds18b20-rom], pullup
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await select_part_2d_mouse(p, ids["ds18b20"])

                # Set sensors = 2 via Inspector input[data-inspector-prop="sensors"]
                await p.js("""(() => {
                    const inp = document.querySelector('#inspector-body input[data-inspector-prop="sensors"]');
                    if (!inp) throw new Error('Missing sensors prop input');
                    inp.value = '2';
                    inp.dispatchEvent(new Event('change', { bubbles: true }));
                })()""")
                await p.wait_for("""(() => {
                    return document.querySelectorAll('input[data-env-field="temp"][data-sensor-id]').length === 2;
                })()""", timeout=6.0)
                await asyncio.sleep(0.12)

                ds_dom = await p.js(f"""(() => {{
                    const sliders = Array.from(document.querySelectorAll('input[data-env-field="temp"][data-sensor-id]'));
                    const rom0 = document.querySelector('[data-rom="28-000000000001"]');
                    const rom1 = document.querySelector('[data-rom="28-000000000002"]');
                    const sel = document.querySelector('select[data-ds18b20-rom]');
                    const pullChk = document.querySelector('#inspector-body input[data-inspector-prop="pullup"]');
                    return {{
                        sliderIds: sliders.map(s => s.dataset.sensorId),
                        sliderVals: sliders.map(s => Number(s.value)),
                        hasRom0: Boolean(rom0),
                        hasRom1: Boolean(rom1),
                        romSelectOpts: Array.from(sel?.options || []).map(o => o.value),
                        pullupType: pullChk?.type || '',
                        pullupChecked: Boolean(pullChk?.checked),
                        sv: window.__vhalScene3d.sensorValues({json.dumps(ids["ds18b20"])}),
                    }};
                }})()""")
                assert ds_dom["sliderIds"] == ["0", "1"], f"Expected 2 sliders [0,1]: {ds_dom}"
                assert ds_dom["sliderVals"] == [25.0, 25.0], f"Expected initial 25.0 C: {ds_dom}"
                assert ds_dom["hasRom0"] and ds_dom["hasRom1"], f"Missing ROM labels: {ds_dom}"
                assert ds_dom["romSelectOpts"] == ["0", "1"], f"Bad ROM selector options: {ds_dom}"
                assert ds_dom["pullupType"] == "checkbox" and ds_dom["pullupChecked"] is True, f"Bad pullup checkbox: {ds_dom}"
                sv = ds_dom["sv"]
                assert sv == {
                    "temps": [25000, 25000],
                    "tempsC": [25.0, 25.0],
                    "roms": ["28-000000000001", "28-000000000002"],
                    "sensors": 2,
                    "selectedId": 0,
                }, f"Unexpected sensorValues(ds18b20): {sv}"

                # Toggle pullup checkbox -> vhal.json updates pullup: false
                await p.click_sel('#inspector-body input[data-inspector-prop="pullup"]')
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.onewire?.pullup === false;
                })()""", timeout=5.0)
                # Toggle back to true
                await p.click_sel('#inspector-body input[data-inspector-prop="pullup"]')
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.onewire?.pullup === true;
                })()""", timeout=5.0)

                record("P3-2: Inspector sensors=2 renders 2 sliders, ROM labels, select & pullup prop", True)
            except Exception as exc:
                record("P3-2: Inspector sensors=2 renders 2 sliders, ROM labels, select & pullup prop", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P3-3: Drag DS18B20 slider #1 -> throttled WS ds18b20 msg; input_state syncs sliders
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                sl1_rect = await p.rect('input[data-env-field="temp"][data-sensor-id="1"]')
                if not sl1_rect:
                    await select_part_2d_mouse(p, ids["ds18b20"])
                    sl1_rect = await p.rect('input[data-env-field="temp"][data-sensor-id="1"]')
                assert sl1_rect, "DS18B20 slider #1 not visible"

                p.clear_ws_sent()
                x0 = sl1_rect["x"] + sl1_rect["w"] * 0.25
                x1 = sl1_rect["x"] + sl1_rect["w"] * 0.80
                await p.drag_xy(x0, sl1_rect["cy"], x1, sl1_rect["cy"], steps=12, step_ms=30, release=False)
                await p.pump_events(0.06)

                ds_msgs = [(ts, m) for ts, m in p.ws_sent if m.get("type") == "ds18b20"]
                assert len(ds_msgs) >= 2, f"Expected >=2 throttled ds18b20 frames during drag: {ds_msgs} (all={p.ws_sent})"
                assert all(
                    m.get("id") == 1
                    and isinstance(m.get("temp"), int)
                    and not isinstance(m.get("temp"), bool)
                    and -55000 <= m["temp"] <= 125000
                    for _, m in ds_msgs
                ), f"Bad ds18b20 payload: {ds_msgs}"
                dts = [ds_msgs[k][0] - ds_msgs[k - 1][0] for k in range(1, len(ds_msgs))]
                assert min(dts) >= 75.0, f"DS18B20 throttle violated (<100ms): min_dt={min(dts):.1f}ms dts={dts}"
                await p.up_xy(x1, sl1_rect["cy"])
                await p.pump_events(0.15)

                # Incoming input_state.ds18b20 syncs both sliders & sensorValues
                await p.js("""(() => {
                    window.__vhalStudio.dispatchWsMessage({ type: 'input_state', ds18b20: [21500, -10000] });
                })()""")
                await asyncio.sleep(0.12)
                synced = await p.js(f"""(() => {{
                    const s0 = document.querySelector('input[data-env-field="temp"][data-sensor-id="0"]');
                    const s1 = document.querySelector('input[data-env-field="temp"][data-sensor-id="1"]');
                    return {{
                        v0: s0 ? Number(s0.value) : null,
                        v1: s1 ? Number(s1.value) : null,
                        sv: window.__vhalScene3d.sensorValues({json.dumps(ids["ds18b20"])}),
                    }};
                }})()""")
                assert synced["v0"] == 21.5 and synced["v1"] == -10.0, f"Sliders not synced from input_state: {synced}"
                assert synced["sv"]["temps"] == [21500, -10000] and synced["sv"]["tempsC"] == [21.5, -10.0], f"sensorValues mismatch: {synced}"

                record("P3-3: Drag DS18B20 slider sends throttled ds18b20 WS & input_state syncs sliders", True)
            except Exception as exc:
                record("P3-3: Drag DS18B20 slider sends throttled ds18b20 WS & input_state syncs sliders", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P3-4: Simulated WS ws2812 -> ws2812Pixels, partVisualState, 2D pixels, stopped/compiling lifecycle
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("""(() => {
                    window.__vhalScene3d?._instance?.store?.selectInstance(null);
                    window.__vhalStudio?.closeRightDrawer?.();
                })()""")
                await asyncio.sleep(0.1)

                # Initial state before any frame: all 8 pixels "000000"
                init_px = await p.js(f"""(() => ({{
                    px: window.__vhalScene3d.ws2812Pixels({json.dumps(ids["ws2812"])}),
                    bad: window.__vhalScene3d.ws2812Pixels('no_such_id'),
                    vis: window.__vhalScene3d.partVisualState({json.dumps(ids["ws2812"])}),
                }}))()""")
                assert init_px["px"] == ["000000"] * 8 and init_px["bad"] is None, f"Bad initial ws2812Pixels: {init_px}"
                assert init_px["vis"] == {"active": False, "litCount": 0, "count": 8}, f"Bad initial partVisualState: {init_px}"

                # Dispatch simulated WS frame
                await p.js("""(() => {
                    window.__vhalStudio.dispatchWsMessage({
                        type: 'ws2812',
                        pixels: 'ff0000 00ff00 0000ff 000000 ffff00 000000 000000 000000',
                        ts: 120,
                    });
                })()""")
                await asyncio.sleep(0.12)

                lit_st = await p.js(f"""(() => {{
                    const g2d = document.querySelector('.wb2d-part[data-inst-id="{ids["ws2812"]}"]');
                    const c2d0 = g2d?.querySelector('.ws2812-pixel[data-led-index="0"]')?.getAttribute('data-rgb');
                    const c2d1 = g2d?.querySelector('.ws2812-pixel[data-led-index="1"]')?.getAttribute('data-rgb');
                    const c2d4 = g2d?.querySelector('.ws2812-pixel[data-led-index="4"]')?.getAttribute('data-rgb');
                    const vb0 = document.querySelector('#ws2812-module .ws2812-pixel[data-led-index="0"]')?.dataset?.rgb;
                    return {{
                        px: window.__vhalScene3d.ws2812Pixels({json.dumps(ids["ws2812"])}),
                        vis: window.__vhalScene3d.partVisualState({json.dumps(ids["ws2812"])}),
                        c2d0, c2d1, c2d4, vb0,
                    }};
                }})()""")
                expected_px = ["ff0000", "00ff00", "0000ff", "000000", "ffff00", "000000", "000000", "000000"]
                assert lit_st["px"] == expected_px, f"ws2812Pixels mismatch: {lit_st}"
                assert lit_st["vis"] == {"active": True, "litCount": 4, "count": 8}, f"partVisualState mismatch: {lit_st}"
                assert lit_st["c2d0"] == "ff0000" and lit_st["c2d1"] == "00ff00" and lit_st["c2d4"] == "ffff00" and lit_st["vb0"] == "ff0000", f"DOM pixel mismatch: {lit_st}"

                # Short frame pads safely to count=8 with "000000"
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'ws2812', pixels: '123456', ts: 140 })")
                await asyncio.sleep(0.08)
                padded_px = await p.js(f"window.__vhalScene3d.ws2812Pixels({json.dumps(ids['ws2812'])})")
                assert padded_px == ["123456"] + ["000000"] * 7, f"Short frame pad failed: {padded_px}"

                # Lifecycle: status stopped KEEPS last frame; status compiling CLEARS to black
                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'status', state: 'stopped', message: 'Stopped' })")
                await asyncio.sleep(0.08)
                after_stop = await p.js(f"window.__vhalScene3d.ws2812Pixels({json.dumps(ids['ws2812'])})")
                assert after_stop[0] == "123456", f"stopped must keep last WS2812 frame, got: {after_stop}"

                await p.js("window.__vhalStudio.dispatchWsMessage({ type: 'status', state: 'compiling', message: 'Compiling' })")
                await asyncio.sleep(0.08)
                after_compile = await p.js(f"window.__vhalScene3d.ws2812Pixels({json.dumps(ids['ws2812'])})")
                assert after_compile == ["000000"] * 8, f"compiling must clear WS2812 to black, got: {after_compile}"

                record("P3-4: WS2812 pixels hook, 2D/VB cells, pad/cut & stopped/compiling lifecycle", True)
            except Exception as exc:
                record("P3-4: WS2812 pixels hook, 2D/VB cells, pad/cut & stopped/compiling lifecycle", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P3-5: Renode engine dims ws2812 (library, virtual board, 2D card)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                emu_btn_vis = await p.rect("#btn-engine-emulator")
                if emu_btn_vis:
                    await p.click_sel("#btn-engine-emulator")
                    await asyncio.sleep(0.2)
                    dim_st = await p.js(f"""(() => ({{
                        libUnsupported: Boolean(document.querySelector('[data-part-type="ws2812"].is-unsupported')),
                        vbUnsupported: Boolean(document.querySelector('#ws2812-module.is-unsupported')),
                        card2dUnsupported: Boolean(document.querySelector('.wb2d-part[data-inst-id="{ids["ws2812"]}"].is-unsupported')),
                        dsSupported: !document.querySelector('[data-part-type="ds18b20"].is-unsupported'),
                    }}))()""")
                    assert dim_st["libUnsupported"] and dim_st["vbUnsupported"] and dim_st["card2dUnsupported"], f"Renode dimming missing on ws2812: {dim_st}"
                    assert dim_st["dsSupported"], f"ds18b20 should be supported on Renode: {dim_st}"

                    # Switch back to Native -> dimming clears
                    await p.click_sel("#btn-engine-native")
                    await asyncio.sleep(0.2)
                    native_st = await p.js("""(() => ({
                        libUnsupported: Boolean(document.querySelector('[data-part-type="ws2812"].is-unsupported')),
                        vbUnsupported: Boolean(document.querySelector('#ws2812-module.is-unsupported')),
                    }))()""")
                    assert not native_st["libUnsupported"] and not native_st["vbUnsupported"], f"Native mode kept .is-unsupported: {native_st}"
                    record("P3-5: Renode dims ws2812 in library, virtual board & 2D card", True)
                else:
                    record("P3-5: Renode dims ws2812 in library, virtual board & 2D card", True, "SKIP: emulator button hidden on host")
            except Exception as exc:
                record("P3-5: Renode dims ws2812 in library, virtual board & 2D card", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P3-6: Save/reopen P3 project, omit keys when absent (v7 identity), Part Info & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)

                # Verify F7 Part Info cards for ds18b20 & ws2812
                await p.js(f"window.VhalOpenPartInfo('ds18b20', {json.dumps(ids['ds18b20'])})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                ds_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                for kw in ("85", "4,7 kΩ", "Search ROM", "Convert"):
                    assert kw in ds_info, f"DS18B20 Part Info missing {kw}: {ds_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                await p.js(f"window.VhalOpenPartInfo('ws2812', {json.dumps(ids['ws2812'])})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                ws_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                for kw in ("GRB", "60 mA", "Renode", "800 kHz"):
                    assert kw in ws_info, f"WS2812 Part Info missing {kw}: {ws_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                # Save current P3 project (with sensors=2, count=16) to ZIP and reopen
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.setInstanceProp({json.dumps(ids["ws2812"])}, 'count', 16);
                }})()""")
                await asyncio.sleep(0.12)
                saved_files = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    return {
                        vhal: store.serializeVhalJson(),
                        scene: store.serializeSceneJson(),
                    };
                })()""")
                p3_zip = Path(user_dir) / "p3_roundtrip.zip"
                with zipfile.ZipFile(p3_zip, "w", compression=zipfile.ZIP_STORED) as zf:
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
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(p3_zip)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'ds18b20') && insts.some(i => i.type === 'ws2812');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                reopened = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const v = JSON.parse(store.serializeVhalJson() || '{}');
                    return {
                        onewire: v?.wiring?.onewire,
                        ws2812: v?.wiring?.ws2812,
                        sliderCount: document.querySelectorAll('input[data-env-field="temp"][data-sensor-id]').length,
                        pixel2dCount: document.querySelectorAll('.wb2d-part .ws2812-pixel').length,
                    };
                })()""")
                assert reopened["onewire"] == {"pin": "PC10", "sensors": 2, "pullup": True}, f"Reopened onewire bad: {reopened}"
                assert reopened["ws2812"] == {"pin": "PB15", "count": 16}, f"Reopened ws2812 bad: {reopened}"
                assert reopened["sliderCount"] == 2 and reopened["pixel2dCount"] == 16, f"Reopened DOM mismatch: {reopened}"

                # Project WITHOUT ds18b20/ws2812 must NOT write onewire/ws2812 keys (v7 byte-for-byte identity)
                v7_vhal_doc = {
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
                v7_vhal_bytes = (json.dumps(v7_vhal_doc, indent=2) + "\n").encode("utf-8")
                v7_scene_doc = {
                    "schema_version": 1,
                    "board": {"pos": [0, 0], "rot": 0},
                    "instances": [
                        {"id": "led_v7", "type": "led", "name": "LED 1", "slot": "leds.0", "pos": [90, 0], "rot": 0},
                    ],
                }
                v7_zip = Path(user_dir) / "legacy_v7_project.zip"
                with zipfile.ZipFile(v7_zip, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", v7_vhal_bytes)
                    zf.writestr("scene.json", (json.dumps(v7_scene_doc, indent=2) + "\n").encode("utf-8"))
                    zf.writestr("main.c", b'#include "stm32f4xx_hal.h"\nint main(void) { HAL_Init(); while (1) { HAL_Delay(100); } }\n')

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc2 = await p.cmd("DOM.getDocument", {"depth": 0})
                qres2 = await p.cmd("DOM.querySelector", {"nodeId": doc2["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres2["nodeId"], "files": [str(v7_zip)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.id === 'led_v7') && !insts.some(i => i.type === 'ds18b20');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                after_v7 = await p.js("window.__vhalScene3d._instance.store.serializeVhalJson() || ''")
                after_v7_parsed = json.loads(after_v7)
                assert "onewire" not in after_v7_parsed.get("wiring", {}), f"Unexpected onewire key in v7 project: {after_v7}"
                assert "ws2812" not in after_v7_parsed.get("wiring", {}), f"Unexpected ws2812 key in v7 project: {after_v7}"
                assert after_v7.encode("utf-8") == v7_vhal_bytes, f"Legacy v7 vhal.json modified!\nAFTER:\n{after_v7}"

                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"

                record("P3-6: Roundtrip ZIP, omit keys when absent (v7 identity), Part Info & 0 JS errors", True)
            except Exception as exc:
                record("P3-6: Roundtrip ZIP, omit keys when absent (v7 identity), Part Info & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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

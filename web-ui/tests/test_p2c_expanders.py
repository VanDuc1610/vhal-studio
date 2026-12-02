"""Phase P2c I2C Pin Expanders Acceptance Test (PROJECT_SPEC.md §34).

Verifies MCP23017 (16 GPIO) and PCA9685 (16-ch PWM) in the U1 layout at 1366x768
using real CDP mouse and keyboard interactions (JS only reads state, bounding rects,
dispatches simulated WS output frames, and calls acceptance hooks):
  P2C-1: Add mcp23017 & pca9685, wire I2C, verify 2D two-column cards (<= 130 px),
         .wb2d-inst-pin.is-ext-pin[data-ext-pin="..."], select[data-i2c-addr],
         and 3D screenPos({inst, role}) for gpa0/inta/ch0/vplus.
  P2C-2: Bidirectional 2D click wiring (LED -> MCP0:GPB0 and MCP0:GPA0 -> Button),
         Inspector optgroups ("MCP23017 (MCP0)" / "PCA9685 (PCA0)"), no "không có trên board"
         flag on expander pins, INTA -> PA0, and vhal.json schema verification.
  P2C-3: Simulated WS gpio (with endpoint "MCP0:GPB0") and pwm (with endpoint "PCA0:5")
         light up child LEDs (partVisualState + virtual board LED bank).
  P2C-4: Dynamic Servo (> 2 servos, servo id 2 on PCA0:0), servo split counter
         ("a/2 chân MCU · b/16 kênh PCA9685"), hornDeg on us=2000, and us=0 holds angle.
  P2C-5: Deleting MCP23017 keeps child LED/Button intact; Undo restores module & wiring.
  P2C-6: Part Info cards (IODIR/GPPU/IPOL/INTA/A0-A2; PRE_SCALE/SLEEP/formula/V+/INA219 0x40),
         legacy v6 byte-for-byte identity, 1366x768 zero horizontal overflow & zero JS errors.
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
PORT = 8037
CDP_PORT = 9497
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
                vhal: vhal.slice(0, 500),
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
    lock_path.write_text("gemini-p2c\n", encoding="utf-8")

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

        user_dir = tempfile.mkdtemp(prefix="cdp-p2c-", dir=str(REPO / ".agent_tmp"))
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
            # P2C-1: Add mcp23017 & pca9685, wire I2C, 2D compact cards, DOM & 3D hooks
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=10.0)

                await p.click_sel('#palette-tabs button[data-palette-tab="all"]')
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"mcp23017\"]'))", timeout=8.0)
                await p.wait_for("Boolean(document.querySelector('button[data-part-type=\"pca9685\"]'))", timeout=8.0)

                # Add MCP23017 and auto-wire I2C via Inspector button "Tự nối"
                await p.click_sel('button[data-part-type="mcp23017"]')
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.type === 'mcp23017');
                })()""", timeout=6.0)
                auto_btn = await p.js("""(() => {
                    const btns = Array.from(document.querySelectorAll('#inspector-body .inspector-actions button'));
                    const b = btns.find(x => (x.textContent || '').includes('Tự nối'));
                    if (!b) return null;
                    b.scrollIntoView({ block: 'center' });
                    const r = b.getBoundingClientRect();
                    return r.width > 0 && r.height > 0 ? { cx: r.left + r.width / 2, cy: r.top + r.height / 2 } : null;
                })()""")
                if auto_btn:
                    await p.click_xy(auto_btn["cx"], auto_btn["cy"])
                await p.wait_for("""(() => {
                    const inst = (window.__vhalScene3d?._instance?.store?.scene?.instances || []).find(i => i.type === 'mcp23017');
                    return inst?.slot === 'i2c.mcp23017';
                })()""", timeout=6.0)

                # Verify MCP23017 select[data-i2c-addr] (32..39)
                mcp_addr_dom = await p.js("""(() => {
                    const s = document.querySelector('#inspector-body select[data-i2c-addr]');
                    return s ? { val: s.value, opts: Array.from(s.options).map(o => o.value) } : null;
                })()""")
                assert mcp_addr_dom and mcp_addr_dom["val"] == "32" and mcp_addr_dom["opts"] == [str(x) for x in range(32, 40)], f"Bad MCP23017 addr select: {mcp_addr_dom}"

                # Add PCA9685 (inherits active I2C1 bus automatically)
                await p.click_sel('button[data-part-type="pca9685"]')
                await p.wait_for("""(() => {
                    const inst = (window.__vhalScene3d?._instance?.store?.scene?.instances || []).find(i => i.type === 'pca9685');
                    return inst?.slot === 'i2c.pca9685';
                })()""", timeout=6.0)

                pca_addr_dom = await p.js("""(() => {
                    const s = document.querySelector('#inspector-body select[data-i2c-addr]');
                    return s ? { val: s.value, opts: Array.from(s.options).map(o => o.value) } : null;
                })()""")
                assert pca_addr_dom and pca_addr_dom["val"] == "64" and pca_addr_dom["opts"] == [str(x) for x in range(64, 72)], f"Bad PCA9685 addr select: {pca_addr_dom}"

                placed = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const inst of store.scene.instances || []) {
                        if (inst.type === 'mcp23017' || inst.type === 'pca9685') out[inst.type] = inst.id;
                    }
                    return out;
                })()""")
                assert len(placed) == 2, f"Expected mcp23017 & pca9685 placed: {placed}"
                ids.update(placed)

                # Spread modules cleanly around board
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.moveInstance({json.dumps(ids["mcp23017"])}, [-155, -20]);
                    store.moveInstance({json.dumps(ids["pca9685"])}, [155, -20]);
                }})()""")
                await asyncio.sleep(0.15)

                # Verify 2D two-column cards (height <= 130) & .wb2d-inst-pin.is-ext-pin[data-ext-pin="..."]
                cards_2d = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const out = {};
                    for (const t of ['mcp23017', 'pca9685']) {
                        const inst = store.scene.instances.find(i => i.type === t);
                        const g = document.querySelector(`.wb2d-part[data-inst-id="${inst.id}"]`);
                        const bodyRect = g?.querySelector('.wb2d-part-body');
                        const extPins = Array.from(g?.querySelectorAll('.wb2d-inst-pin.is-ext-pin[data-ext-pin]') || []).map(el => el.dataset.extPin);
                        out[t] = {
                            label: g?.querySelector('.wb2d-part-name')?.textContent || '',
                            svgH: Number(bodyRect?.getAttribute('height') || 0),
                            extCount: extPins.length,
                            samplePins: extPins.slice(0, 4),
                            hasGpa0: extPins.includes('MCP0:GPA0'),
                            hasGpb0: extPins.includes('MCP0:GPB0'),
                            hasCh0: extPins.includes('PCA0:0'),
                            hasCh15: extPins.includes('PCA0:15'),
                        };
                    }
                    return out;
                })()""")
                assert cards_2d["mcp23017"]["svgH"] > 0 and cards_2d["mcp23017"]["svgH"] <= 130, f"MCP23017 2D card too tall: {cards_2d}"
                assert cards_2d["pca9685"]["svgH"] > 0 and cards_2d["pca9685"]["svgH"] <= 130, f"PCA9685 2D card too tall: {cards_2d}"
                assert cards_2d["mcp23017"]["extCount"] == 16 and cards_2d["mcp23017"]["hasGpa0"] and cards_2d["mcp23017"]["hasGpb0"], f"MCP23017 ext_pins bad: {cards_2d}"
                assert cards_2d["pca9685"]["extCount"] == 16 and cards_2d["pca9685"]["hasCh0"] and cards_2d["pca9685"]["hasCh15"], f"PCA9685 ext_pins bad: {cards_2d}"

                # Verify 3D screenPos({inst, role}) for gpa0, inta, ch0, vplus
                await p.js("window.__vhalStudio.closeRightDrawer()")
                await p.click_sel('#wb-mode-toggle button[data-wb-mode="3d"]')
                await p.wait_for("window.__vhalScene3d?.ready && window.__vhalScene3d?.mode === '3d'", timeout=15.0)
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.35)
                pos3d = await p.js(f"""(() => ({{
                    mcpBody: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["mcp23017"])} }}),
                    mcpGpa0: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["mcp23017"])}, role: 'gpa0' }}),
                    mcpInta: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["mcp23017"])}, role: 'inta' }}),
                    pcaBody: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["pca9685"])} }}),
                    pcaCh0: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["pca9685"])}, role: 'ch0' }}),
                    pcaVplus: window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids["pca9685"])}, role: 'vplus' }}),
                }}))()""")
                for k in ("mcpBody", "mcpGpa0", "mcpInta", "pcaBody", "pcaCh0", "pcaVplus"):
                    assert pos3d[k] and pos3d[k].get("visible"), f"3D screenPos({k}) not visible: {pos3d}"

                await p.click_sel('#wb-mode-toggle button[data-wb-mode="2d"]')
                await p.wait_for("window.__vhalScene3d?.mode === '2d'", timeout=8.0)

                record("P2C-1: Add mcp23017 & pca9685, 2D compact cards, ext-pin DOM & 3D screenPos hooks", True)
            except Exception as exc:
                record("P2C-1: Add mcp23017 & pca9685, 2D compact cards, ext-pin DOM & 3D screenPos hooks", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2C-2: Bidirectional 2D click wiring (LED <-> MCP0:GPB0, MCP0:GPA0 <-> Button) & vhal.json
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("window.__vhalStudio.closeRightDrawer()")

                # Add 2 LEDs and 1 Button
                await p.click_sel('button[data-part-type="led"]')
                await asyncio.sleep(0.1)
                await p.click_sel('button[data-part-type="led"]')
                await asyncio.sleep(0.1)
                await p.click_sel('button[data-part-type="button"]')
                await asyncio.sleep(0.1)

                child_ids = await p.js("""(() => {
                    const insts = window.__vhalScene3d._instance.store.scene.instances || [];
                    const leds = insts.filter(i => i.type === 'led').map(i => i.id);
                    const btns = insts.filter(i => i.type === 'button').map(i => i.id);
                    return { led0: leds[0], led1: leds[1], btn0: btns[0] };
                })()""")
                assert child_ids["led0"] and child_ids["led1"] and child_ids["btn0"], f"Missing child parts: {child_ids}"
                ids.update(child_ids)

                # Position child parts cleanly next to MCP23017 and PCA9685 so all pins are well-separated in 2D
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.moveInstance({json.dumps(ids["btn0"])}, [-275, -60]);
                    store.moveInstance({json.dumps(ids["led0"])}, [-275, 45]);
                    store.moveInstance({json.dumps(ids["led1"])}, [275, 45]);
                    window.__vhalStudio.closeRightDrawer();
                }})()""")
                await p.click_sel("#btn-3d-fit")
                await asyncio.sleep(0.2)

                # Direction 1: Click LED0 pin -> click MCP0:GPB0 ext-pin with real mouse
                await p.click_sel(f'.wb2d-inst-pin[data-inst-id="{ids["led0"]}"][data-pin-role="pin"]')
                await asyncio.sleep(0.12)
                await p.click_sel('.wb2d-inst-pin.is-ext-pin[data-ext-pin="MCP0:GPB0"]')
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return (v?.wiring?.leds || []).includes('MCP0:GPB0');
                })()""", timeout=6.0)

                # Direction 2: Click MCP0:GPA0 ext-pin -> click Button0 pin with real mouse
                await p.click_sel('.wb2d-inst-pin.is-ext-pin[data-ext-pin="MCP0:GPA0"]')
                await asyncio.sleep(0.12)
                await p.click_sel(f'.wb2d-inst-pin[data-inst-id="{ids["btn0"]}"][data-pin-role="pin"]')
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return (v?.wiring?.buttons || []).some(b => (typeof b === 'string' ? b : b?.pin) === 'MCP0:GPA0');
                })()""", timeout=6.0)

                # Verify Inspector optgroups on LED0 (both MCP23017 and PCA9685, no "không có trên board")
                await select_part_2d_mouse(p, ids["led0"])
                led0_insp = await p.js("""(() => {
                    const sel = document.querySelector('#inspector-body select[data-inspector-pin="pin"]');
                    const ogs = Array.from(sel?.querySelectorAll('optgroup') || []).map(g => g.label);
                    const optsText = Array.from(sel?.options || []).map(o => o.textContent);
                    return {
                        val: sel?.value || '',
                        hasError: sel?.classList.contains('has-error'),
                        optgroups: ogs,
                        hasBadBoardMsg: optsText.some(t => t.includes('không có trên board')),
                    };
                })()""")
                assert led0_insp["val"] == "MCP0:GPB0" and not led0_insp["hasBadBoardMsg"] and not led0_insp["hasError"], f"LED0 Inspector bad: {led0_insp}"
                assert "MCP23017 (MCP0)" in led0_insp["optgroups"] and "PCA9685 (PCA0)" in led0_insp["optgroups"], f"Missing optgroups: {led0_insp}"

                # Wire LED1 to PCA0:5 and MCP23017 INTA to PA0
                await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    store.setInstancePin({json.dumps(ids["led1"])}, 'pin', 'PCA0:5');
                    store.setInstancePin({json.dumps(ids["mcp23017"])}, 'inta', 'PA0');
                }})()""")
                await asyncio.sleep(0.15)

                vhal_doc = await p.js("JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}')")
                w = vhal_doc.get("wiring", {})
                assert w.get("leds") == ["MCP0:GPB0", "PCA0:5"], f"Unexpected leds in vhal.json: {w}"
                assert len(w.get("buttons", [])) == 1 and w["buttons"][0].get("pin") == "MCP0:GPA0", f"Unexpected buttons: {w}"
                assert w.get("i2c", {}).get("mcp23017") == {"addr": 32, "inta": "PA0"}, f"Unexpected mcp23017 i2c entry: {w.get('i2c')}"
                assert w.get("i2c", {}).get("pca9685") == 64, f"Unexpected pca9685 i2c entry: {w.get('i2c')}"

                record("P2C-2: Bidirectional 2D click wiring, Inspector optgroups & vhal.json schema", True)
            except Exception as exc:
                record("P2C-2: Bidirectional 2D click wiring, Inspector optgroups & vhal.json schema", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2C-3: Simulated WS gpio/pwm with endpoint lights up child LEDs
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                # Return any reparented live widget from Inspector back into #led-bank
                await p.js("""(() => {
                    window.__vhalScene3d?._instance?.store?.selectInstance(null);
                    window.__vhalStudio?.closeRightDrawer?.();
                })()""")
                await asyncio.sleep(0.08)
                await p.js("""(() => {
                    window.__vhalStudio.dispatchWsMessage({ type: 'gpio', pin: 0, endpoint: 'MCP0:GPB0', val: 1, ts: 100 });
                    window.__vhalStudio.dispatchWsMessage({ type: 'pwm', pin: 1, endpoint: 'PCA0:5', duty: 128, ts: 110 });
                })()""")
                await asyncio.sleep(0.12)

                led_states = await p.js(f"""(() => {{
                    const slot0 = document.querySelector('#led-bank .led-slot[data-pin="0"]');
                    const slot1 = document.querySelector('#led-bank .led-slot[data-pin="1"]');
                    return {{
                        led0Vis: window.__vhalScene3d.partVisualState({json.dumps(ids["led0"])}),
                        led1Vis: window.__vhalScene3d.partVisualState({json.dumps(ids["led1"])}),
                        domLed0Active: slot0?.classList.contains('is-active') ?? false,
                        domLed0Text: slot0?.querySelector('.led-value-label')?.textContent?.trim() || '',
                        domLed1Active: slot1?.classList.contains('is-active') ?? false,
                    }};
                }})()""")
                assert led_states["led0Vis"].get("active") is True and led_states["domLed0Active"] is True and led_states["domLed0Text"] == "ON", f"MCP LED did not light up: {led_states}"
                assert led_states["led1Vis"].get("active") is True and led_states["domLed1Active"] is True, f"PCA PWM LED did not light up: {led_states}"
                assert 0.45 <= float(led_states["led1Vis"].get("brightness", 0)) <= 0.55, f"PCA PWM LED duty mismatch: {led_states}"

                record("P2C-3: Simulated WS gpio/pwm with endpoint lights up MCP & PCA LEDs", True)
            except Exception as exc:
                record("P2C-3: Simulated WS gpio/pwm with endpoint lights up MCP & PCA LEDs", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2C-4: Dynamic Servo (3 servos: 2 MCU + id 2 on PCA0:0), counter & us:0 holds angle
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const s0 = store.addInstance('servo', { pins: { pin: 'PA8' }, pos: [-260, 120] });
                    const s1 = store.addInstance('servo', { pins: { pin: 'PA9' }, pos: [-160, 120] });
                    const s2 = store.addInstance('servo', { pins: { pin: 'PCA0:0' }, pos: [260, 120] });
                    window.__p2cServos = { s0: s0?.id, s1: s1?.id, s2: s2?.id };
                })()""")
                await asyncio.sleep(0.15)

                srv_check = await p.js("""(() => {
                    const store = window.__vhalScene3d._instance.store;
                    const v = JSON.parse(store.serializeVhalJson() || '{}');
                    const splitTxt = document.querySelector('button[data-part-type="servo"] [data-servo-counter]')?.textContent || '';
                    return {
                        ids: window.__p2cServos,
                        vhalServo: v?.wiring?.servo || [],
                        splitTxt,
                    };
                })()""")
                assert srv_check["vhalServo"] == ["PA8", "PA9", "PCA0:0"], f"Unexpected servo array: {srv_check}"
                assert "2/2 chân MCU · 1/16 kênh PCA9685" in srv_check["splitTxt"], f"Missing servo split counter: {srv_check}"
                s2_id = srv_check["ids"]["s2"]
                assert s2_id, f"Servo 2 was not created: {srv_check}"

                # Move servo id 2 to 2000 us -> 135 deg, then send us: 0 -> must hold 135 deg!
                await p.js("""(() => {
                    window.__vhalStudio.dispatchWsMessage({ type: 'servo', id: 2, endpoint: 'PCA0:0', us: 2000, ts: 200 });
                })()""")
                await asyncio.sleep(0.16)
                deg_after_move = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(s2_id)})")
                assert abs(float(deg_after_move) - 135.0) <= 2.0, f"Expected servo id 2 hornDeg ~135°, got {deg_after_move}"

                await p.js("""(() => {
                    window.__vhalStudio.dispatchWsMessage({ type: 'servo', id: 2, endpoint: 'PCA0:0', us: 0, ts: 220 });
                })()""")
                await asyncio.sleep(0.16)
                deg_after_zero = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(s2_id)})")
                assert abs(float(deg_after_zero) - 135.0) <= 2.0, f"us:0 did not hold previous angle (~135°), got {deg_after_zero}"

                record("P2C-4: Dynamic Servo (id 2 on PCA0:0), split counter & us:0 holds angle", True)
            except Exception as exc:
                record("P2C-4: Dynamic Servo (id 2 on PCA0:0), split counter & us:0 holds angle", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2C-5: Delete MCP23017 preserves child parts; Undo restores module & wiring
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js(f"window.__vhalScene3d._instance.store.removeInstance({json.dumps(ids['mcp23017'])})")
                await asyncio.sleep(0.15)
                after_del = await p.js(f"""(() => {{
                    const store = window.__vhalScene3d._instance.store;
                    const v = JSON.parse(store.serializeVhalJson() || '{{}}');
                    const insts = store.scene.instances || [];
                    return {{
                        hasMcp: insts.some(i => i.type === 'mcp23017'),
                        hasLed0: insts.some(i => i.id === {json.dumps(ids["led0"])}),
                        hasBtn0: insts.some(i => i.id === {json.dumps(ids["btn0"])}),
                        i2cMcp: v?.wiring?.i2c?.mcp23017,
                        leds: v?.wiring?.leds || [],
                    }};
                }})()""")
                assert not after_del["hasMcp"], f"MCP23017 still present after delete: {after_del}"
                assert after_del["hasLed0"] and after_del["hasBtn0"], f"Child parts deleted with module: {after_del}"
                assert "MCP0:GPB0" in after_del["leds"], f"Child LED pin lost on module delete: {after_del}"

                # Undo via toolbar button -> full restore
                await p.click_sel("#btn-undo")
                await p.wait_for("""(() => {
                    const v = JSON.parse(window.__vhalScene3d._instance.store.serializeVhalJson() || '{}');
                    return v?.wiring?.i2c?.mcp23017?.addr === 32 && v?.wiring?.i2c?.mcp23017?.inta === 'PA0';
                })()""", timeout=6.0)
                restored_inst = await p.js("""(() => {
                    const inst = (window.__vhalScene3d._instance.store.scene.instances || []).find(i => i.type === 'mcp23017');
                    return inst ? { id: inst.id, slot: inst.slot } : null;
                })()""")
                assert restored_inst and restored_inst["slot"] == "i2c.mcp23017", f"MCP23017 not restored cleanly on Undo: {restored_inst}"

                record("P2C-5: Delete module keeps child parts; Undo restores module & wiring", True)
            except Exception as exc:
                record("P2C-5: Delete module keeps child parts; Undo restores module & wiring", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # P2C-6: Part Info cards, legacy v6 byte-for-byte identity, 1366x768 & 0 JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await p.js(f"window.VhalOpenPartInfo('mcp23017', {json.dumps(ids['mcp23017'])})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                mcp_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                for kw in ("IODIR", "GPPU", "IPOL", "INTA", "A0"):
                    assert kw in mcp_info, f"MCP23017 Part Info missing {kw}: {mcp_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                await p.js(f"window.VhalOpenPartInfo('pca9685', {json.dumps(ids['pca9685'])})")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden === false", timeout=4.0)
                pca_info = await p.js("document.getElementById('part-info-body')?.textContent || ''")
                for kw in ("PRE_SCALE", "SLEEP", "25 MHz", "V+", "0x40", "INA219"):
                    assert kw in pca_info, f"PCA9685 Part Info missing {kw}: {pca_info[:400]}"
                await p.click_sel("#btn-close-part-info")
                await p.wait_for("document.getElementById('part-info-modal')?.hidden !== false", timeout=4.0)

                # Legacy v6 project byte-for-byte identity
                v6_vhal_doc = {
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
                        "i2c": {"bus": "I2C1", "oled": False, "lm75": False, "lcd1602": False, "ds3231": False, "ads1115": 72, "ina219": 64},
                    },
                }
                v6_vhal_bytes = (json.dumps(v6_vhal_doc, indent=2) + "\n").encode("utf-8")
                v6_scene_doc = {
                    "schema_version": 1,
                    "board": {"pos": [0, 0], "rot": 0},
                    "instances": [
                        {"id": "ads_v6", "type": "ads1115", "name": "ADS1115", "slot": "i2c.ads1115", "pos": [-90, -30], "rot": 0},
                        {"id": "ina_v6", "type": "ina219", "name": "INA219", "slot": "i2c.ina219", "pos": [-90, 30], "rot": 0},
                        {"id": "led_v6", "type": "led", "name": "LED 1", "slot": "leds.0", "pos": [90, 0], "rot": 0},
                    ],
                }
                v6_zip = Path(user_dir) / "legacy_v6_project.zip"
                with zipfile.ZipFile(v6_zip, "w", compression=zipfile.ZIP_STORED) as zf:
                    zf.writestr("vhal.json", v6_vhal_bytes)
                    zf.writestr("scene.json", (json.dumps(v6_scene_doc, indent=2) + "\n").encode("utf-8"))
                    zf.writestr("main.c", b'#include "stm32f4xx_hal.h"\nint main(void) { HAL_Init(); while (1) { HAL_Delay(100); } }\n')

                await p.click_sel("#btn-open-menu")
                await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-project-new")
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)

                await p.js("(() => { const el = document.getElementById('input-open-zip'); if (el) el.value = ''; })()")
                doc = await p.cmd("DOM.getDocument", {"depth": 0})
                qres = await p.cmd("DOM.querySelector", {"nodeId": doc["root"]["nodeId"], "selector": "#input-open-zip"})
                await p.cmd("DOM.setFileInputFiles", {"nodeId": qres["nodeId"], "files": [str(v6_zip)]})
                await p.wait_for("""(() => {
                    const insts = window.__vhalScene3d?._instance?.store?.scene?.instances || [];
                    return insts.some(i => i.id === 'ads_v6') && !insts.some(i => i.type === 'mcp23017');
                })()""", timeout=12.0)
                await asyncio.sleep(0.2)

                after_v6 = await p.js("window.__vhalScene3d._instance.store.files.get('vhal.json') || ''")
                assert after_v6.encode("utf-8") == v6_vhal_bytes, f"Legacy v6 vhal.json modified!\nAFTER:\n{after_v6}"

                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"

                record("P2C-6: Part Info cards, legacy v6 byte-for-byte identity, 1366x768 & 0 JS errors", True)
            except Exception as exc:
                record("P2C-6: Part Info cards, legacy v6 byte-for-byte identity, 1366x768 & 0 JS errors", False, f"{exc} | {await fail_diag(p)}")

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

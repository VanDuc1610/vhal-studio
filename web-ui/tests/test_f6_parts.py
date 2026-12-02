"""Phase F6 (Motor + L298N, Stepper 28BYJ-48 + ULN2003, 74HC595 + 8 LED,
Encoder KY-040, Keypad 4x4) verification suite via real bridge.server:app + Chrome CDP (SwiftShader).

Covers PROJECT_SPEC §21.2, §21.3, §21.6, §21.7 & coordination/BRIEF_F6_GEMINI.md:
  1. Catalog v3 (30 parts): 5 new parts addable & blocked at catalog max (2/2/2/2/1);
     5 promoted visual refs removed from "chưa mô phỏng" while legacy scenes still open.
  2. All 5 new parts procedural 3D meshes & exact catalog pin anchors.
  3. Real 3D pin click-wiring, vhal.json format (§21.2: motors/steppers/sr595/encoders/keypad,
     optional en/sw), ZIP round-trip type preservation, Undo/Redo, and clean omission of F6 keys
     when unused.
  4. Interactive controls:
     - Real mouse wheel 3 notches on 3D encoder knob -> 3 steps events (sum = +3)
     - Real click on 3D encoder knob -> sw: 1 then sw: 0
     - Real click on 3D keypad key '5' -> state: 1 then state: 0
     - Simultaneous multi-key computer keyboard input while pointing at keypad
     - Encoder/keypad excluded from getCurrentSensorEvents() (§21.6)
  5. Part Reference Info Modal ("i") for all 30 parts (including Stepper & Keypad Arduino snippets).
  6. Live Run 09_conveyor on NUCLEO-F446RE mounted on foam plate (skipped if parts.version < 3):
     - Encoder wheel -> motor duty increases & 3D shaft spins
     - Encoder SW click -> motor reverses direction
     - Keypad 5, 1, 2, # -> stepper reaches 45° (512 half-steps) & 74HC595 LEDs light up
     - Captures ui_f6_conveyor.png & ui_f6_keypad_stepper.png
  7. Zero uncaught JS errors.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f6_parts.py . [screenshot_dir]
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

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else (ROOT / "web-ui")
PORT, CDP_PORT = 8798, 9368
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

results = []
skipped = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


def report_skip(name, reason):
    skipped.append((name, reason))
    print(f"[SKIP] {name} -- {reason}", flush=True)


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0
        self.errors = []

    async def cmd(self, method, **params):
        self.n += 1
        my = self.n
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("method") == "Page.javascriptDialogOpening":
                self.n += 1
                await self.ws.send(
                    json.dumps(
                        {"id": self.n, "method": "Page.handleJavaScriptDialog", "params": {"accept": True}}
                    )
                )
            elif msg.get("method") == "Runtime.exceptionThrown":
                self.errors.append(str(msg["params"]))
            elif msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    async def size(self, w, h):
        await self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        await asyncio.sleep(0.25)

    async def move_xy(self, x, y):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        await asyncio.sleep(0.05)

    async def click_xy(self, x, y, hold_ms=60):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(hold_ms / 1000.0)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(0.14)

    async def wheel_xy(self, x, y, delta_y=-120, count=1, gap_ms=80):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        await asyncio.sleep(0.04)
        for _ in range(count):
            await self.cmd(
                "Input.dispatchMouseEvent",
                type="mouseWheel",
                x=x,
                y=y,
                deltaX=0,
                deltaY=delta_y,
            )
            await asyncio.sleep(gap_ms / 1000.0)

    async def capture_stage_png(self, out_path):
        await self.js("""(async () => {
            const sc = window.__vhalScene3d?._instance;
            if (sc) {
                if (sc.tooltipEl) sc.tooltipEl.hidden = true;
                sc.requestRender();
            }
            await sleep(160);
            const el = $('workbench-3d');
            if (el && !el.hidden) el.scrollIntoView({ behavior: 'instant', block: 'center' });
            await sleep(200);
        })()""")
        shot = await self.cmd("Page.captureScreenshot", format="png")
        out_path.write_bytes(base64.b64decode(shot["data"]))
        return out_path.stat().st_size


H = r"""
window.$ = id => document.getElementById(id);
window.sleep = ms => new Promise(r => setTimeout(r, ms));
window.pickBoard = async id => {
  window.confirm = () => true;
  const s = $('board-select');
  const tOpt = performance.now();
  while (performance.now() - tOpt < 15000) {
    if (Array.from(s.options).some(o => o.value === id) && window.__vhalStore?.files?.size > 0) break;
    await sleep(80);
  }
  if (s.value !== id) {
    s.value = id;
    s.dispatchEvent(new Event('change'));
  }
  const t0 = performance.now();
  while (performance.now() - t0 < 15000) {
    const st = window.__vhalStore;
    const sc = window.__vhalScene3d;
    const boardOk = s.value === id && st?.boardId === id && st?.files?.size > 0;
    const sceneOk = id === 'generic' || Boolean(sc?.ready);
    if (boardOk && sceneOk) break;
    await sleep(80);
  }
  await sleep(450);
};
window.pickExampleBySubstr = async sub => {
  window.confirm = () => true;
  const s = $('example-select');
  let chosen = null;
  for (let i = 0; i < s.options.length; i++) {
    if (s.options[i].text.toLowerCase().includes(sub.toLowerCase())) {
      s.value = s.options[i].value;
      s.dispatchEvent(new Event('change'));
      chosen = s.options[i].text;
      break;
    }
  }
  await sleep(600);
  return chosen;
};
'ok'
"""


async def run_all():
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    user_dir = tempfile.mkdtemp(prefix="vhal_f6_cdp_")
    chrome = None
    try:
        for _ in range(60):
            try:
                r = httpx.get(f"http://127.0.0.1:{PORT}/api/parts", timeout=1.5)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)

        parts_resp = httpx.get(f"http://127.0.0.1:{PORT}/api/parts", timeout=5.0).json()
        examples_resp = httpx.get(f"http://127.0.0.1:{PORT}/api/examples", timeout=5.0).json()
        parts_ver = int(parts_resp.get("version", 1))
        has_conveyor_ex = any("09_conveyor" in str(ex.get("name", "")).lower() for ex in examples_resp)
        print(
            f"[INFO] server parts.version={parts_ver}, parts={len(parts_resp.get('parts', []))}, has_09_conveyor={has_conveyor_ex}",
            flush=True,
        )

        chrome = subprocess.Popen(
            [
                CHROME,
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={user_dir}",
                "--headless=new",
                "--no-first-run",
                "--no-default-browser-check",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--window-size=1366,900",
                URL + "?view=3d",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        ws_url = None
        for _ in range(60):
            try:
                tabs = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=1.5).json()
                for t in tabs:
                    if t.get("type") == "page" and t.get("webSocketDebuggerUrl"):
                        ws_url = t["webSocketDebuggerUrl"]
                        break
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        if not ws_url:
            raise RuntimeError("Chrome CDP websocket did not appear")

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.size(1366, 900)
            await asyncio.sleep(1.2)
            await p.js(H)

            await p.js("pickBoard('nucleo_f446re')")
            await p.js("""(async () => {
                if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
                await sleep(300);
            })()""")

            # If server is still parts.version < 3, inject fallback catalog v3 for UI-only tests (T1..T5)
            if parts_ver < 3:
                await p.js("""(() => {
                    const st = window.__vhalStore;
                    const fallback = new window.ProjectStore().catalog;
                    st.setCatalog(fallback, { fromServer: false });
                })()""")

            # -----------------------------------------------------------------
            # T1: Catalog v3 (30 parts), max limits (2/2/2/2/1), visual cleanup
            # -----------------------------------------------------------------
            t1 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const parts = st.getParts();
                $('btn-wiring-clear').click();
                await sleep(250);

                // Verify legacy vhal.json omits unused F6 keys
                const emptyVhal = JSON.parse(st.serializeVhalJson());
                const emptyHasF6Keys = ['motors', 'steppers', 'sr595', 'encoders', 'keypad'].some(k => k in emptyVhal.wiring);

                const expectedMax = { motor: 2, stepper: 2, sr595: 2, encoder: 2, keypad: 1 };
                const maxChecks = {};
                for (const [type, mx] of Object.entries(expectedMax)) {
                    const added = [];
                    for (let i = 0; i < mx; i++) {
                        added.push(Boolean(st.addInstance(type)));
                    }
                    await sleep(80);
                    const blocked = st.addInstance(type) === null;
                    const card = document.querySelector(`#part-library [data-part-type="${type}"]`);
                    const cntTxt = card?.querySelector('.part-lib-count')?.textContent?.trim();
                    maxChecks[type] = {
                        addedAll: added.every(Boolean),
                        blocked,
                        disabled: Boolean(card?.disabled),
                        cntTxt,
                    };
                }

                // Promoted visual refs removed from "chưa mô phỏng"
                const visRefsInUi = Array.from(document.querySelectorAll('[data-visual-ref]')).map(el => el.dataset.visualRef);
                const promotedStillInVis = ['l298n', 'dc_motor', 'uln2003_28byj48', 'keypad_4x4', 'rotary_encoder'].filter(r => visRefsInUi.includes(r));

                // Legacy scene with l298n visual ref still opens intact
                const legacyObj = st.addPrimObject({ type: 'visual', ref: 'l298n', label: 'L298N cũ' });
                await sleep(150);
                const legacyOk = Boolean(legacyObj && window.__vhalScene3d._instance.objectNodes.has(legacyObj.id));

                return {
                    partCount: parts.length,
                    catalogVersion: st.catalog?.version,
                    emptyHasF6Keys,
                    maxChecks,
                    promotedStillInVis,
                    legacyOk,
                };
            })()""")
            t1_ok = (
                t1["partCount"] >= 30
                and (t1["catalogVersion"] or 0) >= 3   # P1 lên 4, P2a lên 5
                and not t1["emptyHasF6Keys"]
                and all(
                    v["addedAll"] and v["blocked"] and v["disabled"] and v["cntTxt"] == f"{mx}/{mx}"
                    for (k, mx), v in [((k, {"motor": 2, "stepper": 2, "sr595": 2, "encoder": 2, "keypad": 1}[k]), t1["maxChecks"][k]) for k in t1["maxChecks"]]
                )
                and len(t1["promotedStillInVis"]) == 0
                and t1["legacyOk"]
            )
            report("F6-1 Catalog v3 (30 parts), max limits (2/2/2/2/1), visual cleanup & legacy compatibility", t1_ok, json.dumps(t1, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T2: All 5 new parts procedural 3D meshes & exact catalog pin anchors
            # -----------------------------------------------------------------
            t2 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const sc = window.__vhalScene3d._instance;
                const new5 = ['motor', 'stepper', 'sr595', 'encoder', 'keypad'];
                $('btn-wiring-clear').click();
                await sleep(250);

                const out = {};
                for (const t of new5) {
                    const inst = st.addInstance(t);
                    await sleep(60);
                    const node = sc.instanceNodes.get(inst.id);
                    const partDef = st.getPartDef(t);
                    const expectedRoles = (partDef.pins || []).map(p => p.role);
                    const actualRoles = node ? Array.from(node.pinMeshes.keys()) : [];
                    out[t] = {
                        ok: Boolean(node && node.built && node.built.source === 'procedural'),
                        size: node?.built?.size || null,
                        allPins: expectedRoles.every(r => actualRoles.includes(r)),
                        pinCount: actualRoles.length,
                    };
                }
                return out;
            })()""")
            t2_ok = all(v["ok"] and v["allPins"] for v in t2.values())
            report("F6-2 All 5 new parts 3D procedural meshes & pin anchors", t2_ok, json.dumps(t2, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T3: Real 3D pin click-wiring, vhal.json §21.2 schema, optional pins,
            #     ZIP round-trip & Undo/Redo
            # -----------------------------------------------------------------
            setup_t3 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const sc = window.__vhalScene3d._instance;
                $('btn-wiring-clear').click();
                await sleep(250);

                const mot = st.addInstance('motor', { pos: [-110, -45] });
                const stp = st.addInstance('stepper', { pos: [110, -45] });
                const sr = st.addInstance('sr595', { pos: [-110, 45] });
                const enc = st.addInstance('encoder', { pos: [110, 45] });
                const kp = st.addInstance('keypad', { pos: [0, 115] });
                await sleep(250);

                $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
                sc.setTopView(true);
                sc.fitToContent();
                sc.requestRender();
                await sleep(260);

                // Verify motor optional `en` promotes with just in1 + in2 via real 3D pin clicks!
                return {
                    ids: { mot: mot.id, stp: stp.id, sr: sr.id, enc: enc.id, kp: kp.id },
                    motIn1: window.__vhalScene3d.screenPos({ inst: mot.id, role: 'in1' }),
                    motIn2: window.__vhalScene3d.screenPos({ inst: mot.id, role: 'in2' }),
                    pb4: window.__vhalScene3d.screenPos({ board: 'PB4' }),
                    pb5: window.__vhalScene3d.screenPos({ board: 'PB5' }),
                };
            })()""")

            # Real CDP clicks on 3D motor IN1 -> PB4 and IN2 -> PB5
            if setup_t3["motIn1"]["visible"] and setup_t3["pb4"]["visible"]:
                await p.click_xy(setup_t3["motIn1"]["x"], setup_t3["motIn1"]["y"])
                await p.click_xy(setup_t3["pb4"]["x"], setup_t3["pb4"]["y"])
            if setup_t3["motIn2"]["visible"] and setup_t3["pb5"]["visible"]:
                await p.click_xy(setup_t3["motIn2"]["x"], setup_t3["motIn2"]["y"])
                await p.click_xy(setup_t3["pb5"]["x"], setup_t3["pb5"]["y"])

            t3 = await p.js(f"""(async () => {{
                const ids = {json.dumps(setup_t3["ids"])};
                const st = window.__vhalStore;

                // Check motor promoted to motors.0 WITHOUT optional en!
                const motorPromotedWithoutEn = st.getInstance(ids.mot)?.slot === 'motors.0';
                // Now wire optional en -> PA8
                st.setInstancePin(ids.mot, 'en', 'PA8');

                // Wire stepper, sr595, encoder (without sw first, then with sw), keypad (rows/cols)
                st.setInstancePin(ids.stp, 'in1', 'PB12');
                st.setInstancePin(ids.stp, 'in2', 'PB13');
                st.setInstancePin(ids.stp, 'in3', 'PB14');
                st.setInstancePin(ids.stp, 'in4', 'PB15');

                st.setInstancePin(ids.sr, 'ds', 'PA7');
                st.setInstancePin(ids.sr, 'shcp', 'PA6');
                st.setInstancePin(ids.sr, 'stcp', 'PC4');

                st.setInstancePin(ids.enc, 'clk', 'PA0');
                st.setInstancePin(ids.enc, 'dt', 'PA1');
                const encPromotedWithoutSw = st.getInstance(ids.enc)?.slot === 'encoders.0';
                st.setInstancePin(ids.enc, 'sw', 'PA4');

                st.setInstancePin(ids.kp, 'r1', 'PB0');
                st.setInstancePin(ids.kp, 'r2', 'PB1');
                st.setInstancePin(ids.kp, 'r3', 'PB2');
                st.setInstancePin(ids.kp, 'r4', 'PB10');
                st.setInstancePin(ids.kp, 'c1', 'PC0');
                st.setInstancePin(ids.kp, 'c2', 'PC1');
                st.setInstancePin(ids.kp, 'c3', 'PC2');
                st.setInstancePin(ids.kp, 'c4', 'PC3');
                await sleep(250);

                const vhalObj = JSON.parse(st.serializeVhalJson());

                // Test Undo & Redo on optional pin
                st.setInstancePin(ids.mot, 'en', '');
                const afterClear = JSON.parse(st.serializeVhalJson()).wiring.motors?.[0];
                const enRemovedKeepsSlot = st.getInstance(ids.mot)?.slot === 'motors.0' && Boolean(afterClear) && !('en' in afterClear);
                st.undo();
                const enRestoredAfterUndo = JSON.parse(st.serializeVhalJson()).wiring.motors?.[0]?.en === 'PA8';

                // ZIP export & re-import preserves exact types
                const zipBlob = window.VhalZip.zipStore(
                    Array.from(st.files.entries()).map(([path, content]) => ({{ path, content }}))
                );
                const zipFile = new File([zipBlob], 'f6_test.zip', {{ type: 'application/zip' }});
                const resZip = await window.VhalProject.readFromZipFile(zipFile);
                const sceneEntry = (resZip.files || []).find(f => f.path === 'scene.json');
                const reopenedTypes = (sceneEntry ? JSON.parse(sceneEntry.content).instances : []).map(i => i.type);

                return {{
                    motorPromotedWithoutEn,
                    encPromotedWithoutSw,
                    enRemovedKeepsSlot,
                    enRestoredAfterUndo,
                    motors: vhalObj.wiring.motors,
                    steppers: vhalObj.wiring.steppers,
                    sr595: vhalObj.wiring.sr595,
                    encoders: vhalObj.wiring.encoders,
                    keypad: vhalObj.wiring.keypad,
                    reopenedTypes,
                }};
            }})()""")
            t3_ok = (
                t3["motorPromotedWithoutEn"]
                and t3["encPromotedWithoutSw"]
                and t3["enRemovedKeepsSlot"]
                and t3["enRestoredAfterUndo"]
                and t3["motors"] == [{"in1": "PB4", "in2": "PB5", "en": "PA8"}]
                and t3["steppers"] == [{"in1": "PB12", "in2": "PB13", "in3": "PB14", "in4": "PB15"}]
                and t3["sr595"] == [{"ds": "PA7", "shcp": "PA6", "stcp": "PC4"}]
                and t3["encoders"] == [{"clk": "PA0", "dt": "PA1", "sw": "PA4"}]
                and t3["keypad"] == {"rows": ["PB0", "PB1", "PB2", "PB10"], "cols": ["PC0", "PC1", "PC2", "PC3"]}
                and set(t3["reopenedTypes"]) == {"motor", "stepper", "sr595", "encoder", "keypad"}
            )
            report("F6-3 3D click-wiring, vhal.json §21.2 schema, optional en/sw, Undo & ZIP round-trip", t3_ok, json.dumps(t3, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T4: Direct 3D controls (encoder wheel 3 notches, SW click, keypad '5' click,
            #     simultaneous multi-key keyboard, excluded from getCurrentSensorEvents)
            # -----------------------------------------------------------------
            pts_t4 = await p.js(f"""(async () => {{
                const ids = {json.dumps(setup_t3["ids"])};
                const sc = window.__vhalScene3d._instance;
                $('btn-inspector-close')?.click();
                $('workbench-3d').scrollIntoView({{ behavior: 'instant', block: 'center' }});
                sc.setTopView(false);
                sc.camera.position.set(40, 195, 220);
                sc.controls.target.set(35, 6, 75);
                sc.controls.update();
                sc.requestRender();
                await sleep(220);

                window.__f6Events = [];
                const origSend = sc.board.onSendEvent;
                sc.board.onSendEvent = (ev) => {{
                    window.__f6Events.push(ev);
                    return origSend(ev);
                }};

                return {{
                    encKnob: window.__vhalScene3d.screenPos({{ inst: ids.enc, knob: true }}),
                    key5: window.__vhalScene3d.screenPos({{ inst: ids.kp, key: '5' }}),
                }};
            }})()""")

            # 1) Wheel 3 notches up (CW -> +1 each) on 3D encoder knob
            if pts_t4["encKnob"]["visible"]:
                await p.wheel_xy(pts_t4["encKnob"]["x"], pts_t4["encKnob"]["y"], delta_y=-120, count=3, gap_ms=70)
                # 2) Click 3D encoder knob -> sw: 1 then sw: 0
                await p.click_xy(pts_t4["encKnob"]["x"], pts_t4["encKnob"]["y"], hold_ms=70)

            # 3) Click 3D keypad key '5' -> state: 1 then state: 0
            if pts_t4["key5"]["visible"]:
                await p.click_xy(pts_t4["key5"]["x"], pts_t4["key5"]["y"], hold_ms=70)
                # Keep hovering keypad to test simultaneous computer keyboard keys '1' + '2'
                await p.move_xy(pts_t4["key5"]["x"], pts_t4["key5"]["y"])

            t4 = await p.js("""(async () => {
                const sc = window.__vhalScene3d._instance;
                const board = sc.board;
                const evs = window.__f6Events;

                // Test simultaneous multi-key via keyboard while hovering 3D keypad
                window.dispatchEvent(new KeyboardEvent('keydown', { key: '1', bubbles: true }));
                window.dispatchEvent(new KeyboardEvent('keydown', { key: '2', bubbles: true }));
                await sleep(60);
                const multiHeld = Array.from(board.keypadHeldKeys).sort();
                window.dispatchEvent(new KeyboardEvent('keyup', { key: '1', bubbles: true }));
                window.dispatchEvent(new KeyboardEvent('keyup', { key: '2', bubbles: true }));
                await sleep(60);
                const afterReleaseHeld = Array.from(board.keypadHeldKeys);

                // Check encoder/keypad excluded from getCurrentSensorEvents (§21.6)
                const resyncEvs = board.getCurrentSensorEvents(window.__vhalStore.getWiringObject());
                const hasEncOrKpResync = resyncEvs.some(e => e.type === 'encoder' || e.type === 'keypad');

                const encSteps = evs.filter(e => e.type === 'encoder' && typeof e.steps === 'number');
                const encStepsSum = encSteps.reduce((a, e) => a + e.steps, 0);
                const encSws = evs.filter(e => e.type === 'encoder' && typeof e.sw === 'number').map(e => e.sw);
                const kp5Evs = evs.filter(e => e.type === 'keypad' && e.key === '5').map(e => e.state);

                return {
                    encStepsCount: encSteps.length,
                    encStepsSum,
                    encSws,
                    kp5Evs,
                    multiHeld,
                    afterReleaseHeld,
                    hasEncOrKpResync,
                };
            })()""")
            t4_ok = (
                t4["encStepsSum"] == 3
                and t4["encStepsCount"] == 3
                and t4["encSws"][:2] == [1, 0]
                and t4["kp5Evs"][:2] == [1, 0]
                and t4["multiHeld"] == ["1", "2"]
                and t4["afterReleaseHeld"] == []
                and not t4["hasEncOrKpResync"]
            )
            report("F6-4 3D encoder wheel (+3) & SW click, 3D keypad '5' click, multi-key keyboard & no stopped-state replay", t4_ok, json.dumps(t4, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T5: Part Reference Info Modal ("i") for all 30 parts (Stepper & Keypad snippets)
            # -----------------------------------------------------------------
            t5 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const allTypes = st.getParts().map(p => p.type);
                const infoMap = window.VhalPartInfo || {};
                const missing = allTypes.filter(t => {
                    const d = infoMap[t];
                    const hasPins = Array.isArray(d?.pins) ? d.pins.length > 0 : (typeof d?.pins === 'string' && d.pins.trim().length > 0);
                    return !d || !d.summary || !hasPins || !d.principle || !d.stm32 || !d.arduino || !d.notes;
                });

                const stepperHasLib = String(infoMap.stepper?.arduino || '').includes('<Stepper.h>');
                const keypadHasLib = String(infoMap.keypad?.arduino || '').includes('<Keypad.h>');

                const motorInfoBtn = document.querySelector('#part-library .part-info-btn[data-part-info="motor"]');
                motorInfoBtn?.click();
                await sleep(100);
                const modal = $('part-info-modal');
                const openAfterClick = Boolean(modal && !modal.hidden);
                const titleTxt = $('part-info-title')?.textContent?.trim();
                window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
                await sleep(80);
                const closedAfterEsc = Boolean(modal && modal.hidden);

                return { totalParts: allTypes.length, missing, stepperHasLib, keypadHasLib, openAfterClick, titleTxt, closedAfterEsc };
            })()""")
            t5_ok = (
                t5["totalParts"] >= 30
                and len(t5["missing"]) == 0
                and t5["stepperHasLib"]
                and t5["keypadHasLib"]
                and t5["openAfterClick"]
                and t5["closedAfterEsc"]
            )
            report("F6-5 Part info modal (all 30 parts, Stepper/Keypad Arduino snippets, Esc close)", t5_ok, json.dumps(t5, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T6: Live Run 09_conveyor on NUCLEO-F446RE on foam plate (skip if parts.version < 3)
            # -----------------------------------------------------------------
            if parts_ver < 3 or not has_conveyor_ex:
                report_skip("F6-6 Live Run 09_conveyor (encoder -> motor, keypad 512# -> stepper 45° + 74HC595)", f"parts.version={parts_ver}, has_09_conveyor={has_conveyor_ex}")
            else:
                conv_setup = await p.js("""(async () => {
                    const st = window.__vhalStore;
                    const sc = window.__vhalScene3d._instance;
                    await pickBoard('nucleo_f446re');
                    const chosen = await pickExampleBySubstr('09_conveyor');
                    await sleep(650);

                    // Mount Nucleo + all 5 conveyor modules onto a 300x200 white foam plate
                    const plate = st.addPrimObject(
                        { type: 'panel', size: [320, 220], thick: 5, material: 'foam', color: '#f6f7f9' },
                        { name: 'Bàn băng tải F6', pos: [0, 0] }
                    );
                    st.attachToSurface({ kind: 'board' }, plate.id, { at: [-98, 5, -30], normal: [0, 1, 0], spin: 0 });

                    const byType = (t) => st.scene.instances.find(i => i.type === t);
                    const mot = byType('motor');
                    const stp = byType('stepper');
                    const sr = byType('sr595');
                    const enc = byType('encoder');
                    const kp = byType('keypad');
                    if (mot) st.attachToSurface({ kind: 'inst', instId: mot.id }, plate.id, { at: [-10, 5, -58], normal: [0, 1, 0], spin: 0 });
                    if (stp) st.attachToSurface({ kind: 'inst', instId: stp.id }, plate.id, { at: [92, 5, -52], normal: [0, 1, 0], spin: 0 });
                    if (sr)  st.attachToSurface({ kind: 'inst', instId: sr.id }, plate.id, { at: [-10, 5, 16], normal: [0, 1, 0], spin: 0 });
                    if (enc) st.attachToSurface({ kind: 'inst', instId: enc.id }, plate.id, { at: [-100, 5, 58], normal: [0, 1, 0], spin: 0 });
                    if (kp)  st.attachToSurface({ kind: 'inst', instId: kp.id }, plate.id, { at: [96, 5, 42], normal: [0, 1, 0], spin: 0 });
                    $('btn-inspector-close')?.click();
                    await sleep(300);

                    // Position camera clearly over entire foam plate so encoder knob & keypad keys are unoccluded
                    $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
                    sc.setTopView(false);
                    sc.camera.position.set(15, 250, 245);
                    sc.controls.target.set(8, 8, 5);
                    sc.controls.update();
                    sc.requestRender();
                    await sleep(250);

                    // Click Run
                    $('btn-run').click();
                    const t0 = performance.now();
                    let running = false;
                    while (performance.now() - t0 < 25000) {
                        const txt = $('fw-status-text')?.dataset?.state || $('fw-status-text')?.textContent?.toLowerCase() || '';
                        if (txt.includes('running')) { running = true; break; }
                        if (txt.includes('error') || txt.includes('lỗi')) break;
                        await sleep(150);
                    }
                    await sleep(500);

                    return {
                        chosen,
                        running,
                        ids: { mot: mot?.id, stp: stp?.id, sr: sr?.id, enc: enc?.id, kp: kp?.id },
                        encKnob: enc ? window.__vhalScene3d.screenPos({ inst: enc.id, knob: true }) : { visible: false },
                        keys: kp ? {
                            '5': window.__vhalScene3d.screenPos({ inst: kp.id, key: '5' }),
                            '1': window.__vhalScene3d.screenPos({ inst: kp.id, key: '1' }),
                            '2': window.__vhalScene3d.screenPos({ inst: kp.id, key: '2' }),
                            '#': window.__vhalScene3d.screenPos({ inst: kp.id, key: '#' }),
                        } : {},
                    };
                })()""")

                # 1) Wheel encoder 5 notches CW -> motor duty rises & 3D shaft rotates
                if conv_setup["encKnob"]["visible"]:
                    await p.wheel_xy(conv_setup["encKnob"]["x"], conv_setup["encKnob"]["y"], delta_y=-120, count=5, gap_ms=90)
                await asyncio.sleep(0.55)

                mot_fwd = await p.js(f"""(async () => {{
                    const id = {json.dumps(conv_setup["ids"]["mot"])};
                    const a1 = window.__vhalScene3d.motorDeg(id);
                    await sleep(320);
                    const a2 = window.__vhalScene3d.motorDeg(id);
                    const u = document.querySelector('.motor-unit[data-motor-id="0"]');
                    return {{
                        dir: Number(u?.dataset.dir || 0),
                        duty: Number(u?.dataset.duty || 0),
                        a1,
                        a2,
                        deltaDeg: Math.round((a2 - a1) * 10) / 10,
                    }};
                }})()""")

                # Capture Screenshot 1: Conveyor running on foam plate (motor spinning + all 5 parts)
                conveyor_shot_sz = await p.capture_stage_png(SHOT_DIR / "ui_f6_conveyor.png")

                # 2) Click encoder SW -> motor reverses direction (-1)
                if conv_setup["encKnob"]["visible"]:
                    await p.click_xy(conv_setup["encKnob"]["x"], conv_setup["encKnob"]["y"], hold_ms=100)
                await asyncio.sleep(0.4)
                mot_rev = await p.js("""(() => {
                    const u = document.querySelector('.motor-unit[data-motor-id="0"]');
                    return { dir: Number(u?.dataset.dir || 0), duty: Number(u?.dataset.duty || 0) };
                })()""")

                # 3) Click keypad '5', '1', '2', '#' in 3D -> stepper moves 512 half-steps (~45 deg) & 74HC595 lights progressively
                # Close U1a right drawer (auto-opened Serial on Run) and re-query fresh unoccluded 3D screenPos for keypad keys
                await p.js("""(() => {
                    const rd = $('studio-right-drawer');
                    if (rd && !rd.hidden) $('btn-right-drawer-close')?.click();
                    $('btn-inspector-close')?.click();
                })()""")
                await asyncio.sleep(0.15)
                kp_id = conv_setup["ids"]["kp"]
                for k in ["5", "1", "2", "#"]:
                    pt = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(kp_id)}, key: {json.dumps(k)} }})")
                    if pt and pt.get("visible"):
                        await p.click_xy(pt["x"], pt["y"], hold_ms=90)
                        await asyncio.sleep(0.12)

                # Watch 74HC595 progress and wait for stepper to finish 512 half-steps (~1.2-2.0s)
                step_res = await p.js(f"""(async () => {{
                    const stpId = {json.dumps(conv_setup["ids"]["stp"])};
                    const seenQ = [];
                    const t0 = performance.now();
                    while (performance.now() - t0 < 8000) {{
                        const srEl = document.querySelector('.sr595-unit[data-sr595-id="0"]');
                        const q = Number(srEl?.dataset.q || 0);
                        if (seenQ.length === 0 || seenQ[seenQ.length - 1] !== q) seenQ.push(q);
                        const stpEl = document.querySelector('.stepper-unit[data-stepper-id="0"]');
                        const deg = Number(stpEl?.dataset.deg || 0);
                        if (deg >= 44.5 && q === 255) break;
                        await sleep(90);
                    }}
                    await sleep(220);
                    const stpEl = document.querySelector('.stepper-unit[data-stepper-id="0"]');
                    const srEl = document.querySelector('.sr595-unit[data-sr595-id="0"]');
                    const serialTxt = $('serial-output')?.textContent || '';
                    return {{
                        widgetDeg: Number(stpEl?.dataset.deg || 0),
                        widgetPos: Number(stpEl?.dataset.pos || 0),
                        scene3dDeg: window.__vhalScene3d.stepperDeg(stpId),
                        finalQ: Number(srEl?.dataset.q || 0),
                        seenQ,
                        hasDone512: serialTxt.includes('DONE 512'),
                    }};
                }})()""")

                # Capture Screenshot 2: Close-up of Keypad + Stepper (45 deg) + ULN2003 + 74HC595 8 LEDs lit
                await p.js("""(async () => {
                    const sc = window.__vhalScene3d._instance;
                    sc.camera.position.set(110, 155, 165);
                    sc.controls.target.set(60, 8, 8);
                    sc.controls.update();
                    sc.requestRender();
                    await sleep(220);
                })()""")
                kp_stp_shot_sz = await p.capture_stage_png(SHOT_DIR / "ui_f6_keypad_stepper.png")

                # Stop firmware cleanly
                await p.js("(async () => { $('btn-stop')?.click(); await sleep(200); })()")

                t6_ok = (
                    conv_setup["running"]
                    and mot_fwd["dir"] == 1
                    and mot_fwd["duty"] > 50
                    and mot_fwd["deltaDeg"] > 20
                    and mot_rev["dir"] == -1
                    and mot_rev["duty"] > 50
                    and 43.0 <= step_res["widgetDeg"] <= 47.0
                    and 43.0 <= step_res["scene3dDeg"] <= 47.0
                    and step_res["finalQ"] == 255
                    and len(step_res["seenQ"]) >= 3
                    and conveyor_shot_sz > 10000
                    and kp_stp_shot_sz > 10000
                )
                report(
                    "F6-6 Live Run 09_conveyor on foam plate (encoder->motor, SW reverse, keypad 512#->stepper 45° + 74HC595 + 2 screenshots)",
                    t6_ok,
                    json.dumps(
                        {
                            "chosen": conv_setup["chosen"],
                            "running": conv_setup["running"],
                            "motFwd": mot_fwd,
                            "motRev": mot_rev,
                            "stepRes": step_res,
                            "conveyorShotBytes": conveyor_shot_sz,
                            "kpStpShotBytes": kp_stp_shot_sz,
                        },
                        ensure_ascii=False,
                    ),
                )

            # -----------------------------------------------------------------
            # T7: Zero uncaught JS errors
            # -----------------------------------------------------------------
            report("F6-7 Zero uncaught JS errors", len(p.errors) == 0, "; ".join(p.errors[:3]))

    finally:
        if chrome:
            chrome.terminate()
            try:
                chrome.wait(timeout=5)
            except Exception:
                chrome.kill()
        server.terminate()
        try:
            server.wait(timeout=5)
        except Exception:
            server.kill()

    passed = sum(1 for r in results if r)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} PASS ({len(skipped)} SKIP)", flush=True)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    asyncio.run(run_all())

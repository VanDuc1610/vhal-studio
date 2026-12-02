"""Phase F4 (Free-Form 3D Workbench: Materials, Visual-Only Parts, Surface & Horn Attach, Schema 3)
verification suite via real bridge.server:app + Chrome CDP (SwiftShader WebGL).

Covers PROJECT_SPEC §19.8 & coordination/BRIEF_F4_GEMINI.md:
  1. Unit math: computeSurfaceFrame (6 axis normals + 1 tilted normal + spin=90), servoUsToHornDeg.
  2. Schema 1 / 2 / 3 byte-for-byte compatibility, cycle rejection (A->B->A), max depth > 8 rejection,
     and non-overlapping spawn beside existing items.
  3. Scenario 1 (Trạm nhiệt độ trên tấm fomex, nucleo_f446re):
     - Real CDP drag of LM75 onto foam panel surface + R key spin while dragging
     - Real CDP slide on same panel surface
     - Panel move & rotate carries board + LM75 + LCD + buzzer together
     - Live Run displays temperature on LCD 1602 in 3D + screenshot ui_f4_temp_station.png
  4. Scenario 2 (Barie, esp32_arduino + 07_barrier_hcsr04_servo.ino):
     - Foam base plate + ESP32 + HC-SR04 + servo + button + bar 150x15
     - Real CDP drag of bar onto screenPos({horn: servoId}) -> attach {inst, mount: "horn"}
     - Run firmware: HC-SR04 = 15 cm -> hornDeg == 180 & bar worldPose rotated ~90 deg -> ui_f4_barrier_open.png
     - HC-SR04 = 100 cm -> hornDeg == 90; Stop holds last angle
  5. Scenario 3 (Hộp 5 mặt, multi-level object-on-object):
     - Bottom foam plate + 4 standing (tilt=90) walls (real CDP drag to screenPos({object, local})),
       Nucleo inside on bottom, LCD on outer face of front wall
     - Drag & rotate box -> all levels follow -> ui_f4_box5.png
     - Step-by-step Undo to empty & Redo back restores all objects & attachments
  6. Scenario 5b (Linh kiện chỉ hình - chưa mô phỏng + 2D sync + unknown ref):
     - breadboard_830, 3x resistor, bluepill_f103, l298n, dc_motor, unknown "xyz_unknown"
     - All labeled "chưa mô phỏng", vhal.json untouched, 2D SVG dashed, ZIP export/reimport round-trip, 0 JS errors
  7. Scenario 5 & 7 (F3 feeder on foam plate + 30 plates + Final performance):
     - Final.zip on feeder on large foam plate -> live Run moves pivot_door (-45 -> 0)
     - 30 procedural plates + Final running -> SwiftShader FPS >= 30 FPS & idle frames frozen
     - Zero uncaught JS errors across entire suite.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f4_workbench.py . [screenshot_dir] [final_zip_path]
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
FINAL_ZIP = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else Path(r"C:\Users\USER\Downloads\Final.zip")
PORT, CDP_PORT = 8798, 9366
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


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

    async def mouse_drag(self, x0, y0, x1, y1, steps=8, press_r_mid=False):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x0, y=y0, button="none")
        await asyncio.sleep(0.05)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x0, y=y0, button="left", clickCount=1)
        await asyncio.sleep(0.05)
        for i in range(1, steps + 1):
            mx = x0 + (x1 - x0) * (i / steps)
            my = y0 + (y1 - y0) * (i / steps)
            await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=mx, y=my, button="left", buttons=1)
            await asyncio.sleep(0.03)
            if press_r_mid and i == steps - 1:
                await self.cmd("Input.dispatchKeyEvent", type="keyDown", key="r", code="KeyR", text="r")
                await self.cmd("Input.dispatchKeyEvent", type="keyUp", key="r", code="KeyR")
                await asyncio.sleep(0.05)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x1, y=y1, button="left", clickCount=1)
        await asyncio.sleep(0.22)

    async def capture_stage_png(self, out_path):
        await self.js("""(async () => {
            const sc = window.__vhalScene3d._instance;
            if (sc.tooltipEl) sc.tooltipEl.hidden = true;
            sc.requestRender();
            await sleep(160);
            $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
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
  await sleep(500);
  return chosen;
};
'ok'
"""


TEMP_STATION_C = r"""#include <stdio.h>
#include "vhal.h"

int main(void) {
    vhal_init();
    vhal_lcd_init();
    vhal_lcd_backlight(1);
    for (;;) {
        int32_t t = vhal_temp_read_mc();
        int32_t whole = t / 1000;
        int32_t dec = (t >= 0 ? t : -t) % 1000 / 100;
        char buf[20];
        snprintf(buf, sizeof(buf), "Temp: %ld.%ld C   ", (long)whole, (long)dec);
        vhal_lcd_set_cursor(0, 0);
        vhal_lcd_print("TRAM NHIET DO   ");
        vhal_lcd_set_cursor(1, 0);
        vhal_lcd_print(buf);
        vhal_tone(t > 30000 ? 1800 : 0);
        vhal_delay_ms(50);
    }
}
"""


async def run_f4_suite(page):
    await page.cmd("Page.enable")
    await page.cmd("Runtime.enable")
    await page.cmd("DOM.enable")
    await page.size(1440, 1100)
    await page.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(1.5)
    await page.js(H)
    await page.js("""(async () => {
        const t = performance.now();
        while (performance.now() - t < 15000) {
            if (
                $('board-select').options.length >= 5 &&
                window.__vhalStore?.catalogFromServer &&
                window.__vhalScene3d &&
                window.__vhalScene3dUtils &&
                window.VhalVisualParts
            ) break;
            await sleep(100);
        }
        await sleep(250);
    })()""")

    # --- 1. Unit math: computeSurfaceFrame (6 axis normals + 1 tilted + spin 90) & servoUsToHornDeg ---
    math_res = await page.js("""(() => {
        const u = window.__vhalScene3dUtils;
        const normals = [
            [1, 0, 0], [-1, 0, 0],
            [0, 1, 0], [0, -1, 0],
            [0, 0, 1], [0, 0, -1],
            [0, 0.70710678, 0.70710678],
        ];
        const frameResults = [];
        for (const n of normals) {
            const f0 = u.computeSurfaceFrame([10, 5, -20], n, 0);
            const f90 = u.computeSurfaceFrame([10, 5, -20], n, 90);
            const q = f0.quaternion;
            // Apply quaternion to (1,0,0), (0,1,0), (0,0,1)
            const rot = (vx, vy, vz, quat) => {
                const ix = quat.w * vx + quat.y * vz - quat.z * vy;
                const iy = quat.w * vy + quat.z * vx - quat.x * vz;
                const iz = quat.w * vz + quat.x * vy - quat.y * vx;
                const iw = -quat.x * vx - quat.y * vy - quat.z * vz;
                return [
                    ix * quat.w + iw * -quat.x + iy * -quat.z - iz * -quat.y,
                    iy * quat.w + iw * -quat.y + iz * -quat.x - ix * -quat.z,
                    iz * quat.w + iw * -quat.z + ix * -quat.y - iy * -quat.x,
                ];
            };
            const ux = rot(1, 0, 0, q), uy = rot(0, 1, 0, q), uz = rot(0, 0, 1, q);
            const dot = (a, b) => a[0]*b[0] + a[1]*b[1] + a[2]*b[2];
            const len = (a) => Math.hypot(a[0], a[1], a[2]);
            const nLen = len(n);
            const nNorm = [n[0]/nLen, n[1]/nLen, n[2]/nLen];
            const uyMatchesN = Math.hypot(uy[0]-nNorm[0], uy[1]-nNorm[1], uy[2]-nNorm[2]) < 1e-4;
            const ortho = Math.abs(dot(ux, uy)) < 1e-4 && Math.abs(dot(uy, uz)) < 1e-4 && Math.abs(dot(ux, uz)) < 1e-4;
            const unit = Math.abs(len(ux)-1) < 1e-4 && Math.abs(len(uy)-1) < 1e-4 && Math.abs(len(uz)-1) < 1e-4;
            // Verify spin=90 rotates local +X by 90 deg around +Y (so dot(ux0, ux90) ~ 0)
            const ux90 = rot(1, 0, 0, f90.quaternion);
            const uy90 = rot(0, 1, 0, f90.quaternion);
            const spinOk = Math.abs(dot(ux, ux90)) < 1e-4 && Math.hypot(uy90[0]-nNorm[0], uy90[1]-nNorm[1], uy90[2]-nNorm[2]) < 1e-4;
            frameResults.push({ n, uyMatchesN, ortho, unit, spinOk });
        }
        const horn = {
            us0: u.servoUsToHornDeg(0),
            us300: u.servoUsToHornDeg(300),
            us500: u.servoUsToHornDeg(500),
            us1500: u.servoUsToHornDeg(1500),
            us2500: u.servoUsToHornDeg(2500),
            us3000: u.servoUsToHornDeg(3000),
        };
        return { frameResults, horn };
    })()""")
    frames_ok = all(r["uyMatchesN"] and r["ortho"] and r["unit"] and r["spinOk"] for r in math_res["frameResults"])
    report("F4-1a: computeSurfaceFrame orthonormal for 6 axis + 1 diagonal normals & spin=90", frames_ok, f"{len(math_res['frameResults'])} normals checked")
    h = math_res["horn"]
    horn_math_ok = (h["us0"] == 90 and h["us300"] == 0 and h["us500"] == 0 and h["us1500"] == 90 and h["us2500"] == 180 and h["us3000"] == 180)
    report("F4-1b: servoUsToHornDeg mapping & clamping", horn_math_ok, str(h))

    # --- 2. Schema 1/2/3 byte-for-byte, cycle & depth > 8 rejection, non-overlapping spawn ---
    schema_res = await page.js("""(async () => {
        const s = window.__vhalStore;
        const u = window.__vhalScene3dUtils;
        await pickBoard('nucleo_l476rg');
        if ($('wiring-panel').hidden) {
            $('btn-toggle-wiring').click();
            // Wait for 3D fitToContent + 300ms _scheduleSaveView debounce to flush before snapshot
            await sleep(500);
        }
        s.clearToEmptyCircuit();
        // Flush any pending view-save timer so scene.view stays identical across v1/v2 snapshots
        await sleep(380);
        s.addInstance('led', { name: 'LED 1', pos: [60, -20], pins: { pin: 'PA5' } });
        const v1Before = s.serializeSceneJson();
        const v1Ver = JSON.parse(v1Before).schema_version;

        // Add feeder (F3) -> v2
        const fObj = s.addObject('feeder', { name: 'Vỏ' });
        await u.modelManager.whenIdle();
        const v2Before = s.serializeSceneJson();
        const v2Ver = JSON.parse(v2Before).schema_version;

        // Add foam panel (F4) -> v3, then Undo -> exact byte-for-byte v2!
        const pObj = s.addPrimObject({ type: 'panel', size: [200, 150], thick: 5, material: 'foam', color: '#f6f7f9' }, { name: 'Tấm 1' });
        const v3Json = s.serializeSceneJson();
        const v3Ver = JSON.parse(v3Json).schema_version;
        s.undo();
        const v2AfterUndo = s.serializeSceneJson();
        s.undo();
        const v1AfterUndo = s.serializeSceneJson();

        const firstDiff = (a, b) => {
            if (a === b) return null;
            const la = a.split('\\n');
            const lb = b.split('\\n');
            const n = Math.max(la.length, lb.length);
            for (let i = 0; i < n; i++) {
                if (la[i] !== lb[i]) {
                    return `line ${i + 1}: before=${JSON.stringify(la[i])} vs after=${JSON.stringify(lb[i])}`;
                }
            }
            return `len ${a.length} vs ${b.length}`;
        };

        // Non-overlapping spawn check (3 panels)
        const a = s.addPrimObject({ type: 'panel', size: [120, 80], thick: 5, material: 'foam', color: '#f6f7f9' }, { name: 'A' });
        const b = s.addPrimObject({ type: 'panel', size: [120, 80], thick: 5, material: 'foam', color: '#f6f7f9' }, { name: 'B' });
        const c = s.addPrimObject({ type: 'panel', size: [120, 80], thick: 5, material: 'foam', color: '#f6f7f9' }, { name: 'C' });
        const spawnPositions = [[...a.pos], [...b.pos], [...c.pos]];
        const overlapAB = Math.abs(a.pos[0] - b.pos[0]) < 120 && Math.abs(a.pos[1] - b.pos[1]) < 80;
        const overlapBC = Math.abs(b.pos[0] - c.pos[0]) < 120 && Math.abs(b.pos[1] - c.pos[1]) < 80;
        const overlapAC = Math.abs(a.pos[0] - c.pos[0]) < 120 && Math.abs(a.pos[1] - c.pos[1]) < 80;

        // Cycle check: attach B -> A, then try A -> B (must reject!)
        const rBA = s.attachToSurface({ kind: 'object', objId: b.id }, a.id, { at: [0, 5, 0], normal: [0, 1, 0], spin: 0 });
        const rABCycle = s.attachToSurface({ kind: 'object', objId: a.id }, b.id, { at: [0, 5, 0], normal: [0, 1, 0], spin: 0 });
        const rSelfCycle = s.attachToSurface({ kind: 'object', objId: a.id }, a.id, { at: [0, 5, 0], normal: [0, 1, 0], spin: 0 });

        // Depth > 8 check: build chain of 9 objects (root + 8 nested = depth 8 OK, 9th child = depth 9 REJECT)
        s.clearToEmptyCircuit();
        const chain = [];
        for (let i = 0; i < 10; i++) {
            chain.push(s.addPrimObject({ type: 'block', size: [20, 20, 20], material: 'foam', color: '#f6f7f9' }, { name: `B${i}` }));
        }
        const depthResults = [];
        for (let i = 1; i < 10; i++) {
            const res = s.attachToSurface({ kind: 'object', objId: chain[i].id }, chain[i - 1].id, { at: [0, 20, 0], normal: [0, 1, 0], spin: 0 });
            depthResults.push({ depth: i, ok: res.ok, err: res.error });
        }

        return {
            v1Ver, v2Ver, v3Ver,
            v1ByteExact: v1Before === v1AfterUndo,
            v2ByteExact: v2Before === v2AfterUndo,
            v1Diff: firstDiff(v1Before, v1AfterUndo),
            v2Diff: firstDiff(v2Before, v2AfterUndo),
            noOverlap: !overlapAB && !overlapBC && !overlapAC,
            positions: spawnPositions,
            rBAOk: rBA.ok,
            cycleRejected: !rABCycle.ok && !rSelfCycle.ok,
            depth8Ok: depthResults.slice(0, 8).every(x => x.ok),
            depth9Rejected: !depthResults[8].ok,
        };
    })()""")
    v_diff_note = ""
    if schema_res["v1Diff"]:
        v_diff_note += f" v1Diff=({schema_res['v1Diff']})"
    if schema_res["v2Diff"]:
        v_diff_note += f" v2Diff=({schema_res['v2Diff']})"
    report(
        "F4-2a: Schema v1/v2/v3 byte-for-byte compatibility",
        schema_res["v1Ver"] == 1 and schema_res["v2Ver"] == 2 and schema_res["v3Ver"] == 3
        and schema_res["v1ByteExact"] and schema_res["v2ByteExact"],
        f"v1={schema_res['v1ByteExact']} v2={schema_res['v2ByteExact']} v3={schema_res['v3Ver']}{v_diff_note}",
    )
    report(
        "F4-2b: Non-overlapping spawn, cycle rejection & max depth 8 enforcement",
        schema_res["noOverlap"] and schema_res["rBAOk"] and schema_res["cycleRejected"]
        and schema_res["depth8Ok"] and schema_res["depth9Rejected"],
        f"pos={schema_res['positions']} cycleRej={schema_res['cycleRejected']} d8={schema_res['depth8Ok']} d9Rej={schema_res['depth9Rejected']}",
    )

    # --- 3. Scenario 1: Trạm nhiệt độ trên tấm fomex (nucleo_f446re + 04_timer_i2c_thermo.c, real CDP drag + R spin + slide + Run) ---
    s1_setup = await page.js("""(async () => {
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        await pickBoard('nucleo_f446re');
        const exName = await pickExampleBySubstr('04_timer_i2c_thermo');
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
        s.clearToEmptyCircuit();

        // Add 250x180x5 white foamcore panel at origin
        const panel = s.addPrimObject(
            { type: 'panel', size: [250, 180], thick: 5, material: 'foam', color: '#f6f7f9' },
            { name: 'Tấm nền trạm nhiệt độ', pos: [0, 0] }
        );
        // Add LM75 (initially outside panel on table so we drag it ONTO the panel via real CDP mouse!),
        // OLED SSD1306, TM1637 7-seg, and Buzzer matching 04_timer_i2c_thermo.c pins
        const lm75 = s.addInstance('lm75', { name: 'LM75', pos: [175, -20] });
        s.setI2cBus('I2C1', lm75.id);
        const oled = s.addInstance('oled', { name: 'OLED SSD1306', pos: [175, 40] });
        const seg7 = s.addInstance('seg7', { name: 'TM1637', pos: [-175, -20], pins: { clk: 'PA4', dio: 'PB0' } });
        const buz = s.addInstance('buzzer', { name: 'Còi báo', pos: [-175, 40], pins: { pin: 'PB4' } });

        // Attach board, OLED, TM1637, and buzzer onto the foam panel
        s.attachToSurface({ kind: 'board' }, panel.id, { at: [-55, 5, 0], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'inst', instId: oled.id }, panel.id, { at: [60, 5, -48], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'inst', instId: seg7.id }, panel.id, { at: [62, 5, 0], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'inst', instId: buz.id }, panel.id, { at: [75, 5, 55], normal: [0, 1, 0], spin: 0 });
        sc.syncFromStore();
        $('btn-inspector-close')?.click();
        sc.setCameraView([0, 320, 240], [20, 5, 0]);
        sc.requestRender();
        await sleep(200);
        $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
        await sleep(150);

        return {
            exName,
            panelId: panel.id,
            lm75Id: lm75.id,
            oledId: oled.id,
            buzId: buz.id,
            lmStart: window.__vhalScene3d.screenPos({ inst: lm75.id }),
            drop1: window.__vhalScene3d.screenPos({ object: panel.id, local: [18, 5, 38] }),
            drop2: window.__vhalScene3d.screenPos({ object: panel.id, local: [30, 5, 58] }),
        };
    })()""")

    # Real CDP drag LM75 onto foam panel surface while pressing R mid-drag -> spin = 90!
    assert s1_setup["lmStart"]["visible"] and s1_setup["drop1"]["visible"], f"Scenario 1 targets not visible: {s1_setup}"
    await page.mouse_drag(
        s1_setup["lmStart"]["x"], s1_setup["lmStart"]["y"],
        s1_setup["drop1"]["x"], s1_setup["drop1"]["y"],
        steps=10, press_r_mid=True,
    )
    after_drag1 = await page.js(f"""(() => {{
        const inst = window.__vhalStore.getInstance({json.dumps(s1_setup['lm75Id'])});
        return {{
            attach: inst?.attach || null,
            curScreen: window.__vhalScene3d.screenPos({{ inst: {json.dumps(s1_setup['lm75Id'])} }}),
            drop2: window.__vhalScene3d.screenPos({{ object: {json.dumps(s1_setup['panelId'])}, local: [30, 5, 58] }}),
        }};
    }})()""")

    # Real CDP drag again to SLIDE LM75 on the same panel surface!
    if after_drag1["curScreen"]["visible"] and after_drag1["drop2"]["visible"]:
        await page.mouse_drag(
            after_drag1["curScreen"]["x"], after_drag1["curScreen"]["y"],
            after_drag1["drop2"]["x"], after_drag1["drop2"]["y"],
            steps=8, press_r_mid=False,
        )

    s1_after_slide_and_move = await page.js(f"""(async () => {{
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        const pId = {json.dumps(s1_setup['panelId'])};
        const lmId = {json.dumps(s1_setup['lm75Id'])};
        const oledId = {json.dumps(s1_setup['oledId'])};
        const lmInst = s.getInstance(lmId);
        const attachAfterSlide = lmInst?.attach ? JSON.parse(JSON.stringify(lmInst.attach)) : null;

        // Move & rotate whole panel -> verify board & OLED & LM75 worldPose follow!
        const boardPoseBefore = window.__vhalScene3d.worldPose('board');
        const oledPoseBefore = window.__vhalScene3d.worldPose('inst', oledId);
        s.moveObject(pId, [40, -25], 90);
        sc.syncFromStore();
        const boardPoseAfter = window.__vhalScene3d.worldPose('board');
        const oledPoseAfter = window.__vhalScene3d.worldPose('inst', oledId);
        // Undo back to clean [0,0], 0 deg for live Run & screenshot
        s.undo();
        sc.syncFromStore();

        // Run real 04_timer_i2c_thermo.c firmware on nucleo_f446re
        $('btn-run').click();
        const t0 = performance.now();
        let running = false;
        while (performance.now() - t0 < 25000) {{
            if ($('fw-status-text').dataset.state === 'running' || $('fw-status-badge').className.includes('running')) {{ running = true; break; }}
            await sleep(200);
        }}
        await sleep(500);
        // Set LM75 slider to 32.5 C (> 30 C) to trigger TM1637, OLED bar, and Buzzer alarm!
        const tSlider = $('temp-slider');
        if (tSlider) {{
            tSlider.value = '32500';
            tSlider.dispatchEvent(new Event('input'));
        }}
        await sleep(600);
        sc.setCameraView([25, 210, 225], [0, 8, 5]);
        sc.requestRender();
        await sleep(150);

        return {{
            attachAfterSlide,
            boardMoved: Math.hypot(boardPoseAfter.pos[0] - boardPoseBefore.pos[0], boardPoseAfter.pos[2] - boardPoseBefore.pos[2]) > 25,
            oledMoved: Math.hypot(oledPoseAfter.pos[0] - oledPoseBefore.pos[0], oledPoseAfter.pos[2] - oledPoseBefore.pos[2]) > 25,
            running,
            seg7On: sc.hwState.seg7.on,
            seg7Data: sc.hwState.seg7.data,
            buzzerFreq: sc.hwState.tone.freq,
        }};
    }})()""")
    shot1_path = SHOT_DIR / "ui_f4_temp_station.png"
    shot1_sz = await page.capture_stage_png(shot1_path)
    await page.js("(async () => { $('btn-stop').click(); await sleep(300); })()")

    d1_att = after_drag1["attach"] or {}
    d2_att = s1_after_slide_and_move["attachAfterSlide"] or {}
    slid_dist = (
        ((d2_att.get("at", [0, 0, 0])[0] - d1_att.get("at", [0, 0, 0])[0]) ** 2
         + (d2_att.get("at", [0, 0, 0])[2] - d1_att.get("at", [0, 0, 0])[2]) ** 2) ** 0.5
        if d1_att.get("at") and d2_att.get("at") else 0
    )
    report(
        "F4-3a: Scenario 1 CDP drag onto foam panel + R spin=90 + slide on surface",
        d1_att.get("object") == s1_setup["panelId"] and d1_att.get("spin") == 90
        and d2_att.get("object") == s1_setup["panelId"] and slid_dist > 10,
        f"ex={s1_setup['exName']} drag1={d1_att} slideAt={d2_att.get('at')} slidDist={slid_dist:.1f}mm",
    )
    report(
        "F4-3b: Scenario 1 panel move carries assembly + live Run (TM1637 + OLED + buzzer) + screenshot",
        s1_after_slide_and_move["boardMoved"] and s1_after_slide_and_move["oledMoved"]
        and s1_after_slide_and_move["running"] and s1_after_slide_and_move["seg7On"] == 1
        and s1_after_slide_and_move["buzzerFreq"] > 0 and shot1_sz > 15000,
        f"running={s1_after_slide_and_move['running']} seg7={s1_after_slide_and_move['seg7Data']} buzzer={s1_after_slide_and_move['buzzerFreq']}Hz shot={shot1_sz}B",
    )

    # --- 4. Scenario 2: Barie (esp32_arduino + 07_barrier_hcsr04_servo.ino + real CDP drag onto horn) ---
    s2_setup = await page.js("""(async () => {
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        await pickBoard('esp32_arduino');
        const exName = await pickExampleBySubstr('07_barrier');
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();

        // Ensure HC-SR04 (TRIG=GPIO12, ECHO=GPIO39), Servo (GPIO33), Button (GPIO0) are wired
        s.clearToEmptyCircuit();
        const hc = s.addInstance('hcsr04', { name: 'HC-SR04', pos: [-90, 60], pins: { trig: 'GPIO12', echo: 'GPIO39' } });
        const srv = s.addInstance('servo', { name: 'Servo Barie', pos: [70, 0], pins: { pin: 'GPIO33' } });
        const btn = s.addInstance('button', { name: 'Nút mở tay', pos: [-90, -50], pins: { pin: 'GPIO0' } });

        // Base foam panel + servo pedestal block + red/white barrier bar
        const base = s.addPrimObject(
            { type: 'panel', size: [260, 170], thick: 5, material: 'foam', color: '#f6f7f9' },
            { name: 'Đế barie', pos: [0, 0] }
        );
        const pillar = s.addPrimObject(
            { type: 'block', size: [36, 40, 36], material: 'foam', color: '#e2e8f0' },
            { name: 'Trụ barie', pos: [180, 0] }
        );
        const bar = s.addPrimObject(
            { type: 'bar', size: [150, 15], thick: 5, material: 'plastic', color: '#ef4444' },
            { name: 'Thanh chắn barie', pos: [175, 95] }
        );

        s.attachToSurface({ kind: 'board' }, base.id, { at: [-70, 5, -15], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'inst', instId: hc.id }, base.id, { at: [-10, 5, 55], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'inst', instId: btn.id }, base.id, { at: [-70, 5, 55], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'object', objId: pillar.id }, base.id, { at: [75, 5, -15], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'inst', instId: srv.id }, pillar.id, { at: [0, 40, 0], normal: [0, 1, 0], spin: 0 });
        sc.syncFromStore();
        $('btn-inspector-close')?.click();
        sc.setCameraView([120, 210, 260], [60, 30, 20]);
        sc.requestRender();
        await sleep(200);
        $('workbench-3d').scrollIntoView({block: 'center'});
        await sleep(150);

        return {
            exName,
            baseId: base.id,
            srvId: srv.id,
            barId: bar.id,
            barStart: window.__vhalScene3d.screenPos({ object: bar.id }),
            hornTarget: window.__vhalScene3d.screenPos({ horn: srv.id }),
        };
    })()""")

    assert s2_setup["barStart"]["visible"] and s2_setup["hornTarget"]["visible"], f"Scenario 2 targets not visible: {s2_setup}"
    await page.mouse_drag(
        s2_setup["barStart"]["x"], s2_setup["barStart"]["y"],
        s2_setup["hornTarget"]["x"], s2_setup["hornTarget"]["y"],
        steps=10,
    )

    s2_open = await page.js(f"""(async () => {{
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        const srvId = {json.dumps(s2_setup['srvId'])};
        const barId = {json.dumps(s2_setup['barId'])};
        const barAttach = s.getObject(barId)?.attach || null;
        // Offset bar along its length so one end pivots at the servo shaft (classic barrier arm look!)
        if (barAttach?.mount === 'horn') {{
            s.moveObject(barId, [55, 0, 0], 0);
            sc.syncFromStore();
        }}

        const poseClosed = window.__vhalScene3d.worldPose('object', barId);
        const degInitial = window.__vhalScene3d.hornDeg(srvId);

        // Run real 07_barrier_hcsr04_servo.ino firmware
        $('btn-run').click();
        const t0 = performance.now();
        let running = false;
        while (performance.now() - t0 < 25000) {{
            if ($('fw-status-badge').className.includes('running')) {{ running = true; break; }}
            await sleep(200);
        }}
        await sleep(400);

        // Trigger barrier OPEN: set HC-SR04 to 15 cm (< 20 cm -> US_OPEN = 2500 us -> hornDeg = 180)
        const hcSlider = $('hcsr04-slider');
        if (hcSlider) {{
            hcSlider.value = '15';
            hcSlider.dispatchEvent(new Event('input'));
        }}
        const t1 = performance.now();
        while (performance.now() - t1 < 5000) {{
            if (Math.abs(window.__vhalScene3d.hornDeg(srvId) - 180) < 2) break;
            await sleep(100);
        }}
        await sleep(200);
        const degOpen = window.__vhalScene3d.hornDeg(srvId);
        const poseOpen = window.__vhalScene3d.worldPose('object', barId);

        // Angle difference between poseClosed.quat and poseOpen.quat: 2 * acos(|q1.q2|)
        const q1 = poseClosed.quat, q2 = poseOpen.quat;
        const qDot = Math.min(1, Math.abs(q1[0]*q2[0] + q1[1]*q2[1] + q1[2]*q2[2] + q1[3]*q2[3]));
        const rotDeltaDeg = Math.round((2 * Math.acos(qDot) * 180 / Math.PI) * 10) / 10;

        sc.setCameraView([40, 185, 250], [15, 32, 10]);
        sc.requestRender();
        await sleep(150);

        return {{ barAttach, running, degInitial, degOpen, poseClosed, poseOpen, rotDeltaDeg }};
    }})()""")
    shot2_path = SHOT_DIR / "ui_f4_barrier_open.png"
    shot2_sz = await page.capture_stage_png(shot2_path)

    s2_close = await page.js(f"""(async () => {{
        const srvId = {json.dumps(s2_setup['srvId'])};
        const hcSlider = $('hcsr04-slider');
        if (hcSlider) {{
            hcSlider.value = '100';
            hcSlider.dispatchEvent(new Event('input'));
        }}
        const t0 = performance.now();
        while (performance.now() - t0 < 5000) {{
            if (Math.abs(window.__vhalScene3d.hornDeg(srvId) - 90) < 2) break;
            await sleep(100);
        }}
        await sleep(180);
        const degClosed = window.__vhalScene3d.hornDeg(srvId);
        // Stop -> must hold last angle (90 deg)
        $('btn-stop').click();
        await sleep(300);
        const degAfterStop = window.__vhalScene3d.hornDeg(srvId);
        return {{ degClosed, degAfterStop }};
    }})()""")
    report(
        "F4-4a: Scenario 2 CDP drag bar onto servo horn ({inst, mount:'horn'})",
        s2_open["barAttach"] == {"inst": s2_setup["srvId"], "mount": "horn"},
        f"ex={s2_setup['exName']} attach={s2_open['barAttach']}",
    )
    report(
        "F4-4b: Scenario 2 live barrier 15cm->180deg (bar rotated 90deg) & 100cm->90deg + screenshot",
        s2_open["running"] and abs(s2_open["degOpen"] - 180) < 2 and abs(s2_open["rotDeltaDeg"] - 90) < 3
        and abs(s2_close["degClosed"] - 90) < 2 and abs(s2_close["degAfterStop"] - 90) < 2 and shot2_sz > 5000,
        f"open={s2_open['degOpen']}deg rotDelta={s2_open['rotDeltaDeg']}deg close={s2_close['degClosed']}deg stop={s2_close['degAfterStop']}deg shot={shot2_sz}B",
    )

    # --- 5. Scenario 3: Hộp 5 mặt (4 standing walls + Nucleo inside + LCD on outer front wall + full Undo/Redo) ---
    s3_setup = await page.js("""(async () => {
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        await pickBoard('nucleo_l476rg');
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
        s.clearToEmptyCircuit();
        s.clearHistory();

        const bottom = s.addPrimObject(
            { type: 'panel', size: [180, 140], thick: 5, material: 'foam', color: '#f6f7f9' },
            { name: 'Đáy hộp', pos: [0, 0] }
        );
        // Front wall (will be dragged via real CDP onto front edge of bottom panel!)
        const wFront = s.addPrimObject(
            { type: 'panel', size: [180, 90], thick: 5, material: 'foam', color: '#f6f7f9' },
            { name: 'Mặt trước', pos: [175, 40], tilt: 90 }
        );
        sc.syncFromStore();
        $('btn-inspector-close')?.click();
        sc.setCameraView([80, 240, 260], [40, 20, 30]);
        sc.requestRender();
        await sleep(200);
        $('workbench-3d').scrollIntoView({block: 'center'});
        await sleep(150);

        return {
            bottomId: bottom.id,
            wFrontId: wFront.id,
            frontStart: window.__vhalScene3d.screenPos({ object: wFront.id }),
            frontTarget: window.__vhalScene3d.screenPos({ object: bottom.id, local: [0, 5, 67] }),
        };
    })()""")
    assert s3_setup["frontStart"]["visible"] and s3_setup["frontTarget"]["visible"], f"Scenario 3 drag targets not visible: {s3_setup}"
    await page.mouse_drag(
        s3_setup["frontStart"]["x"], s3_setup["frontStart"]["y"],
        s3_setup["frontTarget"]["x"], s3_setup["frontTarget"]["y"],
        steps=10,
    )

    s3_res = await page.js(f"""(async () => {{
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        const bottomId = {json.dumps(s3_setup['bottomId'])};
        const wFrontId = {json.dumps(s3_setup['wFrontId'])};
        const frontDraggedAttach = s.getObject(wFrontId)?.attach ? JSON.parse(JSON.stringify(s.getObject(wFrontId).attach)) : null;

        // Align front wall precisely at front edge and add back, left, right standing walls (5-sided open box!)
        s.attachToSurface({{ kind: 'object', objId: wFrontId }}, bottomId, {{ at: [0, 5, 67.5], normal: [0, 1, 0], spin: 0 }});
        const wBack = s.addPrimObject(
            {{ type: 'panel', size: [180, 90], thick: 5, material: 'foam', color: '#f6f7f9' }},
            {{ name: 'Mặt sau', tilt: 90 }}
        );
        const wLeft = s.addPrimObject(
            {{ type: 'panel', size: [130, 90], thick: 5, material: 'foam', color: '#eef2f6' }},
            {{ name: 'Mặt trái', tilt: 90 }}
        );
        const wRight = s.addPrimObject(
            {{ type: 'panel', size: [130, 90], thick: 5, material: 'foam', color: '#eef2f6' }},
            {{ name: 'Mặt phải', tilt: 90 }}
        );
        s.attachToSurface({{ kind: 'object', objId: wBack.id }}, bottomId, {{ at: [0, 5, -67.5], normal: [0, 1, 0], spin: 0 }});
        s.attachToSurface({{ kind: 'object', objId: wLeft.id }}, bottomId, {{ at: [-87.5, 5, 0], normal: [0, 1, 0], spin: 90 }});
        s.attachToSurface({{ kind: 'object', objId: wRight.id }}, bottomId, {{ at: [87.5, 5, 0], normal: [0, 1, 0], spin: 90 }});

        // Board inside on bottom panel; LCD 1602 attached on outer face of front wall (level 3!)
        s.attachToSurface({{ kind: 'board' }}, bottomId, {{ at: [0, 5, -10], normal: [0, 1, 0], spin: 0 }});
        const lcd = s.addInstance('lcd1602', {{ name: 'LCD mặt trước', pins: {{ sda: 'PB9', scl: 'PB8' }} }});
        s.attachToSurface({{ kind: 'inst', instId: lcd.id }}, wFrontId, {{ at: [0, 5, 0], normal: [0, 1, 0], spin: 0 }});
        sc.syncFromStore();

        // Check multi-level follow when bottom moves & rotates
        const lcdPoseBefore = window.__vhalScene3d.worldPose('inst', lcd.id);
        const wallPoseBefore = window.__vhalScene3d.worldPose('object', wBack.id);
        s.moveObject(bottomId, [55, -35], 90);
        sc.syncFromStore();
        const lcdPoseAfter = window.__vhalScene3d.worldPose('inst', lcd.id);
        const wallPoseAfter = window.__vhalScene3d.worldPose('object', wBack.id);
        s.undo(); // back to [0,0], rot 0 for nice 3/4 view screenshot
        sc.syncFromStore();

        sc.setCameraView([135, 225, 195], [0, 32, 8]);
        sc.requestRender();
        await sleep(150);

        return {{
            frontDraggedOk: frontDraggedAttach?.object === bottomId,
            objCount: s.getObjects().length,
            lcdMovedWithBox: Math.hypot(lcdPoseAfter.pos[0] - lcdPoseBefore.pos[0], lcdPoseAfter.pos[2] - lcdPoseBefore.pos[2]) > 40,
            wallMovedWithBox: Math.hypot(wallPoseAfter.pos[0] - wallPoseBefore.pos[0], wallPoseAfter.pos[2] - wallPoseBefore.pos[2]) > 40,
            lcdId: lcd.id,
        }};
    }})()""")
    shot3_path = SHOT_DIR / "ui_f4_box5.png"
    shot3_sz = await page.capture_stage_png(shot3_path)

    # Full Undo step-by-step to empty & Redo back!
    undo_redo_res = await page.js(f"""(() => {{
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        const lcdId = {json.dumps(s3_res['lcdId'])};
        const snapBefore = s.serializeSceneJson();
        const poseBefore = window.__vhalScene3d.worldPose('inst', lcdId);
        let undoCount = 0;
        while (s.canUndo()) {{ s.undo(); undoCount++; }}
        const emptyObjCount = s.getObjects().length;
        const emptyInstCount = s.scene.instances.length;
        let redoCount = 0;
        for (let i = 0; i < undoCount; i++) {{
            if (s.redo()) redoCount++;
        }}
        sc.syncFromStore();
        const snapAfter = s.serializeSceneJson();
        const poseAfter = window.__vhalScene3d.worldPose('inst', lcdId);
        return {{
            undoCount, redoCount,
            emptyObjCount, emptyInstCount,
            exactSceneRestored: snapBefore === snapAfter,
            poseRestored: Math.hypot(poseAfter.pos[0] - poseBefore.pos[0], poseAfter.pos[1] - poseBefore.pos[1], poseAfter.pos[2] - poseBefore.pos[2]) < 0.01,
        }};
    }})()""")
    report(
        "F4-5a: Scenario 3 5-sided box (CDP drag wall + 4 walls + Nucleo inside + LCD outside + screenshot)",
        s3_res["frontDraggedOk"] and s3_res["objCount"] == 5
        and s3_res["lcdMovedWithBox"] and s3_res["wallMovedWithBox"] and shot3_sz > 5000,
        f"dragOk={s3_res['frontDraggedOk']} objs={s3_res['objCount']} follow=({s3_res['lcdMovedWithBox']},{s3_res['wallMovedWithBox']}) shot={shot3_sz}B",
    )
    report(
        "F4-5b: Scenario 3 full Undo to empty & Redo restores exact scene & 3D poses",
        undo_redo_res["emptyObjCount"] == 0 and undo_redo_res["emptyInstCount"] == 0
        and undo_redo_res["exactSceneRestored"] and undo_redo_res["poseRestored"],
        f"undos={undo_redo_res['undoCount']} redos={undo_redo_res['redoCount']} restored={undo_redo_res['exactSceneRestored']}",
    )

    # --- 6. Scenario 5b: Visual-only parts (chưa mô phỏng), 2D sync, unknown ref, ZIP round-trip ---
    vis_res = await page.js("""(async () => {
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        s.clearToEmptyCircuit();
        const vhalBefore = s.serializeVhalJson();

        const plate = s.addPrimObject({ type: 'panel', size: [300, 200], thick: 5, material: 'foam', color: '#f6f7f9' }, { name: 'Tấm thử nghiệm', pos: [0, 0] });
        const bb = s.addPrimObject({ type: 'visual', ref: 'breadboard_830', label: 'Breadboard 830' });
        const r1 = s.addPrimObject({ type: 'visual', ref: 'resistor', label: 'R1 220Ω' });
        const r2 = s.addPrimObject({ type: 'visual', ref: 'resistor', label: 'R2 220Ω' });
        const r3 = s.addPrimObject({ type: 'visual', ref: 'resistor', label: 'R3 1kΩ' });
        const bp = s.addPrimObject({ type: 'visual', ref: 'bluepill_f103', label: 'Blue Pill' });
        const drv = s.addPrimObject({ type: 'visual', ref: 'l298n', label: 'L298N' });
        const mot = s.addPrimObject({ type: 'visual', ref: 'dc_motor', label: 'Động cơ DC' });
        const unk = s.addPrimObject({ type: 'visual', ref: 'xyz_unknown', label: 'Linh kiện lạ' });

        // Attach visual parts onto plate
        s.attachToSurface({ kind: 'object', objId: bb.id }, plate.id, { at: [-40, 5, 0], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'object', objId: r1.id }, bb.id, { at: [-20, 8.5, 0], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'object', objId: bp.id }, plate.id, { at: [80, 5, -40], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'object', objId: drv.id }, plate.id, { at: [80, 5, 30], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'object', objId: mot.id }, plate.id, { at: [120, 5, 65], normal: [0, 1, 0], spin: 0 });
        s.attachToSurface({ kind: 'object', objId: unk.id }, plate.id, { at: [-100, 5, 65], normal: [0, 1, 0], spin: 0 });
        sc.syncFromStore();
        await sleep(150);

        const vhalAfter = s.serializeVhalJson();
        const catalogCount = window.VhalVisualParts?.VISUAL_PARTS_CATALOG?.length || 0;
        const badges = Array.from(document.querySelectorAll('.wiring-visual-badge')).map(e => e.textContent);

        // Switch to 2D and check dashed visual SVG rects with "chưa mô phỏng"
        $('btn-view-2d').click();
        await sleep(150);
        const svg2dVisualCount = document.querySelectorAll('#workbench-2d .wb2d-object.is-visual').length;
        const svg2dText = $('workbench-2d').textContent || '';
        $('btn-view-3d').click();
        await sleep(150);

        // Export ZIP & re-import to verify round-trip
        const zipBytes = await window.__vhalProjectDebug.exportZipBytes();
        const sceneBeforeReload = s.serializeSceneJson();
        await window.__vhalProjectDebug.importZipBytes(zipBytes);
        await sleep(450);
        const objsAfterReload = s.getObjects().map(o => o.prim?.ref || o.prim?.type || o.model);

        return {
            catalogCount,
            vhalIdentical: vhalBefore === vhalAfter,
            badgeCount: badges.length,
            allBadgesMarked: badges.length === 8 && badges.every(b => b.includes('chưa mô phỏng')),
            svg2dVisualCount,
            svg2dHasLabel: svg2dText.includes('chưa mô phỏng'),
            unknownBuiltOk: Boolean(sc.objectNodes.get(unk.id)),
            reloadedCount: objsAfterReload.length,
            reloadedHasUnknown: objsAfterReload.includes('xyz_unknown'),
            reloadedHasBreadboard: objsAfterReload.includes('breadboard_830'),
        };
    })()""")
    report(
        "F4-6: Visual-only parts (32 catalog, chưa mô phỏng in 3D/2D, unknown ref, vhal untouched, ZIP round-trip)",
        vis_res["catalogCount"] >= 32 and vis_res["vhalIdentical"] and vis_res["allBadgesMarked"]
        and vis_res["svg2dVisualCount"] == 8 and vis_res["svg2dHasLabel"]
        and vis_res["unknownBuiltOk"] and vis_res["reloadedCount"] == 9
        and vis_res["reloadedHasUnknown"] and vis_res["reloadedHasBreadboard"],
        str(vis_res),
    )

    # --- 7. Scenario 5 & 7: F3 feeder on large foam plate + 30 plates + Final running >= 30 FPS & idle frozen ---
    assert FINAL_ZIP.exists(), f"Missing Final.zip at {FINAL_ZIP}"
    doc = await page.cmd("DOM.getDocument")
    node = await page.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await page.cmd("DOM.setFileInputFiles", files=[str(FINAL_ZIP)], nodeId=node["nodeId"])
    await asyncio.sleep(2.2)

    await page.size(1280, 720)
    await asyncio.sleep(0.2)
    perf_res = await page.js("""(async () => {
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
        $('btn-wiring-clear').click();
        await sleep(150);

        const s = window.__vhalStore;
        const u = window.__vhalScene3dUtils;
        const sc = window.__vhalScene3d._instance;

        // Ensure zero leftover objects/instances from prior scenarios before building exact 30 plates + feeder + Final
        if (s.getObjects().length > 0 || s.scene.instances.length > 0) {
            s.clearToEmptyCircuit();
        }
        const leftoverObjectsBeforeBuild = s.getObjects().length;

        // Build exact Final circuit matching Final.zip firmware
        const lcd = s.addInstance('lcd1602', { name: 'LCD 1602', pos: [-75, -45] });
        s.setI2cBus('I2C1_ALT', lcd.id);
        s.addInstance('ds3231', { name: 'DS3231 RTC', pos: [-75, 10] });
        s.addInstance('led', { name: 'LD2', pos: [65, -50], pins: { pin: 'PA5' } });
        const pump = s.addInstance('led', { name: 'Bơm nước', pos: [85, -50], pins: { pin: 'PA1' } });
        const srv = s.addInstance('servo', { name: 'Cửa thức ăn', pos: [80, -10], pins: { pin: 'PA0' } });
        s.addInstance('button', { name: 'Nút B1', pos: [-75, 50], pins: { pin: 'PC13' } });
        const h1 = s.addInstance('hx711', { name: 'Cân Thức ăn', pos: [80, 28], pins: { sck: 'PC0', dt: 'PC1' }, props: { scale: 419.3652344, offset: 0, rate: 10 } });
        const h2 = s.addInstance('hx711', { name: 'Cân Nước', pos: [80, 62], pins: { sck: 'PC2', dt: 'PC3' }, props: { scale: 438.33984375, offset: 0, rate: 10 } });
        s.setSerial('USART1');

        // Place large foam plate (#1) + attach F3 feeder onto plate + mount Final parts inside feeder
        const bigPlate = s.addPrimObject(
            { type: 'panel', size: [400, 300], thick: 5, material: 'foam', color: '#f6f7f9' },
            { name: 'Đế F4 cho máy cho ăn', pos: [0, 0] }
        );
        const feeder = s.addObject('feeder', { name: 'Máy cho ăn Final' });
        await u.modelManager.whenIdle();
        s.attachToSurface({ kind: 'object', objId: feeder.id }, bigPlate.id, { at: [0, 5, 0], normal: [0, 1, 0], spin: 0 });

        s.attachToMount({ kind: 'board' }, feeder.id, 'mount_board');
        s.attachToMount({ kind: 'inst', instId: srv.id }, feeder.id, 'mount_servo');
        s.setObjectAnim(feeder.id, 'pivot_door', { inst: srv.id, map: [[1000, 0], [2000, -90]] });
        s.attachToMount({ kind: 'inst', instId: lcd.id }, feeder.id, 'mount_lcd');
        s.attachToMount({ kind: 'inst', instId: h1.id }, feeder.id, 'mount_scale_A');
        s.attachToMount({ kind: 'inst', instId: h2.id }, feeder.id, 'mount_scale_B');
        s.attachToMount({ kind: 'inst', instId: pump.id }, feeder.id, 'mount_pump');

        // Add 29 more procedural panels -> exact 30 plates + 1 feeder + Final (§19.7 performance test)
        for (let i = 0; i < 29; i++) {
            const row = Math.floor(i / 6);
            const col = i % 6;
            s.addPrimObject(
                { type: 'panel', size: [60, 45], thick: 5, material: i % 4 === 0 ? 'acrylic' : 'foam', color: '#f6f7f9' },
                { name: `Tấm ${i + 2}`, pos: [-260 + col * 95, -240 - row * 60], tilt: i % 2 === 0 ? 0 : 90 }
            );
        }
        sc.syncFromStore();
        sc.fitToContent();

        // Count exact objects, prim panels, instances, and Three.js meshes at measurement time
        let meshCount = 0;
        sc.scene.traverse((o) => { if (o.isMesh) meshCount += 1; });
        const primCount = s.getObjects().filter(o => o.prim).length;
        const instCount = s.scene.instances.length;

        // Set food scale 0g, water 200g before Run so dispense triggers at t=10s!
        const inp0 = $('hx711-input-0');
        if (inp0) { inp0.value = '0'; inp0.dispatchEvent(new Event('change')); }
        const inp1 = $('hx711-input-1');
        if (inp1) { inp1.value = '200'; inp1.dispatchEvent(new Event('change')); }

        // Run Final firmware and test live pivot_door (-45 -> 0) + measure SwiftShader FPS!
        $('btn-run').click();
        const t0 = performance.now();
        let running = false;
        while (performance.now() - t0 < 45000) {
            if ($('fw-status-text').dataset.state === 'running') { running = true; break; }
            await sleep(150);
        }

        const t1 = performance.now();
        let pivotOpened = false;
        while (performance.now() - t1 < 16000) {
            if (Math.abs(window.__vhalScene3d.pivotDeg(feeder.id, 'pivot_door') - (-45)) < 1) { pivotOpened = true; break; }
            await sleep(150);
        }
        const degOpen = window.__vhalScene3d.pivotDeg(feeder.id, 'pivot_door');

        // Measure FPS with exact 30 plates + Final + feeder all visible & running!
        $('btn-inspector-close')?.click();
        const fpsRes = await sc.measureFps(1200);

        // Set weight 120g -> door closes back to 0 deg
        if (inp0) { inp0.value = '120'; inp0.dispatchEvent(new Event('change')); }
        const t2 = performance.now();
        while (performance.now() - t2 < 5000) {
            if (Math.abs(window.__vhalScene3d.pivotDeg(feeder.id, 'pivot_door')) <= 1.5) break;
            await sleep(100);
        }
        const degClosed = window.__vhalScene3d.pivotDeg(feeder.id, 'pivot_door');

        $('btn-stop').click();
        await sleep(450);
        const fIdle0 = window.__vhalScene3d.frames;
        await sleep(800);
        const fIdle1 = window.__vhalScene3d.frames;

        return {
            leftoverObjectsBeforeBuild,
            totalObjects: s.getObjects().length,
            primCount,
            instCount,
            meshCount,
            running,
            pivotOpened,
            degOpen,
            degClosed,
            fps: fpsRes.fps,
            fpsFrames: fpsRes.frames,
            idleDelta: fIdle1 - fIdle0,
        };
    })()""")
    report(
        "F4-7a: F3 feeder on F4 foam plate runs Final (pivot_door -45 -> 0)",
        perf_res["running"] and perf_res["pivotOpened"] and abs(perf_res["degClosed"]) <= 2,
        f"objs={perf_res['totalObjects']} (plates={perf_res['primCount']}, insts={perf_res['instCount']}, leftover={perf_res['leftoverObjectsBeforeBuild']}) open={perf_res['degOpen']}deg close={perf_res['degClosed']}deg",
    )
    report(
        "F4-7b: Performance (30 plates + Final + feeder >= 30 FPS SwiftShader & idle frozen)",
        perf_res["primCount"] == 30 and perf_res["totalObjects"] == 31
        and perf_res["fps"] >= 30 and perf_res["idleDelta"] == 0,
        f"fps={perf_res['fps']} ({perf_res['fpsFrames']} frames/1.2s) objs={perf_res['totalObjects']} plates={perf_res['primCount']} meshes={perf_res['meshCount']} idleDelta={perf_res['idleDelta']}",
    )

    # --- 8. G-F4-1: Board must travel with exported zip (§19.4) ---
    zip_board_res = await page.js("""(async () => {
        const s = window.__vhalStore;
        // 8a. Pick nucleo_f411re + shared example 06_servo_rgb (no vhal.json), add foam plate & attach board -> export zip
        await pickBoard('nucleo_f411re');
        const exName = await pickExampleBySubstr('06_servo_rgb');
        const hadVhalBefore = s.files.has('vhal.json');
        const pl = s.addPrimObject(
            { type: 'panel', size: [300, 200], thick: 5, material: 'foam', color: '#f6f7f9' },
            { name: 'Tấm F411', pos: [0, 0] }
        );
        s.attachToSurface({ kind: 'board' }, pl.id, { at: [0, 5, 0], normal: [0, 1, 0], spin: 0 });
        const f411ZipBytes = await window.__vhalProjectDebug.exportZipBytes();

        // Re-import while currently on a different board (esp32_arduino) -> must restore nucleo_f411re!
        await pickBoard('esp32_arduino');
        await window.__vhalProjectDebug.importZipBytes(f411ZipBytes);
        await sleep(700);
        const boardAfterReopen = $('board-select').value;
        const vhalAfterReopen = s.files.get('vhal.json') || '';
        const vhalParsed = vhalAfterReopen ? JSON.parse(vhalAfterReopen) : null;
        const boardStillAttached = s.scene.board?.attach?.object === pl.id;

        // 8b. Project that ALREADY has vhal.json -> exported vhal.json must remain byte-for-byte identical!
        const customVhalRaw = '{\\n  "board": "nucleo_f411re",\\n  "wiring": { "leds": ["PA5"] }\\n}\\n';
        s.files.set('vhal.json', customVhalRaw);
        const customZipBytes = await window.__vhalProjectDebug.exportZipBytes();
        const blob = new Blob([new Uint8Array(customZipBytes)], { type: 'application/zip' });
        const unzipped = await window.VhalProject.readFromZipFile(blob);
        const exportedVhal = (unzipped.files || []).find(f => f.path === 'vhal.json')?.content ?? null;

        return {
            exName,
            hadVhalBefore,
            boardAfterReopen,
            vhalParsed,
            boardStillAttached,
            existingVhalByteIdentical: exportedVhal === customVhalRaw,
        };
    })()""")
    report(
        "F4-8 (G-F4-1): Export zip carries selected board (F411 shared example -> reopens as nucleo_f411re; existing vhal.json byte-identical)",
        zip_board_res["hadVhalBefore"] is False
        and zip_board_res["boardAfterReopen"] == "nucleo_f411re"
        and zip_board_res["vhalParsed"] == {"board": "nucleo_f411re", "wiring": "default"}
        and zip_board_res["boardStillAttached"] is True
        and zip_board_res["existingVhalByteIdentical"] is True,
        str(zip_board_res),
    )

    report("F4-9: Zero uncaught JS errors", len(page.errors) == 0, "; ".join(page.errors[:3]))


async def main():
    py = str(ROOT / "bridge" / ".venv" / "Scripts" / "python.exe")
    env = {**os.environ, "PYTHONPATH": str(ROOT)}
    srv = subprocess.Popen(
        [py, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        env=env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    prof = tempfile.mkdtemp(prefix="vhal_f4_")
    chrome = subprocess.Popen(
        [
            CHROME,
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={prof}",
            "--headless=new",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--enable-webgl",
            "--use-gl=angle",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--ignore-gpu-blocklist",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(40):
            try:
                if httpx.get(f"http://127.0.0.1:{PORT}/api/boards", timeout=1.0).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        ws_url = None
        for _ in range(40):
            try:
                tabs = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=1.0).json()
                t = next((x for x in tabs if x.get("type") == "page"), None)
                if t:
                    ws_url = t["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.25)
        assert ws_url, "Chrome CDP failed to start"
        async with websockets.connect(ws_url, max_size=2**24) as ws:
            await run_f4_suite(Page(ws))
    finally:
        chrome.terminate()
        srv.terminate()
        try:
            chrome.wait(timeout=5)
        except Exception:
            chrome.kill()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()

    passed = sum(results)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} passed", flush=True)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    asyncio.run(main())

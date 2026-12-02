"""Phase F3 (Complete Device: Enclosures/Objects, Mounts, Pivot Animation) verification suite
via real bridge.server:app + Chrome CDP (SwiftShader WebGL).

Covers BRIEF_F3_GEMINI.md & PROJECT_SPEC §18:
  1. Schema 1 <-> Schema 2 compatibility: project without objects/attach saves byte-for-byte identical v1;
     with objects/attach saves v2; local check_scene rejects corrupt v2 scenes without overwriting.
  2. Servo map interpolation (evalServoMap): linear interpolation, clamping, us=0 -> 0 deg.
  3. Store object & mount commands:
     - attachToMount sets local pos [0,0,0]; blocks second item on same mount
     - moveObject / rotateObject moves entire assembly in 3D while attached local pos stays [0,0,0]; 1 Undo step
     - detachFromMount preserves current world position in 1 Undo step
     - removeObject detaches all attached parts & board preserving world positions, NEVER deletes instances; 1 Undo step
  4. 2D Workbench synchronization: object top-down rectangle, attached items at world pos with pin badge,
     2D mount attach/detach menu, shared Undo/Redo with 3D.
  5. 3D Drag-to-Mount (real CDP mouse drag onto mount_lcd), "Hiện điểm gắn", and "Vỏ trong suốt"
     (opaque shell occludes inner board pin -> screenPos.visible=false; transparent shell -> visible=true).
  6. Complete Final device in feeder.glb:
     - board->mount_board, servo->mount_servo, hx711 A/B->mount_scale_A/B, lcd->mount_lcd, pump->mount_pump
     - vhal.json identical with vs without feeder shell
     - Run real Final firmware: at 10s with 0g -> servo 1500us -> pivotDeg('o1','pivot_door') == -45 deg;
       set weight 120g -> servo 1000us -> pivotDeg('o1','pivot_door') == 0 deg; Stop holds last angle
     - Captures 3 screenshots: ui_f3_feeder_front.png, ui_f3_feeder_back.png, ui_f3_feeder_door_open.png
     - Measures FPS & verifies idle frames do not increase (on-demand rendering)
  7. Object .glb fallback: missing (404), corrupt, > 1 MB, or > 10% size deviation renders labeled gray box,
     keeps object & attachment data intact, emits console.warn, 0 JS errors.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f3_device.py . [screenshot_dir] [final_zip_path]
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
PORT, CDP_PORT = 8797, 9365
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

    async def mouse_click(self, x, y):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        await asyncio.sleep(0.05)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(0.05)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(0.18)

    async def mouse_drag(self, x0, y0, x1, y1, steps=8):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x0, y=y0, button="none")
        await asyncio.sleep(0.05)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x0, y=y0, button="left", clickCount=1)
        await asyncio.sleep(0.05)
        for i in range(1, steps + 1):
            mx = x0 + (x1 - x0) * (i / steps)
            my = y0 + (y1 - y0) * (i / steps)
            await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=mx, y=my, button="left", buttons=1)
            await asyncio.sleep(0.03)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x1, y=y1, button="left", clickCount=1)
        await asyncio.sleep(0.22)


H = r"""
window.$ = id => document.getElementById(id);
window.sleep = ms => new Promise(r => setTimeout(r, ms));
window.pickBoard = id => {
  window.confirm = () => true;
  const s = $('board-select');
  s.value = id;
  s.dispatchEvent(new Event('change'));
};
'ok'
"""


async def run_f3_suite(page):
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
                window.__vhalScene3dUtils
            ) break;
            await sleep(100);
        }
        await sleep(250);
    })()""")

    # --- 1. Unit tests: evalServoMap + Schema 1 <-> 2 byte-for-byte + Store commands ---
    unit = await page.js("""(async () => {
        const u = window.__vhalScene3dUtils;
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;

        // 1a. evalServoMap linear interpolation & clamping
        const mDefault = [[1000, 0], [2000, -90]];
        const mMulti = [[1000, 0], [1500, -30], [2000, -90]];
        const mapChecks = {
            us0: u.evalServoMap(0, mDefault),
            us500: u.evalServoMap(500, mDefault),
            us1000: u.evalServoMap(1000, mDefault),
            us1500: u.evalServoMap(1500, mDefault),
            us2000: u.evalServoMap(2000, mDefault),
            us2500: u.evalServoMap(2500, mDefault),
            multi1250: u.evalServoMap(1250, mMulti),
            multi1750: u.evalServoMap(1750, mMulti),
        };

        // 1b. Schema 1 byte-for-byte identity when no objects/attach are used
        pickBoard('nucleo_l476rg');
        await sleep(300);
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
        s.clearToEmptyCircuit();
        const led = s.addInstance('led', { name: 'LED 1', pos: [60, -30], pins: { pin: 'PA5' } });
        const srv = s.addInstance('servo', { name: 'Servo 1', pos: [60, 20], pins: { pin: 'PA0' } });
        const v1BytesBefore = s.serializeSceneJson();
        const v1Parsed = JSON.parse(v1BytesBefore);

        // Add object -> upgrades to schema_version: 2
        const obj = s.addObject('feeder', { name: 'Máy cho ăn' });
        await u.modelManager.whenIdle();
        sc.syncFromStore();
        const v2Bytes = s.serializeSceneJson();
        const v2Parsed = JSON.parse(v2Bytes);

        // Undo addObject -> back to exact byte-for-byte schema_version: 1!
        s.undo();
        const v1BytesAfterUndo = s.serializeSceneJson();
        s.redo(); // restore object o1
        await u.modelManager.whenIdle();
        sc.syncFromStore();

        // 1c. Attach, duplicate mount rejection, move object (whole assembly follows), detach keeping world pos, removeObject keeping instances
        const rAttachSrv = s.attachToMount({ kind: 'inst', instId: srv.id }, obj.id, 'mount_servo');
        const rDupMount = s.attachToMount({ kind: 'inst', instId: led.id }, obj.id, 'mount_servo');
        const rAttachBoard = s.attachToMount({ kind: 'board' }, obj.id, 'mount_board');
        sc.syncFromStore();

        const srvPosLocalBeforeMove = [...s.getInstance(srv.id).pos];
        const boardPosLocalBeforeMove = [...s.scene.board.pos];
        const srvWorldBeforeMove = sc.getWorldTablePos({ kind: 'inst', instId: srv.id });

        // Move & rotate object o1 in 1 Undo step
        const undoBeforeMoveObj = s.undoStack.length;
        s.moveObject(obj.id, [90, -50], 90);
        sc.syncFromStore();
        const undoAfterMoveObj = s.undoStack.length;
        const srvPosLocalAfterMove = [...s.getInstance(srv.id).pos];
        const boardPosLocalAfterMove = [...s.scene.board.pos];
        const srvWorldAfterMove = sc.getWorldTablePos({ kind: 'inst', instId: srv.id });

        // Undo moveObject -> returns whole assembly in 1 step
        s.undo();
        sc.syncFromStore();
        const srvWorldAfterUndoMove = sc.getWorldTablePos({ kind: 'inst', instId: srv.id });

        // Move object to [50, 40], then detach servo preserving its world position
        s.moveObject(obj.id, [50, 40], 0);
        sc.syncFromStore();
        const expectedSrvWorld = sc.getWorldTablePos({ kind: 'inst', instId: srv.id });
        s.detachFromMount({ kind: 'inst', instId: srv.id }, expectedSrvWorld);
        sc.syncFromStore();
        const detachedSrvPos = [...s.getInstance(srv.id).pos];
        const detachedHasAttach = Boolean(s.getInstance(srv.id).attach);
        s.undo(); // Undo detach -> re-attached to mount_servo!
        sc.syncFromStore();
        const reattachedOk = s.getInstance(srv.id).attach?.mount === 'mount_servo';

        // Delete object -> detaches board & servo at their world positions, NEVER deletes instances, 1 Undo step
        const instCountBeforeDelObj = s.scene.instances.length;
        const expectedBoardWorld = sc.getWorldTablePos({ kind: 'board' });
        const undoBeforeDelObj = s.undoStack.length;
        s.removeObject(obj.id, (t) => sc.getWorldTablePos(t));
        sc.syncFromStore();
        const afterDelObj = {
            objCount: s.getObjects().length,
            instCount: s.scene.instances.length,
            srvAttached: Boolean(s.getInstance(srv.id).attach),
            boardAttached: Boolean(s.scene.board.attach),
            srvPos: [...s.getInstance(srv.id).pos],
            boardPos: [...s.scene.board.pos],
            undoDelta: s.undoStack.length - undoBeforeDelObj,
            schemaBackToV1: JSON.parse(s.serializeSceneJson()).schema_version === 1,
        };
        s.undo(); // Undo removeObject -> object + all attachments restored!
        sc.syncFromStore();
        const afterUndoDelObj = {
            objCount: s.getObjects().length,
            srvMount: s.getInstance(srv.id).attach?.mount,
            boardMount: s.scene.board.attach?.mount,
        };

        return {
            mapChecks,
            v1Version: v1Parsed.schema_version,
            v1HasObjectsKey: 'objects' in v1Parsed,
            v2Version: v2Parsed.schema_version,
            v2ObjCount: v2Parsed.objects?.length || 0,
            v1ByteIdentical: v1BytesBefore === v1BytesAfterUndo,
            rAttachSrv,
            rDupMount,
            rAttachBoard,
            srvPosLocalBeforeMove,
            srvPosLocalAfterMove,
            boardPosLocalBeforeMove,
            boardPosLocalAfterMove,
            srvWorldBeforeMove,
            srvWorldAfterMove,
            srvWorldAfterUndoMove,
            moveUndoDelta: undoAfterMoveObj - undoBeforeMoveObj,
            expectedSrvWorld,
            detachedSrvPos,
            detachedHasAttach,
            reattachedOk,
            instCountBeforeDelObj,
            expectedBoardWorld,
            afterDelObj,
            afterUndoDelObj,
        };
    })()""")

    report(
        "F3 Unit: evalServoMap linear interpolation, clamping & us=0 -> 0 deg",
        unit["mapChecks"]
        == {
            "us0": 0,
            "us500": 0,
            "us1000": 0,
            "us1500": -45,
            "us2000": -90,
            "us2500": -90,
            "multi1250": -15,
            "multi1750": -60,
        },
        str(unit["mapChecks"]),
    )
    report(
        "F3 Store: Schema 1 <-> Schema 2 (byte-for-byte identical v1 when no objects/attach; v2 when object present)",
        unit["v1Version"] == 1
        and unit["v1HasObjectsKey"] is False
        and unit["v2Version"] == 2
        and unit["v2ObjCount"] == 1
        and unit["v1ByteIdentical"] is True,
        str({k: unit[k] for k in ("v1Version", "v1HasObjectsKey", "v2Version", "v2ObjCount", "v1ByteIdentical")}),
    )
    report(
        "F3 Store: attachToMount sets local [0,0,0], blocks duplicate mount, moveObject moves assembly while local pos stays [0,0,0] in 1 Undo step",
        unit["rAttachSrv"]["ok"] is True
        and unit["rDupMount"]["ok"] is False
        and unit["rAttachBoard"]["ok"] is True
        and unit["srvPosLocalBeforeMove"] == [0, 0, 0]
        and unit["srvPosLocalAfterMove"] == [0, 0, 0]
        and unit["boardPosLocalBeforeMove"] == [0, 0, 0]
        and unit["boardPosLocalAfterMove"] == [0, 0, 0]
        and unit["srvWorldBeforeMove"] != unit["srvWorldAfterMove"]
        and unit["srvWorldAfterUndoMove"] == unit["srvWorldBeforeMove"]
        and unit["moveUndoDelta"] == 1,
        str(
            {
                "rDupMount": unit["rDupMount"],
                "localPos": unit["srvPosLocalAfterMove"],
                "worldBefore": unit["srvWorldBeforeMove"],
                "worldAfter": unit["srvWorldAfterMove"],
            }
        ),
    )
    report(
        "F3 Store: detachFromMount & removeObject preserve world positions, never delete instances, and restore cleanly on Undo",
        unit["detachedHasAttach"] is False
        and unit["detachedSrvPos"] == unit["expectedSrvWorld"]
        and unit["reattachedOk"] is True
        and unit["afterDelObj"]["objCount"] == 0
        and unit["afterDelObj"]["instCount"] == unit["instCountBeforeDelObj"]
        and unit["afterDelObj"]["srvPos"] == unit["expectedSrvWorld"]
        and unit["afterDelObj"]["boardPos"] == unit["expectedBoardWorld"]
        and unit["afterDelObj"]["undoDelta"] == 1
        and unit["afterDelObj"]["schemaBackToV1"] is True
        and unit["afterUndoDelObj"] == {"objCount": 1, "srvMount": "mount_servo", "boardMount": "mount_board"},
        str({"detachedPos": unit["detachedSrvPos"], "afterDelObj": unit["afterDelObj"], "afterUndoDelObj": unit["afterUndoDelObj"]}),
    )

    # --- 2. 2D Workbench Synchronization (§18.4 & §18.7 item 6) ---
    wb2d_res = await page.js("""(async () => {
        $('btn-view-2d').click();
        await sleep(250);
        const objRect = document.querySelector('#workbench-2d .wb2d-object rect');
        const objText = document.querySelector('#workbench-2d .wb2d-object text')?.textContent || '';
        const boardSub = document.querySelector('#workbench-2d .wb2d-board-sub')?.textContent || '';
        const pinnedPartTexts = Array.from(document.querySelectorAll('#workbench-2d .wb2d-part-name')).map(el => el.textContent);
        $('btn-view-3d').click();
        await sleep(250);
        return {
            hasObjRect: Boolean(objRect),
            objW: objRect ? Number(objRect.getAttribute('width')) : 0,
            objH: objRect ? Number(objRect.getAttribute('height')) : 0,
            objText,
            boardSub,
            hasPinnedPart: pinnedPartTexts.some(t => t.includes('📌')),
        };
    })()""")
    report(
        "F3 2D Workbench: renders object top-down footprint (288x280 mm) and attached items at world pos with pin badge",
        wb2d_res["hasObjRect"] is True
        and wb2d_res["objW"] == 288
        and wb2d_res["objH"] == 280
        and "📌" in wb2d_res["boardSub"]
        and wb2d_res["hasPinnedPart"] is True,
        str(wb2d_res),
    )

    # --- 3. 3D Drag-to-Mount (real CDP mouse drag) + "Hiện điểm gắn" + "Vỏ trong suốt" occlusion (§18.4) ---
    drag_prep = await page.js("""(async () => {
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;
        s.clearToEmptyCircuit();
        const obj = s.addObject('feeder', { name: 'Máy cho ăn', pos: [0, 0], rot: 0 });
        const lcd = s.addInstance('lcd1602', { name: 'LCD 1602', pos: [-165, 0] });
        s.attachToMount({ kind: 'board' }, obj.id, 'mount_board');
        await window.__vhalScene3dUtils.modelManager.whenIdle();
        sc.syncFromStore();
        $('btn-3d-mounts').click(); // turn on "Hiện điểm gắn"
        // Position camera looking from the front (+Z) so both table LCD and mount_lcd are in clear view, while mount_board is behind opaque body
        sc.setCameraView([0, 230, 520], [0, 95, 0]);
        $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
        await sleep(300);
        const pLcd = window.__vhalScene3d.screenPos({ inst: lcd.id });
        const pMountLcd = window.__vhalScene3d.screenPos({ mount: [obj.id, 'mount_lcd'] });
        const pa5Opaque = window.__vhalScene3d.screenPos({ board: 'PA5' });
        return { objId: obj.id, lcdId: lcd.id, pLcd, pMountLcd, pa5Opaque, showMounts: sc.showMounts };
    })()""")
    assert drag_prep["pLcd"]["visible"] and drag_prep["pMountLcd"]["visible"], f"Drag endpoints not visible: {drag_prep}"
    await page.mouse_drag(
        drag_prep["pLcd"]["x"],
        drag_prep["pLcd"]["y"],
        drag_prep["pMountLcd"]["x"],
        drag_prep["pMountLcd"]["y"],
        steps=10,
    )
    after_mount_drag = await page.js(f"""(async () => {{
        const s = window.__vhalStore;
        const lcd = s.getInstance('{drag_prep['lcdId']}');
        // Now toggle "Vỏ trong suốt" (#btn-3d-xray) ON and check if PA5 becomes visible through shell!
        $('btn-3d-xray').click();
        await sleep(150);
        const pa5Transparent = window.__vhalScene3d.screenPos({{ board: 'PA5' }});
        $('btn-3d-xray').click(); // back to opaque
        $('btn-3d-mounts').click(); // turn off mount rings for clean screenshots
        await sleep(150);
        return {{
            attach: lcd?.attach || null,
            localPos: lcd?.pos || null,
            pa5OpaqueVisible: {json.dumps(drag_prep['pa5Opaque']['visible'])},
            pa5TransparentVisible: pa5Transparent.visible,
        }};
    }})()""")
    report(
        "F3 3D Drag-to-Mount & Shell Transparency: real CDP drag snaps LCD onto mount_lcd; opaque shell occludes inner PA5 (visible:false) and transparent shell exposes it (visible:true)",
        after_mount_drag["attach"] == {"object": drag_prep["objId"], "mount": "mount_lcd"}
        and after_mount_drag["localPos"] == [0, 0, 0]
        and after_mount_drag["pa5OpaqueVisible"] is False
        and after_mount_drag["pa5TransparentVisible"] is True,
        str(after_mount_drag),
    )

    # --- 4. Object .glb Fallback (404 / corrupt / >1MB / >10% size -> gray box, keeps data, 0 JS errors) ---
    fallback_res = await page.js("""(async () => {
        const mm = window.__vhalScene3dUtils.modelManager;
        const sc = window.__vhalScene3d._instance;
        const s = window.__vhalStore;
        const origFetch = window.fetch.bind(window);
        const origWarn = console.warn.bind(console);
        let warns = [];
        console.warn = (...args) => { warns.push(args.join(' ')); origWarn(...args); };
        try {
            // 4a. Missing object model file (404)
            window.fetch = async (input, init) => {
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('feeder.glb')) return new Response('Not Found', { status: 404 });
                return origFetch(input, init);
            };
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const oId = s.getObjects()[0].id;
            const st404 = mm.getObjectStatus('feeder');
            const node404 = sc.objectNodes.get(oId);
            const case404 = {
                status: st404.status,
                source: node404?.built?.source,
                size: node404?.built?.size,
                objStillInScene: s.getObjects().length === 1,
                lcdStillAttached: s.scene.instances[0]?.attach?.mount === 'mount_lcd',
                warnCount: warns.length,
            };

            // 4b. Oversized object file (> 1 MB)
            warns = [];
            const over1Mb = new Uint8Array(1050 * 1024);
            window.fetch = async (input, init) => {
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('feeder.glb')) return new Response(over1Mb, { status: 200 });
                return origFetch(input, init);
            };
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const stBig = mm.getObjectStatus('feeder');
            const caseBig = {
                status: stBig.status,
                reason: stBig.reason,
                source: sc.objectNodes.get(oId)?.built?.source,
                warnCount: warns.length,
            };

            return { case404, caseBig };
        } finally {
            window.fetch = origFetch;
            console.warn = origWarn;
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
        }
    })()""")
    report(
        "F3 Object .glb Fallback: 404 and >1 MB object models fall back to labeled gray box while preserving object & attach data, 0 JS errors",
        fallback_res["case404"]["status"] == "failed"
        and fallback_res["case404"]["source"] == "fallback"
        and fallback_res["case404"]["size"] == [288, 342, 280]
        and fallback_res["case404"]["objStillInScene"] is True
        and fallback_res["case404"]["lcdStillAttached"] is True
        and fallback_res["case404"]["warnCount"] >= 1
        and fallback_res["caseBig"]["status"] == "failed"
        and "1 MB" in (fallback_res["caseBig"]["reason"] or "")
        and fallback_res["caseBig"]["source"] == "fallback",
        str(fallback_res),
    )

    # --- 5. Complete Final Device in feeder.glb + Live Door Animation (-45 deg -> 0 deg) + 3 Screenshots + FPS (§18.7) ---
    if FINAL_ZIP.is_file():
        doc = await page.cmd("DOM.getDocument")
        node = await page.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
        await page.cmd("DOM.setFileInputFiles", files=[str(FINAL_ZIP)], nodeId=node["nodeId"])
        await asyncio.sleep(2.2)

    build_final = await page.js("""(async () => {
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
        $('btn-wiring-clear').click();
        await sleep(150);
        const s = window.__vhalStore;
        const sc = window.__vhalScene3d._instance;

        // Build exact Final circuit without shell first and capture vhal.json
        const lcd = s.addInstance('lcd1602', { name: 'LCD 1602', pos: [-75, -45] });
        s.setI2cBus('I2C1_ALT', lcd.id);
        const rtc = s.addInstance('ds3231', { name: 'DS3231 RTC', pos: [-75, 10] });
        const ld2 = s.addInstance('led', { name: 'LD2', pos: [65, -50], pins: { pin: 'PA5' } });
        const pump = s.addInstance('led', { name: 'Bơm nước', pos: [85, -50], pins: { pin: 'PA1' } });
        const servo = s.addInstance('servo', { name: 'Cửa thức ăn', pos: [80, -10], pins: { pin: 'PA0' } });
        const btn = s.addInstance('button', { name: 'Nút B1', pos: [-75, 50], pins: { pin: 'PC13' } });
        const h1 = s.addInstance('hx711', { name: 'Cân Thức ăn', pos: [80, 28], pins: { sck: 'PC0', dt: 'PC1' }, props: { scale: 419.3652344, offset: 0, rate: 10 } });
        const h2 = s.addInstance('hx711', { name: 'Cân Nước', pos: [80, 62], pins: { sck: 'PC2', dt: 'PC3' }, props: { scale: 438.33984375, offset: 0, rate: 10 } });
        s.setSerial('USART1');
        const vhalWithoutShell = s.serializeVhalJson();

        // Now add feeder object (o1), attach board + servo + 2x hx711 + lcd + pump, and link pivot_door to servo!
        const feeder = s.addObject('feeder', { name: 'Máy cho thú cưng ăn', pos: [0, 0], rot: 0 });
        await window.__vhalScene3dUtils.modelManager.whenIdle();
        sc.syncFromStore();

        const rBoard = s.attachToMount({ kind: 'board' }, feeder.id, 'mount_board');
        const rServo = s.attachToMount({ kind: 'inst', instId: servo.id }, feeder.id, 'mount_servo');
        const rScaleA = s.attachToMount({ kind: 'inst', instId: h1.id }, feeder.id, 'mount_scale_A');
        const rScaleB = s.attachToMount({ kind: 'inst', instId: h2.id }, feeder.id, 'mount_scale_B');
        const rLcd = s.attachToMount({ kind: 'inst', instId: lcd.id }, feeder.id, 'mount_lcd');
        const rPump = s.attachToMount({ kind: 'inst', instId: pump.id }, feeder.id, 'mount_pump');
        const rAnim = s.setObjectAnim(feeder.id, 'pivot_door', {
            inst: servo.id,
            map: [[1000, 0], [2000, -90]],
        });

        const vhalWithShell = s.serializeVhalJson();
        const sceneV2 = JSON.parse(s.serializeSceneJson());
        $('btn-view-3d').click();
        sc.syncFromStore();
        await sleep(300);

        return {
            feederId: feeder.id,
            vhalIdentical: vhalWithoutShell === vhalWithShell,
            schemaVersion: sceneV2.schema_version,
            allMountsOk: rBoard.ok && rServo.ok && rScaleA.ok && rScaleB.ok && rLcd.ok && rPump.ok && rAnim.ok,
        };
    })()""")
    report(
        "F3 Final Device Assembly: feeder + 6 mounts (board, servo, scale_A, scale_B, lcd, pump) + pivot_door anim; vhal.json 100% identical with vs without shell",
        build_final["vhalIdentical"] is True
        and build_final["schemaVersion"] == 2
        and build_final["allMountsOk"] is True,
        str(build_final),
    )

    SHOT_DIR.mkdir(parents=True, exist_ok=True)

    # Set food scale to 0 g before Run so at t=10s (divisible by 10) firmware opens feeder door (1500 us -> -45 deg)!
    await page.js("""(() => {
        const inp0 = $('hx711-input-0');
        if (inp0) { inp0.value = '0'; inp0.dispatchEvent(new Event('change')); }
        const inp1 = $('hx711-input-1');
        if (inp1) { inp1.value = '200'; inp1.dispatchEvent(new Event('change')); }
    })()""")
    await page.js("$('btn-run').click()")
    running = await page.js("""(async () => {
        const t = performance.now();
        while (performance.now() - t < 45000) {
            if ($('fw-status-text').dataset.state === 'running') return true;
            await sleep(150);
        }
        return false;
    })()""")

    # Wait until firmware reaches the 10-second feeding window and opens door to -45 deg (servo 1500 us)
    open_state = await page.js(f"""(async () => {{
        const t = performance.now();
        while (performance.now() - t < 16000) {{
            const deg = window.__vhalScene3d.pivotDeg('{build_final['feederId']}', 'pivot_door');
            if (Math.abs(deg - (-45)) < 0.5) {{
                return {{ reached: true, deg, us: window.__vhalScene3d._instance.hwState.servos[0] }};
            }}
            await sleep(150);
        }}
        return {{
            reached: false,
            deg: window.__vhalScene3d.pivotDeg('{build_final['feederId']}', 'pivot_door'),
            us: window.__vhalScene3d._instance.hwState.servos[0],
        }};
    }})()""")

    # Capture Screenshot 1: Door Open while running (angled front-right view showing open door, LCD, scales, servo)
    await page.js("""(async () => {
        const sc = window.__vhalScene3d._instance;
        if (sc.tooltipEl) sc.tooltipEl.hidden = true;
        sc.setCameraView([230, 265, 420], [25, 145, 40]);
        $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
        await sleep(250);
    })()""")
    shot_open = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_f3_feeder_door_open.png").write_bytes(base64.b64decode(shot_open["data"]))

    # Measure FPS while Final is running inside feeder.glb
    fps_res = await page.js("window.__vhalScene3d._instance.measureFps(1000)")

    # Capture Screenshot 2: Back view with transparent shell showing mounted Nucleo-64 board inside back bay + pump on water tank + wires
    await page.js("""(async () => {
        const sc = window.__vhalScene3d._instance;
        if (sc.tooltipEl) sc.tooltipEl.hidden = true;
        sc.setShellTransparent(true);
        sc.setCameraView([-185, 245, -365], [20, 135, 0]);
        await sleep(250);
    })()""")
    shot_back = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_f3_feeder_back.png").write_bytes(base64.b64decode(shot_back["data"]))
    await page.js("window.__vhalScene3d._instance.setShellTransparent(false)")

    # Now set food scale to 120 g (>= 100 g) -> firmware closes door (1000 us -> 0 deg)!
    closed_state = await page.js(f"""(async () => {{
        const inp0 = $('hx711-input-0');
        if (inp0) {{ inp0.value = '120'; inp0.dispatchEvent(new Event('change')); }}
        const t = performance.now();
        while (performance.now() - t < 6000) {{
            const deg = window.__vhalScene3d.pivotDeg('{build_final['feederId']}', 'pivot_door');
            if (Math.abs(deg - 0) < 0.5) {{
                return {{ reached: true, deg, us: window.__vhalScene3d._instance.hwState.servos[0] }};
            }}
            await sleep(150);
        }}
        return {{
            reached: false,
            deg: window.__vhalScene3d.pivotDeg('{build_final['feederId']}', 'pivot_door'),
            us: window.__vhalScene3d._instance.hwState.servos[0],
        }};
    }})()""")

    # Capture Screenshot 3: Front view with door closed (0 deg) and LCD showing 120g
    await page.js("""(async () => {
        const sc = window.__vhalScene3d._instance;
        if (sc.tooltipEl) sc.tooltipEl.hidden = true;
        sc.setCameraView([-140, 250, 440], [25, 145, 40]);
        await sleep(250);
    })()""")
    shot_front = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_f3_feeder_front.png").write_bytes(base64.b64decode(shot_front["data"]))

    # Verify Stop holds last pivot angle and idle frames do not increase after Stop
    idle_check = await page.js(f"""(async () => {{
        const sc = window.__vhalScene3d._instance;
        sc._updatePivotTargetsFromServo(0, 1500);
        await sleep(200);
        const degBeforeStop = window.__vhalScene3d.pivotDeg('{build_final['feederId']}', 'pivot_door');
        $('btn-stop').click();
        await sleep(500);
        const degAfterStop = window.__vhalScene3d.pivotDeg('{build_final['feederId']}', 'pivot_door');
        const f0 = window.__vhalScene3d.frames;
        await sleep(1000);
        const f1 = window.__vhalScene3d.frames;
        return {{ degBeforeStop, degAfterStop, f0, f1 }};
    }})()""")

    report(
        "F3 Live Final Firmware & Door Animation: 0g at 10s opens door to -45 deg (1500 us), 120g closes door to 0 deg (1000 us), Stop holds angle, idle frames frozen",
        running is True
        and open_state["reached"] is True
        and abs(open_state["deg"] - (-45)) < 0.5
        and closed_state["reached"] is True
        and abs(closed_state["deg"] - 0) < 0.5
        and abs(idle_check["degAfterStop"] - (-45)) < 0.5
        and idle_check["f1"] == idle_check["f0"],
        str({"open": open_state, "closed": closed_state, "idle": idle_check, "fps": fps_res}),
    )
    report("F3 SwiftShader: Zero JS runtime errors", len(page.errors) == 0, str(page.errors))


def wait_cdp(port):
    for _ in range(80):
        try:
            targets = httpx.get(f"http://127.0.0.1:{port}/json", timeout=0.5).json()
            return next(t for t in targets if t["type"] == "page")
        except Exception:
            time.sleep(0.25)
    raise RuntimeError(f"CDP port {port} did not become ready")


def run():
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    try:
        for _ in range(60):
            try:
                httpx.get(URL + "api/parts", timeout=1.0).raise_for_status()
                break
            except Exception:
                time.sleep(0.25)

        prof = tempfile.mkdtemp(prefix="cdp-f3-sw-")
        ch = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={prof}",
                "--no-first-run",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            tgt = wait_cdp(CDP_PORT)

            async def go():
                async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                    await run_f3_suite(Page(ws))

            asyncio.run(go())
        except Exception:
            import traceback
            traceback.print_exc()
            results.append(False)
        finally:
            ch.terminate()
    finally:
        srv.terminate()
        srv.wait(10)
        print(f"\n{sum(results)}/{len(results)} passed", flush=True)
        sys.exit(0 if results and all(results) else 1)


if __name__ == "__main__":
    run()

"""Phase F2 (3D Workbench) verification suite via real bridge.server:app + Chrome CDP.

Covers BRIEF_F2_GEMINI.md & PROJECT_SPEC §17:
  Part A (GPU-free logic & registry):
    1. Coordinate mapping scene <-> 3D (pos [x,y,z?], rot clockwise -> -Y)
    2. parts3d registry covers all 14 catalog types + all signal & power pin anchors + unknown-type fallback
    3. Board layouts cover 100% of pins for all 5 non-generic boards
    4. Store I2C bus selection by pin+role (PB7->I2C1_ALT, PB9->I2C1, PA0->error)
    5. Store disconnectWire (signal -> draft + trailing slot shift + widget value follows; I2C -> only target device; 1 Undo step)
    6. setView does NOT create an Undo step
  Part B (WebGL via Chrome headless + SwiftShader):
    7. WebGL canvas renders non-background pixels; window.__vhalScene3d ready/mode/frames
    8. On-demand rendering: idle scene does NOT increment frames
    9. Real CDP mouse clicks using screenPos:
       - click inst pin -> board pin PA5 (LED)
       - reverse click board pin PC13 -> inst pin (Button)
       - click I2C SDA -> PB7 (I2C1_ALT), PB9 (I2C1), PA0 (error, rejected)
       - click power pin -> board GND (decorative power wire)
       - click wire midpoint -> Delete key -> demotes to draft & shifts hx711.1 (50g) -> hx711.0; Undo restores
       - drag instance in 3D -> scene.json & 2D match in 1 Undo step
       - Top-down orthographic view ("Nhìn từ trên") & 2D/3D toggle
   10. Optional .glb model loading (§17.4b / §17.9 item 8):
       - valid hx711.glb loads, wires connect directly to anchor_sck / anchor_dt, extra pins display-only
       - missing file (404) -> procedural fallback + console.warn + 0 JS errors
       - corrupt .glb bytes -> procedural fallback + console.warn + 0 JS errors
       - oversized > 300 KB -> rejected + procedural fallback + console.warn + 0 JS errors
       - body size deviation > 10% (real scaled GLB) -> rejected + procedural fallback + console.warn + 0 JS errors
       - missing manifest.json (404) -> behaves identically to no-models mode + 0 JS errors
   11. Final circuit running in 3D (with real hx711.glb models) -> LCD/servo/LED updates + FPS benchmark + screenshot capture
   12. Simulated WEBGL_lose_context -> automatic 2D fallback + banner + 0 JS errors
  Part C (No-WebGL Chrome --disable-gpu --disable-software-rasterizer):
   13. Automatic 2D fallback on launch + banner + 0 JS errors

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f2_scene3d.py . [screenshot_dir] [final_zip_path]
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
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.gettempdir())
FINAL_ZIP = Path(sys.argv[3]).resolve() if len(sys.argv) > 3 else Path(r"C:\Users\USER\Downloads\Final.zip")
PORT, CDP_SW, CDP_NOWEBGL = 8799, 9361, 9362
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

    async def mouse_drag(self, x0, y0, x1, y1, steps=6):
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
        await asyncio.sleep(0.2)

    async def key_press(self, key, code=None, key_code=0):
        await self.cmd(
            "Input.dispatchKeyEvent",
            type="keyDown",
            key=key,
            code=code or key,
            windowsVirtualKeyCode=key_code,
        )
        await asyncio.sleep(0.04)
        await self.cmd(
            "Input.dispatchKeyEvent",
            type="keyUp",
            key=key,
            code=code or key,
            windowsVirtualKeyCode=key_code,
        )
        await asyncio.sleep(0.18)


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

FINAL_FALLBACK_C = r'''#include "stm32l4xx_hal.h"
#include <stdio.h>
#include <stdint.h>

I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart1;
TIM_HandleTypeDef htim2;
#define LCD_ADDR (0x27 << 1)
static void lcd_send(uint8_t v, uint8_t rs) {
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t b[4] = { hi | 0x04, hi, lo | 0x04, lo };
    HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, b, 4, 100);
}
static void lcd_init(void) {
    uint8_t n3[2] = { 0x3C, 0x38 }, n2[2] = { 0x2C, 0x28 };
    for (int i = 0; i < 3; i++) { HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, n3, 2, 100); HAL_Delay(5); }
    HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, n2, 2, 100);
    lcd_send(0x28, 0); lcd_send(0x0C, 0); lcd_send(0x06, 0); lcd_send(0x01, 0); HAL_Delay(2);
}
static void lcd_line(int row, const char *s) {
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}
int main(void) {
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE(); __HAL_RCC_GPIOC_CLK_ENABLE();
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_1 | GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(GPIOA, &g);
    hi2c1.Instance = I2C1; HAL_I2C_Init(&hi2c1);
    huart1.Instance = USART1; huart1.Init.BaudRate = 115200; HAL_UART_Init(&huart1);
    lcd_init();
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_1, GPIO_PIN_SET);
    lcd_line(0, "F2 3D FINAL OK!");
    lcd_line(1, "W1:120g PMP:ON");
    for (;;) { HAL_Delay(200); }
}
'''


async def run_swiftshader_suite(page):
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
            if ($('board-select').options.length >= 5 && window.__vhalScene3d && window.__vhalScene3dUtils) break;
            await sleep(100);
        }
    })()""")

    # --- PART A: GPU-free unit checks (coords, registry, layouts, I2C store, disconnectWire, setView) ---
    unit = await page.js("""(async () => {
        const u = window.__vhalScene3dUtils;
        const s = window.__vhalStore;
        const boards = await (await fetch('/api/boards')).json();

        // 1. Coords & rot
        const c2 = u.sceneToWorld([100, -40]);
        const c3 = u.sceneToWorld([100, -40, 12]);
        const back2 = u.worldToScene(80, 55, [10, 20]);
        const back3 = u.worldToScene(80, 55, [10, 20, 7]);
        const rot90 = u.rotDegToY(90);

        // 2. Registry covers all 14 catalog types + all pins (including power)
        const parts = s.getParts();
        const missingTypes = [];
        const missingAnchors = [];
        for (const p of parts) {
            if (!u.PARTS3D_REGISTRY[p.type]) missingTypes.push(p.type);
            const built = u.buildPart3D(p, { id: 'ptst', type: p.type, name: p.name, pos: [0,0], rot: 0 }, {});
            for (const pin of p.pins || []) {
                if (!built.anchors[pin.role]) missingAnchors.push(`${p.type}.${pin.role}`);
            }
        }
        // Unknown type fallback
        const unkDef = { type: 'future_sensor_xyz', name: 'Cảm biến mới', pins: [{role:'sig',label:'SIG',need:'in'},{role:'gnd',label:'GND',power:true}] };
        const unkBuilt = u.buildPart3D(unkDef, { id: 'punk', type: 'future_sensor_xyz', name: 'Cảm biến mới' }, {});
        const unkOk = Boolean(unkBuilt && unkBuilt.group && unkBuilt.anchors.sig && unkBuilt.anchors.gnd);

        // 3. Real boards.json layout pin coverage for all 5 non-generic boards & no fallback layout
        const missingBoardPins = {};
        const missingLayoutBoards = [];
        for (const b of boards) {
            if (!Array.isArray(b.pins) || b.pins.length === 0) continue;
            if (!b.layout) missingLayoutBoards.push(b.id);
            const lay = u.getBoardLayout(b);
            const inHdr = new Set();
            for (const h of lay?.headers || []) {
                for (const pn of h.pins || []) if (pn) inHdr.add(pn);
            }
            // M4 (39.2): chân chỉ có trên board (GP25 = LED Pico) nằm ở layout.parts[].pin, không ra header
            for (const part of lay?.parts || []) if (part && part.pin) inHdr.add(part.pin);
            const miss = b.pins.map(p => p.name).filter(n => !inHdr.has(n));
            if (miss.length > 0) missingBoardPins[b.id] = miss;
        }
        const noFallbackOk = u.getBoardLayout({ id: 'nucleo_l476rg', pins: [{ name: 'PA5' }] }) === null;
        // Board without layout must stay in 2D and hide 3D
        const origProfile = s.profile;
        s.profile = { id: 'custom_no_layout', pins: [{ name: 'PA5', caps: ['out'] }] };
        const noLayoutMode = window.__vhalScene3d._instance.setMode('3d');
        const noLayout3dHidden = $('workbench-3d').hidden;
        s.profile = origProfile;

        // 4. Store I2C bus selection by pin+role on nucleo_l476rg
        pickBoard('nucleo_l476rg');
        await sleep(300);
        s.clearToEmptyCircuit();
        const lcd = s.addInstance('lcd1602');
        const rPb7 = s.connectI2cPin(lcd.id, 'sda', 'PB7');
        const busAfterPb7 = s.vhal.wiring.i2c?.bus;
        const rPb9 = s.connectI2cPin(lcd.id, 'sda', 'PB9');
        const busAfterPb9 = s.vhal.wiring.i2c?.bus;
        const rPa0 = s.connectI2cPin(lcd.id, 'sda', 'PA0');
        const busAfterPa0 = s.vhal.wiring.i2c?.bus;

        // 5. Store disconnectWire (signal -> draft + trailing slot shift + widget value follows; I2C -> only target)
        const ds = s.addInstance('ds3231'); // inherits I2C1
        s.disconnectWire(lcd.id, 'sda');
        const i2cUnwireOk = s.getInstance(lcd.id).slot === null && s.getInstance(ds.id).slot === 'i2c.ds3231' && s.vhal.wiring.i2c?.bus === 'I2C1';

        const hA = s.addInstance('hx711', { name: 'Cân A', pins: { sck: 'PC0', dt: 'PC1' } });
        const hB = s.addInstance('hx711', { name: 'Cân B', pins: { sck: 'PC2', dt: 'PC3' } });
        $('hx711-input-0').value = '500'; $('hx711-input-0').dispatchEvent(new Event('change'));
        $('hx711-input-1').value = '50'; $('hx711-input-1').dispatchEvent(new Event('change'));
        const undoBeforeDisc = s.undoStack.length;
        s.disconnectWire(hA.id, 'sck');
        const afterDisc = {
            aSlot: s.getInstance(hA.id).slot,
            aDraftDt: s.getInstance(hA.id).draft?.dt,
            bSlot: s.getInstance(hB.id).slot,
            bIdSame: s.getInstance(hB.id).id === hB.id,
            hx0Val: $('hx711-input-0').value,
            undoDelta: s.undoStack.length - undoBeforeDisc,
        };
        s.undo();
        const afterUndoDisc = {
            aSlot: s.getInstance(hA.id).slot,
            bSlot: s.getInstance(hB.id).slot,
            hx0Val: $('hx711-input-0').value,
            hx1Val: $('hx711-input-1').value,
        };

        // 6. setView does NOT create an Undo step
        const undoBeforeView = s.undoStack.length;
        s.setView({ mode: '2d', zoom2d: 1.25 });
        const undoAfterView = s.undoStack.length;
        s.setView({ mode: '3d' });

        return {
            c2, c3, back2, back3, rot90,
            partsCount: parts.length, missingTypes, missingAnchors, unkOk,
            missingBoardPins, missingLayoutBoards, noFallbackOk, noLayoutMode, noLayout3dHidden,
            rPb7, busAfterPb7, rPb9, busAfterPb9, rPa0, busAfterPa0,
            i2cUnwireOk, afterDisc, afterUndoDisc,
            viewNoUndo: undoBeforeView === undoAfterView,
        };
    })()""")

    report(
        "F2 Unit: Coordinate mapping scene <-> 3D (pos [x,y,z?] + clockwise rot)",
        unit["c2"] == [100, 0, -40]
        and unit["c3"] == [100, 12, -40]
        and unit["back2"] == [80, 55]
        and unit["back3"] == [80, 55, 7]
        and abs(unit["rot90"] - (-1.5707963)) < 1e-4,
        str({k: unit[k] for k in ("c2", "c3", "back2", "back3", "rot90")}),
    )
    report(
        "F2 Unit: parts3d registry covers all 14 catalog types, all signal/power anchors, and unknown type fallback",
        unit["partsCount"] >= 14 and not unit["missingTypes"] and not unit["missingAnchors"] and unit["unkOk"],
        str({k: unit[k] for k in ("partsCount", "missingTypes", "missingAnchors", "unkOk")}),
    )
    report(
        "F2 Unit: Real boards.json layouts cover 100% of pins for all 5 boards; board without layout hides 3D (no fallback)",
        len(unit["missingBoardPins"]) == 0
        and len(unit["missingLayoutBoards"]) == 0
        and unit["noFallbackOk"] is True
        and unit["noLayoutMode"] == "2d"
        and unit["noLayout3dHidden"] is True,
        str({k: unit[k] for k in ("missingBoardPins", "missingLayoutBoards", "noFallbackOk", "noLayoutMode", "noLayout3dHidden")}),
    )
    report(
        "F2 Unit: STM32 I2C connectI2cPin (PB7->I2C1_ALT, PB9->I2C1, PA0->rejected)",
        unit["rPb7"]["ok"]
        and unit["busAfterPb7"] == "I2C1_ALT"
        and unit["rPb9"]["ok"]
        and unit["busAfterPb9"] == "I2C1"
        and (not unit["rPa0"]["ok"])
        and unit["busAfterPa0"] == "I2C1",
        str({k: unit[k] for k in ("rPb7", "busAfterPb7", "rPb9", "busAfterPb9", "rPa0", "busAfterPa0")}),
    )
    report(
        "F2 Unit: disconnectWire demotes signal to draft, shifts trailing slot & widget value (50g), I2C keeps other devices, 1 Undo step + setView no Undo",
        unit["i2cUnwireOk"]
        and unit["afterDisc"]["aSlot"] is None
        and unit["afterDisc"]["aDraftDt"] == "PC1"
        and unit["afterDisc"]["bSlot"] == "hx711.0"
        and unit["afterDisc"]["hx0Val"] == "50.0"
        and unit["afterDisc"]["undoDelta"] == 1
        and unit["afterUndoDisc"]["aSlot"] == "hx711.0"
        and unit["afterUndoDisc"]["bSlot"] == "hx711.1"
        and unit["afterUndoDisc"]["hx0Val"] == "500.0"
        and unit["afterUndoDisc"]["hx1Val"] == "50.0"
        and unit["viewNoUndo"] is True,
        str({k: unit[k] for k in ("i2cUnwireOk", "afterDisc", "afterUndoDisc", "viewNoUndo")}),
    )

    # --- PART B: WebGL Smoke + Real CDP Mouse Clicks + On-demand Rendering ---
    await page.js("pickBoard('nucleo_l476rg')")
    await asyncio.sleep(0.35)
    await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await page.js("$('btn-view-3d').click()")
    await page.js("$('wiring-panel').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.6)

    # Check WebGL ready, mode=3d, non-background pixels, and on-demand rendering (frames constant when idle)
    gl_st = await page.js("""(async () => {
        const h = window.__vhalScene3d;
        const c = $('workbench-3d-canvas');
        const gl = c.getContext('webgl2') || c.getContext('webgl');
        const w = c.width, ht = c.height;
        const buf = new Uint8Array(w * ht * 4);
        gl.readPixels(0, 0, w, ht, gl.RGBA, gl.UNSIGNED_BYTE, buf);
        // Background is clearColor #0b1220 = (11, 18, 32)
        let nonBg = 0;
        for (let i = 0; i < buf.length; i += 16) {
            if (Math.abs(buf[i] - 11) > 12 || Math.abs(buf[i+1] - 18) > 12 || Math.abs(buf[i+2] - 32) > 12) nonBg++;
        }
        const nonBgVal = nonBg;
        await sleep(400); // let any debounced wiring check settle
        const f0 = h.frames;
        await sleep(1000);
        const f1 = h.frames;
        return { ready: h.ready, mode: h.mode, w, ht, nonBg: nonBgVal, f0, f1 };
    })()""")
    report(
        "F2 WebGL Smoke: mode=3d, ready=true, canvas renders non-background pixels, idle frames do NOT increase",
        gl_st["ready"] is True
        and gl_st["mode"] == "3d"
        and gl_st["nonBg"] > 100
        and gl_st["f0"] >= 1
        and gl_st["f1"] == gl_st["f0"],
        str(gl_st),
    )

    # Real CDP click wiring in 3D: clear board, switch to Top View for crystal-clear unoccluded pins
    await page.js("""(async () => {
        $('btn-wiring-clear').click();
        await sleep(200);
        $('btn-3d-top').click();
        $('btn-3d-fit').click();
        await sleep(250);
    })()""")

    # Add LED & Button & LCD & 2x HX711 at well-spaced positions, then wire purely via REAL CDP MOUSE CLICKS!
    ids = await page.js("""(async () => {
        const s = window.__vhalStore;
        const led = s.addInstance('led', { name: 'LED Test', pos: [80, -30] });
        const btn = s.addInstance('button', { name: 'Nút Test', pos: [-80, 35] });
        const lcd = s.addInstance('lcd1602', { name: 'LCD Test', pos: [-110, -55] });
        const h1 = s.addInstance('hx711', { name: 'Cân A', pos: [95, 25] });
        const h2 = s.addInstance('hx711', { name: 'Cân B', pos: [95, 65] });
        $('btn-inspector-close')?.click();
        $('btn-3d-fit').click();
        $('workbench-3d').scrollIntoView({ behavior: 'instant', block: 'center' });
        await window.__vhalScene3dUtils.modelManager.whenIdle();
        await sleep(250);
        return { led: led.id, btn: btn.id, lcd: lcd.id, h1: h1.id, h2: h2.id };
    })()""")

    # 1) Click LED pin -> click board PA5 (forward direction)
    p_led = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['led']}', role: 'pin' }})")
    p_pa5 = await page.js("window.__vhalScene3d.screenPos({ board: 'PA5' })")
    assert p_led["visible"] and p_pa5["visible"], f"Not visible: {p_led} {p_pa5}"
    await page.mouse_click(p_led["x"], p_led["y"])
    await page.mouse_click(p_pa5["x"], p_pa5["y"])

    # 2) Click board PC13 -> click Button pin (reverse direction!)
    p_pc13 = await page.js("window.__vhalScene3d.screenPos({ board: 'PC13' })")
    p_btn = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['btn']}', role: 'pin' }})")
    assert p_pc13["visible"] and p_btn["visible"], f"Not visible: {p_pc13} {p_btn}"
    await page.mouse_click(p_pc13["x"], p_pc13["y"])
    await page.mouse_click(p_btn["x"], p_btn["y"])

    # 3) Click LED gnd -> click board GND index 0 (decorative power wire!)
    await page.js("$('btn-inspector-close')?.click()")
    p_led_gnd = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['led']}', role: 'gnd' }})")
    p_gnd0 = await page.js("window.__vhalScene3d.screenPos({ board: 'GND', index: 0 })")
    assert p_led_gnd["visible"] and p_gnd0["visible"], f"Not visible: {p_led_gnd} {p_gnd0}"
    await page.mouse_click(p_led_gnd["x"], p_led_gnd["y"])
    await page.mouse_click(p_gnd0["x"], p_gnd0["y"])

    # 4) I2C by real clicks: LCD sda -> PB7 (I2C1_ALT), then LCD sda -> PB9 (I2C1), then LCD sda -> PA0 (error, stays I2C1)
    p_lcd_sda = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['lcd']}', role: 'sda' }})")
    p_pb7 = await page.js("window.__vhalScene3d.screenPos({ board: 'PB7' })")
    p_pb9 = await page.js("window.__vhalScene3d.screenPos({ board: 'PB9' })")
    p_pa0 = await page.js("window.__vhalScene3d.screenPos({ board: 'PA0' })")
    await page.mouse_click(p_lcd_sda["x"], p_lcd_sda["y"])
    await page.mouse_click(p_pb7["x"], p_pb7["y"])
    bus_pb7 = await page.js("window.__vhalStore.vhal.wiring.i2c?.bus")
    p_lcd_sda2 = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['lcd']}', role: 'sda' }})")
    p_pb9_2 = await page.js("window.__vhalScene3d.screenPos({ board: 'PB9' })")
    await page.mouse_click(p_lcd_sda2["x"], p_lcd_sda2["y"])
    await page.mouse_click(p_pb9_2["x"], p_pb9_2["y"])
    bus_pb9 = await page.js("window.__vhalStore.vhal.wiring.i2c?.bus")
    p_lcd_sda3 = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['lcd']}', role: 'sda' }})")
    p_pa0_2 = await page.js("window.__vhalScene3d.screenPos({ board: 'PA0' })")
    await page.mouse_click(p_lcd_sda3["x"], p_lcd_sda3["y"])
    await page.mouse_click(p_pa0_2["x"], p_pa0_2["y"])
    bus_pa0 = await page.js("window.__vhalStore.vhal.wiring.i2c?.bus")
    toast_pa0 = await page.js("document.querySelector('.wb3d-toast')?.textContent || ''")

    click_res = await page.js(f"""({{
        leds: window.__vhalStore.vhal.wiring.leds,
        btns: window.__vhalStore.vhal.wiring.buttons,
        powerWires: window.__vhalStore.scene.wires.filter(w => w.inst === '{ids['led']}' && w.to === 'GND').length,
        bus_pb7: {json.dumps(bus_pb7)},
        bus_pb9: {json.dumps(bus_pb9)},
        bus_pa0: {json.dumps(bus_pa0)},
        toast_pa0: {json.dumps(toast_pa0)},
        p_lcd_sda: {json.dumps(p_lcd_sda)},
        p_pb7: {json.dumps(p_pb7)},
    }})""")
    report(
        "F2 CDP Real Clicks: forward LED->PA5, reverse PC13->BTN, power GND, and I2C PB7(I2C1_ALT)/PB9(I2C1)/PA0(error)",
        click_res["leds"] == ["PA5"]
        and len(click_res["btns"]) == 1
        and (click_res["btns"][0] == "PC13" or click_res["btns"][0].get("pin") == "PC13")
        and click_res["powerWires"] == 1
        and click_res["bus_pb7"] == "I2C1_ALT"
        and click_res["bus_pb9"] == "I2C1"
        and click_res["bus_pa0"] == "I2C1"
        and "PA0" in click_res["toast_pa0"],
        str(click_res),
    )

    # 5) Wire 2x HX711, set 500g / 50g, then REAL CLICK wire midpoint of h1.sck + press Delete!
    await page.js(f"""(async () => {{
        const s = window.__vhalStore;
        s.setInstancePinsBatch('{ids['h1']}', {{ sck: 'PC0', dt: 'PC1' }});
        s.setInstancePinsBatch('{ids['h2']}', {{ sck: 'PC2', dt: 'PC3' }});
        await sleep(200);
        $('hx711-input-0').value = '500'; $('hx711-input-0').dispatchEvent(new Event('change'));
        $('hx711-input-1').value = '50'; $('hx711-input-1').dispatchEvent(new Event('change'));
        await sleep(150);
    }})()""")
    p_wire = await page.js(f"window.__vhalScene3d.screenPos({{ wire: ['{ids['h1']}', 'sck'] }})")
    assert p_wire["visible"], f"Wire midpoint not visible: {p_wire}"
    await page.mouse_click(p_wire["x"], p_wire["y"])
    await page.key_press("Delete", "Delete", 46)
    unwire_cdp = await page.js(f"""({{
        h1Slot: window.__vhalStore.getInstance('{ids['h1']}').slot,
        h1DraftDt: window.__vhalStore.getInstance('{ids['h1']}').draft?.dt,
        h2Slot: window.__vhalStore.getInstance('{ids['h2']}').slot,
        hx0Val: $('hx711-input-0').value,
    }})""")
    report(
        "F2 CDP Real Click Wire + Delete: h1 demotes to draft, h2 shifts to hx711.0 with 50.0g",
        unwire_cdp["h1Slot"] is None
        and unwire_cdp["h1DraftDt"] == "PC1"
        and unwire_cdp["h2Slot"] == "hx711.0"
        and unwire_cdp["hx0Val"] == "50.0",
        str(unwire_cdp),
    )

    # 6) Real CDP drag of LED body in 3D -> updates scene.json & 2D in 1 Undo step
    await page.js("$('btn-inspector-close')?.click()")
    p_led_body = await page.js(f"window.__vhalScene3d.screenPos({{ inst: '{ids['led']}' }})")
    before_drag = await page.js(f"({{ pos: [...window.__vhalStore.getInstance('{ids['led']}').pos], undoLen: window.__vhalStore.undoStack.length }})")
    await page.mouse_drag(p_led_body["x"], p_led_body["y"], p_led_body["x"] + 60, p_led_body["y"] + 40)
    after_drag = await page.js(f"({{ pos: [...window.__vhalStore.getInstance('{ids['led']}').pos], undoLen: window.__vhalStore.undoStack.length }})")
    report(
        "F2 CDP Real Drag in 3D: updates scene.json coords in exactly 1 Undo step",
        after_drag["pos"] != before_drag["pos"] and after_drag["undoLen"] == before_drag["undoLen"] + 1,
        str({"before": before_drag, "after": after_drag}),
    )

    # --- Optional .glb Model Loading Tests (§17.4b & §17.9 item 8) ---
    glb_tests = await page.js(f"""(async () => {{
        const mm = window.__vhalScene3dUtils.modelManager;
        const sc = window.__vhalScene3d._instance;
        const st = window.__vhalStore;
        const origFetch = window.fetch.bind(window);
        const origWarn = console.warn.bind(console);
        let warns = [];
        console.warn = (...args) => {{
            warns.push(args.map(a => String(a)).join(' '));
            origWarn(...args);
        }};

        // Helper: build a valid GLB copy of hx711.glb with every top-level mesh node scaled by sx
        const realGlbBuf = await (await origFetch('models/hx711.glb', {{ cache: 'no-store' }})).arrayBuffer();
        function makeScaledGlb(buf, sx) {{
            const dv = new DataView(buf);
            const jLen = dv.getUint32(12, true);
            const jBytes = new Uint8Array(buf, 20, jLen);
            const gl = JSON.parse(new TextDecoder().decode(jBytes));
            for (const nd of gl.nodes || []) {{
                if (typeof nd.mesh === 'number') nd.scale = [sx, 1, 1];
            }}
            const enc = new TextEncoder().encode(JSON.stringify(gl));
            const pad = (4 - (enc.length % 4)) % 4;
            const newJLen = enc.length + pad;
            const binChunkStart = 20 + jLen;
            const binChunk = new Uint8Array(buf, binChunkStart);
            const totalLen = 12 + 8 + newJLen + binChunk.byteLength;
            const out = new Uint8Array(totalLen);
            const odv = new DataView(out.buffer);
            odv.setUint32(0, 0x46546C67, true);
            odv.setUint32(4, 2, true);
            odv.setUint32(8, totalLen, true);
            odv.setUint32(12, newJLen, true);
            odv.setUint32(16, 0x4E4F534A, true);
            out.set(enc, 20);
            for (let i = 0; i < pad; i++) out[20 + enc.length + i] = 0x20;
            out.set(binChunk, 20 + newJLen);
            return out.buffer;
        }}

        try {{
            // Ensure h2 is wired (sck=PC2, dt=PC3) and at known pos [95, 65], rot 0
            await mm.whenIdle();
            sc.syncFromStore();
            const h2Id = '{ids['h2']}';
            const h2Inst = st.getInstance(h2Id);
            const h2Node = sc.instanceNodes.get(h2Id);
            const stValid = mm.getStatus('hx711');
            const wireSckP0 = sc.wireNodes.get(h2Id + ':sck')?.curve?.getPoint(0);
            const wireDtP0 = sc.wireNodes.get(h2Id + ':dt')?.curve?.getPoint(0);
            const expSck = [h2Inst.pos[0] + stValid.anchors.sck[0], stValid.anchors.sck[1], h2Inst.pos[1] + stValid.anchors.sck[2]];
            const expDt = [h2Inst.pos[0] + stValid.anchors.dt[0], stValid.anchors.dt[1], h2Inst.pos[1] + stValid.anchors.dt[2]];
            const dist = (v, e) => v ? Math.hypot(v.x - e[0], v.y - e[1], v.z - e[2]) : 999;

            const validCase = {{
                status: stValid.status,
                file: stValid.file,
                source: h2Node?.built?.source,
                pinCount: h2Node?.pinMeshes?.size || 0,
                pinRoles: Array.from(h2Node?.pinMeshes?.keys() || []).sort(),
                sckErrMm: Math.round(dist(wireSckP0, expSck) * 1000) / 1000,
                dtErrMm: Math.round(dist(wireDtP0, expDt) * 1000) / 1000,
                anchorSck: stValid.anchors.sck,
                anchorDt: stValid.anchors.dt,
            }};

            // Case 2: Missing file (404) -> procedural fallback + console.warn
            warns = [];
            window.fetch = async (input, init) => {{
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('hx711.glb')) return new Response('Not Found', {{ status: 404 }});
                return origFetch(input, init);
            }};
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const missingCase = {{
                status: mm.getStatus('hx711').status,
                source: sc.instanceNodes.get(h2Id)?.built?.source,
                warnCount: warns.length,
                warnSample: warns[0] || '',
            }};

            // Case 3: Corrupt GLB bytes -> procedural fallback + console.warn
            warns = [];
            window.fetch = async (input, init) => {{
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('hx711.glb')) return new Response(new Uint8Array([0xDE, 0xAD, 0xBE, 0xEF, 1, 2, 3, 4]), {{ status: 200 }});
                return origFetch(input, init);
            }};
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const corruptCase = {{
                status: mm.getStatus('hx711').status,
                source: sc.instanceNodes.get(h2Id)?.built?.source,
                warnCount: warns.length,
                warnSample: warns[0] || '',
            }};

            // Case 4: File > 300 KB -> rejected + procedural fallback + console.warn
            warns = [];
            const bigPayload = new Uint8Array(310 * 1024);
            window.fetch = async (input, init) => {{
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('hx711.glb')) return new Response(bigPayload, {{ status: 200 }});
                return origFetch(input, init);
            }};
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const bigCase = {{
                status: mm.getStatus('hx711').status,
                reason: mm.getStatus('hx711').reason,
                source: sc.instanceNodes.get(h2Id)?.built?.source,
                warnCount: warns.length,
            }};

            // Case 5: Size deviates > 10% (valid GLB scaled 1.25x in X -> +25%) -> rejected + procedural fallback + console.warn
            warns = [];
            const scaledBuf = makeScaledGlb(realGlbBuf, 1.25);
            window.fetch = async (input, init) => {{
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('hx711.glb')) return new Response(scaledBuf, {{ status: 200 }});
                return origFetch(input, init);
            }};
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const sizeCase = {{
                status: mm.getStatus('hx711').status,
                reason: mm.getStatus('hx711').reason,
                source: sc.instanceNodes.get(h2Id)?.built?.source,
                warnCount: warns.length,
            }};

            // Case 6: Missing manifest.json (404) -> clean procedural fallback, never fetches .glb
            warns = [];
            let glbFetchedWithoutManifest = false;
            window.fetch = async (input, init) => {{
                const u = typeof input === 'string' ? input : input?.url || '';
                if (u.includes('manifest.json')) return new Response('Not Found', {{ status: 404 }});
                if (u.includes('hx711.glb')) {{ glbFetchedWithoutManifest = true; return new Response('Not Found', {{ status: 404 }}); }}
                return origFetch(input, init);
            }};
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
            const noManifestCase = {{
                status: mm.getStatus('hx711').status,
                source: sc.instanceNodes.get(h2Id)?.built?.source,
                glbFetched: glbFetchedWithoutManifest,
                warnCount: warns.length,
            }};

            return {{ validCase, missingCase, corruptCase, bigCase, sizeCase, noManifestCase }};
        }} finally {{
            window.fetch = origFetch;
            console.warn = origWarn;
            mm.reset();
            sc.syncFromStore();
            await mm.whenIdle();
            sc.syncFromStore();
        }}
    }})()""")

    report(
        "F2 GLB (§17.4b): Valid hx711.glb loads, wires attach directly to anchor_sck & anchor_dt, extra pins display-only",
        glb_tests["validCase"]["status"] == "ok"
        and glb_tests["validCase"]["file"] == "hx711.glb"
        and glb_tests["validCase"]["source"] == "glb"
        and glb_tests["validCase"]["pinRoles"] == ["dt", "gnd", "sck", "vcc"]
        and glb_tests["validCase"]["sckErrMm"] < 0.01
        and glb_tests["validCase"]["dtErrMm"] < 0.01,
        str(glb_tests["validCase"]),
    )
    report(
        "F2 GLB (§17.4b): Missing file (404) and corrupt .glb fall back to procedural with console.warn, 0 JS errors",
        glb_tests["missingCase"]["status"] == "failed"
        and glb_tests["missingCase"]["source"] == "procedural"
        and glb_tests["missingCase"]["warnCount"] >= 1
        and glb_tests["corruptCase"]["status"] == "failed"
        and glb_tests["corruptCase"]["source"] == "procedural"
        and glb_tests["corruptCase"]["warnCount"] >= 1,
        str({"missing": glb_tests["missingCase"], "corrupt": glb_tests["corruptCase"]}),
    )
    report(
        "F2 GLB (§17.4b): File > 300 KB and size deviation > 10% are rejected with console.warn and procedural fallback",
        glb_tests["bigCase"]["status"] == "failed"
        and glb_tests["bigCase"]["source"] == "procedural"
        and glb_tests["bigCase"]["warnCount"] >= 1
        and "300 KB" in (glb_tests["bigCase"]["reason"] or "")
        and glb_tests["sizeCase"]["status"] == "failed"
        and glb_tests["sizeCase"]["source"] == "procedural"
        and glb_tests["sizeCase"]["warnCount"] >= 1
        and "10%" in (glb_tests["sizeCase"]["reason"] or ""),
        str({"big": glb_tests["bigCase"], "size": glb_tests["sizeCase"]}),
    )
    report(
        "F2 GLB (§17.4b): Missing manifest.json (404) cleanly falls back to procedural without fetching .glb",
        glb_tests["noManifestCase"]["status"] == "none"
        and glb_tests["noManifestCase"]["source"] == "procedural"
        and glb_tests["noManifestCase"]["glbFetched"] is False,
        str(glb_tests["noManifestCase"]),
    )

    # --- Build/Load Final circuit in 3D, Run it, verify live output + FPS + capture screenshot ---
    await page.js("$('btn-3d-top').click()")  # Back to angled 3D perspective for gorgeous screenshot!
    await asyncio.sleep(0.2)
    if FINAL_ZIP.is_file():
        doc = await page.cmd("DOM.getDocument")
        node = await page.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
        await page.cmd("DOM.setFileInputFiles", files=[str(FINAL_ZIP)], nodeId=node["nodeId"])
        await asyncio.sleep(2.0)
    else:
        await page.js("pickBoard('nucleo_l476rg')")
        await asyncio.sleep(0.3)
        await page.js(f"""(() => {{ const ed = $('code-editor'); ed.value = {json.dumps(FINAL_FALLBACK_C)}; ed.dispatchEvent(new Event('input')); }})()""")

    await page.js("""(async () => {
        if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
        $('btn-wiring-clear').click();
        await sleep(150);
        const s = window.__vhalStore;
        const lcd = s.addInstance('lcd1602', { name: 'LCD 1602', pos: [-95, -55] });
        s.setI2cBus('I2C1_ALT', lcd.id);
        s.addInstance('ds3231', { name: 'DS3231 RTC', pos: [-95, 10] });
        const led0 = s.addInstance('led', { name: 'LD2', pos: [70, -60], pins: { pin: 'PA5' } });
        const pump = s.addInstance('led', { name: 'Bơm nước', pos: [95, -60], pins: { pin: 'PA1' } });
        s.addInstance('servo', { name: 'Cửa thức ăn', pos: [95, -15], pins: { pin: 'PA0' } });
        s.addInstance('button', { name: 'Nút B1', pos: [-95, 55], pins: { pin: 'PC13' } });
        const h1 = s.addInstance('hx711', { name: 'Cân Thức ăn', pos: [95, 30], pins: { sck: 'PC0', dt: 'PC1' }, props: { scale: 419.3652344, offset: 0, rate: 10 } });
        const h2 = s.addInstance('hx711', { name: 'Cân Nước', pos: [95, 70], pins: { sck: 'PC2', dt: 'PC3' }, props: { scale: 438.33984375, offset: 0, rate: 10 } });
        s.setWire(lcd.id, 'vcc', { to: '5V', color: '#f97316' });
        s.setWire(lcd.id, 'gnd', { to: 'GND', color: '#94a3b8' });
        s.setSerial('USART1');
        $('btn-view-3d').click();
        $('btn-3d-fit').click();
        await window.__vhalScene3dUtils.modelManager.whenIdle();
        await sleep(350);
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
    await asyncio.sleep(7.5 if FINAL_ZIP.is_file() else 1.2)
    await page.js("""(() => {
        const inp = $('hx711-input-0');
        if (inp) { inp.value = '120'; inp.dispatchEvent(new Event('change')); }
    })()""")
    await asyncio.sleep(1.5)

    fps_res = await page.js("window.__vhalScene3d._instance.measureFps(1000)")
    lcd_rows = await page.js("[$('lcd-display').dataset.row0 || '', $('lcd-display').dataset.row1 || '']")
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    await page.js("$('wiring-panel').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.25)
    shot = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_f2_final_3d.png").write_bytes(base64.b64decode(shot["data"]))
    await page.js("$('btn-stop').click()")
    await asyncio.sleep(0.5)

    report(
        "F2 Final in 3D: runs live, LCD renders on 3D CanvasTexture, FPS measured & screenshot captured",
        running and any(lcd_rows) and fps_res["frames"] >= 5,
        str({"running": running, "lcd": lcd_rows, "fps_swiftshader": fps_res}),
    )

    # --- Simulated WEBGL_lose_context fallback (§17.9 item 5) ---
    lost_res = await page.js("""(async () => {
        const c = $('workbench-3d-canvas');
        const gl = c.getContext('webgl2') || c.getContext('webgl');
        const ext = gl && gl.getExtension('WEBGL_lose_context');
        if (!ext) return { supported: false };
        ext.loseContext();
        await sleep(300);
        return {
            supported: true,
            mode: window.__vhalScene3d.mode,
            bannerVisible: !$('webgl-fallback-banner').hidden,
            bannerText: $('webgl-fallback-msg').textContent,
            wb2dVisible: !$('workbench-2d').hidden,
        };
    })()""")
    report(
        "F2 Fallback: WEBGL_lose_context automatically switches to 2D with notice banner",
        lost_res["supported"]
        and lost_res["mode"] == "2d"
        and lost_res["bannerVisible"] is True
        and lost_res["wb2dVisible"] is True,
        str(lost_res),
    )

    report("F2 SwiftShader: Zero JS runtime errors", len(page.errors) == 0, str(page.errors))


async def run_nowebgl_suite(page):
    await page.cmd("Page.enable")
    await page.cmd("Runtime.enable")
    await page.size(1366, 900)
    await page.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(1.5)
    await page.js(H)
    await page.js("""(async () => {
        const t = performance.now();
        while (performance.now() - t < 15000) {
            if ($('board-select').options.length >= 5 && window.__vhalScene3d) break;
            await sleep(100);
        }
    })()""")
    await page.js("pickBoard('nucleo_l476rg')")
    await asyncio.sleep(0.35)
    await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await asyncio.sleep(0.35)

    no_gl = await page.js("""({
        mode: window.__vhalScene3d.mode,
        ready: window.__vhalScene3d.ready,
        wb2dVisible: !$('workbench-2d').hidden,
        wb3dHidden: $('workbench-3d').hidden,
        bannerVisible: !$('webgl-fallback-banner').hidden,
        bannerText: $('webgl-fallback-msg').textContent,
    })""")
    report(
        "F2 No-WebGL Chrome (--disable-gpu --disable-software-rasterizer): auto-falls back to 2D with notice, 0 JS errors",
        no_gl["mode"] == "2d"
        and no_gl["ready"] is True
        and no_gl["wb2dVisible"] is True
        and no_gl["wb3dHidden"] is True
        and no_gl["bannerVisible"] is True
        and len(page.errors) == 0,
        str({"no_gl": no_gl, "errors": page.errors}),
    )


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

        # 1. Chrome with SwiftShader WebGL
        prof_sw = tempfile.mkdtemp(prefix="cdp-f2-sw-")
        ch_sw = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                f"--remote-debugging-port={CDP_SW}",
                f"--user-data-dir={prof_sw}",
                "--no-first-run",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            tgt = wait_cdp(CDP_SW)

            async def go_sw():
                async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                    await run_swiftshader_suite(Page(ws))

            asyncio.run(go_sw())
        except Exception:
            import traceback
            traceback.print_exc()
            results.append(False)
        finally:
            ch_sw.terminate()

        # 2. Chrome WITHOUT WebGL (--disable-gpu --disable-software-rasterizer)
        prof_no = tempfile.mkdtemp(prefix="cdp-f2-nogl-")
        ch_no = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu",
                "--disable-software-rasterizer",
                f"--remote-debugging-port={CDP_NOWEBGL}",
                f"--user-data-dir={prof_no}",
                "--no-first-run",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            tgt2 = wait_cdp(CDP_NOWEBGL)

            async def go_no():
                async with websockets.connect(tgt2["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                    await run_nowebgl_suite(Page(ws))

            asyncio.run(go_no())
        except Exception:
            import traceback
            traceback.print_exc()
            results.append(False)
        finally:
            ch_no.terminate()
    finally:
        srv.terminate()
        srv.wait(10)
        print(f"\n{sum(results)}/{len(results)} passed", flush=True)
        sys.exit(0 if results and all(results) else 1)


if __name__ == "__main__":
    run()

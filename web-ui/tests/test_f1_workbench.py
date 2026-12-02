"""Phase F1 verification suite (no GPU required) via real bridge.server:app + Chrome CDP.

Covers BRIEF_F1_GEMINI.md & PROJECT_SPEC §16:
  1. GET /api/parts + Part Library driven by catalog (custom max test without code changes, generic hidden)
  2. ProjectStore Undo/Redo (instances, pins, pos, rot, wires) & Ctrl+Z separation from code editor
  3. Removing hx711.0 shifts hx711.1 -> hx711.0 while preserving ID & custom name in 1 Undo step
  4. Pin caps filtering (need: out/in/adc/pwm) + debounced POST /api/wiring/check inline issues + I2C bus warning
  5. Zip round-trip (vhal.json + scene.json JSON-equivalent), E1-E4 sceneless compat, corrupt scene.json NOT overwritten
  6. UI end-to-end: build Final circuit from empty project via Part Library -> Run -> LCD shows text
  7. Responsive check (1366x768 & 420px) + 2D workbench screenshot capture

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f1_workbench.py . [screenshot_dir]
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from io import BytesIO
from pathlib import Path

import httpx
import websockets

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.gettempdir())
PORT, CDP = 8798, 9358
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

results = []
skipped = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


def report_skip(name, reason="F1 runtime/bridge chưa có"):
    skipped.append((name, reason))
    print(f"[SKIP] {name} -- {reason}", flush=True)


FINAL_MAIN_C = r'''#include "stm32l4xx_hal.h"
#include <stdio.h>
#include <stdint.h>

I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart1;

#define LCD_ADDR (0x27 << 1)
#define RTC_ADDR (0x68 << 1)

static void lcd_send(uint8_t v, uint8_t rs) {
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t b[4] = { hi | 0x04, hi, lo | 0x04, lo };
    HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, b, 4, 100);
}

static void lcd_init(void) {
    uint8_t n3[2] = { 0x3C, 0x38 }, n2[2] = { 0x2C, 0x28 };
    for (int i = 0; i < 3; i++) { HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, n3, 2, 100); HAL_Delay(5); }
    HAL_I2C_Master_Transmit(&hi2c1, LCD_ADDR, n2, 2, 100);
    lcd_send(0x28, 0); lcd_send(0x0C, 0); lcd_send(0x06, 0); lcd_send(0x01, 0);
    HAL_Delay(2);
}

static void lcd_line(int row, const char *s) {
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

static int32_t hx711_read(GPIO_TypeDef *port, uint16_t sck, uint16_t dt) {
    uint32_t t0 = HAL_GetTick();
    while (HAL_GPIO_ReadPin(port, dt) == GPIO_PIN_SET) {
        if (HAL_GetTick() - t0 > 150) return 0;
        HAL_Delay(1);
    }
    int32_t val = 0;
    for (int i = 0; i < 24; i++) {
        HAL_GPIO_WritePin(port, sck, GPIO_PIN_SET);
        val = (val << 1) | (HAL_GPIO_ReadPin(port, dt) == GPIO_PIN_SET ? 1 : 0);
        HAL_GPIO_WritePin(port, sck, GPIO_PIN_RESET);
    }
    HAL_GPIO_WritePin(port, sck, GPIO_PIN_SET);
    HAL_GPIO_WritePin(port, sck, GPIO_PIN_RESET);
    if (val & 0x800000) val |= ~0xFFFFFF;
    return val;
}

int main(void) {
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_5; g.Mode = GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(GPIOA, &g);
    g.Pin = GPIO_PIN_0 | GPIO_PIN_2; g.Mode = GPIO_MODE_OUTPUT_PP; HAL_GPIO_Init(GPIOC, &g);
    g.Pin = GPIO_PIN_1 | GPIO_PIN_3 | GPIO_PIN_13; g.Mode = GPIO_MODE_INPUT; HAL_GPIO_Init(GPIOC, &g);

    hi2c1.Instance = I2C1; HAL_I2C_Init(&hi2c1);
    huart1.Instance = USART1; huart1.Init.BaudRate = 115200; HAL_UART_Init(&huart1);

    lcd_init();
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_5, GPIO_PIN_SET);
    printf("F1 Final workbench ready\r\n");
    for (;;) {
        int32_t raw1 = hx711_read(GPIOC, GPIO_PIN_0, GPIO_PIN_1);
        int32_t raw2 = hx711_read(GPIOC, GPIO_PIN_2, GPIO_PIN_3);
        int g1 = (int)((raw1 + 210) / 420);
        int g2 = (int)((raw2 + 210) / 420);
        char l0[32], l1[32];
        snprintf(l0, sizeof l0, "FINAL W1:%dg", g1);
        snprintf(l1, sizeof l1, "W2:%dg OK", g2);
        lcd_line(0, l0);
        lcd_line(1, l1);
        HAL_Delay(200);
    }
}
'''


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
            if msg.get("method") == "Runtime.exceptionThrown":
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


async def main(page, has_parts_api, has_check_api):
    await page.cmd("Page.enable")
    await page.cmd("Runtime.enable")
    await page.size(1366, 768)
    await page.cmd("Page.navigate", url=URL)
    await asyncio.sleep(1.0)
    await page.js(H)
    await page.js("""(async () => {
        const t = performance.now();
        while (performance.now() - t < 15000) {
            if ($('board-select').options.length >= 5) break;
            await sleep(100);
        }
    })()""")

    # 1. Generic board hides 2D/3D Workbench & disables part cards (palette stays visible in F7 Studio for board switching)
    await page.js("pickBoard('generic')")
    await asyncio.sleep(0.3)
    gen_st = await page.js("""({
        wbHidden: $('workbench-2d').hidden,
        wb3dHidden: $('workbench-3d').hidden,
        ledDisabled: Boolean(document.querySelector('#part-library [data-part-type="led"]')?.disabled),
        catalogFromServer: window.__vhalStore.catalogFromServer,
        partsCount: window.__vhalStore.getParts().length,
    })""")
    report(
        "F1: generic board hides 2D/3D Workbench & disables part cards",
        gen_st["wbHidden"] and gen_st["wb3dHidden"] and gen_st["ledDisabled"],
        str(gen_st),
    )
    if has_parts_api:
        report(
            "F1: GET /api/parts loaded dynamically into ProjectStore",
            gen_st["catalogFromServer"] is True and gen_st["partsCount"] >= 14,
            str(gen_st),
        )
    else:
        report_skip("F1: GET /api/parts loaded dynamically into ProjectStore")

    # 2. Store Undo/Redo & hx711.0 removal slot shift preserving ID + custom name
    await page.js("pickBoard('nucleo_l476rg')")
    await asyncio.sleep(0.3)
    await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await asyncio.sleep(0.2)

    store_res = await page.js("""(async () => {
        const s = window.__vhalStore;
        s.clearToEmptyCircuit();
        const a = s.addInstance('hx711', { name: 'Cân Trái', pos: [-140, -60], pins: { sck: 'PC0', dt: 'PC1' } });
        const b = s.addInstance('hx711', { name: 'Cân Phải', pos: [140, 60], pins: { sck: 'PC2', dt: 'PC3' } });
        const adcA = s.addInstance('pot', { name: 'Biến trở A', pins: { pin: 'PA0' } });
        const adcB = s.addInstance('pot', { name: 'Biến trở B', pins: { pin: 'PA1' } });
        const btnA = s.addInstance('button', { name: 'Nút A', pins: { pin: 'PC13' } });
        const btnB = s.addInstance('button', { name: 'Nút B', pins: { pin: 'PA10' } });
        s.moveInstance(b.id, [185, 75]);
        s.rotateInstance(b.id, 90);
        s.setWire(b.id, 'sck', { color: '#facc15', via: [[95, 35]] });
        s.setWire(b.id, 'vcc', { to: '3V3', color: '#ef4444' });

        // Set distinct widget values on slot 0 and slot 1 for hx711, adc, and buttons (G1)
        const hxIn0 = $('hx711-input-0'); hxIn0.value = '500'; hxIn0.dispatchEvent(new Event('change'));
        const hxIn1 = $('hx711-input-1'); hxIn1.value = '50'; hxIn1.dispatchEvent(new Event('change'));
        const adcSliders = document.querySelectorAll('#adc-bank .adc-slider');
        adcSliders[0].value = '3000'; adcSliders[0].dispatchEvent(new Event('change'));
        adcSliders[1].value = '1234'; adcSliders[1].dispatchEvent(new Event('change'));
        const btn0El = document.querySelector('.tactile-btn[data-btn-id="0"]');
        const btn1El = document.querySelector('.tactile-btn[data-btn-id="1"]');
        btn1El.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, button: 0, pointerType: 'mouse' }));

        const boardWidgetNames = [...document.querySelectorAll('.hx711-channel:not([hidden]) .hx711-name')].map(e => e.textContent);
        const beforeRm = {
            aId: a.id, bId: b.id,
            aSlot: s.getInstance(a.id).slot,
            bSlot: s.getInstance(b.id).slot,
            bPos: [...s.getInstance(b.id).pos],
            bRot: s.getInstance(b.id).rot,
            wiresCount: s.scene.wires.length,
        };

        // Remove hx711.0, adc.0, buttons.0 -> slot 1 instances shift to slot 0 AND carry their widget values!
        s.removeInstance(a.id);
        s.removeInstance(adcA.id);
        s.removeInstance(btnA.id);
        const afterRmInst = s.getInstance(b.id);
        const afterRm = {
            count: s.scene.instances.length,
            bExists: Boolean(afterRmInst),
            bIdSame: afterRmInst?.id === b.id,
            bNameSame: afterRmInst?.name === 'Cân Phải',
            bSlotShifted: afterRmInst?.slot === 'hx711.0',
            vhalHxLen: s.vhal.wiring.hx711.length,
            vhalHx0Sck: s.vhal.wiring.hx711[0]?.sck,
            hx0Val: $('hx711-input-0').value,
            hx0Slider: $('hx711-slider-0').value,
            adc0Val: adcSliders[0].value,
            btn0Pressed: btn0El.classList.contains('pressed'),
        };

        // Undo all 3 removals -> restore slot 0 & slot 1 values, positions, rot, wires
        s.undo(); s.undo(); s.undo();
        const afterUndo = {
            count: s.scene.instances.length,
            aSlot: s.getInstance(a.id)?.slot,
            bSlot: s.getInstance(b.id)?.slot,
            bPos: s.getInstance(b.id)?.pos,
            bRot: s.getInstance(b.id)?.rot,
            wiresCount: s.scene.wires.length,
            vhalHxLen: s.vhal.wiring.hx711.length,
            hx0Val: $('hx711-input-0').value,
            hx1Val: $('hx711-input-1').value,
            adc0Val: adcSliders[0].value,
            adc1Val: adcSliders[1].value,
            btn0Pressed: btn0El.classList.contains('pressed'),
            btn1Pressed: btn1El.classList.contains('pressed'),
        };

        // Release btn1 cleanly
        btn1El.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, button: 0, pointerType: 'mouse' }));

        // Redo hx711.0 removal -> shifted again with 50 g
        s.redo();
        const afterRedo = {
            count: s.scene.instances.length,
            bSlot: s.getInstance(b.id)?.slot,
            vhalHxLen: s.vhal.wiring.hx711.length,
            hx0Val: $('hx711-input-0').value,
        };

        // Verify Ctrl+Z inside code editor does NOT trigger store.undo() (open Code dock tab first in F7 Studio)
        window.__vhalStudio?.openDockTab?.('code', true);
        const undoLenBefore = s.undoStack.length;
        $('code-editor').focus();
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true }));
        const undoLenAfterEditor = s.undoStack.length;

        // Verify Ctrl+Z outside editor DOES trigger store.undo()
        document.activeElement.blur();
        window.dispatchEvent(new KeyboardEvent('keydown', { key: 'z', ctrlKey: true, bubbles: true }));
        const undoLenAfterGlobal = s.undoStack.length;

        return { boardWidgetNames, beforeRm, afterRm, afterUndo, afterRedo, undoLenBefore, undoLenAfterEditor, undoLenAfterGlobal };
    })()""")
    report(
        "F1: Store removes slot 0 (hx711/adc/buttons) -> remaining keeps ID, name & widget values (50g, 1234, pressed); Undo/Redo restores all + Ctrl+Z isolated",
        store_res["boardWidgetNames"] == ["Cân Trái", "Cân Phải"]
        and store_res["afterRm"]["bIdSame"]
        and store_res["afterRm"]["bNameSame"]
        and store_res["afterRm"]["bSlotShifted"]
        and store_res["afterRm"]["vhalHxLen"] == 1
        and store_res["afterRm"]["vhalHx0Sck"] == "PC2"
        and store_res["afterRm"]["hx0Val"] == "50.0"
        and store_res["afterRm"]["hx0Slider"] == "50"
        and store_res["afterRm"]["adc0Val"] == "1234"
        and store_res["afterRm"]["btn0Pressed"] is True
        and store_res["afterUndo"]["count"] == 6
        and store_res["afterUndo"]["aSlot"] == "hx711.0"
        and store_res["afterUndo"]["bSlot"] == "hx711.1"
        and store_res["afterUndo"]["bPos"] == [185, 75]
        and store_res["afterUndo"]["bRot"] == 90
        and store_res["afterUndo"]["wiresCount"] == 2
        and store_res["afterUndo"]["vhalHxLen"] == 2
        and store_res["afterUndo"]["hx0Val"] == "500.0"
        and store_res["afterUndo"]["hx1Val"] == "50.0"
        and store_res["afterUndo"]["adc0Val"] == "3000"
        and store_res["afterUndo"]["adc1Val"] == "1234"
        and store_res["afterUndo"]["btn0Pressed"] is False
        and store_res["afterUndo"]["btn1Pressed"] is True
        and store_res["afterRedo"]["bSlot"] == "hx711.0"
        and store_res["afterRedo"]["vhalHxLen"] == 1
        and store_res["afterRedo"]["hx0Val"] == "50.0"
        and store_res["undoLenAfterEditor"] == store_res["undoLenBefore"]
        and store_res["undoLenAfterGlobal"] == store_res["undoLenBefore"] - 1,
        str(store_res),
    )

    # 3. Mock catalog with custom max -> UI adapts automatically without code changes
    custom_max_res = await page.js("""(() => {
        const s = window.__vhalStore;
        const origCatalog = JSON.parse(JSON.stringify(s.catalog));
        const customCat = JSON.parse(JSON.stringify(origCatalog));
        const hxPart = customCat.parts.find(p => p.type === 'hx711');
        const ledPart = customCat.parts.find(p => p.type === 'led');
        hxPart.max = 3;
        ledPart.max = 1;

        s.clearToEmptyCircuit();
        s.setCatalog(customCat, { fromServer: false });

        const hxCountBefore = document.querySelector('[data-part-type="hx711"] .part-lib-count')?.textContent;
        const ledCountBefore = document.querySelector('[data-part-type="led"] .part-lib-count')?.textContent;

        // Add 1 LED -> LED button becomes disabled (1/1)
        document.querySelector('[data-part-type="led"]').click();
        const ledDisabledAfter1 = document.querySelector('[data-part-type="led"]').disabled;
        const ledReason = document.querySelector('[data-part-type="led"] .part-lib-reason')?.textContent || '';

        // Add 3 HX711 -> allowed up to 3, disabled at 3/3
        document.querySelector('[data-part-type="hx711"]').click();
        document.querySelector('[data-part-type="hx711"]').click();
        const hxDisabledAfter2 = document.querySelector('[data-part-type="hx711"]').disabled;
        document.querySelector('[data-part-type="hx711"]').click();
        const hxDisabledAfter3 = document.querySelector('[data-part-type="hx711"]').disabled;
        const hxCountAfter3 = document.querySelector('[data-part-type="hx711"] .part-lib-count')?.textContent;

        // Restore original catalog
        s.setCatalog(origCatalog, { fromServer: true });
        return { hxCountBefore, ledCountBefore, ledDisabledAfter1, ledReason, hxDisabledAfter2, hxDisabledAfter3, hxCountAfter3 };
    })()""")
    report(
        "F1: Custom catalog max (hx711=3, led=1) dynamically updates Part Library limits without code edits",
        custom_max_res["hxCountBefore"] == "0/3"
        and custom_max_res["ledCountBefore"] == "0/1"
        and custom_max_res["ledDisabledAfter1"] is True
        and "1/1" in custom_max_res["ledReason"]
        and custom_max_res["hxDisabledAfter2"] is False
        and custom_max_res["hxDisabledAfter3"] is True
        and custom_max_res["hxCountAfter3"] == "3/3",
        str(custom_max_res),
    )

    # 4. Pin filtering by need/caps (ESP32 input_only & adc) + POST /api/wiring/check inline issue highlighting
    await page.js("pickBoard('esp32_arduino')")
    await asyncio.sleep(0.3)
    await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    esp_caps = await page.js("""(() => {
        const s = window.__vhalStore;
        s.clearToEmptyCircuit();
        const led = s.addInstance('led');
        const pot = s.addInstance('pot');
        const ledOpts = [...document.querySelectorAll(`select[data-inst-id="${led.id}"] option`)].map(o => o.value).filter(Boolean);
        const potOpts = [...document.querySelectorAll(`select[data-inst-id="${pot.id}"] option`)].map(o => o.value).filter(Boolean);
        return {
            ledHasGpio34: ledOpts.includes('GPIO34'),
            ledCount: ledOpts.length,
            potAllAdc: potOpts.length > 0 && potOpts.every(n => s.profile.pins.find(p => p.name === n)?.caps?.includes('adc')),
            potOpts,
        };
    })()""")
    report(
        "F1: ESP32 pin dropdown filters by need/caps (out excludes GPIO34 input_only; adc only lists ADC pins)",
        esp_caps["ledHasGpio34"] is False and esp_caps["ledCount"] > 0 and esp_caps["potAllAdc"] is True,
        str(esp_caps),
    )

    if has_check_api:
        await page.js("pickBoard('nucleo_l476rg')")
        await asyncio.sleep(0.3)
        await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
        await page.js("""(() => {
            const s = window.__vhalStore;
            s.clearToEmptyCircuit();
            s.addInstance('led', { pins: { pin: 'PA5' } });
            s.addInstance('led', { pins: { pin: 'PA5' } });
        })()""")
        await asyncio.sleep(0.6)
        chk_ui = await page.js("""({
            errSelects: document.querySelectorAll('select.wiring-select.is-error').length,
            inlineIssues: [...document.querySelectorAll('.wiring-inline-issue')].map(e => e.textContent),
            storeIssues: window.__vhalStore.issues.length,
        })""")
        report(
            "F1: Debounced POST /api/wiring/check highlights conflicting pins inline at exact slot+role",
            chk_ui["errSelects"] >= 2 and chk_ui["storeIssues"] >= 2 and any("PA5" in m for m in chk_ui["inlineIssues"]),
            str(chk_ui),
        )
    else:
        report_skip("F1: Debounced POST /api/wiring/check highlights conflicting pins inline")

    # 5. Zip round-trip (vhal.json + scene.json JSON-equivalent), E1-E4 compat, & corrupt scene.json protection
    await page.js("pickBoard('nucleo_l476rg')")
    await asyncio.sleep(0.55)
    await page.js("""(() => {
        const s = window.__vhalStore;
        s.clearToEmptyCircuit();
        const l = s.addInstance('led', { name: 'Đèn Báo', pos: [-120, -50], rot: 90, pins: { pin: 'PA5' } });
        s.setWire(l.id, 'pin', { color: '#34d399', via: [[-60, -25]] });
        s.setWire(l.id, 'gnd', { to: 'GND', color: '#94a3b8' });
    })()""")
    await asyncio.sleep(0.45)

    before_zip = await page.js("""(async () => ({
        vhal: window.__vhalStore.serializeVhalJson(),
        scene: window.__vhalStore.serializeSceneJson(),
        bytes: await window.__vhalProjectDebug.exportZipBytes(),
    }))()""")
    with zipfile.ZipFile(BytesIO(bytes(before_zip["bytes"]))) as zf:
        zip_names = sorted(zf.namelist())

    # Clear and re-import zip
    await page.js("window.__vhalStore.clearToEmptyCircuit()")
    await page.js(f"""(async () => {{
        window.confirm = () => true;
        await window.__vhalProjectDebug.importZipBytes({json.dumps(before_zip['bytes'])});
    }})()""")
    await asyncio.sleep(0.5)
    after_zip = await page.js("""({
        vhal: window.__vhalProjectDebug.getFiles().find(f => f.path === 'vhal.json')?.content || '',
        scene: window.__vhalStore.serializeSceneJson(),
    })""")
    bv, av = json.loads(before_zip["vhal"]), json.loads(after_zip["vhal"])
    bs, as_ = json.loads(before_zip["scene"]), json.loads(after_zip["scene"])
    zip_ok = (
        "vhal.json" in zip_names
        and "scene.json" in zip_names
        and bv == av
        and bs == as_
    )
    detail = f"entries={zip_names}" if zip_ok else f"entries={zip_names} vhalEq={bv==av} sceneEq={bs==as_} bs={bs} as={as_}"
    report("F1: Zip round-trip preserves vhal.json & scene.json (JSON-equivalent)", zip_ok, detail)

    # E1-E4 old project without scene.json -> auto-generates scene from connections
    legacy_files = [
        {"path": "main.c", "content": FINAL_MAIN_C},
        {
            "path": "vhal.json",
            "content": json.dumps({
                "board": "nucleo_l476rg",
                "wiring": {
                    "leds": ["PA5"],
                    "i2c": {"bus": "I2C1", "lcd1602": 39},
                    "hx711": [{"sck": "PC0", "dt": "PC1", "scale": 420, "offset": 0, "rate": 10}],
                },
            }),
        },
    ]
    await page.js(f"""(async () => {{
        window.confirm = () => true;
        await window.__vhalProjectDebug.importFiles({json.dumps(legacy_files)});
    }})()""")
    await asyncio.sleep(0.5)
    legacy_st = await page.js("""({
        instCount: window.__vhalStore.scene.instances.length,
        slots: window.__vhalStore.scene.instances.map(i => i.slot),
        corruptHidden: $('scene-corrupt-banner').hidden,
    })""")
    report(
        "F1: Legacy E1-E4 project without scene.json opens and auto-generates scene instances",
        legacy_st["corruptHidden"] is True
        and "leds.0" in legacy_st["slots"]
        and "i2c.lcd1602" in legacy_st["slots"]
        and "hx711.0" in legacy_st["slots"],
        str(legacy_st),
    )

    # Corrupt scene.json -> warns, opens as sceneless, and DOES NOT overwrite scene.json until user agrees
    corrupt_raw = "{not valid json!!!"
    corrupt_files = legacy_files + [{"path": "scene.json", "content": corrupt_raw}]
    await page.js(f"""(async () => {{
        window.confirm = () => true;
        await window.__vhalProjectDebug.importFiles({json.dumps(corrupt_files)});
    }})()""")
    await asyncio.sleep(0.5)
    corrupt_st = await page.js("""(() => {
        const s = window.__vhalStore;
        const bannerVisible = !$('scene-corrupt-banner').hidden;
        // Edit scene (move an instance) -> must NOT overwrite corrupt scene.json!
        if (s.scene.instances[0]) s.moveInstance(s.scene.instances[0].id, [111, 222]);
        const rawBeforeConfirm = window.__vhalProjectDebug.getFiles().find(f => f.path === 'scene.json')?.content;
        // Now click confirm overwrite button -> scene.json becomes valid JSON
        $('btn-scene-overwrite').click();
        const rawAfterConfirm = window.__vhalProjectDebug.getFiles().find(f => f.path === 'scene.json')?.content;
        const bannerAfterConfirm = $('scene-corrupt-banner').hidden;
        return { bannerVisible, rawBeforeConfirm, rawAfterConfirm, bannerAfterConfirm };
    })()""")
    corrupt_ok = (
        corrupt_st["bannerVisible"] is True
        and corrupt_st["rawBeforeConfirm"] == corrupt_raw
        and corrupt_st["bannerAfterConfirm"] is True
        and json.loads(corrupt_st["rawAfterConfirm"])["schema_version"] == 1
    )
    report(
        "F1: Corrupt scene.json warns and is NOT overwritten until user clicks confirm",
        corrupt_ok,
        str({"bannerVisible": corrupt_st["bannerVisible"], "preservedRaw": corrupt_st["rawBeforeConfirm"] == corrupt_raw, "bannerAfterConfirm": corrupt_st["bannerAfterConfirm"]}),
    )

    # 6. UI End-to-End: Build Final circuit from empty project via Part Library -> Run -> LCD displays text
    await page.js("pickBoard('nucleo_l476rg')")
    await asyncio.sleep(0.3)
    await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await page.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.25)

    build_final = await page.js(f"""(async () => {{
        // 1. Add LCD 1602, DS3231, 2x HX711, 1x LED, 1x Button via Part Library clicks
        document.querySelector('[data-part-type="lcd1602"]').click();
        const draftBadgeSeen = document.querySelectorAll('.wiring-slot-badge.is-draft').length > 0;
        const i2cNoteSeen = document.querySelectorAll('.wiring-i2c-note').length > 0;
        // Wire LCD to I2C1 via dropdown
        let busSel = document.querySelector('select[data-pin-role="bus"]');
        busSel.value = 'I2C1';
        busSel.dispatchEvent(new Event('change'));

        // Add DS3231 (inherits shared I2C1 automatically!)
        document.querySelector('[data-part-type="ds3231"]').click();

        // Add HX711 #1 -> wire PC0 / PC1
        document.querySelector('[data-part-type="hx711"]').click();
        let sckSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="sck"]');
        let dtSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="dt"]');
        sckSel.value = 'PC0'; sckSel.dispatchEvent(new Event('change'));
        dtSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="dt"]');
        dtSel.value = 'PC1'; dtSel.dispatchEvent(new Event('change'));

        // Add HX711 #2 -> wire PC2 / PC3
        document.querySelector('[data-part-type="hx711"]').click();
        sckSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="sck"]');
        sckSel.value = 'PC2'; sckSel.dispatchEvent(new Event('change'));
        dtSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="dt"]');
        dtSel.value = 'PC3'; dtSel.dispatchEvent(new Event('change'));

        // Add LED -> wire PA5
        document.querySelector('[data-part-type="led"]').click();
        let ledSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="pin"]');
        ledSel.value = 'PA5'; ledSel.dispatchEvent(new Event('change'));

        // Add Button -> wire PC13
        document.querySelector('[data-part-type="button"]').click();
        let btnSel = document.querySelector('.wiring-inst-row.is-draft select[data-pin-role="pin"]');
        btnSel.value = 'PC13'; btnSel.dispatchEvent(new Event('change'));

        // Set Serial to USART1
        const ser = document.querySelector('select[data-wiring-key="serial"]');
        ser.value = 'USART1'; ser.dispatchEvent(new Event('change'));

        // Add decorative power wires so screenshot shows both signal & decorative power wires
        const firstInst = window.__vhalStore.scene.instances[0];
        if (firstInst) {{
            window.__vhalStore.setWire(firstInst.id, 'vcc', {{ to: '3V3', color: '#ef4444' }});
            window.__vhalStore.setWire(firstInst.id, 'gnd', {{ to: 'GND', color: '#94a3b8' }});
        }}
        window.__vhalWorkbench.fitToContent();
        window.__vhalWorkbench.render();

        // Load Final C firmware code into editor
        const ed = $('code-editor');
        ed.value = {json.dumps(FINAL_MAIN_C)};
        ed.dispatchEvent(new Event('input'));

        await sleep(400);
        return {{
            draftBadgeSeen,
            i2cNoteSeen,
            instCount: window.__vhalStore.scene.instances.length,
            draftLeft: window.__vhalStore.scene.instances.filter(i => i.slot === null).length,
            svgParts: document.querySelectorAll('.wb2d-part').length,
            svgWires: document.querySelectorAll('.wb2d-wire').length,
        }};
    }})()""")

    # Capture 2D Workbench screenshot for report!
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    await page.size(1366, 900)
    await page.js("$('wiring-panel').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.25)
    shot_wb = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_f1_workbench_2d.png").write_bytes(base64.b64decode(shot_wb["data"]))

    # Now Run firmware and check LCD text!
    await page.js("$('btn-run').click()")
    running = await page.js("""(async () => {
        const t = performance.now();
        while (performance.now() - t < 20000) {
            if ($('fw-status-text').dataset.state === 'running') return true;
            await sleep(100);
        }
        return false;
    })()""")
    await asyncio.sleep(0.6)
    await page.js("""(() => {
        const inp = $('hx711-input-0');
        if (inp) { inp.value = '250'; inp.dispatchEvent(new Event('change')); }
    })()""")
    await asyncio.sleep(1.0)
    lcd_st = await page.js("""({
        r0: $('lcd-display').dataset.row0 || '',
        r1: $('lcd-display').dataset.row1 || '',
        serial: $('serial-output').textContent.slice(-160),
    })""")
    await page.js("$('btn-stop').click()")
    await asyncio.sleep(0.25)

    report(
        "F1: Build Final circuit from empty via Part Library -> draft promotes -> Run -> LCD shows text",
        build_final["draftBadgeSeen"]
        and build_final["i2cNoteSeen"]
        and build_final["instCount"] == 6
        and build_final["draftLeft"] == 0
        and build_final["svgParts"] == 6
        and build_final["svgWires"] >= 8
        and running
        and ("FINAL" in lcd_st["r0"] and "250" in lcd_st["r0"]),
        str({"build": build_final, "running": running, "lcd": lcd_st}),
    )

    # 7. Missing-feature badge on Firmware thật + pre-Run confirm warning (§16.2)
    await page.js("pickBoard('esp32_arduino')")
    await asyncio.sleep(0.3)
    await page.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    emu_warn_st = await page.js("""(async () => {
        const s = window.__vhalStore;
        const prof = s.profile;
        if (!prof?.emulator?.available) return { skipped: true };
        const feats = new Set(prof.emulator.features || []);
        const missingPart = s.getParts().find(p => p.feature && !feats.has(p.feature));
        if (!missingPart) return { skipped: true };

        $('btn-engine-emulator').click();
        await sleep(100);
        const libCard = document.querySelector(`[data-part-type="${missingPart.type}"]`);
        const hasLibBadge = Boolean(libCard && libCard.textContent.includes('chưa chạy trên Firmware thật'));
        // Add that missing part and verify confirm prompt fires before Run (cancel it)
        s.addInstance(missingPart.type);
        let confirmMsg = '';
        window.confirm = (m) => { confirmMsg = String(m || ''); return false; };
        $('btn-run').click();
        await sleep(150);
        $('btn-engine-native').click();
        return { skipped: false, partType: missingPart.type, hasLibBadge, confirmMsg };
    })()""")
    if emu_warn_st.get("skipped"):
        report_skip("F1: Missing-feature badge & pre-Run warning on Firmware thật", "Board hiện tại hỗ trợ đủ features")
    else:
        report(
            "F1: Missing-feature badge on Part Library & pre-Run warning on Firmware thật",
            emu_warn_st["hasLibBadge"] and "chưa chạy trên Firmware thật" in emu_warn_st["confirmMsg"],
            str(emu_warn_st),
        )

    # 8. Responsive 420px check with wiring panel + 2D workbench open
    await page.size(420, 900)
    await asyncio.sleep(0.25)
    w420 = await page.js("({sw: document.documentElement.scrollWidth, bw: document.body.scrollWidth, vw: innerWidth})")
    report(
        "F1: 420px narrow viewport has zero horizontal overflow with Part Library & 2D Workbench open",
        max(w420["sw"], w420["bw"]) <= w420["vw"],
        str(w420),
    )

    report("F1: Zero JS runtime errors", len(page.errors) == 0, str(page.errors))


def run():
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    prof = tempfile.mkdtemp(prefix="cdp-f1-")
    chrome = subprocess.Popen(
        [CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}", "--no-first-run", "--disable-gpu", "about:blank"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        has_parts_api = False
        has_check_api = False
        tgt = None
        for _ in range(60):
            try:
                httpx.get(URL + "api/boards", timeout=1.0).raise_for_status()
                r_parts = httpx.get(URL + "api/parts", timeout=1.0)
                has_parts_api = r_parts.status_code == 200
                r_chk = httpx.post(URL + "api/wiring/check", json={"board": "nucleo_l476rg", "wiring": {}}, timeout=1.0)
                has_check_api = r_chk.status_code == 200
                targets = httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json()
                tgt = next(t for t in targets if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)

        async def go():
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                await main(Page(ws), has_parts_api, has_check_api)

        asyncio.run(go())
    finally:
        chrome.terminate()
        srv.terminate()
        srv.wait(5)
        print(f"\n{sum(results)}/{len(results)} passed" + (f" ({len(skipped)} skipped)" if skipped else ""))
        if not all(results):
            sys.exit(1)


if __name__ == "__main__":
    run()

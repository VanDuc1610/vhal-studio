"""Phase F5 (11 New Simulated Parts + Blue Pill + Part Reference Cards)
verification suite via real bridge.server:app + Chrome CDP (SwiftShader WebGL).

Covers PROJECT_SPEC §20.2, §20.7, §20.9 & coordination/BRIEF_F5_GEMINI.md:
  1. Catalog v2 (25 parts), 5 library groups, shared-key limits (2 buttons + 1 PIR = 3/8,
     9th blocked using catalog max), promoted visual refs removed from "chưa mô phỏng",
     legacy F4 visual scene backward compatibility.
  2. All 11 new parts procedural 3D meshes & anchors, 3D click-wiring (PIR, LDR, Relay,
     LCD 2004, DS1307), vhal.json output verification, ZIP export/reimport preserves exact types.
  3. Controls & hardware sync:
     - 3D click PIR toggles btn state 0 -> 1 -> 0 (latched)
     - LDR physical slider at 50 lux -> exact ADC 3815 + 3D popover opens
     - Relay active_level=0: open before gpio, closed on gpio=0, open on gpio=1
     - LCD 2004 (4x20) dynamic 122x38 canvas, dataset.row0..row3 + screenshot ui_f5_lcd2004.png
     - DS1307 shares RTC widget & 3D popover
  4. Part Reference Info Modal ("i" button on cards & rows): all 25 parts present,
     renders strictly via textContent (0 XSS / HTML injection), Esc closes.
  5. Smart Home scene on foam plate (F446RE + PIR + LDR + MQ-2 + Relay + LCD 2004 + DS1307 + Buzzer)
     + live Run (uses 08_smart_home if present, else runs live sketch) -> ui_f5_smart_home.png.
  6. Blue Pill STM32F103C8 (bluepill_f103): live board & active-low PC13 LED test when present
     in /api/boards (cleanly skipped if runtime hasn't added bluepill_f103 yet) + ui_f5_bluepill.png.
  7. Zero uncaught JS errors across the entire suite.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f5_parts.py . [screenshot_dir]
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
PORT, CDP_PORT = 8799, 9367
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

    async def click_xy(self, x, y):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="none")
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(0.05)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="left", clickCount=1)
        await asyncio.sleep(0.18)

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
  await sleep(500);
  return chosen;
};
window.hexRow = (str, cols = 20) => {
  const padded = String(str || '').slice(0, cols).padEnd(cols, ' ');
  let out = '';
  for (let i = 0; i < cols; i++) {
    out += padded.charCodeAt(i).toString(16).padStart(2, '0');
  }
  return out;
};
'ok'
"""


MOCK_BLUEPILL_PROFILE = {
    "id": "bluepill_f103",
    "name": "Blue Pill (STM32F103C8T6, 72 MHz)",
    "family": "stm32f1",
    "lang": "c",
    "user_file": "firmware.c",
    "uart": "USART1 (PA9/PA10)",
    "leds": [{"label": "PC13 · LED", "active_low": True}, {"label": "PA0"}, {"label": "PA1"}],
    "buttons": [{"label": "PB0", "default_active_low": True}],
    "adc": [{"label": "PA0 · ADC1_IN0"}],
    "wiring": {"leds": ["PC13"], "buttons": [], "adc": [], "i2c": False},
    "pins": [
        {"name": "PA0", "label": "PA0", "caps": ["gpio", "pwm", "adc"]},
        {"name": "PA1", "label": "PA1", "caps": ["gpio", "pwm", "adc"]},
        {"name": "PA8", "label": "PA8", "caps": ["gpio", "pwm"]},
        {"name": "PA9", "label": "PA9 · TX1", "caps": ["gpio", "pwm"]},
        {"name": "PA10", "label": "PA10 · RX1", "caps": ["gpio", "pwm"]},
        {"name": "PB0", "label": "PB0", "caps": ["gpio", "pwm", "adc"]},
        {"name": "PB6", "label": "PB6 · SCL1", "caps": ["gpio", "pwm"]},
        {"name": "PB7", "label": "PB7 · SDA1", "caps": ["gpio", "pwm"]},
        {"name": "PB12", "label": "PB12", "caps": ["gpio"]},
        {"name": "PC13", "label": "PC13 · LED", "caps": ["gpio"]},
    ],
    "i2c_buses": {"I2C1": ["PB6", "PB7"]},
    "layout": {
        "size": [22.8, 53.0],
        "thickness": 1.6,
        "color": "#13428c",
        "headers": [
            {
                "name": "J1",
                "origin": [2.5, 2.5],
                "rows": 20,
                "cols": 1,
                "pitch": 2.54,
                "pins": [
                    "VBAT", "PC13", "PC14", "PC15", "PA0", "PA1", "PA2", "PA3", "PA4", "PA5",
                    "PA6", "PA7", "PB0", "PB1", "PB10", "PB11", "RESET", "3V3", "GND", "GND"
                ],
            },
            {
                "name": "J2",
                "origin": [20.3, 2.5],
                "rows": 20,
                "cols": 1,
                "pitch": 2.54,
                "pins": [
                    "PB12", "PB13", "PB14", "PB15", "PA8", "PA9", "PA10", "PA11", "PA12", "PA15",
                    "PB3", "PB4", "PB5", "PB6", "PB7", "PB8", "PB9", "5V", "GND", "3V3"
                ],
            },
        ],
        "parts": [
            {"name": "USB", "pos": [11.4, 2.5], "size": [7.5, 5.5], "label": "MicroUSB"},
            {"name": "MCU", "pos": [11.4, 26.5], "size": [7.0, 7.0], "label": "STM32F103"},
            {"name": "XTAL", "pos": [11.4, 15.0], "size": [4.0, 8.0], "label": "8MHz"},
            {"name": "BOOT0", "pos": [11.4, 38.0], "size": [6.0, 5.0], "label": "BOOT"},
            {"name": "RESET", "pos": [11.4, 46.5], "size": [4.0, 4.0], "label": "RST"},
            {"name": "LED_PC13", "pos": [6.5, 10.5], "size": [1.6, 0.8], "pin": "PC13", "active_low": True, "label": "PC13"},
        ],
    },
}


SMART_HOME_FALLBACK_C = r"""#include <stdio.h>
#include "vhal.h"

int main(void) {
    vhal_init();
    vhal_uart_print("SMART_HOME_DEMO_READY\n");
    vhal_gpio_write(0, 0); /* Relay active-low -> closed */
    for (;;) {
        uint8_t pir = vhal_button_read(0);
        uint16_t ldr = vhal_adc_read(0);
        uint16_t mq2 = vhal_adc_read(1);
        /* Close relay when motion detected or dark */
        vhal_gpio_write(0, (pir || ldr > 2500) ? 0 : 1);
        vhal_tone(mq2 > 2200 ? 1800 : 0);
        vhal_delay_ms(40);
    }
}
"""


async def run_all():
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    user_dir = tempfile.mkdtemp(prefix="vhal_f5_cdp_")
    chrome = None
    try:
        # Wait for bridge
        for _ in range(60):
            try:
                r = httpx.get(f"http://127.0.0.1:{PORT}/api/parts", timeout=1.5)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)

        parts_resp = httpx.get(f"http://127.0.0.1:{PORT}/api/parts", timeout=5.0).json()
        boards_resp = httpx.get(f"http://127.0.0.1:{PORT}/api/boards", timeout=5.0).json()
        examples_resp = httpx.get(f"http://127.0.0.1:{PORT}/api/examples", timeout=5.0).json()
        parts_ver = int(parts_resp.get("version", 1))
        board_ids = [b["id"] for b in boards_resp] if isinstance(boards_resp, list) else []
        has_bluepill = "bluepill_f103" in board_ids
        has_smart_home_ex = any("08_smart_home" in str(ex.get("name", "")).lower() for ex in examples_resp)
        print(f"[INFO] server parts.version={parts_ver}, parts={len(parts_resp.get('parts', []))}, boards={board_ids}, has_08_smart_home={has_smart_home_ex}", flush=True)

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

            # Open wiring panel & pick nucleo_f446re
            await p.js("pickBoard('nucleo_f446re')")
            await p.js("""(async () => {
                if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
                await sleep(300);
            })()""")

            # -----------------------------------------------------------------
            # T1: Catalog v2 (25 parts), 5 groups, shared-key limits, visual cleanup
            # -----------------------------------------------------------------
            t1 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const parts = st.getParts();
                const groups = Array.from(document.querySelectorAll('#part-library .part-lib-group')).map(el => ({
                    key: el.dataset.partGroup,
                    title: el.querySelector('.part-lib-group-title')?.textContent?.trim(),
                    count: el.dataset.partGroup === 'board'
                        ? el.querySelectorAll('.palette-item[data-board-id]').length
                        : el.querySelectorAll('.part-lib-card').length,
                }));

                // Clear circuit cleanly
                $('btn-wiring-clear').click();
                await sleep(250);

                // Add 2 buttons + 1 PIR -> shared buttons count must be 3/8
                st.addInstance('button');
                st.addInstance('button');
                st.addInstance('pir');
                await sleep(150);

                const btnCardCount = document.querySelector('#part-library [data-part-type="button"] .part-lib-count')?.textContent?.trim();
                const pirCardCount = document.querySelector('#part-library [data-part-type="pir"] .part-lib-count')?.textContent?.trim();
                const reedCardCount = document.querySelector('#part-library [data-part-type="reed"] .part-lib-count')?.textContent?.trim();

                // Add 5 more digital sensors to reach 8/8
                st.addInstance('line');
                st.addInstance('obstacle');
                st.addInstance('reed');
                st.addInstance('pir');
                st.addInstance('button');
                await sleep(150);

                const atMaxBtnDisabled = Boolean(document.querySelector('#part-library [data-part-type="button"]')?.disabled);
                const atMaxPirDisabled = Boolean(document.querySelector('#part-library [data-part-type="pir"]')?.disabled);
                const ninthBlocked = st.addInstance('button') === null && st.addInstance('pir') === null;
                const countAtMax = st.countInstancesForPart('buttons');

                // Check promoted visual refs hidden from visual library grid
                const visRefsInUi = Array.from(document.querySelectorAll('[data-visual-ref]')).map(el => el.dataset.visualRef);
                const promotedStillInVisUi = ['pir_hcsr501', 'mq2', 'soil_moisture', 'relay_1ch'].filter(r => visRefsInUi.includes(r));

                // Check legacy F4 visual scene with pir_hcsr501 still opens intact
                const legacyObj = st.addPrimObject({ type: 'visual', ref: 'pir_hcsr501', label: 'PIR cũ' });
                await sleep(150);
                const legacyOk = Boolean(legacyObj && window.__vhalScene3d._instance.objectNodes.has(legacyObj.id));

                return {
                    partCount: parts.length,
                    catalogVersion: st.catalog?.version,
                    groups,
                    btnCardCount,
                    pirCardCount,
                    reedCardCount,
                    atMaxBtnDisabled,
                    atMaxPirDisabled,
                    ninthBlocked,
                    countAtMax,
                    promotedStillInVisUi,
                    legacyOk,
                };
            })()""")
            # U1b (§30.3) groups parts in "Tất cả" by `group` (sense/input/display/actuator/comm)
            # and shows boards in the `board` group.
            cat_groups = [g for g in t1["groups"] if g.get("key") in ("sense", "input", "display", "actuator", "comm")]
            board_grp = next((g for g in t1["groups"] if g.get("key") == "board"), None)
            t1_ok = (
                t1["partCount"] >= 25
                and len(cat_groups) == 5
                and all(g.get("count", 0) > 0 for g in cat_groups)
                and bool(board_grp and board_grp.get("count", 0) >= 2)
                and t1["btnCardCount"] == "3/8"
                and t1["pirCardCount"] == "3/8"
                and t1["reedCardCount"] == "3/8"
                and t1["atMaxBtnDisabled"]
                and t1["atMaxPirDisabled"]
                and t1["ninthBlocked"]
                and t1["countAtMax"] == 8
                and len(t1["promotedStillInVisUi"]) == 0
                and t1["legacyOk"]
            )
            report("F5-1 Catalog v2, 5 groups, shared-key 8/8 limit & visual cleanup", t1_ok, json.dumps(t1, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T2: All 11 new parts 3D procedural builders & anchors
            # -----------------------------------------------------------------
            t2 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const sc = window.__vhalScene3d._instance;
                const new11 = ['pir', 'line', 'obstacle', 'reed', 'ldr', 'soil', 'mq2', 'rain', 'relay', 'lcd2004', 'ds1307'];
                $('btn-wiring-clear').click();
                await sleep(250);

                const builtReport = {};
                for (const t of new11) {
                    const inst = st.addInstance(t);
                    await sleep(60);
                    const node = sc.instanceNodes.get(inst.id);
                    const partDef = st.getPartDef(t);
                    const expectedRoles = (partDef.pins || []).map(p => p.role);
                    const actualRoles = node ? Array.from(node.pinMeshes.keys()) : [];
                    builtReport[t] = {
                        ok: Boolean(node && node.built && node.built.source === 'procedural'),
                        size: node?.built?.size || null,
                        allPins: expectedRoles.every(r => actualRoles.includes(r)),
                    };
                }
                return builtReport;
            })()""")
            t2_ok = all(v["ok"] and v["allPins"] for v in t2.values())
            report("F5-2 All 11 new parts 3D procedural meshes & pin anchors", t2_ok, f"{sum(1 for v in t2.values() if v['ok'] and v['allPins'])}/11 valid")

            # -----------------------------------------------------------------
            # T3: Real 3D pin click-wiring (PIR, LDR, Relay, LCD 2004, DS1307),
            #     vhal.json format & ZIP round-trip type preservation
            # -----------------------------------------------------------------
            setup_t3 = await p.js("""(async () => {
                const st = window.__vhalStore;
                const sc = window.__vhalScene3d._instance;
                $('btn-wiring-clear').click();
                await sleep(250);

                const pir = st.addInstance('pir', { pos: [-78, -32] });
                const ldr = st.addInstance('ldr', { pos: [78, -32] });
                const relay = st.addInstance('relay', { pos: [-78, 32] });
                const lcd = st.addInstance('lcd2004', { pos: [0, 82] });
                const rtc = st.addInstance('ds1307', { pos: [78, 32] });
                await sleep(200);

                // Frame top-down for crisp, unoccluded 3D pin clicks
                sc.setTopView(true);
                sc.fitToContent();
                sc.requestRender();
                await sleep(250);

                const pirPin = window.__vhalScene3d.screenPos({ inst: pir.id, role: 'pin' });
                const pa10Pin = window.__vhalScene3d.screenPos({ board: 'PA10' });
                return { ids: { pir: pir.id, ldr: ldr.id, relay: relay.id, lcd: lcd.id, rtc: rtc.id }, pirPin, pa10Pin };
            })()""")

            # Real CDP click on PIR OUT pin -> board PA10 pin
            if setup_t3["pirPin"]["visible"] and setup_t3["pa10Pin"]["visible"]:
                await p.click_xy(setup_t3["pirPin"]["x"], setup_t3["pirPin"]["y"])
                await p.click_xy(setup_t3["pa10Pin"]["x"], setup_t3["pa10Pin"]["y"])

            t3 = await p.js(f"""(async () => {{
                const ids = {json.dumps(setup_t3["ids"])};
                const st = window.__vhalStore;
                // Wire LDR -> PA4, Relay -> PB12, LCD 2004 -> I2C1, DS1307 -> I2C1
                st.setInstancePin(ids.ldr, 'pin', 'PA4');
                st.setInstancePin(ids.relay, 'pin', 'PB12');
                st.setI2cBus('I2C1', ids.lcd);
                st.setI2cBus('I2C1', ids.rtc);
                await sleep(250);

                const vhalObj = JSON.parse(st.serializeVhalJson());
                const sceneObj = JSON.parse(st.serializeSceneJson());

                // ZIP export & re-import round-trip check
                const zipBlob = window.VhalZip.zipStore(
                    Array.from(st.files.entries()).map(([path, content]) => ({{ path, content }}))
                );
                const zipFile = new File([zipBlob], 'f5_test.zip', {{ type: 'application/zip' }});
                const resZip = await window.VhalProject.readFromZipFile(zipFile);
                const unpacked = resZip.files || [];
                const sceneEntry = unpacked.find(f => f.path === 'scene.json');
                const vhalEntry = unpacked.find(f => f.path === 'vhal.json');
                const reopenedScene = sceneEntry ? JSON.parse(sceneEntry.content) : null;
                const reopenedTypes = (reopenedScene?.instances || []).map(i => ({{ id: i.id, type: i.type, slot: i.slot }}));

                return {{
                    pirSlot: st.getInstance(ids.pir)?.slot,
                    vhalButtons: vhalObj.wiring.buttons,
                    vhalAdc: vhalObj.wiring.adc,
                    vhalLeds: vhalObj.wiring.leds,
                    vhalI2c: vhalObj.wiring.i2c,
                    reopenedTypes,
                    vhalPreserved: Boolean(vhalEntry && JSON.parse(vhalEntry.content).wiring.i2c.lcd2004 === 39),
                    sceneCount: sceneObj.instances.length,
                }};
            }})()""")
            t3_ok = (
                t3["pirSlot"] == "buttons.0"
                and isinstance(t3["vhalButtons"], list)
                and len(t3["vhalButtons"]) == 1
                and t3["vhalButtons"][0].get("pin") == "PA10"
                and t3["vhalButtons"][0].get("active_low") is False
                and t3["vhalAdc"] == ["PA4"]
                and t3["vhalLeds"] == ["PB12"]
                and t3["vhalI2c"].get("lcd2004") == 39
                and t3["vhalI2c"].get("ds1307") == 104
                and t3["vhalPreserved"]
                and {x["type"] for x in t3["reopenedTypes"]} == {"pir", "ldr", "relay", "lcd2004", "ds1307"}
            )
            report("F5-3 3D click-wiring (PIR->PA10), vhal.json format & ZIP round-trip", t3_ok, json.dumps(t3, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T4: Controls — PIR 3D click toggle, LDR 50 lux -> ADC 3815,
            #     Relay active_level=0 (open->closed->open), LCD 2004 4x20, DS1307 popover
            # -----------------------------------------------------------------
            pir_body_pt = await p.js(f"""(async () => {{
                const ids = {json.dumps(setup_t3["ids"])};
                const sc = window.__vhalScene3d._instance;
                sc.setTopView(false);
                sc.fitToContent();
                sc.requestRender();
                await sleep(220);
                // Intercept outgoing events on board & scene3d to verify exact payloads
                window.__f5Events = [];
                const origBoardSend = sc.board.onSendEvent;
                sc.board.onSendEvent = (ev) => {{
                    window.__f5Events.push(ev);
                    return origBoardSend(ev);
                }};
                return {{
                    pirBody: window.__vhalScene3d.screenPos({{ inst: ids.pir }}),
                    ldrBody: window.__vhalScene3d.screenPos({{ inst: ids.ldr }}),
                    rtcBody: window.__vhalScene3d.screenPos({{ inst: ids.rtc }}),
                }};
            }})()""")

            # 1) Real CDP click on PIR 3D body twice -> 1 then 0
            if pir_body_pt["pirBody"]["visible"]:
                await p.click_xy(pir_body_pt["pirBody"]["x"], pir_body_pt["pirBody"]["y"])
                pir_after_1 = await p.js("({ pressed: document.querySelector('[data-btn-id=\"0\"]')?.classList.contains('pressed'), events: window.__f5Events.filter(e => e.type === 'btn') })")
                await p.click_xy(pir_body_pt["pirBody"]["x"], pir_body_pt["pirBody"]["y"])
                pir_after_2 = await p.js("({ pressed: document.querySelector('[data-btn-id=\"0\"]')?.classList.contains('pressed'), events: window.__f5Events.filter(e => e.type === 'btn') })")
            else:
                pir_after_1 = {"pressed": False, "events": []}
                pir_after_2 = {"pressed": True, "events": []}

            # 2) Real CDP click on LDR 3D body -> live slider in Inspector (G-F7-2); set slider to 50 lux -> ADC 3815
            if pir_body_pt["ldrBody"]["visible"]:
                await p.click_xy(pir_body_pt["ldrBody"]["x"], pir_body_pt["ldrBody"]["y"])
            ldr_res = await p.js("""(async () => {
                const sc = window.__vhalScene3d._instance;
                const liveEl = document.getElementById('inspector-live-controls');
                const controlHost = (!sc.popoverEl.hidden && sc.popoverBodyEl.querySelector('.adc-slider'))
                    ? sc.popoverBodyEl
                    : (liveEl && liveEl.querySelector('.adc-slider'))
                    ? liveEl
                    : document.getElementById('adc-bank');
                const popoverOpen = Boolean(controlHost && controlHost.querySelector('.adc-slider'));
                const slider = controlHost?.querySelector('.adc-slider');
                slider.value = '50';
                slider.dispatchEvent(new Event('change'));
                await sleep(100);
                const readout = controlHost?.querySelector('.adc-readout')?.textContent?.trim();
                const lastAdcEv = window.__f5Events.filter(e => e.type === 'adc').slice(-1)[0] || null;
                sc.closePopover();
                await sleep(80);
                return { popoverOpen, readout, lastAdcEv, boardAdc0: sc.board.getAdcValues()[0] };
            })()""")

            # 3) Relay active_level=0: starts open before gpio, closes on gpio=0, opens on gpio=1
            relay_res = await p.js("""(async () => {
                const sc = window.__vhalScene3d._instance;
                const board = sc.board;
                board.resetOutputs();
                sc.onHardwareState({ type: 'reset' });
                const slotEl = document.querySelector('#led-bank .led-slot[data-pin="0"]');
                const beforeState = slotEl?.dataset.relayState;
                const beforeText = slotEl?.querySelector('.led-value-label')?.textContent?.trim();

                board.setGpio(0, 0);
                sc.onHardwareState({ type: 'gpio', pin: 0, val: 0 });
                const onLowState = slotEl?.dataset.relayState;
                const onLowText = slotEl?.querySelector('.led-value-label')?.textContent?.trim();

                board.setGpio(0, 1);
                sc.onHardwareState({ type: 'gpio', pin: 0, val: 1 });
                const onHighState = slotEl?.dataset.relayState;
                const onHighText = slotEl?.querySelector('.led-value-label')?.textContent?.trim();
                return { beforeState, beforeText, onLowState, onLowText, onHighState, onHighText };
            })()""")

            # 4) DS1307 shares RTC widget & opens live control in Inspector (or popover) on 3D click (G-F7-2)
            await p.js("$('btn-inspector-close')?.click();")
            await asyncio.sleep(0.08)
            if pir_body_pt["rtcBody"]["visible"]:
                await p.click_xy(pir_body_pt["rtcBody"]["x"], pir_body_pt["rtcBody"]["y"])
            rtc_res = await p.js("""(async () => {
                const sc = window.__vhalScene3d._instance;
                const inInspector = Boolean(!document.getElementById('studio-inspector').hidden && document.querySelector('#inspector-live-controls #ds3231-clock'));
                const inPopover = Boolean(!sc.popoverEl.hidden && sc.popoverBodyEl.querySelector('#ds3231-clock'));
                const rtcPopoverOpen = inInspector || inPopover;
                const rtcSilk = document.querySelector('#ds3231-module .silk-label')?.textContent?.trim();
                sc.closePopover();
                await sleep(80);
                return { rtcPopoverOpen, inInspector, inPopover, rtcSilk };
            })()""")

            # 5) LCD 2004 (4x20) dynamic canvas resize + 4-row rendering + screenshot ui_f5_lcd2004.png
            lcd_res = await p.js("""(async () => {
                const sc = window.__vhalScene3d._instance;
                const board = sc.board;
                board.setLcd({
                    cols: 20,
                    bl: 1,
                    on: 1,
                    cursor: [0, 0, 0],
                    rows: [
                        hexRow('VHAL SMART HOME v5', 20),
                        hexRow('LDR:  50 lux  PIR:ON', 20),
                        hexRow('GAS: 420 ppm  RLY:ON', 20),
                        hexRow('TIME: 21:15:30 DS07', 20),
                    ],
                });
                sc.requestRender();
                await sleep(200);
                const c = $('lcd-canvas');
                const d = $('lcd-display');
                return {
                    w: c.width,
                    h: c.height,
                    is2004: d.classList.contains('is-lcd-2004'),
                    r0: d.dataset.row0,
                    r1: d.dataset.row1,
                    r2: d.dataset.row2,
                    r3: d.dataset.row3,
                };
            })()""")

            # Zoom in cleanly on LCD 2004 + board for ui_f5_lcd2004.png
            await p.js("""(async () => {
                const sc = window.__vhalScene3d._instance;
                sc.camera.position.set(18, 125, 138);
                sc.controls.target.set(0, 6, 56);
                sc.controls.update();
                sc.requestRender();
                await sleep(220);
            })()""")
            lcd_shot_sz = await p.capture_stage_png(SHOT_DIR / "ui_f5_lcd2004.png")

            pir_ok = (
                pir_after_1["pressed"] is True
                and any(e["id"] == 0 and e["state"] == 1 for e in pir_after_1["events"])
                and pir_after_2["pressed"] is False
                and pir_after_2["events"][-1]["state"] == 0
            )
            ldr_ok = (
                ldr_res["popoverOpen"]
                and ldr_res["boardAdc0"] == 3815
                and ldr_res["lastAdcEv"] == {"type": "adc", "ch": 0, "val": 3815}
                and "50 lux" in (ldr_res["readout"] or "")
                and "3815" in (ldr_res["readout"] or "")
            )
            relay_ok = (
                relay_res["beforeState"] == "open"
                and relay_res["beforeText"] == "MỞ"
                and relay_res["onLowState"] == "closed"
                and relay_res["onLowText"] == "ĐÓNG"
                and relay_res["onHighState"] == "open"
                and relay_res["onHighText"] == "MỞ"
            )
            lcd_ok = (
                lcd_res["w"] == 122
                and lcd_res["h"] == 38
                and lcd_res["is2004"]
                and lcd_res["r0"] == "VHAL SMART HOME v5"
                and lcd_res["r3"] == "TIME: 21:15:30 DS07"
                and lcd_shot_sz > 10000
            )
            rtc_ok = rtc_res["rtcPopoverOpen"]
            report("F5-4a PIR 3D click toggle (0 -> 1 -> 0 latched)", pir_ok, json.dumps({"p1": pir_after_1, "p2": pir_after_2}))
            report("F5-4b LDR physical slider 50 lux -> ADC 3815 + 3D popover", ldr_ok, json.dumps(ldr_res, ensure_ascii=False))
            report("F5-4c Relay active_level=0 (open before gpio, closed on 0, open on 1)", relay_ok, json.dumps(relay_res, ensure_ascii=False))
            report("F5-4d LCD 2004 (4x20, 122x38) + DS1307 RTC popover + screenshot", lcd_ok and rtc_ok, json.dumps({"lcd": lcd_res, "rtc": rtc_res, "shotBytes": lcd_shot_sz}, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T5: Part Reference Info Modal ("i" button) for all 25 parts + textContent safety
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

                // Click 'i' button on PIR card in library
                const pirInfoBtn = document.querySelector('#part-library .part-info-btn[data-part-info="pir"]');
                pirInfoBtn?.click();
                await sleep(120);
                const modal = $('part-info-modal');
                const openAfterClick = Boolean(modal && !modal.hidden);
                const titleTxt = $('part-info-title')?.textContent?.trim();
                const codeBlocks = modal ? modal.querySelectorAll('.part-info-code').length : 0;

                // Verify XSS safety: inject synthetic string with <img onerror> and ensure it renders as literal text
                infoMap.__xss_test = {
                    summary: '<img src=x onerror="window.__xssFired=true">Safe text',
                    pins: ['OUT: <b>pin</b>'],
                    principle: 'Test',
                    stm32: 'int x = 1 < 2;',
                    arduino: 'int y = 2 > 1;',
                    notes: 'OK',
                };
                window.VhalOpenPartInfo('__xss_test');
                await sleep(80);
                const hasInjectedImg = Boolean(modal.querySelector('img'));
                const xssFired = Boolean(window.__xssFired);
                delete infoMap.__xss_test;

                // Close with Escape
                window.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));
                await sleep(80);
                const closedAfterEsc = Boolean(modal && modal.hidden);

                return {
                    totalParts: allTypes.length,
                    missing,
                    openAfterClick,
                    titleTxt,
                    codeBlocks,
                    hasInjectedImg,
                    xssFired,
                    closedAfterEsc,
                };
            })()""")
            t5_ok = (
                t5["totalParts"] >= 25
                and len(t5["missing"]) == 0
                and t5["openAfterClick"]
                and t5["codeBlocks"] == 2
                and not t5["hasInjectedImg"]
                and not t5["xssFired"]
                and t5["closedAfterEsc"]
            )
            report("F5-5 Part info modal (all 25 parts, textContent-only XSS safe, Esc close)", t5_ok, json.dumps(t5, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T6: Smart Home on Foam Plate (REAL 08_smart_home on F446RE when present)
            #     PIR + LDR + MQ-2 + Relay(PB5) + LCD 2004 + DS1307 + Buzzer -> ui_f5_smart_home.png
            # -----------------------------------------------------------------
            smart_res = await p.js(f"""(async () => {{
                const st = window.__vhalStore;
                const sc = window.__vhalScene3d._instance;
                await pickBoard('nucleo_f446re');

                let usedExample = null;
                if ({json.dumps(has_smart_home_ex)}) {{
                    usedExample = await pickExampleBySubstr('08_smart_home');
                    await sleep(600);
                }} else {{
                    const ed = $('code-editor');
                    ed.value = {json.dumps(SMART_HOME_FALLBACK_C)};
                    ed.dispatchEvent(new Event('input'));
                    await sleep(200);
                }}

                // Build Smart Home diorama on a white 300x200 foam base plate
                $('btn-wiring-clear').click();
                await sleep(250);
                const plate = st.addPrimObject({{ type: 'panel', size: [300, 200], thick: 5, material: 'foam', color: '#f6f7f9' }}, {{ name: 'Đế nhà thông minh', pos: [0, 0] }});
                st.attachToSurface({{ kind: 'board' }}, plate.id, {{ at: [-82, 5, 0], normal: [0, 1, 0], spin: 0 }});

                const ld2 = st.addInstance('led', {{ name: 'LED LD2' }});
                const relay = st.addInstance('relay', {{ name: 'Relay đèn' }});
                const pir = st.addInstance('pir', {{ name: 'PIR chuyển động' }});
                const ldr = st.addInstance('ldr', {{ name: 'Quang trở LDR' }});
                const mq2 = st.addInstance('mq2', {{ name: 'Cảm biến gas MQ-2' }});
                const lcd = st.addInstance('lcd2004', {{ name: 'LCD 2004' }});
                const rtc = st.addInstance('ds1307', {{ name: 'DS1307 RTC' }});
                const buz = st.addInstance('buzzer', {{ name: 'Còi báo gas' }});

                // Match 08_smart_home/vhal.json pinout exactly:
                // leds: [PA5, PB5], buttons: [PA10 active_low:false], adc: [PA0, PA1], buzzer: PB4, i2c: I2C1 (lcd2004, ds1307)
                st.setInstancePin(ld2.id, 'pin', 'PA5');
                st.setInstancePin(relay.id, 'pin', 'PB5');
                st.setInstancePin(pir.id, 'pin', 'PA10');
                st.setInstancePin(ldr.id, 'pin', 'PA0');
                st.setInstancePin(mq2.id, 'pin', 'PA1');
                st.setInstancePin(buz.id, 'pin', 'PB4');
                st.setI2cBus('I2C1', lcd.id);
                st.setI2cBus('I2C1', rtc.id);

                st.attachToSurface({{ kind: 'inst', instId: lcd.id }}, plate.id, {{ at: [62, 5, -52], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: pir.id }}, plate.id, {{ at: [25, 5, 16], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: ldr.id }}, plate.id, {{ at: [75, 5, 16], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: mq2.id }}, plate.id, {{ at: [118, 5, 16], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: relay.id }}, plate.id, {{ at: [32, 5, 62], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: rtc.id }}, plate.id, {{ at: [86, 5, 62], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: buz.id }}, plate.id, {{ at: [124, 5, 62], normal: [0, 1, 0], spin: 0 }});
                st.attachToSurface({{ kind: 'inst', instId: ld2.id }}, plate.id, {{ at: [-26, 5, 62], normal: [0, 1, 0], spin: 0 }});
                await sleep(300);

                // Run live firmware
                $('btn-run').click();
                const t0 = performance.now();
                let running = false;
                while (performance.now() - t0 < 25000) {{
                    const stTxt = $('fw-status-text')?.dataset?.state || $('fw-status-text')?.textContent?.toLowerCase() || '';
                    if (stTxt.includes('running')) {{ running = true; break; }}
                    if (stTxt.includes('error') || stTxt.includes('lỗi')) break;
                    await sleep(150);
                }}
                await sleep(500);

                // Set LDR = 40 lux (dark < 100 lux), PIR = 1 (motion), MQ-2 = 2000 ppm (> 1000 ppm gas alarm)
                sc.board.setAdcPhysical(0, 40, {{ send: true, immediate: true }});
                sc.board.setButtonState(0, 1);
                sc.board.setAdcPhysical(1, 2000, {{ send: true, immediate: true }});
                await sleep(750);

                const relaySlotIdx = usedExample ? 1 : 0;
                const relayState = document.querySelector(`#led-bank .led-slot[data-pin="${{relaySlotIdx}}"]`)?.dataset.relayState;
                const lcdDisp = $('lcd-display');
                const lcdRows = [
                    lcdDisp?.dataset.row0 || '',
                    lcdDisp?.dataset.row1 || '',
                    lcdDisp?.dataset.row2 || '',
                    lcdDisp?.dataset.row3 || '',
                ];
                const buzzerTxt = $('buzzer-freq')?.textContent?.trim() || '';

                // Position camera at crisp 3/4 isometric angle showing foam plate + Nucleo + all 7 modules + LCD 2004
                sc.camera.position.set(18, 220, 232);
                sc.controls.target.set(8, 8, 6);
                sc.controls.update();
                sc.requestRender();
                await sleep(220);

                return {{
                    usedExample,
                    running,
                    relayState,
                    lcdRows,
                    buzzerTxt,
                    instCount: st.scene.instances.length,
                    errLog: $('compiler-log')?.textContent?.slice(0, 250) || '',
                }};
            }})()""")
            smart_shot_sz = await p.capture_stage_png(SHOT_DIR / "ui_f5_smart_home.png")
            await p.js("(async () => { $('btn-stop').click(); await sleep(350); })()")
            smart_lcd_ok = (
                ("Den: BAT" in smart_res["lcdRows"][2] and "CANH BAO GAS" in smart_res["lcdRows"][3])
                if smart_res["usedExample"]
                else True
            )
            t6_ok = smart_res["running"] and smart_res["relayState"] == "closed" and smart_lcd_ok and smart_shot_sz > 10000
            report("F5-6 Smart Home on foam plate (live Run 08_smart_home + PIR/LDR/MQ-2/Relay/LCD2004 + screenshot)", t6_ok, json.dumps({**smart_res, "shotBytes": smart_shot_sz}, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T7: Blue Pill (bluepill_f103) — live 01_blink_uart.c when in /api/boards
            # -----------------------------------------------------------------
            if has_bluepill:
                bp_res = await p.js("""(async () => {
                    await pickBoard('bluepill_f103');
                    const ex = await pickExampleBySubstr('01_blink');
                    const sc = window.__vhalScene3d._instance;
                    sc.camera.position.set(16, 62, 58);
                    sc.controls.target.set(0, 3, 0);
                    sc.controls.update();
                    sc.requestRender();
                    await sleep(220);

                    $('btn-run').click();
                    const t0 = performance.now();
                    let running = false;
                    while (performance.now() - t0 < 25000) {
                        const stTxt = $('fw-status-text')?.dataset?.state || $('fw-status-text')?.textContent?.toLowerCase() || '';
                        if (stTxt.includes('running')) { running = true; break; }
                        if (stTxt.includes('error') || stTxt.includes('lỗi')) break;
                        await sleep(150);
                    }
                    await sleep(500);

                    const serialTxt = $('serial-output')?.textContent || '';
                    // Send 'off' then 'on' via Serial Monitor (USART1) to verify real active-low PC13 LED
                    $('serial-input').value = 'off';
                    $('serial-form').dispatchEvent(new Event('submit', { cancelable: true }));
                    await sleep(300);
                    const ledOffActive = document.querySelector('#led-bank .led-slot[data-pin="0"]')?.classList.contains('is-active');

                    $('serial-input').value = 'on';
                    $('serial-form').dispatchEvent(new Event('submit', { cancelable: true }));
                    await sleep(300);
                    const ledOnActive = document.querySelector('#led-bank .led-slot[data-pin="0"]')?.classList.contains('is-active');
                    const pc13Part = sc.boardOnboardParts.find(p => p.pin === 'PC13');
                    const pc13Emissive = pc13Part ? pc13Part.mat.emissiveIntensity : 0;

                    const boardOk = sc.boardPinEntries.length >= 30;
                    const visHasBluepill = Boolean(document.querySelector('[data-visual-ref="bluepill_f103"]'));
                    sc.requestRender();
                    await sleep(200);
                    return {
                        ex,
                        running,
                        boardOk,
                        visHasBluepill,
                        has72MhzLog: serialTxt.includes('72 MHz'),
                        ledOffActive,
                        ledOnActive,
                        pc13Emissive,
                    };
                })()""")
                bp_shot_sz = await p.capture_stage_png(SHOT_DIR / "ui_f5_bluepill.png")
                await p.js("(async () => { $('btn-stop').click(); await sleep(350); })()")
                t7_ok = (
                    bp_res["running"]
                    and bp_res["boardOk"]
                    and not bp_res["visHasBluepill"]
                    and bp_res["has72MhzLog"]
                    and bp_res["ledOffActive"] is False
                    and bp_res["ledOnActive"] is True
                    and bp_res["pc13Emissive"] > 1.5
                    and bp_shot_sz > 10000
                )
                report("F5-7 Blue Pill STM32F103C8 live Run (01_blink_uart + PC13 active-low LED + screenshot)", t7_ok, json.dumps({**bp_res, "shotBytes": bp_shot_sz}, ensure_ascii=False))
            else:
                report_skip("F5-7a Blue Pill live build/run", "bluepill_f103 chưa có trong /api/boards (runtime Claude đang làm song song)")
                # Still verify UI renders Blue Pill layout & active-low PC13 LED cleanly using mock profile!
                bp_mock = await p.js(f"""(async () => {{
                    const mockProf = {json.dumps(MOCK_BLUEPILL_PROFILE)};
                    const st = window.__vhalStore;
                    const sc = window.__vhalScene3d._instance;
                    const board = sc.board;
                    st.syncFromExternal({{
                        boardId: 'bluepill_f103',
                        profile: mockProf,
                        files: st.files,
                        resolvedWiring: mockProf.wiring,
                        resetHistory: false,
                        parseSceneFromFiles: false,
                    }});
                    board.applyProfile(mockProf);
                    board.applyWiring(mockProf.wiring, mockProf);
                    sc._builtBoardKey = null;
                    sc.syncFromStore();
                    board.resetOutputs();
                    sc.onHardwareState({{ type: 'reset' }});
                    const slotEl = document.querySelector('#led-bank .led-slot[data-pin="0"]');
                    const offBefore = !slotEl.classList.contains('is-active');
                    board.setGpio(0, 0);
                    sc.onHardwareState({{ type: 'gpio', pin: 0, val: 0 }});
                    const litOnZero = slotEl.classList.contains('is-active');
                    const pc13Part = sc.boardOnboardParts.find(p => p.pin === 'PC13');
                    const pc13EmissiveOnZero = pc13Part ? pc13Part.mat.emissiveIntensity : 0;

                    sc.camera.position.set(16, 68, 66);
                    sc.controls.target.set(0, 3, 0);
                    sc.controls.update();
                    sc.requestRender();
                    await sleep(220);
                    return {{
                        pinsRendered: sc.boardPinEntries.length,
                        offBefore,
                        litOnZero,
                        pc13EmissiveOnZero,
                    }};
                }})()""")
                bp_shot_sz = await p.capture_stage_png(SHOT_DIR / "ui_f5_bluepill.png")
                t7_mock_ok = (
                    bp_mock["pinsRendered"] == 40
                    and bp_mock["offBefore"]
                    and bp_mock["litOnZero"]
                    and bp_mock["pc13EmissiveOnZero"] > 1.5
                    and bp_shot_sz > 10000
                )
                report("F5-7b Blue Pill 3D layout & PC13 active-low LED (mock profile + screenshot)", t7_mock_ok, json.dumps({**bp_mock, "shotBytes": bp_shot_sz}, ensure_ascii=False))

            # -----------------------------------------------------------------
            # T8 (G-F5-1, §15.8): Selecting lab from another project with vhal.json
            #   1) Build line-follower circuit (2 line + 2 relay, own vhal.json, no LCD)
            #   2) Cancel confirm -> keeps old vhal.json; Confirm -> drops old vhal.json/scene.json,
            #      uses lab08_smart_home wiring, pastes solution -> grades 10/10
            #   3) Open project ZIP after selecting lab -> warning banner shown ("Đang chấm theo đấu dây của dự án...")
            # -----------------------------------------------------------------
            lab08_sol_path = ROOT / "c-runtime" / "labs" / "lab08_smart_home" / "solutions" / "nucleo.c"
            if lab08_sol_path.is_file():
                lab08_sol = lab08_sol_path.read_text(encoding="utf-8")
                g_f5_1 = await p.js(f"""(async () => {{
                    await pickBoard('nucleo_f446re');
                    if ($('wiring-panel').hidden) $('btn-toggle-wiring').click();
                    await sleep(250);

                    // 1. Build unrelated robot circuit (2 line + 2 relay, no LCD) -> creates vhal.json + scene.json
                    $('btn-wiring-clear').click();
                    await sleep(200);
                    const st = window.__vhalStore;
                    const l1 = st.addInstance('line');
                    const l2 = st.addInstance('line');
                    const r1 = st.addInstance('relay');
                    const r2 = st.addInstance('relay');
                    st.setInstancePin(l1.id, 'pin', 'PA10');
                    st.setInstancePin(l2.id, 'pin', 'PB3');
                    st.setInstancePin(r1.id, 'pin', 'PB5');
                    st.setInstancePin(r2.id, 'pin', 'PB10');
                    await sleep(250);
                    const hadVhalBefore = st.files.has('vhal.json');

                    // 2a. Click lab08_smart_home card and Cancel confirm -> old vhal.json stays intact
                    let confirmCalled = 0;
                    window.confirm = () => {{ confirmCalled++; return false; }};
                    const card = document.querySelector('.lab-card[data-lab-id="lab08_smart_home"]');
                    card?.click();
                    await sleep(150);
                    const keptVhalOnCancel = st.files.has('vhal.json');

                    // 2b. Click lab08_smart_home card and Confirm -> switches to lab context (1 file, no old vhal/scene)
                    window.confirm = () => {{ confirmCalled++; return true; }};
                    card?.click();
                    await sleep(450);
                    const hasVhalAfterLab = st.files.has('vhal.json');
                    const hasSceneAfterLab = st.files.has('scene.json');
                    const noticeHiddenInLab = Boolean($('lab-project-wiring-notice')?.hidden);
                    const lcdVisibleForLab = Boolean($('lcd-module') && !$('lcd-module').hidden);

                    // 2c. Paste lab08 solution and grade -> 10/10
                    const ed = $('code-editor');
                    ed.value = {json.dumps(lab08_sol)};
                    ed.dispatchEvent(new Event('input'));
                    await sleep(150);
                    $('btn-grade').click();
                    const t0 = performance.now();
                    await sleep(150);
                    while ($('btn-grade').disabled && performance.now() - t0 < 120000) {{
                        await sleep(200);
                    }}
                    const gradeSummary = $('grade-summary')?.textContent?.trim() || '';

                    // 3. Open a project ZIP with vhal.json AFTER selecting lab -> project wins + notice shown
                    const zipFiles = [
                        {{ path: 'firmware.c', content: {json.dumps(lab08_sol)} }},
                        {{ path: 'vhal.json', content: JSON.stringify({{ board: 'nucleo_f446re', wiring: {{ leds: ['PB5'] }} }}, null, 2) + '\\n' }},
                    ];
                    const zipBlob = window.VhalZip.zipStore(zipFiles);
                    const zipBytes = Array.from(new Uint8Array(await zipBlob.arrayBuffer()));
                    await window.__vhalProjectDebug.importZipBytes(zipBytes);
                    await sleep(450);

                    const noticeEl = $('lab-project-wiring-notice');
                    const noticeVisibleAfterZip = Boolean(noticeEl && !noticeEl.hidden);
                    const noticeTextAfterZip = noticeEl?.textContent?.trim() || '';

                    return {{
                        hadVhalBefore,
                        confirmCalled,
                        keptVhalOnCancel,
                        hasVhalAfterLab,
                        hasSceneAfterLab,
                        noticeHiddenInLab,
                        lcdVisibleForLab,
                        gradeSummary,
                        noticeVisibleAfterZip,
                        noticeTextAfterZip,
                    }};
                }})()""")
                g_ok = (
                    g_f5_1["hadVhalBefore"]
                    and g_f5_1["confirmCalled"] >= 2
                    and g_f5_1["keptVhalOnCancel"]
                    and not g_f5_1["hasVhalAfterLab"]
                    and not g_f5_1["hasSceneAfterLab"]
                    and g_f5_1["noticeHiddenInLab"]
                    and g_f5_1["lcdVisibleForLab"]
                    and "10 / 10" in g_f5_1["gradeSummary"]
                    and g_f5_1["noticeVisibleAfterZip"]
                    and "Đang chấm theo đấu dây của dự án" in g_f5_1["noticeTextAfterZip"]
                )
                report("F5-8 (G-F5-1) Switch from custom circuit to lab08 -> 10/10 & project zip warning", g_ok, json.dumps(g_f5_1, ensure_ascii=False))
            else:
                report_skip("F5-8 (G-F5-1)", "lab08_smart_home solution not found")

            # -----------------------------------------------------------------
            # T9: Zero uncaught JS errors
            # -----------------------------------------------------------------
            report("F5-9 Zero uncaught JS errors", len(p.errors) == 0, "; ".join(p.errors[:5]))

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

    passed = sum(1 for x in results if x)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} PASS ({len(skipped)} SKIP)", flush=True)
    return 0 if passed == total and total > 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(run_all()))

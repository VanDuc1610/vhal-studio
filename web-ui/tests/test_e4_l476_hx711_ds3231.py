"""Verify E4.1 UI (NUCLEO-L476RG, HX711 x2, DS3231 RTC, Serial UART selector, Wiring table) against real bridge.server:app via Chrome CDP.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_e4_l476_hx711_ds3231.py . [screenshot_dir]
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
PORT, CDP = 8797, 9357
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")
results = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


def find_l476_example_dir() -> Path | None:
    base = ROOT / "c-runtime" / "examples" / "nucleo_l476rg"
    if not base.is_dir():
        return None
    for p in sorted(base.iterdir()):
        if p.is_dir() and (p / "vhal.json").is_file():
            return p
    return None


def fallback_l476_cubemx_files():
    """Minimal real STM32L476 CubeMX project (HX711 x2 + DS3231 + LCD 1602 + USART1) used if examples/nucleo_l476rg/ does not exist yet."""
    vhal_cfg = {
        "board": "nucleo_l476rg",
        "wiring": {
            "leds": ["PA5"],
            "buttons": [{"pin": "PC13", "active_low": True}],
            "adc": ["PA0"],
            "i2c": {"bus": "I2C1", "oled": 60, "lcd1602": 39, "ds3231": 104},
            "hx711": [
                {"sck": "PC0", "dt": "PC1", "scale": 420, "offset": 0, "rate": 10},
                {"sck": "PC2", "dt": "PC3", "scale": 420, "offset": 0, "rate": 10},
            ],
            "serial": "USART1",
        },
    }
    main_c = r'''#include "stm32l4xx_hal.h"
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
        if (HAL_GetTick() - t0 > 200) return 0;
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

static int bcd2bin(uint8_t v) { return ((v >> 4) * 10) + (v & 0x0F); }

int main(void) {
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_GPIOC_CLK_ENABLE();

    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_0 | GPIO_PIN_2;
    g.Mode = GPIO_MODE_OUTPUT_PP;
    HAL_GPIO_Init(GPIOC, &g);
    g.Pin = GPIO_PIN_1 | GPIO_PIN_3;
    g.Mode = GPIO_MODE_INPUT;
    HAL_GPIO_Init(GPIOC, &g);

    hi2c1.Instance = I2C1;
    HAL_I2C_Init(&hi2c1);
    huart1.Instance = USART1;
    huart1.Init.BaudRate = 115200;
    HAL_UART_Init(&huart1);

    lcd_init();
    printf("NUCLEO-L476RG USART1 ready\r\n");
    for (;;) {
        int32_t raw = hx711_read(GPIOC, GPIO_PIN_0, GPIO_PIN_1);
        int g10 = (int)((raw * 10 + 210) / 420);
        uint8_t reg = 0x00, buf[7] = {0};
        HAL_I2C_Master_Transmit(&hi2c1, RTC_ADDR, &reg, 1, 100);
        HAL_I2C_Master_Receive(&hi2c1, RTC_ADDR, buf, 7, 100);
        int sec = bcd2bin(buf[0] & 0x7F);
        int min = bcd2bin(buf[1] & 0x7F);
        int hr  = bcd2bin(buf[2] & 0x3F);
        char l0[32], l1[32];
        snprintf(l0, sizeof l0, "W1:%d.%dg", g10 / 10, (g10 < 0 ? -g10 : g10) % 10);
        snprintf(l1, sizeof l1, "RTC %02d:%02d:%02d", hr, min, sec);
        lcd_line(0, l0);
        lcd_line(1, l1);
        HAL_Delay(200);
    }
}
'''
    return [
        {"path": "Final.ioc", "content": "Mcu.Name=STM32L476RGTx\n"},
        {"path": "Core/Src/main.c", "content": main_c},
        {"path": "vhal.json", "content": json.dumps(vhal_cfg, indent=2) + "\n"},
    ]


def read_dir_files(dir_path: Path):
    out = []
    for p in sorted(dir_path.rglob("*")):
        if p.is_file():
            rel = p.relative_to(dir_path).as_posix()
            out.append({"path": rel, "content": p.read_text(encoding="utf-8", errors="replace")})
    return out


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
        await asyncio.sleep(0.3)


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


async def main(page, boards_by_id):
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

    # 1. Board without HX711/DS3231 (nucleo_f446re default) must NOT show HX711 or DS3231, and Serial selector has USART6
    await page.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.35)
    f446_st = await page.js("""(() => {
        const opts = [...document.querySelectorAll('select[data-wiring-key="serial"] option')].map(o => o.value);
        return { hxHidden: $('hx711-module').hidden, rtcHidden: $('ds3231-module').hidden, serialOpts: opts };
    })()""")
    report(
        "E4: nucleo_f446re default hides HX711/DS3231 and Serial selector includes USART6",
        f446_st["hxHidden"] is True and f446_st["rtcHidden"] is True and "USART6" in f446_st["serialOpts"],
        str(f446_st),
    )

    # 2. NUCLEO-L476RG appears in board selector and matches /api/boards emulator availability (E4.2 Renode aware)
    has_l476 = "nucleo_l476rg" in boards_by_id
    if not has_l476:
        report("E4: nucleo_l476rg present in /api/boards", False, f"boards={list(boards_by_id)}")
        return

    l476_emu_avail = bool((boards_by_id["nucleo_l476rg"].get("emulator") or {}).get("available"))
    await page.js("pickBoard('nucleo_l476rg')")
    await asyncio.sleep(0.35)
    l476_ui = await page.js("""({
        board: $('board-select').value,
        emuToggleHidden: $('engine-toggle-wrap').hidden,
        gradeEngines: document.querySelector('.lab-grade-support-engines')?.textContent?.trim() || '',
        gradeNote: document.querySelector('.lab-grade-support-note')?.textContent?.trim() || '',
    })""")
    report(
        "E4: NUCLEO-L476RG in board selector & emulator toggle matches /api/boards",
        l476_ui["board"] == "nucleo_l476rg"
        and (l476_ui["emuToggleHidden"] is (not l476_emu_avail)),
        str({"emu_avail": l476_emu_avail, **l476_ui}),
    )

    # 3. Open CubeMX L476 project with HX711 x2 + DS3231 + serial: USART1
    ex_dir = find_l476_example_dir()
    proj_files = read_dir_files(ex_dir) if ex_dir is not None else fallback_l476_cubemx_files()
    await page.js("pickBoard('generic')")
    await asyncio.sleep(0.25)
    await page.js(f"""(async () => {{
        window.confirm = () => true;
        await window.__vhalProjectDebug.importFiles({json.dumps(proj_files)});
    }})()""")
    await asyncio.sleep(0.6)

    proj_st = await page.js("""({
        board: $('board-select').value,
        hxHidden: $('hx711-module').hidden,
        hxCount: document.querySelectorAll('.hx711-channel:not([hidden])').length,
        hxPins: [...document.querySelectorAll('.hx711-channel:not([hidden]) .hx711-pins')].map(e => e.textContent),
        rtcHidden: $('ds3231-module').hidden,
        serialInfo: $('serial-uart-info').textContent,
    })""")
    report(
        "E4: L476 CubeMX project auto-detects nucleo_l476rg, shows HX711 x2 + DS3231, Serial Monitor shows USART1",
        proj_st["board"] == "nucleo_l476rg"
        and (not proj_st["hxHidden"])
        and proj_st["hxCount"] == 2
        and (not proj_st["rtcHidden"])
        and "USART1" in proj_st["serialInfo"],
        str(proj_st),
    )

    # 4. Run project: drag scale 1 -> 120 g (LCD updates), set DS3231 time (UI clock & LCD match, clock ticks)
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
        inp.value = '120';
        inp.dispatchEvent(new Event('change'));
        const rt = $('ds3231-input');
        rt.value = '2026-11-21T07:59:55';
        $('btn-ds3231-set').click();
    })()""")
    await asyncio.sleep(1.5)
    t1 = await page.js("""({
        clock: $('ds3231-clock').textContent.trim(),
        r0: $('lcd-display').dataset.row0 || '',
        r1: $('lcd-display').dataset.row1 || '',
        serial: $('serial-output').textContent.slice(-200),
    })""")
    await asyncio.sleep(1.3)
    t2_clock = await page.js("$('ds3231-clock').textContent.trim()")
    lcd_all = f"{t1['r0']} {t1['r1']}"
    report(
        "E4: Run L476 -> scale 120g updates LCD, set DS3231 updates UI+LCD, UI clock ticks forward",
        running
        and ("120" in lcd_all)
        and ("07:59" in t1["clock"] or "08:00" in t1["clock"])
        and ("07:59" in lcd_all or "08:00" in lcd_all)
        and (t2_clock != t1["clock"]),
        str({"t1": t1, "t2_clock": t2_clock}),
    )

    # 5. Layout 1366x768 & 420px with all E4 peripherals shown + screenshots
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    lay1366 = await page.js("""(() => {
        const o = $('oled-canvas').getBoundingClientRect();
        const l = $('led-bank').getBoundingClientRect();
        return { oled: o.bottom, led: l.bottom, sw: document.documentElement.scrollWidth, vw: innerWidth, vh: innerHeight };
    })()""")
    report(
        "E4: 1366x768 OLED + LEDs visible without scrolling",
        lay1366["oled"] <= lay1366["vh"] and lay1366["led"] <= lay1366["vh"] and lay1366["sw"] <= lay1366["vw"],
        str(lay1366),
    )
    shot_1366 = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_e4_1366.png").write_bytes(base64.b64decode(shot_1366["data"]))

    await page.size(420, 900)
    await page.js("$('hx711-module').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.2)
    w420 = await page.js("({sw: document.documentElement.scrollWidth, bw: document.body.scrollWidth, vw: innerWidth})")
    report("E4: 420px no horizontal overflow with HX711 + DS3231", max(w420["sw"], w420["bw"]) <= w420["vw"], str(w420))
    shot_420 = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_e4_420.png").write_bytes(base64.b64decode(shot_420["data"]))
    await page.size(1366, 768)
    await page.js("$('btn-stop').click()")
    await asyncio.sleep(0.3)

    # 6. Wiring table: LPUART1 option, HX711 Scale input not clipped at 1600px, bidirectional sync with vhal.json
    await page.size(1600, 900)
    await page.js("$('btn-toggle-wiring').click()")
    await asyncio.sleep(0.25)
    wiring_vis = await page.js("""(() => {
        const serOpts = [...document.querySelectorAll('select[data-wiring-key="serial"] option')].map(o => o.value);
        const scales = [...document.querySelectorAll('input[data-wiring-key$="-scale"]')].map(el => {
            const r = el.getBoundingClientRect();
            const row = el.closest('.wiring-row').getBoundingClientRect();
            return { w: Math.round(r.width), visible: r.width > 20 && r.right <= row.right + 1 };
        });
        return { serOpts, scales };
    })()""")
    report(
        "E4: L476 Serial selector includes LPUART1 & HX711 Scale inputs are not clipped at 1600px",
        "LPUART1" in wiring_vis["serOpts"]
        and len(wiring_vis["scales"]) == 2
        and all(s["visible"] for s in wiring_vis["scales"]),
        str(wiring_vis),
    )
    await page.size(1366, 768)
    await page.js("""(() => {
        document.querySelector('[data-wiring-action="rm-hx711-1"]').click();
        const ser = document.querySelector('select[data-wiring-key="serial"]');
        ser.value = 'USART2';
        ser.dispatchEvent(new Event('change'));
    })()""")
    await asyncio.sleep(0.45)
    after_edit = await page.js("""({
        hxCount: document.querySelectorAll('.hx711-channel:not([hidden])').length,
        serialInfo: $('serial-uart-info').textContent,
        vhal: window.__vhalProjectDebug.getFiles().find(f => f.path === 'vhal.json')?.content || '',
    })""")
    vhal_obj = json.loads(after_edit["vhal"])
    vhal_hx_after = len(vhal_obj["wiring"].get("hx711", []))
    vhal_ser_after = vhal_obj["wiring"].get("serial")
    # Add HX711 channel back via part library + auto-wire draft -> vhal.json has 2 channels again
    await page.js("""(() => {
        document.querySelector('[data-wiring-action="add-hx711"]').click();
        const autoBtn = document.querySelector('[data-wiring-action^="autowire-"]');
        if (autoBtn) autoBtn.click();
    })()""")
    await asyncio.sleep(0.45)
    after_add = await page.js("""({
        hxCount: document.querySelectorAll('.hx711-channel:not([hidden])').length,
        vhal: window.__vhalProjectDebug.getFiles().find(f => f.path === 'vhal.json')?.content || '',
    })""")
    vhal_after_add = json.loads(after_add["vhal"])
    # Edit vhal.json directly back to USART1 -> wiring table updates
    vhal_after_add["wiring"]["serial"] = "USART1"
    await page.js(f"""(async () => {{
        const files = window.__vhalProjectDebug.getFiles().map(f =>
            f.path === 'vhal.json' ? {{path: 'vhal.json', content: {json.dumps(json.dumps(vhal_after_add, indent=2))}}} : f
        );
        window.confirm = () => true;
        await window.__vhalProjectDebug.importFiles(files);
    }})()""")
    await asyncio.sleep(0.45)
    after_manual = await page.js("""({
        serSelect: document.querySelector('select[data-wiring-key="serial"]')?.value || '',
        serialInfo: $('serial-uart-info').textContent,
    })""")
    report(
        "E4: Wiring table <-> vhal.json bidirectional sync for HX711 and serial",
        after_edit["hxCount"] == 1
        and vhal_hx_after == 1
        and vhal_ser_after == "USART2"
        and "USART2" in after_edit["serialInfo"]
        and after_add["hxCount"] == 2
        and len(vhal_after_add["wiring"].get("hx711", [])) == 2
        and after_manual["serSelect"] == "USART1"
        and "USART1" in after_manual["serialInfo"],
        str({"after_edit": {"hx": after_edit["hxCount"], "ser": after_edit["serialInfo"], "vhal_hx": vhal_hx_after, "vhal_ser": vhal_ser_after}, "after_add": after_add["hxCount"], "after_manual": after_manual}),
    )

    # 7. Reload page -> UI syncs with bridge cached weight & rtc (input_state on /ws connect)
    await page.js("""(() => {
        const inp = $('hx711-input-0');
        inp.value = '234.5';
        inp.dispatchEvent(new Event('change'));
        const rt = $('ds3231-input');
        rt.value = '2026-11-21T08:15:30';
        $('btn-ds3231-set').click();
    })()""")
    await asyncio.sleep(0.35)
    await page.cmd("Page.reload")
    await asyncio.sleep(1.5)
    await page.js(H)
    synced = await page.js("""({
        w0Input: $('hx711-input-0').value,
        w0Slider: $('hx711-slider-0').value,
        w1Input: $('hx711-input-1').value,
        rtcClock: $('ds3231-clock').textContent.trim(),
        rtcInput: $('ds3231-input').value,
    })""")
    report(
        "E4: Reload syncs UI HX711 weight & DS3231 RTC with bridge cached input_state",
        synced["w0Input"] == "234.5"
        and synced["w0Slider"] == "234.5"
        and synced["w1Input"] == "0.0"
        and synced["rtcClock"].startswith("2026-11-21 08:15:")
        and synced["rtcInput"].startswith("2026-11-21T08:15:"),
        str(synced),
    )

    report("E4: Zero JS runtime errors", len(page.errors) == 0, str(page.errors))


def run():
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    prof = tempfile.mkdtemp(prefix="cdp-e4-")
    chrome = subprocess.Popen(
        [CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}", "--no-first-run", "--disable-gpu", "about:blank"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        boards = None
        for _ in range(60):
            try:
                boards = httpx.get(URL + "api/boards", timeout=1.0).json()
                targets = httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json()
                tgt = next(t for t in targets if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)

        boards_by_id = {b["id"]: b for b in boards}

        async def go():
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                await main(Page(ws), boards_by_id)

        asyncio.run(go())
    finally:
        chrome.terminate()
        srv.terminate()
        srv.wait(5)
        print(f"\n{sum(results)}/{len(results)} passed")
        if not all(results):
            sys.exit(1)


if __name__ == "__main__":
    run()

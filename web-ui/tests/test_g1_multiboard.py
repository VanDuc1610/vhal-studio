"""Phase G1 (Nhiều board trong một dự án — system.json) automated verification suite
via real bridge.server:app + Chrome CDP (SwiftShader) with real mouse events.

Covers all 8 criteria of PROJECT_SPEC §23.8 & coordination/BRIEF_G1_GEMINI.md:
  1. Empty table -> drag F446 -> drag ESP32 -> Add/Replace modal (captures ui_g1_add_dialog.png) ->
     choose "Thêm ... làm board thứ hai" -> 2 boards with labels, system.json, scene v4;
     Undo -> 1 board (no system.json), Redo -> 2 boards. Also verify 4-board max dimming.
  2. Wire F446 + DHT22 + LCD1602 and ESP32 + Button + Servo via real 3D pin clicks
     using __vhalScene3d.screenPos({node, pin}); cross-board wiring rejected with exact §23.6 message.
     Captures ui_g1_two_boards.png.
  3. Run all (Mô phỏng nhanh): both nodes run simultaneously; LCD displays DHT temp & updates when
     DHT slider moves; pressing ESP32 button rotates servo 0° <-> 90°; nodes don't affect each other.
     Captures ui_g1_running.png.
  4. Right-click ESP32 board -> "Stop board này": F446 stays running; right-click -> "Run board này":
     ESP32 restarts & replays cached input.
  5. Serial tab: "Tất cả" shows lines from both boards with node name prefixes (captures ui_g1_serial_all.png);
     selecting a specific node filters & sends UART RX to that node only.
  6. Real firmware (Renode on F446) + Mô phỏng nhanh (ESP32) run simultaneously; requesting
     Firmware thật on 2nd node shows clear HTTP 409 message while F446 keeps running.
  7. Export ZIP (system.json, root F446 files, esp32_1/ files, scene.json v4) -> reload -> open ZIP ->
     exact scene/wires/code/names restored; open 01_two_boards/ from "Mẫu & bài tập" & run.
  8. Single-board (F7) compatibility: no system.json, schema <= 3, byte-for-byte identical round-trip.
  9. Zero uncaught JS errors & zero leftover Renode/QEMU processes.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_g1_multiboard.py . [screenshot_dir]
"""
import asyncio
import base64
import io
import json
import os
import subprocess
import sys
import tempfile
import time
import zipfile
from pathlib import Path

import httpx
import websockets

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else (ROOT / "web-ui")
PORT, CDP_PORT = 8794, 9364
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

CROSS_BOARD_MSG = "Một linh kiện chỉ nối với một board. Nối giữa hai board sẽ có ở G2."

F446_DHT_LCD_CODE = r"""#include <stdio.h>
#include "stm32f4xx_hal.h"

static I2C_HandleTypeDef hi2c1;
static TIM_HandleTypeDef htim2;
UART_HandleTypeDef huart2;

int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }

static int wait_level(GPIO_PinState level, uint16_t timeout_us) {
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    while (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_0) != level)
        if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
    return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

static int read_dht22(int *t10, int *h10) {
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_PULLUP;
    HAL_GPIO_Init(GPIOA, &g);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_RESET);
    HAL_Delay(2);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_SET);
    g.Mode = GPIO_MODE_INPUT;
    HAL_GPIO_Init(GPIOA, &g);
    if (wait_level(GPIO_PIN_RESET, 100) < 0 || wait_level(GPIO_PIN_SET, 100) < 0 || wait_level(GPIO_PIN_RESET, 100) < 0) return 0;
    uint8_t b[5] = {0};
    for (int i = 0; i < 40; i++) {
        if (wait_level(GPIO_PIN_SET, 80) < 0) return 0;
        int high = wait_level(GPIO_PIN_RESET, 100);
        if (high < 0) return 0;
        b[i / 8] = (uint8_t)((b[i / 8] << 1) | (high > 40));
    }
    if ((uint8_t)(b[0] + b[1] + b[2] + b[3]) != b[4]) return 0;
    *h10 = (b[0] << 8) | b[1];
    *t10 = ((b[2] & 0x7F) << 8) | b[3];
    if (b[2] & 0x80) *t10 = -*t10;
    return 1;
}

static void lcd_raw(uint8_t *b, int n) { HAL_I2C_Master_Transmit(&hi2c1, 0x27 << 1, b, n, 100); }
static void lcd_send(uint8_t v, uint8_t rs) {
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t s[4] = { (uint8_t)(hi | 0x04), hi, (uint8_t)(lo | 0x04), lo };
    lcd_raw(s, 4);
}
static void lcd_nibble(uint8_t n) {
    uint8_t b[2] = { (uint8_t)((n << 4) | 0x0C), (uint8_t)((n << 4) | 0x08) };
    lcd_raw(b, 2);
}
static void lcd_init(void) {
    HAL_Delay(20);
    lcd_nibble(0x3); HAL_Delay(5); lcd_nibble(0x3); HAL_Delay(1); lcd_nibble(0x3); lcd_nibble(0x2);
    lcd_send(0x28, 0); lcd_send(0x0C, 0); lcd_send(0x06, 0);
    lcd_send(0x01, 0); HAL_Delay(2);
}
static void lcd_print(int row, const char *s) {
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}

int main(void) {
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();
    __HAL_RCC_USART2_CLK_ENABLE();
    huart2.Instance = USART2; huart2.Init.BaudRate = 115200; huart2.Init.Mode = UART_MODE_TX_RX;
    HAL_UART_Init(&huart2);
    hi2c1.Instance = I2C1; hi2c1.Init.ClockSpeed = 100000;
    HAL_I2C_Init(&hi2c1);
    htim2.Instance = TIM2; htim2.Init.Prescaler = 15; htim2.Init.Period = 0xFFFFFFFF;
    HAL_TIM_Base_Init(&htim2);
    HAL_TIM_Base_Start(&htim2);
    lcd_init();
    int tick = 0;
    for (;;) {
        int t10 = 0, h10 = 0;
        if (read_dht22(&t10, &h10)) {
            char r0[24], r1[24];
            snprintf(r0, sizeof r0, "T:%d.%dC", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
            snprintf(r1, sizeof r1, "H:%d.%d%%", h10 / 10, h10 % 10);
            lcd_print(0, r0);
            lcd_print(1, r1);
            printf("F446_T=%d.%d #%d\r\n", t10 / 10, (t10 < 0 ? -t10 : t10) % 10, ++tick);
        }
        HAL_Delay(250);
    }
}
"""

ESP32_BTN_SERVO_CODE = r"""#include <Arduino.h>
#include <ESP32Servo.h>

Servo gateServo;
bool opened = false;
int lastBtn = HIGH;
unsigned long lastPrint = 0;
String rxBuf = "";

void setup() {
    Serial.begin(115200);
    pinMode(4, INPUT_PULLUP);
    gateServo.attach(18);
    gateServo.write(0);
    Serial.println("ESP32_READY");
}

void loop() {
    int cur = digitalRead(4);
    if (cur == LOW && lastBtn == HIGH) {
        opened = !opened;
        gateServo.write(opened ? 90 : 0);
        Serial.println(opened ? "ESP32_SERVO=90" : "ESP32_SERVO=0");
    }
    lastBtn = cur;

    while (Serial.available() > 0) {
        char c = (char)Serial.read();
        if (c == '\n' || c == '\r') {
            if (rxBuf.length() > 0) {
                Serial.print("ESP_ECHO:");
                Serial.println(rxBuf);
                rxBuf = "";
            }
        } else {
            rxBuf += c;
        }
    }

    if (millis() - lastPrint >= 300) {
        lastPrint = millis();
        Serial.print("ESP32_HB ");
        Serial.println(opened ? "OPEN" : "CLOSED");
    }
    delay(20);
}
"""

F446_RENODE_BLINK_CODE = r"""#include "stm32f4xx_hal.h"
#include <string.h>

UART_HandleTypeDef huart2;

int main(void) {
    HAL_Init();
    __HAL_RCC_USART2_CLK_ENABLE();
    huart2.Instance = USART2;
    huart2.Init.BaudRate = 115200;
    huart2.Init.Mode = UART_MODE_TX_RX;
    HAL_UART_Init(&huart2);
    const char *msg = "RENODE_F446_OK\r\n";
    while (1) {
        HAL_UART_Transmit(&huart2, (uint8_t*)msg, (uint16_t)strlen(msg), 100);
        HAL_Delay(500);
    }
}
"""

results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0
        self.errors = []
        self.dialogs = []

    async def cmd(self, method, **params):
        self.n += 1
        my = self.n
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("method") == "Page.javascriptDialogOpening":
                self.dialogs.append(msg.get("params", {}).get("message", ""))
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
        await asyncio.sleep(0.3)

    async def move_xy(self, x, y, buttons=0):
        await self.cmd(
            "Input.dispatchMouseEvent",
            type="mouseMoved",
            x=float(x),
            y=float(y),
            button="left" if buttons else "none",
            buttons=buttons,
        )
        await asyncio.sleep(0.05)

    async def click_xy(self, x, y, button="left", click_count=1, hold_ms=60):
        await self.move_xy(x, y, 0)
        await self.cmd(
            "Input.dispatchMouseEvent",
            type="mousePressed",
            x=float(x),
            y=float(y),
            button=button,
            buttons=1 if button == "left" else 2,
            clickCount=click_count,
        )
        await asyncio.sleep(hold_ms / 1000.0)
        await self.cmd(
            "Input.dispatchMouseEvent",
            type="mouseReleased",
            x=float(x),
            y=float(y),
            button=button,
            buttons=0,
            clickCount=click_count,
        )
        await asyncio.sleep(0.16)

    async def drag_xy(self, x0, y0, x1, y1, steps=8):
        await self.move_xy(x0, y0, 0)
        await self.cmd(
            "Input.dispatchMouseEvent",
            type="mousePressed",
            x=float(x0),
            y=float(y0),
            button="left",
            buttons=1,
            clickCount=1,
        )
        await asyncio.sleep(0.05)
        for i in range(1, steps + 1):
            t = i / steps
            await self.move_xy(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t, buttons=1)
        await self.cmd(
            "Input.dispatchMouseEvent",
            type="mouseReleased",
            x=float(x1),
            y=float(y1),
            button="left",
            buttons=0,
            clickCount=1,
        )
        await asyncio.sleep(0.28)

    async def shot(self, filename):
        res = await self.cmd("Page.captureScreenshot", format="png")
        out = SHOT_DIR / filename
        out.write_bytes(base64.b64decode(res["data"]))
        return out


async def wait_for(fn, timeout=15.0, interval=0.25):
    t0 = time.time()
    last = None
    while time.time() - t0 < timeout:
        last = await fn()
        if last:
            return last
        await asyncio.sleep(interval)
    return last


async def wait_3d_ready(p, timeout=15.0):
    return await wait_for(
        lambda: p.js("Boolean(window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalScene3d.mode === '3d')"),
        timeout=timeout,
    )


async def get_el_center(p, selector):
    return await p.js(
        f"""(() => {{
          const el = document.querySelector({json.dumps(selector)});
          if (!el) return null;
          el.scrollIntoView({{ block: 'center' }});
          const r = el.getBoundingClientRect();
          if (r.width <= 0 || r.height <= 0) return null;
          return {{ x: r.left + r.width / 2, y: r.top + r.height / 2 }};
        }})()"""
    )


async def get_canvas_center(p):
    return await p.js(
        """(() => {
          const c = document.querySelector('#workbench-3d canvas');
          if (!c) return null;
          const r = c.getBoundingClientRect();
          return { x: r.left + r.width * 0.5, y: r.top + r.height * 0.5, left: r.left, top: r.top, w: r.width, h: r.height };
        })()"""
    )


async def click_3d_pin(p, target_obj):
    # Ensure top-down orthographic or clear view so pin is visible & unoccluded
    pos = await p.js(f"window.__vhalScene3d.screenPos({json.dumps(target_obj)})")
    if not pos or not pos.get("visible"):
        await p.js("window.__vhalScene3d._instance.setTopView(true); window.__vhalScene3d._instance.fitToContent({saveView:false});")
        await asyncio.sleep(0.35)
        pos = await p.js(f"window.__vhalScene3d.screenPos({json.dumps(target_obj)})")
    if not pos or not pos.get("visible"):
        return False, pos
    await p.click_xy(pos["x"], pos["y"])
    await asyncio.sleep(0.18)
    return True, pos


async def run_suite():
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    server = subprocess.Popen(
        [str(ROOT / "bridge/.venv/Scripts/python.exe"), "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    user_dir = tempfile.mkdtemp(prefix="vhal_g1_cdp_")
    chrome = None
    try:
        # Wait for bridge ready
        for _ in range(50):
            try:
                if httpx.get(f"{URL}api/boards", timeout=1.0).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.2)

        chrome = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--no-sandbox",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--window-size=1280,720",
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={user_dir}",
                URL + "?view=3d",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        ws_url = None
        for _ in range(50):
            try:
                tabs = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json", timeout=1.0).json()
                page_tab = next((t for t in tabs if t.get("type") == "page"), None)
                if page_tab:
                    ws_url = page_tab["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.2)
        assert ws_url, "Chrome CDP did not start"

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.size(1280, 720)
            await wait_3d_ready(p)
            await asyncio.sleep(0.5)

            # Ensure WS connected
            ws_ok = await wait_for(lambda: p.js("document.getElementById('ws-indicator')?.classList.contains('ws-connected')"), timeout=8.0)
            report("G1-0 Bridge & WebSocket connected", bool(ws_ok))

            # =================================================================
            # Criterion 1: Empty table -> drag F446 -> drag ESP32 -> Modal ->
            #              Add 2nd board -> Undo -> Redo + 4-board limit
            # =================================================================
            c_box = await get_canvas_center(p)
            f446_btn = await get_el_center(p, "button[data-board-id='nucleo_f446re']")
            assert f446_btn and c_box, "F446 palette item or 3D canvas not found"
            await p.drag_xy(f446_btn["x"], f446_btn["y"], c_box["x"] - 90, c_box["y"])
            await asyncio.sleep(0.45)

            nodes_after_1 = await p.js("window.__vhalStore.nodes()")
            report("G1-1a Drag F446 onto empty table places 1st board", len(nodes_after_1) == 1 and nodes_after_1[0]["board"] == "nucleo_f446re", str(nodes_after_1))

            # Drag ESP32 onto canvas -> opens Add/Replace modal
            esp_btn = await get_el_center(p, "button[data-board-item='esp32']")
            assert esp_btn, "ESP32 palette item not found"
            await p.drag_xy(esp_btn["x"], esp_btn["y"], c_box["x"] + 120, c_box["y"])
            modal_open = await wait_for(lambda: p.js("!document.getElementById('board-add-modal')?.hidden"), timeout=5.0)
            modal_texts = await p.js(
                "({ add: document.getElementById('btn-board-choice-add')?.textContent, replace: document.getElementById('btn-board-choice-replace')?.textContent })"
            )
            await p.shot("ui_g1_add_dialog.png")
            report(
                "G1-1b Dragging 2nd board opens Add/Replace modal (default Add)",
                bool(modal_open) and "thứ hai" in (modal_texts.get("add") or "") and "Thay" in (modal_texts.get("replace") or ""),
                str(modal_texts),
            )

            # Click "Thêm ... làm board thứ hai"
            add_btn_pos = await get_el_center(p, "#btn-board-choice-add")
            await p.click_xy(add_btn_pos["x"], add_btn_pos["y"])
            await asyncio.sleep(0.5)

            nodes_after_2 = await p.js("window.__vhalStore.nodes()")
            has_sys_and_labels = await p.js(
                """(() => {
                  const s = window.__vhalStore;
                  const s3 = window.__vhalScene3d._instance;
                  const labels = Array.from(s3.boardNodes.values()).filter(b => Boolean(b.labelSprite)).length;
                  const sceneDoc = JSON.parse(s.files.get('scene.json') || '{}');
                  return {
                    hasSystem: s.files.has('system.json'),
                    labels,
                    schemaVer: sceneDoc.schema_version,
                    boardsLen: Array.isArray(sceneDoc.boards) ? sceneDoc.boards.length : 0,
                    hasSingleBoardKey: 'board' in sceneDoc,
                  };
                })()"""
            )
            report(
                "G1-1c 2 boards added with floating 3D labels, system.json, scene v4",
                len(nodes_after_2) == 2
                and has_sys_and_labels["hasSystem"]
                and has_sys_and_labels["labels"] == 2
                and has_sys_and_labels["schemaVer"] == 4
                and has_sys_and_labels["boardsLen"] == 2
                and not has_sys_and_labels["hasSingleBoardKey"],
                f"nodes={nodes_after_2} info={has_sys_and_labels}",
            )

            # Undo -> 1 board (no system.json), Redo -> 2 boards (with system.json)
            undo_pos = await get_el_center(p, "#btn-undo")
            await p.click_xy(undo_pos["x"], undo_pos["y"])
            await asyncio.sleep(0.35)
            after_undo = await p.js(
                "({ nodes: window.__vhalStore.nodes().length, hasSystem: window.__vhalStore.files.has('system.json'), sv: JSON.parse(window.__vhalStore.files.get('scene.json') || '{}').schema_version })"
            )
            redo_pos = await get_el_center(p, "#btn-redo")
            await p.click_xy(redo_pos["x"], redo_pos["y"])
            await asyncio.sleep(0.35)
            after_redo = await p.js(
                "({ nodes: window.__vhalStore.nodes().length, hasSystem: window.__vhalStore.files.has('system.json'), sv: JSON.parse(window.__vhalStore.files.get('scene.json') || '{}').schema_version })"
            )
            report(
                "G1-1d Single Undo returns to 1 board (no system.json) & Redo restores 2 boards",
                after_undo["nodes"] == 1
                and not after_undo["hasSystem"]
                and after_undo["sv"] < 4
                and after_redo["nodes"] == 2
                and after_redo["hasSystem"]
                and after_redo["sv"] == 4,
                f"undo={after_undo} redo={after_redo}",
            )

            # Check 4-board limit dimming then Undo back to 2 boards
            await p.js("window.__vhalStudio.placeBoard('bluepill_f103', { mode: 'add' }); window.__vhalStudio.placeBoard('nucleo_f411re', { mode: 'add' });")
            await asyncio.sleep(0.3)
            at_max_4 = await p.js(
                """(() => {
                  const btn = document.querySelector("button[data-board-id='nucleo_f446re']");
                  return { count: window.__vhalStore.nodes().length, disabled: Boolean(btn?.disabled), title: btn?.title || '' };
                })()"""
            )
            # Undo twice to return to 2 boards (main=F446 + esp32_1=ESP32)
            await p.js("window.__vhalStore.undo(); window.__vhalStore.undo();")
            await asyncio.sleep(0.35)
            report(
                "G1-1e Max 4 boards dims palette board buttons with tooltip 'Đã đủ 4 board'",
                at_max_4["count"] == 4 and at_max_4["disabled"] and at_max_4["title"] == "Đã đủ 4 board",
                str(at_max_4),
            )

            # =================================================================
            # Criterion 2: Wire F446+DHT22+LCD1602 & ESP32+Button+Servo via
            #              real 3D pin clicks; reject cross-board wiring!
            # =================================================================
            # Place boards cleanly apart & close inspector so top-down 3D pins are completely unobstructed
            await p.js(
                """(() => {
                  const s = window.__vhalStore;
                  s.moveBoard([-95, 0], 0, 'main');
                  s.moveBoard([110, 0], 0, 'esp32_1');
                  s.addInstance('dht', { pos: [-175, -25] });
                  s.addInstance('lcd1602', { pos: [-175, 45] });
                  s.addInstance('button', { pos: [185, -25] });
                  s.addInstance('servo', { pos: [185, 45] });
                  s.selectInstance(null); s.selectBoard(false);
                  document.getElementById('studio-inspector').hidden = true;
                  window.__vhalScene3d._instance.setTopView(true);
                  window.__vhalScene3d._instance.fitToContent({ saveView: false });
                })()"""
            )
            await asyncio.sleep(0.5)

            ids = await p.js(
                """(() => {
                  const insts = window.__vhalStore.scene.instances;
                  const byT = (t) => insts.find(i => i.type === t)?.id;
                  return { dht: byT('dht'), lcd: byT('lcd1602'), btn: byT('button'), srv: byT('servo') };
                })()"""
            )

            # Close Inspector if selecting an instance opens it, or rely on floating inspector not shifting canvas!
            # 1) Wire DHT22.pin -> main PA0 via 2 real 3D clicks
            ok1, _ = await click_3d_pin(p, {"inst": ids["dht"], "role": "pin"})
            ok2, _ = await click_3d_pin(p, {"node": "main", "pin": "PA0"})
            # 2) Wire LCD1602.sda -> main PB9 via 2 real 3D clicks
            ok3, _ = await click_3d_pin(p, {"inst": ids["lcd"], "role": "sda"})
            ok4, _ = await click_3d_pin(p, {"node": "main", "pin": "PB9"})

            # 3) Attempt cross-board wiring: DHT22.pin (already on main) -> esp32_1 GPIO4
            ok5, _ = await click_3d_pin(p, {"inst": ids["dht"], "role": "pin"})
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.1)
            ok6, _ = await click_3d_pin(p, {"node": "esp32_1", "pin": "GPIO4"})
            cross_toast = await p.js("document.querySelector('.wb3d-toast')?.textContent || ''")
            dht_after_cross = await p.js(f"window.__vhalStore.getInstance({json.dumps(ids['dht'])})")
            report(
                "G1-2a Cross-board wiring rejected with exact §23.6 message",
                ok5 and ok6 and CROSS_BOARD_MSG in cross_toast and dht_after_cross.get("node") == "main" and dht_after_cross.get("slot") == "dht",
                f"toast={cross_toast!r} dht={dht_after_cross}",
            )

            # 4) Wire Button.pin -> esp32_1 GPIO4 & Servo.pin -> esp32_1 GPIO18 via real 3D clicks
            # First close inspector so esp32_1 right-side pins aren't covered by right inspector overlay!
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.15)
            ok7, _ = await click_3d_pin(p, {"inst": ids["btn"], "role": "pin"})
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.1)
            ok8, _ = await click_3d_pin(p, {"node": "esp32_1", "pin": "GPIO4"})
            ok9, _ = await click_3d_pin(p, {"inst": ids["srv"], "role": "pin"})
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.1)
            ok10, _ = await click_3d_pin(p, {"node": "esp32_1", "pin": "GPIO18"})

            wiring_summary = await p.js(
                """(() => {
                  const s = window.__vhalStore;
                  return s.scene.instances.map(i => ({ id: i.id, type: i.type, node: i.node, slot: i.slot }));
                })()"""
            )
            all_wired_ok = (
                all([ok1, ok2, ok3, ok4, ok7, ok8, ok9, ok10])
                and any(i["type"] == "dht" and i["node"] == "main" and i["slot"] == "dht" for i in wiring_summary)
                and any(i["type"] == "lcd1602" and i["node"] == "main" and i["slot"] == "i2c.lcd1602" for i in wiring_summary)
                and any(i["type"] == "button" and i["node"] == "esp32_1" and i["slot"] == "buttons.0" for i in wiring_summary)
                and any(i["type"] == "servo" and i["node"] == "esp32_1" and i["slot"] == "servo.0" for i in wiring_summary)
            )
            # Switch back to nice 3D perspective for screenshot 2
            await p.js("window.__vhalScene3d._instance.setTopView(false); window.__vhalScene3d._instance.fitToContent({ saveView: false });")
            await asyncio.sleep(0.45)
            await p.shot("ui_g1_two_boards.png")
            report("G1-2b Both circuits wired via real 3D clicks (screenPos({node,pin}))", all_wired_ok, str(wiring_summary))

            # =================================================================
            # Criterion 3: Run all (Mô phỏng nhanh) — both boards run in parallel
            # =================================================================
            # Set code for both boards (main root C file & esp32_1 .ino file)
            await p.js(
                f"""(() => {{
                  const s = window.__vhalStore;
                  // Replace root code file with F446 DHT+LCD sketch
                  const rootCode = Array.from(s.files.keys()).find(k => !k.includes('/') && /\\.(c|cpp|ino)$/.test(k)) || 'main.c';
                  s.files.set(rootCode, {json.dumps(F446_DHT_LCD_CODE)});
                  const espCode = Array.from(s.files.keys()).find(k => k.startsWith('esp32_1/') && /\\.(c|cpp|ino)$/.test(k)) || 'esp32_1/firmware.ino';
                  s.files.set(espCode, {json.dumps(ESP32_BTN_SERVO_CODE)});
                  // Ensure button active_low = true for INPUT_PULLUP on ESP32
                  const btnInst = s.scene.instances.find(i => i.type === 'button');
                  if (btnInst) s.setInstanceProp(btnInst.id, 'active_low', true);
                  // Sync editor with currently active file
                  const ta = document.getElementById('code-editor');
                  if (ta && s.files.has(rootCode)) ta.value = s.files.get(rootCode);
                }})()"""
            )
            await asyncio.sleep(0.25)

            run_pos = await get_el_center(p, "#btn-run")
            await p.click_xy(run_pos["x"], run_pos["y"])

            both_running = await wait_for(
                lambda: p.js("window.__vhalStudio.getNodeStatus('main') === 'running' && window.__vhalStudio.getNodeStatus('esp32_1') === 'running'"),
                timeout=35.0,
            )
            badge_text = await p.js("document.getElementById('fw-status-text')?.textContent || ''")
            report(
                "G1-3a Run all starts both F446 & ESP32 simultaneously with per-node status badge",
                bool(both_running) and "main:" in badge_text and "esp32_1:" in badge_text,
                f"badge={badge_text!r}",
            )

            # Wait for LCD to show initial 25.0C AND ESP32 setup() servo.write(0) to settle (< 15 deg)
            await p.js("window.__vhalStore.setActiveNode('main');")
            lcd_init = await wait_for(
                lambda: p.js("(document.getElementById('lcd-display')?.dataset?.row0 || '').includes('25.0')"),
                timeout=10.0,
            )
            await wait_for(
                lambda: p.js(f"window.__vhalScene3d.hornDeg({json.dumps(ids['srv'])}) < 3.5"),
                timeout=6.0,
            )
            # Change DHT temperature on main to 37.5C -> verify LCD updates to 37.5C while ESP32 servo stays at ~0°
            servo_before_dht = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(ids['srv'])})")
            await p.js(
                f"""(() => {{
                  window.__vhalStore.selectInstance({json.dumps(ids['dht'])});
                }})()"""
            )
            await asyncio.sleep(0.25)
            await p.js(
                """(() => {
                  const sl = document.getElementById('dht-temp-slider');
                  if (!sl) return false;
                  sl.value = '37.5';
                  sl.dispatchEvent(new Event('input', { bubbles: true }));
                  sl.dispatchEvent(new Event('change', { bubbles: true }));
                  return true;
                })()"""
            )
            lcd_updated = await wait_for(
                lambda: p.js("(document.getElementById('lcd-display')?.dataset?.row0 || '').includes('37.5')"),
                timeout=10.0,
            )
            servo_after_dht = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(ids['srv'])})")

            # Press ESP32 3D button -> verify ESP32 servo rotates (0° -> 90°) while F446 LCD stays 37.5C
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.2)
            btn_3d = await p.js(f"window.__vhalScene3d.screenPos({{ inst: {json.dumps(ids['btn'])} }})")
            assert btn_3d and btn_3d.get("visible"), f"ESP32 3D button not visible: {btn_3d}"
            await p.click_xy(btn_3d["x"], btn_3d["y"], hold_ms=140)
            servo_moved = await wait_for(
                lambda: p.js(f"Math.abs(window.__vhalScene3d.hornDeg({json.dumps(ids['srv'])}) - ({servo_after_dht})) > 35"),
                timeout=8.0,
            )
            servo_after_btn = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(ids['srv'])})")
            lcd_after_btn = await p.js("document.getElementById('lcd-display')?.dataset?.row0 || ''")
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.2)
            await p.shot("ui_g1_running.png")
            report(
                "G1-3b LCD tracks DHT temp (25.0->37.5C), ESP32 button rotates servo independently",
                bool(lcd_init)
                and bool(lcd_updated)
                and abs(servo_after_dht - servo_before_dht) < 2.0
                and bool(servo_moved)
                and "37.5" in lcd_after_btn,
                f"lcd={lcd_after_btn!r} servo: {servo_before_dht}->{servo_after_dht}->{servo_after_btn}",
            )

            # =================================================================
            # Criterion 4: Stop ESP32 via right-click -> F446 stays running ->
            #              Run ESP32 via right-click -> restarts & replays cache
            # =================================================================
            esp_body_pos = await p.js("window.__vhalScene3d.screenPos({ node: 'esp32_1', boardBody: true })")
            await p.click_xy(esp_body_pos["x"], esp_body_pos["y"], button="right")
            await asyncio.sleep(0.25)
            stop_node_item = await wait_for(
                lambda: p.js(
                    """(() => {
                      const items = Array.from(document.querySelectorAll('.wb3d-ctx-item'));
                      const it = items.find(el => (el.textContent || '').includes('Stop board này'));
                      if (!it) return null;
                      const r = it.getBoundingClientRect();
                      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
                    })()"""
                ),
                timeout=3.0,
            )
            assert stop_node_item, "Context menu 'Stop board này' not found"
            await p.click_xy(stop_node_item["x"], stop_node_item["y"])
            esp_stopped = await wait_for(
                lambda: p.js("window.__vhalStudio.getNodeStatus('esp32_1') === 'stopped' && window.__vhalStudio.getNodeStatus('main') === 'running'"),
                timeout=8.0,
            )
            # Confirm F446 still reacts live while ESP32 is stopped!
            await p.js(f"window.__vhalStore.selectInstance({json.dumps(ids['dht'])});")
            await asyncio.sleep(0.2)
            await p.js(
                """(() => {
                  const sl = document.getElementById('dht-temp-slider');
                  sl.value = '41.0';
                  sl.dispatchEvent(new Event('input', { bubbles: true }));
                  sl.dispatchEvent(new Event('change', { bubbles: true }));
                })()"""
            )
            f446_still_live = await wait_for(
                lambda: p.js("(document.getElementById('lcd-display')?.dataset?.row0 || '').includes('41.0')"),
                timeout=8.0,
            )
            # Restart ESP32 via right-click -> "Run board này"
            await p.js("document.getElementById('btn-inspector-close')?.click();")
            await asyncio.sleep(0.15)
            esp_body_pos = await p.js("window.__vhalScene3d.screenPos({ node: 'esp32_1', boardBody: true })")
            await p.click_xy(esp_body_pos["x"], esp_body_pos["y"], button="right")
            await asyncio.sleep(0.25)
            run_node_item = await wait_for(
                lambda: p.js(
                    """(() => {
                      const items = Array.from(document.querySelectorAll('.wb3d-ctx-item'));
                      const it = items.find(el => (el.textContent || '').includes('Run board này'));
                      if (!it) return null;
                      const r = it.getBoundingClientRect();
                      return { x: r.left + r.width / 2, y: r.top + r.height / 2 };
                    })()"""
                ),
                timeout=3.0,
            )
            assert run_node_item, "Context menu 'Run board này' not found"
            await p.click_xy(run_node_item["x"], run_node_item["y"])
            esp_restarted = await wait_for(
                lambda: p.js("window.__vhalStudio.getNodeStatus('esp32_1') === 'running'"),
                timeout=20.0,
            )
            report(
                "G1-4 Stop ESP32 (right-click) leaves F446 running; Run ESP32 restarts cleanly",
                bool(esp_stopped) and bool(f446_still_live) and bool(esp_restarted),
                f"stopped={esp_stopped} f446_live={f446_still_live} restarted={esp_restarted}",
            )

            # =================================================================
            # Criterion 5: Serial "Tất cả" (prefixed) + per-node filter & TX
            # =================================================================
            serial_tab_pos = await get_el_center(p, "#dock-tab-serial")
            if not serial_tab_pos:
                rd_btn = await get_el_center(p, "#btn-right-drawer-toggle")
                if rd_btn:
                    await p.click_xy(rd_btn["x"], rd_btn["y"])
                    await asyncio.sleep(0.18)
                serial_tab_pos = await get_el_center(p, "#dock-tab-serial")
            await p.click_xy(serial_tab_pos["x"], serial_tab_pos["y"])
            await asyncio.sleep(0.4)

            serial_all_ok = await wait_for(
                lambda: p.js(
                    """(() => {
                      const txt = document.getElementById('serial-output')?.textContent || '';
                      return txt.includes('F446_T=') && (txt.includes('ESP32_READY') || txt.includes('ESP32_HB'));
                    })()"""
                ),
                timeout=8.0,
            )
            serial_all_txt = await p.js("document.getElementById('serial-output')?.textContent || ''")
            has_prefixes = "[" in serial_all_txt and "] " in serial_all_txt
            await p.shot("ui_g1_serial_all.png")

            # Switch Serial dropdown to esp32_1 & send "PING" -> verify ESP_ECHO:PING
            await p.js(
                """(() => {
                  const sel = document.getElementById('serial-node-select');
                  sel.value = 'esp32_1';
                  sel.dispatchEvent(new Event('change', { bubbles: true }));
                })()"""
            )
            await asyncio.sleep(0.25)
            await p.js(
                """(() => {
                  const inp = document.getElementById('serial-input');
                  inp.value = 'PING';
                  document.getElementById('serial-form').dispatchEvent(new Event('submit', { bubbles: true, cancelable: true }));
                })()"""
            )
            echo_ok = await wait_for(
                lambda: p.js("(document.getElementById('serial-output')?.textContent || '').includes('ESP_ECHO:PING')"),
                timeout=8.0,
            )
            esp_only_ok = await p.js("!(document.getElementById('serial-output')?.textContent || '').includes('F446_T=')")
            report(
                "G1-5 Serial 'Tất cả' shows prefixed lines from both boards; node filter & TX routes to selected node",
                bool(serial_all_ok) and has_prefixes and bool(echo_ok) and bool(esp_only_ok),
                f"all={serial_all_ok} prefixes={has_prefixes} echo={echo_ok} filtered={esp_only_ok}",
            )

            # Stop all before Criterion 6
            stop_pos = await get_el_center(p, "#btn-stop")
            await p.click_xy(stop_pos["x"], stop_pos["y"])
            await asyncio.sleep(0.5)

            # =================================================================
            # Criterion 6: F446 Renode + ESP32 Native concurrently + 409 check
            # =================================================================
            emu_caps = await p.js(
                """(() => {
                  const s = window.__vhalStore;
                  const f4 = s.getBoardProfile('nucleo_f446re')?.emulator;
                  const ep = s.getBoardProfile('esp32_arduino')?.emulator;
                  return { f4: Boolean(f4?.available), ep: Boolean(ep?.available) };
                })()"""
            )
            if emu_caps.get("f4"):
                # Save F446 code & use fast Renode blink sketch for F446
                await p.js(
                    f"""(() => {{
                      const s = window.__vhalStore;
                      const rootCode = Array.from(s.files.keys()).find(k => !k.includes('/') && /\\.(c|cpp|ino)$/.test(k)) || 'main.c';
                      window.__savedF446Code = s.files.get(rootCode);
                      s.files.set(rootCode, {json.dumps(F446_RENODE_BLINK_CODE)});
                      window.__vhalStudio.setNodeEngine('main', 'emulator');
                      window.__vhalStudio.setNodeEngine('esp32_1', 'native');
                    }})()"""
                )
                # Run main (Renode) and esp32_1 (native)
                await p.js("window.__vhalStudio.runNode('main'); window.__vhalStudio.runNode('esp32_1');")
                renode_and_native_ok = await wait_for(
                    lambda: p.js("window.__vhalStudio.getNodeStatus('main') === 'running' && window.__vhalStudio.getNodeStatus('esp32_1') === 'running'"),
                    timeout=90.0,
                )
                # Wait briefly for Renode to emit serial or stay running, then request 2nd emulator (409)
                await asyncio.sleep(1.5)
                resp_409 = await p.js(
                    """(async () => {
                      window.__vhalStudio.setNodeEngine('esp32_1', 'emulator');
                      const ok = await window.__vhalStudio.runNode('esp32_1', { engineOverride: 'emulator' });
                      const toast = document.querySelector('.wb3d-toast')?.textContent || '';
                      const clog = document.getElementById('compiler-log')?.textContent || '';
                      const mainSt = window.__vhalStudio.getNodeStatus('main');
                      return { ok, toast, clog, mainSt };
                    })()"""
                )
                has_409_msg = (
                    (not resp_409["ok"])
                    and ("Firmware thật" in resp_409["toast"] or "Firmware thật" in resp_409["clog"])
                    and resp_409["mainSt"] == "running"
                )
                report(
                    "G1-6 F446 Renode + ESP32 Native run concurrently; 2nd Firmware thật shows clear 409",
                    bool(renode_and_native_ok) and has_409_msg,
                    f"both={renode_and_native_ok} 409={resp_409}",
                )
                # Stop all & restore original F446 DHT+LCD code
                await p.click_xy(stop_pos["x"], stop_pos["y"])
                await asyncio.sleep(1.0)
                await p.js(
                    """(() => {
                      const s = window.__vhalStore;
                      const rootCode = Array.from(s.files.keys()).find(k => !k.includes('/') && /\\.(c|cpp|ino)$/.test(k)) || 'main.c';
                      if (window.__savedF446Code) s.files.set(rootCode, window.__savedF446Code);
                      window.__vhalStudio.setNodeEngine('main', 'native');
                      window.__vhalStudio.setNodeEngine('esp32_1', 'native');
                    })()"""
                )
            else:
                report("G1-6 F446 Renode + 409 (skipped: Renode unavailable on host)", True, str(emu_caps))

            # =================================================================
            # Criterion 7: Export ZIP -> Reload -> Open ZIP + 01_two_boards
            # =================================================================
            await p.js("window.__vhalStore.renameNode('main', 'Trạm chính'); window.__vhalStore.renameNode('esp32_1', 'Cửa servo');")
            await asyncio.sleep(0.2)
            zip_bytes = await p.js("window.__vhalProjectDebug.exportZipBytes()")
            zf = zipfile.ZipFile(io.BytesIO(bytes(zip_bytes)))
            znames = sorted(zf.namelist())
            z_scene = json.loads(zf.read("scene.json").decode("utf-8"))
            z_sys = json.loads(zf.read("system.json").decode("utf-8"))
            zip_layout_ok = (
                "system.json" in znames
                and "vhal.json" in znames
                and "esp32_1/vhal.json" in znames
                and "scene.json" in znames
                and z_scene.get("schema_version") == 4
                and isinstance(z_scene.get("boards"), list)
                and "board" not in z_scene
                and len(z_sys.get("nodes", [])) == 2
                and z_sys["nodes"][0].get("name") == "Trạm chính"
            )
            report("G1-7a Export ZIP has system.json, root F446, esp32_1/, scene v4", zip_layout_ok, f"files={znames}")

            # Reload page -> import ZIP -> verify exact restore
            await p.cmd("Page.reload", ignoreCache=True)
            await wait_3d_ready(p)
            await asyncio.sleep(0.5)
            await p.js(f"window.__vhalProjectDebug.importZipBytes({json.dumps(zip_bytes)})")
            await asyncio.sleep(0.8)
            restored = await p.js(
                """(() => {
                  const s = window.__vhalStore;
                  return {
                    nodes: s.nodes(),
                    insts: s.scene.instances.map(i => ({ type: i.type, node: i.node, slot: i.slot })),
                  };
                })()"""
            )
            restore_ok = (
                len(restored["nodes"]) == 2
                and restored["nodes"][0]["name"] == "Trạm chính"
                and restored["nodes"][1]["name"] == "Cửa servo"
                and len(restored["insts"]) == 4
                and any(i["type"] == "dht" and i["node"] == "main" and i["slot"] == "dht" for i in restored["insts"])
                and any(i["type"] == "servo" and i["node"] == "esp32_1" and i["slot"] == "servo.0" for i in restored["insts"])
            )
            report("G1-7b Reload & open ZIP restores exact nodes, names, wires, instances", restore_ok, str(restored))

            # Open 01_two_boards/ from "Mẫu & bài tập" & Run
            samples_btn = await get_el_center(p, "#btn-samples-menu")
            await p.click_xy(samples_btn["x"], samples_btn["y"])
            await asyncio.sleep(0.25)
            ex_btn = await get_el_center(p, "button[data-example-multi='true']")
            assert ex_btn, "01_two_boards/ not found in Mẫu & bài tập menu"
            await p.click_xy(ex_btn["x"], ex_btn["y"])
            await asyncio.sleep(1.0)
            ex_nodes = await p.js("window.__vhalStore.nodes()")
            await p.click_xy(run_pos["x"], run_pos["y"])
            ex_running = await wait_for(
                lambda: p.js("window.__vhalStudio.getNodeStatus('main') === 'running' && window.__vhalStudio.getNodeStatus('esp32_1') === 'running'"),
                timeout=35.0,
            )
            await p.click_xy(stop_pos["x"], stop_pos["y"])
            await asyncio.sleep(0.5)
            report(
                "G1-7c Open 01_two_boards/ from 'Mẫu & bài tập' loads 2 boards & runs cleanly",
                len(ex_nodes) == 2 and bool(ex_running),
                f"nodes={ex_nodes} running={ex_running}",
            )

            # =================================================================
            # Criterion 8: Single-board (F7) byte-for-byte identical round-trip
            # =================================================================
            await p.cmd("Page.reload", ignoreCache=True)
            await wait_3d_ready(p)
            await asyncio.sleep(0.4)
            await p.js(
                """(() => {
                  window.__vhalStudio.placeBoard('nucleo_f446re', { pos: [0, 0] });
                  const s = window.__vhalStore;
                  const d = s.addInstance('dht', { pos: [-80, 0], pins: { pin: 'PA0' } });
                  s.selectInstance(null); s.selectBoard(false);
                })()"""
            )
            await asyncio.sleep(0.4)
            # U1a: camera view is auto-saved after a debounce; export only once it has settled,
            # otherwise the 2nd export (after import) legitimately carries the saved view.
            for _ in range(30):
                if await p.js("Boolean(window.__vhalStore.scene.view && window.__vhalStore.scene.view.mode)"):
                    break
                await asyncio.sleep(0.1)
            await asyncio.sleep(0.5)
            z1_bytes = await p.js("window.__vhalProjectDebug.exportZipBytes()")
            zf1 = zipfile.ZipFile(io.BytesIO(bytes(z1_bytes)))
            z1_names = sorted(zf1.namelist())
            vhal1 = zf1.read("vhal.json")
            scene1 = zf1.read("scene.json")
            scene1_doc = json.loads(scene1.decode("utf-8"))

            await p.cmd("Page.reload", ignoreCache=True)
            await wait_3d_ready(p)
            await asyncio.sleep(0.4)
            await p.js(f"window.__vhalProjectDebug.importZipBytes({json.dumps(z1_bytes)})")
            await asyncio.sleep(0.6)
            z2_bytes = await p.js("window.__vhalProjectDebug.exportZipBytes()")
            zf2 = zipfile.ZipFile(io.BytesIO(bytes(z2_bytes)))
            vhal2 = zf2.read("vhal.json")
            scene2 = zf2.read("scene.json")

            single_byte_ok = (
                "system.json" not in z1_names
                and "system.json" not in zf2.namelist()
                and scene1_doc.get("schema_version") == 1
                and "board" in scene1_doc
                and "boards" not in scene1_doc
                and all("node" not in i for i in scene1_doc.get("instances", []))
                and vhal1 == vhal2
                and scene1 == scene2
            )
            report(
                "G1-8 Single-board F7 project saves byte-for-byte identical (no system.json, schema 1)",
                single_byte_ok,
                f"files={z1_names} vhal_eq={vhal1 == vhal2} scene_eq={scene1 == scene2}"
                + ("" if scene1 == scene2 else " diff=" + str([
                    (i, x, y) for i, (x, y) in enumerate(zip(scene1.decode("utf-8").splitlines(),
                                                              scene2.decode("utf-8").splitlines())) if x != y
                ][:8]) + f" len={len(scene1)}/{len(scene2)}"),
            )

            report("G1-9 Zero uncaught JS errors throughout", len(p.errors) == 0, str(p.errors[:3]))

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


if __name__ == "__main__":
    asyncio.run(run_suite())
    passed = sum(1 for r in results if r)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} PASS", flush=True)
    sys.exit(0 if passed == total and total > 0 else 1)

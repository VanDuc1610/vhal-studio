"""Phase F7 (Giao diện bàn trống — Studio một màn hình) automated verification suite
via real bridge.server:app + Chrome CDP (SwiftShader) with real mouse events.

Covers PROJECT_SPEC §22 (22.1–22.6) & coordination/BRIEF_F7_GEMINI.md:
  1. Empty-table startup & single-screen non-scrolling layout (1280x720 + 420px zero overflow):
     - No board, no example, no lab open; #dock-tab-labs hidden
     - Empty-table hint visible, Run disabled with tooltip
     - Captures ui_f7_empty.png
  2. Left grouped palette matching /api/parts categories, search ("lcd"), and max-count dimming.
  3. Real mouse drag-and-drop (Input.dispatchMouseEvent) from palette onto 3D canvas:
     - Mid-drag ghost visible (captures ui_f7_dragging.png)
     - Escape cancels drag without adding
     - Drop outside canvas cancels without adding
     - Drop board places board, hides hint, enables Run
     - Drop DHT onto foam panel attaches to surface
     - Click adds LCD 1602 & Button without overlap
  4. Right-click context menu on DHT (captures ui_f7_context_menu.png) -> "Cấu hình" -> change to DHT22;
     3D pin click-wiring; double-click board -> Code tab; paste STM32 HAL DHT22 + LCD1602 sketch -> Run ->
     LCD displays temp -> move DHT slider inside Right Inspector -> LCD updates live!
     Captures ui_f7_running.png.
  5. Single simulated board replacement (F446 -> ESP32 DevKitC confirm dialog, keeps parts, marks invalid
     pins red) + ESP32 Arduino <-> ESP-IDF switch in Inspector.
  6. Save -> Reload page (opens empty table!) -> Mở -> Mở gần đây restores exact scene, wires, code.
  7. Mẫu & bài tập menu -> open 09_conveyor (full 5-part scene renders & runs) + open a lab (reveals Bài tập tab).
  8. Zero uncaught JS errors throughout.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_f7_studio.py . [screenshot_dir]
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
PORT, CDP_PORT = 8799, 9369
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
        await asyncio.sleep(0.14)

    async def dblclick_xy(self, x, y):
        await self.click_xy(x, y, button="left", click_count=1, hold_ms=30)
        await self.click_xy(x, y, button="left", click_count=2, hold_ms=30)
        await asyncio.sleep(0.2)

    async def drag_xy(self, x0, y0, x1, y1, steps=12, release=True):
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
        await asyncio.sleep(0.12)
        if release:
            await self.cmd(
                "Input.dispatchMouseEvent",
                type="mouseReleased",
                x=float(x1),
                y=float(y1),
                button="left",
                buttons=0,
                clickCount=1,
            )
            await asyncio.sleep(0.22)

    async def key(self, key_name, code_name=None, key_code=0):
        await self.cmd(
            "Input.dispatchKeyEvent",
            type="keyDown",
            key=key_name,
            code=code_name or key_name,
            windowsVirtualKeyCode=key_code,
        )
        await asyncio.sleep(0.05)
        await self.cmd(
            "Input.dispatchKeyEvent",
            type="keyUp",
            key=key_name,
            code=code_name or key_name,
            windowsVirtualKeyCode=key_code,
        )
        await asyncio.sleep(0.12)

    async def capture_png(self, out_path, hide_tooltip=True):
        await self.js(f"""(async () => {{
            const sc = window.__vhalScene3d?._instance;
            if (sc) {{
                if ({'true' if hide_tooltip else 'false'} && sc.tooltipEl) sc.tooltipEl.hidden = true;
                sc.requestRender();
            }}
            await new Promise(r => setTimeout(r, 220));
        }})()""")
        shot = await self.cmd("Page.captureScreenshot", format="png")
        out_path.write_bytes(base64.b64decode(shot["data"]))
        return out_path.stat().st_size


DHT_LCD_SKETCH = r"""#include <stdio.h>
#include <string.h>
#include "stm32f4xx_hal.h"

static I2C_HandleTypeDef hi2c1;
static TIM_HandleTypeDef htim2;

static int wait_level(GPIO_TypeDef *port, uint16_t pin, GPIO_PinState level, uint16_t timeout_us) {
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    while (HAL_GPIO_ReadPin(port, pin) != level) {
        if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
    }
    return (int)__HAL_TIM_GET_COUNTER(&htim2);
}

static void lcd_send(uint8_t v, uint8_t rs) {
    uint8_t hi = (v & 0xF0) | 0x08 | rs;
    uint8_t lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t seq[4] = { (uint8_t)(hi | 0x04), hi, (uint8_t)(lo | 0x04), lo };
    HAL_I2C_Master_Transmit(&hi2c1, (uint16_t)(0x27 << 1), seq, 4, 100);
}
static void lcd_cmd(uint8_t c)  { lcd_send(c, 0); }
static void lcd_data(uint8_t d) { lcd_send(d, 1); }
static void lcd_nibble(uint8_t n) {
    uint8_t b[2] = { (uint8_t)((n << 4) | 0x08 | 0x04), (uint8_t)((n << 4) | 0x08) };
    HAL_I2C_Master_Transmit(&hi2c1, (uint16_t)(0x27 << 1), b, 2, 100);
}
static void lcd_init(void) {
    HAL_Delay(20);
    lcd_nibble(0x3); HAL_Delay(5);
    lcd_nibble(0x3); HAL_Delay(1);
    lcd_nibble(0x3); HAL_Delay(1);
    lcd_nibble(0x2);
    lcd_cmd(0x28);
    lcd_cmd(0x0C);
    lcd_cmd(0x06);
    lcd_cmd(0x01);
    HAL_Delay(2);
}
static void lcd_print(uint8_t row, const char *s) {
    lcd_cmd(row == 0 ? 0x80 : 0xC0);
    for (int i = 0; i < 16; i++) lcd_data(s[i] ? (uint8_t)s[i] : ' ');
}

static int read_dht22(GPIO_TypeDef *port, uint16_t pin, int *temp10, int *hum10) {
    GPIO_InitTypeDef g = {0};
    g.Pin = pin; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_PULLUP; HAL_GPIO_Init(port, &g);
    HAL_GPIO_WritePin(port, pin, GPIO_PIN_RESET);
    HAL_Delay(2);
    HAL_GPIO_WritePin(port, pin, GPIO_PIN_SET);
    g.Mode = GPIO_MODE_INPUT; HAL_GPIO_Init(port, &g);

    if (wait_level(port, pin, GPIO_PIN_RESET, 100) < 0) return 0;
    if (wait_level(port, pin, GPIO_PIN_SET, 100) < 0) return 0;
    if (wait_level(port, pin, GPIO_PIN_RESET, 100) < 0) return 0;

    uint8_t b[5] = {0};
    for (int i = 0; i < 40; i++) {
        if (wait_level(port, pin, GPIO_PIN_SET, 80) < 0) return 0;
        int high = wait_level(port, pin, GPIO_PIN_RESET, 100);
        if (high < 0) return 0;
        b[i / 8] = (uint8_t)((b[i / 8] << 1) | (high > 40 ? 1 : 0));
    }
    if (((uint8_t)(b[0] + b[1] + b[2] + b[3])) != b[4]) return 0;
    *hum10 = (b[0] << 8) | b[1];
    int rawT = ((b[2] & 0x7F) << 8) | b[3];
    if (b[2] & 0x80) rawT = -rawT;
    *temp10 = rawT;
    return 1;
}

int main(void) {
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE();
    __HAL_RCC_GPIOB_CLK_ENABLE();
    __HAL_RCC_I2C1_CLK_ENABLE();
    __HAL_RCC_TIM2_CLK_ENABLE();

    hi2c1.Instance = I2C1;
    hi2c1.Init.ClockSpeed = 100000;
    HAL_I2C_Init(&hi2c1);

    htim2.Instance = TIM2;
    htim2.Init.Prescaler = 15;
    htim2.Init.CounterMode = TIM_COUNTERMODE_UP;
    htim2.Init.Period = 0xFFFFFFFF;
    HAL_TIM_Base_Init(&htim2);
    HAL_TIM_Base_Start(&htim2);

    lcd_init();

    for (;;) {
        int t10 = 0, h10 = 0;
        if (read_dht22(GPIOA, GPIO_PIN_0, &t10, &h10)) {
            char l1[24], l2[24];
            snprintf(l1, sizeof(l1), "TEMP: %d.%d C", t10 / 10, (t10 < 0 ? -t10 : t10) % 10);
            snprintf(l2, sizeof(l2), "HUM : %d.%d %%", h10 / 10, h10 % 10);
            lcd_print(0, l1);
            lcd_print(1, l2);
        }
        HAL_Delay(200);
    }
}
"""


async def run():
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    prof = tempfile.mkdtemp(prefix="vhal_f7_")
    chrome = None
    try:
        for _ in range(80):
            try:
                r = httpx.get(f"{URL}api/parts", timeout=1.0)
                if r.status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.15)
        else:
            raise RuntimeError("bridge server did not start")

        parts_api = httpx.get(f"{URL}api/parts", timeout=5.0).json()
        print(f"INFO: /api/parts version={parts_api.get('version')}, count={len(parts_api.get('parts', []))}, categories={list((parts_api.get('categories') or {}).keys())}", flush=True)

        chrome = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={prof}",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                "--no-first-run",
                "--no-default-browser-check",
                "about:blank",
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

        ws_url = None
        for _ in range(80):
            try:
                tabs = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json/list", timeout=1.0).json()
                ws_url = next((t["webSocketDebuggerUrl"] for t in tabs if t.get("type") == "page"), None)
                if ws_url:
                    break
            except Exception:
                pass
            time.sleep(0.15)
        if not ws_url:
            raise RuntimeError("Chrome CDP did not start")

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.size(1280, 720)
            await p.cmd("Page.navigate", url=URL + "?view=3d")

            # Wait for Studio boot & 3D empty table ready (including /api/boards + /api/parts + WS)
            ready = await p.js("""(async () => {
                const t0 = performance.now();
                while (performance.now() - t0 < 15000) {
                    const sc = window.__vhalScene3d;
                    const hasF446 = Boolean(document.querySelector('#part-library [data-board-id="nucleo_f446re"]'));
                    const lib = document.querySelectorAll('#part-library .palette-group').length;
                    const wsOk = document.getElementById('ws-indicator')?.classList.contains('ws-connected');
                    if (sc?.ready && hasF446 && lib >= 8 && (wsOk || performance.now() - t0 > 3000)) return true;
                    await new Promise(r => setTimeout(r, 100));
                }
                return false;
            })()""")
            report("T0: Studio booted & 3D empty table ready", bool(ready))

            # --- 1. Empty-table startup + single-screen layout + 420px overflow check ---
            init_state = await p.js("""(() => {
                const hint = document.getElementById('empty-table-hint');
                const runBtn = document.getElementById('btn-run');
                const labsTab = document.getElementById('dock-tab-labs');
                const dock = document.getElementById('studio-dock');
                const docEl = document.documentElement;
                return {
                    isEmpty: window.__vhalStudio?.isEmptyTable?.(),
                    boardId: window.__vhalStudio?.getActiveBoardId?.(),
                    hintVisible: Boolean(hint && !hint.hidden && hint.offsetHeight > 0),
                    hintText: hint ? hint.textContent.trim() : '',
                    runDisabled: Boolean(runBtn?.disabled),
                    runTitle: runBtn?.title || '',
                    labsTabHidden: Boolean(labsTab?.hidden),
                    dockCollapsed: Boolean(dock?.classList.contains('is-collapsed')),
                    instCount: window.__vhalStore?.scene?.instances?.length ?? -1,
                    objCount: window.__vhalStore?.getObjects?.()?.length ?? -1,
                    scrollH: docEl.scrollHeight,
                    clientH: docEl.clientHeight,
                    scrollW: docEl.scrollWidth,
                    clientW: docEl.clientWidth,
                };
            })()""")
            report(
                "T1a: Empty-table startup (no board, hint visible, Run disabled with tooltip, labs hidden, single-screen)",
                init_state["isEmpty"]
                and init_state["hintVisible"]
                and "Kéo một board từ bảng bên trái vào bàn để bắt đầu" in init_state["hintText"]
                and init_state["runDisabled"]
                and "Kéo một board từ bảng bên trái vào bàn để bắt đầu" in init_state["runTitle"]
                and init_state["labsTabHidden"]
                and init_state["dockCollapsed"]
                and init_state["instCount"] == 0
                and init_state["scrollH"] <= init_state["clientH"] + 2
                and init_state["scrollW"] <= init_state["clientW"] + 2,
                json.dumps(init_state, ensure_ascii=False),
            )
            sz_empty = await p.capture_png(SHOT_DIR / "ui_f7_empty.png")
            report("T1b: Captured ui_f7_empty.png", sz_empty > 5000, f"{sz_empty} bytes")

            # Check 420px narrow viewport overflow
            await p.size(420, 800)
            narrow_ok = await p.js("document.documentElement.scrollWidth <= window.innerWidth + 2")
            report("T1c: Narrow 420px viewport has zero horizontal overflow", bool(narrow_ok))
            await p.size(1280, 720)

            # --- 2. Palette groups, search ("lcd"), and max-count dimming ---
            pal_info = await p.js("""(() => {
                const groups = Array.from(document.querySelectorAll('#part-library .palette-group')).map(g => ({
                    key: g.dataset.paletteGroup,
                    title: g.querySelector('.palette-group-title')?.textContent?.trim() || '',
                }));
                const espButtons = Array.from(document.querySelectorAll('#part-library [data-board-id^="esp32"]'));
                return {
                    groups,
                    espCount: espButtons.length,
                    espItems: espButtons.map(b => b.dataset.boardItem || ''),
                    espText: espButtons[0]?.textContent?.trim() || '',
                };
            })()""")
            group_keys = [g["key"] for g in pal_info["groups"]]
            # U1b (§30.3) orders "Tất cả" as: Board · Cảm nhận (sensor) · Nhập liệu (input) · Hiển thị · Điều khiển · Giao tiếp & thời gian · Vật liệu · Chỉ hình
            # M2 (§37.5): 3 ESP32 chip entries (esp32, esp32s3, esp32c3), each merging Arduino/IDF into one item
            expected_order = ["mcu", "sensor", "input", "display", "actuator", "module", "materials", "visual"]
            expected_esp_items = ["esp32", "esp32s3", "esp32c3"]
            report(
                "T2a: Palette groups match §30.3 order & 3 ESP32 chip entries (Arduino/IDF merged)",
                group_keys == expected_order
                and pal_info["espCount"] == 3
                and pal_info["espItems"] == expected_esp_items
                and "ESP32 DevKitC" in pal_info["espText"],
                f"keys={group_keys}, espCount={pal_info['espCount']}, espItems={pal_info['espItems']}",
            )

            search_res = await p.js("""(async () => {
                const inp = document.getElementById('palette-search');
                inp.value = 'lcd';
                inp.dispatchEvent(new Event('input'));
                await new Promise(r => setTimeout(r, 80));
                const types = Array.from(document.querySelectorAll('#part-library .palette-item[data-part-type]')).map(b => b.dataset.partType);
                inp.value = '';
                inp.dispatchEvent(new Event('input'));
                await new Promise(r => setTimeout(r, 80));
                return types;
            })()""")
            report(
                "T2b: Palette search 'lcd' finds both lcd1602 and lcd2004",
                "lcd1602" in search_res and "lcd2004" in search_res,
                str(search_res),
            )

            # --- 3. Real mouse drag-and-drop from palette + Ghost + Esc cancel + Drop outside + Foam attach ---
            # Locate NUCLEO-F446RE button in palette and 3D canvas center
            coords = await p.js("""(() => {
                const f446 = document.querySelector('#part-library [data-board-id="nucleo_f446re"]');
                if (f446) f446.scrollIntoView({ block: 'center' });
                const r = f446 ? f446.getBoundingClientRect() : null;
                const stage = document.querySelector('#workbench-3d canvas')?.getBoundingClientRect() || document.getElementById('workbench-3d')?.getBoundingClientRect();
                return {
                    f446: r ? { x: r.left + r.width / 2, y: r.top + r.height / 2 } : null,
                    stage: stage ? { x: stage.left + stage.width * 0.42, y: stage.top + stage.height * 0.54, left: stage.left, top: stage.top, w: stage.width, h: stage.height } : null,
                };
            })()""")

            # 3a: Start drag F446 -> mid-drag ghost visible -> capture ui_f7_dragging.png -> press Escape to cancel!
            await p.drag_xy(
                coords["f446"]["x"], coords["f446"]["y"],
                coords["stage"]["x"], coords["stage"]["y"],
                steps=10, release=False,
            )
            ghost_state = await p.js("""(() => {
                const g = document.getElementById('palette-drag-ghost');
                const ext = window.__vhalScene3d?._instance?._extDrag;
                return {
                    domGhostVisible: Boolean(g && !g.hidden),
                    domGhostText: g ? g.textContent.trim() : '',
                    sceneGhostVisible: Boolean(ext?.mesh?.visible),
                };
            })()""")
            sz_drag = await p.capture_png(SHOT_DIR / "ui_f7_dragging.png")
            await p.key("Escape", "Escape", 27)
            await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=float(coords["stage"]["x"]), y=float(coords["stage"]["y"]), button="left", buttons=0, clickCount=1)
            await asyncio.sleep(0.15)
            after_esc = await p.js("({ isEmpty: window.__vhalStudio.isEmptyTable(), ghostHidden: document.getElementById('palette-drag-ghost').hidden })")
            report(
                "T3a: Real mouse drag shows ghost (ui_f7_dragging.png) & Escape cancels cleanly",
                ghost_state["domGhostVisible"] and ghost_state["sceneGhostVisible"] and after_esc["isEmpty"] and after_esc["ghostHidden"] and sz_drag > 5000,
                f"ghost={ghost_state}, afterEsc={after_esc}, png={sz_drag}B",
            )

            # 3b: Drag F446 and drop outside canvas (back on palette) -> still no board!
            await p.drag_xy(
                coords["f446"]["x"], coords["f446"]["y"],
                coords["f446"]["x"] + 25, coords["f446"]["y"] + 40,
                steps=8, release=True,
            )
            still_no_board = await p.js("window.__vhalStudio.isEmptyTable()")
            report("T3b: Dropping outside canvas cancels without adding board", bool(still_no_board))

            # 3c: Drag F446 onto 3D canvas and drop -> board placed & Run enabled!
            await p.drag_xy(
                coords["f446"]["x"], coords["f446"]["y"],
                coords["stage"]["x"], coords["stage"]["y"],
                steps=12, release=True,
            )
            await asyncio.sleep(0.35)
            board_placed = await p.js("""(() => ({
                isEmpty: window.__vhalStudio.isEmptyTable(),
                boardId: window.__vhalStudio.getActiveBoardId(),
                runDisabled: document.getElementById('btn-run').disabled,
                hintHidden: document.getElementById('empty-table-hint').hidden,
            }))()""")
            report(
                "T3c: Real mouse drag-drop F446 onto 3D table places board & enables Run",
                not board_placed["isEmpty"]
                and board_placed["boardId"] == "nucleo_f446re"
                and not board_placed["runDisabled"]
                and board_placed["hintHidden"],
                str(board_placed),
            )

            # Add 300x200 foam panel beside the board so DHT can be dragged directly onto its top surface
            panel_id = await p.js("""(async () => {
                const matBtn = document.querySelector('#part-library [data-material-preset="foam-300x200"]');
                if (matBtn) matBtn.click();
                await new Promise(r => setTimeout(r, 150));
                const objs = window.__vhalStore.getObjects();
                const obj = objs[0];
                if (obj) window.__vhalStore.moveObject(obj.id, [190, 0]);
                window.__vhalScene3d?._instance?.fitToContent();
                await new Promise(r => setTimeout(r, 200));
                return obj?.id || null;
            })()""")
            await asyncio.sleep(0.2)

            # 3d: Drag DHT from palette directly onto the foam panel -> attaches to panel surface!
            dht_drag_pts = await p.js(f"""(() => {{
                const dhtBtn = document.querySelector('#part-library [data-part-type="dht"]');
                if (dhtBtn) dhtBtn.scrollIntoView({{ block: 'center' }});
                const r = dhtBtn ? dhtBtn.getBoundingClientRect() : null;
                const sp = window.__vhalScene3d?.screenPos?.({{ object: {json.dumps(panel_id)}, local: [0, 5, 0] }});
                return {{
                    src: r ? {{ x: r.left + r.width / 2, y: r.top + r.height / 2 }} : null,
                    dst: sp ? {{ x: sp.x, y: sp.y }} : null,
                }};
            }})()""")
            await p.drag_xy(
                dht_drag_pts["src"]["x"], dht_drag_pts["src"]["y"],
                dht_drag_pts["dst"]["x"], dht_drag_pts["dst"]["y"],
                steps=14, release=True,
            )
            await asyncio.sleep(0.3)
            dht_attached = await p.js(f"""(() => {{
                const dht = window.__vhalStore.scene.instances.find(i => i.type === 'dht');
                const btn = document.querySelector('#part-library [data-part-type="dht"]');
                return {{
                    id: dht?.id || null,
                    attachObj: dht?.attach?.object || null,
                    atMaxDimmed: Boolean(btn?.disabled && btn.classList.contains('is-at-max')),
                    maxTitle: btn?.title || '',
                }};
            }})()""")
            report(
                "T3d: Drag DHT onto foam panel attaches to surface & dims DHT at max (1)",
                dht_attached["id"] is not None
                and dht_attached["attachObj"] == panel_id
                and dht_attached["atMaxDimmed"]
                and "Đã đủ 1 (tối đa)" in dht_attached["maxTitle"],
                str(dht_attached),
            )

            # 3e: Click LCD 1602 and Button in palette -> added without overlap
            click_add = await p.js("""(async () => {
                const lcdBtn = document.querySelector('#part-library [data-part-type="lcd1602"]');
                const btnBtn = document.querySelector('#part-library [data-part-type="button"]');
                lcdBtn?.click();
                await new Promise(r => setTimeout(r, 120));
                btnBtn?.click();
                await new Promise(r => setTimeout(r, 120));
                const insts = window.__vhalStore.scene.instances;
                const lcd = insts.find(i => i.type === 'lcd1602');
                const b = insts.find(i => i.type === 'button');
                const dist = lcd && b ? Math.hypot(lcd.pos[0] - b.pos[0], lcd.pos[1] - b.pos[1]) : 0;
                return { count: insts.length, lcdId: lcd?.id, btnId: b?.id, dist: Math.round(dist) };
            })()""")
            report(
                "T3e: Click LCD 1602 & Button adds both without overlapping",
                click_add["lcdId"] and click_add["btnId"] and click_add["dist"] >= 20,
                str(click_add),
            )

            # --- 4. Right-click DHT -> Context Menu -> Cấu hình -> DHT22 + 3D Pin Wiring + Dblclick Board -> Code -> Run ---
            dht_id = dht_attached["id"]
            dht_screen = await p.js(f"""(() => {{
                window.__vhalScene3d?._instance?.fitToContent();
                return window.__vhalScene3d?.screenPos?.({{ inst: {json.dumps(dht_id)} }});
            }})()""")
            await asyncio.sleep(0.25)
            dht_screen = await p.js(f"window.__vhalScene3d?.screenPos?.({{ inst: {json.dumps(dht_id)} }})")
            await p.click_xy(dht_screen["x"], dht_screen["y"], button="right")
            await asyncio.sleep(0.2)
            ctx_info = await p.js("""(() => {
                const menu = document.querySelector('#workbench-3d .wb3d-context-menu');
                const items = menu && !menu.hidden
                    ? Array.from(menu.querySelectorAll('.wb3d-ctx-item')).map(b => b.textContent.trim())
                    : [];
                return { visible: Boolean(menu && !menu.hidden), items };
            })()""")
            sz_ctx = await p.capture_png(SHOT_DIR / "ui_f7_context_menu.png")
            report(
                "T4a: Right-click DHT opens context menu (ui_f7_context_menu.png)",
                ctx_info["visible"]
                and any("Cấu hình" in x for x in ctx_info["items"])
                and any("Nối dây" in x for x in ctx_info["items"])
                and sz_ctx > 5000,
                f"items={ctx_info['items']}, png={sz_ctx}B",
            )

            # Click "Cấu hình" in context menu -> open Inspector -> switch DHT type DHT22 -> DHT11 -> DHT22
            dht_cfg = await p.js(f"""(async () => {{
                const cfgBtn = Array.from(document.querySelectorAll('#workbench-3d .wb3d-ctx-item')).find(b => b.textContent.includes('Cấu hình'));
                cfgBtn?.click();
                await new Promise(r => setTimeout(r, 150));
                const inspVisible = !document.getElementById('studio-inspector').hidden;
                const typeSel = document.querySelector('#studio-inspector select[data-inspector-prop="type"]');
                if (typeSel) {{
                    typeSel.value = 'DHT11';
                    typeSel.dispatchEvent(new Event('change'));
                    await new Promise(r => setTimeout(r, 80));
                    typeSel.value = 'DHT22';
                    typeSel.dispatchEvent(new Event('change'));
                }}
                await new Promise(r => setTimeout(r, 120));
                const inst = window.__vhalStore.getInstance({json.dumps(dht_id)});
                return {{ inspVisible, hasSelect: Boolean(typeSel), propType: window.__vhalStore.getInstancePropValue(inst, 'type') }};
            }})()""")
            report(
                "T4b: Context menu 'Cấu hình' opens Inspector & changes DHT type via select to DHT22",
                dht_cfg["inspVisible"] and dht_cfg["hasSelect"] and dht_cfg["propType"] == "DHT22",
                str(dht_cfg),
            )

            # Wire DHT DATA pin (role='pin') by TWO REAL 3D pin clicks starting with Inspector CLOSED (G-F7-1: NO setInstancePin fallback!)
            await p.js("""(() => {
                document.getElementById('btn-inspector-close')?.click();
                const sc = window.__vhalScene3d?._instance;
                if (sc) {
                    sc.setTopView(true);
                    sc.fitToContent();
                }
            })()""")
            await asyncio.sleep(0.28)
            wire_pts = await p.js(f"""(() => ({{
                inspClosedBefore: document.getElementById('studio-inspector').hidden,
                dhtPin: window.__vhalScene3d?.screenPos?.({{ inst: {json.dumps(dht_id)}, role: 'pin' }}),
                boardPin: window.__vhalScene3d?.screenPos?.({{ board: 'PA0' }}),
            }}))()""")
            assert wire_pts["inspClosedBefore"], f"Inspector must be closed before T4c: {wire_pts}"
            assert wire_pts["dhtPin"] and wire_pts["dhtPin"].get("visible"), f"DHT pin not visible: {wire_pts}"
            assert wire_pts["boardPin"] and wire_pts["boardPin"].get("visible"), f"PA0 pin not visible: {wire_pts}"

            # First real 3D click on DHT pin -> opens Inspector overlay, PA0 must NOT shift (> 3 px)
            await p.click_xy(wire_pts["dhtPin"]["x"], wire_pts["dhtPin"]["y"], button="left")
            await asyncio.sleep(0.2)
            pa0_after_first_click = await p.js("""(() => ({
                inspOpenAfterClick1: !document.getElementById('studio-inspector').hidden,
                boardPinAfter: window.__vhalScene3d?.screenPos?.({ board: 'PA0' }),
            }))()""")
            pa0_shift_px = (
                ((pa0_after_first_click["boardPinAfter"]["x"] - wire_pts["boardPin"]["x"]) ** 2
                 + (pa0_after_first_click["boardPinAfter"]["y"] - wire_pts["boardPin"]["y"]) ** 2) ** 0.5
            )
            # Second real 3D click at the ORIGINAL PA0 screen coordinate (before Inspector opened!)
            await p.click_xy(wire_pts["boardPin"]["x"], wire_pts["boardPin"]["y"], button="left")
            await asyncio.sleep(0.25)
            await p.js("""(() => {
                const sc = window.__vhalScene3d?._instance;
                if (sc) {
                    sc.setTopView(false);
                    sc.fitToContent();
                }
            })()""")
            await asyncio.sleep(0.25)

            wired_state = await p.js(f"""(async () => {{
                const st = window.__vhalStore;
                const dht = st.getInstance({json.dumps(dht_id)});
                const dhtPinAfter3d = st.getInstancePinValue(dht, 'pin');
                const lcd = st.scene.instances.find(i => i.type === 'lcd1602');
                if (lcd) st.setI2cBus('I2C1', lcd.id);
                const btn = st.scene.instances.find(i => i.type === 'button');
                if (btn) st.setInstancePin(btn.id, 'pin', 'PC13');
                await new Promise(r => setTimeout(r, 350));
                return {{
                    dhtPin3d: dhtPinAfter3d,
                    dhtSlot: st.getInstance({json.dumps(dht_id)})?.slot,
                    lcdSlot: st.scene.instances.find(i => i.type === 'lcd1602')?.slot,
                    btnSlot: st.scene.instances.find(i => i.type === 'button')?.slot,
                }};
            }})()""")
            report(
                "T4c: 3D pin click-wiring DHT->PA0 from closed Inspector (0px shift, no fallback) & I2C1->LCD1602 + Button->PC13",
                pa0_after_first_click["inspOpenAfterClick1"]
                and pa0_shift_px <= 3.0
                and wired_state["dhtPin3d"] == "PA0"
                and wired_state["dhtSlot"] == "dht"
                and wired_state["lcdSlot"] == "i2c.lcd1602",
                f"shiftPx={pa0_shift_px:.2f}, {wired_state}",
            )

            # Double-click F446 board on 3D canvas -> Bottom Dock opens on Code tab!
            board_pt = await p.js("window.__vhalScene3d?.screenPos?.({ boardBody: true })")
            await p.dblclick_xy(board_pt["x"], board_pt["y"])
            await asyncio.sleep(0.25)
            code_tab_open = await p.js("""(() => ({
                dockExpanded: !document.getElementById('studio-dock').classList.contains('is-collapsed'),
                codePaneVisible: !document.getElementById('dock-pane-code').hidden,
            }))()""")
            report(
                "T4d: Double-click board opens Bottom Dock on Code tab",
                code_tab_open["dockExpanded"] and code_tab_open["codePaneVisible"],
                str(code_tab_open),
            )

            # Paste STM32 HAL DHT22 + LCD1602 sketch, collapse dock so 3D + Inspector are prominent, Run!
            await p.js(f"""(async () => {{
                const ed = document.getElementById('code-editor');
                ed.value = {json.dumps(DHT_LCD_SKETCH)};
                ed.dispatchEvent(new Event('input'));
                await new Promise(r => setTimeout(r, 150));
                window.__vhalStudio.setDockExpanded(false);
                window.__vhalStore.selectInstance({json.dumps(dht_id)});
                document.getElementById('btn-run').click();
            }})()""")

            # Wait for running + LCD displaying initial temp (25.0 C)
            lcd_initial = await p.js("""(async () => {
                const readLcd = () => {
                    const el = document.getElementById('lcd-display');
                    if (!el) return '';
                    return [el.dataset.row0 || '', el.dataset.row1 || ''].join(' | ');
                };
                const t0 = performance.now();
                while (performance.now() - t0 < 20000) {
                    const st = document.getElementById('fw-status-text')?.dataset?.state || document.getElementById('fw-status-text')?.textContent?.trim();
                    const txt = readLcd();
                    if (st === 'running' && txt.includes('TEMP:')) return { st, txt };
                    await new Promise(r => setTimeout(r, 200));
                }
                return {
                    st: document.getElementById('fw-status-text')?.dataset?.state || document.getElementById('fw-status-text')?.textContent?.trim(),
                    txt: readLcd(),
                    log: document.getElementById('compiler-log')?.textContent || '',
                };
            })()""")
            report(
                "T4e: Build & Run F446 DHT22 + LCD1602 shows live temperature on LCD",
                lcd_initial["st"] == "running" and "TEMP:" in lcd_initial["txt"],
                str(lcd_initial),
            )

            # G-F7-2: Click DHT directly in 3D while firmware is running -> live controls MUST stay populated inside Right Inspector!
            dht_click_pt = await p.js(f"window.__vhalScene3d?.screenPos?.({{ inst: {json.dumps(dht_id)} }})")
            if dht_click_pt and dht_click_pt.get("visible"):
                await p.click_xy(dht_click_pt["x"], dht_click_pt["y"], button="left")
                await asyncio.sleep(0.18)
            # Adjust DHT temperature slider RIGHT INSIDE #studio-inspector -> LCD updates to 33.5 C!
            lcd_after_slide = await p.js(f"""(async () => {{
                const readLcd = () => {{
                    const el = document.getElementById('lcd-display');
                    if (!el) return '';
                    return [el.dataset.row0 || '', el.dataset.row1 || ''].join(' | ');
                }};
                const liveWrapVisible = !document.getElementById('inspector-live-wrap').hidden;
                const slider = document.querySelector('#studio-inspector #dht-temp-slider');
                if (!slider) return {{ found: false, liveWrapVisible, txt: '' }};
                slider.value = '33.5';
                slider.dispatchEvent(new Event('input', {{ bubbles: true }}));
                slider.dispatchEvent(new Event('change', {{ bubbles: true }}));
                const t0 = performance.now();
                while (performance.now() - t0 < 6000) {{
                    const txt = readLcd();
                    if (txt.includes('33.5')) return {{ found: true, liveWrapVisible, txt }};
                    await new Promise(r => setTimeout(r, 150));
                }}
                return {{ found: true, liveWrapVisible, txt: readLcd() }};
            }})()""")
            report(
                "T4f: Clicking DHT while running keeps live controls in Right Inspector & slider updates LCD live (33.5 C)",
                lcd_after_slide["found"] and lcd_after_slide["liveWrapVisible"] and "33.5" in lcd_after_slide["txt"],
                str(lcd_after_slide),
            )

            sz_run = await p.capture_png(SHOT_DIR / "ui_f7_running.png")
            report("T4g: Captured ui_f7_running.png", sz_run > 5000, f"{sz_run} bytes")

            # Stop firmware before board swap
            await p.js("document.getElementById('btn-stop').click()")
            await asyncio.sleep(0.4)

            # --- 5. Replace F446 with ESP32 DevKitC + ESP32 Arduino <-> ESP-IDF switch ---
            p.dialogs.clear()
            esp_coords = await p.js("""(() => {
                const btn = document.querySelector('#part-library [data-board-id^="esp32"]');
                if (btn) btn.scrollIntoView({ block: 'center' });
                const r = btn ? btn.getBoundingClientRect() : null;
                const stage = document.querySelector('#workbench-3d canvas')?.getBoundingClientRect();
                return {
                    src: r ? { x: r.left + r.width / 2, y: r.top + r.height / 2 } : null,
                    dst: stage ? { x: stage.left + stage.width * 0.45, y: stage.top + stage.height * 0.5 } : null,
                };
            })()""")
            await p.drag_xy(
                esp_coords["src"]["x"], esp_coords["src"]["y"],
                esp_coords["dst"]["x"], esp_coords["dst"]["y"],
                steps=10, release=True,
            )
            await asyncio.sleep(0.35)
            # Phase G1 (§23.2): dropping a 2nd board opens the Add/Replace modal; choose Replace
            modal_seen = await p.js("""(async () => {
                const m = document.getElementById('board-add-modal');
                const btn = document.getElementById('btn-board-choice-replace');
                if (m && !m.hidden && btn) {
                    const txt = document.getElementById('board-add-desc')?.textContent || '';
                    btn.click();
                    await new Promise(r => setTimeout(r, 450));
                    return { opened: true, txt };
                }
                return { opened: false, txt: '' };
            })()""")
            swap_res = await p.js(f"""(async () => {{
                const st = window.__vhalStore;
                st.selectInstance({json.dumps(dht_id)});
                await new Promise(r => setTimeout(r, 200));
                const errSelects = document.querySelectorAll('#studio-inspector select.has-error').length;
                const errIssues = (st.issues || []).filter(i => i.level === 'error').length;
                return {{
                    boardId: st.boardId,
                    instCount: st.scene.instances.length,
                    errSelects,
                    errIssues,
                }};
            }})()""")
            report(
                "T5a: Dragging ESP32 over F446 confirms swap, keeps all 3 parts & marks STM32 pins red",
                (modal_seen["opened"] or any("Thay" in d and "ESP32" in d for d in p.dialogs))
                and swap_res["boardId"] == "esp32_arduino"
                and swap_res["instCount"] == 3
                and (swap_res["errSelects"] >= 1 or swap_res["errIssues"] >= 1),
                f"modal={modal_seen}, dialogs={p.dialogs}, swap={swap_res}",
            )

            # Switch ESP32 Arduino -> ESP-IDF in Board Inspector
            idf_res = await p.js("""(async () => {
                window.__vhalStore.selectBoard(true);
                await new Promise(r => setTimeout(r, 150));
                const sel = document.getElementById('inspector-esp32-lang');
                if (!sel) return { found: false };
                sel.value = 'esp32_idf';
                sel.dispatchEvent(new Event('change'));
                await new Promise(r => setTimeout(r, 250));
                return {
                    found: true,
                    boardId: window.__vhalStore.boardId,
                    instCount: window.__vhalStore.scene.instances.length,
                    pill: document.getElementById('studio-board-pill')?.textContent?.trim(),
                };
            })()""")
            report(
                "T5b: Switch ESP32 Arduino -> ESP-IDF in Inspector preserves parts",
                idf_res.get("found") and idf_res.get("boardId") == "esp32_idf" and idf_res.get("instCount") == 3,
                str(idf_res),
            )

            # --- 6. Save -> Reload (empty table!) -> Mở -> Mở gần đây restores everything ---
            await p.js("document.getElementById('btn-project-save').click()")
            await asyncio.sleep(0.45)
            await p.cmd("Page.reload", ignoreCache=False)
            await asyncio.sleep(0.5)
            reloaded_empty = await p.js("""(async () => {
                const t0 = performance.now();
                while (performance.now() - t0 < 15000) {
                    if (window.__vhalScene3d?.ready && document.querySelectorAll('#part-library .palette-group').length >= 6) break;
                    await new Promise(r => setTimeout(r, 100));
                }
                return {
                    isEmpty: window.__vhalStudio.isEmptyTable(),
                    hintVisible: !document.getElementById('empty-table-hint').hidden,
                    recentDisabled: document.getElementById('btn-open-recent').disabled,
                };
            })()""")
            report(
                "T6a: Reload opens clean empty table with 'Mở gần đây' enabled",
                reloaded_empty["isEmpty"] and reloaded_empty["hintVisible"] and not reloaded_empty["recentDisabled"],
                str(reloaded_empty),
            )

            restored = await p.js("""(async () => {
                document.getElementById('btn-open-menu').click();
                await new Promise(r => setTimeout(r, 100));
                document.getElementById('btn-open-recent').click();
                const t0 = performance.now();
                while (performance.now() - t0 < 10000) {
                    if (
                        !window.__vhalStudio.isEmptyTable() &&
                        window.__vhalStore.scene.instances.length === 3 &&
                        window.__vhalStore.getObjects().length >= 1
                    ) break;
                    await new Promise(r => setTimeout(r, 120));
                }
                await new Promise(r => setTimeout(r, 250));
                return {
                    boardId: window.__vhalStore.boardId,
                    instTypes: window.__vhalStore.scene.instances.map(i => i.type).sort(),
                    objCount: window.__vhalStore.getObjects().length,
                    codeHasDht: document.getElementById('code-editor').value.includes('read_dht22'),
                };
            })()""")
            report(
                "T6b: 'Mở -> Mở gần đây' restores exact board, 3 parts, foam panel & code",
                restored["boardId"] == "esp32_idf"
                and restored["instTypes"] == ["button", "dht", "lcd1602"]
                and restored["objCount"] == 1
                and restored["codeHasDht"],
                str(restored),
            )

            # --- 7. Mẫu & bài tập menu -> 09_conveyor full scene + live Run + Lab tab ---
            conv_res = await p.js("""(async () => {
                document.getElementById('btn-samples-menu').click();
                await new Promise(r => setTimeout(r, 150));
                const item = Array.from(document.querySelectorAll('#samples-examples-list .studio-menu-item')).find(b => b.dataset.exampleName?.includes('09_conveyor'));
                if (!item) return { found: false };
                item.click();
                const t0 = performance.now();
                while (performance.now() - t0 < 12000) {
                    const types = window.__vhalStore.scene.instances.map(i => i.type);
                    if (types.includes('motor') && types.includes('stepper') && types.includes('keypad')) break;
                    await new Promise(r => setTimeout(r, 120));
                }
                await new Promise(r => setTimeout(r, 250));
                const types = window.__vhalStore.scene.instances.map(i => i.type).sort();
                document.getElementById('btn-run').click();
                const t1 = performance.now();
                while (performance.now() - t1 < 18000) {
                    if (document.getElementById('fw-status-text')?.dataset?.state === 'running') break;
                    await new Promise(r => setTimeout(r, 200));
                }
                const st = document.getElementById('fw-status-text')?.dataset?.state || document.getElementById('fw-status-text')?.textContent?.trim();
                document.getElementById('btn-stop').click();
                return { found: true, boardId: window.__vhalStore.boardId, types, fwState: st };
            })()""")
            report(
                "T7a: 'Mẫu & bài tập' loads 09_conveyor (5 F6 parts + wires) & runs live",
                conv_res.get("found")
                and conv_res.get("boardId") == "nucleo_f446re"
                and set(["motor", "stepper", "sr595", "encoder", "keypad"]).issubset(set(conv_res.get("types", [])))
                and conv_res.get("fwState") == "running",
                str(conv_res),
            )

            lab_res = await p.js("""(async () => {
                document.getElementById('btn-samples-menu').click();
                await new Promise(r => setTimeout(r, 120));
                const labItem = document.querySelector('#samples-labs-list .studio-menu-item');
                if (!labItem) return { found: false };
                labItem.click();
                await new Promise(r => setTimeout(r, 250));
                return {
                    found: true,
                    labsTabVisible: !document.getElementById('dock-tab-labs').hidden,
                    labsPaneVisible: !document.getElementById('dock-pane-labs').hidden,
                };
            })()""")
            report(
                "T7b: Opening a lab from 'Mẫu & bài tập' reveals & opens Bài tập tab",
                lab_res.get("found") and lab_res.get("labsTabVisible") and lab_res.get("labsPaneVisible"),
                str(lab_res),
            )

            # --- 8. Zero uncaught JS errors ---
            report("T8: Zero uncaught JavaScript errors", len(p.errors) == 0, f"errors={p.errors[:3]}")

    finally:
        if chrome:
            chrome.terminate()
            try:
                chrome.wait(timeout=5)
            except Exception:
                chrome.kill()
        srv.terminate()
        try:
            srv.wait(timeout=5)
        except Exception:
            srv.kill()

    passed = sum(results)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} passed", flush=True)
    sys.exit(0 if passed == total else 1)


if __name__ == "__main__":
    asyncio.run(run())

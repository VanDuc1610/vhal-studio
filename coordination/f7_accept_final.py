"""Nghiệm thu F7 22.6 bằng chuột/phím thật của CDP: bàn trống, dựng F446 + DHT22 + LCD + nút chỉ bằng chuột (kéo từ
bảng, chuột phải -> Cấu hình, nối dây bằng click chân 3D, double-click board -> Code, Run, kéo thanh trượt DHT ở bảng
thuộc tính), tìm kiếm + nhóm + max, kéo thả lên tấm/Esc/click thêm, thay board + ngôn ngữ ESP32, sắp xếp + lưu + mở gần
đây, Mẫu & bài tập (09_conveyor chạy, lab09 chấm 10/10), dự án E4 cũ.
Dùng: python coordination/f7_accept_final.py <repo> <Final.zip (không dùng, giữ cho cùng chữ ký)> <out_dir>
Biến môi trường ONLY=s1,s3 để chạy riêng vài mục (s2..s6 dựa vào trạng thái của mục trước)."""
import asyncio, base64, json, math, os, subprocess, sys, tempfile, time, zipfile
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8019, 9469
URL = f"http://127.0.0.1:{PORT}/"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
W, H_ = 1440, 900
os.makedirs(OUT, exist_ok=True)
results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {json.dumps(detail, ensure_ascii=False, default=str)[:900]}"),
          flush=True)


class Page:
    def __init__(self, ws):
        self.ws, self.n, self.waiters, self.dialogs, self.errors = ws, 0, {}, [], []

    async def reader(self):
        async for raw in self.ws:
            m = json.loads(raw)
            if m.get("method") == "Page.javascriptDialogOpening":
                self.dialogs.append(m["params"].get("message"))
                self.n += 1
                await self.ws.send(json.dumps({"id": self.n, "method": "Page.handleJavaScriptDialog",
                                               "params": {"accept": True}}))
            if m.get("method") == "Runtime.exceptionThrown":
                self.errors.append(m["params"]["exceptionDetails"].get("text"))
            f = self.waiters.pop(m.get("id"), None)
            if f:
                f.set_result(m)

    async def cmd(self, method, **params):
        self.n += 1
        my = self.n
        f = asyncio.get_running_loop().create_future()
        self.waiters[my] = f
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        m = await asyncio.wait_for(f, 600)  # không treo vô hạn nếu trang không trả lời
        if "error" in m:
            raise RuntimeError(m["error"])
        return m.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(json.dumps(r["exceptionDetails"], ensure_ascii=False)[:600])
        return r["result"].get("value")


RX_HOOK = r"""
(() => {
  window.__rx = [];
  const W = window.WebSocket;
  window.WebSocket = function (...a) {
    const ws = new W(...a);
    ws.addEventListener('message', (e) => { try { window.__rx.push(JSON.parse(e.data)); } catch (_) {} });
    return ws;
  };
  window.WebSocket.prototype = W.prototype;
  Object.assign(window.WebSocket, W);
})();
"""

H = r"""
window.$ = id => document.getElementById(id);
window.sleep = ms => new Promise(r => setTimeout(r, ms));
window.S = () => window.__vhalStore;
window.ST = () => window.__vhalStudio;
window.SC = () => window.__vhalScene3d._instance;
window.insts = () => S().scene.instances.map(i => ({id: i.id, type: i.type, slot: i.slot, pos: i.pos, attach: i.attach || null}));
window.instOf = t => S().scene.instances.find(i => i.type === t) || null;
window.filesObj = () => Object.fromEntries([...S().files.entries()].sort());
window.sceneNoView = () => { const t = S().files.get('scene.json'); if (!t) return null; const o = JSON.parse(t); delete o.view; return JSON.stringify(o); };
window.wiringOf = () => (JSON.parse(S().files.get('vhal.json') || '{}').wiring) || {};
window.lcdRows = () => [0, 1].map(i => ($('lcd-display').dataset['row' + i] || '').replace(/\s+$/, ''));
window.serialText = () => $('serial-output').textContent;
window.rectOf = sel => { const e = typeof sel === 'string' ? document.querySelector(sel) : sel; if (!e) return null;
  e.scrollIntoView({block: 'nearest', behavior: 'instant'}); const r = e.getBoundingClientRect();
  if (!r.width || !r.height) return null; return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, l: r.left, t: r.top}; };
window.palRect = sel => { const e = document.querySelector('#part-library ' + sel); if (!e) return null; e.scrollIntoView({block: 'center', behavior: 'instant'}); return rectOf(e); };
window.stageAt = (fx, fy) => { const r = document.querySelector('#workbench-3d canvas').getBoundingClientRect();
  return {x: r.left + r.width * fx, y: r.top + r.height * fy}; };
window.ctxItems = () => { const m = document.querySelector('#workbench-3d .wb3d-context-menu');
  return m && !m.hidden ? [...m.querySelectorAll('.wb3d-ctx-item')].map(b => b.textContent.trim()) : []; };
window.ctxItemRect = txt => { const m = document.querySelector('#workbench-3d .wb3d-context-menu'); if (!m || m.hidden) return null;
  const b = [...m.querySelectorAll('.wb3d-ctx-item')].find(b => b.textContent.includes(txt)); return b ? rectOf(b) : null; };
window.fwText = () => ($('fw-status-text').dataset.state || $('fw-status-text').textContent || '').trim();
'ok'
"""


async def shot(p, name):
    r = await p.cmd("Page.captureScreenshot", format="png")
    open(os.path.join(OUT, name), "wb").write(base64.b64decode(r["data"]))


async def wait_for(p, expr, timeout, step=0.3):
    t = time.time()
    while time.time() - t < timeout:
        v = await p.js(expr)
        if v:
            return v
        await asyncio.sleep(step)
    return None


async def mouse(p, kind, x, y, button="left", buttons=0, count=1):
    await p.cmd("Input.dispatchMouseEvent", type=kind, x=float(x), y=float(y), button=button, buttons=buttons, clickCount=count)


async def click(p, x, y, button="left", count=1, hold=0.06):
    await mouse(p, "mouseMoved", x, y, "none")
    b = 1 if button == "left" else 2
    for c in range(1, count + 1):
        await mouse(p, "mousePressed", x, y, button, b, c)
        await asyncio.sleep(hold)
        await mouse(p, "mouseReleased", x, y, button, 0, c)
        await asyncio.sleep(0.05)
    await asyncio.sleep(0.3)


async def click_el(p, sel):
    r = await p.js(f"rectOf({json.dumps(sel)})")
    if not r:  # U1a: nút nằm trong menu / ngăn phải
        sel, r = await u1a_nav.find(p, sel, lambda x, y: click(p, x, y))
    if not r:
        print("  không thấy", sel, flush=True)
        return False
    await click(p, r["x"], r["y"])
    return True


async def drag(p, a, b, steps=16, release=True, esc=False):
    await mouse(p, "mouseMoved", a[0], a[1], "none")
    await mouse(p, "mousePressed", a[0], a[1], "left", 1)
    for i in range(1, steps + 1):
        await mouse(p, "mouseMoved", a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps, "left", 1)
        await asyncio.sleep(0.02)
    for _ in range(3):
        await mouse(p, "mouseMoved", b[0], b[1], "left", 1)
        await asyncio.sleep(0.05)
    if esc:
        await key(p, "Escape")
    if release:
        await mouse(p, "mouseReleased", b[0], b[1], "left", 0)
    await asyncio.sleep(0.5)


KEYS = {"Delete": 46, "Escape": 27, "z": 90, "y": 89, "r": 82, "s": 83}


async def key(p, k, ctrl=False, wait=0.35):
    for t in ("keyDown", "keyUp"):
        await p.cmd("Input.dispatchKeyEvent", type=t, key=k, code=("Key" + k.upper()) if len(k) == 1 else k,
                    windowsVirtualKeyCode=KEYS[k], modifiers=2 if ctrl else 0)
    await asyncio.sleep(wait)


async def type_text(p, text):
    await p.cmd("Input.insertText", text=text)
    await asyncio.sleep(0.3)


async def pos(p, target):
    return await p.js(f"window.__vhalScene3d.screenPos({json.dumps(target)})")


async def fit(p, top=None):
    if top is not None:
        await p.js(f"SC().setTopView({'true' if top else 'false'})")
    await p.js("SC().fitToContent()")
    await asyncio.sleep(0.5)


async def close_inspector(p):
    if await p.js(u1a_nav.DRAWER_OPEN + " || !$('studio-inspector').hidden"):
        await click_el(p, "#btn-right-drawer-close" if await p.js(u1a_nav.DRAWER_OPEN) else "#btn-inspector-close")
        await asyncio.sleep(0.6)          # khung 3D giãn lại sau khi bảng đóng


async def grab_point(p, target):
    a = await pos(p, target)
    if not a or not a.get("x"):
        return a or {"visible": False}
    if "inst" in target:
        kind, k, want = "instBody", "instId", target["inst"]
    elif "boardBody" in target:
        kind, k, want = "boardBody", None, None
    else:
        kind, k, want = "object", "objId", target["object"]
    for dx, dy in [(0, 0)] + [(dx, dy) for r in (6, 12, 20, 30, 44) for dx in (-r, 0, r) for dy in (-r, 0, r) if dx or dy]:
        x, y = a["x"] + dx, a["y"] + dy
        u = await p.js(f"(() => {{ const h = SC()._pickAtClient({x}, {y}); return h ? (h.object.userData || {{}}) : null; }})()")
        if u and u.get("hitKind") == kind and (k is None or u.get(k) == want):
            return {"x": x, "y": y, "visible": True}
    return dict(a, visible=False)


async def wire3d(p, inst, role, board_pin):
    for attempt in range(2):
        a, b = await pos(p, {"inst": inst, "role": role}), await pos(p, {"board": board_pin})
        if a.get("visible") and b.get("visible"):
            if os.environ.get("DEBUG"):
                for nm, q in (("A", a), ("B", b)):
                    hit = await p.js(f"(() => {{ const h = SC()._pickAtClient({q['x']}, {q['y']}); const u = h ? (h.object.userData || {{}}) : {{}}; return [u.hitKind, u.instId || u.pin || u.objId, u.role]; }})()")
                    print("  DEBUG wire", inst, role, board_pin, nm, q, hit, flush=True)
            await click(p, a["x"], a["y"])
            if os.environ.get("DEBUG"):
                print("  DEBUG start", await p.js("(w => w ? [w.kind, w.instId, w.role] : null)(SC().wiringStart)"), flush=True)
            b2 = await pos(p, {"board": board_pin})      # người dùng nhìn lại chỗ chân board rồi mới click
            JUMPS.append(round(math.hypot(b2["x"] - b["x"], b2["y"] - b["y"]), 1))
            b = b2
            await click(p, b["x"], b["y"])
            if os.environ.get("DEBUG"):
                print("  DEBUG toast", await p.js("(t => t ? [t.hidden, t.textContent] : null)(SC().toastEl)"),
                      await p.js(f"(() => {{ const h = SC()._pickAtClient({b['x']}, {b['y']}); const e = h && h.object.userData.entry; return e ? [e.pinName, e.headerName, e.connectable, e.reserved, !!e.powerRail] : null; }})()"),
                      await p.js("(w => w ? [w.kind, w.instId, w.role] : null)(SC().wiringStart)"),
                      await p.js("S().undoStack ? S().undoStack.slice(-2).map(c => c.label || c.name) : (S()._undo || []).slice(-2).map(c => c.label)"), flush=True)
                print("  DEBUG after", await p.js(f"(i => ({{slot: i.slot, draft: i.draft || null}}))(S().getInstance({json.dumps(inst)}))"),
                      await p.js("(S().issues || []).slice(0, 3)"), flush=True)
            return True
        await fit(p, top=True)
    print("  không click được", inst, role, board_pin, a, b, flush=True)
    return False


async def palette_drag(p, sel, dst, **kw):
    a = await p.js(f"palRect({json.dumps(sel)})")
    if not a:
        print("  bảng không có", sel, flush=True)
        return False
    await drag(p, (a["x"], a["y"]), dst, **kw)
    return True


async def run_fw(p, timeout=120):
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    return await wait_for(p, "fwText() === 'running'", timeout)


async def stop_fw(p):
    await click_el(p, "#btn-stop")
    await wait_for(p, "fwText() === 'stopped'", 30)


async def slider_to(p, sel, value):
    """Click chuột thật vào thanh trượt ở vị trí ứng với value; trả giá trị thật của thanh trượt."""
    info = await p.js(f"""(() => {{ const s = document.querySelector({json.dumps(sel)}); if (!s) return null;
        const r = rectOf(s); return {{...r, min: +s.min, max: +s.max}}; }})()""")
    if not info:
        return None
    frac = (value - info["min"]) / (info["max"] - info["min"])
    thumb = 8                                                  # nửa nút kéo: Chrome tính giá trị trên (w - nút)
    x = info["l"] + thumb + frac * (info["w"] - 2 * thumb)
    await click(p, x, info["y"])
    return await p.js(f"+document.querySelector({json.dumps(sel)}).value")


DHT_LCD_FW = r"""#include <stdio.h>
#include "stm32f4xx_hal.h"
/* Nghiệm thu F7: DHT22 ở PA0, LCD 1602 (PCF8574 @0x27) ở I2C1 PB8/PB9, nút ở PA1 (kéo lên, nhấn = 0). */
static I2C_HandleTypeDef hi2c1;
static TIM_HandleTypeDef htim2;
static int wait_level(uint16_t pin, GPIO_PinState level, uint16_t timeout_us) {
    __HAL_TIM_SET_COUNTER(&htim2, 0);
    while (HAL_GPIO_ReadPin(GPIOA, pin) != level) if (__HAL_TIM_GET_COUNTER(&htim2) > timeout_us) return -1;
    return (int)__HAL_TIM_GET_COUNTER(&htim2);
}
static void lcd_raw(uint8_t *b, int n) { HAL_I2C_Master_Transmit(&hi2c1, 0x27 << 1, b, n, 100); }
static void lcd_send(uint8_t v, uint8_t rs) {
    uint8_t hi = (v & 0xF0) | 0x08 | rs, lo = ((v << 4) & 0xF0) | 0x08 | rs;
    uint8_t s[4] = { (uint8_t)(hi | 4), hi, (uint8_t)(lo | 4), lo }; lcd_raw(s, 4);
}
static void lcd_nib(uint8_t n) { uint8_t b[2] = { (uint8_t)((n << 4) | 0x0C), (uint8_t)((n << 4) | 0x08) }; lcd_raw(b, 2); }
static void lcd_print(int row, const char *s) {
    lcd_send(row ? 0xC0 : 0x80, 0);
    for (int i = 0; i < 16; i++) lcd_send(*s ? (uint8_t)*s++ : ' ', 1);
}
static int read_dht(int *t10, int *h10) {
    GPIO_InitTypeDef g = {0};
    g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_PULLUP; HAL_GPIO_Init(GPIOA, &g);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_RESET); HAL_Delay(2);
    HAL_GPIO_WritePin(GPIOA, GPIO_PIN_0, GPIO_PIN_SET);
    g.Mode = GPIO_MODE_INPUT; HAL_GPIO_Init(GPIOA, &g);
    if (wait_level(GPIO_PIN_0, GPIO_PIN_RESET, 100) < 0 || wait_level(GPIO_PIN_0, GPIO_PIN_SET, 100) < 0
        || wait_level(GPIO_PIN_0, GPIO_PIN_RESET, 100) < 0) return 0;
    uint8_t b[5] = {0};
    for (int i = 0; i < 40; i++) {
        if (wait_level(GPIO_PIN_0, GPIO_PIN_SET, 80) < 0) return 0;
        int hi = wait_level(GPIO_PIN_0, GPIO_PIN_RESET, 100); if (hi < 0) return 0;
        b[i / 8] = (uint8_t)((b[i / 8] << 1) | (hi > 40));
    }
    if ((uint8_t)(b[0] + b[1] + b[2] + b[3]) != b[4]) return 0;
    *h10 = (b[0] << 8) | b[1]; *t10 = ((b[2] & 0x7F) << 8) | b[3]; if (b[2] & 0x80) *t10 = -*t10;
    return 1;
}
int main(void) {
    HAL_Init();
    __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE(); __HAL_RCC_I2C1_CLK_ENABLE(); __HAL_RCC_TIM2_CLK_ENABLE();
    GPIO_InitTypeDef g = {0}; g.Pin = GPIO_PIN_1; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP; HAL_GPIO_Init(GPIOA, &g);
    hi2c1.Instance = I2C1; hi2c1.Init.ClockSpeed = 100000; HAL_I2C_Init(&hi2c1);
    htim2.Instance = TIM2; htim2.Init.Prescaler = 15; htim2.Init.Period = 0xFFFFFFFF; HAL_TIM_Base_Init(&htim2); HAL_TIM_Base_Start(&htim2);
    HAL_Delay(20); lcd_nib(3); HAL_Delay(5); lcd_nib(3); HAL_Delay(1); lcd_nib(3); lcd_nib(2);
    lcd_send(0x28, 0); lcd_send(0x0C, 0); lcd_send(0x06, 0); lcd_send(0x01, 0); HAL_Delay(2);
    for (;;) {
        int t10, h10; char l[24];
        if (read_dht(&t10, &h10)) {
            snprintf(l, sizeof l, "TEMP: %d.%d C", t10 / 10, (t10 < 0 ? -t10 : t10) % 10); lcd_print(0, l);
        }
        lcd_print(1, HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_1) == GPIO_PIN_RESET ? "BTN: DOWN" : "BTN: UP");
        HAL_Delay(100);
    }
}
"""

STATE = {}
JUMPS = []      # chân board dịch bao nhiêu px giữa hai cú click nối dây


# ---------------------------------------------------------------- 1. bàn trống
async def s1(p):
    st = await p.js("""({empty: ST().isEmptyTable(), board: ST().getActiveBoardId(), insts: S().scene.instances.length,
        hint: !$('empty-table-hint').hidden && $('empty-table-hint').textContent.trim(), run: $('btn-run').disabled,
        runTitle: $('btn-run').title, labsTab: $('dock-tab-labs').hidden,
        scroll: [document.documentElement.scrollHeight <= innerHeight + 2, document.documentElement.scrollWidth <= innerWidth + 2]})""")
    await shot(p, "f7_1_empty.png")
    report("1. Mở trang: bàn trống, không board/lab, có gợi ý, Run mờ có tooltip, không cuộn trang",
           st["empty"] and not st["board"] and st["insts"] == 0 and st["hint"] and "Kéo một board" in st["hint"]
           and st["run"] and "Kéo một board" in st["runTitle"] and st["labsTab"] and all(st["scroll"]), st)


# ---------------------------------------------------------------- 2. dựng F446 + DHT22 + LCD + nút chỉ bằng chuột
async def s2(p):
    dst = await p.js("stageAt(0.40, 0.55)")
    await palette_drag(p, '[data-board-id="nucleo_f446re"]', (dst["x"], dst["y"]))
    b = await p.js("({board: ST().getActiveBoardId(), run: $('btn-run').disabled, hint: $('empty-table-hint').hidden})")
    report("2. Kéo NUCLEO-F446RE từ nhóm STM32 vào bàn: thành board của dự án, Run mở",
           b["board"] == "nucleo_f446re" and not b["run"] and b["hint"], b)
    await click_el(p, '#part-library [data-material-preset="foam-300x200"]')
    panel = await p.js("S().getObjects()[0] ? S().getObjects()[0].id : null")
    # tấm sang phải board, để thả DHT lên tấm bằng chuột
    if panel:
        g = await grab_point(p, {"object": panel})
        await fit(p)
        g = await grab_point(p, {"object": panel})
        t = await p.js("stageAt(0.75, 0.55)")
        if g.get("visible"):
            await drag(p, (g["x"], g["y"]), (t["x"], t["y"]))
    await close_inspector(p)
    await fit(p)
    tgt = await pos(p, {"object": panel, "local": [0, 5, 0]})
    await palette_drag(p, '[data-part-type="dht"]', (tgt["x"], tgt["y"]))
    dht = await p.js("instOf('dht')")
    spots = {"lcd1602": (0.30, 0.25), "button": (0.20, 0.75)}
    for t, (fx, fy) in spots.items():
        await close_inspector(p)
        d = await p.js(f"stageAt({fx}, {fy})")
        await palette_drag(p, f'[data-part-type="{t}"]', (d["x"], d["y"]))
    got = await p.js("insts()")
    report("2. Kéo DHT (Cảm biến) lên tấm fomex, LCD 1602 (Đèn và màn hình), nút (Nút…) vào bàn",
           dht and (dht.get("attach") or {}).get("object") == panel and {i["type"] for i in got} == {"dht", "lcd1602", "button"},
           got)
    STATE.update(panel=panel, dht=dht["id"] if dht else None,
                 lcd=(await p.js("instOf('lcd1602').id")), btn=(await p.js("instOf('button').id")))
    # chuột phải DHT -> Cấu hình -> DHT22
    await close_inspector(p)
    await fit(p)
    g = await grab_point(p, {"inst": STATE["dht"]})
    if os.environ.get("DEBUG"):
        print("  DEBUG dht grab", g, await pos(p, {"inst": STATE["dht"]}),
              await p.js(f"window.__vhalScene3d.worldPose('inst', {json.dumps(STATE['dht'])})"),
              await p.js(f"window.__vhalScene3d.worldPose('object', {json.dumps(STATE['panel'])})"), flush=True)
        for role in ("pin", "vcc", "gnd"):
            a = await pos(p, {"inst": STATE["dht"], "role": role})
            hit = await p.js(f"(() => {{ const h = SC()._pickAtClient({a.get('x') or 0}, {a.get('y') or 0}); return h ? (h.object.userData || {{}}) : null; }})()")
            print("  DEBUG pin", role, a, hit, flush=True)
        await shot(p, "f7_debug_dht.png")
    await click(p, g["x"], g["y"], button="right")
    items = await p.js("ctxItems()")
    await shot(p, "f7_2_context.png")
    r = await p.js("ctxItemRect('Cấu hình')")
    if r:
        await click(p, r["x"], r["y"])
    sel = '#studio-inspector select[data-inspector-prop="type"]'
    has = await p.js(f"!!document.querySelector({json.dumps(sel)}) && !$('studio-inspector').hidden")
    other = await p.js(f"(s => s.value === 'DHT22' ? 'DHT11' : 'DHT22')(document.querySelector({json.dumps(sel)}))") if has else None
    if os.environ.get("SKIPCFG"):
        has = False
    if has:
        await click_el(p, sel)   # mở ô bằng chuột; chọn giá trị như chọn trong danh sách
        await p.js(f"(s => {{ s.value = 'DHT22'; s.dispatchEvent(new Event('change', {{bubbles: true}})); }})(document.querySelector({json.dumps(sel)}))")
        await key(p, "Escape")
    typ = await p.js(f"S().getInstancePropValue(S().getInstance({json.dumps(STATE['dht'])}), 'type')")
    report("2. Chuột phải DHT -> menu có Cấu hình/Nối dây -> Cấu hình mở bảng thuộc tính -> chọn DHT22",
           any("Cấu hình" in x for x in items) and any("Nối dây" in x for x in items) and has and typ == "DHT22",
           {"items": items, "inspector": has, "type": typ, "was": other})
    # nối dây bằng click chân 3D
    await close_inspector(p)
    await fit(p, top=True)
    JUMPS.clear()
    wires = {"dht.pin": await wire3d(p, STATE["dht"], "pin", "PA0"),
             "lcd.sda": await wire3d(p, STATE["lcd"], "sda", "PB9"),
             "lcd.scl": await wire3d(p, STATE["lcd"], "scl", "PB8"),
             "btn.pin": await wire3d(p, STATE["btn"], "pin", "PA1")}
    await asyncio.sleep(0.5)
    w = await p.js("wiringOf()")
    i2c, dhtw = w.get("i2c") or {}, w.get("dht") or {}
    btns = [x if isinstance(x, str) else (x or {}).get("pin") for x in (w.get("buttons") or [])]
    report("2. Nối dây bằng click chân 3D: DHT PA0, LCD I2C1 PB8/PB9, nút PA1 -> vhal.json đúng",
           all(wires.values()) and dhtw.get("pin") == "PA0" and dhtw.get("type") == "DHT22" and i2c.get("bus") == "I2C1"
           and i2c.get("lcd1602") and "PA1" in btns, {"clicks": wires, "wiring": w})
    report("2. Click chân linh kiện để bắt đầu nối: cảnh 3D không dịch dưới con trỏ (chân board lệch ≤ 3 px)",
           JUMPS and max(JUMPS) <= 3, {"jump_px": JUMPS})
    await fit(p, top=False)
    # double-click board -> Code
    g = await grab_point(p, {"boardBody": True})
    await click(p, g["x"], g["y"], count=2)
    code = await p.js("({dock: !$('studio-dock').classList.contains('is-collapsed'), code: !$('dock-pane-code').hidden})")
    report("2. Double-click board mở dock ở tab Code", code["dock"] and code["code"], code)
    await p.js(f"(e => {{ e.focus(); e.value = {json.dumps(DHT_LCD_FW)}; e.dispatchEvent(new Event('input')); }})($('code-editor'))")
    await click_el(p, "#btn-dock-toggle")
    ok = await run_fw(p)
    lcd = await wait_for(p, "lcdRows()[0].startsWith('TEMP:') ? lcdRows() : null", 30)
    report("2. Run (Mô phỏng nhanh): LCD hiện nhiệt độ DHT22", ok and lcd, {"run": ok, "lcd": await p.js("lcdRows()"),
                                                                              "log": await p.js("$('compiler-log').textContent.slice(-400)")})
    # chọn DHT bằng click -> kéo thanh trượt nhiệt độ trong bảng thuộc tính bằng chuột
    g = await grab_point(p, {"inst": STATE["dht"]})
    await click(p, g["x"], g["y"])
    sl = "#dht-temp-slider"     # đang chạy: click DHT mở bảng nổi 3D (F2) có thanh trượt; bảng thuộc tính khi không có bảng nổi
    await asyncio.sleep(0.6)
    where = await p.js("(s => s ? (s.closest('#studio-inspector') ? 'inspector' : s.closest('#workbench-3d') ? 'popover3d' : 'other') : null)(document.querySelector('#dht-temp-slider'))")
    if os.environ.get("DEBUG"):
        print("  DEBUG sel", await p.js("({sel: S().selectedInstanceId || (S().selection || null), insp: !$('studio-inspector').hidden, title: $('inspector-title').textContent, live: $('inspector-live-controls').innerHTML.slice(0, 300), slider: !!document.querySelector('#dht-temp-slider'), where: (document.querySelector('#dht-temp-slider') || {closest: () => null}).closest('[id]')?.id})"), flush=True)
    v = await slider_to(p, sl, 33.5)
    want = None if v is None else f"TEMP: {int(abs(v))}.{round(abs(v) * 10) % 10} C"
    lcd2 = await wait_for(p, f"lcdRows()[0] === {json.dumps(want)} ? lcdRows() : null", 8) if want else None
    # giữ nút 3D (nhấn chuột lâu) -> BTN: DOWN
    bp = await grab_point(p, {"inst": STATE["btn"]})
    down = None
    if bp.get("visible"):
        await mouse(p, "mouseMoved", bp["x"], bp["y"], "none")
        await mouse(p, "mousePressed", bp["x"], bp["y"], "left", 1)
        down = await wait_for(p, "lcdRows()[1] === 'BTN: DOWN'", 4)
        await mouse(p, "mouseReleased", bp["x"], bp["y"], "left", 0)
    up = await wait_for(p, "lcdRows()[1] === 'BTN: UP'", 4)
    await shot(p, "f7_2_running.png")
    report("2. Click DHT khi đang chạy, kéo thanh trượt nhiệt độ bằng chuột -> LCD đổi theo; giữ nút 3D -> BTN: DOWN rồi UP",
           lcd2 and down and up, {"slider": v, "where": where, "want": want, "lcd": await p.js("lcdRows()"), "down": down, "up": up})
    print(f"  (thanh trượt DHT nằm ở: {where}; bảng thuộc tính có phần điều khiển: "
          f"{await p.js('!$(\"inspector-live-wrap\").hidden')})", flush=True)
    await stop_fw(p)


# ---------------------------------------------------------------- 3. tìm kiếm, nhóm, max
async def s3(p):
    parts = httpx.get(URL + "api/parts", timeout=10).json()
    await click_el(p, "#palette-search")
    await type_text(p, "lcd")
    found = await p.js("[...document.querySelectorAll('#part-library .palette-item')].filter(e => e.offsetParent).map(e => e.dataset.partType || e.dataset.visualRef || e.dataset.boardId || e.textContent.trim())")
    await p.js("(s => { s.select(); })($('palette-search'))")
    await key(p, "Delete")
    await asyncio.sleep(0.3)
    report("3. Gõ 'lcd' vào ô tìm: ra LCD 1602 + LCD 2004", "lcd1602" in found and "lcd2004" in found, found)
    groups = await p.js("Object.fromEntries([...document.querySelectorAll('#part-library .palette-group')].flatMap(g => [...g.querySelectorAll('[data-part-type]')].map(e => [e.dataset.partType, g.dataset.paletteGroup])))")
    wrong = {p_["type"]: (p_.get("category"), groups.get(p_["type"])) for p_ in parts["parts"] if groups.get(p_["type"]) != p_.get("category")}
    report(f"3. {len(parts['parts'])} part runtime nằm đúng nhóm category", not wrong, wrong)
    dim = await p.js("(b => ({dis: b.disabled, title: b.title}))(document.querySelector('#part-library [data-part-type=\"dht\"]'))")
    report("3. Đủ max (DHT 1) thì mục mờ, tooltip 'Đã đủ 1 (tối đa)'", dim["dis"] and "Đã đủ 1" in dim["title"], dim)


# ---------------------------------------------------------------- 4. kéo thả: Esc, thả ngoài, click thêm không đè
async def s4(p):
    n0 = await p.js("S().scene.instances.length")
    d = await p.js("stageAt(0.5, 0.5)")
    await palette_drag(p, '[data-part-type="led"]', (d["x"], d["y"]), esc=True)
    n1 = await p.js("S().scene.instances.length")
    a = await p.js("palRect('[data-part-type=\"led\"]')")
    await drag(p, (a["x"], a["y"]), (a["x"] + 30, a["y"] + 50))
    n2 = await p.js("S().scene.instances.length")
    report("4. Kéo LED vào bàn rồi Esc: hủy; thả ra ngoài bàn: hủy", n0 == n1 == n2, [n0, n1, n2])
    await click_el(p, '#part-library [data-part-type="led"]')
    led = await p.js("instOf('led')")
    ws = await p.js("""(l => { const W = id => window.__vhalScene3d.worldPose('inst', id);
        const me = W(l.id); return S().scene.instances.filter(i => i.id !== l.id).map(i => { const o = W(i.id);
        return me && o ? Math.round(Math.hypot(me.pos[0] - o.pos[0], me.pos[2] - o.pos[2])) : null; }); })(instOf('led'))""")
    report("4. Click mục LED: thêm vào chỗ trống, không đè vật khác (cách ≥ 20 mm)",
           led and ws and all(x is not None and x >= 20 for x in ws), {"led": led, "dist_mm": ws})
    STATE["led"] = led["id"] if led else None


# ---------------------------------------------------------------- 5. sắp xếp, lưu, tải lại, mở gần đây (F446)
async def s5(p):
    await close_inspector(p)
    await fit(p, top=False)
    before = await p.js("insts().find(i => i.type === 'lcd1602').pos")
    g = await grab_point(p, {"inst": STATE["lcd"]})
    await drag(p, (g["x"], g["y"]), (g["x"] + 60, g["y"] + 25))
    moved = await p.js("insts().find(i => i.type === 'lcd1602').pos")
    await key(p, "r")
    rot = await p.js(f"S().getInstance({json.dumps(STATE['lcd'])}).rot")
    snap = await p.js("sceneNoView()")
    await key(p, "z", ctrl=True)
    await key(p, "z", ctrl=True)
    undone = await p.js("insts().find(i => i.type === 'lcd1602').pos")
    await key(p, "y", ctrl=True)
    await key(p, "y", ctrl=True)
    redone = await p.js("sceneNoView()")
    report("5. Kéo LCD, R xoay 90°, Ctrl+Z ×2 về chỗ cũ, Ctrl+Y ×2 giống hệt",
           moved != before and rot in (90, -270) and undone == before and redone == snap,
           {"before": before, "moved": moved, "rot": rot, "undone": undone, "redo_eq": redone == snap})
    want = await p.js("({files: filesObj(), scene: sceneNoView(), board: ST().getActiveBoardId()})")
    await click_el(p, "#btn-project-save")
    await asyncio.sleep(0.8)
    await p.cmd("Page.reload", ignoreCache=False)
    await asyncio.sleep(1.5)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio)", 30)
    await p.js(H)
    empty = await p.js("ST().isEmptyTable() && S().scene.instances.length === 0")
    await click_el(p, "#btn-open-menu")
    await click_el(p, "#btn-open-recent")
    await wait_for(p, "S().scene.instances.length >= 4", 15)
    await asyncio.sleep(0.8)
    got = await p.js("({files: filesObj(), scene: sceneNoView(), board: ST().getActiveBoardId()})")
    diff = sorted(k for k in set(want["files"]) | set(got["files"])
                  if k != "scene.json" and want["files"].get(k) != got["files"].get(k))
    report("5. Lưu -> tải lại (bàn trống) -> Mở gần đây: board, mọi file, cảnh và dây giống hệt",
           empty and got["board"] == want["board"] and not diff and got["scene"] == want["scene"],
           {"empty_after_reload": empty, "board": got["board"], "diff_files": diff, "scene_eq": got["scene"] == want["scene"]})


# ---------------------------------------------------------------- 6. thay board + ngôn ngữ ESP32
async def s6(p):
    await close_inspector(p)
    p.dialogs.clear()
    d = await p.js("stageAt(0.5, 0.45)")
    await palette_drag(p, '[data-board-id^="esp32"]', (d["x"], d["y"]))
    await asyncio.sleep(0.8)
    # G1 (23.6): board thứ hai mở hộp thoại Thêm (mặc định) / Thay / Hủy thay cho confirm "Thay…" của F7
    modal = await p.js("""(m => m && !m.hidden ? {text: m.textContent.replace(/\\s+/g, ' ').trim().slice(0, 300),
        add: !!$('btn-board-choice-add'), replace: !!$('btn-board-choice-replace'), cancel: !!$('btn-board-choice-cancel')}
        : null)($('board-add-modal'))""")
    if modal:
        await click_el(p, "#btn-board-choice-replace")
        await asyncio.sleep(0.8)
    st = await p.js("""({board: ST().getActiveBoardId(), types: insts().map(i => i.type).sort(), multi: !!S().files.get('system.json'),
        errs: (S().issues || []).filter(i => i.level === 'error').length})""")
    report("6. Kéo ESP32 khi đã có F446: hộp thoại Thêm/Thay/Hủy; bấm Thay -> linh kiện còn đủ, dây chân STM32 bị đánh dấu lỗi",
           modal and modal["add"] and modal["replace"] and modal["cancel"] and "Thay" in modal["text"]
           and st["board"] == "esp32_arduino" and not st["multi"]
           and st["types"] == ["button", "dht", "lcd1602", "led"] and st["errs"] >= 1, {"modal": modal, "dialogs": p.dialogs, **st})
    await close_inspector(p)
    await fit(p)
    g = await grab_point(p, {"boardBody": True})
    await click(p, g["x"], g["y"])
    sel = "#inspector-esp32-lang"
    if await p.js(f"!!document.querySelector('{sel}')"):
        await click_el(p, sel)
        await p.js(f"(s => {{ s.value = 'esp32_idf'; s.dispatchEvent(new Event('change', {{bubbles: true}})); }})($('inspector-esp32-lang'))")
        await key(p, "Escape")
        await asyncio.sleep(0.5)
    st2 = await p.js("({board: ST().getActiveBoardId(), n: S().scene.instances.length})")
    report("6. Click board ESP32 -> bảng thuộc tính đổi Arduino -> ESP-IDF, giữ 4 linh kiện",
           st2["board"] == "esp32_idf" and st2["n"] == 4, st2)


# ---------------------------------------------------------------- 7. Mẫu & bài tập
async def s7(p):
    p.dialogs.clear()
    await click_el(p, "#btn-samples-menu")
    item = await p.js("(b => b ? rectOf(b) : null)([...document.querySelectorAll('#samples-examples-list .studio-menu-item')].find(b => (b.dataset.exampleName || b.textContent).includes('09_conveyor') && (b.dataset.board || b.textContent).match(/f446|F446|nucleo/i)) || [...document.querySelectorAll('#samples-examples-list .studio-menu-item')].find(b => (b.dataset.exampleName || b.textContent).includes('09_conveyor')))")
    if item:
        await click(p, item["x"], item["y"])
    await wait_for(p, "['motor','stepper','sr595','encoder','keypad'].every(t => instOf(t))", 15)
    await asyncio.sleep(0.8)
    st = await p.js("({board: ST().getActiveBoardId(), types: insts().map(i => i.type).sort(), unwired: insts().filter(i => !i.slot).map(i => i.type), wires: Object.keys(wiringOf())})")
    ok = await run_fw(p)
    boot = await wait_for(p, "serialText().includes('09_conveyor')", 20)
    await shot(p, "f7_7_conveyor.png")
    await stop_fw(p)
    report("7. Mẫu & bài tập -> 09_conveyor: cảnh đủ 5 part F6 đã nối dây, Run chạy",
           item and {"motor", "stepper", "sr595", "encoder", "keypad"} <= set(st["types"]) and not st["unwired"] and ok and boot,
           {**st, "run": ok, "boot": bool(boot), "dialogs": p.dialogs})
    await click_el(p, "#btn-samples-menu")
    item = await p.js("(b => b ? rectOf(b) : null)([...document.querySelectorAll('#samples-labs-list .studio-menu-item')].find(b => (b.dataset.labId || b.textContent).includes('lab09') || b.textContent.includes('khóa')))")
    if item:
        await click(p, item["x"], item["y"])
    await asyncio.sleep(1.0)
    tab = await p.js("!$('dock-tab-labs').hidden && !$('dock-pane-labs').hidden")
    board = await p.js("ST().getActiveBoardId()")
    sol_name = "nucleo.c" if board.startswith("nucleo") else ("esp32_arduino.ino" if board == "esp32_arduino" else None)
    sol_dir = os.path.join(REPO, "c-runtime", "labs", "lab09_door_lock", "solutions")
    cands = [f for f in os.listdir(sol_dir) if sol_name and f == sol_name] or \
            [f for f in os.listdir(sol_dir) if f.split(".")[0] in board or board.startswith(f.split(".")[0])]
    sol = open(os.path.join(sol_dir, cands[0]), encoding="utf-8").read() if cands else ""
    await p.js(f"ST().openDockTab('code'); (e => {{ e.value = {json.dumps(sol)}; e.dispatchEvent(new Event('input')); }})($('code-editor'))")
    await p.js("ST().openDockTab('labs')")
    await asyncio.sleep(0.4)
    await click_el(p, "#btn-grade")
    await asyncio.sleep(0.5)
    await wait_for(p, "!$('btn-grade').disabled", 300, 0.5)
    summ = await p.js("$('grade-summary').textContent.trim()")
    report("7. Mẫu & bài tập -> lab09: hiện tab Bài tập; dán lời giải, bấm Chấm bài -> 10/10",
           item and tab and "10 / 10" in summ, {"tab": tab, "board": board, "sol": cands, "summary": summ, "dialogs": p.dialogs})


# ---------------------------------------------------------------- 8. dự án E4 cũ
async def s8(p):
    d = os.path.join(REPO, "c-runtime", "examples", "nucleo_l476rg", "06_pet_feeder")
    orig = open(os.path.join(d, "vhal.json"), encoding="utf-8").read()
    zpath = os.path.join(OUT, "f7_old_feeder.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for root, _, fs in os.walk(d):
            for f in fs:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(d)))
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "ST().getActiveBoardId() === 'nucleo_l476rg' && S().scene.instances.length > 0", 20)
    await asyncio.sleep(1)
    got = await p.js("({vhal: S().files.get('vhal.json'), board: ST().getActiveBoardId(), types: insts().map(i => i.type).sort(), unwired: insts().filter(i => !i.slot).length})")
    ok = await run_fw(p)
    await stop_fw(p)
    report("8. Dự án E4 06_pet_feeder (zip) mở như trước: L476, vhal.json giữ nguyên từng byte, linh kiện đủ dây, Run được",
           got["vhal"] == orig and got["board"] == "nucleo_l476rg" and got["types"] and not got["unwired"] and ok,
           {**{k: v for k, v in got.items() if k != "vhal"}, "vhal_eq": got["vhal"] == orig, "run": ok})


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio"
                      " && document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))", 60)
    await p.js(H)
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s6", s6), ("s7", s7), ("s8", s8)):
        if os.environ.get("ONLY") and name not in os.environ["ONLY"].split(","):
            continue
        print(f"--- {name}", flush=True)
        try:
            await fn(p)
        except Exception:
            import traceback
            traceback.print_exc()
            report(f"{name}: lỗi script", False)
            try:
                await stop_fw(p)
            except Exception:
                pass
    report("Không lỗi JS", not p.errors, p.errors)


def run():
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    # Cổng CDP/port server còn bận = Chrome/uvicorn của lượt trước còn sót: báo ngay, không nối nhầm vào trang cũ
    for _port, _what in ((CDP, "Chrome headless (cổng debug)"), (PORT, "server")):
        try:
            httpx.get(f"http://127.0.0.1:{_port}/", timeout=0.5)
            sys.exit(f"Cổng {_port} đang bận: còn {_what} của lượt trước. Dừng tiến trình đó rồi chạy lại.")
        except httpx.HTTPError:
            pass
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)], cwd=REPO,
                           env=env, stdout=open(os.path.join(OUT, "server.log"), "w"), stderr=subprocess.STDOUT)
    prof = tempfile.mkdtemp(prefix="cdp-f7acc-")
    ch = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}",
                           "--no-first-run", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        tgt = None
        for _ in range(120):
            try:
                httpx.get(URL + "api/parts", timeout=1).raise_for_status()
                tgt = next(t for t in httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json() if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)

        async def go():
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                p = Page(ws)
                rd = asyncio.create_task(p.reader())
                try:
                    await main(p)
                except Exception:
                    import traceback
                    traceback.print_exc()
                    results.append(False)
                finally:
                    rd.cancel()
                    print("dialogs:", p.dialogs, flush=True)
        asyncio.run(go())
    finally:
        ch.terminate()
        if os.name == "nt":       # Chrome sinh nhiều tiến trình con: dừng cả cây để cổng debug trống cho lượt sau
            subprocess.run(["taskkill", "/PID", str(ch.pid), "/T", "/F"], capture_output=True)
        # python.exe của venv trên Windows là trình khởi chạy: terminate() chỉ dừng nó, server con + pool Renode
        # vẫn sống (đã gặp 2026-11-26). Dừng cả cây tiến trình.
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)
        srv.terminate()
        srv.wait(10)
        print(f"\n{sum(results)}/{len(results)} passed", flush=True)
        sys.exit(0 if results and all(results) else 1)


run()

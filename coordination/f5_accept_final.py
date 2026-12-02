"""Nghiệm thu F5 20.8 bằng chuột/phím thật của CDP: nhà thông minh trên tấm fomex (11 part mới, nối dây bằng click
chân 3D, click PIR trong 3D, thanh trượt lux/ppm), ESP32 Mô phỏng nhanh + QEMU (thư viện Arduino thật), robot dò line,
Blue Pill (Mô phỏng nhanh + Renode), chấm lab08 qua UI, giới hạn 8 nút / 4 ADC, tương thích vhal.json cũ.
Dùng: python coordination/f5_accept_final.py <repo> <Final.zip (không dùng, giữ cho cùng chữ ký)> <out_dir>"""
import asyncio, base64, io, json, math, os, subprocess, sys, tempfile, time, zipfile
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8017, 9467
URL = f"http://127.0.0.1:{PORT}/"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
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
  window.confirm = () => true;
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
window.fire = (el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true}));
                           el.dispatchEvent(new Event('change', {bubbles: true})); };
window.objIds = () => S().getObjects().map(o => o.id);
window.addPart = async (type) => { const b = document.querySelector(`[data-part-type="${type}"]`);
  if (!b || b.disabled) throw new Error('không thêm được ' + type); const before = S().scene.instances.map(i => i.id);
  b.click(); await sleep(300); return S().scene.instances.map(i => i.id).find(i => !before.includes(i)); };
window.addLib = async (sel) => { const b = document.querySelector(sel); if (!b) throw new Error('không có nút ' + sel);
  const before = objIds(); b.click(); await sleep(500); return objIds().find(i => !before.includes(i)) || null; };
window.sceneJson = () => S().files.get('scene.json') || null;
// scene.view (góc camera) cố ý không theo Undo/Redo -> so nội dung dựng, bỏ view
window.sceneNoView = () => { const t = sceneJson(); if (!t) return null; const o = JSON.parse(t); delete o.view; return JSON.stringify(o); };
window.att = (kind, id) => kind === 'board' ? ((S().scene.board || {}).attach || null)
  : kind === 'inst' ? (S().getInstance(id).attach || null) : (S().getObject(id).attach || null);
// gõ từng ô một như người dùng: bảng vẽ lại sau mỗi lần đổi nên phải tìm lại ô sau mỗi bước
window.dims = async (id, vals) => { let n = 0; for (let k = 0; k < vals.length; k++) { if (vals[k] == null) continue;
  const row = document.querySelector(`.wiring-object-row[data-object-id="${id}"]`);
  const ins = row ? [...row.querySelectorAll('.wiring-dim-input')] : []; if (!ins[k]) continue;
  ins[k].value = String(vals[k]); ins[k].dispatchEvent(new Event('change', {bubbles: true})); n++; await sleep(250); } return n; };
window.pickBoard = async (id) => { const s = $('board-select'); if (s.value !== id) { s.value = id;
  s.dispatchEvent(new Event('change')); await sleep(1500); } };
window.pickExample = async (sub) => { const s = $('example-select');
  const o = [...s.options].find(o => o.text.toLowerCase().includes(sub.toLowerCase()));
  if (!o) return null; s.value = o.value; s.dispatchEvent(new Event('change')); await sleep(1500); return o.text; };
window.rxTypes = () => [...new Set(__rx.map(m => m.type))];
window.last = (type, key) => { for (let i = __rx.length - 1; i >= 0; i--) { const m = __rx[i];
  if (m.type === type && (key === undefined || key(m))) return m; } return null; };
window.faceWorld = (id, local) => { const n = window.__vhalScene3d._instance.objectNodes.get(id);
  const g = n.localSpaceGroup || n.root; g.updateWorldMatrix(true, true);
  const v = g.localToWorld(new (g.position.constructor)(...local)); return [v.x, v.y, v.z]; };
'ok'
"""


async def shot(p, name):
    r = await p.cmd("Page.captureScreenshot", format="png")
    open(os.path.join(OUT, name), "wb").write(base64.b64decode(r["data"]))


async def wait_for(p, expr, timeout, step=0.5):
    t = time.time()
    while time.time() - t < timeout:
        v = await p.js(expr)
        if v:
            return v
        await asyncio.sleep(step)
    return None


async def press(p, kind, x, y):
    await p.cmd("Input.dispatchMouseEvent", type=kind, x=x, y=y, button="left",
                buttons=1 if kind == "mousePressed" else 0, clickCount=1)


async def uncover(p, x, y):
    """F7/G-F7-1: bảng thuộc tính nằm đè mép phải mặt bàn (canvas không co). Điểm sắp bấm nằm dưới bảng thì đóng bảng
    bằng chuột thật như người dùng; tọa độ cảnh không đổi nên điểm vẫn đúng."""
    r = await u1a_nav.cover(p, x, y)  # U1a: ngăn phải hoặc bảng thuộc tính cũ
    if r:
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=r[0], y=r[1], buttons=0)
        await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=r[0], y=r[1], button="left", buttons=1, clickCount=1)
        await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=r[0], y=r[1], button="left", buttons=0, clickCount=1)
        await asyncio.sleep(0.3)


async def click(p, x, y):
    await uncover(p, x, y)
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, buttons=0)
    await press(p, "mousePressed", x, y)
    await press(p, "mouseReleased", x, y)
    await asyncio.sleep(0.3)


KEYS = {"Delete": 46, "Escape": 27, "z": 90, "y": 89, "r": 82}


async def key(p, k, ctrl=False, wait=0.35):
    for t in ("keyDown", "keyUp"):
        await p.cmd("Input.dispatchKeyEvent", type=t, key=k, code=("Key" + k.upper()) if len(k) == 1 else k,
                    windowsVirtualKeyCode=KEYS[k], modifiers=2 if ctrl else 0)
    await asyncio.sleep(wait)


async def drag(p, a, b, steps=20, r_mid=False):
    await uncover(p, a[0], a[1])
    await uncover(p, b[0], b[1])
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=a[0], y=a[1], buttons=0)
    await press(p, "mousePressed", *a)
    for i in range(1, steps + 1):
        x = a[0] + (b[0] - a[0]) * i / steps
        y = a[1] + (b[1] - a[1]) * i / steps
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left", buttons=1)
        await asyncio.sleep(0.02)
        if r_mid and i == steps * 2 // 3:
            await key(p, "r", wait=0.05)
    for _ in range(3):   # dừng tại đích vài nhịp như người thật để bóng xem trước ổn định
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=b[0], y=b[1], button="left", buttons=1)
        await asyncio.sleep(0.05)
    await press(p, "mouseReleased", *b)
    await asyncio.sleep(0.4)


async def pos(p, target):
    return await p.js(f"window.__vhalScene3d.screenPos({json.dumps(target)})")


async def wp(p, kind, i=None):
    return await p.js(f"window.__vhalScene3d.worldPose({json.dumps(kind)}, {json.dumps(i)})")


async def fit(p):
    await p.js("document.getElementById('btn-3d-fit').click()")
    await asyncio.sleep(0.6)


async def top(p, on=True):
    cur = await p.js("document.getElementById('btn-3d-top').getAttribute('aria-pressed') === 'true'")
    if cur != on:
        await p.js("document.getElementById('btn-3d-top').click()")
        await asyncio.sleep(0.5)


async def grab_point(p, target):
    """Điểm nắm được trên thân vật: screenPos, nếu bị dây/vật khác che thì dò quanh tâm."""
    a = await pos(p, target)
    if not a["x"]:
        return a
    if "inst" in target:
        kind, k, want = "instBody", "instId", target["inst"]
    elif "boardBody" in target:
        kind, k, want = "boardBody", None, None
    else:
        kind, k, want = "object", "objId", target["object"]
    for dx, dy in [(0, 0)] + [(dx, dy) for r in (6, 12, 20, 30, 44, 60) for dx in (-r, 0, r) for dy in (-r, 0, r) if dx or dy]:
        x, y = a["x"] + dx, a["y"] + dy
        u = await p.js(f"(() => {{ const h = window.__vhalScene3d._instance._pickAtClient({x}, {y});"
                       " return h ? (h.object.userData || {}) : null; })()")
        if u and u.get("hitKind") == kind and (k is None or u.get(k) == want):
            return {"x": x, "y": y, "visible": True, "probed": [dx, dy]}
    return dict(a, visible=False)


async def drag_onto(p, src, dst, r_mid=False):
    a, b = await grab_point(p, src), await pos(p, dst)
    if not (a["visible"] and b["x"] and b["y"]):
        print("  không kéo được", src, "->", dst, a, b, flush=True)
        return False
    await drag(p, (a["x"], a["y"]), (b["x"], b["y"]), r_mid=r_mid)
    return True


def near(a, b, tol):
    return a is not None and b is not None and all(abs(x - y) <= tol for x, y in zip(a, b))


def sub(a, b):
    return [x - y for x, y in zip(a, b)]


def qangle(q1, q2):
    d = abs(sum(x * y for x, y in zip(q1, q2)))
    return math.degrees(2 * math.acos(min(1.0, d)))


async def surf_ok(p, kind, i, obj, local, tol=3.0):
    a = await p.js(f"att({json.dumps(kind)}, {json.dumps(i)})")
    ok = bool(a) and a.get("object") == obj and "at" in a and near(a["at"][::2], local[::2], tol) \
        and near(a.get("normal"), [0, 1, 0], 0.01)
    return ok, a


async def export_zip(p, name):
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    path = os.path.join(OUT, name)
    open(path, "wb").write(bytes(b))
    return path


async def open_zip(p, path):
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(path)], nodeId=node["nodeId"])
    await asyncio.sleep(2.5)
    await wait_for(p, "!!(window.__vhalScene3d.ready)", 30)


async def analyze(p):
    files = await p.js("[...S().files.entries()].map(([path, content]) => ({path, content}))")
    board = await p.js("$('board-select').value")
    an = httpx.post(URL + "api/project/analyze", json={"files": files, "board": board}, timeout=60).json()
    return (an.get("analysis") or {}).get("scene") or {}


async def run_fw(p, timeout=180):
    await p.js("__rx.length = 0; $('btn-run').click()")
    return await wait_for(p, "$('fw-status-text').dataset.state === 'running'", timeout)


async def stop_fw(p):
    await p.js("$('btn-stop').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'stopped'", 30)


async def to3d(p):
    await p.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click(); $('btn-view-3d').click()")
    await wait_for(p, "!!(window.__vhalScene3d.ready && window.__vhalScene3d.mode === '3d')", 30)
    await p.js("$('workbench-3d').scrollIntoView({behavior:'instant', block:'center'})")
    await asyncio.sleep(0.4)


SAVED = {}

F5_H = r"""
window.addType = async (type) => { const b = document.querySelector(`#part-library [data-part-type="${type}"]`);
  if (!b) throw new Error('thư viện không có ' + type); if (b.disabled) return null;
  const before = S().scene.instances.map(i => i.id); b.click(); await sleep(300);
  return S().scene.instances.map(i => i.id).find(i => !before.includes(i)) || null; };
window.inst = id => S().getInstance(id);
window.wiringOf = () => (JSON.parse(S().files.get('vhal.json') || '{}').wiring) || {};
window.setAdcPhys = (ch, v) => { const s = document.querySelectorAll('#adc-bank .adc-slider')[ch]; fire(s, v); };
window.relayState = i => { /* F7 G-F7-2: widget của linh kiện đang chọn nằm ở bảng thuộc tính, không ở #led-bank */ const e = document.querySelector(`#led-bank .led-slot[data-pin="${i}"], #inspector-live-controls .led-slot[data-pin="${i}"]`); return e ? e.dataset.relayState || null : null; };
window.lcdRows = () => [0, 1, 2, 3].map(i => ($('lcd-display').dataset['row' + i] || '').replace(/\s+$/, ''));
window.lastTone = () => { const m = last('tone'); return m ? m.freq : null; };
window.setRtc = t => { fire($('ds3231-input'), t); $('btn-ds3231-set').click(); };
window.serialSend = t => { fire($('serial-input'), t); $('serial-form').requestSubmit(); };
window.engine = e => { const b = $('btn-engine-' + e); if (b && !b.hidden) b.click(); return b ? b.getAttribute('aria-pressed') : null; };
window.serialText = () => $('serial-output').textContent;
'ok'
"""


async def wire3d(p, inst, role, board_pin):
    a, b = await pos(p, {"inst": inst, "role": role}), await pos(p, {"board": board_pin})
    if not (a["visible"] and b["visible"]):
        await fit(p)
        a, b = await pos(p, {"inst": inst, "role": role}), await pos(p, {"board": board_pin})
    if a["visible"] and b["visible"]:
        await click(p, a["x"], a["y"])
        await click(p, b["x"], b["y"])
        return True
    print("  không click được", inst, role, board_pin, a, b, flush=True)
    return False


async def wait_js(p, expr, timeout, step=0.3):
    return await wait_for(p, expr, timeout, step)


# ---------------------------------------------------------------- 1. nhà thông minh trên tấm fomex (F446)
async def s1(p):
    await p.js(F5_H)
    await p.js("pickBoard('nucleo_f446re')")
    ex = await p.js("pickExample('08_smart_home')")
    await to3d(p)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    ids = {}
    for t in ("pir", "ldr", "mq2", "relay", "lcd2004", "ds1307", "buzzer"):
        ids[t] = await p.js(f"addType('{t}')")
    report("1. Lấy PIR, LDR, MQ-2, relay, LCD 2004, DS1307, còi từ thư viện", ex and all(ids.values()), {"ex": ex, **ids})
    await top(p)
    await fit(p)
    plan = [(ids["pir"], "pin", "PA10"), (ids["ldr"], "pin", "PA0"), (ids["mq2"], "pin", "PA1"),
            (ids["relay"], "pin", "PB5"), (ids["buzzer"], "pin", "PB4"),
            (ids["lcd2004"], "sda", "PB9"), (ids["lcd2004"], "scl", "PB8"),
            (ids["ds1307"], "sda", "PB9"), (ids["ds1307"], "scl", "PB8")]
    clicked = [await wire3d(p, *x) for x in plan]
    await asyncio.sleep(0.6)
    w = await p.js("wiringOf()")
    i2c = w.get("i2c") or {}
    ok = (all(clicked) and w.get("buttons") == [{"pin": "PA10", "active_low": False}] and w.get("adc") == ["PA0", "PA1"]
          and w.get("leds") == ["PB5"] and w.get("buzzer") == "PB4" and i2c.get("bus") == "I2C1"
          and i2c.get("lcd2004") in (39, "0x27") and i2c.get("ds1307") in (104, "0x68"))
    report("1. Nối dây bằng click chân 3D: vhal.json đúng (PIR là nút active_low false, LDR/MQ-2 là ADC, relay là LED)",
           ok, {"clicked": clicked, "wiring": w})
    panel = await p.js("addLib('[data-material-preset=\"foam-300x200\"]')")
    await fit(p)
    spots = {"board": [-70, 5, 0], "pir": [60, 5, -70], "ldr": [100, 5, -70], "mq2": [60, 5, -25], "relay": [100, 5, -25],
             "lcd2004": [80, 5, 25], "ds1307": [60, 5, 70], "buzzer": [110, 5, 70]}
    res = {"board": (await drag_onto(p, {"boardBody": True}, {"object": panel, "local": spots["board"]}),)
           + await surf_ok(p, "board", None, panel, spots["board"], tol=4)}
    for t in ("pir", "ldr", "mq2", "relay", "lcd2004", "ds1307", "buzzer"):
        res[t] = (await drag_onto(p, {"inst": ids[t]}, {"object": panel, "local": spots[t]}),) \
            + await surf_ok(p, "inst", ids[t], panel, spots[t], tol=4)
    report("1. Kéo board + 7 linh kiện lên tấm fomex 300×200", all(v[0] and v[1] for v in res.values()), res)
    await top(p, False)
    await fit(p)
    ok_run = await run_fw(p)
    await wait_js(p, "lcdRows()[1].startsWith('Anh sang')", 15)
    await p.js("setRtc('2026-11-22T19:30:00')")
    await p.js("setAdcPhys(0, 20)")
    await p.js("setAdcPhys(1, 200)")
    rows0 = await wait_js(p, "(r => r[0].startsWith('19:30:0') && r[1] === 'Anh sang: 20 lux' ? r : null)(lcdRows())", 6)
    report("1. Run: LCD 2004 4 hàng, hàng 0 theo giờ DS1307 vừa đặt, hàng 1 theo thanh trượt lux",
           ok_run and rows0, {"running": ok_run, "rows": await p.js("lcdRows()")})
    g = await grab_point(p, {"inst": ids["pir"]})
    await click(p, g["x"], g["y"])                      # click PIR trong 3D: có người (giữ)
    closed = await wait_js(p, "relayState(0) === 'closed' && lcdRows()[2] === 'Den: BAT'", 4)
    await shot(p, "f5_1_smart_home.png")
    g = await grab_point(p, {"inst": ids["pir"]})
    await click(p, g["x"], g["y"])                      # hết người
    t0 = time.time()
    opened = await wait_js(p, "relayState(0) === 'open' && lcdRows()[2] === 'Den: TAT'", 9)
    dt = time.time() - t0
    report("1. Click PIR trong 3D lúc tối (20 lux): relay đóng, 'Den: BAT'; hết người -> sau ~5 s relay mở",
           closed and opened and 3.5 <= dt <= 8.5, {"closed": closed, "opened": opened, "after_s": round(dt, 1),
                                                    "rows": await p.js("lcdRows()")})
    await p.js("setAdcPhys(1, 2000)")
    gas = await wait_js(p, "lastTone() === 2000 && lcdRows()[3] === 'CANH BAO GAS'", 4)
    await p.js("setAdcPhys(1, 300)")
    calm = await wait_js(p, "lastTone() === 0 && lcdRows()[3].startsWith('Gas:')", 4)
    report("1. Kéo MQ-2 lên 2000 ppm: còi 2 kHz + 'CANH BAO GAS'; 300 ppm thì tắt", gas and calm,
           {"tone": await p.js("lastTone()"), "rows": await p.js("lcdRows()")})
    await stop_fw(p)
    sc = await analyze(p)
    report("1. scene.json lưu đúng type (pir/ldr/mq2/relay/lcd2004/ds1307) và runtime ok",
           sc.get("ok") and {i["type"] for i in json.loads(await p.js("sceneJson()"))["instances"]}
           >= {"pir", "ldr", "mq2", "relay", "lcd2004", "ds1307"}, sc)


# ---------------------------------------------------------------- 2. ESP32: Mô phỏng nhanh + QEMU, thư viện thật
async def s2(p):
    await p.js(F5_H)
    await p.js("pickBoard('esp32_arduino')")
    ex = await p.js("pickExample('08_smart_home')")
    await to3d(p)
    res = {}
    for eng in ("native", "emulator"):
        await p.js(f"engine('{eng}')")
        await asyncio.sleep(0.4)
        ok_run = await run_fw(p, 240)
        got = await wait_js(p, "lcdRows()[1].startsWith('Anh sang')", 60 if eng == "emulator" else 15)
        await p.js("setRtc('2026-11-22T19:30:00')")
        await p.js("setAdcPhys(0, 3926)")        # vhal.json của ví dụ: kênh ADC là biến trở thường (giá trị ADC thô) -> 20 lux
        rows = await wait_js(p, "(r => r[0].startsWith('19:30:') && r[0].endsWith('22/11') && r[1] === 'Anh sang: 20 lux' ? r : null)(lcdRows())",
                             12)
        badge = await p.js("($('fw-status-badge') || {}).textContent || ''")
        res[eng] = {"running": ok_run, "lcd": rows or await p.js("lcdRows()"), "badge": badge, "boot": bool(got)}
        await stop_fw(p)
    report("2. ESP32 08_smart_home (LiquidCrystal_I2C 20×4 + RTClib RTC_DS1307): Mô phỏng nhanh và QEMU đều hiện 4 hàng, giờ DS1307 đúng",
           ex and all(r["running"] and isinstance(r["lcd"], list) and r["lcd"][1] == "Anh sang: 20 lux" for r in res.values()),
           res)


LINE_FW = r"""#include "main.h"
/* Robot dò line tối giản (F5 20.8 mục 3): 2 cảm biến TCRT5000 (LOW = thấy vạch đen), 2 relay (kích mức thấp) thay
   cho 2 motor. Thấy vạch bên nào thì dừng bánh bên đó (relay mở), còn lại chạy (relay đóng). */
static void init_pin(GPIO_TypeDef *port, uint16_t pin, uint32_t mode)
{
  GPIO_InitTypeDef g = {0};
  g.Pin = pin; g.Mode = mode; g.Pull = GPIO_PULLUP; g.Speed = GPIO_SPEED_FREQ_LOW;
  HAL_GPIO_Init(port, &g);
}
int main(void)
{
  HAL_Init();
  __HAL_RCC_GPIOA_CLK_ENABLE();
  __HAL_RCC_GPIOB_CLK_ENABLE();
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5 | GPIO_PIN_10, GPIO_PIN_SET);
  init_pin(GPIOB, GPIO_PIN_5, GPIO_MODE_OUTPUT_PP);
  init_pin(GPIOB, GPIO_PIN_10, GPIO_MODE_OUTPUT_PP);
  init_pin(GPIOA, GPIO_PIN_10, GPIO_MODE_INPUT);
  init_pin(GPIOB, GPIO_PIN_3, GPIO_MODE_INPUT);
  while (1) {
    int left_line = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10) == GPIO_PIN_RESET;
    int right_line = HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_3) == GPIO_PIN_RESET;
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_5, left_line ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_GPIO_WritePin(GPIOB, GPIO_PIN_10, right_line ? GPIO_PIN_SET : GPIO_PIN_RESET);
    HAL_Delay(10);
  }
}
"""


# ---------------------------------------------------------------- 3. robot dò line (F446)
async def s3(p):
    await p.js(F5_H)
    await p.js("pickBoard('nucleo_f446re')")
    await p.js("pickExample('01_blink_button')")
    await to3d(p)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    ids = {k: await p.js(f"addType('{t}')") for k, t in (("l", "line"), ("r", "line"), ("ml", "relay"), ("mr", "relay"))}
    await top(p)
    await fit(p)
    clicked = [await wire3d(p, ids["l"], "pin", "PA10"), await wire3d(p, ids["r"], "pin", "PB3"),
               await wire3d(p, ids["ml"], "pin", "PB5"), await wire3d(p, ids["mr"], "pin", "PB10")]
    w = await p.js("wiringOf()")
    report("3. Robot dò line: 2 TCRT5000 (active_low true) + 2 relay nối bằng click chân 3D",
           all(clicked) and w.get("buttons") == [{"pin": "PA10", "active_low": True}, {"pin": "PB3", "active_low": True}]
           and w.get("leds") == ["PB5", "PB10"], {"clicked": clicked, "wiring": w})
    await p.js(f"setCode({json.dumps(LINE_FW)})")
    await top(p, False)
    await fit(p)
    ok_run = await run_fw(p)
    both = await wait_js(p, "relayState(0) === 'closed' && relayState(1) === 'closed'", 6)
    if not both:
        print("  relay lúc đầu:", await p.js("({r: [relayState(0), relayState(1)], gpio: __rx.filter(m => m.type === 'gpio').slice(-6), "
                                            "slots: [...document.querySelectorAll('#led-bank .led-slot')].map(e => ({pin: e.dataset.pin, rs: e.dataset.relayState || null}))})"), flush=True)
    g = await grab_point(p, {"inst": ids["l"]})
    await click(p, g["x"], g["y"])                     # cảm biến trái thấy vạch
    left = await wait_js(p, "relayState(0) === 'open' && relayState(1) === 'closed'", 3)
    g = await grab_point(p, {"inst": ids["l"]})
    await click(p, g["x"], g["y"])
    g = await grab_point(p, {"inst": ids["r"]})
    await click(p, g["x"], g["y"])                     # phải thấy vạch
    right = await wait_js(p, "relayState(0) === 'closed' && relayState(1) === 'open'", 3)
    await stop_fw(p)
    report("3. Run: không vạch -> 2 relay đóng; click line trái -> relay trái mở; line phải -> relay phải mở",
           ok_run and both and left and right, {"run": ok_run, "both": both, "left": left, "right": right})


# ---------------------------------------------------------------- 4. Blue Pill (Mô phỏng nhanh + Renode)
async def s4(p):
    await p.js(F5_H)
    await p.js("pickBoard('bluepill_f103')")
    ex = await p.js("pickExample('01_blink_uart')")
    await to3d(p)
    res = {}
    for eng in ("native", "emulator"):
        await p.js(f"engine('{eng}')")
        await asyncio.sleep(0.4)
        await p.js("$('serial-output').textContent = ''")
        ok_run = await run_fw(p, 240)
        boot = await wait_js(p, "serialText().includes('Blue Pill @ 72 MHz')", 60)
        blink = await wait_js(p, "__rx.filter(m => m.type === 'gpio' && m.pin === 0).length >= 3", 10)
        await p.js("serialSend('on')")
        on = await wait_js(p, "serialText().includes('LED: SANG')", 10)
        await asyncio.sleep(1.2)
        lv = await p.js("(last('gpio', m => m.pin === 0) || {}).val")
        res[eng] = {"run": ok_run, "boot": bool(boot), "blink": bool(blink), "on": bool(on), "pc13": lv}
        if eng == "native":
            await shot(p, "f5_4_bluepill.png")
        await stop_fw(p)
    report("4. Blue Pill 01_blink_uart: 72 MHz qua USART1, LED PC13 nháy, 'on' -> PC13 = 0 (kích thấp) — Mô phỏng nhanh và Renode",
           ex and all(r["run"] and r["boot"] and r["blink"] and r["on"] and r["pc13"] == 0 for r in res.values()), res)


# ---------------------------------------------------------------- 5. lab08 chấm qua UI
async def s5(p):
    await p.js(F5_H)
    await p.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.5)
    out = {}
    sol = open(os.path.join(REPO, "c-runtime", "labs", "lab08_smart_home", "solutions", "nucleo.c"), encoding="utf-8").read()
    bad = open(os.path.join(REPO, "c-runtime", "labs", "lab08_smart_home", "wrong", "no_gas.c"), encoding="utf-8").read()
    for eng, name, code in (("native", "sol", sol), ("native", "no_gas", bad), ("emulator", "sol", sol)):
        await p.js(f"engine('{eng}')")
        await p.js("document.querySelector('.lab-card[data-lab-id=\"lab08_smart_home\"]').click()")
        await asyncio.sleep(0.6)
        await p.js(f"setCode({json.dumps(code)})")
        r = await p.js("""(async()=>{ const en=!$('btn-grade').disabled; $('btn-grade').click(); const t=performance.now();
           await sleep(150); while($('btn-grade').disabled && performance.now()-t<300000) await sleep(250);
           return {enabled: en, s: Math.round((performance.now()-t)/1000), summary: $('grade-summary').textContent.trim(),
                   fails: [...document.querySelectorAll('.grade-test-item.is-fail .grade-test-failure')].map(e => e.textContent.slice(0, 200)).slice(0, 3),
                   err: ($('compiler-log') || {}).textContent ? $('compiler-log').textContent.slice(-300) : ''}; })()""")
        out[f"{eng}/{name}"] = r
    report("5. Lab08 qua UI: lời giải 10/10 (Mô phỏng nhanh + Renode), bài sai no_gas 8/10",
           "10 / 10" in out["native/sol"]["summary"] and "10 / 10" in out["emulator/sol"]["summary"]
           and "8 / 10" in out["native/no_gas"]["summary"], out)
    await p.js("engine('native')")


# ---------------------------------------------------------------- 6. giới hạn + 7. tương thích
async def s6(p):
    await p.js(F5_H)
    await p.js("pickBoard('nucleo_f446re')")
    await p.js("pickExample('01_blink_button')")
    await to3d(p)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    got = []
    for t in ("button", "button", "pir", "line", "obstacle", "reed", "pir", "line"):
        got.append(await p.js(f"addType('{t}')"))
    st = await p.js("""(() => { const b = document.querySelector('#part-library [data-part-type="pir"]');
        const r = document.querySelector('#part-library [data-part-type="reed"]');
        return {pirDisabled: !!(b && b.disabled), reedDisabled: !!(r && r.disabled), text: b ? b.textContent : null,
                n: S().scene.instances.filter(i => ['button','pir','line','obstacle','reed'].includes(i.type)).length}; })()""")
    report("6. 8 nút/cảm biến số (chung khóa buttons) thêm được; thứ 9 bị khóa ở thư viện (8/8)",
           all(got) and st["n"] == 8 and st["pirDisabled"] and st["reedDisabled"] and "8/8" in (st["text"] or "").replace(" ", ""), st)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.5)
    for t in ("ldr", "soil", "mq2", "rain"):
        await p.js(f"addType('{t}')")
    a5 = await p.js("""(() => { const b = document.querySelector('#part-library [data-part-type="pot"]'); return !!(b && b.disabled); })()""")
    report("6. 4 cảm biến analog dùng hết 4 kênh ADC; biến trở thứ 5 bị khóa", a5, a5)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.5)
    r = httpx.post(URL + "api/wiring/check", json={"board": "nucleo_f446re", "wiring": {"i2c": {"bus": "I2C1", "lcd1602": 39,
                   "lcd2004": 63, "ds3231": 104, "ds1307": 104}}}, timeout=30).json()
    slots = {i.get("slot") for i in r.get("issues", []) if i.get("level") == "error"}
    report("6. LCD 1602 + 2004, DS3231 + DS1307 cùng lúc -> lỗi ở cả 4 slot",
           not r.get("ok") and {"i2c.lcd1602", "i2c.lcd2004", "i2c.ds3231", "i2c.ds1307"} <= slots, r.get("issues"))
    # 7. dự án cũ có vhal.json: mở ra không đổi một byte
    d = os.path.join(REPO, "c-runtime", "examples", "nucleo_l476rg", "06_pet_feeder")
    orig = open(os.path.join(d, "vhal.json"), encoding="utf-8").read()
    zpath = os.path.join(OUT, "f5_old_feeder.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for root, _, fs in os.walk(d):
            for f in fs:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(d)))
    await open_zip(p, zpath)
    got = await p.js("S().files.get('vhal.json')")
    report("7. Dự án E4 (06_pet_feeder, có vhal.json) mở ra: vhal.json giữ nguyên từng byte, board L476",
           got == orig and await p.js("$('board-select').value") == "nucleo_l476rg", {"eq": got == orig})


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=1600, height=1500, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await p.js(H)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && $('board-select').options.length > 3)", 60)
    await p.js("window.setCode = c => { const e=$('code-editor'); e.value=c; e.dispatchEvent(new Event('input')); }; 'ok'")
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s6", s6)):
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
    prof = tempfile.mkdtemp(prefix="cdp-f5acc-")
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
        if os.name == "nt":  # venv python.exe là trình khởi chạy: dừng cả cây, không sót server con + pool Renode
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)
        srv.terminate()
        srv.wait(10)
        print(f"\n{sum(results)}/{len(results)} passed", flush=True)
        sys.exit(0 if results and all(results) else 1)


run()

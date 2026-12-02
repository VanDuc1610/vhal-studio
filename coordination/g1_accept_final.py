"""Nghiệm thu G1 (PROJECT_SPEC 23.8) bằng chuột/phím thật của CDP: thêm board thứ hai (hộp thoại Thêm/Thay/Hủy), Undo/Redo;
dựng F446 + DHT22 + LCD và ESP32 + nút + servo chỉ bằng kéo từ bảng + click chân 3D, từ chối nối chéo board; Run tất cả,
hai board không ảnh hưởng nhau; Stop/Run từng board bằng chuột phải; Serial "Tất cả" + gửi theo board; Renode + Mô phỏng
nhanh cùng lúc, board thứ hai Firmware thật -> 409; xuất zip -> tải lại -> mở zip giống hệt; ví dụ 01_two_boards; dự án
một board không có system.json.
Dùng: python coordination/g1_accept_final.py <repo> <Final.zip (không dùng)> <out_dir>   (ONLY=s1,s2 để chạy riêng)"""
import asyncio, base64, io, json, os, subprocess, sys, tempfile, time, zipfile
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8020, 9470
URL = f"http://127.0.0.1:{PORT}/"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
W, H_ = 1440, 900
EX = os.path.join(REPO, "c-runtime", "examples_multi", "01_two_boards")
CODE_MAIN = open(os.path.join(EX, "main.c"), encoding="utf-8").read()
CODE_ESP = open(os.path.join(EX, "esp32_1", "esp32_1.ino"), encoding="utf-8").read()
CROSS = "Một linh kiện chỉ nối với một board. Nối giữa hai board sẽ có ở G2."
EMU409 = "Hiện chỉ một board chạy Firmware thật cùng lúc"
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
  window.__rx = []; window.__tx = [];
  const W = window.WebSocket;
  window.WebSocket = function (...a) {
    const ws = new W(...a);
    const send = ws.send.bind(ws);
    ws.send = (d) => { try { window.__tx.push(JSON.parse(d)); } catch (_) {} return send(d); };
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
window.insts = () => S().scene.instances.map(i => ({id: i.id, type: i.type, slot: i.slot, node: i.node || null}));
window.instOf = t => S().scene.instances.find(i => i.type === t) || null;
window.nodes = () => S().nodes().map(n => ({id: n.id, name: n.name, board: n.board, dir: n.dir}));
window.filesObj = () => Object.fromEntries([...S().files.entries()].sort());
window.sceneNoView = () => { const t = S().files.get('scene.json'); if (!t) return null; const o = JSON.parse(t); delete o.view; return JSON.stringify(o); };
window.rectOf = sel => { const e = typeof sel === 'string' ? document.querySelector(sel) : sel; if (!e) return null;
  e.scrollIntoView({block: 'nearest', behavior: 'instant'}); const r = e.getBoundingClientRect();
  if (!r.width || !r.height) return null; return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height, l: r.left, t: r.top}; };
window.palRect = sel => { const e = document.querySelector('#part-library ' + sel); if (!e) return null; e.scrollIntoView({block: 'center', behavior: 'instant'}); return rectOf(e); };
window.stageAt = (fx, fy) => { const r = document.querySelector('#workbench-3d canvas').getBoundingClientRect();
  return {x: r.left + r.width * fx, y: r.top + r.height * fy}; };
window.ctxItemRect = txt => { const m = document.querySelector('#workbench-3d .wb3d-context-menu'); if (!m || m.hidden) return null;
  const b = [...m.querySelectorAll('.wb3d-ctx-item')].find(b => b.textContent.includes(txt)); return b ? rectOf(b) : null; };
window.nst = n => ST().getNodeStatus(n);
window.hex2s = h => { let s = ''; for (let i = 0; i < h.length; i += 2) s += String.fromCharCode(parseInt(h.substr(i, 2), 16)); return s.replace(/\s+$/, ''); };
window.lcdOf = n => { for (let i = __rx.length - 1; i >= 0; i--) { const m = __rx[i];
  if (m.type === 'lcd' && (m.node || 'main') === n) return m.rows.map(hex2s); } return null; };
window.servoOf = n => { for (let i = __rx.length - 1; i >= 0; i--) { const m = __rx[i];
  if (m.type === 'servo' && (m.node || 'main') === n && m.id === 0) return m.us; } return null; };
window.toastText = () => (document.querySelector('.wb3d-toast') || {}).textContent || '';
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


async def uncover(p, x, y):
    """Bảng thuộc tính nằm đè mép phải (G-F7-1): điểm sắp bấm trên cảnh nằm dưới bảng thì đóng bảng bằng chuột."""
    r = await u1a_nav.cover(p, x, y)  # U1a: ngăn phải hoặc bảng thuộc tính cũ
    if r:
        await click(p, r[0], r[1], canvas=False)


async def click(p, x, y, button="left", count=1, hold=0.06, canvas=True):
    if canvas:
        await uncover(p, x, y)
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
        sel, r = await u1a_nav.find(p, sel, lambda x, y: click(p, x, y, canvas=False))
    if not r:
        print("  không thấy", sel, flush=True)
        return False
    await click(p, r["x"], r["y"], canvas=False)
    return True


async def drag(p, a, b, steps=16):
    await uncover(p, b[0], b[1])
    await mouse(p, "mouseMoved", a[0], a[1], "none")
    await mouse(p, "mousePressed", a[0], a[1], "left", 1)
    for i in range(1, steps + 1):
        await mouse(p, "mouseMoved", a[0] + (b[0] - a[0]) * i / steps, a[1] + (b[1] - a[1]) * i / steps, "left", 1)
        await asyncio.sleep(0.02)
    for _ in range(3):
        await mouse(p, "mouseMoved", b[0], b[1], "left", 1)
        await asyncio.sleep(0.05)
    await mouse(p, "mouseReleased", b[0], b[1], "left", 0)
    await asyncio.sleep(0.5)


KEYS = {"Delete": 46, "Escape": 27, "Enter": 13, "z": 90, "y": 89}


async def key(p, k, ctrl=False, wait=0.4):
    for t in ("keyDown", "keyUp"):
        await p.cmd("Input.dispatchKeyEvent", type=t, key=k, code=("Key" + k.upper()) if len(k) == 1 else k,
                    windowsVirtualKeyCode=KEYS[k], modifiers=2 if ctrl else 0, text="\r" if (k == "Enter" and t == "keyDown") else "")
    await asyncio.sleep(wait)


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


async def palette_drag(p, sel, dst):
    a = await p.js(f"palRect({json.dumps(sel)})")
    if not a:
        print("  bảng không có", sel, flush=True)
        return False
    await drag(p, (a["x"], a["y"]), (dst[0], dst[1]))
    return True


async def body(p, node):
    """Điểm nắm được trên thân board của node (dò quanh screenPos tới khi trúng boardBody đúng node)."""
    a = await pos(p, {"node": node, "boardBody": True})
    if not a or not a.get("x"):
        return None
    for dx, dy in [(0, 0)] + [(dx, dy) for r in (8, 16, 28) for dx in (-r, 0, r) for dy in (-r, 0, r) if dx or dy]:
        x, y = a["x"] + dx, a["y"] + dy
        u = await p.js(f"(() => {{ const h = SC()._pickAtClient({x}, {y}); return h ? {{k: h.object.userData.hitKind, n: h.object.userData.nodeId}} : null; }})()")
        if u and u.get("k") == "boardBody" and (u.get("n") or "main") == node:
            return (x, y)
    u = await p.js(f"(() => {{ const h = SC()._pickAtClient({a['x']}, {a['y']}); return h ? h.object.userData : null; }})()")
    print(f"  thân board {node}: không trúng boardBody có nodeId={node}; tại screenPos trúng {json.dumps(u, default=str)[:300]}", flush=True)
    return (a["x"], a["y"])


async def inst_point(p, inst):
    """Điểm trúng đúng thân linh kiện `inst` (dò quanh screenPos; linh kiện đặt sát nhau có thể che nhau)."""
    a = await pos(p, {"inst": inst})
    if not a or not a.get("x"):
        return None
    for dx, dy in [(0, 0)] + [(dx, dy) for r in (5, 10, 16, 24) for dx in (-r, 0, r) for dy in (-r, 0, r) if dx or dy]:
        x, y = a["x"] + dx, a["y"] + dy
        u = await p.js(f"(() => {{ const h = SC()._pickAtClient({x}, {y}); return h ? h.object.userData : null; }})()")
        if u and u.get("instId") == inst and u.get("hitKind") in ("instBody", "instSubInteract"):
            return (x, y)
    print("  không trúng thân linh kiện", inst, flush=True)
    return (a["x"], a["y"])


async def wire(p, inst, role, node, pin):
    a = await pos(p, {"inst": inst, "role": role})
    if not (a and a.get("visible")):
        await fit(p, top=True)
        a = await pos(p, {"inst": inst, "role": role})
    await click(p, a["x"], a["y"])
    b = await pos(p, {"node": node, "pin": pin})
    if not (b and b.get("visible")):
        print("  chân board không thấy", node, pin, b, flush=True)
        return False
    await click(p, b["x"], b["y"])
    return True


async def ctx(p, node, item):
    xy = await body(p, node)
    await click(p, xy[0], xy[1], button="right")
    r = await p.js(f"ctxItemRect({json.dumps(item)})")
    if not r:
        await key(p, "Escape")
        return False
    await click(p, r["x"], r["y"], canvas=False)
    return True


async def set_select(p, sel, value):
    """Chọn trong ô select của bảng thuộc tính: click mở bằng chuột, chọn giá trị (CDP không mở được danh sách gốc)."""
    if not await click_el(p, sel):
        return False
    await p.js(f"(s => {{ s.value = {json.dumps(value)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); }})(document.querySelector({json.dumps(sel)}))")
    await key(p, "Escape")
    return True


async def slider_to(p, sel, value):
    info = await p.js(f"(() => {{ const s = document.querySelector({json.dumps(sel)}); if (!s) return null; const r = rectOf(s);"
                      f" return r && {{...r, min: +s.min, max: +s.max}}; }})()")
    if not info:
        return None
    frac = (value - info["min"]) / (info["max"] - info["min"])
    await click(p, info["l"] + 8 + frac * (info["w"] - 16), info["y"], canvas=False)
    return await p.js(f"+document.querySelector({json.dumps(sel)}).value")


async def paste_code(p, node, code):
    """Double-click board -> dock Code mở thư mục node -> dán code vào editor."""
    xy = await body(p, node)
    await uncover(p, xy[0], xy[1])
    await mouse(p, "mouseMoved", xy[0], xy[1], "none")
    await mouse(p, "mousePressed", xy[0], xy[1], "left", 1, 1)
    await mouse(p, "mouseReleased", xy[0], xy[1], "left", 0, 1)
    under = await p.js(f"(e => e ? (e.id || e.tagName) + ' in-inspector=' + !!e.closest('#studio-inspector') : null)(document.elementFromPoint({xy[0]}, {xy[1]}))")
    print(f"  sau click 1 lên board {node} tại {xy}: dưới con trỏ = {under}", flush=True)
    await mouse(p, "mousePressed", xy[0], xy[1], "left", 1, 2)
    await mouse(p, "mouseReleased", xy[0], xy[1], "left", 0, 2)
    await asyncio.sleep(0.6)
    await shot(p, f"g1_dblclick_{node}.png")
    active = await p.js("(t => t ? t.dataset.path : null)(document.querySelector('#editor-tabs .editor-tab.active'))")
    print(f"  double-click board {node}: tab đang mở = {active}", flush=True)
    await p.js(f"(e => {{ e.focus(); e.value = {json.dumps(code)}; e.dispatchEvent(new Event('input')); }})($('code-editor'))")
    await asyncio.sleep(0.6)
    return active


STATE = {}


# ---------------------------------------------------------------- 1. thêm board thứ hai, Undo/Redo
async def s1(p):
    d = await p.js("stageAt(0.33, 0.5)")
    await palette_drag(p, '[data-board-id="nucleo_f446re"]', (d["x"], d["y"]))
    await close_inspector(p)
    await fit(p)
    # thả ESP32 lên MẶT BÀN TRỐNG cạnh F446 (thả trúng mặt board thì nó bị gắn chồng lên board, như F4 gắn lên bề mặt)
    mb = await body(p, "main")
    d = None
    for dx in range(160, 700, 30):
        x, y = mb[0] + dx, mb[1]
        u = await p.js(f"(() => {{ const r = document.querySelector('#workbench-3d canvas').getBoundingClientRect();"
                       f" if ({x} > r.right - 300) return 'out'; const h = SC()._pickAtClient({x}, {y}); return h ? h.object.userData.hitKind || 'mesh' : null; }})()")
        if u is None or u == "table":
            d = {"x": x, "y": y}
            break
    if d is None:
        d = await p.js("stageAt(0.62, 0.8)")
    await palette_drag(p, '[data-board-id^="esp32"]', (d["x"], d["y"]))
    modal = await wait_for(p, """(m => m && !m.hidden ? {add: ($('btn-board-choice-add') || {}).textContent, replace: ($('btn-board-choice-replace') || {}).textContent,
        cancel: !!$('btn-board-choice-cancel'), focus: document.activeElement && document.activeElement.id} : null)($('board-add-modal'))""", 5)
    await shot(p, "g1_1_add_dialog.png")
    if modal:
        await click_el(p, "#btn-board-choice-add")
        await asyncio.sleep(0.8)
    st = await p.js("({nodes: nodes(), system: !!S().files.get('system.json'), sv: JSON.parse(S().files.get('scene.json') || '{}').schema_version})")
    report("1. Kéo F446 rồi ESP32: hộp thoại Thêm (mặc định) / Thay / Hủy; bấm Thêm -> 2 board, có system.json, scene v4",
           modal and "Thêm" in (modal["add"] or "") and "Thay" in (modal["replace"] or "") and modal["cancel"]
           and [n["board"] for n in st["nodes"]] == ["nucleo_f446re", "esp32_arduino"] and st["system"] and st["sv"] == 4,
           {"modal": modal, **st})
    await close_inspector(p)
    await fit(p)
    labels = await p.js("""(() => { const out = {}; for (const [id, v] of SC().boardNodes) { const g = v && v.isObject3D ? v : (v.group || v.root);
        let n = 0; if (g) g.traverse(o => { if (o.isSprite && o.renderOrder === 998) n++; }); out[id] = n; } return out; })()""")
    sep = await p.js("(a => a.map(n => (S().getBoardSceneEntry(n.id) || {})))(nodes())")
    report("1. Mỗi board có nhãn tên node nổi trong 3D; hai board đặt rời nhau trên bàn (ESP32 không bị gắn lên F446)",
           labels and labels.get("main") == 1 and labels.get("esp32_1") == 1
           and not any((e.get("attach") or {}) for e in sep), {"labels": labels, "boards": sep})
    await key(p, "z", ctrl=True)
    u = await p.js("({n: nodes().length, system: !!S().files.get('system.json')})")
    await key(p, "y", ctrl=True)
    r = await p.js("({n: nodes().length, system: !!S().files.get('system.json')})")
    report("1. Ctrl+Z về 1 board (không system.json) trong một bước; Ctrl+Y lại 2 board",
           u == {"n": 1, "system": False} and r == {"n": 2, "system": True}, {"undo": u, "redo": r})


# ---------------------------------------------------------------- 2. dựng hai mạch, từ chối nối chéo
async def s2(p):
    await close_inspector(p)
    await fit(p, top=True)
    mb, eb = await body(p, "main"), await body(p, "esp32_1")
    spots = {"dht": (mb[0] - 150, mb[1] - 70), "lcd1602": (mb[0] - 150, mb[1] + 80),
             "button": (eb[0] + 150, eb[1] - 70), "servo": (eb[0] + 150, eb[1] + 80)}
    for t, xy in spots.items():
        await close_inspector(p)
        await palette_drag(p, f'[data-part-type="{t}"]', xy)
    ids = {t: (await p.js(f"(i => i && i.id)(instOf({json.dumps(t)}))")) for t in spots}
    report("2. Kéo DHT22 + LCD 1602 cạnh F446, nút + servo cạnh ESP32 từ bảng linh kiện", all(ids.values()), ids)
    STATE.update(ids)
    await close_inspector(p)
    await fit(p, top=True)
    w = {"dht": await wire(p, ids["dht"], "pin", "main", "PA0"),
         "lcd.sda": await wire(p, ids["lcd1602"], "sda", "main", "PB9"),
         "lcd.scl": await wire(p, ids["lcd1602"], "scl", "main", "PB8")}
    await wire(p, ids["dht"], "pin", "esp32_1", "GPIO13")          # nối chéo: phải bị từ chối
    toast = await p.js("toastText()")
    dht = await p.js(f"(i => ({{node: i.node, slot: i.slot}}))(S().getInstance({json.dumps(ids['dht'])}))")
    report("2. Nối chân DHT (đã ở F446) sang chân ESP32 -> bị từ chối, báo đúng câu 23.6, DHT vẫn ở F446",
           CROSS in toast and dht == {"node": "main", "slot": "dht"}, {"toast": toast, "dht": dht})
    w["btn"] = await wire(p, ids["button"], "pin", "esp32_1", "GPIO4")
    w["servo"] = await wire(p, ids["servo"], "pin", "esp32_1", "GPIO18")
    got = await p.js("insts()")
    want = {"dht": ("main", "dht"), "lcd1602": ("main", "i2c.lcd1602"), "button": ("esp32_1", "buttons.0"), "servo": ("esp32_1", "servo.0")}
    ok = all(any(i["type"] == t and (i["node"], i["slot"]) == v for i in got) for t, v in want.items())
    await fit(p, top=False)
    await shot(p, "g1_2_two_boards.png")
    report("2. Nối dây bằng click chân 3D: DHT PA0 + LCD PB8/PB9 thuộc main, nút GPIO4 + servo GPIO18 thuộc esp32_1",
           all(w.values()) and ok, {"clicks": w, "insts": got})
    # nút ESP32 kéo lên, nhấn = LOW (code dùng INPUT_PULLUP): cấu hình active_low ở bảng thuộc tính
    xy = await inst_point(p, ids["button"])
    await click(p, xy[0], xy[1])
    al = await p.js("(e => e ? {tag: e.tagName, type: e.type, val: e.type === 'checkbox' ? e.checked : e.value, opts: e.options ? [...e.options].map(o => [o.value, o.textContent]) : null} : null)(document.querySelector('#studio-inspector [data-inspector-prop=\"active_low\"]'))")
    print("  ô active_low của nút:", al, flush=True)
    if al and al["tag"] == "SELECT":
        val = next((o[0] for o in al["opts"] or [] if o[0] in ("true", "1") or "thấp" in o[1].lower() or "low" in o[1].lower()), "true")
        await set_select(p, '#studio-inspector [data-inspector-prop="active_low"]', val)
    elif al and al["type"] == "checkbox" and not al["val"]:
        await click_el(p, '#studio-inspector [data-inspector-prop="active_low"]')
    await close_inspector(p)


# ---------------------------------------------------------------- 3. code + Run tất cả, hai board độc lập
async def s3(p):
    await fit(p)
    tabs = [await paste_code(p, "main", CODE_MAIN), await paste_code(p, "esp32_1", CODE_ESP)]
    f = await p.js("Object.fromEntries(window.__vhalProjectDebug.getFiles().map(f => [f.path, f.content]))")
    placed = {"main": any("Tram nhiet do" in v for k, v in f.items() if "/" not in k),
              "esp32_1": any("esp32_1 (ESP32)" in v for k, v in f.items() if k.startswith("esp32_1/"))}
    await click_el(p, "#btn-dock-toggle")
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    both = await wait_for(p, "nst('main') === 'running' && nst('esp32_1') === 'running'", 120)
    badge = await p.js("$('fw-status-text').textContent")
    lcd0 = await wait_for(p, "(l => l && l[0].startsWith('TEMP:') ? l : null)(lcdOf('main'))", 20)
    report("3. Double-click từng board -> dán code đúng thư mục node; Run -> cả hai chạy, huy hiệu theo node, LCD main hiện nhiệt độ",
           all(placed.values()) and both and "main" in badge and "esp32_1" in badge and lcd0,
           {"placed": placed, "tabs": tabs, "files": sorted(f), "both": both, "badge": badge, "lcd": lcd0,
            "log": (await p.js("$('compiler-log').textContent"))[-400:]})
    await asyncio.sleep(0.5)
    sv0 = await p.js("servoOf('esp32_1')")
    dht = await inst_point(p, STATE["dht"])
    await click(p, dht[0], dht[1])
    await asyncio.sleep(0.5)
    v = await slider_to(p, "#dht-temp-slider", 33.5)
    if v is None:
        print("  DHT slider:", await p.js("""(s => ({exists: !!s, where: s && (s.closest('[id]') || {}).id, inInsp: !!(s && s.closest('#studio-inspector')),
            vis: s ? s.getBoundingClientRect().width : null, sel: S().selectedInstanceId, active: S().activeNodeId,
            live: $('inspector-live-controls').innerHTML.slice(0, 120), inspHidden: $('studio-inspector').hidden}))(document.querySelector('#dht-temp-slider'))"""), flush=True)
    want = None if v is None else f"TEMP: {int(abs(v))}.{round(abs(v) * 10) % 10} C"
    lcd1 = await wait_for(p, f"(l => l && l[0] === {json.dumps(want)} ? l : null)(lcdOf('main'))", 8) if want else None
    sv1 = await p.js("servoOf('esp32_1')")
    report("3. Kéo thanh trượt DHT (board main) bằng chuột -> LCD main đổi; servo ESP32 không đổi",
           lcd1 and sv1 == sv0, {"slider": v, "want": want, "lcd": await p.js("lcdOf('main')"), "servo": [sv0, sv1]})
    await close_inspector(p)
    bx, by = await inst_point(p, STATE["button"])
    lcd_before = await p.js("lcdOf('main')")
    await uncover(p, bx, by)
    await mouse(p, "mouseMoved", bx, by, "none")
    await mouse(p, "mousePressed", bx, by, "left", 1)
    await asyncio.sleep(0.15)
    await mouse(p, "mouseReleased", bx, by, "left", 0)
    s90 = await wait_for(p, "(u => u !== null && Math.abs(u - 1500) <= 30 ? u : null)(servoOf('esp32_1'))", 6)
    if not s90:
        print("  nút ESP32:", await p.js(f"""({{btn_tx: __tx.filter(m => m.type === 'btn').slice(-4),
            vhal: (window.__vhalProjectDebug.getFiles().find(f => f.path === 'esp32_1/vhal.json') || {{}}).content,
            props: (S().getPartDef('button').props || []).map(p => p.field), uart: __rx.filter(m => m.type === 'uart_tx' && m.node === 'esp32_1').map(m => m.text).join('').slice(-200)}})"""), flush=True)
    await shot(p, "g1_3_running.png")
    report("3. Nhấn nút 3D của ESP32 -> servo ESP32 quay 90°; LCD main không bị ảnh hưởng",
           s90 and (await p.js("lcdOf('main')"))[0] == lcd_before[0],
           {"servo_us": await p.js("servoOf('esp32_1')"), "lcd": [lcd_before, await p.js("lcdOf('main')")]})


# ---------------------------------------------------------------- 4. Stop/Run từng board
async def s4(p):
    await close_inspector(p)
    ok = await ctx(p, "esp32_1", "Stop board này")
    st = await wait_for(p, "nst('esp32_1') === 'stopped' ? [nst('main'), nst('esp32_1')] : null", 15)
    dht = await inst_point(p, STATE["dht"])
    await click(p, dht[0], dht[1])
    await asyncio.sleep(0.4)
    v = await slider_to(p, "#dht-temp-slider", 20.0)
    want = None if v is None else f"TEMP: {int(abs(v))}.{round(abs(v) * 10) % 10} C"
    lcd = await wait_for(p, f"(l => l && l[0] === {json.dumps(want)} ? l : null)(lcdOf('main'))", 8) if want else None
    report("4. Chuột phải ESP32 -> Stop board này: ESP32 dừng, F446 vẫn chạy và LCD vẫn theo DHT",
           ok and st == ["running", "stopped"] and lcd, {"menu": ok, "status": st, "lcd": await p.js("lcdOf('main')"), "want": want})
    await close_inspector(p)
    ok = await ctx(p, "esp32_1", "Run board này")
    st = await wait_for(p, "nst('esp32_1') === 'running' ? [nst('main'), nst('esp32_1')] : null", 60)
    report("4. Chuột phải ESP32 -> Run board này: ESP32 chạy lại, F446 không bị khởi động lại",
           ok and st == ["running", "running"], {"menu": ok, "status": st})


# ---------------------------------------------------------------- 5. Serial theo board
async def s5(p):
    await click_el(p, "#dock-tab-serial")
    await asyncio.sleep(0.5)
    opts = await p.js("[...$('serial-node-select').options].map(o => ({v: o.value, t: o.textContent}))")
    allv = next((o["v"] for o in opts if "Tất cả" in o["t"]), None)
    await set_select(p, "#serial-node-select", allv)
    await wait_for(p, "$('serial-output').textContent.length > 0", 5)
    await asyncio.sleep(1.5)
    txt = await p.js("$('serial-output').textContent")
    names = await p.js("nodes().map(n => n.name || n.id)")
    pref = {n: (f"[{n}]" in txt) for n in names}
    await set_select(p, "#serial-node-select", "esp32_1")
    await click_el(p, "#serial-input")
    await p.cmd("Input.insertText", text="ping")
    await key(p, "Enter")
    tx = await p.js("__tx.filter(m => m.type === 'uart_rx').slice(-1)[0] || null")
    await shot(p, "g1_5_serial.png")
    report("5. Serial 'Tất cả' có dòng của cả hai board kèm tiền tố tên; chọn esp32_1 rồi gửi -> uart_rx có node esp32_1",
           allv is not None and all(pref.values()) and tx and tx.get("node") == "esp32_1" and "ping" in tx.get("text", ""),
           {"opts": opts, "prefix": pref, "tx": tx, "tail": txt[-300:]})
    await click_el(p, "#btn-dock-toggle")


# ---------------------------------------------------------------- 6. Firmware thật: Renode + Mô phỏng nhanh, 409
async def s6(p):
    await click_el(p, "#btn-stop")
    await wait_for(p, "nst('main') !== 'running' && nst('esp32_1') !== 'running'", 30)
    await close_inspector(p)
    xy = await body(p, "main")
    await click(p, xy[0], xy[1])
    e1 = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    both = await wait_for(p, "nst('main') === 'running' && nst('esp32_1') === 'running'", 240)
    lcd = await wait_for(p, "(l => l && l[0].startsWith('TEMP:') ? l : null)(lcdOf('main'))", 90)
    report("6. F446 Firmware thật (Renode) + ESP32 Mô phỏng nhanh chạy cùng lúc; LCD main hiện nhiệt độ",
           e1 and both and lcd, {"engine_set": e1, "status": [await p.js("nst('main')"), await p.js("nst('esp32_1')")], "lcd": lcd})
    xy = await body(p, "esp32_1")
    await click(p, xy[0], xy[1])
    e2 = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    ok = await ctx(p, "esp32_1", "Run board này")
    msg = await wait_for(p, f"document.body.innerText.includes({json.dumps(EMU409)})", 30)
    st = await p.js("[nst('main'), nst('esp32_1')]")
    report("6. Board thứ hai xin Firmware thật -> thông báo 409 rõ ràng; F446 trên Renode vẫn chạy",
           e2 and ok and msg and st[0] == "running", {"menu": ok, "msg": msg, "status": st})
    await click_el(p, "#btn-stop")
    await wait_for(p, "nst('main') !== 'running' && nst('esp32_1') !== 'running'", 60)
    for n in ("main", "esp32_1"):                       # trả về Mô phỏng nhanh cho các mục sau
        xy = await body(p, n)
        await click(p, xy[0], xy[1])
        await set_select(p, "#inspector-node-engine", "native")
        await close_inspector(p)


# ---------------------------------------------------------------- 7. zip -> tải lại -> mở; ví dụ 01_two_boards
async def s7(p):
    want = await p.js("({files: filesObj(), scene: sceneNoView(), nodes: nodes()})")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "g1_two_boards.zip")
    open(zpath, "wb").write(bytes(b))
    with zipfile.ZipFile(zpath) as z:
        names = sorted(z.namelist())
        sysj = json.loads(z.read([n for n in names if n.endswith("system.json")][0])) if any(n.endswith("system.json") for n in names) else None
        scv = json.loads(z.read([n for n in names if n.endswith("scene.json")][0])).get("schema_version") if any(n.endswith("scene.json") for n in names) else None
    report("7. Xuất zip: system.json 2 node, file F446 ở gốc, ESP32 trong esp32_1/, scene.json v4",
           sysj and [n["id"] for n in sysj["nodes"]] == ["main", "esp32_1"] and any(n.startswith("esp32_1/") or "/esp32_1/" in n for n in names)
           and scv == 4, {"names": names, "system": sysj, "scene_v": scv})
    await p.cmd("Page.reload", ignoreCache=False)
    await asyncio.sleep(2)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio)", 30)
    await p.js(H)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "nodes().length === 2 && S().scene.instances.length >= 4", 20)
    await asyncio.sleep(1)
    got = await p.js("({files: filesObj(), scene: sceneNoView(), nodes: nodes()})")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json" and want["files"].get(k) != got["files"].get(k))
    report("7. Tải lại trang -> mở zip: board, tên node, mọi file, cảnh và dây giống hệt",
           got["nodes"] == want["nodes"] and not diff and got["scene"] == want["scene"],
           {"nodes": got["nodes"], "diff": diff, "scene_eq": got["scene"] == want["scene"]})
    await click_el(p, "#btn-samples-menu")
    item = await p.js("rectOf(document.querySelector(\"#samples-examples-list [data-example-multi='true']\") || [...document.querySelectorAll('#samples-examples-list .studio-menu-item')].find(b => b.textContent.includes('01_two_boards')))")
    if item:
        await click(p, item["x"], item["y"], canvas=False)
    await wait_for(p, "nodes().length === 2 && insts().length >= 4", 15)
    await asyncio.sleep(0.8)
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    both = await wait_for(p, "nst('main') === 'running' && nst('esp32_1') === 'running'", 120)
    lcd = await wait_for(p, "(l => l && l[0].startsWith('TEMP:') ? l : null)(lcdOf('main'))", 20)
    report("7. Mẫu & bài tập -> 01_two_boards: dựng 2 board + 4 linh kiện, Run tất cả chạy, LCD main hiện nhiệt độ",
           item and both and lcd, {"nodes": await p.js("nodes()"), "insts": await p.js("insts()"), "lcd": lcd})
    await click_el(p, "#btn-stop")
    await wait_for(p, "nst('main') !== 'running' && nst('esp32_1') !== 'running'", 30)


# ---------------------------------------------------------------- 8. dự án một board giữ nguyên
async def s8(p):
    d = os.path.join(REPO, "c-runtime", "examples", "nucleo_l476rg", "06_pet_feeder")
    orig = open(os.path.join(d, "vhal.json"), encoding="utf-8").read()
    zpath = os.path.join(OUT, "g1_old_feeder.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for root, _, fs in os.walk(d):
            for f in fs:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(d)))
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "ST().getActiveBoardId() === 'nucleo_l476rg' && nodes().length === 1", 20)
    await asyncio.sleep(1)
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    with zipfile.ZipFile(io.BytesIO(bytes(b))) as z:
        names = z.namelist()
        vh = z.read([n for n in names if n.endswith("vhal.json")][0]).decode("utf-8")
        sc = [n for n in names if n.endswith("scene.json")]
        scv = json.loads(z.read(sc[0])).get("schema_version") if sc else None
    report("8. Dự án một board (zip E4 cũ): xuất lại không có system.json, scene ≤ v3, vhal.json giữ nguyên từng byte",
           not any(n.endswith("system.json") for n in names) and (scv is None or scv <= 3) and vh == orig,
           {"names": names, "scene_v": scv, "vhal_eq": vh == orig})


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
    prof = tempfile.mkdtemp(prefix="cdp-g1acc-")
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
        if os.name == "nt":      # venv python.exe là trình khởi chạy: dừng cả cây (server con + pool Renode)
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)
        srv.terminate()
        srv.wait(10)
        print(f"\n{sum(results)}/{len(results)} passed", flush=True)
        sys.exit(0 if results and all(results) else 1)


run()

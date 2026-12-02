"""Nghiệm thu G2 (PROJECT_SPEC 24.6) bằng chuột/phím thật của CDP: thả ESP32 trúng F446 -> đặt cạnh (G-G1-1); DHT/LED/servo
+ 4 dây giữa board chỉ bằng click chân 3D (UART PA9/PA10 <-> GPIO16/17, GND, PB0 -> GPIO27), Undo/Redo; bảng thuộc tính
'PA9 · USART1 TX', 2D, tab Đấu dây, kéo via; lỗi đấu (chân đang dùng) khóa Run, xóa GND -> cảnh báo; code 02_uart_link + Run:
UART hai chiều, servo, ngắt GPIO, link_status; lệch baud 9600 đúng câu, sửa lại thì chạy; Firmware thật -> 409; zip -> tải lại
-> mở giống hệt; ví dụ 02_uart_link trong Mẫu & bài tập.
Dùng: python coordination/g2_accept_final.py <repo> <Final.zip (không dùng)> <out_dir>   (ONLY=s1,s2 để chạy riêng)"""
import asyncio, base64, io, json, os, subprocess, sys, tempfile, time, zipfile
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8021, 9471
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
    """Ngăn phải (U1a: Thuộc tính/Code/Serial) nằm đè mép phải: điểm sắp bấm trên cảnh nằm dưới ngăn thì đóng ngăn bằng chuột."""
    r = await u1a_nav.cover(p, x, y)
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
    await u1a_nav.close_drawer(p, lambda x, y: click(p, x, y, canvas=False))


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
        x, y = round(a["x"] + dx), round(a["y"] + dy)   # click/dblclick làm tròn tọa độ: dò đúng điểm nguyên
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
    """Click chọn board, dò lại điểm trúng thân board (chọn board làm cáp vẽ lại), double-click -> dock Code mở thư mục
    node -> dán code. Tab mở không thuộc node thì KHÔNG dán (tránh ghi đè nhầm file board khác)."""
    xy = await body(p, node)
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.4)
    xy = await body(p, node)
    await uncover(p, xy[0], xy[1])
    await mouse(p, "mouseMoved", xy[0], xy[1], "none")
    for c in (1, 2):
        await mouse(p, "mousePressed", xy[0], xy[1], "left", 1, c)
        await mouse(p, "mouseReleased", xy[0], xy[1], "left", 0, c)
    await asyncio.sleep(0.6)
    await shot(p, f"g2_dblclick_{node}.png")
    active = await p.js("(t => t ? t.dataset.path : null)(document.querySelector('#editor-tabs .editor-tab.active'))")
    mine = active and ((node == "main" and "/" not in active) or active.startswith(node + "/"))
    print(f"  double-click board {node} tại {xy}: tab đang mở = {active}", flush=True)
    if not mine:
        hit = await p.js(f"(h => h ? h.object.userData : null)(SC()._pickAtClient({xy[0]}, {xy[1]}))")
        print(f"  !! tab không thuộc {node}, không dán; pick tại điểm = {json.dumps(hit, default=str)[:300]}", flush=True)
        return active
    await p.js(f"(e => {{ e.focus(); e.value = {json.dumps(code)}; e.dispatchEvent(new Event('input')); }})($('code-editor'))")
    await asyncio.sleep(0.6)
    return active


STATE = {}


EX = os.path.join(REPO, "c-runtime", "examples_multi", "02_uart_link")
CODE_MAIN = open(os.path.join(EX, "main.c"), encoding="utf-8").read()
CODE_ESP = open(os.path.join(EX, "esp32_1", "esp32_1.ino"), encoding="utf-8").read()
EMU409 = "Dây nối giữa các board hiện chỉ chạy ở Mô phỏng nhanh"
MISMATCH = "main USART1 115200 8N1 ≠ esp32_1 UART2 9600 8N1: mạch thật sẽ nhận sai ký tự"
NOGND = "Thiếu dây GND chung giữa esp32_1 và main"
LINKS = [("main", "PA9", "esp32_1", "GPIO16"), ("esp32_1", "GPIO17", "main", "PA10"),
         ("main", "GND", "esp32_1", "GND"), ("main", "PB0", "esp32_1", "GPIO27")]

H2 = r"""
window.serOf = n => __rx.filter(m => m.type === 'uart_tx' && (m.node || 'main') === n).map(m => m.text).join('');
window.lk = id => (S().links().find(l => l.id === id) || null);
window.sysLinks = () => (JSON.parse(S().files.get('system.json') || '{}').links || []);
window.sceneLinks = () => (JSON.parse(S().files.get('scene.json') || '{}').links || []);
window.rep = () => S().systemReport || {};
window.pill = () => ($('system-link-status-pill') || {}).textContent || '';
window.insp = () => ({open: !$('studio-inspector').hidden, title: ($('inspector-title') || {}).textContent || '',
  body: ($('inspector-body') || {}).textContent || '', msg: ($('inspector-link-message') || {}).textContent || '',
  st: (($('inspector-link-status') || {}).dataset || {}).linkState || '', err: ($('inspector-link-error') || {}).textContent || '',
  warn: ($('inspector-link-warning') || {}).textContent || ''});
'ok'
"""


async def link_pin(p, na, pa, nb, pb):
    """Click chân board A rồi chân board B (chuột thật)."""
    for _ in range(2):
        a = await pos(p, {"node": na, "pin": pa})
        if a and a.get("visible"):
            break
        await fit(p, top=True)
    if not (a and a.get("visible")):
        print("  chân không thấy", na, pa, a, flush=True)
        return False
    await click(p, a["x"], a["y"])
    b = await pos(p, {"node": nb, "pin": pb})
    if not (b and b.get("visible")):
        print("  chân không thấy", nb, pb, b, flush=True)
        await key(p, "Escape")
        return False
    await click(p, b["x"], b["y"])
    await asyncio.sleep(0.3)
    return True


async def click_link(p, lid):
    a = await pos(p, {"link": lid})
    if not (a and a.get("visible")):
        await fit(p, top=True)
        a = await pos(p, {"link": lid})
    if not (a and a.get("visible")):
        return False
    await click(p, a["x"], a["y"])
    await asyncio.sleep(0.4)
    return await p.js(f"S().selectedLinkId === {json.dumps(lid)}")


async def part_wire(p, inst, node, pin):
    role = await p.js(f"(n => n ? [...n.pinMeshes.keys()][0] : null)(SC().instanceNodes.get({json.dumps(inst)}))")
    return await wire(p, inst, role, node, pin)


async def sys_settled(p, timeout=8):
    """Chờ UI nhận kết quả /api/project/system mới (số dây trong report = số dây trong system.json)."""
    return await wait_for(p, "(r => Array.isArray(r.links) || Array.isArray(r.errors))(rep()) && "
                             "((rep().links || []).length + new Set((rep().errors || []).map(e => (e.match(/^dây '([^']+)'/) || [])[1]).filter(Boolean)).size) >= sysLinks().length", timeout)


# ---------------------------------------------------------------- 1. hai board, thả trúng board -> đặt cạnh (G-G1-1)
async def s1(p):
    d = await p.js("stageAt(0.33, 0.5)")
    await palette_drag(p, '[data-board-id="nucleo_f446re"]', (d["x"], d["y"]))
    await close_inspector(p)
    await fit(p)
    mb = await body(p, "main")
    await palette_drag(p, '[data-board-id^="esp32"]', mb)          # thả trúng giữa mặt F446
    if await wait_for(p, "(m => m && !m.hidden)($('board-add-modal'))", 5):
        await click_el(p, "#btn-board-choice-add")
        await asyncio.sleep(0.8)
    st = await p.js("({nodes: nodes().map(n => n.board), b: nodes().map(n => S().getBoardSceneEntry(n.id) || {})})")
    pa, pb = (st["b"] + [{}, {}])[:2]
    dist = None
    if pa.get("pos") and pb.get("pos"):
        dist = ((pa["pos"][0] - pb["pos"][0]) ** 2 + (pa["pos"][1] - pb["pos"][1]) ** 2) ** 0.5
    report("1. G-G1-1: thả ESP32 trúng giữa F446 -> 2 board, ESP32 nằm trên mặt bàn cạnh F446 (không gắn lên board)",
           st["nodes"] == ["nucleo_f446re", "esp32_arduino"] and not pb.get("attach") and dist and dist >= 40,
           {**st, "dist": dist})
    await close_inspector(p)
    await fit(p, top=True)


# ---------------------------------------------------------------- 2. linh kiện + 4 dây giữa board bằng click chân
async def s2(p):
    await close_inspector(p)
    await fit(p, top=True)
    mb, eb = await body(p, "main"), await body(p, "esp32_1")
    spots = {"dht": (mb[0] - 150, mb[1] - 80), "led": (mb[0] - 150, mb[1] + 90), "servo": (eb[0] + 150, eb[1] + 90)}
    for t, xy in spots.items():
        await close_inspector(p)
        await palette_drag(p, f'[data-part-type="{t}"]', xy)
    ids = {t: (await p.js(f"(i => i && i.id)(instOf({json.dumps(t)}))")) for t in spots}
    STATE.update(ids)
    await close_inspector(p)
    await fit(p, top=True)
    w = {"dht": await part_wire(p, ids["dht"], "main", "PA0"), "led": await part_wire(p, ids["led"], "main", "PA5"),
         "servo": await part_wire(p, ids["servo"], "esp32_1", "GPIO18")}
    got = await p.js("insts()")
    report("2. DHT22 -> main PA0, LED -> main PA5, servo -> esp32_1 GPIO18 bằng kéo + click chân 3D",
           all(ids.values()) and all(w.values()) and {(i["type"], i["node"], i["slot"]) for i in got}
           >= {("dht", "main", "dht"), ("led", "main", "leds.0"), ("servo", "esp32_1", "servo.0")}, {"ids": ids, "w": w, "insts": got})
    await close_inspector(p)
    await fit(p, top=True)
    clicks = [await link_pin(p, *l) for l in LINKS]
    await sys_settled(p)
    await asyncio.sleep(0.8)
    sl = await p.js("sysLinks()")
    r = await p.js("rep()")
    ends = [(l["a"]["node"], l["a"]["pin"], l["b"]["node"], l["b"]["pin"]) for l in sl]
    report("2. Click chân board A rồi chân board B ×4 (PA9→GPIO16, GPIO17→PA10, GND–GND, PB0→GPIO27): system.json 4 dây,"
           " runtime trả kind signal/signal/gnd/signal, không lỗi/cảnh báo",
           all(clicks) and ends == [tuple(x) for x in LINKS] and [l.get("kind") for l in r.get("links", [])] == ["signal", "signal", "gnd", "signal"]
           and not r.get("errors") and not r.get("warnings"),
           {"clicks": clicks, "links": sl, "errors": r.get("errors"), "warnings": r.get("warnings"), "kinds": [l.get("kind") for l in r.get("links", [])]})
    await key(p, "z", ctrl=True)
    n_undo = await p.js("sysLinks().length")
    await key(p, "y", ctrl=True)
    n_redo = await p.js("sysLinks().length")
    report("2. Ctrl+Z bỏ đúng một dây (3), Ctrl+Y lại 4", n_undo == 3 and n_redo == 4, [n_undo, n_redo])
    await fit(p, top=False)
    ok = await click_link(p, "w1")
    i = await p.js("insp()")
    await shot(p, "g2_2_links.png")
    report("2. Click cáp w1 trong 3D -> bảng thuộc tính: 'PA9 · USART1 TX' và 'GPIO16 · UART2 RX', có nút Xóa dây",
           ok and "PA9 · USART1 TX" in i["body"] and "GPIO16 · UART2 RX" in i["body"] and await p.js("!!$('btn-inspector-delete-link')"), i)
    await close_inspector(p)
    await click_el(p, "#btn-view-2d")
    await asyncio.sleep(0.6)
    n2d = await p.js("document.querySelectorAll('#workbench-2d .wb2d-board-link').length")
    await shot(p, "g2_2_links_2d.png")
    await click_el(p, "#btn-view-3d")
    await asyncio.sleep(0.6)
    await click_el(p, "#dock-tab-wiring")
    await asyncio.sleep(0.6)
    wt = await p.js("(s => s ? {text: s.textContent, rows: s.querySelectorAll('.wiring-link-row').length} : null)($('wiring-board-links'))")
    await click_el(p, "#btn-dock-toggle")
    report("2. 2D vẽ 4 cáp giữa board; tab Đấu dây có mục 'Dây giữa các board' 4 dòng",
           n2d == 4 and wt and "Dây giữa các board" in wt["text"] and wt["rows"] == 4, {"2d": n2d, "wiring": wt and {**wt, "text": wt["text"][:300]}})
    await fit(p, top=True)
    a = await pos(p, {"link": "w2"})
    before = await p.js("JSON.stringify(sceneLinks())")
    if a and a.get("visible"):
        await drag(p, (a["x"], a["y"]), (a["x"] + 30, a["y"] + 45), steps=12)
    after = await p.js("sceneLinks().find(l => l.id === 'w2') || null")
    report("2. Kéo cáp w2 bằng chuột -> điểm uốn via lưu vào scene.json links",
           after and after.get("via") and len(after["via"]) >= 1, {"before": before, "after": after})
    STATE["via_w2"] = after and after.get("via")
    await close_inspector(p)


# ---------------------------------------------------------------- 3. lỗi đấu + thiếu GND, khóa Run
async def s3(p):
    await close_inspector(p)
    await fit(p, top=True)
    n0 = await p.js("sysLinks().length")
    await link_pin(p, "main", "PA5", "esp32_1", "GPIO4")          # PA5 đang nối LED
    await wait_for(p, f"sysLinks().length > {n0} && (rep().errors || []).length > 0", 8)
    await asyncio.sleep(0.5)
    bad = await p.js(f"sysLinks().slice({n0}).map(l => l.id)")
    st = await p.js("({errors: rep().errors || [], run: $('btn-run').disabled, red: S().links().filter(l => l.errors && l.errors.length).map(l => l.id), pill: pill()})")
    ok = bool(bad) and any(e.startswith(f"dây '{bad[0]}'") and "PA5 của main đang nối" in e for e in st["errors"])
    report("3. Nối PA5 (đang nối LED) sang ESP32 -> lỗi runtime 'dây ...: PA5 của main đang nối', chỉ dây đó đỏ, nút Run bị khóa",
           ok and st["red"] == bad and st["run"], {"bad": bad, **st})
    clicked = await click_link(p, bad[0]) if bad else False
    i = await p.js("insp()")
    report("3. Click dây lỗi -> bảng thuộc tính hiện nguyên câu lỗi runtime", clicked and "PA5 của main đang nối" in i["err"], i)
    await click_el(p, "#btn-inspector-delete-link")
    await wait_for(p, f"sysLinks().length === {n0} && !(rep().errors || []).length", 8)
    st = await p.js("({n: sysLinks().length, errors: rep().errors || [], run: $('btn-run').disabled})")
    report("3. Bấm 'Xóa dây' trong bảng thuộc tính -> hết lỗi, Run mở lại", st == {"n": n0, "errors": [], "run": False}, st)
    await close_inspector(p)
    clicked = await click_link(p, "w3")
    await click_el(p, "#btn-inspector-delete-link")
    w = await wait_for(p, f"(w => w.length ? w : null)((rep().warnings || []).filter(w => w.includes({json.dumps(NOGND)})))", 8)
    await asyncio.sleep(0.6)
    st = await p.js("({pill: pill(), run: $('btn-run').disabled, warnOn: S().links().filter(l => l.warning).map(l => l.id)})")
    await shot(p, "g2_3_no_gnd.png")
    report("3. Xóa dây GND w3 -> cảnh báo runtime 'Thiếu dây GND chung…' trên thanh trạng thái và trên dây, vẫn cho Run",
           clicked and w and "GND" in st["pill"] and not st["run"] and set(st["warnOn"]) >= {"w1", "w2", "w4"}, {"warn": w, **st})
    await close_inspector(p)
    await key(p, "z", ctrl=True)
    await wait_for(p, "!(rep().warnings || []).length", 8)
    await asyncio.sleep(0.8)
    st = await p.js("({ids: sysLinks().map(l => l.id), warnings: rep().warnings || [], pill: pill(),"
                    " detail: ($('status-detail') || {}).textContent || '', log: $('compiler-log').textContent.slice(-300)})")
    report("3. Ctrl+Z -> dây GND trở lại, hết cảnh báo (cả trong runtime, huy hiệu, dòng trạng thái và log)",
           sorted(st["ids"]) == ["w1", "w2", "w3", "w4"] and not st["warnings"]
           and not any("Thiếu dây GND" in st[k] for k in ("pill", "detail", "log")), st)


# ---------------------------------------------------------------- 4. code + Run: UART hai chiều, GPIO ngắt, link_status
async def s4(p):
    await close_inspector(p)
    await fit(p)
    tabs = [await paste_code(p, "main", CODE_MAIN), await paste_code(p, "esp32_1", CODE_ESP)]
    await click_el(p, "#btn-dock-toggle")
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    both = await wait_for(p, "nst('main') === 'running' && nst('esp32_1') === 'running'", 150)
    t25 = await wait_for(p, "serOf('esp32_1').includes('T=')", 20)
    ack = await wait_for(p, "serOf('main').includes('nhan ACK')", 10)
    report("4. Dán code 02_uart_link vào hai board, Run tất cả -> ESP32 nhận 'T=…' qua dây, main nhận 'ACK' chiều về",
           both and t25 and ack, {"tabs": tabs, "both": both, "main": (await p.js("serOf('main')"))[-300:],
                                  "esp": (await p.js("serOf('esp32_1')"))[-300:], "log": (await p.js("$('compiler-log').textContent"))[-500:]})
    sv0 = await p.js("servoOf('esp32_1')")
    dht = await inst_point(p, STATE.get("dht") or await p.js("instOf('dht').id"))
    await click(p, dht[0], dht[1])
    await asyncio.sleep(0.5)
    v = await slider_to(p, "#dht-temp-slider", 34.0)
    s90 = await wait_for(p, "(u => u !== null && Math.abs(u - 1500) <= 30 ? u : null)(servoOf('esp32_1'))", 10)
    alarm = await wait_for(p, "serOf('esp32_1').includes('BAO DONG 1')", 6)
    report("4. Kéo thanh trượt DHT (main) lên > 30 °C -> ESP32 quay servo 90° (qua UART) và đếm ngắt GPIO27 'BAO DONG 1' (qua dây PB0)",
           v and v > 30 and s90 and alarm, {"slider": v, "servo": [sv0, await p.js("servoOf('esp32_1')")], "esp": (await p.js("serOf('esp32_1')"))[-300:]})
    await close_inspector(p)
    st = await wait_for(p, "((a, b) => a.state === 'ok' && a.bytes > 0 && b.state === 'ok' && b.bytes > 0 ? [a, b] : null)"
                           "((lk('w1') || {}).status || {}, (lk('w2') || {}).status || {})", 6)
    g = await p.js("(lk('w4') || {}).status")
    ok = await click_link(p, "w1")
    i = await p.js("insp()")
    await shot(p, "g2_4_running_ok.png")
    report("4. link_status: w1/w2 uart ok có đếm byte, w4 gpio ok; bảng thuộc tính w1 hiện 'Hoạt động', tuyến USART1 → UART2, baud 115200",
           st and st[0].get("kind") == "uart" and g and g.get("kind") == "gpio" and g.get("state") == "ok"
           and ok and i["st"] == "ok" and "USART1" in i["body"] and "UART2" in i["body"] and "115200" in i["body"],
           {"w1w2": st, "w4": g, "insp": i})
    raw = await p.js("serOf('main')")
    report("4. Byte trên dây không lọt vào Serial Monitor ('ACK' thô không hiện ở main, ESP32 không in 'ACK')",
           "\nACK" not in raw and not raw.startswith("ACK") and "ACK" not in await p.js("serOf('esp32_1')"), raw[-200:])
    await close_inspector(p)


# ---------------------------------------------------------------- 5. lệch baud
async def s5(p):
    await close_inspector(p)
    await paste_code(p, "esp32_1", CODE_ESP.replace("Serial2.begin(115200", "Serial2.begin(9600"))
    await click_el(p, "#btn-dock-toggle")
    ok = await ctx(p, "esp32_1", "Run board này")
    st = await wait_for(p, "(s => s.state === 'baud_mismatch' ? s : null)((lk('w1') || {}).status || {})", 120)
    c = await click_link(p, "w1")
    i = await p.js("insp()")
    pl = await p.js("pill()")
    await shot(p, "g2_5_baud_mismatch.png")
    report("5. Sửa ESP32 thành Serial2 9600, chuột phải -> Run board này: dây w1 'baud_mismatch' đúng câu 24.4, hiện trong bảng thuộc tính",
           ok and st and st.get("message") == MISMATCH and c and MISMATCH in i["msg"], {"status": st, "insp": i, "pill": pl})
    await asyncio.sleep(1.5)
    s2_ = await p.js("(lk('w1') || {}).status")
    report("5. Lệch baud: không giao byte (bytes giữ 0 sau Run lại, dropped tăng), main vẫn chạy",
           s2_ and s2_.get("bytes") == 0 and s2_.get("dropped", 0) > 0 and await p.js("nst('main')") == "running", s2_)
    await close_inspector(p)
    await paste_code(p, "esp32_1", CODE_ESP)
    await click_el(p, "#btn-dock-toggle")
    await p.js("__rx.length = 0")
    await ctx(p, "esp32_1", "Run board này")
    st = await wait_for(p, "(s => s.state === 'ok' && s.bytes > 0 ? s : null)((lk('w1') || {}).status || {})", 120)
    t = await wait_for(p, "serOf('esp32_1').includes('T=')", 10)
    report("5. Sửa lại 115200, Run lại ESP32 -> dây w1 ok, ESP32 lại nhận 'T=…'", st and t, {"status": await p.js("(lk('w1') || {}).status")})


# ---------------------------------------------------------------- 6. Firmware thật với node có dây -> 409
async def s6(p):
    await click_el(p, "#btn-stop")
    await wait_for(p, "nst('main') !== 'running' && nst('esp32_1') !== 'running'", 30)
    await close_inspector(p)
    xy = await body(p, "main")
    await click(p, xy[0], xy[1])
    e = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    ok = await ctx(p, "main", "Run board này")
    msg = await wait_for(p, f"document.body.innerText.includes({json.dumps(EMU409)})", 30)
    report("6. main (có dây tín hiệu) chọn Firmware thật -> Run board này bị từ chối, hiện câu 409 24.4",
           e and ok and msg and await p.js("nst('main')") != "running", {"menu": ok, "msg": msg, "status": await p.js("nst('main')")})
    xy = await body(p, "main")
    await click(p, xy[0], xy[1])
    await set_select(p, "#inspector-node-engine", "native")
    await close_inspector(p)


# ---------------------------------------------------------------- 7. zip -> tải lại -> mở; ví dụ 02_uart_link
async def s7(p):
    want = await p.js("({files: filesObj(), scene: sceneNoView(), nodes: nodes()})")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "g2_uart_link.zip")
    open(zpath, "wb").write(bytes(b))
    with zipfile.ZipFile(zpath) as z:
        names = sorted(z.namelist())
        sj = [n for n in names if n.endswith("system.json")]
        links = json.loads(z.read(sj[0])).get("links") if sj else None
    report("7. Xuất zip: system.json có 4 dây đúng §24.2 (id, a, b)",
           links and len(links) == 4 and all(set(l) == {"id", "a", "b"} for l in links), {"names": names, "links": links})
    await p.cmd("Page.reload", ignoreCache=False)
    await asyncio.sleep(2)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio)", 30)
    await p.js(H)
    await p.js(H2)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "nodes().length === 2 && sysLinks().length === 4", 20)
    await asyncio.sleep(1.5)
    got = await p.js("({files: filesObj(), scene: sceneNoView(), nodes: nodes()})")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json" and want["files"].get(k) != got["files"].get(k))
    via = await p.js("(sceneLinks().find(l => l.id === 'w2') || {}).via")
    n3d = await p.js("SC().linkNodes.size")
    report("7. Tải lại trang -> mở zip: mọi file, cảnh, 4 cáp 3D và điểm uốn via của w2 giống hệt",
           not diff and got["scene"] == want["scene"] and via == STATE.get("via_w2") and n3d == 4,
           {"diff": diff, "scene_eq": got["scene"] == want["scene"], "via": [via, STATE.get("via_w2")], "3d": n3d})
    await click_el(p, "#btn-samples-menu")
    item = await p.js("rectOf([...document.querySelectorAll('#samples-examples-list .studio-menu-item')].find(b => b.textContent.includes('02_uart_link') || (b.dataset.exampleName || '').includes('02_uart_link')))")
    if item:
        await click(p, item["x"], item["y"], canvas=False)
    await wait_for(p, "nodes().length === 2 && sysLinks().length === 4 && insts().length >= 3", 20)
    await asyncio.sleep(1.0)
    await fit(p)
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    both = await wait_for(p, "nst('main') === 'running' && nst('esp32_1') === 'running'", 150)
    t = await wait_for(p, "serOf('esp32_1').includes('T=') && serOf('main').includes('nhan ACK')", 20)
    cols = await p.js("sceneLinks().map(l => l.color)")
    report("7. Mẫu & bài tập -> 02_uart_link: 2 board, 4 dây (màu theo scene.json), Run tất cả -> UART hai chiều chạy",
           item and both and t and cols == ["#2a7de1", "#e19b2a", "#222222", "#9b2ae1"],
           {"item": item, "nodes": await p.js("nodes()"), "cols": cols, "esp": (await p.js("serOf('esp32_1')"))[-200:]})
    await click_el(p, "#btn-stop")
    await wait_for(p, "nst('main') !== 'running' && nst('esp32_1') !== 'running'", 30)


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
    await p.js(H2)
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s6", s6), ("s7", s7)):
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
    prof = tempfile.mkdtemp(prefix="cdp-g2acc-")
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

"""Nghiệm thu F6 21.7 bằng chuột/phím thật của CDP: băng tải trên tấm fomex (5 part F6 lấy từ thư viện, nối 21 dây
bằng click chân 3D, lăn/click núm encoder 3D, click phím keypad 3D), ESP32 09_conveyor + 10_stepper_keypad_lib (Mô phỏng
nhanh + QEMU), Renode F446, chấm lab09 qua UI, đúng điện (full-step/half-step, chiều encoder, 2 phím cùng hàng), tương thích.
Dùng: python coordination/f6_accept_final.py <repo> <Final.zip (không dùng, giữ cho cùng chữ ký)> <out_dir>
Biến môi trường ONLY=s1,s3 để chạy riêng vài mục."""
import asyncio, base64, io, json, math, os, subprocess, sys, tempfile, time, zipfile
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8018, 9468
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


F6_H = r"""
window.unitData = (cls, attr) => { const u = document.querySelector(`.${cls}-unit[data-${cls}-id="0"]`); return u ? {...u.dataset} : null; };
window.motorU = () => { const d = unitData('motor'); return d ? {dir: Number(d.dir), duty: Number(d.duty)} : null; };
window.stepperU = () => { const d = unitData('stepper'); return d ? {pos: Number(d.pos), deg: Number(d.deg)} : null; };
window.srQ = () => { const d = unitData('sr595'); return d ? Number(d.q) : null; };
window.lastStepper = () => { const m = last('stepper', m => m.id === 0); return m ? m.pos : null; };
window.rectOf = sel => { let e = document.querySelector(sel); if (!e) return null;
  // F7: widget bảng mạch cũ nằm trong tab "Bảng mạch" của dock (22.3) -> mở tab đó như người dùng
  if (window.__vhalStudio && e.closest('#dock-pane-board') && (e.offsetParent === null || $('dock-pane-board').hidden)) {
    window.__vhalStudio.openDockTab('board'); e = document.querySelector(sel); }
  e.scrollIntoView({block: 'center', behavior: 'instant'});
  const r = e.getBoundingClientRect(); return {x: r.left + r.width / 2, y: r.top + r.height / 2, w: r.width, h: r.height}; };
'ok'
"""


async def click_el(p, sel, hold=0.08):
    """Click chuột thật vào giữa phần tử DOM (nút encoder ◀ ▶ SW, phím keypad 2D...)."""
    r = await p.js(f"rectOf({json.dumps(sel)})")
    if not r or not r["w"]:
        print("  không thấy", sel, flush=True)
        return False
    await asyncio.sleep(0.1)
    r = await p.js(f"rectOf({json.dumps(sel)})")
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=r["x"], y=r["y"], buttons=0)
    await press(p, "mousePressed", r["x"], r["y"])
    await asyncio.sleep(hold)
    await press(p, "mouseReleased", r["x"], r["y"])
    await asyncio.sleep(0.15)
    return True


async def key2d(p, k, hold=0.1):
    return await click_el(p, f'#keypad-module .keypad-key[data-key="{k}"]', hold)


async def wheel(p, x, y, n, gap=0.09):
    await uncover(p, x, y)
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, buttons=0)
    for _ in range(abs(n)):
        await p.cmd("Input.dispatchMouseEvent", type="mouseWheel", x=x, y=y, deltaX=0, deltaY=-120 if n > 0 else 120)
        await asyncio.sleep(gap)


async def kb(p, k, down):
    await p.cmd("Input.dispatchKeyEvent", type="keyDown" if down else "keyUp", key=k, text=k if down else "",
                code="Digit" + k if k.isdigit() else "Key" + k.upper(), windowsVirtualKeyCode=ord(k.upper()))


CONV = {"motor": [("in1", "PB4"), ("in2", "PB5"), ("en", "PA8")],
        "stepper": [("in1", "PB12"), ("in2", "PB13"), ("in3", "PB14"), ("in4", "PB15")],
        "sr595": [("ds", "PA7"), ("shcp", "PA6"), ("stcp", "PC4")],
        "encoder": [("clk", "PA0"), ("dt", "PA1"), ("sw", "PA4")],
        "keypad": [("r1", "PB0"), ("r2", "PB1"), ("r3", "PB2"), ("r4", "PB10"),
                   ("c1", "PC0"), ("c2", "PC1"), ("c3", "PC2"), ("c4", "PC3")]}


# ---------------------------------------------------------------- 1. băng tải trên tấm fomex (F446, 09_conveyor)
async def s1(p):
    await p.js(F5_H)
    await p.js(F6_H)
    await p.js("pickBoard('nucleo_f446re')")
    ex = await p.js("pickExample('09_conveyor')")
    await to3d(p)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    ids = {t: await p.js(f"addType('{t}')") for t in CONV}
    report("1. Lấy motor, stepper, 74HC595, encoder, keypad từ thư viện", ex and all(ids.values()), {"ex": ex, **ids})
    await top(p)
    await fit(p)
    clicked = {}
    for t, pins in CONV.items():
        for role, pin in pins:
            clicked[f"{t}.{role}"] = await wire3d(p, ids[t], role, pin)
    await asyncio.sleep(0.6)
    w = await p.js("wiringOf()")
    want = {"motors": [{"in1": "PB4", "in2": "PB5", "en": "PA8"}],
            "steppers": [{"in1": "PB12", "in2": "PB13", "in3": "PB14", "in4": "PB15"}],
            "sr595": [{"ds": "PA7", "shcp": "PA6", "stcp": "PC4"}],
            "encoders": [{"clk": "PA0", "dt": "PA1", "sw": "PA4"}],
            "keypad": {"rows": ["PB0", "PB1", "PB2", "PB10"], "cols": ["PC0", "PC1", "PC2", "PC3"]}}
    report("1. Nối 21 dây bằng click chân 3D: vhal.json đúng dạng 21.2 cho cả 5 linh kiện",
           all(clicked.values()) and all(w.get(k) == v for k, v in want.items()),
           {"miss": [k for k, v in clicked.items() if not v], "wiring": {k: w.get(k) for k in want}})
    panel = await p.js("addLib('[data-material-preset=\"foam-300x200\"]')")
    await fit(p)
    spots = {"board": [-95, 5, 0], "motor": [5, 5, -60], "stepper": [95, 5, -55], "sr595": [5, 5, 5],
             "encoder": [0, 5, 65], "keypad": [95, 5, 45]}
    res = {"board": (await drag_onto(p, {"boardBody": True}, {"object": panel, "local": spots["board"]}),)
           + await surf_ok(p, "board", None, panel, spots["board"], tol=4)}
    for t in CONV:
        res[t] = (await drag_onto(p, {"inst": ids[t]}, {"object": panel, "local": spots[t]}),) \
            + await surf_ok(p, "inst", ids[t], panel, spots[t], tol=4)
    report("1. Kéo board + 5 linh kiện lên tấm fomex 300×200", all(v[0] and v[1] for v in res.values()), res)
    await top(p, False)
    await fit(p)
    await p.js("$('serial-output').textContent = ''")
    ok_run = await run_fw(p)
    boot = await wait_js(p, "serialText().includes('09_conveyor')", 15)
    knob = await pos(p, {"inst": ids["encoder"], "knob": True})
    duties = []
    if knob.get("visible"):
        for _ in range(5):                            # lăn chuột thật trên núm 3D, từng nấc
            await wheel(p, knob["x"], knob["y"], 1)
            await asyncio.sleep(0.25)
            duties.append((await p.js("motorU()") or {}).get("duty"))
    a1 = await p.js(f"window.__vhalScene3d.motorDeg({json.dumps(ids['motor'])})")
    await asyncio.sleep(0.4)
    a2 = await p.js(f"window.__vhalScene3d.motorDeg({json.dumps(ids['motor'])})")
    fwd = await p.js("motorU()")
    report("1. Lăn núm encoder 3D 5 nấc: duty tăng dần, motor chiều thuận, trục 3D quay",
           ok_run and boot and knob.get("visible") and all(d is not None for d in duties)
           and all(b > a for a, b in zip(duties, duties[1:])) and fwd["dir"] == 1 and a2 is not None and a1 is not None and a2 != a1,
           {"run": ok_run, "boot": bool(boot), "knob": knob, "duties": duties, "motor": fwd, "deg": [a1, a2]})
    await click(p, knob["x"], knob["y"])                # click núm = nhấn SW
    rev = await wait_js(p, "(m => m && m.dir === -1 && m.duty > 0 ? m : null)(motorU())", 3)
    report("1. Click núm encoder 3D (SW): motor đổi chiều", rev, {"motor": await p.js("motorU()"),
                                                                    "uart": (await p.js("serialText()"))[-200:]})
    await p.js("window.__qs = []; window.__qt = setInterval(() => { const q = srQ(); if (q !== null && q !== __qs[__qs.length - 1]) __qs.push(q); }, 20)")
    keys_ok = []
    # F7: dock dưới (Code/Serial/Bảng mạch) đang mở thì che phần dưới mặt bàn -> thu dock, vừa khung như người dùng
    if await p.js("!$('studio-dock').classList.contains('is-collapsed')"):
        await click_el(p, "#btn-dock-toggle")
    await fit(p)
    for k in "512#":
        kp = await pos(p, {"inst": ids["keypad"], "key": k})
        if not kp.get("visible"):
            print("  phím 3D không thấy:", k, kp, await p.js(f"""(() => {{ const r = document.querySelector('#workbench-3d canvas').getBoundingClientRect();
                const h = window.__vhalScene3d._instance._pickAtClient({kp['x']}, {kp['y']}); const u = h ? h.object.userData : null;
                const st = $('studio-stage').getBoundingClientRect(), ins = $('studio-inspector'), ir = ins.getBoundingClientRect();
                const rd = window.__vhalScene3d._instance.renderer; const sz = rd.getSize(new (window.__vhalScene3d._instance.camera.position.constructor)());
                return {{cls: ins.className, parent: ins.parentElement && ins.parentElement.className, body: document.body.className,
                         sheets: [...document.styleSheets].map(s => (s.href || 'inline').split('/').pop()),
                         canvas: [r.left, r.top, r.width, r.height], stage: [st.left, st.width], insp: [ins.hidden, getComputedStyle(ins).position, ir.left, ir.width],
                         renderer: [sz.x, sz.y], aspect: window.__vhalScene3d._instance.camera.aspect, vp: [innerWidth, innerHeight],
                         hit: u ? [u.hitKind, u.instId, u.subKind, u.key] : null, dock: $('studio-dock').className}}; }})()"""), flush=True)
        keys_ok.append(bool(kp.get("visible")))
        if kp.get("visible"):
            await uncover(p, kp["x"], kp["y"])
            await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=kp["x"], y=kp["y"], buttons=0)
            await press(p, "mousePressed", kp["x"], kp["y"])
            await asyncio.sleep(0.1)
            await press(p, "mouseReleased", kp["x"], kp["y"])
            await asyncio.sleep(0.15)
    done = await wait_js(p, "serialText().includes('DONE 512')", 10)
    await asyncio.sleep(0.5)
    await p.js("clearInterval(__qt)")
    st = await p.js("stepperU()")
    d3 = await p.js(f"window.__vhalScene3d.stepperDeg({json.dumps(ids['stepper'])})")
    qs = await p.js("__qs")
    await shot(p, "f6_1_conveyor.png")
    report("1. Click phím 3D 5,1,2,#: stepper 512 nửa bước (45°), trục 3D theo; 8 LED 595 sáng dần tới FF",
           all(keys_ok) and done and st["pos"] == 512 and abs(st["deg"] - 45) < 0.2 and d3 is not None and abs(d3 - 45) < 1
           and qs and qs[-1] == 255 and len(qs) >= 5 and all(b > a for a, b in zip(qs, qs[1:])),
           {"keys": keys_ok, "done": bool(done), "stepper": st, "deg3d": d3, "q": qs})
    await stop_fw(p)
    sc = await analyze(p)
    types = {i["type"] for i in json.loads(await p.js("sceneJson()"))["instances"]}
    report("1. scene.json lưu đúng type 5 linh kiện F6, runtime ok", sc.get("ok") and set(CONV) <= types, sc)


async def conveyor_2d(p, eng, label, timeout=240):
    """Chạy 09_conveyor bằng widget 2D (click chuột thật): ▶ x3, SW, phím 1 2 8 #."""
    await p.js(f"engine('{eng}')")
    await asyncio.sleep(0.4)
    await p.js("$('serial-output').textContent = ''")
    ok_run = await run_fw(p, timeout)
    boot = await wait_js(p, "serialText().includes('09_conveyor')", 90 if eng == "emulator" else 15)
    await asyncio.sleep(0.5)
    for _ in range(3):
        await click_el(p, '.encoder-unit[data-encoder-id="0"] [data-enc-action="cw"]')
        await asyncio.sleep(0.2)
    sp = await wait_js(p, "serialText().includes('SPEED 3 DIR 1')", 10)
    await click_el(p, '.encoder-unit[data-encoder-id="0"] [data-enc-action="sw"]', hold=0.15)
    rv = await wait_js(p, "serialText().includes('SPEED 3 DIR -1')", 10)
    for k in "128#":
        await key2d(p, k)
        await asyncio.sleep(0.1)
    # Renode chạy stepper theo HAL_Delay thật, máy bận có thể chậm hơn 30 s (lần chạy 2026-11-29: 108/128 lúc hết giờ)
    done = await wait_js(p, "serialText().includes('DONE 128')", 90 if eng == "emulator" else 30)
    await asyncio.sleep(0.5)
    r = {"run": ok_run, "boot": bool(boot), "speed3": bool(sp), "rev": bool(rv), "done": bool(done),
         "motor": await p.js("motorU()"), "stepper": await p.js("stepperU()"), "q": await p.js("srQ()"),
         "badge": (await p.js("($('fw-status-badge') || {}).textContent || ''")).strip(),
         "uart": (await p.js("serialText()"))[-200:]}
    if not ok_run:
        r["compiler_log"] = (await p.js("$('compiler-log').textContent") or "")[-400:]
        r["board_now"] = await p.js("window.__vhalStudio ? __vhalStudio.getActiveBoardId() : $('board-select').value")
    full = await p.js("serialText()")          # Serial đầy đủ, để đọc lý do khi firmware ESP32 panic trên QEMU
    open(os.path.join(OUT, f"serial_{label.replace(' ', '_')}_{eng}.txt"), "w", encoding="utf-8").write(full)
    await stop_fw(p)
    r["ok"] = (ok_run and boot and sp and rv and done and r["motor"]["dir"] == -1 and 60 <= r["motor"]["duty"] <= 90
               and r["stepper"]["pos"] == 128 and r["q"] == 255)
    print(f"  {label} {eng}: {r}", flush=True)
    return r


# ---------------------------------------------------------------- 2. ESP32: Mô phỏng nhanh + QEMU
async def s2(p):
    await p.js(F5_H)
    await p.js(F6_H)
    await p.js("pickBoard('esp32_arduino')")
    ex = await p.js("pickExample('09_conveyor')")
    await asyncio.sleep(0.5)
    res = {eng: await conveyor_2d(p, eng, "ESP32 09_conveyor") for eng in ("native", "emulator")}
    report("2. ESP32 09_conveyor: encoder/SW/keypad -> motor đảo chiều, stepper 128, 595 FF (Mô phỏng nhanh và QEMU)",
           ex and all(r["ok"] for r in res.values()), res)
    ex = await p.js("pickExample('10_stepper_keypad_lib')")
    await asyncio.sleep(0.5)
    res = {}
    for eng in ("native", "emulator"):
        await p.js(f"engine('{eng}')")
        await asyncio.sleep(0.4)
        await p.js("$('serial-output').textContent = ''")
        ok_run = await run_fw(p, 240)
        boot = await wait_js(p, "serialText().includes('10_stepper_keypad_lib')", 90 if eng == "emulator" else 15)
        await asyncio.sleep(0.8)
        # vị trí trước khi bấm: lần cấp điện đầu nhảy về pha gần nhất, native và QEMU khác nhau (+1 / -7) -> so tương đối
        p0 = (await p.js("stepperU()") or {}).get("pos", 0)
        await key2d(p, "2")
        up = await wait_js(p, "serialText().includes('POS 512 (90.0 do)')", 20)
        rx_up = await p.js("lastStepper()")
        peak = await wait_js(p, f"(s => s && Math.abs(s.pos - {p0} - 1024) <= 4 ? s : null)(stepperU())", 3) or await p.js("stepperU()")
        await key2d(p, "A")
        back = await wait_js(p, "serialText().includes('POS 0 (0.0 do)')", 20)
        rx_back = await p.js("lastStepper()")
        end = await wait_js(p, f"(s => s && Math.abs(s.pos - {p0}) <= 4 ? s : null)(stepperU())", 3) or await p.js("stepperU()")
        res[eng] = {"run": ok_run, "boot": bool(boot), "up": bool(up), "p0": p0, "peak": peak, "back": bool(back), "end": end,
                    "rx_at_uart": [rx_up, rx_back], "uart": (await p.js("serialText()"))[-160:]}
        await stop_fw(p)
    report("2. ESP32 10_stepper_keypad_lib (thư viện Stepper + Keypad thật): phím 2 -> +90°, A -> về 0 (Mô phỏng nhanh và QEMU)",
           ex and all(r["run"] and r["up"] and r["back"] and abs(r["peak"]["pos"] - r["p0"] - 1024) <= 4 and abs(r["end"]["pos"] - r["p0"]) <= 4
                      for r in res.values()), res)


# ---------------------------------------------------------------- 3. Renode F446
async def s3(p):
    await p.js(F5_H)
    await p.js(F6_H)
    await p.js("pickBoard('nucleo_f446re')")
    ex = await p.js("pickExample('09_conveyor')")
    await asyncio.sleep(0.5)
    r = await conveyor_2d(p, "emulator", "F446 09_conveyor", 300)
    report("3. Renode F446 09_conveyor (firmware thật): đủ 5 linh kiện — encoder, SW, keypad, motor PWM, stepper, 595",
           ex and r["ok"], r)
    await p.js("engine('native')")


# ---------------------------------------------------------------- 4. lab09 chấm qua UI
async def s4(p):
    await p.js(F5_H)
    await p.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.5)
    lab = os.path.join(REPO, "c-runtime", "labs", "lab09_door_lock")
    sol = open(os.path.join(lab, "solutions", "nucleo.c"), encoding="utf-8").read()
    bad = open(os.path.join(lab, "wrong", "no_lockout.c"), encoding="utf-8").read()
    out = {}
    for eng, name, code in (("native", "sol", sol), ("native", "no_lockout", bad), ("emulator", "sol", sol)):
        await p.js(f"engine('{eng}')")
        await p.js("document.querySelector('.lab-card[data-lab-id=\"lab09_door_lock\"]').click()")
        await asyncio.sleep(0.6)
        await p.js(f"setCode({json.dumps(code)})")
        r = await p.js("""(async()=>{ const en=!$('btn-grade').disabled; $('btn-grade').click(); const t=performance.now();
           await sleep(150); while($('btn-grade').disabled && performance.now()-t<600000) await sleep(250);
           return {enabled: en, s: Math.round((performance.now()-t)/1000), summary: $('grade-summary').textContent.trim(),
                   fails: [...document.querySelectorAll('.grade-test-item.is-fail .grade-test-failure')].map(e => e.textContent.slice(0, 200)).slice(0, 3)}; })()""")
        out[f"{eng}/{name}"] = r
        print(f"  lab09 {eng}/{name}: {r}", flush=True)
    report("4. Lab09 qua UI: lời giải 10/10 (Mô phỏng nhanh + Renode), bài sai no_lockout 8/10",
           "10 / 10" in out["native/sol"]["summary"] and "10 / 10" in out["emulator/sol"]["summary"]
           and "8 / 10" in out["native/no_lockout"]["summary"], out)
    await p.js("engine('native')")


ELEC_FW = r"""#include "main.h"
#include <stdio.h>
#include <string.h>
/* Nghiệm thu F6 21.7 mục 5: stepper full-step 2 cuộn và half-step đều 4096 nửa bước/vòng; encoder CW ra số dương;
   keypad giữ 2 phím cùng hàng đọc được cả hai. Dây như 09_conveyor. */
UART_HandleTypeDef huart2;
static const uint16_t ROW[4] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_10 };
static const uint16_t COL[4] = { GPIO_PIN_0, GPIO_PIN_1, GPIO_PIN_2, GPIO_PIN_3 };
static const char KEYS[4][4] = { {'1','2','3','A'}, {'4','5','6','B'}, {'7','8','9','C'}, {'*','0','#','D'} };
static const uint16_t COIL[4] = { GPIO_PIN_12, GPIO_PIN_13, GPIO_PIN_14, GPIO_PIN_15 };
static const uint8_t HALF[8] = { 0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9 };
static const uint8_t FULL2[4] = { 0x3, 0x6, 0xC, 0x9 };          /* 2 cuộn: IN1+IN2, IN2+IN3, ... */
static volatile int enc;
int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }
void HAL_GPIO_EXTI_Callback(uint16_t pin)
{
  if (pin != GPIO_PIN_0) return;
  if (HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_1) == GPIO_PIN_SET) enc++; else enc--;
}
static void coils(uint8_t m) { for (int i = 0; i < 4; i++) HAL_GPIO_WritePin(GPIOB, COIL[i], (m >> i) & 1 ? GPIO_PIN_SET : GPIO_PIN_RESET); }
static void scan(char *out)
{
  int n = 0;
  for (int r = 0; r < 4; r++) {
    HAL_GPIO_WritePin(GPIOB, ROW[r], GPIO_PIN_RESET);
    for (int c = 0; c < 4; c++) if (HAL_GPIO_ReadPin(GPIOC, COL[c]) == GPIO_PIN_RESET) out[n++] = KEYS[r][c];
    HAL_GPIO_WritePin(GPIOB, ROW[r], GPIO_PIN_SET);
  }
  out[n] = 0;
}
int main(void)
{
  GPIO_InitTypeDef g = {0};
  char cur[17], prev[17] = "";
  int shown = 0, half = 1;          /* đang ở HALF[1] = FULL2[0] (IN1+IN2) */
  HAL_Init();
  __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOB_CLK_ENABLE(); __HAL_RCC_GPIOC_CLK_ENABLE();
  huart2.Instance = USART2; huart2.Init.BaudRate = 115200; huart2.Init.Mode = UART_MODE_TX_RX; HAL_UART_Init(&huart2);
  HAL_GPIO_WritePin(GPIOB, GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10, GPIO_PIN_SET);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_10 | GPIO_PIN_12 | GPIO_PIN_13 | GPIO_PIN_14 | GPIO_PIN_15;
  g.Mode = GPIO_MODE_OUTPUT_PP; g.Pull = GPIO_NOPULL; HAL_GPIO_Init(GPIOB, &g);
  g.Pin = GPIO_PIN_0 | GPIO_PIN_1 | GPIO_PIN_2 | GPIO_PIN_3; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP; HAL_GPIO_Init(GPIOC, &g);
  g.Pin = GPIO_PIN_1; HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_0; g.Mode = GPIO_MODE_IT_FALLING; HAL_GPIO_Init(GPIOA, &g);
  HAL_NVIC_EnableIRQ(EXTI0_IRQn);
  coils(HALF[half]);
  HAL_Delay(5);
  printf("ELEC ready\r\n");
  while (1) {
    scan(cur);
    if (strcmp(cur, prev) != 0) {
      strcpy(prev, cur);
      printf("HELD %s\r\n", cur[0] ? cur : "-");
      if (strcmp(cur, "A") == 0) {            /* full-step 2 cuộn, 2048 bước thuận */
        for (int i = 1; i <= 2048; i++) { coils(FULL2[i & 3]); HAL_Delay(1); }
        half = (half + 4096) & 7;
        printf("DONE A\r\n");
      } else if (strcmp(cur, "B") == 0) {     /* half-step, 4096 nửa bước ngược */
        for (int i = 1; i <= 4096; i++) { coils(HALF[(half - i) & 7]); HAL_Delay(1); }
        printf("DONE B\r\n");
      }
    }
    if (enc != shown) { shown = enc; printf("ENC %d\r\n", shown); }
    HAL_Delay(5);
  }
}
"""


# ---------------------------------------------------------------- 5. đúng điện
async def s5(p):
    await p.js(F5_H)
    await p.js(F6_H)
    await p.js("engine('native')")
    await p.js("pickBoard('nucleo_f446re')")
    await p.js("pickExample('09_conveyor')")
    await asyncio.sleep(0.5)
    await p.js(f"setCode({json.dumps(ELEC_FW)})")
    await p.js("$('serial-output').textContent = ''")
    ok_run = await run_fw(p)
    boot = await wait_js(p, "serialText().includes('ELEC ready')", 15)
    await asyncio.sleep(0.6)
    p0 = await p.js("lastStepper()")
    await key2d(p, "A")
    a = await wait_js(p, "serialText().includes('DONE A')", 40)
    await asyncio.sleep(0.4)
    p1 = await p.js("lastStepper()")
    await key2d(p, "B")
    b = await wait_js(p, "serialText().includes('DONE B')", 60)
    await asyncio.sleep(0.4)
    p2 = await p.js("lastStepper()")
    report("5. Stepper: full-step 2 cuộn 2048 bước = +4096 nửa bước; half-step 4096 = -4096 (một vòng mỗi kiểu)",
           ok_run and boot and a and b and None not in (p0, p1, p2) and p1 - p0 == 4096 and p2 - p1 == -4096,
           {"run": ok_run, "boot": bool(boot), "A": bool(a), "B": bool(b), "pos": [p0, p1, p2]})
    for _ in range(3):
        await click_el(p, '.encoder-unit[data-encoder-id="0"] [data-enc-action="cw"]')
        await asyncio.sleep(0.2)
    cw = await wait_js(p, "serialText().includes('ENC 3')", 5)
    report("5. Encoder ▶ (chiều kim đồng hồ) 3 nấc: code đếm CLK xuống khi DT=1 ra +3", cw,
           (await p.js("serialText()"))[-200:])
    r = await p.js("rectOf('#keypad-module')")
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=r["x"], y=r["y"], buttons=0)
    await asyncio.sleep(0.2)
    await kb(p, "1", True)
    await asyncio.sleep(0.1)
    await kb(p, "2", True)
    both = await wait_js(p, "serialText().includes('HELD 12')", 3)
    await kb(p, "1", False)
    await kb(p, "2", False)
    rel = await wait_js(p, "serialText().trimEnd().endsWith('HELD -')", 3)
    report("5. Keypad: giữ 2 phím cùng hàng (1 + 2, bàn phím máy tính) -> quét đọc được cả hai; nhả -> trống",
           both and rel, (await p.js("serialText()"))[-200:])
    await stop_fw(p)


# ---------------------------------------------------------------- 6. tương thích
async def s6(p):
    await p.js(F5_H)
    await p.js("engine('native')")
    await p.js("pickBoard('nucleo_f446re')")
    await p.js("pickExample('05_lcd_dht_sr04')")
    await asyncio.sleep(0.5)
    w = await p.js("wiringOf()")
    report("6. Ví dụ trước F6 (F446 05_lcd_dht_sr04): vhal.json không có khóa F6",
           not any(k in w for k in ("motors", "steppers", "sr595", "encoders", "keypad")), w)
    d = os.path.join(REPO, "c-runtime", "examples", "nucleo_l476rg", "06_pet_feeder")
    orig = open(os.path.join(d, "vhal.json"), encoding="utf-8").read()
    zpath = os.path.join(OUT, "f6_old_feeder.zip")
    with zipfile.ZipFile(zpath, "w") as z:
        for root, _, fs in os.walk(d):
            for f in fs:
                full = os.path.join(root, f)
                z.write(full, os.path.relpath(full, os.path.dirname(d)))
    await open_zip(p, zpath)
    got = await p.js("S().files.get('vhal.json')")
    report("6. Dự án E4 (06_pet_feeder) mở ra: vhal.json giữ nguyên từng byte", got == orig, {"eq": got == orig})
    await p.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.5)
    sol = open(os.path.join(REPO, "c-runtime", "labs", "lab01_blink", "solutions", "nucleo.c"), encoding="utf-8").read() \
        if os.path.exists(os.path.join(REPO, "c-runtime", "labs", "lab01_blink")) else None
    labs = await p.js("[...document.querySelectorAll('.lab-card')].map(c => c.dataset.labId)")
    lab01 = next((l for l in labs if l.startswith("lab01")), None)
    if sol is None and lab01:
        sol = open(os.path.join(REPO, "c-runtime", "labs", lab01, "solutions", "nucleo.c"), encoding="utf-8").read()
    await p.js(f"document.querySelector('.lab-card[data-lab-id=\"{lab01}\"]').click()")
    await asyncio.sleep(0.6)
    await p.js(f"setCode({json.dumps(sol)})")
    r = await p.js("""(async()=>{ $('btn-grade').click(); const t=performance.now(); await sleep(150);
       while($('btn-grade').disabled && performance.now()-t<120000) await sleep(250);
       return $('grade-summary').textContent.trim(); })()""")
    report(f"6. Lab trước F6 ({lab01}) chấm như cũ: lời giải 10/10", "10 / 10" in (r or ""), r)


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
    prof = tempfile.mkdtemp(prefix="cdp-f6acc-")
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

"""Nghiệm thu F4 19.8 bằng chuột/phím thật của CDP: tấm/khối/thanh lấy từ thư viện, kéo-để-gắn lên bề mặt tự do,
gắn thanh vào trục servo, hộp 5 mặt (gắn nhiều tầng), Undo/Redo, lưu/mở zip, feeder trên tấm fomex chạy Final,
linh kiện chỉ hình, hiệu năng. Thao tác dựng là chuột thật; móc 19.6 chỉ dùng để TÌM điểm trên màn hình và ĐỌC kết quả.
Dùng: python coordination/f4_accept_final.py <repo> <Final.zip gốc> <out_dir>"""
import asyncio, base64, io, json, math, os, subprocess, sys, tempfile, time, zipfile
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8016, 9466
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


# ---------------------------------------------------------------- 1. trạm nhiệt độ trên tấm fomex
async def s1(p):
    await p.js("pickBoard('nucleo_f446re')")
    ex = await p.js("pickExample('04_timer_i2c_thermo')")
    await to3d(p)
    insts = await p.js("S().scene.instances.map(i => ({id: i.id, type: i.type}))")
    panel = await p.js("addLib('[data-material-preset=\"foam-custom\"]')")
    pr = await p.js(f"S().getObject({json.dumps(panel)}).prim")
    report("1. Thư viện Vật liệu -> tấm fomex 250×180 trắng (prim panel)", ex and panel and pr.get("type") == "panel"
           and pr.get("size") == [250, 180], {"ex": ex, "prim": pr, "insts": insts})
    await top(p)
    await fit(p)
    spots = [[60, 5, -55], [60, 5, 5], [60, 5, 60], [-10, 5, 72], [-10, 5, -72]]
    print("  instances:", sorted({i["type"] for i in insts}), flush=True)
    g = await grab_point(p, {"boardBody": True})
    print("  board grab:", g, await p.js(f"(() => {{ const h = window.__vhalScene3d._instance._pickAtClient({g['x']}, {g['y']});"
                                         " return h ? (h.object.userData || {}) : null; })()"), flush=True)
    okb = await drag_onto(p, {"boardBody": True}, {"object": panel, "local": [-60, 5, 0]})
    res = {"board": (okb,) + await surf_ok(p, "board", None, panel, [-60, 5, 0])}
    if not res["board"][1]:
        print("  board after:", await p.js("JSON.stringify(S().scene.board)"), await wp(p, "board"), flush=True)
    lm = next((i["id"] for i in insts if i["type"] == "lm75"), None)
    want = ["lm75", "oled", "seg7", "tm1637", "buzzer"]
    insts = [i for i in insts if i["type"] in want]
    for k, it in enumerate(insts[:len(spots)]):
        okd = await drag_onto(p, {"inst": it["id"]}, {"object": panel, "local": spots[k]}, r_mid=it["id"] == lm)
        res[it["type"]] = (okd,) + await surf_ok(p, "inst", it["id"], panel, spots[k])
    spin = (res.get("lm75", (0, 0, {}))[2] or {}).get("spin")
    report("1. Kéo board + LM75/OLED/TM1637/còi lên mặt tấm ở các chỗ khác nhau (at đúng ±3 mm, pháp tuyến +Y)",
           lm and all(v[0] and v[1] for v in res.values()), res)
    report("1. Phím R khi đang kéo LM75: spin 90°", spin == 90, spin)
    # trượt LM75 trên chính mặt đó
    await drag_onto(p, {"inst": lm}, {"object": panel, "local": [100, 5, -70]})
    ok_sl, a_sl = await surf_ok(p, "inst", lm, panel, [100, 5, -70])
    report("1. Kéo LM75 đang gắn: trượt trên mặt tấm (at đổi, không bị gỡ)", ok_sl, a_sl)
    # kéo cả tấm: mọi thứ đi theo
    things = [("board", None)] + [("inst", i["id"]) for i in insts]
    before = {str(t): (await wp(p, *t))["pos"] for t in things}
    p0 = (await wp(p, "object", panel))["pos"]
    g = await grab_point(p, {"object": panel, "local": [-115, 5, 82]})
    hit = await p.js(f"(() => {{ const h = window.__vhalScene3d._instance._pickAtClient({g['x']}, {g['y']}); "
                     "return h ? (h.object.userData || {}).objId || null : null; })()")
    if hit != panel:
        g = await grab_point(p, {"object": panel})
    await drag(p, (g["x"], g["y"]), (g["x"] + 90, g["y"] + 50))
    p1 = (await wp(p, "object", panel))["pos"]
    d = sub(p1, p0)
    after = {str(t): (await wp(p, *t))["pos"] for t in things}
    follow = {k: near(sub(after[k], before[k]), d, 1.0) for k in before}
    report("1. Kéo tấm bằng chuột: tấm dời, board + mọi linh kiện dời đúng bằng tấm (±1 mm)",
           math.hypot(d[0], d[2]) > 20 and all(follow.values()), {"d": d, "follow": follow})
    # xoay tấm 90° (chọn tấm rồi phím R)
    rel0 = math.dist((await wp(p, "board"))["pos"], p1)
    q0, pq0 = (await wp(p, "board"))["quat"], (await wp(p, "object", panel))["quat"]
    g = await grab_point(p, {"object": panel, "local": [-115, 5, 82]})
    await click(p, g["x"], g["y"])
    print("  selected:", await p.js("[S().selectedObjectId, S().selectedInstanceId, document.activeElement && document.activeElement.tagName]"), flush=True)
    await key(p, "r")
    rel1 = math.dist((await wp(p, "board"))["pos"], (await wp(p, "object", panel))["pos"])
    q1, pq1 = (await wp(p, "board"))["quat"], (await wp(p, "object", panel))["quat"]
    report("1. Chọn tấm + R: tấm xoay 90°, board xoay theo (góc 90°, khoảng cách tới tâm tấm giữ nguyên)",
           abs(qangle(q0, q1) - 90) < 2 and abs(rel1 - rel0) < 1, {"panel": qangle(pq0, pq1), "ang": qangle(q0, q1), "rel": (rel0, rel1)})
    await top(p, False)
    await fit(p)
    sc = await analyze(p)
    report("1. scene.json schema 3, runtime báo ok", json.loads(await p.js("sceneJson()")).get("schema_version") == 3
           and sc.get("ok"), sc)
    ok = await run_fw(p)
    await p.js("fire($('temp-slider'), 32)")
    await asyncio.sleep(6)
    types = await p.js("rxTypes()")
    oled = await p.js("(() => { const m = last('oled'); return m ? JSON.stringify(m).length : 0; })()")
    await shot(p, "f4_1_temp_station.png")
    report("1. Run 04_timer_i2c_thermo trên tấm: firmware chạy, OLED/TM1637/còi có dữ liệu",
           ok and oled > 20 and "seg7" in types, {"running": ok, "types": types, "oled": oled})
    await stop_fw(p)
    SAVED["s1"] = (await export_zip(p, "f4_s1.zip"), await p.js("sceneJson()"), "nucleo_f446re")


# ---------------------------------------------------------------- 2. barie
async def s2(p):
    await p.js("pickBoard('esp32_arduino')")
    ex = await p.js("pickExample('07_barrier')")
    await to3d(p)
    insts = await p.js("S().scene.instances.map(i => ({id: i.id, type: i.type}))")
    sv = next((i["id"] for i in insts if i["type"] == "servo"), None)
    base = await p.js("addLib('[data-material-preset=\"foam-300x200\"]')")
    await top(p)
    await fit(p)
    res = {"board": (await drag_onto(p, {"boardBody": True}, {"object": base, "local": [-75, 5, 0]}),)
           + await surf_ok(p, "board", None, base, [-75, 5, 0])}
    spots = {"hcsr04": [70, 5, 75], "servo": [80, 5, -30], "button": [70, 5, 30]}
    for it in insts:
        sp = spots.get(it["type"])
        if sp:
            res[it["type"]] = (await drag_onto(p, {"inst": it["id"]}, {"object": base, "local": sp}),) \
                + await surf_ok(p, "inst", it["id"], base, sp)
    report("2. Barie: ESP32 + HC-SR04 + servo kéo lên đế fomex", ex and sv and all(v[0] and v[1] for v in res.values())
           and "hcsr04" in res and "servo" in res, {"ex": ex, "insts": insts, "res": res})
    bar = await p.js("addLib('[data-material-preset=\"bar-150\"]')")
    await fit(p)
    okd = await drag_onto(p, {"object": bar}, {"horn": sv})
    a = await p.js(f"att('object', {json.dumps(bar)})")
    report("2. Kéo thanh tới đầu trục servo -> gắn {inst: servo, mount: 'horn'}", okd and a == {"inst": sv, "mount": "horn"}, a)
    await top(p, False)
    await fit(p)
    ok = await run_fw(p)
    await asyncio.sleep(3)
    d0, q0 = await p.js(f"window.__vhalScene3d.hornDeg({json.dumps(sv)})"), (await wp(p, "object", bar))["quat"]
    await p.js("fire($('hcsr04-slider'), 15)")
    d1 = await wait_for(p, f"(d => d > 178 ? d : 0)(window.__vhalScene3d.hornDeg({json.dumps(sv)}))", 10, 0.3)
    q1 = (await wp(p, "object", bar))["quat"]
    await shot(p, "f4_2_barrier_open.png")
    await p.js("fire($('hcsr04-slider'), 100)")
    d2 = await wait_for(p, f"(d => Math.abs(d - 90) < 2 ? d : 0)(window.__vhalScene3d.hornDeg({json.dumps(sv)}))", 10, 0.3)
    q2 = (await wp(p, "object", bar))["quat"]
    report("2. Run barie: 15 cm -> hornDeg 180°, thanh quay 90° (worldPose); 100 cm -> 90°, thanh về chỗ cũ",
           ok and d0 is not None and abs(d0 - 90) < 2 and d1 and abs(qangle(q0, q1) - 90) < 3 and d2 and qangle(q0, q2) < 3,
           {"running": ok, "d0": d0, "d1": d1, "d2": d2, "rot_open": qangle(q0, q1), "rot_close": qangle(q0, q2)})
    await stop_fw(p)
    sc = await analyze(p)
    report("2. scene.json schema 3, runtime báo ok", sc.get("ok"), sc)
    SAVED["s2"] = (await export_zip(p, "f4_s2.zip"), await p.js("sceneJson()"), "esp32_arduino")


# ---------------------------------------------------------------- 3. hộp 5 mặt
async def s3(p):
    await p.js("pickBoard('nucleo_f446re')")
    await p.js("pickExample('05_lcd_dht_sr04')")
    await to3d(p)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.8)
    s0 = await p.js("sceneNoView()")
    lcd = await p.js("addPart('lcd1602')")
    base = await p.js("addLib('[data-material-preset=\"foam-300x200\"]')")
    walls = {}
    for side, (w, h) in (("front", (300, 80)), ("back", (300, 80)), ("left", (190, 80)), ("right", (190, 80))):
        wid = await p.js("addLib('[data-material-preset=\"foam-custom\"]')")
        n = await p.js(f"dims({json.dumps(wid)}, [{w}, {h}, null])")
        await asyncio.sleep(0.3)
        await p.js(f"document.querySelector('[data-tilt-toggle=\"{wid}\"]').click()")
        await asyncio.sleep(0.4)
        walls[side] = wid
    tilts = await p.js(f"{json.dumps(list(walls.values()))}.map(i => [S().getObject(i).tilt, S().getObject(i).prim.size])")
    report("3. 1 đáy 300×200 + 4 tấm chỉnh kích thước bằng ô nhập, bấm 'Dựng đứng' (tilt 90)",
           all(t[0] == 90 for t in tilts) and tilts[0][1] == [300, 80], tilts)
    await top(p)
    await fit(p)
    edge = {"front": ([0, 5, 97.5], False), "back": ([0, 5, -97.5], False),
            "left": ([-147.5, 5, 0], True), "right": ([147.5, 5, 0], True)}
    res = {}
    for side, (loc, rot) in edge.items():
        okd = await drag_onto(p, {"object": walls[side]}, {"object": base, "local": loc}, r_mid=rot)
        ok, a = await surf_ok(p, "object", walls[side], base, loc)
        res[side] = (okd, ok, a)
        await fit(p)
    report("3. Kéo 4 vách đứng lên mép mặt trên của đáy (cạnh trái/phải bấm R xoay 90°)",
           all(v[0] and v[1] for v in res.values())
           and (res["left"][2] or {}).get("spin") in (90, 270), res)
    okb = await drag_onto(p, {"boardBody": True}, {"object": base, "local": [0, 5, 0]})
    okb2, ab = await surf_ok(p, "board", None, base, [0, 5, 0])
    report("3. Nucleo kéo vào bên trong, gắn lên đáy", okb and okb2, ab)
    # LCD lên mặt NGOÀI vách trước: chọn mặt (y=0 hay y=thick) có z thế giới lớn hơn
    zA = (await p.js(f"faceWorld({json.dumps(walls['front'])}, [0, 5, 0])"))[2]
    zB = (await p.js(f"faceWorld({json.dumps(walls['front'])}, [0, 0, 0])"))[2]
    fy = 5 if zA > zB else 0
    await top(p, False)
    await p.js("window.__vhalScene3d._instance.setCameraView([60, 260, 620], [0, 40, 0])")
    await asyncio.sleep(0.5)
    tgt = {"object": walls["front"], "local": [40, fy, 0]}
    okl = await drag_onto(p, {"inst": lcd}, tgt)
    al = await p.js(f"att('inst', {json.dumps(lcd)})")
    lz = (await wp(p, "inst", lcd))["pos"][2]
    wz = (await wp(p, "object", walls["front"]))["pos"][2]
    report("3. LCD kéo lên mặt ngoài vách trước (gắn 3 tầng: LCD -> vách -> đáy), nằm phía ngoài hộp",
           okl and al and al.get("object") == walls["front"] and lz > wz,
           {"attach": al, "lcd_z": lz, "wall_z": wz, "face_y": fy})
    await shot(p, "f4_3_box.png")
    await top(p)
    await fit(p)
    things = [("object", w) for w in walls.values()] + [("board", None), ("inst", lcd)]
    before = {str(t): (await wp(p, *t))["pos"] for t in things}
    b0 = (await wp(p, "object", base))["pos"]
    g = await grab_point(p, {"object": base, "local": [0, 5, -82]})
    await drag(p, (g["x"], g["y"]), (g["x"] - 80, g["y"] + 40))
    d = sub((await wp(p, "object", base))["pos"], b0)
    after = {str(t): (await wp(p, *t))["pos"] for t in things}
    follow = {k: near(sub(after[k], before[k]), d, 1.0) for k in before}
    report("3. Kéo đáy: cả hộp (4 vách, Nucleo, LCD tầng 3) đi theo", math.hypot(d[0], d[2]) > 20 and all(follow.values()),
           {"d": d, "follow": follow})
    final = await p.js("sceneNoView()")
    lcd_pose = await wp(p, "inst", lcd)
    n_undo = 0
    while n_undo < 80 and await p.js("sceneNoView()") != s0:
        await key(p, "z", ctrl=True, wait=0.15)
        n_undo += 1
    empty = await p.js("sceneNoView()") == s0
    n_redo = 0
    while n_redo < 80 and await p.js("sceneNoView()") != final:
        await key(p, "y", ctrl=True, wait=0.15)
        n_redo += 1
    await asyncio.sleep(0.5)
    lcd_pose2 = await wp(p, "inst", lcd)
    report("3. Ctrl+Z từng bước về mạch trống, Ctrl+Y lại đủ: scene.json giống hệt, LCD đúng chỗ trong 3D",
           empty and n_undo == n_redo and await p.js("sceneNoView()") == final and near(lcd_pose["pos"], lcd_pose2["pos"], 0.5),
           {"undo": n_undo, "redo": n_redo, "empty": empty, "lcd": (lcd_pose, lcd_pose2)})
    sc = await analyze(p)
    report("3. runtime báo ok (6 vật thể? 5 tấm, gắn 3 tầng)", sc.get("ok") and sc.get("objects") == 5, sc)
    SAVED["s3"] = (await export_zip(p, "f4_s3.zip"), await p.js("sceneJson()"), "nucleo_f446re")


# ---------------------------------------------------------------- 4. lưu/mở
async def s4(p):
    for k in ("s1", "s2", "s3"):
        if k not in SAVED:
            report(f"4. Mở lại {k}", False, "kịch bản trước không lưu được")
            continue
        path, sj, board = SAVED[k]
        await open_zip(p, path)
        await to3d(p)
        got = await p.js("sceneJson()")
        bsel = await p.js("$('board-select').value")
        n3d = await p.js("window.__vhalScene3d._instance.objectNodes.size")
        sc = await analyze(p)
        report(f"4. Mở lại {os.path.basename(path)}: board {board}, scene.json tương đương JSON, 3D dựng đủ vật thể, runtime ok",
               got and json.loads(got) == json.loads(sj) and bsel == board and n3d == len(json.loads(sj).get("objects", []))
               and sc.get("ok"), {"board": bsel, "n3d": n3d, "eq": got and json.loads(got) == json.loads(sj), "scene": sc})


    # Board đã chọn phải đi theo zip: ví dụ dùng chung F446/F411 trên F411, có tấm + board gắn lên tấm
    await p.js("pickBoard('nucleo_f411re')")
    await p.js("pickExample('06_servo_rgb')")
    await to3d(p)
    pl = await p.js("addLib('[data-material-preset=\"foam-300x200\"]')")
    await top(p)
    await fit(p)
    await drag_onto(p, {"boardBody": True}, {"object": pl, "local": [0, 5, 0]})
    path = await export_zip(p, "f4_s4_f411.zip")
    await p.js("pickBoard('esp32_arduino')")
    await open_zip(p, path)
    bsel = await p.js("$('board-select').value")
    with zipfile.ZipFile(path) as z:
        names = z.namelist()
    report("4. Lưu dự án trên nucleo_f411re (ví dụ dùng chung F446/F411, đấu dây mặc định) rồi mở lại: vẫn là F411",
           bsel == "nucleo_f411re", {"board": bsel, "zip": names})


# ---------------------------------------------------------------- 6. tương thích + 5/5b/7
def zip_member(path, name):
    with zipfile.ZipFile(path) as z:
        for n in z.namelist():
            if n.endswith(name):
                return z.read(n).decode("utf-8")
    return None


async def s5(p):
    await open_zip(p, ZIP)
    await to3d(p)
    orig = zip_member(ZIP, "scene.json")
    got = await p.js("sceneJson()")
    report("6. Mở Final.zip (dự án cũ), không sửa: scene.json giữ y hệt từng byte, không thành schema 3",
           (orig is None or got == orig) and (got is None or json.loads(got).get("schema_version", 1) < 3),
           {"orig": (orig or "")[:120], "got": (got or "")[:120]})
    # Final.zip là dự án CubeMX thô (không có vhal.json): đấu mạch Final bằng click chân 3D như F3
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    ids = await p.js("""(async () => { const o = {};
      for (const [k, t] of [['lcd','lcd1602'],['rtc','ds3231'],['led0','led'],['pump','led'],['sv','servo'],
                            ['b1','button'],['h1','hx711'],['h2','hx711']]) o[k] = await addPart(t);
      return o; })()""")
    await top(p)
    await fit(p)
    steps = [(ids["lcd"], "sda", "PB7"), (ids["lcd"], "scl", "PB6"), (ids["rtc"], "sda", "PB7"), (ids["rtc"], "scl", "PB6"),
             (ids["led0"], "pin", "PA5"), (ids["pump"], "pin", "PA1"), (ids["sv"], "pin", "PA0"), (ids["b1"], "pin", "PC13"),
             (ids["h1"], "sck", "PC0"), (ids["h1"], "dt", "PC1"), (ids["h2"], "sck", "PC2"), (ids["h2"], "dt", "PC3")]
    clicked = []
    for inst, role, bp in steps:
        a, b = await pos(p, {"inst": inst, "role": role}), await pos(p, {"board": bp})
        if a["visible"] and b["visible"]:
            await click(p, a["x"], a["y"])
            await click(p, b["x"], b["y"])
        clicked.append(a["visible"] and b["visible"])
    w = await p.js("JSON.parse(S().files.get('vhal.json') || '{}').wiring || {}")
    report("5. Đấu mạch Final bằng click chân 3D (12 dây)", all(clicked) and (w.get("i2c") or {}).get("bus") == "I2C1_ALT"
           and w.get("servo") == ["PA0"], {"clicked": clicked, "wiring": w})
    await top(p, False)
    plate = await p.js("addLib('[data-material-preset=\"foam-custom\"]')")
    await p.js(f"dims({json.dumps(plate)}, [420, 400, null])")
    await asyncio.sleep(0.4)
    feeder = await p.js("addLib('[data-object-model=\"feeder\"]')")
    await wait_for(p, f"window.__vhalScene3d.screenPos({{mount: [{json.dumps(feeder)}, 'mount_lcd']}}).x !== 0", 20)
    await top(p)
    await fit(p)
    okd = await drag_onto(p, {"object": feeder}, {"object": plate, "local": [0, 5, 0]})
    a = await p.js(f"att('object', {json.dumps(feeder)})")
    report("5. Kéo vỏ feeder lên tấm fomex 420×400 (vật thể gắn lên vật thể)", okd and a and a.get("object") == plate, a)
    sv = await p.js("(S().scene.instances.filter(i => i.type === 'servo')[0] || {}).id")
    await p.js(f"fire(document.querySelector('select[data-object-id={json.dumps(feeder)}][data-pivot-name=\"pivot_door\"]'), {json.dumps(sv)})")
    await asyncio.sleep(0.6)
    await top(p, False)
    await fit(p)
    # 7. hiệu năng: thêm tấm cho đủ 30 vật liệu (nửa fomex, nửa mica, một phần dựng đứng)
    for k in range(29):
        oid = await p.js(f"addLib('[data-material-preset=\"{'foam-a4' if k % 2 else 'mica-clear'}\"]')")
        if k % 3 == 0 and oid:
            await p.js(f"document.querySelector('[data-tilt-toggle=\"{oid}\"]').click()")
    nprim = await p.js("S().getObjects().filter(o => o.prim).length")
    await fit(p)
    ok = await run_fw(p)
    await asyncio.sleep(9)
    await p.js("(()=>{fire($('ds3231-input'),'2026-11-22T07:59:52'); $('btn-ds3231-set').click();})()")
    deg = await wait_for(p, f"(d => d !== null && Math.abs(d + 45) < 1 ? d : 0)(window.__vhalScene3d.pivotDeg({json.dumps(feeder)}, 'pivot_door'))", 25)
    if not deg:
        print("  DIAG feeder:", await p.js(f"""({{servo: __rx.filter(m => m.type === 'servo').slice(-5),
            piv: window.__vhalScene3d.pivotDeg({json.dumps(feeder)}, 'pivot_door'), anim: S().getObject({json.dumps(feeder)}).anim,
            sv: {json.dumps(sv)}, insts: S().scene.instances.filter(i => i.type === 'servo').map(i => i.id),
            clock: $('ds3231-clock').textContent, lcd: [$('lcd-display').dataset.row0, $('lcd-display').dataset.row1],
            hx: $('hx711-input-0') && $('hx711-input-0').value}})"""), flush=True)
    fps = await p.js("window.__vhalScene3d._instance.measureFps(1200)")
    print("  fps:", fps, flush=True)
    await shot(p, "f4_5_feeder_on_plate.png")
    await p.js("fire($('hx711-input-0'), 120)")
    deg2 = await wait_for(p, f"(d => d !== null && Math.abs(d) < 1 ? 'zero' : 0)(window.__vhalScene3d.pivotDeg({json.dumps(feeder)}, 'pivot_door'))", 25)
    report("5. Final chạy với feeder trên tấm: cửa xả -45° rồi 0°", ok and deg and deg2, {"running": ok, "deg": deg, "deg2": deg2})
    report(f"7. {nprim} tấm + feeder + Final đang chạy: ≥ 30 fps trên SwiftShader", nprim >= 30 and fps and
           (fps.get("fps") if isinstance(fps, dict) else fps) >= 30, {"n": nprim, "fps": fps})
    await stop_fw(p)
    await asyncio.sleep(1.5)
    f0 = await p.js("window.__vhalScene3d.frames")
    await asyncio.sleep(1.5)
    report("7. Cảnh đứng yên không vẽ thêm khung", await p.js("window.__vhalScene3d.frames") == f0)


async def s5b(p):
    await p.js("pickBoard('nucleo_f446re')")
    await p.js("pickExample('05_lcd_dht_sr04')")
    await to3d(p)
    vhal0 = await p.js("S().files.get('vhal.json')")
    plate = await p.js("addLib('[data-material-preset=\"foam-300x200\"]')")
    refs = ["breadboard_830", "resistor", "resistor", "resistor", "esp32_cam", "a4988", "nema17"]   # F5: bluepill_f103, F6: l298n/dc_motor, M3: arduino_uno thành mô phỏng thật
    spots = [[-60, 5, -40], [-100, 5, 60], [-80, 5, 60], [-60, 5, 60], [40, 5, -50], [90, 5, 40], [30, 5, 60]]
    ids = []
    for r in refs:
        ids.append(await p.js(f"addLib('[data-visual-ref=\"{r}\"]')"))
    await top(p)
    await fit(p)
    res = {}
    for i, sp in zip(ids, spots):
        okd = await drag_onto(p, {"object": i}, {"object": plate, "local": sp})
        res[i] = (okd,) + await surf_ok(p, "object", i, plate, sp, tol=4)
    report("5b. 7 linh kiện chỉ hình (breadboard, 3 điện trở, ESP32-CAM, A4988, NEMA17) kéo lên tấm fomex",
           all(ids) and all(v[0] and v[1] for v in res.values()), res)
    vhal_mid = await p.js("S().files.get('vhal.json')")
    # ref lạ: chỉ có qua file -> sửa scene.json trong zip rồi mở lại như người dùng sửa tay
    path = await export_zip(p, "f4_5b_pre.zip")
    with zipfile.ZipFile(path) as z:
        items = {n: z.read(n) for n in z.namelist()}
    sname = next(n for n in items if n.endswith("scene.json"))
    sc = json.loads(items[sname])
    sc["objects"].append({"id": "vx_unknown", "name": "Lạ", "prim": {"type": "visual", "ref": "xyz_unknown", "size": [30, 10, 20]},
                          "pos": [0, 0], "rot": 0, "attach": {"object": plate, "at": [100, 5, -60], "normal": [0, 1, 0], "spin": 0}})
    items[sname] = json.dumps(sc, ensure_ascii=False, indent=2).encode("utf-8")
    path2 = os.path.join(OUT, "f4_5b.zip")
    with zipfile.ZipFile(path2, "w") as z:
        for n, b in items.items():
            z.writestr(n, b)
    await open_zip(p, path2)
    await to3d(p)
    all_ids = ids + ["vx_unknown"]
    info = await p.js(f"""{json.dumps(all_ids)}.map(i => {{ const n = window.__vhalScene3d._instance.objectNodes.get(i);
        const row = document.querySelector(`.wiring-object-row[data-object-id="${{i}}"] .wiring-visual-badge`);
        return [i, n ? n.built.visualBadge : null, n ? n.built.source : null, row ? row.textContent : null]; }})""")
    report("5b. Mở lại có ref lạ 'xyz_unknown': 8 vật đều dựng được, có nhãn 'chưa mô phỏng' (3D + bảng), ref lạ là hộp xám",
           all(x[1] == "chưa mô phỏng" and x[3] and "chưa mô phỏng" in x[3] for x in info) and info[-1][2] == "fallback", info)
    await p.js("$('btn-view-2d').click()")
    await asyncio.sleep(0.8)
    n2d = await p.js("(document.getElementById('workbench-2d').textContent.match(/chưa mô phỏng/g) || []).length")
    await p.js("$('btn-view-3d').click()")
    await wait_for(p, "window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", 20)
    report("5b. 2D cũng ghi 'chưa mô phỏng' cho cả 8", n2d >= 8, n2d)
    vhal1 = await p.js("S().files.get('vhal.json')")
    # Xuất zip giờ ghi kèm {"board", "wiring": "default"} khi chưa có vhal.json (19.4) -> sau mở lại so theo nghĩa
    w1 = json.loads(vhal1).get("wiring") if vhal1 else "default"
    w0 = json.loads(vhal0).get("wiring") if vhal0 else "default"
    report("5b. Thêm 8 linh kiện chỉ hình: vhal.json không đổi một byte; mở lại vẫn cùng đấu dây",
           vhal_mid == vhal0 and w1 == w0, {"mid_eq": vhal_mid == vhal0, "w0": w0, "w1": w1})
    path3 = await export_zip(p, "f4_5b_after.zip")
    sc2 = json.loads(zip_member(path3, "scene.json"))
    scr = await analyze(p)
    report("5b. Lưu lại giữ nguyên cả ref lạ; runtime ok",
           any(o.get("prim", {}).get("ref") == "xyz_unknown" for o in sc2["objects"]) and sc2 == sc and scr.get("ok"),
           {"eq": sc2 == sc, "scene": scr})
    await shot(p, "f4_5b_visual.png")
    # Giới hạn 19.2: UI không được tạo scene mà runtime coi là hỏng
    await p.js(f"dims({json.dumps(plate)}, [null, null, 50])")
    await asyncio.sleep(0.4)
    th = await p.js(f"S().getObject({json.dumps(plate)}).prim.thick")
    scr = await analyze(p)
    report("6. Ô nhập độ dày 50 mm (ngoài 1–20 mm của 19.2): UI không nhận, scene vẫn hợp lệ", th <= 20 and scr.get("ok"),
           {"thick": th, "scene": scr})


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=1600, height=1500, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await p.js(H)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && $('board-select').options.length > 3)", 60)
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s5b", s5b)):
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
    prof = tempfile.mkdtemp(prefix="cdp-f4acc-")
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

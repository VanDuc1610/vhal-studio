"""Nghiệm thu F3 18.7: dựng thiết bị Final trong vỏ feeder bằng chuột/phím thật của CDP (kéo-để-gắn, kéo cả
thiết bị, chuột phải Gỡ khỏi vỏ, Delete, Ctrl+Z), Run code thật, cửa xả theo servo, 2D đồng bộ.
Dùng: python coordination/f3_accept_final.py <repo> <Final.zip gốc> <out_dir>"""
import asyncio, base64, json, os, subprocess, sys, tempfile, time
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8015, 9465
URL = f"http://127.0.0.1:{PORT}/"
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
os.makedirs(OUT, exist_ok=True)
results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {detail}"), flush=True)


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


# Ghi mọi sự kiện WS từ bridge (servo/gpio/lcd/uart) để đọc đúng cái firmware phát.
RX_HOOK = r"""
(() => {
  window.__rx = [];
  const W = window.WebSocket;
  window.WebSocket = function (...a) {
    const ws = new W(...a);
    ws.addEventListener('message', (e) => { try { window.__rx.push(JSON.parse(e.data)); } catch (_) {} });
    const s = ws.send.bind(ws);
    ws.send = (d) => { try { const m = JSON.parse(d); m.__tx = true; window.__rx.push(m); } catch (_) {} return s(d); };
    return ws;
  };
  window.WebSocket.prototype = W.prototype;
  Object.assign(window.WebSocket, W);
})();
"""

H = r"""
window.$ = id => document.getElementById(id);
window.sleep = ms => new Promise(r => setTimeout(r, ms));
window.fire = (el, v) => { el.value = String(v); el.dispatchEvent(new Event('input', {bubbles: true}));
                           el.dispatchEvent(new Event('change', {bubbles: true})); };
window.newest = (type) => { const l = window.__vhalStore.scene.instances.filter(i => i.type === type); return l[l.length - 1]; };
window.addPart = async (type) => { const b = document.querySelector(`[data-part-type="${type}"]`);
  if (!b || b.disabled) throw new Error('không thêm được ' + type); b.click(); await sleep(250); return newest(type).id; };
window.setPin = async (id, role, v) => { const s = document.querySelector(`select[data-inst-id="${id}"][data-pin-role="${role}"]`);
  if (!s) throw new Error(`không có ô chân ${id}.${role}`);
  if (![...s.options].some(o => o.value === v)) throw new Error(`ô ${id}.${role} không có lựa chọn ${v}`);
  fire(s, v); await sleep(250); };
window.setProp = async (id, field, v) => { const s = document.querySelector(`[data-inst-id="${id}"][data-prop-field="${field}"]`);
  if (!s) throw new Error(`không có ô thuộc tính ${id}.${field}`); fire(s, v); await sleep(250); };
window.last = (type, key) => { for (let i = __rx.length - 1; i >= 0; i--) { const m = __rx[i];
  if (m.type === type && (key === undefined || key(m))) return m; } return null; };
window.st = () => ({ fw: $('fw-status-text').dataset.state, clock: $('ds3231-clock').textContent,
  lcd: [$('lcd-display').dataset.row0 || '', $('lcd-display').dataset.row1 || ''],
  servo: (last('servo', m => m.id === 0) || {}).us,
  pump: (last('gpio', m => m.pin === 1) || {}).val,
  serial: $('serial-output').textContent.trim().split('\n').slice(-2).join(' | '),
  uart: $('serial-uart-info') ? $('serial-uart-info').textContent : '' });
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



WANT = {"leds": ["PA5", "PA1"], "servo": ["PA0"], "buttons": ["PC13"],
        "hx711": [["PC0", "PC1"], ["PC2", "PC3"]], "i2c": {"bus": "I2C1_ALT", "lcd1602": 39, "ds3231": 104}}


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
    await asyncio.sleep(0.25)


async def drag(p, a, b, steps=12):
    await uncover(p, a[0], a[1])
    await uncover(p, b[0], b[1])
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=a[0], y=a[1], buttons=0)
    await press(p, "mousePressed", *a)
    for i in range(1, steps + 1):
        x = a[0] + (b[0] - a[0]) * i / steps
        y = a[1] + (b[1] - a[1]) * i / steps
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, button="left", buttons=1)
        await asyncio.sleep(0.02)
    await press(p, "mouseReleased", *b)
    await asyncio.sleep(0.3)


KEYS = {"Delete": 46, "Escape": 27, "z": 90, "y": 89, "r": 82}


async def key(p, k, ctrl=False):
    for t in ("keyDown", "keyUp"):
        await p.cmd("Input.dispatchKeyEvent", type=t, key=k, code=("Key" + k.upper()) if len(k) == 1 else k,
                    windowsVirtualKeyCode=KEYS[k], modifiers=2 if ctrl else 0)
    await asyncio.sleep(0.35)


async def pos(p, target):
    return await p.js(f"window.__vhalScene3d.screenPos({json.dumps(target)})")


async def wire(p, inst, role, board_pin):
    """Click chân linh kiện rồi click chân header; nếu bị che thì bấm Vừa khung và thử lại."""
    a = b = None
    for _ in range(2):
        a = await pos(p, {"inst": inst, "role": role})
        b = await pos(p, {"board": board_pin})
        if a["visible"] and b["visible"]:
            await click(p, a["x"], a["y"])
            await click(p, b["x"], b["y"])
            return True
        await p.js("document.getElementById('btn-3d-fit').click()")
        await asyncio.sleep(0.5)
    print(f"  không click được {inst}.{role} -> {board_pin}: {a} {b}", flush=True)
    return False


def pins_of(w):
    g = lambda b: b["pin"] if isinstance(b, dict) else b
    i2c = {}
    for k, v in (w.get("i2c") or {}).items():
        if k in ("bus", "lcd1602", "ds3231"):
            i2c[k] = int(v, 0) if isinstance(v, str) and k != "bus" else v
    return {"leds": w.get("leds"), "servo": w.get("servo"), "buttons": [g(b) for b in w.get("buttons") or []],
            "hx711": [[h["sck"], h["dt"]] for h in w.get("hx711") or [] if h], "i2c": i2c}


async def rclick(p, x, y):
    await uncover(p, x, y)
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=x, y=y, buttons=0)
    await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=x, y=y, button="right", buttons=2, clickCount=1)
    await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=x, y=y, button="right", buttons=0, clickCount=1)
    await asyncio.sleep(0.4)


async def fit(p):
    await p.js("document.getElementById('btn-3d-fit').click()")
    await asyncio.sleep(0.6)


async def grab_point(p, target):
    """Điểm click được trên thân vật: screenPos, nếu bị dây/vật khác che thì dò quanh tâm (như người dùng nắm
    chỗ khác của linh kiện). Chỉ dùng hàm pick của cảnh để CHỌN điểm; thao tác vẫn là chuột thật."""
    a = await pos(p, target)
    if a["visible"] or not a["x"]:
        return a
    kind, key = ("instBody", "instId") if "inst" in target else ("object", "objId")
    want = target.get("inst") or target.get("object")
    for dx, dy in [(dx, dy) for r in (8, 16, 24, 32, 44) for dx in (-r, 0, r) for dy in (-r, 0, r) if dx or dy]:
        x, y = a["x"] + dx, a["y"] + dy
        u = await p.js(f"(() => {{ const h = window.__vhalScene3d._instance._pickAtClient({x}, {y});"
                       " return h ? (h.object.userData || {}) : null; })()")
        if u and u.get("hitKind") == kind and u.get(key) == want:
            return {"x": x, "y": y, "visible": True, "probed": [dx, dy]}
    return a


async def drag_to(p, src, dst):
    """Kéo bằng chuột thật từ thân vật src tới screenPos(dst)."""
    a, b = await grab_point(p, src), await pos(p, dst)
    if not (a["visible"] and b["x"] and b["y"]):
        return False, (a, b)
    await drag(p, (a["x"], a["y"]), (b["x"], b["y"]), steps=20)
    return True, (a, b)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=1600, height=1500, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await p.js(H)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && document.getElementById('input-open-zip'))", 60)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[ZIP], nodeId=node["nodeId"])
    await wait_for(p, "$('board-select').value === 'nucleo_l476rg' && window.__vhalStore.files.has('Core/Src/main.c')", 30)
    await p.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await p.js("$('btn-view-3d').click()")
    ok = await wait_for(p, "!!(window.__vhalScene3d.ready && window.__vhalScene3d.mode === '3d')", 30)
    report("Mở Final.zip, cảnh 3D sẵn sàng", ok)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    ids = await p.js("""(async () => { const o = {};
      for (const [k, t] of [['lcd','lcd1602'],['rtc','ds3231'],['led0','led'],['pump','led'],['sv','servo'],
                            ['b1','button'],['h1','hx711'],['h2','hx711']]) o[k] = await addPart(t);
      return o; })()""")
    await p.js("$('workbench-3d').scrollIntoView({behavior:'instant', block:'center'})")
    await p.js("document.getElementById('btn-3d-top').click()")
    await asyncio.sleep(0.5)
    await fit(p)
    steps = [(ids["lcd"], "sda", "PB7"), (ids["lcd"], "scl", "PB6"), (ids["rtc"], "sda", "PB7"), (ids["rtc"], "scl", "PB6"),
             (ids["led0"], "pin", "PA5"), (ids["pump"], "pin", "PA1"), (ids["sv"], "pin", "PA0"), (ids["b1"], "pin", "PC13"),
             (ids["h1"], "sck", "PC0"), (ids["h1"], "dt", "PC1"), (ids["h2"], "sck", "PC2"), (ids["h2"], "dt", "PC3")]
    clicked = [await wire(p, *s) for s in steps]
    await asyncio.sleep(0.8)
    w_before = await p.js("JSON.parse(window.__vhalStore.files.get('vhal.json')).wiring")
    report("Dựng mạch Final bằng click chân trên cảnh 3D (như F2)", all(clicked) and pins_of(w_before) == WANT,
           (clicked, pins_of(w_before)))

    # Thêm vỏ máy từ thư viện vật thể
    await p.js("document.querySelector('[data-object-model=\"feeder\"]').click()")
    await asyncio.sleep(1.5)
    obj = await p.js("(window.__vhalStore.getObjects()[0] || {}).id || null")
    loaded = await wait_for(p, f"window.__vhalScene3d.screenPos({{mount: [{json.dumps(obj)}, 'mount_lcd']}}).x !== 0", 20)
    report("Thêm vỏ 'feeder' từ thư viện vật thể; model nạp được, có điểm gắn", bool(obj) and bool(loaded), obj)
    await p.js("document.getElementById('btn-3d-top').click()")
    await asyncio.sleep(0.4)
    await p.js("document.getElementById('btn-3d-mounts').click()")
    # Vỏ mới được đặt tại gốc, đè lên mạch -> bật "Vỏ trong suốt" như người dùng sẽ làm (18.4)
    await p.js("document.getElementById('btn-3d-xray').click()")
    await fit(p)

    # Kéo-để-gắn bằng chuột thật
    res = {}
    for k, m in (("sv", "mount_servo"), ("lcd", "mount_lcd"), ("h1", "mount_scale_A"), ("h2", "mount_scale_B")):
        okd, info = await drag_to(p, {"inst": ids[k]}, {"mount": [obj, m]})
        at = await p.js(f"window.__vhalStore.getInstance({json.dumps(ids[k])}).attach || null")
        res[k] = (okd, at)
        if not okd:
            print("  DIAG drag", k, m, info, flush=True)
            hit = await p.js(f"(() => {{ const h = window.__vhalScene3d._instance._pickAtClient({info[0]['x']}, {info[0]['y']});"
                             " if (!h) return null; const u = h.object.userData || {};"
                             " return {kind: u.hitKind, inst: u.instId, role: u.role, obj: u.objId, name: h.object.name, d: h.distance}; })()")
            print("  DIAG hit", hit, flush=True)
    report("Kéo servo/LCD/2 cân bằng chuột vào đúng điểm gắn",
           all(r[0] and r[1] and r[1]["object"] == obj for r in res.values())
           and [res[k][1]["mount"].lower() for k in ("sv", "lcd", "h1", "h2")] ==
           ["mount_servo", "mount_lcd", "mount_scale_a", "mount_scale_b"], res)
    # Board và pivot qua menu có sẵn (18.4)
    await p.js(f"fire(document.querySelector('select[data-mount-target=\"board\"]'), {json.dumps(obj + '::mount_board')})")
    await asyncio.sleep(0.5)
    await p.js(f"fire(document.querySelector('select[data-object-id={json.dumps(obj)}][data-pivot-name=\"pivot_door\"]'), {json.dumps(ids['sv'])})")
    await asyncio.sleep(0.8)
    sc = await p.js("JSON.parse(window.__vhalStore.files.get('scene.json'))")
    w_after = await p.js("JSON.parse(window.__vhalStore.files.get('vhal.json')).wiring")
    anim = ((sc.get("objects") or [{}])[0].get("anim") or {}).get("pivot_door", {}).get("follow", {})
    report("Board gắn mount_board; cửa xả theo servo; scene.json schema 2",
           sc.get("schema_version") == 2 and (sc.get("board") or {}).get("attach", {}).get("mount", "").lower() == "mount_board"
           and anim.get("inst") == ids["sv"], {"board": sc.get("board"), "anim": anim, "v": sc.get("schema_version")})
    report("vhal.json GIỐNG HỆT khi chưa có vỏ (vỏ không đổi điện)", w_after == w_before)
    files = await p.js("[...window.__vhalStore.files.entries()].map(([path, content]) => ({path, content}))")
    an = httpx.post(URL + "api/project/analyze", json={"files": files, "board": "nucleo_l476rg"}, timeout=30).json()
    scr = (an.get("analysis") or {}).get("scene") or {}
    report("Runtime kiểm scene.json do UI ghi: hợp lệ (ok, 1 vật thể, 8 linh kiện)",
           scr.get("ok") and scr.get("objects") == 1 and scr.get("instances") == 8, scr)

    # Kéo cả thiết bị bằng chuột: mọi thứ gắn đi theo, pos cục bộ không đổi, Ctrl+Z một bước
    local_before = await p.js("JSON.stringify(window.__vhalStore.scene.instances.map(i => [i.id, i.pos]))")
    obj_before = await p.js(f"JSON.stringify(window.__vhalStore.getObject({json.dumps(obj)}).pos)")
    await p.js("document.getElementById('btn-3d-xray').click()")   # vỏ đục lại để nắm được vỏ
    await asyncio.sleep(0.4)
    sv_scr0 = await pos(p, {"inst": ids["sv"]})
    o = await grab_point(p, {"object": obj})
    if o["visible"]:
        await drag(p, (o["x"], o["y"]), (o["x"] + 120, o["y"] + 60), steps=20)
    obj_after = await p.js(f"JSON.stringify(window.__vhalStore.getObject({json.dumps(obj)}).pos)")
    local_after = await p.js("JSON.stringify(window.__vhalStore.scene.instances.map(i => [i.id, i.pos]))")
    sv_scr1 = await pos(p, {"inst": ids["sv"]})
    moved = abs(sv_scr1["x"] - sv_scr0["x"]) + abs(sv_scr1["y"] - sv_scr0["y"])
    report("Kéo vỏ bằng chuột: vỏ đổi vị trí, servo gắn trên vỏ đi theo trên màn hình, pos cục bộ không đổi",
           o["visible"] and obj_after != obj_before and local_after == local_before and moved > 30,
           {"obj": (obj_before, obj_after), "servoScreenShift": moved})
    if obj_after != obj_before:
        await key(p, "z", ctrl=True)
    report("Ctrl+Z: cả cụm về chỗ cũ bằng 1 bước", obj_after != obj_before and
           await p.js(f"JSON.stringify(window.__vhalStore.getObject({json.dumps(obj)}).pos)") == obj_before)
    await fit(p)

    # Run Final thật: cửa xả theo servo
    await p.js("$('btn-run').click()")
    ok = await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
    await asyncio.sleep(9)
    await p.js("(()=>{fire($('ds3231-input'),'2026-11-22T07:59:52'); $('btn-ds3231-set').click();})()")
    await asyncio.sleep(12)
    s = await p.js("st()")
    deg = await p.js(f"window.__vhalScene3d.pivotDeg({json.dumps(obj)}, 'pivot_door')")
    report("Run Final: servo 1500 µs -> cửa xả -45°", ok and s.get("servo") == 1500 and deg is not None and abs(deg + 45) < 1,
           {"servo": s.get("servo"), "deg": deg})
    await p.js("document.getElementById('btn-3d-xray').click()")
    await asyncio.sleep(0.5)
    await shot(p, "f3_device_door_open_opaque.png")
    await p.js("fire($('hx711-input-0'), 120)")
    await asyncio.sleep(10)
    s = await p.js("st()")
    deg = await p.js(f"window.__vhalScene3d.pivotDeg({json.dumps(obj)}, 'pivot_door')")
    report("Cân 120 g: servo 1000 µs -> cửa xả 0°; LCD có chữ",
           s.get("servo") == 1000 and deg is not None and abs(deg) < 1 and any(s["lcd"]), {"servo": s.get("servo"), "deg": deg, "lcd": s["lcd"]})
    fps = await p.js("window.__vhalScene3d._instance.measureFps(1000)")
    print("  fps (SwiftShader CPU, ép vẽ liên tục):", fps, flush=True)
    await p.js("$('btn-stop').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'stopped'", 20)
    deg_stop = await p.js(f"window.__vhalScene3d.pivotDeg({json.dumps(obj)}, 'pivot_door')")
    report("Stop: cửa giữ góc cuối", deg_stop is not None and abs(deg_stop) < 1, deg_stop)
    await p.js("document.getElementById('btn-3d-xray').click()")
    xr = await p.js("document.getElementById('btn-3d-xray').getAttribute('aria-pressed')")
    print("  xray:", xr, flush=True)
    await fit(p)

    # Gắn trùng mount bị chặn (kéo LED0 vào mount_lcd đã có LCD)
    await drag_to(p, {"inst": ids["led0"]}, {"mount": [obj, "mount_lcd"]})
    r = await p.js(f"""({{ led: window.__vhalStore.getInstance({json.dumps(ids['led0'])}).attach || null,
                         lcd: (window.__vhalStore.getInstance({json.dumps(ids['lcd'])}).attach || {{}}).mount }})""")
    report("Kéo LED vào mount_lcd đã có LCD: bị chặn, LCD giữ chỗ", r.get("led") is None and (r.get("lcd") or "").lower() == "mount_lcd", r)

    # Gỡ servo bằng chuột phải -> "Gỡ khỏi vỏ": giữ vị trí thế giới
    WPOS = ("(id => { const n = window.__vhalScene3d._instance.instanceNodes.get(id); const v = n.root.getWorldPosition("
            "new n.root.position.constructor()); return [v.x, v.y, v.z]; })")
    w0 = await p.js(f"{WPOS}({json.dumps(ids['sv'])})")
    a0 = await grab_point(p, {"inst": ids["sv"]})
    await rclick(p, a0["x"], a0["y"])
    item = await p.js("""(() => { const b = [...document.querySelectorAll('.wb3d-context-menu *')]
        .find(e => /Gỡ khỏi vỏ/.test(e.textContent) && e.children.length === 0);
      if (!b) return null; const r = b.getBoundingClientRect(); return {x: r.x + r.width / 2, y: r.y + r.height / 2}; })()""")
    if item:
        await click(p, item["x"], item["y"])
    await asyncio.sleep(0.4)
    w1 = await p.js(f"{WPOS}({json.dumps(ids['sv'])})")
    att = await p.js(f"window.__vhalStore.getInstance({json.dumps(ids['sv'])}).attach || null")
    dxz = abs(w1[0] - w0[0]) + abs(w1[2] - w0[2])
    report("Chuột phải servo -> 'Gỡ khỏi vỏ': gỡ ra, giữ vị trí X/Z thế giới (≤ 1 mm), hạ xuống mặt bàn",
           bool(item) and att is None and dxz <= 1.0, {"menu": item, "attach": att, "before": w0, "after": w1})

    # Xóa vỏ bằng click + Delete: linh kiện còn nguyên, Ctrl+Z trả lại đủ
    o = await grab_point(p, {"object": obj})
    await click(p, o["x"], o["y"])
    await key(p, "Delete")
    r = await p.js("({objs: window.__vhalStore.getObjects().length, insts: window.__vhalStore.scene.instances.length,"
                   " attached: window.__vhalStore.scene.instances.filter(i => i.attach).length,"
                   " board: !!(window.__vhalStore.scene.board || {}).attach})")
    report("Click vỏ + Delete: vỏ bị xóa, 8 linh kiện còn nguyên và được gỡ ra", r == {"objs": 0, "insts": 8, "attached": 0, "board": False}, r)
    await key(p, "z", ctrl=True)
    r = await p.js("({objs: window.__vhalStore.getObjects().length, attached: window.__vhalStore.scene.instances.filter(i => i.attach).length,"
                   " board: !!(window.__vhalStore.scene.board || {}).attach})")
    report("Ctrl+Z: vỏ trở lại cùng LCD + 2 cân đang gắn và board", r == {"objs": 1, "attached": 3, "board": True}, r)

    # 2D thấy cùng dữ liệu
    await p.js("$('btn-view-2d').click()")
    await asyncio.sleep(0.8)
    d2 = await p.js(f"""({{ obj: !!document.querySelector('#workbench-2d .wb2d-object[data-obj-id={json.dumps(obj)}]'),
                         pins: (document.getElementById('workbench-2d').textContent.match(/📌/g) || []).length }})""")
    report("2D: thấy vỏ (hình nhìn từ trên) và ghim trên các thứ đang gắn", d2["obj"] and d2["pins"] >= 3, d2)
    await p.js("$('btn-view-3d').click()")
    await wait_for(p, "window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", 20)
    await asyncio.sleep(1.0)
    f0 = await p.js("window.__vhalScene3d.frames")
    await asyncio.sleep(1.5)
    report("Cảnh đứng yên không vẽ thêm khung", await p.js("window.__vhalScene3d.frames") == f0)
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
    prof = tempfile.mkdtemp(prefix="cdp-f3acc-")
    ch = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}",
                           "--no-first-run", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

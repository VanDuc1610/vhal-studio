"""Nghiệm thu F2 17.9: dựng mạch Final CHỈ trong cảnh 3D bằng chuột/phím thật của CDP (click chân,
kéo thả, Delete, Ctrl+Z/Y), mở Final.zip GỐC, Run code thật, tháo dây trên cảnh, đồng bộ 2D <-> 3D.
Dùng: python coordination/f2_accept_final.py <repo> <Final.zip gốc> <out_dir>"""
import asyncio, base64, json, os, subprocess, sys, tempfile, time
import httpx, websockets
import u1a_nav

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8014, 9464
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


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=1600, height=1500, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await p.js(H)
    ready = await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && document.getElementById('input-open-zip'))", 60)
    print("  app ready:", ready, flush=True)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[ZIP], nodeId=node["nodeId"])
    loaded = await wait_for(p, "$('board-select').value === 'nucleo_l476rg' && window.__vhalStore.files.has('Core/Src/main.c')", 30)
    print("  zip loaded:", loaded, await p.js("({board: $('board-select').value, n: window.__vhalStore.files.size})"), flush=True)
    await p.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await p.js("$('btn-view-3d').click()")
    ok = await wait_for(p, "!!(window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalScene3d.mode === '3d')", 30)
    report("Mở Final.zip: cảnh 3D sẵn sàng", ok, await p.js("window.__vhalScene3d && window.__vhalScene3d.mode"))
    lay = await p.js("!!((window.__vhalStore.profile || {}).layout)")
    report("Board 3D dùng layout thật từ boards.json", lay, lay)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    ids = await p.js("""(async () => { const o = {};
      for (const [k, t] of [['lcd','lcd1602'],['rtc','ds3231'],['led0','led'],['pump','led'],['sv','servo'],
                            ['b1','button'],['h1','hx711'],['h2','hx711']]) o[k] = await addPart(t);
      return o; })()""")
    await p.js("$('workbench-3d').scrollIntoView({behavior:'instant', block:'center'})")
    await p.js("document.getElementById('btn-3d-top').click()")
    await asyncio.sleep(0.5)
    await p.js("document.getElementById('btn-3d-fit').click()")
    await asyncio.sleep(0.8)
    await shot(p, "f2_parts_added.png")
    steps = [(ids["lcd"], "sda", "PB7"), (ids["lcd"], "scl", "PB6"), (ids["rtc"], "sda", "PB7"), (ids["rtc"], "scl", "PB6"),
             (ids["led0"], "pin", "PA5"), (ids["pump"], "pin", "PA1"), (ids["sv"], "pin", "PA0"),
             (ids["b1"], "pin", "PC13"),
             (ids["h1"], "sck", "PC0"), (ids["h1"], "dt", "PC1"), (ids["h2"], "sck", "PC2"), (ids["h2"], "dt", "PC3")]
    clicked = []
    for s in steps:
        clicked.append(await wire(p, *s))
    await asyncio.sleep(1.0)
    st = await p.js("({w: JSON.parse(window.__vhalStore.files.get('vhal.json')||'{}').wiring || {},"
                    " drafts: window.__vhalStore.scene.instances.filter(i => i.slot === null).map(i => i.type)})")
    got = pins_of(st["w"])
    report("Nối dây chỉ bằng click chân trên cảnh 3D: mọi click đều trúng", all(clicked), clicked)
    report("vhal.json đúng mạch Final (chân; I2C1_ALT chọn theo PB7/PB6; DS3231 theo bus)",
           got == WANT and not st["drafts"], json.dumps({"got": got, "drafts": st["drafts"]}, ensure_ascii=False))
    await shot(p, "f2_final_wired.png")

    # Kéo thả trên cảnh: scene.json đổi, Ctrl+Z một bước, 2D cùng dữ liệu
    sv = json.dumps(ids["sv"])
    before = await p.js(f"JSON.stringify(window.__vhalStore.getInstance({sv}).pos)")
    a = await pos(p, {"inst": ids["sv"]})
    if a["visible"]:
        await drag(p, (a["x"], a["y"]), (a["x"] + 60, a["y"] + 40))
    after = await p.js(f"JSON.stringify(window.__vhalStore.getInstance({sv}).pos)")
    sc = await p.js(f"JSON.stringify(JSON.parse(window.__vhalStore.files.get('scene.json')).instances.find(i => i.id === {sv}).pos)")
    report("Kéo servo bằng chuột trên cảnh 3D -> scene.json đổi vị trí", a["visible"] and before != after and sc == after,
           (a, before, after, sc))
    await key(p, "z", ctrl=True)
    back = await p.js(f"JSON.stringify(window.__vhalStore.getInstance({sv}).pos)")
    report("Ctrl+Z (phím thật) trả servo về chỗ cũ bằng 1 bước", back == before, (before, back))
    await key(p, "y", ctrl=True)
    redo = await p.js(f"JSON.stringify(window.__vhalStore.getInstance({sv}).pos)")
    await p.js("$('btn-view-2d').click()")
    await asyncio.sleep(0.8)
    d2 = await p.js(f"""(() => {{ const el = document.querySelector('.wb2d-part[data-inst-id={sv}]');
      return {{ parts: document.querySelectorAll('.wb2d-part').length, found: !!el, mode: window.__vhalScene3d.mode,
               storePos: JSON.stringify(window.__vhalStore.getInstance({sv}).pos) }}; }})()""")
    report("Ctrl+Y làm lại; chuyển 2D thấy đủ 8 linh kiện cùng vị trí trong store",
           redo == after and d2["parts"] == 8 and d2["found"] and d2["storePos"] == after, (redo, d2))
    await p.js("$('btn-view-3d').click()")
    await wait_for(p, "window.__vhalScene3d.mode === '3d' && window.__vhalScene3d.ready", 20)
    await p.js("document.getElementById('btn-3d-top').click()")
    await asyncio.sleep(0.6)

    # Run code Final thật
    await p.js("$('btn-run').click()")
    ok = await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
    report("Run Final -> running", ok, await p.js("st()"))
    await asyncio.sleep(9)
    await p.js("(()=>{fire($('ds3231-input'),'2026-11-22T07:59:52'); $('btn-ds3231-set').click();})()")
    f0 = await p.js("window.__vhalScene3d.frames")
    await asyncio.sleep(12)
    s = await p.js("st()")
    f1 = await p.js("window.__vhalScene3d.frames")
    report("Servo 1500 µs + bơm bật; cảnh 3D vẽ lại theo trạng thái chạy",
           s["servo"] == 1500 and s["pump"] == 1 and f1 > f0, {**s, "frames": [f0, f1]})
    await shot(p, "f2_final_running_open.png")
    await p.js("fire($('hx711-input-0'), 120)")
    await asyncio.sleep(10)
    s = await p.js("st()")
    report("Cân 120 g -> servo 1000 µs; LCD có chữ", s["servo"] == 1000 and any(s["lcd"]), s)
    fps = await p.js("window.__vhalScene3d._instance.measureFps(1000)")
    print("  fps (ép vẽ liên tục 1 s, SwiftShader CPU):", fps, flush=True)
    # Chỉ ghi số đo: mục tiêu 17.7 (>= 30 fps) là trên GPU tích hợp; SwiftShader vẽ bằng CPU nên không dùng để đạt/trượt.
    report("Đo được năng lực vẽ khi chạy Final (ghi vào báo cáo)", (fps or {}).get("frames", 0) > 0, fps)
    await shot(p, "f2_final_running.png")
    await p.js("fire($('hx711-input-0'), 500); fire($('hx711-input-1'), 50)")
    await asyncio.sleep(1.5)
    await p.js("$('btn-stop').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'stopped'", 20)

    # Tháo dây SCK của cân A bằng click dây + phím Delete thật
    w = await pos(p, {"wire": [ids["h1"], "sck"]})
    if w["visible"]:
        await click(p, w["x"], w["y"])
        await key(p, "Delete")
    h1, h2 = json.dumps(ids["h1"]), json.dumps(ids["h2"])
    r = await p.js(f"""(() => {{ const S = window.__vhalStore;
      const a = S.getInstance({h1}), b = S.getInstance({h2});
      return {{ aSlot: a && a.slot, aDraft: a && a.draft, bSlot: b && b.slot,
               hx: JSON.parse(S.files.get('vhal.json')).wiring.hx711,
               w0: $('hx711-input-0') && $('hx711-input-0').value }}; }})()""")
    report("Click dây SCK cân A + Delete -> A về nháp (giữ DT), B thành hx711.0, widget kênh 0 = 50 g",
           w["visible"] and r["aSlot"] is None and (r["aDraft"] or {}).get("dt") == "PC1" and r["bSlot"] == "hx711.0"
           and [h["sck"] for h in r["hx"]] == ["PC2"] and float(r["w0"] or -1) == 50, {**r, "wire": w})
    await p.js("__rx.length = 0; $('btn-run').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
    await asyncio.sleep(4)
    tx = await p.js("__rx.filter(m => m.__tx && m.type === 'weight').map(m => [m.ch, m.mg])")
    report("Run lại: kênh 0 nhận 50 g của B, không nhận 500 g của A", [0, 50000] in tx and [0, 500000] not in tx, tx)
    await p.js("$('btn-stop').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'stopped'", 20)
    await key(p, "z", ctrl=True)
    r = await p.js(f"""(() => {{ const S = window.__vhalStore;
      return {{ a: S.getInstance({h1}).slot, b: S.getInstance({h2}).slot,
               hx: JSON.parse(S.files.get('vhal.json')).wiring.hx711.map(h => h.sck) }}; }})()""")
    report("Ctrl+Z sau khi tháo dây -> 2 cân về như cũ", r == {"a": "hx711.0", "b": "hx711.1", "hx": ["PC0", "PC2"]}, r)
    await asyncio.sleep(1.0)
    f0 = await p.js("window.__vhalScene3d.frames")
    await asyncio.sleep(1.5)
    f1 = await p.js("window.__vhalScene3d.frames")
    report("Cảnh đứng yên (đã Stop) -> không vẽ thêm khung", f1 == f0, (f0, f1))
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
    prof = tempfile.mkdtemp(prefix="cdp-f2acc-")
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

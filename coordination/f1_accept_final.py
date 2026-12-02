"""Nghiệm thu F1 16.8 (1): dựng mạch Final từ mạch trống CHỈ bằng thư viện linh kiện + ô chọn của UI,
mở Final.zip GỐC (không có vhal.json), Run code thật, kiểm hành vi như tiêu chí E4.1.
Dùng: python coordination/f1_accept_final.py <repo> <Final.zip gốc> <out_dir>"""
import asyncio, base64, json, os, subprocess, sys, tempfile, time
import httpx, websockets

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8011, 9461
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

EXPECT = {"leds": ["PA5", "PA1"], "servo": ["PA0"], "buttons": [{"pin": "PC13"}],
          "hx711": [{"sck": "PC0", "dt": "PC1", "scale": 419.3652344}, {"sck": "PC2", "dt": "PC3", "scale": 438.33984375}],
          "i2c": {"bus": "I2C1_ALT", "lcd1602": 39, "ds3231": 104}, "serial": "USART1"}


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


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=1600, height=1700, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await p.js(H)

    # 1) Mở Final.zip gốc
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[ZIP], nodeId=node["nodeId"])
    await asyncio.sleep(3)
    board = await p.js("$('board-select').value")
    files = await p.js("[...window.__vhalStore.files.keys()]")
    report("Final.zip gốc: nhận nucleo_l476rg, chưa có vhal.json", board == "nucleo_l476rg" and "vhal.json" not in files,
           (board, files))

    # 2) Mạch trống rồi dựng bằng thư viện linh kiện
    await p.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
    await asyncio.sleep(0.3)
    await p.js("$('btn-wiring-clear').click()")
    await asyncio.sleep(0.6)
    n0 = await p.js("window.__vhalStore.scene.instances.length")
    report("Mạch trống: 0 linh kiện", n0 == 0, n0)
    build = await p.js(r"""(async () => {
      const log = [];
      const lcd = await addPart('lcd1602');
      await setProp(lcd, 'bus', 'I2C1_ALT').catch(async () => { await setPin(lcd, 'bus', 'I2C1_ALT'); });
      const rtc = await addPart('ds3231');
      const led0 = await addPart('led'); await setPin(led0, 'pin', 'PA5');
      const pump = await addPart('led'); await setPin(pump, 'pin', 'PA1');
      const sv = await addPart('servo'); await setPin(sv, 'pin', 'PA0');
      const b1 = await addPart('button'); await setPin(b1, 'pin', 'PC13');
      const h1 = await addPart('hx711'); await setPin(h1, 'sck', 'PC0'); await setPin(h1, 'dt', 'PC1');
      await setProp(h1, 'scale', 419.3652344);
      const h2 = await addPart('hx711'); await setPin(h2, 'sck', 'PC2'); await setPin(h2, 'dt', 'PC3');
      await setProp(h2, 'scale', 438.33984375);
      fire(document.querySelector('select[data-wiring-key="serial"]'), 'USART1'); await sleep(300);
      await sleep(800);
      return { ids: {lcd, rtc, led0, pump, sv, b1, h1, h2},
               vhal: JSON.parse(window.__vhalStore.files.get('vhal.json') || 'null'),
               scene: JSON.parse(window.__vhalStore.files.get('scene.json') || 'null'),
               drafts: window.__vhalStore.scene.instances.filter(i => i.slot === null).map(i => i.id),
               issues: [...document.querySelectorAll('.wiring-inline-issue')].map(e => e.textContent) };
    })()""")
    w = (build["vhal"] or {}).get("wiring", {})
    got = {
        "leds": w.get("leds"), "servo": w.get("servo"),
        "buttons": [{"pin": (b["pin"] if isinstance(b, dict) else b)} for b in (w.get("buttons") or [])],
        "hx711": [{k: h.get(k) for k in ("sck", "dt", "scale")} for h in (w.get("hx711") or [])],
        "i2c": {k: (w.get("i2c") or {}).get(k) for k in ("bus", "lcd1602", "ds3231")}, "serial": w.get("serial"),
    }
    norm = lambda v: int(v, 0) if isinstance(v, str) and v.lower().startswith("0x") else v
    got["i2c"] = {k: norm(v) for k, v in got["i2c"].items()}
    report("Dựng bằng UI -> vhal.json đúng mạch Final (không sửa tay)", got == EXPECT and not build["drafts"],
           json.dumps({"got": got, "drafts": build["drafts"], "issues": build["issues"]}, ensure_ascii=False))
    for k in ("oled", "lm75"):
        report(f"vhal.json: {k} không gắn", not (w.get("i2c") or {}).get(k), w.get("i2c"))
    chk = httpx.post(URL + "api/wiring/check", json={"board": "nucleo_l476rg", "wiring": w}, timeout=10).json()
    report("Runtime check_wiring: mạch dựng bằng UI hợp lệ", chk.get("ok"), chk.get("issues"))
    sc = build["scene"] or {}
    report("scene.json: 8 linh kiện, mỗi slot đúng 1 instance, ID ổn định",
           len(sc.get("instances", [])) == 8 and len({i["slot"] for i in sc["instances"]}) == 8, sc.get("instances"))
    await p.js("$('wiring-panel').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.4)
    await shot(p, "f1_final_built.png")

    # 3) Run code Final thật
    await p.js("$('btn-run').click()")
    ok = await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
    report("Run Final (Mô phỏng nhanh) -> running", ok, await p.js("st()"))
    await asyncio.sleep(9)   # tare ~6 s
    s = await p.js("st()")
    report("Serial nối USART1 và có dữ liệu", "USART1" in s["uart"] and s["serial"], s)
    report("LCD có giờ + khối lượng sau khởi động", any(s["lcd"]) and not any("Taring" in r for r in s["lcd"]), s)
    await p.js("(()=>{fire($('ds3231-input'),'2026-11-22T07:59:52'); $('btn-ds3231-set').click();})()")
    await asyncio.sleep(1.5)
    s = await p.js("st()")
    report("Đặt giờ DS3231 -> LCD/đồng hồ theo", "07:59" in s["clock"] or any("07:59" in r for r in s["lcd"]), s)
    await asyncio.sleep(12)  # qua 08:00:00 (giây chia hết cho 10, thức ăn 0 g)
    s = await p.js("st()")
    report("Thức ăn 0 g, tới giây chia hết 10 -> servo 1500 µs", s["servo"] == 1500, s)
    report("Nước 0 g -> bơm (LED1 PA1) bật", s["pump"] == 1, s)
    await p.js("(async()=>{fire($('hx711-input-0'),120);})()")
    await asyncio.sleep(12)
    s = await p.js("st()")
    report("Cân thức ăn 120 g -> servo về 1000 µs", s["servo"] == 1000, s)
    await p.js("(async()=>{fire($('hx711-input-1'),120);})()")
    await asyncio.sleep(6)
    s = await p.js("st()")
    report("Cân nước 120 g -> bơm tắt", s["pump"] == 0, s)
    await shot(p, "f1_final_running.png")
    await p.js("$('btn-stop').click()")
    await asyncio.sleep(1)

    # 4) Undo/Redo trên mạch thật: xóa HX711 đầu -> cân 2 giữ ID, thành hx711.0; Undo đủ chân + vị trí
    r = await p.js(r"""(async () => {
      const S = window.__vhalStore; const before = JSON.stringify(S.scene.instances);
      const h = S.scene.instances.filter(i => i.type === 'hx711');
      document.querySelector(`[data-remove-inst-id="${h[0].id}"]`).click(); await sleep(500);
      const after = S.scene.instances.filter(i => i.type === 'hx711');
      const w1 = JSON.parse(S.files.get('vhal.json')).wiring.hx711;
      $('btn-undo').click(); await sleep(500);
      const undone = JSON.stringify(S.scene.instances) === before;
      const w2 = JSON.parse(S.files.get('vhal.json')).wiring.hx711;
      $('btn-redo').click(); await sleep(500);
      const redone = S.scene.instances.filter(i => i.type === 'hx711').length === 1;
      $('btn-undo').click(); await sleep(500);
      return { keep: after.length === 1 && after[0].id === h[1].id && after[0].slot === 'hx711.0' && after[0].name === h[1].name,
               w1, w2, undone, redone };
    })()""")
    report("Xóa HX711 đầu: cân 2 giữ ID/tên, thành hx711.0; vhal còn PC2/PC3",
           r["keep"] and r["w1"] == [{**r["w2"][1]}], r)
    report("Undo khôi phục đủ instance/slot/vị trí + 2 kênh vhal; Redo được", r["undone"] and r["redone"]
           and [h["sck"] for h in r["w2"]] == ["PC0", "PC2"], r)
    # 5) Tiêu chí 3 với firmware thật: A=500 g, B=50 g; Stop; xóa A; Run -> kênh 0 (nay là B) nhận 50 g, không nhận 500 g
    await p.js("$('btn-run').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
    await asyncio.sleep(2)
    await p.js("fire($('hx711-input-0'), 500); fire($('hx711-input-1'), 50)")
    await asyncio.sleep(2)
    await p.js("$('btn-stop').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'stopped'", 20)
    await p.js(r"""(async () => { const h = window.__vhalStore.scene.instances.filter(i => i.type === 'hx711');
      document.querySelector(`[data-remove-inst-id="${h[0].id}"]`).click(); await sleep(600); })()""")
    widget = await p.js("$('hx711-input-0') ? $('hx711-input-0').value : null")
    await p.js("__rx.length = 0; $('btn-run').click()")
    await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
    await asyncio.sleep(4)
    r = await p.js(r"""({ st: __rx.filter(m => m.type === 'input_state' || (m.type === 'status' && m.input_state)).map(m => (m.input_state || m).weight),
                          tx: __rx.filter(m => m.__tx && m.type === 'weight').map(m => [m.ch, m.mg]) })""")
    report("Sau xóa A: widget kênh 0 hiện giá trị của B (50 g)", widget is not None and float(widget) == 50, widget)
    report("Bridge xóa cache cân khi Run (không còn 500 g của A)",
           r["st"] and all(str(w.get("0")) != "500000" for w in r["st"]), r)
    report("UI gửi lại 50 g cho kênh 0 sau Run, không gửi 500 g", [0, 50000] in r["tx"] and [0, 500000] not in r["tx"], r)
    await p.js("$('btn-stop').click()")
    await asyncio.sleep(1)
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
    prof = tempfile.mkdtemp(prefix="cdp-f1acc-")
    ch = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}",
                           "--no-first-run", "--disable-gpu", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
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

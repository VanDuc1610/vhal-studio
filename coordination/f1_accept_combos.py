"""Nghiệm thu F1 16.8 (2): dựng từ mạch trống 3 tổ hợp (F446 LM75+LCD+buzzer; esp32_arduino HC-SR04+servo+nút;
esp32_idf DHT+RGB+TM1637) CHỈ bằng thư viện linh kiện + ô chọn của UI, kiểm vhal.json + Run.
Dùng: python coordination/f1_accept_combos.py <repo> - <out_dir>"""
import asyncio, base64, json, os, subprocess, sys, tempfile, time
import httpx, websockets

REPO, ZIP, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
PORT, CDP = 8013, 9463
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



COMBOS = [
  ("Trạm nhiệt độ", "nucleo_f446re", [("lm75", {"bus": "I2C1"}), ("lcd1602", {}), ("buzzer", {"pin": "PB4"})],
   {"i2c": {"bus": "I2C1", "lm75": 72, "lcd1602": 39}, "buzzer": "PB4"}),
  ("Barie", "esp32_arduino", [("hcsr04", {"trig": "GPIO5", "echo": "GPIO18"}), ("servo", {"pin": "GPIO13"}),
                              ("button", {"pin": "GPIO0"})],
   {"hcsr04": {"trig": "GPIO5", "echo": "GPIO18"}, "servo": ["GPIO13"], "buttons": ["GPIO0"]}),
  ("DHT + RGB + TM1637", "esp32_idf", [("dht", {"pin": "GPIO4"}), ("rgb", {"r": "GPIO25", "g": "GPIO26", "b": "GPIO27"}),
                                       ("seg7", {"clk": "GPIO32", "dio": "GPIO33"})],
   {"dht": {"pin": "GPIO4"}, "rgb": {"r": "GPIO25", "g": "GPIO26", "b": "GPIO27"}, "seg7": {"clk": "GPIO32", "dio": "GPIO33"}}),
]


def sub(want, got):
    if isinstance(want, dict):
        return isinstance(got, dict) and all(sub(v, got.get(k)) for k, v in want.items())
    if isinstance(want, list):
        return isinstance(got, list) and len(want) == len(got) and all(sub(a, b) for a, b in zip(want, got))
    if isinstance(got, dict) and "pin" in got and isinstance(want, str):
        return got["pin"] == want
    norm = lambda v: int(v, 0) if isinstance(v, str) and v.lower().startswith("0x") else v
    return norm(want) == norm(got)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=1600, height=1700, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await p.js(H)
    for name, board, parts, expect in COMBOS:
        await p.js(f"window.confirm = () => true; fire($('board-select'), '{board}')")
        await asyncio.sleep(1.0)
        await p.js("if ($('wiring-panel').hidden) $('btn-toggle-wiring').click()")
        await p.js("$('btn-wiring-clear').click()")
        await asyncio.sleep(0.6)
        steps = json.dumps(parts)
        r = await p.js(f"""(async () => {{
          for (const [type, pins] of {steps}) {{
            const id = await addPart(type);
            for (const [role, v] of Object.entries(pins)) await setPin(id, role, v);
          }}
          await sleep(800);
          return {{ vhal: JSON.parse(window.__vhalStore.files.get('vhal.json') || 'null'),
                   n: window.__vhalStore.scene.instances.length,
                   drafts: window.__vhalStore.scene.instances.filter(i => i.slot === null).length }};
        }})()""")
        w = (r["vhal"] or {}).get("wiring", {})
        chk = httpx.post(URL + "api/wiring/check", json={"board": board, "wiring": w}, timeout=10).json()
        others = [k for k in ("leds", "adc", "servo", "hx711") if k not in expect and w.get(k)]
        report(f"{name} ({board}): dựng bằng UI -> vhal.json đúng, hợp lệ, không còn linh kiện mặc định",
               sub(expect, w) and chk.get("ok") and r["n"] == len(parts) and not r["drafts"] and not others,
               json.dumps({"w": w, "issues": chk.get("issues"), "r": r}, ensure_ascii=False)[:900])
        await p.js("__rx.length = 0; $('btn-run').click()")
        ok = await wait_for(p, "$('fw-status-text').dataset.state === 'running'", 120)
        await asyncio.sleep(3)
        st = await p.js("({fw: $('fw-status-text').dataset.state, err: __rx.filter(m => m.type === 'error' || m.type === 'compile_error').slice(-2)})")
        report(f"{name}: Run (Mô phỏng nhanh) chạy ổn", ok and st["fw"] == "running" and not st["err"], st)
        await shot(p, f"combo_{board}.png")
        await p.js("$('btn-stop').click()")
        await asyncio.sleep(1.5)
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
    prof = tempfile.mkdtemp(prefix="cdp-f1cmb-")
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

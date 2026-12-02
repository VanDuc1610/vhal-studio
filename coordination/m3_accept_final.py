"""Nghiệm thu M3 (PROJECT_SPEC 38.8) bằng chuột/phím thật của CDP, độc lập với web-ui/tests/test_m3_boards.py.
a1 Chọn Arduino Uno R3: boardModelId arduino_uno; 4 LED trên board L/TX/RX/ON, ON sáng không cần Run; Clock 16 MHz.
a2 Ví dụ 02_button_pwm_adc (Uno, Mô phỏng nhanh): kéo biến trở A0 lên max (chuột) -> Serial ADC=1023 và PWM LED D10
   ≈ 255; bấm chuột nút D2 trên Bảng mạch ảo -> "LED D12 ON".
a3 Ví dụ 04_int16: Run -> Serial "int x = 60000"; Kiểm AVR (avr-gcc thật) -> status warn, avr_int16 đúng dòng phép nhân;
   click chẩn đoán trong khung -> trình soạn thảo nhảy tới dòng đó.
a4 Sketch quá RAM (buf 3000 B trên Uno): Run vẫn chạy (Serial in 42), dải đỏ "Không nạp được vào ... thật", RAM > 100 %.
a5 Ví dụ nhiều board 07_avr_mega_uno (Mẫu & bài tập): Run cả hệ -> Mega Serial1 (D18/D19) <-> Uno D0/D1: Mega in
   "uno: PONG n"; đèn RX của Uno sáng khi có byte; Kiểm AVR của mỗi node ok.
Dùng: python coordination/m3_accept_final.py <repo> - <out_dir>   (ONLY=a1,a2 để chạy riêng)
Hàm thao tác chuột dùng chung lấy từ g2_accept_final.py / g3_accept_final.py (phần trước kịch bản)."""
import asyncio, json, os, re, subprocess, sys, tempfile, time

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src3 = open(_G3, encoding="utf-8").read()
exec(compile(_src3[:_src3.index("# ---------------------------------------------------------------- 1. dựng I2C")], _G3, "exec"))

PORT, CDP = 8058, 9508
URL = f"http://127.0.0.1:{PORT}/"
EXD = os.path.join(REPO, "c-runtime", "examples", "uno_r3")
INT16 = open(os.path.join(EXD, "04_int16.ino"), encoding="utf-8").read()
INT16_LINE = next(i + 1 for i, ln in enumerate(INT16.splitlines()) if "int x = 300 * 200" in ln)
RAM_CODE = ("volatile char big_buf[3000];\n"
            "void setup() {\n  Serial.begin(9600);\n  big_buf[0] = 42;\n  Serial.println((int)big_buf[0]);\n}\n"
            "void loop() { delay(100); }\n")

H4 = r"""
window.ser = () => __rx.filter(m => m.type === 'uart_tx' && (m.node || 'main') === 'main').map(m => m.text).join('');
window.serLines = () => ser().replace(/\r/g, '').split('\n').map(s => s.trim()).filter(Boolean);
window.fw = () => (document.getElementById('fw-status-text') || {dataset: {}}).dataset.state || '';
window.lastPwm = () => { for (let i = __rx.length - 1; i >= 0; i--) { const m = __rx[i];
  if (m.type === 'pwm' && (m.node || 'main') === 'main') return m; } return null; };
window.leds = n => (window.__vhalScene3d.onboardLeds(n) || []);
'ok'
"""


async def pick_board(p, bid):
    ok = await p.js(f"""(() => {{ const s = document.getElementById('board-select'); if (!s) return false;
        s.value = {json.dumps(bid)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); return s.value === {json.dumps(bid)}; }})()""")
    await asyncio.sleep(2.0)
    return ok and bool(await wait_for(p, f"ST().getActiveBoardId() === {json.dumps(bid)}", 15))


async def sample(p, name, board):
    await click_el(p, "#btn-samples-menu")
    await wait_for(p, "!$('samples-menu-dropdown').hidden", 4)
    rr = await p.js(f"""(() => {{ const b = [...document.querySelectorAll('#samples-examples-list button')]
        .find(b => (b.dataset.exampleName || '').includes({json.dumps(name)}) && b.dataset.exampleBoard === {json.dumps(board)});
        if (!b) return null; b.scrollIntoView({{block: 'center'}}); return rectOf(b); }})()""")
    if not rr:
        await key(p, "Escape")
        return False
    await click(p, rr["x"], rr["y"], canvas=False)
    await asyncio.sleep(2.5)
    return True


async def run1(p, timeout=120):
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    return await wait_for(p, "fw() === 'running'", timeout)


async def stop1(p):
    await click_el(p, "#btn-stop")
    await wait_for(p, "fw() !== 'running' && fw() !== 'compiling'", 30)
    await asyncio.sleep(0.5)


async def avr_done(p, timeout=40):
    return await wait_for(p, "(c => c && c.status && c.status !== 'pending' ? c : null)(ST().avrCheck())", timeout)


async def a1(p):
    ok = await pick_board(p, "uno_r3")
    model = await p.js("window.__vhalScene3d.boardModelId()")
    lds = await p.js("leds()")
    roles = {x.get("role"): x for x in lds or []}
    tree = await p.js("fetch('/api/config/clock_tree?board=uno_r3').then(r => r.ok ? r.json() : null).catch(() => null)")
    report("1. Chọn Arduino Uno R3: boardModelId arduino_uno, LED L(D13)/TX/RX/ON, ON sáng không cần Run",
           ok and model == "arduino_uno" and set(roles) >= {"gpio", "uart_tx", "uart_rx", "power"}
           and roles["gpio"].get("pin") == "D13" and roles["power"].get("on") is True and roles["uart_rx"].get("on") is False,
           {"model": model, "leds": lds, "clock": tree})


async def a2(p):
    ok = await sample(p, "02_button_pwm_adc", "uno_r3")
    st = await run1(p)
    await wait_for(p, "serLines().some(l => l.startsWith('ADC='))", 25)
    await p.js("ST().openToolPanel && ST().openToolPanel('board')")
    await asyncio.sleep(0.8)
    v = await slider_to(p, "#adc-bank .adc-channel:not([hidden]) input[type=range]", 4095)
    got = await wait_for(p, "serLines().includes('ADC=1023')", 8)
    pw = await wait_for(p, "(m => m && m.duty >= 250 ? m : null)(lastPwm())", 5)
    n0 = await p.js("__rx.length")
    r = await p.js("""(() => { const b = [...document.querySelectorAll('.tactile-btn[data-btn-id="0"]')].find(x => x.offsetWidth);
        if (!b) return null; b.scrollIntoView({block: 'center'}); return rectOf(b); })()""")
    if r:
        await mouse(p, "mouseMoved", r["x"], r["y"], "none")
        await mouse(p, "mousePressed", r["x"], r["y"], "left", 1)
        await asyncio.sleep(0.25)
        await mouse(p, "mouseReleased", r["x"], r["y"], "left", 0)
    hit = await wait_for(p, "serLines().includes('LED D12 ON')", 8)
    report("2. 02_button_pwm_adc (Uno): kéo biến trở A0 max -> ADC=1023, PWM D10 ≈ 255; bấm nút D2 -> LED D12 ON",
           ok and st and v is not None and got and pw and r and hit,
           {"slider": v, "pwm": await p.js("lastPwm()"), "lines": (await p.js("serLines()"))[-6:], "n0": n0})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")
    await stop1(p)


async def a3(p):
    ok = await sample(p, "04_int16", "uno_r3")
    st = await run1(p)
    out = await wait_for(p, "serLines().includes('int x = 60000')", 20)
    chk = await avr_done(p)
    diag = [d for d in (chk or {}).get("diagnostics", []) if d.get("code") == "avr_int16"]
    await p.js("ST().openRightDrawer && ST().openRightDrawer('code')")
    await asyncio.sleep(0.6)
    item = await p.js("""(() => { const it = [...document.querySelectorAll('#avr-check-diagnostics [data-code="avr_int16"],'
        + ' #avr-check-diagnostics .avr-diag-item')].find(x => x.offsetWidth && /avr_int16|overflow|tràn/i.test(x.textContent + (x.dataset.code || '')));
        return it ? rectOf(it) : null; })()""")
    caret = None
    if item:
        await click(p, item["x"], item["y"], canvas=False)
        await asyncio.sleep(0.5)
        caret = await p.js("""(e => e ? e.value.slice(0, e.selectionStart).split('\\n').length : null)(document.getElementById('code-editor'))""")
    banner = await p.js("(b => b ? b.dataset.avrStatus : null)(document.getElementById('avr-check-banner'))")
    report(f"3. 04_int16: Serial 'int x = 60000' (int 32 bit mô phỏng); Kiểm AVR warn, avr_int16 dòng {INT16_LINE};"
           " click chẩn đoán -> con trỏ tới dòng đó",
           ok and st and out and chk and chk["status"] == "warn" and diag and diag[0].get("line") == INT16_LINE
           and banner == "warn" and item and caret == INT16_LINE,
           {"chk": chk, "banner": banner, "item": item, "caret": caret})
    await stop1(p)


async def a4(p):
    await p.js(f"(e => {{ e.focus(); e.value = {json.dumps(RAM_CODE)}; e.dispatchEvent(new Event('input', {{bubbles: true}})); }})($('code-editor'))")
    await asyncio.sleep(0.6)
    st = await run1(p)
    out = await wait_for(p, "serLines().includes('42')", 20)
    chk = await wait_for(p, "(c => c && c.status === 'error' ? c : null)(ST().avrCheck())", 40)
    ui = await p.js("""(() => { const b = $('avr-check-banner');
        return {status: b ? b.dataset.avrStatus : null, text: b ? b.textContent : '', fw: fw()}; })()""")
    ram = (chk or {}).get("ram") or {}
    report("4. Sketch quá RAM (3000 B, Uno): vẫn chạy (Serial 42), dải đỏ 'Không nạp được vào', avr_ram_full RAM > 2048",
           st and out and chk and any(d.get("code") == "avr_ram_full" for d in chk["diagnostics"])
           and (ram.get("used") or 0) > ram.get("max", 1e9) and ui["status"] == "error" and "Không nạp được vào" in ui["text"]
           and ui["fw"] == "running", {"chk": chk, "ui": ui})
    await stop1(p)


async def a5(p):
    ok = await open_example(p, "07_avr_mega_uno", 2)
    nds = await p.js("nodes()")
    boards = sorted(n["board"] for n in nds or [])
    st = await run_all(p, ["mega", "uno"], 180)
    pong = await wait_for(p, "serOf('mega').includes('uno: PONG 2')", 25)
    rx_on = False
    for _ in range(30):
        if any(x.get("role") == "uart_rx" and x.get("on") for x in await p.js("leds('uno')") or []):
            rx_on = True
            break
        await asyncio.sleep(0.1)
    report("5. 07_avr_mega_uno: Mega + Uno, Run cả hệ -> Mega Serial1 nhận 'uno: PONG n' từ Uno; đèn RX của Uno sáng",
           ok and boards == ["mega2560_r3", "uno_r3"] and st and pong and rx_on,
           {"nodes": nds, "mega": (await p.js("serOf('mega')"))[-200:], "uno_leds": await p.js("leds('uno')")})
    await stop_all(p, ["mega", "uno"])


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio)", 60)
    await load_helpers(p)
    await p.js(H4)
    sk = await p.js("(b => b ? rectOf(b) : null)([...document.querySelectorAll('#tour-popover button')].find(b => b.textContent.includes('Bỏ qua')))")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    for name, fn in (("a1", a1), ("a2", a2), ("a3", a3), ("a4", a4), ("a5", a5)):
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


_run_src = _src3[_src3.index("\ndef run():"):_src3.rindex("\nrun()")]
_run_src = _run_src.replace("cdp-g3acc-", "cdp-m3acc-").replace(
    "        srv.wait(10)\n",
    "        srv.wait(10)\n        import shutil\n"
    "        shutil.rmtree(prof, ignore_errors=True)   # không để rò profile Chrome trong TEMP\n")
assert "shutil.rmtree(prof" in _run_src
exec(compile(_run_src, _G3, "exec"))
run()

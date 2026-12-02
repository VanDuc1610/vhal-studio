"""Nghiệm thu M4 (PROJECT_SPEC 39.6) bằng chuột/phím thật của CDP, độc lập với web-ui/tests/test_m4_boards.py.
b1 Chọn Raspberry Pi Pico (Pico SDK) ở bộ chọn board: boardModelId pico; 1 LED trên board GP25 (tắt khi chưa Run);
   Clock dải 125 MHz (max 133) qua /api/config/clock_tree.
b2 Ví dụ 01_blink (pico_sdk, Mô phỏng nhanh): Run -> Serial 'tick 1' (UART0 stdio), LED GP25 nháy (thấy cả sáng và tắt).
b3 Ví dụ 02_button_pwm_adc (pico_arduino): kéo biến trở GP26 lên max (chuột) -> Serial ADC=1023, PWM GP15 ≈ 255;
   bấm chuột nút GP16 trên Bảng mạch ảo -> "LED GP14 ON".
b4 H2 Clock (pico_sdk): ô SYSCLK đặt 200 MHz bằng bàn phím -> lỗi clock_over; 125 MHz -> hết lỗi.
b5 Đổi framework Pico 2: chọn pico2_arduino rồi đổi sang Pico SDK ở Thuộc tính board ([data-board-lang-select]) ->
   board pico2_sdk, boardModelId pico2; ví dụ 03_i2c_lm75 -> Serial "LM75: 25.0 C".
Dùng: python coordination/m4_accept_final.py <repo> - <out_dir>   (ONLY=b1,b2 để chạy riêng)
Hàm thao tác chuột dùng chung lấy từ g3_accept_final.py (phần trước kịch bản)."""
import asyncio, json, os, re, subprocess, sys, tempfile, time

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src3 = open(_G3, encoding="utf-8").read()
exec(compile(_src3[:_src3.index("# ---------------------------------------------------------------- 1. dựng I2C")], _G3, "exec"))

PORT, CDP = 8059, 9509
URL = f"http://127.0.0.1:{PORT}/"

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


async def b1(p):
    ok = await pick_board(p, "pico_sdk")
    model = await p.js("window.__vhalScene3d.boardModelId()")
    lds = await p.js("leds()")
    tree = await p.js("fetch('/api/project/clock_tree', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                      " body: JSON.stringify({board: 'pico_sdk', clock: {}})}).then(r => r.ok ? r.json() : null).catch(() => null)")
    tr = (tree or {}).get("tree", tree) or {}
    if "sysclk" not in tr:
        tr = next((v for v in (tree or {}).values() if isinstance(v, dict) and "sysclk" in v), tr)
    report("1. Chọn Raspberry Pi Pico (SDK): boardModelId pico, 1 LED GP25 tắt khi chưa Run, clock dải 125 MHz (max 133)",
           ok and model == "pico" and len(lds or []) == 1 and lds[0].get("pin") == "GP25" and not lds[0].get("on")
           and tr.get("mode") == "range" and tr.get("sysclk") == 125_000_000,
           {"model": model, "leds": lds, "clock": tree})


async def b2(p):
    ok = await sample(p, "01_blink", "pico_sdk")
    st = await run1(p)
    seen = set()
    t0 = time.time()
    while time.time() - t0 < 8 and len(seen) < 2:
        for x in await p.js("leds()") or []:
            if x.get("pin") == "GP25":
                seen.add(bool(x.get("on")))
        await asyncio.sleep(0.1)
    tick = await wait_for(p, "serLines().includes('tick 1')", 10)
    report("2. 01_blink (pico_sdk): Run -> Serial 'tick 1' qua UART0, LED GP25 nháy (sáng và tắt)",
           ok and st and tick and seen == {True, False}, {"seen": sorted(seen), "lines": (await p.js("serLines()"))[-4:]})
    await stop1(p)


async def b3(p):
    ok = await pick_board(p, "pico_arduino") and await sample(p, "02_button_pwm_adc", "pico_arduino")
    st = await run1(p)
    await wait_for(p, "serLines().some(l => l.startsWith('ADC='))", 25)
    await p.js("ST().openToolPanel && ST().openToolPanel('board')")
    await asyncio.sleep(0.8)
    v = await slider_to(p, "#adc-bank .adc-channel:not([hidden]) input[type=range]", 4095)
    got = await wait_for(p, "serLines().includes('ADC=1023')", 8)
    pw = await wait_for(p, "(m => m && m.duty >= 250 ? m : null)(lastPwm())", 5)
    r = await p.js("""(() => { const b = [...document.querySelectorAll('.tactile-btn[data-btn-id="0"]')].find(x => x.offsetWidth);
        if (!b) return null; b.scrollIntoView({block: 'center'}); return rectOf(b); })()""")
    if r:
        await mouse(p, "mouseMoved", r["x"], r["y"], "none")
        await mouse(p, "mousePressed", r["x"], r["y"], "left", 1)
        await asyncio.sleep(0.25)
        await mouse(p, "mouseReleased", r["x"], r["y"], "left", 0)
    hit = await wait_for(p, "serLines().includes('LED GP14 ON')", 8)
    report("3. 02_button_pwm_adc (pico_arduino): kéo biến trở GP26 max -> ADC=1023, PWM GP15 ≈ 255; bấm nút GP16 -> LED GP14 ON",
           ok and st and v is not None and got and pw and r and hit,
           {"slider": v, "pwm": await p.js("lastPwm()"), "btn": r, "lines": (await p.js("serLines()"))[-6:]})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")
    await stop1(p)


async def b4(p):
    ok = await pick_board(p, "pico_sdk")
    await p.js("ST().openToolPanel('config')")
    await wait_for(p, "Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", 8)
    await click_el(p, 'button.config-subtab[data-config-tab="clock"]')
    has = await wait_for(p, "Boolean(document.getElementById('cfg-clock-sysclk-mhz'))", 8)

    async def set_mhz(v):
        await click_el(p, "#cfg-clock-sysclk-mhz")
        await p.js("document.getElementById('cfg-clock-sysclk-mhz').select()")   # chọn hết như Ctrl+A
        await p.cmd("Input.insertText", text=str(v))                            # gõ bàn phím thật
        await click_el(p, "#btn-cfg-clock-apply-mhz")
        await asyncio.sleep(1.0)

    await set_mhz(200)
    over = await wait_for(p, "Boolean(document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]'))", 8)
    await set_mhz(125)
    clear = await wait_for(p, "!document.querySelector('.config-clock-err[data-clock-error=\"clock_over\"]')", 8)
    fixed = await p.js("Boolean(document.getElementById('cfg-clock-fixed'))")
    report("4. H2 Clock Pico: gõ 200 MHz -> clock_over; 125 MHz -> hết lỗi; không có khung 'cố định'",
           ok and has and over and clear and not fixed, {"has": has, "over": over, "clear": clear, "fixed": fixed})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")


async def b5(p):
    ok = await pick_board(p, "pico2_arduino")
    await p.js("window.__vhalStore?.selectBoard?.(true); ST().openRightDrawer('inspector')")   # Thuộc tính board
    await asyncio.sleep(0.6)
    sel = await p.js("""(() => { const s = document.querySelector('[data-board-lang-select]'); if (!s) return null;
        s.value = 'pico2_sdk'; s.dispatchEvent(new Event('change', {bubbles: true})); return [...s.options].map(o => o.value); })()""")
    sw = await wait_for(p, "ST().getActiveBoardId() === 'pico2_sdk'", 10)
    model = await p.js("window.__vhalScene3d.boardModelId()")
    await p.js("ST().closeToolPanel && ST().closeToolPanel(); ST().closeRightDrawer && ST().closeRightDrawer()")
    await key(p, "Escape")
    await asyncio.sleep(0.5)
    ok2 = await sample(p, "03_i2c_lm75", "pico2_sdk")
    st = await run1(p)
    lm = await wait_for(p, "serLines().includes('LM75: 25.0 C')", 20)
    report("5. Pico 2: đổi Arduino -> Pico SDK cùng chip (pico2_sdk, model pico2); 03_i2c_lm75 -> 'LM75: 25.0 C'",
           ok and sel and set(sel) == {"pico2_sdk", "pico2_arduino"} and sw and model == "pico2" and ok2 and st and lm,
           {"opts": sel, "sw": sw, "model": model, "sample": ok2, "run": st, "fw": await p.js("fw()"),
            "log": await p.js("(document.getElementById('compiler-log') || {}).textContent || ''"),
            "lines": (await p.js("serLines()"))[-4:]})
    await stop1(p)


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
    for name, fn in (("b1", b1), ("b2", b2), ("b3", b3), ("b4", b4), ("b5", b5)):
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
_run_src = _run_src.replace("cdp-g3acc-", "cdp-m4acc-").replace(
    "        srv.wait(10)\n",
    "        srv.wait(10)\n        import shutil\n"
    "        shutil.rmtree(prof, ignore_errors=True)   # không để rò profile Chrome trong TEMP\n")
assert "shutil.rmtree(prof" in _run_src
exec(compile(_run_src, _G3, "exec"))
run()

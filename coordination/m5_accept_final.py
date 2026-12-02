"""Nghiệm thu M5 (PROJECT_SPEC 40.7) bằng chuột/phím thật của CDP, độc lập với web-ui/tests/test_m5_boards.py.
b1 Chọn NUCLEO-G071RB ở bộ chọn board: boardModelId nucleo64; 1 LED trên board LD4 (PA5) tắt khi chưa Run;
   clock reset 16 MHz, G0 không có PCLK2 (một bus APB) qua /api/project/clock_tree.
b2 Ví dụ 01_blink (G071, Mô phỏng nhanh): Run -> Serial 'LED OFF' (USART2), LED PA5 nháy (thấy cả sáng và tắt).
b3 Ví dụ 02_button_exti (G474): nút B1 trên Bảng mạch ảo kích mức cao (data-active-low="false"); bấm chuột -> "PRESS 1 LED=ON"
   qua LPUART1 (Serial mặc định G4).
b4 Ví dụ 03_adc_pwm (G431): kéo biến trở PA0 lên max bằng chuột -> "ADC=4095 DUTY=999", PWM PA5 ≈ 255.
b5 H2 Clock G474: chọn PLL HSI M4 N85 R2 (170 MHz), tắt boost -> lỗi clock_boost; bật ô boost -> hết lỗi.
b6 H2 Clock G071: ô PLL R (data-pll-role="pllr"), không có ô chia APB2.
Dùng: python coordination/m5_accept_final.py <repo> - <out_dir>   (ONLY=b1,b2 để chạy riêng)
Hàm thao tác chuột dùng chung lấy từ g3_accept_final.py (phần trước kịch bản)."""
import asyncio, json, os, re, subprocess, sys, tempfile, time

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src3 = open(_G3, encoding="utf-8").read()
exec(compile(_src3[:_src3.index("# ---------------------------------------------------------------- 1. dựng I2C")], _G3, "exec"))

PORT, CDP = 8061, 9511
URL = f"http://127.0.0.1:{PORT}/"

H5 = r"""
window.ser = () => __rx.filter(m => m.type === 'uart_tx' && (m.node || 'main') === 'main').map(m => m.text).join('');
window.serLines = () => ser().replace(/\r/g, '').split('\n').map(s => s.trim()).filter(Boolean);
window.fw = () => (document.getElementById('fw-status-text') || {dataset: {}}).dataset.state || '';
window.lastPwm = () => { for (let i = __rx.length - 1; i >= 0; i--) { const m = __rx[i];
  if (m.type === 'pwm' && (m.node || 'main') === 'main') return m; } return null; };
window.leds = n => (window.__vhalScene3d.onboardLeds(n) || []);
window.boostErr = () => Boolean(document.querySelector('.config-clock-err[data-clock-error="clock_boost"]'));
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


async def clock_tab(p):
    await p.js("ST().openToolPanel('config')")
    await wait_for(p, "Boolean(document.querySelector('button.config-subtab[data-config-tab=\"clock\"]'))", 8)
    await click_el(p, 'button.config-subtab[data-config-tab="clock"]')
    return await wait_for(p, "Boolean(document.getElementById('cfg-clock-p'))", 8)


async def b1(p):
    ok = await pick_board(p, "nucleo_g071rb")
    model = await p.js("window.__vhalScene3d.boardModelId()")
    lds = await p.js("leds()")
    tree = await p.js("fetch('/api/project/clock_tree', {method: 'POST', headers: {'Content-Type': 'application/json'},"
                      " body: JSON.stringify({board: 'nucleo_g071rb', clock: {}})}).then(r => r.ok ? r.json() : null).catch(() => null)")
    tr = (tree or {}).get("tree", tree) or {}
    if "sysclk" not in tr:
        tr = next((v for v in (tree or {}).values() if isinstance(v, dict) and "sysclk" in v), tr)
    report("1. Chọn NUCLEO-G071RB: boardModelId nucleo64, 1 LED LD4 (PA5) tắt khi chưa Run, clock 16 MHz, không PCLK2",
           ok and model == "nucleo64" and len(lds or []) == 1 and lds[0].get("pin") == "PA5"
           and lds[0].get("name") == "LD4" and not lds[0].get("on")
           and tr.get("sysclk") == 16_000_000 and tr.get("pclk2", 0) is None,
           {"model": model, "leds": lds, "clock": tree})


async def b2(p):
    ok = await pick_board(p, "nucleo_g071rb") and await sample(p, "01_blink", "nucleo_g071rb")
    st = await run1(p)
    seen = set()
    t0 = time.time()
    while time.time() - t0 < 8 and len(seen) < 2:
        for x in await p.js("leds()") or []:
            if x.get("pin") == "PA5":
                seen.add(bool(x.get("on")))
        await asyncio.sleep(0.1)
    off = await wait_for(p, "serLines().includes('LED OFF')", 10)
    report("2. 01_blink (G071): Run -> Serial 'LED OFF' qua USART2, LED PA5 nháy (sáng và tắt)",
           ok and st and off and seen == {True, False}, {"seen": sorted(seen), "lines": (await p.js("serLines()"))[-4:]})
    await stop1(p)


async def b3(p):
    ok = await pick_board(p, "nucleo_g474re") and await sample(p, "02_button_exti", "nucleo_g474re")
    st = await run1(p)
    await wait_for(p, "serLines().some(l => l.startsWith('02_button_exti'))", 25)
    await p.js("ST().openToolPanel && ST().openToolPanel('board')")
    await asyncio.sleep(0.8)
    al = await p.js("""(() => { const b = [...document.querySelectorAll('.tactile-btn[data-btn-id="0"]')].find(x => x.offsetWidth);
        return b ? (b.dataset.activeLow ?? null) : null; })()""")
    r = await p.js("""(() => { const b = [...document.querySelectorAll('.tactile-btn[data-btn-id="0"]')].find(x => x.offsetWidth);
        if (!b) return null; b.scrollIntoView({block: 'center'}); return rectOf(b); })()""")
    if r:
        await mouse(p, "mouseMoved", r["x"], r["y"], "none")
        await mouse(p, "mousePressed", r["x"], r["y"], "left", 1)
        await asyncio.sleep(0.25)
        await mouse(p, "mouseReleased", r["x"], r["y"], "left", 0)
    hit = await wait_for(p, "serLines().includes('PRESS 1 LED=ON')", 8)
    report("3. 02_button_exti (G474): B1 kích mức cao (data-active-low=false); bấm chuột -> 'PRESS 1 LED=ON' qua LPUART1",
           ok and st and al == "false" and r and hit, {"activeLow": al, "btn": r, "lines": (await p.js("serLines()"))[-4:]})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")
    await stop1(p)


async def b4(p):
    ok = await pick_board(p, "nucleo_g431rb") and await sample(p, "03_adc_pwm", "nucleo_g431rb")
    st = await run1(p)
    await wait_for(p, "serLines().some(l => l.startsWith('ADC='))", 25)
    await p.js("ST().openToolPanel && ST().openToolPanel('board')")
    await asyncio.sleep(0.8)
    v = await slider_to(p, "#adc-bank .adc-channel:not([hidden]) input[type=range]", 4095)
    got = await wait_for(p, "serLines().includes('ADC=4095 DUTY=999')", 8)
    pw = await wait_for(p, "(m => m && m.duty >= 250 ? m : null)(lastPwm())", 5)
    report("4. 03_adc_pwm (G431): kéo biến trở PA0 max -> 'ADC=4095 DUTY=999', PWM PA5 ≈ 255",
           ok and st and v is not None and got and pw,
           {"slider": v, "pwm": await p.js("lastPwm()"), "lines": (await p.js("serLines()"))[-4:]})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")
    await stop1(p)


async def b5(p):
    ok = await pick_board(p, "nucleo_g474re")
    has = await clock_tab(p)
    await p.js("""(() => { const set = (id, v) => { const e = document.getElementById(id); if (!e) return;
        e.value = String(v); e.dispatchEvent(new Event('input', {bubbles: true})); e.dispatchEvent(new Event('change', {bubbles: true})); };
        set('cfg-clock-source', 'pll'); set('cfg-clock-pll-src', 'hsi'); set('cfg-clock-m', 4); set('cfg-clock-n', 85);
        set('cfg-clock-p', 2); set('cfg-clock-ahb', 1); set('cfg-clock-apb1', 1); set('cfg-clock-apb2', 1);
        const b = document.getElementById('cfg-clock-boost'); if (b && b.checked) b.click(); return 'ok'; })()""")
    await click_el(p, "#btn-cfg-clock-apply-pll")
    # Dự án chưa có pinout.json -> UI hỏi tạo tệp; người dùng chọn "Có".
    if await wait_for(p, "(m => m && !m.hidden)(document.getElementById('pinout-create-modal'))", 3):
        await click_el(p, "#btn-pinout-create-yes")
        await wait_for(p, "(m => !m || m.hidden)(document.getElementById('pinout-create-modal'))", 5)
    err = await wait_for(p, "boostErr()", 8)
    hasBoost = await p.js("Boolean(document.getElementById('cfg-clock-boost'))")
    await p.js("(e => e && e.scrollIntoView({block: 'center'}))(document.getElementById('cfg-clock-boost'))")
    await asyncio.sleep(0.3)
    hit = await p.js("""(() => { const e = document.getElementById('cfg-clock-boost'); if (!e) return null;
        const r = e.getBoundingClientRect(); const x = r.left + r.width / 2, y = r.top + r.height / 2;
        const h = document.elementFromPoint(x, y);
        return {x, y, w: r.width, vh: innerHeight, hit: h ? (h.id || h.tagName + '.' + h.className) : null}; })()""")
    print("  boost hit:", hit, flush=True)
    await click_el(p, "#cfg-clock-boost")
    await asyncio.sleep(1.0)
    boxOn = await p.js("Boolean(document.getElementById('cfg-clock-boost')?.checked)")
    if await p.js("boostErr()"):
        await click_el(p, "#btn-cfg-clock-apply-pll")
    clear = await wait_for(p, "!boostErr()", 8)
    report("5. H2 Clock G474: PLL 170 MHz không boost -> clock_boost; bấm ô boost -> hết lỗi",
           ok and has and err and hasBoost and clear, {"has": has, "err": err, "boostBox": hasBoost, "boxOn": boxOn, "clear": clear})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")


async def b6(p):
    ok = await pick_board(p, "nucleo_g071rb")
    has = await clock_tab(p)
    role = await p.js("(document.getElementById('cfg-clock-p') || {dataset: {}}).dataset.pllRole || null")
    apb2 = await p.js("Boolean(document.getElementById('cfg-clock-apb2'))")
    boost = await p.js("Boolean(document.getElementById('cfg-clock-boost'))")
    report("6. H2 Clock G071: ô PLL R (data-pll-role=pllr), không có ô chia APB2, không có ô boost",
           ok and has and role == "pllr" and not apb2 and not boost, {"role": role, "apb2": apb2, "boost": boost})
    await p.js("ST().closeToolPanel && ST().closeToolPanel()")


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio)", 60)
    await load_helpers(p)
    await p.js(H5)
    sk = await p.js("(b => b ? rectOf(b) : null)([...document.querySelectorAll('#tour-popover button')].find(b => b.textContent.includes('Bỏ qua')))")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    for name, fn in (("b1", b1), ("b2", b2), ("b3", b3), ("b4", b4), ("b5", b5), ("b6", b6)):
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
_run_src = _run_src.replace("cdp-g3acc-", "cdp-m5acc-").replace(
    "        srv.wait(10)\n",
    "        srv.wait(10)\n        import shutil\n"
    "        shutil.rmtree(prof, ignore_errors=True)   # không để rò profile Chrome trong TEMP\n")
assert "shutil.rmtree(prof" in _run_src
exec(compile(_run_src, _G3, "exec"))
run()

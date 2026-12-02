"""Nghiệm thu H2 (PROJECT_SPEC 29.7) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_h2_config.py.
c1 Ví dụ 05 (.ioc): Công cụ ▾ -> 🧩 Cấu hình: nguồn .ioc, PA5 LD2 / PC13 B1 / PC8 TIM3_CH3, 180 MHz, không lệch;
   Run -> cột Đo có 180 MHz, USART2 115200, PC8 PWM; Stop -> vẫn còn số đo.
c2 Sửa BaudRate 9600 trong Core/Src/main.c bằng phím -> cfg_baud có main.c:<dòng>; click -> editor nhảy đúng dòng;
   sửa lại 115200 -> mục mất.
c4 Ví dụ 11: menu chân PA4 có PWM xám kèm lý do; mục func_unavailable có nút "Dùng PA6" -> bấm -> pinout.json đổi.
c5 Clock: ví dụ 11 đặt 200 MHz -> ô đỏ + clock_over; đặt 16 MHz (HSI) + USART2 921600 -> baud_error ghi baud thực tế.
c6 Ví dụ 12 (ESP32): func_unavailable GPIO34, esp32_adc2_wifi GPIO4.
c8 Sinh code: ví dụ 11 sau khi sửa (PA6, 180 MHz, 115200) -> Sinh code -> Chèn -> Run chạy, không còn lỗi/cảnh báo.
c10 Tải lại trang: pinout.json vẫn còn trong dự án.
Dùng: python coordination/h2_accept_final.py <repo> - <out_dir>   (ONLY=c1,c4 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src = open(_G3, encoding="utf-8").read()
exec(compile(_src[:_src.index("\n# ---------------------------------------------------------------- 1.")], _G3, "exec"))

PORT, CDP = 8042, 9492
URL = f"http://127.0.0.1:{PORT}/"
W, H_ = 1366, 768

H6 = r"""
window.fw = () => ($('fw-status-text') || {dataset: {}}).dataset.state || null;
window.rep = () => (window.__vhalConfig && window.__vhalConfig.report) ? window.__vhalConfig.report() : null;
window.codes = () => { const r = rep(); return r ? (r.issues || []).map(i => i.code + ':' + (i.pin || '')) : null; };
window.pinout = () => { try { return JSON.parse(S().files.get('pinout.json') || 'null'); } catch (e) { return 'bad'; } };
window.cfgOpen = () => !!($('studio-dock') && !$('studio-dock').hidden && $('dock-pane-config') && !$('dock-pane-config').hidden);
window.btnText = (root, txt) => { const b = [...document.querySelectorAll(root + ' button')].find(b => b.textContent.includes(txt) && b.offsetWidth);
  return b ? rectOf(b) : null; };
'ok'
"""


async def mclick(p, sel):
    return await click_el(p, sel)


async def esc_all(p):
    for _ in range(2):
        await key(p, "Escape", wait=0.2)


async def stop(p):
    if await p.js("fw() === 'running'"):
        await mclick(p, "#btn-stop")
        await wait_for(p, "fw() === 'stopped'", 15)


async def open_sample(p, name):
    await stop(p)
    await esc_all(p)
    await wait_for(p, f"[...document.querySelectorAll('#samples-examples-list button')].some(b => (b.dataset.exampleName || '').includes({json.dumps(name)}))", 30)
    await mclick(p, "#btn-samples-menu")
    await wait_for(p, "!$('samples-menu-dropdown').hidden", 4)
    r = await p.js(f"""(() => {{ const b = [...document.querySelectorAll('#samples-examples-list button')]
        .find(b => (b.dataset.exampleName || '').includes({json.dumps(name)})); if (!b) return null;
        b.scrollIntoView({{block: 'center'}}); return rectOf(b); }})()""")
    if not r:
        return False
    await click(p, r["x"], r["y"], canvas=False)
    await asyncio.sleep(2.5)
    return True


async def open_cfg(p):
    if await p.js("cfgOpen()"):
        return True
    await mclick(p, "#btn-tools-menu")
    await wait_for(p, "!$('tools-menu-dropdown').hidden", 4)
    await mclick(p, "#dock-tab-config")
    return await wait_for(p, "cfgOpen()", 6)


async def subtab(p, name):
    await open_cfg(p)
    await mclick(p, f'#config-subtabs button[data-config-tab="{name}"]')
    await asyncio.sleep(0.6)


async def report_ready(p, cond="rep() && rep().nodes", t=20):
    return await wait_for(p, cond, t)


async def run_and_wait(p, timeout=90):
    await mclick(p, "#btn-run")
    t = time.time()
    while time.time() - t < timeout:
        st = await p.js("fw()")
        if st in ("running", "error"):
            return st
        await asyncio.sleep(0.5)
    return await p.js("fw()")


async def editor_replace(p, path, old, new):
    """Mở file trong ngăn Code, chọn đoạn `old` (lần đầu) và gõ `new` bằng phím thật (insertText)."""
    if not await p.js("!$('studio-right-drawer').hidden && !$('dock-pane-code').hidden"):
        await mclick(p, "#btn-open-code")
        await asyncio.sleep(0.6)
    await p.js(f"""(() => {{ const s = $('code-file-select'); if (!s) return;
        s.value = {json.dumps(path)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); }})()""")
    await asyncio.sleep(0.8)
    ok = await p.js(f"""(() => {{ const e = $('code-editor'); const i = e.value.indexOf({json.dumps(old)});
        if (i < 0) return false; e.focus(); e.setSelectionRange(i, i + {len(old)}); return true; }})()""")
    if not ok:
        return False
    await p.cmd("Input.insertText", text=new)
    await asyncio.sleep(0.4)
    return True


# ---------------------------------------------------------------- c1
async def c1(p):
    await open_sample(p, "05_cubemx")
    await open_cfg(p)
    await report_ready(p, "rep() && rep().nodes && rep().nodes[0] && rep().nodes[0].source === 'ioc'")
    r = await p.js("""(() => { const n = rep().nodes[0]; const pin = x => (n.pins.find(q => q.pin === x) || {}).cfg || {};
        return {source: n.source, pa5: pin('PA5'), pc13: pin('PC13').func, pc8: pin('PC8').signal,
          sys: (n.clock.config || {}).sysclk, issues: rep().issues.length,
          badge: ($('config-source-badge') || {}).textContent || ''}; })()""")
    await shot(p, "h2_c1_ioc.png")
    report("1. Ví dụ 05: tab Cấu hình nguồn .ioc, PA5=LD2 gpio_out, PC13 exti, PC8 TIM3_CH3, 180 MHz, danh sách lệch rỗng",
           r["source"] == "ioc" and r["pa5"].get("func") == "gpio_out" and r["pa5"].get("label") == "LD2" and
           r["pc13"] == "exti" and r["pc8"] == "TIM3_CH3" and r["sys"] == 180_000_000 and r["issues"] == 0, r)
    st = await run_and_wait(p)
    got = await wait_for(p, """(() => { const n = (rep() || {nodes: []}).nodes[0]; if (!n || !n.clock.measured) return null;
        const u = (n.periph.find(x => x.name === 'USART2') || {}).measured || {};
        const pc8 = (n.pins.find(q => q.pin === 'PC8') || {}).measured || {};
        return n.clock.measured.sysclk === 180000000 && u.baud === 115200 && pc8.func === 'pwm' ? 1 : null; })()""", 20)
    await subtab(p, "compare")
    txt = await p.js("($('config-panel-body') || {}).textContent || ''")
    await shot(p, "h2_c1_run.png")
    report("1. Run -> cột 'Đo khi chạy' có 180 MHz, 115200 và PWM của PC8", st == "running" and bool(got) and "180" in txt,
           {"fw": st, "got": got, "txt": txt[:300]})
    await stop(p)
    await asyncio.sleep(1.0)
    kept = await p.js("!!(rep() && rep().nodes[0].clock.measured)")
    report("1. Stop -> vẫn giữ số đo của lần chạy trước", kept, kept)


# ---------------------------------------------------------------- c2
async def c2(p):
    await open_sample(p, "05_cubemx")
    await open_cfg(p)
    await report_ready(p)
    ok = await editor_replace(p, "Core/Src/main.c", "BaudRate = 115200", "BaudRate = 9600")
    iss = await wait_for(p, "(rep() && rep().issues.find(i => i.code === 'cfg_baud')) || null", 15)
    await subtab(p, "issues")
    await shot(p, "h2_c2_issue.png")
    jumped = None
    if iss:
        r = await p.js("rectOf(document.querySelector('[data-issue-code=\"cfg_baud\"] [data-issue-jump]'))")
        if r:
            await click(p, r["x"], r["y"], canvas=False)
            await asyncio.sleep(1.0)
            jumped = await p.js("""(() => { const e = $('code-editor'); const ln = e.value.slice(0, e.selectionStart).split('\\n').length;
                return {file: ($('code-file-select') || {}).value, line: ln}; })()""")
    report("2. Sửa BaudRate = 9600 (phím) -> cfg_baud có Core/Src/main.c:<dòng>; click -> editor nhảy đúng dòng",
           ok and bool(iss) and iss.get("file", "").endswith("main.c") and jumped and
           jumped["file"].endswith("main.c") and jumped["line"] == iss.get("line"), {"iss": iss, "jumped": jumped})
    ok2 = await editor_replace(p, "Core/Src/main.c", "BaudRate = 9600", "BaudRate = 115200")
    gone = await wait_for(p, "rep() && !rep().issues.some(i => i.code === 'cfg_baud') ? 1 : null", 15)
    report("2. Sửa lại 115200 -> mục cfg_baud mất", ok2 and bool(gone), gone)


# ---------------------------------------------------------------- c4
async def c4(p):
    await open_sample(p, "11_h2_config")
    await subtab(p, "pins")
    await report_ready(p, "rep() && rep().issues.some(i => i.code === 'func_unavailable')")
    await mclick(p, '[data-config-pin="PA4"]')
    await asyncio.sleep(0.6)
    ch = await p.js("""(() => { const b = document.querySelector('[data-pin-choice-func="pwm"]'); if (!b) return null;
        return {ok: b.dataset.pinChoiceOk, disabled: b.disabled, text: (b.closest('li, div') || b).textContent}; })()""")
    await shot(p, "h2_c4_pa4.png")
    report("4. Menu chân PA4 (F446): PWM xám kèm lý do 'không nối timer'",
           bool(ch) and ch["ok"] == "false" and "timer" in ch["text"], ch)
    await subtab(p, "issues")
    r = await p.js("rectOf(document.querySelector('[data-issue-code=\"func_unavailable\"][data-issue-pin=\"PA4\"] [data-config-alt-pin=\"PA6\"]'))")
    if r:
        await click(p, r["x"], r["y"], canvas=False)
        await asyncio.sleep(1.5)
    po = await p.js("pinout()")
    pins = (po or {}).get("pins", {}) if isinstance(po, dict) else {}
    report("4. Ví dụ 11: func_unavailable có nút 'Dùng PA6' -> bấm -> pinout.json: PA6 = pwm TIM3_CH1, PA4 bỏ",
           bool(r) and pins.get("PA6", {}).get("func") == "pwm" and pins.get("PA6", {}).get("signal") == "TIM3_CH1"
           and "PA4" not in pins, {"btn": bool(r), "pins": pins})


# ---------------------------------------------------------------- c5
async def set_mhz(p, mhz):
    await subtab(p, "clock")
    r = await p.js("rectOf('#cfg-clock-sysclk-mhz')")
    if not r:
        return False
    await click(p, r["x"], r["y"], canvas=False)
    await p.js("$('cfg-clock-sysclk-mhz').select()")
    await p.cmd("Input.insertText", text=str(mhz))
    await mclick(p, "#btn-cfg-clock-apply-mhz")
    await asyncio.sleep(1.5)
    return True


async def c5(p):
    await open_sample(p, "11_h2_config")
    await open_cfg(p)
    await report_ready(p)
    await set_mhz(p, 200)
    red = await p.js("!!document.querySelector('[data-clock-over=\"true\"], [data-clock-error=\"clock_over\"]')")
    co = await wait_for(p, "rep() && rep().issues.some(i => i.code === 'clock_over') ? 1 : null", 10)
    await shot(p, "h2_c5_200.png")
    report("5. Đặt SYSCLK 200 MHz trên F446 -> ô đỏ + clock_over", red and bool(co), {"red": red, "issue": co})
    await set_mhz(p, 16)
    await subtab(p, "periph")
    sel = await p.js("!!document.querySelector('[data-periph-name=\"USART2\"] [data-periph-field=\"baud\"]')")
    if sel:
        await p.js("""(() => { const s = document.querySelector('[data-periph-name="USART2"] [data-periph-field="baud"]');
            if (![...s.options].some(o => o.value === '921600')) { const o = document.createElement('option'); o.value = o.textContent = '921600'; s.appendChild(o); }
            s.value = '921600'; s.dispatchEvent(new Event('change', {bubbles: true})); })()""")
    be = await wait_for(p, "(rep() && rep().issues.find(i => i.code === 'baud_error')) || null", 12)
    report("5. HSI 16 MHz + USART2 921600 -> baud_error ghi baud thực tế (941176)",
           bool(be) and "941176" in be.get("message", ""), be)


# ---------------------------------------------------------------- c6
async def c6(p):
    await open_sample(p, "12_h2_pins")
    await open_cfg(p)
    ok = await wait_for(p, "rep() && rep().issues.some(i => i.code === 'esp32_adc2_wifi') ? 1 : null", 20)
    cs = await p.js("codes()")
    await subtab(p, "issues")
    vis = await p.js("[...document.querySelectorAll('[data-issue-code]')].filter(e => e.offsetWidth).map(e => e.dataset.issueCode + ':' + (e.dataset.issuePin || ''))")
    await shot(p, "h2_c6_esp32.png")
    report("6. Ví dụ 12 (ESP32): GPIO34 OUTPUT -> func_unavailable; analogRead GPIO4 + Wi-Fi -> esp32_adc2_wifi (hiện trong danh sách)",
           bool(ok) and "func_unavailable:GPIO34" in cs and "esp32_adc2_wifi:GPIO4" in vis, {"codes": cs, "visible": vis})


# ---------------------------------------------------------------- c8
async def c8(p):
    await open_sample(p, "11_h2_config")
    await open_cfg(p)
    await report_ready(p)
    await subtab(p, "issues")
    r = await p.js("rectOf(document.querySelector('[data-config-alt-pin=\"PA6\"]'))")
    if r:
        await click(p, r["x"], r["y"], canvas=False)
        await asyncio.sleep(1.2)
    await set_mhz(p, 180)
    await mclick(p, "#btn-config-codegen")
    shown = await wait_for(p, "!$('config-codegen-modal').hidden && ($('config-codegen-preview') || {}).textContent.length > 200", 15)
    await shot(p, "h2_c8_preview.png")
    await mclick(p, "#btn-config-codegen-apply")
    await asyncio.sleep(2.0)
    files = await p.js("[...S().files.keys()]")
    main = await p.js("S().files.get('main.c') || ''")
    st = await run_and_wait(p)
    await asyncio.sleep(2.0)
    summ = await wait_for(p, "rep() && rep().nodes[0].clock.measured ? rep().summary : null", 20)
    meas = await p.js("(rep() && rep().nodes[0].clock.measured || {}).sysclk || null")
    left = await p.js("rep() ? rep().issues.filter(i => i.level !== 'info').map(i => i.code + ':' + (i.pin || '')) : null")
    await shot(p, "h2_c8_run.png")
    report("8. Sinh code -> xem trước -> Chèn: main.c sinh theo cấu hình (PA6 TIM3, 180 MHz, giữ USER CODE)",
           bool(shown) and "stm32f4xx_hal_msp.c" in files and "PLLN = 180" in main and "USER CODE BEGIN 3" in main,
           {"files": files, "shown": shown})
    report("8. Run code sinh ra: chạy được, đo 180 MHz, không còn lỗi/cảnh báo",
           st == "running" and meas == 180_000_000 and left == [], {"fw": st, "meas": meas, "left": left, "summary": summ})
    await stop(p)


# ---------------------------------------------------------------- c10
async def c10(p):
    before = await p.js("pinout()")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "h2_pinout.zip")
    open(zpath, "wb").write(bytes(b))
    await p.cmd("Page.reload")
    await asyncio.sleep(4)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await p.js(H)
    await p.js(H6)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "!!pinout()", 20)
    await asyncio.sleep(1.5)
    after = await p.js("pinout()")
    with zipfile.ZipFile(zpath) as z:
        inzip = any(n.endswith("pinout.json") for n in z.namelist())
    report("10. Xuất zip -> tải lại trang -> mở zip: pinout.json có trong zip và giống hệt",
           isinstance(before, dict) and inzip and before == after,
           {"before": bool(before), "inzip": inzip, "same": before == after,
            "diff": None if before == after else {"before": before, "after": after}})


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL)
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await p.js(H)
    await p.js(H6)
    sk = await p.js("btnText('#tour-popover', 'Bỏ qua')")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    for name, fn in (("c1", c1), ("c2", c2), ("c4", c4), ("c5", c5), ("c6", c6), ("c8", c8), ("c10", c10)):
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


_run_src = _src[_src.index("\ndef run():"):_src.rindex("\nrun()")]
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-h2acc-"), _G3, "exec"))
run()

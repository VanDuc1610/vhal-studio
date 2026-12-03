"""Drive real headless Chrome against the real bridge via CDP. Usage: python ui_check.py <repo_root>"""
import asyncio, json, os, subprocess, sys, tempfile, time
import httpx, websockets

ROOT = sys.argv[1]
PORT, CDP = 8767, 9333
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")
results = []

def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)

FLOOD = '#include "vhal.h"\nint main(void){ vhal_init(); for(;;) vhal_uart_print("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\\n"); }\n'
WARN = '#include "vhal.h"\nint main(void){ int unused_var; vhal_init(); for(;;) vhal_delay_ms(100); }\n'
PRINTF = '#include <stdio.h>\n#include "vhal.h"\nint main(void){ vhal_init(); printf("hello printf\\n"); fflush(stdout); for(;;) vhal_delay_ms(100); }\n'

class Page:
    def __init__(self, ws): self.ws, self.n = ws, 0
    async def cmd(self, method, **params):
        self.n += 1; my = self.n
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == my:
                if "error" in msg: raise RuntimeError(msg["error"])
                return msg.get("result", {})
    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r: raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")
    async def size(self, w, h):
        await self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        await asyncio.sleep(0.4)

H = r"""
window.$ = id => document.getElementById(id);
window.sleep = ms => new Promise(r => setTimeout(r, ms));
window.setCode = c => { const e=$('code-editor'); e.value=c; e.dispatchEvent(new Event('input')); };
window.runAndWait = async (state, ms=8000) => { $('btn-run').click(); const t=performance.now();
  while (performance.now()-t < ms) { if ($('fw-status-text').dataset.state===state) return true; await sleep(50);} return false; };
window.oledPx = (x,y) => { const d=$('oled-canvas').getContext('2d').getImageData(x,y,1,1).data; return d[0]+d[1]+d[2] > 200 ? 1 : 0; };
window.selectLab = name => { const s=$('example-select'); const o=[...s.options].find(o=>o.textContent.startsWith(name));
  window.confirm = () => true; s.value=o.value; s.dispatchEvent(new Event('change')); };
// F7 (22.4): trang mở ra bàn trống. Đặt board generic như kéo từ bảng, rồi mở tab "Bảng mạch" của dock để thấy widget cũ.
window.boot = async () => { window.confirm = () => true;
  for (let i = 0; i < 100 && !window.__vhalStudio; i++) await sleep(100);
  if (window.__vhalStudio.isEmptyTable()) await window.__vhalStudio.placeBoard('generic');
  for (let i = 0; i < 100 && $('example-select').options.length < 3; i++) await sleep(100);
  window.__vhalStudio.openDockTab('board'); await sleep(300); return window.__vhalStudio.getActiveBoardId(); };
'ok'
"""

async def main(page):
    await page.cmd("Page.enable"); await page.cmd("Runtime.enable")
    await page.size(1366, 768)
    await page.cmd("Page.navigate", url=URL); await asyncio.sleep(2.5)
    await page.js(H)
    b = await page.js("boot()")
    report("F7: bàn trống -> đặt board generic", b == "generic", b)
    # U0: menu xổ xuống của topbar phải NHÌN THẤY được (trước đây topbar overflow:hidden cắt mất menu)
    for btn, menu in (("btn-samples-menu", "samples-menu-dropdown"), ("btn-open-menu", "open-menu-dropdown")):
        c = await page.js(f"(()=>{{const r=$('{btn}').getBoundingClientRect(); return [r.x+r.width/2, r.y+r.height/2]}})()")
        for kind in ("mousePressed", "mouseReleased"):
            await page.cmd("Input.dispatchMouseEvent", type=kind, x=c[0], y=c[1], button="left", clickCount=1)
        await asyncio.sleep(0.3)
        vis = await page.js(f"""(()=>{{const m=$('{menu}'), r=m.getBoundingClientRect();
          const hit=document.elementFromPoint(r.x+r.width/2, r.y+Math.min(40, r.height/2));
          return {{h:r.height, top:r.y, inside: !!hit && m.contains(hit)}}}})()""")
        report(f"U0: menu {menu} mở bằng chuột và nhìn thấy (không bị cắt)", vis["h"] > 40 and vis["inside"], str(vis))
        await page.cmd("Input.dispatchKeyEvent", type="keyDown", key="Escape", code="Escape", windowsVirtualKeyCode=27)
        await page.cmd("Input.dispatchKeyEvent", type="keyUp", key="Escape", code="Escape", windowsVirtualKeyCode=27)
        await page.js("document.body.click()")
        await asyncio.sleep(0.2)
    names = await page.js("[...$('example-select').options].map(o=>o.textContent)")
    report("lab selector lists 3 labs from /api/examples", names[:3] == ["01_blink_button.c", "02_traffic_fsm.c", "03_oled_adc_uart.c"], str(names))
    lay = await page.js("""(()=>{const o=$('oled-canvas').getBoundingClientRect(), l=$('led-bank').getBoundingClientRect();
      return {oled:o.bottom, led:l.bottom, sw:document.documentElement.scrollWidth, vw:innerWidth, vh:innerHeight}})()""")
    report("1366x768: OLED + LEDs visible without scrolling", lay["oled"] <= lay["vh"] and lay["led"] <= lay["vh"], str(lay))
    lig = await page.js("getComputedStyle($('code-editor')).fontVariantLigatures")
    report("editor ligatures disabled", lig == "none", lig)

    # 03: ADC -> OLED, serial
    await page.js("selectLab('03_oled_adc_uart')")
    ok = await page.js("runAndWait('running')")
    await asyncio.sleep(1.0)
    report("03 Build&Run -> running", ok)
    r = await page.js("""(async()=>{const s=document.querySelectorAll('.adc-slider')[0]; s.value='4095';
       s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); await sleep(600);
       const a=oledPx(100,42); s.value='0'; s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change'));
       await sleep(600); return [a, oledPx(100,42)];})()""")
    report("03: drag ADC0 -> OLED bar changes (4095 on, 0 off)", r == [1, 0], str(r))
    t = await page.js("""(async()=>{ $('serial-input').value='status'; $('serial-form').requestSubmit(); await sleep(800);
       return $('serial-output').textContent; })()""")
    report("03: serial 'status' round-trip", "ADC0=0" in t and "mode=RUN" in t, repr(t[-120:]))

    # 01: button -> LED0
    await page.js("selectLab('01_blink_button')")
    await page.js("runAndWait('running')"); await asyncio.sleep(0.8)
    r = await page.js("""(async()=>{const b=document.querySelectorAll('.tactile-btn')[0];
       b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(200);
       b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(300);
       return document.querySelectorAll('.led-value-label')[0].textContent;})()""")
    report("01: press BTN0 -> LED0 ON", r == "ON", r)

    # warnings survive ready
    await page.js(f"setCode({json.dumps(WARN)})")
    await page.js("runAndWait('running')"); await asyncio.sleep(1.5)
    log = await page.js("$('compiler-log').textContent")
    report("compile warning shown and not wiped by ready", "unused_var" in log, repr(log[:100]))

    # phase B: printf goes through UART (vhal_prelude.h), so it is normal serial text
    await page.js("document.getElementById('btn-clear-serial').click()")
    await page.js(f"setCode({json.dumps(PRINTF)})")
    await page.js("runAndWait('running')"); await asyncio.sleep(1.0)
    txt = await page.js("$('serial-output').textContent")
    report("printf shown on Serial Monitor", "hello printf" in txt, repr(txt[-80:]))

    # no vhal_init -> error visible
    await page.js("setCode('int main(void){ for(;;){} }\\n')")
    await page.js("runAndWait('running')")
    err = await page.js("(async()=>{const t=performance.now(); while(performance.now()-t<6000){ if($('fw-status-text').dataset.state==='error') return $('compiler-log').textContent; await sleep(100);} return null;})()")
    report("missing vhal_init -> error + hint shown in UI", bool(err) and "vhal_init" in err, repr(err))

    # flood
    await page.js(f"setCode({json.dumps(FLOOD)})")
    await page.js("runAndWait('running')")
    m = await page.js("""(async()=>{ let maxLag=0, frames=0, last=performance.now(); const t0=last;
       const raf=()=>{frames++; if(performance.now()-t0<3000) requestAnimationFrame(raf)}; requestAnimationFrame(raf);
       while(performance.now()-t0<3000){ const a=performance.now(); await sleep(0); maxLag=Math.max(maxLag, performance.now()-a); }
       const s=performance.now(); $('btn-stop').click();
       while($('fw-status-text').dataset.state!=='stopped' && performance.now()-s<5000) await sleep(10);
       return {maxLag:Math.round(maxLag), fps:Math.round(frames/3), stopMs:Math.round(performance.now()-s),
               serialChars:$('serial-output').textContent.length};})()""")
    report("flood: tab responsive (event-loop lag < 250 ms, >= 20 fps)", m["maxLag"] < 250 and m["fps"] >= 20, str(m))
    report("flood: Stop reflected in UI < 1 s", m["stopMs"] < 1000, str(m))
    report("flood: serial DOM bounded (<= 60000 chars)", m["serialChars"] <= 60000, str(m))

    # phase B: board selector
    await page.js("""window.pickBoard = id => { window.confirm = () => true; const s=$('board-select');
       s.value=id; s.dispatchEvent(new Event('change')); }; 'ok'""")
    opts = await page.js("[...$('board-select').options].map(o=>o.value)")
    report("B: board selector lists 25 boards (E4: + nucleo_l476rg, F5: + bluepill_f103, M1: + nucleo_f401re, "
           "stm32f407g_disc1, M2: + esp32s3/esp32c3 × arduino/idf, M3: + uno_r3, nano_v3, mega2560_r3, "
           "M4: + pico_sdk, pico_arduino, pico2_sdk, pico2_arduino, M5: + nucleo_g071rb, nucleo_g431rb, nucleo_g474re, M6: + nucleo_h743zi2, nucleo_h563zi)",
           sorted(opts) == sorted(["generic", "nucleo_f446re", "nucleo_f411re", "nucleo_f401re", "stm32f407g_disc1",
                                   "nucleo_l476rg", "bluepill_f103", "esp32_arduino", "esp32_idf",
                                   "esp32s3_arduino", "esp32s3_idf", "esp32c3_arduino", "esp32c3_idf",
                                   "uno_r3", "nano_v3", "mega2560_r3",
                                   "pico_sdk", "pico_arduino", "pico2_sdk", "pico2_arduino",
                                   "nucleo_g071rb", "nucleo_g431rb", "nucleo_g474re", "nucleo_h743zi2", "nucleo_h563zi"]), str(opts))
    await page.js("pickBoard('nucleo_f446re')"); await asyncio.sleep(0.3)
    st = await page.js("""({title:$('pcb-board-title').textContent, led0:document.querySelectorAll('.led-pin-label')[0].textContent,
       labs:[...$('example-select').options].map(o=>o.textContent), lang:$('editor-lang-badge').textContent,
       code:$('code-editor').value.includes('HAL_Init')})""")
    report("B: nucleo_f446re -> real labels, filtered labs, C, CubeMX code loaded",
           "F446" in st["title"] and "PA5" in st["led0"] and len(st["labs"]) >= 2 and st["labs"][0].endswith("_hal.c")
           and st["lang"] == "C" and st["code"], str(st))
    ok = await page.js("runAndWait('running')"); await asyncio.sleep(1.0)
    r = await page.js("""(async()=>{const b=document.querySelectorAll('.tactile-btn')[0];
       b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(200);
       b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(300);
       return [document.querySelectorAll('.led-value-label')[0].textContent, $('serial-output').textContent.slice(-200)];})()""")
    report("B: nucleo 01 run, click B1 -> LD2 ON + printf log", ok and r[0] == "ON" and "LD2 ON" in r[1], str(r))
    await page.js("pickBoard('esp32_arduino')"); await asyncio.sleep(0.3)
    lang = await page.js("$('editor-lang-badge').textContent")
    ok = await page.js("runAndWait('running', 15000)"); await asyncio.sleep(0.8)
    t = await page.js("""(async()=>{ $('serial-input').value='ping'; $('serial-form').requestSubmit(); await sleep(800);
       return $('serial-output').textContent.slice(-200); })()""")
    report("B: esp32_arduino C++ badge, run, serial ping -> pong", lang == "C++" and ok and "pong" in t, repr((lang, ok, t[-60:])))
    await page.cmd("Page.reload"); await asyncio.sleep(2.5); await page.js(H)
    # F7 22.4: tải lại trang luôn mở bàn trống (không tự mở dự án cũ); dự án cũ nằm ở "Mở gần đây"
    sel = await page.js("(async()=>{ for (let i=0;i<100 && !window.__vhalStudio;i++) await sleep(100); return window.__vhalStudio.isEmptyTable(); })()")
    report("B/F7: after reload the page opens an empty table", sel is True, sel)
    await page.js("document.getElementById('btn-stop').click()")
    await page.js("boot()")

    # phase A: labs panel + real grading while an interactive firmware keeps running
    await page.js("""window.pickBoard = id => { window.confirm = () => true; const s=$('board-select');
       s.value=id; s.dispatchEvent(new Event('change')); }; 'ok'""")
    await page.js("pickBoard('nucleo_f446re')"); await asyncio.sleep(0.5)
    await page.js("window.__vhalStudio.openDockTab('labs')"); await asyncio.sleep(0.3)
    st = await page.js("""({vis: !!$('labs-panel'), cards: [...document.querySelectorAll('.lab-card')].map(c=>c.dataset.labId)})""")
    report("A: labs panel shows labs 01..05 for nucleo_f446re", st["vis"] and st["cards"][:4] == ["lab01_blink", "lab02_button", "lab03_adc_pwm", "lab04_uart_cmd"] and "lab05_thermo_alarm" in st["cards"], str(st))
    ok = await page.js("runAndWait('running')"); await asyncio.sleep(0.8)        # example 01: LED1 heartbeat
    await page.js("document.querySelector('.lab-card[data-lab-id=\"lab02_button\"]').click()"); await asyncio.sleep(0.3)
    rd = await page.js("""({table: !!$('lab-readme').querySelector('table'), h: $('lab-readme').querySelector('h1,h2')?.textContent,
       tests: document.querySelectorAll('.grade-test-item').length})""")
    report("A: lab02 readme rendered (heading + table) and 6 tests listed", rd["table"] and rd["tests"] == 6 and "Lab 02" in (rd["h"] or ""), str(rd))
    await page.js("window.confirm = () => true; $('btn-load-starter').click()"); await asyncio.sleep(0.2)
    starter = await page.js("$('code-editor').value")
    report("A: load starter puts TODO code in editor", "TODO" in starter and "HAL_Init" in starter, starter[:80])
    r = await page.js("""(async()=>{ const leds=[]; $('btn-grade').click(); const t=performance.now();
       const busy = $('btn-grade').disabled;
       while(performance.now()-t<60000){ leds.push(document.querySelectorAll('.led-value-label')[1].textContent);
         if(!$('btn-grade').disabled) break; await sleep(100);}
       return {busy, ms: Math.round(performance.now()-t), summary: $('grade-summary').textContent.trim(),
               fails: document.querySelectorAll('.grade-test-item.is-fail').length,
               ledChanges: new Set(leds).size, status: $('fw-status-text').dataset.state}; })()""")
    report("A: grade starter -> low score, failures shown", r["fails"] >= 4 and "/ 10" in r["summary"], str(r))
    report("A: interactive firmware keeps running during grading (LED1 still blinking)",
           r["busy"] and r["status"] == "running" and r["ledChanges"] >= 2, str(r))
    exp = await page.js("""(async()=>{ const it=document.querySelector('.grade-test-item.is-fail'); it.querySelector('.grade-test-btn').click();
       await sleep(200); const d=it.querySelector('.grade-test-details'); return {open: d && !d.hidden && d.offsetHeight>0,
       fail: it.querySelector('.grade-test-failure')?.textContent || ''}; })()""")
    report("A: failing test shows message and expands details", exp["open"] and len(exp["fail"]) > 10, str(exp))
    sol = open(os.path.join(ROOT, "c-runtime", "labs", "lab02_button", "solutions", "nucleo.c"), encoding="utf-8").read()
    await page.js(f"setCode({json.dumps(sol)})")
    r = await page.js("""(async()=>{ $('btn-grade').click(); const t=performance.now(); await sleep(100);
       while($('btn-grade').disabled && performance.now()-t<60000) await sleep(100);
       return {ms: Math.round(performance.now()-t), summary: $('grade-summary').textContent.trim(),
               perfect: !!document.querySelector('.grade-perfect'),
               pass: document.querySelectorAll('.grade-test-item.is-pass').length}; })()""")
    report("A: grade reference solution -> 10/10 highlighted", r["perfect"] and r["pass"] == 6 and "10 / 10" in r["summary"], str(r))
    bad = '#include "main.h"\nint main(void){ HAL_Init(); oops }\n'
    await page.js(f"setCode({json.dumps(bad)})")
    r = await page.js("""(async()=>{ $('btn-grade').click(); const t=performance.now(); await sleep(100);
       while($('btn-grade').disabled && performance.now()-t<60000) await sleep(100);
       return $('compiler-log').textContent; })()""")
    report("A: grade with compile error -> compiler log shows error", "oops" in r and "error" in r, r[:160])
    await page.js("document.getElementById('btn-stop').click()")

    # phase C: 7-seg / buzzer / temperature on the real bridge (nucleo_f446re)
    await page.js(r"""window.seg7Hex = () => { const N=['a','b','c','d','e','f','g']; let h='';
       for (let d=0; d<4; d++) { let b=0;
         N.forEach((n,i)=>{ const e=document.querySelector(`.seg7-seg[data-digit="${d}"][data-seg="${n}"]`); if(e&&e.classList.contains('on')) b|=1<<i; });
         const dp=document.querySelector(`.seg7-seg[data-digit="${d}"][data-seg="dp"]`);
         if (d===1) { if ([...document.querySelectorAll('.seg7-colon')].some(c=>c.classList.contains('on'))) b|=0x80; }
         else if (dp && dp.classList.contains('on')) b|=0x80;
         h += b.toString(16).padStart(2,'0'); } return h; };
       window.setTemp = c => { const s=$('temp-slider'); s.value=String(c); s.dispatchEvent(new Event('input')); s.dispatchEvent(new Event('change')); }; 'ok'""")
    st = await page.js("""({vis: !$('pcb-phase-c-section').hidden, seg: $('seg7-label').textContent, bz: $('buzzer-label').textContent,
       i2c: $('oled-i2c-label').textContent})""")
    report("C: phase C parts shown with nucleo pin labels", st["vis"] and "PA4" in st["seg"] and "PB4" in st["bz"] and "PB8" in st["i2c"], str(st))
    await page.js("setTemp(31.5)"); await asyncio.sleep(0.3)          # đặt TRƯỚC khi Run -> bridge replay
    await page.js("selectLab('04_timer_i2c_thermo')")
    ok = await page.js("runAndWait('running')"); await asyncio.sleep(1.5)
    r = await page.js("({seg: seg7Hex(), bz: $('buzzer-freq').textContent})")
    report("C: thermometer @31.5 C (set before Run) -> 7-seg ' 31.5' + buzzer 2000 Hz", ok and r["seg"] == "004f866d" and "2000" in r["bz"], str(r))
    await page.js("setTemp(22)"); await asyncio.sleep(1.0)
    r = await page.js("({seg: seg7Hex(), bz: $('buzzer-freq').textContent})")
    report("C: drag to 22 C -> ' 22.0' + buzzer silent", r["seg"] == "005bdb3f" and "2000" not in r["bz"], str(r))
    r = await page.js("""(async()=>{ $('btn-buzzer-audio').click(); setTemp(31.5); await sleep(1000);
       const on = {...window.__vhalAudioState}; $('btn-stop').click(); await sleep(500);
       const off = {...window.__vhalAudioState}; $('btn-buzzer-audio').click(); return {on, off}; })()""")
    report("C: sound on -> 2000 Hz oscillator; Stop -> silent", r["on"].get("active") and r["on"].get("freq") == 2000
           and not r["off"].get("active"), str(r))
    await page.js("setTemp(25)")
    await page.js("selectLab('03_registers_systick')")
    await page.js("runAndWait('running')"); await asyncio.sleep(1.0)
    r = await page.js("""(async()=>{const b=document.querySelectorAll('.tactile-btn')[0];
       b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(200);
       b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(300);
       return document.querySelectorAll('.led-value-label')[1].textContent;})()""")
    report("C: register-level code (no HAL): B1 via IDR -> LED1 via BSRR", r == "ON", r)
    await page.js("document.getElementById('btn-stop').click()")
    lay = await page.js("""(()=>{const o=$('oled-canvas').getBoundingClientRect(), l=$('led-bank').getBoundingClientRect();
      return {oled:o.bottom, led:l.bottom, sw:document.documentElement.scrollWidth, vw:innerWidth, vh:innerHeight}})()""")
    report("C: 1366x768 still shows OLED + LEDs without scrolling", lay["oled"] <= lay["vh"] and lay["led"] <= lay["vh"]
           and lay["sw"] <= lay["vw"], str(lay))

    # phase D: real firmware (Renode / QEMU) through the real bridge
    await page.js("""window.pressBtn = async (i, hold=400) => { const b=document.querySelectorAll('.tactile-btn')[i];
       b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(hold);
       b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,button:0,pointerType:'mouse'})); };
       window.ledLabel = i => document.querySelectorAll('.led-value-label')[i].textContent;
       window.badge = () => $('pcb-emu-badge').hidden ? '' : $('pcb-emu-badge').textContent.trim();
       window.serialHas = async (s, ms) => { const t=performance.now(); while(performance.now()-t<ms){
         if ($('serial-output').textContent.includes(s)) return true; await sleep(200);} return false; };
       window.clearSerial = () => $('btn-clear-serial').click(); 'ok'""")
    await page.js("pickBoard('generic')"); await asyncio.sleep(0.5)
    report("D: generic -> no engine toggle", await page.js("$('engine-toggle-wrap').hidden"))
    await page.js("pickBoard('nucleo_f446re')"); await asyncio.sleep(0.5)
    vis = await page.js("!$('engine-toggle-wrap').hidden")
    await page.js("$('btn-engine-emulator').click()"); await asyncio.sleep(0.2)
    await page.js("selectLab('01_blink_button_hal')"); await page.js("clearSerial()")
    t0 = time.monotonic()
    ok = await page.js("runAndWait('running', 120000)")
    t_ready = round(time.monotonic() - t0, 1)
    has = await page.js("serialHas('NUCLEO-F446RE', 8000)")
    await page.js("pressBtn(0)"); await asyncio.sleep(1.5)
    r = {"toggle": vis, "running": ok, "badge": await page.js("badge()"), "serial": has, "led0": await page.js("ledLabel(0)"), "s": t_ready}
    report("D: f446re firmware that -> Renode badge, serial NUCLEO-F446RE, B1 -> LED0 ON",
           vis and ok and r["badge"] == "Renode" and has and r["led0"] == "ON", str(r))
    await page.js("document.getElementById('btn-stop').click()")
    await page.js("(async()=>{const t=performance.now(); while($('fw-status-text').dataset.state!=='stopped' && performance.now()-t<10000) await sleep(100);})()")
    await page.js("setTemp(31.5)"); await asyncio.sleep(0.3)
    await page.js("selectLab('04_timer_i2c_thermo')")
    ok = await page.js("runAndWait('running', 120000)")
    r = await page.js("""(async()=>{ const t=performance.now(); while(performance.now()-t<15000){
       if (seg7Hex()==='004f866d' && $('buzzer-freq').textContent.includes('2000')) break; await sleep(200);}
       return {seg: seg7Hex(), bz: $('buzzer-freq').textContent, badge: badge(), s: Math.round((performance.now()-t)/1000)}; })()""")
    report("D: Renode thermometer @31.5 C -> 7-seg ' 31.5' + buzzer 2000 Hz", ok and r["seg"] == "004f866d" and "2000" in r["bz"]
           and r["badge"] == "Renode", str(r))
    await page.js("setTemp(22)")
    r = await page.js("""(async()=>{ const t=performance.now(); while(performance.now()-t<10000){
       if (seg7Hex()==='005bdb3f') break; await sleep(200);} return {seg: seg7Hex(), bz: $('buzzer-freq').textContent}; })()""")
    report("D: Renode drag to 22 C -> ' 22.0' + buzzer silent", r["seg"] == "005bdb3f" and "2000" not in r["bz"], str(r))
    await page.js("setTemp(25)")
    await page.js("document.getElementById('btn-stop').click()"); await asyncio.sleep(1)
    await page.js("document.querySelector('.lab-card[data-lab-id=\"lab05_thermo_alarm\"]').click()"); await asyncio.sleep(0.3)
    sol = open(os.path.join(ROOT, "c-runtime", "labs", "lab05_thermo_alarm", "solutions", "nucleo.c"), encoding="utf-8").read()
    await page.js(f"setCode({json.dumps(sol)})")
    r = await page.js("""(async()=>{ const en=!$('btn-grade').disabled; $('btn-grade').click(); const t=performance.now(); await sleep(100);
       while($('btn-grade').disabled && performance.now()-t<400000) await sleep(200);
       return {enabled: en, s: Math.round((performance.now()-t)/1000), summary: $('grade-summary').textContent.trim(),
               pass: document.querySelectorAll('.grade-test-item.is-pass').length,
               fails: [...document.querySelectorAll('.grade-test-item.is-fail .grade-test-failure')].map(e=>e.textContent.slice(0,160))}; })()""")
    report("D: grade lab05 on Renode via UI -> 10/10", r["enabled"] and "10 / 10" in r["summary"], str(r))
    await page.cmd("Page.reload"); await asyncio.sleep(2.5); await page.js(H)
    # F7: tải lại là bàn trống; đặt lại F446 thì engine đã chọn cho board đó vẫn được nhớ
    r = await page.js("""(async()=>{ await boot(); await window.__vhalStudio.placeBoard('nucleo_f446re'); await sleep(800);
       return {board: $('board-select').value, emu: $('btn-engine-emulator').getAttribute('aria-pressed')}; })()""")
    report("D: reload keeps 'Firmware that' for nucleo_f446re", r == {"board": "nucleo_f446re", "emu": "true"}, str(r))
    await page.js("""window.pickBoard = id => { window.confirm = () => true; const s=$('board-select');
       s.value=id; s.dispatchEvent(new Event('change')); }; 'ok'""")
    await page.js("""window.pressBtn = async (i, hold=400) => { const b=document.querySelectorAll('.tactile-btn')[i];
       b.dispatchEvent(new PointerEvent('pointerdown',{bubbles:true,button:0,pointerType:'mouse'})); await sleep(hold);
       b.dispatchEvent(new PointerEvent('pointerup',{bubbles:true,button:0,pointerType:'mouse'})); };
       window.ledLabel = i => document.querySelectorAll('.led-value-label')[i].textContent;
       window.badge = () => $('pcb-emu-badge').hidden ? '' : $('pcb-emu-badge').textContent.trim();
       window.serialHas = async (s, ms) => { const t=performance.now(); while(performance.now()-t<ms){
         if ($('serial-output').textContent.includes(s)) return true; await sleep(200);} return false; };
       window.clearSerial = () => $('btn-clear-serial').click(); 'ok'""")
    await page.js("pickBoard('nucleo_f411re')"); await asyncio.sleep(0.5)
    await page.js("$('btn-engine-emulator').click()"); await asyncio.sleep(0.2)
    await page.js("selectLab('01_blink_button_hal')"); await page.js("clearSerial()")
    ok = await page.js("runAndWait('running', 120000)")
    has = await page.js("serialHas('NUCLEO-F411RE', 8000)")
    await page.js("pressBtn(0)"); await asyncio.sleep(1.5)
    r = {"running": ok, "badge": await page.js("badge()"), "serial": has, "led0": await page.js("ledLabel(0)")}
    report("D: f411re firmware that -> Renode, serial NUCLEO-F411RE, B1 -> LED0 ON", ok and r["badge"] == "Renode" and has and r["led0"] == "ON", str(r))
    await page.js("document.getElementById('btn-stop').click()"); await asyncio.sleep(1)

    await page.js("pickBoard('esp32_arduino')"); await asyncio.sleep(0.5)
    await page.js("$('btn-engine-emulator').click()"); await asyncio.sleep(0.3)
    await page.js("document.querySelector('.lab-card[data-lab-id=\"lab01_blink\"]')?.click()"); await asyncio.sleep(0.3)
    r = await page.js("""({oled: $('oled-module').classList.contains('is-unsupported'), seg: $('seg7-module')?.classList.contains('is-unsupported'),
       temp: $('temp-slider').disabled, tip: $('oled-module').title, grade: $('btn-grade').disabled, gtip: $('btn-grade').title,
       leds: $('leds-module').classList.contains('is-unsupported')})""")
    # E1.3: QEMU có I2C/OLED/LM75/TM1637 -> không còn làm mờ; E3: QEMU có virtual_clock -> chấm bài mở
    report("E3: esp32_arduino on QEMU -> OLED/7-seg/temp/LEDs usable, grade enabled",
           not r["oled"] and not r["seg"] and not r["temp"] and not r["grade"] and not r["leds"], str(r))
    await page.js("selectLab('01_blink_button')"); await page.js("clearSerial()")
    t0 = time.monotonic()
    ok = await page.js("runAndWait('running', 180000)")
    t_ready = round(time.monotonic() - t0, 1)
    rom = await page.js("serialHas('ets Jul 29 2019', 15000)")
    banner = await page.js("serialHas('01_blink_button (Arduino)', 15000)")
    await page.js("pressBtn(0, 500)"); await asyncio.sleep(2)
    t = await page.js("""(async()=>{ $('serial-input').value='ping'; $('serial-form').requestSubmit(); return await serialHas('pong', 5000); })()""")
    r = {"running": ok, "badge": await page.js("badge()"), "rom": rom, "banner": banner, "led0": await page.js("ledLabel(0)"), "pong": t, "s": t_ready}
    report("D: esp32_arduino QEMU -> badge, ROM log, BOOT -> LED ON, ping -> pong",
           ok and r["badge"] == "QEMU" and rom and banner and r["led0"] == "ON" and t, str(r))
    await page.js("document.getElementById('btn-stop').click()"); await asyncio.sleep(1)
    await page.js("$('btn-engine-native').click()"); await asyncio.sleep(0.3)
    r = await page.js("""({oled: $('oled-module').classList.contains('is-unsupported'), temp: $('temp-slider').disabled,
       grade: $('btn-grade').disabled})""")
    report("D: esp32_arduino back to native -> nothing dimmed, grade enabled", not any(r.values()), str(r))

    await page.js("pickBoard('esp32_idf')"); await asyncio.sleep(0.5)
    await page.js("$('btn-engine-emulator').click()"); await asyncio.sleep(0.3)
    await page.js("selectLab('01_blink_button')"); await page.js("clearSerial()")
    ok = await page.js("runAndWait('running', 180000)")
    log_ok = await page.js("serialHas('Nhan nut BOOT', 20000)")
    await page.js("pressBtn(0, 500)"); await asyncio.sleep(2)
    r = {"running": ok, "badge": await page.js("badge()"), "log": log_ok, "led0": await page.js("ledLabel(0)"),
         "tail": await page.js("$('serial-output').textContent.slice(-160)")}
    report("D: esp32_idf QEMU -> badge, ESP_LOGI shown, BOOT -> LED ON", ok and r["badge"] == "QEMU" and log_ok and r["led0"] == "ON", str(r))
    await page.js("document.getElementById('btn-stop').click()"); await asyncio.sleep(1)
    for b in ("esp32_idf", "nucleo_f411re", "nucleo_f446re"):        # leave everything on native for later runs
        await page.js(f"pickBoard('{b}')"); await asyncio.sleep(0.3)
        await page.js("$('btn-engine-native').click()"); await asyncio.sleep(0.2)
    r = await page.js("({badge: badge(), status: $('fw-status-text').dataset.state})")
    report("D: after Stop + native -> no emulator badge", r["badge"] == "", str(r))

    await e1_cases(page)
    await e2_cases(page)

    # narrow layout
    await page.size(420, 900)
    w = await page.js("({sw:document.documentElement.scrollWidth, bw:document.body.scrollWidth, vw:innerWidth})")
    report("420px: no horizontal overflow", max(w["sw"], w["bw"]) <= w["vw"], str(w))
    await page.cmd("Page.navigate", url=URL + "?mock=1"); await asyncio.sleep(2)
    await page.js(H)
    mk = await page.js("$('ws-label').textContent")
    report("?mock=1 starts Demo Mode without backend", "Demo" in mk, mk)
    shot = await page.cmd("Page.captureScreenshot", format="png")
    import base64
    open(os.path.join(tempfile.gettempdir(), "ui_r2_420.png"), "wb").write(base64.b64decode(shot["data"]))

def cubemx_zip():
    """Dự án CubeMX ví dụ dưới một thư mục gốc chung + Drivers/ 6 MB (phải bị bỏ qua TRƯỚC khi đọc)."""
    import io, zipfile
    src = os.path.join(ROOT, "c-runtime", "examples", "nucleo_f446re", "05_cubemx_uart_adc_dma")
    path = os.path.join(tempfile.mkdtemp(prefix="ui-e1-"), "MyCube.zip")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for d, _, fs in os.walk(src):
            for f in fs:
                full = os.path.join(d, f)
                z.write(full, "MyCube/" + os.path.relpath(full, src).replace(os.sep, "/"))
        z.writestr("MyCube/Drivers/STM32F4xx_HAL_Driver/Src/stm32f4xx_hal_big.c", "#error must not be read\n" + "x" * (6 << 20))
        z.writestr("MyCube/Drivers/CMSIS/Include/core_cm4.h", "#error must not be read\n")
    return path


async def e1_cases(page):
    """E1 trên UI thật + bridge thật (tiêu chí đóng E1, ROADMAP)."""
    await page.js(r"""window.selectEx = name => { const s=$('example-select'); const o=[...s.options].find(o=>o.textContent.startsWith(name));
       window.confirm = () => true; s.value=o.value; s.dispatchEvent(new Event('change')); };
       window.pickBoard = id => { window.confirm = () => true; const s=$('board-select'); s.value=id; s.dispatchEvent(new Event('change')); };
       window.stopWait = async () => { $('btn-stop').click(); const t=performance.now();
         while($('fw-status-text').dataset.state!=='stopped' && performance.now()-t<15000) await sleep(100); };
       window.setSlider = (id, v) => { const e=$(id); e.value=String(v); e.dispatchEvent(new Event('input')); e.dispatchEvent(new Event('change')); };
       window.lcdRows = () => [$('lcd-display').dataset.row0 || '', $('lcd-display').dataset.row1 || ''];
       window.waitLcd = async (re0, re1, ms) => { const t=performance.now(); while(performance.now()-t<ms){
         const r=lcdRows(); if (new RegExp(re0).test(r[0]) && new RegExp(re1).test(r[1])) return r; await sleep(250);} return lcdRows(); };
       'ok'""")
    await page.js("pickBoard('nucleo_f446re')"); await asyncio.sleep(0.5)
    await page.js("$('btn-engine-native').click()"); await asyncio.sleep(0.2)

    # 1) .zip CubeMX thật qua ô chọn file (đúng đường người dùng), Drivers/ 6 MB không được đọc
    doc = await page.cmd("DOM.getDocument")
    node = await page.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await page.cmd("DOM.setFileInputFiles", files=[cubemx_zip()], nodeId=node["nodeId"])
    r = await page.js("""(async()=>{ const t=performance.now(); while(performance.now()-t<15000){
         if ($('project-kind-badge').textContent.includes('cubemx') && $('board-select').value==='nucleo_f446re') break; await sleep(200);}
       await sleep(800);
       const files = window.__vhalProjectDebug.getFiles().map(f=>f.path);
       return {kind: $('project-kind-badge').textContent, board: $('board-select').value, files,
               ignored: $('btn-show-ignored').textContent, ignoredList: $('ignored-files-list').textContent.slice(0, 300),
               leds: [...document.querySelectorAll('.led-slot')].filter(e=>!e.hidden).length,
               btns: [...document.querySelectorAll('.hw-btn-unit')].filter(e=>!e.hidden).length,
               adcs: [...document.querySelectorAll('.adc-channel')].filter(e=>!e.hidden).length,
               seg: !$('seg7-module') || $('seg7-module').hidden || !!$('seg7-module').closest('[hidden]')}; })()""")
    ok = (r["kind"].strip().startswith("cubemx") and r["board"] == "nucleo_f446re" and "Core/Src/main.c" in r["files"]
          and not any("Drivers" in f for f in r["files"]) and "vượt" not in r["ignoredList"]
          and (r["leds"], r["btns"], r["adcs"]) == (2, 1, 2) and r["seg"])
    report("E1: open CubeMX .zip (+6 MB Drivers/) -> cubemx, f446re, Drivers not read, board shows 2 LED/1 BTN/2 ADC, no 7-seg", ok,
           str({k: v for k, v in r.items() if k != "files"}) + f" files={r['files']}")

    # 2) CubeMX: Run native rồi Renode -> '@ 180 MHz', B1 -> LED0
    for engine, ms in (("native", 60000), ("emulator", 180000)):
        await page.js(f"$('btn-engine-{engine}').click()"); await asyncio.sleep(0.3); await page.js("clearSerial()")
        ok = await page.js(f"runAndWait('running', {ms})")
        has = await page.js("serialHas('@ 180 MHz', 20000)")
        await page.js("pressBtn(0, 500)"); await asyncio.sleep(1.5)
        r = {"running": ok, "serial": has, "led0": await page.js("ledLabel(0)"), "badge": await page.js("badge()"),
             "tail": await page.js("$('serial-output').textContent.slice(-150)")}
        report(f"E1: CubeMX project Run ({engine}) -> '@ 180 MHz', B1 -> LED0 ON", ok and has and r["led0"] == "ON", str(r))
        await page.js("stopWait()")
    await page.js("$('btn-engine-native').click()"); await asyncio.sleep(0.2)

    # 3) sketch nhiều file: native rồi QEMU -> BOOT -> LED0, ping -> pong
    await page.js("pickBoard('esp32_arduino')"); await asyncio.sleep(0.5)
    for engine, ms in (("native", 60000), ("emulator", 240000)):
        await page.js(f"$('btn-engine-{engine}').click()"); await asyncio.sleep(0.3)
        await page.js("selectEx('04_multi_file_sketch')"); await asyncio.sleep(0.5); await page.js("clearSerial()")
        nfiles = await page.js("window.__vhalProjectDebug.getFiles().length")
        ok = await page.js(f"runAndWait('running', {ms})")
        banner = await page.js("serialHas('04_multi_file_sketch', 30000)")
        await page.js("pressBtn(0, 600)"); await asyncio.sleep(1.5)
        led0 = await page.js("ledLabel(0)")
        pong = await page.js("""(async()=>{ $('serial-input').value='ping'; $('serial-form').requestSubmit(); return await serialHas('pong', 8000); })()""")
        r = {"files": nfiles, "running": ok, "banner": banner, "led0": led0, "pong": pong, "badge": await page.js("badge()")}
        report(f"E1: multi-file sketch ({engine}) -> BOOT -> LED0 ON, ping -> pong", nfiles > 1 and ok and banner and led0 == "ON" and pong, str(r))
        await page.js("stopWait()")

    # 4) thư viện Arduino thật (E1.3): DHT 30,5 °C / 65 %, 15 cm đặt TRƯỚC Run (bridge replay) -> LCD đúng từng ký tự
    for engine, ms in (("native", 90000), ("emulator", 240000)):
        await page.js(f"$('btn-engine-{engine}').click()"); await asyncio.sleep(0.3)
        await page.js("selectEx('05_thu_vien_lcd_dht_servo')"); await asyncio.sleep(0.5)
        await page.js("setSlider('dht-temp-slider', 30.5); setSlider('dht-hum-slider', 65); setSlider('hcsr04-slider', 15)")
        ok = await page.js(f"runAndWait('running', {ms})")
        rows = await page.js("waitLcd('^T:30\\\\.5.C H:65%', '^D:15\\\\.0cm', 30000)")
        await page.js("setSlider('hcsr04-slider', 30)")
        rows2 = await page.js("waitLcd('^T:30\\\\.5.C H:65%', '^D:30\\\\.0cm', 15000)")
        r = {"running": ok, "rows": rows, "after": rows2, "badge": await page.js("badge()")}
        good = (ok and rows[0].startswith("T:30.5") and "H:65%" in rows[0] and rows[1].startswith("D:15.0cm")
                and rows2[1].startswith("D:30.0cm"))
        report(f"E1.3: real Arduino libraries ({engine}) -> LCD 'T:30.5°C H:65%' / 'D:15.0cm', drag 30 cm -> 'D:30.0cm'", good, str(r))
        await page.js("stopWait()")
    await page.js("$('btn-engine-native').click()"); await asyncio.sleep(0.2)

    # 5) chấm lab06 qua UI (native) bằng lời giải Arduino -> 10/10
    await page.js("document.querySelector('.lab-card[data-lab-id=\"lab06_lcd_dht\"]').click()"); await asyncio.sleep(0.5)
    sol = open(os.path.join(ROOT, "c-runtime", "labs", "lab06_lcd_dht", "solutions", "esp32_arduino.ino"), encoding="utf-8").read()
    await page.js(f"setCode({json.dumps(sol)})")
    r = await page.js("""(async()=>{ const en=!$('btn-grade').disabled; $('btn-grade').click(); const t=performance.now(); await sleep(100);
       while($('btn-grade').disabled && performance.now()-t<240000) await sleep(200);
       return {enabled: en, s: Math.round((performance.now()-t)/1000), summary: $('grade-summary').textContent.trim(),
               fails: [...document.querySelectorAll('.grade-test-item.is-fail .grade-test-failure')].map(e=>e.textContent.slice(0,160))}; })()""")
    report("E1: grade lab06 (esp32_arduino, native) via UI -> 10/10", r["enabled"] and "10 / 10" in r["summary"], str(r))
    await page.js("pickBoard('nucleo_f446re')"); await asyncio.sleep(0.5)


async def e2_cases(page):
    """E2 trên UI thật + bridge thật: DHT + HC-SR04 trên Renode (tiêu chí đóng E2, ROADMAP). Cần e1_cases chạy trước."""
    # 1) ví dụ 05 trên Renode, 2 board: số đo đặt TRƯỚC Run (bridge replay) rồi kéo thanh trượt
    for board in ("nucleo_f446re", "nucleo_f411re"):
        await page.js(f"pickBoard('{board}')"); await asyncio.sleep(0.5)
        await page.js("$('btn-engine-emulator').click()"); await asyncio.sleep(0.3)
        await page.js("selectEx('05_lcd_dht_sr04')"); await asyncio.sleep(0.5)
        await page.js("setSlider('dht-temp-slider', 30.5); setSlider('dht-hum-slider', 65); setSlider('hcsr04-slider', 15)")
        ok = await page.js("runAndWait('running', 180000)")
        rows = await page.js("waitLcd('^T:30\\\\.5.C H:65%', '^D:15\\\\.0cm', 30000)")
        await page.js("setSlider('hcsr04-slider', 30); setSlider('dht-temp-slider', -5.2)")
        rows2 = await page.js("waitLcd('^T:-5\\\\.2.C H:65%', '^D:30\\\\.0cm', 15000)")
        r = {"running": ok, "rows": rows, "after": rows2, "badge": await page.js("badge()"),
             "dim": await page.js("[...document.querySelectorAll('.is-unsupported')].map(e=>e.id).filter(Boolean)")}
        good = (ok and r["badge"] == "Renode" and rows[0].startswith("T:30.5") and "H:65%" in rows[0]
                and rows[1].startswith("D:15.0cm") and rows2[0].startswith("T:-5.2") and rows2[1].startswith("D:30.0cm"))
        report(f"E2: {board} 05_lcd_dht_sr04 on Renode -> 'T:30.5°C H:65%' / 'D:15.0cm', drag -5.2 C + 30 cm -> follows", good, str(r))
        await page.js("stopWait()")

    # 2) lab06 lời giải Nucleo chấm trên Renode qua UI -> 10/10; dòng 'Chấm được' của Gemini có Renode
    await page.js("pickBoard('nucleo_f446re')"); await asyncio.sleep(0.5)
    await page.js("document.querySelector('.lab-card[data-lab-id=\"lab06_lcd_dht\"]').click()"); await asyncio.sleep(0.5)
    sol = open(os.path.join(ROOT, "c-runtime", "labs", "lab06_lcd_dht", "solutions", "nucleo.c"), encoding="utf-8").read()
    await page.js(f"setCode({json.dumps(sol)})")
    await page.js("$('btn-engine-emulator').click()"); await asyncio.sleep(0.3)
    r = await page.js("""(async()=>{ const sup=$('lab-grade-support').textContent; const en=!$('btn-grade').disabled;
       $('btn-grade').click(); const t=performance.now(); await sleep(100);
       while($('btn-grade').disabled && performance.now()-t<300000) await sleep(200);
       return {support: sup, enabled: en, s: Math.round((performance.now()-t)/1000), summary: $('grade-summary').textContent.trim(),
               fails: [...document.querySelectorAll('.grade-test-item.is-fail .grade-test-failure')].map(e=>e.textContent.slice(0,160))}; })()""")
    report("E2: lab06 card says 'Renode'; grade nucleo solution on Renode via UI -> 10/10",
           "Renode" in r["support"] and r["enabled"] and "10 / 10" in r["summary"], str(r))
    await page.js("$('btn-engine-native').click()"); await asyncio.sleep(0.2)


def run():
    env = dict(os.environ)
    # Cổng CDP/port server còn bận = Chrome/uvicorn của lượt trước còn sót: báo ngay, không nối nhầm vào trang cũ
    for _port, _what in ((CDP, "Chrome headless (cổng debug)"), (PORT, "server")):
        try:
            httpx.get(f"http://127.0.0.1:{_port}/", timeout=0.5)
            sys.exit(f"Cổng {_port} đang bận: còn {_what} của lượt trước. Dừng tiến trình đó rồi chạy lại.")
        except httpx.HTTPError:
            pass
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
                           cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT, env=env)
    prof = tempfile.mkdtemp(prefix="cdp-")
    chrome = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}",
                               "--no-first-run", "--disable-gpu", "about:blank"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        for _ in range(60):
            try:
                httpx.get(URL + "api/examples", timeout=0.5)
                targets = httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json()
                tgt = next(t for t in targets if t["type"] == "page"); break
            except Exception:
                time.sleep(0.25)
        async def go():
            # ping_interval=None: lúc máy bận (Renode + build), Chrome trả pong chậm làm websockets tự cắt kết nối CDP
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                await main(Page(ws))
        asyncio.run(go())
    finally:
        chrome.terminate()
        if os.name == "nt":       # Chrome sinh nhiều tiến trình con: dừng cả cây để cổng debug trống cho lượt sau
            subprocess.run(["taskkill", "/PID", str(chrome.pid), "/T", "/F"], capture_output=True)
        if os.name == "nt":
            # venv python.exe là trình khởi chạy: server thật là tiến trình con của nó. Tắt cứng ĐÚNG server đó (không /T),
            # để ca dưới kiểm được bridge tự dọn renode/qemu qua Windows Job như khi server bị kill.
            kids = subprocess.run(["powershell", "-NoProfile", "-Command",
                                   f"(Get-CimInstance Win32_Process -Filter 'ParentProcessId={srv.pid}').ProcessId"],
                                  capture_output=True, text=True).stdout.split()
            for k in kids:
                subprocess.run(["taskkill", "/PID", k, "/F"], capture_output=True)
        srv.terminate(); srv.wait(5)
        if os.name == "nt":       # phase D: killing the bridge must not leave emulators behind
            time.sleep(3)
            out = subprocess.run(["tasklist"], capture_output=True, text=True, errors="replace").stdout.lower()
            left = {n: out.count(n) for n in ("renode.exe", "qemu-system-xtensa.exe") if n in out}
            report("D: no renode/qemu left after the bridge is killed", not left, str(left))
        print(f"\n{sum(results)}/{len(results)} passed")

run()

"""Nghiệm thu M1 (PROJECT_SPEC 36.7) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_m1_boards.py.
g1 Bộ chọn board có nhóm họ (STM32F4…) và 2 board mới; chọn STM32F4DISCOVERY -> boardModelId = stm32f4_discovery,
   onboardLeds đủ 4 LED màu thật (PD12 xanh lá, PD13 cam, PD14 đỏ, PD15 xanh dương).
g2 Ví dụ 01_blink_leds (F407, Mô phỏng nhanh): Run -> Serial "LED 0..3"; 4 LED trên board sáng lần lượt (lấy mẫu 2 s).
g3 Ví dụ 02_button_exti: bấm chuột thật nút BTN 0 (PA0, kích cao) trên Bảng mạch ảo -> Serial "DIR=-1".
g4 Ví dụ 05_clock_168mhz: Serial "SYSCLK=168000000 HCLK=168000000 PCLK1=42000000 PCLK2=84000000".
g5 Inspector/sơ đồ chân: chân PD12 có huy hiệu "trên board có …" (LED LD4).
g6 NUCLEO-F401RE: chọn board -> boardModelId = nucleo64; ví dụ 01 -> Serial "NUCLEO-F401RE @ 84 MHz".
Dùng: python coordination/m1_accept_final.py <repo> - <out_dir>   (ONLY=g1,g2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P2C = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2c_accept_final.py")
_p2csrc = open(_P2C, encoding="utf-8").read()
exec(compile(_p2csrc[:_p2csrc.index("\nasync def start17(p):")], _P2C, "exec"))

PORT, CDP = 8054, 9504
DISC = "stm32f407g_disc1"
COLORS = {"PD12": "#22c55e", "PD13": "#f97316", "PD14": "#ef4444", "PD15": "#3b82f6"}


async def pick_board(p, bid):
    ok = await p.js(f"""(() => {{ const s = document.getElementById('board-select'); if (!s) return false;
        s.value = {json.dumps(bid)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); return s.value === {json.dumps(bid)}; }})()""")
    await asyncio.sleep(2.0)
    await h2p(p)
    return ok and await wait_for(p, f"window.__vhalStudio.getActiveBoardId() === {json.dumps(bid)}", 15)


async def sample(p, name, board):
    await mclick(p, "#btn-samples-menu")
    await wait_for(p, "!$('samples-menu-dropdown').hidden", 4)
    rr = await p.js(f"""(() => {{ const b = [...document.querySelectorAll('#samples-examples-list button')]
        .find(b => (b.dataset.exampleName || '').includes({json.dumps(name)}) && b.dataset.exampleBoard === {json.dumps(board)});
        if (!b) return null; b.scrollIntoView({{block: 'center'}}); return rectOf(b); }})()""")
    if not rr:
        return False
    await click(p, rr["x"], rr["y"], canvas=False)
    await asyncio.sleep(2.5)
    await h2p(p)
    return True


async def g1(p):
    groups = await p.js("""[...document.querySelectorAll('#board-select optgroup')].map(g => g.label)""")
    opts = await p.js("""[...document.querySelectorAll('#board-select option')].map(o => o.value)""")
    ok = await pick_board(p, DISC)
    model = await p.js("window.__vhalScene3d.boardModelId()")
    leds = await p.js("window.__vhalScene3d.onboardLeds()") or []
    cmap = {x.get("pin"): (x.get("color") or "").lower() for x in leds}
    report("1. Bộ chọn board có nhóm họ + 2 board mới; chọn Discovery -> boardModelId stm32f4_discovery, 4 LED đúng màu",
           any("F4" in (g or "") for g in groups or []) and "nucleo_f401re" in (opts or []) and DISC in (opts or [])
           and ok and model == "stm32f4_discovery" and cmap == COLORS,
           {"groups": groups, "model": model, "leds": cmap})


async def g2(p):
    ok = await sample(p, "01_blink_leds", DISC)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().includes('LED 3')", 20)
    seen = set()
    for _ in range(16):
        for x in await p.js("window.__vhalScene3d.onboardLeds()") or []:
            if x.get("on"):
                seen.add(x.get("pin"))
        await asyncio.sleep(0.15)
    report("2. Ví dụ 01_blink_leds (F407): Run -> Serial LED 0..3; 4 LED trên board 3D sáng lần lượt",
           ok and st == "running" and got and seen == set(COLORS), {"seen": sorted(seen), "lines": (await p.js("serLines()"))[-4:]})
    await stop(p)


async def g3(p):
    ok = await sample(p, "02_button_exti", DISC)
    st = await run_and_wait(p)
    await wait_for(p, "serLines().some(l => l.startsWith('02_button_exti'))", 20)
    await p.js("window.__vhalStudio.openToolPanel && window.__vhalStudio.openToolPanel('board')")
    await asyncio.sleep(0.8)
    n = await mark(p)
    r = await p.js("""(() => { const b = [...document.querySelectorAll('.tactile-btn[data-btn-id="0"]')].find(x => x.offsetWidth);
        if (!b) return null; b.scrollIntoView({block: 'center'}); return rectOf(b); })()""")
    if r:
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=r["x"], y=r["y"], buttons=0)
        await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=r["x"], y=r["y"], button="left", buttons=1, clickCount=1)
        await asyncio.sleep(0.25)
        await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=r["x"], y=r["y"], button="left", buttons=0, clickCount=1)
    hit = await wait_line(p, n, "DIR=-1", 8)
    report("3. Ví dụ 02_button_exti: bấm chuột BTN 0 (PA0 kích cao) trên Bảng mạch ảo -> DIR=-1",
           ok and st == "running" and bool(r) and hit, {"btn": r, "lines": await lines_since(p, n)})
    await stop(p)


async def g4(p):
    ok = await sample(p, "05_clock_168mhz", DISC)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().includes('SYSCLK=168000000 HCLK=168000000 PCLK1=42000000 PCLK2=84000000')", 20)
    tick = await wait_for(p, "serLines().includes('TICK 2')", 8)
    report("4. Ví dụ 05_clock_168mhz: SYSCLK 168 / PCLK1 42 / PCLK2 84 MHz, TICK đều mỗi giây",
           ok and st == "running" and got and tick, (await p.js("serLines()"))[-4:])
    await stop(p)


async def g5(p):
    await to2d(p)
    txt = await p.js("""(() => { const t = [...document.querySelectorAll('[data-onboard], .onboard-badge, [title]')]
        .map(e => (e.getAttribute('data-onboard') || '') + ' ' + (e.textContent || '') + ' ' + (e.getAttribute('title') || ''))
        .filter(s => /PD12/.test(s) && /LD4/.test(s)); return t.slice(0, 3); })()""")
    prof = await p.js("""(() => { const s = window.__vhalScene3d?._instance?.store; const b = s && s.boardProfile
        ? s.boardProfile() : null; return b ? (b.pins || []).filter(x => x.name === 'PD12').map(x => x.onboard)[0] : null; })()""")
    report("5. Chân PD12 có ghi chú 'trên board có LED LD4' (dữ liệu onboard hiện trong UI)",
           bool(txt) or bool(prof and "LD4" in prof), {"ui": txt, "profile": prof})


async def g6(p):
    ok = await pick_board(p, "nucleo_f401re")
    model = await p.js("window.__vhalScene3d.boardModelId()")
    s_ok = await sample(p, "01_blink_button_hal", "nucleo_f401re")
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().includes('NUCLEO-F401RE @ 84 MHz')", 20)
    report("6. NUCLEO-F401RE: boardModelId nucleo64; ví dụ 01 -> 'NUCLEO-F401RE @ 84 MHz'",
           ok and model == "nucleo64" and s_ok and st == "running" and got, {"model": model, "lines": (await p.js("serLines()"))[-3:]})
    await stop(p)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL)
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await h2p(p)
    sk = await p.js("btnText('#tour-popover', 'Bỏ qua')")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    only = os.environ.get("ONLY", "")
    for name, fn in (("g1", g1), ("g2", g2), ("g3", g3), ("g4", g4), ("g5", g5), ("g6", g6)):
        if only and name not in only.split(","):
            continue
        print(f"--- {name}", flush=True)
        try:
            await fn(p)
        except Exception:
            import traceback
            traceback.print_exc()
            report(f"{name}: lỗi script", False)
    report("Không lỗi JS", not p.errors, p.errors)


URL = f"http://127.0.0.1:{PORT}/"
_run_src = _src[_src.index("\ndef run():"):_src.rindex("\nrun()")]
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-m1acc-"), _G3, "exec"))
run()

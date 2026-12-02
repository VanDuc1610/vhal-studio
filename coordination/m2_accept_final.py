"""Nghiệm thu M2 (PROJECT_SPEC 37.6) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_m1_boards.py.
g1 Bộ chọn board có ESP32-S3 / ESP32-C3 (Arduino + IDF); chọn esp32s3_arduino -> boardModelId esp32s3_devkitc,
   onboardLeds có LED RGB kind ws2812 ở GPIO48.
g2 Ví dụ 01_blink_rgb (S3 Arduino, Mô phỏng nhanh): Run -> Serial RGB=..., LED RGB onboard đổi đỏ/xanh lá/xanh dương.
g3 Ví dụ 02_button_adc (C3 Arduino): bấm chuột BTN 0 (BOOT GPIO9) trên Bảng mạch ảo -> "LED0 ON".
g4 Ví dụ 01_blink_rgb (C3 IDF): LED RGB onboard GPIO8 đổi màu.
Dùng: python coordination/m2_accept_final.py <repo> - <out_dir>   (ONLY=g1,g2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P2C = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2c_accept_final.py")
_p2csrc = open(_P2C, encoding="utf-8").read()
exec(compile(_p2csrc[:_p2csrc.index("\nasync def start17(p):")], _P2C, "exec"))

PORT, CDP = 8056, 9506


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


async def rgb_seen(p, pin, n=16):
    seen = set()
    for _ in range(n):
        for x in await p.js("window.__vhalScene3d.onboardLeds()") or []:
            if x.get("kind") == "ws2812" and x.get("pin") == pin and x.get("on"):
                seen.add((x.get("color") or "").lower())
        await asyncio.sleep(0.15)
    return seen


async def g1(p):
    opts = await p.js("""[...document.querySelectorAll('#board-select option')].map(o => o.value)""")
    ok = await pick_board(p, "esp32s3_arduino")
    model = await p.js("window.__vhalScene3d.boardModelId()")
    leds = await p.js("window.__vhalScene3d.onboardLeds()") or []
    rgb = [x for x in leds if x.get("kind") == "ws2812"]
    report("1. Bộ chọn có 4 board S3/C3; chọn S3 Arduino -> boardModelId esp32s3_devkitc, LED RGB ws2812 GPIO48",
           all(b in (opts or []) for b in ("esp32s3_arduino", "esp32s3_idf", "esp32c3_arduino", "esp32c3_idf"))
           and ok and model == "esp32s3_devkitc" and len(rgb) == 1 and rgb[0].get("pin") == "GPIO48",
           {"model": model, "rgb": rgb})


async def g2(p):
    ok = await sample(p, "01_blink_rgb", "esp32s3_arduino")
    st = await run_and_wait(p, 120)
    got = await wait_for(p, "serLines().includes('RGB=0,0,64')", 25)
    seen = await rgb_seen(p, "GPIO48")
    report("2. Ví dụ 01_blink_rgb (S3 Arduino): Serial RGB=..., LED RGB onboard sáng đỏ / xanh lá / xanh dương",
           ok and st == "running" and got and {"#400000", "#004000", "#000040"} <= seen, {"seen": sorted(seen)})
    await stop(p)


async def g3(p):
    ok = await sample(p, "02_button_adc", "esp32c3_arduino")
    st = await run_and_wait(p, 120)
    await wait_for(p, "serLines().some(l => l.startsWith('ADC='))", 25)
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
    hit = await wait_line(p, n, "LED0 ON", 8)
    report("3. Ví dụ 02_button_adc (C3 Arduino): bấm chuột BTN 0 (BOOT GPIO9) trên Bảng mạch ảo -> LED0 ON",
           ok and st == "running" and bool(r) and hit, {"btn": r, "lines": await lines_since(p, n)})
    await stop(p)


async def g4(p):
    ok = await sample(p, "01_blink_rgb", "esp32c3_idf")
    st = await run_and_wait(p, 120)
    got = await wait_for(p, "serLines().includes('RGB=0,0,64')", 25)
    seen = await rgb_seen(p, "GPIO8")
    report("4. Ví dụ 01_blink_rgb (C3 IDF): LED RGB onboard GPIO8 đổi màu",
           ok and st == "running" and got and {"#400000", "#004000", "#000040"} <= seen, {"seen": sorted(seen)})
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
    for name, fn in (("g1", g1), ("g2", g2), ("g3", g3), ("g4", g4)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-m2acc-"), _G3, "exec"))
run()

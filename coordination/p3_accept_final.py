"""Nghiệm thu P3 (PROJECT_SPEC 35.7) bằng chuột/phím thật của CDP ở 1366×768, độc lập với
web-ui/tests/test_p3_onewire_neopixel.py.
e1 Ví dụ 18_p3_onewire_neopixel (F446, Mô phỏng nhanh): Run -> ROM0/ROM1 + "T0=25.00 T1=25.00 LED=2"; widget DS18B20
   có đúng 2 hàng (nhãn ROM 28-000000000001/2); thanh nhiệt độ cảm biến 1 (phím End = 125 °C) -> T1=125.00,
   sensorValues('ds').temps[1] = 125000.
e2 Thanh cảm biến 0 (End) -> T0=125.00 LED=8; ws2812Pixels('strip') = 5 xanh lá + 3 đỏ; ô 2D .ws2812-pixel[7] đỏ.
e3 Stop -> Run: nhiệt độ giữ từ cache bridge (T0=125.00 T1=125.00 ngay lần đo đầu).
e4 Inspector: số cảm biến 2 -> 3 -> vhal.json onewire.sensors = 3, widget 3 hàng; Ctrl+Z -> 2. Số LED 8 -> 16 ->
   ws2812.count = 16, 16 ô 2D; Ctrl+Z -> 8.
e5 Xuất zip -> tải lại -> mở zip: vhal.json (onewire {pin, sensors, pullup}, ws2812 {pin, count}) giữ nguyên; mở ví dụ 17
   (không có DS18B20/WS2812) -> vhal.json không có khóa onewire / ws2812.
e6 Ví dụ 18 trên ESP32 Arduino (Mô phỏng nhanh): thanh cảm biến 0 (Home = -55 °C) -> T0=-55.00 LED=0, dải tắt hết.
Dùng: python coordination/p3_accept_final.py <repo> - <out_dir>   (ONLY=e1,e2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P2C = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2c_accept_final.py")
_p2csrc = open(_P2C, encoding="utf-8").read()
exec(compile(_p2csrc[:_p2csrc.index("\nasync def start17(p):")], _P2C, "exec"))

PORT, CDP = 8052, 9502
EX = "18_p3_onewire_neopixel"
PX8 = ["00ff00"] * 5 + ["ff0000"] * 3


def vhal_js():
    return "JSON.parse(S().files.get('vhal.json')).wiring"


async def start18(p):
    ok = await open_sample(p, EX)
    await h2p(p)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().some(l => l.startsWith('T0='))", 30)
    return ok and st == "running" and got


async def temp_key(p, sid, k):
    """Chọn DS18B20, click thanh nhiệt độ cảm biến `sid` rồi nhấn phím `k` (End = 125 °C, Home = -55 °C)."""
    await to2d(p)
    await p.js("sel_inst('ds')")
    sel = f'input[data-env-field="temp"][data-sensor-id="{sid}"]'
    await wait_for(p, f"!!visEl('{sel}')", 6)
    r = await p.js(f"(() => {{ const e = visEl('{sel}'); if (!e) return null; e.scrollIntoView({{block: 'center'}}); "
                   f"return rectOf(e); }})()")
    if not r:
        return False
    await click(p, r["x"], r["y"], canvas=False)
    await key(p, k, wait=0.6)
    return True


async def e1(p):
    started = await start18(p)
    lines = await p.js("serLines()")
    rows = await p.js("""(() => { const e = [...document.querySelectorAll('[data-rom]')].filter(x => x.offsetWidth || x.offsetHeight);
        return [...new Set(e.map(x => x.dataset.rom))]; })()""")
    await p.js("sel_inst('ds')")
    await asyncio.sleep(0.6)
    rows = await p.js("""[...new Set([...document.querySelectorAll('[data-rom]')].filter(x => x.offsetWidth || x.offsetHeight)
        .map(x => x.dataset.rom))]""")
    n_sl = await p.js("""[...document.querySelectorAll('input[data-env-field="temp"][data-sensor-id]')]
        .filter(x => x.offsetWidth && x.offsetHeight).length""")
    n = await mark(p)
    moved = await temp_key(p, 1, "End")
    hit = await wait_line(p, n, "T1=125.00", 8)
    sv = await p.js("window.__vhalScene3d.sensorValues('ds')")
    report("1. Ví dụ 18 (F446): Run -> ROM0/ROM1 + T0=25.00 T1=25.00 LED=2; 2 hàng ROM; thanh cảm biến 1 (End) -> T1=125.00",
           started and "ROM0=2801000000000029" in lines and "ROM1=2802000000000070" in lines
           and "T0=25.00 T1=25.00 LED=2" in lines and rows == ["28-000000000001", "28-000000000002"] and n_sl == 2
           and moved and hit and bool(sv) and (sv.get("temps") or [None, None])[1] == 125000,
           {"lines": lines[-4:], "rows": rows, "sliders": n_sl, "sv": sv, "after": await lines_since(p, n)})


async def e2(p):
    n = await mark(p)
    moved = await temp_key(p, 0, "End")
    hit = await wait_line(p, n, "T0=125.00 T1=125.00 LED=8", 8)
    await asyncio.sleep(0.6)
    px = await p.js("window.__vhalScene3d.ws2812Pixels('strip')")
    await to2d(p)
    await asyncio.sleep(0.5)
    cell = await p.js("""(() => { const e = [...document.querySelectorAll('.ws2812-pixel[data-led-index="7"]')]
        .find(x => x.getBoundingClientRect().width > 0); return e ? (e.dataset.rgb || e.getAttribute('data-rgb')) : null; })()""")
    vis = await p.js("window.__vhalScene3d.partVisualState('strip')")
    report("2. Thanh cảm biến 0 (End) -> T0=125.00 LED=8; ws2812Pixels = 5 xanh lá + 3 đỏ; ô 2D LED 7 đỏ; litCount 8",
           moved and hit and px == PX8 and cell == "ff0000" and bool(vis) and vis.get("litCount") == 8,
           {"px": px, "cell": cell, "vis": vis, "lines": await lines_since(p, n)})


async def e3(p):
    await stop(p)
    n = await mark(p)
    st = await run_and_wait(p)
    hit = await wait_line(p, n, "T0=125.00 T1=125.00 LED=8", 25)
    first = [ln for ln in await lines_since(p, n) if ln.startswith("T0=")][:1]
    report("3. Stop -> Run: nhiệt độ giữ từ cache bridge (lần đo đầu đã là T0=125.00 T1=125.00)",
           st == "running" and hit and first == ["T0=125.00 T1=125.00 LED=8"], {"first": first})


async def set_prop(p, inst, field, val):
    await to2d(p)
    await p.js(f"sel_inst({json.dumps(inst)})")
    sel = f'input[data-inspector-prop="{field}"]'
    await wait_for(p, f"!!visEl('{sel}')", 6)
    r = await p.js(f"(() => {{ const e = visEl('{sel}'); if (!e) return null; e.scrollIntoView({{block: 'center'}}); "
                   f"return rectOf(e); }})()")
    if not r:
        return False
    await click(p, r["x"], r["y"], canvas=False)
    await p.js(f"visEl('{sel}').select()")           # chọn hết chữ cũ, gõ đè bằng bàn phím thật
    await p.cmd("Input.insertText", text=str(val))
    await key(p, "Enter", wait=0.8)
    return True


async def e4(p):
    await stop(p)
    ok1 = await set_prop(p, "ds", "sensors", 3)
    w = await p.js(vhal_js())
    await p.js("sel_inst('ds')")
    await asyncio.sleep(0.5)
    n_sl = await p.js("""[...document.querySelectorAll('input[data-env-field="temp"][data-sensor-id]')]
        .filter(x => x.offsetWidth && x.offsetHeight).length""")
    await p.js("document.activeElement && document.activeElement.blur()")
    await key(p, "z", ctrl=True, wait=0.8)
    back = await p.js(vhal_js() + ".onewire.sensors")
    report("4. Inspector: số cảm biến 2 -> 3 -> onewire.sensors = 3, 3 thanh nhiệt độ; Ctrl+Z -> 2",
           ok1 and (w.get("onewire") or {}).get("sensors") == 3 and n_sl == 3 and back == 2,
           {"onewire": w.get("onewire"), "sliders": n_sl, "back": back})
    ok2 = await set_prop(p, "strip", "count", 16)
    await asyncio.sleep(0.6)
    cnt = await p.js(vhal_js() + ".ws2812.count")
    await to2d(p)
    cells = await p.js("""new Set([...document.querySelectorAll('.wb2d-part .ws2812-pixel[data-led-index], svg .ws2812-pixel[data-led-index]')]
        .filter(x => x.getBoundingClientRect().width > 0)
        .map(x => x.dataset.ledIndex)).size""")
    await p.js("document.activeElement && document.activeElement.blur()")
    await key(p, "z", ctrl=True, wait=0.8)
    back = await p.js(vhal_js() + ".ws2812.count")
    report("4. Inspector: số LED 8 -> 16 -> ws2812.count = 16, 16 ô LED 2D; Ctrl+Z -> 8",
           ok2 and cnt == 16 and cells == 16 and back == 8, {"count": cnt, "cells": cells, "back": back})


async def e5(p):
    await stop(p)
    want = await p.js("Object.fromEntries([...S().files.entries()])")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "p3_roundtrip.zip")
    open(zpath, "wb").write(bytes(b))
    await p.cmd("Page.reload")
    await asyncio.sleep(4)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await h2p(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "S().scene.instances.some(i => i.type === 'ds18b20')", 20)
    await asyncio.sleep(1.5)
    got = await p.js("Object.fromEntries([...S().files.entries()])")
    diff = sorted(k for k in set(want) | set(got) if k != "scene.json" and want.get(k) != got.get(k))
    w = json.loads(got.get("vhal.json", "{}")).get("wiring", {})
    report("5. Xuất zip -> tải lại -> mở zip: file giống hệt; onewire {PC10, 2, pullup} + ws2812 {PB15, 8} giữ",
           not diff and w.get("onewire") == {"pin": "PC10", "sensors": 2, "pullup": True}
           and w.get("ws2812") == {"pin": "PB15", "count": 8}, {"diff": diff, "onewire": w.get("onewire"),
                                                                 "ws2812": w.get("ws2812")})
    ok17 = await open_sample(p, "17_p2c_expanders")
    await asyncio.sleep(1.0)
    raw = await p.js("S().files.get('vhal.json')")
    report("5. Mở ví dụ 17 (không có DS18B20/WS2812): vhal.json không có khóa onewire / ws2812",
           ok17 and bool(raw) and '"onewire"' not in raw and '"ws2812"' not in raw, (raw or "")[:300])


async def e6(p):
    await stop(p)
    await mclick(p, "#btn-samples-menu")
    await wait_for(p, "!$('samples-menu-dropdown').hidden", 4)
    rr = await p.js(f"""(() => {{ const b = [...document.querySelectorAll('#samples-examples-list button')]
        .find(b => (b.dataset.exampleName || '').includes('{EX}') && b.dataset.exampleBoard === 'esp32_arduino');
        if (!b) return null; b.scrollIntoView({{block: 'center'}}); return rectOf(b); }})()""")
    ok = False
    out = {"menu": bool(rr)}
    if rr:
        await click(p, rr["x"], rr["y"], canvas=False)
        await asyncio.sleep(2.5)
        await h2p(p)
        st = await run_and_wait(p, 120)
        ready = await wait_for(p, "serLines().some(l => l.startsWith('T0='))", 40)
        n = await mark(p)
        moved = await temp_key(p, 0, "Home")
        hit = await wait_line(p, n, "LED=0", 8)
        await asyncio.sleep(0.6)
        px = await p.js("window.__vhalScene3d.ws2812Pixels('strip')")
        board = await p.js("window.__vhalStudio.getActiveBoardId()")
        got = [ln for ln in await lines_since(p, n) if ln.startswith("T0=-55.00")]
        ok = st == "running" and ready and moved and hit and bool(got) and px == ["000000"] * 8 \
            and str(board).startswith("esp32")
        out.update(board=board, ready=ready, got=got[:1], px=px, lines=await lines_since(p, n))
    report("6. Ví dụ 18 ESP32 Arduino (Mô phỏng nhanh): thanh cảm biến 0 (Home) -> T0=-55.00 LED=0, dải tắt hết", ok, out)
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
    if only and "e1" not in only.split(","):
        await start18(p)
    for name, fn in (("e1", e1), ("e2", e2), ("e3", e3), ("e4", e4), ("e5", e5), ("e6", e6)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-p3acc-"), _G3, "exec"))
run()

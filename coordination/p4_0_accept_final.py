"""Nghiệm thu P4.0 (PROJECT_SPEC 42.9) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_p4_0_spi.py.
k1 Ví dụ 17_p4_spi_matrix_adc (F446, Mô phỏng nhanh): Run -> CH0=0; thanh CH0 (Home + 165 lần ArrowRight = 1650 mV)
   -> "CH0=512 (1.65V)"; matrixRows('matrix')[0] = f0f0f0f0f0f0f0f0; ô 2D hàng 0 cột 0..3 sáng, cột 4..7 tắt.
k2 Tab Bus: có bus spi-* trong bộ chọn; mục có to = max7219 và mcp3008, mode 0; bảng 7 cột; bộ lọc thiết bị hiện.
k3 Stop -> Run: kênh ADC giữ từ cache bridge (dòng CH0 đầu tiên đã là CH0=512).
k4 Inspector: count MAX7219 1 -> 4 bằng select -> vhal.json spi.max7219.count = 4, 4×64 ô 2D, matrixRows dài 4;
   Ctrl+Z -> 1.
k5 Xuất zip -> tải lại -> mở zip: vhal.json (spi {sck, miso, mosi, max7219, mcp3008}) giữ nguyên; mở ví dụ 18 P3
   (không có part SPI) -> vhal.json không có khóa spi.
k6 Ví dụ 17 trên ESP32 Arduino (Mô phỏng nhanh): nút nhanh Max của CH0 -> CH0=1023, ảnh ffffffffffffffff.
Dùng: python coordination/p4_0_accept_final.py <repo> - <out_dir>   (ONLY=k1,k2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p3_accept_final.py")
_p3src = open(_P3, encoding="utf-8").read()
exec(compile(_p3src[:_p3src.index("\nasync def start18(p):")], _P3, "exec"))

KEYS.update({"Home": 36, "End": 35, "ArrowRight": 39, "ArrowLeft": 37})
PORT, CDP = 8064, 9514
EX = "17_p4_spi_matrix_adc"
F0 = "f0f0f0f0f0f0f0f0"

HP4 = r"""
window.busItems = () => { const b = window.__vhalBus; if (!b) return []; return (b.buses() || []).flatMap(id => (b.items(id) || []).map(it => ({...it, bus: id}))); };
window.mrows = id => window.__vhalScene3d.matrixRows(id);
window.px2d = (m, r, c) => { const e = [...document.querySelectorAll(`.max7219-pixel[data-mod="${m}"][data-row="${r}"][data-col="${c}"]`)]
  .find(x => x.getBoundingClientRect().width > 0); return e ? e.dataset.on : null; };
'ok'
"""


async def h4(p):
    await h2p(p)
    await p.js(HP4)


async def open_bus_tab(p):
    if await p.js("$('dock-tab-bus').getAttribute('aria-selected') !== 'true' || $('bus-log-list').offsetParent === null"):
        await mclick(p, "#dock-tab-bus")
        await asyncio.sleep(0.6)


async def start17(p):
    ok = await open_sample(p, EX)
    await h4(p)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().some(l => l.startsWith('CH0='))", 30)
    return ok and st == "running" and got


async def adc_el(p, ch, extra="", tag="input[type=range]"):
    await to2d(p)
    await p.js("sel_inst('adc')")
    sel = f'{tag}[data-adc-ch="{ch}"]{extra}'
    await wait_for(p, f"!!visEl('{sel}')", 6)
    return await p.js(f"(() => {{ const e = visEl('{sel}'); if (!e) return null; e.scrollIntoView({{block: 'center'}}); "
                      f"return rectOf(e); }})()")


async def adc_set(p, ch, mv):
    """Click thanh trượt kênh `ch`, Home rồi ArrowRight mv/10 lần (bước 10 mV) bằng phím thật."""
    r = await adc_el(p, ch)
    if not r:
        return False
    mx = float(await p.js(f"visEl('input[type=range][data-adc-ch=\"{ch}\"]').max") or 0)
    th = 8                                     # nửa bề rộng nút kéo: vị trí click = l + th + (w - 2th) × mv/max
    x = r["l"] + th + (r["w"] - 2 * th) * (mv / mx if mx else 0)
    await click(p, x, r["y"], canvas=False)
    await asyncio.sleep(0.3)
    for _ in range(20):                         # tinh chỉnh vài bước 10 mV bằng phím thật
        v = int(float(await p.js(f"visEl('input[type=range][data-adc-ch=\"{ch}\"]').value")))
        if v == mv:
            break
        await key(p, "ArrowRight" if v < mv else "ArrowLeft", wait=0.12)
    await asyncio.sleep(0.6)
    return int(float(await p.js(f"visEl('input[type=range][data-adc-ch=\"{ch}\"]').value"))) == mv


async def k1(p):
    started = await start17(p)
    n = await mark(p)
    moved = await adc_set(p, 0, 1650)
    hit = await wait_line(p, n, "CH0=512 (1.65V)", 10)
    await asyncio.sleep(0.8)
    rows = await p.js("mrows('matrix')")
    await to2d(p)
    cells = await p.js("[0,1,2,3,4,5,6,7].map(c => px2d(0, 0, c))")
    report("1. Ví dụ 17 (F446): thanh CH0 = 1650 mV -> CH0=512 (1.65V); matrixRows = f0f0…; ô 2D hàng 0: 4 cột trái sáng",
           started and moved and hit and bool(rows) and rows[0] == F0
           and cells == ["1", "1", "1", "1", "0", "0", "0", "0"],
           {"started": started, "rows": rows, "cells": cells, "lines": await lines_since(p, n),
            "tx": await p.js("__rx.filter(m => m.__tx && m.type === 'mcp3008').slice(-3)"),
            "slider": await p.js("(() => { const e = visEl('input[data-adc-ch=\"0\"]'); return e ? [e.value, e.max, e.step] : null; })()"),
            "ser": (await p.js("serLines()"))[-4:]})


async def k2(p):
    await asyncio.sleep(1.5)
    items = await p.js("busItems().filter(i => String(i.bus).startsWith('spi-'))")
    devs = sorted({i.get("to") for i in items if i.get("to")})
    modes = sorted({i.get("mode") for i in items})
    await open_bus_tab(p)
    opt = await p.js("[...$('bus-select').options].map(o => o.value).filter(v => v.startsWith('spi-'))")
    if opt:
        await p.js(f"(() => {{ const s = $('bus-select'); s.focus(); s.value = {json.dumps(opt[0])}; "
                   f"s.dispatchEvent(new Event('change', {{bubbles: true}})); }})()")
        await asyncio.sleep(0.8)
    cols = await p.js("""(() => { const h = [...document.querySelectorAll('#bus-log-head > *, .bus-log-head > *, #bus-log-list .bus-log-row')]
        .find(x => x.offsetParent !== null); return h ? h.children.length : null; })()""")
    filt = await p.js("(() => { const e = $('bus-filter-device'); return !!(e && e.offsetParent !== null); })()")
    report("2. Tab Bus: bus spi-* có mục max7219 + mcp3008, mode 0; bảng 7 cột; bộ lọc thiết bị hiện",
           bool(opt) and devs == ["max7219", "mcp3008"] and modes == [0] and cols == 7 and filt,
           {"buses": opt, "devs": devs, "modes": modes, "cols": cols, "filter": filt, "n": len(items)})


async def k3(p):
    await stop(p)
    n = await mark(p)
    st = await run_and_wait(p)
    hit = await wait_line(p, n, "CH0=512 (1.65V)", 25)
    first = [ln for ln in await lines_since(p, n) if ln.startswith("CH0=")][:1]
    report("3. Stop -> Run: kênh ADC giữ từ cache bridge (lần đọc đầu đã là CH0=512)",
           st == "running" and hit and first == ["CH0=512 (1.65V)"], {"first": first})


async def k4(p):
    await stop(p)
    await to2d(p)
    await p.js("sel_inst('matrix')")
    sel = "select[data-max7219-count]"
    await wait_for(p, f"!!visEl('{sel}')", 6)
    r = await p.js(f"(() => {{ const e = visEl('{sel}'); if (!e) return null; e.scrollIntoView({{block: 'center'}}); return rectOf(e); }})()")
    ok = False
    if r:
        await click(p, r["x"], r["y"], canvas=False)
        await key(p, "Escape", wait=0.2)
        ok = await p.js(f"""(() => {{ const s = visEl('{sel}'); if (!s) return false; s.focus(); s.value = '4';
            s.dispatchEvent(new Event('change', {{bubbles: true}})); return s.value === '4'; }})()""")
    await asyncio.sleep(0.8)
    cnt = await p.js(vhal_js() + ".spi.max7219.count")
    cells = await p.js("""new Set([...document.querySelectorAll('.max7219-pixel')].filter(x => x.getBoundingClientRect().width > 0)
        .map(x => x.dataset.mod + ':' + x.dataset.row + ':' + x.dataset.col)).size""")
    rows = await p.js("mrows('matrix')")
    await p.js("document.activeElement && document.activeElement.blur()")
    await key(p, "z", ctrl=True, wait=0.8)
    back = await p.js(vhal_js() + ".spi.max7219.count")
    report("4. Inspector: count 1 -> 4 -> spi.max7219.count = 4, 256 ô 2D, matrixRows dài 4; Ctrl+Z -> 1",
           ok and cnt == 4 and cells == 256 and isinstance(rows, list) and len(rows) == 4 and back == 1,
           {"count": cnt, "cells": cells, "rows": rows, "back": back})


async def k5(p):
    await stop(p)
    want = await p.js("Object.fromEntries([...S().files.entries()])")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "p4_0_roundtrip.zip")
    open(zpath, "wb").write(bytes(b))
    await p.cmd("Page.reload")
    await asyncio.sleep(4)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await h4(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "S().scene.instances.some(i => i.type === 'max7219')", 20)
    await asyncio.sleep(1.5)
    got = await p.js("Object.fromEntries([...S().files.entries()])")
    diff = sorted(k for k in set(want) | set(got) if k != "scene.json" and want.get(k) != got.get(k))
    w = json.loads(got.get("vhal.json", "{}")).get("wiring", {})
    exp = {"sck": "PA5", "miso": "PA6", "mosi": "PA7", "max7219": {"cs": "PB6", "count": 1},
           "mcp3008": {"cs": "PB5", "vref_mv": 3300}}
    report("5. Xuất zip -> tải lại -> mở zip: file giống hệt; spi {PA5/PA6/PA7, max7219 PB6 ×1, mcp3008 PB5 3300} giữ",
           not diff and w.get("spi") == exp, {"diff": diff, "spi": w.get("spi")})
    ok18 = await open_sample(p, "18_p3_onewire_neopixel")
    await asyncio.sleep(1.0)
    raw = await p.js("S().files.get('vhal.json')")
    report("5. Mở ví dụ 18 P3 (không có part SPI): vhal.json không có khóa spi",
           ok18 and bool(raw) and '"spi"' not in raw, (raw or "")[:300])


async def k6(p):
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
        await h4(p)
        st = await run_and_wait(p, 120)
        ready = await wait_for(p, "serLines().some(l => l.startsWith('CH0='))", 40)
        n = await mark(p)
        r = await adc_el(p, 0, '[data-adc-quick="max"]', tag="button")
        if r:
            await click(p, r["x"], r["y"], canvas=False)
        hit = await wait_line(p, n, "CH0=1023", 10)
        await asyncio.sleep(0.8)
        rows = await p.js("mrows('matrix')")
        board = await p.js("window.__vhalStudio.getActiveBoardId()")
        ok = st == "running" and ready and bool(r) and hit and bool(rows) and rows[0] == "f" * 16 \
            and str(board).startswith("esp32")
        out.update(board=board, ready=ready, rows=rows, lines=await lines_since(p, n))
    report("6. Ví dụ 17 ESP32 Arduino (Mô phỏng nhanh): nút Max CH0 -> CH0=1023, ảnh ffffffffffffffff", ok, out)
    await stop(p)


async def k7(p):
    """Giữ phím ArrowRight ~2 s trên thanh CH1 (60 lần lặp phím, 33 ms) -> UI vẫn phản hồi, tin gửi đã giới hạn."""
    await h4(p)
    if await p.js("fw()") != "running":
        await run_and_wait(p, 120)
    r = await adc_el(p, 1)
    if r:
        await click(p, r["l"] + 8, r["y"], canvas=False)
        for _ in range(60):
            await key(p, "ArrowRight", wait=0.033)
    t_js = time.time()
    await p.js("1")
    lag = time.time() - t_js
    await asyncio.sleep(1.5)
    v = await p.js("visEl('input[type=range][data-adc-ch=\"1\"]').value")
    sv = await p.js("window.__vhalScene3d.sensorValues('adc')")
    report("7. Giữ ArrowRight 60 lần (33 ms) trên CH1: thanh = 600 mV, không bị input_state cũ kéo lùi, trang trả lời < 0,5 s",
           bool(r) and v is not None and int(float(v)) == 600 and lag < 0.5, {"value": v, "lag": round(lag, 2), "sv": sv})
    await stop(p)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL)
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await h4(p)
    sk = await p.js("btnText('#tour-popover', 'Bỏ qua')")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    only = os.environ.get("ONLY", "")
    if only and "k1" not in only.split(","):
        await start17(p)
    for name, fn in (("k1", k1), ("k2", k2), ("k3", k3), ("k4", k4), ("k5", k5), ("k6", k6), ("k7", k7)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-p4acc-"), _G3, "exec"))
run()

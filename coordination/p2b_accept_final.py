"""Nghiệm thu P2b (PROJECT_SPEC 33) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_p2b_measure.py.
c1 Ví dụ 15_p2b_measure (F446, Mô phỏng nhanh): Run -> A0=0mV BUS=5000mV I=0.0mA P=0mW; chọn ADS1115, thanh A0 (End =
   5000 mV) -> A0=4095mV (PGA ±4,096 V bão hòa, như chip thật); chọn INA219, thanh dòng (End = 3200 mA) -> I=3200.0mA,
   P=16000mW + QUA TAI -> BAT DEN.
c2 Stop -> Run: giá trị giữ (cache bridge).
c3 Đổi địa chỉ ADS1115 sang 0x48 trong bảng Thuộc tính (code gọi 0x49) -> NACK; đổi lại 0x49 -> chạy đúng.
c4 Xuất zip -> tải lại -> mở zip: địa chỉ + type giữ, file không chứa giá trị đo.
c5 Kiểm điện (ESP32 ví dụ 15, hai module 5V): cả ADS1115 và INA219 cảnh báo kéo lên I2C 5V.
c6 Ví dụ 15 trên ESP32 Arduino (Mô phỏng nhanh) chạy đúng.
Dùng: python coordination/p2b_accept_final.py <repo> - <out_dir>   (ONLY=c1,c2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P2A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2a_accept_final.py")
_p2asrc = open(_P2A, encoding="utf-8").read()
exec(compile(_p2asrc[:_p2asrc.index("\nasync def b1(p):")], _P2A, "exec"))

PORT, CDP = 8048, 9498
BASE = "A0=0mV BUS=5000mV I=0.0mA P=0mW"


async def start15(p):
    ok = await open_sample(p, "15_p2b_measure")
    await h2p(p)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().some(l => l.startsWith('A0='))", 25)
    return ok and st == "running" and got


async def c1(p):
    started = await start15(p)
    base = await wait_for(p, f"serLines().includes({json.dumps(BASE)})", 10)
    report("1. Ví dụ 15 (F446) Run -> " + BASE, started and base, await p.js("serLines().slice(0, 4)"))
    await to2d(p)
    await p.js("sel_inst('ads')")
    await wait_for(p, "!!visEl('input[data-env-field=\"a0\"]')", 6)
    n = await mark(p)
    ok = await slider_end(p, "a0")
    sat = await wait_for(p, f"serLines().slice({n}).some(l => l.startsWith('A0=4095mV'))", 8)
    report("1. Bảng Thuộc tính ADS1115: thanh A0 (End = 5000 mV) -> A0=4095mV (PGA ±4,096 V bão hòa)",
           ok and sat, await lines_since(p, n))
    await p.js("sel_inst('ina')")
    await wait_for(p, "!!visEl('input[data-env-field=\"current_ma\"]')", 6)
    n = await mark(p)
    ok = await slider_end(p, "current_ma")
    cur = await wait_for(p, f"serLines().slice({n}).some(l => l.includes('I=3200.0mA P=16000mW'))", 8)
    led = await wait_line(p, n, "QUA TAI > 500mA -> BAT DEN", 8)
    report("1. Bảng Thuộc tính INA219: thanh dòng (End = 3200 mA) -> I=3200.0mA P=16000mW, QUA TAI -> BAT DEN",
           ok and cur and led, await lines_since(p, n))


async def c2(p):
    if await p.js("fw()") != "running":
        await start15(p)
    await stop(p)
    n = await mark(p)
    st = await run_and_wait(p)
    got = await wait_for(p, f"serLines().slice({n}).some(l => l.startsWith('A0='))", 25)
    first = next((ln for ln in await lines_since(p, n) if ln.startswith("A0=")), None)
    report("2. Stop -> Run: giá trị đặt giữ nguyên (A0=4095mV ... I=3200.0mA) nhờ cache bridge",
           st == "running" and got and first and first.startswith("A0=4095mV") and "I=3200.0mA" in first, first)


async def set_addr(p, inst, val):
    await stop(p)
    await to2d(p)
    await p.js(f"sel_inst({json.dumps(inst)})")
    await wait_for(p, "!!visEl('select[data-i2c-addr]')", 6)
    r = await p.js(f"""(() => {{ const s = visEl('select[data-i2c-addr]'); if (!s) return false;
        s.value = String({val}); s.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()""")
    await asyncio.sleep(0.8)
    return r


async def c3(p):
    ok = await set_addr(p, "ads", 72)
    w = await p.js("JSON.parse(S().files.get('vhal.json')).wiring.i2c.ads1115")
    n = await mark(p)
    st = await run_and_wait(p)
    nack = await wait_for(p, f"serLines().slice({n}).some(l => l.includes('ADS1115: khong tra loi (NACK) o 0x49'))", 20)
    ok2 = await set_addr(p, "ads", 73)
    n2 = await mark(p)
    st2 = await run_and_wait(p)
    good = await wait_for(p, f"serLines().slice({n2}).some(l => l.startsWith('A0=') && !l.startsWith('A0=0mV'))", 20)
    report("3. Đổi địa chỉ ADS1115 sang 0x48 (code gọi 0x49) -> NACK; đổi lại 0x49 -> đọc lại được A0",
           ok and w == 72 and st == "running" and nack and ok2 and st2 == "running" and good,
           {"select": [ok, ok2], "vhal": w, "nack": nack, "good": good})
    await stop(p)


async def c4(p):
    await stop(p)
    want = await p.js("""(() => { const s = S(); return {files: Object.fromEntries([...s.files.entries()]),
        types: s.scene.instances.map(i => i.id + ':' + i.type + ':' + i.slot).sort()}; })()""")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "p2b_roundtrip.zip")
    open(zpath, "wb").write(bytes(b))
    with zipfile.ZipFile(zpath) as z:
        blob = " ".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".json"))
    await p.cmd("Page.reload")
    await asyncio.sleep(4)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await h2p(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "S().scene.instances.some(i => i.type === 'ads1115')", 20)
    await asyncio.sleep(1.5)
    got = await p.js("""(() => { const s = S(); return {files: Object.fromEntries([...s.files.entries()]),
        types: s.scene.instances.map(i => i.id + ':' + i.type + ':' + i.slot).sort()}; })()""")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json"
                  and want["files"].get(k) != got["files"].get(k))
    i2c = json.loads(got["files"].get("vhal.json", "{}")).get("wiring", {}).get("i2c", {})
    report("4. Xuất zip -> tải lại -> mở zip: địa chỉ 73/64 + type + file giống hệt; không lưu giá trị đo",
           not diff and got["types"] == want["types"] and i2c.get("ads1115") == 73 and i2c.get("ina219") == 64
           and "3200" not in blob and '"a0"' not in blob, {"diff": diff, "i2c": i2c})


async def c5(p):
    r = await p.js("""(async () => {
        const ex = await (await fetch('/api/examples')).json();
        const e = ex.find(x => x.board === 'esp32_arduino' && String(x.name || '').includes('15_p2b_measure'));
        if (!e) return {err: 'no example'};
        const files = Array.isArray(e.files) ? Object.fromEntries(e.files.map(f => [f.path, f.content])) : e.files;
        const sc = JSON.parse(files['scene.json']);
        sc.wires.forEach(w => { if (w.role === 'vcc' && (w.inst === 'ads' || w.inst === 'ina')) w.to = '5V'; });
        const res = await fetch('/api/project/feasibility', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({files: Object.assign({}, files, {'scene.json': JSON.stringify(sc)})})});
        const j = await res.json();
        const items = (j.items || (j.electrical || {}).items || []);
        return {status: res.status, items: items.filter(i => i.code === 'i2c_pullup_5v').map(i => [i.slot, i.level])};
    })()""")
    slots = {s for s, lv in ((r or {}).get("items") or []) if lv == "warning"}
    report("5. Kiểm điện (ESP32 ví dụ 15, hai module 5V): ADS1115 và INA219 đều cảnh báo kéo lên I2C 5V",
           {"i2c.ads1115", "i2c.ina219"} <= slots, r)


async def c6(p):
    await stop(p)
    await mclick(p, "#btn-samples-menu")
    await wait_for(p, "!$('samples-menu-dropdown').hidden", 4)
    rr = await p.js("""(() => { const b = [...document.querySelectorAll('#samples-examples-list button')]
        .find(b => (b.dataset.exampleName || '').includes('15_p2b_measure') && b.dataset.exampleBoard === 'esp32_arduino');
        if (!b) return null; b.scrollIntoView({block: 'center'}); return rectOf(b); })()""")
    started = False
    if rr:
        await click(p, rr["x"], rr["y"], canvas=False)
        await asyncio.sleep(2.5)
        await h2p(p)
        n = await mark(p)
        st = await run_and_wait(p, 120)
        started = st == "running" and await wait_for(p, f"serLines().slice({n}).includes({json.dumps(BASE)})", 40)
    board = await p.js("window.__vhalStudio.getActiveBoardId()")
    report("6. Ví dụ 15 ESP32 Arduino (Mô phỏng nhanh): " + BASE, bool(rr) and started and str(board).startswith("esp32"),
           {"menu": bool(rr), "board": board})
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
    for name, fn in (("c1", c1), ("c2", c2), ("c3", c3), ("c4", c4), ("c5", c5), ("c6", c6)):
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


URL = f"http://127.0.0.1:{PORT}/"
_run_src = _src[_src.index("\ndef run():"):_src.rindex("\nrun()")]
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-p2bacc-"), _G3, "exec"))
run()

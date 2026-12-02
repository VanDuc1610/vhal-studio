"""Nghiệm thu P2a (PROJECT_SPEC 32.8) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_p2a_sensors.py.
b1 Ví dụ 14_p2a_env_light (F446, Mô phỏng nhanh): Run -> BME280 OK + T=25.00C ... L=100lx; chọn BME280, thanh nhiệt độ
   (phím End = 85 °C) -> T=85.00C + NONG > 35C -> COI; chọn BH1750, nút "Tối 5" -> L=5lx + TROI TOI -> BAT DEN.
b2 Stop -> Run: giá trị giữ (T=85.00C, L=5lx) từ cache bridge.
b3 Đổi địa chỉ BME280 sang 0x77 trong bảng Thuộc tính (code vẫn gọi 0x76) -> Run -> NACK; đổi lại 0x76 -> chạy đúng.
b4 Xuất zip -> tải lại -> mở zip: địa chỉ + type giữ nguyên, file không chứa giá trị đo.
b5 Kiểm điện (ESP32 ví dụ 14, cả hai module 5V): BH1750 cảnh báo kéo lên I2C 5V, BME280 thì không.
b6 Chạy ví dụ 14 trên ESP32 Arduino (Mô phỏng nhanh): BME280 OK, đọc đúng 25.00C / 1013.25hPa.
Dùng: python coordination/p2a_accept_final.py <repo> - <out_dir>   (ONLY=b1,b2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P1 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p1_accept_final.py")
_p1src = open(_P1, encoding="utf-8").read()
exec(compile(_p1src[:_p1src.index("\n# ---------------------------------------------------------------- a1")], _P1, "exec"))

PORT, CDP = 8046, 9496

HP2 = r"""
window.visEl = sel => [...document.querySelectorAll(sel)].find(e => e.offsetWidth && e.offsetHeight) || null;
window.sel_inst = id => { const s = window.__vhalScene3d._instance.store; s.selectInstance(id);
  window.__vhalStudio.openRightDrawer && window.__vhalStudio.openRightDrawer('inspector'); return true; };
'ok'
"""


async def h2p(p):
    await helpers(p)
    await p.js(HP2)


async def start14(p, board_hint="nucleo_f446re"):
    ok = await open_sample(p, "14_p2a_env_light")
    await h2p(p)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().some(l => l.startsWith('T='))", 25)
    return ok and st == "running" and got


async def slider_end(p, field):
    r = await p.js(f"rectOf(visEl('input[data-env-field=\"{field}\"]'))")
    if not r:
        return False
    await click(p, r["x"], r["y"], canvas=False)
    await key(p, "End", wait=0.6)
    return True


async def b1(p):
    started = await start14(p)
    base = await wait_for(p, "serLines().includes('T=25.00C H=50.0% P=1013.25hPa L=100lx')", 10)
    chip = await p.js("serLines().includes('BME280 OK (chip id 0x60)')")
    report("1. Ví dụ 14 (F446) Run -> BME280 OK (chip id 0x60), T=25.00C H=50.0% P=1013.25hPa L=100lx",
           started and base and chip, await p.js("serLines().slice(0, 6)"))
    await to2d(p)
    await p.js("sel_inst('bme')")
    await wait_for(p, "!!visEl('input[data-env-field=\"temp\"]')", 6)
    n = await mark(p)
    ok = await slider_end(p, "temp")
    hot = await wait_line(p, n, "T=85.00C", 8)
    coi = await wait_line(p, n, "NONG > 35C -> COI", 8)
    report("1. Bảng Thuộc tính BME280: thanh nhiệt độ (End = 85 °C) -> T=85.00C, NONG > 35C -> COI",
           ok and hot and coi, await lines_since(p, n))
    await p.js("sel_inst('bh')")
    await wait_for(p, "!!visEl('button[data-lux-preset=\"5\"]')", 6)
    n = await mark(p)
    await mclick(p, 'button[data-lux-preset="5"]')
    dark = await wait_for(p, f"serLines().slice({n}).some(l => l.endsWith('L=5lx'))", 8)
    led = await wait_line(p, n, "TROI TOI -> BAT DEN", 8)
    report("1. Bảng Thuộc tính BH1750: nút 'Tối 5' -> L=5lx, TROI TOI -> BAT DEN", dark and led, await lines_since(p, n))


async def b2(p):
    if await p.js("fw()") != "running":
        await start14(p)
    await stop(p)
    n = await mark(p)
    st = await run_and_wait(p)
    got = await wait_for(p, f"serLines().slice({n}).some(l => l.startsWith('T='))", 25)
    first = next((ln for ln in await lines_since(p, n) if ln.startswith("T=")), None)
    report("2. Stop -> Run: giá trị đặt giữ nguyên (T=85.00C ... L=5lx) nhờ cache bridge",
           st == "running" and got and first and first.startswith("T=85.00C") and first.endswith("L=5lx"), first)


async def set_addr(p, inst, val):
    await stop(p)
    await to2d(p)
    await p.js(f"sel_inst({json.dumps(inst)})")
    await wait_for(p, f"!!visEl('select[data-i2c-addr]')", 6)
    r = await p.js(f"""(() => {{ const s = visEl('select[data-i2c-addr]'); if (!s) return false;
        s.value = String({val}); s.dispatchEvent(new Event('change', {{bubbles: true}})); return true; }})()""")
    await asyncio.sleep(0.8)
    return r


async def b3(p):
    ok = await set_addr(p, "bme", 119)
    w = await p.js("JSON.parse(S().files.get('vhal.json')).wiring.i2c.bme280")
    n = await mark(p)
    st = await run_and_wait(p)
    nack = await wait_for(p, f"serLines().slice({n}).some(l => l.includes('BME280: khong tra loi (NACK) o 0x76'))", 20)
    ok2 = await set_addr(p, "bme", 118)
    n2 = await mark(p)
    st2 = await run_and_wait(p)
    good = await wait_for(p, f"serLines().slice({n2}).includes('BME280 OK (chip id 0x60)')", 20)
    report("3. Đổi địa chỉ BME280 sang 0x77 (select trong bảng Thuộc tính, code vẫn gọi 0x76) -> NACK; đổi lại 0x76 -> OK",
           ok and w == 119 and st == "running" and nack and ok2 and st2 == "running" and good,
           {"select": [ok, ok2], "vhal": w, "nack": nack, "good": good})
    await stop(p)


async def b4(p):
    await stop(p)
    want = await p.js("""(() => { const s = S(); return {files: Object.fromEntries([...s.files.entries()]),
        types: s.scene.instances.map(i => i.id + ':' + i.type + ':' + i.slot).sort()}; })()""")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "p2a_roundtrip.zip")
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
    await wait_for(p, "S().scene.instances.some(i => i.type === 'bme280')", 20)
    await asyncio.sleep(1.5)
    got = await p.js("""(() => { const s = S(); return {files: Object.fromEntries([...s.files.entries()]),
        types: s.scene.instances.map(i => i.id + ':' + i.type + ':' + i.slot).sort()}; })()""")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json"
                  and want["files"].get(k) != got["files"].get(k))
    i2c = json.loads(got["files"].get("vhal.json", "{}")).get("wiring", {}).get("i2c", {})
    report("4. Xuất zip -> tải lại -> mở zip: địa chỉ 118/35 + type + file giống hệt; không lưu giá trị đo (85000, lux 5)",
           not diff and got["types"] == want["types"] and i2c.get("bme280") == 118 and i2c.get("bh1750") == 35
           and "85000" not in blob and '"lux"' not in blob, {"diff": diff, "i2c": i2c})


async def b5(p):
    r = await p.js("""(async () => {
        const ex = await (await fetch('/api/examples')).json();
        const list = Array.isArray(ex) ? ex : (ex.examples || []);
        const e = list.find(x => x.board === 'esp32_arduino' && String(x.name || '').includes('14_p2a_env_light'));
        if (!e) return {err: 'no example'};
        const files = Array.isArray(e.files) ? Object.fromEntries(e.files.map(f => [f.path, f.content])) : e.files;
        const sc = JSON.parse(files['scene.json']);
        sc.wires.forEach(w => { if (w.role === 'vcc' && (w.inst === 'bme' || w.inst === 'bh')) w.to = '5V'; });
        const res = await fetch('/api/project/feasibility', {method: 'POST', headers: {'Content-Type': 'application/json'},
            body: JSON.stringify({files: Object.assign({}, files, {'scene.json': JSON.stringify(sc)})})});
        const j = await res.json();
        const items = (j.items || (j.electrical || {}).items || []);
        return {status: res.status, items: items.filter(i => i.code === 'i2c_pullup_5v').map(i => [i.slot, i.level])};
    })()""")
    its = (r or {}).get("items") or []
    report("5. Kiểm điện (ESP32 ví dụ 14, hai module 5V): BH1750 cảnh báo kéo lên I2C 5V, BME280 thì không",
           any(s == "i2c.bh1750" and lv == "warning" for s, lv in its) and not any(s == "i2c.bme280" for s, _ in its), r)


async def b6(p):
    await stop(p)
    await p.js("window.__vhalStudio.setActiveBoard ? 0 : 0")
    ok = await p.js("""(async () => {
        const ex = await (await fetch('/api/examples')).json();
        return ex.some(x => x.board === 'esp32_arduino' && String(x.name).includes('14_p2a_env_light'));
    })()""")
    r = await p.js("""(() => { const b = [...document.querySelectorAll('#samples-examples-list button')]
        .find(b => (b.dataset.exampleName || '').includes('14_p2a_env_light') && (b.dataset.exampleBoard || "") === "esp32_arduino");
        return b ? (b.dataset.exampleName + '|' + (b.dataset.board || '')) : null; })()""")
    started = False
    if r:
        await mclick(p, "#btn-samples-menu")
        await wait_for(p, "!$('samples-menu-dropdown').hidden", 4)
        rr = await p.js("""(() => { const b = [...document.querySelectorAll('#samples-examples-list button')]
            .find(b => (b.dataset.exampleName || '').includes('14_p2a_env_light') && (b.dataset.exampleBoard || "") === "esp32_arduino");
            b.scrollIntoView({block: 'center'}); return rectOf(b); })()""")
        await click(p, rr["x"], rr["y"], canvas=False)
        await asyncio.sleep(2.5)
        await h2p(p)
        n = await mark(p)
        st = await run_and_wait(p, 120)
        started = st == "running" and await wait_for(
            p, f"serLines().slice({n}).includes('T=25.00C H=50.0% P=1013.25hPa L=100lx')", 40)
    board = await p.js("window.__vhalStudio.getActiveBoardId()")
    report("6. Ví dụ 14 ESP32 Arduino (Mô phỏng nhanh): BME280 OK, T=25.00C H=50.0% P=1013.25hPa L=100lx",
           ok and started and str(board).startswith("esp32"), {"menu": r, "board": board})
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


URL = f"http://127.0.0.1:{PORT}/"
_run_src = _src[_src.index("\ndef run():"):_src.rindex("\nrun()")]
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-p2aacc-"), _G3, "exec"))
run()

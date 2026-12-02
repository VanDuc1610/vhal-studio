"""Nghiệm thu P2c (PROJECT_SPEC 34.8) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_p2c_expanders.py.
d1 Ví dụ 17_p2c_expanders (F446, Mô phỏng nhanh): Run -> MCP23017 OK + PCA9685 OK; 3D: giữ nút 0 -> BTN0=1 (qua ngắt
   INTA), LED 0 sáng; nhả -> BTN0=0, LED 0 tắt; hai servo trên PCA đổi góc theo nhịp 1 s (cần 3D quay thật).
d2 Inspector: chân LED có nhóm MCU + MCP23017 + PCA9685; nút chỉ MCU + MCP; servo chỉ MCU + PCA. Đổi LED 7 sang
   PCA0:2 bằng select -> vhal.json leds[7] = "PCA0:2"; Ctrl+Z -> về MCP0:GPB7.
d3 2D: click chốt PCA0:3 trên thẻ PCA9685 rồi click chân LED 7 -> leds[7] = "PCA0:3" (nối dây chiều chốt -> linh kiện).
d4 Xóa MCP23017 -> linh kiện con còn, kiểm đấu dây báo thiếu module; Ctrl+Z -> module + INTA trở lại, không còn lỗi.
d5 Xuất zip -> tải lại -> mở zip: vhal.json (mcp23017 {addr, inta}, pca9685, chân mở rộng) giữ nguyên.
d6 Ví dụ 17 trên ESP32 Arduino (Mô phỏng nhanh): nút 3 -> BTN3=1, LED 3 sáng.
Dùng: python coordination/p2c_accept_final.py <repo> - <out_dir>   (ONLY=d1,d2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_P2A = os.path.join(os.path.dirname(os.path.abspath(__file__)), "p2a_accept_final.py")
_p2asrc = open(_P2A, encoding="utf-8").read()
exec(compile(_p2asrc[:_p2asrc.index("\nasync def b1(p):")], _P2A, "exec"))

PORT, CDP = 8050, 9500
EX = "17_p2c_expanders"


async def start17(p):
    ok = await open_sample(p, EX)
    await h2p(p)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().includes('PCA9685 OK')", 25)
    return ok and st == "running" and got


def vhal_js():
    return "JSON.parse(S().files.get('vhal.json')).wiring"


async def inst_xy(p, inst):
    pt = await p.js(f"window.__vhalScene3d.screenPos({{inst: {json.dumps(inst)}}})")
    if pt and pt.get("visible"):
        return pt["x"], pt["y"]
    await mclick(p, "#btn-3d-fit")
    await asyncio.sleep(0.4)
    pt = await p.js(f"window.__vhalScene3d.screenPos({{inst: {json.dumps(inst)}}})")
    return (pt["x"], pt["y"]) if pt and pt.get("visible") else None


async def d1(p):
    started = await start17(p)
    await to3d(p)
    xy = await inst_xy(p, "btn0")
    n = await mark(p)
    led_on = None
    if xy:
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=xy[0], y=xy[1], buttons=0)
        await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=xy[0], y=xy[1], button="left", buttons=1, clickCount=1)
        pressed = await wait_line(p, n, "BTN0=1", 6)
        await asyncio.sleep(0.4)
        led_on = await p.js("window.__vhalScene3d.partVisualState('led0')")
        await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=xy[0], y=xy[1], button="left", buttons=0, clickCount=1)
    else:
        pressed = False
    released = await wait_line(p, n, "BTN0=0", 6)
    await asyncio.sleep(0.5)
    led_off = await p.js("window.__vhalScene3d.partVisualState('led0')")
    on = bool(led_on and led_on.get("active"))
    off = bool(led_off is not None and not led_off.get("active"))
    report("1. Ví dụ 17 (F446): Run -> MCP23017 OK + PCA9685 OK; 3D giữ nút 0 -> BTN0=1, LED 0 sáng; nhả -> BTN0=0, tắt",
           started and pressed and released and on and off, {"xy": xy, "on": led_on, "off": led_off,
                                                              "lines": await lines_since(p, n)})
    seen = []                                  # lấy mẫu 2,5 s: servo đổi chỗ mỗi 1 s
    for _ in range(10):
        seen.append((await p.js("window.__vhalScene3d.hornDeg('servo0')"), await p.js("window.__vhalScene3d.hornDeg('servo1')")))
        await asyncio.sleep(0.25)
    s0 = {round(a) for a, _ in seen if a is not None}
    opp = all(a is not None and b is not None and abs((a + b) - 180) < 3 for a, b in seen)
    report("1. Hai servo trên PCA9685 (CH0/CH1) đổi góc theo nhịp 1 s (45° <-> 135°); servo0 và servo1 luôn ngược nhau",
           {45, 135} <= s0 and opp, seen)


async def pin_select(p, inst, role="pin"):
    await to2d(p)
    await p.js(f"sel_inst({json.dumps(inst)})")
    await wait_for(p, f"!!visEl('select[data-inspector-pin=\"{role}\"]')", 6)
    return await p.js(f"""(() => {{ const s = visEl('select[data-inspector-pin="{role}"]'); if (!s) return null;
        return {{value: s.value, groups: [...s.querySelectorAll('optgroup')].map(g => g.label),
                 rect: rectOf(s)}}; }})()""")


async def d2(p):
    await stop(p)
    led = await pin_select(p, "led7")
    btn = await pin_select(p, "btn0")
    sv = await pin_select(p, "servo0")
    g = lambda x: [s for s in (x or {}).get("groups", [])]  # noqa: E731
    report("2. Inspector: LED có nhóm MCU + MCP23017 + PCA9685; nút chỉ MCU + MCP; servo chỉ MCU + PCA",
           any("MCP" in s for s in g(led)) and any("PCA" in s for s in g(led))
           and any("MCP" in s for s in g(btn)) and not any("PCA" in s for s in g(btn))
           and any("PCA" in s for s in g(sv)) and not any("MCP" in s for s in g(sv)),
           {"led": g(led), "btn": g(btn), "servo": g(sv)})
    led = await pin_select(p, "led7")
    # chọn bằng bàn phím thật: focus select rồi gõ đúng giá trị (option text) không ổn định -> đặt value + change
    ok = await p.js("""(() => { const s = visEl('select[data-inspector-pin="pin"]'); if (!s) return false;
        s.focus(); s.value = 'PCA0:2'; s.dispatchEvent(new Event('change', {bubbles: true})); return s.value === 'PCA0:2'; })()""")
    await asyncio.sleep(0.6)
    after = await p.js(vhal_js() + ".leds[7]")
    await p.js("document.activeElement && document.activeElement.blur()")
    await key(p, "z", ctrl=True, wait=0.8)
    back = await p.js(vhal_js() + ".leds[7]")
    report("2. Đổi LED 7 sang PCA0:2 trong Inspector -> vhal.json leds[7] = PCA0:2; Ctrl+Z -> MCP0:GPB7",
           ok and after == "PCA0:2" and back == "MCP0:GPB7", {"after": after, "back": back})


async def d3(p):
    await stop(p)
    await to2d(p)
    await p.js("window.__vhalScene3d._instance.store.selectInstance(null)")
    a = await p.js("""(() => { const e = document.querySelector('.wb2d-pin-hit[data-ext-pin="PCA0:3"]')
        || document.querySelector('.wb2d-inst-pin[data-ext-pin="PCA0:3"]'); if (!e) return null;
        e.scrollIntoView({block: 'center'}); return rectOf(e); })()""")
    if a:
        await click(p, a["x"], a["y"], canvas=False)
        await asyncio.sleep(0.4)
    b = await p.js("""(() => { const e = document.querySelector('.wb2d-pin-hit[data-inst-id="led7"][data-pin-role="pin"]')
        || document.querySelector('.wb2d-inst-pin[data-inst-id="led7"][data-pin-role="pin"]'); if (!e) return null;
        return rectOf(e); })()""")
    if b:
        await click(p, b["x"], b["y"], canvas=False)
        await asyncio.sleep(0.6)
    got = await p.js(vhal_js() + ".leds[7]")
    report("3. 2D: click chốt PCA0:3 trên thẻ PCA9685 rồi chân LED 7 -> leds[7] = PCA0:3",
           bool(a) and bool(b) and got == "PCA0:3", {"ext": a, "led": b, "leds7": got})
    await key(p, "z", ctrl=True, wait=0.8)


async def d4(p):
    await stop(p)
    n_before = await p.js("S().scene.instances.length")
    await p.js("window.__vhalStudio.closeRightDrawer && window.__vhalStudio.closeRightDrawer()")
    await to3d(p)
    xy = await inst_xy(p, "mcp")
    if xy:
        await click(p, xy[0], xy[1])
        await asyncio.sleep(0.4)
    await key(p, "Delete", wait=1.5)
    gone = await p.js("!S().scene.instances.some(i => i.id === 'mcp')")
    kids = await p.js("S().scene.instances.filter(i => /^(btn|led)/.test(i.id)).length")
    issues = await p.js("""(async () => { const r = await fetch('/api/wiring/check', {method: 'POST',
        headers: {'Content-Type': 'application/json'}, body: JSON.stringify({board: 'nucleo_f446re',
        wiring: JSON.parse(S().files.get('vhal.json')).wiring})}); const j = await r.json();
        return (j.issues || []).filter(i => i.level === 'error').map(i => i.message).slice(0, 3); })()""")
    await key(p, "z", ctrl=True, wait=1.2)
    back = await p.js("S().scene.instances.some(i => i.id === 'mcp')")
    w = await p.js(vhal_js())
    report("4. Xóa MCP23017: 16 linh kiện con còn, kiểm đấu dây báo thiếu module; Ctrl+Z -> module + INTA PA0 trở lại",
           gone and kids == 16 and any("MCP23017" in m for m in issues or []) and back
           and (w["i2c"].get("mcp23017") or {}).get("inta") == "PA0" and await p.js("S().scene.instances.length") == n_before,
           {"gone": gone, "kids": kids, "issues": issues, "back": back, "mcp": w["i2c"].get("mcp23017")})


async def d5(p):
    await stop(p)
    want = await p.js("Object.fromEntries([...S().files.entries()])")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "p2c_roundtrip.zip")
    open(zpath, "wb").write(bytes(b))
    await p.cmd("Page.reload")
    await asyncio.sleep(4)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await h2p(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "S().scene.instances.some(i => i.type === 'mcp23017')", 20)
    await asyncio.sleep(1.5)
    got = await p.js("Object.fromEntries([...S().files.entries()])")
    diff = sorted(k for k in set(want) | set(got) if k != "scene.json" and want.get(k) != got.get(k))
    w = json.loads(got.get("vhal.json", "{}")).get("wiring", {})
    report("5. Xuất zip -> tải lại -> mở zip: file giống hệt; mcp23017 {addr 32, inta PA0}, pca9685 64, chân mở rộng giữ",
           not diff and w.get("i2c", {}).get("mcp23017") == {"addr": 32, "inta": "PA0"} and w["i2c"].get("pca9685") == 64
           and w.get("leds", [None])[0] == "MCP0:GPB0" and w.get("servo") == ["PCA0:0", "PCA0:1"],
           {"diff": diff, "i2c": w.get("i2c"), "servo": w.get("servo")})


async def d6(p):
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
        ready = await wait_for(p, "serLines().includes('PCA9685 OK')", 40)
        await to3d(p)
        xy = await inst_xy(p, "btn3")
        n = await mark(p)
        if xy:
            await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=xy[0], y=xy[1], buttons=0)
            await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=xy[0], y=xy[1], button="left", buttons=1,
                        clickCount=1)
            hit = await wait_line(p, n, "BTN3=1", 8)
            await asyncio.sleep(0.4)
            lv = await p.js("window.__vhalScene3d.partVisualState('led3')")
            await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=xy[0], y=xy[1], button="left", buttons=0,
                        clickCount=1)
        else:
            hit, lv = False, None
        board = await p.js("window.__vhalStudio.getActiveBoardId()")
        ok = st == "running" and ready and hit and bool(lv and (lv.get("active") or lv.get("on"))) and str(board).startswith("esp32")
        out.update(board=board, ready=ready, hit=hit, led=lv, lines=await lines_since(p, n))
    report("6. Ví dụ 17 ESP32 Arduino (Mô phỏng nhanh): giữ nút 3 -> BTN3=1, LED 3 sáng", ok, out)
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
    if os.environ.get("ONLY") and "d1" not in os.environ["ONLY"].split(","):
        await start17(p)
        await stop(p)
    for name, fn in (("d1", d1), ("d2", d2), ("d3", d3), ("d4", d4), ("d5", d5), ("d6", d6)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-p2cacc-"), _G3, "exec"))
run()

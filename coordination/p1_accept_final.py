"""Nghiệm thu P1 (PROJECT_SPEC 31.8) bằng chuột/phím thật của CDP ở 1366×768, độc lập với web-ui/tests/test_p1_parts.py.
a1 Ví dụ 13_p1_inputs_mix (F446, Mô phỏng nhanh), 3D: kéo mũ cần joystick sang phải -> PAN 180; nhả -> về giữa;
   click ngắn mũ cần -> (SW); giữ cần gạt hành trình -> LIMIT -> MOTOR STOP, nhả -> MOTOR RUN; Hall 3 lần nam châm
   -> HALL 3; giữ ống SW-420 -> ALARM rung; click cảm biến nghiêng -> ALARM nghiêng + ống nghiêng 45°.
a2 2D + bảng Thuộc tính: thanh X (phím End) -> PAN 180; "Về giữa" -> PAN 90; nút SW (nhấn giữ) -> (SW).
a3 Stop -> Run: trục X giữ 4095 (cache bridge), SW về 0.
a4 Xuất zip -> tải lại -> mở zip: type 5 part + đấu dây giữ nguyên, file không chứa giá trị đầu vào.
a5 Kiểm điện: ESP32 ví dụ 13, joystick VCC 5V -> overvolt_pin ở VRx và VRy; quên pull-up hành trình -> no_pullup.
a6 Bài sai active_low ngược (sửa code bằng phím) -> hành trình hở mà motor dừng ngay từ đầu.
Dùng: python coordination/p1_accept_final.py <repo> - <out_dir>   (ONLY=a1,a2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_H2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "h2_accept_final.py")
_h2src = open(_H2, encoding="utf-8").read()
exec(compile(_h2src[:_h2src.index("\n# ---------------------------------------------------------------- c1")], _H2, "exec"))

PORT, CDP = 8044, 9494
KEYS.update({"End": 35, "Home": 36})
URL = f"http://127.0.0.1:{PORT}/"

HP1 = r"""
window.ser = () => (window.__rx || []).filter(m => m.type === 'uart_tx' && (m.node || 'main') === 'main').map(m => m.text).join('');
window.serLines = () => ser().replace(/\r/g, '').split('\n').map(s => s.trim()).filter(Boolean);
window.sentJoy = () => (window.__tx || []).filter(m => m.type === 'joystick');
window.sp = (inst, part) => window.__vhalScene3d.screenPos({inst, part});
'ok'
"""


async def helpers(p):
    await p.js(H)
    await p.js(H6)
    await p.js(HP1)


async def mark(p):
    """Số dòng Serial hiện có (để đọc phần mới sau một thao tác)."""
    return await p.js("serLines().length")


async def lines_since(p, n):
    return await p.js(f"serLines().slice({n})")


async def wait_line(p, n, text, t=8):
    return await wait_for(p, f"serLines().slice({n}).some(l => l.includes({json.dumps(text)}))", t)


async def to3d(p):
    await p.js("window.__vhalStudio.closeRightDrawer && window.__vhalStudio.closeRightDrawer()")
    if await p.js("window.__vhalScene3d.mode !== '3d'"):
        await mclick(p, '#wb-mode-toggle button[data-wb-mode="3d"]')
        await wait_for(p, "window.__vhalScene3d.ready && window.__vhalScene3d.mode === '3d'", 20)
    await mclick(p, "#btn-3d-fit")
    await asyncio.sleep(0.5)


async def to2d(p):
    if await p.js("window.__vhalScene3d.mode !== '2d'"):
        await mclick(p, '#wb-mode-toggle button[data-wb-mode="2d"]')
        await wait_for(p, "window.__vhalScene3d.mode === '2d'", 15)
    await asyncio.sleep(0.4)


async def part_xy(p, inst, part):
    pt = await p.js(f"sp({json.dumps(inst)}, {json.dumps(part)})")
    if pt and pt.get("visible"):
        return pt["x"], pt["y"]
    await mclick(p, "#btn-3d-fit")
    await asyncio.sleep(0.4)
    pt = await p.js(f"sp({json.dumps(inst)}, {json.dumps(part)})")
    return (pt["x"], pt["y"]) if pt and pt.get("visible") else None


async def hold_at(p, xy, secs, shift=False):
    mods = 8 if shift else 0
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=xy[0], y=xy[1], buttons=0)
    await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=xy[0], y=xy[1], button="left", buttons=1, clickCount=1,
                modifiers=mods)
    await asyncio.sleep(secs)
    await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=xy[0], y=xy[1], button="left", buttons=0, clickCount=1,
                modifiers=mods)
    await asyncio.sleep(0.35)


async def drag_hold(p, a, b, hold_s=0.8, steps=14, shift=False):
    """Kéo từ a tới b, giữ ở b `hold_s` giây rồi mới nhả (như người giữ cần)."""
    await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=a[0], y=a[1], buttons=0)
    await p.cmd("Input.dispatchMouseEvent", type="mousePressed", x=a[0], y=a[1], button="left", buttons=1, clickCount=1)
    for i in range(1, steps + 1):
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=a[0] + (b[0] - a[0]) * i / steps,
                    y=a[1] + (b[1] - a[1]) * i / steps, button="left", buttons=1)
        await asyncio.sleep(0.03)
    t = time.time()
    while time.time() - t < hold_s:
        await p.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=b[0], y=b[1], button="left", buttons=1)
        await asyncio.sleep(0.1)
    await p.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=b[0], y=b[1], button="left", buttons=0, clickCount=1,
                modifiers=8 if shift else 0)
    await asyncio.sleep(0.5)


async def start_example(p, name="13_p1_inputs_mix"):
    ok = await open_sample(p, name)
    await helpers(p)
    st = await run_and_wait(p)
    got = await wait_for(p, "serLines().some(l => l.startsWith('MOTOR RUN'))", 20)
    return ok and st == "running" and got


# ---------------------------------------------------------------- a1: 3D
async def a1(p):
    started = await start_example(p)
    await to3d(p)
    out = {"started": started}
    stick = await part_xy(p, "joy", "stick")
    n = await mark(p)
    if stick:
        await drag_hold(p, stick, (stick[0] + 120, stick[1]), hold_s=1.0)
    right = await wait_line(p, n, "PAN 180", 6)
    back = await wait_for(p, f"serLines().slice({n}).filter(l => l.startsWith('PAN 90 TILT 90')).length > 0", 6)
    pose = await p.js("window.__vhalScene3d.joystickPose('joy')")
    out.update(stick=stick, right=right, back=back, pose=pose)
    report("1. 3D: kéo mũ cần joystick sang phải -> PAN 180; nhả -> cần về giữa (PAN 90 TILT 90, pose 2048/2048)",
           started and right and back and pose and pose.get("x") == 2048 and pose.get("y") == 2048, out)

    # cần đang ở giữa thì SW (về giữa) không đổi gì: Shift + nhả để cần đứng lệch phải, rồi mới click SW
    stick = await part_xy(p, "joy", "stick")
    if stick:
        await drag_hold(p, stick, (stick[0] + 120, stick[1]), hold_s=0.5, shift=True)
    await wait_for(p, "serLines().slice(-3).some(l => l.startsWith('PAN 180'))", 6)
    n = await mark(p)
    stick = await part_xy(p, "joy", "stick")
    if stick:
        await hold_at(p, stick, 0.05)
    sw = await wait_line(p, n, "(SW)", 6)
    sent = await p.js("sentJoy().filter(m => 'sw' in m).slice(-2)")
    report("1. 3D: click ngắn mũ cần -> SW (PAN 90 TILT 90 (SW)), gửi sw 1 rồi sw 0",
           sw and [m.get("sw") for m in sent] == [1, 0], {"sw": sw, "sent": sent})

    n = await mark(p)
    lever = await part_xy(p, "limit", "lever")
    if lever:
        await hold_at(p, lever, 0.9)
    stop_ = await wait_line(p, n, "LIMIT -> MOTOR STOP", 6)
    run_ = await wait_for(p, f"serLines().slice({n}).filter(l => l === 'MOTOR RUN').length > 0", 6)
    report("1. 3D: giữ cần gạt công tắc hành trình -> LIMIT -> MOTOR STOP; nhả -> MOTOR RUN",
           lever and stop_ and run_, {"lever": lever, "lines": await lines_since(p, n)})

    n = await mark(p)
    hall = await part_xy(p, "hall", "sensor")
    for _ in range(6):                        # bật/tắt nam châm 3 lần (toggle)
        if hall:
            await hold_at(p, hall, 0.06)
            await asyncio.sleep(0.15)
    got = await wait_for(p, f"serLines().slice({n}).some(l => /^HALL 3 /.test(l))", 6)
    report("1. 3D: click cảm biến Hall 6 lần (nam châm bật/tắt 3 lần) -> ngắt cạnh xuống đếm HALL 3",
           hall and got, {"hall": hall, "lines": await lines_since(p, n)})

    n = await mark(p)
    vib = await part_xy(p, "vib", "sensor")
    if vib:
        await hold_at(p, vib, 0.9)
    a_on = await wait_line(p, n, "ALARM 1 (rung 1, nghieng 0)", 6)
    a_off = await wait_line(p, n, "ALARM 0 (rung 0, nghieng 0)", 6)
    report("1. 3D: giữ ống SW-420 -> ALARM 1 (rung 1); nhả -> ALARM 0", vib and a_on and a_off,
           {"vib": vib, "lines": await lines_since(p, n)})

    n = await mark(p)
    tl = await part_xy(p, "tilt", "sensor")
    if tl:
        await hold_at(p, tl, 0.06)
    on = await wait_line(p, n, "ALARM 1 (rung 0, nghieng 1)", 6)
    deg = await p.js("window.__vhalScene3d.tiltDeg('tilt')")
    tl = await part_xy(p, "tilt", "sensor")
    if tl:
        await hold_at(p, tl, 0.06)
    off = await wait_for(p, f"serLines().slice({n}).filter(l => l.startsWith('ALARM 0')).length > 0", 6)
    deg0 = await p.js("window.__vhalScene3d.tiltDeg('tilt')")
    report("1. 3D: click cảm biến nghiêng -> ALARM nghiêng + ống nghiêng 45°; click lại -> hết, 0°",
           on and deg == 45 and off and deg0 == 0, {"deg": deg, "deg0": deg0, "lines": await lines_since(p, n)})


# ---------------------------------------------------------------- a2: 2D + bảng Thuộc tính
async def a2(p):
    if await p.js("fw()") != "running":
        await start_example(p)
    await to2d(p)
    await p.js("window.__vhalScene3d._instance && window.__vhalScene3d._instance.store.selectInstance('joy')")
    await p.js("window.__vhalStudio.openRightDrawer && window.__vhalStudio.openRightDrawer('inspector')")
    ok = await wait_for(p, "!!document.querySelector('#studio-right-drawer .joystick-unit input[data-joy-axis=\"x\"]')", 6)
    n = await mark(p)
    r = await p.js("rectOf(document.querySelector('#studio-right-drawer .joystick-unit input[data-joy-axis=\"x\"]'))")
    if r:
        await click(p, r["x"], r["y"], canvas=False)
        await key(p, "End", wait=0.4)
    right = await wait_line(p, n, "PAN 180", 6)
    n3 = await mark(p)                        # SW trước (cần đang lệch phải thì SW mới làm đổi PAN)
    b = await p.js("rectOf(document.querySelector('#studio-right-drawer .joystick-unit button[data-joy-action=\"sw\"]'))")
    if b:
        await hold_at(p, (b["x"], b["y"]), 0.6)
    sw = await wait_line(p, n3, "(SW)", 6)
    n2 = await mark(p)
    await mclick(p, '#studio-right-drawer .joystick-unit button[data-joy-action="center"]')
    center = await wait_line(p, n2, "PAN 90 TILT 90", 6)
    report("2. 2D + bảng Thuộc tính: thanh X (End) -> PAN 180; giữ nút SW -> (SW); 'Về giữa' -> PAN 90 TILT 90",
           ok and right and center and sw, {"panel": ok, "right": right, "center": center, "sw": sw})


# ---------------------------------------------------------------- a3: Stop/Run giữ trục
async def a3(p):
    if await p.js("fw()") != "running":
        await start_example(p)
    await to2d(p)
    await p.js("window.__vhalScene3d._instance.store.selectInstance('joy'); window.__vhalStudio.openRightDrawer('inspector')")
    await wait_for(p, "!!document.querySelector('#studio-right-drawer .joystick-unit input[data-joy-axis=\"x\"]')", 6)
    r = await p.js("rectOf(document.querySelector('#studio-right-drawer .joystick-unit input[data-joy-axis=\"x\"]'))")
    if r:
        await click(p, r["x"], r["y"], canvas=False)
        await key(p, "End", wait=0.6)
    await stop(p)
    n = await mark(p)
    st = await run_and_wait(p)
    first = await wait_for(p, f"serLines().slice({n}).some(l => l.startsWith('PAN '))", 15)
    pans = [ln for ln in await lines_since(p, n) if ln.startswith("PAN ")]
    report("3. Stop -> Run: trục X vẫn 4095 (lần in đầu PAN 180, không có (SW))",
           st == "running" and first and pans and pans[0].startswith("PAN 180") and "(SW)" not in pans[0], pans[:3])


# ---------------------------------------------------------------- a4: zip round-trip
async def a4(p):
    await stop(p)
    want = await p.js("""(() => { const s = S(); return {files: Object.fromEntries([...s.files.entries()]),
        types: s.scene.instances.map(i => i.id + ':' + i.type + ':' + i.slot).sort()}; })()""")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "p1_roundtrip.zip")
    open(zpath, "wb").write(bytes(b))
    with zipfile.ZipFile(zpath) as z:
        blob = " ".join(z.read(n).decode("utf-8", "replace") for n in z.namelist() if n.endswith(".json"))
    await p.cmd("Page.reload")
    await asyncio.sleep(4)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await helpers(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "S().scene.instances.some(i => i.type === 'joystick')", 20)
    await asyncio.sleep(1.5)
    got = await p.js("""(() => { const s = S(); return {files: Object.fromEntries([...s.files.entries()]),
        types: s.scene.instances.map(i => i.id + ':' + i.type + ':' + i.slot).sort()}; })()""")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json"
                  and want["files"].get(k) != got["files"].get(k))
    report("4. Xuất zip -> tải lại -> mở zip: type 5 part + slot + mọi file giống hệt; file không chứa giá trị đầu vào",
           not diff and got["types"] == want["types"] and "4095" not in blob
           and all(t in " ".join(got["types"]) for t in ("joystick", "limit_switch", "hall_a3144", "vibration_sw420", ":tilt:")),
           {"diff": diff, "types": got["types"]})


# ---------------------------------------------------------------- a5: kiểm điện H1 (qua API của bridge)
async def a5(p):
    r = await p.js("""(async () => {
        const ex = await (await fetch('/api/examples')).json();
        const list = Array.isArray(ex) ? ex : (ex.examples || []);
        const e = list.find(x => (x.board === 'esp32_arduino') && String(x.name || x.path || '').includes('13_p1_inputs_mix'));
        if (!e) return {err: 'no example', n: list.length};
        const files = Array.isArray(e.files) ? Object.fromEntries(e.files.map(f => [f.path, f.content])) : e.files;
        const sc = JSON.parse(files['scene.json']);
        sc.wires.forEach(w => { if (w.inst === 'joy' && w.role === 'vcc') w.to = '5V'; });
        const ino = Object.keys(files).find(k => k.endsWith('.ino'));
        const f2 = Object.assign({}, files, {'scene.json': JSON.stringify(sc),
                                             [ino]: files[ino].replace('pinMode(LIMIT_PIN, INPUT_PULLUP);', 'pinMode(LIMIT_PIN, INPUT);')});
        const res = await fetch('/api/project/feasibility', {method: 'POST', headers: {'Content-Type': 'application/json'},
                                                             body: JSON.stringify({files: f2})});
        const j = await res.json();
        const items = (j.items || (j.electrical || {}).items || []);
        return {status: res.status, items: items.map(i => [i.code, i.pin || '', i.level])};
    })()""")
    items = (r or {}).get("items") or []
    ov = {i[1] for i in items if i[0] == "overvolt_pin"}
    np_ = [i for i in items if i[0] == "no_pullup"]
    report("5. Kiểm điện (ESP32 ví dụ 13): joystick VCC 5V -> overvolt_pin ở GPIO34 (VRx) và GPIO35 (VRy); "
           "quên pull-up công tắc hành trình -> no_pullup warning",
           ov >= {"GPIO34", "GPIO35"} and any(i[1] == "GPIO27" and i[2] == "warning" for i in np_), r)


# ---------------------------------------------------------------- a6: bài sai active_low ngược
async def a6(p):
    await open_sample(p, "13_p1_inputs_mix")
    await helpers(p)
    ok = await editor_replace(p, "main.c", "int hit = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_0) == GPIO_PIN_RESET;",
                              "int hit = HAL_GPIO_ReadPin(GPIOC, GPIO_PIN_0) == GPIO_PIN_SET;")
    n = await mark(p)
    st = await run_and_wait(p)
    got = await wait_for(p, f"serLines().slice({n}).some(l => l.startsWith('LIMIT -> MOTOR STOP'))", 20)
    ls = await lines_since(p, n)
    report("6. Bài sai: đọc ngược active_low của công tắc hành trình (sửa bằng phím) -> hở mà motor dừng ngay từ đầu",
           ok and st == "running" and got and "MOTOR RUN" not in [x for x in ls if x.startswith("MOTOR")][:1], ls[:6])
    await stop(p)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL)
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio)", 60)
    await helpers(p)
    sk = await p.js("btnText('#tour-popover', 'Bỏ qua')")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    for name, fn in (("a1", a1), ("a2", a2), ("a3", a3), ("a4", a4), ("a5", a5), ("a6", a6)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-p1acc-"), _G3, "exec"))
run()

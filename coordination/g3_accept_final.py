"""Nghiệm thu G3 (PROJECT_SPEC 25.6) bằng chuột/phím thật của CDP.
s1 dựng I2C: F446 + LCD/nút, ESP32 + biến trở/LED, dây PB9->GPIO21, PB8->GPIO22, GND; bảng thuộc tính 'PB9 · I2C1 SDA';
   nối nhầm PB9 -> GPIO22 -> lỗi 'SDA nối SCL'.
s2 I2C chạy: code 03_i2c_slave, Run; kéo biến trở ESP32 -> LCD F446 đổi; nhấn nút F446 -> LED ESP32 đảo; tab Bus có 0x42.
s3 NACK: slave 0x43 -> F446 báo lỗi, dây nack; sửa lại -> hết.  s4 Firmware thật -> 409; zip -> tải lại -> giống hệt.
s5 dựng CAN: bàn mới, F446 + L476 + ESP32 mỗi board một SN65HVD230 (TXD/RXD), dây CANH/CANL + GND bằng click chân;
   CANH -> CANL -> lỗi.  s6 CAN chạy (04_can_bus): DHT F446 -> servo L476, ESP32 in 0x100, F446 đếm heartbeat, tab Bus.
s7 ESP32 250 kbit/s -> bitrate_mismatch; xóa CANL -> cảnh báo + incomplete, không ai nhận; Undo -> chạy lại.
s8 409 với node có dây CAN; hai ví dụ mở từ menu chạy đúng; F411 + transceiver -> lỗi không có CAN.
Dùng: python coordination/g3_accept_final.py <repo> - <out_dir>   (ONLY=s1,s2 để chạy riêng)
Hàm thao tác chuột dùng chung lấy từ g2_accept_final.py (phần trước kịch bản)."""
import asyncio, json, os, re, subprocess, sys, tempfile, time, zipfile

_G2 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g2_accept_final.py")
_src = open(_G2, encoding="utf-8").read()
exec(compile(_src[:_src.index("# ---------------------------------------------------------------- 1.")], _G2, "exec"))

PORT, CDP = 8023, 9473
URL = f"http://127.0.0.1:{PORT}/"

EX3 = os.path.join(REPO, "c-runtime", "examples_multi", "03_i2c_slave")
EX4 = os.path.join(REPO, "c-runtime", "examples_multi", "04_can_bus")
rd = lambda *a: open(os.path.join(*a), encoding="utf-8").read()
I2C_MAIN, I2C_ESP = rd(EX3, "main.c"), rd(EX3, "esp32_1", "esp32_1.ino")
CAN_MAIN, CAN_L4, CAN_ESP = rd(EX4, "main.c"), rd(EX4, "nucleo_2", "main.c"), rd(EX4, "esp32_1", "esp32_1.ino")
SDA_SCL = "dây '{}': SDA nối SCL (main PB9 SDA ↔ esp32_1 GPIO22 SCL) — đổi hai dây"
BITRATE = "esp32_1 TWAI 250 kbit/s"
NO_CANL = "thiếu dây CANL: CAN là tín hiệu vi sai, cần đủ hai dây"
F411_ERR = "NUCLEO-F411RE (STM32F411RE, 100 MHz) không có bộ CAN"

H3 = r"""
window.gpioOf = n => __rx.filter(m => m.type === 'gpio' && (m.node || 'main') === n);
window.busItems = () => { const b = window.__vhalBus; if (!b) return []; return (b.buses() || []).flatMap(id => (b.items(id) || []).map(it => ({...it, bus: id}))); };
window.busRows = () => [...document.querySelectorAll('#bus-log-list .bus-log-row')].map(r => r.textContent);
window.lst = id => ((lk(id) || {}).status || {});
'ok'
"""


async def load_helpers(p):
    await p.js(H)
    await p.js(H2)
    await p.js(H3)


async def add_board(p, board_sel, at):
    """Kéo board từ bảng vào điểm `at`; modal 'thêm board' -> chọn Thêm."""
    n0 = await p.js("nodes().length")
    await palette_drag(p, board_sel, at)
    if await wait_for(p, "(m => m && !m.hidden)($('board-add-modal'))", 4):
        await click_el(p, "#btn-board-choice-add")
    await wait_for(p, f"nodes().length > {n0}", 6)
    await asyncio.sleep(0.6)
    await close_inspector(p)
    return (await p.js("nodes().map(n => n.id)"))[-1] if await p.js(f"nodes().length > {n0}") else None


async def drop_part(p, t, xy):
    before = await p.js(f"S().scene.instances.filter(i => i.type === {json.dumps(t)}).map(i => i.id)")
    await close_inspector(p)
    await palette_drag(p, f'[data-part-type="{t}"]', xy)
    await asyncio.sleep(0.3)
    await close_inspector(p)
    return await p.js(f"(S().scene.instances.filter(i => i.type === {json.dumps(t)} && !{json.dumps(before)}.includes(i.id))[0] || {{}}).id || null")


async def part_role(p, inst, want):
    """Tên role thật trong pinMeshes khớp `want` (không phân biệt hoa/thường)."""
    return await p.js(f"(n => n ? ([...n.pinMeshes.keys()].find(k => k.toLowerCase() === {json.dumps(want.lower())}) || null) : null)"
                      f"(SC().instanceNodes.get({json.dumps(inst)}))")


async def inst_link(p, ia, ra, ib, rb):
    """Click chân ra của linh kiện ia rồi chân rb của linh kiện ib (dây CANH/CANL giữa transceiver)."""
    ra, rb = await part_role(p, ia, ra), await part_role(p, ib, rb)
    for _ in range(2):
        a = await pos(p, {"inst": ia, "role": ra})
        b = await pos(p, {"inst": ib, "role": rb})
        if a and a.get("visible") and b and b.get("visible"):
            break
        await fit(p, top=True)
    if not (a and a.get("visible") and b and b.get("visible")):
        print("  chân transceiver không thấy", ia, ra, a, ib, rb, b, flush=True)
        return False
    await click(p, a["x"], a["y"])
    b = await pos(p, {"inst": ib, "role": rb})
    await click(p, b["x"], b["y"])
    await asyncio.sleep(0.3)
    return True


async def run_all(p, nodes, timeout=180):
    await p.js("__rx.length = 0")
    await click_el(p, "#btn-run")
    cond = " && ".join(f"nst({json.dumps(n)}) === 'running'" for n in nodes)
    return await wait_for(p, cond, timeout)


async def stop_all(p, nodes):
    await click_el(p, "#btn-stop")
    cond = " && ".join(f"nst({json.dumps(n)}) !== 'running'" for n in nodes)
    await wait_for(p, cond, 30)


async def restart_node(p, n):
    """Chuột phải board -> 'Run board này'; chờ board rời trạng thái running (đang build lại) rồi chạy lại."""
    ok = await ctx(p, n, "Run board này")
    await wait_for(p, f"nst({json.dumps(n)}) !== 'running'", 15, step=0.1)
    return ok and bool(await wait_for(p, f"nst({json.dumps(n)}) === 'running'", 180))


async def open_bus_tab(p):
    if await p.js("$('dock-tab-bus').getAttribute('aria-selected') !== 'true' || $('bus-log-list').offsetParent === null"):
        await click_el(p, "#dock-tab-bus")
        await asyncio.sleep(0.6)


async def press_inst(p, inst, hold=0.15):
    xy = await inst_point(p, inst)
    await uncover(p, xy[0], xy[1])
    await mouse(p, "mouseMoved", xy[0], xy[1], "none")
    await mouse(p, "mousePressed", xy[0], xy[1], "left", 1)
    await asyncio.sleep(hold)
    await mouse(p, "mouseReleased", xy[0], xy[1], "left", 0)
    await asyncio.sleep(0.3)


async def open_example(p, name, n_nodes):
    await click_el(p, "#btn-samples-menu")
    item = await p.js("rectOf([...document.querySelectorAll('#samples-examples-list .studio-menu-item')].find(b => b.textContent.includes("
                      f"{json.dumps(name)}) || (b.dataset.exampleName || '').includes({json.dumps(name)})))")
    if item:
        await click(p, item["x"], item["y"], canvas=False)
    ok = await wait_for(p, f"nodes().length === {n_nodes} && sysLinks().length > 0", 20)
    await asyncio.sleep(1.0)
    await fit(p)
    return bool(item and ok)


# ---------------------------------------------------------------- 1. dựng I2C bằng chuột
async def s1(p):
    d = await p.js("stageAt(0.33, 0.5)")
    await palette_drag(p, '[data-board-id="nucleo_f446re"]', (d["x"], d["y"]))
    await close_inspector(p)
    await fit(p)
    e = await p.js("stageAt(0.7, 0.5)")
    await add_board(p, '[data-board-id^="esp32"]', (e["x"], e["y"]))
    await fit(p, top=True)
    mb, eb = await body(p, "main"), await body(p, "esp32_1")
    ids = {"lcd": await drop_part(p, "lcd1602", (mb[0] - 150, mb[1] + 90)),
           "btn": await drop_part(p, "button", (mb[0] - 150, mb[1] - 80)),
           "pot": await drop_part(p, "pot", (eb[0] + 150, eb[1] + 90)),
           "led": await drop_part(p, "led", (eb[0] + 150, eb[1] - 80))}
    STATE.update(ids)
    await fit(p, top=True)
    w = {"lcd.sda": await wire(p, ids["lcd"], "sda", "main", "PB9"),
         "lcd.scl": await wire(p, ids["lcd"], "scl", "main", "PB8"),
         "btn": await part_wire(p, ids["btn"], "main", "PC13"),
         "pot": await part_wire(p, ids["pot"], "esp32_1", "GPIO34"),
         "led": await part_wire(p, ids["led"], "esp32_1", "GPIO2")}
    # nút USER của Nucleo kéo lên, nhấn = LOW (code bắt sườn xuống): active_low ở bảng thuộc tính như G1
    xy = await inst_point(p, ids["btn"])
    await click(p, xy[0], xy[1])
    al = await p.js("(e => e ? {tag: e.tagName, type: e.type, val: e.type === 'checkbox' ? e.checked : e.value, opts: e.options ? [...e.options].map(o => [o.value, o.textContent]) : null} : null)(document.querySelector('#studio-inspector [data-inspector-prop=\"active_low\"]'))")
    if al and al["tag"] == "SELECT":
        val = next((o[0] for o in al["opts"] or [] if o[0] in ("true", "1") or "thấp" in o[1].lower() or "low" in o[1].lower()), "true")
        await set_select(p, '#studio-inspector [data-inspector-prop="active_low"]', val)
    elif al and al["type"] == "checkbox" and not al["val"]:
        await click_el(p, '#studio-inspector [data-inspector-prop="active_low"]')
    await close_inspector(p)
    got = await p.js("insts()")
    report("1. LCD 1602 -> main PB9/PB8, nút -> main PC13, biến trở -> esp32_1 GPIO34, LED -> esp32_1 GPIO2 (kéo + click chân 3D)",
           all(ids.values()) and all(w.values()) and {(i["type"], i["node"], i["slot"]) for i in got}
           >= {("lcd1602", "main", "i2c.lcd1602"), ("button", "main", "buttons.0"), ("pot", "esp32_1", "adc.0"), ("led", "esp32_1", "leds.0")},
           {"ids": ids, "w": w, "insts": got, "active_low": al})
    await fit(p, top=True)
    clicks = [await link_pin(p, "main", "PB9", "esp32_1", "GPIO21"), await link_pin(p, "main", "PB8", "esp32_1", "GPIO22"),
              await link_pin(p, "main", "GND", "esp32_1", "GND")]
    await sys_settled(p)
    await asyncio.sleep(0.8)
    sl, r = await p.js("sysLinks()"), await p.js("rep()")
    report("1. Click PB9→GPIO21, PB8→GPIO22, GND→GND: 3 dây, runtime không lỗi/cảnh báo",
           all(clicks) and [(l["a"]["pin"], l["b"]["pin"]) for l in sl] == [("PB9", "GPIO21"), ("PB8", "GPIO22"), ("GND", "GND")]
           and not r.get("errors") and not r.get("warnings"), {"clicks": clicks, "links": sl, "err": r.get("errors"), "warn": r.get("warnings")})
    await fit(p, top=False)
    ok = await click_link(p, "w1")
    i = await p.js("insp()")
    await shot(p, "g3_1_i2c_links.png")
    report("1. Click dây w1 -> bảng thuộc tính ghi 'PB9 · I2C1 SDA' (và GPIO21 SDA)",
           ok and "PB9 · I2C1 SDA" in i["body"] and "GPIO21" in i["body"], i)
    await close_inspector(p)
    await fit(p, top=True)
    n0 = len(sl)
    await link_pin(p, "main", "PB9", "esp32_1", "GPIO22")
    await wait_for(p, f"sysLinks().length > {n0} && (rep().errors || []).length > 0", 8)
    await asyncio.sleep(0.5)
    bad = await p.js(f"sysLinks().slice({n0}).map(l => l.id)")
    st = await p.js("({errors: rep().errors || [], run: $('btn-run').disabled, red: S().links().filter(l => l.errors && l.errors.length).map(l => l.id)})")
    clicked = await click_link(p, bad[0]) if bad else False
    i = await p.js("insp()")
    await shot(p, "g3_1_sda_scl.png")
    want = SDA_SCL.format(bad[0] if bad else "?")
    report("1. Nối nhầm PB9 → GPIO22 -> lỗi runtime nguyên câu 'SDA nối SCL … đổi hai dây', dây đỏ, Run khóa, bảng thuộc tính hiện câu",
           bad and want in st["errors"] and bad[0] in st["red"] and st["run"] and clicked and want in i["err"], {"bad": bad, **st, "insp": i})
    await click_el(p, "#btn-inspector-delete-link")
    st = await wait_for(p, f"sysLinks().length === {n0} && !(rep().errors || []).length && !$('btn-run').disabled", 8)
    report("1. Xóa dây nhầm -> hết lỗi, Run mở", st, await p.js("({n: sysLinks().length, e: rep().errors})"))
    await close_inspector(p)


# ---------------------------------------------------------------- 2. I2C chạy: biến trở -> LCD, nút -> LED, tab Bus
async def s2(p):
    await close_inspector(p)
    await fit(p)
    tabs = [await paste_code(p, "main", I2C_MAIN), await paste_code(p, "esp32_1", I2C_ESP)]
    await click_el(p, "#btn-dock-toggle")
    both = await run_all(p, ["main", "esp32_1"])
    lcd0 = await wait_for(p, "(l => l && l[1].startsWith('POT:') ? l : null)(lcdOf('main'))", 25)
    report("2. Dán code 03_i2c_slave, Run tất cả -> LCD main hiện 'POT: …' đọc từ ESP32 slave 0x42",
           both and lcd0, {"tabs": tabs, "lcd": await p.js("lcdOf('main')"), "main": (await p.js("serOf('main')"))[-300:],
                           "esp": (await p.js("serOf('esp32_1')"))[-300:], "log": (await p.js("$('compiler-log').textContent"))[-400:]})
    xy = await inst_point(p, STATE["pot"])
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.5)
    sel = "#inspector-live-controls .adc-slider"
    info = await p.js(f"(s => s && {{min: +s.min, max: +s.max, v: +s.value}})(document.querySelector({json.dumps(sel)}))")
    vals = []
    for frac in (0.8, 0.2):
        v = await slider_to(p, sel, info["min"] + frac * (info["max"] - info["min"])) if info else None
        got = await wait_for(p, "(l => l && l[1].startsWith('POT:') ? +l[1].slice(4) : null)(lcdOf('main'))", 3)
        await asyncio.sleep(1.0)
        vals.append((v, await p.js("(l => l && l[1].startsWith('POT:') ? +l[1].slice(4) : null)(lcdOf('main'))")))
    await close_inspector(p)
    hi, lo = (vals + [(None, None)] * 2)[:2]
    report("2. Kéo thanh trượt biến trở ESP32 bằng chuột (80% rồi 20%) -> giá trị trên LCD của main đổi theo (cao rồi thấp)",
           hi[1] is not None and lo[1] is not None and hi[1] > 2500 and lo[1] < 1500,
           {"slider": info, "vals": vals, "lcd": await p.js("lcdOf('main')"), "main": (await p.js("serOf('main')"))[-400:],
            "adc_tx": await p.js("__tx.filter(m => /adc|pot/.test(m.type || '')).slice(-3)")})
    led0 = await p.js("gpioOf('esp32_1').length")
    await press_inst(p, STATE["btn"])
    cmd1 = await wait_for(p, "serOf('esp32_1').includes('LENH LED 1 -> BAT')", 6)
    on = await wait_for(p, f"gpioOf('esp32_1').slice({led0}).some(m => m.val)", 3)
    await asyncio.sleep(0.5)
    await press_inst(p, STATE["btn"])
    cmd2 = await wait_for(p, "serOf('esp32_1').includes('LENH LED 2 -> TAT')", 6)
    off = await wait_for(p, "(g => g.length && !g[g.length - 1].val)(gpioOf('esp32_1'))", 3)
    report("2. Nhấn nút 3D của main -> ghi lệnh I2C -> LED ESP32 bật; nhấn lần nữa -> tắt",
           cmd1 and on and cmd2 and off, {"main": (await p.js("serOf('main')"))[-300:], "esp": (await p.js("serOf('esp32_1')"))[-300:],
                                         "gpio": await p.js("gpioOf('esp32_1').slice(-4)")})
    st0 = await wait_for(p, "(s => s.state === 'ok' && s.kind === 'i2c' && s.bus ? s : null)(lst('w1'))", 6)
    await asyncio.sleep(1.5)
    st1 = await p.js("lst('w1')")
    report("2. link_status w1: kind i2c, ok, bus master main / slave esp32_1 0x42, số giao dịch tăng",
           st0 and st1.get("state") == "ok" and (st1.get("bus") or {}).get("master") == "main"
           and {"node": "esp32_1", "addr": 66} in ((st1.get("bus") or {}).get("slaves") or [])
           and (st1["bus"].get("xfers") or 0) > ((st0.get("bus") or {}).get("xfers") or 0), {"t0": st0, "t1": st1})
    ok = await click_link(p, "w1")
    i = await p.js("insp()")
    report("2. Bảng thuộc tính dây khi chạy: master, slave 0x42, số giao dịch", ok and "0x42" in i["body"] and "main" in i["body"], i)
    await close_inspector(p)
    await open_bus_tab(p)
    rows = await wait_for(p, "(r => r.some(t => /0x42/i.test(t)) ? r : null)(busRows())", 8)
    items = await p.js("busItems().filter(i => i.addr === 66).slice(-3)")
    await shot(p, "g3_2_bus_i2c.png")
    report("2. Tab Bus: dòng giao dịch main → esp32_1 địa chỉ 0x42, có ACK",
           rows and items and any(it.get("from") == "main" and it.get("to") == "esp32_1" and it.get("ack") for it in items),
           {"rows": (rows or [])[-3:], "items": items})
    await click_el(p, "#btn-dock-toggle")


# ---------------------------------------------------------------- 3. NACK khi slave đổi địa chỉ
async def s3(p):
    await close_inspector(p)
    await paste_code(p, "esp32_1", I2C_ESP.replace("SLAVE_ADDR = 0x42", "SLAVE_ADDR = 0x43"))
    await click_el(p, "#btn-dock-toggle")
    ok = await restart_node(p, "esp32_1")
    st = await wait_for(p, "(s => s.state === 'nack' ? s : null)(lst('w1'))", 20)
    err = await wait_for(p, "serOf('main').includes('0x42 khong tra loi (NACK)')", 12)
    c = await click_link(p, "w1")
    i = await p.js("insp()")
    await shot(p, "g3_3_nack.png")
    report("3. ESP32 đổi sang 0x43, Run board này -> main in 'I2C loi: 0x42 khong tra loi (NACK)', dây w1 nack kèm câu, bảng thuộc tính hiện",
           ok and st and st.get("message") and err and c and st["message"] in i["msg"], {"restart": ok, "err": bool(err), "click": c, "status": st, "insp": i,
                                                                                         "main": (await p.js("serOf('main')"))[-200:]})
    await close_inspector(p)
    await paste_code(p, "esp32_1", I2C_ESP)
    await click_el(p, "#btn-dock-toggle")
    await restart_node(p, "esp32_1")
    st = await wait_for(p, "(s => s.state === 'ok' ? s : null)(lst('w1'))", 20)
    lcd =await wait_for(p, "(l => l && l[1].startsWith('POT:') ? l : null)(lcdOf('main'))", 8)
    report("3. Sửa lại 0x42, Run lại -> w1 ok, LCD lại có 'POT:'", st and lcd, {"status": await p.js("lst('w1')"), "lcd": lcd})


# ---------------------------------------------------------------- 4. Firmware thật -> 409; zip round-trip
async def s4(p):
    await stop_all(p, ["main", "esp32_1"])
    await close_inspector(p)
    xy = await body(p, "main")
    await click(p, xy[0], xy[1])
    e = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    ok = await ctx(p, "main", "Run board này")
    msg = await wait_for(p, f"document.body.innerText.includes({json.dumps(EMU409)})", 30)
    report("4. main (có dây I2C) chọn Firmware thật -> Run bị từ chối, câu 409", e and ok and msg and await p.js("nst('main')") != "running",
           {"menu": ok, "msg": msg})
    xy = await body(p, "main")
    await click(p, xy[0], xy[1])
    await set_select(p, "#inspector-node-engine", "native")
    await close_inspector(p)
    want = await p.js("({files: filesObj(), scene: sceneNoView(), nodes: nodes()})")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "g3_i2c.zip")
    open(zpath, "wb").write(bytes(b))
    await p.cmd("Page.reload", ignoreCache=False)
    await asyncio.sleep(2)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio)", 30)
    await load_helpers(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "nodes().length === 2 && sysLinks().length === 3", 20)
    await asyncio.sleep(1.5)
    got = await p.js("({files: filesObj(), scene: sceneNoView(), nodes: nodes()})")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json" and want["files"].get(k) != got["files"].get(k))
    ln = await p.js("SC().linkNodes.size")
    sd = {k: [want["scene"].get(k), got["scene"].get(k)] for k in set(want["scene"]) | set(got["scene"])
          if want["scene"].get(k) != got["scene"].get(k)} if isinstance(want["scene"], dict) and isinstance(got["scene"], dict) else "?"
    report("4. Xuất zip -> tải lại trang -> mở zip: mọi file, cảnh, 3 dây giống hệt",
           not diff and got["scene"] == want["scene"] and ln == 3, {"diff": diff, "linkNodes": ln, "sceneDiff": sd,
                                                                    "nodes": [want["nodes"], got["nodes"]]})


# ---------------------------------------------------------------- 5. dựng CAN ba board bằng chuột
async def s5(p):
    await close_inspector(p)
    await click_el(p, "#btn-project-new")
    await asyncio.sleep(0.5)
    if p.dialogs:
        print("  hộp thoại khi tạo mới:", p.dialogs[-1], flush=True)
    await wait_for(p, "nodes().length <= 1 && S().scene.instances.length === 0", 10)
    d = await p.js("stageAt(0.22, 0.45)")
    if await p.js("nodes().length === 0 || !S().getBoardSceneEntry('main')"):
        await palette_drag(p, '[data-board-id="nucleo_f446re"]', (d["x"], d["y"]))
    await close_inspector(p)
    await fit(p)
    n2 = await add_board(p, '[data-board-id="nucleo_l476rg"]', tuple((await p.js("stageAt(0.5, 0.45)")).values()))
    e1 = await add_board(p, '[data-board-id^="esp32"]', tuple((await p.js("stageAt(0.8, 0.45)")).values()))
    STATE["can_nodes"] = await p.js("nodes().map(n => [n.id, n.board])")
    await fit(p, top=True)
    report("5. Bàn mới: F446 + L476 + ESP32 (kéo từ bảng)",
           [b for _, b in STATE["can_nodes"]] == ["nucleo_f446re", "nucleo_l476rg", "esp32_arduino"], STATE["can_nodes"])
    nodes = [n for n, _ in STATE["can_nodes"]]
    pins = {"nucleo_f446re": ("PA12", "PA11"), "nucleo_l476rg": ("PA12", "PA11"), "esp32_arduino": ("GPIO5", "GPIO4")}
    xc, wires = {}, {}
    for n, bid in STATE["can_nodes"]:
        bx = await body(p, n)
        xc[n] = await drop_part(p, "can_xcvr", (bx[0], bx[1] + 120))
        await fit(p, top=True)
        tx, rx = pins[bid]
        wires[n] = [await wire(p, xc[n], await part_role(p, xc[n], "txd"), n, tx),
                    await wire(p, xc[n], await part_role(p, xc[n], "rxd"), n, rx)]
    STATE["xc"] = xc
    dht = await drop_part(p, "dht", tuple(v - o for v, o in zip(await body(p, nodes[0]), (0, 120))))
    sv = await drop_part(p, "servo", tuple(v - o for v, o in zip(await body(p, nodes[1]), (0, 120))))
    STATE.update(dht=dht, servo=sv)
    await fit(p, top=True)
    wires["dht"] = await part_wire(p, dht, nodes[0], "PA0")
    wires["servo"] = await part_wire(p, sv, nodes[1], "PA0")
    files = await p.js("filesObj()")
    cans = {n: (json.loads(files.get(("" if n == "main" else n + "/") + "vhal.json", "{}")).get("wiring") or {}).get("can") for n in nodes}
    report("5. Mỗi board một SN65HVD230, TXD/RXD nối chân CAN (PA12/PA11, GPIO5/GPIO4) -> vhal.json wiring.can; DHT PA0, servo L476 PA0",
           all(xc.values()) and all(all(v) if isinstance(v, list) else v for v in wires.values())
           and [(c or [{}])[0].get("tx") for c in cans.values()] == ["PA12", "PA12", "GPIO5"]
           and [(c or [{}])[0].get("rx") for c in cans.values()] == ["PA11", "PA11", "GPIO4"], {"xc": xc, "wires": wires, "can": cans})
    a, b, c = nodes
    L = [await inst_link(p, xc[a], "canh", xc[b], "canh"), await inst_link(p, xc[a], "canl", xc[b], "canl"),
         await inst_link(p, xc[b], "canh", xc[c], "canh"), await inst_link(p, xc[b], "canl", xc[c], "canl"),
         await link_pin(p, a, "GND", b, "GND"), await link_pin(p, b, "GND", c, "GND")]
    await sys_settled(p)
    await asyncio.sleep(0.8)
    sl, r = await p.js("sysLinks()"), await p.js("rep()")
    parts = [(l["a"].get("part"), l["a"]["pin"], l["b"].get("part"), l["b"]["pin"]) for l in sl[:4]]
    cols = await p.js("sysLinks().slice(0, 4).map(l => String((SC().linkNodes.get(l.id) || {}).baseColor || '').toLowerCase())")
    await fit(p, top=False)
    await shot(p, "g3_5_can_wiring.png")
    report("5. Click CANH/CANL transceiver -> transceiver ở board khác ×4 + GND ×2: đầu dây có part can.0, runtime kind can, không lỗi/cảnh báo",
           all(L) and parts == [("can.0", "CANH", "can.0", "CANH"), ("can.0", "CANL", "can.0", "CANL")] * 2
           and [l.get("kind") for l in r.get("links", [])][:4] == ["can"] * 4 and not r.get("errors") and not r.get("warnings"),
           {"clicks": L, "links": sl, "kinds": [l.get("kind") for l in r.get("links", [])], "err": r.get("errors"), "warn": r.get("warnings")})
    report("5. Cáp 3D: màu mặc định CANH vàng, CANL xanh lá", cols == ["#eab308", "#22c55e"] * 2, cols)
    await key(p, "z", ctrl=True)
    n_u = await p.js("sysLinks().length")
    await key(p, "y", ctrl=True)
    report("5. Ctrl+Z / Ctrl+Y một dây một bước", n_u == 5 and await p.js("sysLinks().length") == 6, n_u)
    await fit(p, top=True)
    n0 = await p.js("sysLinks().length")
    await inst_link(p, xc[a], "canh", xc[c], "canl")
    await wait_for(p, f"sysLinks().length > {n0} && (rep().errors || []).length > 0", 8)
    await asyncio.sleep(0.5)
    bad = await p.js(f"sysLinks().slice({n0}).map(l => l.id)")
    st = await p.js("({errors: rep().errors || [], run: $('btn-run').disabled})")
    report("5. Nối CANH → CANL -> lỗi 'CANH nối CANL', Run khóa",
           bad and any(e.startswith(f"dây '{bad[0]}': CANH nối CANL") for e in st["errors"]) and st["run"], {"bad": bad, **st})
    await key(p, "z", ctrl=True)
    st = await wait_for(p, f"sysLinks().length === {n0} && !(rep().errors || []).length", 8)
    report("5. Ctrl+Z -> hết lỗi", st, await p.js("rep().errors"))


# ---------------------------------------------------------------- 6. CAN chạy
async def s6(p):
    nodes = [n for n, _ in STATE.get("can_nodes", [])]
    a, b, c = nodes
    await close_inspector(p)
    await fit(p)
    tabs = [await paste_code(p, a, CAN_MAIN), await paste_code(p, b, CAN_L4), await paste_code(p, c, CAN_ESP)]
    await click_el(p, "#btn-dock-toggle")
    allrun = await run_all(p, nodes, 240)
    hb = await wait_for(p, f"/heartbeat \\d+ tu esp32_1/.test(serOf({json.dumps(a)}))", 25)
    e100 = await wait_for(p, f"serOf({json.dumps(c)}).includes('CAN 0x100 T=')", 10)
    report("6. Dán code 04_can_bus vào ba board, Run tất cả -> ESP32 in 'CAN 0x100 T=…', F446 đếm heartbeat 0x700",
           allrun and hb and e100, {"tabs": tabs, a: (await p.js(f"serOf({json.dumps(a)})"))[-250:],
                                    c: (await p.js(f"serOf({json.dumps(c)})"))[-250:], "log": (await p.js("$('compiler-log').textContent"))[-400:]})
    s0 = await p.js(f"servoOf({json.dumps(b)})")
    xy = await inst_point(p, STATE["dht"])
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.5)
    v = await slider_to(p, "#dht-temp-slider", 40.0)
    await close_inspector(p)
    got = await wait_for(p, f"(u => u !== null && u !== {json.dumps(s0)} ? u : null)(servoOf({json.dumps(b)}))", 10)
    l4 = await p.js(f"serOf({json.dumps(b)})")
    report("6. Kéo DHT của F446 lên 40 °C -> L476 nhận 0x100 qua CAN, servo quay theo",
           v and got and "nhan T=4" in l4, {"slider": v, "servo": [s0, got], "l476": l4[-250:]})
    await open_bus_tab(p)
    rows = await wait_for(p, "(r => r.some(t => /0x100/i.test(t)) && r.some(t => /0x700/i.test(t)) ? r : null)(busRows())", 10)
    st = await p.js("lst('w1')")
    await shot(p, "g3_6_bus_can.png")
    report("6. Tab Bus hiện khung 0x100 và 0x700; link_status w1 kind can, ok, 3 node",
           rows and st.get("kind") == "can" and st.get("state") == "ok" and len((st.get("bus") or {}).get("nodes") or []) == 3,
           {"rows": (rows or [])[-4:], "status": st})
    await click_el(p, "#btn-dock-toggle")


# ---------------------------------------------------------------- 7. lệch bitrate, thiếu CANL
async def s7(p):
    a, b, c = [n for n, _ in STATE.get("can_nodes", [])]
    await close_inspector(p)
    await paste_code(p, c, CAN_ESP.replace("CAN.begin(500E3)", "CAN.begin(250E3)"))
    await click_el(p, "#btn-dock-toggle")
    ok = await restart_node(p, c)
    st = await wait_for(p, "(s => s.state === 'bitrate_mismatch' ? s : null)(lst('w3'))", 20)
    await p.js("__rx.length = 0")
    await asyncio.sleep(2.0)
    esp = await p.js(f"serOf({json.dumps(c)})")
    cl = await click_link(p, "w3")
    i = await p.js("insp()")
    await shot(p, "g3_7_bitrate.png")
    report("7. ESP32 CAN.begin(250E3), Run board này -> dây ESP32 'bitrate_mismatch' có câu 'esp32_1 TWAI 250 kbit/s', ESP32 không nhận 0x100",
           ok and st and BITRATE in (st.get("message") or "") and "CAN 0x100" not in esp and cl and BITRATE in i["msg"],
           {"status": st, "esp": esp[-200:], "insp": i})
    await close_inspector(p)
    await paste_code(p, c, CAN_ESP)
    await click_el(p, "#btn-dock-toggle")
    await restart_node(p, c)
    st = await wait_for(p, "(s => s.state === 'ok' ? s : null)(lst('w3'))", 20)
    report("7. Sửa lại 500 kbit/s -> dây ok", st, await p.js("lst('w3')"))
    await stop_all(p, [a, b, c])
    await close_inspector(p)
    clicked = await click_link(p, "w2")
    await click_el(p, "#btn-inspector-delete-link")
    w = await wait_for(p, f"(w => w.length ? w : null)((rep().warnings || []).filter(w => w.includes({json.dumps(NO_CANL)})))", 8)
    await close_inspector(p)
    run = await run_all(p, [a, b, c], 240)
    inc = await wait_for(p, "(s => s.state === 'incomplete' ? s : null)(lst('w1'))", 20)
    await asyncio.sleep(2.5)
    l4, esp = await p.js(f"serOf({json.dumps(b)})"), await p.js(f"serOf({json.dumps(c)})")
    await shot(p, "g3_7_no_canl.png")
    report("7. Xóa dây CANL main–L476 -> cảnh báo nguyên câu thiếu CANL; Run -> dây CANH 'incomplete', L476 không nhận khung",
           clicked and w and run and inc and "nhan T=" not in l4, {"warn": w, "w1": await p.js("lst('w1')"), "l476": l4[-200:], "esp": esp[-200:]})
    await stop_all(p, [a, b, c])
    await key(p, "z", ctrl=True)
    await wait_for(p, "!(rep().warnings || []).length", 8)
    run = await run_all(p, [a, b, c], 240)
    rx = await wait_for(p, f"serOf({json.dumps(b)}).includes('nhan T=')", 20)
    report("7. Ctrl+Z -> dây CANL trở lại, hết cảnh báo, Run -> L476 lại nhận", run and rx,
           {"run": run, "warn": await p.js("rep().warnings"), "links": await p.js("sysLinks().map(l => l.id)"),
            "st": await p.js(f"[nst({json.dumps(a)}), nst({json.dumps(b)}), nst({json.dumps(c)})]"), "w1": await p.js("lst('w1')"),
            "l476": (await p.js(f"serOf({json.dumps(b)})"))[-300:], "log": (await p.js("$('compiler-log').textContent"))[-400:]})


# ---------------------------------------------------------------- 8. 409 CAN, ví dụ từ menu, F411
async def s8(p):
    nodes = [n for n, _ in STATE.get("can_nodes", [])] or ["main"]
    await stop_all(p, nodes)
    await close_inspector(p)
    xy = await body(p, nodes[1] if len(nodes) > 1 else "main")
    await click(p, xy[0], xy[1])
    e = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    ok = await ctx(p, nodes[1] if len(nodes) > 1 else "main", "Run board này")
    msg = await wait_for(p, f"document.body.innerText.includes({json.dumps(EMU409)})", 30)
    report("8. L476 (chỉ có dây CAN) chọn Firmware thật -> Run bị từ chối, câu 409", e and ok and msg, {"msg": msg})
    xy = await body(p, nodes[1] if len(nodes) > 1 else "main")
    await click(p, xy[0], xy[1])
    await set_select(p, "#inspector-node-engine", "native")
    await close_inspector(p)

    ok = await open_example(p, "03_i2c_slave", 2)
    run = await run_all(p, ["main", "esp32_1"])
    lcd = await wait_for(p, "(l => l && l[1].startsWith('POT:') ? l : null)(lcdOf('main'))", 25)
    report("8. Mẫu & bài tập -> 03_i2c_slave: 2 board, Run -> LCD hiện 'POT:'", ok and run and lcd, {"lcd": await p.js("lcdOf('main')")})
    await stop_all(p, ["main", "esp32_1"])
    ok = await open_example(p, "04_can_bus", 3)
    cols = await p.js("sceneLinks().slice(0, 4).map(l => l.color)")
    drawn = await p.js("sysLinks().slice(0, 4).map(l => String((SC().linkNodes.get(l.id) || {}).baseColor || '').toLowerCase())")
    run = await run_all(p, ["main", "nucleo_2", "esp32_1"], 240)
    rx = await wait_for(p, "serOf('nucleo_2').includes('nhan T=') && /heartbeat \\d+/.test(serOf('main'))", 25)
    report("8. Mẫu & bài tập -> 04_can_bus: 3 board, dây CANH vàng / CANL xanh, Run -> L476 nhận 0x100, F446 nhận heartbeat",
           ok and run and rx and cols == ["#e8c21a", "#2fae4a", "#e8c21a", "#2fae4a"] and drawn == cols, {"cols": cols, "drawn": drawn, "l476": (await p.js("serOf('nucleo_2')"))[-200:]})
    await stop_all(p, ["main", "nucleo_2", "esp32_1"])

    await click_el(p, "#btn-project-new")
    await asyncio.sleep(0.5)
    await wait_for(p, "S().scene.instances.length === 0", 10)
    d = await p.js("stageAt(0.4, 0.45)")
    if await p.js("nodes().length === 0 || !S().getBoardSceneEntry('main')"):
        await palette_drag(p, '[data-board-id="nucleo_f411re"]', (d["x"], d["y"]))
    else:
        await palette_drag(p, '[data-board-id="nucleo_f411re"]', (d["x"], d["y"]))
        if await wait_for(p, "(m => m && !m.hidden)($('board-add-modal'))", 3):
            await click_el(p, "#btn-board-choice-replace") or await click_el(p, "#btn-board-choice-add")
    await close_inspector(p)
    await fit(p, top=True)
    board = await p.js("nodes().map(n => n.board)")
    bx = await body(p, "main")
    xc = await drop_part(p, "can_xcvr", (bx[0], bx[1] + 120))
    await fit(p, top=True)
    await wire(p, xc, await part_role(p, xc, "txd"), "main", "PA12")
    await wire(p, xc, await part_role(p, xc, "rxd"), "main", "PA11")
    err = await wait_for(p, f"document.body.innerText.includes({json.dumps(F411_ERR)})", 10)
    await shot(p, "g3_8_f411.png")
    report("8. F411 + transceiver CAN -> lỗi 'NUCLEO-F411RE … không có bộ CAN' hiện trên giao diện",
           "nucleo_f411re" in board and xc and err, {"board": board, "xc": xc, "insts": await p.js("insts()")})


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio"
                      " && document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))", 60)
    await load_helpers(p)
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s6", s6), ("s7", s7), ("s8", s8)):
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


def run():
    import httpx, websockets
    env = dict(os.environ, PYTHONIOENCODING="utf-8")
    for _port, _what in ((CDP, "Chrome headless (cổng debug)"), (PORT, "server")):
        try:
            httpx.get(f"http://127.0.0.1:{_port}/", timeout=0.5)
            sys.exit(f"Cổng {_port} đang bận: còn {_what} của lượt trước. Dừng tiến trình đó rồi chạy lại.")
        except httpx.HTTPError:
            pass
    srv = subprocess.Popen([sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)], cwd=REPO,
                           env=env, stdout=open(os.path.join(OUT, "server.log"), "w"), stderr=subprocess.STDOUT)
    prof = tempfile.mkdtemp(prefix="cdp-g3acc-")
    ch = subprocess.Popen([CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}",
                           "--no-first-run", "--use-angle=swiftshader", "--enable-unsafe-swiftshader", "about:blank"],
                          stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    try:
        tgt = None
        for _ in range(120):
            try:
                httpx.get(URL + "api/parts", timeout=1).raise_for_status()
                tgt = next(t for t in httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json() if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)

        async def go():
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                p = Page(ws)
                rd_ = asyncio.create_task(p.reader())
                try:
                    await main(p)
                except Exception:
                    import traceback
                    traceback.print_exc()
                    results.append(False)
                finally:
                    rd_.cancel()
                    print("dialogs:", p.dialogs, flush=True)
        asyncio.run(go())
    finally:
        if os.name == "nt":       # Chrome và venv python.exe đều sinh cây tiến trình: dừng cả cây
            subprocess.run(["taskkill", "/PID", str(ch.pid), "/T", "/F"], capture_output=True)
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)
        ch.terminate()
        srv.terminate()
        srv.wait(10)
        print(f"\n{sum(results)}/{len(results)} passed", flush=True)
        sys.exit(0 if results and all(results) else 1)


run()

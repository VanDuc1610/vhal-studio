"""Nghiệm thu H1 (PROJECT_SPEC 26.8) bằng chuột/phím thật của CDP.
s1 Mức điện áp: F446 + HC-SR04: VCC→3V3 = undervolt; VCC→5V + ECHO PA4 = huy hiệu đỏ overvolt_pin + why/fix;
   ECHO→PA8 = hết đỏ, còn info FT. ESP32 + HC-SR04 5V: ECHO GPIO = danger.
s2 I2C 5 V: ESP32 + LCD 1602 VCC 5V = i2c_pullup_5v; VCC 3V3 = undervolt.
s3 Dòng: F446 + 2 servo + L298N trên 5V USB: tab Nguồn đỏ khi dừng; Run quay servo = dòng trực tiếp tăng, có đỉnh;
   Stop = về số tĩnh.
s4 Nguồn vào + pin: ESP32 Li-ion 1S vào 3V3 = danger source_range; 4×AA vào 5V = hết danger, có battery_life;
   Run vài giây = giờ còn lại theo số đo; Undo/Redo một bước.
s5 Strap: KY-040 CLK → GPIO12 = strap_pin.
s6 Nhiều board: F446 + ESP32 nối 5V–5V (cả hai USB) = backfeed; ESP32 'Từ board khác' = tải cộng vào 5V của F446.
s7 Báo cáo: ví dụ 11_h1_battery: kết luận 'Sẽ lỗi', click mục chọn đúng linh kiện, Xuất Markdown (file thật), In.
s8 Lưu/mở: zip → tải lại → mở: vhal.json power + dây nguồn giống hệt; ví dụ 10/11 mở từ menu chạy được.
Dùng: python coordination/h1_accept_final.py <repo> - <out_dir>   (ONLY=s1,s2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src = open(_G3, encoding="utf-8").read()
exec(compile(_src[:_src.index("\n# ---------------------------------------------------------------- 1.")], _G3, "exec"))

PORT, CDP = 8031, 9481
URL = f"http://127.0.0.1:{PORT}/"
EX10 = os.path.join(REPO, "c-runtime", "examples", "nucleo_f446re", "10_h1_power_demo", "main.c")
CODE10 = open(EX10, encoding="utf-8").read()
BLINK = "void setup(){ pinMode(2, OUTPUT); }\nvoid loop(){ digitalWrite(2, HIGH); delay(200); digitalWrite(2, LOW); delay(200); }\n"

H4 = r"""
window.EL = () => S().electrical() || {items: [], rails: []};
window.items = () => (EL().items || []).map(i => ({level: i.level, code: i.code, node: i.node, slot: i.slot || null, pin: i.pin || null,
                                                    message: i.message, why: i.why, fix: i.fix}));
window.itemOf = (code, level) => items().find(i => i.code === code && (!level || i.level === level)) || null;
window.sysEl = () => (S().systemReport || {}).electrical || null;
window.sysItems = () => ((sysEl() || {}).items || []);
window.railRow = rail => (r => r ? {state: r.dataset.powerState, text: r.innerText} : null)(
  document.querySelector('#power-nodes-list [data-power-rail="' + rail + '"]'));
window.statusText = () => ($('status-detail') || {}).textContent || '';
window.elecSec = () => ($('inspector-electrical-section') || {}).innerText || '';
window.vhalOf = path => JSON.parse(S().files.get(path) || '{}');
'ok'
"""


async def load_h1(p):
    await load_helpers(p)
    await p.js(H4)


async def new_bench(p):
    await close_inspector(p)
    await click_el(p, "#btn-project-new")
    await asyncio.sleep(0.6)
    if await wait_for(p, "(m => m && !m.hidden)(document.querySelector('.modal-confirm:not([hidden])'))", 1):
        await key(p, "Enter")
    await wait_for(p, "nodes().length <= 1 && S().scene.instances.length === 0", 10)


async def first_board(p, board_sel, fx=0.36):
    d = await p.js(f"stageAt({fx}, 0.5)")
    await palette_drag(p, board_sel, (d["x"], d["y"]))
    await asyncio.sleep(0.6)
    await close_inspector(p)
    await fit(p, top=True)


async def open_inst(p, inst):
    xy = await inst_point(p, inst)
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.4)
    return await p.js("!$('studio-inspector').hidden")


async def pins(p, inst, mapping):
    """Mở bảng thuộc tính linh kiện, chọn chân từng vai trò trong ô select (bằng chuột)."""
    ok = await open_inst(p, inst)
    for role, pin in mapping.items():
        sel = f'#studio-inspector select[data-inspector-pin="{role}"]'
        ok = ok and await set_select(p, sel, pin)
        await asyncio.sleep(0.3)
    await close_inspector(p)
    return ok


async def board_inspector(p, node):
    xy = await body(p, node)
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.4)
    return await wait_for(p, "!!document.querySelector('#inspector-power-source')", 4)


async def elec_wait(p, cond, timeout=10):
    return await wait_for(p, cond, timeout)


# ---------------------------------------------------------------- 1. mức điện áp
async def s1(p):
    await new_bench(p)
    await first_board(p, '[data-board-id="nucleo_f446re"]')
    mb = await body(p, "main")
    sr = await drop_part(p, "hcsr04", (mb[0] + 170, mb[1] - 40))
    await fit(p, top=True)
    ok_pins = await pins(p, sr, {"trig": "PB12", "echo": "PA4"})
    await fit(p, top=True)
    w3 = await wire(p, sr, "vcc", "main", "3V3")
    st3 = await wait_for(p, "statusText().includes('ăn 3V3 của main') ? statusText() : null", 6)
    und = await elec_wait(p, "itemOf('undervolt', 'warning')")
    b3 = await pos(p, {"inst": sr, "badge": True})
    report("1. HC-SR04 VCC→3V3 (click chân 3D) -> thanh trạng thái 'ăn 3V3 của main', undervolt đúng câu, huy hiệu vàng",
           ok_pins and w3 and st3 and und and "4,5–5,5 V" in und["message"] and b3 and b3.get("visible")
           and b3.get("level") == "warning", {"status": await p.js("statusText()"), "und": und, "badge": b3})
    w5 = await wire(p, sr, "vcc", "main", "5V")
    dang = await elec_wait(p, "itemOf('overvolt_pin', 'danger')")
    b5 = await pos(p, {"inst": sr, "badge": True})
    if b5 and b5.get("visible"):
        await click(p, b5["x"], b5["y"])
        await asyncio.sleep(0.5)
    sec = await p.js("elecSec()")
    await shot(p, "h1_1_red_badge.png")
    report("1. VCC→5V + ECHO PA4 -> huy hiệu đỏ overvolt_pin; click huy hiệu -> bảng thuộc tính có câu + Vì sao + Cách sửa",
           w5 and dang and dang["pin"] == "PA4" and b5 and b5.get("level") == "danger" and "PA4" in sec
           and "Vì sao" in sec and "Cách sửa" in sec, {"item": dang, "badge": b5, "sec": sec[:300]})
    await close_inspector(p)
    await pins(p, sr, {"echo": "PA8"})
    ft = await elec_wait(p, "!itemOf('overvolt_pin', 'danger') && itemOf('overvolt_pin', 'info')")
    b8 = await pos(p, {"inst": sr, "badge": True})
    report("1. Đổi ECHO → PA8 (FT) -> hết danger + hết huy hiệu, còn info 'PA8 chịu 5 V (FT)'",
           ft and "FT" in ft["message"] and not (b8 or {}).get("visible"), {"ft": ft, "badge": b8})
    # ESP32: mọi GPIO tối đa 3,6 V
    await new_bench(p)
    await first_board(p, '[data-board-id^="esp32"]')
    eb = await body(p, "main")
    sr = await drop_part(p, "hcsr04", (eb[0] + 160, eb[1] - 40))
    await fit(p, top=True)
    await pins(p, sr, {"trig": "GPIO13", "echo": "GPIO14"})
    await fit(p, top=True)
    await wire(p, sr, "vcc", "main", "5V")
    d = await elec_wait(p, "itemOf('overvolt_pin', 'danger')")
    report("1. ESP32 + HC-SR04 5V: ECHO → GPIO14 -> danger (ESP32 tối đa 3,6 V)",
           d and d["pin"] == "GPIO14" and "3,6 V" in d["why"], d)


# ---------------------------------------------------------------- 2. I2C kéo lên 5 V
async def s2(p):
    await new_bench(p)
    await first_board(p, '[data-board-id^="esp32"]')
    eb = await body(p, "main")
    lcd = await drop_part(p, "lcd1602", (eb[0] + 190, eb[1] + 40))
    STATE["lcd"] = lcd
    await fit(p, top=True)
    await pins(p, lcd, {"sda": "GPIO21", "scl": "GPIO22"})
    await fit(p, top=True)
    await wire(p, lcd, "vcc", "main", "5V")
    w = await elec_wait(p, "itemOf('i2c_pullup_5v', 'warning')")
    report("2. ESP32 + LCD 1602 VCC→5V -> i2c_pullup_5v (warning) nêu GPIO21/22", w and "GPIO2" in w["message"], w)
    await wire(p, lcd, "vcc", "main", "3V3")
    u = await elec_wait(p, "itemOf('undervolt') && !itemOf('i2c_pullup_5v') ? itemOf('undervolt') : null")
    report("2. VCC→3V3 -> undervolt 'chữ rất mờ', hết cảnh báo kéo lên 5 V", u and "mờ" in u["message"], u)


# ---------------------------------------------------------------- 3. dòng: tĩnh + trực tiếp
async def s3(p):
    await new_bench(p)
    await first_board(p, '[data-board-id="nucleo_f446re"]')
    mb = await body(p, "main")
    s0 = await drop_part(p, "servo", (mb[0] + 170, mb[1] - 70))
    s1_ = await drop_part(p, "servo", (mb[0] + 170, mb[1] + 10))
    mo = await drop_part(p, "motor", (mb[0] - 170, mb[1] + 40))
    await fit(p, top=True)
    ok = await pins(p, s0, {"pin": "PA11"}) and await pins(p, s1_, {"pin": "PA9"}) \
        and await pins(p, mo, {"in1": "PC0", "in2": "PC1"})
    await fit(p, top=True)
    ws_ = [await wire(p, i, "vcc", "main", "5V") for i in (s0, s1_, mo)]
    await click_el(p, "#dock-tab-power")
    await asyncio.sleep(0.6)
    row = await wait_for(p, "(r => r && r.state === 'over' ? r : null)(railRow('5V'))", 10)
    ro = await elec_wait(p, "itemOf('rail_over')")
    await shot(p, "h1_3_power_static.png")
    report("3. F446 + 2 servo + L298N, VCC→5V bằng click -> rail_over (warning) và tab Nguồn: 5V đỏ, > 300 mA",
           ok and all(ws_) and row and ro and ro["level"] == "warning" and "300 mA" in row["text"], {"row": row, "item": ro})
    await paste_code(p, "main", CODE10)
    await click_el(p, "#btn-dock-toggle")
    run = await run_all(p, ["main"], 240)
    samples = []
    t0 = time.monotonic()
    while run and time.monotonic() - t0 < 7:
        st = await p.js("(s => s && (s.rails || []).find(r => r.rail === '5V') || null)(window.__vhalPower.status('main'))")
        if st:
            samples.append((round(st["ma"]), round(st["peak_ma"]), st["state"]))
        await asyncio.sleep(0.25)
    await click_el(p, "#dock-tab-power")
    await asyncio.sleep(0.4)
    badge = await p.js("($('power-mode-badge') || {}).textContent || ''")
    await shot(p, "h1_3_power_live.png")
    await stop_all(p, ["main"])
    await asyncio.sleep(1.0)
    after = await p.js("({live: window.__vhalPower.status('main'), badge: ($('power-mode-badge') || {}).textContent || ''})")
    vals = {s[0] for s in samples}
    report("3. Run (servo quay qua lại) -> dòng trực tiếp đổi theo servo, đỉnh > 300 mA; Stop -> về ước lượng tĩnh",
           bool(run and len(vals) >= 2 and max(s[1] for s in samples) > 300
                and ("Live" in badge or "trực tiếp" in badge.lower()) and not after["live"] and "tĩnh" in after["badge"]),
           {"run": run, "samples": samples[:12], "badge": badge, "after": after,
            "log": (await p.js("$('compiler-log').textContent"))[-300:]})


# ---------------------------------------------------------------- 4. nguồn vào + pin
async def s4(p):
    await new_bench(p)
    await first_board(p, '[data-board-id^="esp32"]')
    has = await board_inspector(p, "main")
    opts = await p.js("[...document.querySelectorAll('#inspector-power-source option')].map(o => o.value)")
    await set_select(p, "#inspector-power-source", "battery")
    await wait_for(p, "!!document.querySelector('#inspector-power-battery-kind')", 4)
    pins_ = await p.js("[...document.querySelectorAll('#inspector-power-pin option')].map(o => o.value)")
    await set_select(p, "#inspector-power-battery-kind", "liion1s")
    await asyncio.sleep(0.4)
    await set_select(p, "#inspector-power-pin", "3V3")
    d = await elec_wait(p, "itemOf('source_range', 'danger')")
    report("4. Bảng thuộc tính board ESP32 -> Nguồn: USB/Pin/Adapter/Từ board khác; chân cắm chỉ 5V, 3V3; "
           "Li-ion 1S vào 3V3 -> danger 'vượt 3,6 V'",
           has and set(opts) == {"usb", "battery", "adapter", "link"} and set(pins_) == {"5V", "3V3"} and d
           and "3,6 V" in d["message"], {"opts": opts, "pins": pins_, "item": d})
    await set_select(p, "#inspector-power-battery-kind", "aa4")
    await asyncio.sleep(0.4)
    await set_select(p, "#inspector-power-pin", "5V")
    ok = await elec_wait(p, "!itemOf('source_range', 'danger') && itemOf('battery_life') ? itemOf('battery_life') : null")
    pw = await p.js("vhalOf('vhal.json').power || null")
    report("4. 4×AA vào 5V -> hết danger, có battery_life (giờ); vhal.json → power ghi đúng",
           ok and "giờ" in ok["message"] and pw and pw.get("source") == "battery" and pw.get("pin") == "5V"
           and (pw.get("battery") or {}).get("kind") == "aa4", {"item": ok, "power": pw})
    await close_inspector(p)
    await key(p, "z", ctrl=True)
    u = await p.js("vhalOf('vhal.json').power || null")
    await key(p, "y", ctrl=True)
    r = await p.js("vhalOf('vhal.json').power || null")
    report("4. Ctrl+Z một bước -> chân về 3V3; Ctrl+Y -> lại 5V", (u or {}).get("pin") == "3V3" and (r or {}).get("pin") == "5V",
           {"undo": u, "redo": r})
    await paste_code(p, "main", BLINK)
    await click_el(p, "#btn-dock-toggle")
    run = await run_all(p, ["main"], 240)
    bat = await wait_for(p, "(s => s && s.battery && s.battery.hours_left ? s.battery : null)(window.__vhalPower.status('main'))", 15)
    await asyncio.sleep(2.5)
    bat2 = await p.js("(s => s && s.battery)(window.__vhalPower.status('main'))")
    await click_el(p, "#dock-tab-power")
    await asyncio.sleep(0.4)
    box = await p.js("(document.querySelector('#power-nodes-list .power-battery-box') || {}).innerText || ''")
    await stop_all(p, ["main"])
    report("4. Run -> power_status có pin: giờ còn lại theo dòng đo, mAh đã dùng tăng; tab Nguồn hiện pin",
           run and bat and bat2 and bat2["used_mah"] > bat["used_mah"] and bat2["hours_left"] > 0 and "4×AA" in box,
           {"bat": bat, "bat2": bat2, "box": box})


# ---------------------------------------------------------------- 5. strap
async def s5(p):
    await new_bench(p)
    await first_board(p, '[data-board-id^="esp32"]')
    eb = await body(p, "main")
    enc = await drop_part(p, "encoder", (eb[0] + 170, eb[1] + 20))
    await fit(p, top=True)
    await pins(p, enc, {"clk": "GPIO12", "dt": "GPIO27"})
    await fit(p, top=True)
    await wire(p, enc, "vcc", "main", "3V3")
    s = await elec_wait(p, "itemOf('strap_pin')")
    report("5. KY-040 CLK → GPIO12 -> strap_pin 'flash 1,8 V và không khởi động'", s and "1,8 V" in s["message"], s)


# ---------------------------------------------------------------- 6. nhiều board
async def s6(p):
    await new_bench(p)
    await first_board(p, '[data-board-id="nucleo_f446re"]', 0.33)
    e = await p.js("stageAt(0.7, 0.5)")
    await add_board(p, '[data-board-id^="esp32"]', (e["x"], e["y"]))
    await fit(p, top=True)
    eb = await body(p, "esp32_1")
    sv = await drop_part(p, "servo", (eb[0] + 150, eb[1] + 60))
    await fit(p, top=True)
    await pins(p, sv, {"pin": "GPIO18"})
    await fit(p, top=True)
    c = [await link_pin(p, "main", "5V", "esp32_1", "5V"), await link_pin(p, "main", "GND", "esp32_1", "GND")]
    await sys_settled(p)
    bf = await wait_for(p, "sysItems().find(i => i.code === 'backfeed') || null", 10)
    report("6. F446 + ESP32 nối 5V–5V + GND bằng click (cả hai USB) -> backfeed 'hai cổng USB'",
           all(c) and bf and "hai cổng USB" in bf["message"], {"clicks": c, "item": bf, "links": await p.js("sysLinks()")})
    await board_inspector(p, "esp32_1")
    await set_select(p, "#inspector-power-source", "link")
    await close_inspector(p)
    ok = await wait_for(p, "(e => e && !sysItems().some(i => i.code === 'backfeed') && "
                           "((e.nodes || []).find(n => n.node === 'main') || {rails: []}).rails.find(r => r.rail === '5V')"
                           ".parts.some(x => x.slot === 'node:esp32_1') ? e : null)(sysEl())", 10)
    await click_el(p, "#dock-tab-power")
    await asyncio.sleep(0.5)
    txt = await p.js("($('power-nodes-list') || {}).innerText || ''")
    await shot(p, "h1_6_link.png")
    report("6. ESP32 đặt 'Từ board khác' -> hết backfeed; tải ESP32 (board esp32_1) cộng vào 5V của main, tab Nguồn hiện",
           ok and "esp32_1" in txt, {"txt": txt[:400]})


# ---------------------------------------------------------------- 7. báo cáo
async def s7(p):
    await new_bench(p)
    await click_el(p, "#btn-samples-menu")
    item = await p.js("rectOf([...document.querySelectorAll('#samples-examples-list .studio-menu-item, #samples-examples-list button')]"
                      ".find(b => b.textContent.includes('11_h1_battery') || (b.dataset.exampleName || '').includes('11_h1_battery')))")
    if item:
        await click(p, item["x"], item["y"], canvas=False)
    opened = await wait_for(p, "S().scene.instances.length === 3", 20)
    await asyncio.sleep(1.0)
    await click_el(p, "#btn-feasibility-report")
    rep = await wait_for(p, "(r => r && r.verdict ? r : null)(window.__vhalReport.data())", 15)
    body_t = await p.js("($('feasibility-body') || {}).innerText || ''")
    await shot(p, "h1_7_report.png")
    report("7. Mở ví dụ 11_h1_battery từ menu, nút Báo cáo khả thi -> 'Sẽ lỗi', có overvolt_supply, battery_life, câu ước lượng",
           opened and rep and rep["verdict"] == "fail" and {"overvolt_supply", "battery_life"} <= {i["code"] for i in rep["items"]}
           and "ước lượng" in body_t.lower(), {"verdict": rep and rep["verdict"], "body": body_t[:400]})
    btn = await p.js("rectOf(document.querySelector('#feasibility-body [data-report-slot=\"leds.0\"]'))")
    if btn:
        await click(p, btn["x"], btn["y"], canvas=False)
        await asyncio.sleep(0.6)
    sel = await p.js("({id: S().selectedInstanceId, modal: $('feasibility-modal').hidden})")
    report("7. Click mục 'relay' trong báo cáo -> đóng báo cáo, chọn đúng linh kiện relay quạt", btn and sel["id"] == "fan" and sel["modal"], sel)
    await close_inspector(p)
    dl = os.path.abspath(os.path.join(OUT, "dl"))
    os.makedirs(dl, exist_ok=True)
    for f in os.listdir(dl):
        os.remove(os.path.join(dl, f))
    await p.cmd("Browser.setDownloadBehavior", behavior="allow", downloadPath=dl)
    await click_el(p, "#btn-feasibility-report")
    await wait_for(p, "!$('feasibility-modal').hidden", 5)
    await click_el(p, "#btn-report-export-md")
    got = None
    for _ in range(40):
        fs = [f for f in os.listdir(dl) if f.endswith(".md")]
        if fs:
            got = open(os.path.join(dl, fs[0]), encoding="utf-8").read()
            break
        await asyncio.sleep(0.25)
    report("7. Xuất Markdown -> tải file bao_cao_kha_thi.md có kết luận, bảng nguồn, các mục, ghi chú ước lượng",
           got and "**Kết luận:** Sẽ lỗi" in got and "| 5V |" in got and "## Nguy hiểm" in got and "ước lượng" in got,
           {"files": os.listdir(dl), "md": (got or "")[:500]})
    n0 = len([t for t in __import__("httpx").get(f"http://127.0.0.1:{CDP}/json", timeout=1).json() if t["type"] == "page"])
    await click_el(p, "#btn-report-print")
    await asyncio.sleep(1.5)
    pages = [t for t in __import__("httpx").get(f"http://127.0.0.1:{CDP}/json", timeout=1).json() if t["type"] == "page"]
    sheet = await p.js("(document.querySelector('#feasibility-print-sheet') || {}).textContent || ''")
    report("7. In / PDF -> mở trang HTML in được (cửa sổ mới) có tiêu đề báo cáo", len(pages) > n0 or "Báo cáo khả thi" in sheet,
           {"pages": len(pages), "before": n0, "sheet": sheet[:120]})
    await key(p, "Escape")
    await close_inspector(p)


# ---------------------------------------------------------------- 8. lưu/mở
async def s8(p):
    await close_inspector(p)
    if not await p.js("S().scene.instances.length === 3 && !!vhalOf('vhal.json').power"):
        await s7_open(p)
    want = await p.js("({files: filesObj(), power: vhalOf('vhal.json').power, wires: (JSON.parse(S().files.get('scene.json')).wires || [])})")
    b = await p.js("window.__vhalProjectDebug.exportZipBytes()")
    zpath = os.path.join(OUT, "h1.zip")
    open(zpath, "wb").write(bytes(b))
    await p.cmd("Page.reload", ignoreCache=False)
    await asyncio.sleep(2)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio"
                      " && document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))", 60)
    await load_h1(p)
    doc = await p.cmd("DOM.getDocument")
    node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
    await p.cmd("DOM.setFileInputFiles", files=[os.path.abspath(zpath)], nodeId=node["nodeId"])
    await wait_for(p, "S().scene.instances.length === 3 && !!vhalOf('vhal.json').power", 20)
    await asyncio.sleep(1.5)
    got = await p.js("({files: filesObj(), power: vhalOf('vhal.json').power, wires: (JSON.parse(S().files.get('scene.json')).wires || [])})")
    diff = sorted(k for k in set(want["files"]) | set(got["files"]) if k != "scene.json" and want["files"].get(k) != got["files"].get(k))
    report("8. Xuất zip -> tải lại -> mở: mọi file giống hệt, vhal.json → power và dây nguồn trong scene.json giữ nguyên",
           not diff and got["power"] == want["power"] and got["wires"] == want["wires"], {"diff": diff, "power": got["power"]})
    el = await wait_for(p, "(e => e && (e.items || []).length ? e : null)(S().electrical())", 10)
    report("8. Sau khi mở lại, báo cáo điện tính lại như trước (battery_life, overvolt_supply)",
           el and {"battery_life", "overvolt_supply"} <= {i["code"] for i in el["items"]}, [i["code"] for i in (el or {}).get("items", [])])


async def s7_open(p):
    await click_el(p, "#btn-samples-menu")
    item = await p.js("rectOf([...document.querySelectorAll('#samples-examples-list .studio-menu-item, #samples-examples-list button')]"
                      ".find(b => b.textContent.includes('11_h1_battery') || (b.dataset.exampleName || '').includes('11_h1_battery')))")
    if item:
        await click(p, item["x"], item["y"], canvas=False)
    await wait_for(p, "S().scene.instances.length === 3", 20)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio"
                      " && document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))", 60)
    await load_h1(p)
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


_run_src = _src[_src.index("\ndef run():"):_src.rindex("\nrun()")]
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-h1acc-"), _G3, "exec"))
run()

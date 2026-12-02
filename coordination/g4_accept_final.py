"""Nghiệm thu G4a (PROJECT_SPEC 27.6) + G4b (28.6) bằng chuột/phím thật của CDP.
G4a  s1 bàn trống 2 ESP32: MAC khác nhau trong bảng thuộc tính, nút chép đúng định dạng.
     s2 ví dụ 05_espnow từ menu: Run, WiFi.macAddress() in đúng MAC; nhấn nút remote -> LED hub đảo, callback OK, Bus OK.
     s3 broadcast: biến trở remote -> servo hub; DHT sensor 35 °C -> hub in nhiệt độ.
     s4 thất bại như thật: Stop hub -> FAIL 'đang dừng'; remote kênh 6 -> FAIL nêu hai kênh; sai MAC -> cảnh báo + FAIL.
     s5 mã hóa: cùng LMK -> nhận; đổi LMK hub -> FAIL 'khóa LMK'.
     s6 Firmware thật cho node ESP-NOW -> 409.
G4b  s7 ví dụ 06_wifi_mqtt: 3 board vào PhongLab .11–.13 (bảng thuộc tính), MQTT lab/temp ở tab Mạng.
     s8 TCP + HTTP: fan GET http://display.local/ -> trang HTML; UDP 'hello' tới fan; example.com -> bị chặn đúng câu.
     s9 Stop display -> fan GET lỗi; Run lại display -> cùng IP, GET lại được; Firmware thật -> 409.
Dùng: python coordination/g4_accept_final.py <repo> - <out_dir>   (ONLY=s1,s2 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src = open(_G3, encoding="utf-8").read()
exec(compile(_src[:_src.index("\n# ---------------------------------------------------------------- 1.")], _G3, "exec"))

PORT, CDP = 8033, 9483
URL = f"http://127.0.0.1:{PORT}/"
EX5 = os.path.join(REPO, "c-runtime", "examples_multi", "05_espnow")
EX6 = os.path.join(REPO, "c-runtime", "examples_multi", "06_wifi_mqtt")
rd = lambda *a: open(os.path.join(*a), encoding="utf-8").read()     # noqa: E731
HUB, REMOTE = rd(EX5, "hub.ino"), rd(EX5, "remote", "remote.ino")
FAN = rd(EX6, "fan", "fan.ino")
EMU_ESPNOW = "ESP-NOW hiện chỉ chạy ở Mô phỏng nhanh"
LMK = '"LMK_vhal_test_01"'

H5 = r"""
window.radio = n => (window.__vhalRadio && window.__vhalRadio.status(n)) || null;
window.netst = n => (window.__vhalNet && window.__vhalNet.status(n)) || null;
window.espItems = () => (window.__vhalBus && window.__vhalBus.items('espnow')) || [];
window.gpio0 = n => (g => g.length ? g[g.length - 1].val : null)(__rx.filter(m => m.type === 'gpio' && m.pin === 0 && (m.node || 'main') === n));
'ok'
"""


async def paste_code(p, node, code):
    """Như g2.paste_code, nhưng node ở thư mục gốc nhận theo dir "" của system.json (VD 'hub'), không cứ tên 'main'."""
    xy = await body(p, node)
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.4)
    xy = await body(p, node)
    await uncover(p, xy[0], xy[1])
    await mouse(p, "mouseMoved", xy[0], xy[1], "none")
    for c in (1, 2):
        await mouse(p, "mousePressed", xy[0], xy[1], "left", 1, c)
        await mouse(p, "mouseReleased", xy[0], xy[1], "left", 0, c)
    await asyncio.sleep(0.6)
    active = await p.js("(t => t ? t.dataset.path : null)(document.querySelector('#editor-tabs .editor-tab.active'))")
    d = await p.js(f"(n => n ? n.dir : null)(nodes().find(n => n.id === {json.dumps(node)}))")
    mine = active and ((d == "" and "/" not in active) or (d and active.startswith(d + "/")))
    print(f"  double-click board {node} (dir {d!r}): tab = {active}", flush=True)
    if not mine:
        print(f"  !! tab không thuộc {node}, không dán", flush=True)
        return None
    await p.js(f"(e => {{ e.focus(); e.value = {json.dumps(code)}; e.dispatchEvent(new Event('input')); }})($('code-editor'))")
    await asyncio.sleep(0.6)
    return active


async def load_g4(p):
    await load_helpers(p)
    await p.js(H5)


async def open_ex(p, name, n_nodes):
    await close_inspector(p)
    await click_el(p, "#btn-samples-menu")
    item = await p.js("rectOf([...document.querySelectorAll('#samples-examples-list .studio-menu-item, #samples-examples-list button')]"
                      f".find(b => b.textContent.includes({json.dumps(name)}) || (b.dataset.exampleName || '').includes({json.dumps(name)})))")
    if item:
        await click(p, item["x"], item["y"], canvas=False)
    ok = await wait_for(p, f"nodes().length === {n_nodes}", 25)
    await asyncio.sleep(1.2)
    await fit(p, top=True)
    return bool(item and ok)


async def board_insp(p, node):
    xy = await body(p, node)
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.6)
    return await p.js("insp()")


async def ser_wait(p, node, text, timeout=10):
    return await wait_for(p, f"serOf({json.dumps(node)}).includes({json.dumps(text)})", timeout)


# ================================================================ G4a
async def s1(p):
    await close_inspector(p)
    await click_el(p, "#btn-project-new")
    await asyncio.sleep(0.6)
    d = await p.js("stageAt(0.33, 0.5)")
    await palette_drag(p, '[data-board-id^="esp32"]', (d["x"], d["y"]))
    await asyncio.sleep(0.6)
    await close_inspector(p)
    e = await p.js("stageAt(0.7, 0.5)")
    await add_board(p, '[data-board-id^="esp32"]', (e["x"], e["y"]))
    await fit(p, top=True)
    sysm = await wait_for(p, "(r => r && r.nodes && r.nodes.length === 2 && r.nodes.every(n => n.mac) ? "
                             "Object.fromEntries(r.nodes.map(n => [n.id, n.mac])) : null)(S().systemReport)", 10)
    i1 = await board_insp(p, "main")
    await close_inspector(p)
    i2 = await board_insp(p, "esp32_1")
    await click_el(p, "#btn-copy-mac-code")
    code = await p.js("(window.__vhalRadio.lastCopied && window.__vhalRadio.lastCopied()) || null")
    await click_el(p, "#btn-copy-mac-str")
    txt = await p.js("(window.__vhalRadio.lastCopied && window.__vhalRadio.lastCopied()) || null")
    await close_inspector(p)
    m2 = (sysm or {}).get("esp32_1", "")
    want_code = "{" + ", ".join("0x" + b for b in m2.split(":")) + "}" if m2 else None
    report("1. Bàn trống 2 ESP32 -> MAC khác nhau trong bảng thuộc tính; nút chép ra '{0x24, …}' và '24:0A:…'",
           sysm and len(set(sysm.values())) == 2 and sysm["main"] in i1["body"] and m2 in i2["body"]
           and code == want_code and txt == m2, {"sys": sysm, "code": code, "txt": txt})


async def s2(p):
    ok = await open_ex(p, "05_espnow", 3)
    macs = await p.js("Object.fromEntries((S().systemReport.nodes || []).map(n => [n.id, n.mac]))")
    STATE["macs"] = macs
    await click_el(p, "#btn-dock-toggle")
    run = await run_all(p, ["hub", "remote", "sensor"], 300)
    m = await ser_wait(p, "hub", f"MAC hub: {macs.get('hub')}", 20)
    report("2. Ví dụ 05_espnow từ menu, Run tất cả -> Serial hub in 'MAC hub: …' đúng MAC của node",
           ok and run and m, {"macs": macs, "hub": (await p.js("serOf('hub')"))[:200]})
    led0 = await p.js("gpio0('hub')")
    await press_inst(p, "btn0")
    c1 = await ser_wait(p, "hub", "LENH 1 -> LED BAT", 8)
    cb = await ser_wait(p, "remote", f"Gui toi {macs.get('hub')}: OK", 5)
    led1 = await p.js("gpio0('hub')")
    await open_bus_tab(p)
    await set_select(p, "#bus-select", "espnow")
    await asyncio.sleep(0.8)
    pk = await p.js("espItems().filter(i => i.from === 'remote' && (i.to || []).includes('hub') && i.ok).slice(-1)[0] || null")
    rows = await p.js("busRows().slice(-3)")
    await shot(p, "g4_2_bus.png")
    await click_el(p, "#btn-dock-toggle")
    report("2. Nhấn nút 3D của remote -> hub 'LENH 1 -> LED BAT', LED hub đổi, callback remote OK, tab Bus espnow có gói OK",
           c1 and cb and led1 == 1 and led0 != 1 and pk, {"led": [led0, led1], "pkt": pk, "rows": rows,
                                                        "remote": (await p.js("serOf('remote')"))[-200:]})


async def s3(p):
    await close_inspector(p)
    xy = await inst_point(p, "pot0")
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.5)
    v = await slider_to(p, "#inspector-live-controls .adc-slider", 4095)
    await close_inspector(p)
    sv = await wait_for(p, "(v => v >= 2300 ? v : null)(servoOf('hub'))", 8)
    report("3. Kéo biến trở remote lên tối đa -> broadcast 'P' -> servo hub quay tới ~180°", sv, {"slider": v, "servo": await p.js("servoOf('hub')")})
    xy = await inst_point(p, "dht0")
    await click(p, xy[0], xy[1])
    await asyncio.sleep(0.5)
    t = await slider_to(p, "#dht-temp-slider", 35)
    await close_inspector(p)
    h = await wait_for(p, "(m => m ? m[0] : null)(serOf('hub').match(/Nhiet do tu sensor: 3[4-6]\\.\\d C/))", 8)
    report("3. Kéo DHT của sensor lên 35 °C -> broadcast 'T' -> hub in 'Nhiet do tu sensor: 35…'", h, {"slider": t, "hub": (await p.js("serOf('hub')"))[-200:]})


async def s4(p):
    macs = STATE["macs"]
    ok = await ctx(p, "hub", "Stop board này")
    await wait_for(p, "nst('hub') !== 'running'", 15)
    await press_inst(p, "btn0")
    f = await ser_wait(p, "remote", f"Gui toi {macs['hub']}: FAIL", 6)
    r = await wait_for(p, "(s => s && /đang dừng/.test(s.last_fail || '') ? s : null)(radio('remote'))", 6)
    i = await board_insp(p, "remote")
    await close_inspector(p)
    report("4. Stop hub (chuột phải) -> nhấn nút remote -> callback FAIL, last_fail 'hub đang dừng' trong bảng thuộc tính remote",
           ok and f and r and "đang dừng" in i["body"], {"radio": r, "insp": i["body"][-300:]})
    await restart_node(p, "hub")
    await paste_code(p, "remote", REMOTE.replace("WiFi.mode(WIFI_STA);", "WiFi.mode(WIFI_STA);\n  WiFi.setChannel(6);"))
    await click_el(p, "#btn-dock-toggle")
    await restart_node(p, "remote")
    await asyncio.sleep(1.0)
    await press_inst(p, "btn0")
    f = await ser_wait(p, "remote", f"Gui toi {macs['hub']}: FAIL", 8)
    r = await wait_for(p, "(s => s && /kênh 6/.test(s.last_fail || '') && /kênh 1/.test(s.last_fail || '') ? s : null)(radio('remote'))", 6)
    report("4. Remote WiFi.setChannel(6) -> hub không nhận, FAIL, last_fail nêu kênh 1 và kênh 6", f and r, {"radio": await p.js("radio('remote')")})
    bad = REMOTE.replace("0x65, 0xAC, 0xF0", "0xAA, 0xBB, 0xCC")
    await paste_code(p, "remote", bad)
    await click_el(p, "#btn-dock-toggle")
    w = await wait_for(p, "(S().systemReport.warnings || []).find(w => w.includes('24:0A:C4:AA:BB:CC')) || null", 10)
    await restart_node(p, "remote")
    await asyncio.sleep(1.0)
    await press_inst(p, "btn0")
    f = await ser_wait(p, "remote", "Gui toi 24:0A:C4:AA:BB:CC: FAIL", 8)
    r = await wait_for(p, "(s => s && /không có board nào ở MAC 24:0A:C4:AA:BB:CC/.test(s.last_fail || '') ? s : null)(radio('remote'))", 6)
    report("4. Sai HUB_MAC -> cảnh báo runtime nêu MAC sai + MAC các board; nhấn nút -> FAIL 'không có board nào ở MAC …'",
           w and macs["hub"] in w and f and r, {"warn": w, "radio": await p.js("radio('remote')")})


async def s5(p):
    macs = STATE["macs"]
    rm = "{" + ", ".join("0x" + b for b in macs["remote"].split(":")) + "}"
    enc_remote = REMOTE.replace("addPeer(HUB_MAC);", "{ esp_now_peer_info_t q = {}; memcpy(q.peer_addr, HUB_MAC, 6); q.encrypt = true;\n"
                                f"    memcpy(q.lmk, {LMK}, 16); esp_now_add_peer(&q); }}")
    def enc_hub(lmk):
        return HUB.replace("esp_now_register_recv_cb(onRecv);",
                           "esp_now_register_recv_cb(onRecv);\n  { esp_now_peer_info_t q = {}; uint8_t rm[] = " + rm + ";\n"
                           f"    memcpy(q.peer_addr, rm, 6); q.encrypt = true; memcpy(q.lmk, {lmk}, 16); esp_now_add_peer(&q); }}")
    await paste_code(p, "remote", enc_remote)
    await paste_code(p, "hub", enc_hub(LMK))
    await click_el(p, "#btn-dock-toggle")
    await restart_node(p, "hub")
    await restart_node(p, "remote")
    await asyncio.sleep(1.0)
    n0 = await p.js("(serOf('hub').match(/LENH/g) || []).length")
    await press_inst(p, "btn0")
    ok = await wait_for(p, f"(serOf('hub').match(/LENH/g) || []).length > {n0}", 8)
    cb = await ser_wait(p, "remote", f"Gui toi {macs['hub']}: OK", 5)
    report("5. Mã hóa: remote + hub cùng LMK -> hub nhận lệnh, callback OK", ok and cb,
           {"hub": (await p.js("serOf('hub')"))[-300:], "remote": (await p.js("serOf('remote')"))[-300:],
            "radio": [await p.js("radio('remote')"), await p.js("radio('hub')")],
            "cfg": await p.js("__rx.filter(m => m.type === 'espnow_cfg').slice(-4)"),
            "pkts": await p.js("espItems().slice(-3)")})
    await paste_code(p, "hub", enc_hub('"LMK_khac_nhau_99"'))
    await click_el(p, "#btn-dock-toggle")
    await restart_node(p, "hub")
    await asyncio.sleep(1.0)
    n0 = await p.js("(serOf('hub').match(/LENH/g) || []).length")
    await press_inst(p, "btn0")
    f = await ser_wait(p, "remote", f"Gui toi {macs['hub']}: FAIL", 8)
    r = await wait_for(p, "(s => s && /LMK/.test(s.last_fail || '') ? s : null)(radio('remote'))", 6)
    none = await p.js(f"(serOf('hub').match(/LENH/g) || []).length === {n0}")
    report("5. Đổi LMK của hub -> hub không nhận, FAIL, last_fail 'khóa LMK … ≠ …'", f and r and none, {"radio": await p.js("radio('remote')")})


async def s6(p):
    await stop_all(p, ["hub", "remote", "sensor"])
    xy = await body(p, "hub")
    await click(p, xy[0], xy[1])
    e = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    ok = await ctx(p, "hub", "Run board này")
    msg = await wait_for(p, f"document.body.innerText.includes({json.dumps(EMU_ESPNOW)})", 30)
    report("6. Hub dùng ESP-NOW chọn Firmware thật -> Run bị từ chối, câu 409", e and ok and msg and await p.js("nst('hub') !== 'running'"),
           {"menu": ok})
    xy = await body(p, "hub")
    await click(p, xy[0], xy[1])
    await set_select(p, "#inspector-node-engine", "native")
    await close_inspector(p)


# ================================================================ G4b
async def s7(p):
    ok = await open_ex(p, "06_wifi_mqtt", 3)
    await click_el(p, "#btn-dock-toggle")
    run = await run_all(p, ["sensor", "fan", "display"], 300)
    ips = await wait_for(p, "(o => Object.values(o).every(Boolean) ? o : null)(Object.fromEntries(['sensor', 'fan', 'display']"
                            ".map(n => [n, (s => s && s.state === 'connected' ? s.ip : null)(netst(n))])))", 30)
    i = await board_insp(p, "display")
    await close_inspector(p)
    report("7. Ví dụ 06 từ menu, Run -> 3 board vào PhongLab 192.168.4.11/12/13; bảng thuộc tính display ghi 'PhongLab' + IP",
           ok and run and ips == {"sensor": "192.168.4.11", "fan": "192.168.4.12", "display": "192.168.4.13"}
           and "PhongLab" in i["body"] and "192.168.4.13" in i["body"], {"ips": ips, "insp": i["body"][-300:]})
    await click_el(p, "#dock-tab-network")
    await asyncio.sleep(0.8)
    m = await wait_for(p, "(window.__vhalNet.mqtt() || []).find(x => x.topic === 'lab/temp' && x.client === 'sensor') || null", 12)
    vis = await p.js("(($('network-panel') || {}).innerText || '').includes('lab/temp')")
    await shot(p, "g4_7_network.png")
    await click_el(p, "#btn-dock-toggle")
    report("7. Tab Mạng hiện tin MQTT lab/temp do sensor publish", m and vis, m)


FAN_HTTP = FAN.replace("#include <PubSubClient.h>", "#include <PubSubClient.h>\n#include <HTTPClient.h>").replace(
    "  delay(10);\n}", """  static unsigned long lastGet = 0;
  if (millis() - lastGet >= 3000) {
    lastGet = millis();
    HTTPClient http;
    http.begin("http://display.local/");
    int code = http.GET();
    String b = http.getString();
    Serial.printf("GET display: %d %s\\n", code, b.indexOf("Phong Lab") >= 0 ? "co trang" : "khong");
    http.end();
    static bool once = false;
    if (!once) {
      once = true;
      WiFiClient c;
      Serial.printf("example.com: %s\\n", c.connect("example.com", 80) ? "noi duoc" : "bi chan");
    }
  }
  delay(10);
}""")


async def s8(p):
    await paste_code(p, "fan", FAN_HTTP)
    await click_el(p, "#btn-dock-toggle")
    await restart_node(p, "fan")
    get = await ser_wait(p, "fan", "GET display: 200 co trang", 20)
    report("8. TCP + HTTP: fan HTTPClient GET http://display.local/ -> 200 + trang HTML của WiFiServer display", get,
           (await p.js("serOf('fan')"))[-300:])
    udp = await ser_wait(p, "fan", "UDP tu 192.168.4.13: hello from display", 12)
    report("8. UDP: broadcast 'hello from display' tới cổng 4210 -> fan nhận kèm IP nguồn 192.168.4.13", udp, (await p.js("serOf('fan')"))[-300:])
    blk = await ser_wait(p, "fan", "example.com: bi chan", 10)
    socks = await p.js("(s => s && s.socks)(netst('fan'))")
    report("8. Mặc định không ra Internet: WiFiClient tới example.com -> bị chặn", blk, {"socks": socks})


async def s9(p):
    ok = await ctx(p, "display", "Stop board này")
    await wait_for(p, "nst('display') !== 'running'", 15)
    n0 = await p.js("(serOf('fan').match(/GET display: 200/g) || []).length")
    bad = await wait_for(p, "/GET display: -\\d+ khong/.test(serOf('fan')) ? true : null", 15)
    report("9. Stop display -> fan GET lỗi (không kết nối được)", ok and bad, (await p.js("serOf('fan')"))[-200:])
    again = await restart_node(p, "display")
    ip = await wait_for(p, "(s => s && s.state === 'connected' ? s.ip : null)(netst('display'))", 30)
    back = await wait_for(p, f"(serOf('fan').match(/GET display: 200/g) || []).length > {n0}", 25)
    report("9. Run lại display -> cùng IP 192.168.4.13, fan GET lại được 200", again and ip == "192.168.4.13" and back, {"ip": ip})
    await stop_all(p, ["sensor", "fan", "display"])
    xy = await body(p, "fan")
    await click(p, xy[0], xy[1])
    e = await set_select(p, "#inspector-node-engine", "emulator")
    await close_inspector(p)
    ok = await ctx(p, "fan", "Run board này")
    msg = await wait_for(p, "/(Wi-Fi\\/ESP-NOW|ESP-NOW|Wi-Fi) hiện chỉ chạy ở Mô phỏng nhanh/.test(document.body.innerText)", 30)
    report("9. Board dùng Wi-Fi chọn Firmware thật -> Run bị từ chối, câu 409", e and ok and msg, {})
    xy = await body(p, "fan")
    await click(p, xy[0], xy[1])
    await set_select(p, "#inspector-node-engine", "native")
    await close_inspector(p)


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalScene3d.ready && window.__vhalStudio"
                      " && document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))", 60)
    await load_g4(p)
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4), ("s5", s5), ("s6", s6), ("s7", s7), ("s8", s8),
                     ("s9", s9)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-g4acc-"), _G3, "exec"))
run()

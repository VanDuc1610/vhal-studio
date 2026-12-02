"""Nghiệm thu U1b (PROJECT_SPEC 30.4 U1b) bằng chuột/phím thật của CDP ở 1366×768. Script này bổ sung các chỗ mà
web-ui/tests/test_u1b_newbie.py chưa kiểm sâu:
s1 Bàn trống (2D mặc định): "Thử dự án mẫu" mở hộp thẻ; thẻ đầu nạp đúng ví dụ (board, có linh kiện); Run lần đầu ->
   đang chạy, ngăn phải mở ở tab Serial, thẻ gợi ý hiện.
s2 Ba thẻ mẫu kế tiếp: Dự án ▾ -> Mới -> Thử dự án mẫu -> thẻ -> Run được (không lỗi biên dịch).
s3 "Chèn #define chân vào code" kiểu HAL (F446) và Arduino (ESP32): dự án dựng từ bàn trống chỉ có LED đã Tự nối ->
   xem trước chỉ có dòng của LED, đúng dạng; Chèn -> code bắt đầu bằng đoạn đó.
s4 Ctrl+K bằng phím thật: gõ 'nut' (không dấu) -> có Nút nhấn; Enter -> thêm vào bàn; Esc đóng.
Dùng: python coordination/u1b_accept_final.py <repo> - <out_dir>   (ONLY=s1,s3 để chạy riêng)"""
import asyncio, json, os, re, subprocess, sys, tempfile, time

_G3 = os.path.join(os.path.dirname(os.path.abspath(__file__)), "g3_accept_final.py")
_src = open(_G3, encoding="utf-8").read()
exec(compile(_src[:_src.index("\n# ---------------------------------------------------------------- 1.")], _G3, "exec"))

PORT, CDP = 8041, 9491
URL = f"http://127.0.0.1:{PORT}/"
W, H_ = 1366, 768
STATE = {}

H5 = r"""
window.fw = () => ($('fw-status-text') || {dataset: {}}).dataset.state || null;
window.drawerOpen = () => !!($('studio-right-drawer') && !$('studio-right-drawer').hidden && !$('studio-right-drawer').classList.contains('is-closed'));
window.drawerTab = () => { const d = $('studio-right-drawer'); if (!d) return null;
  const t = d.querySelector('[aria-selected="true"]'); return t ? (t.id || t.textContent.trim()) : null; };
window.cards = () => [...document.querySelectorAll('#sample-gallery-grid .sample-idea-card')].map(c => ({
  name: c.dataset.sampleName, title: (c.querySelector('.sample-idea-title') || {}).textContent || '',
  pill: (c.querySelector('.sample-idea-pill') || {}).textContent || ''}));
window.btnText = (root, txt) => { const b = [...document.querySelectorAll(root + ' button')].find(b => b.textContent.includes(txt) && b.offsetWidth);
  return b ? rectOf(b) : null; };
'ok'
"""


async def mclick(p, sel):
    """Click chuột thật vào phần tử (mở menu cha nếu cần)."""
    return await click_el(p, sel)


async def new_project(p):
    await mclick(p, "#btn-project-new")
    await asyncio.sleep(0.8)
    return await wait_for(p, "!$('empty-table-hint').hidden", 8)


async def open_card(p, i):
    """Bàn trống -> Thử dự án mẫu -> thẻ thứ i. Trả mô tả thẻ."""
    if not await wait_for(p, "!$('empty-table-hint').hidden", 5):
        return None
    await mclick(p, "#btn-empty-try-sample")
    if not await wait_for(p, "!$('sample-gallery-modal').hidden && cards().length", 5):
        return None
    cs = await p.js("cards()")
    STATE.setdefault("cards", cs)
    if i >= len(cs):
        return None
    r = await p.js(f"rectOf(document.querySelectorAll('#sample-gallery-grid .sample-idea-card')[{i}])")
    await click(p, r["x"], r["y"], canvas=False)
    await wait_for(p, "$('sample-gallery-modal').hidden && $('empty-table-hint').hidden", 10)
    await asyncio.sleep(1.5)
    return cs[i]


async def run_and_wait(p, timeout=90):
    await mclick(p, "#btn-run")
    t = time.time()
    while time.time() - t < timeout:
        st = await p.js("fw()")
        if st in ("running", "error"):
            return st
        await asyncio.sleep(0.5)
    return await p.js("fw()")


async def stop(p):
    if await p.js("fw() === 'running'"):
        await mclick(p, "#btn-stop")
        await wait_for(p, "fw() === 'stopped'", 15)


# ---------------------------------------------------------------- s1
async def s1(p):
    empty = await p.js("({empty: !$('empty-table-hint').hidden, try: !!rectOf('#btn-empty-try-sample'), own: !!rectOf('#btn-empty-build-own'),"
                       " mode: S().scene.view ? S().scene.view.mode : null})")
    card = await open_card(p, 0)
    st = await p.js("({board: ST().getActiveBoardId(), n: S().scene.instances.length, nodes: nodes().length})")
    await shot(p, "u1b_s1_sample.png")
    board_ok = bool(card) and (card["pill"] in ("Multi-board", "Board") or st["board"] == card["pill"])
    report("1. Bàn trống: hai nút lớn; 'Thử dự án mẫu' -> thẻ đầu nạp đúng ví dụ (board, có linh kiện)",
           empty["empty"] and empty["try"] and empty["own"] and card and board_ok and st["n"] >= 1,
           {"empty": empty, "card": card, **st})
    state = await run_and_wait(p)
    await asyncio.sleep(1.0)
    after = await p.js("({fw: fw(), drawer: drawerOpen(), tab: drawerTab(), hint: !$('run-try-hint').hidden,"
                       " hintText: ($('run-try-hint-text') || {}).textContent || '', log: ($('compiler-log') || {}).textContent.slice(-300)})")
    await shot(p, "u1b_s1_run.png")
    report("1. Run lần đầu: đang chạy, ngăn phải mở ở tab Serial, thẻ gợi ý 'thử: …' hiện",
           state == "running" and after["drawer"] and "serial" in str(after["tab"]).lower() and after["hint"], after)
    await stop(p)


# ---------------------------------------------------------------- s2
async def s2(p):
    got = []
    for i in (1, 2, 3):
        await stop(p)
        if not await new_project(p):
            got.append({"i": i, "err": "không về bàn trống"})
            continue
        card = await open_card(p, i)
        if not card:
            got.append({"i": i, "err": "không có thẻ"})
            continue
        st = await run_and_wait(p)
        info = await p.js("({board: ST().getActiveBoardId(), n: S().scene.instances.length, nodes: nodes().length,"
                          " log: ($('compiler-log') || {}).textContent.slice(-200)})")
        got.append({"i": i, "title": card["title"], "name": card["name"], "fw": st, **info})
        await stop(p)
    print("  thẻ:", json.dumps(got, ensure_ascii=False)[:1500], flush=True)
    report("2. Ba thẻ mẫu kế tiếp: nạp xong Run được (đang chạy, không lỗi)",
           len(got) == 3 and all(g.get("fw") == "running" for g in got), got)


# ---------------------------------------------------------------- s3
async def build_led(p, board_sel):
    await stop(p)
    await new_project(p)
    await mclick(p, "#btn-view-3d")
    await asyncio.sleep(1.0)
    d = await p.js("stageAt(0.45, 0.5)")
    await palette_drag(p, board_sel, (d["x"], d["y"]))
    await asyncio.sleep(1.0)
    r = await p.js("palRect('[data-part-type=\"led\"]')")
    if r:
        await click(p, r["x"], r["y"], canvas=False)      # click mục = thêm vào chỗ trống (F7)
        await asyncio.sleep(1.0)
    led = await p.js("(instOf('led') || {}).id || null")
    if not led:
        return None
    await close_inspector(p)
    await fit(p)
    g = await inst_point(p, led)
    if g:
        await click(p, g[0], g[1]) if isinstance(g, (list, tuple)) else await click(p, g["x"], g["y"])
        await asyncio.sleep(0.6)
    b = await p.js("btnText('#studio-right-drawer', 'Tự nối')") or await p.js("btnText('body', 'Tự nối tín hiệu')")
    if b:
        await click(p, b["x"], b["y"], canvas=False)
        await asyncio.sleep(1.2)
    return led


async def defines_preview(p):
    await mclick(p, "#dock-tab-code")
    await asyncio.sleep(0.5)
    await mclick(p, "#btn-insert-pin-defines")
    if not await wait_for(p, "!$('pin-defines-modal').hidden", 8):
        return None
    await asyncio.sleep(0.3)
    return await p.js("($('pin-defines-preview') || {}).textContent || ''")


async def s3(p):
    res = {}
    for board_sel, style, rx in (('[data-board-id="nucleo_f446re"]', "hal", r"#define LED_Pin GPIO_PIN_\d+\n#define LED_GPIO_Port GPIO[A-K]"),
                                 ('[data-board-id^="esp32"]', "arduino", r"#define LED_PIN \d+")):
        led = await build_led(p, board_sel)
        wired = await p.js("(() => { const v = JSON.parse(S().files.get('vhal.json') || '{}'); return (v.wiring || {}).leds || null; })()")
        prev = await defines_preview(p)
        lines = [l for l in (prev or "").splitlines() if l.startswith("#define")]
        only_led = bool(lines) and all("LED" in l for l in lines)
        ok_fmt = bool(prev) and re.search(rx, prev) is not None
        before = await p.js("($('code-editor') || {}).value || ''")
        if prev is not None:
            await mclick(p, "#btn-pin-defines-confirm")
            await asyncio.sleep(0.6)
        after = await p.js("($('code-editor') || {}).value || ''")
        ins = after.startswith("// Chân theo đấu dây") and after.endswith(before[-40:] if before else "")
        res[style] = {"led": led, "wired": wired, "lines": lines[:8], "only_led": only_led, "fmt": ok_fmt, "inserted": ins}
    report("3. Chèn #define: HAL (F446) 'LED_Pin GPIO_PIN_n' + 'LED_GPIO_Port GPIOx', Arduino (ESP32) 'LED_PIN n';"
           " chỉ dòng của linh kiện trên bàn; chèn vào đầu code",
           all(r["led"] and r["fmt"] and r["only_led"] and r["inserted"] for r in res.values()), res)


# ---------------------------------------------------------------- s4
async def s4(p):
    await stop(p)
    n0 = await p.js("S().scene.instances.length")
    await p.cmd("Input.dispatchKeyEvent", type="keyDown", key="k", code="KeyK", windowsVirtualKeyCode=75, modifiers=2)
    await p.cmd("Input.dispatchKeyEvent", type="keyUp", key="k", code="KeyK", windowsVirtualKeyCode=75, modifiers=2)
    opened = await wait_for(p, "!$('command-palette-modal').hidden", 4)
    await p.cmd("Input.insertText", text="nut")
    await asyncio.sleep(0.6)
    items = await p.js("[...$('command-palette-modal').querySelectorAll('[role=option], li, .cmd-palette-item')].map(e => e.textContent.trim()).slice(0, 8)")
    await key(p, "Enter", wait=1.0)
    n1 = await p.js("S().scene.instances.length")
    added = await p.js("S().scene.instances.slice(-1).map(i => i.type)[0] || null")
    await p.cmd("Input.dispatchKeyEvent", type="keyDown", key="k", code="KeyK", windowsVirtualKeyCode=75, modifiers=2)
    await p.cmd("Input.dispatchKeyEvent", type="keyUp", key="k", code="KeyK", windowsVirtualKeyCode=75, modifiers=2)
    await wait_for(p, "!$('command-palette-modal').hidden", 4)
    await key(p, "Escape", wait=0.5)
    closed = await p.js("$('command-palette-modal').hidden")
    report("4. Ctrl+K bằng phím: 'nut' (không dấu) ra Nút nhấn; Enter thêm vào bàn; Esc đóng",
           opened and any("Nút" in t for t in items) and n1 == n0 + 1 and added == "button" and closed,
           {"opened": opened, "items": items, "n0": n0, "n1": n1, "added": added, "closed": closed})


async def main(p):
    for d in ("Page", "Runtime", "DOM"):
        await p.cmd(f"{d}.enable")
    await p.cmd("Page.addScriptToEvaluateOnNewDocument", source=RX_HOOK)
    await p.cmd("Emulation.setDeviceMetricsOverride", width=W, height=H_, deviceScaleFactor=1, mobile=False)
    await p.cmd("Page.navigate", url=URL)          # như người mới: không ép chế độ xem
    await asyncio.sleep(3)
    await wait_for(p, "!!(window.__vhalStore && window.__vhalScene3d && window.__vhalStudio"
                      " && document.querySelector('#part-library [data-board-id=\"nucleo_f446re\"]'))", 60)
    await p.js(H)
    await p.js(H5)
    # tour người mới: bỏ qua bằng chuột như người dùng (nếu đang hiện)
    sk = await p.js("btnText('#tour-popover', 'Bỏ qua')")
    if sk:
        await click(p, sk["x"], sk["y"], canvas=False)
    for name, fn in (("s1", s1), ("s2", s2), ("s3", s3), ("s4", s4)):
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
exec(compile(_run_src.replace("cdp-g3acc-", "cdp-u1bacc-"), _G3, "exec"))
run()

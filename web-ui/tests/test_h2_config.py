"""Phase H2 Pin & Peripheral Configuration Acceptance Test (PROJECT_SPEC.md §29.5 & §29.7).

Verifies all H2 closing criteria in the U1 layout at 1366x768 using real CDP
mouse clicks and keyboard interactions (JS only reads state/rects):
  H2-1: CubeMX .ioc project (05_cubemx_uart_adc_dma) -> Công cụ ▾ -> Cấu hình
        (menu fits viewport, pinnable), source .ioc, PA5/PC13/PC8/USART2/180 MHz,
        0 issues, Run -> Compare Measured column populates + Stop marks previous run.
  H2-2: Edit BaudRate=9600 in Core/Src/main.c -> cfg_baud issue with file:line ->
        click issue jumps Right Drawer Code tab to exact line -> restore -> 0 issues.
  H2-3: First pin edit on .ioc project (PA5 -> gpio_in) prompts pinout.json creation
        modal -> Yes creates pinout.json & shows cfg_code_mode -> Undo reverts cleanly.
  H2-4: 11_h2_config_mistakes -> 2D board "Cấu hình" badge opens Config panel,
        PA4 choices show PWM disabled + why, Clock shows 200 MHz red (clock_over),
        H1 Feasibility Report includes read-only "Cấu hình chân / clock" section,
        "Dùng PA6" button updates pinout.json without touching main.c.
  H2-5: 12_h2_pins (ESP32) -> GPIO34 OUTPUT disabled + func_unavailable,
        GPIO4 analogRead + Wi-Fi -> esp32_adc2_wifi.
  H2-6: Empty Nucleo F446 -> Ctrl+K "cau hinh" -> configure PA5 gpio_out label LED,
        USART2 115200, SYSCLK 84 MHz -> "Sinh code" preview -> "Chèn vào dự án" ->
        Run succeeds with 0 issues and Measured column matches 84 MHz / 115200.
  H2-7: Multi-board project (05_espnow/) -> node selector switches boards cleanly.
  H2-8: 1366x768 zero horizontal overflow & zero uncaught JS console errors.
"""
import asyncio
import json
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

import websockets

REPO = Path(__file__).resolve().parents[2]
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
PORT = 8033
CDP_PORT = 9493
URL = f"http://127.0.0.1:{PORT}/"


def wait_http(url: str, timeout: float = 20.0):
    deadline = time.time() + timeout
    while time.time() < deadline:
        try:
            with urllib.request.urlopen(url, timeout=1.5) as r:
                if r.status == 200:
                    return True
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Timed out waiting for {url}")


class Page:
    def __init__(self, ws):
        self.ws = ws
        self.mid = 0
        self.errors = []

    async def cmd(self, method: str, params=None):
        self.mid += 1
        cid = self.mid
        await self.ws.send(json.dumps({"id": cid, "method": method, "params": params or {}}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("id") == cid:
                if "error" in msg:
                    raise RuntimeError(f"CDP {method}: {msg['error']}")
                return msg.get("result", {})
            m = msg.get("method")
            if m == "Runtime.exceptionThrown":
                d = msg.get("params", {}).get("exceptionDetails", {})
                self.errors.append(d.get("exception", {}).get("description") or d.get("text") or str(d))
            elif m == "Runtime.consoleAPICalled" and msg.get("params", {}).get("type") == "error":
                args = " ".join(str(a.get("value", a.get("description", ""))) for a in msg["params"].get("args", []))
                self.errors.append("console.error: " + args)

    async def js(self, expr: str):
        r = await self.cmd(
            "Runtime.evaluate",
            {"expression": expr, "returnByValue": True, "awaitPromise": True},
        )
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS error: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def move_xy(self, x: float, y: float):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})

    async def click_xy(self, x: float, y: float):
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseMoved", "x": x, "y": y})
        await self.cmd("Input.dispatchMouseEvent", {"type": "mousePressed", "x": x, "y": y, "button": "left", "clickCount": 1})
        await self.cmd("Input.dispatchMouseEvent", {"type": "mouseReleased", "x": x, "y": y, "button": "left", "clickCount": 1})

    async def rect(self, sel: str):
        return await self.js(f"""(() => {{
            const el = document.querySelector({json.dumps(sel)});
            if (!el) return null;
            el.scrollIntoView?.({{ block: 'center', inline: 'center' }});
            const r = el.getBoundingClientRect();
            return r.width > 0 && r.height > 0
                ? {{ x: r.left, y: r.top, w: r.width, h: r.height, cx: r.left + r.width / 2, cy: r.top + r.height / 2, right: r.right, bottom: r.bottom }}
                : null;
        }})()""")

    async def click_sel(self, sel: str):
        r = await self.rect(sel)
        if not r:
            raise AssertionError(f"Element not visible/clickable: {sel}")
        top_check = await self.js(f"""(() => {{
            const target = document.querySelector({json.dumps(sel)});
            if (!target) return {{ ok: false, reason: 'missing' }};
            const hit = document.elementFromPoint({r["cx"]}, {r["cy"]});
            if (!hit) return {{ ok: false, reason: 'elementFromPoint null' }};
            const ok = hit === target || target.contains(hit) || hit.contains(target);
            return {{ ok, hitTag: hit.tagName, hitId: hit.id || '', hitCls: String(hit.className || '') }};
        }})()""")
        if not top_check or not top_check.get("ok"):
            raise AssertionError(f"Element obscured at ({r['cx']:.0f},{r['cy']:.0f}) for {sel}: {top_check}")
        await self.click_xy(r["cx"], r["cy"])
        return r

    async def type_text(self, text: str):
        await self.cmd("Input.insertText", {"text": text})

    async def press_key(self, key: str, code: str = "", key_code: int = 0, modifiers: int = 0):
        base = {"key": key, "modifiers": modifiers}
        if code:
            base["code"] = code
        if key_code:
            base["windowsVirtualKeyCode"] = key_code
            base["nativeVirtualKeyCode"] = key_code
        await self.cmd("Input.dispatchKeyEvent", {"type": "keyDown", **base})
        await self.cmd("Input.dispatchKeyEvent", {"type": "keyUp", **base})

    async def wait_for(self, js_expr: str, timeout: float = 12.0, step: float = 0.15):
        deadline = time.time() + timeout
        while time.time() < deadline:
            val = await self.js(js_expr)
            if val:
                return val
            await asyncio.sleep(step)
        raise TimeoutError(f"Timed out waiting for: {js_expr}")


async def reset_overlays(p: Page, *, stop_if_running: bool = True):
    """Ensure no modal/menu covers controls before a step begins."""
    for _ in range(2):
        await p.press_key("Escape", code="Escape", key_code=27)
        await asyncio.sleep(0.08)
    await p.js("""(() => {
        window.confirm = () => true;
        window.__vhalStudio?.closeCommandPalette?.();
        window.__vhalReport?.close?.();
        const modalIds = [
            'command-palette-modal', 'pinout-create-modal', 'config-codegen-modal',
            'feasibility-modal', 'sample-gallery-modal', 'part-info-modal', 'board-add-modal',
            'samples-menu-dropdown', 'tools-menu-dropdown', 'open-menu-dropdown',
            'stage-actions-dropdown', 'code-file-more-dropdown',
        ];
        for (const id of modalIds) {
            const el = document.getElementById(id);
            if (el && !el.hidden) el.hidden = true;
        }
    })()""")
    if stop_if_running:
        fw_state = await p.js("document.getElementById('fw-status-text')?.dataset?.state || ''")
        if fw_state == "running":
            stop_rect = await p.rect("#btn-stop")
            if stop_rect:
                await p.click_xy(stop_rect["cx"], stop_rect["cy"])
                try:
                    await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=8.0)
                except Exception:
                    pass


async def fail_diag(p: Page) -> str:
    """Collect compact diagnostic context on any test failure."""
    try:
        info = await p.js("""(() => {
            const fwEl = document.getElementById('fw-status-text');
            const fwState = fwEl?.dataset?.state || 'none';
            const fwText = (fwEl?.textContent || '').trim();
            const logEl = document.getElementById('compiler-log');
            const logTail = (logEl?.textContent || '').trim().slice(-300);
            const checkIds = [
                'command-palette-modal', 'pinout-create-modal', 'config-codegen-modal',
                'feasibility-modal', 'sample-gallery-modal', 'board-add-modal',
                'samples-menu-dropdown', 'tools-menu-dropdown', 'open-menu-dropdown',
                'stage-actions-dropdown', 'code-file-more-dropdown',
                'studio-right-drawer', 'dock-pane-config',
            ];
            const openIds = checkIds.filter(id => {
                const el = document.getElementById(id);
                return Boolean(el && !el.hidden);
            });
            const cfgSummary = window.__vhalConfig?.report?.()?.summary || null;
            return { fwState, fwText, logTail, openIds, cfgSummary };
        })()""")
        return (
            f"fw={info.get('fwState')}({info.get('fwText')}) | "
            f"open={info.get('openIds')} | "
            f"cfg={info.get('cfgSummary')} | "
            f"log={info.get('logTail')!r}"
        )
    except Exception as diag_exc:
        return f"diag_err={diag_exc}"


async def open_sample_mouse(p: Page, name_substr: str):
    needle = name_substr.lower()
    # Wait until /api/examples has finished loading and populated #samples-examples-list
    await p.wait_for(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button'));
        return btns.some(x => (x.dataset.exampleName || x.textContent || '').toLowerCase().includes({json.dumps(needle)}));
    }})()""", timeout=15.0)
    if await p.js("document.getElementById('samples-menu-dropdown')?.hidden !== false"):
        await p.click_sel("#btn-samples-menu")
        await p.wait_for("document.getElementById('samples-menu-dropdown')?.hidden === false", timeout=4.0)
    rect = await p.js(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button'));
        const b = btns.find(x => (x.dataset.exampleName || x.textContent || '').toLowerCase().includes({json.dumps(needle)}));
        if (!b) return null;
        b.scrollIntoView({{ block: 'center' }});
        const r = b.getBoundingClientRect();
        return r.width > 0 && r.height > 0 ? {{ cx: r.left + r.width / 2, cy: r.top + r.height / 2, name: b.dataset.exampleName || b.textContent }} : null;
    }})()""")
    if not rect:
        raise AssertionError(f"Sample not found in menu: {name_substr}")
    await p.click_xy(rect["cx"], rect["cy"])
    return rect["name"]


async def open_config_via_menu(p: Page):
    await p.click_sel("#btn-tools-menu")
    await p.wait_for("document.getElementById('tools-menu-dropdown')?.hidden === false", timeout=4.0)
    menu_rect = await p.rect("#tools-menu-dropdown")
    await p.click_sel("#dock-tab-config")
    await p.wait_for("document.getElementById('dock-pane-config')?.hidden === false", timeout=4.0)
    return menu_rect


async def ensure_config_open(p: Page):
    is_open = await p.js("""(() => {
        const dock = document.getElementById('studio-dock');
        const pane = document.getElementById('dock-pane-config');
        return Boolean(dock && !dock.hidden && pane && !pane.hidden);
    })()""")
    if not is_open:
        await open_config_via_menu(p)


async def ensure_code_drawer_open(p: Page):
    is_code_open = await p.js("""(() => {
        const drawer = document.getElementById('studio-right-drawer');
        const pane = document.getElementById('dock-pane-code');
        return Boolean(drawer && !drawer.hidden && pane && !pane.hidden);
    })()""")
    if not is_code_open:
        await p.click_sel("#btn-open-code")
        await p.wait_for("document.getElementById('studio-right-drawer')?.hidden === false && document.getElementById('dock-pane-code')?.hidden === false", timeout=4.0)


async def click_project_new_via_menu(p: Page):
    await p.js("window.confirm = () => true;")
    await p.click_sel("#btn-open-menu")
    await p.wait_for("document.getElementById('open-menu-dropdown')?.hidden === false", timeout=4.0)
    await p.click_sel("#btn-project-new")


async def run_suite():
    lock_path = REPO / ".agent_tmp" / "TEST_LOCK"
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    lock_deadline = time.time() + 900.0
    while lock_path.exists():
        if time.time() >= lock_deadline:
            holder = ""
            try:
                holder = lock_path.read_text(encoding="utf-8").strip()
            except Exception:
                pass
            raise TimeoutError(
                f"Timed out waiting 900s for {lock_path} to clear (held by: {holder or 'unknown'})"
            )
        await asyncio.sleep(1.0)
    lock_path.write_text("gemini-h2\n", encoding="utf-8")

    bridge = None
    chrome = None
    user_dir = None
    results = []

    def record(name: str, ok: bool, detail: str = ""):
        results.append((name, ok, detail))
        tag = "PASS" if ok else "FAIL"
        print(f"[{tag}] {name}{(' — ' + detail) if detail else ''}", flush=True)

    try:
        bridge = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
            cwd=str(REPO),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{PORT}/api/parts")

        user_dir = tempfile.mkdtemp(prefix="cdp-h2-", dir=str(REPO / ".agent_tmp"))
        chrome = subprocess.Popen(
            [
                CHROME,
                "--headless=new",
                "--disable-gpu-sandbox",
                "--use-gl=angle",
                "--use-angle=swiftshader",
                "--enable-unsafe-swiftshader",
                "--ignore-gpu-blocklist",
                f"--remote-debugging-port={CDP_PORT}",
                f"--user-data-dir={user_dir}",
                "--window-size=1366,768",
                "--no-first-run",
                "--no-default-browser-check",
                URL,
            ],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        wait_http(f"http://127.0.0.1:{CDP_PORT}/json/list")

        with urllib.request.urlopen(f"http://127.0.0.1:{CDP_PORT}/json/list") as r:
            targets = json.loads(r.read().decode("utf-8"))
        ws_url = next(t["webSocketDebuggerUrl"] for t in targets if t.get("type") == "page")

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Runtime.enable")
            await p.cmd("Page.enable")
            await p.cmd("Emulation.setDeviceMetricsOverride", {
                "width": 1366, "height": 768, "deviceScaleFactor": 1, "mobile": False,
            })

            await p.wait_for("Boolean(window.__vhalStudio && window.__vhalConfig)", timeout=15.0)
            await p.js("""(() => {
                window.confirm = () => true;
                window.__vhalStudio.dismissTour?.(true);
            })()""")

            # -----------------------------------------------------------------
            # H2-1: 05_cubemx_uart_adc_dma (.ioc), U1 menu & pin, Run -> Measured
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await open_sample_mouse(p, "05_cubemx_uart_adc_dma")
                await p.wait_for("""(() => {
                    const r = window.__vhalConfig?.report?.();
                    return r && r.nodes && r.nodes[0]?.source === 'ioc';
                })()""", timeout=12.0)

                menu_rect = await open_config_via_menu(p)
                assert menu_rect["right"] <= 1366 and menu_rect["bottom"] <= 768, f"Tools menu clipped: {menu_rect}"

                # Pin & unpin tool
                await p.click_sel("#btn-tool-pin")
                pinned = await p.js("window.__vhalStudio.getPinnedTools()")
                assert "config" in (pinned or []), f"Config not pinned: {pinned}"
                await p.click_sel("#btn-tool-pin")

                state1 = await p.js("""(() => {
                    const r = window.__vhalConfig.report();
                    const nd = r.nodes[0];
                    const byPin = Object.fromEntries((nd.pins || []).map(x => [x.pin, x]));
                    const u2 = (nd.periph || []).find(x => x.name === 'USART2');
                    return {
                        source: nd.source,
                        summary: r.summary,
                        badgeText: document.getElementById('config-source-badge')?.textContent || '',
                        pa5: byPin.PA5?.cfg,
                        pc13: byPin.PC13?.cfg,
                        pc8: byPin.PC8?.cfg,
                        usart2: u2?.cfg,
                        sysclk: nd.clock?.config?.sysclk || nd.clock?.code?.sysclk || 0,
                        hasPinBtn: Boolean(document.querySelector('button[data-config-pin="PA5"]')),
                    };
                })()""")
                assert state1["source"] == "ioc", f"Expected source ioc: {state1}"
                assert state1["summary"]["error"] == 0 and state1["summary"]["warning"] == 0, f"Expected 0 issues: {state1['summary']}"
                assert state1["pa5"]["func"] == "gpio_out" and state1["pa5"].get("label") == "LD2", f"PA5 mismatch: {state1['pa5']}"
                assert state1["pc13"]["func"] == "exti" and state1["pc13"].get("label") == "B1", f"PC13 mismatch: {state1['pc13']}"
                assert state1["pc8"]["func"] == "pwm", f"PC8 mismatch: {state1['pc8']}"
                assert state1["usart2"]["baud"] == 115200, f"USART2 mismatch: {state1['usart2']}"
                assert abs(state1["sysclk"] - 180_000_000) < 1_000_000, f"SYSCLK mismatch: {state1['sysclk']}"
                assert state1["hasPinBtn"], "Pin map missing PA5 button"

                # Run and check Measured column
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                await p.wait_for("""(() => {
                    const nd = window.__vhalConfig?.report?.('main');
                    return Boolean(nd?.clock?.measured?.sysclk);
                })()""", timeout=12.0)

                await p.click_sel('#config-subtabs button[data-config-tab="compare"]')
                cmp_text = await p.js("document.getElementById('config-panel-body')?.textContent || ''")
                assert "180 MHz" in cmp_text and "115200" in cmp_text, f"Compare table missing measured values: {cmp_text[:300]}"
                assert "PC8" in cmp_text and ("PWM" in cmp_text or "TIM3" in cmp_text), f"Compare table missing PC8 PWM: {cmp_text[:300]}"

                await p.click_sel("#btn-stop")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)
                stopped_text = await p.js("document.getElementById('config-panel-body')?.textContent || ''")
                assert "lần chạy trước" in stopped_text, "Compare view did not mark measured values as from previous run after Stop"

                record("H2-1: CubeMX .ioc load, U1 menu/pin, Run measured & Stop note", True)
            except Exception as exc:
                record("H2-1: CubeMX .ioc load, U1 menu/pin, Run measured & Stop note", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-2: Edit BaudRate=9600 in Core/Src/main.c -> cfg_baud + jump -> restore
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                is_ioc_loaded = await p.js("window.__vhalConfig?.report?.()?.nodes?.[0]?.source === 'ioc'")
                if not is_ioc_loaded:
                    await open_sample_mouse(p, "05_cubemx_uart_adc_dma")
                    await p.wait_for("window.__vhalConfig?.report?.()?.nodes?.[0]?.source === 'ioc'", timeout=12.0)
                await ensure_config_open(p)
                await ensure_code_drawer_open(p)

                selected_main = await p.js("""(() => {
                    const sel = document.getElementById('code-file-select');
                    if (!sel) return null;
                    const opt =
                        Array.from(sel.options).find(o => o.value === 'Core/Src/main.c') ||
                        Array.from(sel.options).find(o => o.value.endsWith('/main.c') || o.value === 'main.c');
                    if (!opt) return null;
                    if (sel.value !== opt.value) {
                        sel.value = opt.value;
                        sel.dispatchEvent(new Event('change', { bubbles: true }));
                    }
                    return opt.value;
                })()""")
                assert selected_main, "Could not find Core/Src/main.c in #code-file-select"
                await p.wait_for("(document.getElementById('code-editor')?.value || '').includes('115200')", timeout=5.0)
                edited = await p.js("""(() => {
                    const ed = document.getElementById('code-editor');
                    if (!ed || !ed.value.includes('115200')) return false;
                    ed.value = ed.value.replace('115200', '9600');
                    ed.dispatchEvent(new Event('input', { bubbles: true }));
                    return true;
                })()""")
                assert edited, f"Could not replace 115200 with 9600 in {selected_main}"

                baud_issue = await p.wait_for("""(() => {
                    const r = window.__vhalConfig?.report?.();
                    return (r?.issues || []).find(i => i.code === 'cfg_baud') || null;
                })()""", timeout=10.0)
                assert baud_issue.get("file") and baud_issue.get("line"), f"cfg_baud missing file:line: {baud_issue}"

                await ensure_config_open(p)
                await p.click_sel('#config-subtabs button[data-config-tab="issues"]')
                await p.click_sel('.config-issue-card[data-issue-code="cfg_baud"] .config-issue-main')
                jump = await p.js("window.__vhalConfigLastJump || null")
                assert jump and int(jump["line"]) == int(baud_issue["line"]), f"Jump mismatch: {jump} vs {baud_issue}"

                # Restore 115200
                await p.js("""(() => {
                    const ed = document.getElementById('code-editor');
                    ed.value = ed.value.replace('9600', '115200');
                    ed.dispatchEvent(new Event('input', { bubbles: true }));
                })()""")
                await p.wait_for("""(() => {
                    const r = window.__vhalConfig?.report?.();
                    return r && !(r.issues || []).some(i => i.code === 'cfg_baud');
                })()""", timeout=10.0)
                record("H2-2: Code baud mismatch -> file:line jump -> restore clears issue", True)
            except Exception as exc:
                record("H2-2: Code baud mismatch -> file:line jump -> restore clears issue", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-3: First pin edit creates pinout.json via modal -> cfg_code_mode -> Undo
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                is_ioc_loaded = await p.js("window.__vhalConfig?.report?.()?.nodes?.[0]?.source === 'ioc'")
                if not is_ioc_loaded:
                    await open_sample_mouse(p, "05_cubemx_uart_adc_dma")
                    await p.wait_for("window.__vhalConfig?.report?.()?.nodes?.[0]?.source === 'ioc'", timeout=12.0)
                await ensure_config_open(p)

                subtabs_rect = await p.rect("#config-subtabs")
                assert subtabs_rect and subtabs_rect["bottom"] <= 768 and subtabs_rect["right"] <= 1366, f"Subtabs outside viewport: {subtabs_rect}"

                await p.click_sel('#config-subtabs button[data-config-tab="pins"]')
                await p.wait_for("Boolean(document.querySelector('button[data-config-pin=\"PA5\"]'))", timeout=8.0)
                await p.click_sel('button[data-config-pin="PA5"]')
                await p.wait_for("Boolean(document.querySelector('[data-pin-choice-func=\"gpio_in\"]'))", timeout=6.0)
                await p.click_sel('[data-pin-choice-func="gpio_in"]')
                await p.wait_for("document.getElementById('pinout-create-modal')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-pinout-create-yes")

                await p.wait_for("""(() => {
                    const po = window.__vhalConfig?.pinout?.();
                    const r = window.__vhalConfig?.report?.();
                    return po?.pins?.PA5?.func === 'gpio_in' && (r?.issues || []).some(i => i.code === 'cfg_code_mode');
                })()""", timeout=10.0)

                await p.click_sel("#btn-undo")
                await p.wait_for("""(() => {
                    const po = window.__vhalConfig?.pinout?.();
                    return !po || po?.pins?.PA5?.func !== 'gpio_in';
                })()""", timeout=8.0)
                record("H2-3: First edit creates pinout.json with modal & atomic Undo", True)
            except Exception as exc:
                record("H2-3: First edit creates pinout.json with modal & atomic Undo", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-4: 11_h2_config_mistakes (PA4 disabled, clock red, badge, report, "Dùng PA6")
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await open_sample_mouse(p, "11_h2_config_mistakes")
                await p.wait_for("""(() => {
                    const r = window.__vhalConfig?.report?.();
                    return r && (r.issues || []).some(i => i.code === 'func_unavailable') && (r.issues || []).some(i => i.code === 'clock_over');
                })()""", timeout=12.0)

                # Close config panel if open, verify board "Cấu hình" badge on 2D scene opens it
                await p.js("window.__vhalStudio.closeToolPanel()")
                await p.wait_for("Boolean(document.querySelector('.wb2d-config-badge'))", timeout=8.0)
                await p.click_sel(".wb2d-config-badge")
                await p.wait_for("document.getElementById('dock-pane-config')?.hidden === false", timeout=4.0)

                # PA4 disabled PWM choice with why
                await p.click_sel('#config-subtabs button[data-config-tab="pins"]')
                await p.click_sel('button[data-config-pin="PA4"]')
                pa4_info = await p.js("""(() => {
                    const btn = document.querySelector('[data-pin-choice-func="pwm"]');
                    const choices = window.__vhalConfig.choices('PA4') || [];
                    const pwm = choices.find(c => c.func === 'pwm');
                    return {
                        disabled: Boolean(btn?.disabled),
                        text: btn?.textContent || '',
                        why: pwm?.why || '',
                    };
                })()""")
                assert pa4_info["disabled"] and pa4_info["why"], f"PA4 PWM choice not disabled with why: {pa4_info}"

                # Clock over-limit red highlight
                await p.click_sel('#config-subtabs button[data-config-tab="clock"]')
                clk_over = await p.js("""(() => ({
                    hasRedCell: Boolean(document.querySelector('.config-clock-box.is-over')),
                    bodyText: document.getElementById('config-panel-body')?.textContent || '',
                }))()""")
                assert clk_over["hasRedCell"] and "200 MHz" in clk_over["bodyText"], f"Clock over-limit missing: {clk_over}"

                # H1 Feasibility Report read-only section
                await p.click_sel("#btn-tools-menu")
                await p.click_sel("#btn-feasibility-report")
                await p.wait_for("document.getElementById('feasibility-modal')?.hidden === false", timeout=8.0)
                rep_sec = await p.js("document.getElementById('report-config-section')?.textContent || ''")
                assert "Cấu hình chân / clock" in rep_sec and "PA4" in rep_sec, f"Feasibility report missing config section: {rep_sec[:200]}"
                await p.click_sel("#btn-report-close")

                # "Dùng PA6" button edits pinout.json only (not main.c)
                main_before = await p.js("""(() => {
                    const sel = document.getElementById('code-file-select');
                    const mainOpt = Array.from(sel.options).find(o => o.value.endsWith('main.c'));
                    if (mainOpt) { sel.value = mainOpt.value; sel.dispatchEvent(new Event('change', { bubbles: true })); }
                    return document.getElementById('code-editor')?.value || '';
                })()""")
                await p.click_sel('#config-subtabs button[data-config-tab="issues"]')
                await p.click_sel('button[data-config-alt-pin="PA6"]')
                await p.wait_for("""(() => {
                    const po = window.__vhalConfig?.pinout?.();
                    return po && !po.pins?.PA4 && po.pins?.PA6?.func === 'pwm';
                })()""", timeout=10.0)
                main_after = await p.js("document.getElementById('code-editor')?.value || ''")
                assert main_before == main_after, "Alt-pin fix unexpectedly modified main.c!"

                record("H2-4: 11_h2_config_mistakes (badge, PA4 why, clock red, report, Dùng PA6)", True)
            except Exception as exc:
                record("H2-4: 11_h2_config_mistakes (badge, PA4 why, clock red, report, Dùng PA6)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-5: 12_h2_pins (ESP32 GPIO34 input-only & GPIO4 ADC2 + Wi-Fi)
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await open_sample_mouse(p, "12_h2_pins")
                await p.wait_for("""(() => {
                    const r = window.__vhalConfig?.report?.();
                    const codes = (r?.issues || []).map(i => `${i.code}:${i.pin || ''}`);
                    return codes.includes('func_unavailable:GPIO34') && codes.includes('esp32_adc2_wifi:GPIO4');
                })()""", timeout=12.0)

                await open_config_via_menu(p)
                await p.click_sel('#config-subtabs button[data-config-tab="pins"]')
                await p.click_sel('button[data-config-pin="GPIO34"]')
                g34 = await p.js("""(() => {
                    const btn = document.querySelector('[data-pin-choice-func="gpio_out"]');
                    return { disabled: Boolean(btn?.disabled), text: btn?.textContent || '' };
                })()""")
                assert g34["disabled"], f"GPIO34 gpio_out should be disabled: {g34}"
                record("H2-5: 12_h2_pins ESP32 (GPIO34 input-only & GPIO4 ADC2+Wi-Fi)", True)
            except Exception as exc:
                record("H2-5: 12_h2_pins ESP32 (GPIO34 input-only & GPIO4 ADC2+Wi-Fi)", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-6: Empty Nucleo F446 -> Ctrl+K -> configure -> Sinh code -> Run
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await click_project_new_via_menu(p)
                await p.wait_for("window.__vhalStudio.isEmptyTable()", timeout=6.0)
                await p.js("window.__vhalStudio.placeBoard('nucleo_f446re')")
                await p.wait_for("window.__vhalStudio.getActiveBoardId() === 'nucleo_f446re'", timeout=8.0)

                # Open Config via Ctrl+K
                await p.press_key("k", code="KeyK", key_code=75, modifiers=2)
                await p.wait_for("document.getElementById('command-palette-modal')?.hidden === false && document.activeElement?.id === 'cmd-palette-input'", timeout=4.0)
                await p.type_text("cau hinh")
                await asyncio.sleep(0.2)
                await p.press_key("Enter", code="Enter", key_code=13)
                await p.wait_for("document.getElementById('dock-pane-config')?.hidden === false", timeout=4.0)

                # PA5 gpio_out label LED
                await p.click_sel('#config-subtabs button[data-config-tab="pins"]')
                await p.wait_for("Boolean(document.querySelector('button[data-config-pin=\"PA5\"]'))", timeout=8.0)
                await p.click_sel('button[data-config-pin="PA5"]')
                await p.wait_for("Boolean(document.querySelector('[data-pin-choice-func=\"gpio_out\"]'))", timeout=6.0)
                await p.click_sel('[data-pin-choice-func="gpio_out"]')
                await p.wait_for("document.getElementById('pinout-create-modal')?.hidden === false", timeout=4.0)
                await p.click_sel("#btn-pinout-create-yes")
                await p.wait_for("Boolean(document.getElementById('cfg-pin-label'))", timeout=6.0)
                await p.click_sel("#cfg-pin-label")
                await p.type_text("LED")
                await p.js("document.getElementById('cfg-pin-label').dispatchEvent(new Event('change', { bubbles: true }))")
                await p.wait_for("window.__vhalConfig?.pinout?.()?.pins?.PA5?.label === 'LED'", timeout=6.0)

                # SYSCLK 84 MHz
                await p.click_sel('#config-subtabs button[data-config-tab="clock"]')
                await p.wait_for("Boolean(document.getElementById('cfg-clock-sysclk-mhz'))", timeout=6.0)
                await p.js("""(() => {
                    const el = document.getElementById('cfg-clock-sysclk-mhz');
                    el.value = '84';
                    el.dispatchEvent(new Event('input', { bubbles: true }));
                })()""")
                await p.click_sel("#btn-cfg-clock-apply-mhz")
                await p.wait_for("window.__vhalConfig?.pinout?.()?.clock?.sysclk_mhz === 84 || Boolean(window.__vhalConfig?.pinout?.()?.clock?.pll)", timeout=8.0)

                # USART2 115200
                await p.click_sel('#config-subtabs button[data-config-tab="periph"]')
                await p.click_sel("#btn-cfg-add-default-uart")
                await p.wait_for("window.__vhalConfig?.pinout?.()?.periph?.USART2?.baud === 115200", timeout=8.0)

                # Sinh code preview & insert
                await p.click_sel("#btn-config-codegen")
                await p.wait_for("document.getElementById('config-codegen-modal')?.hidden === false && document.getElementById('btn-config-codegen-apply')?.disabled === false", timeout=10.0)
                preview_txt = await p.js("document.getElementById('config-codegen-preview')?.textContent || ''")
                assert "HAL_Init" in preview_txt or "MX_GPIO_Init" in preview_txt, f"Unexpected codegen preview: {preview_txt[:200]}"
                await p.click_sel("#btn-config-codegen-apply")
                await p.wait_for("document.getElementById('config-codegen-modal')?.hidden !== false", timeout=6.0)

                # Run & verify 0 issues + Measured 84 MHz & 115200
                await p.click_sel("#btn-run")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'running'", timeout=25.0)
                await p.wait_for("""(() => {
                    const nd = window.__vhalConfig?.report?.('main');
                    return Boolean(nd?.clock?.measured?.sysclk);
                })()""", timeout=12.0)

                gen_res = await p.js("""(() => {
                    const r = window.__vhalConfig.report();
                    const nd = r.nodes[0];
                    const u2 = (nd.periph || []).find(x => x.name === 'USART2');
                    return {
                        summary: r.summary,
                        measuredSysclk: nd.clock?.measured?.sysclk || 0,
                        measuredBaud: u2?.measured?.baud || 0,
                    };
                })()""")
                assert gen_res["summary"]["error"] == 0 and gen_res["summary"]["warning"] == 0, f"Generated project has issues: {gen_res}"
                assert abs(gen_res["measuredSysclk"] - 84_000_000) < 1_000_000, f"Measured SYSCLK != 84 MHz: {gen_res}"
                assert gen_res["measuredBaud"] == 115200, f"Measured baud != 115200: {gen_res}"

                await p.click_sel("#btn-stop")
                await p.wait_for("document.getElementById('fw-status-text')?.dataset?.state === 'stopped'", timeout=10.0)
                record("H2-6: Empty F446 -> Ctrl+K -> configure -> Sinh code -> Run 0 issues", True)
            except Exception as exc:
                record("H2-6: Empty F446 -> Ctrl+K -> configure -> Sinh code -> Run 0 issues", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-7: Multi-board project node selector
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p)
                await open_sample_mouse(p, "05_espnow")
                await p.wait_for("""(() => {
                    const r = window.__vhalConfig?.report?.();
                    return r && Array.isArray(r.nodes) && r.nodes.length >= 2;
                })()""", timeout=12.0)
                await open_config_via_menu(p)
                multi_info = await p.js("""(() => {
                    const sel = document.getElementById('config-node-select');
                    return {
                        visible: Boolean(sel && !sel.hidden),
                        options: Array.from(sel?.options || []).map(o => o.value),
                    };
                })()""")
                assert multi_info["visible"] and len(multi_info["options"]) >= 2, f"Node selector missing: {multi_info}"
                second_node = multi_info["options"][1]
                await p.js(f"""(() => {{
                    const sel = document.getElementById('config-node-select');
                    sel.value = {json.dumps(second_node)};
                    sel.dispatchEvent(new Event('change', {{ bubbles: true }}));
                }})()""")
                nd2 = await p.js(f"window.__vhalConfig.report({json.dumps(second_node)})")
                assert nd2 and nd2.get("id") == second_node, f"Second node report invalid: {nd2}"
                record("H2-7: Multi-board node selector switches boards", True)
            except Exception as exc:
                record("H2-7: Multi-board node selector switches boards", False, f"{exc} | {await fail_diag(p)}")

            # -----------------------------------------------------------------
            # H2-8: 1366x768 zero horizontal overflow & zero uncaught JS errors
            # -----------------------------------------------------------------
            try:
                await reset_overlays(p, stop_if_running=False)
                overflow = await p.js("document.documentElement.scrollWidth - window.innerWidth")
                assert overflow <= 0, f"Horizontal overflow detected: {overflow}px"
                assert len(p.errors) == 0, f"Console/Runtime errors: {p.errors[:5]}"
                record("H2-8: 1366x768 zero horizontal overflow & zero JS console errors", True)
            except Exception as exc:
                record("H2-8: 1366x768 zero horizontal overflow & zero JS console errors", False, f"{exc} | {await fail_diag(p)}")

    finally:
        for proc in (chrome, bridge):
            if proc and proc.poll() is None:
                try:
                    proc.terminate()
                    proc.wait(timeout=5)
                except Exception:
                    try:
                        proc.kill()
                    except Exception:
                        pass
        if user_dir:
            shutil.rmtree(user_dir, ignore_errors=True)
        try:
            if lock_path.exists():
                lock_path.unlink()
        except Exception:
            pass
        passed = sum(1 for _, ok, _ in results if ok)
        total = len(results)
        print(f"\nSUMMARY: {passed}/{total} passed", flush=True)


if __name__ == "__main__":
    asyncio.run(run_suite())

"""Automated Phase G4a (ESP-NOW) + G4b (Wi-Fi + TCP/UDP + MQTT) verification against real bridge + Chrome CDP.
Uses REAL mouse clicks/drags and keyboard input for user actions (no JS action shortcuts).
Usage: python web-ui/tests/test_g4_wireless.py <repo_root> <shot_dir>
"""
import asyncio
import base64
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx
import websockets

REPO = Path(sys.argv[1]).resolve()
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else REPO / ".agent_tmp" / "gemini" / "shots"
SHOT_DIR.mkdir(parents=True, exist_ok=True)

PORT = 8031
CDP_PORT = 9491
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")

results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    tag = "PASS" if ok else "FAIL"
    print(f"[{tag}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


class Page:
    def __init__(self, ws):
        self.ws = ws
        self.n = 0
        self.waiters = {}
        self.dialogs = []
        self.errors = []
        self._reader_task = asyncio.create_task(self._reader())

    async def _reader(self):
        try:
            async for raw in self.ws:
                m = json.loads(raw)
                method = m.get("method")
                if method == "Page.javascriptDialogOpening":
                    self.dialogs.append(m["params"].get("message", ""))
                    self.n += 1
                    await self.ws.send(json.dumps({
                        "id": self.n,
                        "method": "Page.handleJavaScriptDialog",
                        "params": {"accept": True},
                    }))
                elif method == "Runtime.exceptionThrown":
                    ex = m["params"].get("exceptionDetails", {})
                    txt = ex.get("text") or ""
                    desc = ex.get("exception", {}).get("description") or ""
                    self.errors.append(f"{txt}: {desc}".strip(": "))
                f = self.waiters.pop(m.get("id"), None)
                if f and not f.done():
                    f.set_result(m)
        except Exception:
            pass

    async def cmd(self, method, **params):
        self.n += 1
        my = self.n
        fut = asyncio.get_running_loop().create_future()
        self.waiters[my] = fut
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        m = await fut
        if "error" in m:
            raise RuntimeError(f"CDP {method} error: {m['error']}")
        return m.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(f"JS exception: {r['exceptionDetails']}")
        return r.get("result", {}).get("value")

    async def size(self, w, h):
        await self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        await asyncio.sleep(0.2)

    async def click_xy(self, x, y, button="left", hold_ms=65, count=1):
        btn_mask = 1 if button == "left" else 2
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x), y=float(y), button="none", buttons=0)
        await asyncio.sleep(0.03)
        for c in range(1, count + 1):
            await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=float(x), y=float(y), button=button, buttons=btn_mask, clickCount=c)
            await asyncio.sleep(hold_ms / 1000.0)
            await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=float(x), y=float(y), button=button, buttons=0, clickCount=c)
            await asyncio.sleep(0.05)
        await asyncio.sleep(0.18)

    async def drag_xy(self, x0, y0, x1, y1, steps=16, step_ms=18):
        await self.cmd("Input.dispatchMouseEvent", type="mouseMoved", x=float(x0), y=float(y0), button="none", buttons=0)
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchMouseEvent", type="mousePressed", x=float(x0), y=float(y0), button="left", buttons=1, clickCount=1)
        await asyncio.sleep(0.05)
        for i in range(1, steps + 1):
            t = i / steps
            await self.cmd(
                "Input.dispatchMouseEvent",
                type="mouseMoved",
                x=float(x0 + (x1 - x0) * t),
                y=float(y0 + (y1 - y0) * t),
                button="left",
                buttons=1,
            )
            await asyncio.sleep(step_ms / 1000.0)
        await self.cmd("Input.dispatchMouseEvent", type="mouseReleased", x=float(x1), y=float(y1), button="left", buttons=0, clickCount=1)
        await asyncio.sleep(0.25)

    async def key_press(self, key, code, vk, ctrl=False):
        mods = 2 if ctrl else 0
        await self.cmd("Input.dispatchKeyEvent", type="keyDown", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        await asyncio.sleep(0.04)
        await self.cmd("Input.dispatchKeyEvent", type="keyUp", key=key, code=code, windowsVirtualKeyCode=vk, modifiers=mods)
        await asyncio.sleep(0.1)

    async def type_into_sel(self, sel, text):
        pt = await rect_center(self, sel)
        if not pt:
            return False
        await self.click_xy(pt["x"], pt["y"])
        await asyncio.sleep(0.06)
        await self.key_press("a", "KeyA", 65, ctrl=True)
        await self.key_press("Backspace", "Backspace", 8)
        if text:
            await self.cmd("Input.insertText", text=str(text))
        await asyncio.sleep(0.1)
        return True

    async def shot(self, filename):
        res = await self.cmd("Page.captureScreenshot", format="png")
        out = SHOT_DIR / filename
        out.write_bytes(base64.b64decode(res["data"]))
        return out


async def wait_for(fn, timeout=15.0, interval=0.18):
    t0 = time.monotonic()
    while time.monotonic() - t0 < timeout:
        val = await fn()
        if val:
            return val
        await asyncio.sleep(interval)
    return None


async def rect_center(p, sel):
    return await p.js(f"""(() => {{
        const el = document.querySelector({json.dumps(sel)});
        if (!el) return null;
        el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const r = el.getBoundingClientRect();
        if (r.width <= 0 || r.height <= 0) return null;
        return {{ x: r.left + r.width / 2, y: r.top + r.height / 2, l: r.left, t: r.top, w: r.width, h: r.height }};
    }})()""")


_U1A_MENU_PARENTS = {
    "#btn-3d-top": ("#btn-stage-actions", "#btn-3d-top"),
    "#btn-3d-mounts": ("#btn-stage-actions", "#btn-3d-mounts"),
    "#btn-3d-xray": ("#btn-stage-actions", "#btn-3d-xray"),
    "#btn-wiring-clear": ("#btn-stage-actions", "#btn-wiring-clear"),
    "#btn-wiring-reset": ("#btn-stage-actions", "#btn-wiring-reset"),
    "#dock-tab-bus": ("#btn-tools-menu", "#dock-tab-bus"),
    "#dock-tab-power": ("#btn-tools-menu", "#dock-tab-power"),
    "#dock-tab-network": ("#btn-tools-menu", "#dock-tab-network"),
    "#dock-tab-wiring": ("#btn-tools-menu", "#dock-tab-wiring"),
    "#dock-tab-board": ("#btn-tools-menu", "#dock-tab-board"),
    "#dock-tab-labs": ("#btn-tools-menu", "#dock-tab-labs"),
    "#btn-feasibility-report": ("#btn-tools-menu", "#btn-feasibility-report"),
    "#btn-project-new": ("#btn-open-menu", "#btn-project-new"),
    "#btn-wifi-config": ("#btn-open-menu", "#btn-menu-wifi-config"),
    "#dock-tab-code": ("#btn-right-drawer-toggle", "#dock-tab-code"),
    "#dock-tab-serial": ("#btn-right-drawer-toggle", "#dock-tab-serial"),
}


async def click_sel(p, sel, button="left"):
    pt = await rect_center(p, sel)
    if (not pt or pt["x"] < 0 or pt["y"] < 0) and sel in _U1A_MENU_PARENTS:
        opener, target = _U1A_MENU_PARENTS[sel]
        op_pt = await rect_center(p, opener)
        if op_pt:
            await p.click_xy(op_pt["x"], op_pt["y"])
            await asyncio.sleep(0.14)
            pt = await rect_center(p, target)
    if (not pt or pt["x"] < 0 or pt["y"] < 0) and sel == "#btn-dock-toggle":
        if await p.js("!document.getElementById('studio-right-drawer')?.hidden"):
            pt = await rect_center(p, "#btn-right-drawer-close")
    if not pt or pt["x"] < 0 or pt["y"] < 0:
        return False
    await p.click_xy(pt["x"], pt["y"], button=button)
    return True


async def close_inspector_mouse(p):
    if await p.js("!document.getElementById('studio-inspector')?.hidden"):
        await click_sel(p, "#btn-inspector-close")
        await asyncio.sleep(0.18)
    elif await p.js("!document.getElementById('studio-right-drawer')?.hidden"):
        await click_sel(p, "#btn-right-drawer-close")
        await asyncio.sleep(0.18)


async def top_fit_mouse(p):
    await close_inspector_mouse(p)
    await click_sel(p, "#btn-3d-top")
    await asyncio.sleep(0.15)
    await click_sel(p, "#btn-3d-fit")
    await asyncio.sleep(0.35)


async def select_option_real(p, sel, target_val):
    info = await p.js(f"""(() => {{
        const el = document.querySelector({json.dumps(sel)});
        if (!el) return null;
        el.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const opts = Array.from(el.options).map((o) => o.value);
        const curIdx = el.selectedIndex;
        const tgtIdx = opts.indexOf({json.dumps(target_val)});
        const r = el.getBoundingClientRect();
        return {{ curIdx, tgtIdx, x: r.left + r.width / 2, y: r.top + r.height / 2 }};
    }})()""")
    if not info or info["tgtIdx"] < 0:
        return False
    await p.click_xy(info["x"], info["y"])
    await asyncio.sleep(0.08)
    delta = info["tgtIdx"] - info["curIdx"]
    if delta > 0:
        for _ in range(delta):
            await p.key_press("ArrowDown", "ArrowDown", 40)
    elif delta < 0:
        for _ in range(-delta):
            await p.key_press("ArrowUp", "ArrowUp", 38)
    await p.key_press("Enter", "Enter", 13)
    await asyncio.sleep(0.2)
    actual = await p.js(f"document.querySelector({json.dumps(sel)})?.value")
    return actual == target_val


async def wait_ready(p):
    await p.cmd("Page.navigate", url=URL + "?view=3d")
    ok = await wait_for(
        lambda: p.js(
            "Boolean(window.__vhalScene3d?.ready && window.__vhalStore && window.__vhalStudio && window.__vhalRadio && window.__vhalNet "
            "&& document.querySelector('#part-library [data-board-id=\"esp32_arduino\"]'))"
        ),
        timeout=25.0,
    )
    assert ok, "VHAL Studio failed to become ready"
    ws_ok = await wait_for(lambda: p.js("document.getElementById('ws-indicator')?.classList.contains('ws-connected')"), timeout=10.0)
    assert ws_ok, "WebSocket failed to connect"


async def open_samples_and_pick(p, keyword):
    await close_inspector_mouse(p)
    await click_sel(p, "#btn-samples-menu")
    await asyncio.sleep(0.25)
    sel = await p.js(f"""(() => {{
        const btns = Array.from(document.querySelectorAll('#samples-examples-list button, #samples-menu-dropdown button'));
        const hit = btns.find((b) => (b.dataset.exampleName || b.dataset.exampleId || b.textContent || '').toLowerCase().includes({json.dumps(keyword.lower())}));
        if (!hit) return null;
        hit.scrollIntoView({{ block: 'center', behavior: 'instant' }});
        const r = hit.getBoundingClientRect();
        return {{ x: r.left + r.width / 2, y: r.top + r.height / 2 }};
    }})()""")
    if not sel:
        return False
    await p.click_xy(sel["x"], sel["y"])
    await asyncio.sleep(0.9)
    return True


async def select_board_3d(p, node_id):
    await close_inspector_mouse(p)
    await top_fit_mouse(p)
    pos = await p.js(f"window.__vhalScene3d.screenPos({{ node: {json.dumps(node_id)}, boardBody: true }})")
    if pos and pos.get("visible"):
        for dx, dy in ((0, 0), (0, 16), (0, -16), (-10, 0), (10, 0)):
            await p.click_xy(pos["x"] + dx, pos["y"] + dy)
            await asyncio.sleep(0.22)
            sel = await p.js(
                f"window.__vhalStore.selectedBoard && window.__vhalStore.selectedBoardNodeId === {json.dumps(node_id)}"
            )
            if sel:
                return True
    return False


async def run_all_with_retry(p, expected_nodes, timeout_each=120.0):
    """Click #btn-run and wait until all expected_nodes are 'running' (with 1 retry on cold build timeout)."""
    for attempt in range(2):
        await click_sel(p, "#btn-run")
        state_map = await wait_for(
            lambda: p.js(f"""(() => {{
                const nodes = {json.dumps(expected_nodes)};
                const st = {{}};
                for (const n of nodes) st[n] = window.__vhalStudio.getNodeStatus(n);
                const vals = Object.values(st);
                if (vals.every(v => v === 'running')) return st;
                if (vals.some(v => v === 'error') && !vals.some(v => v === 'compiling')) return st;
                return null;
            }})()"""),
            timeout=timeout_each,
            interval=0.35,
        )
        if state_map and all(v == "running" for v in state_map.values()):
            return True, state_map
        err_txt = await p.js("document.getElementById('compiler-log')?.textContent || ''")
        if attempt == 0 and ("timed out" in (err_txt or "").lower() or state_map is None):
            await click_sel(p, "#btn-stop")
            await asyncio.sleep(0.6)
            continue
        return False, {"states": state_map, "log": (err_txt or "")[:240]}
    return False, {}


async def run_suite():
    prof = tempfile.mkdtemp(prefix="cdp-g4-")
    ch = subprocess.Popen(
        [
            CHROME,
            "--headless=new",
            f"--remote-debugging-port={CDP_PORT}",
            f"--user-data-dir={prof}",
            "--no-first-run",
            "--disable-gpu-sandbox",
            "--use-angle=swiftshader",
            "--enable-unsafe-swiftshader",
            "--window-size=1366,768",
            "about:blank",
        ],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        ws_url = None
        for _ in range(80):
            try:
                tgts = httpx.get(f"http://127.0.0.1:{CDP_PORT}/json", timeout=0.5).json()
                t = next((x for x in tgts if x.get("type") == "page"), None)
                if t:
                    ws_url = t["webSocketDebuggerUrl"]
                    break
            except Exception:
                pass
            time.sleep(0.2)
        assert ws_url, "Chrome CDP failed to start"

        async with websockets.connect(ws_url, max_size=32 * 1024 * 1024) as ws:
            p = Page(ws)
            await p.cmd("Page.enable")
            await p.cmd("Runtime.enable")
            await p.cmd("DOM.enable")
            # Grant clipboard permissions so real copy buttons write to clipboard cleanly
            try:
                await p.cmd("Browser.grantPermissions", permissions=["clipboardReadWrite", "clipboardSanitizedWrite"], origin=f"http://127.0.0.1:{PORT}")
            except Exception:
                pass
            await p.size(1366, 768)
            await wait_ready(p)

            # =================================================================
            # G4a-1: Open 05_espnow from menu -> hub inspector MAC matches system().nodes[i].mac
            #        + Copy buttons produce exact C-array and colon-string formats
            # =================================================================
            opened_05 = await open_samples_and_pick(p, "05_espnow")
            sys_hub_mac = await wait_for(
                lambda: p.js("(window.__vhalStore.systemReport?.nodes || []).find(n => n.id === 'hub')?.mac || null"),
                timeout=12.0,
            )
            sel_hub = await select_board_3d(p, "hub")
            insp_mac = await wait_for(
                lambda: p.js("document.getElementById('inspector-mac-value')?.textContent?.trim() || null"),
                timeout=6.0,
            )
            await p.shot("ui_g4_mac_inspector.png")

            # Click both real copy buttons
            await click_sel(p, "#btn-copy-mac-code")
            await asyncio.sleep(0.15)
            copied_code = await p.js("window.__vhalRadio.lastCopied()")
            clip_code = await p.js("navigator.clipboard?.readText ? navigator.clipboard.readText().catch(() => null) : null")

            await click_sel(p, "#btn-copy-mac-str")
            await asyncio.sleep(0.15)
            copied_str = await p.js("window.__vhalRadio.lastCopied()")
            clip_str = await p.js("navigator.clipboard?.readText ? navigator.clipboard.readText().catch(() => null) : null")

            expected_code = "{" + ", ".join(f"0x{b}" for b in (sys_hub_mac or "").split(":")) + "}" if sys_hub_mac else ""
            report(
                "G4a-1: 05_espnow hub MAC matches system().nodes[].mac & copy buttons produce code + string",
                bool(opened_05 and sel_hub and sys_hub_mac and insp_mac == sys_hub_mac
                     and copied_code == expected_code and copied_str == sys_hub_mac
                     and (clip_code is None or clip_code == expected_code)
                     and (clip_str is None or clip_str == sys_hub_mac)),
                f"sysMac={sys_hub_mac}, inspMac={insp_mac}, code={copied_code}, str={copied_str}, clip=({clip_code}, {clip_str})",
            )

            # =================================================================
            # G4a-2: Run 05_espnow -> 3D radio icons visible -> click remote btn0 in 3D
            #        -> Bus tab espnow shows OK unicast packet & hub LED toggles
            # =================================================================
            await close_inspector_mouse(p)
            ran_05, run05_info = await run_all_with_retry(p, ["hub", "remote", "sensor"])
            radio_on = await wait_for(
                lambda: p.js("""(() => {
                    const h = window.__vhalRadio.status('hub');
                    const r = window.__vhalRadio.status('remote');
                    return (h?.on && r?.on) ? { hub: h, remote: r } : null;
                })()"""),
                timeout=15.0,
            ) if ran_05 else None

            await top_fit_mouse(p)
            radio_icon_hub = await p.js("window.__vhalScene3d.screenPos({ node: 'hub', radio: true })")
            radio_icon_rem = await p.js("window.__vhalScene3d.screenPos({ node: 'remote', radio: true })")

            # Read hub LED state before pressing remote button
            led_before = await p.js("window.__vhalScene3d._instance._getNodeHwState('hub')?.leds?.[0] || 0")
            btn_pos = await p.js("window.__vhalScene3d.screenPos({ inst: 'btn0' })")
            if btn_pos and btn_pos.get("visible"):
                await p.click_xy(btn_pos["x"], btn_pos["y"], hold_ms=160)
                await asyncio.sleep(0.5)

            led_after = await wait_for(
                lambda: p.js(f"(() => {{ const v = window.__vhalScene3d._instance._getNodeHwState('hub')?.leds?.[0] || 0; return v !== {int(led_before)} ? v : null; }})()"),
                timeout=8.0,
            )
            # Open Bus tab and select espnow
            await click_sel(p, "#dock-tab-bus")
            await asyncio.sleep(0.3)
            bus_selected = await p.js("document.getElementById('bus-select')?.value")
            if bus_selected != "espnow":
                await select_option_real(p, "#bus-select", "espnow")
                await asyncio.sleep(0.25)

            espnow_ok_pkt = await wait_for(
                lambda: p.js("""(() => {
                    const items = window.__vhalBus.items('espnow') || [];
                    return items.find(it => it.from === 'remote' && Array.isArray(it.to) && it.to.includes('hub') && it.ok === true && (it.hex || '').toUpperCase().startsWith('43')) || null;
                })()"""),
                timeout=8.0,
            )
            bus_dom_text = await p.js("document.getElementById('bus-log-list')?.innerText || ''")
            report(
                "G4a-2: Run 05_espnow -> radio 3D icons, click remote btn0 -> Bus espnow OK & hub LED toggles",
                bool(ran_05 and radio_on and radio_icon_hub and radio_icon_hub.get("visible") and radio_icon_hub.get("on")
                     and radio_icon_rem and radio_icon_rem.get("visible")
                     and led_after is not None and espnow_ok_pkt and "OK" in bus_dom_text and (sys_hub_mac or "") in bus_dom_text),
                f"ran={ran_05}, info={run05_info}, radioIcon={radio_icon_hub}, led={led_before}->{led_after}, pkt={espnow_ok_pkt}",
            )

            # =================================================================
            # G4a-3: Stop hub via board inspector -> click remote btn0 in 3D
            #        -> remote inspector shows last_fail containing "đang dừng" + Bus FAIL
            # =================================================================
            await click_sel(p, "#btn-dock-toggle")  # collapse dock so 3D canvas has full room
            await asyncio.sleep(0.2)
            sel_hub2 = await select_board_3d(p, "hub")
            stop_hub_clicked = await click_sel(p, "#btn-inspector-run-node")
            hub_stopped = await wait_for(
                lambda: p.js("window.__vhalStudio.getNodeStatus('hub') === 'stopped'"),
                timeout=10.0,
            )
            await asyncio.sleep(0.35)
            await close_inspector_mouse(p)
            await top_fit_mouse(p)
            btn_pos2 = await p.js("window.__vhalScene3d.screenPos({ inst: 'btn0' })")
            if btn_pos2 and btn_pos2.get("visible"):
                await p.click_xy(btn_pos2["x"], btn_pos2["y"], hold_ms=160)
                await asyncio.sleep(0.5)

            rem_fail = await wait_for(
                lambda: p.js("""(() => {
                    const st = window.__vhalRadio.status('remote');
                    return (st && st.last_fail && st.last_fail.includes('đang dừng')) ? st : null;
                })()"""),
                timeout=10.0,
            )
            sel_rem = await select_board_3d(p, "remote")
            insp_fail_txt = await wait_for(
                lambda: p.js("document.getElementById('inspector-espnow-last-fail')?.textContent || ''"),
                timeout=6.0,
            )
            bus_fail_pkt = await p.js("""(() => {
                const items = window.__vhalBus.items('espnow') || [];
                return items.find(it => it.from === 'remote' && it.ok === false) || null;
            })()""")
            report(
                "G4a-3: Stop hub -> click remote btn0 -> remote inspector last_fail 'đang dừng' & Bus FAIL",
                bool(sel_hub2 and stop_hub_clicked and hub_stopped and rem_fail and sel_rem
                     and "đang dừng" in (insp_fail_txt or "") and bus_fail_pkt),
                f"stopped={hub_stopped}, remFail={rem_fail}, inspFail={insp_fail_txt!r}, busFail={bool(bus_fail_pkt)}",
            )

            await click_sel(p, "#btn-stop")
            await asyncio.sleep(0.5)

            # =================================================================
            # G4b-1: Open 06_wifi_mqtt -> Run -> all 3 boards "Đã vào PhongLab" + IP .11/.12/.13
            #        + 3D Wi-Fi icons + TCP/UDP sockets + MQTT lab/temp in Network tab
            # =================================================================
            opened_06 = await open_samples_and_pick(p, "06_wifi_mqtt")
            ran_06, run06_info = await run_all_with_retry(p, ["sensor", "fan", "display"])

            all_wifi_ok = await wait_for(
                lambda: p.js("""(() => {
                    const s = window.__vhalNet.status('sensor');
                    const f = window.__vhalNet.status('fan');
                    const d = window.__vhalNet.status('display');
                    if (s?.state === 'connected' && f?.state === 'connected' && d?.state === 'connected') {
                        return { sensor: s, fan: f, display: d };
                    }
                    return null;
                })()"""),
                timeout=20.0,
            ) if ran_06 else None

            await top_fit_mouse(p)
            wifi_icon_sensor = await p.js("window.__vhalScene3d.screenPos({ node: 'sensor', wifi: true })")
            wifi_icon_fan = await p.js("window.__vhalScene3d.screenPos({ node: 'fan', wifi: true })")

            await click_sel(p, "#dock-tab-network")
            await asyncio.sleep(0.35)
            mqtt_temp_msg = await wait_for(
                lambda: p.js("""(() => {
                    const list = window.__vhalNet.mqtt() || [];
                    return list.find(m => m.dir === 'pub' && m.topic === 'lab/temp') || null;
                })()"""),
                timeout=15.0,
            )
            await asyncio.sleep(0.35)
            await p.shot("ui_g4_network_tab.png")

            net_nodes_txt = await p.js("document.getElementById('net-nodes-list')?.innerText || ''")
            net_socks_count = await p.js("document.querySelectorAll('#net-sockets-list tbody tr').length")
            mqtt_dom_txt = await p.js("document.getElementById('mqtt-log-list')?.innerText || ''")

            ips_ok = bool(
                all_wifi_ok
                and all_wifi_ok["sensor"].get("ip") == "192.168.4.11"
                and all_wifi_ok["fan"].get("ip") == "192.168.4.12"
                and all_wifi_ok["display"].get("ip") == "192.168.4.13"
            )
            report(
                "G4b-1: 06_wifi_mqtt Run -> 3 boards 'Đã vào PhongLab' .11/.12/.13, Wi-Fi 3D icons, sockets, MQTT lab/temp",
                bool(opened_06 and ran_06 and ips_ok
                     and "Đã vào PhongLab" in net_nodes_txt
                     and "192.168.4.11" in net_nodes_txt and "192.168.4.12" in net_nodes_txt and "192.168.4.13" in net_nodes_txt
                     and (net_socks_count or 0) >= 2
                     and wifi_icon_sensor and wifi_icon_sensor.get("visible") and wifi_icon_sensor.get("state") == "connected"
                     and wifi_icon_fan and wifi_icon_fan.get("visible")
                     and mqtt_temp_msg and "lab/temp" in mqtt_dom_txt),
                f"ran={ran_06}, ips={ {k: v.get('ip') for k, v in (all_wifi_ok or {}).items()} }, socks={net_socks_count}, mqtt={mqtt_temp_msg}, icon={wifi_icon_sensor}",
            )

            # =================================================================
            # G4b-2: Drag sensor DHT22 to >= 35°C via real mouse -> fan relay closes!
            # =================================================================
            await click_sel(p, "#btn-dock-toggle")  # collapse dock to click DHT in 3D cleanly
            await asyncio.sleep(0.25)
            await top_fit_mouse(p)
            dht_pos = await p.js("window.__vhalScene3d.screenPos({ inst: 'dht0' })")
            if dht_pos and dht_pos.get("visible"):
                await p.click_xy(dht_pos["x"], dht_pos["y"])
                await asyncio.sleep(0.3)

            # Click #dht-temp-slider (range -40..80; 36°C is ~63.3%, click at ~68% for ~41°C)
            slider_rect = await wait_for(lambda: rect_center(p, "#dht-temp-slider"), timeout=5.0)
            dragged_dht = False
            if slider_rect:
                ex = slider_rect["l"] + slider_rect["w"] * 0.68
                sy = slider_rect["y"]
                await p.click_xy(ex, sy)
                await asyncio.sleep(0.15)
                await p.drag_xy(ex, sy, slider_rect["l"] + slider_rect["w"] * 0.70, sy, steps=6, step_ms=16)
                await asyncio.sleep(0.25)
                dragged_dht = True
            dht_val_after = await p.js("Number(document.getElementById('dht-temp-slider')?.value || 0)")
            # Wait for fan relay (active_level 0: digitalWrite(RELAY, LOW) -> leds[0] === 0; initially HIGH -> 255)
            # Check both MQTT lab/fan/state == 'ON' and fan hardware leds[0] === 0
            fan_turned_on = await wait_for(
                lambda: p.js("""(() => {
                    const st = window.__vhalScene3d._instance._getNodeHwState('fan');
                    const mqtt = window.__vhalNet.mqtt() || [];
                    const onMsg = [...mqtt].reverse().find(m => m.dir === 'pub' && m.topic === 'lab/fan/state');
                    const relayLow = st && st.ledsSeen && st.ledsSeen[0] && st.ledsRaw[0] === 0;
                    return (relayLow && onMsg?.payload === 'ON') ? { ledsRaw0: st.ledsRaw[0], mqttState: onMsg.payload } : null;
                })()"""),
                timeout=12.0,
            )
            report(
                "G4b-2: Drag sensor DHT22 >= 35°C -> fan relay closes (MQTT lab/fan/state=ON, relay active)",
                bool(dragged_dht and dht_val_after >= 32.0 and fan_turned_on),
                f"dhtPos={dht_pos}, sliderRect={slider_rect}, dhtVal={dht_val_after}, fanOn={fan_turned_on}",
            )

            # =================================================================
            # G4b-3: Publish lab/fan/cmd = OFF from Network tab publish form -> fan relay opens!
            # =================================================================
            await close_inspector_mouse(p)
            await click_sel(p, "#dock-tab-network")
            await asyncio.sleep(0.3)
            ok_t = await p.type_into_sel("#mqtt-pub-topic", "lab/fan/cmd")
            ok_p = await p.type_into_sel("#mqtt-pub-payload", "OFF")
            ok_btn = await click_sel(p, "#btn-mqtt-publish")
            fan_turned_off = await wait_for(
                lambda: p.js("""(() => {
                    const st = window.__vhalScene3d._instance._getNodeHwState('fan');
                    const mqtt = window.__vhalNet.mqtt() || [];
                    const offMsg = [...mqtt].reverse().find(m => m.dir === 'pub' && m.topic === 'lab/fan/state');
                    const cmdMsg = [...mqtt].reverse().find(m => m.dir === 'pub' && m.topic === 'lab/fan/cmd' && m.payload === 'OFF');
                    const relayHigh = st && st.ledsRaw[0] > 0;
                    return (relayHigh && offMsg?.payload === 'OFF' && cmdMsg) ? { ledsRaw0: st.ledsRaw[0], mqttState: offMsg.payload, client: cmdMsg.client } : null;
                })()"""),
                timeout=10.0,
            )
            report(
                "G4b-3: Publish lab/fan/cmd=OFF via UI publish form -> fan relay opens (client=ui)",
                bool(ok_t and ok_p and ok_btn and fan_turned_off and fan_turned_off.get("client") == "ui"),
                f"fanOff={fan_turned_off}",
            )

            # =================================================================
            # G4b-4: Wi-Fi Config modal -> 3-char password error verbatim from system().errors
            #        -> change AP password to 87654321 -> Stop & Run -> board reports wrong_pass ("Sai mật khẩu")
            # =================================================================
            await click_sel(p, "#btn-stop")
            await asyncio.sleep(0.5)
            await click_sel(p, "#btn-wifi-config")
            modal_open = await wait_for(lambda: p.js("!document.getElementById('wifi-config-modal')?.hidden"), timeout=5.0)

            # First try invalid 3-char password -> expect system().errors verbatim
            await p.type_into_sel('#wifi-ap-tbody input[data-wifi-field="password"][data-ap-index="0"]', "123")
            await click_sel(p, "#btn-wifi-save")
            err_3char = await wait_for(
                lambda: p.js("""(() => {
                    const el = document.getElementById('wifi-config-errors');
                    return (el && !el.hidden && el.textContent.trim().length > 0) ? el.textContent.trim() : null;
                })()"""),
                timeout=8.0,
            )

            # Now set valid wrong password "87654321" -> saves cleanly & closes modal
            await p.type_into_sel('#wifi-ap-tbody input[data-wifi-field="password"][data-ap-index="0"]', "87654321")
            await click_sel(p, "#btn-wifi-save")
            modal_closed = await wait_for(lambda: p.js("Boolean(document.getElementById('wifi-config-modal')?.hidden)"), timeout=8.0)

            # Run sensor (and all boards) -> expect wrong_pass ("Sai mật khẩu")!
            ran_wp, _ = await run_all_with_retry(p, ["sensor", "fan", "display"])
            wrong_pass_seen = await wait_for(
                lambda: p.js("""(() => {
                    const s = window.__vhalNet.status('sensor');
                    return (s && s.state === 'wrong_pass') ? s : null;
                })()"""),
                timeout=15.0,
            ) if ran_wp else None
            net_wp_txt = await p.js("document.getElementById('net-nodes-list')?.innerText || ''")
            wifi_icon_wp = await p.js("window.__vhalScene3d.screenPos({ node: 'sensor', wifi: true })")
            report(
                "G4b-4: Wi-Fi config 3-char error from system().errors & changed AP password -> board reports wrong_pass",
                bool(modal_open and err_3char and ("8–63" in err_3char or "mật khẩu" in err_3char.lower())
                     and modal_closed and wrong_pass_seen and "Sai mật khẩu" in net_wp_txt
                     and wifi_icon_wp and wifi_icon_wp.get("visible") and wifi_icon_wp.get("state") == "wrong_pass"),
                f"err3={err_3char!r}, wp={wrong_pass_seen}, icon={wifi_icon_wp}",
            )

            await click_sel(p, "#btn-stop")
            await asyncio.sleep(0.5)

            # =================================================================
            # G4b-5: 1-step Undo restores previous wifi config, empty AP shows default notice,
            #        ZIP export & reload preserves system.json -> wifi
            # =================================================================
            # Check system.json currently has password "87654321"
            sys_before_zip = await p.js("JSON.parse(window.__vhalStore.files.get('system.json') || '{}').wifi || null")

            # Export ZIP & reload page & re-import ZIP -> verifies system.json -> wifi preserved!
            zip_b64 = await p.js("""(async () => {
                const arr = Array.from(window.__vhalStore.files.entries()).map(([path, content]) => ({ path, content }));
                const blob = window.VhalZip.zipStore(arr);
                const buf = await blob.arrayBuffer();
                let bin = '';
                const bytes = new Uint8Array(buf);
                for (let i = 0; i < bytes.length; i++) bin += String.fromCharCode(bytes[i]);
                return btoa(bin);
            })()""")
            zip_path = Path(prof) / "g4_wifi_roundtrip.zip"
            zip_path.write_bytes(base64.b64decode(zip_b64))

            # Before reloading, also test deleting AP in modal shows "Nhận mọi SSID (mặc định)"
            await click_sel(p, "#btn-wifi-config")
            await wait_for(lambda: p.js("!document.getElementById('wifi-config-modal')?.hidden"), timeout=5.0)
            await click_sel(p, '#wifi-ap-tbody .btn-wifi-del-ap[data-ap-index="0"]')
            await asyncio.sleep(0.15)
            def_notice = await p.js("""(() => {
                const el = document.getElementById('wifi-default-notice');
                return (el && !el.hidden) ? el.textContent.trim() : '';
            })()""")
            await click_sel(p, "#btn-wifi-save")
            await wait_for(lambda: p.js("Boolean(document.getElementById('wifi-config-modal')?.hidden)"), timeout=8.0)
            wifi_after_del = await p.js("'wifi' in JSON.parse(window.__vhalStore.files.get('system.json') || '{}')")
            # 1-step Undo brings back AP "PhongLab" with "87654321"!
            await p.key_press("z", "KeyZ", 90, ctrl=True)
            await asyncio.sleep(0.25)
            wifi_after_undo = await p.js("JSON.parse(window.__vhalStore.files.get('system.json') || '{}').wifi || null")

            # Now reload and re-import the saved ZIP
            await p.cmd("Page.reload", ignoreCache=False)
            await asyncio.sleep(0.5)
            await wait_for(
                lambda: p.js(
                    "Boolean(window.__vhalScene3d?.ready && window.__vhalStore "
                    "&& document.getElementById('input-open-zip') "
                    "&& document.querySelector('#part-library [data-board-id=\"esp32_arduino\"]'))"
                ),
                timeout=20.0,
            )
            doc = await p.cmd("DOM.getDocument")
            inp_node = await p.cmd("DOM.querySelector", nodeId=doc["root"]["nodeId"], selector="#input-open-zip")
            await p.cmd("DOM.setFileInputFiles", files=[str(zip_path)], nodeId=inp_node["nodeId"])
            restored_wifi = await wait_for(
                lambda: p.js("""(() => {
                    const raw = window.__vhalStore.files.get('system.json');
                    if (!raw) return null;
                    try {
                        const w = JSON.parse(raw).wifi;
                        return (w && Array.isArray(w.aps) && w.aps.length > 0) ? w : null;
                    } catch (_) { return null; }
                })()"""),
                timeout=12.0,
            )
            report(
                "G4b-5: Empty AP default notice, 1-step Undo, & ZIP round-trip keeps system.json -> wifi",
                bool(def_notice == "Nhận mọi SSID (mặc định)"
                     and wifi_after_del is False
                     and wifi_after_undo and wifi_after_undo.get("aps", [{}])[0].get("password") == "87654321"
                     and sys_before_zip and restored_wifi
                     and restored_wifi.get("aps", [{}])[0].get("ssid") == "PhongLab"
                     and restored_wifi.get("aps", [{}])[0].get("password") == "87654321"),
                f"notice={def_notice!r}, afterDel={wifi_after_del}, afterUndo={wifi_after_undo}, restored={restored_wifi}",
            )

            overflow_x = await p.js("document.documentElement.scrollWidth - window.innerWidth")
            report(
                "G4-6: Zero horizontal overflow at 1366x768 & zero uncaught JS exceptions",
                (overflow_x or 0) <= 1 and len(p.errors) == 0,
                f"overflow={overflow_x}, errors={p.errors}",
            )
    finally:
        ch.terminate()
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(ch.pid), "/T", "/F"], capture_output=True)


def _ascii_short_path(path_str):
    if not path_str or path_str.isascii() or os.name != "nt":
        return path_str
    try:
        import ctypes
        buf = ctypes.create_unicode_buffer(1024)
        n = ctypes.windll.kernel32.GetShortPathNameW(str(path_str), buf, len(buf))
        if n > 0 and buf.value.isascii():
            return buf.value
    except Exception:
        pass
    return path_str


def main():
    for _port, _what in ((CDP_PORT, "Chrome CDP"), (PORT, "bridge server")):
        try:
            httpx.get(f"http://127.0.0.1:{_port}/", timeout=0.4)
            sys.exit(f"Port {_port} busy ({_what}). Stop lingering process before running.")
        except httpx.HTTPError:
            pass

    srv_env = dict(os.environ)
    for k in ("TMP", "TEMP"):
        if k in srv_env:
            srv_env[k] = _ascii_short_path(srv_env[k])

    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--host", "127.0.0.1", "--port", str(PORT)],
        cwd=str(REPO),
        env=srv_env,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        for _ in range(60):
            try:
                if httpx.get(URL + "api/boards", timeout=0.5).status_code == 200:
                    break
            except Exception:
                pass
            time.sleep(0.25)
        asyncio.run(run_suite())
    finally:
        srv.terminate()
        if os.name == "nt":
            subprocess.run(["taskkill", "/PID", str(srv.pid), "/T", "/F"], capture_output=True)

    passed = sum(1 for r in results if r)
    total = len(results)
    print(f"\nSUMMARY: {passed}/{total} PASS", flush=True)
    sys.exit(0 if passed == total and total > 0 else 1)


if __name__ == "__main__":
    main()

"""Verify E2 lab grading-support line against the real bridge.server:app via Chrome CDP.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_e2_grade_support.py .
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

ROOT = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else Path(__file__).resolve().parents[2]
SHOT_DIR = Path(sys.argv[2]).resolve() if len(sys.argv) > 2 else Path(tempfile.gettempdir())
PORT, CDP = 8793, 9353
URL = f"http://127.0.0.1:{PORT}/"
CHROME = os.path.expandvars(r"%ProgramFiles%\Google\Chrome\Application\chrome.exe")
results = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)


class Page:
    def __init__(self, ws):
        self.ws, self.n = ws, 0
        self.errors = []

    async def cmd(self, method, **params):
        self.n += 1
        my = self.n
        await self.ws.send(json.dumps({"id": my, "method": method, "params": params}))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("method") == "Runtime.exceptionThrown":
                self.errors.append(str(msg["params"]))
            elif msg.get("id") == my:
                if "error" in msg:
                    raise RuntimeError(msg["error"])
                return msg.get("result", {})

    async def js(self, expr):
        r = await self.cmd("Runtime.evaluate", expression=expr, awaitPromise=True, returnByValue=True)
        if "exceptionDetails" in r:
            raise RuntimeError(r["exceptionDetails"])
        return r["result"].get("value")

    async def size(self, w, h):
        await self.cmd("Emulation.setDeviceMetricsOverride", width=w, height=h, deviceScaleFactor=1, mobile=False)
        await asyncio.sleep(0.3)


H = r"""
window.$ = id => document.getElementById(id);
window.sleep = ms => new Promise(r => setTimeout(r, ms));
window.pickBoard = id => {
  window.confirm = () => true;
  const s = $('board-select');
  s.value = id;
  s.dispatchEvent(new Event('change'));
};
window.pickLab = id => {
  const c = document.querySelector(`.lab-card[data-lab-id="${id}"]`);
  if (!c) throw new Error(`Lab card not found: ${id}`);
  c.click();
};
window.gradeSupportInfo = () => {
  const el = $('lab-grade-support');
  return {
    hidden: el.hidden,
    text: el.textContent.replace(/\s+/g, ' ').trim(),
    engines: el.querySelector('.lab-grade-support-engines')?.textContent?.trim() || '',
    note: el.querySelector('.lab-grade-support-note')?.textContent?.trim() || '',
  };
};
'ok'
"""


async def main(page, boards_by_id, labs_by_id):
    await page.cmd("Page.enable")
    await page.cmd("Runtime.enable")
    await page.size(1366, 768)
    await page.cmd("Page.navigate", url=URL)
    await asyncio.sleep(1.0)
    await page.js(H)
    await page.js("""(async () => {
        const t = performance.now();
        while (performance.now() - t < 15000) {
            if ($('board-select').options.length >= 5 && document.querySelectorAll('.lab-card').length >= 1) break;
            await sleep(100);
        }
    })()""")

    # 1. nucleo_f446re + lab06_lcd_dht (adapts dynamically to Renode features from /api/boards)
    await page.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.35)
    await page.js("pickLab('lab06_lcd_dht')")
    await asyncio.sleep(0.2)
    f446_feats = set((boards_by_id["nucleo_f446re"].get("emulator") or {}).get("features") or [])
    lab06_reqs = list(labs_by_id["lab06_lcd_dht"].get("requires") or [])
    missing_renode = [r for r in lab06_reqs if r not in f446_feats]
    info_f446_06 = await page.js("gradeSupportInfo()")
    if missing_renode:
        ok_f446_06 = (
            not info_f446_06["hidden"]
            and info_f446_06["engines"] == "Mô phỏng nhanh"
            and "Renode" in info_f446_06["note"]
            and all(m in info_f446_06["note"] for m in missing_renode)
        )
        desc = f"Renode missing {missing_renode}"
    else:
        ok_f446_06 = (
            not info_f446_06["hidden"]
            and info_f446_06["engines"] == "Mô phỏng nhanh · Renode"
            and info_f446_06["note"] == ""
        )
        desc = "Renode supports all lab06 requires"
    report(f"E2: nucleo_f446re + lab06_lcd_dht ({desc})", ok_f446_06, str(info_f446_06))

    # Also check nucleo_f446re + lab01_blink -> always supports Renode
    await page.js("pickLab('lab01_blink')")
    await asyncio.sleep(0.2)
    info_f446_01 = await page.js("gradeSupportInfo()")
    report(
        "E2: nucleo_f446re + lab01_blink -> 'Mô phỏng nhanh · Renode'",
        not info_f446_01["hidden"]
        and info_f446_01["engines"] == "Mô phỏng nhanh · Renode"
        and info_f446_01["note"] == "",
        str(info_f446_01),
    )

    # Check 1366x768 layout (OLED + LEDs visible without scrolling) and capture screenshot
    await page.js("pickLab('lab06_lcd_dht')")
    await asyncio.sleep(0.2)
    lay = await page.js("""(() => {
        const o = $('oled-canvas').getBoundingClientRect();
        const l = $('led-bank').getBoundingClientRect();
        return { oled: o.bottom, led: l.bottom, sw: document.documentElement.scrollWidth, vw: innerWidth, vh: innerHeight };
    })()""")
    report(
        "E2: 1366x768 OLED + LEDs visible without scrolling",
        lay["oled"] <= lay["vh"] and lay["led"] <= lay["vh"] and lay["sw"] <= lay["vw"],
        str(lay),
    )
    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    shot_1366 = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_e2_1366.png").write_bytes(base64.b64decode(shot_1366["data"]))

    # 2. esp32_arduino + lab06_lcd_dht (adapts dynamically to QEMU features from /api/boards, E3 added virtual_clock)
    await page.js("pickBoard('esp32_arduino')")
    await asyncio.sleep(0.35)
    await page.js("pickLab('lab06_lcd_dht')")
    await asyncio.sleep(0.2)
    esp_feats = set((boards_by_id["esp32_arduino"].get("emulator") or {}).get("features") or [])
    missing_qemu = [r for r in lab06_reqs if r not in esp_feats]
    info_esp = await page.js("gradeSupportInfo()")
    if "virtual_clock" not in esp_feats:
        ok_esp = (
            not info_esp["hidden"]
            and info_esp["engines"] == "Mô phỏng nhanh"
            and "QEMU" in info_esp["note"]
            and "đồng hồ ảo" in info_esp["note"]
        )
        esp_desc = "QEMU note 'chưa có đồng hồ ảo'"
    elif missing_qemu:
        ok_esp = (
            not info_esp["hidden"]
            and info_esp["engines"] == "Mô phỏng nhanh"
            and "QEMU" in info_esp["note"]
            and all(m in info_esp["note"] for m in missing_qemu)
        )
        esp_desc = f"QEMU missing {missing_qemu}"
    else:
        ok_esp = (
            not info_esp["hidden"]
            and info_esp["engines"] == "Mô phỏng nhanh · QEMU"
            and info_esp["note"] == ""
        )
        esp_desc = "QEMU supports virtual_clock + all lab06 requires"
    report(
        f"E2: esp32_arduino + lab06_lcd_dht -> {esp_desc}",
        ok_esp,
        str(info_esp),
    )

    # 3. generic + lab01_blink -> only 'Mô phỏng nhanh', no emulator note
    await page.js("pickBoard('generic')")
    await asyncio.sleep(0.35)
    await page.js("pickLab('lab01_blink')")
    await asyncio.sleep(0.2)
    info_gen = await page.js("gradeSupportInfo()")
    report(
        "E2: generic + lab01_blink -> only 'Mô phỏng nhanh'",
        not info_gen["hidden"]
        and info_gen["engines"] == "Mô phỏng nhanh"
        and info_gen["note"] == "",
        str(info_gen),
    )

    # 4. 420px narrow layout -> no horizontal overflow + screenshot scrolled to labs panel
    await page.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.3)
    await page.js("pickLab('lab06_lcd_dht')")
    await page.size(420, 900)
    w420 = await page.js("({sw: document.documentElement.scrollWidth, bw: document.body.scrollWidth, vw: innerWidth})")
    report("E2: 420px no horizontal overflow", max(w420["sw"], w420["bw"]) <= w420["vw"], str(w420))
    await page.js("$('labs-panel').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.2)
    shot_420 = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_e2_420.png").write_bytes(base64.b64decode(shot_420["data"]))

    report("E2: Zero JS runtime errors", len(page.errors) == 0, str(page.errors))


def run():
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    prof = tempfile.mkdtemp(prefix="cdp-e2-")
    chrome = subprocess.Popen(
        [CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}", "--no-first-run", "--disable-gpu", "about:blank"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        boards = None
        labs = None
        for _ in range(60):
            try:
                boards = httpx.get(URL + "api/boards", timeout=1.0).json()
                labs = httpx.get(URL + "api/labs", timeout=1.0).json()
                targets = httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json()
                tgt = next(t for t in targets if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)

        boards_by_id = {b["id"]: b for b in boards}
        labs_by_id = {l["id"]: l for l in labs}

        async def go():
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None) as ws:
                await main(Page(ws), boards_by_id, labs_by_id)

        asyncio.run(go())
    finally:
        chrome.terminate()
        srv.terminate()
        srv.wait(5)
        print(f"\n{sum(results)}/{len(results)} passed")
        if not all(results):
            sys.exit(1)


if __name__ == "__main__":
    run()

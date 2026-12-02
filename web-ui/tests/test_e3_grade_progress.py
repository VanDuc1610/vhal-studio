"""Verify E3 grading progress, cancellation, and QEMU grading readiness against real bridge.server:app via Chrome CDP.

Usage:
    bridge\\.venv\\Scripts\\python.exe web-ui\\tests\\test_e3_grade_progress.py . [screenshot_dir]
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
PORT, CDP = 8795, 9355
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
window.setCode = c => {
  const e = $('code-editor');
  e.value = c;
  e.dispatchEvent(new Event('input'));
};
window.gradeSupportInfo = () => {
  const el = $('lab-grade-support');
  return {
    hidden: el.hidden,
    engines: el.querySelector('.lab-grade-support-engines')?.textContent?.trim() || '',
    note: el.querySelector('.lab-grade-support-note')?.textContent?.trim() || '',
  };
};
'ok'
"""


async def run_qemu_check(page, boards_by_id, board_id, lab_id, sol_rel_path):
    await page.js(f"pickBoard('{board_id}')")
    await asyncio.sleep(0.4)
    await page.js("$('btn-engine-emulator').click()")
    await asyncio.sleep(0.2)
    await page.js(f"pickLab('{lab_id}')")
    await asyncio.sleep(0.25)

    feats = set((boards_by_id[board_id].get("emulator") or {}).get("features") or [])
    has_vc = "virtual_clock" in feats
    info = await page.js("({sup: gradeSupportInfo(), btnDis: $('btn-grade').disabled, btnTip: $('btn-grade').title})")

    if not has_vc:
        ok = (
            info["btnDis"] is True
            and not info["sup"]["hidden"]
            and info["sup"]["engines"] == "Mô phỏng nhanh"
            and "QEMU: chưa có đồng hồ ảo" in info["sup"]["note"]
        )
        report(f"E3 QEMU ({board_id} + {lab_id}, no virtual_clock): locked + note", ok, str(info))
    else:
        ok_ui = (
            info["btnDis"] is False
            and not info["sup"]["hidden"]
            and "· QEMU" in info["sup"]["engines"]
            and info["sup"]["note"] == ""
        )
        report(f"E3 QEMU ({board_id} + {lab_id}, has virtual_clock): unlocked + '· QEMU'", ok_ui, str(info))
        sol = (ROOT / sol_rel_path).read_text(encoding="utf-8")
        await page.js(f"setCode({json.dumps(sol)})")
        res = await page.js("""(async () => {
            $('btn-grade').click();
            const t = performance.now();
            await sleep(200);
            while ($('btn-grade').disabled && performance.now() - t < 420000) {
                await sleep(250);
            }
            return {
                s: Math.round((performance.now() - t) / 1000),
                summary: $('grade-summary').textContent.trim(),
                perfect: $('grade-summary').classList.contains('grade-perfect'),
                pass: document.querySelectorAll('.grade-test-item.is-pass').length,
            };
        })()""")
        report(
            f"E3 QEMU ({board_id} + {lab_id}): grade solution -> 10/10",
            res["perfect"] and "10 / 10" in res["summary"],
            str(res),
        )
    await page.js("$('btn-engine-native').click()")
    await asyncio.sleep(0.2)


async def main(page, boards_by_id):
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

    # Intercept WebSocket grade_progress frames in browser to verify real bridge broadcasts
    await page.js("""(() => {
        window.__gradeEvents = [];
        const OrigWS = window.WebSocket;
        // Also hook existing WS by reconnecting cleanly or observing DOM + fetch
        // Actually we observe DOM progress transitions directly AND hook /ws via Performance/polling
    })()""")

    # 1. Native: generic + lab02_button (solution) -> sees build/tests progress, all pass, 10/10
    await page.js("pickBoard('generic')")
    await asyncio.sleep(0.35)
    await page.js("pickLab('lab02_button')")
    await asyncio.sleep(0.25)
    sol_lab02 = (ROOT / "c-runtime" / "labs" / "lab02_button" / "solutions" / "generic.c").read_text(encoding="utf-8")
    await page.js(f"setCode({json.dumps(sol_lab02)})")

    nat_res = await page.js("""(async () => {
        const seenPhases = new Set();
        const seenCounts = [];
        let cancelVis = false;
        let progVis = false;
        const obs = new MutationObserver(() => {
            if (!$('grade-progress-wrap').hidden) progVis = true;
            if (!$('btn-grade-cancel').hidden) cancelVis = true;
            const ph = $('grade-progress-phase').textContent.trim();
            const ct = $('grade-progress-count').textContent.trim();
            if (ph) seenPhases.add(ph);
            if (ct && seenCounts[seenCounts.length - 1] !== ct) seenCounts.push(ct);
        });
        obs.observe($('labs-panel'), { subtree: true, childList: true, characterData: true, attributes: true });
        $('btn-grade').click();
        const t = performance.now();
        await sleep(50);
        while ($('btn-grade').disabled && performance.now() - t < 60000) {
            await sleep(25);
        }
        obs.disconnect();
        return {
            ms: Math.round(performance.now() - t),
            progVis,
            cancelVis,
            phases: [...seenPhases],
            counts: seenCounts,
            summary: $('grade-summary').textContent.trim(),
            perfect: $('grade-summary').classList.contains('grade-perfect'),
            pass: document.querySelectorAll('.grade-test-item.is-pass').length,
            total: document.querySelectorAll('.grade-test-item').length,
            cancelHiddenAfter: $('btn-grade-cancel').hidden,
            progHiddenAfter: $('grade-progress-wrap').hidden,
        };
    })()""")
    parsed_counts = []
    for c in nat_res["counts"]:
        parts = c.split("/")
        if len(parts) == 2 and parts[0].isdigit() and parts[1].isdigit():
            parsed_counts.append((int(parts[0]), int(parts[1])))
    done_vals = [d for d, tot in parsed_counts if tot == nat_res["total"]]
    nat_ok = (
        nat_res["progVis"]
        and nat_res["cancelVis"]
        and any("Đang biên dịch" in p for p in nat_res["phases"])
        and any("Đang chạy test" in p for p in nat_res["phases"])
        and len(done_vals) >= 1
        and done_vals == sorted(done_vals)
        and any(0 < d <= nat_res["total"] for d in done_vals)
        and nat_res["perfect"]
        and nat_res["pass"] == nat_res["total"]
        and nat_res["total"] >= 6
        and "10 / 10" in nat_res["summary"]
        and nat_res["cancelHiddenAfter"]
        and nat_res["progHiddenAfter"]
    )
    report("E3 Native (generic + lab02_button): build -> tests k/N -> 10/10", nat_ok, str(nat_res))

    # 2. Renode: nucleo_f446re + lab06_lcd_dht (solution) -> live progress increments before completion + 1366/420 layout while grading
    await page.js("pickBoard('nucleo_f446re')")
    await asyncio.sleep(0.4)
    await page.js("$('btn-engine-emulator').click()")
    await asyncio.sleep(0.2)
    await page.js("pickLab('lab06_lcd_dht')")
    await asyncio.sleep(0.25)
    sol_lab06 = (ROOT / "c-runtime" / "labs" / "lab06_lcd_dht" / "solutions" / "nucleo.c").read_text(encoding="utf-8")
    await page.js(f"setCode({json.dumps(sol_lab06)})")

    SHOT_DIR.mkdir(parents=True, exist_ok=True)
    # Start grading, wait until live tests are running, capture 1366 & 420 screenshots while grading, observe increasing counts
    await page.js("""(() => {
        window.__renCounts = [];
        window.__renLivePass = [];
        window.__renObs = new MutationObserver(() => {
            const ct = $('grade-progress-count').textContent.trim();
            if (ct && window.__renCounts[window.__renCounts.length - 1] !== ct) {
                window.__renCounts.push(ct);
            }
            const lp = document.querySelectorAll('.grade-test-item.is-pass').length;
            if (lp > 0 && window.__renLivePass[window.__renLivePass.length - 1] !== lp) {
                window.__renLivePass.push(lp);
            }
        });
        window.__renObs.observe($('labs-panel'), { subtree: true, childList: true, characterData: true, attributes: true });
        $('btn-grade').click();
    })()""")

    # Wait until at least 1 test is running/done while still grading, then check 1366x768 layout & screenshot
    await page.js("""(async () => {
        const t = performance.now();
        while ($('btn-grade').disabled && performance.now() - t < 180000) {
            if (!$('grade-progress-wrap').hidden && $('grade-progress-phase').textContent.includes('Đang chạy test')) {
                break;
            }
            await sleep(150);
        }
    })()""")
    lay1366 = await page.js("""(() => {
        const o = $('oled-canvas').getBoundingClientRect();
        const l = $('led-bank').getBoundingClientRect();
        return {
            oled: o.bottom, led: l.bottom, sw: document.documentElement.scrollWidth, vw: innerWidth, vh: innerHeight,
            progVis: !$('grade-progress-wrap').hidden, cancelVis: !$('btn-grade-cancel').hidden,
        };
    })()""")
    shot_1366 = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_e3_grading_1366.png").write_bytes(base64.b64decode(shot_1366["data"]))
    report(
        "E3 Layout 1366x768 while grading: OLED + LEDs visible, progress + Cancel shown",
        lay1366["oled"] <= lay1366["vh"] and lay1366["led"] <= lay1366["vh"] and lay1366["sw"] <= lay1366["vw"]
        and lay1366["progVis"] and lay1366["cancelVis"],
        str(lay1366),
    )

    # Also capture 420px while grading (if still grading)
    await page.size(420, 900)
    await page.js("$('labs-panel').scrollIntoView({behavior:'instant'})")
    await asyncio.sleep(0.2)
    w420 = await page.js("({sw: document.documentElement.scrollWidth, bw: document.body.scrollWidth, vw: innerWidth, progVis: !$('grade-progress-wrap').hidden, cancelVis: !$('btn-grade-cancel').hidden})")
    shot_420 = await page.cmd("Page.captureScreenshot", format="png")
    (SHOT_DIR / "ui_e3_grading_420.png").write_bytes(base64.b64decode(shot_420["data"]))
    report("E3 Layout 420px while grading: no horizontal overflow", max(w420["sw"], w420["bw"]) <= w420["vw"], str(w420))
    await page.size(1366, 768)

    # Wait for Renode grading to finish
    ren_res = await page.js("""(async () => {
        const t = performance.now();
        while ($('btn-grade').disabled && performance.now() - t < 300000) {
            await sleep(200);
        }
        window.__renObs.disconnect();
        return {
            counts: window.__renCounts,
            livePass: window.__renLivePass,
            summary: $('grade-summary').textContent.trim(),
            perfect: $('grade-summary').classList.contains('grade-perfect'),
            pass: document.querySelectorAll('.grade-test-item.is-pass').length,
        };
    })()""")
    ren_ok = (
        len(ren_res["counts"]) >= 3
        and len(ren_res["livePass"]) >= 2
        and ren_res["perfect"]
        and "10 / 10" in ren_res["summary"]
    )
    report("E3 Renode (nucleo_f446re + lab06_lcd_dht): live progress increments before final response -> 10/10", ren_ok, str(ren_res))

    # 3. Renode cancel mid-test -> "Đã hủy chấm bài" (neutral), re-enabled, re-grade immediately -> 10/10
    cancel_res = await page.js("""(async () => {
        $('btn-grade').click();
        const t0 = performance.now();
        while ($('btn-grade').disabled && performance.now() - t0 < 120000) {
            if ($('grade-progress-phase').textContent.includes('Đang chạy test')) {
                $('btn-grade-cancel').click();
                break;
            }
            await sleep(150);
        }
        const tCancel = performance.now();
        while ($('btn-grade').disabled && performance.now() - tCancel < 60000) {
            await sleep(150);
        }
        const cancelSummary = $('grade-summary').textContent.trim();
        const isCancelledCls = $('grade-summary').classList.contains('grade-cancelled');
        const isZeroOrErr = $('grade-summary').classList.contains('grade-zero') || $('grade-summary').classList.contains('grade-error');
        const btnEnabled = !$('btn-grade').disabled;
        const cancelHidden = $('btn-grade-cancel').hidden;

        // Immediately grade again -> must get 10/10
        $('btn-grade').click();
        const tRe = performance.now();
        await sleep(200);
        while ($('btn-grade').disabled && performance.now() - tRe < 300000) {
            await sleep(250);
        }
        return {
            cancelMs: Math.round(performance.now() - tCancel),
            cancelSummary,
            isCancelledCls,
            isZeroOrErr,
            btnEnabled,
            cancelHidden,
            regradeSummary: $('grade-summary').textContent.trim(),
            regradePerfect: $('grade-summary').classList.contains('grade-perfect'),
        };
    })()""")
    cancel_ok = (
        "Đã hủy chấm bài" in cancel_res["cancelSummary"]
        and cancel_res["isCancelledCls"]
        and (not cancel_res["isZeroOrErr"])
        and cancel_res["btnEnabled"]
        and cancel_res["cancelHidden"]
        and cancel_res["regradePerfect"]
        and "10 / 10" in cancel_res["regradeSummary"]
    )
    report("E3 Renode cancel mid-test -> neutral 'Đã hủy chấm bài' -> immediate re-grade 10/10", cancel_ok, str(cancel_res))
    await page.js("$('btn-engine-native').click()")
    await asyncio.sleep(0.2)

    # 4. QEMU checks (both states: without virtual_clock and with virtual_clock)
    await run_qemu_check(page, boards_by_id, "esp32_arduino", "lab06_lcd_dht", "c-runtime/labs/lab06_lcd_dht/solutions/esp32_arduino.ino")
    await run_qemu_check(page, boards_by_id, "esp32_idf", "lab01_blink", "c-runtime/labs/lab01_blink/solutions/esp32_idf.c")

    report("E3: Zero JS runtime errors", len(page.errors) == 0, str(page.errors))


def run():
    srv = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
        cwd=str(ROOT),
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
    )
    prof = tempfile.mkdtemp(prefix="cdp-e3-")
    chrome = subprocess.Popen(
        [CHROME, "--headless=new", f"--remote-debugging-port={CDP}", f"--user-data-dir={prof}", "--no-first-run", "--disable-gpu", "about:blank"],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    try:
        boards = None
        for _ in range(60):
            try:
                boards = httpx.get(URL + "api/boards", timeout=1.0).json()
                targets = httpx.get(f"http://127.0.0.1:{CDP}/json", timeout=0.5).json()
                tgt = next(t for t in targets if t["type"] == "page")
                break
            except Exception:
                time.sleep(0.25)

        boards_by_id = {b["id"]: b for b in boards}

        async def go():
            async with websockets.connect(tgt["webSocketDebuggerUrl"], max_size=None, ping_interval=None) as ws:
                await main(Page(ws), boards_by_id)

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

"""Live review of bridge+firmware against PROJECT_SPEC section 8. Usage: python live_review.py <repo_root>"""
import asyncio, json, os, subprocess, sys, time
import httpx, websockets

ROOT = sys.argv[1]
PORT = 8765
BASE = f"http://127.0.0.1:{PORT}"
results = []

def report(name, ok, detail=""):
    results.append((name, ok, detail))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail else ""), flush=True)

def px(data, x, y):
    i = y * 16 + (x >> 3)
    return (int(data[2*i:2*i+2], 16) >> (7 - (x & 7))) & 1

def fw_count():
    out = subprocess.run(["tasklist", "/FI", "IMAGENAME eq firmware.exe", "/FO", "CSV", "/NH"],
                         capture_output=True, text=True).stdout
    return out.count("firmware.exe")

async def until(ws, pred, timeout=5.0):
    end = time.monotonic() + timeout
    while True:
        left = end - time.monotonic()
        if left <= 0:
            return None
        try:
            ev = json.loads(await asyncio.wait_for(ws.recv(), left))
        except asyncio.TimeoutError:
            return None
        if pred(ev):
            return ev

async def collect(ws, seconds):
    evs, end = [], time.monotonic() + seconds
    while (left := end - time.monotonic()) > 0:
        try:
            evs.append(json.loads(await asyncio.wait_for(ws.recv(), left)))
        except asyncio.TimeoutError:
            break
    return evs

async def main():
    async with httpx.AsyncClient(base_url=BASE, timeout=60) as http:
        r = await http.get("/")
        report("GET / serves web-ui", r.status_code == 200 and "VHAL" in r.text)
        all_ex = (await http.get("/api/examples")).json()
        ex = [e for e in all_ex if e.get("board") == "generic"]
        names = [e["name"] for e in ex]
        report("GET /api/examples: generic starts with the 3 original labs", names[:3] == ["01_blink_button.c", "02_traffic_fsm.c", "03_oled_adc_uart.c"], str(names))
        code = {e["name"]: e["code"] for e in ex}
        boards = (await http.get("/api/boards")).json()
        ids = [b["id"] for b in boards]
        report("9.3 GET /api/boards lists 5 boards", ids == ["generic", "nucleo_f446re", "nucleo_f411re", "esp32_arduino", "esp32_idf"], str(ids))
        per_board = {i: [e for e in all_ex if e.get("board") == i] for i in ids}
        report("9.3 every non-generic board has >= 2 examples", all(len(per_board[i]) >= 2 for i in ids[1:]),
               str({i: len(v) for i, v in per_board.items()}))
        r = (await http.post("/api/run", json={"code": "int main(void){return 0;}", "board": "nope"})).json()
        report("9.3 unknown board -> ok:false", r.get("ok") is False and "nope" in r.get("error", ""), str(r)[:160])

        async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws", max_size=None) as ws:
            first = json.loads(await ws.recv())
            report("WS sends status on connect", first.get("type") == "status", str(first))

            # 8.3 replay: set ADC before firmware exists
            await ws.send(json.dumps({"type": "adc", "ch": 0, "val": 4095}))
            await asyncio.sleep(0.2)
            r = (await http.post("/api/run", json={"code": code["03_oled_adc_uart.c"]})).json()
            report("run 03 ok", r.get("ok") is True, str(r)[:200])
            ready = await until(ws, lambda e: e["type"] == "ready")
            report("ready received", ready == {"type": "ready", "ts": 0}, str(ready))
            # Phase B (9.4): with replay + sync the very FIRST frame must already be correct.
            ol = await until(ws, lambda e: e["type"] == "oled", 1.0)
            report("9.4 sync: first OLED frame already reflects ADC set before Run",
                   ol is not None and px(ol["data"], 100, 42) == 1)

            await ws.send(json.dumps({"type": "adc", "ch": 0, "val": 2048}))
            ol = await until(ws, lambda e: e["type"] == "oled" and px(e["data"], 40, 42) == 1 and px(e["data"], 100, 42) == 0)
            report("03: ADC0=2048 -> bar half filled", ol is not None)
            await ws.send(json.dumps({"type": "adc", "ch": 1, "val": 4095}))
            ev = await until(ws, lambda e: e["type"] == "pwm" and e["pin"] == 0 and e["duty"] == 255)
            report("03: ADC1=4095 -> pwm pin0 duty255", ev is not None)
            await ws.send(json.dumps({"type": "uart_rx", "text": "status\n"}))
            text = "".join(e["text"] for e in await collect(ws, 0.6) if e["type"] == "uart_tx")
            report("03: uart 'status' answered", "ADC0=2048 ADC1=4095" in text, repr(text))

            # 01 button
            r = (await http.post("/api/run", json={"code": code["01_blink_button.c"]})).json()
            await until(ws, lambda e: e["type"] == "ready")
            await ws.send(json.dumps({"type": "btn", "id": 0, "state": 1}))
            ev = await until(ws, lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1, 2)
            report("01: BTN0 -> LED0 on", ev is not None)
            await ws.send(json.dumps({"type": "btn", "id": 0, "state": 0}))

            # 9.2 printf retargeted to UART by vhal_prelude.h; stderr still raw (8.4)
            pf = '#include <stdio.h>\n#include "vhal.h"\nint main(void){ vhal_init(); printf("hello printf\\n"); fflush(stdout);\n fprintf(stderr, "on stderr\\n"); for(;;) vhal_delay_ms(100); }\n'
            await http.post("/api/run", json={"code": pf})
            evs = await collect(ws, 1.5)
            tx = [e for e in evs if e.get("type") == "uart_tx"]
            report("9.2 printf -> uart_tx (not raw); stderr -> raw",
                   any("hello printf" in e["text"] and not e.get("raw") for e in tx)
                   and any("on stderr" in e["text"] and e.get("raw") for e in tx), f"got {tx}")

            # 9.4 first statement after vhal_init sees replayed input
            sy = '#include "vhal.h"\nint main(void){ vhal_init(); int v = vhal_adc_read(0); vhal_printf("first=%d\\n", v); for(;;) vhal_delay_ms(100); }\n'
            await ws.send(json.dumps({"type": "adc", "ch": 0, "val": 4095}))
            await asyncio.sleep(0.1)
            await http.post("/api/run", json={"code": sy})
            text = "".join(e["text"] for e in await collect(ws, 1.5) if e["type"] == "uart_tx")
            report("9.4 first read after vhal_init() == replayed 4095", "first=4095" in text, repr(text))
            await ws.send(json.dumps({"type": "adc", "ch": 0, "val": 0}))

            # Phase B: every example of every board builds, gets ready, runs 1 s without error
            for bid in ids[1:]:
                for e in per_board[bid]:
                    t = time.monotonic()
                    # E1 (13.9): ví dụ dạng dự án chỉ có "files"
                    src = {"code": e["code"]} if "code" in e else {"files": e["files"]}
                    r = (await http.post("/api/run", json={**src, "board": bid}, timeout=120)).json()
                    build = time.monotonic() - t
                    rd = await until(ws, lambda v: v["type"] == "ready", 3) if r.get("ok") else None
                    err = await until(ws, lambda v: v["type"] == "status" and v["state"] == "error", 1.0) if rd else None
                    report(f"B {bid}/{e['name']}: build+ready, no error 1 s", bool(r.get("ok")) and rd is not None and err is None,
                           f"build {build:.1f}s" + ("" if r.get("ok") else " " + r.get("error", "")[:300]))
                    if bid.startswith("nucleo") and e["name"].startswith("01"):
                        await ws.send(json.dumps({"type": "btn", "id": 0, "state": 1}))
                        ev = await until(ws, lambda v: v["type"] == "gpio" and v["pin"] == 0 and v["val"] == 1, 2)
                        await ws.send(json.dumps({"type": "btn", "id": 0, "state": 0}))
                        report(f"B {bid}/01: press B1 (state 1) -> LD2/LED0 on", ev is not None)
                    if bid == "esp32_arduino" and e["name"].startswith("01"):
                        await ws.send(json.dumps({"type": "uart_rx", "text": "ping\n"}))
                        text = "".join(v["text"] for v in await collect(ws, 1.0) if v["type"] == "uart_tx")
                        report("B esp32_arduino/01: ping -> pong", "pong" in text, repr(text[-120:]))

            # 8.5 warnings surfaced
            warn = '#include "vhal.h"\nint main(void){ int unused_var; vhal_init(); for(;;) vhal_delay_ms(100); }\n'
            r = (await http.post("/api/run", json={"code": warn})).json()
            report("8.5 compile warnings returned in message", r.get("ok") and "unused" in r.get("message", ""), str(r)[:200])

            # 8.5 no-ready timeout
            nr = 'int main(void){ for(;;){} }\n'
            await http.post("/api/run", json={"code": nr})
            ev = await until(ws, lambda e: e.get("type") == "status" and e["state"] == "error", 5)
            report("8.5 firmware without ready -> error within ~3s", ev is not None)

            # compile error path
            r = (await http.post("/api/run", json={"code": "int main(void){ oops }"})).json()
            report("compile error returns log with line number", r.get("ok") is False and ":1:" in r.get("error", ""), r.get("error", "")[:160])

            # flood: no delay output
            fl = '#include "vhal.h"\nint main(void){ vhal_init(); for(;;) vhal_uart_print("xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx\\n"); }\n'
            await http.post("/api/run", json={"code": fl})
            await collect(ws, 1.0)
            t = time.monotonic(); r2 = await http.get("/api/examples"); lat = time.monotonic() - t
            report("flood: server stays responsive", r2.status_code == 200 and lat < 1.0, f"GET took {lat:.2f}s")
            t = time.monotonic(); r3 = (await http.post("/api/stop")).json(); st = time.monotonic() - t
            report("flood: stop works quickly", r3 == {"ok": True} and st < 3, f"stop took {st:.2f}s")
            await collect(ws, 0.5)

        # orphan check
        for _ in range(10):
            await http.post("/api/run", json={"code": code["01_blink_button.c"]})
            await http.post("/api/stop")
        await asyncio.sleep(0.5)
        report("10x run/stop leaves no firmware.exe", fw_count() == 0, f"{fw_count()} alive")

        # slow/non-reading client must not freeze others forever
        await http.post("/api/run", json={"code": fl})
        async with websockets.connect(f"ws://127.0.0.1:{PORT}/ws", max_size=None, max_queue=1) as lazy, \
                   websockets.connect(f"ws://127.0.0.1:{PORT}/ws", max_size=None) as good:
            await asyncio.sleep(4)  # lazy never reads
            n = len(await collect(good, 1.0))
            report("lazy client does not stall others", n > 50, f"good client got {n} events in 1s")
            # R2: a non-reading client cannot observe a close frame; let it idle, then drain.
            # Acceptable: server closed it (1013) OR it is still live and receiving fresh data (never stuck).
            await asyncio.sleep(11)
            got, code = 0, None
            try:
                end = time.monotonic() + 8
                while time.monotonic() < end:
                    await asyncio.wait_for(lazy.recv(), 2); got += 1
            except websockets.ConnectionClosed as exc:
                code = exc.rcvd.code if exc.rcvd else None
            except asyncio.TimeoutError:
                pass
            report("idle client is either closed 1013 or still live (never silently stuck)",
                   code == 1013 or (code is None and got > 0), f"drained {got} msgs, close={code}")
        await http.post("/api/stop")

proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "bridge.server:app", "--port", str(PORT)],
                        cwd=ROOT, stdout=subprocess.DEVNULL, stderr=subprocess.STDOUT)
try:
    for _ in range(50):
        try:
            httpx.get(BASE + "/api/examples", timeout=0.5); break
        except Exception:
            time.sleep(0.2)
    asyncio.run(main())
finally:
    proc.terminate(); proc.wait(5)
    time.sleep(0.5)
    print("firmware.exe alive after server shutdown:", fw_count())
    print(f"\n{sum(ok for _, ok, _ in results)}/{len(results)} passed")

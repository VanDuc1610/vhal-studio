"""Kiểm tra giai đoạn D: build firmware THẬT qua emu/api.py rồi chạy trong Renode / QEMU.

    python c-runtime/tests/check_emu.py [--only stm32|esp32|project|l4|f5|f6|p1|p2a|p2b] [--pool]

STM32 chạy chế độ đồng hồ ảo (tất định); ESP32 chạy thời gian thực (QEMU chưa có đồng hồ ảo).
"""
import argparse
import json
import re
import os
import queue
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "emu"))
import api  # noqa: E402

results = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail and not ok else ""), flush=True)


class Fw:
    def __init__(self, cmd, virtual, env_extra=None):
        env = dict(os.environ, PYTHONIOENCODING="utf-8")
        env.pop("VHAL_CLOCK", None)
        if virtual:
            env["VHAL_CLOCK"] = "virtual"
        env.update(env_extra or {})
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=env, encoding="utf-8")
        self.q = queue.Queue()
        self.events = []
        self.err = []
        threading.Thread(target=self._rd, daemon=True).start()
        threading.Thread(target=lambda: self.err.extend(self.p.stderr), daemon=True).start()

    def _rd(self):
        for line in self.p.stdout:
            try:
                self.q.put(json.loads(line))
            except ValueError:
                pass
        self.q.put(None)

    def send(self, o):
        self.p.stdin.write(json.dumps(o) + "\n")
        self.p.stdin.flush()

    def until(self, pred, timeout):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                e = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                break
            if e is None:
                return None
            self.events.append(e)
            if pred(e):
                return e
        return None

    def run(self, t):
        self.send({"type": "run", "until": t})
        return self.until(lambda e: e["type"] == "time" and e["t"] >= t, 120)

    def uart(self):
        return "".join(e["text"] for e in self.events if e["type"] == "uart_tx")

    def close(self):
        try:
            self.p.stdin.close()
            self.p.wait(timeout=20)
        except Exception:
            self.p.kill()


def build(board, src, work):
    out = Path(work) / f"{board}-{Path(src).stem}"
    t = time.monotonic()
    log, cmd = api.build(board, src, out)
    return cmd, time.monotonic() - t


def stm32_case(board, name, steps, check, work, env):
    src = ROOT / "examples" / board / name if not str(name).startswith("labs/") else ROOT / name
    try:
        cmd, bt = build(board, src, work)
    except api.BuildError as e:
        report(f"{board}/{Path(name).name}: build", False, e.log[-800:])
        return None
    fw = Fw(cmd, True, env)
    t0 = time.monotonic()
    ready = fw.until(lambda e: e["type"] == "ready", 90)
    if not ready or ready.get("clock") != "virtual":
        report(f"{board}/{Path(name).name}: ready virtual", False, "".join(fw.err)[-600:])
        fw.close()
        return None
    rt = time.monotonic() - t0
    fw.send({"type": "sync"})
    for s in steps:
        if s["type"] == "run":
            if not fw.run(s["until"]):
                break
        else:
            fw.send(s)
    ok, detail = check(fw)
    report(f"{board}/{Path(name).name}: {detail if ok else 'kiem tra'} (build {bt:.0f}s, ready {rt:.1f}s)", ok,
           detail + " | uart=" + fw.uart()[-200:] + " | " + "".join(fw.err)[-300:])
    fw.close()
    return [(e["type"], e.get("pin"), e.get("val"), e.get("duty"), e.get("freq"), e.get("data"), e.get("text"),
             e.get("ts")) for e in fw.events]


def _lcd_seen(fw, rows):
    """Có lúc nào LCD hiện đúng hai dòng `rows` (đã rstrip) không."""
    return any([bytes.fromhex(e["rows"][r]).decode("latin-1").rstrip() for r in (0, 1)] == rows
               for e in fw.events if e["type"] == "lcd")


def gpio_vals(fw, pin):
    return [(e["ts"], e["val"]) for e in fw.events if e["type"] == "gpio" and e["pin"] == pin]


F4 = [b for b in api.STM32 if "_f4" in b]


def run_stm32(work, env):
    for board in F4:
        stm32_case(board, "01_blink_button_hal.c",
                   [{"type": "run", "until": 1100}, {"type": "btn", "id": 0, "state": 1},
                    {"type": "run", "until": 1200}, {"type": "btn", "id": 0, "state": 0},
                    {"type": "run", "until": 1300}],
                   lambda fw: (("NUCLEO-F4" in fw.uart() and len(gpio_vals(fw, 1)) >= 2
                                and (1, ) in [(v,) for t, v in gpio_vals(fw, 0) if t >= 1100]),
                               "UART + nhip tim LED1 + B1 dao LED0"), work, env)
        stm32_case(board, "02_exti_adc_pwm.c",
                   [{"type": "adc", "ch": 0, "val": 3000}, {"type": "run", "until": 600}],
                   lambda fw: (any(e["type"] == "pwm" and e["pin"] == 0 and abs(e["duty"] - 187) <= 2
                                   for e in fw.events), "ADC 3000 -> PWM LED0 ~187/255"), work, env)
        stm32_case(board, "03_registers_systick.c",
                   [{"type": "run", "until": 1500}, {"type": "btn", "id": 0, "state": 1},
                    {"type": "run", "until": 1700}, {"type": "btn", "id": 0, "state": 0},
                    {"type": "run", "until": 1800}],
                   lambda fw: (len(gpio_vals(fw, 0)) >= 2 and any(t >= 1500 for t, _ in gpio_vals(fw, 1)),
                               "thanh ghi: LED0 nhay, B1 dao LED1"), work, env)
        stm32_case(board, "04_timer_i2c_thermo.c",
                   [{"type": "temp", "val": 31500}, {"type": "run", "until": 1500}],
                   lambda fw: (any(e["type"] == "oled" for e in fw.events)
                               and any(e["type"] == "tone" and e["freq"] == 2000 for e in fw.events),
                               "I2C: LM75 31.5C -> OLED ve + buzzer 2000 Hz"), work, env)
    # Lab05: đúng như native + tất định (hai lần chạy giống hệt từng sự kiện)
    steps = [{"type": "run", "until": 1200}, {"type": "temp", "val": 31500}, {"type": "run", "until": 2500},
             {"type": "temp", "val": 22000}, {"type": "run", "until": 4000}]

    def lab_check(fw):
        seg = [e["data"] for e in fw.events if e["type"] == "seg7"]
        tones = [e["freq"] for e in fw.events if e["type"] == "tone"]
        return ("004f866d" in seg and "005bdb3f" in seg and 2000 in tones and tones[-1] == 0,
                "lab05: 31.5C -> 004f866d + 2000 Hz; 22C -> 005bdb3f + im")

    a = stm32_case("nucleo_f446re", "labs/lab05_thermo_alarm/solutions/nucleo.c", steps, lab_check, work, env)
    b = stm32_case("nucleo_f446re", "labs/lab05_thermo_alarm/solutions/nucleo.c", steps, lab_check, work, env)
    report("lab05 nucleo: 2 lan chay giong het tung su kien (tat dinh)", a is not None and a == b,
           f"{len(a or [])} vs {len(b or [])} su kien")


def run_projects(work, env):
    """E1.1: dự án nhiều file + đấu dây riêng (vhal.json) trên firmware thật."""
    def cubemx_check(fw):
        u = fw.uart()
        pwm1 = [e["duty"] for e in fw.events if e["type"] == "pwm" and e["pin"] == 1]
        led0 = gpio_vals(fw, 0)
        ok = ("@ 180 MHz" in u and "ADC0=4095 ADC1=1000" in u and pwm1 and pwm1[-1] >= 250
              and "B1 -> LD2 ON" in u and led0 and led0[-1][1] == 1)
        return ok, ("CubeMX: UART IT + ADC DMA quet PA0/PA4 + PWM PC8 + EXTI B1 (dau day vhal.json)"
                    if ok else f"pwm1={pwm1[-3:]} led0={led0[-3:]}")

    stm32_case("nucleo_f446re", "05_cubemx_uart_adc_dma",
               [{"type": "adc", "ch": 0, "val": 4095}, {"type": "adc", "ch": 1, "val": 1000},
                {"type": "run", "until": 400}, {"type": "uart_rx", "text": "adc\n"}, {"type": "run", "until": 700},
                {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 800},
                {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 900}],
               cubemx_check, work, env)

    # E1.2 trên Renode: LCD 1602 (model C#), servo + LED RGB (đọc thanh ghi TIM)
    def lcd_rows(fw):
        e = [x for x in fw.events if x["type"] == "lcd"]
        if not e:
            return None
        return [bytes.fromhex(e[-1]["rows"][r]).decode("latin-1").rstrip() for r in (0, 1)]

    # E2: DHT22 + HC-SR04 mức chân theo thời gian ảo trong Renode (vhal_renode.py)
    for board in F4:
        stm32_case(board, "05_lcd_dht_sr04.c",
                   [{"type": "dht", "temp": 30500, "hum": 65000}, {"type": "distance", "mm": 150},
                    {"type": "run", "until": 1500}, {"type": "dht", "temp": -5200, "hum": 30000},
                    {"type": "distance", "mm": 0}, {"type": "run", "until": 3000}],
                   lambda fw: (_lcd_seen(fw, ["T:30.5\x00C H:65%", "D:15.0cm"]) and lcd_rows(fw) == ["T:-5.2\x00C H:30%", "D: khong co vat"],
                               f"LCD+DHT22+HC-SR04 tren Renode: {lcd_rows(fw)}"), work, env)

    # lab06 trên Renode: đúng như lời giải chạy native + tất định (hai lần giống hệt từng sự kiện)
    lab6 = [{"type": "dht", "temp": 25000, "hum": 60000}, {"type": "run", "until": 1500},
            {"type": "dht", "temp": 30500, "hum": 65000}, {"type": "run", "until": 2500},
            {"type": "dht", "temp": -5200, "hum": 30000}, {"type": "run", "until": 3500}]

    def lab6_check(fw):
        led0 = gpio_vals(fw, 0)
        ok = (_lcd_seen(fw, ["T:25.0C H:60%", "OK"]) and _lcd_seen(fw, ["T:30.5C H:65%", "NONG!"])
              and lcd_rows(fw) == ["T:-5.2C H:30%", "LANH!"] and (1 in [v for _, v in led0]) and led0[-1][1] == 0)
        return ok, f"lab06 Renode: 25/30.5/-5.2 C -> OK/NONG!+LED0/LANH! ({lcd_rows(fw)}, led0={led0[-3:]})"

    a = stm32_case("nucleo_f446re", "labs/lab06_lcd_dht/solutions/nucleo.c", lab6, lab6_check, work, env)
    b = stm32_case("nucleo_f446re", "labs/lab06_lcd_dht/solutions/nucleo.c", lab6, lab6_check, work, env)
    report("lab06 nucleo Renode: 2 lan chay giong het tung su kien (tat dinh)", a is not None and a == b,
           f"{len(a or [])} vs {len(b or [])} su kien")

    def servo_rgb(fw):
        sv = [e for e in fw.events if e["type"] == "servo" and e["id"] == 0]
        rgb = [(e["r"], e["g"], e["b"]) for e in fw.events if e["type"] == "rgb"]
        ok = sv and abs(sv[-1]["us"] - 1500) <= 3 and (255, 0, 0) in rgb and rgb[-1] == (0, 255, 0)
        return ok, f"servo/RGB tren Renode: servo={sv[-1:]} rgb={rgb[-3:]}"

    stm32_case("nucleo_f446re", "06_servo_rgb.c",
               [{"type": "adc", "ch": 0, "val": 2048}, {"type": "run", "until": 300},
                {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 400},
                {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 600}], servo_rgb, work, env)

    # ESP32: sketch nhiều file + đấu dây (LED1 = GPIO27) trên QEMU, thời gian thực
    src = ROOT / "examples" / "esp32_arduino" / "04_multi_file_sketch"
    try:
        cmd, bt = build("esp32_arduino", src, work)
    except api.BuildError as e:
        report("esp32_arduino/04_multi_file_sketch: build", False, e.log[-1200:])
        return
    fw = Fw(cmd, False)
    try:
        fw.until(lambda e: e["type"] == "ready", 60)
        fw.send({"type": "sync"})
        fw.until(lambda e: e["type"] == "uart_tx" and "04_multi_file_sketch" in e["text"], 30)
        time.sleep(1.5)
        fw.send({"type": "btn", "id": 0, "state": 1})
        time.sleep(0.3)
        fw.send({"type": "btn", "id": 0, "state": 0})
        fw.send({"type": "uart_rx", "text": "ping\n"})
        fw.until(lambda e: e["type"] == "uart_tx" and "pong" in e["text"], 10)
        time.sleep(0.5)
        led1 = gpio_vals(fw, 1)
        led0 = gpio_vals(fw, 0)
        ok = len(led1) >= 3 and led0 and led0[-1][1] == 1 and "pong" in fw.uart()
        report(f"esp32_arduino/04_multi_file_sketch: QEMU nhieu file + dau day GPIO27 (build {bt:.0f}s)", ok,
               f"led1={led1[:4]} led0={led0[-2:]} uart={fw.uart()[-200:]} err={''.join(fw.err)[-300:]}")
    finally:
        fw.close()

    # E1.3 trên QEMU: thư viện Arduino THẬT (LiquidCrystal_I2C, DHT, Adafruit_SSD1306, TM1637, ESP32Servo)
    # và IDF bit-bang (DHT22/HC-SR04 đo bằng esp_timer) -> giờ ảo của agent phải cho kết quả tất định
    esp32_device_case("esp32_arduino", "05_thu_vien_lcd_dht_servo.ino", "D:15.0cm", "D:30.0cm", work,
                      lambda fw: _arduino_extra(fw))
    esp32_device_case("esp32_idf", "04_lcd_dht_sr04_servo.c", re.compile(r"D:1[45]\.[89]cm|D:15\.0cm"),
                      re.compile(r"D:29\.[89]cm|D:30\.0cm"), work, lambda fw: (True, ""))


def run_l4(work, env):
    """E4.2: NUCLEO-L476RG trên Renode (platform tự viết renode/nucleo_l476rg.repl + HAL L4 của ST)."""
    b = "nucleo_l476rg"
    stm32_case(b, "01_blink_button_hal.c",
               [{"type": "run", "until": 1100}, {"type": "btn", "id": 0, "state": 1},
                {"type": "run", "until": 1200}, {"type": "btn", "id": 0, "state": 0},
                {"type": "run", "until": 1300}],
               lambda fw: (("NUCLEO-L476RG @ 80 MHz" in fw.uart() and "LD2: dung" in fw.uart()
                            and len(gpio_vals(fw, 0)) >= 2),
                           "RCC L4 80 MHz + UART + LD2 nhay + B1 dung"), work, env)

    def l4_02(fw):
        u = fw.uart()
        duty = [e["duty"] for e in fw.events if e["type"] == "pwm" and e["pin"] == 0]
        ok = ("ADC0 khoi dong = 4095" in u and 255 in duty and "[EXTI #1] PWM TAT" in u and duty[-1] == 187
              and "ADC=3000" in u)
        return ok, f"ADC L4 (IN5) + PWM TIM2 PA5 + EXTI B1 + UART RX: duty={duty[-4:]}"

    stm32_case(b, "02_exti_adc_pwm.c",
               [{"type": "adc", "ch": 0, "val": 4095}, {"type": "run", "until": 300},
                {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 350},
                {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 400},
                {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 450},
                {"type": "btn", "id": 0, "state": 0}, {"type": "adc", "ch": 0, "val": 3000},
                {"type": "run", "until": 600}, {"type": "uart_rx", "text": "adc\n"}, {"type": "run", "until": 800}],
               l4_02, work, env)

    # Máy cho ăn: HX711 ×2 (C#), DS3231 (C#), LCD qua I2C1_ALT, servo PA0, bơm PA1, Serial = USART1
    feeder = [{"type": "run", "until": 100}, {"type": "rtc", "time": "2026-11-21T07:59:58"},
              {"type": "run", "until": 3000}, {"type": "weight", "ch": 0, "mg": 150000},
              {"type": "weight", "ch": 1, "mg": 150000}, {"type": "run", "until": 4500}]

    def feeder_check(fw):
        u = fw.uart()
        sv = [e["us"] for e in fw.events if e["type"] == "servo" and e["id"] == 0]
        pump = [v for _, v in gpio_vals(fw, 1)]
        rtc = [e for e in fw.events if e["type"] == "rtc"]
        ok = ("08:00:00 F:0,W:0" in u and "F:150,W:150" in u and 1500 in sv and sv[-1] == 1000
              and 1 in pump and pump[-1] == 0 and rtc and rtc[0]["time"] == "2026-11-21T07:59:58"
              and _lcd_seen(fw, ["08:00:02 F: 150", "PMP:OFF  W: 150"]))
        return ok, f"HX711+DS3231+LCD+servo+bom+USART1: servo={sv[-3:]} pump={pump} lcd={_lcd_last(fw)}"

    a = stm32_case(b, "06_pet_feeder", feeder, feeder_check, work, env)
    c = stm32_case(b, "06_pet_feeder", feeder, feeder_check, work, env)
    report("06_pet_feeder L476 Renode: 2 lan chay giong het tung su kien (tat dinh)", a is not None and a == c,
           f"{len(a or [])} vs {len(c or [])} su kien")


def _lcd_last(fw):
    e = [x for x in fw.events if x["type"] == "lcd"]
    return [bytes.fromhex(e[-1]["rows"][r]).decode("latin-1").rstrip() for r in (0, 1)] if e else None


def _arduino_extra(fw):
    # servo.write() chạy sau LCD/OLED trong loop(): chờ sự kiện servo của lần đo 300 mm
    fw.until(lambda e: e["type"] == "servo" and 1940 <= e["us"] <= 2020, 4)
    seg = [e for e in fw.events if e["type"] == "seg7"]
    sv = [e["us"] for e in fw.events if e["type"] == "servo" and e["id"] == 0 and e["us"]]
    oled = [e for e in fw.events if e["type"] == "oled"]
    px = sum(bin(b).count("1") for b in bytes.fromhex(oled[-1]["data"])) if oled else 0
    ok = bool(seg) and seg[-1]["data"] == "00007d6d" and sv and 1940 <= sv[-1] <= 2020 and px > 500
    return ok, f"seg7={seg[-1:]} servo={sv[-3:]} oled_px={px}"


def esp32_device_case(board, name, row1, row1_after, work, extra):
    """Chạy ví dụ trên QEMU: DHT 30,5 °C / 65 %, khoảng cách 150 mm rồi 300 mm -> LCD phải hiện đúng."""
    def match(rows, want):
        return rows and rows[0] == "T:30.5\xdfC H:65%" and (
            want.search(rows[1]) if hasattr(want, "search") else rows[1] == want)
    try:
        cmd, bt = build(board, ROOT / "examples" / board / name, work)
    except api.BuildError as e:
        report(f"{board}/{name}: build", False, e.log[-1200:])
        return
    fw = Fw(cmd, False)
    try:
        if not fw.until(lambda e: e["type"] == "ready", 60):
            report(f"{board}/{name}: ready", False, "".join(fw.err)[-500:])
            return
        for m in ({"type": "dht", "temp": 30500, "hum": 65000}, {"type": "distance", "mm": 150}, {"type": "sync"}):
            fw.send(m)
        end = time.monotonic() + 30
        while time.monotonic() < end and not match(_lcd_last(fw), row1):
            fw.until(lambda e: e["type"] == "lcd", 1)
        first = _lcd_last(fw)
        fw.send({"type": "distance", "mm": 300})
        end = time.monotonic() + 10
        while time.monotonic() < end and not match(_lcd_last(fw), row1_after):
            fw.until(lambda e: e["type"] == "lcd", 1)
        ok1, ok2 = match(first, row1), match(_lcd_last(fw), row1_after)
        xok, xd = extra(fw) if ok1 else (False, "")
        u = fw.uart()
        report(f"{board}/{name}: thiet bi tren QEMU (LCD {first} -> {_lcd_last(fw)[1] if _lcd_last(fw) else None};"
               f" build {bt:.0f}s)", ok1 and ok2 and xok and "Guru" not in u,
               f"first={first} after={_lcd_last(fw)} {xd} uart={u[-300:]} err={''.join(fw.err)[-300:]}")
    finally:
        fw.close()


def run_esp32(work):
    cases = [
        ("esp32_arduino", "01_blink_button.ino", "01_blink_button", "btn"),
        ("esp32_arduino", "02_analog_pwm_interrupt.ino", None, "adc"),
        ("esp32_arduino", "03_thermometer.ino", None, "boot"),
        ("esp32_idf", "01_blink_button.c", None, "btn"),
        ("esp32_idf", "02_tasks_queue_adc.c", "San sang", "adc"),
        ("esp32_idf", "03_thermometer.c", None, "boot"),
    ]
    for board, name, banner, kind in cases:
        try:
            cmd, bt = build(board, ROOT / "examples" / board / name, work)
        except api.BuildError as e:
            report(f"{board}/{name}: build", False, e.log[-800:])
            continue
        fw = Fw(cmd, False)
        ready = fw.until(lambda e: e["type"] == "ready", 60)
        if not ready:
            report(f"{board}/{name}: ready", False, "".join(fw.err)[-500:])
            fw.close()
            continue
        fw.send({"type": "sync"})
        fw.until(lambda e: False, 7)                          # QEMU boot ~4 s
        if kind == "btn":
            fw.send({"type": "btn", "id": 0, "state": 1})
            got = fw.until(lambda e: e["type"] == "gpio" and e["pin"] == 0 and e["val"] == 1, 3)
            fw.send({"type": "btn", "id": 0, "state": 0})
            ok, what = bool(got), "BOOT -> LED0 sang"
        elif kind == "adc":
            fw.send({"type": "adc", "ch": 0, "val": 3000})
            got = fw.until(lambda e: e["type"] == "pwm" and abs(e["duty"] - 187) <= 3, 4)
            ok, what = bool(got), "ADC 3000 -> PWM ~187/255"
        else:
            fw.until(lambda e: False, 2)
            ok, what = "Guru Meditation" not in fw.uart() and len(fw.uart()) > 200, "boot, khong crash"
        if banner:
            ok = ok and banner in fw.uart()
        report(f"{board}/{name}: {what} (build {bt:.0f}s)", ok, fw.uart()[-300:] + "".join(fw.err)[-300:])
        fw.close()


def _lcd_rows(fw):
    e = [x for x in fw.events if x["type"] == "lcd"]
    return [bytes.fromhex(r).decode("latin-1").rstrip() for r in e[-1]["rows"]] if e else []


def _smart_home_ok(fw):
    rows = _lcd_rows(fw)
    relay = [v for _, v in gpio_vals(fw, 1)]
    tone = [e["freq"] for e in fw.events if e["type"] == "tone"]
    lcd4 = [e for e in fw.events if e["type"] == "lcd" and len(e["rows"]) == 4 and e.get("cols") == 20]
    ok = (len(rows) == 4 and lcd4 and rows[0].startswith("19:30:0") and rows[0].endswith("22/11")
          and rows[1] == "Anh sang: 27 lux" and rows[2] == "Den: BAT" and rows[3] == "CANH BAO GAS"
          and relay[-1:] == [0] and 2000 in tone and "DEN BAT" in fw.uart())
    return ok, f"LCD 2004 {rows} relay={relay[-3:]} tone={tone[-2:]}"


def run_f5(work, env):
    """F5 (PROJECT_SPEC 20): LCD 2004 + DS1307 + PIR/LDR/MQ-2/relay trên Renode (F446) và QEMU (ESP32);
    Blue Pill (STM32F103, platform renode/bluepill_f103.repl + HAL F1 của ST) trên Renode."""
    smart = [{"type": "run", "until": 100}, {"type": "rtc", "time": "2026-11-22T19:30:00"},
             {"type": "adc", "ch": 0, "val": 3900}, {"type": "adc", "ch": 1, "val": 400}, {"type": "run", "until": 1500},
             {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 2200},
             {"type": "adc", "ch": 1, "val": 1200}, {"type": "run", "until": 3500}]
    stm32_case("nucleo_f446re", "08_smart_home", smart, _smart_home_ok, work, env)

    stm32_case("bluepill_f103", "01_blink_uart.c",
               [{"type": "run", "until": 1600}, {"type": "uart_rx", "text": "on\r"}, {"type": "run", "until": 2500}],
               lambda fw: (("Blue Pill @ 72 MHz" in fw.uart() and "LED: SANG" in fw.uart()
                            and len(gpio_vals(fw, 0)) >= 2 and gpio_vals(fw, 0)[-1][1] == 0),
                           f"F103 72 MHz + USART1 + LED PC13 kich thap: {[v for _, v in gpio_vals(fw, 0)][-4:]}"),
               work, env)

    def bp02(fw):
        relay = [v for _, v in gpio_vals(fw, 1)]
        u = fw.uart()
        return ("DEN BAT" in u and "DEN TAT" in u and 0 in relay and relay[-1] == 1,
                f"F103 ADC (VhalF1ADC) + PIR + relay: relay={relay[-3:]}")

    stm32_case("bluepill_f103", "02_pir_relay_ldr",
               [{"type": "adc", "ch": 0, "val": 3900}, {"type": "run", "until": 300}, {"type": "btn", "id": 0, "state": 1},
                {"type": "run", "until": 900}, {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 7000}],
               bp02, work, env)

    # ESP32 Arduino trên QEMU: LiquidCrystal_I2C 20×4 + RTClib RTC_DS1307 thật (mailbox v4)
    b = "esp32_arduino"
    try:
        cmd, bt = build(b, ROOT / "examples" / b / "08_smart_home", work)
    except api.BuildError as e:
        report(f"{b}/08_smart_home: build", False, e.log[-1200:])
        return
    fw = Fw(cmd, False)
    try:
        if not fw.until(lambda e: e["type"] == "ready", 60):
            report(f"{b}/08_smart_home: ready", False, "".join(fw.err)[-500:])
            return
        fw.until(lambda e: e["type"] == "lcd", 30)
        for m in ({"type": "rtc", "time": "2026-11-22T19:30:00"}, {"type": "adc", "ch": 0, "val": 3900},
                  {"type": "adc", "ch": 1, "val": 400}, {"type": "btn", "id": 0, "state": 1}):
            fw.send(m)
        fw.until(lambda e: e["type"] == "uart_tx" and "DEN BAT" in e.get("text", ""), 10)
        fw.send({"type": "adc", "ch": 1, "val": 1200})
        end = time.monotonic() + 10
        while time.monotonic() < end and not _smart_home_ok(fw)[0]:
            fw.until(lambda e: e["type"] == "lcd", 1)
        ok, detail = _smart_home_ok(fw)
        report(f"{b}/08_smart_home: QEMU {detail if ok else 'kiem tra'} (build {bt:.0f}s)", ok and "Guru" not in fw.uart(),
               detail + " uart=" + fw.uart()[-300:] + " err=" + "".join(fw.err)[-300:])
    finally:
        fw.close()


EXTI_FW = r"""#include "main.h"
#include <stdio.h>
UART_HandleTypeDef huart2;
static volatile int n10, n13;
int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, 100); return ch; }
void HAL_GPIO_EXTI_Callback(uint16_t pin) { if (pin == GPIO_PIN_10) n10++; else if (pin == GPIO_PIN_13) n13++; }
int main(void)
{
  GPIO_InitTypeDef g = {0};
  int s10 = -1, s13 = -1;
  HAL_Init();
  __HAL_RCC_GPIOA_CLK_ENABLE(); __HAL_RCC_GPIOC_CLK_ENABLE();
  huart2.Instance = USART2; huart2.Init.BaudRate = 115200; huart2.Init.Mode = UART_MODE_TX_RX; HAL_UART_Init(&huart2);
  g.Pin = GPIO_PIN_10; g.Mode = GPIO_MODE_IT_RISING; g.Pull = GPIO_PULLDOWN; HAL_GPIO_Init(GPIOA, &g);
  g.Pin = GPIO_PIN_13; g.Mode = GPIO_MODE_IT_FALLING; g.Pull = GPIO_NOPULL; HAL_GPIO_Init(GPIOC, &g);
  HAL_NVIC_EnableIRQ(EXTI15_10_IRQn);
  while (1) {
    if (n10 != s10 || n13 != s13) { s10 = n10; s13 = n13; printf("PA10=%d PC13=%d\r\n", s10, s13); }
    HAL_Delay(5);
  }
}
"""


def _conveyor_ok(fw):
    mot = [e for e in fw.events if e["type"] == "motor"]
    stp = [e for e in fw.events if e["type"] == "stepper"]
    sr = [e for e in fw.events if e["type"] == "sr595"]
    u = fw.uart()
    m, s, q = (mot or [{}])[-1], (stp or [{}])[-1], (sr or [{}])[-1]
    ok = (m.get("dir") == -1 and 70 <= m.get("duty", 0) <= 80 and s.get("pos") == 128 and q.get("q") == 255
          and "SPEED 3 DIR -1" in u and "STEP 128" in u and "DONE 128" in u)
    return ok, f"motor dir {m.get('dir')} duty {m.get('duty')}, stepper {s.get('pos')}, 595 {q.get('q')}"


def _keys(at, text, gap=40):
    out = []
    for k in text:
        out += [{"type": "run", "until": at}, {"type": "keypad", "key": k, "state": 1},
                {"type": "run", "until": at + gap}, {"type": "keypad", "key": k, "state": 0}]
        at += 2 * gap
    return out, at


def run_f6(work, env):
    """F6 (PROJECT_SPEC 21): motor/stepper/74HC595/encoder/keypad trên Renode (F446) và QEMU (ESP32, mailbox v5);
    hồi quy EXTI trên chân platform Renode nối lại sang timer (PA10 = nút D2 Nucleo, PA0 = encoder CLK)."""
    kp, end = _keys(1500, "128#")
    conveyor = [{"type": "run", "until": 500}, {"type": "encoder", "id": 0, "steps": 4},
                {"type": "run", "until": 900}, {"type": "encoder", "id": 0, "steps": -1},
                {"type": "run", "until": 1200}, {"type": "encoder", "id": 0, "sw": 1},
                {"type": "run", "until": 1300}, {"type": "encoder", "id": 0, "sw": 0}] + kp + [{"type": "run", "until": end + 1500}]
    stm32_case("nucleo_f446re", "09_conveyor", conveyor, _conveyor_ok, work, env)
    stm32_case("esp32_arduino", "09_conveyor", conveyor, _conveyor_ok, work, env)

    def lib_ok(fw):
        pos = [e["pos"] for e in fw.events if e["type"] == "stepper"]
        u = fw.uart()
        ok = bool(pos) and abs(max(pos) - 1024) <= 3 and abs(pos[-1]) <= 3 and "POS 512" in u and "POS 0 " in u
        return ok, f"Stepper+Keypad lib: dinh {max(pos) if pos else None}, cuoi {pos[-1] if pos else None}"
    k1, e1 = _keys(300, "2")
    k2, e2 = _keys(e1 + 5000, "A")
    stm32_case("esp32_arduino", "10_stepper_keypad_lib", k1 + k2 + [{"type": "run", "until": e2 + 5000}], lib_ok, work, env)

    d = Path(work) / "exti_reroute"
    d.mkdir(parents=True, exist_ok=True)
    (d / "main.c").write_text(EXTI_FW, encoding="utf-8")
    (d / "vhal.json").write_text(json.dumps({"wiring": {"buttons": [{"pin": "PA10", "active_low": False},
                                                                    {"pin": "PC13", "active_low": True}]}}), encoding="utf-8")
    steps = []
    for i, at in enumerate((300, 500, 700)):
        steps += [{"type": "run", "until": at}, {"type": "btn", "id": 0, "state": 1}, {"type": "btn", "id": 1, "state": 1},
                  {"type": "run", "until": at + 100}, {"type": "btn", "id": 0, "state": 0}, {"type": "btn", "id": 1, "state": 0}]
    steps.append({"type": "run", "until": 1100})
    stm32_case("nucleo_f446re", d.resolve(), steps,
               lambda fw: ("PA10=3 PC13=3" in fw.uart() and "PA10=4" not in fw.uart() and "PC13=4" not in fw.uart(),
                           "EXTI PA10 (chan noi lai sang timer) + PC13: 3 canh moi chan, khong dup"), work, env)


P1_EXPECT = ["PAN 180 TILT 90", "PAN 180 TILT 0", "PAN 90 TILT 90 (SW)", "LIMIT -> MOTOR STOP", "MOTOR RUN",
             "ALARM 1 (rung 1, nghieng 0)", "ALARM 1 (rung 0, nghieng 1)"]


def run_p1(work, env):
    """P1 (PROJECT_SPEC 31.8 mục 1): 13_p1_inputs_mix trên Renode (F446) và QEMU (ESP32 Arduino + IDF):
    trục joystick là kênh ADC thật, SW / 4 part số là mức chân, Hall kích ngắt cạnh xuống."""
    steps = [{"type": "run", "until": 600}, {"type": "joystick", "id": 0, "x": 4095},
             {"type": "run", "until": 900}, {"type": "joystick", "id": 0, "y": 0},
             {"type": "run", "until": 1200}, {"type": "joystick", "id": 0, "sw": 1},
             {"type": "run", "until": 1400}, {"type": "joystick", "id": 0, "sw": 0},
             {"type": "run", "until": 1600}, {"type": "joystick", "id": 0, "x": True},
             {"type": "run", "until": 1700}, {"type": "btn", "id": 0, "state": 1},
             {"type": "run", "until": 1900}, {"type": "btn", "id": 0, "state": 0}]
    at = 2100
    for _ in range(3):                                   # 3 xung Hall
        steps += [{"type": "run", "until": at}, {"type": "btn", "id": 1, "state": 1},
                  {"type": "run", "until": at + 30}, {"type": "btn", "id": 1, "state": 0}]
        at += 60
    steps += [{"type": "run", "until": 3600}, {"type": "btn", "id": 2, "state": 1},
              {"type": "run", "until": 3800}, {"type": "btn", "id": 2, "state": 0},
              {"type": "run", "until": 4000}, {"type": "btn", "id": 3, "state": 1},
              {"type": "run", "until": 4200}, {"type": "btn", "id": 3, "state": 0},
              {"type": "run", "until": 4600}]

    def ok(fw):
        lines = [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]
        pos, miss = 0, []
        for want in P1_EXPECT:                           # đúng thứ tự
            try:
                pos = lines.index(want, pos) + 1
            except ValueError:
                miss.append(want)
        hall = [ln for ln in lines if ln.startswith("HALL ")]
        tones = [e.get("freq") for e in fw.events if e["type"] == "tone"]
        good = not miss and hall and hall[-1].startswith("HALL 3 ") and 2000 in tones
        return good, f"P1 joystick/hành trình/Hall/rung/nghiêng: thiếu {miss}, Hall {hall[-1:]}, tone {sorted(set(tones))}"
    for board in ("nucleo_f446re", "esp32_arduino", "esp32_idf"):
        stm32_case(board, "13_p1_inputs_mix", steps, ok, work, env)


P2A_EXPECT = ["BME280 OK (chip id 0x60)", "T=25.00C H=50.0% P=1013.25hPa L=100lx", "T=30.00C H=65.5% P=990.00hPa L=100lx",
              "T=30.00C H=65.5% P=990.00hPa L=20lx", "TROI TOI -> BAT DEN", "T=36.50C H=65.5% P=990.00hPa L=20lx",
              "NONG > 35C -> COI"]


def run_p2a(work, env):
    """P2a (PROJECT_SPEC 32.8 mục 1): 14_p2a_env_light trên Renode (F446) và QEMU (ESP32 Arduino + IDF):
    BME280 forced mode + công thức bù datasheet, BH1750 đo liên tục, tin sai bị bỏ cả tin."""
    steps = [{"type": "run", "until": 2500}, {"type": "bme280", "temp": 30000, "hum": 65500, "press": 99000},
             {"type": "run", "until": 4000}, {"type": "bh1750", "lux": 20},
             {"type": "run", "until": 5500}, {"type": "bme280", "temp": 36500},
             {"type": "run", "until": 6500}, {"type": "bme280", "temp": True, "hum": 1},
             {"type": "run", "until": 8000}]

    def ok(fw):
        lines = [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]
        pos, miss = 0, []
        for want in P2A_EXPECT:
            try:
                pos = lines.index(want, pos) + 1
            except ValueError:
                miss.append(want)
        bad = [ln for ln in lines if ln.startswith("T=") and "H=0.0%" in ln]
        tones = [e.get("freq") for e in fw.events if e["type"] == "tone"]
        good = not miss and not bad and 2000 in tones
        return good, f"P2a BME280/BH1750: thiếu {miss}, tin sai lọt {bad[:1]}, tone {sorted(set(tones))}"
    for board in ("nucleo_f446re", "esp32_arduino", "esp32_idf"):
        stm32_case(board, "14_p2a_env_light", steps, ok, work, env)


P2B_EXPECT = ["A0=0mV BUS=5000mV I=0.0mA P=0mW", "A0=1234mV BUS=5000mV I=0.0mA P=0mW",
              "A0=1234mV BUS=12000mV I=750.0mA P=9000mW", "QUA TAI > 500mA -> BAT DEN",
              "A0=1234mV BUS=12000mV I=200.0mA P=2400mW", "DONG BINH THUONG"]


def run_p2b(work, env):
    """P2b (PROJECT_SPEC 33): 15_p2b_measure trên Renode (F446) và QEMU (ESP32 Arduino + IDF):
    ADS1115 single-shot (OS, PGA ±4,096 V), INA219 calibration -> dòng/công suất, tin sai bị bỏ cả tin."""
    steps = [{"type": "run", "until": 2500}, {"type": "ads1115", "a0": 1234},
             {"type": "run", "until": 4000}, {"type": "ina219", "bus_mv": 12000, "current_ma": 750},
             {"type": "run", "until": 5500}, {"type": "ina219", "current_ma": 200},
             {"type": "run", "until": 6500}, {"type": "ads1115", "a0": True, "a1": 5},
             {"type": "run", "until": 8000}]

    def ok(fw):
        lines = [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]
        pos, miss = 0, []
        for want in P2B_EXPECT:
            try:
                pos = lines.index(want, pos) + 1
            except ValueError:
                miss.append(want)
        leak = [ln for ln in lines if ln.startswith("A0=") and not ln.startswith(("A0=0mV", "A0=1234mV"))]
        return not miss and not leak, f"P2b ADS1115/INA219: thiếu {miss}, tin sai lọt {leak[:1]}"
    for board in ("nucleo_f446re", "esp32_arduino", "esp32_idf"):
        stm32_case(board, "15_p2b_measure", steps, ok, work, env)

    # thư viện Arduino thật trên QEMU (P2a/P2b)
    lsteps = [{"type": "run", "until": 2500}, {"type": "bme280", "temp": 30000, "hum": 65500, "press": 99000},
              {"type": "bh1750", "lux": 1234}, {"type": "ads1115", "a0": 1500},
              {"type": "ina219", "bus_mv": 12000, "current_ma": 750}, {"type": "run", "until": 5000}]
    stm32_case("esp32_arduino", "16_p2_thu_vien_i2c", lsteps,
               lambda fw: ("A0=1.500V BUS=12.00V I=750.0mA" in fw.uart() and "T=30.00 H=65.5" in fw.uart(),
                           "thư viện thật BME280/BH1750/ADS1X15/INA219 trên QEMU"), work, env)


def run_p2c(work, env):
    """P2c (PROJECT_SPEC 34): 17_p2c_expanders trên Renode (F446) và QEMU (ESP32 Arduino + IDF): nút trên MCP23017
    qua ngắt INTA về MCU, LED GPB có endpoint, PCA9685 50 Hz quét 2 servo."""
    steps = [{"type": "run", "until": 1500}, {"type": "btn", "id": 0, "state": 1},
             {"type": "run", "until": 2000}, {"type": "btn", "id": 3, "state": 1},
             {"type": "run", "until": 2500}, {"type": "btn", "id": 0, "state": 0},
             {"type": "run", "until": 3500}]

    def ok(fw):
        lines = [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]
        miss = [x for x in ("MCP23017 OK", "PCA9685 OK", "SERVO 2000 1000", "BTN0=1", "BTN3=1", "BTN0=0") if x not in lines]
        leds = [(e["pin"], e["val"], e.get("endpoint")) for e in fw.events if e["type"] == "gpio"]
        sv = [(e["id"], e["us"], e.get("endpoint")) for e in fw.events if e["type"] == "servo"]
        good = (not miss and leds == [(0, 1, "MCP0:GPB0"), (3, 1, "MCP0:GPB3"), (0, 0, "MCP0:GPB0")]
                and (0, 1000, "PCA0:0") in sv and (1, 2001, "PCA0:1") in sv and (0, 2001, "PCA0:0") in sv)
        return good, f"P2c MCP23017/PCA9685: thiếu {miss}, LED {leds[:4]}, servo {sv[:3]}"
    for board in ("nucleo_f446re", "esp32_arduino", "esp32_idf"):
        stm32_case(board, "17_p2c_expanders", steps, ok, work, env)


def run_p3(work, env, boards=("nucleo_f446re", "esp32_arduino", "esp32_idf")):
    """P3 (PROJECT_SPEC 35): 18_p3_onewire_neopixel — 2 DS18B20 trên một dây (Search ROM, Convert 12 bit, CRC),
    đổi nhiệt độ cảm biến 1 rồi 0; dải 8 LED WS2812 (QEMU; Renode chưa có WS2812)."""
    steps = [{"type": "run", "until": 2000}, {"type": "ds18b20", "id": 1, "temp": 30000},
             {"type": "run", "until": 3500}, {"type": "ds18b20", "id": 0, "temp": 40000},
             {"type": "run", "until": 5000}]

    def ok(fw, board):
        lines = [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]
        need = ["ROM0=2801000000000029", "ROM1=2802000000000070", "T0=25.00 T1=25.00 LED=2",
                "T0=25.00 T1=30.00 LED=2", "T0=40.00 T1=30.00 LED=8"]
        miss = [x for x in need if x not in lines]
        px = [e["pixels"] for e in fw.events if e["type"] == "ws2812"]
        want = ["00ff00 00ff00 " + " ".join(["000000"] * 6),
                " ".join(["00ff00"] * 5 + ["ff0000"] * 3)]
        good_px = all(w in px for w in want) if board.startswith("esp32") else True
        return not miss and good_px, f"P3 DS18B20/WS2812: thiếu {miss}, dòng {lines[:6]}, ws2812 {px[-3:]}"
    for board in boards:
        stm32_case(board, os.environ.get("P3EX", "18_p3_onewire_neopixel"), steps, lambda fw, b=board: ok(fw, b), work, env)


def run_p4_0(work, env, boards=("nucleo_f446re", "esp32_arduino", "esp32_idf")):
    """P4.0 (PROJECT_SPEC 42): 17_p4_spi_matrix_adc — MCP3008 đọc CH0/CH1 qua SPI, vẽ thanh lên MAX7219,
    log spi_log (Renode F446, QEMU ESP32 Arduino + IDF)."""
    steps = [{"type": "run", "until": 600}, {"type": "mcp3008", "ch0": 1650, "ch1": 3300},
             {"type": "run", "until": 1500}]

    def ok(fw):
        lines = [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]
        rows = [e["mods"][0]["rows"] for e in fw.events if e["type"] == "max7219"]
        items = [i for e in fw.events if e["type"] == "spi_log" for i in e["items"]]
        devs = {i.get("dev") for i in items}
        good = ("CH0=512 (1.65V)" in lines and rows[-1:] == ["f0f0f0f0f0f0f0f0"]
                and {"max7219", "mcp3008"} <= devs and all(i.get("mode") == 0 for i in items))
        return good, f"P4.0 SPI: dòng {lines[-3:]}, max7219 {rows[-2:]}, spi_log {len(items)} mục dev {sorted(map(str, devs))}"
    for board in boards:
        stm32_case(board, "17_p4_spi_matrix_adc", steps, ok, work, env)


def run_m5(work, env):
    """M5 (PROJECT_SPEC 40.4): NUCLEO-G071RB / G431RB / G474RE trên Renode (firmware thật, HAL G0/G4 của ST)."""
    def lines(fw):
        return [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]

    def gp(fw, pin):
        return [e["val"] for e in fw.events if e["type"] == "gpio" and e.get("pin") == pin]

    press = [{"type": "run", "until": 600}, {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 800},
             {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1100}, {"type": "btn", "id": 0, "state": 1},
             {"type": "run", "until": 1300}, {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1600}]
    for bid, f5, sysline in (("nucleo_g071rb", "05_clock_64mhz.c", "SYSCLK=64000000 HCLK=64000000 PCLK1=64000000"),
                             ("nucleo_g431rb", "05_clock_170mhz.c",
                              "SYSCLK=170000000 HCLK=170000000 PCLK1=170000000 PCLK2=170000000"),
                             ("nucleo_g474re", "05_clock_170mhz.c",
                              "SYSCLK=170000000 HCLK=170000000 PCLK1=170000000 PCLK2=170000000")):
        stm32_case(bid, "01_blink.c", [{"type": "run", "until": 1600}],
                   lambda fw, b=bid: (len(gp(fw, 0)) >= 3 and "LED OFF" in lines(fw), f"{b} 01: LED0 {gp(fw, 0)[:6]}"),
                   work, env)
        stm32_case(bid, "02_button_exti.c", press,
                   lambda fw, b=bid: ("PRESS 1 LED=ON" in lines(fw) and "PRESS 2 LED=OFF" in lines(fw),
                                      f"{b} 02 (B1 EXTI theo cực tính): {lines(fw)[-3:]}"), work, env)
        stm32_case(bid, "03_adc_pwm.c", [{"type": "adc", "ch": 0, "val": 4095}, {"type": "run", "until": 900}],
                   lambda fw, b=bid: ("ADC=4095 DUTY=999" in lines(fw), f"{b} 03 (ADC -> TIM2 PWM): {lines(fw)[-2:]}"),
                   work, env)
        stm32_case(bid, "04_uart_i2c_lm75.c", [{"type": "temp", "val": 31500}, {"type": "run", "until": 1200}],
                   lambda fw, b=bid: ("T=31.5" in lines(fw) and gp(fw, 0)[-1:] == [1], f"{b} 04 (LM75 I2C1): {lines(fw)[-2:]}"),
                   work, env)
        stm32_case(bid, f5, [{"type": "run", "until": 1300}],
                   lambda fw, b=bid, sl=sysline: (sl in lines(fw) and "TICK 2" in lines(fw) and "TICK 3" not in lines(fw),
                                                  f"{b} 05 (PLL + HAL_Delay đúng nhịp): {lines(fw)[-3:]}"), work, env)


def run_m6(work, env):
    """M6 (PROJECT_SPEC 41): NUCLEO-H743ZI2 trên Renode (firmware thật, HAL H7 của ST, ADC 16 bit qua VhalH7ADC)."""
    def lines(fw):
        return [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]

    def gp(fw, pin):
        return [e["val"] for e in fw.events if e["type"] == "gpio" and e.get("pin") == pin]

    b = "nucleo_h743zi2"
    press = [{"type": "run", "until": 600}, {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 800},
             {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1100}, {"type": "btn", "id": 0, "state": 1},
             {"type": "run", "until": 1300}, {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1600}]
    stm32_case(b, "01_blink.c", [{"type": "run", "until": 1600}],
               lambda fw: (len(gp(fw, 0)) >= 3 and "LED OFF" in lines(fw) and "@ 64 MHz" in fw.uart(),
                           f"01: LED0 {gp(fw, 0)[:6]}"), work, env)
    stm32_case(b, "02_button_exti.c", press,
               lambda fw: ("PRESS 1 LED=ON" in lines(fw) and "PRESS 2 LED=OFF" in lines(fw),
                           f"02 (B1 kích cao + EXTI): {lines(fw)[-3:]}"), work, env)
    adc = [{"type": "adc", "ch": 0, "val": 4095}, {"type": "run", "until": 500},
           {"type": "adc", "ch": 0, "val": 2048}, {"type": "run", "until": 900}]
    stm32_case(b, "03_adc_pwm.c", adc,
               lambda fw: ("ADC=65535 DUTY=999" in lines(fw) and "ADC=32776 DUTY=500" in lines(fw),
                           f"03 (ADC 16 bit -> TIM3 PWM): {lines(fw)[-2:]}"), work, env)
    stm32_case(b, "04_uart_i2c_lm75.c", [{"type": "temp", "val": 31500}, {"type": "run", "until": 1200}],
               lambda fw: ("T=31.5" in lines(fw) and gp(fw, 0)[-1:] == [1], f"04 (LM75 I2C1): {lines(fw)[-2:]}"),
               work, env)
    sysline = "SYSCLK=480000000 HCLK=240000000 PCLK1=120000000 PCLK2=120000000"
    stm32_case(b, "05_clock_480mhz.c", [{"type": "run", "until": 1300}],
               lambda fw: (sysline in lines(fw) and "TICK 2" in lines(fw) and "TICK 3" not in lines(fw),
                           f"05 (PLL1 480 MHz VOS0 + HAL_Delay đúng nhịp): {lines(fw)[-3:]}"), work, env)
    stm32_case(b, "06_fdcan_loopback.c", [{"type": "run", "until": 1300}],
               lambda fw: ("RX id=0x123 len=8 d0=0" in lines(fw) and "RX id=0x123 len=8 d0=1" in lines(fw),
                           f"06 (FDCAN1 nối vòng trong, MCAN của Renode): {lines(fw)[-2:]}"), work, env)
    stm32_case(b, "07_cache_mpu.c", [{"type": "run", "until": 1300}],
               lambda fw: ("CACHE OK" in lines(fw) and len(gp(fw, 0)) >= 3, f"07 (I/D-cache + MPU): {lines(fw)[-2:]}"),
               work, env)


def run_m1(work, env):
    """M1 (PROJECT_SPEC 36): NUCLEO-F401RE và STM32F4DISCOVERY trên Renode (firmware thật)."""
    def lines(fw):
        return [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]

    def gp(fw, pin):
        return [e["val"] for e in fw.events if e["type"] == "gpio" and e.get("pin") == pin]

    def ok401(fw):
        on = gp(fw, 0)
        return "NUCLEO-F401RE @ 84 MHz" in fw.uart() and on[-1:] == [1], f"F401 01 (B1 đảo LD2): LED0 {on[:6]}"
    stm32_case("nucleo_f401re", "01_blink_button_hal.c",
               [{"type": "run", "until": 600}, {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 800},
                {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1200}], ok401, work, env)

    def ok01(fw):
        on = [e["pin"] for e in fw.events if e["type"] == "gpio" and e.get("val") == 1]
        return on[:4] == [0, 1, 2, 3] and "LED 3" in lines(fw), f"F407 01: LED bật {on[:8]}"
    stm32_case("stm32f407g_disc1", "01_blink_leds.c", [{"type": "run", "until": 1300}], ok01, work, env)

    def ok02(fw):
        ls = lines(fw)
        return "DIR=-1" in ls and ls.count("DIR=-1") == 1, f"F407 02 (PA0 kích cao, EXTI0): {ls[-4:]}"
    stm32_case("stm32f407g_disc1", "02_button_exti.c",
               [{"type": "run", "until": 600}, {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 800},
                {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1200}], ok02, work, env)

    def ok04(fw):
        return "T=31.5" in lines(fw) and gp(fw, 2)[-1:] == [1], f"F407 04 (LM75 I2C1): {lines(fw)[-3:]}"
    stm32_case("stm32f407g_disc1", "04_uart_i2c_lm75.c",
               [{"type": "temp", "val": 31500}, {"type": "run", "until": 1200}], ok04, work, env)

    def ok05(fw):
        ls = lines(fw)
        return ("SYSCLK=168000000 HCLK=168000000 PCLK1=42000000 PCLK2=84000000" in ls and "TICK 2" in ls
                and "TICK 3" not in ls), f"F407 05 (HSE -> PLL 168 MHz, HAL_Delay đúng nhịp): {ls[-4:]}"
    stm32_case("stm32f407g_disc1", "05_clock_168mhz.c", [{"type": "run", "until": 2500}], ok05, work, env)

    # F103 (rà ở M1, 36.1): BME280/BH1750 trên I2C1 PB6/PB7; DS18B20 trên PB12 (WS2812 không có trên Renode)
    def ok14(fw):
        ls = lines(fw)
        return ("T=36.00C H=50.0% P=1013.25hPa L=100lx" in ls and "NONG > 35C -> COI" in ls and "TROI TOI -> BAT DEN" in ls,
                f"F103 14 (BME280/BH1750): {ls[-4:]}")
    stm32_case("bluepill_f103", "14_p2a_env_light",
               [{"type": "run", "until": 1500}, {"type": "bme280", "temp": 36000}, {"type": "run", "until": 3000},
                {"type": "bh1750", "lux": 5}, {"type": "run", "until": 4500}], ok14, work, env)

    def ok18(fw):
        ls = lines(fw)
        need = ["ROM0=2801000000000029", "ROM1=2802000000000070", "T0=25.00 T1=30.00 LED=2"]
        return all(x in ls for x in need), f"F103 18 (DS18B20 PB12): {ls[-4:]}"
    stm32_case("bluepill_f103", "18_p3_onewire_neopixel",
               [{"type": "run", "until": 2000}, {"type": "ds18b20", "id": 1, "temp": 30000}, {"type": "run", "until": 4000}],
               ok18, work, env)


def run_m2(work, env, boards=("esp32s3_arduino", "esp32s3_idf", "esp32c3_arduino", "esp32c3_idf")):
    """M2 (PROJECT_SPEC 37): ESP32-S3 / ESP32-C3 trên QEMU với đồng hồ ảo: LED RGB (ws2812) + LED GPIO,
    nút BOOT + ADC, LM75 I2C."""
    def lines(fw):
        return [ln.strip() for ln in fw.uart().splitlines() if ln.strip()]

    for b in boards:
        ext = ".ino" if b.endswith("arduino") else ".c"

        def ok01(fw, b=b):
            px = [e["pixels"] for e in fw.events if e["type"] == "ws2812"]
            led = [e["val"] for e in fw.events if e["type"] == "gpio" and e.get("pin") == 0]
            ls = lines(fw)
            return (px[:3] == ["400000", "004000", "000040"] and "RGB=0,0,64" in ls and 1 in led and 0 in led,
                    f"{b} 01_blink_rgb: ws2812 {px[:4]} LED0 {led[:4]}")
        stm32_case(b, "01_blink_rgb" + ext, [{"type": "run", "until": 1700}], ok01, work, env)

        def ok02(fw, b=b):
            ls = lines(fw)
            return ("LED0 ON" in ls and "ADC=4095" in ls, f"{b} 02_button_adc: {ls[-4:]}")
        stm32_case(b, "02_button_adc" + ext,
                   [{"type": "adc", "ch": 0, "val": 4095}, {"type": "run", "until": 800},
                    {"type": "btn", "id": 0, "state": 1}, {"type": "run", "until": 1000},
                    {"type": "btn", "id": 0, "state": 0}, {"type": "run", "until": 1400}], ok02, work, env)

        def ok03(fw, b=b):
            ls = lines(fw)
            px = [e["pixels"] for e in fw.events if e["type"] == "ws2812"]
            return ("T=31.5" in ls and px[-1:] == ["400000"], f"{b} 03_i2c_lm75: {ls[-3:]} ws {px[-2:]}")
        stm32_case(b, "03_i2c_lm75" + ext, [{"type": "temp", "val": 31500}, {"type": "run", "until": 1300}], ok03, work, env)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", choices=["stm32", "esp32", "project", "l4", "f5", "f6", "p1", "p2a", "p2b", "p2c", "p3",
                                       "p3q", "p4_0", "m1", "m2", "m5", "m6"])
    ap.add_argument("--pool", action="store_true", help="dùng renode_pool.py (đo thời gian ready khi có pool)")
    a = ap.parse_args()
    print("emulator:", json.dumps({k: v["available"] for k, v in api.engines().items()}), flush=True)
    work = tempfile.mkdtemp(prefix="vhal-check-emu-")
    pool = None
    env = {}
    if a.pool:
        pool = subprocess.Popen(api.pool_cmd(), stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True)
        env["VHAL_RENODE_POOL"] = pool.stdout.readline().split()[1]
        time.sleep(40)
    try:
        if a.only in (None, "stm32"):
            run_stm32(work, env)
        if a.only in (None, "project"):
            run_projects(work, env)
        if a.only in (None, "l4"):
            run_l4(work, env)
        if a.only in (None, "esp32"):
            run_esp32(work)
        if a.only in (None, "f5"):
            run_f5(work, env)
        if a.only in (None, "f6"):
            run_f6(work, env)
        if a.only in (None, "p1"):
            run_p1(work, env)
        if a.only in (None, "p2a"):
            run_p2a(work, env)
        if a.only in (None, "p2b"):
            run_p2b(work, env)
        if a.only in (None, "p2c"):
            run_p2c(work, env)
        if a.only in (None, "p3"):
            run_p3(work, env)
        if a.only in (None, "m1"):
            run_m1(work, env)
        if a.only in (None, "m5"):
            run_m5(work, env)
        if a.only in (None, "m6"):
            run_m6(work, env)
        if a.only == "m2":
            run_m2(work, env)
        if a.only == "p4_0":
            run_p4_0(work, env)
        if a.only == "p3q":
            run_p3(work, env, ("esp32_arduino", "esp32_idf"))
    finally:
        if pool:
            pool.stdin.close()
            pool.wait(timeout=60)
    print(f"\n{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

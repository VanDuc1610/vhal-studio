"""Kiểm tra c-runtime theo boards.json: build + chạy mọi ví dụ, build + chạy unit test.

Đây cũng là CÔNG THỨC BUILD THAM CHIẾU (PROJECT_SPEC 9.2) cho bridge.

    python c-runtime/tests/check_boards.py [--cc gcc] [--cxx g++] [--only BOARD]

Mặc định CC = $VHAL_CC hoặc gcc; CXX = $VHAL_CXX hoặc suy ra từ CC.
Chạy từ bất kỳ đâu. Không ghi gì vào repo (build trong thư mục tạm).
"""
import argparse, json, os, queue, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

RT = Path(__file__).resolve().parents[1]          # c-runtime/
BOARDS = json.loads((RT / "boards" / "boards.json").read_text(encoding="utf-8"))
WIN = sys.platform == "win32"
EXE = ".exe" if WIN else ""
results = []


def retry_launch(fn, *a, **k):
    """Windows: phần mềm bảo mật có thể khóa .exe vừa build vài trăm ms -> thử lại."""
    for i in range(40):
        try:
            return fn(*a, **k)
        except PermissionError:
            if i == 39:
                raise
            time.sleep(0.25)


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail and not ok else ""), flush=True)


def derive_cxx(cc):
    p = Path(cc)
    name = p.name.lower()
    for a, b in (("clang", "clang++"), ("gcc", "g++"), ("cc", "c++")):
        if name.startswith(a):
            return str(p.with_name(b + name[len(a):]))
    return "g++"


def board(bid):
    return next(b for b in BOARDS["boards"] if b["id"] == bid)


def build(b, user_src, out_dir, cc, cxx, extra_defines=(), user_is_cpp=None, tests_mode=False):
    """Trả về (exe | None, log, user_warnings)."""
    bld = BOARDS["build"]
    inc = [f"-I{d}" for d in b["include_dirs"]] + ["-Isrc"]
    defs = [f"-D{d}" for d in list(b["defines"]) + list(extra_defines)]
    libs = bld["libs_windows"] if WIN else bld["libs_posix"]
    objs, log, user_warn = [], "", False
    is_cpp_board = b["lang"] == "cpp"
    sources = [(s, False) for s in b["sources"]] + [(user_src, True)]
    for i, (src, is_user) in enumerate(sources):
        ext = Path(src).suffix.lower()
        cpp = ext in (".cpp", ".ino") if not is_user or user_is_cpp is None else user_is_cpp
        if is_user and user_is_cpp is None:
            cpp = is_cpp_board or ext in (".cpp", ".ino")
        cmd = [cxx if cpp else cc, bld["cxx_std"] if cpp else bld["c_std"], *bld["warnings"], *inc, *defs]
        if is_user and not tests_mode:
            for fi in b["force_include"]:
                cmd += ["-include", fi]
        if cpp and ext in (".c", ".ino"):
            cmd += ["-x", "c++"]
        obj = str(Path(out_dir) / f"o{i}.o")
        cmd += ["-c", src, "-o", obj]
        r = subprocess.run(cmd, cwd=RT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        log += r.stdout + r.stderr
        if is_user and "warning:" in (r.stdout + r.stderr):
            user_warn = True
        if r.returncode:
            return None, log, user_warn
        objs.append(obj)
    exe = str(Path(out_dir) / ("fw" + EXE))
    linker = cxx if is_cpp_board or (user_is_cpp is True) else cc
    r = subprocess.run([linker, *objs, "-o", exe, *libs], cwd=RT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    log += r.stdout + r.stderr
    return (exe if r.returncode == 0 else None), log, user_warn


class Fw:
    """Chạy firmware như bridge: đọc JSON Lines, replay + sync sau ready."""
    def __init__(self, exe, env, replay=()):
        self.p = retry_launch(subprocess.Popen, [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                  env=env)
        self.q, self.events, self.stderr = queue.Queue(), [], ""
        self.replay = list(replay)
        threading.Thread(target=self._out, daemon=True).start()
        threading.Thread(target=self._err, daemon=True).start()

    def _out(self):
        for raw in self.p.stdout:
            try:
                ev = json.loads(raw)
            except ValueError:
                ev = {"type": "BAD_LINE", "text": raw[:120].decode("utf-8", "replace")}
            if ev.get("type") == "ready":
                for r in self.replay:
                    self.send(r)
                self.send({"type": "sync"})
            self.q.put(ev)

    def _err(self):
        for raw in self.p.stderr:
            self.stderr += raw.decode("utf-8", "replace")

    def send(self, ev):
        try:
            self.p.stdin.write((json.dumps(ev) + "\n").encode())
            self.p.stdin.flush()
        except OSError:
            pass

    def until(self, pred, timeout=2.0):
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            try:
                ev = self.q.get(timeout=max(0.01, end - time.monotonic()))
            except queue.Empty:
                break
            self.events.append(ev)
            if pred(ev):
                return ev
        return None

    def drain(self, seconds):
        self.until(lambda e: False, seconds)
        return self.events

    def uart(self):
        return "".join(e.get("text", "") for e in self.events if e.get("type") == "uart_tx")

    def kill(self):
        self.p.kill()
        self.p.wait()


# Kịch bản riêng cho từng ví dụ: f(fw) -> (ok, detail)
def press(fw, i, hold=0.15):
    fw.send({"type": "btn", "id": i, "state": 1}); fw.drain(hold)
    fw.send({"type": "btn", "id": i, "state": 0}); fw.drain(0.1)


def gpio_vals(fw, pin):
    return [e["val"] for e in fw.events if e.get("type") == "gpio" and e.get("pin") == pin]


def sc_nucleo_01(fw):
    fw.drain(0.4); press(fw, 0); press(fw, 0)
    v = gpio_vals(fw, 0)
    return v[-3:] == [0, 1, 0] and "B1 lan 2" in fw.uart(), f"LED0={v} uart={fw.uart()[-120:]!r}"


def sc_l476_01(fw):
    """E4: MSI -> PLL 80 MHz; LD2 nháy 500 ms, B1 dừng (LED đứng yên) rồi chạy lại."""
    fw.drain(1.2)
    n_run = len(gpio_vals(fw, 0))
    press(fw, 0, 0.1); fw.drain(1.2)
    n_stop = len(gpio_vals(fw, 0))
    press(fw, 0, 0.1); fw.drain(1.2)
    n_again = len(gpio_vals(fw, 0))
    u = fw.uart()
    ok = ("NUCLEO-L476RG @ 80 MHz" in u and "LD2: dung\r\nLD2: chay" in u and n_run >= 2
          and n_stop - n_run <= 1 and n_again - n_stop >= 2)
    return ok, f"toggles run/stop/again={n_run}/{n_stop}/{n_again} uart={u[-120:]!r}"


def sc_nucleo_02(fw):
    fw.drain(0.5)
    ok_boot = "ADC0 khoi dong = 4095" in fw.uart()            # nhờ sync: đọc đúng ngay dòng đầu
    duty = [e["duty"] for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    press(fw, 0, 0.1); fw.drain(0.3)
    off = [e["duty"] for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    fw.send({"type": "uart_rx", "text": "adc\n"}); fw.drain(0.3)
    return (ok_boot and duty and duty[-1] == 255 and off[-1] == 0 and "[EXTI #1] PWM TAT" in fw.uart()
            and "ADC=4095" in fw.uart()), f"boot={ok_boot} duty={duty[-3:]} off={off[-2:]} uart={fw.uart()[-160:]!r}"


def sc_arduino_01(fw):
    fw.drain(0.3); press(fw, 0)
    fw.send({"type": "uart_rx", "text": "ping\n"}); fw.drain(0.4)
    v = gpio_vals(fw, 0)
    return 1 in v and "pong" in fw.uart(), f"LED0={v} uart={fw.uart()[-120:]!r}"


def sc_arduino_02(fw):
    fw.drain(0.4)
    duty = [e["duty"] for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    press(fw, 1, 0.1); press(fw, 1, 0.1); fw.drain(0.3)
    return (duty and duty[-1] >= 250 and "ADC luc khoi dong: 4095" in fw.uart() and "Ngat GPIO13: 2" in fw.uart(),
            f"duty={duty[-3:]} uart={fw.uart()[-200:]!r}")


def sc_barrier(fw):
    """F4 19.7: barie. Kiểm thêm pulseIn hết giờ (không có vật: ECHO 38 ms > timeout 30 ms -> 0) và delay()
    ngay sau đó không bị đồng hồ co giãn làm chậm (trước sửa: treo hàng chục giây)."""
    def servo():
        s = [e["us"] for e in fw.events if e.get("type") == "servo" and e.get("id") == 0]
        return s[-1] if s else None
    near = lambda a, b: a is not None and abs(a - b) <= 20  # noqa: E731  (ESP32Servo qua LEDC lệch ~1 %)
    fw.drain(0.8)
    r = {"start": servo()}
    fw.send({"type": "distance", "mm": 150}); fw.drain(0.8); r["15cm"] = servo()
    fw.send({"type": "distance", "mm": 1000}); fw.drain(0.8); r["100cm"] = servo()
    fw.send({"type": "distance", "mm": 0}); fw.drain(0.8); r["none"] = servo()
    press(fw, 0, 0.5); fw.drain(0.3); r["button"] = servo()
    fw.drain(3.2); r["after3s"] = servo()
    fw.send({"type": "distance", "mm": 150}); fw.drain(0.8); r["alive"] = servo()
    want = {"start": 1500, "15cm": 2500, "100cm": 1500, "none": 1500, "button": 2500, "after3s": 1500, "alive": 2500}
    return (all(near(r[k], v) for k, v in want.items()) and "khong co vat" in fw.uart(),
            f"{r} uart={fw.uart()[-160:]!r}")


def sc_idf_01(fw):
    fw.drain(0.3); press(fw, 0); fw.drain(0.2)
    v = gpio_vals(fw, 0)
    return 1 in v and "LED -> 1" in fw.uart(), f"LED0={v} uart={fw.uart()[-160:]!r}"


def sc_idf_02(fw):
    fw.drain(0.5); press(fw, 0, 0.1); fw.drain(0.4)
    duty = [e["duty"] for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    u = fw.uart()
    return (duty and duty[-1] >= 250 and "nut BOOT (lan 1)" in u and "LED1 -> 1" in u and "adc_task" in u,
            f"duty={duty[-3:]} uart={u[-220:]!r}")


def sc_thermo(fw):
    """Giai đoạn C: ngắt timer nháy LED0, LM75 qua I2C, TM1637, buzzer, OLED SSD1306 qua I2C."""
    fw.drain(1.2)
    seg = [e["data"] for e in fw.events if e.get("type") == "seg7" and e.get("on")]
    tones = [e["freq"] for e in fw.events if e.get("type") == "tone"]
    oled = [e for e in fw.events if e.get("type") == "oled"]
    blinks = gpio_vals(fw, 0)
    fw.send({"type": "temp", "val": 22000}); fw.drain(0.6)
    seg2 = [e["data"] for e in fw.events if e.get("type") == "seg7" and e.get("on")]
    tones2 = [e["freq"] for e in fw.events if e.get("type") == "tone"]
    ok = (seg and seg[-1] == "004f866d" and tones and tones[-1] == 2000 and len(blinks) >= 3 and oled
          and seg2 and seg2[-1] == "005bdb3f" and tones2[-1] == 0)
    return ok, f"seg={seg[-2:]} tone={tones[-2:]} blinks={blinks[-4:]} oled={len(oled)} seg2={seg2[-1:]} tone2={tones2[-1:]}"


def sc_registers(fw):
    fw.drain(1.2)
    blinks = gpio_vals(fw, 0)
    press(fw, 0, 0.15); fw.drain(0.2)
    led1 = gpio_vals(fw, 1)
    press(fw, 0, 0.15); fw.drain(0.2)
    led1b = gpio_vals(fw, 1)
    return (len(blinks) >= 2 and led1 and led1[-1] == 1 and led1b[-1] == 0,
            f"LED0={blinks[-4:]} LED1={led1b[-3:]} stderr={fw.stderr[-200:]!r}")


def sc_bluepill_01(fw):
    """F5 (20.4): Blue Pill 72 MHz, LED PC13 (kích mức thấp) nháy 500 ms, 'on' -> mức 0 giữ nguyên, Serial USART1."""
    fw.drain(1.6)
    blinks = [e["val"] for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 0]
    fw.send({"type": "uart_rx", "text": "on\r"})
    fw.drain(0.3)
    n = len(fw.events)
    fw.drain(1.2)
    after = [e["val"] for e in fw.events[n:] if e.get("type") == "gpio" and e.get("pin") == 0]
    lv = [e["val"] for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 0]
    u = fw.uart()
    return (len(blinks) >= 3 and "Blue Pill @ 72 MHz" in u and "LED: SANG" in u and not after and lv[-1] == 0,
            f"blinks={blinks[-5:]} after_on={after} uart={u[-120:]!r}")


# ---- M1 (PROJECT_SPEC 36.4): STM32F4DISCOVERY — LED slot 0..3 = PD12..PD15, nút 0 = PA0 kích mức cao
def sc_disc_01(fw):
    fw.drain(1.3)
    on = [e["pin"] for e in fw.events if e.get("type") == "gpio" and e.get("val") == 1]
    return on[:4] == [0, 1, 2, 3] and "LED 3" in fw.uart(), f"on={on[:8]} uart={fw.uart()[-80:]!r}"


def sc_disc_02(fw):
    fw.drain(0.5); press(fw, 0); fw.drain(0.3)
    u = fw.uart()
    return "DIR=-1" in u and u.count("DIR=") == 1, f"uart={u[-120:]!r}"


def sc_disc_03(fw):
    fw.drain(0.8)
    pw = [e.get("duty") for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    return "ADC=4095 DUTY=999" in fw.uart() and pw and pw[-1] >= 250, f"pwm={pw[-3:]} uart={fw.uart()[-80:]!r}"


def sc_disc_04(fw):
    fw.drain(1.2)
    red, green = gpio_vals(fw, 2), gpio_vals(fw, 0)
    return "T=31.5" in fw.uart() and red and red[-1] == 1 and green and green[-1] == 0,         f"red={red[-2:]} green={green[-2:]} uart={fw.uart()[-80:]!r}"


def sc_disc_05(fw):
    fw.drain(2.4)
    u = fw.uart()
    return ("SYSCLK=168000000 HCLK=168000000 PCLK1=42000000 PCLK2=84000000" in u and "TICK 2" in u
            and len(gpio_vals(fw, 3)) >= 4), f"uart={u[-160:]!r}"




# ---- M5 (PROJECT_SPEC 40.3): NUCLEO-G071RB / G431RB / G474RE — LED0 = PA5, nút 0 = B1 (G0 kích thấp, G4 kích cao)
def sc_g_01(fw):
    fw.drain(1.3)
    v = gpio_vals(fw, 0)
    return len(v) >= 3 and "LED OFF" in fw.uart() and "@ 16 MHz" in fw.uart(), f"LED0={v[-4:]} uart={fw.uart()[-80:]!r}"


def sc_g_02(fw):
    fw.drain(0.4); press(fw, 0); fw.drain(0.2); press(fw, 0); fw.drain(0.2)
    u = fw.uart()
    return "PRESS 1 LED=ON" in u and "PRESS 2 LED=OFF" in u and "PRESS 3" not in u, f"uart={u[-120:]!r}"


def sc_g_03(fw):
    fw.drain(0.8)
    pw = [e.get("duty") for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    return "ADC=4095 DUTY=999" in fw.uart() and pw and pw[-1] >= 250, f"pwm={pw[-3:]} uart={fw.uart()[-80:]!r}"


def sc_g_04(fw):
    fw.drain(1.2)
    v = gpio_vals(fw, 0)
    return "T=31.5" in fw.uart() and v and v[-1] == 1, f"LED0={v[-2:]} uart={fw.uart()[-80:]!r}"


def sc_g_05(sysline):
    def sc(fw):
        fw.drain(1.3)
        u = fw.uart()
        return sysline in u and "TICK 2" in u and len(gpio_vals(fw, 0)) >= 3, f"uart={u[-160:]!r}"
    return sc


def sc_g_06(fw):
    fw.drain(1.3)
    u = fw.uart()
    return "RX id=0x123 len=8 d0=0" in u and "RX id=0x123 len=8 d0=1" in u, f"uart={u[-160:]!r}"


# ---- M6 (41.4): NUCLEO-H743ZI2
def sc_h7_01(fw):
    fw.drain(1.3)
    v = gpio_vals(fw, 0)
    return len(v) >= 3 and "LED OFF" in fw.uart() and "@ 64 MHz" in fw.uart(), f"LED0={v[-4:]} uart={fw.uart()[-80:]!r}"


def sc_h7_03(fw):
    fw.drain(0.8)
    pw = [e.get("duty") for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 0]
    return "ADC=65535 DUTY=999" in fw.uart() and pw and pw[-1] >= 250, f"pwm={pw[-3:]} uart={fw.uart()[-80:]!r}"


def sc_h7_07(fw):
    fw.drain(1.3)
    return "CACHE OK" in fw.uart() and len(gpio_vals(fw, 0)) >= 3, f"uart={fw.uart()[-80:]!r}"


# ---- M6 (41.10): NUCLEO-H563ZI — HSI 32 MHz lúc reset, ADC 12 bit
def sc_h5_01(fw):
    fw.drain(1.3)
    v = gpio_vals(fw, 0)
    return len(v) >= 3 and "LED OFF" in fw.uart() and "@ 32 MHz" in fw.uart(), f"LED0={v[-4:]} uart={fw.uart()[-80:]!r}"


HOT = [{"type": "temp", "val": 31500}]

SCENARIOS = {
    ("generic", "04_timer_i2c_thermo.c"): (HOT, sc_thermo),
    ("nucleo_f446re", "03_registers_systick.c"): ([], sc_registers),
    ("nucleo_f446re", "04_timer_i2c_thermo.c"): (HOT, sc_thermo),
    ("nucleo_f411re", "03_registers_systick.c"): ([], sc_registers),
    ("nucleo_f411re", "04_timer_i2c_thermo.c"): (HOT, sc_thermo),
    ("esp32_arduino", "03_thermometer.ino"): (HOT, sc_thermo),
    ("esp32_idf", "03_thermometer.c"): (HOT, sc_thermo),
    ("nucleo_f446re", "01_blink_button_hal.c"): ([], sc_nucleo_01),
    ("nucleo_f446re", "02_exti_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_nucleo_02),
    ("nucleo_f411re", "01_blink_button_hal.c"): ([], sc_nucleo_01),
    ("nucleo_f411re", "02_exti_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_nucleo_02),
    ("nucleo_f401re", "03_registers_systick.c"): ([], sc_registers),               # M1 (36.4)
    ("nucleo_f401re", "04_timer_i2c_thermo.c"): (HOT, sc_thermo),
    ("nucleo_f401re", "01_blink_button_hal.c"): ([], sc_nucleo_01),
    ("nucleo_f401re", "02_exti_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_nucleo_02),
    ("stm32f407g_disc1", "01_blink_leds.c"): ([], sc_disc_01),
    ("stm32f407g_disc1", "02_button_exti.c"): ([], sc_disc_02),
    ("stm32f407g_disc1", "03_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_disc_03),
    ("stm32f407g_disc1", "04_uart_i2c_lm75.c"): (HOT, sc_disc_04),
    ("stm32f407g_disc1", "05_clock_168mhz.c"): ([], sc_disc_05),
    ("nucleo_l476rg", "01_blink_button_hal.c"): ([], sc_l476_01),
    ("nucleo_l476rg", "02_exti_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_nucleo_02),
    ("esp32_arduino", "01_blink_button.ino"): ([], sc_arduino_01),
    ("esp32_arduino", "02_analog_pwm_interrupt.ino"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_arduino_02),
    ("esp32_arduino", "07_barrier_hcsr04_servo.ino"): ([], sc_barrier),
    ("bluepill_f103", "01_blink_uart.c"): ([], sc_bluepill_01),
    ("esp32_idf", "01_blink_button.c"): ([], sc_idf_01),
    ("esp32_idf", "02_tasks_queue_adc.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_idf_02),
    # M5 (40.3)
    ("nucleo_g071rb", "01_blink.c"): ([], sc_g_01),
    ("nucleo_g071rb", "02_button_exti.c"): ([], sc_g_02),
    ("nucleo_g071rb", "03_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_g_03),
    ("nucleo_g071rb", "04_uart_i2c_lm75.c"): (HOT, sc_g_04),
    ("nucleo_g071rb", "05_clock_64mhz.c"): ([], sc_g_05("SYSCLK=64000000 HCLK=64000000 PCLK1=64000000")),
    ("nucleo_g431rb", "01_blink.c"): ([], sc_g_01),
    ("nucleo_g431rb", "02_button_exti.c"): ([], sc_g_02),
    ("nucleo_g431rb", "03_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_g_03),
    ("nucleo_g431rb", "04_uart_i2c_lm75.c"): (HOT, sc_g_04),
    ("nucleo_g431rb", "05_clock_170mhz.c"): ([], sc_g_05("SYSCLK=170000000 HCLK=170000000 PCLK1=170000000 PCLK2=170000000")),
    ("nucleo_g474re", "01_blink.c"): ([], sc_g_01),
    ("nucleo_g474re", "02_button_exti.c"): ([], sc_g_02),
    ("nucleo_g474re", "03_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_g_03),
    ("nucleo_g474re", "04_uart_i2c_lm75.c"): (HOT, sc_g_04),
    ("nucleo_g474re", "05_clock_170mhz.c"): ([], sc_g_05("SYSCLK=170000000 HCLK=170000000 PCLK1=170000000 PCLK2=170000000")),
    ("nucleo_g474re", "06_fdcan_loopback.c"): ([], sc_g_06),
    # M6 (41.4): NUCLEO-H743ZI2 — LED0 = LD1 (PB0), nút 0 = B1 kích cao, Serial USART3, ADC 16 bit
    ("nucleo_h743zi2", "01_blink.c"): ([], sc_h7_01),
    ("nucleo_h743zi2", "02_button_exti.c"): ([], sc_g_02),
    ("nucleo_h743zi2", "03_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_h7_03),
    ("nucleo_h743zi2", "04_uart_i2c_lm75.c"): (HOT, sc_g_04),
    ("nucleo_h743zi2", "05_clock_480mhz.c"): ([], sc_g_05("SYSCLK=480000000 HCLK=240000000 PCLK1=120000000 PCLK2=120000000")),
    ("nucleo_h743zi2", "06_fdcan_loopback.c"): ([], sc_g_06),
    ("nucleo_h743zi2", "07_cache_mpu.c"): ([], sc_h7_07),
    # M6 (41.10): NUCLEO-H563ZI — LED0 = LD1 (PB0), nút 0 = B1 kích cao (EXTI13, callback cạnh lên), ADC 12 bit
    ("nucleo_h563zi", "01_blink.c"): ([], sc_h5_01),
    ("nucleo_h563zi", "02_button_exti.c"): ([], sc_g_02),
    ("nucleo_h563zi", "03_adc_pwm.c"): ([{"type": "adc", "ch": 0, "val": 4095}], sc_g_03),
    ("nucleo_h563zi", "04_uart_i2c_lm75.c"): (HOT, sc_g_04),
    ("nucleo_h563zi", "05_clock_250mhz.c"): ([], sc_g_05("SYSCLK=250000000 HCLK=250000000 PCLK1=250000000 PCLK2=250000000")),
    ("nucleo_h563zi", "06_fdcan_loopback.c"): ([], sc_g_06),
}

UNIT_TESTS = [  # (board, test file)
    ("generic", "tests/test_vhal.c"),
    ("nucleo_f446re", "tests/test_stm32.c"),
    ("esp32_idf", "tests/test_esp32_idf.c"),
    ("esp32_arduino", "tests/test_arduino.cpp"),
]


def build_example(b, path, rel, out_dir, cc, cxx):
    """Ví dụ dùng thư viện Arduino thật (13.7) phải build như bridge, qua project.plan; ví dụ khác giữ
    đường build trực tiếp. -> (exe | None, log, user_warnings)."""
    sys.path.insert(0, str(RT / "project"))
    import project
    plan = project.plan(b["id"], project.files_from_code(b["id"], path.read_text(encoding="utf-8")))
    if not plan["libraries"]:
        return build(b, rel, out_dir, cc, cxx)
    from check_project import build_project
    exe, log = build_project(b["id"], plan, out_dir, cc, cxx)
    return exe, log, "warning:" in log


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cc", default=os.environ.get("VHAL_CC") or "gcc")
    ap.add_argument("--cxx", default=os.environ.get("VHAL_CXX"))
    ap.add_argument("--only")
    a = ap.parse_args()
    cc = shutil.which(a.cc) or a.cc
    cxx = shutil.which(a.cxx or derive_cxx(cc)) or a.cxx or derive_cxx(cc)
    env = dict(os.environ)
    env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
    print(f"CC={cc}\nCXX={cxx}")

    for bid, test in UNIT_TESTS:
        if a.only and a.only != bid:
            continue
        if not (RT / test).exists():
            report(f"unit {test}", False, "missing")
            continue
        with tempfile.TemporaryDirectory(prefix="vhal-ut-", ignore_cleanup_errors=True) as d:
            exe, log, _ = build(board(bid), test, d, cc, cxx, ["VHAL_NO_MAIN"], tests_mode=True)
            if not exe:
                report(f"unit {test} build", False, log[-1500:])
                continue
            r = retry_launch(subprocess.run, [exe], capture_output=True, text=True, env=env, timeout=120,
                               stdin=subprocess.DEVNULL, encoding="utf-8", errors="replace")
            last = (r.stdout.strip().splitlines() or ["?"])[-1]
            report(f"unit {test}: {last}", r.returncode == 0 and "warning:" not in log,
                   (r.stdout[-1500:] + log[-800:]))

    # E2: F411 không có TIM6 (và USART3, ADC2...) -> Mô phỏng nhanh phải lỗi biên dịch như HAL thật; F446 thì có
    tim6 = ('#include "main.h"\nTIM_HandleTypeDef h;\nint main(void){ HAL_Init(); h.Instance = TIM6;'
            ' HAL_TIM_Base_Init(&h); for(;;) HAL_Delay(100); }\n')
    with tempfile.TemporaryDirectory(prefix="vhal-f411-", ignore_cleanup_errors=True) as d:
        src = Path(d) / "tim6.c"
        src.write_text(tim6, encoding="utf-8")
        for bid, want in (("nucleo_f411re", False), ("nucleo_f446re", True), ("nucleo_f401re", False),
                          ("stm32f407g_disc1", True)):   # M1: F401 không có TIM6, F407 có
            if a.only and a.only != bid:
                continue
            (Path(d) / bid).mkdir()
            exe, log, _ = build(board(bid), str(src), str(Path(d) / bid), cc, cxx)
            report(f"{bid}: TIM6 {'build duoc' if want else 'loi bien dich (chip khong co TIM6)'}",
                   (exe is not None) == want and (want or "TIM6" in log), log[-600:])
        # M5 (40.3): ngoại vi không có trên chip -> lỗi biên dịch như HAL thật
        fd = Path(d) / "fdcan.c"
        fd.write_text('#include "main.h"\nFDCAN_HandleTypeDef h;\nint main(void)\n{\n  HAL_Init();\n'
                      '  h.Instance = FDCAN_INST;\n  HAL_FDCAN_Init(&h);\n  while (1) {}\n}\n', encoding="utf-8")
        for bid, inst, want in (("nucleo_g071rb", "FDCAN1", False), ("nucleo_g431rb", "FDCAN2", False),
                                ("nucleo_g431rb", "FDCAN1", True), ("nucleo_g474re", "FDCAN3", True),
                                ("nucleo_h743zi2", "FDCAN2", True), ("nucleo_h743zi2", "FDCAN3", False),
                                ("nucleo_h743zi2", "CAN1", False), ("nucleo_h563zi", "FDCAN2", True),
                                ("nucleo_h563zi", "FDCAN3", False), ("nucleo_h563zi", "CAN1", False)):
            if a.only and a.only != bid:
                continue
            od = Path(d) / f"{bid}_{inst}"
            od.mkdir()
            exe, log, _ = build(board(bid), str(fd), str(od), cc, cxx, extra_defines=(f"FDCAN_INST={inst}",))
            report(f"{bid}: {inst} {'build duoc' if want else 'loi bien dich (chip khong co)'}",
                   (exe is not None) == want, log[-600:])

    for b in BOARDS["boards"]:
        if a.only and a.only != b["id"]:
            continue
        ex_dir = RT / b["examples_dir"]
        files = sorted(p for p in ex_dir.glob("*") if p.suffix in (".c", ".cpp", ".ino"))
        for f in files:
            rel = f.relative_to(RT).as_posix()
            with tempfile.TemporaryDirectory(prefix="vhal-ex-", ignore_cleanup_errors=True) as d:
                exe, log, warn = build_example(b, f, rel, d, cc, cxx)
                report(f"{b['id']}/{f.name} build (khong warning)", exe is not None and not warn, log[-1500:])
                if not exe:
                    continue
                replay, sc = SCENARIOS.get((b["id"], f.name), ([], None))
                fw = Fw(exe, env, replay)
                try:
                    ready = fw.until(lambda e: e.get("type") == "ready", 3)
                    if not ready:
                        report(f"{b['id']}/{f.name} ready", False, fw.stderr[-500:])
                        continue
                    if sc:
                        ok, detail = sc(fw)
                    else:
                        fw.drain(1.0)
                        ok, detail = fw.p.poll() is None, "process exited"
                    bad = [e for e in fw.events if e.get("type") == "BAD_LINE"]
                    # ví dụ mẫu phải "sạch": không có cảnh báo vhal nào (VD mẫu CubeMX ghi ODR trước Init)
                    report(f"{b['id']}/{f.name} chay (khong WARN)",
                           ok and not bad and fw.p.poll() is None and "[vhal] WARN" not in fw.stderr,
                           f"{detail} bad={bad[:2]} stderr={fw.stderr[-300:]!r}")
                finally:
                    fw.kill()

    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)


if __name__ == "__main__":
    main()

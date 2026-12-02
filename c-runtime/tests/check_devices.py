"""Kiểm tra linh kiện giai đoạn E1.2 (PROJECT_SPEC 13.6) ở đường native:
LCD 1602 (PCF8574), DHT22 (mức chân), HC-SR04 (mức chân + pulseIn), servo, LED RGB.

    python c-runtime/tests/check_devices.py

Mỗi ví dụ chạy 2 lần: thời gian thực, và đồng hồ ảo (VHAL_CLOCK=virtual, như lúc chấm bài).
"""
import os
import shutil
import sys
import tempfile

from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "project"))
import check_boards as cb  # noqa: E402
import project  # noqa: E402
from check_project import build_project  # noqa: E402

results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {detail}"), flush=True)


def lcd_text(ev, row):
    """Dòng LCD từ sự kiện: 0xDF -> '°', CGRAM 0..7 -> \\x00..\\x07 (như điều kiện chấm 13.6)."""
    b = bytes.fromhex(ev["rows"][row])
    return "".join("°" if c == 0xDF else chr(c) for c in b).rstrip()


def last(fw, typ, **match):
    for e in reversed(fw.events):
        if e.get("type") == typ and all(e.get(k) == v for k, v in match.items()):
            return e
    return None


def run_case(board, files, replay, steps, check, label, virtual):
    cc = shutil.which(os.environ.get("VHAL_CC", "gcc")) or os.environ.get("VHAL_CC", "gcc")
    cxx = cb.derive_cxx(cc)
    plan = project.plan(board, files)
    with tempfile.TemporaryDirectory(prefix="vhal-dev-", ignore_cleanup_errors=True) as d:
        exe, log = build_project(board, plan, d, cc, cxx)
        if not exe:
            report(f"{label}: build", False, log[-1500:])
            return
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        env.pop("VHAL_CLOCK", None)
        if virtual:
            env["VHAL_CLOCK"] = "virtual"
        fw = cb.Fw(exe, env, replay)
        try:
            fw.until(lambda e: e.get("type") == "ready", 5)
            now = 0
            for s in steps:
                if virtual and "rel" in s:          # chạy thêm s["rel"] ms ảo kể từ mốc hiện tại
                    s = {"run": now + s["rel"]}
                if virtual and "wait_uart" in s:    # chạy từng 100 ms ảo tới khi UART có chuỗi (tối đa s["max"] ms)
                    stop = now + s.get("max", 10000)
                    while s["wait_uart"] not in fw.uart() and now < stop:
                        now += 100
                        fw.send({"type": "run", "until": now})
                        if fw.until(lambda e: e.get("type") == "time" and e.get("t") == now, 120) is None:
                            break
                    if s["wait_uart"] not in fw.uart():
                        report(f"{label} (đồng hồ ảo)", False, f"tới {now} ms ảo chưa thấy UART {s['wait_uart']!r}: "
                               f"{fw.uart()[-200:]!r}")
                        return
                    continue
                if virtual and "run" in s:
                    now = s["run"]
                    fw.send({"type": "run", "until": s["run"]})
                    # Vòng chờ bận (thư viện Stepper gọi micros() liên tục, 1 µs ảo mỗi lần) chạy chậm trên
                    # máy bận: cho dư và báo rõ nếu vẫn hết giờ, đừng gửi bước kế khi đồng hồ ảo chưa tới mốc.
                    if fw.until(lambda e: e.get("type") == "time" and e.get("t") == s["run"], 120) is None:
                        report(f"{label} (đồng hồ ảo)", False, f"hết 120 s thật mà đồng hồ ảo chưa tới {s['run']} ms")
                        return
                elif "run" in s:
                    fw.drain(s.get("real", 1.0))
                else:
                    fw.send(s)
            fw.drain(0.2)
            ok, detail = check(fw)
            mode = "đồng hồ ảo" if virtual else "thời gian thực"
            report(f"{label} ({mode})", ok and "warning:" not in log and "[vhal] WARN" not in fw.stderr,
                   f"{detail} | warn={fw.stderr[-300:]!r} | log={log[-300:]}")
        finally:
            fw.kill()


def t_stm32_lcd_dht_sr04():
    for board in ("nucleo_f446re", "nucleo_f411re"):
        code = (project.CRUNTIME / "examples" / board / "05_lcd_dht_sr04.c").read_text(encoding="utf-8")
        files = project.files_from_code(board, code)

        def make_check(tol_mm):
            def check(fw):
                # Thời gian thực: hệ điều hành có thể tạm dừng luồng giữa một bit DHT (như lỗi checksum ở
                # mạch thật, code đọc lại sau 0,5 s) -> lấy khung LCD đúng gần nhất. Đồng hồ ảo: luôn đúng.
                evs = [e for e in fw.events if e.get("type") == "lcd"]
                good = [e for e in evs if lcd_text(e, 0).startswith("T:")]
                e = (good or evs or [None])[-1] if tol_mm > 2 else (evs or [None])[-1]
                if not e:
                    return False, "không có sự kiện lcd; uart=" + fw.uart()[-200:]
                r0, r1 = lcd_text(e, 0), lcd_text(e, 1)
                try:            # đo bằng vòng chờ: sai số vài µs như mạch thật (code cắt phần lẻ mm)
                    mm = round(float(r1[2:-2]) * 10)
                except ValueError:
                    mm = -999
                ok = r0 == "T:30.5\x00C H:65%" and abs(mm - 150) <= tol_mm and e["bl"] == 1 and e["on"] == 1 \
                    and e["cgram"][:16] == "0609090600000000"
                return ok, f"rows={r0!r} / {r1!r} bl={e['bl']} cgram={e['cgram'][:16]}"
            return check

        replay = [{"type": "dht", "temp": 30500, "hum": 65000}, {"type": "distance", "mm": 150}]
        for virtual in (False, True):
            run_case(board, files, replay, [{"run": 1500, "real": 1.6}], make_check(2 if virtual else 15),
                     f"{board}/05_lcd_dht_sr04: LCD 'T:30.5°C H:65%' + 'D:15.0cm' (DHT22 bit-bang, HC-SR04 TIM6)", virtual)

        def check_change(fw):
            e = last(fw, "lcd")
            r0, r1 = (lcd_text(e, 0), lcd_text(e, 1)) if e else ("", "")
            return r0 == "T:-5.2\x00C H:30%" and r1 == "D: khong co vat", f"rows={r0!r} / {r1!r}"

        run_case(board, files, replay,
                 [{"run": 800, "real": 0.8}, {"type": "dht", "temp": -5200, "hum": 30000},
                  {"type": "distance", "mm": 0}, {"run": 2000, "real": 1.4}],
                 check_change, f"{board}/05_lcd_dht_sr04: kéo DHT âm + 'không có vật'", True)


def t_stm32_servo_rgb():
    for board in ("nucleo_f446re", "nucleo_f411re"):
        code = (project.CRUNTIME / "examples" / board / "06_servo_rgb.c").read_text(encoding="utf-8")
        files = project.files_from_code(board, code)

        def check(fw):
            sv = last(fw, "servo", id=0)
            rgbs = [(e["r"], e["g"], e["b"]) for e in fw.events if e.get("type") == "rgb"]
            ok = sv and abs(sv["us"] - 1500) <= 2 and rgbs and (255, 0, 0) in rgbs and rgbs[-1] == (0, 255, 0)
            return ok, f"servo={sv} rgb={rgbs[-4:]} uart={fw.uart()[-150:]!r}"

        steps = [{"run": 300, "real": 0.4}, {"type": "btn", "id": 0, "state": 1}, {"run": 400, "real": 0.2},
                 {"type": "btn", "id": 0, "state": 0}, {"run": 600, "real": 0.3}]
        for virtual in (False, True):
            run_case(board, files, [{"type": "adc", "ch": 0, "val": 2048}], steps, check,
                     f"{board}/06_servo_rgb: ADC 2048 -> servo 1500 us (90°), B1 -> RGB đỏ -> xanh lá", virtual)


def t_generic_idf():
    replay = [{"type": "dht", "temp": 30500, "hum": 65000}, {"type": "distance", "mm": 150}]

    def check_rows(fw, want_servo, want_rgb=None, tol_mm=2):
        evs = [e for e in fw.events if e.get("type") == "lcd"]
        e = ([x for x in evs if lcd_text(x, 0).startswith("T:")] or evs or [None])[-1]
        if not e:
            return False, "không có lcd; uart=" + fw.uart()[-200:]
        r0, r1 = lcd_text(e, 0), lcd_text(e, 1)
        try:
            mm = round(float(r1[2:-2]) * 10)
        except ValueError:
            mm = -999
        sv = last(fw, "servo", id=0)
        rgb = last(fw, "rgb")
        ok = r0 == "T:30.5°C H:65%" and abs(mm - 150) <= tol_mm and sv and abs(sv["us"] - want_servo) <= 6
        if want_rgb:
            ok = ok and rgb and (rgb["r"], rgb["g"], rgb["b"]) == want_rgb
        return ok, f"rows={r0!r}/{r1!r} servo={sv} rgb={rgb}"

    code = (project.CRUNTIME / "examples" / "05_lcd_dht_servo.c").read_text(encoding="utf-8")
    for virtual in (False, True):
        run_case("generic", project.files_from_code("generic", code), replay, [{"run": 800, "real": 0.8}],
                 lambda fw: check_rows(fw, 1250, (255, 192, 0), 0),
                 "generic/05_lcd_dht_servo: LCD + servo 1250 us + RGB theo khoảng cách (API vhal)", virtual)
    code = (project.CRUNTIME / "examples" / "esp32_idf" / "04_lcd_dht_sr04_servo.c").read_text(encoding="utf-8")
    for virtual in (False, True):
        run_case("esp32_idf", project.files_from_code("esp32_idf", code), replay, [{"run": 1500, "real": 1.6}],
                 lambda fw, v=virtual: check_rows(fw, 1250, None, 2 if v else 15),
                 "esp32_idf/04_lcd_dht_sr04_servo: LCD I2C legacy + DHT22 + HC-SR04 + servo LEDC", virtual)


def t_arduino_libs():
    """E1.3: thư viện Arduino thật (Adafruit SSD1306/GFX, LiquidCrystal_I2C, TM1637Display, ESP32Servo) + DHT.h."""
    code = (project.CRUNTIME / "examples" / "esp32_arduino" / "05_thu_vien_lcd_dht_servo.ino").read_text(encoding="utf-8")
    files = project.files_from_code("esp32_arduino", code)
    plan = project.plan("esp32_arduino", files)
    want = {"Adafruit SSD1306", "Adafruit GFX Library", "Adafruit BusIO", "LiquidCrystal_I2C", "TM1637", "ESP32Servo"}
    report("thư viện: plan nhận đủ thư viện qua #include (DHT.h do shim cung cấp)",
           want <= set(plan["libraries"]) and "DHT sensor library" not in plan["libraries"], plan["libraries"])

    def check(fw):
        evs = [e for e in fw.events if e.get("type") == "lcd"]
        e = evs[-1] if evs else None
        r0, r1 = (lcd_text(e, 0), lcd_text(e, 1)) if e else ("", "")
        seg = last(fw, "seg7")
        sv = last(fw, "servo", id=0)
        oled = last(fw, "oled")
        ang = (sv["us"] - 500) / 2000 * 180 if sv else -1
        ok = (r0 == "T:30.5°C H:65%" and r1 == "D:15.0cm" and seg and seg["data"] == "00007d6d"
              and abs(ang - 67) <= 2 and oled and any(c != "0" for c in oled["data"]))
        return ok, f"lcd={r0!r}/{r1!r} seg7={seg and seg['data']} servo={sv} oled={'co' if oled else 'khong'}"

    replay = [{"type": "dht", "temp": 30500, "hum": 65000}, {"type": "distance", "mm": 150}]
    for virtual in (False, True):
        run_case("esp32_arduino", files, replay, [{"run": 2500, "real": 2.5}], check,
                 "esp32_arduino/05_thu_vien: LCD + OLED + TM1637 '65' + servo 67° bằng thư viện thật", virtual)


def project_files(d):
    """Dự án nhiều file (thư mục) -> danh sách {path, content} như UI gửi."""
    return [{"path": str(p.relative_to(d.parent)).replace("\\", "/"), "content": p.read_text(encoding="utf-8")}
            for p in sorted(d.rglob("*")) if p.is_file()]


def t_stm32l4_pet_feeder():
    """E4 (PROJECT_SPEC 15): NUCLEO-L476RG + HX711 x2 + DS3231 + LCD + servo, log qua USART1 (wiring.serial)."""
    d = project.CRUNTIME / "examples" / "nucleo_l476rg" / "06_pet_feeder"
    files = project_files(d)
    plan = project.plan("nucleo_l476rg", files)
    report("nucleo_l476rg/06_pet_feeder: plan đọc vhal.json (serial USART1, 2 HX711, DS3231 0x68)",
           plan["wiring"]["serial"] == "USART1" and len(plan["wiring"]["hx711"]) == 2
           and "rtc=104" in plan["env"]["VHAL_WIRING"] and "ser=1" in plan["env"]["VHAL_WIRING"],
           f"{plan['wiring'].get('serial')} {plan['env']['VHAL_WIRING']}")

    def check(fw):
        sv = [e["us"] for e in fw.events if e.get("type") == "servo" and e.get("id") == 0]
        pump = [e["val"] for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 1]
        rtc = [e for e in fw.events if e.get("type") == "rtc"]
        lcd = last(fw, "lcd")
        r0, r1 = (lcd_text(lcd, 0), lcd_text(lcd, 1)) if lcd else ("", "")
        uart = fw.uart()
        # Mọi số cân trong log phải là 0 hoặc 150 (không có mẫu đọc hỏng như F:19972).
        bad = [ln for ln in uart.splitlines() if ln and not any(f"F:{a},W:{b}" in ln for a in (0, 150) for b in (0, 150))]
        ok = (1500 in sv and sv[-1] == 1000 and 1 in pump and pump[-1] == 0 and rtc and rtc[0]["time"] == "2026-11-21T07:59:58"
              and "08:00:00 F:0,W:0" in uart and "F:150,W:150" in uart and not bad
              and r0.startswith("08:00:0") and r0.endswith("F: 150") and r1 == "PMP:OFF  W: 150")
        return ok, f"servo={sv[-4:]} pump={pump[-4:]} rtc={rtc[:1]} lcd={r0!r}/{r1!r} bad={bad[:3]} uart={uart[-200:]!r}"

    replay = [{"type": "rtc", "time": "2026-11-21T07:59:58"}]
    steps = [{"run": 3000, "real": 3.0},
             {"type": "weight", "ch": 0, "mg": 150000}, {"type": "weight", "ch": 1, "mg": 150000},
             {"run": 4500, "real": 1.5}]
    for virtual in (False, True):
        run_case("nucleo_l476rg", files, replay, steps, check,
                 "nucleo_l476rg/06_pet_feeder: 08:00:00 mở servo + bơm, đủ 150 g thì đóng (HX711 + DS3231)", virtual)


def t_f5_smart_home():
    """F5 (PROJECT_SPEC 20.3, 20.5): 08_smart_home — PIR + LDR -> relay, MQ-2 -> còi, LCD 2004 4 hàng, DS1307."""
    for board in ("nucleo_f446re", "esp32_arduino"):
        files = project_files(project.CRUNTIME / "examples" / board / "08_smart_home")

        def check(fw):
            lcd = last(fw, "lcd")
            rows = [lcd_text(lcd, r) for r in range(len(lcd["rows"]))] if lcd else []
            relay = [e["val"] for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 1]
            tone = [e["freq"] for e in fw.events if e.get("type") == "tone"]
            ok = (lcd is not None and lcd.get("cols") == 20 and len(rows) == 4 and all(len(r) <= 20 for r in rows)
                  and rows[0].startswith("19:30:0") and rows[0].endswith("22/11") and rows[1] == "Anh sang: 27 lux"
                  and rows[2] == "Den: BAT" and rows[3] == "CANH BAO GAS" and relay[-1:] == [0] and tone[-1:] == [2000]
                  and "DEN BAT" in fw.uart() and "CANH BAO" in fw.uart())
            return ok, f"rows={rows} relay={relay[-3:]} tone={tone[-3:]} uart={fw.uart()[-160:]!r}"

        replay = [{"type": "rtc", "time": "2026-11-22T19:30:00"}, {"type": "adc", "ch": 0, "val": 3900},
                  {"type": "adc", "ch": 1, "val": 400}]
        steps = [{"run": 1500, "real": 1.5}, {"type": "btn", "id": 0, "state": 1}, {"run": 2000, "real": 0.6},
                 {"type": "adc", "ch": 1, "val": 1200}, {"run": 3000, "real": 1.0}]
        for virtual in (False, True):
            run_case(board, files, replay, steps, check,
                     f"{board}/08_smart_home: LCD 2004 + DS1307, PIR tối -> relay đóng, gas -> còi", virtual)


DS1307_FW = r"""#include "main.h"
#include <stdio.h>
I2C_HandleTypeDef hi2c1;
UART_HandleTypeDef huart2;
int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, 100); return ch; }
static uint8_t rd(uint8_t reg) { uint8_t v = 0; HAL_I2C_Mem_Read(&hi2c1, 0x68 << 1, reg, 1, &v, 1, 100); return v; }
static void wr(uint8_t reg, uint8_t v) { HAL_I2C_Mem_Write(&hi2c1, 0x68 << 1, reg, 1, &v, 1, 100); }
int main(void)
{
  uint8_t ram[3];
  HAL_Init();
  huart2.Instance = USART2; huart2.Init.BaudRate = 115200; huart2.Init.Mode = UART_MODE_TX_RX; HAL_UART_Init(&huart2);
  hi2c1.Instance = I2C1; hi2c1.Init.ClockSpeed = 100000; HAL_I2C_Init(&hi2c1);
  printf("CH0=%d CTRL=%02X\r\n", rd(0) >> 7, rd(7));
  wr(0x08, 0xA5); wr(0x3F, 0x5A);
  wr(0x00, 0x80 | 0x30);                 /* CH = 1, giây = 30: đồng hồ dừng */
  HAL_Delay(2500);
  ram[0] = rd(0x08); ram[1] = rd(0x3F); ram[2] = rd(0);
  printf("RAM=%02X %02X HALT=%02X\r\n", ram[0], ram[1], ram[2]);
  wr(0x00, 0x30);                        /* CH = 0: chạy tiếp */
  HAL_Delay(2200);
  printf("RUN=%02X\r\n", rd(0));
  while (1) HAL_Delay(100);
}
"""


def t_ds1307_regs():
    """F5 (20.3): DS1307 — CH = 0 lúc bật, CH = 1 dừng giờ, RAM 0x08..0x3F giữ giá trị, control 0x07 = 0x03."""
    import json
    files = {"main.c": DS1307_FW, "vhal.json": json.dumps({"wiring": {"i2c": {"bus": "I2C1", "ds1307": 104}}})}

    def check(fw):
        u = fw.uart()
        return ("CH0=0 CTRL=03" in u and "RAM=A5 5A HALT=B0" in u and "RUN=32" in u), u[-200:]

    run_case("nucleo_f446re", files, [], [{"run": 6000, "real": 5.5}], check,
             "nucleo_f446re: DS1307 CH/RAM/control đúng datasheet", True)


def timeline(script):
    """[(ms_tuyệt_đối, tin|None)] -> steps của run_case: chạy tới mốc (ảo) / chờ phần chênh (thật) rồi gửi tin."""
    steps, now = [], 0
    for at, msg in script:
        if at > now:
            steps.append({"run": at, "real": (at - now) / 1000.0})
            now = at
        if msg:
            steps.append(msg)
    return steps


def keys(at, text, gap=40):
    """Nhấn-thả lần lượt các phím, mỗi phím giữ `gap` ms."""
    out = []
    for k in text:
        out += [(at, {"type": "keypad", "key": k, "state": 1}), (at + gap, {"type": "keypad", "key": k, "state": 0})]
        at += 2 * gap
    return out, at


def t_f6_conveyor():
    """F6 (PROJECT_SPEC 21.3, 21.5): 09_conveyor — encoder (ngắt từng cạnh) chỉnh tốc độ motor, SW đảo chiều,
    keypad nhập số nửa bước cho stepper, 74HC595 hiện tiến độ."""
    for board in ("nucleo_f446re", "esp32_arduino"):
        files = project_files(project.CRUNTIME / "examples" / board / "09_conveyor")

        def check(fw):
            mot = last(fw, "motor")
            stp = last(fw, "stepper")
            sr = last(fw, "sr595")
            u = fw.uart()
            ok = (mot is not None and mot.get("id") == 0 and mot.get("dir") == -1 and 70 <= mot.get("duty", 0) <= 80
                  and stp is not None and stp.get("pos") == 128 and sr is not None and sr.get("q") == 255
                  and "SPEED 3 DIR -1" in u and "STEP 128" in u and "DONE 128" in u)
            return ok, f"motor={mot} stepper={stp} sr595={sr} uart={u[-200:]!r}"

        kp, end = keys(1500, "128#")
        script = [(500, {"type": "encoder", "id": 0, "steps": 4}), (900, {"type": "encoder", "id": 0, "steps": -1}),
                  (1200, {"type": "encoder", "id": 0, "sw": 1}), (1300, {"type": "encoder", "id": 0, "sw": 0})] \
            + kp + [(end + 3000, None)]  # thời gian thực trên máy bận cần dư
        for virtual in (False, True):
            run_case(board, files, [], timeline(script), check,
                     f"{board}/09_conveyor: encoder +4-1 -> tốc 3, SW đảo chiều, keypad 128# -> stepper 128, 595 = FF",
                     virtual)


def t_f6_stepper_keypad_lib():
    """F6 (21.5): thư viện Stepper + Keypad thật chạy trên mô hình mức chân (12 rpm = 410 bước/s)."""
    files = project_files(project.CRUNTIME / "examples" / "esp32_arduino" / "10_stepper_keypad_lib")

    def check(fw):
        stp = last(fw, "stepper")
        u = fw.uart()
        pos = stp.get("pos") if stp else None
        # '2' = 512 bước full-step = 1024 nửa bước; 'A' = -512 bước -> 0. Lệch tới ±4 nửa bước (thư viện + cuộn ổn định 200 µs, 21.5).
        return (pos is not None and abs(pos) <= 4 and "POS 512 (90.0 do)" in u and "POS 0 (0.0 do)" in u
                and pos_peak[0] is not None and abs(pos_peak[0] - 1024) <= 4), f"stepper={stp} peak={pos_peak} uart={u[-200:]!r}"

    pos_peak = [None]
    # Thư viện Stepper quay bằng vòng chờ micros(); trên đồng hồ ảo tốc độ còn phụ thuộc tải máy (bộ dò vòng bận
    # đo CPU thật) -> chờ UART báo quay xong rồi mới nhấn phím kế, thay vì hẹn giờ cố định.
    def press(k):
        return [{"type": "keypad", "key": k, "state": 1}, {"rel": 40}, {"type": "keypad", "key": k, "state": 0}]
    steps = ([{"run": 300}] + press("2") + [{"wait_uart": "POS 512", "max": 15000}, {"rel": 200}]
             + press("A") + [{"wait_uart": "POS 0 ", "max": 15000}, {"rel": 300}])

    def check_wrap(fw):
        ups = [e["pos"] for e in fw.events if e.get("type") == "stepper" and e.get("id") == 0]
        pos_peak[0] = max(ups) if ups else None
        return check(fw)
    run_case("esp32_arduino", files, [], steps, check_wrap,
             "esp32_arduino/10_stepper_keypad_lib: Keypad lib phím 2 -> +90°, A -> -90°", True)


def main():
    if not os.environ.get("VHAL_CC"):
        print("Cần VHAL_CC")
        return 1
    print("=== check_devices ===")
    t_stm32_lcd_dht_sr04()
    t_stm32_servo_rgb()
    t_generic_idf()
    t_arduino_libs()
    t_stm32l4_pet_feeder()
    t_f5_smart_home()
    t_ds1307_regs()
    t_f6_conveyor()
    t_f6_stepper_keypad_lib()
    print(f"\n{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

"""H1 (PROJECT_SPEC 26.2): thêm `pins[i].ft` và `power` vào boards.json. Chạy lại được (thay giá trị cũ).

    python c-runtime/boards/gen_power.py

Không dùng gen_pins.py vì boards.json đã có thêm khóa sửa tay (i2cs, cans) giữa uarts và layout.

Nguồn số liệu (giá trị gần đúng, báo cáo luôn ghi "ước lượng"):
- Chân chịu 5 V: bảng "pin definitions", cột I/O structure.
  - STM32F446 DS10693: PA4/PA5 là TTa (DAC), còn lại FT.
  - STM32L476 DS10198: PA4/PA5 là TT_a, còn lại FT/FT_a.
  - STM32F411 DS10314: PA0-WKUP là TC, còn lại FT.
  - STM32F103 DS5319 bảng 5: chân có ADC (PA0–PA7, PB0, PB1), PB5 và PC13–PC15 không có FT.
  - ESP32: không chân nào chịu 5 V (tối đa 3,6 V).
- Chân FT ở chế độ analog (ADC) không chịu 5 V. project.electrical() tự áp quy tắc này, không ghi vào đây.
- Nguồn trên board:
  - Nucleo-64 UM1724: 5V từ USB ST-LINK ≤ 300 mA, LD39050 3V3 500 mA, VIN 7–12 V qua LD1117 (≤ 800 mA), E5V 4,75–5,25 V.
  - ESP32-DevKitC: 5V = USB, AMS1117 3V3 (tính 500 mA), chân 5V vào thẳng AMS1117 (tối đa 15 V; tính 4,4–9 V để ổn áp không quá nóng).
  - Blue Pill: ổn áp 3V3 nhỏ (tính 300 mA).
- Dòng chip: datasheet, run mode ở xung nhịp mặc định của runtime, cộng LED nguồn trên board.
- Giới hạn dòng chân: STM32 ±25 mA/chân, tổng 120 mA. ESP32 40 mA/chân tuyệt đối, cảnh báo từ 28 mA.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARDS = HERE / "boards.json"

NOT_FT = {
    "nucleo_f446re": {"PA4", "PA5"},
    "nucleo_l476rg": {"PA4", "PA5"},
    "nucleo_f411re": {"PA0"},
    "bluepill_f103": {f"PA{i}" for i in range(8)} | {"PB0", "PB1", "PB5", "PC13", "PC14", "PC15"},
}

_NUCLEO_RAILS = {"5V": {"ma": 300, "from": "usb", "reg": "USB qua ST-LINK", "iq_ma": 0},
                 "3V3": {"ma": 500, "from": "5V", "reg": "LD39050", "iq_ma": 0.3}}
_NUCLEO_INPUTS = [{"pin": "VIN", "v": [7, 12], "feeds": "5V", "ma": 800, "reg": "LD1117 5V", "iq_ma": 5},
                  {"pin": "E5V", "v": [4.75, 5.25], "feeds": "5V"},
                  {"pin": "3V3", "v": [3.0, 3.6], "feeds": "3V3"}]
_STM32_PINS = {"pin_ma_max": 25, "pin_ma_warn": 20, "total_ma_max": 120}


def _nucleo(run, peak):
    return dict(mcu_ma={"run": run, "peak": peak}, usb_ma=50, rails=_NUCLEO_RAILS, inputs=_NUCLEO_INPUTS,
                strap={}, **_STM32_PINS)


POWER = {
    "nucleo_f446re": _nucleo(50, 70),
    "nucleo_f411re": _nucleo(30, 45),
    "nucleo_l476rg": _nucleo(15, 25),
    "bluepill_f103": dict(mcu_ma={"run": 30, "peak": 40}, usb_ma=0,
                          rails={"5V": {"ma": 500, "from": "usb", "reg": "USB", "iq_ma": 0},
                                 "3V3": {"ma": 300, "from": "5V", "reg": "ổn áp 3V3 nhỏ", "iq_ma": 0.1}},
                          inputs=[{"pin": "5V", "v": [4.5, 5.5], "feeds": "5V"},
                                  {"pin": "3V3", "v": [3.0, 3.6], "feeds": "3V3"}],
                          strap={}, **_STM32_PINS),
}
_ESP32 = dict(mcu_ma={"run": 50, "peak": 80}, usb_ma=10,
              rails={"5V": {"ma": 500, "from": "usb", "reg": "USB", "iq_ma": 0},
                     "3V3": {"ma": 500, "from": "5V", "reg": "AMS1117", "iq_ma": 5}},
              inputs=[{"pin": "5V", "v": [4.4, 9.0], "feeds": "5V"},
                      {"pin": "3V3", "v": [3.0, 3.6], "feeds": "3V3"}],
              strap={"GPIO12": "low", "GPIO0": "high", "GPIO2": "low_or_float", "GPIO15": "high"},
              pin_ma_max=40, pin_ma_warn=28, total_ma_max=1200)
POWER["esp32_arduino"] = POWER["esp32_idf"] = _ESP32


def main():
    text = BOARDS.read_bytes().decode("utf-8")
    text = re.sub(r', "ft": (?:true|false)\}', "}", text)            # gỡ giá trị cũ
    text = re.sub(r'\n      "power": [^\n]*,(?=\n)', "", text)
    data = json.loads(text)
    out, cur = [], None
    for line in text.split("\n"):
        m = re.match(r'\s*"id": "([a-z0-9_]+)"', line)
        if m:
            cur = m.group(1)
        m = re.match(r'(\s*\{"name": "((?:P[A-H]|GPIO)\d+)", .*)\}(,?)$', line)
        if m and cur in POWER:
            ft = cur in NOT_FT and m.group(2) not in NOT_FT[cur]
            line = f'{m.group(1)}, "ft": {"true" if ft else "false"}}}{m.group(3)}'
        if cur in POWER and line.startswith('      "layout": '):
            out.append('      "power": ' + json.dumps(POWER[cur], ensure_ascii=False, separators=(", ", ": ")) + ",")
        out.append(line)
    text = "\n".join(out)
    new = json.loads(text)
    for b in new["boards"]:
        if b["id"] in POWER:
            assert b["power"] == POWER[b["id"]], b["id"]
            assert all("ft" in p for p in b["pins"]), b["id"]
    assert len(new["boards"]) == len(data["boards"])
    BOARDS.write_bytes(text.encode("utf-8"))
    print("ok")


if __name__ == "__main__":
    main()

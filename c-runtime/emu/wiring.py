"""Đấu dây cho đường emulator (PROJECT_SPEC 13.5, 13.8): dùng chung bởi builder và runner.

api.build ghi đấu dây đã phân giải ra `<out_dir>/wiring.json` và truyền `--wiring <file>` cho runner.
Không có file -> đấu dây mặc định của board (boards.json → wiring), giống hệt trước giai đoạn E1.
"""
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))
import project  # noqa: E402

# ADC1_INn của STM32F4 (khớp boards/gen_pins.py)
STM32_ADC = {"PA0": 0, "PA1": 1, "PA4": 4, "PA5": 5, "PA6": 6, "PA7": 7, "PB0": 8, "PB1": 9,
             "PC0": 10, "PC1": 11, "PC2": 12, "PC3": 13, "PC4": 14, "PC5": 15}
# ADC1_INn của STM32L476 (E4.2, khớp boards/gen_pins.py L476_ADC)
L476_ADC = {"PC0": 1, "PC1": 2, "PC2": 3, "PC3": 4, "PA0": 5, "PA1": 6, "PA4": 9, "PA5": 10, "PA6": 11,
            "PA7": 12, "PC4": 13, "PC5": 14, "PB0": 15, "PB1": 16}
# ADC12_INn của STM32F103 (F5, khớp boards/gen_pins.py F103_ADC)
F103_ADC = {"PA0": 0, "PA1": 1, "PA2": 2, "PA3": 3, "PA4": 4, "PA5": 5, "PA6": 6, "PA7": 7, "PB0": 8, "PB1": 9}
# M5 (40.2): STM32G071 ADC1_INn (DS12232) và STM32G431/G474 ADC1_INn (DS12589), khớp boards/gen_pins.py
G0_ADC = {"PA0": 0, "PA1": 1, "PA2": 2, "PA3": 3, "PA4": 4, "PA5": 5, "PA6": 6, "PA7": 7, "PB0": 8, "PB1": 9,
          "PB2": 10, "PB10": 11, "PB11": 15, "PB12": 16, "PC4": 17, "PC5": 18}
G4_ADC = {"PA0": 1, "PA1": 2, "PA2": 3, "PA3": 4, "PB14": 5, "PC0": 6, "PC1": 7, "PC2": 8, "PC3": 9, "PF0": 10,
          "PB12": 11, "PB1": 12, "PB11": 14, "PB0": 15}
# M6 (41): STM32H743 ADC12_INPn (DS12110), khớp k_adc_ch_pin H7 trong stm32f4_hal.c
H7_ADC = {"PA6": 3, "PC4": 4, "PB1": 5, "PA7": 7, "PC5": 8, "PB0": 9, "PC0": 10, "PC1": 11, "PC2": 12, "PC3": 13,
          "PA2": 14, "PA3": 15, "PA0": 16, "PA1": 17, "PA4": 18, "PA5": 19}
ESP32_ADC1 = {36: 0, 37: 1, 38: 2, 39: 3, 32: 4, 33: 5, 34: 6, 35: 7}
# M2 (37.2): ADC1 theo chip - GPIO -> kênh
CHIP_ADC1 = {"esp32": ESP32_ADC1, "esp32s3": {g: g - 1 for g in range(1, 11)}, "esp32c3": {g: g for g in range(0, 5)}}


def adc1(board):
    return CHIP_ADC1[project.board_profile(board).get("chip") or "esp32"]


def load(board, path=None):
    """Đấu dây đã phân giải (dict như project.resolve_wiring)."""
    if path:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    w, _ = project.resolve_wiring(project.board_profile(board), None)
    return w


def save(w, path):
    Path(path).write_text(json.dumps(w, ensure_ascii=False), encoding="utf-8")
    return str(path)


def stm32(name):
    """'PA5' -> ('A', 5); chân mở rộng P2c ('MCP0:GPA3', 'PCA0:5') -> ('-', -1)."""
    if ":" in str(name):
        return "-", -1
    m = re.fullmatch(r"P([A-H])(\d+)", name)
    return m.group(1), int(m.group(2))


def gpio(name):
    """'GPIO12' -> 12; chân mở rộng P2c ('MCP0:GPA3', 'PCA0:5') -> -1 (không phải chân MCU)."""
    if ":" in str(name):
        return -1
    return int(str(name)[4:]) if str(name).startswith("GPIO") else int(name)


def ext_bit(name):
    """P2c (34.2): 'MCP0:GPB3' -> 11 (bit MCP23017), không phải chân MCP -> None."""
    s = str(name)
    if not s.startswith("MCP0:GP"):
        return None
    return (8 if s[7] == "B" else 0) + int(s[8:])


def ext_ch(name):
    """P2c: 'PCA0:5' -> 5, không phải kênh PCA9685 -> None."""
    s = str(name)
    return int(s[5:]) if s.startswith("PCA0:") else None

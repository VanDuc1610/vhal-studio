"""Sinh khóa `pins`, `i2c_buses`, `wiring` trong boards.json (chạy lại khi đổi bảng bên dưới).

    python c-runtime/boards/gen_pins.py

Dữ liệu chip (datasheet STM32F446xx DS10693 / STM32F411xE DS10314 / STM32L476xx DS10198, bảng Alternate
function): kênh timer xuất PWM được (bỏ kênh bù CHxN), ADC. Bảng TIM này phải khớp `k_pwm_map` trong
boards/stm32f4/src/stm32f4_hal.c và runtime Renode.
"""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
BOARDS = HERE / "boards.json"

# (pin, tim, ch, af, chips)  chips: "both" | "f446"
STM32_TIM = [
    ("PA0", 2, 1, 1, "both"), ("PA0", 5, 1, 2, "both"),
    ("PA1", 2, 2, 1, "both"), ("PA1", 5, 2, 2, "both"),
    ("PA5", 2, 1, 1, "both"),
    ("PA6", 3, 1, 2, "both"), ("PA6", 13, 1, 9, "f446"),
    ("PA7", 3, 2, 2, "both"), ("PA7", 14, 1, 9, "f446"),
    ("PA8", 1, 1, 1, "both"), ("PA9", 1, 2, 1, "both"), ("PA10", 1, 3, 1, "both"), ("PA11", 1, 4, 1, "both"),
    ("PA15", 2, 1, 1, "both"),
    ("PB0", 3, 3, 2, "both"), ("PB1", 3, 4, 2, "both"),
    ("PB3", 2, 2, 1, "both"),
    ("PB4", 3, 1, 2, "both"), ("PB5", 3, 2, 2, "both"),
    ("PB6", 4, 1, 2, "both"), ("PB7", 4, 2, 2, "both"),
    ("PB8", 4, 3, 2, "both"), ("PB8", 10, 1, 3, "both"),
    ("PB9", 4, 4, 2, "both"), ("PB9", 11, 1, 3, "both"),
    ("PB10", 2, 3, 1, "both"),
    ("PB14", 12, 1, 9, "f446"), ("PB15", 12, 2, 9, "f446"),
    ("PC6", 3, 1, 2, "both"), ("PC6", 8, 1, 3, "f446"),
    ("PC7", 3, 2, 2, "both"), ("PC7", 8, 2, 3, "f446"),
    ("PC8", 3, 3, 2, "both"), ("PC8", 8, 3, 3, "f446"),
    ("PC9", 3, 4, 2, "both"), ("PC9", 8, 4, 3, "f446"),
]
# STM32L476 (E4): có TIM15/16/17 (AF14), không có TIM9..14
L476_TIM = [
    ("PA0", 2, 1, 1), ("PA0", 5, 1, 2), ("PA1", 2, 2, 1), ("PA1", 5, 2, 2), ("PA5", 2, 1, 1),
    ("PA6", 3, 1, 2), ("PA6", 16, 1, 14), ("PA7", 3, 2, 2), ("PA7", 17, 1, 14),
    ("PA8", 1, 1, 1), ("PA9", 1, 2, 1), ("PA10", 1, 3, 1), ("PA11", 1, 4, 1), ("PA15", 2, 1, 1),
    ("PB0", 3, 3, 2), ("PB1", 3, 4, 2), ("PB3", 2, 2, 1), ("PB4", 3, 1, 2), ("PB5", 3, 2, 2),
    ("PB6", 4, 1, 2), ("PB7", 4, 2, 2), ("PB8", 4, 3, 2), ("PB8", 16, 1, 14), ("PB9", 4, 4, 2),
    ("PB9", 17, 1, 14), ("PB10", 2, 3, 1), ("PB14", 15, 1, 14), ("PB15", 15, 2, 14),
    ("PC6", 3, 1, 2), ("PC6", 8, 1, 3), ("PC7", 3, 2, 2), ("PC7", 8, 2, 3),
    ("PC8", 3, 3, 2), ("PC8", 8, 3, 3), ("PC9", 3, 4, 2), ("PC9", 8, 4, 3),
]
# M5 (40.2): STM32G071 (DS12232, bảng AF) - (chân, timer, kênh, AF); chỉ kênh chính (không CHxN)
G0_TIM = [
    ("PA0", 2, 1, 2), ("PA1", 2, 2, 2), ("PA2", 2, 3, 2), ("PA3", 2, 4, 2), ("PA2", 15, 1, 5), ("PA3", 15, 2, 5),
    ("PA4", 14, 1, 4), ("PA5", 2, 1, 2), ("PA6", 3, 1, 1), ("PA6", 16, 1, 5), ("PA7", 3, 2, 1), ("PA7", 14, 1, 4),
    ("PA7", 17, 1, 5), ("PA8", 1, 1, 2), ("PA9", 1, 2, 2), ("PA10", 1, 3, 2), ("PA11", 1, 4, 2), ("PA15", 2, 1, 2),
    ("PB0", 3, 3, 1), ("PB1", 3, 4, 1), ("PB1", 14, 1, 0), ("PB3", 1, 2, 1), ("PB3", 2, 2, 2), ("PB4", 3, 1, 1),
    ("PB5", 3, 2, 1), ("PB6", 1, 3, 1), ("PB8", 16, 1, 2), ("PB9", 17, 1, 2), ("PB10", 2, 3, 2), ("PB11", 2, 4, 2),
    ("PB14", 15, 1, 5), ("PB15", 15, 2, 5),
    ("PC6", 3, 1, 1), ("PC6", 2, 3, 2), ("PC7", 3, 2, 1), ("PC7", 2, 4, 2), ("PC8", 3, 3, 1), ("PC8", 1, 1, 2),
    ("PC9", 3, 4, 1), ("PC9", 1, 2, 2),
]
# M5 (40.2): STM32G431/G474 (DS12589 / DS12288, bảng AF) - (chân, timer, kênh, AF)
G4_TIM = [
    ("PA0", 2, 1, 1), ("PA1", 2, 2, 1), ("PA2", 2, 3, 1), ("PA3", 2, 4, 1), ("PA2", 15, 1, 9), ("PA3", 15, 2, 9),
    ("PA4", 3, 2, 2), ("PA5", 2, 1, 1), ("PA6", 3, 1, 2), ("PA6", 16, 1, 1), ("PA7", 3, 2, 2), ("PA7", 17, 1, 1),
    ("PA8", 1, 1, 6), ("PA9", 1, 2, 6), ("PA10", 1, 3, 6), ("PA11", 1, 4, 11), ("PA11", 4, 1, 10),
    ("PA12", 4, 2, 10), ("PA12", 16, 1, 1), ("PA15", 2, 1, 1),
    ("PB0", 3, 3, 2), ("PB1", 3, 4, 2), ("PB3", 2, 2, 1), ("PB4", 3, 1, 2), ("PB4", 16, 1, 1), ("PB5", 3, 2, 2),
    ("PB5", 17, 1, 10), ("PB6", 4, 1, 2), ("PB7", 4, 2, 2), ("PB8", 4, 3, 2), ("PB8", 16, 1, 1), ("PB9", 4, 4, 2),
    ("PB9", 17, 1, 1), ("PB10", 2, 3, 1), ("PB11", 2, 4, 1), ("PB14", 15, 1, 1), ("PB15", 15, 2, 1),
    ("PC0", 1, 1, 2), ("PC1", 1, 2, 2), ("PC2", 1, 3, 2), ("PC3", 1, 4, 2),
    ("PC6", 3, 1, 2), ("PC6", 8, 1, 4), ("PC7", 3, 2, 2), ("PC7", 8, 2, 4), ("PC8", 3, 3, 2), ("PC8", 8, 3, 4),
    ("PC9", 3, 4, 2), ("PC9", 8, 4, 6),
]
# M6 (41): STM32H743 (DS12110 bảng AF) - (chân, timer, kênh, AF); khớp k_pwm_map H7 trong stm32f4_hal.c
H7_TIM = [
    ("PA0", 2, 1, 1), ("PA0", 5, 1, 2), ("PA1", 2, 2, 1), ("PA1", 5, 2, 2), ("PA2", 2, 3, 1), ("PA2", 5, 3, 2),
    ("PA2", 15, 1, 4), ("PA3", 2, 4, 1), ("PA3", 5, 4, 2), ("PA3", 15, 2, 4), ("PA5", 2, 1, 1),
    ("PA6", 3, 1, 2), ("PA6", 13, 1, 9), ("PA7", 3, 2, 2), ("PA7", 14, 1, 9),
    ("PA8", 1, 1, 1), ("PA9", 1, 2, 1), ("PA10", 1, 3, 1), ("PA11", 1, 4, 1), ("PA15", 2, 1, 1),
    ("PB0", 3, 3, 2), ("PB1", 3, 4, 2), ("PB3", 2, 2, 1), ("PB4", 3, 1, 2), ("PB5", 3, 2, 2),
    ("PB6", 4, 1, 2), ("PB6", 16, 1, 1), ("PB7", 4, 2, 2), ("PB7", 17, 1, 1), ("PB8", 4, 3, 2), ("PB8", 16, 1, 1),
    ("PB9", 4, 4, 2), ("PB9", 17, 1, 1), ("PB10", 2, 3, 1), ("PB11", 2, 4, 1), ("PB14", 12, 1, 2), ("PB15", 12, 2, 2),
    ("PC6", 3, 1, 2), ("PC7", 3, 2, 2), ("PC8", 3, 3, 2), ("PC9", 3, 4, 2),
    ("PC6", 8, 1, 3), ("PC7", 8, 2, 3), ("PC8", 8, 3, 3), ("PC9", 8, 4, 3),
    ("PD12", 4, 1, 2), ("PD13", 4, 2, 2), ("PD14", 4, 3, 2), ("PD15", 4, 4, 2),
    ("PE5", 15, 1, 4), ("PE6", 15, 2, 4), ("PE9", 1, 1, 1), ("PE11", 1, 2, 1), ("PE13", 1, 3, 1), ("PE14", 1, 4, 1),
    ("PF6", 16, 1, 1), ("PF7", 17, 1, 1), ("PF8", 13, 1, 9), ("PF9", 14, 1, 9),
]
L476_ADC = {"PC0": 1, "PC1": 2, "PC2": 3, "PC3": 4, "PA0": 5, "PA1": 6, "PA4": 9, "PA5": 10, "PA6": 11,
            "PA7": 12, "PC4": 13, "PC5": 14, "PB0": 15, "PB1": 16}
STM32_ADC = {"PA0": 0, "PA1": 1, "PA4": 4, "PA5": 5, "PA6": 6, "PA7": 7, "PB0": 8, "PB1": 9,
             "PC0": 10, "PC1": 11, "PC2": 12, "PC3": 13, "PC4": 14, "PC5": 15}
NUCLEO_ARDUINO = {"PA0": "A0", "PA1": "A1", "PA4": "A2", "PB0": "A3", "PC1": "A4", "PC0": "A5",
                  "PA10": "D2", "PB3": "D3", "PB5": "D4", "PB4": "D5", "PB10": "D6", "PA8": "D7",
                  "PA9": "D8", "PC7": "D9", "PB6": "D10", "PA7": "D11", "PA6": "D12", "PA5": "D13",
                  "PB9": "D14", "PB8": "D15"}
NUCLEO_EXTRA = {"PA5": "LD2", "PC13": "B1 USER"}
# Bỏ: PA2/PA3 (USART2 ST-LINK VCP), PA13/PA14 (SWD), PC14/PC15 (LSE), PH0/PH1 (HSE), PB11 (không có trên LQFP64)
STM32_PINS = ([f"PA{i}" for i in (0, 1, 4, 5, 6, 7, 8, 9, 10, 11, 12, 15)] +
              [f"PB{i}" for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 13, 14, 15)] +
              [f"PC{i}" for i in range(14)] + ["PD2"])
STM32_I2C = {
    "f446": {"I2C1": ["PB8", "PB9"], "I2C1_ALT": ["PB6", "PB7"], "I2C2": ["PB10", "PC12"], "I2C3": ["PA8", "PC9"]},
    "f411": {"I2C1": ["PB8", "PB9"], "I2C1_ALT": ["PB6", "PB7"], "I2C2": ["PB10", "PB3"], "I2C3": ["PA8", "PC9"]},
    "l476": {"I2C1": ["PB8", "PB9"], "I2C1_ALT": ["PB6", "PB7"], "I2C2": ["PB13", "PB14"], "I2C3": ["PC0", "PC1"]},
}

# ---- Blue Pill STM32F103C8T6 (F5, PROJECT_SPEC 20.4; RM0008 bảng 47 + DS5319 bảng 5) ----
# (pin, tim, ch, remap): remap 0 = mặc định; 1 = remap một phần (TIM2 PA15/PB3, TIM3 PB4/PB5) hoặc TIM2 PB10/PB11.
# Phải khớp k_pwm_map (VHAL_STM32F1) trong boards/stm32f4/src/stm32f4_hal.c.
F103_TIM = [
    ("PA0", 2, 1, 0), ("PA1", 2, 2, 0), ("PA2", 2, 3, 0), ("PA3", 2, 4, 0),
    ("PA6", 3, 1, 0), ("PA7", 3, 2, 0), ("PB0", 3, 3, 0), ("PB1", 3, 4, 0),
    ("PA8", 1, 1, 0), ("PA9", 1, 2, 0), ("PA10", 1, 3, 0), ("PA11", 1, 4, 0),
    ("PB6", 4, 1, 0), ("PB7", 4, 2, 0), ("PB8", 4, 3, 0), ("PB9", 4, 4, 0),
    ("PA15", 2, 1, 1), ("PB3", 2, 2, 1), ("PB10", 2, 3, 1), ("PB11", 2, 4, 1), ("PB4", 3, 1, 1), ("PB5", 3, 2, 1),
]
F103_ADC = {"PA0": 0, "PA1": 1, "PA2": 2, "PA3": 3, "PA4": 4, "PA5": 5, "PA6": 6, "PA7": 7, "PB0": 8, "PB1": 9}
# Bỏ: PA9/PA10 (USART1 = Serial), PA13/PA14 (SWD), PB2 (BOOT1), PC14/PC15 (LSE)
F103_PINS = ([f"PA{i}" for i in (0, 1, 2, 3, 4, 5, 6, 7, 8, 11, 12, 15)] +
             [f"PB{i}" for i in (0, 1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15)] + ["PC13"])
F103_I2C = {"I2C1": ["PB6", "PB7"], "I2C1_ALT": ["PB8", "PB9"], "I2C2": ["PB10", "PB11"]}
F103_WIRING = {
    "leds": ["PC13"],
    "buttons": [],
    "adc": ["PA0", "PA1"],
    "buzzer": "PB0",
    "seg7": {"clk": "PA4", "dio": "PA5"},
    "i2c": {"bus": "I2C1", "oled": 60, "lm75": 72, "lcd1602": 39},
    "dht": False,
    "servo": ["PA8"],
    "hcsr04": False,
    "rgb": False,
    "serial": "USART1",
}
BLUEPILL_TOP = ["PB12", "PB13", "PB14", "PB15", "PA8", "PA9", "PA10", "PA11", "PA12", "PA15", "PB3", "PB4", "PB5",
                "PB6", "PB7", "PB8", "PB9", "5V", "GND", "3V3"]
BLUEPILL_BOTTOM = ["VBAT", "PC13", "PC14", "PC15", "PA0", "PA1", "PA2", "PA3", "PA4", "PA5", "PA6", "PA7", "PB0", "PB1",
                   "PB10", "PB11", "RESET", "3V3", "GND", "GND"]
BLUEPILL_LAYOUT = {
    "size": [53.0, 22.8], "thickness": 1.6, "color": "#1d4ed8",
    "headers": [
        {"name": "TOP", "origin": [2.37, 1.27], "rows": 1, "cols": 20, "pitch": 2.54, "pins": BLUEPILL_TOP},
        {"name": "BOTTOM", "origin": [2.37, 21.53], "rows": 1, "cols": 20, "pitch": 2.54, "pins": BLUEPILL_BOTTOM},
    ],
    "parts": [
        {"name": "MCU", "pos": [30.0, 11.4], "size": [7.0, 7.0], "label": "STM32F103C8T6"},
        {"name": "USB", "pos": [51.0, 11.4], "size": [6.0, 8.0], "label": "micro USB"},
        {"name": "LED", "pos": [44.0, 6.5], "size": [1.6, 0.8], "pin": "PC13", "label": "PC13"},
        {"name": "RESET", "pos": [44.0, 16.0], "size": [4.0, 3.0], "label": "RESET"},
        {"name": "BOOT", "pos": [12.0, 11.4], "size": [5.0, 3.0], "label": "BOOT0/1"},
        {"name": "XTAL", "pos": [21.0, 11.4], "size": [4.0, 2.0], "label": "8 MHz"},
    ],
}


def f103_pins():
    out = []
    for p in F103_PINS:
        caps = ["gpio"]
        tims = [f"TIM{t}_CH{c}" + (" (remap)" if r else "") for (pin, t, c, r) in F103_TIM if pin == p]
        if tims:
            caps.append("pwm")
        if p in F103_ADC:
            caps.append("adc")
        parts = [p] + (["LED"] if p == "PC13" else [])
        extra = tims + ([f"ADC1_IN{F103_ADC[p]}"] if p in F103_ADC else [])
        out.append({"name": p, "label": " · ".join(parts), "caps": caps, "funcs": extra})
    return out


ESP32_OUT = [0, 2, 4, 5, 12, 13, 14, 15, 16, 17, 18, 19, 21, 22, 23, 25, 26, 27, 32, 33]
ESP32_IN_ONLY = [34, 35, 36, 39]
ESP32_ADC1 = {36: 0, 39: 3, 32: 4, 33: 5, 34: 6, 35: 7}
ESP32_NOTES = {0: "BOOT", 2: "LED_BUILTIN", 21: "SDA", 22: "SCL", 36: "VP", 39: "VN",
               12: "strapping", 15: "strapping"}


def stm32_pins(chip):
    out = []
    adc_map, adc_name = (L476_ADC, "ADC123_IN") if chip == "l476" else (STM32_ADC, "ADC1_IN")
    for p in STM32_PINS:
        caps = ["gpio"]
        if chip == "l476":
            tims = [f"TIM{t}_CH{c}" for (pin, t, c, af) in L476_TIM if pin == p]
        else:
            tims = [f"TIM{t}_CH{c}" for (pin, t, c, af, chips) in STM32_TIM
                    if pin == p and (chips == "both" or chips == chip)]
        if tims:
            caps.append("pwm")
        if p in adc_map:
            caps.append("adc")
        parts = [p]
        if p in NUCLEO_ARDUINO:
            parts.append(NUCLEO_ARDUINO[p])
        if p in NUCLEO_EXTRA:
            parts.append(NUCLEO_EXTRA[p])
        extra = tims + ([f"{adc_name}{adc_map[p]}"] if p in adc_map else [])
        out.append({"name": p, "label": " · ".join(parts), "caps": caps, "funcs": extra})
    return out


def esp32_pins():
    out = []
    for g in sorted(ESP32_OUT + ESP32_IN_ONLY):
        caps = ["gpio", "pwm"] if g in ESP32_OUT else ["gpio", "input_only"]
        if g in ESP32_ADC1:
            caps.append("adc")
        parts = [f"GPIO{g}"] + ([ESP32_NOTES[g]] if g in ESP32_NOTES else [])
        funcs = [f"ADC1_CH{ESP32_ADC1[g]}"] if g in ESP32_ADC1 else []
        out.append({"name": f"GPIO{g}", "label": " · ".join(parts), "caps": caps, "funcs": funcs})
    return out


STM32_WIRING = {
    "leds": ["PA5", "PA6", "PA7", "PB6", "PC7", "PA9", "PA8", "PB10"],
    "buttons": [{"pin": "PC13", "active_low": True}, "PA10", "PB3", "PB5"],
    "adc": ["PA0", "PA1"],
    "buzzer": "PB4",
    "seg7": {"clk": "PA4", "dio": "PB0"},
    "i2c": {"bus": "I2C1", "oled": 60, "lm75": 72, "lcd1602": 39},
    "dht": {"pin": "PC10", "type": "DHT22"},
    "servo": ["PA11"],
    "hcsr04": {"trig": "PB12", "echo": "PB13"},
    "rgb": {"r": "PC8", "g": "PC9", "b": "PA15", "common_anode": False},
}
ESP32_WIRING = {
    "leds": ["GPIO2", "GPIO4", "GPIO5", "GPIO18", "GPIO19", "GPIO23", "GPIO25", "GPIO26"],
    "buttons": [{"pin": "GPIO0", "active_low": True}, "GPIO13", "GPIO14", "GPIO27"],
    "adc": ["GPIO34", "GPIO35"],
    "buzzer": "GPIO32",
    "seg7": {"clk": "GPIO16", "dio": "GPIO17"},
    "i2c": {"sda": "GPIO21", "scl": "GPIO22", "oled": 60, "lm75": 72, "lcd1602": 39},
    "dht": {"pin": "GPIO15", "type": "DHT22"},
    "servo": ["GPIO33"],
    "hcsr04": {"trig": "GPIO12", "echo": "GPIO39"},
    "rgb": False,      # hết chân ra: bật trong bảng đấu dây bằng cách dời bớt LED
}


# ---------------------------------------------------------------------------- layout 3D (PROJECT_SPEC 17.2)
# Thứ tự chân: UM1724 (STM32 Nucleo-64, Morpho CN7/CN10 + Arduino CN5/CN6/CN8/CN9) và tài liệu ESP32-DevKitC V4.
# Vị trí cơ khí (mm, gốc góc trên-trái, x phải, y xuống): khoảng cách chuẩn 2,54 mm giữa chân; 2 hàng Arduino cách
# nhau 48,26 mm (1,9"); 2 hàng DevKitC cách nhau 25,4 mm (1"). Vị trí tuyệt đối của header trên bo là ƯỚC LƯỢNG
# theo hình vẽ (±1 mm), chưa đo bo thật — đủ cho trực quan, thứ tự chân mới là thứ quyết định nối dây.
MORPHO_CN7 = ["PC10", "PC11", "PC12", "PD2", "VDD", "E5V", "BOOT0", "GND", "NC", "NC", "NC", "IOREF",
              "PA13", "RESET", "PA14", "3V3", "PA15", "5V", "GND", "GND", "PB7", "GND", "PC13", "VIN",
              "PC14", "NC", "PC15", "PA0", "PH0", "PA1", "PH1", "PA4", "VBAT", "PB0", "PC2", "PC1", "PC3", "PC0"]
MORPHO_CN10 = ["PC9", "PC8", "PB8", "PC6", "PB9", "PC5", "AVDD", "U5V", "GND", "NC", "PA5", "PA12",
               "PA6", "PA11", "PA7", "PB12", "PB6", "NC", "PC7", "GND", "PA9", "PB2", "PA8", "PB1",
               "PB10", "PB15", "PB4", "PB14", "PB5", "PB13", "PB3", "AGND", "PA10", "PC4", "PA2", "NC", "PA3", "NC"]
ARD_X0 = 35.0 - 48.26 / 2          # 10.87: hàng Arduino trái (CN6 + CN8)
ARD_X1 = 35.0 + 48.26 / 2          # 59.13: hàng Arduino phải (CN5 + CN9)


def nucleo_layout(mcu):
    return {
        "size": [70.0, 82.5], "thickness": 1.6, "color": "#f2f5f8",
        "headers": [
            {"name": "CN7", "origin": [2.8, 16.0], "rows": 19, "cols": 2, "pitch": 2.54, "pins": MORPHO_CN7},
            {"name": "CN6", "origin": [ARD_X0, 29.0], "rows": 8, "cols": 1, "pitch": 2.54,
             "pins": ["NC", "IOREF", "RESET", "3V3", "5V", "GND", "GND", "VIN"]},
            {"name": "CN8", "origin": [ARD_X0, 50.6], "rows": 6, "cols": 1, "pitch": 2.54,
             "pins": ["PA0", "PA1", "PA4", "PB0", "PC1", "PC0"]},
            {"name": "CN5", "origin": [ARD_X1, 23.9], "rows": 10, "cols": 1, "pitch": 2.54,
             "pins": ["PB8", "PB9", "AVDD", "GND", "PA5", "PA6", "PA7", "PB6", "PC7", "PA9"]},
            {"name": "CN9", "origin": [ARD_X1, 50.6], "rows": 8, "cols": 1, "pitch": 2.54,
             "pins": ["PA8", "PB10", "PB4", "PB5", "PB3", "PA10", "PA2", "PA3"]},
            {"name": "CN10", "origin": [64.66, 16.0], "rows": 19, "cols": 2, "pitch": 2.54, "pins": MORPHO_CN10},
        ],
        "parts": [
            {"name": "ST-LINK", "pos": [35.0, 6.5], "size": [30.0, 11.0], "label": "ST-LINK/V2-1"},
            {"name": "USB", "pos": [35.0, 1.5], "size": [8.0, 6.0], "label": "USB"},
            {"name": "MCU", "pos": [35.0, 46.0], "size": [10.0, 10.0], "label": mcu},
            {"name": "LD2", "pos": [42.0, 33.0], "size": [1.6, 0.8], "pin": "PA5", "label": "LD2"},
            {"name": "B1", "pos": [24.0, 24.0], "size": [6.0, 6.0], "pin": "PC13", "label": "USER"},
            {"name": "B2", "pos": [46.0, 24.0], "size": [6.0, 6.0], "label": "RESET"},
        ],
    }


ESP32_LAYOUT = {
    "size": [27.94, 54.4], "thickness": 1.6, "color": "#1b2430",
    "headers": [
        {"name": "J2", "origin": [1.27, 4.0], "rows": 19, "cols": 1, "pitch": 2.54,
         "pins": ["3V3", "EN", "GPIO36", "GPIO39", "GPIO34", "GPIO35", "GPIO32", "GPIO33", "GPIO25", "GPIO26",
                  "GPIO27", "GPIO14", "GPIO12", "GND", "GPIO13", "GPIO9", "GPIO10", "GPIO11", "5V"]},
        {"name": "J3", "origin": [26.67, 4.0], "rows": 19, "cols": 1, "pitch": 2.54,
         "pins": ["GND", "GPIO23", "GPIO22", "TX0", "RX0", "GPIO21", "GND", "GPIO19", "GPIO18", "GPIO5",
                  "GPIO17", "GPIO16", "GPIO4", "GPIO0", "GPIO2", "GPIO15", "GPIO8", "GPIO7", "GPIO6"]},
    ],
    "parts": [
        {"name": "MCU", "pos": [13.97, 14.0], "size": [18.0, 25.5], "label": "ESP32-WROOM-32"},
        {"name": "LED", "pos": [19.0, 41.0], "size": [1.6, 0.8], "pin": "GPIO2", "label": "IO2"},
        {"name": "BOOT", "pos": [20.0, 48.0], "size": [4.0, 3.0], "pin": "GPIO0", "label": "BOOT"},
        {"name": "EN", "pos": [8.0, 48.0], "size": [4.0, 3.0], "label": "EN"},
        {"name": "USB", "pos": [13.97, 52.4], "size": [8.0, 5.0], "label": "USB"},
    ],
}
# Chân hiện trên header nhưng không nối được (đã giữ cho ST-LINK/SWD/thạch anh hoặc flash SPI)
LAYOUT_RESERVED = {"stm32": {"PA2", "PA3", "PA13", "PA14", "PC14", "PC15", "PH0", "PH1"},
                   "stm32f1": {"PA9", "PA10", "PC14", "PC15"},
                   "esp32": {"GPIO6", "GPIO7", "GPIO8", "GPIO9", "GPIO10", "GPIO11"},
                   # M2 (PROJECT_SPEC 37.1–37.2): chân có trên header nhưng không nằm trong pins:
                   # UART0 (USB-UART) và GPIO35–37 (PSRAM octal trên bản R8)
                   "esp32s3": {"GPIO43", "GPIO44", "GPIO35", "GPIO36", "GPIO37"},
                   "esp32c3": {"GPIO20", "GPIO21"},
                   # M4 (39.2): GP23/24/29 nội bộ, không ra header
                   "rp2": set(),
                   # M5 (40.2): Nucleo-G0/G4 dùng PF0/PF1 cho thạch anh / OSC thay PH0/PH1
                   "stm32g0": {"PA2", "PA3", "PA13", "PA14", "PC14", "PC15", "PF0", "PF1"},
                   "stm32g4": {"PA2", "PA3", "PA13", "PA14", "PC14", "PC15", "PF0", "PF1"},
                   # M6 (41.9): Nucleo-144 H743ZI2 — VCP PD8/PD9, SWD, thạch anh; chân chỉ có ở morpho
                   # (Ethernet RMII, USB, SDMMC...) vẽ trên 3D nhưng không nối được
                   "stm32h7": {"PD8", "PD9", "PA13", "PA14", "PC14", "PC15", "PH0", "PH1", "PA1", "PA2", "PA7",
                               "PA8", "PA9", "PA10", "PA11", "PA12", "PB13", "PC1", "PC4", "PC5", "PD10", "PD11",
                               "PD12", "PD13", "PF11", "PF12", "PF13", "PF14", "PF15", "PG4", "PG5", "PG6", "PG7",
                               "PG8", "PG9", "PG10", "PG11", "PG13", "PG15"},
                   # M6 (41.10): Nucleo-144 H563ZI (UM3115) — VCP PD8/PD9, SWD, thạch anh; chân morpho dùng cho
                   # Ethernet/USB/UCPD... vẽ trên 3D nhưng không nối được
                   "stm32h5": {"PA1", "PA2", "PA4", "PA7", "PA8", "PA9", "PA10", "PA11", "PA12", "PA13", "PA14",
                               "PB14", "PC1", "PC4", "PC5", "PC14", "PC15", "PD8", "PD9", "PD10", "PF5", "PF6",
                               "PF10", "PF15", "PG5", "PG7", "PG8", "PG11", "PG13", "PG15", "PH0", "PH1"}}
LAYOUT_POWER = {"3V3", "5V", "GND", "VIN", "E5V", "IOREF", "AVDD", "AGND", "U5V", "VBAT", "VDD", "VREFP",
                "VBUS", "VSYS", "3V3_EN", "ADC_VREF", "RUN",   # M4: chân nguồn/điều khiển header Pico
                "NRST", "5V_EXT", "5V_STLK"}                  # M6 (41.10): morpho Nucleo-H563ZI

# G2 (PROJECT_SPEC 24.3): UART và chân TX/RX dùng được (bảng AF của chip, gói 64 chân), chân đầu là mặc định.
# ESP32 gán lại chân bằng Serial2.begin(baud, cfg, rx, tx) / uart_set_pin: đây chỉ là chân mặc định.
UARTS = {
    "f446": {"USART1": {"tx": ["PA9", "PB6"], "rx": ["PA10", "PB7"]},
             "USART2": {"tx": ["PA2"], "rx": ["PA3"]},
             "USART3": {"tx": ["PB10", "PC10"], "rx": ["PC5", "PC11"]},
             "UART4": {"tx": ["PA0", "PC10"], "rx": ["PA1", "PC11"]},
             "UART5": {"tx": ["PC12"], "rx": ["PD2"]},
             "USART6": {"tx": ["PC6", "PA11"], "rx": ["PC7", "PA12"]}},
    "f411": {"USART1": {"tx": ["PA9", "PB6", "PA15"], "rx": ["PA10", "PB7", "PB3"]},
             "USART2": {"tx": ["PA2"], "rx": ["PA3"]},
             "USART6": {"tx": ["PC6", "PA11"], "rx": ["PC7", "PA12"]}},
    "l476": {"USART1": {"tx": ["PA9", "PB6"], "rx": ["PA10", "PB7"]},
             "USART2": {"tx": ["PA2"], "rx": ["PA3"]},
             "USART3": {"tx": ["PB10", "PC4", "PC10"], "rx": ["PB11", "PC5", "PC11"]},
             "UART4": {"tx": ["PA0", "PC10"], "rx": ["PA1", "PC11"]},
             "UART5": {"tx": ["PC12"], "rx": ["PD2"]},
             "LPUART1": {"tx": ["PC1", "PB11"], "rx": ["PC0", "PB10"]}},
    "f103": {"USART1": {"tx": ["PA9", "PB6"], "rx": ["PA10", "PB7"]},
             "USART2": {"tx": ["PA2"], "rx": ["PA3"]},
             "USART3": {"tx": ["PB10"], "rx": ["PB11"]}},
    "esp32": {"UART0": {"tx": ["GPIO1"], "rx": ["GPIO3"]},
              "UART1": {"tx": ["GPIO10"], "rx": ["GPIO9"]},
              "UART2": {"tx": ["GPIO17"], "rx": ["GPIO16"]}},
}


def dump_inline(v):
    return json.dumps(v, ensure_ascii=False, separators=(", ", ": "))


def block(board_id):
    if board_id in ("generic", "stm32f407g_disc1"):   # M1 (36.2): khối F407 Discovery viết tay, không sinh lại
        return None
    if board_id.startswith(("nucleo_g", "nucleo_h")):  # M5/M6: khối G0/G4/H7 sinh một lần (gen_m5/m6_boards), không sinh lại
        return None
    if board_id == "bluepill_f103":
        pins, buses, wiring, layout = f103_pins(), F103_I2C, F103_WIRING, BLUEPILL_LAYOUT
        uarts = UARTS["f103"]
    elif board_id.startswith("nucleo"):
        chip = "f446" if "f446" in board_id else "l476" if "l476" in board_id else "f411"
        pins, buses, wiring = stm32_pins(chip), STM32_I2C[chip], STM32_WIRING
        mcu = {"f446": "STM32F446RE", "f411": "STM32F411RE", "l476": "STM32L476RG"}[chip]
        layout = dict(nucleo_layout("STM32F401RE" if "f401" in board_id else mcu), model="nucleo64")   # M1: F401 = chân F411
        uarts = UARTS[chip]
    else:
        pins, buses, wiring = esp32_pins(), None, ESP32_WIRING
        layout = ESP32_LAYOUT
        uarts = UARTS["esp32"]
    lines = ['      "wiring": ' + dump_inline(wiring) + ",", '      "pins": [']
    lines += ["        " + dump_inline(p) + ("," if i < len(pins) - 1 else "") for i, p in enumerate(pins)]
    lines.append("      ],")
    if buses:
        lines.append('      "i2c_buses": ' + dump_inline(buses) + ",")
    lines.append('      "uarts": ' + dump_inline(uarts) + ",")
    lines.append('      "layout": ' + dump_inline(layout))
    return "\n".join(lines)


def main():
    text = BOARDS.read_bytes().decode("utf-8")
    # Gỡ khối cũ (nếu chạy lại)
    text = re.sub(r',\n      "wiring": .*?\n      \](,\n      "i2c_buses": [^\n]*?)?(,\n      "uarts": [^\n]*?)?(,\n      "layout": [^\n]*)?(?=\n    \})',
                  "", text, flags=re.S)
    data = json.loads(text)
    for b in data["boards"]:
        blk = block(b["id"])
        if not blk:
            continue
        # chèn sau dòng "temp": {...} của board này (dòng cuối của object)
        m = re.search(r'("id": "%s".*?"temp": \{[^\n]*\})(\n    \})' % re.escape(b["id"]), text, flags=re.S)
        text = text[:m.end(1)] + ",\n" + blk + text[m.end(1):]
    json.loads(text)       # còn hợp lệ
    BOARDS.write_bytes(text.encode("utf-8"))
    print("ok")


if __name__ == "__main__":
    main()

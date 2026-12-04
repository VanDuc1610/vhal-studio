"""H2 — cấu hình kiểu CubeMX (PROJECT_SPEC 29): bảng chân, clock, ngoại vi; so cấu hình ↔ code ↔ đo ↔ đấu dây.

Module này do `project.py` nạp và xuất lại: `pin_choices`, `clock_tree`, `config_report`, `config_codegen`,
`config_from_code`, `ioc_to_pinout`, `validate_pinout`. Mọi câu cho người dùng là tiếng Việt.
"""
import json
import re

P = None  # module project, gán bởi project.py khi nạp (tránh import vòng)

FUNCS = ("gpio_out", "gpio_in", "exti", "adc", "pwm", "uart", "i2c", "can", "spi")
FUNC_VI = {"gpio_out": "ngõ ra", "gpio_in": "ngõ vào", "exti": "ngắt ngoài (EXTI)", "adc": "ADC", "pwm": "PWM",
           "uart": "UART", "i2c": "I2C", "can": "CAN", "spi": "SPI", "af": "chức năng thay thế"}
LABEL_RX = re.compile(r"[A-Za-z0-9_]{1,24}")
MHZ = 1_000_000

# --------------------------------------------------------------------------- thông số chip (29.3)
# Giới hạn theo datasheet; PLL: dải M/N/P(R) và dải VCO (MHz).
CHIPS = {
    "f4": {"hsi": 16, "hse": 8, "pll": {"m": (2, 63), "n": (50, 432), "p": (2, 4, 6, 8),
                                       "vco_in": (0.95, 2.1), "vco_out": (100, 432)}},
    "l4": {"hsi": 16, "hse": 8, "msi": 4, "pll": {"m": (1, 8), "n": (8, 86), "p": (2, 4, 6, 8),
                                                 "vco_in": (4, 16), "vco_out": (64, 344)}},
    "f1": {"hsi": 8, "hse": 8, "pll": {"mul": (2, 16)}},
    # M5 (40.2): G0 (RM0444 5.2.3) PLLR 2..8; G4 (RM0440 7.2.4) PLLM 1..16, PLLN 8..127, HSE thạch anh 24 MHz
    "g0": {"hsi": 16, "hse": 8, "pll": {"m": (1, 8), "n": (8, 86), "p": (2, 3, 4, 5, 6, 7, 8),
                                       "vco_in": (2.66, 16), "vco_out": (64, 344)}},
    "g4": {"hsi": 16, "hse": 24, "pll": {"m": (1, 16), "n": (8, 127), "p": (2, 4, 6, 8),
                                        "vco_in": (2.66, 16), "vco_out": (96, 344)}},
    # M6 (41.9): H743 rev V — HSI 64 MHz (HSIDIV 1 trên form), CSI 4 MHz, HSE 8 MHz (MCO ST-LINK);
    # PLL1 DIVM 1..63, DIVN 4..512, DIVP 1 hoặc chẵn 2..128; đầu vào 1..16 MHz, VCO 150..960 MHz
    "h7": {"hsi": 64, "hse": 8, "csi": 4, "pll": {"m": (1, 63), "n": (4, 512), "p": (1,) + tuple(range(2, 129, 2)),
                                                  "vco_in": (1, 16), "vco_out": (150, 960)}},
    # M6 (41.10): H563 — HSI trên form = 32 MHz (64 / HSIDIV 2 như reset), CSI 4 MHz, HSE 8 MHz (MCO ST-LINK);
    # PLL1 M 1..63, N 4..512, P 1..128; đầu vào 1..16 MHz, VCO 150..836 MHz (medium 150-420, wide 192-836)
    "h5": {"hsi": 32, "hse": 8, "csi": 4, "pll": {"m": (1, 63), "n": (4, 512), "p": tuple(range(1, 129)),
                                                  "vco_in": (1, 16), "vco_out": (150, 836)}},
}
G_CHIPS = ("g0", "g4")
# M6 (41.9): ngưỡng theo VOS của H743 rev V: (SYSCLK, HCLK, PCLK) MHz
H7_VOS = {0: (480, 240, 120), 1: (400, 200, 100), 2: (300, 150, 75), 3: (200, 100, 50)}
H7_BUSES = ("apb1", "apb2", "apb3", "apb4")
# M6 (41.10): H563 (DS14258): SYSCLK = HCLK = PCLK tối đa theo VOS
H5_VOS = {0: (250, 250, 250), 1: (200, 200, 200), 2: (150, 150, 150), 3: (100, 100, 100)}
H5_BUSES = ("apb1", "apb2", "apb3")
HX_CHIPS = ("h7", "h5")
HX_VOS = {"h7": H7_VOS, "h5": H5_VOS}
HX_BUSES = {"h7": H7_BUSES, "h5": H5_BUSES}
PLLR_CHIPS = ("l4", "g0", "g4")     # trường clock.p mang PLLR
BOARD_CLOCK = {
    "nucleo_f446re": {"chip": "f4", "mcu": "STM32F446", "reset_mhz": 16, "reset_src": "hsi",
                      "max": {"sysclk": 180, "hclk": 180, "pclk1": 45, "pclk2": 90}},
    "nucleo_f411re": {"chip": "f4", "mcu": "STM32F411", "reset_mhz": 16, "reset_src": "hsi",
                      "max": {"sysclk": 100, "hclk": 100, "pclk1": 50, "pclk2": 100}},
    # M1 (PROJECT_SPEC 36.2): F401 84 MHz (APB1 ≤ 42); F407 168 MHz (APB1 ≤ 42, APB2 ≤ 84), HSE 8 MHz thạch anh X2
    "nucleo_f401re": {"chip": "f4", "mcu": "STM32F401", "reset_mhz": 16, "reset_src": "hsi",
                      "max": {"sysclk": 84, "hclk": 84, "pclk1": 42, "pclk2": 84}},
    "stm32f407g_disc1": {"chip": "f4", "mcu": "STM32F407", "reset_mhz": 16, "reset_src": "hsi",
                         "max": {"sysclk": 168, "hclk": 168, "pclk1": 42, "pclk2": 84}},
    "nucleo_l476rg": {"chip": "l4", "mcu": "STM32L476", "reset_mhz": 4, "reset_src": "msi",
                      "max": {"sysclk": 80, "hclk": 80, "pclk1": 80, "pclk2": 80}},
    "bluepill_f103": {"chip": "f1", "mcu": "STM32F103", "reset_mhz": 8, "reset_src": "hsi",
                      "max": {"sysclk": 72, "hclk": 72, "pclk1": 36, "pclk2": 72}},
    # M5 (40.2): G0 một bus APB (pclk2 = None); G4 > 150 MHz cần boost (clock_boost)
    "nucleo_g071rb": {"chip": "g0", "mcu": "STM32G071", "reset_mhz": 16, "reset_src": "hsi",
                      "max": {"sysclk": 64, "hclk": 64, "pclk1": 64, "pclk2": 64}},
    "nucleo_g431rb": {"chip": "g4", "mcu": "STM32G431", "reset_mhz": 16, "reset_src": "hsi",
                      "max": {"sysclk": 170, "hclk": 170, "pclk1": 170, "pclk2": 170}},
    "nucleo_g474re": {"chip": "g4", "mcu": "STM32G474", "reset_mhz": 16, "reset_src": "hsi",
                      "max": {"sysclk": 170, "hclk": 170, "pclk1": 170, "pclk2": 170}},
    # M6 (41.3): H743 — giới hạn tuyệt đối = VOS0; ngưỡng từng VOS ở H7_VOS
    "nucleo_h743zi2": {"chip": "h7", "mcu": "STM32H743", "reset_mhz": 64, "reset_src": "hsi",
                       "max": {"sysclk": 480, "hclk": 240, "pclk1": 120, "pclk2": 120, "pclk3": 120, "pclk4": 120}},
    # M6 (41.10): H563 — reset HSI 64/2 = 32 MHz, VOS3; giới hạn tuyệt đối = VOS0
    "nucleo_h563zi": {"chip": "h5", "mcu": "STM32H563", "reset_mhz": 32, "reset_src": "hsi",
                      "max": {"sysclk": 250, "hclk": 250, "pclk1": 250, "pclk2": 250, "pclk3": 250}},
    "esp32_arduino": {"chip": "esp32", "mcu": "ESP32", "reset_mhz": 240, "cpu": (80, 160, 240)},
    "esp32_idf": {"chip": "esp32", "mcu": "ESP32", "reset_mhz": 160, "cpu": (80, 160, 240)},
    # M2 (37.2): S3 tối đa 240 MHz, C3 160 MHz (RISC-V)
    "esp32s3_arduino": {"chip": "esp32", "mcu": "ESP32-S3", "reset_mhz": 240, "cpu": (80, 160, 240)},
    "esp32s3_idf": {"chip": "esp32", "mcu": "ESP32-S3", "reset_mhz": 160, "cpu": (80, 160, 240)},
    "esp32c3_arduino": {"chip": "esp32", "mcu": "ESP32-C3", "reset_mhz": 160, "cpu": (80, 160)},
    "esp32c3_idf": {"chip": "esp32", "mcu": "ESP32-C3", "reset_mhz": 160, "cpu": (80, 160)},
    # M3 (38.2): AVR chạy cố định 16 MHz (thạch anh), không đổi được
    "uno_r3": {"chip": "avr", "mcu": "ATmega328P", "reset_mhz": 16, "fixed": True},
    "nano_v3": {"chip": "avr", "mcu": "ATmega328P", "reset_mhz": 16, "fixed": True},
    "mega2560_r3": {"chip": "avr", "mcu": "ATmega2560", "reset_mhz": 16, "fixed": True},
    # M4 (39.2): đổi trong dải bằng set_sys_clock_khz (Pico SDK 125 MHz, arduino-pico 133 MHz; RP2350 150 MHz)
    "pico_sdk": {"chip": "rp2", "mcu": "RP2040", "reset_mhz": 125, "min_mhz": 12, "max_mhz": 133},
    "pico_arduino": {"chip": "rp2", "mcu": "RP2040", "reset_mhz": 133, "min_mhz": 12, "max_mhz": 133},
    "pico2_sdk": {"chip": "rp2", "mcu": "RP2350", "reset_mhz": 150, "min_mhz": 12, "max_mhz": 150},
    "pico2_arduino": {"chip": "rp2", "mcu": "RP2350", "reset_mhz": 150, "min_mhz": 12, "max_mhz": 150},
}
AHB_DIVS = (1, 2, 4, 8, 16, 64, 128, 256, 512)
APB_DIVS = (1, 2, 4, 8, 16)
# ngoại vi nằm trên APB2 (còn lại APB1)
APB2_PERIPH = {
    "f4": {"USART1", "USART6", "TIM1", "TIM8", "TIM9", "TIM10", "TIM11", "ADC1", "ADC2", "ADC3"},
    "l4": {"USART1", "TIM1", "TIM8", "TIM15", "TIM16", "TIM17"},
    "f1": {"USART1", "TIM1", "ADC1", "ADC2"},
    "g0": set(),                                          # M5: một bus APB
    "g4": {"USART1", "TIM1", "TIM8", "TIM15", "TIM16", "TIM17", "TIM20"},
    "h7": {"USART1", "USART6", "TIM1", "TIM8", "TIM15", "TIM16", "TIM17"},     # M6 (41.9)
    "h5": {"USART1", "TIM1", "TIM8", "TIM15", "TIM16", "TIM17"},               # M6 (41.10)
}
ESP32_ADC2 = {"GPIO4": 0, "GPIO0": 1, "GPIO2": 2, "GPIO15": 3, "GPIO13": 4, "GPIO12": 5, "GPIO14": 6,
              "GPIO27": 7, "GPIO25": 8, "GPIO26": 9}
ESP32_ADC1 = {0: "GPIO36", 3: "GPIO39", 4: "GPIO32", 5: "GPIO33", 6: "GPIO34", 7: "GPIO35"}
ESP32_FLASH = range(6, 12)


def _issue(level, code, message, why="", fix="", **kw):
    d = {"level": level, "code": code, "message": message, "why": why, "fix": fix}
    d.update({k: v for k, v in kw.items() if v is not None})
    return d


def _family(profile):
    f = profile.get("family")
    return f if f in ("esp32", "avr", "rp2") else "stm32"


def _pwm_signal(profile, pin=None):
    """Tên tín hiệu PWM kiểu Arduino: LEDC (ESP32) / TIMER (AVR, M3) / PWMn_A|B (RP2, M4)."""
    if profile.get("family") == "rp2" and pin:
        n = int(re.sub(r"\D", "", pin) or 0)
        return f"PWM{(n >> 1) & 7}_{'AB'[n & 1]}"
    return "TIMER" if profile.get("family") == "avr" else "LEDC"


def _bc(board):
    return BOARD_CLOCK.get(board) or {}


def _pins(profile):
    return {p["name"]: p for p in profile.get("pins", [])}


def _pin_key(pin):
    m = re.fullmatch(r"P([A-K])(\d+)", pin)
    if m:
        return (m.group(1), int(m.group(2)))
    m = re.fullmatch(r"GPIO(\d+)", pin)
    return ("", int(m.group(1))) if m else ("~", 0)


def _near(pin, cands, k=3):
    """Chân gần nhất (cùng cổng, số gần) trong `cands` [(pin, signal)]."""
    port, num = _pin_key(pin)
    cands = sorted(cands, key=lambda c: (_pin_key(c[0])[0] != port, abs(_pin_key(c[0])[1] - num), c[0]))
    return cands[:k]


# --------------------------------------------------------------------------- pin_choices (29.3)
def _bus_roles(profile, pin):
    """[(func, signal)] UART/I2C/CAN/SPI mà chân là TX/RX/SDA/SCL/SCK/MISO/MOSI theo bảng board."""
    out = []
    for key, func in (("uarts", "uart"), ("i2cs", "i2c"), ("cans", "can"), ("spis", "spi")):
        for name, roles in (profile.get(key) or {}).items():
            for role, pins in roles.items():
                if pin in (pins or []):
                    out.append((func, f"{name}_{role.upper()}"))
    return out


def _pin_signals(profile, pin):
    """Mọi (func, signal) chân làm được; ESP32 thêm ADC2 và LEDC."""
    info = _pins(profile).get(pin) or {}
    caps, funcs = info.get("caps") or [], info.get("funcs") or []
    sig = []
    if "gpio" in caps:
        if "input_only" not in caps:
            sig.append(("gpio_out", None))
        sig += [("gpio_in", None), ("exti", None)]
    for f in funcs:
        if re.fullmatch(r"ADC\d?_(INP|IN|CH)\d+", f):                # M6: H7 dùng ADC1_INPn
            sig.append(("adc", f))
        elif re.fullmatch(r"TIM\d+_CH\dN?", f) and not f.endswith("N"):
            sig.append(("pwm", f))
    if _family(profile) == "avr":                        # M3: ADC0..15, PWM theo timer
        sig += [("adc", f) for f in funcs if re.fullmatch(r"ADC\d+", f)]
        if "pwm" in caps:
            sig.append(("pwm", "TIMER"))
    if _family(profile) == "rp2":                        # M4: ADC0..2 (GP26..28), PWM mọi chân theo slice
        sig += [("adc", f) for f in funcs if re.fullmatch(r"ADC\d", f)]
        sig += [("pwm", f) for f in funcs if re.fullmatch(r"PWM\d+_[AB]", f)]
    if _family(profile) == "esp32":
        if pin in ESP32_ADC2:
            sig.append(("adc", f"ADC2_CH{ESP32_ADC2[pin]}"))
        if "pwm" in caps and "input_only" not in caps:
            sig.append(("pwm", "LEDC"))
    sig += _bus_roles(profile, pin)
    return sig


def _why_not(profile, pin, func):
    info = _pins(profile).get(pin) or {}
    caps = info.get("caps") or []
    esp = _family(profile) == "esp32"
    allp = list(_pins(profile))
    if func == "gpio_out":
        if "input_only" in caps:
            return "GPIO34–39 chỉ vào (không có mạch xuất)" if esp else f"{pin} chỉ vào"
        return f"{pin} không phải GPIO"
    if func in ("gpio_in", "exti"):
        return f"{pin} không phải GPIO"
    if func == "adc":
        alt = _near(pin, [(p, s) for p in allp for f, s in _pin_signals(profile, p) if f == "adc"], 3)
        return f"{pin} không nối ADC; chân ADC gần nhất: " + ", ".join(f"{p} ({s})" for p, s in alt) if alt \
            else f"{pin} không nối ADC"
    if func == "pwm":
        alt = _near(pin, [(p, s) for p in allp for f, s in _pin_signals(profile, p) if f == "pwm"], 2)
        head = f"{pin} chỉ vào, không xuất PWM" if "input_only" in caps else f"{pin} không nối timer nào"
        return head + ("; chân PWM gần nhất: " + ", ".join(f"{p} ({s})" for p, s in alt) if alt else "")
    name = {"uart": "UART", "i2c": "I2C", "can": "CAN", "spi": "SPI"}[func]
    alt = _near(pin, [(p, s) for p in allp for f, s in _bus_roles(profile, p) if f == func], 2)
    return f"{pin} không phải chân {name} nào" + ("; gần nhất: " + ", ".join(f"{p} ({s})" for p, s in alt)
                                                    if alt else "")


def alt_pins(profile, pin, func, k=3, signal=None):
    """Chân thay thế làm được `func`: [{"pin","signal"}]. Cùng ngoại vi với `signal` (VD TIM3) trước, rồi gần nhất."""
    cands = [(p, s) for p in _pins(profile) if p != pin for f, s in _pin_signals(profile, p) if f == func]
    per = str(signal or "").split("_")[0]
    near = _near(pin, cands, 50)
    if per:
        near = [c for c in near if str(c[1]).split("_")[0] == per] + [c for c in near if str(c[1]).split("_")[0] != per]
    seen, out = set(), []
    for p, s in near:
        if p not in seen:
            seen.add(p)
            out.append({"pin": p, "signal": s})
        if len(out) >= k:
            break
    return out


def _choices_for(profile, pin):
    sig = _pin_signals(profile, pin)
    out = [{"func": f, "signal": s, "ok": True} for f, s in sig]
    have = {f for f, _ in sig}
    for f in FUNCS:
        if f not in have:
            out.append({"func": f, "signal": None, "ok": False, "why": _why_not(profile, pin, f)})
    order = {f: i for i, f in enumerate(FUNCS)}
    out.sort(key=lambda c: (not c["ok"], order[c["func"]]))
    return out


def pin_choices(board):
    """{"board", "mcu", "pins": {pin: [{"func","signal","ok","why"?}]}} cho mọi chân ra header."""
    profile = P.board_profile(board)
    if not profile or board == "generic":
        raise P.ProjectError(f"Board '{board}' không có bảng chân")
    return {"board": board, "mcu": _bc(board).get("mcu"),
            "pins": {p: _choices_for(profile, p) for p in _pins(profile)}}


def _func_ok(profile, pin, func, signal=None):
    for f, s in _pin_signals(profile, pin):
        if f == func and (signal is None or s == signal or func in ("gpio_out", "gpio_in", "exti")):
            return True
    if _family(profile) == "esp32" and func in ("uart", "i2c", "spi"):
        caps = (_pins(profile).get(pin) or {}).get("caps") or []
        return "gpio" in caps and "input_only" not in caps   # ma trận GPIO: định tuyến tới chân bất kỳ
    return False


# --------------------------------------------------------------------------- clock_tree (29.3)
def _num(v, default=None):
    try:
        return int(v)
    except (TypeError, ValueError):
        try:
            return float(v)
        except (TypeError, ValueError):
            return default


def _auto_stm32(board, mhz):
    """Dạng gọn {"sysclk_mhz"} -> clock đầy đủ (PLL từ HSI, chia APB vừa đủ giới hạn)."""
    bc = _bc(board)
    chip, mx = bc["chip"], bc["max"]
    c = CHIPS[chip]
    clk = None
    if chip in HX_CHIPS:
        return _auto_h7(mhz, chip)
    if chip == "f4":
        if mhz == c["hsi"]:
            clk = {"source": "hsi"}
        else:
            for p in c["pll"]["p"]:
                n = mhz * p / 2
                if n == int(n) and 50 <= n <= 432 and 100 <= mhz * p <= 432:
                    clk = {"source": "pll", "pll_src": "hsi", "m": 8, "n": int(n), "p": p}
                    break
    elif chip == "l4":
        if mhz == c["msi"]:
            clk = {"source": "msi"}
        elif mhz == c["hsi"]:
            clk = {"source": "hsi"}
        else:
            for m, vin in ((1, 16), (4, 4)):
                for r in c["pll"]["p"]:
                    n = mhz * r / vin
                    if n == int(n) and 8 <= n <= 86 and 64 <= mhz * r <= 344:
                        clk = {"source": "pll", "pll_src": "hsi", "m": m, "n": int(n), "p": r}
                        break
                if clk:
                    break
    elif chip in G_CHIPS:                                 # M5: HSI16 / M × N / R
        if mhz == c["hsi"]:
            clk = {"source": "hsi"}
        else:
            pl = c["pll"]
            for m in (1, 2, 4):
                vin = c["hsi"] / m
                for r in pl["p"]:
                    n = mhz * r / vin
                    if n == int(n) and pl["n"][0] <= n <= pl["n"][1] and pl["vco_out"][0] <= mhz * r <= pl["vco_out"][1] \
                            and pl["vco_in"][0] <= vin <= pl["vco_in"][1]:
                        clk = {"source": "pll", "pll_src": "hsi", "m": m, "n": int(n), "p": r}
                        break
                if clk:
                    break
        if clk is not None and chip == "g4":
            clk["boost"] = mhz > 150                      # 40.8: dạng gọn tự bật boost khi > 150 MHz
    else:  # f1
        if mhz == c["hsi"]:
            clk = {"source": "hsi"}
        elif mhz % 8 == 0 and 2 <= mhz // 8 <= 16:
            clk = {"source": "pll", "pll_src": "hse", "mul": mhz // 8}
        elif mhz % 4 == 0 and 2 <= mhz // 4 <= 16:
            clk = {"source": "pll", "pll_src": "hsi", "mul": mhz // 4}
    if clk is None:
        return None
    clk["ahb"] = 1
    clk["apb1"] = next((d for d in APB_DIVS if mhz / d <= mx["pclk1"]), 16)
    clk["apb2"] = 1 if chip == "g0" else next((d for d in APB_DIVS if mhz / d <= mx["pclk2"]), 16)
    return clk


def _h7_vos_for(sys_mhz, hclk_mhz=0, pclk_mhz=0, chip="h7"):
    """Mức điện áp thấp nhất đủ chạy (số VOS lớn nhất thỏa ngưỡng); None nếu vượt cả VOS0."""
    for v in (3, 2, 1, 0):
        s, h, pc = HX_VOS[chip][v]
        if sys_mhz <= s + 1e-6 and hclk_mhz <= h + 1e-6 and pclk_mhz <= pc + 1e-6:
            return v
    return None


def _auto_h7(mhz, chip="h7"):
    """41.9: H7/H5 dạng gọn — PLL1 từ HSI (H7 64, H5 32 MHz), VOS thấp nhất đủ chạy, chia AHB/APB vừa ngưỡng VOS."""
    c = CHIPS[chip]
    if mhz == c["hsi"]:
        clk = {"source": "hsi"}
    else:
        clk, pl = None, c["pll"]
        for m in ((4, 8, 32, 16) if chip == "h7" else (8, 4, 2, 16)):
            vin = c["hsi"] / m
            for p in (2, 4, 6, 8, 1):
                n = mhz * p / vin
                if n == int(n) and pl["n"][0] <= n <= pl["n"][1] and pl["vco_out"][0] <= vin * n <= pl["vco_out"][1]:
                    clk = {"source": "pll", "pll_src": "hsi", "m": m, "n": int(n), "p": p, "q": 2}
                    break
            if clk:
                break
        if clk is None:
            return None
    vos = _h7_vos_for(mhz, chip=chip)
    if vos is None:
        vos = 0
    _, hmax, pmax = HX_VOS[chip][vos]
    clk["ahb"] = next((d for d in AHB_DIVS if mhz / d <= hmax), 512)
    hclk = mhz / clk["ahb"]
    for k in HX_BUSES[chip]:
        clk[k] = next((d for d in APB_DIVS if hclk / d <= pmax), 16)
    clk["vos"] = vos
    return clk


def normalize_clock(board, clock):
    """clock (đầy đủ / gọn / None) -> (clock đầy đủ, [lỗi]). None = clock khởi động."""
    bc = _bc(board)
    if not bc:
        raise P.ProjectError(f"Board '{board}' chưa có thông số clock")
    if bc["chip"] == "avr":                              # M3: 16 MHz cố định
        cpu = _num((clock or {}).get("cpu_mhz"), 16) if clock else 16
        errs = [] if cpu == 16 else [_issue("error", "clock_over", f"{bc['mcu']} chạy cố định 16 MHz",
                                            "Board Arduino dùng thạch anh 16 MHz; mô phỏng không đổi clock.",
                                            "Bỏ cấu hình clock.")]
        return {"cpu_mhz": 16}, errs
    if bc["chip"] == "rp2":                              # M4: một tần số sysclk trong dải
        c = clock or {}
        mhz = _num(c.get("sysclk_mhz", c.get("cpu_mhz")), bc["reset_mhz"]) if clock else bc["reset_mhz"]
        if not isinstance(mhz, (int, float)) or mhz <= 0:
            return None, [_issue("error", "clock_over", f"sysclk_mhz '{c.get('sysclk_mhz')}' không hợp lệ",
                                 "Cần một số MHz dương.", f"Nhập số MHz, ví dụ {bc['reset_mhz']}.")]
        return {"sysclk_mhz": mhz}, []
    if bc["chip"] == "esp32":
        cpu = _num((clock or {}).get("cpu_mhz"), bc["reset_mhz"]) if clock else bc["reset_mhz"]
        return {"cpu_mhz": cpu}, []
    if not clock:
        if bc["chip"] == "h7":                           # 41.9: reset H7 = HSI 64 MHz, VOS3
            return {"source": "hsi", "ahb": 1, "apb1": 1, "apb2": 1, "apb3": 1, "apb4": 1, "vos": 3}, []
        if bc["chip"] == "h5":                           # 41.10: reset H5 = HSI 64/2 = 32 MHz, VOS3
            return {"source": "hsi", "hsidiv": 2, "ahb": 1, "apb1": 1, "apb2": 1, "apb3": 1, "vos": 3}, []
        return {"source": bc["reset_src"], "ahb": 1, "apb1": 1, "apb2": 1}, []
    if "sysclk_mhz" in clock and not clock.get("source"):
        mhz = _num(clock.get("sysclk_mhz"))
        if not isinstance(mhz, (int, float)) or mhz <= 0:
            return None, [_issue("error", "clock_over", f"sysclk_mhz '{clock.get('sysclk_mhz')}' không hợp lệ",
                                 "Cần một số MHz dương.", "Nhập số MHz, ví dụ 84.")]
        full = _auto_stm32(board, int(mhz)) if mhz == int(mhz) else None
        if full is None:
            return None, [_issue("error", "clock_over", f"Không tạo được đúng {mhz:g} MHz từ PLL của {bc['mcu']}",
                                 "Hệ số PLL là số nguyên nên chỉ ra được một số tần số.",
                                 "Chọn tần số khác (VD bội của 2 MHz trên F4, bội của 4/8 MHz trên F1).")]
        return full, []
    return dict(clock), []


def clock_tree(board, clock=None):
    """{"sysclk","hclk","pclk1","pclk2","timclk1","timclk2" (Hz),"max":{..Hz},"config":{..},"errors":[issue]}."""
    bc = _bc(board)
    full, errs = normalize_clock(board, clock)
    if bc.get("chip") == "avr":
        hz = 16 * MHZ
        return {"sysclk": hz, "hclk": None, "pclk1": None, "pclk2": None, "timclk1": hz, "timclk2": hz,
                "max": {"sysclk": hz}, "fixed": True, "config": full, "errors": errs}
    if bc.get("chip") == "rp2":                          # M4 (39.2): mode "range"
        mx, mn = bc["max_mhz"] * MHZ, bc["min_mhz"] * MHZ
        base = {"hclk": None, "pclk1": None, "pclk2": None, "timclk1": None, "timclk2": None, "mode": "range",
                "fixed": False, "reset_mhz": bc["reset_mhz"], "min": {"sysclk": mn}, "max": {"sysclk": mx}}
        if full is None:
            return {"sysclk": None, **base, "config": None, "errors": errs}
        hz = int(full["sysclk_mhz"] * MHZ)
        if hz > mx:
            errs.append(_issue("error", "clock_over", f"{bc['mcu']} vượt tối đa {bc['max_mhz']} MHz ({hz // MHZ} MHz)",
                               "Chip vẫn có thể ép xung nhưng ngoài thông số nhà sản xuất (cần tăng điện áp lõi).",
                               f"Đặt ≤ {bc['max_mhz']} MHz."))
        elif hz < mn:
            errs.append(_issue("error", "clock_over", f"{bc['mcu']} không chạy dưới {bc['min_mhz']} MHz",
                               "PLL hệ thống cần tối thiểu bằng thạch anh 12 MHz.", f"Đặt ≥ {bc['min_mhz']} MHz."))
        return {"sysclk": hz, **base, "timclk1": hz, "timclk2": hz, "config": full, "errors": errs}
    if bc.get("chip") == "esp32":
        cpu = full["cpu_mhz"]
        if cpu not in bc["cpu"]:
            ok_mhz = ", ".join(str(x) for x in bc["cpu"])
            errs.append(_issue("error", "clock_over", f"{bc['mcu']} không chạy CPU {cpu} MHz",
                               f"{bc['mcu']} chỉ chạy CPU {ok_mhz} MHz.", f"Chọn {ok_mhz} MHz."))
        hz = int(cpu * MHZ)
        return {"sysclk": hz, "hclk": hz, "pclk1": 80 * MHZ, "pclk2": 80 * MHZ, "timclk1": 80 * MHZ,
                "timclk2": 80 * MHZ, "max": {"sysclk": max(bc["cpu"]) * MHZ}, "config": full, "errors": errs}
    mx = {k: v * MHZ for k, v in bc["max"].items()}
    if full is None:
        return {"sysclk": None, "hclk": None, "pclk1": None, "pclk2": None, "timclk1": None, "timclk2": None,
                "max": mx, "config": None, "errors": errs}
    chip = CHIPS[bc["chip"]]
    src = str(full.get("source") or "pll").lower()

    def osc(name):
        name = str(name or "hsi").lower()
        if name == "hsi" and bc["chip"] == "g0":          # M5: HSISYS = HSI16 / HSIDIV
            div = _num(full.get("hsidiv"), 1)
            return chip["hsi"] / (div if div in (1, 2, 4, 8, 16, 32, 64, 128) else 1)
        if name == "hsi" and bc["chip"] == "h5":          # 41.10: HSI 64 / HSIDIV (mặc định 2 như reset)
            div = _num(full.get("hsidiv"), 2)
            return 64 / (div if div in (1, 2, 4, 8) else 2)
        if name in chip:
            return chip[name]
        errs.append(_issue("error", "clock_over", f"Nguồn clock '{name}' không có trên {bc['mcu']}",
                           "", "Chọn " + "/".join(k.upper() for k in ("hsi", "hse", "msi", "csi") if k in chip)))
        return chip["hsi"]

    if src == "pll":
        pl = chip["pll"]
        if bc["chip"] == "f1":
            mul = _num(full.get("mul", full.get("n")))
            ps = str(full.get("pll_src") or "hsi").lower()
            vin = chip["hsi"] / 2 if ps == "hsi" else chip["hse"] / (2 if full.get("hse_div2") else 1)
            if not isinstance(mul, int) or not pl["mul"][0] <= mul <= pl["mul"][1]:
                errs.append(_issue("error", "clock_over", f"PLLMUL = {full.get('mul')} ngoài dải 2–16",
                                   "STM32F1 nhân PLL từ ×2 đến ×16.", "Chọn hệ số 2–16."))
                mul = max(2, min(16, int(mul or 2)))
            sys_mhz = vin * mul
        else:
            m, n = _num(full.get("m")), _num(full.get("n"))
            p = _num(full.get("p", full.get("r")))
            vin_src = osc(full.get("pll_src"))
            bad = []
            if not isinstance(m, int) or not pl["m"][0] <= m <= pl["m"][1]:
                bad.append(f"M = {full.get('m')} (dải {pl['m'][0]}–{pl['m'][1]})")
            if not isinstance(n, int) or not pl["n"][0] <= n <= pl["n"][1]:
                bad.append(f"N = {full.get('n')} (dải {pl['n'][0]}–{pl['n'][1]})")
            if p not in pl["p"]:
                bad.append(f"{'R' if bc['chip'] in PLLR_CHIPS else 'P'} = {full.get('p', full.get('r'))} "
                           f"(chỉ {'/'.join(map(str, pl['p']))})")
            m = m if isinstance(m, int) and m > 0 else pl["m"][0]
            n = n if isinstance(n, (int, float)) and n > 0 else pl["n"][0]
            p = p if p in pl["p"] else 2
            vin, vco = vin_src / m, vin_src / m * n
            if not pl["vco_in"][0] <= vin <= pl["vco_in"][1]:
                bad.append(f"đầu vào VCO {vin:g} MHz (cần {pl['vco_in'][0]:g}–{pl['vco_in'][1]:g} MHz)")
            if not pl["vco_out"][0] <= vco <= pl["vco_out"][1]:
                bad.append(f"VCO {vco:g} MHz (cần {pl['vco_out'][0]}–{pl['vco_out'][1]} MHz)")
            if bad:
                errs.append(_issue("error", "clock_over", "PLL ngoài dải: " + "; ".join(bad),
                                   "Chip thật không khóa được PLL ngoài dải này (HAL_RCC_OscConfig trả lỗi).",
                                   "Chỉnh M/N/P theo dải, hoặc nhập SYSCLK muốn có để tự chọn."))
            sys_mhz = vco / p
    else:
        sys_mhz = osc(src)
    divs = {}
    is_h7 = bc["chip"] == "h7"
    is_hx = bc["chip"] in HX_CHIPS
    bus_list = (("ahb", AHB_DIVS, "AHB"), ("apb1", APB_DIVS, "APB1"), ("apb2", APB_DIVS, "APB2"))
    if is_hx:
        bus_list += (("apb3", APB_DIVS, "APB3"),)
    if is_h7:
        bus_list += (("apb4", APB_DIVS, "APB4"),)
    for k, allowed, label in bus_list:
        d = _num(full.get(k), 1)
        if d not in allowed:
            errs.append(_issue("error", "clock_over", f"Bộ chia {label} = {full.get(k)} không có",
                               "", f"Chọn {'/'.join(map(str, allowed))}."))
            d = 1
        divs[k] = d
    sysclk = sys_mhz * MHZ
    d1cpre = _num(full.get("d1cpre"), 1) if is_h7 else 1          # H7: D1CPRE (form cố định 1; code có thể đặt)
    hclk = sysclk / (d1cpre if d1cpre in AHB_DIVS else 1) / divs["ahb"]
    pclk1, pclk2 = hclk / divs["apb1"], hclk / divs["apb2"]
    t1 = pclk1 * (1 if divs["apb1"] == 1 else 2)
    t2 = pclk2 * (1 if divs["apb2"] == 1 else 2)
    for key, val, label in (("sysclk", sysclk, "SYSCLK"), ("hclk", hclk, "HCLK"), ("pclk1", pclk1, "PCLK1 (APB1)"),
                            ("pclk2", pclk2, "PCLK2 (APB2)")):
        if key == "pclk2" and bc["chip"] == "g0":
            continue
        if val > mx[key] + 1:
            errs.append(_issue("error", "clock_over",
                               f"{label} {val / MHZ:g} MHz vượt giới hạn {mx[key] // MHZ} MHz của {bc['mcu']}",
                               "Chạy quá tần số cho phép thì chip thật treo, lỗi ngẫu nhiên hoặc flash đọc sai.",
                               f"Giảm {label} xuống ≤ {mx[key] // MHZ} MHz"
                               + (" (tăng bộ chia APB)" if key.startswith("pclk") else "") + "."))
    r = lambda v: int(round(v))
    out = {"sysclk": r(sysclk), "hclk": r(hclk), "pclk1": r(pclk1), "pclk2": r(pclk2), "timclk1": r(t1),
           "timclk2": r(t2), "max": mx, "config": full, "errors": errs}
    if is_hx:                                             # M6 (41.3, 41.9, 41.10)
        _h7_tree(bc, full, out, errs, sysclk, hclk, divs, mx, src)
    if bc["chip"] in G_CHIPS:                             # M5 (40.8)
        out.update(chip=bc["chip"], reset_mhz=bc["reset_mhz"])
        if bc["chip"] == "g0":                            # một bus APB: không có PCLK2 / TIMCLK2
            out.update(pclk2=None, timclk2=None)
            out["max"] = {k: v for k, v in mx.items() if k != "pclk2"}
        elif sysclk > 150 * MHZ + 1 and not full.get("boost"):
            errs.append(_issue("error", "clock_boost",
                               f"SYSCLK {sysclk / MHZ:g} MHz > 150 MHz nhưng chưa bật chế độ boost",
                               "STM32G4 trên 150 MHz phải chạy Range 1 boost (RM0440 6.1.5); thiếu boost thì chip thật "
                               "không bảo đảm chạy ổn định.",
                               "Gọi HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1_BOOST) trước khi "
                               "bật PLL (cấu hình: boost = true), hoặc giảm SYSCLK ≤ 150 MHz."))
    return out


def _h7_tree(bc, full, out, errs, sysclk, hclk, divs, mx, src):
    """Bổ sung clock_tree của H7/H5: PCLK3 (+ PCLK4 ở H7), PLL1Q, VOS (tự chọn hoặc kiểm), clock_vos."""
    chip = bc["chip"]
    vos_t, buses = HX_VOS[chip], HX_BUSES[chip]
    full = dict(full)
    for k in buses[2:]:
        full.setdefault(k, 1)
    pclk3 = hclk / divs["apb3"]
    pclk4 = hclk / divs["apb4"] if chip == "h7" else None
    for key, val, label in (("pclk3", pclk3, "PCLK3 (APB3)"), ("pclk4", pclk4, "PCLK4 (APB4)")):
        if val is not None and val > mx[key] + 1:
            errs.append(_issue("error", "clock_over",
                               f"{label} {val / MHZ:g} MHz vượt giới hạn {mx[key] // MHZ} MHz của {bc['mcu']}",
                               "Chạy quá tần số cho phép thì chip thật treo hoặc ngoại vi sai.",
                               f"Giảm {label} xuống ≤ {mx[key] // MHZ} MHz (tăng bộ chia APB)."))
    q = None
    if src == "pll":
        full.setdefault("q", 2)
        qd = _num(full.get("q"), 2)
        if not isinstance(qd, int) or not 1 <= qd <= 128:
            errs.append(_issue("error", "clock_over", f"DIVQ1 = {full.get('q')} ngoài dải 1–128", "", "Chọn 1–128."))
            qd = 2
        m, n = _num(full.get("m"), 1) or 1, _num(full.get("n"), 4) or 4
        ps = str(full.get("pll_src") or "hsi").lower()
        vin_src = (64 / (_num(full.get("hsidiv"), 2) or 2) if chip == "h5" and ps == "hsi"
                   else CHIPS[chip].get(ps, CHIPS[chip]["hsi"]))
        q = vin_src / m * n / qd * MHZ
    vos = full.get("vos")
    if vos is None:                                       # 41.9: thiếu vos -> mức điện áp thấp nhất đủ chạy
        vos = _h7_vos_for(sysclk / MHZ, hclk / MHZ, chip=chip)
        vos = 0 if vos is None else vos
        full["vos"] = vos
    elif _num(vos) not in vos_t:
        errs.append(_issue("error", "clock_vos", f"VOS = {vos} không hợp lệ",
                           f"{bc['mcu']} có các mức VOS0..VOS3.", "Chọn vos 0–3."))
        vos = None
    if vos is not None:
        vos = _num(vos)
        s, h, pc = vos_t[vos]
        over = []
        if sysclk > s * MHZ + 1:
            over.append(f"SYSCLK {sysclk / MHZ:g} > {s} MHz")
        if hclk > h * MHZ + 1:
            over.append(f"HCLK {hclk / MHZ:g} > {h} MHz")
        if over and _h7_vos_for(sysclk / MHZ, hclk / MHZ, chip=chip) is not None:   # PCLK chỉ so trần tuyệt đối
            need = _h7_vos_for(sysclk / MHZ, hclk / MHZ, chip=chip)
            errs.append(_issue("error", "clock_vos",
                               f"VOS{vos} không đủ cho cấu hình này ({'; '.join(over)})",
                               f"Mỗi mức điện áp lõi (VOS) của {bc['mcu']} có trần tần số riêng; chạy quá trần thì chip "
                               f"thật không bảo đảm ổn định ({'RM0433 6.6.2' if chip == 'h7' else 'RM0481 10.6'}).",
                               f"Đặt VOS{need} (__HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE{need})) "
                               "hoặc giảm tần số."))
    r = lambda v: int(round(v))  # noqa: E731
    t1 = out["pclk1"] * (1 if divs["apb1"] == 1 else 2)
    t2 = out["pclk2"] * (1 if divs["apb2"] == 1 else 2)
    out.update(chip=chip, reset_mhz=bc["reset_mhz"], pclk3=r(pclk3), pclk4=r(pclk4) if pclk4 is not None else None,
               pll1q=r(q) if q else None, timclk1=r(min(t1, hclk)), timclk2=r(min(t2, hclk)),
               buses=list(buses), sources=["hsi", "csi", "hse", "pll"], pll_sources=["hsi", "csi", "hse"],
               vos_limits={str(v): {"sysclk": a * MHZ, "hclk": b * MHZ, "pclk": c * MHZ}
                           for v, (a, b, c) in vos_t.items()},
               config=full)


def periph_clock(board, tree, periph):
    """Tần số clock cấp cho ngoại vi (UART: PCLK; TIM: TIMCLK) — Hz."""
    bc = _bc(board)
    if not tree or tree.get("pclk1") is None:
        return None
    apb2 = periph in APB2_PERIPH.get(bc.get("chip"), set())
    if periph.startswith("TIM"):
        return tree["timclk2" if apb2 else "timclk1"]
    return tree["pclk2" if apb2 else "pclk1"]


def uart_actual_baud(board, tree, port, baud):
    """Baud thật theo BRR (oversampling 16) — None với ESP32 hoặc thiếu số."""
    if _bc(board).get("chip") == "esp32" or not baud:
        return None
    pclk = periph_clock(board, tree, port)
    if not pclk:
        return None
    div = round(pclk / baud)
    if div < 16:
        return pclk / 16
    return pclk / div


# --------------------------------------------------------------------------- .ioc -> pinout (29.2)
_IOC_KNOWN_SKIP = ("Mcu.", "ProjectManager.", "File.", "KeepUserPlacement", "board", "Dma.", "NVIC.", "VP_",
                   "MxCube", "MxDb", "PinOutPanel", "isbadioc", "CAD.", "boardIOC", "GPIO.groupedBy")


def _tail_int(v):
    m = re.search(r"(\d+)\s*$", str(v))
    return int(m.group(1)) if m else None


def ioc_to_pinout(text, board, profile):
    """Đọc .ioc (chỉ đọc) -> (pinout dạng 29.2, ignored [khóa])."""
    kv = {}
    for line in text.splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        kv[k.replace("\\", "").strip()] = v.strip()
    pins, clock, periph, ignored, used = {}, {}, {}, [], set()
    names = _pins(profile)

    def pin_of(key):
        return re.split(r"[-\s]", key.split(".", 1)[0], maxsplit=1)[0]

    for k, v in kv.items():
        if "." not in k:
            continue
        base, attr = k.split(".", 1)
        pn = pin_of(k)
        if attr == "Signal" and re.fullmatch(r"P[A-K]\d{1,2}", pn):
            used.add(k)
            d = pins.setdefault(pn, {})
            if v == "GPIO_Output":
                d["func"] = "gpio_out"
            elif v == "GPIO_Input":
                d["func"] = "gpio_in"
            elif v == "GPIO_Analog":
                d["func"] = "adc"
            elif re.fullmatch(r"GPXTI\d+", v):
                d["func"] = "exti"
                d.setdefault("edge", "rising")
            elif re.fullmatch(r"S_TIM\d+_CH\d", v):
                d.update(func="pwm", signal=v[2:])
            elif re.fullmatch(r"ADC\w?_IN\d+", v):
                num = v.split("_IN")[1]
                sig = next((f for f in (names.get(pn) or {}).get("funcs", []) if re.fullmatch(rf"ADC\d_IN{num}", f)),
                           v.replace("ADCx", "ADC1"))
                d.update(func="adc", signal=sig)
            elif re.fullmatch(r"U?S?ART\d_(TX|RX)", v) or re.fullmatch(r"USART\d_(TX|RX)", v):
                d.update(func="uart", signal=v)
            elif re.fullmatch(r"I2C\d_(SDA|SCL)", v):
                d.update(func="i2c", signal=v)
            elif re.fullmatch(r"CAN\d?_(TX|RX)", v):
                d.update(func="can", signal=v if v[3].isdigit() else "CAN1" + v[3:])
            else:
                pins.pop(pn, None) if not d else None
                ignored.append(k)
        elif attr == "GPIO_Label" and re.fullmatch(r"P[A-K]\d{1,2}", pn):
            used.add(k)
            pins.setdefault(pn, {})["label"] = v
        elif attr == "GPIO_PuPd":
            used.add(k)
            pins.setdefault(pn, {})["pull"] = {"GPIO_PULLUP": "up", "GPIO_PULLDOWN": "down"}.get(v, "none")
        elif attr in ("GPIO_ModeDefaultEXTI", "GPIO_Mode") and "IT_" in v:
            used.add(k)
            pins.setdefault(pn, {})["edge"] = ("both" if "RISING_FALLING" in v else
                                               "falling" if "FALLING" in v else "rising")
        elif attr == "GPIOParameters" or attr == "Locked" or attr == "Mode" and pn.startswith("P"):
            used.add(k)
    # kênh ADC khai trong ADCx.Channel-n -> chân theo funcs của board
    for k, v in kv.items():
        m = re.fullmatch(r"(ADC\d)\.Channel-\d+#ChannelRegularConversion", k)
        if m:
            used.add(k)
            ch = _tail_int(v)
            sig = f"{m.group(1)}_IN{ch}"
            pin = next((p for p, i in names.items() if sig in (i.get("funcs") or [])), None)
            if pin:
                pins.setdefault(pin, {}).update(func="adc", signal=sig)
    # clock
    if "RCC.PLLN" in kv:
        src = kv.get("RCC.SYSCLKSource", "RCC_SYSCLKSOURCE_PLLCLK")
        clock = {"source": "pll" if "PLL" in src else "hse" if "HSE" in src else "msi" if "MSI" in src else "hsi",
                 "pll_src": "hse" if "HSE" in kv.get("RCC.PLLSourceVirtual", kv.get("RCC.PLLSource", "")) else "hsi",
                 "m": _tail_int(kv.get("RCC.PLLM", 8)), "n": _tail_int(kv["RCC.PLLN"]),
                 "p": _tail_int(kv.get("RCC.PLLP", kv.get("RCC.PLLR", 2))),
                 "ahb": _tail_int(kv.get("RCC.AHBCLKDivider", 1)) or 1,
                 "apb1": _tail_int(kv.get("RCC.APB1CLKDivider", 1)) or 1,
                 "apb2": _tail_int(kv.get("RCC.APB2CLKDivider", 1)) or 1}
    elif "RCC.PLLMUL" in kv:
        clock = {"source": "pll", "pll_src": "hse" if "HSE" in kv.get("RCC.PLLSourceVirtual", "") else "hsi",
                 "mul": _tail_int(kv["RCC.PLLMUL"]), "ahb": _tail_int(kv.get("RCC.AHBCLKDivider", 1)) or 1,
                 "apb1": _tail_int(kv.get("RCC.APB1CLKDivider", 1)) or 1,
                 "apb2": _tail_int(kv.get("RCC.APB2CLKDivider", 1)) or 1}
    elif "RCC.SYSCLKFreq_VALUE" in kv:
        clock = {"sysclk_mhz": round(_num(kv["RCC.SYSCLKFreq_VALUE"], 0) / MHZ)}
    used.update(k for k in kv if k.startswith("RCC."))
    # ngoại vi
    for k, v in kv.items():
        m = re.fullmatch(r"((?:US?ART|UART|I2C|TIM|ADC)\d+)\.(\w+)", k)
        if not m:
            continue
        name, attr = m.groups()
        d = periph.setdefault(name, {})
        if attr == "BaudRate":
            d["baud"] = _num(v)
        elif attr == "WordLength":
            d["bits"] = 9 if "9B" in v else 8
        elif attr == "Parity":
            d["parity"] = "even" if "EVEN" in v else "odd" if "ODD" in v else "none"
        elif attr == "StopBits":
            d["stop"] = 2 if "2" in v else 1
        elif attr == "ClockSpeed":
            d["hz"] = _num(v)
        elif attr == "Prescaler":
            d["psc"] = _num(v)
        elif attr == "Period":
            d["arr"] = _num(v)
        elif attr == "Resolution":
            d["bits"] = _tail_int(re.sub(r"B$", "", v))
        else:
            continue
        used.add(k)
    periph = {k: v for k, v in periph.items() if v}
    for k in kv:
        if k not in used and not k.startswith(_IOC_KNOWN_SKIP) and k not in ignored:
            ignored.append(k)
    pins = {p: d for p, d in pins.items() if d.get("func")}
    out = {"version": 1, "board": board, "pins": pins, "periph": periph}
    if clock:
        out["clock"] = clock
    return out, ignored[:60]


# --------------------------------------------------------------------------- pinout.json (29.2)
def validate_pinout(raw, board, profile):
    """(pinout chuẩn hoặc None, [lỗi tiếng Việt])."""
    errs = []
    try:
        d = json.loads(raw) if isinstance(raw, str) else raw
    except ValueError as e:
        return None, [f"pinout.json không phải JSON hợp lệ: {e}"]
    if not isinstance(d, dict):
        return None, ["pinout.json phải là một object"]
    if d.get("version") != 1:
        errs.append(f"pinout.json: version phải là 1 (đang là {d.get('version')!r})")
    if d.get("board") not in (None, board):
        errs.append(f"pinout.json: board '{d.get('board')}' khác board của node ({board})")
    names = _pins(profile)
    pins_in = d.get("pins") or {}
    if not isinstance(pins_in, dict):
        errs.append("pinout.json: pins phải là object {chân: {...}}")
        pins_in = {}
    pins, labels = {}, {}
    for pin, c in pins_in.items():
        if pin not in names:
            errs.append(f"pinout.json: chân {pin} không có trên header của {profile.get('name')}")
            continue
        if not isinstance(c, dict) or c.get("func") not in FUNCS:
            errs.append(f"pinout.json: {pin}.func phải là một trong {', '.join(FUNCS)}")
            continue
        func, sig = c["func"], c.get("signal")
        if func in ("adc", "pwm", "uart", "i2c", "can"):
            if not sig:
                errs.append(f"pinout.json: {pin} ({func}) thiếu signal")
                continue
            # chân không có chức năng này thì đã có issue func_unavailable (kèm chân thay thế); ở đây chỉ báo signal
            # sai khi chân CÓ chức năng nhưng tên tín hiệu không thuộc chân
            if _func_ok(profile, pin, func) and not _func_ok(profile, pin, func, sig):
                errs.append(f"pinout.json: {sig} không phải chức năng của {pin}")
        if c.get("pull", "none") not in ("none", "up", "down"):
            errs.append(f"pinout.json: {pin}.pull phải là none/up/down")
        if func == "exti" and c.get("edge", "rising") not in ("rising", "falling", "both"):
            errs.append(f"pinout.json: {pin}.edge phải là rising/falling/both")
        lab = c.get("label")
        if lab is not None:
            if not isinstance(lab, str) or not LABEL_RX.fullmatch(lab):
                errs.append(f"pinout.json: label của {pin} chỉ gồm A-Z a-z 0-9 _ (tối đa 24 ký tự)")
            elif lab in labels:
                errs.append(f"pinout.json: label '{lab}' trùng ở {labels[lab]} và {pin}")
            else:
                labels[lab] = pin
        pins[pin] = dict(c)
    sig_owner = {}
    for pin, c in pins.items():
        s = c.get("signal")
        if s and s not in ("LEDC",) and c["func"] in ("uart", "i2c", "can"):
            if s in sig_owner:
                errs.append(f"pinout.json: {s} gán cho hai chân {sig_owner[s]} và {pin}")
            sig_owner[s] = pin
    out = {"version": 1, "board": board, "pins": pins, "periph": d.get("periph") or {}}
    if d.get("clock"):
        out["clock"] = d["clock"]
    return out, errs


# --------------------------------------------------------------------------- đọc code tĩnh (29.3)
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/|\"(?:\\.|[^\"\\\n])*\"|'(?:\\.|[^'\\\n])*'", re.S)


def _strip(text):
    """Thay comment bằng khoảng trắng (giữ xuống dòng); chuỗi giữ nguyên."""
    def rep(m):
        s = m.group(0)
        if s.startswith(("\"", "'")):
            return s
        return re.sub(r"[^\n]", " ", s)
    return _COMMENT.sub(rep, text)


def _line(text, pos):
    return text.count("\n", 0, pos) + 1


class _Code:
    """Văn bản code của một node + bảng hằng (#define / const) để giải giá trị một-hai tầng."""

    def __init__(self, files):
        self.texts = {p: _strip(t) for p, t in sorted(P._code_texts(files).items())}
        self.consts = {}
        for path, t in self.texts.items():
            for m in re.finditer(r"^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+([^\n]+?)[ \t]*$", t, re.M):
                self.consts.setdefault(m.group(1), m.group(2).strip())
            for m in re.finditer(r"\b(?:static\s+)?const(?:expr)?\s+(?:unsigned\s+)?(?:int|long|uint8_t|uint16_t|"
                                 r"uint32_t|int8_t|int16_t|int32_t|byte|short|gpio_num_t|pin_size_t|size_t)\s+"
                                 r"(?:const\s+)?([A-Za-z_]\w*)\s*=\s*([^;]+);", t):
                self.consts.setdefault(m.group(1), m.group(2).strip())

    def resolve(self, expr, depth=4):
        """Biểu thức -> chuỗi đã thay hằng (một tầng mỗi lần, tối đa `depth`)."""
        e = str(expr).strip()
        for _ in range(depth):
            e = re.sub(r"^\(\s*(?:uint\d+_t|int|unsigned|long|gpio_num_t)\s*\)\s*", "", e).strip()
            while e.startswith("(") and e.endswith(")") and e.count("(") == 1:
                e = e[1:-1].strip()
            if e in self.consts:
                e = self.consts[e]
                continue
            break
        return e

    def int_of(self, expr):
        """(int | None, why) — None khi giá trị tính lúc chạy."""
        e = self.resolve(expr)
        m = re.fullmatch(r"(0[xX][0-9A-Fa-f]+|\d+)[uUlL]*", e)
        if m:
            return int(m.group(1), 0), None
        try:
            if re.fullmatch(r"[\d\s+\-*/()xXa-fA-FuUlL]+", e):
                v = eval(re.sub(r"(?<=[0-9a-fA-F])[uUlL]+", "", e), {"__builtins__": {}}, {})
                if isinstance(v, (int, float)):
                    return int(v), None
        except Exception:
            pass
        return None, "tính lúc chạy"

    def finditer(self, rx):
        for path, t in self.texts.items():
            for m in rx.finditer(t):
                yield path, t, m


def _code_record(store, pin, func, path, line, **kw):
    rec = {"func": func, "file": path, "line": line}
    rec.update({k: v for k, v in kw.items() if v is not None})
    store.setdefault(pin, []).append(rec)


# ---- HAL
_HAL_ASSIGN = re.compile(r"\b([A-Za-z_]\w*)\s*\.\s*(Pin|Mode|Pull|Alternate)\s*=\s*([^;]+);")
_HAL_INIT = re.compile(r"\bHAL_GPIO_Init\s*\(\s*([^,]+?)\s*,\s*&\s*([A-Za-z_]\w*)\s*\)")
_HAL_INST = re.compile(r"\b([A-Za-z_]\w*)\s*\.\s*Instance\s*=\s*([A-Z0-9_]+)\s*;")
_HAL_FIELD = re.compile(r"\b([A-Za-z_]\w*)\s*\.\s*Init\s*\.\s*(BaudRate|WordLength|Parity|StopBits|ClockSpeed|Timing|"
                        r"Prescaler|Period|Resolution)\s*=\s*([^;]+);")
_HAL_PWMCH = re.compile(r"\bHAL_TIM_PWM_(?:ConfigChannel|Start(?:_IT|_DMA)?)\s*\(\s*&?\s*([A-Za-z_]\w*)\s*,\s*"
                        r"(?:&\s*\w+\s*,\s*)?(TIM_CHANNEL_\d)")
_HAL_RCC = re.compile(r"\b\w+\s*\.\s*(?:PLL\s*\.\s*)?(PLLM|PLLN|PLLP|PLLR|PLLMUL|PLLSource|SYSCLKSource|AHBCLKDivider|"
                      r"APB1CLKDivider|APB2CLKDivider|APB3CLKDivider|APB4CLKDivider|SYSCLKDivider|PLLQ|HSEPredivValue|OscillatorType|MSIClockRange|HSIDiv|HSIState)\s*=\s*([^;]+);")
_HAL_VOS = re.compile(r"\b(?:__HAL_PWR_VOLTAGESCALING_CONFIG|HAL_PWREx_ControlVoltageScaling)\s*\(\s*"
                      r"PWR_REGULATOR_VOLTAGE_SCALE([0-3])\s*\)")
_HAL_BOOST = re.compile(r"\bHAL_PWREx_ControlVoltageScaling\s*\(\s*PWR_REGULATOR_VOLTAGE_SCALE1_BOOST\s*\)")


def _hal_pins(code, pin_expr, port_expr):
    port = code.resolve(port_expr)
    m = re.fullmatch(r"GPIO([A-K])", port)
    if not m:
        return []
    out = []
    for tok in re.split(r"\s*\|\s*", code.resolve(pin_expr)):
        t = code.resolve(tok)
        n = re.fullmatch(r"GPIO_PIN_(\d+)", t)
        if n:
            out.append(f"P{m.group(1)}{n.group(1)}")
    return out


def _from_hal(code, profile, board):
    pins, periph, clock = {}, {}, None
    for path, t, _ in [(p, t, None) for p, t in code.texts.items()]:
        structs = {}
        events = sorted([(m.start(), "a", m) for m in _HAL_ASSIGN.finditer(t)] +
                        [(m.start(), "i", m) for m in _HAL_INIT.finditer(t)], key=lambda e: e[0])
        for pos, kind, m in events:
            if kind == "a":
                st = structs.setdefault(m.group(1), {})
                st[m.group(2)] = (m.group(3).strip(), _line(t, pos))
                continue
            st = structs.get(m.group(2)) or {}
            if "Pin" not in st or "Mode" not in st:
                continue
            mode_v, mode_line = st["Mode"]
            mode = code.resolve(mode_v)
            pull = {"GPIO_PULLUP": "up", "GPIO_PULLDOWN": "down"}.get(code.resolve(st.get("Pull", ("",))[0]), "none")
            alt = code.resolve(st["Alternate"][0]) if "Alternate" in st else None
            for pin in _hal_pins(code, st["Pin"][0], m.group(1)):
                kw = {"pull": pull}
                if mode in ("GPIO_MODE_OUTPUT_PP", "GPIO_MODE_OUTPUT_OD"):
                    func = "gpio_out"
                    kw["od"] = mode.endswith("OD") or None
                elif mode == "GPIO_MODE_INPUT":
                    func = "gpio_in"
                elif mode.startswith(("GPIO_MODE_IT_", "GPIO_MODE_EVT_")):
                    func = "exti"
                    kw["edge"] = "both" if "RISING_FALLING" in mode else "falling" if "FALLING" in mode else "rising"
                elif mode == "GPIO_MODE_ANALOG":
                    func = "adc"
                    kw["signal"] = next((f for f in (_pins(profile).get(pin) or {}).get("funcs", [])
                                         if f.startswith("ADC")), None)
                elif mode.startswith("GPIO_MODE_AF"):
                    func = "af"
                    if alt:
                        am = re.fullmatch(r"GPIO_AF\d+_(\w+)", alt)
                        kw["af"] = am.group(1) if am else None
                    kw["od"] = mode.endswith("OD") or None
                else:
                    continue
                _code_record(pins, pin, func, path, mode_line, **kw)
    # handle -> instance
    inst = {}
    for path, t, m in code.finditer(_HAL_INST):
        inst[m.group(1)] = (m.group(2), path, _line(t, m.start()))
    for h, (name, path, line) in inst.items():
        if re.fullmatch(r"(US?ART|UART|LPUART|I2C|TIM|ADC|CAN)\d*", name):
            periph.setdefault(name, {"file": path, "line": line})
    for path, t, m in code.finditer(_HAL_FIELD):
        h, field, val = m.groups()
        if h not in inst:
            continue
        name = inst[h][0]
        d = periph.setdefault(name, {"file": path, "line": _line(t, m.start())})
        ln = _line(t, m.start())
        v = code.resolve(val)
        if field == "BaudRate":
            d["baud"], why = code.int_of(val)
            d["file"], d["line"] = path, ln
            if why:
                d["why"] = why
        elif field == "WordLength":
            d["bits"] = 9 if "9B" in v else 8
        elif field == "Parity":
            d["parity"] = "even" if "EVEN" in v else "odd" if "ODD" in v else "none"
        elif field == "StopBits":
            d["stop"] = 2 if v.endswith("2") else 1
        elif field == "ClockSpeed":
            d["hz"], why = code.int_of(val)
            d["file"], d["line"] = path, ln
            if why:
                d["why"] = why
        elif field == "Timing":
            d["hz"], d["why"] = None, "I2C Timing: tốc độ tính theo PCLK"
        elif field in ("Prescaler", "Period"):
            d["psc" if field == "Prescaler" else "arr"], why = code.int_of(val)
            d["file"], d["line"] = path, ln
            if why:
                d["why"] = why
        elif field == "Resolution":
            d["bits"] = _tail_int(re.sub(r"B$", "", v))
    for path, t, m in code.finditer(_HAL_PWMCH):
        if m.group(1) in inst:
            name = inst[m.group(1)][0]
            ch = int(m.group(2)[-1])
            chs = periph.setdefault(name, {"file": path, "line": _line(t, m.start())}).setdefault("channels", [])
            if ch not in chs:
                chs.append(ch)
    # af -> func/signal theo ngoại vi
    used = set(periph)
    for pin, recs in pins.items():
        for r in recs:
            if r["func"] != "af":
                continue
            cands = [(f, s) for f, s in _pin_signals(profile, pin) if f in ("pwm", "uart", "i2c", "can")]
            per = r.get("af")
            pick = [c for c in cands if per and c[1].startswith(per + "_")] if per else \
                [c for c in cands if c[1].split("_")[0] in used]
            if pick:
                r["func"], r["signal"] = pick[0]
                if r["func"] == "pwm":
                    r.setdefault("timer", pick[0][1].split("_")[0])
    # RCC
    rcc, first = {}, None
    for path, t, m in code.finditer(_HAL_RCC):
        rcc[m.group(1)] = code.resolve(m.group(2))
        if first is None or m.group(1) in ("PLLN", "PLLMUL", "SYSCLKSource"):
            first = first if (first and m.group(1) not in ("PLLN", "PLLMUL")) else (path, _line(t, m.start()))
    if rcc:
        src = rcc.get("SYSCLKSource", "RCC_SYSCLKSOURCE_PLLCLK")
        clock = {"source": "pll" if "PLL" in src else "hse" if "HSE" in src else "msi" if "MSI" in src
                 else "csi" if "CSI" in src else "hsi",
                 "pll_src": "hse" if "HSE" in rcc.get("PLLSource", "") else "msi" if "MSI" in rcc.get("PLLSource", "")
                 else "csi" if "CSI" in rcc.get("PLLSource", "") else "hsi",
                 "ahb": _tail_int(rcc.get("AHBCLKDivider", "1")) or 1,
                 "apb1": _tail_int(rcc.get("APB1CLKDivider", "1")) or 1,
                 "apb2": _tail_int(rcc.get("APB2CLKDivider", "1")) or 1}
        if "PLLMUL" in rcc:
            clock["mul"] = _tail_int(rcc["PLLMUL"])
            clock["hse_div2"] = "DIV2" in rcc.get("HSEPredivValue", "")
        else:
            for k, key in (("PLLM", "m"), ("PLLN", "n"), ("PLLP", "p"), ("PLLR", "p")):
                if k in rcc and not (k == "PLLR" and _bc(board).get("chip") not in PLLR_CHIPS) \
                        and not (k == "PLLP" and _bc(board).get("chip") in G_CHIPS):
                    clock[key] = _tail_int(rcc[k])
        chip_ = _bc(board).get("chip")
        if chip_ == "g0" and "HSIDiv" in rcc:              # M5: HSISYS = HSI16 / HSIDIV
            clock["hsidiv"] = _tail_int(rcc["HSIDiv"]) or 1
        if chip_ == "g4":                                  # M5 (40.8): boost do code đặt
            clock["boost"] = any(_HAL_BOOST.search(t) for t in code.texts.values())
        if chip_ == "h7":                                  # M6 (41.9): APB3/4, D1CPRE, DIVQ1, VOS do code đặt
            for k, key in (("APB3CLKDivider", "apb3"), ("APB4CLKDivider", "apb4"), ("SYSCLKDivider", "d1cpre"),
                           ("PLLQ", "q")):
                if k in rcc:
                    clock[key] = _tail_int(rcc[k]) or 1
            vm = [m.group(1) for t in code.texts.values() for m in _HAL_VOS.finditer(t)]
            clock["vos"] = int(vm[-1]) if vm else 3            # không gọi -> VOS3 như lúc reset
        if chip_ == "h5":                                  # M6 (41.10): APB3, PLL1Q, HSIDIV, VOS do code đặt
            for k, key in (("APB3CLKDivider", "apb3"), ("PLLQ", "q")):
                if k in rcc:
                    clock[key] = _tail_int(rcc[k]) or 1
            if "HSIDiv" in rcc:
                clock["hsidiv"] = _tail_int(rcc["HSIDiv"]) or 1
            vm = [m.group(1) for t in code.texts.values() for m in _HAL_VOS.finditer(t)]
            clock["vos"] = int(vm[-1]) if vm else 3            # không gọi -> VOS3 như lúc reset
        clock["file"], clock["line"] = first
    return pins, periph, clock, False


# ---- Arduino (ESP32)
_A_PINMODE = re.compile(r"\bpinMode\s*\(\s*([^,()]+?(?:\([^()]*\))?)\s*,\s*(\w+)\s*\)")
_A_ATTACH = re.compile(r"\battachInterrupt\s*\(\s*(?:digitalPinToInterrupt\s*\(\s*([^()]+?)\s*\)|([^,]+?))\s*,"
                       r"\s*[^,]+,\s*(\w+)\s*\)")
_A_AREAD = re.compile(r"\banalogRead(?:MilliVolts)?\s*\(\s*([^()]+?)\s*\)")
_A_AWRITE = re.compile(r"\b(?:analogWrite|tone)\s*\(\s*([^,()]+?)\s*,")
_A_LEDCATT = re.compile(r"\bledcAttach\s*\(\s*([^,]+?)\s*,\s*([^,]+?)\s*,")
_A_LEDCPIN = re.compile(r"\bledcAttachPin\s*\(\s*([^,]+?)\s*,\s*([^)]+?)\s*\)")
_A_LEDCSET = re.compile(r"\bledcSetup\s*\(\s*([^,]+?)\s*,\s*([^,]+?)\s*,")
_A_SERVO = re.compile(r"\b\w+\s*\.\s*attach\s*\(\s*([^,()]+?)\s*[,)]")
_A_SERIAL = re.compile(r"\bSerial(\d?)\s*\.\s*begin\s*\(\s*([^,()]+?)\s*(?:,\s*([^,()]+?)\s*,\s*([^,()]+?)\s*,"
                       r"\s*([^,()]+?)\s*)?\)")
_A_WIRE = re.compile(r"\bWire(1?)\s*\.\s*begin\s*\(\s*([^()]*?)\s*\)")
_A_WCLK = re.compile(r"\bWire(1?)\s*\.\s*setClock\s*\(\s*([^()]+?)\s*\)")
_A_CPU = re.compile(r"\bsetCpuFrequencyMhz\s*\(\s*([^()]+?)\s*\)")
_WIFI = re.compile(r"\bWiFi\s*\.\s*(?:begin|mode|softAP)\s*\(|\besp_now_init\s*\(|\besp_wifi_start\s*\(|"
                   r"\besp_wifi_init\s*\(")


def _pin_of(code, profile, expr):
    """Biểu thức chân -> (tên chân header | None, raw số GPIO | None)."""
    v = code.resolve(expr)
    m = re.fullmatch(r"(?:GPIO_NUM_)?(\d+)", v)
    raw = int(m.group(1)) if m else None
    return P._cp_pin_from_value(profile, v), raw


def _from_arduino(code, profile, board):
    pins, periph, clock, raw_pins = {}, {}, None, []

    def rec(pin_expr, func, path, t, m, **kw):
        pin, raw = _pin_of(code, profile, pin_expr)
        if raw is not None and raw in ESP32_FLASH and _family(profile) == "esp32":
            raw_pins.append((raw, func, path, _line(t, m.start())))
        if pin and func == "pwm" and _family(profile) == "rp2":      # M4: tín hiệu theo slice của chân
            kw["signal"] = _pwm_signal(profile, pin)
        if pin:
            _code_record(pins, pin, func, path, _line(t, m.start()), **kw)

    for path, t, m in code.finditer(_A_PINMODE):
        mode = code.resolve(m.group(2))
        if mode in ("OUTPUT", "OUTPUT_OPEN_DRAIN"):
            rec(m.group(1), "gpio_out", path, t, m, od=mode.endswith("DRAIN") or None)
        elif mode in ("INPUT", "INPUT_PULLUP", "INPUT_PULLDOWN"):
            rec(m.group(1), "gpio_in", path, t, m,
                pull="up" if mode.endswith("PULLUP") else "down" if mode.endswith("PULLDOWN") else "none")
    for path, t, m in code.finditer(_A_ATTACH):
        e = code.resolve(m.group(3))
        rec(m.group(1) or m.group(2), "exti", path, t, m,
            edge="rising" if e == "RISING" else "falling" if e == "FALLING" else "both")
    for path, t, m in code.finditer(_A_AREAD):
        pin, _ = _pin_of(code, profile, m.group(1))
        sig = None
        if pin:
            sig = next((s for f, s in _pin_signals(profile, pin) if f == "adc"), None)
        rec(m.group(1), "adc", path, t, m, signal=sig)
    ch_hz = {}
    for path, t, m in code.finditer(_A_LEDCSET):
        ch_hz[code.resolve(m.group(1))] = code.int_of(m.group(2))[0]
    for path, t, m in code.finditer(_A_LEDCATT):
        rec(m.group(1), "pwm", path, t, m, signal=_pwm_signal(profile), hz=code.int_of(m.group(2))[0])
    for path, t, m in code.finditer(_A_LEDCPIN):
        rec(m.group(1), "pwm", path, t, m, signal=_pwm_signal(profile), hz=ch_hz.get(code.resolve(m.group(2))))
    for path, t, m in code.finditer(_A_AWRITE):
        rec(m.group(1), "pwm", path, t, m, signal=_pwm_signal(profile))
    if re.search(r"#\s*include\s*[<\"](?:ESP32)?Servo\.h", "".join(code.texts.values())):
        for path, t, m in code.finditer(_A_SERVO):
            if _pin_of(code, profile, m.group(1))[0]:
                rec(m.group(1), "pwm", path, t, m, signal=_pwm_signal(profile), hz=50)
    for path, t, m in code.finditer(_A_SERIAL):
        n = int(m.group(1) or 0)
        if _family(profile) == "rp2":                    # M4: Serial = USB (không UART), Serial1/2 = UART0/1
            if n == 0:
                continue
            n -= 1
        port = f"UART{n}"
        baud, why = code.int_of(m.group(2))
        d = {"baud": baud, "file": path, "line": _line(t, m.start())}
        if why:
            d["why"] = why
        if m.group(3):
            fr = code.resolve(m.group(3))
            fm = re.fullmatch(r"SERIAL_(\d)([NEO])(\d)", fr)
            if fm:
                d.update(bits=int(fm.group(1)), parity={"N": "none", "E": "even", "O": "odd"}[fm.group(2)],
                         stop=int(fm.group(3)))
            for role, expr in (("rx", m.group(4)), ("tx", m.group(5))):
                pin, _ = _pin_of(code, profile, expr)
                if pin:
                    d[role] = pin
                    _code_record(pins, pin, "uart", path, d["line"], signal=f"{port}_{role.upper()}")
        periph[port] = d
    for path, t, m in code.finditer(_A_WIRE):
        port = "I2C1" if m.group(1) else "I2C0"
        args = [a.strip() for a in m.group(2).split(",")] if m.group(2).strip() else []
        d = periph.setdefault(port, {"hz": 100000, "file": path, "line": _line(t, m.start())})
        if len(args) == 1:
            d["slave"] = True
            continue
        sda_e, scl_e = (args[0], args[1]) if len(args) >= 2 else ("21", "22") if port == "I2C0" else (None, None)
        if len(args) >= 3:
            d["hz"] = code.int_of(args[2])[0]
        for role, expr in (("sda", sda_e), ("scl", scl_e)):
            if expr is None:
                continue
            pin, _ = _pin_of(code, profile, expr)
            if pin:
                d[role] = pin
                _code_record(pins, pin, "i2c", path, d["line"], signal=f"{port}_{role.upper()}")
    for path, t, m in code.finditer(_A_WCLK):
        port = "I2C1" if m.group(1) else "I2C0"
        hz, why = code.int_of(m.group(2))
        d = periph.setdefault(port, {"file": path})
        d.update(hz=hz, line=_line(t, m.start()), file=path)
        if why:
            d["why"] = why
    for path, t, m in code.finditer(_A_CPU):
        mhz, why = code.int_of(m.group(1))
        clock = {"cpu_mhz": mhz, "file": path, "line": _line(t, m.start())}
        if why:
            clock["why"] = why
    return pins, periph, clock, raw_pins


# ---- ESP-IDF
_I_STRUCT = re.compile(r"\b(gpio_config_t|uart_config_t|i2c_config_t|ledc_timer_config_t|ledc_channel_config_t)\s+"
                       r"([A-Za-z_]\w*)\s*=\s*\{(.*?)\}\s*;", re.S)
_I_FIELD = re.compile(r"\b([A-Za-z_]\w*)\s*\.\s*([a-z_]+(?:\.[a-z_]+)?)\s*=\s*([^;]+);")
_I_GPIOCFG = re.compile(r"\bgpio_config\s*\(\s*&\s*([A-Za-z_]\w*)\s*\)")
_I_SETDIR = re.compile(r"\bgpio_set_direction\s*\(\s*([^,]+?)\s*,\s*(GPIO_MODE_\w+)\s*\)")
_I_PULL = re.compile(r"\bgpio_set_pull_mode\s*\(\s*([^,]+?)\s*,\s*(GPIO_\w+)\s*\)")
_I_UARTCFG = re.compile(r"\buart_param_config\s*\(\s*([^,]+?)\s*,\s*&\s*([A-Za-z_]\w*)\s*\)")
_I_UARTPIN = re.compile(r"\buart_set_pin\s*\(\s*([^,]+?)\s*,\s*([^,]+?)\s*,\s*([^,]+?)\s*,")
_I_I2CCFG = re.compile(r"\bi2c_param_config\s*\(\s*([^,]+?)\s*,\s*&\s*([A-Za-z_]\w*)\s*\)")
_I_ADC1 = re.compile(r"\badc1_config_channel_atten\s*\(\s*ADC1_CHANNEL_(\d)")
_I_ADC2 = re.compile(r"\badc2_(?:config_channel_atten|get_raw)\s*\(\s*ADC2_CHANNEL_(\d)")
_I_ONESHOT = re.compile(r"\badc_oneshot_config_channel\s*\(\s*[^,]+,\s*ADC_CHANNEL_(\d)")


class _IdfFields(dict):
    """{var: {field: (value, path, line)}}; `at(var, path, pos)` lấy bản khai gần nhất TRƯỚC vị trí gọi
    (cùng tên biến khai lại nhiều lần trong các khối `{ … }` khác nhau)."""

    def __init__(self):
        super().__init__()
        self.defs = []     # (path, pos, var, fields)

    def at(self, var, path, pos):
        best = None
        for p, ps, v, f in self.defs:
            if v == var and p == path and ps < pos:
                best = f
        return best if best is not None else self.get(var)


def _idf_fields(code):
    """Bảng trường struct từ khởi tạo `{.a = …}` và gán `var.a = …;` (xem `_IdfFields`)."""
    out = _IdfFields()
    for path, t, m in code.finditer(_I_STRUCT):
        d = {"__type": m.group(1)}
        out[m.group(2)] = d
        out.defs.append((path, m.start(), m.group(2), d))
        body, base = m.group(3), m.start(3)
        for fm in re.finditer(r"\.\s*([a-z_]+)\s*=\s*(\{[^{}]*\}|[^,}]+)", body):
            if fm.group(2).startswith("{"):
                for sm in re.finditer(r"\.\s*([a-z_]+)\s*=\s*([^,}]+)", fm.group(2)):
                    d[f"{fm.group(1)}.{sm.group(1)}"] = (sm.group(2).strip(), path, _line(t, base + fm.start()))
            else:
                d[fm.group(1)] = (fm.group(2).strip(), path, _line(t, base + fm.start()))
    for path, t, m in code.finditer(_I_FIELD):
        if m.group(1) in out or m.group(2) in ("pin_bit_mask", "mode", "intr_type", "pull_up_en", "pull_down_en",
                                               "baud_rate", "sda_io_num", "scl_io_num", "master.clk_speed",
                                               "gpio_num", "freq_hz"):
            d = out.at(m.group(1), path, m.start())
            if d is None:
                d = {}
                out[m.group(1)] = d
                out.defs.append((path, m.start(), m.group(1), d))
            d[m.group(2)] = (m.group(3).strip(), path, _line(t, m.start()))
    return out


def _idf_mask_pins(code, profile, expr):
    out = []
    e = code.resolve(expr)
    for tok in re.split(r"\s*\|\s*", e):
        tok = code.resolve(tok)
        m = re.search(r"<<\s*\(?\s*([A-Za-z_0-9]+)", tok) or re.fullmatch(r"BIT(?:64)?\(\s*(\w+)\s*\)", tok) \
            or re.fullmatch(r"GPIO_SEL_(\d+)", tok)
        if m:
            pin, _ = _pin_of(code, profile, m.group(1))
            if pin:
                out.append(pin)
    return out


def _from_idf(code, profile, board):
    pins, periph, raw_pins = {}, {}, []
    fields = _idf_fields(code)
    for path, t, m in code.finditer(_I_GPIOCFG):
        f = fields.at(m.group(1), path, m.start()) or {}
        if "pin_bit_mask" not in f or "mode" not in f:
            continue
        mode = code.resolve(f["mode"][0])
        intr = code.resolve(f.get("intr_type", ("GPIO_INTR_DISABLE",))[0])
        pull = "up" if code.resolve(f.get("pull_up_en", ("0",))[0]) in ("1", "GPIO_PULLUP_ENABLE") else \
            "down" if code.resolve(f.get("pull_down_en", ("0",))[0]) in ("1", "GPIO_PULLDOWN_ENABLE") else "none"
        line = f["mode"][2]
        for pin in _idf_mask_pins(code, profile, f["pin_bit_mask"][0]):
            if intr not in ("GPIO_INTR_DISABLE", "0"):
                _code_record(pins, pin, "exti", f["mode"][1], line, pull=pull,
                             edge="rising" if "POS" in intr else "falling" if "NEG" in intr else "both")
            elif "OUTPUT" in mode:
                _code_record(pins, pin, "gpio_out", f["mode"][1], line, od=("OD" in mode) or None)
            elif "INPUT" in mode:
                _code_record(pins, pin, "gpio_in", f["mode"][1], line, pull=pull)
    for path, t, m in code.finditer(_I_SETDIR):
        pin, raw = _pin_of(code, profile, m.group(1))
        if raw is not None and raw in ESP32_FLASH:
            raw_pins.append((raw, "gpio", path, _line(t, m.start())))
        if pin:
            _code_record(pins, pin, "gpio_out" if "OUTPUT" in m.group(2) else "gpio_in", path, _line(t, m.start()))
    for path, t, m in code.finditer(_I_UARTCFG):
        pm = re.search(r"(\d)\s*$", code.resolve(m.group(1)))
        port = f"UART{pm.group(1) if pm else 0}"
        f = fields.at(m.group(2), path, m.start()) or {}
        d = {"file": path, "line": _line(t, m.start())}
        if "baud_rate" in f:
            d["baud"], why = code.int_of(f["baud_rate"][0])
            d["file"], d["line"] = f["baud_rate"][1], f["baud_rate"][2]
            if why:
                d["why"] = why
        periph[port] = d
    for path, t, m in code.finditer(_I_UARTPIN):
        pm = re.search(r"(\d)\s*$", code.resolve(m.group(1)))
        port = f"UART{pm.group(1) if pm else 0}"
        d = periph.setdefault(port, {"file": path, "line": _line(t, m.start())})
        for role, expr in (("tx", m.group(2)), ("rx", m.group(3))):
            pin, _ = _pin_of(code, profile, expr)
            if pin:
                d[role] = pin
                _code_record(pins, pin, "uart", path, _line(t, m.start()), signal=f"{port}_{role.upper()}")
    for path, t, m in code.finditer(_I_I2CCFG):
        pm = re.search(r"(\d)\s*$", code.resolve(m.group(1)))
        port = f"I2C{pm.group(1) if pm else 0}"
        f = fields.at(m.group(2), path, m.start()) or {}
        d = {"file": path, "line": _line(t, m.start())}
        if "master.clk_speed" in f:
            d["hz"] = code.int_of(f["master.clk_speed"][0])[0]
        for role in ("sda", "scl"):
            if f"{role}_io_num" in f:
                pin, _ = _pin_of(code, profile, f[f"{role}_io_num"][0])
                if pin:
                    d[role] = pin
                    _code_record(pins, pin, "i2c", path, d["line"], signal=f"{port}_{role.upper()}")
        periph[port] = d
    tim_hz = [code.int_of(f["freq_hz"][0])[0] for f in fields.values()
              if f.get("__type") == "ledc_timer_config_t" and "freq_hz" in f]
    for v, f in fields.items():
        if f.get("__type") == "ledc_channel_config_t" and "gpio_num" in f:
            pin, _ = _pin_of(code, profile, f["gpio_num"][0])
            if pin:
                _code_record(pins, pin, "pwm", f["gpio_num"][1], f["gpio_num"][2], signal=_pwm_signal(profile),
                             hz=tim_hz[0] if len(tim_hz) == 1 else None)
    for rx, unit in ((_I_ADC1, 1), (_I_ONESHOT, 1), (_I_ADC2, 2)):
        for path, t, m in code.finditer(rx):
            ch = int(m.group(1))
            pin = ESP32_ADC1.get(ch) if unit == 1 else next((p for p, c in ESP32_ADC2.items() if c == ch), None)
            if pin and pin in _pins(profile):
                _code_record(pins, pin, "adc", path, _line(t, m.start()), signal=f"ADC{unit}_CH{ch}")
    clock = None
    for path, t, m in code.finditer(re.compile(r"\.\s*max_freq_mhz\s*=\s*(\w+)")):
        clock = {"cpu_mhz": code.int_of(m.group(1))[0], "file": path, "line": _line(t, m.start())}
    return pins, periph, clock, raw_pins


_P_INIT = re.compile(r"\bgpio_init\s*\(\s*([^()]+?)\s*\)")
_P_DIR = re.compile(r"\bgpio_set_dir\s*\(\s*([^,()]+?)\s*,\s*([^()]+?)\s*\)")
_P_PULL = re.compile(r"\bgpio_(pull_up|pull_down)\s*\(\s*([^()]+?)\s*\)")
_P_IRQ = re.compile(r"\bgpio_set_irq_enabled(?:_with_callback)?\s*\(\s*([^,()]+?)\s*,\s*([^,()]+?)\s*,")
_P_ADC = re.compile(r"\badc_gpio_init\s*\(\s*([^()]+?)\s*\)")
_P_FUNC = re.compile(r"\bgpio_set_function\s*\(\s*([^,()]+?)\s*,\s*(GPIO_FUNC_\w+)\s*\)")
_P_UART = re.compile(r"\buart_init\s*\(\s*uart([01])\s*,\s*([^()]+?)\s*\)")
_P_I2C = re.compile(r"\bi2c_init\s*\(\s*i2c([01])\s*,\s*([^()]+?)\s*\)")
_P_CLK = re.compile(r"\bset_sys_clock_khz\s*\(\s*([^,()]+?)\s*,")


def _from_pico(code, profile, board):
    """M4 (39.2): đọc tĩnh code Pico SDK -> pins/periph/clock như _from_idf."""
    pins, periph = {}, {}

    def pin_of(expr):
        return _pin_of(code, profile, expr)[0]

    dirs = {}
    for path, t, m in code.finditer(_P_DIR):
        p = pin_of(m.group(1))
        if p:
            v = code.resolve(m.group(2))
            dirs[p] = (v in ("GPIO_OUT", "true", "1"), path, _line(t, m.start()))
    pulls = {}
    for path, t, m in code.finditer(_P_PULL):
        p = pin_of(m.group(2))
        if p:
            pulls[p] = "up" if m.group(1) == "pull_up" else "down"
    irq = {}
    for path, t, m in code.finditer(_P_IRQ):
        p = pin_of(m.group(1))
        if p:
            ev = code.resolve(m.group(2))
            irq[p] = ("both" if "RISE" in ev and "FALL" in ev else "falling" if "FALL" in ev else "rising",
                      path, _line(t, m.start()))
    for p, (edge, path, line) in irq.items():
        _code_record(pins, p, "exti", path, line, edge=edge, pull=pulls.get(p, "none"))
    for p, (out, path, line) in dirs.items():
        if p in irq:
            continue
        if out:
            _code_record(pins, p, "gpio_out", path, line)
        else:
            _code_record(pins, p, "gpio_in", path, line, pull=pulls.get(p, "none"))
    for path, t, m in code.finditer(_P_ADC):
        p = pin_of(m.group(1))
        if p:
            sig = next((s for f, s in _pin_signals(profile, p) if f == "adc"), None)
            _code_record(pins, p, "adc", path, _line(t, m.start()), signal=sig)
    for path, t, m in code.finditer(_P_FUNC):
        p = pin_of(m.group(1))
        fn = m.group(2)
        if not p:
            continue
        funcs = (_pins(profile).get(p) or {}).get("funcs") or []
        if fn == "GPIO_FUNC_PWM":
            _code_record(pins, p, "pwm", path, _line(t, m.start()), signal=_pwm_signal(profile, p))
        elif fn in ("GPIO_FUNC_UART", "GPIO_FUNC_I2C"):
            kind = "uart" if fn == "GPIO_FUNC_UART" else "i2c"
            sig = next((f for f in funcs if f.startswith("UART" if kind == "uart" else "I2C")), None)
            if sig:
                _code_record(pins, p, kind, path, _line(t, m.start()), signal=sig)
                port, role = sig.split("_", 1)
                periph.setdefault(port, {"file": path, "line": _line(t, m.start())})[role.lower()] = p
    for rx, kind in ((_P_UART, "UART"), (_P_I2C, "I2C")):
        for path, t, m in code.finditer(rx):
            port = f"{kind}{m.group(1)}"
            d = periph.setdefault(port, {})
            d.update(file=path, line=_line(t, m.start()))
            val, why = code.int_of(m.group(2))
            d["baud" if kind == "UART" else "hz"] = val
            if why:
                d["why"] = why
    clock = None
    for path, t, m in code.finditer(_P_CLK):
        khz, _ = code.int_of(m.group(1))
        if khz:
            clock = {"sysclk_mhz": khz / 1000, "file": path, "line": _line(t, m.start())}
    return pins, periph, clock, []


def config_from_code(files, profile, board):
    """Cấu hình do code đặt: {"style","pins":{pin:[rec]},"periph":{name:{…}},"clock":{…}|None,
    "wifi":bool,"flash_pins":[(gpio,func,file,line)]}."""
    code = _Code(files)
    if _family(profile) == "stm32":
        # nhãn chân mặc định trong main.h của board (LD2_Pin, B1_Pin…) khi dự án không tự có main.h định nghĩa
        fam = {"f4": "stm32f4", "l4": "stm32l4", "f1": "stm32f1", "g0": "stm32g0", "g4": "stm32g4",
               "h7": "stm32h7", "h5": "stm32h5"}.get(_bc(board).get("chip"))
        try:
            bt = (P.CRUNTIME / "boards" / fam / "include" / "main.h").read_text(encoding="utf-8", errors="replace")
            for m in re.finditer(r"^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+([^\n]+?)[ \t]*$", _strip(bt), re.M):
                code.consts.setdefault(m.group(1), m.group(2).strip())
        except (OSError, TypeError):
            pass
        style = "hal"
        pins, periph, clock, raw = _from_hal(code, profile, board)
        raw = []
    elif board.endswith("_idf"):
        style = "idf"
        pins, periph, clock, raw = _from_idf(code, profile, board)
    elif profile.get("framework") == "pico_sdk":        # M4
        style = "pico_sdk"
        pins, periph, clock, raw = _from_pico(code, profile, board)
    else:
        style = "arduino"
        pins, periph, clock, raw = _from_arduino(code, profile, board)
    wifi = any(_WIFI.search(t) for t in code.texts.values())
    return {"style": style, "pins": pins, "periph": periph, "clock": clock, "wifi": wifi, "flash_pins": raw}


# --------------------------------------------------------------------------- đo khi chạy -> dạng so sánh
def _measured_pin(g, pwm, profile=None, pin=None):
    """measured.gpio[pin] (+ pwm[pin]) -> {func, pull, edge, signal, hz}. `af` = "AF2" (số AF STM32) được đổi
    thành tín hiệu thật của chân theo bảng AF (TIM3_CH1, USART2_TX…)."""
    out = None
    if g:
        mode = g.get("mode")
        func = {"out": "gpio_out", "out_od": "gpio_out", "in": "gpio_in", "exti": "exti", "analog": "adc"}.get(mode)
        out = {"pull": g.get("pull", "none")}
        if mode == "af":
            af = str(g.get("af") or "")
            m = re.fullmatch(r"AF(\d+)", af)
            if m and profile is not None and pin:
                num = int(m.group(1))
                sig = next((s for f, s in _pin_signals(profile, pin) if s and _af_num(profile, pin, s) == num
                            and f in ("pwm", "uart", "i2c", "can")), None)
                af = sig or af
            func = ("pwm" if af.startswith("TIM") or af == "LEDC" else "uart" if "ART" in af else
                    "i2c" if af.startswith("I2C") else "can" if af.startswith(("CAN", "FDCAN")) else "af")
            out["signal"] = af or None
            if func == "af":
                out.pop("signal", None)
        out["func"] = func
        if mode == "exti":
            out["edge"] = g.get("edge")
        if mode == "out_od":
            out["od"] = True
    if pwm:
        out = out or {}
        out.update(func="pwm", hz=pwm.get("hz"))
        if pwm.get("timer"):
            out["signal"] = f"{pwm['timer']}_CH{pwm.get('ch')}" if pwm.get("ch") else pwm["timer"]
    return out


# --------------------------------------------------------------------------- đấu dây của node
def _wired(profile, info, insts, cfgjson):
    """{pin: [{"slot","part","role","type","need","bus"}]} — chỉ linh kiện thật trên bàn.

    Có scene: các slot có instance. Không scene: slot có trong vhal.json → wiring (hoặc leds/buttons/adc
    mặc định của board ảo khi không có vhal.json)."""
    catalog = {p["type"]: p for p in P.parts()["parts"]}
    by_slot = {it["slot"]: it for it in insts}
    wiring_keys = set(((cfgjson or {}).get("wiring") or {}).keys()) if cfgjson else {"leds", "buttons", "adc"}
    out = {}
    for c in info.get("connections") or []:
        slot, role, pin = c.get("slot"), c.get("role"), c.get("pin")
        if not slot or not pin:
            continue
        top = str(slot).split(".")[0]
        if insts:
            if slot not in by_slot:
                continue
        elif top not in wiring_keys and not (top == "i2c" and str(slot).split(".", 1)[-1] in wiring_keys):
            continue
        it = by_slot.get(slot) or {}
        typ = it.get("type") or P._default_type(slot)
        cat = catalog.get(typ) or {}
        spec = next((x for x in cat.get("pins", []) if x.get("role") == role), {})
        out.setdefault(pin, []).append({"slot": slot, "part": it.get("id") or it.get("name") or slot, "role": role,
                                        "type": typ, "name": cat.get("name") or typ, "need": spec.get("need"),
                                        "bus": bool(spec.get("bus"))})
    return out


# --------------------------------------------------------------------------- config_report (29.3)
def _node_ids(kept):
    try:
        sysj = json.loads(kept["system.json"])
        ids = [n["id"] for n in sysj.get("nodes") or [] if isinstance(n, dict) and n.get("id")]
        return ids or ["main"]
    except (ValueError, KeyError, TypeError):
        return ["main"]


def _pinout_source(nfiles, board, profile):
    """(source, file, pinout|None, errors, issues_info, ignored)."""
    errs, infos, ignored = [], [], []
    ioc = sorted(p for p in nfiles if p.lower().endswith(".ioc"))
    if "pinout.json" in nfiles:
        po, errs = validate_pinout(nfiles["pinout.json"], board, profile)
        if ioc:
            infos.append(_issue("info", "cfg_source", f"{ioc[0]} bị bỏ qua vì đã có pinout.json",
                                "pinout.json do VHAL ghi được ưu tiên hơn .ioc.", ""))
        return "pinout", "pinout.json", po, errs, infos, ignored
    if ioc:
        po, ignored = ioc_to_pinout(nfiles[ioc[0]], board, profile)
        return "ioc", ioc[0], po, errs, infos, ignored
    return "code", None, None, errs, infos, ignored


def _eff_code(recs):
    """Bản ghi code chính của chân (ưu tiên chức năng ngoại vi > exti > out > in)."""
    if not recs:
        return None
    rank = {"pwm": 0, "uart": 0, "i2c": 0, "can": 0, "adc": 1, "exti": 2, "gpio_out": 3, "af": 4, "gpio_in": 5}
    return sorted(recs, key=lambda r: rank.get(r["func"], 9))[0]


def _conflicting(recs):
    """Hai chức năng không đi cùng nhau trên một chân (code)."""
    funcs = {r["func"] for r in recs}
    ok_pairs = [{"gpio_in", "exti"}, {"gpio_in", "adc"}, {"gpio_out", "pwm"}, {"gpio_in", "gpio_out"}]
    funcs.discard("af")
    if len(funcs) <= 1 or any(funcs <= s for s in ok_pairs):
        sigs = {r.get("signal") for r in recs if r["func"] in ("uart", "i2c", "can") and r.get("signal")}
        return len(sigs) > 1
    return True


def _part_desc(w):
    return f"{w['name']} `{w['part']}`"


def _wire_problem(profile, pin, w, func):
    """(level, message, why, fix) nếu chức năng `func` của chân không hợp với vai của linh kiện `w`."""
    if w.get("type") in ("dht", "ds18b20") or not func:
        return None
    caps = (_pins(profile).get(pin) or {}).get("caps") or []
    need, bus = w.get("need"), w.get("bus")
    d = _part_desc(w)
    if bus or w.get("role") in ("sda", "scl"):
        if w.get("role") in ("sda", "scl") and not any(f == "i2c" and s.endswith("_" + w["role"].upper())
                                                       for f, s in _bus_roles(profile, pin)) \
                and _family(profile) != "esp32":
            alt = [a for a in _near(pin, [(p, s) for p in _pins(profile) for f, s in _bus_roles(profile, p)
                                          if f == "i2c" and s.endswith("_" + w["role"].upper())], 2)]
            return ("error", f"{d} nối {pin} nhưng {pin} không phải chân {w['role'].upper()} của I2C nào",
                    "Ngoại vi I2C chỉ ra được ở một số chân cố định.",
                    "Nối vào " + ", ".join(f"{p} ({s})" for p, s in alt) + "." if alt else "")
        return None
    if need == "out" and func in ("gpio_in", "exti", "adc"):
        verb = "sẽ không sáng" if w["type"] == "led" else "sẽ không chạy"
        return ("warning", f"{d} nối {pin} {verb}: {pin} đang là {FUNC_VI[func]}",
                f"{w['name']} cần MCU xuất mức ra chân này.", f"Đặt {pin} là ngõ ra (gpio_out).")
    if need == "pwm":
        if "pwm" not in caps and not any(f == "pwm" for f, _ in _pin_signals(profile, pin)):
            return ("warning", f"{d} cần PWM nhưng {pin} không có PWM",
                    _why_not(profile, pin, "pwm"), "Nối vào chân có PWM.")
        if func in ("gpio_in", "exti", "adc"):
            return ("warning", f"{d} nối {pin} sẽ không chạy: {pin} đang là {FUNC_VI[func]}",
                    f"{w['name']} cần xung PWM.", f"Đặt {pin} là PWM.")
    if need == "in" and func == "gpio_out":
        return ("error", f"{d} nối {pin} đang xuất mức: nhấn/kích sẽ chập chân ra",
                "Chân ngõ ra đẩy mức cố định; linh kiện kéo chân về mức kia gây dòng lớn.",
                f"Đặt {pin} là ngõ vào (gpio_in hoặc exti).")
    if need == "adc":
        if not any(f == "adc" for f, _ in _pin_signals(profile, pin)):
            return ("warning", f"{d} là cảm biến analog nhưng {pin} không phải chân ADC",
                    "analogRead trên chân không phải ADC không đọc được điện áp.",
                    _why_not(profile, pin, "adc").split("; ", 1)[-1].capitalize() + ".")
        if func == "gpio_out":
            return ("warning", f"{d} nối {pin} đang là ngõ ra", "Chân ngõ ra không đọc được điện áp analog.",
                    f"Đặt {pin} là ADC.")
    return None


def _cmp(a, b):
    return a is not None and b is not None and a != b


def _node_report(files, node, measured):
    profile, info, nfiles, insts = P._cp_node(files, node)
    board = info["board"]
    try:
        cfgjson = json.loads(nfiles["vhal.json"]) if "vhal.json" in nfiles else None
    except ValueError:
        cfgjson = None
    source, sfile, po, perrs, issues, ignored = _pinout_source(nfiles, board, profile)
    code = config_from_code(nfiles, profile, board)
    meas = measured if isinstance(measured, dict) else None
    wired = _wired(profile, info, insts, cfgjson)
    names = _pins(profile)
    cfg_pins = (po or {}).get("pins") or {}
    issues = [dict(i, node=node) for i in issues]

    def add(level, codev, message, why="", fix="", pin=None, **kw):
        issues.append(_issue(level, codev, message, why, fix, node=node, pin=pin, **kw))

    # ---- clock
    cfg_tree = clock_tree(board, po["clock"]) if po and po.get("clock") else None
    code_clock = code.get("clock")
    code_tree = None
    if code_clock and all(code_clock.get(k) is not None for k in ("cpu_mhz",) if "cpu_mhz" in code_clock):
        cc = {k: v for k, v in code_clock.items() if k not in ("file", "line", "why")}
        code_tree = clock_tree(board, cc)
    elif not code_clock:
        code_tree = clock_tree(board, None)   # clock khởi động
    mclk = (meas or {}).get("clock") or None
    for tree, frm in ((cfg_tree, "config"), (code_tree, "code")):
        for e in (tree or {}).get("errors") or []:
            extra = {"file": code_clock.get("file"), "line": code_clock.get("line")} if frm == "code" and code_clock \
                else {}
            add(e["level"], e["code"], e["message"], e["why"], e["fix"], **{"from": frm}, **extra)
    eff_tree = code_tree
    if mclk and mclk.get("sysclk"):
        eff_tree = dict(code_tree or {}, **{k: mclk[k] for k in ("sysclk", "hclk", "pclk1", "pclk2") if mclk.get(k)})
        if "pclk1" in mclk and code_tree:
            for k, pk, dv in (("timclk1", "pclk1", "apb1"), ("timclk2", "pclk2", "apb2")):
                cfgc = (code_tree.get("config") or {})
                eff_tree[k] = mclk.get(pk, 0) * (1 if cfgc.get(dv, 1) == 1 else 2) if mclk.get(pk) else None
    if cfg_tree and cfg_tree.get("sysclk"):
        other, frm = (mclk, "measured") if mclk and mclk.get("sysclk") else (code_tree, "code")
        if other and other.get("sysclk") and abs(other["sysclk"] - cfg_tree["sysclk"]) > MHZ / 2:
            add("warning", "cfg_clock",
                f"SYSCLK cấu hình {cfg_tree['sysclk'] / MHZ:g} MHz nhưng {'đo' if frm == 'measured' else 'code'} "
                f"{other['sysclk'] / MHZ:g} MHz",
                "Tốc độ chip khác cấu hình làm baud, PWM và thời gian trễ lệch theo.",
                "Sửa SystemClock_Config/setCpuFrequencyMhz cho khớp, hoặc sửa cấu hình.",
                **{"from": frm}, file=(code_clock or {}).get("file"), line=(code_clock or {}).get("line"))
    clock = {"config": cfg_tree, "code": (dict(code_tree, file=(code_clock or {}).get("file"),
                                               line=(code_clock or {}).get("line"),
                                               source="code" if code_clock else "reset") if code_tree else
                                          {"sysclk": None, "why": (code_clock or {}).get("why", "tính lúc chạy"),
                                           "file": (code_clock or {}).get("file"),
                                           "line": (code_clock or {}).get("line")}),
             "measured": mclk}

    # ---- chân
    allpins = [p for p in names if p in cfg_pins or p in code["pins"] or p in wired
               or p in ((meas or {}).get("gpio") or {}) or p in ((meas or {}).get("pwm") or {})]
    pins_out = []
    for pin in allpins:
        cfg = cfg_pins.get(pin)
        recs = code["pins"].get(pin) or []
        cr = _eff_code(recs)
        mp = _measured_pin(((meas or {}).get("gpio") or {}).get(pin), ((meas or {}).get("pwm") or {}).get(pin),
                           profile, pin)
        eff, frm = (mp, "measured") if mp and mp.get("func") else (cr, "code")
        label = (cfg or {}).get("label")
        n_before = len(issues)
        # chức năng không có trên chân
        if cfg and not _func_ok(profile, pin, cfg["func"], cfg.get("signal")):
            add("error", "func_unavailable", f"{pin}: cấu hình đặt {FUNC_VI[cfg['func']]} nhưng chân không có",
                _why_not(profile, pin, cfg["func"]), "Chọn chân thay thế.", pin=pin,
                alt=alt_pins(profile, pin, cfg["func"], signal=cfg.get("signal")), **{"from": "config"})
        for r in recs:
            if r["func"] in FUNCS and not _func_ok(profile, pin, r["func"], r.get("signal") if r["func"] == "pwm"
                                                   and r.get("signal") != "LEDC" else None):
                add("error", "func_unavailable",
                    f"{pin}: code dùng {FUNC_VI[r['func']]} ({r['file']}:{r['line']}) nhưng chân không có",
                    _why_not(profile, pin, r["func"]), "Đổi sang chân thay thế trong code.", pin=pin,
                    alt=alt_pins(profile, pin, r["func"]), file=r["file"], line=r["line"], **{"from": "code"})
                break
        if len(recs) > 1 and _conflicting(recs):
            a, b = recs[0], next(r for r in recs[1:] if r["func"] != recs[0]["func"] or
                                 r.get("signal") != recs[0].get("signal"))
            add("error", "pin_conflict",
                f"{pin} vừa là {a.get('signal') or FUNC_VI.get(a['func'], a['func'])} ({a['file']}:{a['line']}) "
                f"vừa là {b.get('signal') or FUNC_VI.get(b['func'], b['func'])} ({b['file']}:{b['line']})",
                "Một chân chỉ làm một chức năng tại một lúc; lần khởi tạo sau đè lần trước.",
                "Dời một chức năng sang chân khác.", pin=pin, file=b["file"], line=b["line"], **{"from": "code"})
        if cfg and eff and eff.get("func") and eff["func"] != "af":
            same = eff["func"] == cfg["func"] and (cfg["func"] not in ("pwm", "uart", "i2c", "can")
                                                    or not eff.get("signal") or eff.get("signal") == "LEDC"
                                                    or eff["signal"] == cfg.get("signal")
                                                    or str(eff["signal"]).split("_")[0] == str(cfg.get("signal"))
                                                    .split("_")[0] and cfg["func"] == "pwm")
            if not same:
                add("warning", "cfg_code_mode",
                    f"{pin}{' (' + label + ')' if label else ''}: cấu hình là {FUNC_VI[cfg['func']]}"
                    f"{' ' + cfg['signal'] if cfg.get('signal') else ''}, {'đo khi chạy' if frm == 'measured' else 'code'}"
                    f" là {FUNC_VI.get(eff['func'], eff['func'])}{' ' + eff['signal'] if eff.get('signal') and eff.get('signal') != 'LEDC' else ''}",
                    "Code khởi tạo chân khác với bảng cấu hình.",
                    "Sửa code cho khớp bảng, hoặc sửa bảng.", pin=pin, file=(cr or {}).get("file"),
                    line=(cr or {}).get("line"), **{"from": frm})
        if cfg and not recs and not mp and source != "code":
            add("warning", "cfg_not_init",
                f"{pin}{' (' + label + ')' if label else ''}: cấu hình là {FUNC_VI[cfg['func']]} nhưng code không khởi tạo",
                "Thiếu HAL_GPIO_Init / MX_…_Init (hoặc pinMode) cho chân này; chip để chân ở trạng thái khởi động.",
                "Sinh code từ cấu hình, hoặc thêm phần khởi tạo.", pin=pin)
        if po and not cfg and (recs or mp):
            add("info", "code_extra", f"{pin}: code dùng làm {FUNC_VI.get((eff or {}).get('func'), 'chân')} "
                                      f"nhưng không có trong cấu hình",
                "Bảng cấu hình chưa ghi chân này.", "Thêm chân vào bảng cấu hình nếu cố ý dùng.", pin=pin,
                file=(cr or {}).get("file"), line=(cr or {}).get("line"))
        # đấu dây
        for w in wired.get(pin) or []:
            for f, src in (((eff or {}).get("func"), frm), ((cfg or {}).get("func"), "config")):
                pr = _wire_problem(profile, pin, w, f)
                if pr:
                    add(pr[0], "wired_mode", pr[1], pr[2], pr[3], pin=pin, slot=w["slot"],
                        file=(cr or {}).get("file") if src == "code" else None,
                        line=(cr or {}).get("line") if src == "code" else None, **{"from": src})
                    break
        # ESP32 ADC2 + Wi-Fi
        if _family(profile) == "esp32" and code["wifi"] and pin in ESP32_ADC2 and \
                any(r["func"] == "adc" for r in recs):
            r = next(r for r in recs if r["func"] == "adc")
            add("warning", "esp32_adc2_wifi",
                f"analogRead {pin} (ADC2_CH{ESP32_ADC2[pin]}) trong khi node dùng Wi-Fi",
                "ESP32 dùng ADC2 cho Wi-Fi; khi Wi-Fi bật, đọc ADC2 trả lỗi hoặc giá trị rác.",
                "Dùng chân ADC1: " + ", ".join(sorted(ESP32_ADC1.values(), key=_pin_key)) + ".", pin=pin,
                file=r["file"], line=r["line"], alt=[a for a in alt_pins(profile, pin, "adc", 6)
                                                     if a["signal"].startswith("ADC1")][:3], **{"from": "code"})
        mine = issues[n_before:]
        state = ("conflict" if any(i["level"] == "error" and i["code"] in ("pin_conflict", "func_unavailable")
                                   for i in mine) else
                 "mismatch" if any(i["level"] in ("error", "warning") for i in mine) else
                 "ok" if (cfg or recs or mp) else "unused")
        code_out = None
        if cr:
            code_out = {k: v for k, v in cr.items()}
            if len(recs) > 1:
                code_out["also"] = [{"func": r["func"], "signal": r.get("signal"), "file": r["file"],
                                     "line": r["line"]} for r in recs if r is not cr]
        pins_out.append({"pin": pin, "label": label or (names[pin].get("label") if False else None),
                         "cfg": cfg, "code": code_out, "measured": mp,
                         "wired": [{"slot": w["slot"], "part": w["part"], "role": w["role"], "type": w["type"]}
                                   for w in wired.get(pin) or []], "state": state})
    for gpio, func, path, line in code.get("flash_pins") or []:
        add("error", "esp32_flash_pin", f"Code dùng GPIO{gpio} ({path}:{line}) — chân này nối flash SPI",
            "GPIO6–11 nối chip flash bên trong module; dùng chúng làm ESP32 treo hoặc khởi động lại liên tục.",
            "Chọn chân khác (VD GPIO4, GPIO5, GPIO16–33).", file=path, line=line, **{"from": "code"})

    # ---- ngoại vi
    periph_out = []
    cfg_per = (po or {}).get("periph") or {}
    mu = (meas or {}).get("uart") or {}
    mi = (meas or {}).get("i2c") or {}
    names_p = sorted(set(cfg_per) | set(code["periph"]) | set(mu) | set(mi),
                     key=lambda n: (re.sub(r"\d+$", "", n), int(re.search(r"(\d+)$", n).group(1))
                                    if re.search(r"\d+$", n) else 0))
    for name in names_p:
        c, k = cfg_per.get(name), code["periph"].get(name)
        kind = ("uart" if re.match(r"(US?ART|UART|LPUART)", name) else "i2c" if name.startswith("I2C") else
                "tim" if name.startswith("TIM") else "adc" if name.startswith("ADC") else "can")
        m = mu.get(name) if kind == "uart" else mi.get(name) if kind == "i2c" else None
        n_before = len(issues)
        loc = {"file": (k or {}).get("file"), "line": (k or {}).get("line")}
        if kind == "uart":
            cb, kb, mb = (c or {}).get("baud"), (k or {}).get("baud"), (m or {}).get("baud")
            other, frm = (mb, "measured") if mb else (kb, "code")
            if _cmp(cb, other):
                add("warning", "cfg_baud", f"{name}: cấu hình {cb} baud nhưng {'đo' if frm == 'measured' else 'code'} "
                                           f"{other} baud", "Hai đầu UART khác baud sẽ ra ký tự rác.",
                    f"Đặt BaudRate = {cb} trong code, hoặc sửa cấu hình.", **loc, **{"from": frm})
            seen_msg = set()
            for baud, tree, frm2, where in ((cb, cfg_tree or eff_tree, "config", {}), (other, eff_tree, frm, loc)):
                act = uart_actual_baud(board, tree, name, baud)
                if act and baud and abs(act - baud) / baud > 0.02:
                    pclk = periph_clock(board, tree, name) or 0
                    msg = (f"{name} {baud} baud với PCLK {pclk / MHZ:g} MHz ra thực tế {act:.0f} baud "
                           f"(sai {abs(act - baud) / baud * 100:.1f} %)")
                    if msg in seen_msg:
                        continue
                    seen_msg.add(msg)
                    add("warning", "baud_error", msg,
                        "Sai số baud trên 2 % thì ngoài đời dễ lỗi khung (framing error).",
                        "Tăng PCLK (clock cao hơn) hoặc chọn baud thấp hơn.", actual=round(act), **where,
                        **{"from": frm2})
        elif kind == "i2c":
            ch, kh, mh = (c or {}).get("hz"), (k or {}).get("hz"), (m or {}).get("hz")
            other, frm = (mh, "measured") if mh else (kh, "code")
            if _cmp(ch, other):
                add("warning", "cfg_i2c_hz", f"{name}: cấu hình {ch} Hz nhưng {'đo' if frm == 'measured' else 'code'} "
                                             f"{other} Hz", "", "Sửa ClockSpeed/setClock cho khớp.", **loc,
                    **{"from": frm})
        elif kind == "tim":
            tclk = periph_clock(board, eff_tree or cfg_tree, name)

            def hz_of(d):
                if d and d.get("psc") is not None and d.get("arr") is not None and tclk:
                    return tclk / ((d["psc"] + 1) * (d["arr"] + 1))
                return None
            chz, khz = hz_of(c), hz_of(k)
            mhz_ = next((v.get("hz") for v in ((meas or {}).get("pwm") or {}).values()
                         if v.get("timer") == name and v.get("hz")), None)
            other, frm = (mhz_, "measured") if mhz_ else (khz, "code")
            if chz and other and abs(chz - other) / chz > 0.01:
                add("warning", "cfg_pwm_hz", f"{name}: PWM cấu hình {chz:g} Hz nhưng "
                                             f"{'đo' if frm == 'measured' else 'code'} {other:g} Hz",
                    "Prescaler/Period trong code khác bảng cấu hình.", "Sửa Prescaler/Period cho khớp.", **loc,
                    **{"from": frm})
            if c is not None:
                c = dict(c, hz=round(chz, 3) if chz else None)
            if k is not None:
                k = dict(k, hz=round(khz, 3) if khz else None)
        mine = issues[n_before:]
        periph_out.append({"name": name, "kind": kind, "cfg": c, "code": k, "measured": m,
                           "state": "mismatch" if mine else "ok"})

    for i in issues:
        if i.get("pin") is None:
            i.pop("pin", None)
    return {"id": node, "board": board, "source": source, "file": sfile, "style": code["style"],
            "pins": pins_out, "clock": clock, "periph": periph_out, "issues": issues,
            "errors": [{"node": node, "file": sfile, "message": e} for e in perrs], "ignored": ignored,
            "wifi": code["wifi"], "has_measured": bool(meas)}


def config_report(files, measured=None):
    """Báo cáo cấu hình (29.3) cho mọi node; `measured` = {node: {...}} bridge gom ở Mô phỏng nhanh."""
    kept, _, _ = P.normalize(files)
    nodes, errors, issues = [], [], []
    for nid in _node_ids(kept):
        try:
            r = _node_report(files, nid, (measured or {}).get(nid))
        except P.ProjectError as e:
            errors.append({"node": nid, "file": None, "message": str(e)})
            continue
        nodes.append(r)
        errors += r.pop("errors")
        issues += r["issues"]
    summary = {lv: sum(1 for i in issues if i["level"] == lv) for lv in ("error", "warning", "info")}
    return {"nodes": nodes, "errors": errors, "issues": issues, "summary": summary}


# =========================================================================== config_codegen (29.3)
_AF_F4 = {"TIM1": 1, "TIM2": 1, "TIM3": 2, "TIM4": 2, "TIM5": 2, "TIM8": 3, "TIM9": 3, "TIM10": 3, "TIM11": 3,
          "TIM12": 9, "TIM13": 9, "TIM14": 9, "TIM15": 14, "TIM16": 14, "TIM17": 14,
          "USART1": 7, "USART2": 7, "USART3": 7, "UART4": 8, "UART5": 8, "USART6": 8,
          "I2C1": 4, "I2C2": 4, "I2C3": 4, "CAN1": 9, "CAN2": 9}
# M5 (40.2): AF của STM32G0 / G4 theo ngoại vi (TIM lấy theo chân từ boards/gen_pins.py G0_TIM / G4_TIM)
_AF_G0 = {"USART1": 1, "USART2": 1, "USART3": 4, "USART4": 4, "LPUART1": 6, "I2C1": 6, "I2C2": 6}
_AF_G4 = {"USART1": 7, "USART2": 7, "USART3": 7, "UART4": 5, "UART5": 5, "LPUART1": 12, "I2C1": 4, "I2C2": 4,
          "I2C3": 8, "FDCAN1": 9, "FDCAN2": 9, "FDCAN3": 11}
# M6: H743 — F4 + TIM12 AF2, TIM15 AF4, TIM16/17 AF1, LPUART1 AF8 (PB6/PB7), FDCAN AF9
_AF_H7 = dict(_AF_F4, TIM12=2, TIM15=4, TIM16=1, TIM17=1, LPUART1=8, FDCAN1=9, FDCAN2=9, USART6=7)
_G_TIM = {}


def _g_tim(fam):
    """{(chân, "TIMn"): AF} của G0/G4 từ boards/gen_pins.py."""
    if fam not in _G_TIM:
        import importlib.util
        spec = importlib.util.spec_from_file_location("_vhal_gen_pins", P.CRUNTIME / "boards" / "gen_pins.py")
        gp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(gp)
        tab = gp.G0_TIM if fam == "stm32g0" else gp.G4_TIM
        _G_TIM[fam] = {(pin, f"TIM{t}"): af for (pin, t, c, af) in tab}
    return _G_TIM[fam]


def _af_num(profile, pin, signal):
    """Số AF của `signal` (VD TIM2_CH1, USART2_TX) trên `pin` theo họ chip; None nếu không biết."""
    per = str(signal or "").split("_")[0]
    fam = profile.get("family")
    if fam in ("stm32g0", "stm32g4"):
        if per.startswith("TIM"):
            return _g_tim(fam).get((pin, per))
        tab = _AF_G0 if fam == "stm32g0" else _AF_G4
        if fam == "stm32g4" and per == "LPUART1" and pin not in ("PA2", "PA3"):
            return 8
        return tab.get(per)
    if fam in ("stm32h7", "stm32h5"):                 # 41.10: H5 dùng bảng AF như H7 (cùng họ AF của ST)
        return _AF_H7.get(per)
    return _AF_F4.get(per)


_USER_SEC = re.compile(r"/\*\s*USER CODE BEGIN ([^*]+?)\s*\*/(.*?)/\*\s*USER CODE END \1\s*\*/", re.S)
_VHAL_BLOCK = re.compile(r"[ \t]*// VHAL CONFIG BEGIN.*?// VHAL CONFIG END[^\n]*\n?", re.S)


def _exti_irq(n, chip=None):
    if chip == "h5":                                       # 41.10: mỗi đường EXTI một IRQ
        return f"EXTI{n}_IRQn"
    if chip == "g0":                                       # M5: EXTI0_1 / EXTI2_3 / EXTI4_15
        return "EXTI0_1_IRQn" if n <= 1 else "EXTI2_3_IRQn" if n <= 3 else "EXTI4_15_IRQn"
    return f"EXTI{n}_IRQn" if n <= 4 else ("EXTI9_5_IRQn" if n <= 9 else "EXTI15_10_IRQn")


def _sec(name, default="", indent=""):
    lines = [f"/* USER CODE BEGIN {name} */"] + ([default] if default else []) + [f"/* USER CODE END {name} */"]
    return "\n".join(indent + ln if ln else ln for ln in "\n".join(lines).split("\n"))


def _merge_user(new, old):
    """Giữ nội dung trong USER CODE BEGIN/END của file cũ (29.3, 29.5)."""
    if not old:
        return new
    keep = {m.group(1).strip(): m.group(2) for m in _USER_SEC.finditer(old)}
    return _USER_SEC.sub(lambda m: f"/* USER CODE BEGIN {m.group(1)} */{keep.get(m.group(1).strip(), m.group(2))}"
                                   f"/* USER CODE END {m.group(1)} */", new)


def _latency(board, mhz):
    chip = _bc(board)["chip"]
    steps = {"f4": (30, 60, 90, 120, 150, 180), "l4": (16, 32, 48, 64, 80), "f1": (24, 48, 72),
             "g0": (24, 48, 64), "g4": (34, 68, 102, 136, 170),
             "h7": (70, 140, 185, 225, 240), "h5": (42, 84, 126, 168, 210, 250)}[chip]          # H7: theo HCLK (AXI) ở VOS0/1
    if board == "nucleo_f411re":
        steps = (30, 64, 90, 100)
    return next((i for i, s in enumerate(steps) if mhz <= s), len(steps) - 1)


def _pin_parts(pin):
    m = re.fullmatch(r"P([A-K])(\d+)", pin)
    return m.group(1), int(m.group(2))


def _hal_sym(pin, labels):
    """(Pin expr, Port expr) dùng label nếu có."""
    port, n = _pin_parts(pin)
    lab = labels.get(pin)
    return (f"{lab}_Pin", f"{lab}_GPIO_Port") if lab else (f"GPIO_PIN_{n}", f"GPIO{port}")


def _board_labels(board):
    """Nhãn mặc định trong main.h của board ({pin: label}) + các dòng `#define X_IRQn Y`."""
    fam = {"f4": "stm32f4", "l4": "stm32l4", "f1": "stm32f1", "g0": "stm32g0", "g4": "stm32g4",
           "h7": "stm32h7", "h5": "stm32h5"}[_bc(board)["chip"]]
    try:
        text = (P.CRUNTIME / "boards" / fam / "include" / "main.h").read_text(encoding="utf-8", errors="replace")
    except OSError:
        return {}, []
    pins = dict(re.findall(r"#define\s+(\w+)_Pin\s+GPIO_PIN_(\d+)", text))
    ports = dict(re.findall(r"#define\s+(\w+)_GPIO_Port\s+GPIO([A-K])", text))
    return ({f"P{ports[l]}{n}": l for l, n in pins.items() if l in ports},
            re.findall(r"^#define\s+(\w+_IRQn)\s+(\w+)\s*$", text, re.M))


def _tim_psc_arr(tclk, d):
    if d.get("psc") is not None and d.get("arr") is not None:
        return int(d["psc"]), int(d["arr"])
    hz = d.get("hz") or 1000
    return max(0, round(tclk / (hz * 1000)) - 1), 999


def _dir_of(p):
    return p.rsplit("/", 1)[0] + "/" if "/" in p else ""


def _ifblock(var, i, per, body):
    return [f"  {'else ' if i else ''}if ({var}->Instance == {per})", "  {"] + body + ["  }"]


def _gen_h7_clock(full, tree):
    """M6 (41.3): SystemClock_Config cho STM32H743 (LDO, VOS, PLL1, D1CPRE/HPRE/D1PPRE/D2PPRE1/2/D3PPRE)."""
    src = full.get("source", "pll")
    osc = {"hsi": "HSI", "hse": "HSE", "csi": "CSI"}[full.get("pll_src", "hsi") if src == "pll" else src]
    vos = int(full.get("vos", 3))
    L = ["void SystemClock_Config(void)", "{", "  RCC_OscInitTypeDef RCC_OscInitStruct = {0};",
         "  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};", "",
         "  HAL_PWREx_ConfigSupply(PWR_LDO_SUPPLY);",
         f"  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE{vos});",
         "  while(!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}", "",
         f"  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_{osc};"]
    if osc == "HSI":
        L += ["  RCC_OscInitStruct.HSIState = RCC_HSI_DIV1;",
              "  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;"]
    elif osc == "HSE":
        L.append("  RCC_OscInitStruct.HSEState = RCC_HSE_BYPASS;")
    else:
        L += ["  RCC_OscInitStruct.CSIState = RCC_CSI_ON;",
              "  RCC_OscInitStruct.CSICalibrationValue = RCC_CSICALIBRATION_DEFAULT;"]
    if src == "pll":
        vin = CHIPS["h7"][str(full.get("pll_src") or "hsi").lower()] / int(full["m"])
        rge = 0 if vin < 2 else 1 if vin < 4 else 2 if vin < 8 else 3
        vco = vin * int(full["n"])
        L += ["  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;",
              f"  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_{osc};",
              f"  RCC_OscInitStruct.PLL.PLLM = {full['m']};", f"  RCC_OscInitStruct.PLL.PLLN = {full['n']};",
              f"  RCC_OscInitStruct.PLL.PLLP = {full['p']};", f"  RCC_OscInitStruct.PLL.PLLQ = {full.get('q', 2)};",
              "  RCC_OscInitStruct.PLL.PLLR = 2;",
              f"  RCC_OscInitStruct.PLL.PLLRGE = RCC_PLL1VCIRANGE_{rge};",
              f"  RCC_OscInitStruct.PLL.PLLVCOSEL = RCC_PLL1VCO{'MEDIUM' if vco <= 420 and vin < 2 else 'WIDE'};",
              "  RCC_OscInitStruct.PLL.PLLFRACN = 0;"]
    else:
        L.append("  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;")
    hclk_mhz = (tree.get("hclk") or 0) / MHZ
    lat = next((i for i, s in enumerate((70, 140, 185, 225, 240)) if hclk_mhz <= s), 4)
    L += ["  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)", "  {", "    Error_Handler();", "  }",
          "  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK",
          "                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2",
          "                              |RCC_CLOCKTYPE_D3PCLK1|RCC_CLOCKTYPE_D1PCLK1;",
          f"  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_{ {'pll': 'PLLCLK', 'hsi': 'HSI', 'hse': 'HSE', 'csi': 'CSI'}[src]};",
          f"  RCC_ClkInitStruct.SYSCLKDivider = RCC_SYSCLK_DIV{int(full.get('d1cpre') or 1)};",
          f"  RCC_ClkInitStruct.AHBCLKDivider = RCC_HCLK_DIV{full.get('ahb', 1)};",
          f"  RCC_ClkInitStruct.APB3CLKDivider = RCC_APB3_DIV{full.get('apb3', 1)};",
          f"  RCC_ClkInitStruct.APB1CLKDivider = RCC_APB1_DIV{full.get('apb1', 1)};",
          f"  RCC_ClkInitStruct.APB2CLKDivider = RCC_APB2_DIV{full.get('apb2', 1)};",
          f"  RCC_ClkInitStruct.APB4CLKDivider = RCC_APB4_DIV{full.get('apb4', 1)};", "",
          f"  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_{lat}) != HAL_OK)",
          "  {", "    Error_Handler();", "  }", "}"]
    return "\n".join(L)


def _gen_h5_clock(full, tree):
    """41.10: SystemClock_Config cho STM32H563 (VOS, HSI 64/HSIDIV | HSE | CSI, PLL1, AHB/APB1/2/3)."""
    src = full.get("source", "pll")
    osc = {"hsi": "HSI", "hse": "HSE", "csi": "CSI"}[full.get("pll_src", "hsi") if src == "pll" else src]
    vos = int(full.get("vos", 3))
    hsidiv = int(full.get("hsidiv") or 2)
    L = ["void SystemClock_Config(void)", "{", "  RCC_OscInitTypeDef RCC_OscInitStruct = {0};",
         "  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};", "",
         f"  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE{vos});",
         "  while(!__HAL_PWR_GET_FLAG(PWR_FLAG_VOSRDY)) {}", "",
         f"  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_{osc};"]
    if osc == "HSI":
        L += ["  RCC_OscInitStruct.HSIState = RCC_HSI_ON;", f"  RCC_OscInitStruct.HSIDiv = RCC_HSI_DIV{hsidiv};",
              "  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;"]
    elif osc == "HSE":
        L.append("  RCC_OscInitStruct.HSEState = RCC_HSE_BYPASS_DIGITAL;")
    else:
        L += ["  RCC_OscInitStruct.CSIState = RCC_CSI_ON;",
              "  RCC_OscInitStruct.CSICalibrationValue = RCC_CSICALIBRATION_DEFAULT;"]
    if src == "pll":
        base = 64 / hsidiv if osc == "HSI" else CHIPS["h5"][osc.lower()]
        vin = base / int(full["m"])
        rge = 0 if vin < 2 else 1 if vin < 4 else 2 if vin < 8 else 3
        vco = vin * int(full["n"])
        L += ["  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;",
              f"  RCC_OscInitStruct.PLL.PLLSource = RCC_PLL1_SOURCE_{osc};",
              f"  RCC_OscInitStruct.PLL.PLLM = {full['m']};", f"  RCC_OscInitStruct.PLL.PLLN = {full['n']};",
              f"  RCC_OscInitStruct.PLL.PLLP = {full['p']};", f"  RCC_OscInitStruct.PLL.PLLQ = {full.get('q', 2)};",
              "  RCC_OscInitStruct.PLL.PLLR = 2;",
              f"  RCC_OscInitStruct.PLL.PLLRGE = RCC_PLL1_VCIRANGE_{rge};",
              f"  RCC_OscInitStruct.PLL.PLLVCOSEL = RCC_PLL1_VCORANGE_{'MEDIUM' if vco <= 420 and vin < 2 else 'WIDE'};",
              "  RCC_OscInitStruct.PLL.PLLFRACN = 0;"]
    else:
        L.append("  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;")
    hclk_mhz = (tree.get("hclk") or 0) / MHZ
    lat = next((i for i, s in enumerate((42, 84, 126, 168, 210, 250)) if hclk_mhz <= s), 5)
    L += ["  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)", "  {", "    Error_Handler();", "  }",
          "  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK",
          "                              |RCC_CLOCKTYPE_PCLK1|RCC_CLOCKTYPE_PCLK2|RCC_CLOCKTYPE_PCLK3;",
          f"  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_{ {'pll': 'PLLCLK', 'hsi': 'HSI', 'hse': 'HSE', 'csi': 'CSI'}[src]};",
          f"  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV{full.get('ahb', 1)};",
          f"  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV{full.get('apb1', 1)};",
          f"  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV{full.get('apb2', 1)};",
          f"  RCC_ClkInitStruct.APB3CLKDivider = RCC_HCLK_DIV{full.get('apb3', 1)};", "",
          f"  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_{lat}) != HAL_OK)",
          "  {", "    Error_Handler();", "  }", "}"]
    return "\n".join(L)


def _gen_hal(po, profile, board, nfiles):
    chip = _bc(board)["chip"]
    fam = {"f4": "stm32f4xx", "l4": "stm32l4xx", "f1": "stm32f1xx", "g0": "stm32g0xx", "g4": "stm32g4xx",
           "h7": "stm32h7xx", "h5": "stm32h5xx"}[chip]
    tree = clock_tree(board, po.get("clock"))
    errs = [e for e in tree["errors"] if e["code"] != "clock_boost"]      # 40.8: codegen tự sinh boost
    if errs:
        raise P.ProjectError("Cấu hình clock còn lỗi: " + errs[0]["message"])
    full = tree["config"]
    sysmhz = tree["sysclk"] / MHZ
    cfgp = po.get("pins") or {}
    periph = {k: dict(v) for k, v in (po.get("periph") or {}).items()}
    defaults, extra_defs = _board_labels(board)
    labels = {p: l for p, l in defaults.items() if p not in cfgp or not cfgp[p].get("label")}
    labels.update({p: c["label"] for p, c in cfgp.items() if c.get("label")})
    uses = {}   # ngoại vi -> {vai/kênh: chân}
    for pin, c in cfgp.items():
        s = c.get("signal") or ""
        if c["func"] in ("uart", "i2c", "can", "pwm") and "_" in s:
            per, role = s.split("_", 1)
            uses.setdefault(per, {})[role] = pin
            periph.setdefault(per, {})
        elif c["func"] == "adc" and s:
            per = s.split("_")[0]
            uses.setdefault(per, {})[s.split("_IN")[-1].lstrip("P")] = pin
            periph.setdefault(per, {})
    for per in list(periph):    # UART/I2C khai ở periph mà chân không ra header (VD USART2 VCP) -> chân mặc định
        if re.match(r"(?:LP)?US?ART|UART|I2C", per) and per not in uses:
            roles = ((profile.get("uarts") if "ART" in per else profile.get("i2cs")) or {}).get(per) or {}
            uses[per] = {r.upper(): ps[0] for r, ps in roles.items() if ps}
    gpio = {p: c for p, c in cfgp.items() if c["func"] in ("gpio_out", "gpio_in", "exti")}

    def hnd(per):
        if per.startswith("LPUART"):                       # CubeMX: hlpuart1 (không trùng huart1)
            return "hlpuart" + re.sub(r"\D", "", per)
        kind = ("huart" if "ART" in per else "hi2c" if per.startswith("I2C") else "htim" if per.startswith("TIM")
                else "hadc" if per.startswith("ADC") else "hcan")
        return kind + re.sub(r"\D", "", per)

    order = sorted(periph, key=lambda n: (not n.startswith("ADC"), not n.startswith("TIM"), n))
    decl, protos, inits, funcs = [], [], [], []
    msp = {"uart": [], "i2c": [], "adc": [], "tim": [], "post": []}

    # ---- SystemClock_Config
    src = full.get("source", "pll")
    osc = {"hsi": "HSI", "hse": "HSE", "msi": "MSI", "csi": "CSI"}[full.get("pll_src", "hsi") if src == "pll" else src]
    L = ["void SystemClock_Config(void)", "{", "  RCC_OscInitTypeDef RCC_OscInitStruct = {0};",
         "  RCC_ClkInitTypeDef RCC_ClkInitStruct = {0};", ""]
    if chip == "f4":
        L += ["  __HAL_RCC_PWR_CLK_ENABLE();", "  __HAL_PWR_VOLTAGESCALING_CONFIG(PWR_REGULATOR_VOLTAGE_SCALE1);", ""]
    elif chip in ("l4", "g0", "g4"):
        boost = chip == "g4" and sysmhz > 150
        L += [f"  if (HAL_PWREx_ControlVoltageScaling(PWR_REGULATOR_VOLTAGE_SCALE1{'_BOOST' if boost else ''}) != HAL_OK)",
              "  {", "    Error_Handler();", "  }", ""]
    L.append(f"  RCC_OscInitStruct.OscillatorType = RCC_OSCILLATORTYPE_{osc};")
    if osc == "HSI":
        L += ["  RCC_OscInitStruct.HSIState = RCC_HSI_ON;"]
        if chip == "g0":
            L.append(f"  RCC_OscInitStruct.HSIDiv = RCC_HSI_DIV{int(full.get('hsidiv') or 1)};")
        L.append("  RCC_OscInitStruct.HSICalibrationValue = RCC_HSICALIBRATION_DEFAULT;")
    elif osc == "HSE":
        L.append("  RCC_OscInitStruct.HSEState = " + ("RCC_HSE_ON;" if chip in ("f1", "g4") else "RCC_HSE_BYPASS;"))
        if chip == "f1":
            L.append("  RCC_OscInitStruct.HSEPredivValue = RCC_HSE_PREDIV_DIV" + ("2;" if full.get("hse_div2") else "1;"))
    else:
        L += ["  RCC_OscInitStruct.MSIState = RCC_MSI_ON;", "  RCC_OscInitStruct.MSICalibrationValue = 0;",
              "  RCC_OscInitStruct.MSIClockRange = RCC_MSIRANGE_6;"]
    if src == "pll":
        L += ["  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_ON;",
              f"  RCC_OscInitStruct.PLL.PLLSource = RCC_PLLSOURCE_{'HSI_DIV2' if chip == 'f1' and osc == 'HSI' else osc};"]
        if chip == "f1":
            L.append(f"  RCC_OscInitStruct.PLL.PLLMUL = RCC_PLL_MUL{full['mul']};")
        else:
            L += [f"  RCC_OscInitStruct.PLL.PLLM = {full['m']};", f"  RCC_OscInitStruct.PLL.PLLN = {full['n']};"]
            if chip == "f4":
                L += [f"  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV{full['p']};", "  RCC_OscInitStruct.PLL.PLLQ = 4;"]
                if board == "nucleo_f446re":
                    L.append("  RCC_OscInitStruct.PLL.PLLR = 2;")
            elif chip in G_CHIPS:
                L[-2] = f"  RCC_OscInitStruct.PLL.PLLM = RCC_PLLM_DIV{full['m']};"
                L += ["  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV2;"]
                if chip == "g4":
                    L.append("  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;")
                L.append(f"  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV{full['p']};")
            else:
                L += ["  RCC_OscInitStruct.PLL.PLLP = RCC_PLLP_DIV7;", "  RCC_OscInitStruct.PLL.PLLQ = RCC_PLLQ_DIV2;",
                      f"  RCC_OscInitStruct.PLL.PLLR = RCC_PLLR_DIV{full['p']};"]
    else:
        L.append("  RCC_OscInitStruct.PLL.PLLState = RCC_PLL_NONE;")
    L += ["  if (HAL_RCC_OscConfig(&RCC_OscInitStruct) != HAL_OK)", "  {", "    Error_Handler();", "  }"]
    if board == "nucleo_f446re" and sysmhz > 168:
        L += ["  if (HAL_PWREx_EnableOverDrive() != HAL_OK)", "  {", "    Error_Handler();", "  }"]
    L += ["  RCC_ClkInitStruct.ClockType = RCC_CLOCKTYPE_HCLK|RCC_CLOCKTYPE_SYSCLK",
          "                              |RCC_CLOCKTYPE_PCLK1" + (";" if chip == "g0" else "|RCC_CLOCKTYPE_PCLK2;"),
          f"  RCC_ClkInitStruct.SYSCLKSource = RCC_SYSCLKSOURCE_{ {'pll': 'PLLCLK', 'hsi': 'HSI', 'hse': 'HSE', 'msi': 'MSI'}[src]};",
          f"  RCC_ClkInitStruct.AHBCLKDivider = RCC_SYSCLK_DIV{full.get('ahb', 1)};",
          f"  RCC_ClkInitStruct.APB1CLKDivider = RCC_HCLK_DIV{full.get('apb1', 1)};"]
    if chip != "g0":
        L.append(f"  RCC_ClkInitStruct.APB2CLKDivider = RCC_HCLK_DIV{full.get('apb2', 1)};")
    L += [
          f"  if (HAL_RCC_ClockConfig(&RCC_ClkInitStruct, FLASH_LATENCY_{_latency(board, sysmhz)}) != HAL_OK)",
          "  {", "    Error_Handler();", "  }", "}"]
    funcs.append("\n".join(L))
    if chip == "h7":                                       # M6 (41.3): SystemClock_Config riêng của H7
        funcs[-1] = _gen_h7_clock(full, tree)
    elif chip == "h5":                                     # 41.10
        funcs[-1] = _gen_h5_clock(full, tree)

    # ---- ngoại vi
    for per in order:
        d, h, u = periph[per], hnd(per), uses.get(per) or {}
        if "ART" in per:
            decl.append(f"UART_HandleTypeDef {h};")
            protos.append(f"static void MX_{per}_UART_Init(void);")
            inits.append(f"  MX_{per}_UART_Init();")
            par = {"even": "UART_PARITY_EVEN", "odd": "UART_PARITY_ODD"}.get(d.get("parity"), "UART_PARITY_NONE")
            funcs.append("\n".join([
                f"static void MX_{per}_UART_Init(void)", "{", f"  {h}.Instance = {per};",
                f"  {h}.Init.BaudRate = {int(d.get('baud') or 115200)};",
                f"  {h}.Init.WordLength = UART_WORDLENGTH_{9 if d.get('bits') == 9 else 8}B;",
                f"  {h}.Init.StopBits = UART_STOPBITS_{2 if d.get('stop') == 2 else 1};",
                f"  {h}.Init.Parity = {par};", f"  {h}.Init.Mode = UART_MODE_TX_RX;",
                f"  {h}.Init.HwFlowCtl = UART_HWCONTROL_NONE;", f"  {h}.Init.OverSampling = UART_OVERSAMPLING_16;",
                *([f"  {h}.Init.OneBitSampling = UART_ONE_BIT_SAMPLE_DISABLE;",
                   f"  {h}.Init.ClockPrescaler = UART_PRESCALER_DIV1;",
                   f"  {h}.AdvancedInit.AdvFeatureInit = UART_ADVFEATURE_NO_INIT;"] if chip in G_CHIPS + ("h7", "h5")
                  else []),
                f"  if (HAL_UART_Init(&{h}) != HAL_OK)", "  {", "    Error_Handler();", "  }", "}"]))
            msp["uart"].append((per, [(u.get("TX"), "AF_PP"), (u.get("RX"), "INPUT" if chip == "f1" else "AF_PP")]))
        elif per.startswith("I2C"):
            decl.append(f"I2C_HandleTypeDef {h};")
            protos.append(f"static void MX_{per}_Init(void);")
            inits.append(f"  MX_{per}_Init();")
            hz = int(d.get("hz") or 100000)
            speed = ([f"  {h}.Init.Timing = {'0x00702991' if hz >= 400000 else '0x10909CEC'};"]
                     if chip in PLLR_CHIPS + ("h7", "h5") else
                     [f"  {h}.Init.ClockSpeed = {hz};", f"  {h}.Init.DutyCycle = I2C_DUTYCYCLE_2;"])
            funcs.append("\n".join([
                f"static void MX_{per}_Init(void)", "{", f"  {h}.Instance = {per};", *speed,
                f"  {h}.Init.OwnAddress1 = 0;", f"  {h}.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;",
                f"  {h}.Init.DualAddressMode = I2C_DUALADDRESS_DISABLE;", f"  {h}.Init.OwnAddress2 = 0;",
                f"  {h}.Init.GeneralCallMode = I2C_GENERALCALL_DISABLE;",
                f"  {h}.Init.NoStretchMode = I2C_NOSTRETCH_DISABLE;", f"  if (HAL_I2C_Init(&{h}) != HAL_OK)", "  {",
                "    Error_Handler();", "  }", "}"]))
            msp["i2c"].append((per, [(u.get("SCL"), "AF_OD"), (u.get("SDA"), "AF_OD")]))
        elif per.startswith("TIM"):
            decl.append(f"TIM_HandleTypeDef {h};")
            protos.append(f"static void MX_{per}_Init(void);")
            inits.append(f"  MX_{per}_Init();")
            psc, arr = _tim_psc_arr(periph_clock(board, tree, per), d)
            chans = sorted({int(r[2:]) for r in u if re.fullmatch(r"CH\d", r)}) or [1]
            body = [f"static void MX_{per}_Init(void)", "{", "  TIM_OC_InitTypeDef sConfigOC = {0};", "",
                    f"  {h}.Instance = {per};", f"  {h}.Init.Prescaler = {psc};",
                    f"  {h}.Init.CounterMode = TIM_COUNTERMODE_UP;", f"  {h}.Init.Period = {arr};",
                    f"  {h}.Init.ClockDivision = TIM_CLOCKDIVISION_DIV1;",
                    f"  {h}.Init.AutoReloadPreload = TIM_AUTORELOAD_PRELOAD_DISABLE;",
                    f"  if (HAL_TIM_PWM_Init(&{h}) != HAL_OK)", "  {", "    Error_Handler();", "  }",
                    "  sConfigOC.OCMode = TIM_OCMODE_PWM1;", "  sConfigOC.Pulse = 0;",
                    "  sConfigOC.OCPolarity = TIM_OCPOLARITY_HIGH;", "  sConfigOC.OCFastMode = TIM_OCFAST_DISABLE;"]
            for ch in chans:
                body += [f"  if (HAL_TIM_PWM_ConfigChannel(&{h}, &sConfigOC, TIM_CHANNEL_{ch}) != HAL_OK)", "  {",
                         "    Error_Handler();", "  }"]
            funcs.append("\n".join(body + [f"  HAL_TIM_MspPostInit(&{h});", "}"]))
            d["_chans"] = chans
            msp["tim"].append(per)
            msp["post"].append((per, [(u.get(f"CH{c}"), "AF_PP") for c in chans]))
        elif per.startswith("ADC"):
            decl.append(f"ADC_HandleTypeDef {h};")
            protos.append(f"static void MX_{per}_Init(void);")
            inits.append(f"  MX_{per}_Init();")
            chs = sorted(int(c) for c in u if str(c).isdigit()) or [0]
            samp = {"f4": "ADC_SAMPLETIME_3CYCLES", "l4": "ADC_SAMPLETIME_2CYCLES_5", "f1": "ADC_SAMPLETIME_1CYCLE_5",
                    "g0": "ADC_SAMPLINGTIME_COMMON_1", "g4": "ADC_SAMPLETIME_2CYCLES_5",
                    "h7": "ADC_SAMPLETIME_1CYCLE_5", "h5": "ADC_SAMPLETIME_2CYCLES_5"}
            body = [f"static void MX_{per}_Init(void)", "{", "  ADC_ChannelConfTypeDef sConfig = {0};", "",
                    f"  {h}.Instance = {per};"]
            if chip != "f1":
                body += [f"  {h}.Init.ClockPrescaler = ADC_CLOCK_SYNC_PCLK_DIV4;",
                         f"  {h}.Init.Resolution = ADC_RESOLUTION_{int(d.get('bits') or (16 if chip == 'h7' else 12))}B;"]
            body += [f"  {h}.Init.ScanConvMode = DISABLE;", f"  {h}.Init.ContinuousConvMode = DISABLE;",
                     f"  {h}.Init.DiscontinuousConvMode = DISABLE;",
                     f"  {h}.Init.ExternalTrigConv = ADC_SOFTWARE_START;",
                     *([f"  {h}.Init.ConversionDataManagement = ADC_CONVERSIONDATA_DR;",
                        f"  {h}.Init.LeftBitShift = ADC_LEFTBITSHIFT_NONE;"] if chip == "h7"
                       else [f"  {h}.Init.DataAlign = ADC_DATAALIGN_RIGHT;"]),
                     f"  {h}.Init.NbrOfConversion = 1;",
                     *([f"  {h}.Init.SamplingTimeCommon1 = ADC_SAMPLETIME_1CYCLE_5;"] if chip == "g0" else []),
                     f"  if (HAL_ADC_Init(&{h}) != HAL_OK)", "  {", "    Error_Handler();", "  }",
                     f"  sConfig.Channel = ADC_CHANNEL_{chs[0]};",
                     f"  sConfig.Rank = {'1' if chip == 'f4' else 'ADC_REGULAR_RANK_1'};",
                     f"  sConfig.SamplingTime = {samp[chip]};",
                     *(["  sConfig.SingleDiff = ADC_SINGLE_ENDED;", "  sConfig.OffsetNumber = ADC_OFFSET_NONE;"]
                       if chip in ("g4", "h7", "h5") else []),
                     f"  if (HAL_ADC_ConfigChannel(&{h}, &sConfig) != HAL_OK)", "  {", "    Error_Handler();", "  }",
                     "}"]
            funcs.append("\n".join(body))
            msp["adc"].append((per, [(u.get(str(c)), "ANALOG") for c in chs]))

    # ---- MX_GPIO_Init
    ports = sorted({_pin_parts(p)[0] for p in gpio} | {"A", "B", "C"})
    G = ["static void MX_GPIO_Init(void)", "{", "  GPIO_InitTypeDef GPIO_InitStruct = {0};", ""]
    G += [f"  __HAL_RCC_GPIO{p}_CLK_ENABLE();" for p in ports] + [""]
    for lvl in (0, 1):
        outs = sorted((p for p, c in gpio.items() if c["func"] == "gpio_out" and int(c.get("level") or 0) == lvl),
                      key=_pin_key)
        for port in sorted({_pin_parts(p)[0] for p in outs}):
            ps = [p for p in outs if _pin_parts(p)[0] == port]
            G.append(f"  HAL_GPIO_WritePin({_hal_sym(ps[0], labels)[1] if len(ps) == 1 else 'GPIO' + port}, "
                     f"{'|'.join(_hal_sym(p, labels)[0] for p in ps)}, GPIO_PIN_{'SET' if lvl else 'RESET'});")
    groups = {}
    for p, c in sorted(gpio.items(), key=lambda kv: _pin_key(kv[0])):
        if c["func"] == "gpio_out":
            mode = "GPIO_MODE_OUTPUT_OD" if c.get("od") else "GPIO_MODE_OUTPUT_PP"
        elif c["func"] == "gpio_in":
            mode = "GPIO_MODE_INPUT"
        else:
            mode = {"falling": "GPIO_MODE_IT_FALLING", "both": "GPIO_MODE_IT_RISING_FALLING"}.get(
                c.get("edge"), "GPIO_MODE_IT_RISING")
        pull = {"up": "GPIO_PULLUP", "down": "GPIO_PULLDOWN"}.get(c.get("pull"), "GPIO_NOPULL")
        groups.setdefault((_pin_parts(p)[0], mode, pull), []).append(p)
    for (port, mode, pull), ps in groups.items():
        G += ["", f"  GPIO_InitStruct.Pin = {'|'.join(_hal_sym(p, labels)[0] for p in ps)};",
              f"  GPIO_InitStruct.Mode = {mode};", f"  GPIO_InitStruct.Pull = {pull};"]
        if "OUTPUT" in mode:
            G.append("  GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_LOW;")
        G.append(f"  HAL_GPIO_Init({_hal_sym(ps[0], labels)[1] if len(ps) == 1 else 'GPIO' + port}, &GPIO_InitStruct);")
    irqs = sorted({_exti_irq(_pin_parts(p)[1], chip) for p, c in gpio.items() if c["func"] == "exti"})
    for irq in irqs:
        G += ["", f"  HAL_NVIC_SetPriority({irq}, 0, 0);", f"  HAL_NVIC_EnableIRQ({irq});"]
    G.append("}")

    # ---- đường dẫn theo bố cục sẵn có
    mainp = next((p for p in sorted(nfiles) if p.endswith(".c") and re.search(r"\bint\s+main\s*\(", nfiles[p])), None)
    if any(p.startswith("Core/") for p in nfiles):
        mpath, hpath, spath = "Core/Src/main.c", "Core/Inc/main.h", f"Core/Src/{fam}_hal_msp.c"
    else:
        mpath = mainp or "main.c"
        hpath = _dir_of(mpath) + "main.h"
        spath = next((p for p in nfiles if p.endswith("_hal_msp.c")), _dir_of(mpath) + f"{fam}_hal_msp.c")
    others = "".join(c for p, c in P._code_texts(nfiles).items() if p not in (mpath, spath))
    handlers = []
    for irq in irqs:
        name = irq.replace("_IRQn", "_IRQHandler")
        if re.search(rf"\b{name}\s*\(", others):   # đã có trong stm32xx_it.c của dự án
            continue
        pins = sorted((p for p, c in gpio.items() if c["func"] == "exti" and _exti_irq(_pin_parts(p)[1], chip) == irq),
                      key=_pin_key)
        handlers.append("\n".join([f"void {name}(void)", "{"] +
                                  [f"  HAL_GPIO_EXTI_IRQHandler({_hal_sym(p, labels)[0]});" for p in pins] + ["}"]))
    start = [f"HAL_TIM_PWM_Start(&{hnd(p)}, TIM_CHANNEL_{c});" for p in order if p.startswith("TIM")
             for c in periph[p].get("_chans", [])]
    C = ["/* USER CODE BEGIN Header */", "/**",
         f"  * main.c — sinh bởi VHAL Studio từ cấu hình chân/clock ({_bc(board)['mcu']}, SYSCLK {sysmhz:g} MHz).",
         "  * Code đặt giữa USER CODE BEGIN/END được giữ khi sinh lại.", "  */", "/* USER CODE END Header */",
         '#include "main.h"', "", _sec("Includes"), "", *decl, "", "void SystemClock_Config(void);",
         "static void MX_GPIO_Init(void);", *protos, "", _sec("0"), "", "int main(void)", "{", _sec("1", "", "  "),
         "  HAL_Init();", "  SystemClock_Config();", "  MX_GPIO_Init();", *inits, "",
         _sec("2", "\n".join(start), "  "), "", "  while (1)", "  {", _sec("WHILE", "", "    "),
         _sec("3", "HAL_Delay(10);", "    "), "  }", "}", ""]
    for f in funcs + ["\n".join(G)]:
        C += [f, ""]
    C += [_sec("4"), ""]
    for h in handlers:
        C += [h, ""]
    C += ["void Error_Handler(void)", "{", "  __disable_irq();", "  while (1)", "  {", "  }", "}", ""]
    mainc = "\n".join(C)
    # ---- main.h
    H = ["/* main.h — sinh bởi VHAL Studio (nhãn chân như CubeMX) */", "#ifndef __MAIN_H", "#define __MAIN_H", "",
         f'#include "{fam}_hal.h"', "", "#ifdef __cplusplus", 'extern "C" {', "#endif", "", _sec("Includes"), "",
         "void Error_Handler(void);", ""]
    for pin, lab in sorted(labels.items(), key=lambda kv: _pin_key(kv[0])):
        port, n = _pin_parts(pin)
        H += [f"#define {lab}_Pin GPIO_PIN_{n}", f"#define {lab}_GPIO_Port GPIO{port}"]
    for name, val in extra_defs:
        if not name.endswith("_EXTI_IRQn") or name[:-10] in labels.values():
            H.append(f"#define {name} {val}")
    H += ["", _sec("EM"), "", "#ifdef __cplusplus", "}", "#endif", "", "#endif /* __MAIN_H */", ""]

    # ---- MSP
    def gpio_block(pins_modes, af):
        out, by = [], {}
        for pin, mode in pins_modes:
            if pin:
                num = _af_num(profile, pin, af) if chip in G_CHIPS + ("h7", "h5") else _AF_F4.get(af)
                by.setdefault((_pin_parts(pin)[0], mode, num), []).append(pin)
        for (port, mode, num), ps in by.items():
            out += [f"    __HAL_RCC_GPIO{port}_CLK_ENABLE();",
                    f"    GPIO_InitStruct.Pin = {'|'.join(_hal_sym(p, labels)[0] for p in ps)};",
                    f"    GPIO_InitStruct.Mode = GPIO_MODE_{mode};", "    GPIO_InitStruct.Pull = GPIO_NOPULL;"]
            if mode not in ("ANALOG", "INPUT"):
                out.append("    GPIO_InitStruct.Speed = GPIO_SPEED_FREQ_VERY_HIGH;")
                if chip != "f1" and num is not None:
                    out.append(f"    GPIO_InitStruct.Alternate = GPIO_AF{num}_{af};")
            out.append(f"    HAL_GPIO_Init({_hal_sym(ps[0], labels)[1] if len(ps) == 1 else 'GPIO' + port}, "
                       "&GPIO_InitStruct);")
        return out

    M = ["/* USER CODE BEGIN Header */", f"/* {fam}_hal_msp.c — sinh bởi VHAL Studio */", "/* USER CODE END Header */",
         '#include "main.h"', "", "void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim);", "", "void HAL_MspInit(void)",
         "{", *(["  __HAL_RCC_SBS_CLK_ENABLE();"] if chip == "h5" else       # 41.10: H5 không có SYSCFG/PWR clock
                ["  __HAL_RCC_AFIO_CLK_ENABLE();" if chip == "f1" else "  __HAL_RCC_SYSCFG_CLK_ENABLE();",
                 "  __HAL_RCC_PWR_CLK_ENABLE();"]), "}"]
    for kind, fn, typ, var in (("uart", "HAL_UART_MspInit", "UART_HandleTypeDef", "huart"),
                               ("i2c", "HAL_I2C_MspInit", "I2C_HandleTypeDef", "hi2c"),
                               ("adc", "HAL_ADC_MspInit", "ADC_HandleTypeDef", "hadc")):
        if msp[kind]:
            M += ["", f"void {fn}({typ} *{var})", "{", "  GPIO_InitTypeDef GPIO_InitStruct = {0};"]
            for i, (per, pm) in enumerate(msp[kind]):
                clk = ("ADC" if chip in ("l4", "g0", "h5") and kind == "adc" else
                       "ADC12" if chip in ("g4", "h7") and per in ("ADC1", "ADC2") and kind == "adc" else per)
                M += _ifblock(var, i, per, [f"    __HAL_RCC_{clk}_CLK_ENABLE();"] + gpio_block(pm, per))
            M.append("}")
    if msp["tim"]:
        M += ["", "void HAL_TIM_PWM_MspInit(TIM_HandleTypeDef *htim)", "{"]
        for i, per in enumerate(msp["tim"]):
            M += _ifblock("htim", i, per, [f"    __HAL_RCC_{per}_CLK_ENABLE();"])
        M += ["}", "", "void HAL_TIM_MspPostInit(TIM_HandleTypeDef *htim)", "{", "  GPIO_InitTypeDef GPIO_InitStruct = {0};"]
        for i, (per, pm) in enumerate(msp["post"]):
            M += _ifblock("htim", i, per, gpio_block(pm, per))
        M.append("}")
    M.append("")
    notes = []
    if mainp and mainp == mpath and "USER CODE BEGIN" not in nfiles[mainp]:
        notes.append(f"{mainp} chưa có USER CODE BEGIN/END: nội dung cũ sẽ bị thay (dùng Undo để lấy lại)")
    out = [{"path": mpath, "content": _merge_user(mainc, nfiles.get(mpath))},
           {"path": hpath, "content": _merge_user("\n".join(H), nfiles.get(hpath))},
           {"path": spath, "content": _merge_user("\n".join(M), nfiles.get(spath))}]
    return out, "\n".join(H), notes


def _insert_block(old, block, entry_rx, call):
    """Thay/chèn khối `// VHAL CONFIG BEGIN…END` sau các #include, và gọi `call` đầu hàm khớp `entry_rx`."""
    new = _VHAL_BLOCK.sub("", old)
    m = re.match(r"(?:[ \t]*(?:#[^\n]*|//[^\n]*)?\n)*", new)
    pos = m.end() if m else 0
    new = new[:pos] + "\n".join(block) + "\n" + new[pos:]
    if call not in new:
        new = re.sub(entry_rx, lambda mm: mm.group(1) + "\n  " + call, new, 1)
    return new


def _gen_esp(po, profile, board, nfiles, style):
    cfgp = po.get("pins") or {}
    per = po.get("periph") or {}
    cpu = (po.get("clock") or {}).get("cpu_mhz")
    if cpu and cpu not in (80, 160, 240):
        raise P.ProjectError(f"ESP32 không chạy CPU {cpu} MHz (chỉ 80/160/240)")
    pins_sorted = sorted(cfgp.items(), key=lambda kv: _pin_key(kv[0]))
    rp2 = _family(profile) == "rp2"

    def num(pin):
        return int(re.sub(r"\D", "", pin))

    def lab(pin):
        return (cfgp.get(pin, {}).get("label") or f"PIN_{num(pin)}") + "_PIN"

    defs = [f"#define {lab(p)} {'GPIO_NUM_' if style == 'idf' else ''}{num(p)}" for p, _ in pins_sorted]
    buses = {"uart": {}, "i2c": {}}
    for pin, c in cfgp.items():
        if c["func"] in buses:
            pn, role = c["signal"].split("_", 1)
            buses[c["func"]].setdefault(pn, {})[role] = pin
    for name in per:
        if name.startswith("UART"):
            buses["uart"].setdefault(name, {})
        elif name.startswith("I2C"):
            buses["i2c"].setdefault(name, {})
    body = []
    if style == "arduino":
        if cpu:
            body.append(f"  setCpuFrequencyMhz({cpu});")
        for name, u in sorted(buses["uart"].items()):
            n = int(name[4:] or 0)
            baud = int((per.get(name) or {}).get("baud") or 115200)
            if rp2:                                  # M4: arduino-pico Serial1 = UART0, Serial2 = UART1
                ser = f"Serial{n + 1}"
                if u.get("TX"):
                    body.append(f"  {ser}.setTX({lab(u['TX'])});")
                if u.get("RX"):
                    body.append(f"  {ser}.setRX({lab(u['RX'])});")
                body.append(f"  {ser}.begin({baud});")
                continue
            ser = "Serial" if n == 0 else f"Serial{n}"
            body.append(f"  {ser}.begin({baud}, SERIAL_8N1, {lab(u['RX'])}, {lab(u['TX'])});"
                        if n and u.get("RX") and u.get("TX") else f"  {ser}.begin({baud});")
        for name, u in sorted(buses["i2c"].items()):
            w = "Wire1" if name.endswith("1") else "Wire"
            if rp2:                                  # M4: Wire.setSDA/setSCL rồi begin()
                if u.get("SDA"):
                    body.append(f"  {w}.setSDA({lab(u['SDA'])});")
                if u.get("SCL"):
                    body.append(f"  {w}.setSCL({lab(u['SCL'])});")
                body.append(f"  {w}.begin();")
            else:
                body.append(f"  {w}.begin({lab(u['SDA'])}, {lab(u['SCL'])});" if u.get("SDA") and u.get("SCL")
                            else f"  {w}.begin();")
            if (per.get(name) or {}).get("hz"):
                body.append(f"  {w}.setClock({int(per[name]['hz'])});")
        for pin, c in pins_sorted:
            f, L = c["func"], lab(pin)
            if f == "gpio_out":
                body += [f"  pinMode({L}, {'OUTPUT_OPEN_DRAIN' if c.get('od') else 'OUTPUT'});",
                         f"  digitalWrite({L}, {'HIGH' if c.get('level') else 'LOW'});"]
            elif f in ("gpio_in", "exti"):
                body.append(f"  pinMode({L}, {({'up': 'INPUT_PULLUP', 'down': 'INPUT_PULLDOWN'}).get(c.get('pull'), 'INPUT')});")
            elif f == "pwm" and rp2:
                body += [f"  pinMode({L}, OUTPUT);", f"  analogWriteFreq({int(c.get('hz') or 1000)});"]
            elif f == "pwm":
                body.append(f"  ledcAttach({L}, {int(c.get('hz') or 1000)}, 8);")
        block = ["// VHAL CONFIG BEGIN — sinh bởi VHAL Studio từ cấu hình chân; sinh lại sẽ thay khối này", *defs,
                 "static void vhal_config_init() {", *body, "}", "// VHAL CONFIG END"]
        path = next((p for p in sorted(nfiles) if p.endswith(".ino")), None) or "main.ino"
        old = nfiles.get(path) or "void setup() {\n}\n\nvoid loop() {\n  delay(10);\n}\n"
        new = _insert_block(old, block, r"(\bvoid\s+setup\s*\(\s*\)\s*\{)", "vhal_config_init();")
        return [{"path": path, "content": new}], "\n".join(block), []
    inc = ['#include "driver/gpio.h"']
    for pin, c in pins_sorted:
        f, L = c["func"], lab(pin)
        if f not in ("gpio_out", "gpio_in", "exti"):
            continue
        mode = ("GPIO_MODE_OUTPUT_OD" if c.get("od") else "GPIO_MODE_OUTPUT") if f == "gpio_out" else "GPIO_MODE_INPUT"
        intr = ({"falling": "GPIO_INTR_NEGEDGE", "both": "GPIO_INTR_ANYEDGE"}.get(c.get("edge"), "GPIO_INTR_POSEDGE")
                if f == "exti" else "GPIO_INTR_DISABLE")
        body += ["  {", "    gpio_config_t io = {", f"      .pin_bit_mask = 1ULL << {L},", f"      .mode = {mode},",
                 f"      .pull_up_en = {'GPIO_PULLUP_ENABLE' if c.get('pull') == 'up' else 'GPIO_PULLUP_DISABLE'},",
                 f"      .pull_down_en = {'GPIO_PULLDOWN_ENABLE' if c.get('pull') == 'down' else 'GPIO_PULLDOWN_DISABLE'},",
                 f"      .intr_type = {intr},", "    };", "    gpio_config(&io);", "  }"]
        if f == "gpio_out":
            body.append(f"  gpio_set_level({L}, {1 if c.get('level') else 0});")
    if buses["uart"]:
        inc.append('#include "driver/uart.h"')
    for name, u in sorted(buses["uart"].items()):
        n = int(name[4:] or 0)
        body += ["  {", "    uart_config_t uc = {",
                 f"      .baud_rate = {int((per.get(name) or {}).get('baud') or 115200)},",
                 "      .data_bits = UART_DATA_8_BITS,", "      .parity = UART_PARITY_DISABLE,",
                 "      .stop_bits = UART_STOP_BITS_1,", "      .flow_ctrl = UART_HW_FLOWCTRL_DISABLE,", "    };",
                 f"    uart_driver_install(UART_NUM_{n}, 256, 0, 0, NULL, 0);",
                 f"    uart_param_config(UART_NUM_{n}, &uc);"]
        if u.get("TX") and u.get("RX"):
            body.append(f"    uart_set_pin(UART_NUM_{n}, {lab(u['TX'])}, {lab(u['RX'])}, UART_PIN_NO_CHANGE, "
                        "UART_PIN_NO_CHANGE);")
        body.append("  }")
    if buses["i2c"]:
        inc.append('#include "driver/i2c.h"')
    for name, u in sorted(buses["i2c"].items()):
        n = int(name[3:] or 0)
        body += ["  {", "    i2c_config_t ic = {", "      .mode = I2C_MODE_MASTER,",
                 f"      .sda_io_num = {lab(u['SDA']) if u.get('SDA') else 21},",
                 f"      .scl_io_num = {lab(u['SCL']) if u.get('SCL') else 22},",
                 "      .sda_pullup_en = GPIO_PULLUP_ENABLE,", "      .scl_pullup_en = GPIO_PULLUP_ENABLE,",
                 f"      .master.clk_speed = {int((per.get(name) or {}).get('hz') or 100000)},", "    };",
                 f"    i2c_param_config(I2C_NUM_{n}, &ic);",
                 f"    i2c_driver_install(I2C_NUM_{n}, I2C_MODE_MASTER, 0, 0, 0);", "  }"]
    pwm = [(p, c) for p, c in pins_sorted if c["func"] == "pwm"]
    if pwm:
        inc.append('#include "driver/ledc.h"')
        body += ["  {", "    ledc_timer_config_t lt = {", "      .speed_mode = LEDC_LOW_SPEED_MODE,",
                 "      .timer_num = LEDC_TIMER_0,", "      .duty_resolution = LEDC_TIMER_8_BIT,",
                 f"      .freq_hz = {int(pwm[0][1].get('hz') or 1000)},", "      .clk_cfg = LEDC_AUTO_CLK,", "    };",
                 "    ledc_timer_config(&lt);"]
        for i, (p, c) in enumerate(pwm):
            body += ["    {", "      ledc_channel_config_t lc = {", f"        .gpio_num = {lab(p)},",
                     "        .speed_mode = LEDC_LOW_SPEED_MODE,", f"        .channel = LEDC_CHANNEL_{i},",
                     "        .timer_sel = LEDC_TIMER_0,", "        .duty = 0,", "      };",
                     "      ledc_channel_config(&lc);", "    }"]
        body.append("  }")
    block = ["// VHAL CONFIG BEGIN — sinh bởi VHAL Studio từ cấu hình chân; sinh lại sẽ thay khối này", *inc, *defs,
             "static void vhal_board_init(void)", "{", *body, "}", "// VHAL CONFIG END"]
    path = next((p for p in sorted(nfiles) if p.endswith(".c") and re.search(r"\bapp_main\s*\(", nfiles[p])), None) \
        or "main/main.c"
    old = nfiles.get(path) or "void app_main(void)\n{\n}\n"
    new = _insert_block(old, block, r"(\bvoid\s+app_main\s*\(\s*void\s*\)\s*\{)", "vhal_board_init();")
    return [{"path": path, "content": new}], "\n".join(block), []


def _gen_pico(po, profile, board, nfiles):
    """M4 (39.2): style pico_sdk — #define chân + vhal_board_init() gọi đầu main()."""
    cfgp = po.get("pins") or {}
    per = po.get("periph") or {}
    mhz = (po.get("clock") or {}).get("sysclk_mhz")
    pins_sorted = sorted(cfgp.items(), key=lambda kv: _pin_key(kv[0]))

    def num(pin):
        return int(re.sub(r"\D", "", pin))

    def lab(pin):
        return (cfgp.get(pin, {}).get("label") or f"PIN_{num(pin)}") + "_PIN"

    inc = ['#include "pico/stdlib.h"']
    defs = [f"#define {lab(p)} {num(p)}" for p, _ in pins_sorted]
    body = []
    if mhz:
        inc.append('#include "hardware/clocks.h"')
        body.append(f"  set_sys_clock_khz({int(mhz * 1000)}, true);")
    buses = {"uart": {}, "i2c": {}}
    for pin, c in cfgp.items():
        if c["func"] in buses:
            pn, role = c["signal"].split("_", 1)
            buses[c["func"]].setdefault(pn, {})[role] = pin
    for name in per:
        if name.startswith("UART"):
            buses["uart"].setdefault(name, {})
        elif name.startswith("I2C"):
            buses["i2c"].setdefault(name, {})
    if buses["uart"]:
        inc.append('#include "hardware/uart.h"')
    for name, u in sorted(buses["uart"].items()):
        n = int(name[4:] or 0)
        body.append(f"  uart_init(uart{n}, {int((per.get(name) or {}).get('baud') or 115200)});")
        for role in ("TX", "RX"):
            if u.get(role):
                body.append(f"  gpio_set_function({lab(u[role])}, GPIO_FUNC_UART);")
    if buses["i2c"]:
        inc.append('#include "hardware/i2c.h"')
    for name, u in sorted(buses["i2c"].items()):
        n = int(name[3:] or 0)
        body.append(f"  i2c_init(i2c{n}, {int((per.get(name) or {}).get('hz') or 100000)});")
        for role in ("SDA", "SCL"):
            if u.get(role):
                body += [f"  gpio_set_function({lab(u[role])}, GPIO_FUNC_I2C);", f"  gpio_pull_up({lab(u[role])});"]
    adc = [p for p, c in pins_sorted if c["func"] == "adc"]
    pwm = [(p, c) for p, c in pins_sorted if c["func"] == "pwm"]
    if adc:
        inc.append('#include "hardware/adc.h"')
        body.append("  adc_init();")
        body += [f"  adc_gpio_init({lab(p)});" for p in adc]
    if pwm:
        inc.append('#include "hardware/pwm.h"')
    for pin, c in pins_sorted:
        f, L = c["func"], lab(pin)
        if f == "gpio_out":
            body += [f"  gpio_init({L});", f"  gpio_set_dir({L}, GPIO_OUT);",
                     f"  gpio_put({L}, {1 if c.get('level') else 0});"]
        elif f in ("gpio_in", "exti"):
            body += [f"  gpio_init({L});", f"  gpio_set_dir({L}, GPIO_IN);"]
            if c.get("pull") == "up":
                body.append(f"  gpio_pull_up({L});")
            elif c.get("pull") == "down":
                body.append(f"  gpio_pull_down({L});")
        elif f == "pwm":
            hz = int(c.get("hz") or 1000)
            sys_hz = int((mhz or _bc(board)["reset_mhz"]) * MHZ)
            div = max(1.0, sys_hz / (hz * 65536.0))
            wrap = max(1, min(65535, int(sys_hz / (hz * div)) - 1))
            body += [f"  gpio_set_function({L}, GPIO_FUNC_PWM);",
                     f"  pwm_set_clkdiv(pwm_gpio_to_slice_num({L}), {div:.2f}f);",
                     f"  pwm_set_wrap(pwm_gpio_to_slice_num({L}), {wrap});   /* ~{hz} Hz */",
                     f"  pwm_set_enabled(pwm_gpio_to_slice_num({L}), true);"]
    block = ["// VHAL CONFIG BEGIN — sinh bởi VHAL Studio từ cấu hình chân; sinh lại sẽ thay khối này", *inc, *defs,
             "static void vhal_board_init(void)", "{", *body, "}", "// VHAL CONFIG END"]
    path = next((p for p in sorted(nfiles) if p.endswith(".c") and re.search(r"\bint\s+main\s*\(", nfiles[p])), None) \
        or "main.c"
    old = nfiles.get(path) or "int main(void)\n{\n    stdio_init_all();\n    while (true) {\n        sleep_ms(10);\n    }\n}\n"
    new = _insert_block(old, block, r"(\bint\s+main\s*\(\s*(?:void)?\s*\)\s*\{)", "vhal_board_init();")
    return [{"path": path, "content": new}], "\n".join(block), []


def _node_prefix(files, node):
    kept, _, _ = P.normalize(files)
    try:
        nd = next(n for n in json.loads(kept["system.json"]).get("nodes") or [] if n.get("id") == node)
        return (nd.get("dir") or nd.get("path") or node).rstrip("/") + "/"
    except (ValueError, KeyError, StopIteration, AttributeError):
        return node + "/"


def config_codegen(files, node=None, style=None):
    """Sinh code khởi tạo từ cấu hình của node (29.3): {"style","files":[{path,content}],"snippet","notes","source"}.

    HAL: main.c / main.h / …_hal_msp.c theo bố cục CubeMX, giữ phần USER CODE của file cũ.
    Arduino / IDF: khối `// VHAL CONFIG BEGIN … END` (sinh lại thì thay khối) + lời gọi đầu setup()/app_main()."""
    node = node or "main"
    profile, info, nfiles, _ = P._cp_node(files, node)
    board = info["board"]
    source, _, po, perrs, _, _ = _pinout_source(nfiles, board, profile)
    if po is None:
        raise P.ProjectError("Chưa có cấu hình (pinout.json hoặc .ioc) để sinh code")
    if perrs:
        raise P.ProjectError("pinout.json còn lỗi: " + perrs[0])
    auto = "hal" if _family(profile) == "stm32" else "idf" if board.endswith("_idf") else \
        "pico_sdk" if profile.get("framework") == "pico_sdk" else "arduino"
    if style not in (None, auto):
        raise P.ProjectError(f"style '{style}' không hợp với board {board} (dùng {auto})")
    for p, c in (po.get("pins") or {}).items():
        if not _func_ok(profile, p, c["func"], c.get("signal")):
            raise P.ProjectError(f"{p} không làm được {FUNC_VI[c['func']]}: {_why_not(profile, p, c['func'])}")
    if auto == "hal":
        out, snippet, notes = _gen_hal(po, profile, board, nfiles)
    elif auto == "pico_sdk":
        out, snippet, notes = _gen_pico(po, profile, board, nfiles)
    else:
        out, snippet, notes = _gen_esp(po, profile, board, nfiles, auto)
    if "system.json" in P.normalize(files)[0]:
        prefix = _node_prefix(files, node)
        out = [dict(f, path=prefix + f["path"]) for f in out]
    return {"style": auto, "files": out, "snippet": snippet, "notes": notes, "source": source}

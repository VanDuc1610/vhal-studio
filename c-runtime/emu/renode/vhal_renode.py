# -*- coding: utf-8 -*-
# Chạy BÊN TRONG Renode (IronPython 2.7), nạp bằng lệnh monitor `include @vhal_renode.py`.
# Móc GPIO / UART của máy "nucleo", gom sự kiện kèm thời gian ảo (µs) vào hàng đợi.
# Adapter bên ngoài (renode_runner.py) gọi vhal_setup(...) một lần, rồi sau mỗi `RunFor`
# gọi vhal_drain() để lấy sự kiện dạng dòng "VHE <json>".
import clr
import System
clr.AddReference("System")
from System import Action
from System.Collections.Concurrent import ConcurrentQueue

_q = ConcurrentQueue[str]()
_m = monitor.Machine
_sb = _m.SystemBus
_PORT_BASE = {"f4": 0x40020000, "l4": 0x48000000, "f1": 0x40010800, "g0": 0x50000000, "g4": 0x48000000,
              "h7": 0x58020000}            # M6: H7 GPIO trên AHB4
# E4.2: L4 trên AHB2; F5: F1 trên APB2; M5: G0 trên IOPORT 0x50000000, G4 trên AHB2 như L4
_IDR = {"f1": 0x08}                                  # F1: CRL, CRH, IDR, ODR (F4/L4: IDR 0x10, ODR 0x14)
_ODR = {"f1": 0x0C}
_PORTS = "ABCDEFGH"
_cfg = {"fam": "f4", "port_base": 0x40020000, "uart": "usart2"}
_pwm_last = {}
_tone_last = [0]


def _now_us():
    return _m.ElapsedVirtualTime.TimeElapsed.TotalMicroseconds


def _emit(s):
    _q.Enqueue(s)


def _port_base(port):
    return _cfg["port_base"] + 0x400 * _PORTS.index(port)


def _mode(port, pin):
    """0 = vào, 1 = ra, 2 = AF, 3 = analog (như MODER của F4)."""
    if _cfg.get("fam") == "f1":                      # CRL/CRH: 4 bit mỗi chân = CNF[1:0] MODE[1:0]
        r = (_sb.ReadDoubleWord(_port_base(port) + (0 if pin < 8 else 4)) >> (4 * (pin % 8))) & 0xF
        if r & 3 == 0:
            return 3 if r == 0 else 0
        return 2 if r & 0x8 else 1
    return (_sb.ReadDoubleWord(_port_base(port)) >> (2 * pin)) & 3


def _odr(port):
    return _sb.ReadDoubleWord(_port_base(port) + _ODR.get(_cfg.get("fam"), 0x14))


_led_last = {}                        # idx -> mức đã báo (hook đổi mức hoặc _led_poll)


def _make_hook(idx, port, pin):
    def hook(state):
        if _mode(port, pin) != 1:      # chỉ báo khi chân đang là OUTPUT (AF/PWM tính riêng)
            return
        _led_last[idx] = 1 if state else 0
        _emit('{"type":"gpio","pin":%d,"val":%d,"us":%d}' % (idx, 1 if state else 0, _now_us()))
    return Action[bool](hook)


def _led_poll():
    """F5: ghi ODR TRƯỚC rồi mới HAL_GPIO_Init thành output (VD relay kích mức thấp: PB5 = 1 rồi Init) thì chân lên
    mức 1 mà model GPIO không phát sự kiện đổi mức. Mỗi lần drain so ODR với mức đã báo, khác thì báo bù."""
    for idx, (port, pin) in enumerate(_cfg.get("leds") or []):
        if port == "-" or _mode(port, pin) != 1:
            continue
        v = (_odr(port) >> pin) & 1
        if _led_last.get(idx, 0) != v:
            _led_last[idx] = v
            _emit('{"type":"gpio","pin":%d,"val":%d,"us":%d}' % (idx, v, _now_us()))


def _make_uart_hook(name="usart2"):
    def hook(b):
        if _cfg.get("uart", "usart2") == name:
            _emit('{"type":"_uart","b":%d,"us":%d}' % (b, _now_us()))
    return Action[System.Byte](hook)


def vhal_setup(uart_name, timers, fam="f4", afmap=None):
    """Phần không phụ thuộc đấu dây (pool làm trước). timers: {"TIM2": (base, apb2)} cho PWM/tone.
    fam: "f4" | "l4" (địa chỉ GPIO, cây clock RCC); afmap: {(cổng, chân, AF): (timer, kênh)} thay _AFMAP."""
    _cfg["timers"] = timers
    _cfg["fam"] = fam
    _cfg["port_base"] = _PORT_BASE[fam]
    if afmap is not None:
        _AFMAP.clear()
        _AFMAP.update(afmap)
    _cfg["leds"] = []
    _cfg["buzzer"] = None
    _cfg["oled"] = None
    _cfg["uart"] = uart_name
    _cfg["uart_hooked"] = set([uart_name])
    u = _m["sysbus." + uart_name]
    u.CharReceived += _make_uart_hook(uart_name)
    _clock_sync()
    print("VHE_OK")


def vhal_uart(name):
    """Serial Monitor nối UART `name` (đấu dây `serial`, PROJECT_SPEC 15.3) thay cho mặc định USART2.
    Pool đã móc usart2 sẵn; UART khác móc thêm ở đây, chỉ UART đang chọn mới được xuất ra."""
    _cfg["uart"] = name
    if name not in _cfg["uart_hooked"]:
        _cfg["uart_hooked"].add(name)
        _m["sysbus." + name].CharReceived += _make_uart_hook(name)
    print("VHE_OK")


def vhal_wire(leds, tm, buzzer, oled, lcd=None, servo=None, rgb=None):
    """Gắn chân theo đấu dây (PROJECT_SPEC 13.5), gọi một lần sau khi runner nhận instance.
    leds: [(port, pin)]; tm: ((port, pin) CLK, (port, pin) DIO) hoặc None; buzzer: (port, pin) hoặc None;
    oled: tên thiết bị trong platform (VD "sysbus.i2c1.oled") hoặc None."""
    _cfg["leds"] = leds
    for idx, (port, pin) in enumerate(leds):
        if port == "-":                  # P2c: LED trên chân mở rộng, do mô hình MCP/PCA báo
            continue
        _m["sysbus.gpioPort" + port].Connections[pin].AddStateChangedHook(_make_hook(idx, port, pin))
    if tm:
        clk, dio = tm
        _tm["pins"] = (clk, dio)
        _tm["lv"] = {clk: 1, dio: 1}
        for pp in (clk, dio):
            _m["sysbus.gpioPort" + pp[0]].Connections[pp[1]].AddStateChangedHook(_make_tm_hook(pp[0], pp[1]))
    _cfg["buzzer"] = buzzer
    _cfg["servo"] = servo or []
    _cfg["rgb"] = rgb                    # ([(port, pin) R, G, B], common_anode) hoặc None
    for key, name in (("oled", oled), ("lcd", lcd)):
        try:
            _cfg[key] = _m[name] if name else None
        except Exception:
            _cfg[key] = None
    print("VHE_OK")


# ---------------- TM1637 (port từ vhal_tm1637_lines) ----------------
_tm = {"clk": 1, "dio": 1, "eff": 1, "in": 0, "bit": 0, "cur": 0, "ack": 0, "frame": [], "disp": [0] * 6,
       "on": 0, "fixed": 0, "last": None, "lv": {}, "pins": None}


def _make_tm_hook(port, pin):
    def hook(state):
        _tm_line(port, pin, state)
    return Action[bool](hook)


def _tm_line(port, pin, state):
    # chân OUTPUT open-drain/push-pull: mức = ODR; chân INPUT: thả nổi -> kéo lên = 1
    _tm["lv"][(port, pin)] = (1 if state else 0) if _mode(port, pin) == 1 else 1
    clk, dio = _tm["pins"]
    _tm_lines(_tm["lv"][clk], _tm["lv"][dio])


def _tm_frame_done():
    f = _tm["frame"]
    if not f:
        return
    b0 = f[0]
    if b0 & 0xC0 == 0x40:
        _tm["fixed"] = 1 if b0 & 0x04 else 0
        return
    if b0 & 0xC0 == 0xC0:
        a = b0 & 0x0F
        for v in f[1:]:
            if a < 6:
                _tm["disp"][a] = v
            if not _tm["fixed"]:
                a += 1
    elif b0 & 0xC0 == 0x80:
        _tm["on"] = 1 if b0 & 0x08 else 0
    else:
        return
    data = "".join("%02x" % x for x in _tm["disp"][:4])
    if _tm["last"] != (data, _tm["on"]):
        _tm["last"] = (data, _tm["on"])
        _emit('{"type":"seg7","data":"%s","on":%d,"us":%d}' % (data, _tm["on"], _now_us()))


def _tm_lines(clk, dio):
    t = _tm
    prev_clk, prev_eff = t["clk"], t["eff"]
    if clk != prev_clk:
        if not clk:
            if t["ack"]:
                t["ack"] = 0
            elif t["in"] and t["bit"] == 8:
                t["ack"] = 1
        elif t["in"]:
            if t["ack"]:
                if len(t["frame"]) < 16:
                    t["frame"].append(t["cur"])
                t["cur"] = 0
                t["bit"] = 0
            elif t["bit"] < 8:
                if prev_eff:
                    t["cur"] |= 1 << t["bit"]
                t["bit"] += 1
        t["clk"] = clk
    t["dio"] = dio
    t["eff"] = 1 if (dio and not t["ack"]) else 0
    if t["clk"] and clk == prev_clk and t["eff"] != prev_eff:
        if not t["eff"]:
            t["in"] = 1
            t["frame"] = []
            t["bit"] = 0
            t["cur"] = 0
        elif t["in"]:
            t["in"] = 0
            _tm_frame_done()


def vhal_uart_rx(codes):
    u = _m["sysbus." + _cfg.get("uart", "usart2")]
    for c in codes:
        u.WriteChar(c)


def _af(port, pin):
    if _cfg.get("fam") == "f1":                      # F1 không có số AF trên chân (remap ở AFIO)
        return 0
    base = _port_base(port)
    reg = _sb.ReadDoubleWord(base + (0x20 if pin < 8 else 0x24))
    return (reg >> (4 * (pin % 8))) & 0xF


# (cổng, chân, AF) -> (timer, kênh): khớp boards/gen_pins.py (STM32_TIM)
_AFMAP = {
    ("A", 0, 1): ("TIM2", 1), ("A", 0, 2): ("TIM5", 1), ("A", 1, 1): ("TIM2", 2), ("A", 1, 2): ("TIM5", 2),
    ("A", 5, 1): ("TIM2", 1), ("A", 6, 2): ("TIM3", 1), ("A", 6, 9): ("TIM13", 1),
    ("A", 7, 2): ("TIM3", 2), ("A", 7, 9): ("TIM14", 1),
    ("A", 8, 1): ("TIM1", 1), ("A", 9, 1): ("TIM1", 2), ("A", 10, 1): ("TIM1", 3), ("A", 11, 1): ("TIM1", 4),
    ("A", 15, 1): ("TIM2", 1),
    ("B", 0, 2): ("TIM3", 3), ("B", 1, 2): ("TIM3", 4), ("B", 3, 1): ("TIM2", 2),
    ("B", 4, 2): ("TIM3", 1), ("B", 5, 2): ("TIM3", 2), ("B", 6, 2): ("TIM4", 1), ("B", 7, 2): ("TIM4", 2),
    ("B", 8, 2): ("TIM4", 3), ("B", 8, 3): ("TIM10", 1), ("B", 9, 2): ("TIM4", 4), ("B", 9, 3): ("TIM11", 1),
    ("B", 10, 1): ("TIM2", 3), ("B", 14, 9): ("TIM12", 1), ("B", 15, 9): ("TIM12", 2),
    ("C", 6, 2): ("TIM3", 1), ("C", 6, 3): ("TIM8", 1), ("C", 7, 2): ("TIM3", 2), ("C", 7, 3): ("TIM8", 2),
    ("C", 8, 2): ("TIM3", 3), ("C", 8, 3): ("TIM8", 3), ("C", 9, 2): ("TIM3", 4), ("C", 9, 3): ("TIM8", 4),
    # M1 (36.2): cổng D/E của STM32F407 (gói 100 chân); PA2/PA3/PB11 có trên F407
    ("D", 12, 2): ("TIM4", 1), ("D", 13, 2): ("TIM4", 2), ("D", 14, 2): ("TIM4", 3), ("D", 15, 2): ("TIM4", 4),
    ("E", 9, 1): ("TIM1", 1), ("E", 11, 1): ("TIM1", 2), ("E", 13, 1): ("TIM1", 3), ("E", 14, 1): ("TIM1", 4),
    ("E", 5, 3): ("TIM9", 1), ("E", 6, 3): ("TIM9", 2), ("A", 2, 1): ("TIM2", 3), ("A", 3, 1): ("TIM2", 4),
    ("A", 2, 2): ("TIM5", 3), ("A", 3, 2): ("TIM5", 4), ("A", 2, 3): ("TIM9", 1), ("A", 3, 3): ("TIM9", 2),
    ("B", 11, 1): ("TIM2", 4),
}


def _pin_timer(port, pin):
    """(timer, kênh) đang xuất ra chân (chế độ AF), hoặc None."""
    if _mode(port, pin) != 2:
        return None
    key = (port, pin, _af(port, pin))
    t = _AFMAP.get(key)
    return t if t and t[0] in _cfg["timers"] else None


def _tim_state(name, ch):
    base, apb2 = _cfg["timers"][name]
    clk = _clk["apb2t"] if apb2 else _clk["apb1t"]
    cr1 = _sb.ReadDoubleWord(base + 0x00)
    ccer = _sb.ReadDoubleWord(base + 0x20)
    psc = _sb.ReadDoubleWord(base + 0x28)
    arr = _sb.ReadDoubleWord(base + 0x2C)
    ccr = _sb.ReadDoubleWord(base + 0x34 + 4 * (ch - 1))
    on = (cr1 & 1) and (ccer >> (4 * (ch - 1))) & 1
    return on, psc, arr, ccr, clk


def _poll_pwm():
    for idx, (port, pin) in enumerate(_cfg["leds"]):
        if port == "-":
            continue
        duty = None
        t = _pin_timer(port, pin)
        if t:
            on, psc, arr, ccr, clk = _tim_state(*t)
            duty = 0 if not on else min(255, int(round(255.0 * min(ccr, arr + 1) / (arr + 1))))
        if duty is not None and _pwm_last.get(idx) != duty:
            _pwm_last[idx] = duty
            _emit('{"type":"pwm","pin":%d,"duty":%d,"us":%d}' % (idx, duty, _now_us()))
        elif duty is None and idx in _pwm_last:
            del _pwm_last[idx]
    # Servo: độ rộng xung (µs) = CCR × (PSC+1) / f_TIM
    for idx, (port, pin) in enumerate(_cfg.get("servo") or []):
        if port == "-":                  # P2c: servo trên PCA9685
            continue
        us = 0
        t = _pin_timer(port, pin)
        if t:
            on, psc, arr, ccr, clk = _tim_state(*t)
            if on and clk:
                us = int(round(min(ccr, arr + 1) * (psc + 1) * 1000000.0 / clk))
        key = ("servo", idx)
        if _pwm_last.get(key) is None or abs(_pwm_last[key] - us) >= 2 or (us == 0) != (_pwm_last[key] == 0):
            _pwm_last[key] = us
            _emit('{"type":"servo","id":%d,"us":%d,"us_t":%d}' % (idx, us, _now_us()))
    # LED RGB: PWM (duty) hoặc mức số (ODR) mỗi kênh
    if _cfg.get("rgb"):
        pins, ca = _cfg["rgb"]
        val = []
        for port, pin in pins:
            t = _pin_timer(port, pin)
            if t:
                on, psc, arr, ccr, clk = _tim_state(*t)
                v = 0 if not on else min(255, int(round(255.0 * min(ccr, arr + 1) / (arr + 1))))
            elif _mode(port, pin) == 1:
                v = 255 if (_odr(port) >> pin) & 1 else 0
            else:
                v = 0
            val.append(255 - v if ca else v)
        if _pwm_last.get("rgb") != val:
            _pwm_last["rgb"] = val
            _emit('{"type":"rgb","r":%d,"g":%d,"b":%d,"us":%d}' % (val[0], val[1], val[2], _now_us()))
    freq = 0
    t = _pin_timer(*_cfg["buzzer"]) if _cfg.get("buzzer") else None
    if t:
        on, psc, arr, ccr, clk = _tim_state(*t)
        if on and ccr > 0:
            freq = int(round(float(clk) / ((psc + 1) * (arr + 1))))
    if freq != _tone_last[0]:
        _tone_last[0] = freq
        _emit('{"type":"tone","freq":%d,"us":%d}' % (freq, _now_us()))


# ---------------- Cây clock RCC -> tần số SysTick / timer ----------------
# Renode không suy tần số timer từ RCC; ta đọc RCC (CFGR/PLLCFGR) như HAL_RCC_GetSysClockFreq và
# đặt lại nvic.Frequency + timerN.Frequency khi firmware đổi clock (VD bài không gọi SystemClock_Config
# chạy ở HSI 16 MHz, bài CubeMX chạy PLL 180 MHz).
_APB1_TIMERS = (2, 3, 4, 5, 6, 7, 12, 13, 14)
_APB2_TIMERS = (1, 8, 9, 10, 11)
_clk = {"key": None, "apb1t": 16000000, "apb2t": 16000000}
_AHB_DIV = {8: 2, 9: 4, 10: 8, 11: 16, 12: 64, 13: 128, 14: 256, 15: 512}


def _set_freq(name, hz):
    try:
        _m["sysbus." + name].Frequency = hz
    except Exception:
        pass


# STM32L4 (RM0351 6.4): RCC @0x40021000. SW/SWS = MSI|HSI16|HSE|PLL; PLL = nguồn / M × N / R.
_L4_APB1_TIMERS = (2, 3, 4, 5, 6, 7)
_L4_APB2_TIMERS = (1, 8, 15, 16, 17)
_MSI_HZ = (100000, 200000, 400000, 800000, 1000000, 2000000, 4000000, 8000000, 16000000, 24000000,
           32000000, 48000000)


def _clock_sync_l4():
    cr = _sb.ReadDoubleWord(0x40021000)
    cfgr = _sb.ReadDoubleWord(0x40021008)
    pll = _sb.ReadDoubleWord(0x4002100C)
    csr = _sb.ReadDoubleWord(0x40021094)
    key = (cr & 0xF8, cfgr & 0x3FFF, pll, csr & 0xF00)
    if key == _clk["key"]:
        return
    _clk["key"] = key
    rng = (cr >> 4) & 0xF if cr & 0x8 else (csr >> 8) & 0xF       # MSIRGSEL: CR hay CSR (sau reset: 6 = 4 MHz)
    msi = _MSI_HZ[rng] if rng < len(_MSI_HZ) else 4000000
    sws = (cfgr >> 2) & 3
    if sws == 3:
        src = (0, msi, 16000000, 8000000)[pll & 3]
        m_ = ((pll >> 4) & 7) + 1
        n_ = (pll >> 8) & 0x7F
        r_ = (((pll >> 25) & 3) + 1) * 2
        sysclk = src // m_ * n_ // r_
    elif sws == 2:
        sysclk = 8000000                  # HSE trên Nucleo = MCO 8 MHz của ST-LINK
    elif sws == 1:
        sysclk = 16000000
    else:
        sysclk = msi
    hclk = sysclk // _AHB_DIV.get((cfgr >> 4) & 0xF, 1)
    pp1, pp2 = (cfgr >> 8) & 7, (cfgr >> 11) & 7
    d1 = 1 if pp1 < 4 else 2 ** (pp1 - 3)
    d2 = 1 if pp2 < 4 else 2 ** (pp2 - 3)
    _clk["apb1t"] = hclk // d1 * (1 if d1 == 1 else 2)
    _clk["apb2t"] = hclk // d2 * (1 if d2 == 1 else 2)
    _clk["apb1"], _clk["apb2"] = hclk // d1, hclk // d2       # P4.0: PCLK cho tốc độ SPI (BR)
    _set_freq("nvic", hclk)
    for t in _L4_APB1_TIMERS:
        _set_freq("timer%d" % t, _clk["apb1t"])
    for t in _L4_APB2_TIMERS:
        _set_freq("timer%d" % t, _clk["apb2t"])


_F1_APB1_TIMERS = (2, 3, 4)
_F1_APB2_TIMERS = (1,)


def _clock_sync_f1():
    """F1 (RM0008 7.3.2): SWS = HSI 8 / HSE 8 / PLL; PLL = (HSE / (1 + PLLXTPRE) | HSI / 2) × (PLLMUL + 2)."""
    cfgr = _sb.ReadDoubleWord(0x40021004)
    key = cfgr & 0x3FFFFC
    if key == _clk["key"]:
        return
    _clk["key"] = key
    sws = (cfgr >> 2) & 3
    if sws == 2:
        src = (8000000 // (2 if (cfgr >> 17) & 1 else 1)) if (cfgr >> 16) & 1 else 4000000
        sysclk = src * min(16, ((cfgr >> 18) & 0xF) + 2)
    else:
        sysclk = 8000000
    hclk = sysclk // _AHB_DIV.get((cfgr >> 4) & 0xF, 1)
    pp1, pp2 = (cfgr >> 8) & 7, (cfgr >> 11) & 7
    d1 = 1 if pp1 < 4 else 2 ** (pp1 - 3)
    d2 = 1 if pp2 < 4 else 2 ** (pp2 - 3)
    _clk["apb1t"] = hclk // d1 * (1 if d1 == 1 else 2)
    _clk["apb2t"] = hclk // d2 * (1 if d2 == 1 else 2)
    _clk["apb1"], _clk["apb2"] = hclk // d1, hclk // d2       # P4.0: PCLK cho tốc độ SPI (BR)
    _set_freq("nvic", hclk)
    for t in _F1_APB1_TIMERS:
        _set_freq("timer%d" % t, _clk["apb1t"])
    for t in _F1_APB2_TIMERS:
        _set_freq("timer%d" % t, _clk["apb2t"])


# M5 (40.4): STM32G0 (RM0444 5.4). RCC @0x40021000. SWS (CFGR bit 3..5) = HSISYS | HSE | PLLRCLK | LSI | LSE;
# HSISYS = HSI16 / HSIDIV (CR bit 11..13); PLL = nguồn / (M+1) × N / (R+1). Mọi timer ở APB (TIMPCLK = PCLK × 1|2).
_G0_TIMERS = (1, 2, 3, 6, 7, 14, 15, 16, 17)


def _clock_sync_g0():
    cr = _sb.ReadDoubleWord(0x40021000)
    cfgr = _sb.ReadDoubleWord(0x40021008)
    pll = _sb.ReadDoubleWord(0x4002100C)
    key = (cr & 0x3800, cfgr & 0x7FFF, pll)
    if key == _clk["key"]:
        return
    _clk["key"] = key
    sws = (cfgr >> 3) & 7
    if sws == 2:
        src = 8000000 if pll & 3 == 3 else 16000000
        m_ = ((pll >> 4) & 7) + 1
        n_ = (pll >> 8) & 0x7F
        r_ = ((pll >> 29) & 7) + 1
        sysclk = src // m_ * n_ // r_
    elif sws == 1:
        sysclk = 8000000                  # HSE = MCO 8 MHz của ST-LINK
    elif sws in (3, 4):
        sysclk = 32000
    else:
        sysclk = 16000000 >> ((cr >> 11) & 7)
    hclk = sysclk // _AHB_DIV.get((cfgr >> 8) & 0xF, 1)
    pp = (cfgr >> 12) & 7
    d = 1 if pp < 4 else 2 ** (pp - 3)
    _clk["apb1t"] = _clk["apb2t"] = hclk // d * (1 if d == 1 else 2)
    _set_freq("nvic", hclk)
    for name in ("usart1", "usart2"):
        _set_freq(name, hclk // d)
    for t in _G0_TIMERS:
        _set_freq("timer%d" % t, _clk["apb1t"])


# M5 (40.4): STM32G4 (RM0440 7.4). Như L4 nhưng không có MSI: SWS 1 = HSI16, 2 = HSE (thạch anh 24 MHz trên
# NUCLEO-G4), 3 = PLL; PLL = nguồn / (M+1, bit 4..7) × N / R.
def _clock_sync_g4():
    cfgr = _sb.ReadDoubleWord(0x40021008)
    pll = _sb.ReadDoubleWord(0x4002100C)
    key = (cfgr & 0x3FFF, pll)
    if key == _clk["key"]:
        return
    _clk["key"] = key
    sws = (cfgr >> 2) & 3
    if sws == 3:
        src = 24000000 if pll & 3 == 3 else 16000000
        m_ = ((pll >> 4) & 0xF) + 1
        n_ = (pll >> 8) & 0x7F
        r_ = (((pll >> 25) & 3) + 1) * 2
        sysclk = src // m_ * n_ // r_
    elif sws == 2:
        sysclk = 24000000
    else:
        sysclk = 16000000
    hclk = sysclk // _AHB_DIV.get((cfgr >> 4) & 0xF, 1)
    pp1, pp2 = (cfgr >> 8) & 7, (cfgr >> 11) & 7
    d1 = 1 if pp1 < 4 else 2 ** (pp1 - 3)
    d2 = 1 if pp2 < 4 else 2 ** (pp2 - 3)
    _clk["apb1t"] = hclk // d1 * (1 if d1 == 1 else 2)
    _clk["apb2t"] = hclk // d2 * (1 if d2 == 1 else 2)
    _clk["apb1"], _clk["apb2"] = hclk // d1, hclk // d2       # P4.0: PCLK cho tốc độ SPI (BR)
    _set_freq("nvic", hclk)
    for t in _L4_APB1_TIMERS:
        _set_freq("timer%d" % t, _clk["apb1t"])
    for t in _L4_APB2_TIMERS:
        _set_freq("timer%d" % t, _clk["apb2t"])


# M6 (41): STM32H743 (RM0433 8.7). RCC @0x58024400. SWS (CFGR bit 3..5) = HSI | CSI | HSE | PLL1;
# HSI = 64 MHz >> HSIDIV (CR bit 3..4); PLL1 = nguồn (PLLCKSELR PLLSRC) / DIVM1 × (DIVN1+1) / (DIVP1+1).
# CPU = SYSCLK / D1CPRE (D1CFGR 8..11), HCLK = CPU / HPRE (0..3); PCLK1 = HCLK / D2PPRE1 (D2CFGR 4..6),
# PCLK2 = HCLK / D2PPRE2 (8..10); timer APB = PCLK × 2 khi bộ chia > 1 (TIMPRE = 0).
_H7_APB1_TIMERS = (2, 3, 4, 5, 6, 7, 12, 13, 14)
_H7_APB2_TIMERS = (1, 8, 15, 16, 17)
_H7_APB_DIV = {4: 2, 5: 4, 6: 8, 7: 16}


def _clock_sync_h7():
    base = 0x58024400
    cr = _sb.ReadDoubleWord(base + 0x00)
    cfgr = _sb.ReadDoubleWord(base + 0x10)
    d1 = _sb.ReadDoubleWord(base + 0x18)
    d2 = _sb.ReadDoubleWord(base + 0x1C)
    sel = _sb.ReadDoubleWord(base + 0x28)
    div = _sb.ReadDoubleWord(base + 0x30)
    key = (cr & 0x18, cfgr & 0x3F, d1 & 0xF7F, d2 & 0x770, sel & 0x3F3, div)
    if key == _clk["key"]:
        return
    _clk["key"] = key
    hsi = 64000000 >> ((cr >> 3) & 3)
    sws = (cfgr >> 3) & 7
    if sws == 3:
        src = (hsi, 4000000, 8000000, 0)[sel & 3]
        m_ = (sel >> 4) & 0x3F or 1
        n_ = (div & 0x1FF) + 1
        p_ = ((div >> 9) & 0x7F) + 1
        sysclk = src // m_ * n_ // p_
    elif sws == 2:
        sysclk = 8000000                  # HSE = MCO 8 MHz của ST-LINK
    elif sws == 1:
        sysclk = 4000000                  # CSI
    else:
        sysclk = hsi
    core = sysclk // _AHB_DIV.get((d1 >> 8) & 0xF, 1)
    hclk = core // _AHB_DIV.get(d1 & 0xF, 1)
    p1 = _H7_APB_DIV.get((d2 >> 4) & 7, 1)
    p2 = _H7_APB_DIV.get((d2 >> 8) & 7, 1)
    _clk["apb1t"] = hclk // p1 * (1 if p1 == 1 else 2)
    _clk["apb2t"] = hclk // p2 * (1 if p2 == 1 else 2)
    _set_freq("nvic", core)
    for t in _H7_APB1_TIMERS:
        _set_freq("timer%d" % t, _clk["apb1t"])
    for t in _H7_APB2_TIMERS:
        _set_freq("timer%d" % t, _clk["apb2t"])
    for name in ("usart2", "usart3", "uart4", "uart5", "uart7", "uart8"):
        _set_freq(name, hclk // p1)
    for name in ("usart1", "usart6"):
        _set_freq(name, hclk // p2)


def _clock_sync():
    if _cfg.get("fam") == "h7":
        return _clock_sync_h7()
    if _cfg.get("fam") == "g4":
        return _clock_sync_g4()
    if _cfg.get("fam") == "l4":
        return _clock_sync_l4()
    if _cfg.get("fam") == "g0":
        return _clock_sync_g0()
    if _cfg.get("fam") == "f1":
        return _clock_sync_f1()
    pll = _sb.ReadDoubleWord(0x40023804)
    cfgr = _sb.ReadDoubleWord(0x40023808)
    key = (pll, cfgr & 0xFFFC)
    if key == _clk["key"]:
        return
    _clk["key"] = key
    sws = (cfgr >> 2) & 3
    if sws == 2:
        src = 8000000 if (pll >> 22) & 1 else 16000000
        m_ = pll & 0x3F or 1
        n_ = (pll >> 6) & 0x1FF
        p_ = (((pll >> 16) & 3) + 1) * 2
        sysclk = src // m_ * n_ // p_
    elif sws == 1:
        sysclk = 8000000                  # HSE trên Nucleo = MCO 8 MHz của ST-LINK
    else:
        sysclk = 16000000
    hclk = sysclk // _AHB_DIV.get((cfgr >> 4) & 0xF, 1)
    pp1, pp2 = (cfgr >> 10) & 7, (cfgr >> 13) & 7
    d1 = 1 if pp1 < 4 else 2 ** (pp1 - 3)
    d2 = 1 if pp2 < 4 else 2 ** (pp2 - 3)
    _clk["apb1t"] = hclk // d1 * (1 if d1 == 1 else 2)
    _clk["apb2t"] = hclk // d2 * (1 if d2 == 1 else 2)
    _clk["apb1"], _clk["apb2"] = hclk // d1, hclk // d2       # P4.0: PCLK cho tốc độ SPI (BR)
    _set_freq("nvic", hclk)
    for t in _APB1_TIMERS:
        _set_freq("timer%d" % t, _clk["apb1t"])
    for t in _APB2_TIMERS:
        _set_freq("timer%d" % t, _clk["apb2t"])


# ---------------- ADC1 + DMA (bù cho model DMA của Renode) ----------------
# STM32DMA của Renode chép một lần lúc bật stream rồi dừng (không chạy vòng), nên mảng đích của
# HAL_ADC_Start_DMA luôn là 0. Mỗi lần drain: nếu ADC1 ở chế độ DMA và một stream DMA2 đang trỏ vào
# ADC1->DR, ghi giá trị các kênh theo thứ tự quét (SQR) vào bộ nhớ đích. Không phát callback DMA.
_adc_val = {}
_ADC1_DR = 0x4001204C


def vhal_adc_set(ch, v):
    _adc_val[ch] = v


def _adc_dma():
    if _cfg.get("fam") != "f4":            # bù DMA chỉ cho ADC1/DMA2 của F4
        return
    cr2 = _sb.ReadDoubleWord(0x40012008)
    if not (cr2 & 1 and cr2 & 0x100):
        return
    sqr1, sqr2, sqr3 = (_sb.ReadDoubleWord(0x4001202C), _sb.ReadDoubleWord(0x40012030),
                        _sb.ReadDoubleWord(0x40012034))
    n = ((sqr1 >> 20) & 0xF) + 1
    seq = [((sqr3, sqr2, sqr1)[i // 6] >> (5 * (i % 6))) & 0x1F for i in range(n)]
    for s in (0, 4):
        base = 0x40026410 + 0x18 * s
        cr = _sb.ReadDoubleWord(base)
        if not cr & 1 or _sb.ReadDoubleWord(base + 8) != _ADC1_DR:
            continue
        dst = _sb.ReadDoubleWord(base + 0xC)
        word = (cr >> 13) & 3 == 2
        for i, ch in enumerate(seq):
            v = _adc_val.get(ch, 0)
            if word:
                _sb.WriteDoubleWord(dst + 4 * i, v)
            else:
                _sb.WriteWord(dst + 2 * i, v)


def vhal_p2c(mcp, pca):
    """P2c (34.5): tên thiết bị MCP23017 / PCA9685 trong platform (VD "sysbus.i2c1.mcp23017") hoặc None."""
    _cfg["p2c"] = [d for d in (_m[mcp] if mcp else None, _m[pca] if pca else None) if d is not None]
    print("VHE_OK")


def _p2c_drain():
    for d in _cfg.get("p2c") or []:
        s = d.TakeEvents()
        for e in s.split(";"):
            if not e:
                continue
            f = e.split(",")
            if f[0] == "m":
                _emit('{"type":"_mcp","v":%s,"us":%s}' % (f[2], f[1]))
            else:
                _emit('{"type":"_pca","ch":%s,"v":%s,"us":%s}' % (f[2], f[3], f[1]))


def vhal_drain():
    _clock_sync()
    _p2c_drain()
    _led_poll()
    if _F6["mot"] or _F6["stp"]:
        _f6_drain()
    _poll_pwm()
    _adc_dma()
    _ds3231_drain()
    if _spi["dev"] is not None:
        _spi_drain()
    if _hx:
        _anchor()
    if _cfg.get("lcd") is not None:
        st = _cfg["lcd"].TakeStateHex()
        if st:
            p = st.split("|")
            n = len(p) - 6                           # F5: 2 hàng (1602) hoặc 4 hàng (2004)
            rows = ",".join('"%s"' % x for x in p[:n])
            cols = ',"cols":20' if n == 4 else ""
            _emit('{"type":"lcd","rows":[%s]%s,"cgram":"%s","bl":%s,"on":%s,"cursor":[%s,%s,%s],"us":%d}'
                  % (rows, cols, p[n], p[n + 1], p[n + 2], p[n + 3], p[n + 4], p[n + 5], _now_us()))
    if _cfg.get("oled") is not None:
        fr = _cfg["oled"].TakeFrameHex()
        if fr:
            _emit('{"type":"oled","w":128,"h":64,"layout":"row_major_msb","data":"%s","us":%d}' % (fr, _now_us()))
    out = []
    ok, s = _q.TryDequeue()
    while ok:
        out.append("VHE " + s)
        ok, s = _q.TryDequeue()
    out.append("VHE_END %d" % _now_us())
    print("\n".join(out))


# ---------------- DHT11/22 + HC-SR04 (E2): mức chân theo thời gian ảo ----------------
# Port từ src/vhal_devices.c (vd_dht_*, vd_sr04_*), cùng số liệu với native/QEMU.
# Đầu vào: hook SAU khi đọc IDR của cổng GPIO -> thay bit DHT/ECHO bằng mức mô hình tính tại đúng thời điểm
# ảo của lần đọc (đo: µs-chính xác, tất định). Đầu ra của MCU: hook đổi trạng thái chân + kiểm lại khi đọc.
_dev = {"dht": None, "sr04": None, "dht_t": 25000, "dht_h": 60000, "mm": 1000, "ports": {}}


def _round_div(v, d):
    return (v + d // 2) // d if v >= 0 else -((-v + d // 2) // d)


def _dht_bytes(typ, temp_mc, hum_mpct):
    h10, t10 = _round_div(hum_mpct, 100), _round_div(temp_mc, 100)
    at = -t10 if t10 < 0 else t10
    if typ == 11:
        b = [h10 // 10, h10 % 10, at // 10, (at % 10) | (0x80 if t10 < 0 else 0)]
    else:
        b = [(h10 >> 8) & 0xFF, h10 & 0xFF, ((at >> 8) & 0x7F) | (0x80 if t10 < 0 else 0), at & 0xFF]
    return b + [sum(b) & 0xFF]


def _dht_mcu(low, now):
    d = _dev["dht"]
    if low:
        if not d["mcu_low"]:
            d["mcu_low"], d["low_since"], d["active"] = 1, now, 0
        return
    if not d["mcu_low"]:
        return
    d["mcu_low"] = 0
    # tín hiệu bắt đầu: DHT22 >= 1 ms, DHT11 >= 18 ms; chấp nhận 80 %
    if now - d["low_since"] < (14400 if d["type"] == 11 else 800):
        return
    b = _dht_bytes(d["type"], _dev["dht_t"], _dev["dht_h"])
    t, e = 30, []                        # cảm biến chờ 20..40 µs rồi kéo xuống
    e.append(t); t += 80                 # -> 0
    e.append(t); t += 80                 # -> 1
    for i in range(40):
        bit = (b[i // 8] >> (7 - i % 8)) & 1
        e.append(t); t += 50             # -> 0: 50 µs mở đầu mỗi bit
        e.append(t); t += 70 if bit else 26   # -> 1: 26 µs = bit 0, 70 µs = bit 1
    e.append(t); t += 50                 # -> 0: 50 µs kết thúc
    e.append(t)                          # -> 1: nhả dây
    d["edge"], d["i"], d["t0"], d["active"] = e, 0, now, 1


def _dht_level(now):
    d = _dev["dht"]
    if not d["active"]:
        return 1
    dt, e, i = now - d["t0"], d["edge"], d["i"]
    while i < len(e) and dt >= e[i]:
        i += 1
    d["i"] = i
    if i >= len(e):
        d["active"] = 0
    return 1 - (i & 1)


def _dht_sync(now):
    """MCU đang kéo dây DHT xuống? (chân OUTPUT mức 0; đổi chế độ không phát hook nên kiểm cả khi đọc)"""
    d = _dev["dht"]
    port, pin = d["pin"]
    low = _mode(port, pin) == 1 and not (_odr(port) >> pin) & 1
    _dht_mcu(1 if low else 0, now)
    return low


def _sr04_trig(level, now):
    s = _dev["sr04"]
    if level and not s["trig"]:
        s["trig"], s["rise"] = 1, now
    elif not level and s["trig"]:
        s["trig"] = 0
        if now - s["rise"] >= 8 and now >= s["end"]:           # như vhal_devices.c: >= 8 µs; đang đo dở thì bỏ qua
            mm = _dev["mm"]
            width = (mm * 583 + 50) // 100 if mm > 0 else 38000
            s["start"] = now + 460                                # 8 xung 40 kHz + xử lý
            s["end"] = s["start"] + width


def _make_trig_hook(port, pin):
    def hook(state):
        if _mode(port, pin) == 1:
            _sr04_trig(1 if state else 0, _now_us())
    return Action[bool](hook)


def _make_dht_hook():
    def hook(state):
        _dht_sync(_now_us())
    return Action[bool](hook)


# ---------------- F6 (PROJECT_SPEC 21.3): port từ vhal_devices.c ----------------
# motor: hỏi mức IN1/IN2 + duty EN lúc drain; stepper / 74HC595: hook đổi mức chân ra; bàn phím: hook đọc IDR;
# encoder: runner đẩy từng cạnh vào chân bằng OnGPIO (ngắt EXTI chạy như nút), không có mô hình ở đây.
_F6 = {"mot": [], "mot_last": {}, "stp": [], "sr": [], "kp": None, "kp_mask": 0}
_PHASES = (0x1, 0x3, 0x2, 0x6, 0x4, 0xC, 0x8, 0x9)


def _out_level(port, pin):
    return 1 if _mode(port, pin) == 1 and (_odr(port) >> pin) & 1 else 0


def _stp_commit(i, now, force_emit=False):
    s = _F6["stp"][i]
    if s["dirty"]:                          # chốt mọi mẫu cuộn đổi, như vd_stepper_coils (vhal_devices.h)
        s["dirty"] = 0
        m = s["mask"]
        if m in _PHASES:
            q = _PHASES.index(m)
            first, s["energized"] = not s["energized"], 1
            d = (q - s["phase"]) % 8
            s["phase"] = q
            if d == 4:                      # nhảy 4 pha: theo chiều đang quay
                s["pos"] += 4 * s["dir"]
            elif d:
                d = d if d <= 3 else d - 8
                s["pos"] += d
                if not first:               # lần cấp điện đầu: rôto nhảy về pha gần nhất, không phải chiều quay
                    s["dir"] = 1 if d > 0 else -1
    if s["pos"] != s["sent"] and (now - s["sent_t"] >= 20000 or force_emit):
        s["sent"], s["sent_t"] = s["pos"], now
        _emit('{"type":"stepper","id":%d,"pos":%d,"deg":%.1f,"us":%d}' % (i, s["pos"], s["pos"] * 360.0 / 4096, now))


def _make_stp_hook(i, k, port, pin):
    def hook(state):
        now = _now_us()
        _stp_commit(i, now)
        s = _F6["stp"][i]
        m = (s["mask"] & ~(1 << k)) | ((1 if state and _mode(port, pin) == 1 else 0) << k)
        if m != s["mask"]:
            s["mask"], s["dirty"], s["t"] = m, 1, now
    return Action[bool](hook)


def _make_sr_hook(i):
    def hook(state):
        r = _F6["sr"][i]
        ds, sh, st = (_out_level(pp[0], pp[1]) for pp in r["pins"])
        old = r["q"]
        if sh and not r["sh"]:
            r["shift"] = ((r["shift"] << 1) | ds) & 0xFF
        if st and not r["st"]:
            r["q"] = r["shift"]
        r["sh"], r["st"] = sh, st
        if r["q"] != old:
            _emit('{"type":"sr595","id":%d,"q":%d,"us":%d}' % (i, r["q"], _now_us()))
    return Action[bool](hook)


def _f6_drain():
    now = _now_us()
    for i in range(len(_F6["stp"])):
        _stp_commit(i, now)
    for i, (in1, in2, en) in enumerate(_F6["mot"]):
        a, b = _out_level(*in1), _out_level(*in2)
        if en is None:
            duty = 255
        else:
            tm = _pin_timer(*en)
            if tm:
                on, psc, arr, ccr, clk = _tim_state(*tm)
                duty = 0 if not on else min(255, int(round(255.0 * min(ccr, arr + 1) / (arr + 1))))
            else:
                duty = 255 * _out_level(*en)
        d = 1 if a and not b else -1 if b and not a else 0
        st = (d, duty if d else 0, 1 if a and b else 0)
        if _F6["mot_last"].get(i) != st:
            _F6["mot_last"][i] = st
            _emit('{"type":"motor","id":%d,"dir":%d,"duty":%d,"brake":%s,"us":%d}'
                  % (i, st[0], st[1], "true" if st[2] else "false", now))


def vhal_kp_set(mask):
    _F6["kp_mask"] = int(mask)
    if _F6["kp"]:
        _m["sysbus.keypad"].SetMask(int(mask))


def _make_idr_hook(port):
    from System import UInt32

    idr = _IDR.get(_cfg.get("fam"), 0x10)

    def hook(val, off):
        if off != idr:
            return val
        now = _now_us()
        v = int(val)
        if port in _ow_idr:                           # P3: DS18B20 (C#) — đã gộp bàn phím / HX711 cùng cổng
            v = int(_ow_idr[port].Invoke(UInt32(v & 0xFFFFFFFF), off))
        elif port in _kp_idr:                         # bàn phím (C#, VhalKeypad) — có thể kèm HX711 cùng cổng
            v = int(_kp_idr[port].Invoke(UInt32(v & 0xFFFFFFFF), off))
        elif any(p == port for p, _ in _hx):            # cùng cổng với DHT/HC-SR04: hook Python gọi thêm HX711
            v = int(_hx_idr[port].Invoke(UInt32(v & 0xFFFFFFFF), off))
        d, s = _dev["dht"], _dev["sr04"]
        if d is not None and d["pin"][0] == port:
            pin = d["pin"][1]
            lv = 0 if _dht_sync(now) else _dht_level(now)
            v = (v & ~(1 << pin)) | (lv << pin)
        if s is not None and s["echo"][0] == port:
            pin = s["echo"][1]
            lv = 1 if s["end"] and s["start"] <= now < s["end"] else 0
            v = (v & ~(1 << pin)) | (lv << pin)
        return UInt32(v & 0xFFFFFFFF)
    return hook


def vhal_wire_dev(dht, sr04, hx711=None, ds3231=None, f6=None):
    """dht: ((port, pin), 11|22) hoặc None; sr04: ((port, pin) TRIG, (port, pin) ECHO) hoặc None.
    hx711 (E4.2): [((port, pin) SCK, (port, pin) DT, scale, offset, rate)]; ds3231: tên thiết bị hoặc None.
    f6 (21.3): {"mot": [(in1, in2, en|None)], "stp": [(4 chân)], "sr": [(ds, sh, st)], "kp": [8 chân] | None}."""
    from System import Func, UInt32, Int64
    ports = set()
    if f6:
        _F6["mot"] = list(f6.get("mot") or [])
        for i, pins in enumerate(f6.get("stp") or []):
            _F6["stp"].append({"mask": 0, "dirty": 0, "t": 0.0, "phase": 0, "pos": 0, "dir": 0, "energized": 0, "sent": 0, "sent_t": -1e9})
            for k, (pp, pn) in enumerate(pins):
                _m["sysbus.gpioPort" + pp].Connections[pn].AddStateChangedHook(_make_stp_hook(i, k, pp, pn))
        for i, pins in enumerate(f6.get("sr") or []):
            _F6["sr"].append({"pins": pins, "shift": 0, "q": 0, "sh": 0, "st": 0})
            for pp, pn in pins:
                _m["sysbus.gpioPort" + pp].Connections[pn].AddStateChangedHook(_make_sr_hook(i))
        if f6.get("kp"):
            _F6["kp"] = list(f6["kp"])
    if hx711:
        dev = _m["sysbus.hx711"]
        _anchor()
        for i, (sck, dt, scale, offset, rate) in enumerate(hx711):
            dev.Configure(i, dt[0], dt[1], float(scale), int(offset), int(rate), _now_us())
            _hx.append(dt)
            _m["sysbus.gpioPort" + sck[0]].Connections[sck[1]].AddStateChangedHook(_make_hx_hook(i, sck[0], sck[1]))
            if dt[0] not in _hx_idr:
                _hx_idr[dt[0]] = dev.IdrHook(dt[0])
    try:
        _cfg["ds3231"] = _m[ds3231] if ds3231 else None
    except Exception:
        _cfg["ds3231"] = None
    if dht:
        (port, pin), typ = dht
        _dev["dht"] = {"pin": (port, pin), "type": typ, "mcu_low": 0, "low_since": 0.0, "active": 0,
                       "edge": [], "i": 0, "t0": 0.0}
        _m["sysbus.gpioPort" + port].Connections[pin].AddStateChangedHook(_make_dht_hook())
        ports.add(port)
    if sr04:
        trig, echo = sr04
        _dev["sr04"] = {"trig": 0, "rise": 0.0, "start": 0.0, "end": 0.0, "echo": echo}
        _m["sysbus.gpioPort" + trig[0]].Connections[trig[1]].AddStateChangedHook(_make_trig_hook(trig[0], trig[1]))
        ports.add(echo[0])
    if _F6["kp"]:                        # bàn phím: mô hình C# (VhalKeypad), hook C# gọi luôn HX711 cùng cổng nếu có
        kpd = _m["sysbus.keypad"]
        fam = _cfg.get("fam")
        kpd.Configure(fam == "f1", _IDR.get(fam, 0x10), _ODR.get(fam, 0x14))
        for pp, pn in _F6["kp"]:
            kpd.AddLine(pp, _port_base(pp), pn)
        kpd.SetMask(0)
        for pp, _ in _F6["kp"]:
            if pp not in _kp_idr:
                _kp_idr[pp] = kpd.IdrHook(pp, _hx_idr.get(pp))
    if f6 and f6.get("ow"):              # P3 (35.4): DS18B20 trên một dây — mô hình + hook C# (VhalOneWire)
        (op, on), n_ow, pu = f6["ow"]
        dev = _m["sysbus.onewire"]
        dev.Configure(_cfg.get("fam") == "f1", _port_base(op), on, _IDR.get(_cfg.get("fam"), 0x10),
                      _ODR.get(_cfg.get("fam"), 0x14), int(n_ow), bool(pu))
        _m["sysbus.gpioPort" + op].Connections[on].AddStateChangedHook(dev.PinHook())
        _sb.SetHookBeforePeripheralWrite[UInt32](_m["sysbus.gpioPort" + op], dev.WriteHook(), None)
        _ow_idr[op] = dev.IdrHook(_kp_idr.get(op) or _hx_idr.get(op))
    for port in ports:                   # một hook cho mỗi cổng, xử lý mọi chân mô hình trên cổng đó
        _sb.SetHookAfterPeripheralRead[UInt32](_m["sysbus.gpioPort" + port],
                                               Func[UInt32, Int64, UInt32](_make_idr_hook(port)), None)
    for port, fn in _ow_idr.items():     # P3: cổng có DS18B20 (đã gộp bàn phím / HX711)
        if port not in ports:
            _sb.SetHookAfterPeripheralRead[UInt32](_m["sysbus.gpioPort" + port], fn, None)
    for port, fn in _kp_idr.items():     # cổng có bàn phím, không có DHT/HC-SR04: hook C# thuần (nhanh)
        if port not in ports and port not in _ow_idr:
            _sb.SetHookAfterPeripheralRead[UInt32](_m["sysbus.gpioPort" + port], fn, None)
    for port, fn in _hx_idr.items():     # cổng chỉ có HX711: hook C# thuần (nhanh)
        if port not in ports and port not in _kp_idr and port not in _ow_idr:
            _sb.SetHookAfterPeripheralRead[UInt32](_m["sysbus.gpioPort" + port], fn, None)
    print("VHE_OK")


def vhal_ds_set(i, mc):
    """P3 (35.3): nhiệt độ môi trường của DS18B20 id i (m°C)."""
    _m["sysbus.onewire"].SetTemp(int(i), int(mc))


def vhal_dht_set(temp_mc, hum_mpct):
    _dev["dht_t"], _dev["dht_h"] = temp_mc, hum_mpct


def vhal_distance_set(mm):
    _dev["mm"] = mm


# ---------------- HX711 (E4.2): port từ vd_hx711_* (src/vhal_devices.c), PROJECT_SPEC 15.4 ----------------
# Renode luôn chạy thời gian ảo nên ngưỡng power-down giữ đúng datasheet: SCK cao > 60 µs.
# Mô hình nằm trong C# (VhalHX711, vhal_i2c.cs); ở đây chỉ móc SCK + mốc đồng hồ.
_hx = []                                             # [(port DT, pin DT)] đã gắn
_hx_idr = {}                                         # port -> Func<uint,long,uint> của C#
_kp_idr = {}                                         # port -> Func<uint,long,uint> của VhalKeypad (đã gộp HX711)
_ow_idr = {}                                         # P3: port -> Func của VhalOneWire (đã gộp bàn phím / HX711)
# Thời gian ảo của máy chỉ nhảy theo quantum (100 µs) nên một xung SCK vắt qua ranh giới quantum trông như
# cao > 60 µs (chip ngủ giữa lần đọc -> số rác). Đồng hồ chính xác cho HX711: mốc (thời gian, số lệnh) lấy
# lúc máy dừng (vhal_drain), cộng số lệnh đã chạy / MIPS, kẹp trong [thời gian đồng bộ, + 1 quantum]
# (CPU ngủ WFI thì số lệnh đứng yên -> rơi về thời gian đồng bộ, không tệ hơn trước).
_clk_anchor = {"t": 0.0, "i": 0, "q": 100.0}


def _anchor():
    c = _m["sysbus.cpu"]
    _clk_anchor["t"] = _now_us()
    _clk_anchor["i"] = c.ExecutedInstructions
    _clk_anchor["mips"] = float(c.PerformanceInMips)
    _clk_anchor["q"] = _m.LocalTimeSource.Quantum.TotalMicroseconds


def _now_precise():
    sync = _now_us()
    c = _m["sysbus.cpu"]
    est = _clk_anchor["t"] + (c.GetCurrentInstructionsCount() - _clk_anchor["i"]) / _clk_anchor.get("mips", 20.0)
    return max(sync, min(est, sync + _clk_anchor["q"]))


def _make_hx_hook(ch, port, pin):
    dev = _m["sysbus.hx711"]

    def hook(state):
        dev.Sck(ch, bool(state and _mode(port, pin) == 1), _now_precise())
    return Action[bool](hook)


def vhal_weight_set(ch, mg):
    _m["sysbus.hx711"].SetWeight(ch, mg)


def _ds3231_drain():
    d = _cfg.get("ds3231")
    if d is None:
        return
    ev = d.TakeSetEvent()
    if ev:                                           # firmware vừa ghi giờ: UI hiện theo (như vhal_rtc_emit)
        t, us = ev.split("|")
        _emit('{"type":"rtc","time":"%s","us":%s}' % (t, us))


# ---------------- P4.0 (42): SPI — MAX7219 + MCP3008 (VhalSPI, vhal_spi.cs) ----------------
# CS là GPIO thường (STM32SPI của Renode không có NSS): hook đổi mức chân -> VhalSPI.Cs(dev, thấp).
# spi_log gom tối đa 10 tin/giây ảo (như vhal__spi_log); cảnh báo [spi_*] đi qua sự kiện _warn -> stderr.
_spi = {"dev": None, "apb": 2, "last": -1e9}


def _make_cs_hook(d, port, pin):
    dev = _spi["dev"]

    def hook(state):
        if _mode(port, pin) == 1:
            dev.Cs(d, not state)
    return Action[bool](hook)


def vhal_spi(path, apb, m72cs, m38cs):
    """path: "sysbus.spi1.spidev"; apb: 1/2 (PCLK của bus SPI); m72cs/m38cs: (port, pin) hoặc None."""
    _spi["dev"] = _m[path]
    _spi["apb"] = apb
    _spi["dev"].Host = _m[path.rsplit(".", 1)[0]]       # SPI của platform: xóa hàng đợi RX ở cạnh CS (vhal_spi.cs)
    _clock_sync()
    key = "apb%d" % apb
    _spi["dev"].Pclk = _clk.get(key) or _clk.get(key + "t") or 16000000
    for d, cs in ((0, m72cs), (1, m38cs)):
        if cs:
            _m["sysbus.gpioPort" + cs[0]].Connections[cs[1]].AddStateChangedHook(_make_cs_hook(d, cs[0], cs[1]))
    print("VHE_OK")


def vhal_mcp3008_set(ch, mv):
    if _spi["dev"] is not None:
        _spi["dev"].SetMv(ch, mv)


def _spi_drain():
    dev = _spi["dev"]
    key = "apb%d" % _spi["apb"]
    dev.Pclk = _clk.get(key) or _clk.get(key + "t") or 16000000
    now = _now_us()
    fr = dev.TakeFrame()
    if fr:
        _emit('{"type":"max7219","mods":[%s],"us":%d}' % (fr, now))
    w = dev.TakeWarn()
    if w:
        for ln in w.split(chr(10)):
            _emit('{"type":"_warn","text":"%s","us":%d}' % (ln.replace('"', "'"), now))
    if now - _spi["last"] >= 100000:
        lg = dev.TakeLog(True)
        if lg:
            _spi["last"] = now
            _emit('{"type":"spi_log",%s,"us":%d}' % (lg, now))

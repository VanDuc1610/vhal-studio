"""Chạy firmware STM32 THẬT (ELF) trong Renode, nói đúng giao thức JSON-lines của vhal.

    python c-runtime/emu/renode_runner.py --board nucleo_f446re firmware.elf

Bridge khởi chạy lệnh này thay cho firmware.exe: stdin/stdout giống hệt (PROJECT_SPEC 8, 9, 10, 11).
- Thời gian thực (mặc định): chạy từng lát 20 ms ảo, giữ nhịp theo đồng hồ thật.
- VHAL_CLOCK=virtual: ready có "clock":"virtual"; chỉ chạy khi nhận {"type":"run","until":T},
  xong trả {"type":"time","t":T}. Renode tất định nên chấm bài cho kết quả lặp lại được.
"""
import argparse
import json
import os
import queue
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402
import wiring  # noqa: E402

HERE = Path(__file__).resolve().parent
ANSI = re.compile(rb"\x1b\[[0-9;?]*[A-Za-z]")
MACHINE = "vhal"
PROMPT = f"({MACHINE})"
SLICE_MS = 20
MIPS = int(os.environ.get("VHAL_RENODE_MIPS", "20"))   # 50 MIPS là trần trên máy dev; 20 -> ~1,4x thời gian thực
DEBUG = bool(os.environ.get("VHAL_RENODE_DEBUG"))


FAMILY = {"nucleo_f446re": "f4", "nucleo_f411re": "f4", "nucleo_l476rg": "l4", "bluepill_f103": "f1",
          "nucleo_f401re": "f4", "stm32f407g_disc1": "f4",   # M1 (36.3)
          "nucleo_g071rb": "g0", "nucleo_g431rb": "g4", "nucleo_g474re": "g4",   # M5 (40.4)
          "nucleo_h743zi2": "h7"}                                                # M6 (41)


def board_info(board, wiring_path=None):
    """Đấu dây (13.5) ở dạng runner cần: LED [(cổng, chân)], nút [(cổng, chân, active_low)], kênh ADC1."""
    w = wiring.load(board, wiring_path)
    leds = [wiring.stm32(p) for p in w["leds"]]
    btns = [(*wiring.stm32(b["pin"]), bool(b["active_low"])) for b in w["buttons"]]
    amap = ADC_MAP.get(FAMILY[board], wiring.STM32_ADC)
    adc = [amap[p] for p in w["adc"]]
    return w, leds, btns, adc


# Timer theo platform của Renode: (địa chỉ, nằm trên APB2?)
TIMERS = {
    "f4": {"TIM1": (0x40010000, 1), "TIM2": (0x40000000, 0), "TIM3": (0x40000400, 0), "TIM4": (0x40000800, 0),
           "TIM5": (0x40000C00, 0), "TIM8": (0x40010400, 1), "TIM9": (0x40014000, 1), "TIM10": (0x40014400, 1),
           "TIM11": (0x40014800, 1), "TIM12": (0x40001800, 0), "TIM13": (0x40001C00, 0), "TIM14": (0x40002000, 0)},
    # E4.2: STM32L476 (RM0351), khớp renode/nucleo_l476rg.repl
    "l4": {"TIM1": (0x40012C00, 1), "TIM2": (0x40000000, 0), "TIM3": (0x40000400, 0), "TIM4": (0x40000800, 0),
           "TIM5": (0x40000C00, 0), "TIM8": (0x40013400, 1), "TIM15": (0x40014000, 1), "TIM16": (0x40014400, 1),
           "TIM17": (0x40014800, 1)},
    # F5: STM32F103 (RM0008), khớp renode/bluepill_f103.repl
    "f1": {"TIM1": (0x40012C00, 1), "TIM2": (0x40000000, 0), "TIM3": (0x40000400, 0), "TIM4": (0x40000800, 0)},
    # M5: STM32G071 (RM0444), mọi timer trên APB - khớp renode/nucleo_g071rb.repl
    # M5: STM32G431/G474 (RM0440): địa chỉ timer như L476
    "g4": {"TIM1": (0x40012C00, 1), "TIM2": (0x40000000, 0), "TIM3": (0x40000400, 0), "TIM4": (0x40000800, 0),
           "TIM8": (0x40013400, 1), "TIM15": (0x40014000, 1), "TIM16": (0x40014400, 1), "TIM17": (0x40014800, 1)},
    # M6: STM32H743 (RM0433): địa chỉ timer như F4, thêm TIM15/16/17 trên APB2 - khớp platforms/cpus/stm32h7.repl
    "h7": {"TIM1": (0x40010000, 1), "TIM2": (0x40000000, 0), "TIM3": (0x40000400, 0), "TIM4": (0x40000800, 0),
           "TIM5": (0x40000C00, 0), "TIM8": (0x40010400, 1), "TIM12": (0x40001800, 0), "TIM13": (0x40001C00, 0),
           "TIM14": (0x40002000, 0), "TIM15": (0x40014000, 1), "TIM16": (0x40014400, 1), "TIM17": (0x40014800, 1)},
    "g0": {"TIM1": (0x40012C00, 0), "TIM2": (0x40000000, 0), "TIM3": (0x40000400, 0), "TIM14": (0x40002000, 0),
           "TIM15": (0x40014000, 0), "TIM16": (0x40014400, 0), "TIM17": (0x40014800, 0)},
}
ADC_MAP = {"l4": wiring.L476_ADC, "f1": wiring.F103_ADC, "g0": wiring.G0_ADC, "g4": wiring.G4_ADC, "h7": wiring.H7_ADC}
DEFAULT_UART = {"f1": "usart1", "g4": "lpuart1", "h7": "usart3"}
I2C_DEFAULT = {"oled": 60, "lm75": 72, "lcd1602": 39}


def afmap_l4():
    """{(cổng, chân, AF): (timer, kênh)} của STM32L476 từ boards/gen_pins.py (cùng nguồn với shim)."""
    sys.path.insert(0, str(tools.CRUNTIME / "boards"))
    import gen_pins
    return {(p[1], int(p[2:]), af): (f"TIM{t}", c) for (p, t, c, af) in gen_pins.L476_TIM}


def afmap_g0():
    """{(cổng, chân, AF): (timer, kênh)} của STM32G071 từ boards/gen_pins.py (G0_TIM)."""
    sys.path.insert(0, str(tools.CRUNTIME / "boards"))
    import gen_pins
    return {(p[1], int(p[2:]), af): (f"TIM{t}", c) for (p, t, c, af) in gen_pins.G0_TIM}


def afmap_g4():
    """{(cổng, chân, AF): (timer, kênh)} của STM32G431/G474 từ boards/gen_pins.py (G4_TIM)."""
    sys.path.insert(0, str(tools.CRUNTIME / "boards"))
    import gen_pins
    return {(p[1], int(p[2:]), af): (f"TIM{t}", c) for (p, t, c, af) in gen_pins.G4_TIM}


def afmap_h7():
    """{(cổng, chân, AF): (timer, kênh)} của STM32H743 từ boards/gen_pins.py (H7_TIM)."""
    sys.path.insert(0, str(tools.CRUNTIME / "boards"))
    import gen_pins
    return {(p[1], int(p[2:]), af): (f"TIM{t}", c) for (p, t, c, af) in gen_pins.H7_TIM}


def afmap_f1():
    """{(cổng, chân, 0): (timer, kênh)} của STM32F103 (F1 không có số AF trên chân; gồm cả chân remap)."""
    sys.path.insert(0, str(tools.CRUNTIME / "boards"))
    import gen_pins
    return {(p[1], int(p[2:]), 0): (f"TIM{t}", c) for (p, t, c, _r) in gen_pins.F103_TIM}


def exti_rerouted(board):
    """{(cổng, chân)} mà platform nối lại sang timer ("N -> timerX@..." trong khối gpioPortX): kết nối thay cho
    exti@N nên OnGPIO trên cổng KHÔNG tới EXTI (platforms/cpus/stm32f4.repl của Renode 1.17: PA0/PA1/PA5..PA11,
    PB0/PB1/PB3..PB11...; nút D2 PA10 của Nucleo cũng dính). Các chân này phải đẩy thẳng vào sysbus.exti."""
    texts = [(HERE / "renode" / f"{board}.repl").read_text(encoding="utf-8")]
    exe = tools.renode()
    while exe and len(texts) < 4:      # M6: H743 lồng hai tầng (stm32h743.repl -> stm32h7.repl)
        m = re.search(r'^using\s+"([^"]+)"', texts[-1], flags=re.M)
        f = Path(exe).parent / m.group(1) if m else None
        if not f or not f.exists():
            break
        texts.append(f.read_text(encoding="utf-8"))
    out = set()
    for text in texts:
        port = None
        for line in text.splitlines():
            h = re.match(r"^gpioPort([A-H]):\s*$", line)
            if h:
                port = h.group(1)
                continue
            if line and not line[0].isspace():
                port = None
            g = re.match(r"^\s+(\d+)\s*->\s*timer", line)
            if port and g:
                out.add((port, int(g.group(1))))
    return out


RTC_RE = re.compile(r"(\d{4})-(\d{2})-(\d{2})T(\d{2}):(\d{2}):(\d{2})")


def parse_rtc(s):
    """'YYYY-MM-DDTHH:MM:SS' (2000..2099) -> giây kể từ 2000-01-01, hoặc None (như vd_time_parse)."""
    import datetime
    if not isinstance(s, str):
        return None
    mt = RTC_RE.fullmatch(s)
    if not mt:
        return None
    try:
        d = datetime.datetime(*map(int, mt.groups()))
    except ValueError:
        return None
    if not 2000 <= d.year <= 2099:
        return None
    return int((d - datetime.datetime(2000, 1, 1)).total_seconds())


def uart_node(w):
    """Tên UART trong platform cho Serial Monitor (đấu dây `serial`, mặc định USART2)."""
    return (w.get("serial") or "USART2").lower()


def i2c_node(w):
    """Tên bus I2C trong platform ('i2c1'..'i2c3') hoặc None."""
    i = w.get("i2c")
    return ("i2c" + i["bus"][3]) if i else None


def lcd_addr(i):
    """Địa chỉ LCD (1602 hoặc 2004, PROJECT_SPEC 20.3: một dự án một LCD)."""
    return next((i[k] for k in ("lcd1602", "lcd2004") if i and i.get(k) is not None), None)


def rtc_addr(i):
    """Địa chỉ đồng hồ (DS3231 hoặc DS1307)."""
    return next((i[k] for k in ("ds3231", "ds1307") if i and i.get(k) is not None), None)


SPI_BASE = {1: (0x40013000, 2), 2: (0x40003800, 1), 3: (0x40003C00, 1)}   # SPIn -> (CR1, APB); F1/F4/L4/G0/G4


def spi_info(board, w):
    """P4.0: thông tin gắn VhalSPI theo đấu dây `spi` (None nếu không lắp / bus không hỗ trợ / H7 SPI v2)."""
    sp = w.get("spi")
    if not sp or FAMILY.get(board) == "h7":
        return None
    try:
        num = int(str(sp.get("bus") or "")[3:])
    except ValueError:
        return None
    if num not in SPI_BASE:
        return None
    m72, m38 = sp.get("max7219") or {}, sp.get("mcp3008") or {}
    return {"node": f"spi{num}", "num": num, "bus": sp["bus"], "base": SPI_BASE[num][0], "apb": SPI_BASE[num][1],
            "m72n": int(m72.get("count") or 1) if m72.get("cs") else 0,
            "vref": int(m38.get("vref_mv") or 3300) if m38.get("cs") else 0,
            "m72cs": m72.get("cs"), "m38cs": m38.get("cs")}


def needs_custom_platform(w):
    """Pool chỉ có platform mặc định (thiết bị trên I2C1 @0x3C/0x48)."""
    i = w.get("i2c")
    return not i or i["bus"][:4] != "I2C1" or any(i[k] != v for k, v in I2C_DEFAULT.items()) \
        or i.get("ds3231") is not None or i.get("ds1307") is not None or i.get("lcd2004") is not None \
        or i.get("bme280") is not None or i.get("bh1750") is not None \
        or i.get("ads1115") is not None or i.get("ina219") is not None \
        or i.get("mcp23017") is not None or i.get("pca9685") is not None \
        or bool(w.get("spi"))                                                   # P2a / P2b / P2c / P4.0


def platform_text(board, w):
    """Platform .repl theo đấu dây: thiết bị I2C gắn đúng bus/địa chỉ, gỡ thiết bị bị tắt."""
    text = (HERE / "renode" / f"{board}.repl").read_text(encoding="utf-8")
    text = re.sub(r"^(lm75|oled|lcd|ds3231|bme280|bh1750|ads1115|ina219|mcp23017|pca9685): .*\n?", "", text, flags=re.M)
    sp = spi_info(board, w)
    if sp:                                     # P4.0 (42): VhalSPI gắn vào SPI của platform (vhal_spi.cs)
        text += (f"\nspidev: Sensors.VhalSPI @ {sp['node']}\n    M72Count: {sp['m72n']}\n    M38Vref: {sp['vref']}\n"
                 f"    Cr1Address: {sp['base']:#x}\n    BusName: \"{sp['bus']}\"\n    BusNumber: {sp['num']}\n"
                 f"    M72Name: \"{sp['m72cs'] or ''}\"\n    M38Name: \"{sp['m38cs'] or ''}\"\n")
    i = w.get("i2c")
    if i:
        node = i2c_node(w)
        if i["lm75"] is not None:
            text += f"\nlm75: Sensors.VhalLM75 @ {node} {i['lm75']:#x}\n"
        if i["oled"] is not None:
            text += f"\noled: Sensors.VhalSSD1306 @ {node} {i['oled']:#x}\n"
        if lcd_addr(i) is not None:            # F5: LCD 2004 dùng chung model, Rows = 4
            text += f"\nlcd: Sensors.VhalLCD1602 @ {node} {lcd_addr(i):#x}\n"
            if i.get("lcd2004") is not None:
                text += "    Rows: 4\n"
        if rtc_addr(i) is not None:            # F5: DS1307 dùng chung model, Kind = 1307
            text += f"\nds3231: Sensors.VhalDS3231 @ {node} {rtc_addr(i):#x}\n"
            if i.get("ds1307") is not None and i.get("ds3231") is None:
                text += "    Kind: 1307\n"
        if i.get("bme280") is not None:        # P2a (32.3): vhal_i2c.cs
            text += f"\nbme280: Sensors.VhalBME280 @ {node} {i['bme280']:#x}\n"
        if i.get("bh1750") is not None:
            text += f"\nbh1750: Sensors.VhalBH1750 @ {node} {i['bh1750']:#x}\n"
        if i.get("ads1115") is not None:       # P2b (33.3)
            text += f"\nads1115: Sensors.VhalADS1115 @ {node} {i['ads1115']:#x}\n"
        if i.get("ina219") is not None:
            text += f"\nina219: Sensors.VhalINA219 @ {node} {i['ina219']:#x}\n"
        if i.get("mcp23017") is not None:      # P2c (34.5): INTA/INTB nối chân MCU (+ EXTI nếu chân bị nối lại)
            text += f"\nmcp23017: Sensors.VhalMCP23017 @ {node} {i['mcp23017']:#x}\n"
            drv0 = sum(1 << wiring.ext_bit(b["pin"]) for b in (w.get("buttons") or [])
                       if b and wiring.ext_bit(b["pin"]) is not None and b.get("active_low") is False)
            if drv0:
                text += f"    DriveDefault: {drv0}\n"
            rer = exti_rerouted(board) if FAMILY.get(board) in ("f4", "h7") else set()
            for role in ("inta", "intb"):
                p = (i.get("mcp_int") or {}).get(role)
                if p:
                    port, pin = wiring.stm32(p)
                    text += f"    {role.upper()} -> gpioPort{port}@{pin}\n"
                    if (port, pin) in rer:
                        text += f"    {role.upper()}_EXTI -> exti@{pin}\n"
        if i.get("pca9685") is not None:
            text += f"\npca9685: Sensors.VhalPCA9685 @ {node} {i['pca9685']:#x}\n"
    return text


class Monitor:
    """Cổng monitor của Renode (telnet thô): gửi lệnh, đọc tới khi thấy prompt."""

    def __init__(self, port, fresh=True):
        end = time.monotonic() + 30
        while True:
            try:
                self.s = socket.create_connection(("127.0.0.1", port), timeout=1)
                break
            except OSError:
                if time.monotonic() > end:
                    raise RuntimeError("Renode không mở cổng monitor")
                time.sleep(0.1)
        self.s.settimeout(None)
        self.buf = b""
        if not fresh:
            # Nối lại instance đã hâm nóng (pool): Renode không in lại banner -> gửi dòng trống xin prompt
            self.s.sendall(b"\n")
        banner = self._until(lambda t: "(monitor)" in t or PROMPT in t, 30)
        self.machine = PROMPT in banner

    def _until(self, done, timeout):
        self.s.settimeout(timeout)
        try:
            while True:
                txt = ANSI.sub(b"", self.buf).decode("utf-8", "replace")
                if done(txt):
                    self.buf = b""
                    return txt
                d = self.s.recv(65536)
                if not d:
                    raise RuntimeError("Renode đóng monitor")
                self.buf += d
        finally:
            self.s.settimeout(None)

    def cmd(self, line, timeout=120):
        t0 = time.monotonic()
        try:
            return self._cmd(line, timeout)
        finally:
            if DEBUG:
                print(f"[renode {time.monotonic() - t0:6.3f}s] {line[:90]}", file=sys.stderr, flush=True)

    def _cmd(self, line, timeout):
        self.s.sendall((line + "\n").encode("utf-8"))
        prompt = PROMPT if self.machine else "(monitor)"
        if line.startswith("mach create"):
            self.machine = True
            prompt = PROMPT

        def done(t):
            t = t.rstrip()
            return t.endswith(prompt) and t.count("\n") >= 1

        out = self._until(done, timeout)
        lines = out.replace("\r", "").split("\n")
        body = [x for x in lines[1:] if x.strip() and not x.strip().endswith(prompt)]
        errs = [x for x in body if "error" in x.lower() or "exception" in x.lower()]
        if errs and not line.startswith("python"):
            raise RuntimeError(f"Renode: {line}\n" + "\n".join(errs))
        return body


def stage_files(board, work, w=None):
    """Chép platform/script sang thư mục ASCII (Renode + đường dẫn Unicode = rắc rối).
    w: đấu dây -> sinh platform riêng (bus/địa chỉ I2C khác mặc định)."""
    for f in (f"renode/{board}.repl", "renode/vhal_renode.py", "renode/vhal_i2c.cs", "renode/vhal_spi.cs"):
        shutil.copy(HERE / f, Path(work) / Path(f).name)
    if w is not None:
        (Path(work) / f"{board}.repl").write_text(platform_text(board, w), encoding="utf-8")


def launch_renode(work):
    """Khởi chạy một Renode riêng, mọi file của nó nằm trong `work`.

    - Config riêng (--config): mặc định mọi instance ghi chung %APPDATA%/renode/history sau
      MỖI lệnh monitor; hai instance chạy song song (chấm bài, pool) đụng file -> IOException
      không được bắt -> Renode crash, runner thấy WinError 10054.
    - stdout/stderr ra renode.log: khi monitor đứt, đuôi log cho biết vì sao.
    """
    exe = tools.renode()
    if not exe:
        raise RuntimeError("Không tìm thấy Renode (VHAL_RENODE / C:/vhal-tools/renode_*)")
    work = Path(work)
    config = work / "renode.config"
    config.write_text("[general]\nhistory-path = " + str(work / "renode.history") + "\n", encoding="utf-8")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        port = s.getsockname()[1]
    # TEMP riêng: TemporaryFilesManager của Renode (lần đầu biên dịch .cs) duyệt %TEMP%/renode-<pid> của các phiên
    # cũ và hỏi tiến trình theo pid; pid đã bị tiến trình được bảo vệ dùng lại (vd. dịch vụ EDR) -> Win32Exception
    # "Access is denied" -> Renode crash (WinError 10054). Thư mục làm việc riêng thì không có rác của phiên khác.
    tmp = work / "tmp"
    tmp.mkdir(exist_ok=True)
    env = dict(os.environ, TEMP=str(tmp), TMP=str(tmp))
    with open(work / "renode.log", "wb") as log:
        proc = subprocess.Popen([str(exe), "--disable-gui", "--hide-log", "--config", str(config),
                                 "--port", str(port)],
                                cwd=str(exe.parent), stdin=subprocess.DEVNULL, stdout=log, stderr=log, env=env)
    tools.no_timer_throttle(proc)    # Windows 11 không bóp CPU/timer của Renode chạy nền
    return proc, port


def log_tail(path, n=15):
    try:
        lines = Path(path).read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return ""
    # Crash .NET: đuôi log toàn stack trace -> kèm dòng "...Exception: <lý do>" đầu tiên
    cause = next((x for x in lines if "Exception:" in x and not x.strip().startswith("at ")), None)
    tail = [x for x in lines[-n:] if x.strip()]
    return "\n".join(([cause] if cause and cause not in tail else []) + tail)


def prepare(m, board, work):
    """Phần chậm, không phụ thuộc firmware (~15 s): pool làm trước, runner lạnh làm tại chỗ."""
    w = Path(work).as_posix()
    m.cmd(f"include @{w}/vhal_i2c.cs")          # LM75 + SSD1306 (C#, Renode tự biên dịch)
    m.cmd(f"include @{w}/vhal_spi.cs")          # P4.0: MAX7219 + MCP3008 (VhalSPI)
    m.cmd(f'mach create "{MACHINE}"')
    m.cmd(f"machine LoadPlatformDescription @{w}/{board}.repl")
    m.cmd(f"cpu PerformanceInMips {MIPS}")
    m.cmd(f"include @{w}/vhal_renode.py")
    fam = FAMILY[board]
    timers = ", ".join(f"'{k}': ({b:#x}, {hi})" for k, (b, hi) in TIMERS[fam].items())
    afmap = "None"
    if fam in ("l4", "f1", "g0", "g4", "h7"):
        am = {"l4": afmap_l4, "f1": afmap_f1, "g0": afmap_g0, "g4": afmap_g4, "h7": afmap_h7}[fam]()
        afmap = "{" + ", ".join(f"('{p}', {n}, {af}): ('{t}', {c})" for (p, n, af), (t, c) in am.items()) + "}"
    uart0 = DEFAULT_UART.get(fam, "usart2")      # Serial mặc định: Blue Pill USART1, Nucleo USART2 / G4 LPUART1 (VCP)
    out = m.cmd(f"python \"vhal_setup('{uart0}', {{{timers}}}, '{fam}', {afmap})\"")
    if "VHE_OK" not in "\n".join(out):
        raise RuntimeError("vhal_renode.py lỗi:\n" + "\n".join(out))


def pool_checkout(board, wait=True):
    """Lấy một Renode đã hâm nóng từ renode_pool.py (VHAL_RENODE_POOL=cổng). None nếu không có."""
    port = os.environ.get("VHAL_RENODE_POOL")
    if not port:
        return None
    # Run tương tác: chờ instance bù đang hâm dở (luôn xong sớm hơn khởi động lạnh, không tranh CPU).
    # Chấm bài: không chờ. Các test chạy song song sẽ xếp hàng chờ chung một instance; khởi động
    # lạnh song song nhanh hơn (đo: 25 s so với 74 s cho lab05).
    end = time.monotonic() + (45 if wait else 0)
    while True:
        try:
            with socket.create_connection(("127.0.0.1", int(port)), timeout=2) as s:
                s.sendall(f"GET {board}\n".encode())
                s.settimeout(5)
                reply = s.makefile("r", encoding="utf-8").readline().split()
        except (OSError, ValueError):
            return None
        if len(reply) == 4 and reply[0] == "OK":
            return int(reply[1]), int(reply[2]), reply[3]
        if reply[:1] != ["WARMING"] or time.monotonic() > end:
            return None
        time.sleep(0.3)


class Runner:
    def __init__(self, board, elf, virtual, wiring_path=None):
        self.board = board
        self.virtual = virtual
        self.wiring, self.leds, self.btns, self.adc_ch = board_info(board, wiring_path)
        self.work = Path(tempfile.mkdtemp(prefix="vhal-renode-"))
        shutil.copy(elf, self.work / "firmware.elf")
        self.pid = None
        self.pool_work = None
        self.out_lock = threading.Lock()
        self.inq = queue.Queue()
        self.held = []                 # tin để dành sang lát sau (thời gian thực, xem drain_inputs)
        self.uart_buf = bytearray()
        self.uart_ts = 0
        self.proc = None
        self.now_ms = 0.0
        self.dht = (25000, 60000)
        self.exti_direct = exti_rerouted(board) if FAMILY[board] in ("f4", "h7") else set()
        # F6: encoder = cạnh xếp hàng (ms ảo, cổng, chân, mức), đẩy bằng OnGPIO giữa các lần RunFor
        self.encs = [(wiring.stm32(e["clk"]), wiring.stm32(e["dt"]), wiring.stm32(e["sw"]) if e.get("sw") else None)
                     for e in (self.wiring.get("encoders") or []) if e]
        self.enc_edges = []
        self.enc_t = [0.0] * len(self.encs)
        # P1 (31.3): joystick = 2 kênh ADC1 thật trên chân x/y + SW là chân vào (nhấn = 0)
        amap = ADC_MAP.get(FAMILY[board], wiring.STM32_ADC)
        self.joys = [(amap[j["x"]], amap[j["y"]], wiring.stm32(j["sw"]) if j.get("sw") else None)
                     for j in (self.wiring.get("joysticks") or []) if j]
        self.kp_mask = 0
        # P2c (34.4): linh kiện trên chân mở rộng
        self.mcp_leds = [(i, wiring.ext_bit(p)) for i, p in enumerate(self.wiring.get("leds") or [])
                         if wiring.ext_bit(p) is not None]
        self.pca_leds = [(i, wiring.ext_ch(p)) for i, p in enumerate(self.wiring.get("leds") or [])
                         if wiring.ext_ch(p) is not None]
        self.pca_servos = [(i, wiring.ext_ch(p)) for i, p in enumerate(self.wiring.get("servo") or [])
                           if wiring.ext_ch(p) is not None]
        self.mcp_btns = {i: (wiring.ext_bit(b["pin"]), b.get("active_low") is not False)
                         for i, b in enumerate(self.wiring.get("buttons") or []) if b and wiring.ext_bit(b["pin"]) is not None}
        self.mcp_pressed = set()
        self.ext_sent = {}

    def mcp_drive(self):
        drv = ext = 0
        for i, (bit, al) in self.mcp_btns.items():
            pressed = i in self.mcp_pressed
            if not al:
                drv |= 1 << bit
                ext |= (1 << bit) if pressed else 0
            elif pressed:
                drv |= 1 << bit
        node = i2c_node(self.wiring)
        if node:
            self.mon.cmd(f"sysbus.{node}.mcp23017 Drive {drv} {ext}")

    def ext_event(self, ev, ts):
        """P2c: sự kiện _mcp / _pca của mô hình C# -> tin gpio / pwm / servo theo slot, có endpoint."""
        out = []
        if ev["type"] == "_mcp":
            val = ev["v"]
            for i, bit in self.mcp_leds:
                lv = int(not (val >> (16 + bit)) & 1 and (val >> bit) & 1)
                if self.ext_sent.get(("g", i), 0) != lv:
                    self.ext_sent[("g", i)] = lv
                    out.append({"type": "gpio", "pin": i, "val": lv,
                                "endpoint": f"MCP0:GP{'A' if bit < 8 else 'B'}{bit & 7}"})
        else:
            ch, val = ev["ch"], ev["v"]
            st, duty, us = val >> 24, (val >> 16) & 0xFF, val & 0xFFFF
            ep = f"PCA0:{ch}"
            for i, c in self.pca_leds:
                key = duty + 1 if st == 1 else 1000 if st == 2 else 0
                if c == ch and self.ext_sent.get(("p", i), 0) != key:
                    self.ext_sent[("p", i)] = key
                    out.append({"type": "pwm", "pin": i, "duty": duty if st == 1 else 255 if st == 2 else 0, "endpoint": ep})
                    if st != 1:
                        out.append({"type": "gpio", "pin": i, "val": 1 if st == 2 else 0, "endpoint": ep})
            for i, c in self.pca_servos:
                u = us if st == 1 else 0
                if c == ch and self.ext_sent.get(("s", i), 0) != u:
                    self.ext_sent[("s", i)] = u
                    out.append({"type": "servo", "id": i, "us": u, "endpoint": ep})
        for o in out:
            o["ts"] = ts
            self.send(o)

    def adc_set(self, channel, v):
        """Giá trị 0..4095 trên một kênh ADC1 (biến trở, trục joystick)."""
        m = self.mon
        if FAMILY[self.board] in ("l4", "g4"):  # STM32L5_ADC của Renode: điện áp µV, Vref ảo 4,095 V
            m.cmd(f"sysbus.adc1 SetVoltage {v * 1000} {channel}")    # 1 mV = 1 LSB (xem .repl)
        elif FAMILY[self.board] in ("f1", "g0", "h7"):    # F5: VhalF1ADC; M5: VhalG0ADC; M6: VhalH7ADC (vhal_i2c.cs)
            m.cmd(f"sysbus.adc1 SetChannel {channel} {v}")
        else:
            m.cmd(f"sysbus.adc1 FeedSample {v} {channel} -1")
            m.cmd(f'python "vhal_adc_set({channel}, {v})"')     # cho phần bù ADC+DMA

    def set_input(self, port, pin, level):
        """Mức vào trên chân (nút, encoder). Chân bị platform nối lại sang timer: đẩy thêm thẳng vào EXTI."""
        lv = "true" if level else "false"
        self.mon.cmd(f"sysbus.gpioPort{port} OnGPIO {pin} {lv}")
        if (port, pin) in self.exti_direct:
            self.mon.cmd(f"sysbus.exti OnGPIO {pin} {lv}")

    # ---------- xuất sự kiện ----------
    def send(self, obj):
        with self.out_lock:
            sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()

    def flush_uart(self):
        if self.uart_buf:
            self.send({"type": "uart_tx", "text": self.uart_buf.decode("utf-8", "replace"), "ts": self.uart_ts})
            self.uart_buf.clear()

    def handle_events(self, lines):
        for ln in lines:
            if not ln.startswith("VHE {"):
                continue
            ev = json.loads(ln[4:])
            ts = int(ev.pop("us_t") if "us_t" in ev else ev.pop("us")) // 1000   # servo: "us" là độ rộng xung
            if ev["type"] == "_uart":
                if not self.uart_buf:
                    self.uart_ts = ts
                self.uart_buf.append(ev["b"])
                if ev["b"] == 10:
                    self.flush_uart()
                continue
            self.flush_uart()
            if ev["type"] == "_warn":                     # P4.0: cảnh báo [spi_*] của VhalSPI -> stderr (như native)
                print(ev["text"], file=sys.stderr, flush=True)
                continue
            if ev["type"] in ("_mcp", "_pca"):            # P2c
                self.ext_event(ev, ts)
                continue
            ev["ts"] = ts
            self.send(ev)

    # ---------- Renode ----------
    def start(self):
        t0 = time.monotonic()
        custom = needs_custom_platform(self.wiring)
        got = None if custom else pool_checkout(self.board, wait=not self.virtual)
        if got:
            port, self.pid, self.pool_work = got
            self.mon = Monitor(port, fresh=False)
        else:
            stage_files(self.board, self.work, self.wiring if custom else None)
            self.proc, port = launch_renode(self.work)
            self.mon = Monitor(port)
            prepare(self.mon, self.board, self.work)
        self.wire()
        if DEBUG:
            print(f"[renode {time.monotonic() - t0:6.3f}s] {'pool' if got else 'cold'} start",
                  file=sys.stderr, flush=True)
        m = self.mon
        if self.virtual:                              # chấm bài: chạy nhanh nhất có thể, không giữ nhịp
            m.cmd("emulation SetAdvanceImmediately true")
        m.cmd(f"sysbus LoadELF @{self.work.as_posix()}/firmware.elf")
        for i in range(len(self.btns)):
            self.apply({"type": "btn", "id": i, "state": 0})
        for clk, dt, sw in self.encs:                     # encoder nghỉ: CLK = DT = SW = 1 (trở kéo lên của module)
            for pin in (clk, dt, sw):
                if pin:
                    self.set_input(pin[0], pin[1], 1)
        for ch in range(len(self.adc_ch)):
            self.apply({"type": "adc", "ch": ch, "val": 0})
        for i in range(len(self.joys)):                   # P1: cần ở giữa, SW nhả
            self.apply({"type": "joystick", "id": i, "x": 2048, "y": 2048, "sw": 0})
        self.apply({"type": "temp", "val": 25000})

    def wire(self):
        """Gắn chân theo đấu dây vào instance (pool hoặc lạnh)."""
        w = self.wiring
        leds = ", ".join(f"('{p}', {n})" for p, n in self.leds)
        tm = "None"
        if w.get("seg7"):
            (cp, cn), (dp, dn) = wiring.stm32(w["seg7"]["clk"]), wiring.stm32(w["seg7"]["dio"])
            tm = f"(('{cp}', {cn}), ('{dp}', {dn}))"
        buz = "None"
        if w.get("buzzer"):
            bp, bn = wiring.stm32(w["buzzer"])
            buz = f"('{bp}', {bn})"
        node = i2c_node(w)
        oled = f"'sysbus.{node}.oled'" if node and w["i2c"]["oled"] is not None else "None"
        lcd = f"'sysbus.{node}.lcd'" if node and lcd_addr(w["i2c"]) is not None else "None"
        servo = ", ".join("('%s', %d)" % wiring.stm32(p) for p in w.get("servo") or [])
        rgb = "None"
        if w.get("rgb"):
            ch = ", ".join("('%s', %d)" % wiring.stm32(w["rgb"][k]) for k in ("r", "g", "b"))
            rgb = f"([{ch}], {1 if w['rgb']['common_anode'] else 0})"
        out = self.mon.cmd(f'python "vhal_wire([{leds}], {tm}, {buz}, {oled}, {lcd}, [{servo}], {rgb})"')
        if "VHE_OK" not in "\n".join(out):
            raise RuntimeError("vhal_wire lỗi:\n" + "\n".join(out))
        # E2: DHT + HC-SR04 mức chân theo thời gian ảo (vhal_renode.py)
        dht, sr04 = "None", "None"
        if w.get("dht"):
            dp, dn = wiring.stm32(w["dht"]["pin"])
            dht = f"(('{dp}', {dn}), {11 if '11' in str(w['dht'].get('type', '')) else 22})"
        if w.get("hcsr04"):
            (tp, tn), (ep, en) = wiring.stm32(w["hcsr04"]["trig"]), wiring.stm32(w["hcsr04"]["echo"])
            sr04 = f"(('{tp}', {tn}), ('{ep}', {en}))"
        # E4.2: HX711 (mức chân theo thời gian ảo) + DS3231 (I2C, vhal_i2c.cs)
        hx = []
        for h in w.get("hx711") or []:
            (sp, sn), (dp, dn) = wiring.stm32(h["sck"]), wiring.stm32(h["dt"])
            hx.append(f"(('{sp}', {sn}), ('{dp}', {dn}), {float(h['scale'])!r}, {int(h['offset'])}, {int(h['rate'])})")
        rtc = f"'sysbus.{node}.ds3231'" if node and rtc_addr(w["i2c"]) is not None else "None"
        # F6 (21.3): motor / stepper / 74HC595 / bàn phím (encoder: runner đẩy cạnh bằng OnGPIO, xem enc_*)
        pp = lambda n: "('%s', %d)" % wiring.stm32(n)  # noqa: E731
        f6 = {}
        if w.get("motors"):
            f6["mot"] = "[" + ", ".join("(%s, %s, %s)" % (pp(m["in1"]), pp(m["in2"]), pp(m["en"]) if m.get("en") else "None")
                                        for m in w["motors"] if m) + "]"
        if w.get("steppers"):
            f6["stp"] = "[" + ", ".join("(" + ", ".join(pp(s[r]) for r in ("in1", "in2", "in3", "in4")) + ")"
                                        for s in w["steppers"] if s) + "]"
        if w.get("sr595"):
            f6["sr"] = "[" + ", ".join("(" + ", ".join(pp(s[r]) for r in ("ds", "shcp", "stcp")) + ")"
                                       for s in w["sr595"] if s) + "]"
        if w.get("keypad"):
            f6["kp"] = "[" + ", ".join(pp(x) for x in w["keypad"]["rows"] + w["keypad"]["cols"]) + "]"
        if w.get("onewire"):                            # P3 (35.4): DS18B20 (VhalOneWire, vhal_i2c.cs)
            ow = w["onewire"]
            f6["ow"] = "(%s, %d, %d)" % (pp(ow["pin"]), int(ow["sensors"]), 0 if ow.get("pullup") is False else 1)
        f6s = ("{" + ", ".join(f"'{k}': {v}" for k, v in f6.items()) + "}") if f6 else "None"
        mcp = f"'sysbus.{node}.mcp23017'" if node and w["i2c"].get("mcp23017") is not None else "None"
        pca = f"'sysbus.{node}.pca9685'" if node and w["i2c"].get("pca9685") is not None else "None"
        if mcp != "None" or pca != "None":              # P2c (34.5)
            out = self.mon.cmd(f'python "vhal_p2c({mcp}, {pca})"')
            if "VHE_OK" not in "\n".join(out):
                raise RuntimeError("vhal_p2c lỗi:\n" + "\n".join(out))
        if dht != "None" or sr04 != "None" or hx or rtc != "None" or f6:
            out = self.mon.cmd(f'python "vhal_wire_dev({dht}, {sr04}, [{", ".join(hx)}], {rtc}, {f6s})"')
            if "VHE_OK" not in "\n".join(out):
                raise RuntimeError("vhal_wire_dev lỗi:\n" + "\n".join(out))
        if uart_node(w) != DEFAULT_UART.get(FAMILY[self.board], "usart2"):   # 15.3: Serial theo UART code dùng
            out = self.mon.cmd(f'python "vhal_uart(\'{uart_node(w)}\')"')
            if "VHE_OK" not in "\n".join(out):
                raise RuntimeError("vhal_uart lỗi:\n" + "\n".join(out))
        sp = spi_info(self.board, w)
        if sp:                                          # P4.0 (42): CS MAX7219 / MCP3008 (hook GPIO -> VhalSPI)
            cs = [pp(sp[k]) if sp[k] else "None" for k in ("m72cs", "m38cs")]
            out = self.mon.cmd(f"python \"vhal_spi('sysbus.{sp['node']}.spidev', {sp['apb']}, {cs[0]}, {cs[1]})\"")
            if "VHE_OK" not in "\n".join(out):
                raise RuntimeError("vhal_spi lỗi:\n" + "\n".join(out))
        extra = os.environ.get("VHAL_RENODE_EXTRA")     # gỡ lỗi: thêm một lệnh monitor sau khi gắn chân
        if extra:
            print("[renode extra] " + " | ".join(self.mon.cmd(extra)), file=sys.stderr, flush=True)

    def apply(self, msg):
        t = msg.get("type")
        m = self.mon
        if t == "btn":
            i, st = msg.get("id"), msg.get("state")
            if not isinstance(i, int) or not 0 <= i < len(self.btns) or st not in (0, 1):
                return
            port, pin, active_low = self.btns[i]
            if port == "-":                         # P2c: nút trên chân MCP23017 -> mô hình C# lái chân
                (self.mcp_pressed.add if st == 1 else self.mcp_pressed.discard)(i)
                self.mcp_drive()
                return
            level = (st == 1) != active_low
            self.set_input(port, pin, level)
        elif t == "adc":
            ch, v = msg.get("ch"), msg.get("val")
            if isinstance(ch, int) and 0 <= ch < len(self.adc_ch) and isinstance(v, int) and 0 <= v <= 4095:
                self.adc_set(self.adc_ch[ch], v)
        elif t in ("ads1115", "ina219"):                    # P2b (33.4): một trường sai -> bỏ cả tin
            lim = {"a0": ("A0Milli", -300, 6000), "a1": ("A1Milli", -300, 6000), "a2": ("A2Milli", -300, 6000),
                   "a3": ("A3Milli", -300, 6000), "bus_mv": ("BusMilli", 0, 26000), "current_ma": ("CurrentMilli", -3200, 3200)}
            keys = ("a0", "a1", "a2", "a3") if t == "ads1115" else ("bus_mv", "current_ma")
            vals = {k: msg[k] for k in keys if k in msg}
            node = i2c_node(self.wiring)
            if not vals or not node or (self.wiring["i2c"] or {}).get(t) is None or not all(
                    isinstance(v, int) and not isinstance(v, bool) and lim[k][1] <= v <= lim[k][2] for k, v in vals.items()):
                return
            for k, v in vals.items():
                m.cmd(f"sysbus.{node}.{t} {lim[k][0]} {v}")
        elif t in ("bme280", "bh1750"):                     # P2a (32.4): một trường sai -> bỏ cả tin
            lim = {"temp": ("TemperatureMilli", -40000, 85000), "hum": ("HumidityMilli", 0, 100000),
                   "press": ("PressurePa", 30000, 110000), "lux": ("Lux", 0, 100000)}
            keys = ("temp", "hum", "press") if t == "bme280" else ("lux",)
            vals = {k: msg[k] for k in keys if k in msg}
            node = i2c_node(self.wiring)
            if not vals or not node or (self.wiring["i2c"] or {}).get(t) is None or not all(
                    isinstance(v, int) and not isinstance(v, bool) and lim[k][1] <= v <= lim[k][2] for k, v in vals.items()):
                return
            for k, v in vals.items():
                m.cmd(f"sysbus.{node}.{t} {lim[k][0]} {v}")
        elif t == "joystick":                               # P1 (31.3): một trường sai -> bỏ cả tin
            i = msg.get("id")
            if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(self.joys):
                return
            vals = {k: msg[k] for k in ("x", "y", "sw") if k in msg}
            okv = vals and all(isinstance(v, int) and not isinstance(v, bool) for v in vals.values())                 and all(0 <= vals[k] <= 4095 for k in ("x", "y") if k in vals) and vals.get("sw", 0) in (0, 1)
            if not okv:
                return
            chx, chy, sw = self.joys[i]
            if "x" in vals:
                self.adc_set(chx, vals["x"])
            if "y" in vals:
                self.adc_set(chy, vals["y"])
            if "sw" in vals and sw:
                self.set_input(sw[0], sw[1], 0 if vals["sw"] else 1)
        elif t == "encoder":                                # F6 (21.3)
            i = msg.get("id")
            if not isinstance(i, int) or not 0 <= i < len(self.encs):
                return
            clk, dt, sw = self.encs[i]
            st, swv = msg.get("steps"), msg.get("sw")
            if isinstance(st, int) and not isinstance(st, bool) and st and -100 <= st <= 100:
                cw = ((0, 1), (0, 0), (1, 0), (1, 1))
                ccw = ((1, 0), (0, 0), (0, 1), (1, 1))
                t_ = max(self.now_ms, self.enc_t[i])
                for _ in range(abs(st)):
                    prev = (1, 1)
                    for lvc, lvd in (cw if st > 0 else ccw):
                        if lvc != prev[0]:
                            self.enc_edges.append((t_, clk[0], clk[1], lvc))
                        if lvd != prev[1]:
                            self.enc_edges.append((t_, dt[0], dt[1], lvd))
                        prev = (lvc, lvd)
                        t_ += 2.0
                self.enc_t[i] = t_
                self.enc_edges.sort(key=lambda e: e[0])
            if swv in (0, 1) and sw:
                self.set_input(sw[0], sw[1], 0 if swv else 1)
        elif t == "keypad":
            k, st = msg.get("key"), msg.get("state")
            layout = "123A456B789C*0#D"
            if isinstance(k, str) and len(k) == 1 and k in layout and st in (0, 1) and self.wiring.get("keypad"):
                bit = 1 << layout.index(k)
                self.kp_mask = (self.kp_mask | bit) if st else (self.kp_mask & ~bit)
                m.cmd(f'python "vhal_kp_set({self.kp_mask})"')
        elif t == "temp":
            v = msg.get("val")
            node = i2c_node(self.wiring)
            if node and isinstance(v, int) and not isinstance(v, bool) and -55000 <= v <= 125000:
                if self.wiring["i2c"]["lm75"] is not None:
                    m.cmd(f"sysbus.{node}.lm75 TemperatureMilli {v}")
                if self.wiring["i2c"].get("ds3231") is not None:      # nhiệt độ trong DS3231 (0x11/0x12)
                    m.cmd(f"sysbus.{node}.ds3231 TemperatureMilli {v}")
        elif t == "weight":                    # 15.4: mg, kẹp như native
            ch, mg = msg.get("ch"), msg.get("mg")
            if isinstance(ch, int) and not isinstance(ch, bool) and 0 <= ch < 2 \
                    and isinstance(mg, int) and not isinstance(mg, bool):
                m.cmd(f'python "vhal_weight_set({ch}, {max(-5000000, min(50000000, mg))})"')
        elif t == "rtc":                       # 15.5: đặt giờ DS3231 tại thời điểm ảo hiện tại, báo lại UI
            secs = parse_rtc(msg.get("time"))
            node = i2c_node(self.wiring)
            if secs is not None:
                if node and rtc_addr(self.wiring["i2c"]) is not None:
                    m.cmd(f"sysbus.{node}.ds3231 SetTime {secs}")
                self.flush_uart()
                self.send({"type": "rtc", "time": msg["time"][:19], "ts": int(self.now_ms)})
        elif t == "mcp3008":                   # P4.0 (42.5): ch0..ch7 mV 0..5500; một kênh sai -> bỏ cả tin
            sp = spi_info(self.board, self.wiring)
            vals = {k: msg[k] for k in (f"ch{i}" for i in range(8)) if k in msg}
            if sp and sp["vref"] and vals and all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 5500
                                                  for v in vals.values()):
                for k, v in vals.items():
                    m.cmd(f'python "vhal_mcp3008_set({int(k[2])}, {v})"')
        elif t == "ds18b20":                   # P3 (35.3): id < số cảm biến, −55..125 °C; sai -> bỏ
            i, v = msg.get("id"), msg.get("temp")
            n_ow = int((self.wiring.get("onewire") or {}).get("sensors") or 0)
            if all(isinstance(x, int) and not isinstance(x, bool) for x in (i, v)) and 0 <= i < n_ow \
                    and -55000 <= v <= 125000:
                m.cmd(f'python "vhal_ds_set({i}, {v})"')
        elif t == "dht":                       # 13.6: m°C, m%RH; thiếu khóa nào giữ giá trị cũ
            tc, hm = msg.get("temp"), msg.get("hum")
            ok = lambda v, lo, hi: isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi
            if ok(tc, -40000, 80000) or ok(hm, 0, 100000):
                self.dht = (tc if ok(tc, -40000, 80000) else self.dht[0], hm if ok(hm, 0, 100000) else self.dht[1])
                m.cmd(f'python "vhal_dht_set({self.dht[0]}, {self.dht[1]})"')
        elif t == "distance":
            mm = msg.get("mm")
            if isinstance(mm, int) and not isinstance(mm, bool) and mm >= 0:
                mm = 0 if mm == 0 else max(20, min(4000, mm))
                m.cmd(f'python "vhal_distance_set({mm})"')
        elif t == "uart_rx":
            text = msg.get("text")
            if isinstance(text, str) and text:
                codes = list(text.encode("utf-8"))
                for k in range(0, len(codes), 256):
                    m.cmd(f'python "vhal_uart_rx({codes[k:k + 256]})"')

    def enc_apply(self):
        """Đẩy các cạnh encoder đã tới hạn (theo ms ảo) vào chân."""
        while self.enc_edges and self.enc_edges[0][0] <= self.now_ms + 1e-6:
            _, port, pin, lv = self.enc_edges.pop(0)
            self.set_input(port, pin, lv)

    def run_for(self, ms):
        if ms <= 0:
            return
        if self.enc_edges:                                  # đang quay encoder: chạy tới từng cạnh (2 ms)
            self.enc_apply()
            while ms > 0 and self.enc_edges:
                step = max(0.1, min(ms, self.enc_edges[0][0] - self.now_ms))
                self.mon.cmd(f'emulation RunFor "{step / 1000:.6f}"', timeout=600)
                self.now_ms += step
                ms -= step
                self.handle_events(self.mon.cmd('python "vhal_drain()"'))
                self.enc_apply()
            if ms <= 0:
                return
        if self.now_ms < 3 and ms > 1:
            # 3 ms đầu chạy từng 1 ms: SystemClock_Config đổi clock rất sớm, cần đồng bộ
            # tần số SysTick/timer (vhal_drain -> _clock_sync) trước khi tick đầu tiên lệch.
            step = min(ms, 1)
            self.run_for(step)
            return self.run_for(ms - step)
        self.mon.cmd(f'emulation RunFor "{ms / 1000:.6f}"', timeout=600)
        self.now_ms += ms
        self.handle_events(self.mon.cmd('python "vhal_drain()"'))

    @staticmethod
    def input_key(msg):
        """Đầu vào mức (nút, SW encoder, phím) mà tin này đổi; None nếu không phải."""
        t = msg.get("type")
        if t == "btn":
            return ("btn", msg.get("id"))
        if t == "keypad":
            return ("keypad", msg.get("key"))
        if t == "encoder" and "sw" in msg:
            return ("sw", msg.get("id"))
        if t == "joystick" and "sw" in msg:
            return ("jsw", msg.get("id"))
        return None

    def drain_inputs(self, block_s=0.0, split=False):
        """Áp các lệnh đang chờ. Trả về lệnh run cuối (nếu có) hoặc 'eof'.
        split (thời gian thực): Renode chậm hơn giờ thật nên một lát 20 ms có thể gom cả "nhấn" lẫn "nhả" cùng một
        nút/phím -> firmware không bao giờ thấy nhấn. Gặp tin đổi lại đầu vào đã đổi trong lượt này thì để nó (và mọi
        tin sau, giữ thứ tự) sang lát sau."""
        got, self.held = self.held, []
        try:
            if not got:
                got.append(self.inq.get(timeout=block_s) if block_s else self.inq.get_nowait())
            while True:
                got.append(self.inq.get_nowait())
        except queue.Empty:
            pass
        run = None
        touched = set()
        for n, msg in enumerate(got):
            if msg is None:
                return "eof"
            if msg.get("type") == "run":
                run = msg
                break
            k = self.input_key(msg) if split else None
            if k is not None and k in touched:
                self.held = got[n:]
                break
            if k is not None:
                touched.add(k)
            self.apply(msg)
        return run

    def stdin_reader(self):
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict):
                self.inq.put(msg)
        self.inq.put(None)

    def main(self):
        self.start()
        threading.Thread(target=self.stdin_reader, daemon=True).start()
        ready = {"type": "ready", "ts": 0, "emulator": "renode"}
        if self.virtual:
            ready["clock"] = "virtual"
        self.send(ready)
        # Chờ sync (bridge replay xong input rồi mới gửi), tối đa 3 s như firmware native
        end = time.monotonic() + 3
        while time.monotonic() < end:
            try:
                msg = self.inq.get(timeout=0.05)
            except queue.Empty:
                continue
            if msg is None:
                return
            if msg.get("type") == "sync":
                break
            self.apply(msg)
        if self.virtual:
            self.loop_virtual()
        else:
            self.loop_realtime()

    def loop_realtime(self):
        t0 = time.monotonic()
        while True:
            if self.drain_inputs(split=True) == "eof":
                return
            self.run_for(SLICE_MS)
            ahead = self.now_ms / 1000 - (time.monotonic() - t0)
            if ahead > 0:
                time.sleep(ahead)
            elif ahead < -0.5:          # chậm hơn thời gian thực: không cố đuổi
                t0 = time.monotonic() - self.now_ms / 1000

    def loop_virtual(self):
        limit = 0
        while True:
            r = self.drain_inputs(block_s=0.5)
            if r == "eof":
                return
            if not r:
                continue
            until = r.get("until")
            if not isinstance(until, (int, float)) or until <= limit:
                continue
            limit = until
            while self.now_ms < limit:
                self.run_for(min(100, limit - self.now_ms))
            self.flush_uart()
            self.send({"type": "time", "t": limit})

    def close(self):
        try:
            self.flush_uart()
        except Exception:
            pass
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        if self.pid:                                  # instance lấy từ pool: runner sở hữu và dọn
            subprocess.run(["taskkill", "/PID", str(self.pid), "/F"] if os.name == "nt" else ["kill", "-9", str(self.pid)],
                           capture_output=True)
            if self.pool_work:
                shutil.rmtree(self.pool_work, ignore_errors=True)
        shutil.rmtree(self.work, ignore_errors=True)


def main():
    tools.no_timer_throttle()        # tiến trình cầu nối chạy nền: không để Windows 11 bóp CPU/timer
    ap = argparse.ArgumentParser()
    ap.add_argument("elf")
    ap.add_argument("--board", default="nucleo_f446re")
    ap.add_argument("--wiring", help="đấu dây đã phân giải (api.build ghi ra wiring.json)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    r = Runner(a.board, a.elf, os.environ.get("VHAL_CLOCK") == "virtual", a.wiring)
    try:
        r.main()
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    except Exception as e:  # lỗi hạ tầng -> stderr (bridge bọc thành raw uart_tx)
        print(f"[vhal-renode] {e}", file=sys.stderr, flush=True)
        tail = log_tail(Path(r.pool_work or r.work) / "renode.log")
        if tail:
            print("[vhal-renode] renode.log:\n" + tail, file=sys.stderr, flush=True)
        return 2
    finally:
        r.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())

"""Chạy firmware ESP32 THẬT (flash image 4 MB) trong QEMU-Espressif, nói giao thức JSON-lines của vhal.

    python c-runtime/emu/qemu_runner.py --board esp32_arduino outdir/firmware.merged.bin

- UART0 <-> uart_tx / uart_rx (TCP serial của QEMU).
- GPIO / PWM / buzzer / nút / ADC đi qua agent (targets/esp32/vhal_esp32_agent.c): host đọc/ghi
  vùng RAM `vhal_mb` bằng kênh qtest của QEMU (chạy song song TCG).
- Mặc định chạy thời gian thực (nút Run trên UI).
- VHAL_CLOCK=virtual (chấm bài, PROJECT_SPEC 14.2): QEMU chạy với -icount (thời gian = số lệnh; CPU rảnh thì
  nhảy tới timer kế tiếp) nên tất định và thường nhanh hơn thời gian thực. Runner đặt breakpoint qua gdbstub
  ở `vhal_vt_bp` của agent: agent dừng cả máy ảo ở đầu setup() (thời điểm 0), ở mốc `until`, và khi hàng đợi
  sự kiện gần đầy. Mỗi lần dừng runner đọc hết sự kiện/UART/màn hình rồi mới báo {"type":"time"}; input gửi lúc
  dừng có hiệu lực đúng tại thời điểm đó.
"""
import argparse
import datetime
import json
import os
import queue
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402
import wiring  # noqa: E402

POLL_S = 0.015
EV_N = 256
OFF_HEAD, OFF_TAIL, OFF_EV = 8, 12, 16
OFF_IN = OFF_EV + EV_N * 12          # in_seq, mask_lo, mask_hi, level_lo, level_hi
OFF_ADC = OFF_IN + 20
# mailbox v2 (E1.3), ngay sau adc[10] + dropped
OFF_V2 = OFF_ADC + 44
OFF_TEMP, OFF_DHT_T, OFF_DHT_H, OFF_DIST = OFF_V2, OFF_V2 + 4, OFF_V2 + 8, OFF_V2 + 12
OFF_OLED_SEQ, OFF_OLED_FB = OFF_V2 + 16, OFF_V2 + 20
OFF_LCD_SEQ = OFF_OLED_FB + 1024
OFF_LCD_ROWS, OFF_LCD_CG, OFF_LCD_FLAGS = OFF_LCD_SEQ + 4, OFF_LCD_SEQ + 36, OFF_LCD_SEQ + 100
# mailbox v3 (E3): đồng hồ ảo; từ v3 thời điểm sự kiện là µs
OFF_V3 = OFF_LCD_FLAGS + 4
OFF_VT_MODE = OFF_V3
OFF_HALT = OFF_V3 + 4      # halt_reason, now_lo/hi, snap_head, snap_oled, snap_lcd, next_lo/hi, halt_seq
HALT_FMT = "<9I"
OFF_UNTIL = OFF_HALT + 36
# mailbox v4 (F5, PROJECT_SPEC 20.3): LCD 2004 + đồng hồ DS3231/DS1307, thêm ở cuối
OFF_V4 = OFF_UNTIL + 8
OFF_LCD4 = OFF_V4                     # 80 byte: 4 hàng × 20
OFF_RTC_IN = OFF_V4 + 80              # seq, lo, hi (host ghi lo/hi rồi tăng seq)
OFF_RTC_OUT = OFF_RTC_IN + 12         # seq, lo, hi (agent: firmware vừa đặt giờ)
RTC_EPOCH = datetime.datetime(2000, 1, 1)
# mailbox v5 (F6, PROJECT_SPEC 21.3): encoder (tổng nấc cộng dồn, nút) + bàn phím
OFF_V5 = OFF_RTC_OUT + 12
OFF_ENC_TOTAL, OFF_ENC_SW, OFF_KP = OFF_V5, OFF_V5 + 8, OFF_V5 + 16
OFF_ENV = OFF_KP + 4                  # mailbox v6 (P2a, 32.4): T m°C, H m%RH, P Pa, lux
OFF_MEAS = OFF_ENV + 16               # mailbox v7 (P2b, 33.4): ADS1115 A0..A3 mV, INA219 bus mV, dòng mA
OFF_MCP = OFF_MEAS + 24               # mailbox v8 (P2c, 34.5): mcp_drv, mcp_ext
OFF_DS = OFF_MCP + 8                  # mailbox v9 (P3, 35.4): DS18B20 id 0..3 m°C
OFF_WS_SEQ, OFF_WS_N, OFF_WS_GRB = OFF_DS + 16, OFF_DS + 20, OFF_DS + 24   # khung WS2812 (G R B mỗi LED)
OFF_V10 = OFF_WS_GRB + 192            # mailbox v10 (P4.0, 42.4): SPI
OFF_M38 = OFF_V10                     # host: MCP3008 ch0..7 mV
OFF_M72_SEQ, OFF_M72_N, OFF_M72_ROWS, OFF_M72_INT = OFF_V10 + 32, OFF_V10 + 36, OFF_V10 + 40, OFF_V10 + 72
OFF_SPI_WARN, OFF_SPL_HEAD = OFF_V10 + 76, OFF_V10 + 80
OFF_SPL, SPL_N, SPL_SZ = OFF_V10 + 88, 32, 144    # mục: t_us, hz, dev, mode, lsb, bus, len, nlog, tx[64], rx[64]
SPI_PORT = {1: "FSPI", 2: "HSPI", 3: "VSPI"}
SPI_WARN = [(1, "spi_bus", "[spi_bus] code truyen tren SPI bus khac bus noi thiet bi (vhal.json): thiet bi khong nhan"),
            (2, "spi_mode", "[spi_mode] SPI mode 1/2: max7219 lay mau o canh len SCK, can mode 0 (hoac 3) - khung bi bo qua"),
            (4, "spi_mode", "[spi_mode] SPI mode 1/2: mcp3008 lay mau o canh len SCK, can mode 0 (hoac 3) - khung bi bo qua"),
            (8, "spi_bit_order", "[spi_bit_order] max7219 nhan MSB truoc, code dat LSB first - khung bi bo qua"),
            (16, "spi_bit_order", "[spi_bit_order] mcp3008 nhan MSB truoc, code dat LSB first - khung bi bo qua"),
            (32, "spi_speed", "[spi_speed] SCK vuot toi da cua max7219 (10 MHz): mach that co the doc/ghi sai"),
            (64, "spi_speed", "[spi_speed] SCK vuot toi da cua mcp3008: mach that co the doc/ghi sai"),
            (128, "spi_cs_conflict", "[spi_cs_conflict] MAX7219 va MCP3008 cung duoc chon (CS cung thap): tren mach that "
                                     "hai chip tranh duong MISO"),
            (256, "spi_nss_hard", "[spi_nss_hard] CS phan cung (setHwCs / spiAttachSS) chua mo phong: keo CS bang "
                                  "digitalWrite - thiet bi khong duoc chon")]
KP_LAYOUT = "123A456B789C*0#D"
UART0_INT_ENA = 0x3FF4000C
UART_TX_INTS = (1 << 1) | (1 << 12) | (1 << 13) | (1 << 14)    # TXFIFO_EMPTY, TX_BRK_DONE/IDLE, TX_DONE
# FreeRTOS (IDF): biến nội bộ đọc qua qtest để biết firmware có đang "yên lặng" không
RTOS_SYMS = ("pxReadyTasksLists", "xPendingReadyList", "xYieldPending", "xNextTaskUnblockTime", "xTickCount")
RTOS_PRIOS = 25                  # configMAX_PRIORITIES; List_t = 20 byte
PORT_MAX_DELAY = 0xFFFFFFFF
VT_BOOT, VT_UNTIL, VT_DRAIN = 1, 2, 3
MB_SIZE = OFF_ADC + 40 + 4
MAGIC = 0x4C414856
# -icount shift=N: mỗi lệnh = 2^N ns ảo. 3 = ~125 triệu lệnh/s ảo, gần chip 240 MHz: thư viện đếm vòng như
# Adafruit DHT cần CPU đủ nhanh (shift 5 chậm ~7 lần chip thật: pinMode + chờ 55 µs đã lỡ pha mở đầu của DHT,
# thư viện lệch 1 bit rồi chờ mãi khi khóa ngắt -> watchdog reset). Khởi động tới setup() ~7 s thật.
# VHAL_QEMU_SHIFT ghi đè (thử nghiệm).
ICOUNT_SHIFT = int(os.environ.get("VHAL_QEMU_SHIFT", "3"))
UART0_STATUS = 0x3FF4001C


def board_info(board, wiring_path=None):
    """(LED gpio, [(nút gpio, active_low)], kênh ADC1, buzzer gpio) theo đấu dây (13.5)."""
    w = wiring.load(board, wiring_path)
    leds = [wiring.gpio(p) for p in w["leds"]]
    btns = [(wiring.gpio(b["pin"]), bool(b["active_low"])) for b in w["buttons"]]
    adc = [wiring.adc1(board)[wiring.gpio(p)] for p in w["adc"]]
    buzzer = wiring.gpio(w["buzzer"]) if w.get("buzzer") else None
    return leds, btns, adc, buzzer, w


# M2 (37.3): máy QEMU, nm, địa chỉ UART0 theo chip
CHIP = {"esp32": {"machine": "esp32", "nm": "esp-x32/*/bin/xtensa-esp32-elf-nm.exe", "uart0": 0x3FF40000},
        "esp32s3": {"machine": "esp32s3", "nm": "esp-x32/*/bin/xtensa-esp32s3-elf-nm.exe", "uart0": 0x60000000},
        "esp32c3": {"machine": "esp32c3", "nm": "esp-rv32/*/bin/riscv32-esp-elf-nm.exe", "uart0": 0x60000000}}


def elf_symbols(elf, *names, chip="esp32"):
    nm = None
    for p in sorted((tools.TOOLS / "arduino-data" / "packages" / "esp32" / "tools").glob(CHIP[chip]["nm"])):
        nm = p
    if not nm:
        raise RuntimeError(f"Không tìm thấy nm cho {chip}")
    out = subprocess.run([str(nm), str(elf)], capture_output=True, text=True).stdout
    res = []
    for name in names:
        m = re.search(rf"^([0-9a-fA-F]+) [DdBbTt] {name}$", out, re.M)
        res.append(int(m.group(1), 16) if m else None)
    return res


def elf_symbol(elf, name, chip="esp32"):
    addr = elf_symbols(elf, name, chip=chip)[0]
    if addr is None:
        raise RuntimeError(f"ELF không có {name} (thiếu agent?)")
    return addr


no_timer_throttle = tools.no_timer_throttle   # chuyển sang tools.py (dùng chung với Renode)


def free_port():
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def connect(port, timeout=20):
    end = time.monotonic() + timeout
    while True:
        try:
            s = socket.create_connection(("127.0.0.1", port), timeout=2)
            s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)   # hỏi-đáp nhỏ: Nagle làm mỗi lượt chậm hàng chục ms
            return s
        except OSError:
            if time.monotonic() > end:
                raise RuntimeError(f"QEMU không mở cổng {port}")
            time.sleep(0.05)


class QTest:
    def __init__(self, sock):
        self.s = sock
        self.f = sock.makefile("rb")
        self.lock = threading.Lock()

    def cmd(self, line):
        with self.lock:
            self.s.sendall((line + "\n").encode())
            while True:
                r = self.f.readline().decode().strip()
                if not r:
                    raise RuntimeError("qtest đóng")
                if r.startswith("OK") or r.startswith("FAIL") or r.startswith("ERR"):
                    if not r.startswith("OK"):
                        raise RuntimeError(f"qtest: {line} -> {r}")
                    return r[2:].strip()
                # dòng khác (VD IRQ async) -> bỏ qua

    def read(self, addr, size):
        r = self.cmd(f"read {addr:#x} {size:#x}")
        return bytes.fromhex(r[2:] if r.startswith("0x") else r)

    def writel(self, addr, val):
        self.cmd(f"writel {addr:#x} {val & 0xFFFFFFFF:#x}")

    def readl(self, addr):
        return struct.unpack("<I", self.read(addr, 4))[0]


class GDB:
    """Client gdbstub tối thiểu (all-stop): breakpoint + continue + chờ dừng."""

    def __init__(self, sock):
        self.s = sock
        self.s.settimeout(None)
        self.buf = b""
        # KHÔNG gửi '+' (ack): gdbstub chế độ system của QEMU không chờ ack, mà một byte bất kỳ tới lúc máy ảo
        # đang chạy bị coi là lệnh ngắt -> dừng sai chỗ (rồi runner ghi PC = crash firmware).
        self.ack = False
        self.pc_reg = 0                   # M2: Runner đặt 32 cho RISC-V (ESP32-C3)
        self.cmd("QStartNoAckMode")

    def _send(self, data):
        self.s.sendall(b"$" + data.encode() + b"#%02x" % (sum(data.encode()) & 0xFF))

    def _recv(self):
        while True:
            i = self.buf.find(b"$")
            if i >= 0:
                j = self.buf.find(b"#", i)
                if j >= 0 and len(self.buf) >= j + 3:
                    data, self.buf = self.buf[i + 1:j], self.buf[j + 3:]
                    if self.ack:
                        self.s.sendall(b"+")
                    return data.decode("ascii", "replace")
            d = self.s.recv(4096)
            if not d:
                raise EOFError("gdbstub đóng")
            self.buf += d

    def cmd(self, data):
        self._send(data)
        return self._recv()

    def set_bp(self, at, after):
        """Breakpoint ở `at`; chạy tiếp từ đó bằng cách đặt PC = `after` (lệnh kế tiếp)."""
        self.after = after
        self.at_bp = False
        return self.cmd(f"Z0,{at:x},2") == "OK"

    @staticmethod
    def _pkt(data):
        return b"$" + data.encode() + b"#%02x" % (sum(data.encode()) & 0xFF)

    def cont(self):
        """Chạy tiếp tới lần dừng kế tiếp; trả gói dừng (T05..., W/X = QEMU thoát).
        Đang đứng ở breakpoint: ghi PC (thanh ghi 0 của Xtensa) = lệnh sau nop rồi 'c', hai gói gửi dồn một lần
        (gdbstub xử lý tuần tự, chế độ system không chờ ack)."""
        if self.at_bp:
            self.s.sendall(self._pkt(f"P{self.pc_reg:x}=" + struct.pack("<I", self.after).hex()) + self._pkt("c"))
            if self._recv() != "OK":
                raise RuntimeError("gdbstub không ghi được PC")
        else:
            self._send("c")
        r = self._recv()
        self.at_bp = r[:1] == "T"
        return r


class Runner:
    def __init__(self, board, image, elf, wiring_path=None, virtual=False):
        self.board = board
        self.chip = wiring.project.board_profile(board).get("chip") or "esp32"     # M2
        self.uart0 = CHIP[self.chip]["uart0"]
        self.virtual = virtual
        self.version = 0
        self.us_ref = 0               # mốc mở rộng thời điểm sự kiện 32 bit (µs) -> 64 bit
        self.t0_us = 0                # đồng hồ ảo: esp_timer lúc dừng khởi động (thời điểm 0)
        self.halt_seq = 0             # đồng hồ ảo: lần dừng gần nhất của agent
        self.reported = 0             # đồng hồ ảo: mốc `time` đã báo cho bridge (ms)
        self.held = []                # đồng hồ ảo: sự kiện có ts sau mốc đã báo, chờ gửi
        self.leds, self.btns, self.adc_ch, self.buzzer, self.wiring = board_info(board, wiring_path)
        self.servo_pins = [wiring.gpio(x) for x in self.wiring.get("servo") or []]
        # P2c (34.4): linh kiện trên chân mở rộng — (slot, bit MCP / kênh PCA), trạng thái đã gửi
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
        rgb = self.wiring.get("rgb")
        self.rgb_pins = [wiring.gpio(rgb[k]) for k in ("r", "g", "b")] if rgb else []
        self.rgb_ca = bool(rgb and rgb.get("common_anode"))
        self.rgb_val = [0, 0, 0]
        self.rgb_last = None
        self.v2 = False
        self.inputs = {OFF_TEMP: 25000, OFF_DHT_T: 25000, OFF_DHT_H: 60000, OFF_DIST: 1000}
        self.oled_seq = self.lcd_seq = 0
        self.rtc_out_seq = None
        i2c = self.wiring.get("i2c") or {}
        self.lcd4 = i2c.get("lcd2004") is not None and i2c.get("lcd1602") is None
        self.has_rtc = any(i2c.get(k) is not None for k in ("ds3231", "ds1307"))
        # F6: motor ghép từ mức IN1/IN2 (EV_GPIO) + duty EN (EV_PWM / EV_GPIO); encoder / bàn phím ghi mailbox v5
        self.motors = [(wiring.gpio(m["in1"]), wiring.gpio(m["in2"]), wiring.gpio(m["en"]) if m.get("en") else None)
                       for m in (self.wiring.get("motors") or []) if m]
        self.mot_lv, self.mot_duty, self.mot_last = {}, {}, {}
        self.enc_total = [0, 0]
        self.env = [25000, 50000, 101325, 100]     # P2a
        self.meas = [0, 0, 0, 0, 5000, 0]          # P2b
        ow = self.wiring.get("onewire") or {}        # P3 (35.3)
        self.ds_n = ow.get("sensors") or 0 if ow.get("pin") else 0
        self.ds = [25000] * 4
        ws = self.wiring.get("ws2812") or {}
        self.ws_count = ws.get("count") or 0 if ws.get("pin") else 0
        self.ws_seq, self.ws_last = 0, None
        sp = self.wiring.get("spi") or {}            # P4.0 (42.4)
        self.spi_port = sp.get("bus")
        self.m72_count = (sp.get("max7219") or {}).get("count") or 0 if (sp.get("max7219") or {}).get("cs") else 0
        self.has_m38 = bool((sp.get("mcp3008") or {}).get("cs"))
        self.m38 = [0] * 8
        self.m72_seq, self.m72_last = 0, None
        self.spl_tail, self.spi_warned = 0, 0
        self.spl_items, self.spl_drop, self.spl_flush_t, self.spl_win = [], 0, 0.0, (0.0, 0)
        self.kp_mask = 0
        self.work = Path(tempfile.mkdtemp(prefix="vhal-qemu-"))
        shutil.copy(image, self.work / "flash.bin")
        self.mb = elf_symbol(elf, "vhal_mb", chip=self.chip)
        syms = elf_symbols(elf, "vhal_vt_bp_at", "vhal_vt_bp_after", *RTOS_SYMS, chip=self.chip)
        self.bp = syms[:2]
        self.rtos = None if None in syms[2:] else syms[2:]       # thiếu -> không bỏ qua bước nào (vẫn đúng)
        self.next_alarm = 0
        if virtual and None in self.bp:
            raise RuntimeError("Firmware build bằng agent cũ (thiếu vhal_vt_bp_at): build lại để chấm bằng đồng hồ ảo")
        self.out_lock = threading.Lock()
        self.inq = queue.Queue()
        self.proc = None
        self.levels = {pin: (1 if al else 0) for pin, al in self.btns}
        self.adc = [0] * 10
        # P1 (31.3): joystick = 2 kênh ADC1 + SW là chân vào qua mặt nạ mức như nút (nhấn = 0, nhả = 1)
        self.joys = [(wiring.adc1(board)[wiring.gpio(j["x"])], wiring.adc1(board)[wiring.gpio(j["y"])],
                      wiring.gpio(j["sw"]) if j.get("sw") else None)
                     for j in (self.wiring.get("joysticks") or []) if j]
        for chx, chy, sw in self.joys:
            self.adc[chx] = self.adc[chy] = 2048
            if sw is not None:
                self.levels[sw] = 1
        self.pwm_last = {}
        self.tone_last = 0
        self.t0 = time.monotonic()
        self.tail = 0
        self.mb_ok = False
        self.fw_offset = None

    def send(self, obj):
        # Đồng hồ ảo: máy ảo có thể đã đi quá mốc đã báo (lần dừng trễ vì core kia khóa ngắt) -> sự kiện có ts sau
        # mốc được giữ lại, gửi trước lần `time` đầu tiên phủ được nó (10.2: output trước `time T` có ts <= T)
        if self.virtual and obj.get("type") not in ("ready", "time") and obj.get("ts", 0) > self.reported:
            self.held.append(obj)
            return
        with self.out_lock:
            sys.stdout.write(json.dumps(obj, ensure_ascii=False, separators=(",", ":")) + "\n")
            sys.stdout.flush()

    def report_time(self, t):
        self.reported = t
        held, self.held = self.held, []
        for obj in held:
            self.send(obj)
        self.send({"type": "time", "t": t})

    def now_ms(self):
        """Thời điểm hiện tại theo đồng hồ firmware (ước lượng): QEMU boot chậm hơn thời gian thực,
        nên lấy độ lệch từ sự kiện mailbox gần nhất (ts firmware so với đồng hồ host)."""
        wall = int((time.monotonic() - self.t0) * 1000)
        return max(0, wall - self.fw_offset) if self.fw_offset is not None else 0

    def start(self):
        exe = tools.qemu_riscv32() if self.chip == "esp32c3" else tools.qemu_xtensa()
        if not exe:
            raise RuntimeError("Không tìm thấy QEMU cho %s (C:\\vhal-tools\\qemu, qemu-riscv32)" % self.chip)
        p_ser, p_qt, p_gdb = free_port(), free_port(), free_port()
        extra = []
        if self.virtual:
            # -S: CPU đứng yên tới khi gdb cho chạy (đặt breakpoint trước lệnh đầu tiên)
            # -seed / -rtc clock=vm: bộ sinh số ngẫu nhiên phần cứng (esp32.rng) và RTC không lấy từ máy thật,
            # không thì đường chạy khởi động mỗi lần một khác.
            extra = ["-icount", f"shift={ICOUNT_SHIFT},align=off,sleep=off", "-seed", "1",
                     "-rtc", "base=2026-01-01T00:00:00,clock=vm",
                     "-gdb", f"tcp:127.0.0.1:{p_gdb},nodelay=on", "-S"]
        self.proc = subprocess.Popen(
            [str(exe), "-machine", CHIP[self.chip]["machine"], "-accel", "tcg", "-display", "none", "-monitor", "none",
             # VHAL_QEMU_REBOOT=1 (gỡ lỗi): không thoát khi firmware reset, để đọc được log panic
             *([] if os.environ.get("VHAL_QEMU_REBOOT") else ["-no-reboot"]),
             "-drive", f"file={(self.work / 'flash.bin').as_posix()},if=mtd,format=raw",
             "-serial", f"tcp:127.0.0.1:{p_ser},server=on,wait=on",
             "-qtest", f"tcp:127.0.0.1:{p_qt},server=on,wait=off,nodelay=on", "-qtest-log", "NUL", *extra],
            # stderr KHÔNG được là pipe không ai đọc: đầy pipe -> QEMU đứng cả VM.
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
            stderr=open(self.work / "qemu.log", "wb"))
        # Đồng hồ ảo: mỗi lần dừng ở breakpoint, gdbstub xóa bộ đệm mã dịch (tb_flush) nên chạy tiếp tốn ~9 ms dịch
        # lại; không để Windows làm tròn thêm các lần chờ lên 15,6 ms. Thời gian thực (UI): không để Windows 11 bóp
        # CPU/timer của QEMU chạy nền (F6 stepper chậm / watchdog reset, 2026-12-01).
        no_timer_throttle(self.proc)
        self.ser = connect(p_ser)          # QEMU chỉ bắt đầu chạy CPU sau khi serial được nối
        self.ser.settimeout(None)
        self.qt = QTest(connect(p_qt))
        if self.virtual:
            self.gdb = GDB(connect(p_gdb))
            self.gdb.pc_reg = 32 if self.chip == "esp32c3" else 0     # M2: PC = thanh ghi 0 (Xtensa) / 32 (RISC-V)
            if not self.gdb.set_bp(*self.bp):
                raise RuntimeError("gdbstub QEMU không đặt được breakpoint")
        self.t0 = time.monotonic()

    # ---------- UART ----------
    def uart_reader(self):
        buf = b""
        while True:
            try:
                d = self.ser.recv(4096)
            except OSError:
                break
            if not d:
                break
            buf += d
            while b"\n" in buf:
                line, buf = buf.split(b"\n", 1)
                self.send({"type": "uart_tx", "text": (line + b"\n").decode("utf-8", "replace"), "ts": self.now_ms()})
            if buf and not self.ser_has_more():
                self.send({"type": "uart_tx", "text": buf.decode("utf-8", "replace"), "ts": self.now_ms()})
                buf = b""
        self.inq.put(None)

    def ser_has_more(self):
        import select
        r, _, _ = select.select([self.ser], [], [], 0.01)
        return bool(r)

    # ---------- mailbox ----------
    def push_inputs(self):
        if not self.mb_ok:
            return
        mask = level = 0
        pins = [pin for pin, _ in self.btns if pin >= 0] + [sw for _, _, sw in self.joys if sw is not None]
        for pin in pins:
            mask |= 1 << pin
            level |= (self.levels[pin] & 1) << pin
        q = self.qt
        q.writel(self.mb + OFF_IN + 4, mask)
        q.writel(self.mb + OFF_IN + 8, mask >> 32)
        q.writel(self.mb + OFF_IN + 12, level)
        q.writel(self.mb + OFF_IN + 16, level >> 32)
        for ch in range(10):
            q.writel(self.mb + OFF_ADC + 4 * ch, self.adc[ch])
        if self.v2:
            for off, v in self.inputs.items():
                q.writel(self.mb + off, v & 0xFFFFFFFF)
        if self.version >= 6:                         # P2a: BME280 / BH1750
            for k in range(4):
                q.writel(self.mb + OFF_ENV + 4 * k, self.env[k] & 0xFFFFFFFF)
        if self.version >= 10 and self.has_m38:       # P4.0: MCP3008
            for k in range(8):
                q.writel(self.mb + OFF_M38 + 4 * k, self.m38[k])
        if self.version >= 9:                         # P3: DS18B20
            for k in range(4):
                q.writel(self.mb + OFF_DS + 4 * k, self.ds[k] & 0xFFFFFFFF)
        if self.version >= 7:                         # P2b: ADS1115 / INA219
            for k in range(6):
                q.writel(self.mb + OFF_MEAS + 4 * k, self.meas[k] & 0xFFFFFFFF)
        if self.version >= 8 and self.mcp_btns:       # P2c: nút trên chân MCP23017
            drv = ext = 0
            for i, (bit, al) in self.mcp_btns.items():
                pressed = i in self.mcp_pressed
                if not al:
                    drv |= 1 << bit
                    ext |= (1 << bit) if pressed else 0
                elif pressed:
                    drv |= 1 << bit
            q.writel(self.mb + OFF_MCP, drv)
            q.writel(self.mb + OFF_MCP + 4, ext)
        seq = struct.unpack("<I", q.read(self.mb + OFF_IN, 4))[0]
        q.writel(self.mb + OFF_IN, seq + 1)

    def apply(self, msg):
        t = msg.get("type")
        if t == "btn":
            i, st = msg.get("id"), msg.get("state")
            if isinstance(i, int) and 0 <= i < len(self.btns) and st in (0, 1):
                pin, al = self.btns[i]
                if i in self.mcp_btns:                  # P2c: mô hình MCP23017 trong agent lái chân
                    (self.mcp_pressed.add if st == 1 else self.mcp_pressed.discard)(i)
                else:
                    self.levels[pin] = int((st == 1) != al)
                self.push_inputs()
        elif t == "adc":
            ch, v = msg.get("ch"), msg.get("val")
            if isinstance(ch, int) and 0 <= ch < len(self.adc_ch) and isinstance(v, int) and 0 <= v <= 4095:
                self.adc[self.adc_ch[ch]] = v
                self.push_inputs()
        elif t in ("ads1115", "ina219"):                 # P2b (33.4): một trường sai -> bỏ cả tin
            lim = {"a0": (0, -300, 6000), "a1": (1, -300, 6000), "a2": (2, -300, 6000), "a3": (3, -300, 6000),
                   "bus_mv": (4, 0, 26000), "current_ma": (5, -3200, 3200)}
            keys = ("a0", "a1", "a2", "a3") if t == "ads1115" else ("bus_mv", "current_ma")
            vals = {k: msg[k] for k in keys if k in msg}
            if not vals or not all(isinstance(v, int) and not isinstance(v, bool) and lim[k][1] <= v <= lim[k][2]
                                   for k, v in vals.items()):
                return
            for k, v in vals.items():
                self.meas[lim[k][0]] = v
            if self.version >= 7:
                for k in range(6):
                    self.qt.writel(self.mb + OFF_MEAS + 4 * k, self.meas[k] & 0xFFFFFFFF)
        elif t in ("bme280", "bh1750"):                  # P2a (32.4): một trường sai -> bỏ cả tin
            lim = {"temp": (0, -40000, 85000), "hum": (1, 0, 100000), "press": (2, 30000, 110000), "lux": (3, 0, 100000)}
            keys = ("temp", "hum", "press") if t == "bme280" else ("lux",)
            vals = {k: msg[k] for k in keys if k in msg}
            if not vals or not all(isinstance(v, int) and not isinstance(v, bool) and lim[k][1] <= v <= lim[k][2]
                                   for k, v in vals.items()):
                return
            for k, v in vals.items():
                self.env[lim[k][0]] = v
            if self.version >= 6:
                for k in range(4):
                    self.qt.writel(self.mb + OFF_ENV + 4 * k, self.env[k] & 0xFFFFFFFF)
        elif t == "joystick":                           # P1 (31.3): một trường sai -> bỏ cả tin
            i = msg.get("id")
            if not isinstance(i, int) or isinstance(i, bool) or not 0 <= i < len(self.joys):
                return
            vals = {k: msg[k] for k in ("x", "y", "sw") if k in msg}
            if not vals or not all(isinstance(v, int) and not isinstance(v, bool) for v in vals.values())                     or not all(0 <= vals[k] <= 4095 for k in ("x", "y") if k in vals) or vals.get("sw", 0) not in (0, 1):
                return
            chx, chy, sw = self.joys[i]
            if "x" in vals:
                self.adc[chx] = vals["x"]
            if "y" in vals:
                self.adc[chy] = vals["y"]
            if "sw" in vals and sw is not None:
                self.levels[sw] = 0 if vals["sw"] else 1
            self.push_inputs()
        elif t == "mcp3008":                             # P4.0 (42.5): ch0..ch7 mV 0..5500; một kênh sai -> bỏ cả tin
            vals = {k: msg[k] for k in (f"ch{i}" for i in range(8)) if k in msg}
            if not self.has_m38 or not vals or not all(isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 5500
                                                       for v in vals.values()):
                return
            for k, v in vals.items():
                self.m38[int(k[2])] = v
            if self.version >= 10:
                for i in range(8):
                    self.qt.writel(self.mb + OFF_M38 + 4 * i, self.m38[i])
        elif t == "ds18b20":                             # P3 (35.3): id < số cảm biến, −55..125 °C; sai -> bỏ
            i, v = msg.get("id"), msg.get("temp")
            if not all(isinstance(x, int) and not isinstance(x, bool) for x in (i, v)) \
                    or not 0 <= i < self.ds_n or not -55000 <= v <= 125000:
                return
            self.ds[i] = v
            if self.version >= 9:
                self.qt.writel(self.mb + OFF_DS + 4 * i, v & 0xFFFFFFFF)
        elif t == "temp" and isinstance(msg.get("val"), int):
            self.inputs[OFF_TEMP] = max(-55000, min(125000, msg["val"]))
            self.push_inputs()
        elif t == "dht":
            if isinstance(msg.get("temp"), int):
                self.inputs[OFF_DHT_T] = max(-40000, min(80000, msg["temp"]))
            if isinstance(msg.get("hum"), int):
                self.inputs[OFF_DHT_H] = max(0, min(100000, msg["hum"]))
            self.push_inputs()
        elif t == "distance" and isinstance(msg.get("mm"), int):
            mm = msg["mm"]
            self.inputs[OFF_DIST] = 0 if mm <= 0 else max(20, min(4000, mm))
            self.push_inputs()
        elif t == "encoder" and self.version >= 5:      # F6 (21.3)
            i = msg.get("id")
            if not isinstance(i, int) or not 0 <= i < 2:
                return
            st, sw = msg.get("steps"), msg.get("sw")
            q = self.qt
            if isinstance(st, int) and not isinstance(st, bool) and st and -100 <= st <= 100:
                self.enc_total[i] += st
                q.writel(self.mb + OFF_ENC_TOTAL + 4 * i, self.enc_total[i] & 0xFFFFFFFF)
            if sw in (0, 1):
                q.writel(self.mb + OFF_ENC_SW + 4 * i, sw)
        elif t == "keypad" and self.version >= 5:
            k, st = msg.get("key"), msg.get("state")
            if isinstance(k, str) and len(k) == 1 and k in KP_LAYOUT and st in (0, 1):
                bit = 1 << KP_LAYOUT.index(k)
                self.kp_mask = (self.kp_mask | bit) if st else (self.kp_mask & ~bit)
                self.qt.writel(self.mb + OFF_KP, self.kp_mask)
        elif t == "rtc" and self.version >= 4:
            try:
                secs = int((datetime.datetime.strptime(str(msg.get("time")), "%Y-%m-%dT%H:%M:%S") - RTC_EPOCH).total_seconds())
            except ValueError:
                return
            if 0 <= secs < 100 * 366 * 86400:
                q = self.qt
                q.writel(self.mb + OFF_RTC_IN + 4, secs & 0xFFFFFFFF)
                q.writel(self.mb + OFF_RTC_IN + 8, secs >> 32)
                q.writel(self.mb + OFF_RTC_IN, (q.readl(self.mb + OFF_RTC_IN) + 1) & 0xFFFFFFFF)
                self.send({"type": "rtc", "time": msg["time"], "ts": self.now_ms()})
        elif t == "uart_rx":
            text = msg.get("text")
            if isinstance(text, str) and text:
                self.ser.sendall(text.encode("utf-8"))

    def mb_open(self):
        q = self.qt
        if struct.unpack("<I", q.read(self.mb, 4))[0] != MAGIC:
            return False
        self.mb_ok = True
        self.version = q.readl(self.mb + 4)
        self.v2 = self.version >= 2
        self.tail = q.readl(self.mb + OFF_TAIL)
        return True

    def ev_ms(self, t):
        """Thời điểm sự kiện -> ms của firmware. v3: µs 32 bit (mở rộng theo mốc gần nhất); cũ: ms."""
        if self.version < 3:
            return t
        d = ((t - self.us_ref + 0x80000000) & 0xFFFFFFFF) - 0x80000000
        us = self.us_ref + d
        self.us_ref = max(self.us_ref, us)
        return max(0, (us - self.t0_us) // 1000)

    def poll(self, screen_ts=None, snap=False):
        """snap: máy ảo đang dừng, dùng head / số khung agent đã chép sẵn (ít lượt hỏi-đáp qtest)."""
        q = self.qt
        if not self.mb_ok:
            if not self.mb_open():
                return
            self.push_inputs()
        if self.v2:
            self.poll_screens(screen_ts, (self.snap_oled, self.snap_lcd) if snap else None)
        head = self.snap_head if snap else q.readl(self.mb + OFF_HEAD)
        n = (head - self.tail) & 0xFFFFFFFF
        if not n:
            return
        n = min(n, EV_N)
        first = self.tail % EV_N
        if first + n <= EV_N:                        # đọc đúng phần cần (thường chỉ vài sự kiện)
            raw = bytes(first * 12) + q.read(self.mb + OFF_EV + first * 12, n * 12)
        else:
            raw = q.read(self.mb + OFF_EV, EV_N * 12)
        for k in range(n):
            idx = (self.tail + k) % EV_N
            t, code, val = struct.unpack_from("<III", raw, idx * 12)
            self.event(self.ev_ms(t), code >> 8, code & 0xFF, val)
        self.tail = (self.tail + n) & 0xFFFFFFFF
        q.writel(self.mb + OFF_TAIL, self.tail)

    def poll_spi(self, q, ts):
        """P4.0 (42.4–42.5): ảnh MAX7219 (m72_seq), cảnh báo SPI (in một lần), vòng log SPI -> tin spi_log gom theo
        thời gian thực: <= 10 tin/s, <= 200 mục/s, thừa thì đếm dropped."""
        if self.m72_count:
            seq = q.readl(self.mb + OFF_M72_SEQ)
            if seq != self.m72_seq:
                self.m72_seq = seq
                n = self.m72_count
                rows = q.read(self.mb + OFF_M72_ROWS, 8 * n)
                inten = q.read(self.mb + OFF_M72_INT, n)
                mods = [{"rows": rows[8 * k:8 * k + 8].hex(), "intensity": inten[k] & 15} for k in range(n)]
                if mods != self.m72_last:
                    self.m72_last = mods
                    self.send({"type": "max7219", "mods": mods, "ts": ts})
        warn = q.readl(self.mb + OFF_SPI_WARN)
        for bit, _, text in SPI_WARN:
            if warn & bit and not self.spi_warned & bit:
                self.spi_warned |= bit
                print(f"[vhal] WARN: {text}", file=sys.stderr, flush=True)
        head = q.readl(self.mb + OFF_SPL_HEAD)
        n = (head - self.spl_tail) & 0xFFFFFFFF
        if n > SPL_N:                                  # agent đã đè mục chưa đọc
            self.spl_drop += n - SPL_N
            self.spl_tail = (head - SPL_N) & 0xFFFFFFFF
            n = SPL_N
        now = time.monotonic()
        w0, wn = self.spl_win
        if now - w0 >= 1.0:
            w0, wn = now, 0
        names = {0: None, 1: "max7219", 2: "mcp3008", 3: "max7219"}
        sp = self.wiring.get("spi") or {}
        css = {"max7219": (sp.get("max7219") or {}).get("cs"), "mcp3008": (sp.get("mcp3008") or {}).get("cs")}
        for k in range(n):
            idx = (self.spl_tail + k) % SPL_N
            raw = q.read(self.mb + OFF_SPL + idx * SPL_SZ, SPL_SZ)
            t_us, hz, dev, mode, lsb, bus, ln, nlog = struct.unpack_from("<IIBBBBHH", raw, 0)
            if wn >= 200:
                self.spl_drop += 1
                continue
            wn += 1
            d = names.get(dev & 3)
            it = {"t": self.ev_ms(t_us), "dev": d, "cs": css.get(d) if d else None,
                  "tx": raw[16:16 + nlog].hex(), "rx": raw[80:80 + nlog].hex(), "mode": mode, "hz": hz}
            if ln > nlog:
                it["len"] = ln
            if lsb:
                it["lsb"] = True
            if dev & 3 == 3:
                it["selected"] = [{"dev": "max7219", "cs": css["max7219"]}, {"dev": "mcp3008", "cs": css["mcp3008"]}]
            self.spl_items.append(it)
            self.spl_bus = SPI_PORT.get(bus, self.spi_port or f"SPI{bus}")
        self.spl_win = (w0, wn)
        self.spl_tail = (self.spl_tail + n) & 0xFFFFFFFF
        if (self.spl_items or self.spl_drop) and now - self.spl_flush_t >= 0.1:
            self.spl_flush_t = now
            self.send({"type": "spi_log", "bus": getattr(self, "spl_bus", None) or self.spi_port or "SPI",
                       "items": self.spl_items, "dropped": self.spl_drop, "ts": ts})
            self.spl_items, self.spl_drop = [], 0

    def poll_screens(self, ts=None, seqs=None):
        """OLED / LCD: agent tăng bộ đếm sau mỗi khung mới (~40 Hz)."""
        q = self.qt
        oseq, lseq = seqs or (q.readl(self.mb + OFF_OLED_SEQ), q.readl(self.mb + OFF_LCD_SEQ))
        if ts is None:
            ts = self.now_ms()
        if oseq != self.oled_seq:
            self.oled_seq = oseq
            fb = q.read(self.mb + OFF_OLED_FB, 1024)
            self.send({"type": "oled", "w": 128, "h": 64, "layout": "row_major_msb", "data": fb.hex(), "ts": ts})
        if lseq != self.lcd_seq:
            self.lcd_seq = lseq
            raw = q.read(self.mb + OFF_LCD_ROWS, 100)
            flags = struct.unpack("<I", q.read(self.mb + OFF_LCD_FLAGS, 4))[0]
            msg = {"type": "lcd", "rows": [raw[0:16].hex(), raw[16:32].hex()]}
            if self.lcd4 and self.version >= 4:            # F5: LCD 2004
                r4 = q.read(self.mb + OFF_LCD4, 80)
                msg = {"type": "lcd", "rows": [r4[i * 20:(i + 1) * 20].hex() for i in range(4)], "cols": 20}
            msg.update({"cgram": bytes(b & 0x1F for b in raw[32:96]).hex(), "bl": flags & 1, "on": (flags >> 1) & 1,
                        "cursor": [(flags >> 4) & 0xF, (flags >> 8) & 0xFF, (flags >> 16) & 3], "ts": ts})
            self.send(msg)
        if self.version >= 9 and self.ws_count > 1:        # P3: khung WS2812 mới (agent tăng ws_seq); 1 LED đi qua sự kiện
            seq = q.readl(self.mb + OFF_WS_SEQ)
            if seq != self.ws_seq:
                self.ws_seq = seq
                grb = q.read(self.mb + OFF_WS_GRB, 3 * self.ws_count)
                px = " ".join(f"{grb[3 * i + 1]:02x}{grb[3 * i]:02x}{grb[3 * i + 2]:02x}" for i in range(self.ws_count))
                if px != self.ws_last:
                    self.ws_last = px
                    self.send({"type": "ws2812", "pixels": px, "ts": ts})
        if self.version >= 10 and (self.m72_count or self.has_m38):
            self.poll_spi(q, ts)
        if self.version >= 4 and self.has_rtc:             # firmware vừa ghi giờ vào DS3231/DS1307
            seq, lo, hi = struct.unpack("<3I", q.read(self.mb + OFF_RTC_OUT, 12))
            if self.rtc_out_seq is None:
                self.rtc_out_seq = seq
            elif seq != self.rtc_out_seq:
                self.rtc_out_seq = seq
                when = RTC_EPOCH + datetime.timedelta(seconds=(hi << 32) | lo)
                self.send({"type": "rtc", "time": when.strftime("%Y-%m-%dT%H:%M:%S"), "ts": ts})

    def rgb_update(self, ts):
        v = [255 - x if self.rgb_ca else x for x in self.rgb_val]
        if v != self.rgb_last:
            self.rgb_last = v
            self.send({"type": "rgb", "r": v[0], "g": v[1], "b": v[2], "ts": ts})

    def motor_update(self, ts):
        for i, (a, b, en) in enumerate(self.motors):
            in1, in2 = self.mot_lv.get(a, 0), self.mot_lv.get(b, 0)
            duty = 255 if en is None else self.mot_duty.get(en, 0)
            d = 1 if in1 and not in2 else -1 if in2 and not in1 else 0
            st = (d, duty if d else 0, bool(in1 and in2))
            if self.mot_last.get(i) != st:
                self.mot_last[i] = st
                self.send({"type": "motor", "id": i, "dir": st[0], "duty": st[1], "brake": st[2], "ts": ts})

    def event(self, ts, typ, pin, val):
        wall = int((time.monotonic() - self.t0) * 1000)
        if not self.virtual and (self.fw_offset is None or wall - ts < self.fw_offset):
            self.fw_offset = wall - ts
        if typ == 5:                                   # F6: stepper (pos có dấu 32 bit)
            pos = val - (1 << 32) if val & 0x80000000 else val
            self.send({"type": "stepper", "id": pin, "pos": pos, "deg": round(pos * 360.0 / 4096, 1), "ts": ts})
            return
        if typ == 6:
            self.send({"type": "sr595", "id": pin, "q": val & 0xFF, "ts": ts})
            return
        if typ == 9:                                   # M2: khung WS2812 một LED (R << 16 | G << 8 | B)
            px = f"{val & 0xFFFFFF:06x}"
            if px != self.ws_last:
                self.ws_last = px
                self.send({"type": "ws2812", "pixels": px, "ts": ts})
            return
        if typ == 7:                                   # P2c: MCP23017 — mức chân | IODIR << 16
            for i, bit in self.mcp_leds:
                lv = int(not (val >> (16 + bit)) & 1 and (val >> bit) & 1)
                if self.ext_sent.get(("g", i), 0) != lv:
                    self.ext_sent[("g", i)] = lv
                    self.send({"type": "gpio", "pin": i, "val": lv,
                               "endpoint": f"MCP0:GP{'A' if bit < 8 else 'B'}{bit & 7}", "ts": ts})
            return
        if typ == 8:                                   # P2c: PCA9685 kênh pin — trạng thái, duty, µs
            st, duty, us = val >> 24, (val >> 16) & 0xFF, val & 0xFFFF
            ep = f"PCA0:{pin}"
            for i, ch in self.pca_leds:
                if ch != pin:
                    continue
                key = duty + 1 if st == 1 else 1000 if st == 2 else 0
                if self.ext_sent.get(("p", i), 0) != key:
                    self.ext_sent[("p", i)] = key
                    self.send({"type": "pwm", "pin": i, "duty": duty if st == 1 else 255 if st == 2 else 0,
                               "endpoint": ep, "ts": ts})
                    if st != 1:
                        self.send({"type": "gpio", "pin": i, "val": 1 if st == 2 else 0, "endpoint": ep, "ts": ts})
            for i, ch in self.pca_servos:
                u = us if st == 1 else 0
                if ch == pin and self.ext_sent.get(("s", i), 0) != u:
                    self.ext_sent[("s", i)] = u
                    self.send({"type": "servo", "id": i, "us": u, "endpoint": ep, "ts": ts})
            return
        if self.motors and any(pin in m for m in self.motors):
            if typ == 1:
                self.mot_lv[pin] = val & 1
                self.mot_duty[pin] = 255 if val & 1 else 0
            elif typ == 2:
                self.mot_duty[pin] = val & 0xFF
            self.motor_update(ts)
            return
        if typ == 1 and pin in self.rgb_pins:
            self.rgb_val[self.rgb_pins.index(pin)] = 255 if val & 1 else 0
            self.rgb_update(ts)
        elif typ == 2 and pin in self.rgb_pins:
            self.rgb_val[self.rgb_pins.index(pin)] = val & 0xFF
            self.rgb_update(ts)
        elif typ == 3 and pin in self.servo_pins:
            self.send({"type": "servo", "id": self.servo_pins.index(pin), "us": val, "ts": ts})
        elif typ == 4:
            self.send({"type": "seg7", "data": "%08x" % val, "on": pin & 1, "ts": ts})
        elif typ == 1 and pin in self.leds:
            self.send({"type": "gpio", "pin": self.leds.index(pin), "val": val & 1, "ts": ts})
        elif typ == 2:
            duty, freq = val & 0xFF, val >> 8
            if pin == self.buzzer:
                f = freq if duty else 0
                if f != self.tone_last:
                    self.tone_last = f
                    self.send({"type": "tone", "freq": f, "ts": ts})
            elif pin in self.leds:
                i = self.leds.index(pin)
                if self.pwm_last.get(i) != duty:
                    self.pwm_last[i] = duty
                    self.send({"type": "pwm", "pin": i, "duty": duty, "ts": ts})

    def stdin_reader(self):
        for line in sys.stdin:
            try:
                msg = json.loads(line)
            except ValueError:
                continue
            if isinstance(msg, dict):
                self.inq.put(msg)
        self.inq.put(None)

    # ---------- đồng hồ ảo ----------
    def resume(self):
        """Cho máy ảo chạy tới lần dừng kế tiếp của agent; trả lý do dừng, None nếu QEMU đã thoát."""
        try:
            stop = self.gdb.cont()
        except (EOFError, OSError):
            return None
        if stop[:1] in ("W", "X"):
            return None
        halt = struct.unpack(HALT_FMT, self.qt.read(self.mb + OFF_HALT, struct.calcsize(HALT_FMT)))
        reason, lo, hi, self.snap_head, self.snap_oled, self.snap_lcd, nlo, nhi, self.halt_seq = halt
        self.now_us = (hi << 32) | lo
        self.next_alarm = (nhi << 32) | nlo
        return reason

    def quiet_until(self):
        """Máy ảo đang dừng ở VT_UNTIL: tới mốc nào (µs esp_timer) thì chắc chắn firmware KHÔNG làm gì (không
        task nào thức, không timer nào nổ, không còn byte UART đang truyền) nếu không có input? None = không biết.
        Runner dùng để trả lời các bước `run` yên lặng mà không chạy máy ảo (mỗi lần dừng tốn ~10 ms thật vì
        gdbstub xóa bộ đệm mã dịch). Mốc tính lùi đi 1 tick cho an toàn."""
        if not self.rtos:
            return None
        q = self.qt
        ready, pending, yieldp, nxt, tick = self.rtos
        lists = q.read(ready, RTOS_PRIOS * 20)
        n = [struct.unpack_from("<I", lists, 20 * p)[0] for p in range(RTOS_PRIOS)]
        # đang dừng trong task esp_timer (vt_cb) -> chỉ được có đúng task đó; nhiều hơn = có việc đang chờ CPU
        busy = sum(n[1:])
        if busy != 1:
            return None
        pend = q.read(pending, 40)
        if struct.unpack_from("<I", pend, 0)[0] or struct.unpack_from("<I", pend, 20)[0] or any(q.read(yieldp, 8)):
            return None
        if (q.readl(self.uart0 + 0x1C) >> 16) & 0xFF or q.readl(self.uart0 + 0x0C) & UART_TX_INTS:
            return None
        unblock, count = q.readl(nxt), q.readl(tick)
        ticks = (unblock - count) & 0xFFFFFFFF
        ticks = 0 if ticks >= 0x80000000 else ticks
        h = None if unblock == PORT_MAX_DELAY else self.now_us + max(0, ticks - 1) * 1000
        if 0 < self.next_alarm < (1 << 62):
            h = self.next_alarm if h is None else min(h, self.next_alarm)
        return h if h is not None else 1 << 62

    def drain_uart(self, ts):
        """Máy ảo đang dừng: QEMU đã ghi mọi byte UART ra socket trước khi báo dừng -> đọc hết, không chờ."""
        self.ser.setblocking(False)
        data = b""
        try:
            while True:
                d = self.ser.recv(65536)
                if not d:
                    break
                data += d
        except (BlockingIOError, InterruptedError):
            pass
        finally:
            self.ser.setblocking(True)
        if data:
            self.send({"type": "uart_tx", "text": data.decode("utf-8", "replace"), "ts": ts})

    def collect(self):
        ts = max(0, (self.now_us - self.t0_us) // 1000)
        self.drain_uart(ts)
        self.poll(screen_ts=ts, snap=True)

    def uart_inject(self, text):
        """uart_rx lúc máy ảo dừng: chờ QEMU đưa byte vào RX FIFO (tối đa 128) rồi mới chạy tiếp, để byte
        tới firmware đúng tại thời điểm hiện tại chứ không tùy vào lúc main loop của QEMU đọc socket."""
        data = text.encode("utf-8")
        before = self.qt.readl(self.uart0 + 0x1C) & 0xFF
        self.ser.sendall(data)
        want = min(128, before + len(data))
        end = time.monotonic() + 1.0
        while (self.qt.readl(self.uart0 + 0x1C) & 0xFF) < want and time.monotonic() < end:
            time.sleep(0.001)

    def main_virtual(self):
        self.start()
        threading.Thread(target=self.stdin_reader, daemon=True).start()
        if self.resume() != VT_BOOT:
            raise RuntimeError("Firmware không dừng ở setup() (agent cũ?)")
        if not self.mb_open() or self.version < 3:
            raise RuntimeError("Mailbox agent cũ (cần v3): build lại firmware")
        self.qt.writel(self.mb + OFF_VT_MODE, 1)
        self.t0_us = self.us_ref = self.now_us
        self.push_inputs()
        self.send({"type": "ready", "ts": 0, "emulator": "qemu", "clock": "virtual"})
        self.drain_uart(0)                 # log ROM / bootloader
        limit = 0          # thời điểm (ms) đã báo cho bridge
        at = 0             # thời điểm (ms) máy ảo thật sự đang dừng ở đó (< limit khi đã bỏ qua bước yên lặng)
        quiet = None       # mốc yên lặng (µs) tính ở lần dừng VT_UNTIL gần nhất
        dirty = True       # có input chưa được firmware xử lý -> phải chạy máy ảo
        while True:
            msg = self.inq.get()
            if msg is None:
                return 0
            t = msg.get("type")
            if t == "sync":
                continue
            if t != "run":
                if at < limit:                     # input có hiệu lực ĐÚNG tại limit: đưa máy ảo tới đó trước
                    if not self.run_to(limit):
                        return self.exited()
                    at = limit
                if t == "uart_rx":
                    text = msg.get("text")
                    if isinstance(text, str) and text:
                        self.uart_inject(text)
                        dirty = True
                else:
                    self.apply(msg)
                    dirty = True
                continue
            until = msg.get("until")
            if not isinstance(until, (int, float)) or isinstance(until, bool) or until <= limit:
                continue
            limit = int(until)
            if not dirty and quiet is not None and self.t0_us + (limit + 1) * 1000 <= quiet:
                self.report_time(limit)                          # chắc chắn không có gì xảy ra tới limit
                continue
            if self.now_us >= self.t0_us + limit * 1000:
                # lần dừng trước đã trễ quá mốc này (agent hoãn khi core kia bận): sự kiện tới đây đã có sẵn
                at = max(at, limit)
                self.report_time(limit)
                continue
            if not self.run_to(limit):
                return self.exited()
            at, dirty = limit, False
            quiet = self.quiet_until()
            self.report_time(limit)

    def exited(self):
        """QEMU đã thoát (firmware reset/crash): gửi nốt sự kiện đang giữ rồi trả mã thoát."""
        self.reported = 1 << 62
        for obj in self.held:
            self.send(obj)
        self.held = []
        return self.proc.wait()

    def run_to(self, ms):
        """Chạy máy ảo tới thời điểm ms (dừng VT_UNTIL), gửi mọi output gặp trên đường. False = QEMU đã thoát."""
        u = self.t0_us + ms * 1000
        self.qt.writel(self.mb + OFF_UNTIL, u)
        self.qt.writel(self.mb + OFF_UNTIL + 4, u >> 32)
        while True:
            reason = self.resume()
            if reason is None:
                self.drain_uart(ms)
                return False
            self.collect()
            if reason == VT_UNTIL and self.now_us >= u:
                return True

    def main(self):
        if self.virtual:
            return self.main_virtual()
        self.start()
        threading.Thread(target=self.stdin_reader, daemon=True).start()
        self.send({"type": "ready", "ts": 0, "emulator": "qemu"})
        threading.Thread(target=self.uart_reader, daemon=True).start()
        while True:
            try:
                msg = self.inq.get(timeout=POLL_S)
            except queue.Empty:
                msg = False
            if msg is None:
                return 0
            if msg and msg.get("type") not in ("sync", "run"):
                self.apply(msg)
            if self.proc.poll() is not None:
                return self.proc.returncode
            self.poll()

    def close(self):
        if self.proc and self.proc.poll() is None:
            self.proc.kill()
            self.proc.wait()
        shutil.rmtree(self.work, ignore_errors=True)


def main():
    tools.no_timer_throttle()        # tiến trình cầu nối chạy nền: không để Windows 11 bóp CPU/timer
    ap = argparse.ArgumentParser()
    ap.add_argument("image")
    ap.add_argument("--elf", help="mặc định: firmware.elf cạnh image")
    ap.add_argument("--board", default="esp32_arduino")
    ap.add_argument("--wiring", help="đấu dây đã phân giải (api.build ghi ra wiring.json)")
    a = ap.parse_args()
    sys.stdout.reconfigure(encoding="utf-8")
    sys.stdin.reconfigure(encoding="utf-8")
    image = Path(a.image)
    elf = Path(a.elf) if a.elf else image.with_name("firmware.elf")
    r = Runner(a.board, image, elf, a.wiring, virtual=os.environ.get("VHAL_CLOCK") == "virtual")
    rc = 0
    try:
        rc = r.main() or 0
    except (BrokenPipeError, KeyboardInterrupt):
        pass
    except Exception as e:
        print(f"[vhal-qemu] {e}", file=sys.stderr, flush=True)
        rc = 2
    finally:
        r.close()
    return rc


if __name__ == "__main__":
    sys.exit(main())

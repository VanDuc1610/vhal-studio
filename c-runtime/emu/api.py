"""API giai đoạn D cho bridge: build firmware THẬT và lấy lệnh chạy emulator.

    import sys; sys.path.insert(0, "c-runtime/emu"); import api
    api.engines()                         -> {"nucleo_f446re": {...}, ...}   (cho /api/boards)
    log, cmd = api.build(board, src, out_dir)   # BuildError(log) nếu lỗi biên dịch
    subprocess.Popen(cmd, stdin=PIPE, stdout=PIPE, ...)   # giao thức JSON-lines y như firmware.exe

Runner STM32 dùng pool Renode nếu biến môi trường VHAL_RENODE_POOL được đặt (xem renode_pool.py).
"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import tools  # noqa: E402
import wiring  # noqa: E402
from build_stm32 import BuildError  # noqa: E402,F401  (bridge bắt lỗi này)

STM32 = ("nucleo_f446re", "nucleo_f411re", "nucleo_l476rg", "bluepill_f103", "nucleo_f401re", "stm32f407g_disc1",   # M1
         "nucleo_g071rb", "nucleo_g431rb", "nucleo_g474re",                                                     # M5
         "nucleo_h743zi2")                                                                                     # M6
ESP32 = ("esp32_arduino", "esp32_idf", "esp32s3_arduino", "esp32s3_idf", "esp32c3_arduino", "esp32c3_idf")   # M2

# Ngoại vi đi qua emulator, để UI làm mờ phần không có (PROJECT_SPEC 12.4)
FEATURES = {
    "renode": ["gpio", "pwm", "uart", "btn", "exti", "adc", "i2c", "oled", "temp", "seg7", "tone", "virtual_clock",
               "lcd", "servo", "rgb", "dht", "hcsr04",
               "hx711", "ds3231", "serial",           # E4.2: HX711/DS3231 (vhal_i2c.cs) + Serial theo wiring.serial
               "lcd2004", "ds1307",                   # F5 (20.3)
               "motor", "stepper", "sr595", "encoder", "keypad",    # F6 (21.3)
               "joystick",                                           # P1 (31.3)
               "bme280", "bh1750",                                   # P2a (32.3): vhal_i2c.cs
               "ads1115", "ina219",                                  # P2b (33.3): vhal_i2c.cs
               "mcp23017", "pca9685",                                # P2c (34.5): vhal_i2c.cs
               "ds18b20",                                            # P3 (35.4): VhalOneWire; chưa có ws2812
               "max7219", "mcp3008", "spi_log"],                     # P4.0 (42): VhalSPI (vhal_spi.cs), không H7
    # E1.3: I2C (OLED/LM75/LCD) + chân mô hình (TM1637, DHT, HC-SR04) trong agent; servo/RGB từ LEDC.
    # E3: virtual_clock = QEMU -icount + dừng qua gdbstub (qemu_runner.py), chấm bài được.
    "qemu": ["gpio", "pwm", "uart", "btn", "adc", "tone", "i2c", "oled", "temp", "seg7", "lcd", "servo", "rgb",
             "dht", "hcsr04", "virtual_clock",
             "ds3231", "lcd2004", "ds1307",            # F5 (20.3): mailbox v4, mô hình chung vhal_devices.c
             "motor", "stepper", "sr595", "encoder", "keypad",    # F6 (21.3): mailbox v5
             "joystick",                                           # P1 (31.3): ADC1 + mặt nạ mức
             "bme280", "bh1750",                                   # P2a (32.3): mailbox v6
             "ads1115", "ina219",                                  # P2b (33.3): mailbox v7
             "mcp23017", "pca9685",                                # P2c (34.5): mailbox v8
             "ds18b20", "ws2812",                                  # P3 (35.4): mailbox v9
             "max7219", "mcp3008", "spi_log"],                     # P4.0 (42): mailbox v10
}
SPI_FEATURES = ("max7219", "mcp3008", "spi_log")


def engines():
    st = tools.status()
    out = {}
    import build_stm32
    for b in STM32:   # mỗi dòng chip cần HAL/CMSIS của nó (E4.2: STM32L4 tải riêng)
        feats = FEATURES["renode"]
        if wiring.project.board_profile(b).get("family") == "stm32h7":   # P4.0: SPI v2 của H7 chưa có VhalSPI
            feats = [f for f in feats if f not in SPI_FEATURES]
        out[b] = {"emulator": "renode", "available": st["stm32"] and build_stm32.available(b), "features": feats}
    for b in ESP32:   # M2 (37.1): khả dụng + tính năng theo chip
        chip = wiring.project.board_profile(b).get("chip") or "esp32"
        feats = [f for f in FEATURES["qemu"] if f != "virtual_clock" or chip in VCLOCK_CHIPS]
        out[b] = {"emulator": "qemu", "available": st["esp32"] and _esp_chip_ok(chip), "features": feats}
    # M3 (38.1): AVR chỉ Mô phỏng nhanh; Firmware thật (simavr) là mốc M3b
    for b, prof in wiring.project.boards().items():
        if prof.get("family") == "avr":
            out[b] = {"emulator": None, "available": False, "features": [],
                      "reason": "AVR chỉ hỗ trợ Mô phỏng nhanh trong M3; Firmware thật thuộc M3b"}
        elif prof.get("family") == "rp2":      # M4 (39.1): Renode 1.17 chưa có RP2040/RP2350
            out[b] = {"emulator": None, "available": False, "features": [],
                      "reason": "Pico chỉ hỗ trợ Mô phỏng nhanh trong M4; Firmware thật thuộc M4b"}
        elif prof.get("family") == "stm32h7" and b in out and not out[b]["available"]:
            # M6 (41.9): Renode có STM32H743; firmware thật cần HAL/CMSIS H7 trong C:/vhal-tools/stm32
            out[b]["reason"] = ("Thiếu HAL STM32H7 (cmsis-device-h7, stm32h7xx-hal-driver) trong C:/vhal-tools/stm32"
                                " — tạm chỉ Mô phỏng nhanh.")
        elif prof.get("family") == "stm32h5":  # M6 (41.9): Renode 1.17 không có platform H5
            out[b] = {"emulator": None, "available": False, "features": [],
                      "reason": "Renode 1.17 chưa hỗ trợ STM32H5 — chỉ Mô phỏng nhanh ở M6."}
    return out


# M2: đồng hồ ảo (-icount + gdbstub) chỉ quảng bá cho chip đã kiểm bằng check_emu
VCLOCK_CHIPS = {"esp32", "esp32s3", "esp32c3"}   # M2: check_emu --only m2 12/12 ở đồng hồ ảo (01/12)


def _esp_chip_ok(chip):
    """Công cụ riêng chip: build mồi tạo được (libs + bộ biên dịch) và QEMU đúng kiến trúc."""
    if chip == "esp32":
        return True
    t = tools.TOOLS / "arduino-data" / "packages" / "esp32" / "tools"
    libs = (t / f"{chip}-libs").is_dir()
    cc = any(t.glob("esp-rv32/*/bin/riscv32-esp-elf-gcc.exe")) if chip == "esp32c3" else         any(t.glob("esp-x32/*/bin/xtensa-esp32s3-elf-gcc.exe"))
    qemu = tools.qemu_riscv32() if chip == "esp32c3" else tools.qemu_xtensa()
    return bool(libs and cc and qemu)


def build(board, src, out_dir):
    """Biên dịch thành firmware thật trong `out_dir` (đường dẫn ASCII nên tốt hơn).
    `src`: một file code (12.2) hoặc THƯ MỤC dự án (13.3: runtime tự lập kế hoạch + đấu dây).
    Trả về (log warning, lệnh chạy runner). Lỗi biên dịch/dự án -> BuildError(log)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    py = sys.executable
    src = Path(src)
    if board not in STM32 + ESP32:
        raise BuildError(f"Board {board} chưa có chế độ firmware thật")
    import wiring
    if src.is_dir():
        files = {p.relative_to(src).as_posix(): p.read_text(encoding="utf-8", errors="replace")
                 for p in src.rglob("*") if p.is_file() and not wiring.project.ignore_reason(p.relative_to(src).as_posix())}
    else:   # một file (12.2) = dự án một file: cùng luật (prototype .ino, thư viện Arduino, đấu dây mặc định)
        files = wiring.project.files_from_code(board, src.read_text(encoding="utf-8", errors="replace"))
    try:
        plan = wiring.project.plan(board, files, engine="emulator")
    except wiring.project.ProjectError as e:
        raise BuildError(str(e))
    proj = wiring.project.write_project(plan, out / "proj")
    wire_args = ["--wiring", wiring.save(plan["wiring"], out / "wiring.json")]
    if board in STM32:
        import build_stm32
        elf = out / "firmware.elf"
        log = build_stm32.build_project(board, proj, plan, elf)
        return log, [py, str(HERE / "renode_runner.py"), "--board", board, *wire_args, str(elf)]
    import build_esp32
    log, image = build_esp32.build_project(board, proj, plan, out)
    return log, [py, str(HERE / "qemu_runner.py"), "--board", board, *wire_args, str(image)]


def pool_cmd():
    """Lệnh khởi động pool Renode (bridge chạy một lần lúc start, đọc dòng 'VHAL_RENODE_POOL <port>')."""
    return [sys.executable, str(HERE / "renode_pool.py")]

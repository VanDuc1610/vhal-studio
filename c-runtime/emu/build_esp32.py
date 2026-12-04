"""Build sketch Arduino (.ino/.cpp) hoặc code ESP-IDF (app_main, .c) thành flash image ESP32 THẬT.

    python c-runtime/emu/build_esp32.py firmware.ino --board esp32_arduino -o outdir
    -> outdir/firmware.elf, outdir/firmware.merged.bin (4 MB, chạy được trong QEMU-Espressif)

arduino-cli chỉ chạy MỘT lần để "mồi" (dịch core + Wire/SPI, bootloader, bảng phân vùng, lấy lệnh
link). Các lần sau gọi thẳng xtensa-gcc: dịch file của sinh viên + agent rồi link (~15 s), vì bước
dò thư viện của arduino-cli trên Windows có lúc mất cả chục phút.

Code ESP-IDF chạy trên cùng core: app_main của sinh viên được đổi tên thành vhal_user_app_main
và gọi từ setup() (core Arduino 4.x được build trên ESP-IDF 5.x nên API IDF dùng được nguyên vẹn).
"""
import argparse
import hashlib
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402
import wiring  # noqa: E402
from build_stm32 import BuildError  # noqa: E402

FQBN = "esp32:esp32:esp32doit-devkit-v1"
# M2 (PROJECT_SPEC 37.3): build mồi / recipe theo chip (không dùng lẫn giữa chip)
CHIPS = {
    "esp32": {"fqbn": FQBN, "prime": "esp32-prime", "gxx": "xtensa-esp32-elf-g++", "npin": 40},
    "esp32s3": {"fqbn": "esp32:esp32:esp32s3:FlashMode=dio", "prime": "esp32s3-prime", "gxx": "xtensa-esp32s3-elf-g++", "npin": 49},
    "esp32c3": {"fqbn": "esp32:esp32:esp32c3:FlashMode=dio", "prime": "esp32c3-prime", "gxx": "riscv32-esp-elf-g++", "npin": 22},
}


def chip_of(board):
    return wiring.project.board_profile(board).get("chip") or "esp32"


def is_idf(board):
    return wiring.project.board_profile(board).get("framework") == "idf" or board == "esp32_idf"
AGENT = tools.CRUNTIME / "targets" / "esp32" / "vhal_esp32_agent.c"
WRAPS = ["gpio_set_level", "gpio_get_level", "gpio_set_intr_type", "gpio_config", "gpio_isr_handler_add",
         "gpio_isr_handler_remove", "ledc_timer_config", "ledc_channel_config", "ledc_set_duty",
         "ledc_update_duty", "ledc_set_freq", "ledc_stop", "adc_oneshot_read",
         "adc_oneshot_get_calibrated_result", "gpio_set_direction", "esp_timer_get_time", "pulseIn", "pulseInLong",
         "_Z5setupv",  # E3: setup() -> dừng ở thời điểm ảo 0 (đồng hồ ảo)
         # E1.3: I2C ở mọi tầng (Arduino esp32-hal-i2c, IDF legacy, IDF mới) -> mô hình trong agent
         "i2cInit", "i2cDeinit", "i2cIsInit", "i2cSetClock", "i2cGetClock", "i2cWrite", "i2cRead",
         "i2cWriteReadNonStop", "i2c_param_config", "i2c_driver_install", "i2c_driver_delete",
         "i2c_master_write_to_device", "i2c_master_read_from_device", "i2c_master_write_read_device",
         "i2c_cmd_link_create", "i2c_cmd_link_create_static", "i2c_cmd_link_delete", "i2c_cmd_link_delete_static",
         "i2c_master_start", "i2c_master_stop", "i2c_master_write_byte", "i2c_master_write",
         "i2c_master_read_byte", "i2c_master_read", "i2c_master_cmd_begin", "i2c_new_master_bus",
         "i2c_del_master_bus", "i2c_master_bus_add_device", "i2c_master_bus_rm_device", "i2c_master_transmit",
         "i2c_master_receive", "i2c_master_transmit_receive", "i2c_master_probe",
         "esp_rom_delay_us",  # P3 (35.4): giờ ảo trong giao dịch 1-Wire
         "adc_hal_self_calibration",
         # P4.0 (42.4): SPI Arduino (esp32-hal-spi) + IDF spi_master -> mô hình MAX7219 / MCP3008 trong agent
         "spiStartBus", "spiTransaction", "spiSimpleTransaction", "spiEndTransaction", "spiSetClockDiv",
         "spiSetDataMode", "spiSetBitOrder", "spiAttachSS", "spiTransferByte", "spiTransferByteNL", "spiTransferWord",
         "spiTransferShortNL", "spiTransferLong", "spiTransferLongNL", "spiWriteByte", "spiWriteByteNL", "spiWriteWord",
         "spiWriteShortNL", "spiWriteLong", "spiWriteLongNL", "spiTransferBytes", "spiTransferBytesNL", "spiWriteNL",
         "spiWritePixelsNL", "spiWrite", "spiTransfer",   # không spiTransferBits*: ld treo (xem agent)
         "spi_bus_initialize", "spi_bus_free", "spi_bus_add_device", "spi_bus_remove_device", "spi_device_transmit",
         "spi_device_polling_transmit", "spi_device_polling_start", "spi_device_polling_end", "spi_device_queue_trans",
         "spi_device_get_trans_result", "spi_device_acquire_bus", "spi_device_release_bus", "spi_device_get_actual_freq",
         "rgbLedWrite"]  # M2: LED RGB trên board (core dùng RMT, QEMU S3/C3 không có) -> mailbox ws2812  # M2 (37.3): QEMU S3/C3 không có SAR ADC -> hiệu chỉnh lúc khởi động treo
SHIMS = tools.CRUNTIME / "targets" / "esp32" / "shims"   # P3: Adafruit_NeoPixel.h (API VHAL) khi chưa có thư viện
DEVICES = tools.CRUNTIME / "src" / "vhal_devices.c"
DEVICES_H = tools.CRUNTIME / "include" / "vhal_devices.h"


def wiring_defines(w):
    """Đấu dây -> -D cho agent (chân GPIO / địa chỉ I2C; -1 = không nối)."""
    g = lambda name: wiring.gpio(name) if name else -1  # noqa: E731
    i2c = w.get("i2c") or {}
    arr = lambda xs: "{" + ",".join(str(x) for x in xs) + "}"  # noqa: E731
    pad = lambda els, n: [e or {} for e in (els or [])][:n] + [{}] * (n - len([e for e in (els or [])][:n]))  # noqa: E731
    mcu_servo = [g(p) for p in (w.get("servo") or []) if p and g(p) >= 0]
    sp = w.get("spi") or {}
    d = {
        "VHAL_W_I2C_SDA": g(i2c.get("sda")), "VHAL_W_I2C_SCL": g(i2c.get("scl")),
        "VHAL_W_OLED": i2c.get("oled") if i2c.get("oled") is not None else -1,
        "VHAL_W_LM75": i2c.get("lm75") if i2c.get("lm75") is not None else -1,
        "VHAL_W_LCD": next((i2c[k] for k in ("lcd1602", "lcd2004") if i2c.get(k) is not None), -1),
        "VHAL_W_LCD_ROWS": 4 if i2c.get("lcd2004") is not None and i2c.get("lcd1602") is None else 2,   # F5 (20.3)
        "VHAL_W_RTC": next((i2c[k] for k in ("ds3231", "ds1307") if i2c.get(k) is not None), -1),
        "VHAL_W_RTC_KIND": 1307 if i2c.get("ds1307") is not None and i2c.get("ds3231") is None else 3231,
        "VHAL_W_BME": i2c.get("bme280") if i2c.get("bme280") is not None else -1,       # P2a (32.3)
        "VHAL_W_BH": i2c.get("bh1750") if i2c.get("bh1750") is not None else -1,
        "VHAL_W_ADS": i2c.get("ads1115") if i2c.get("ads1115") is not None else -1,      # P2b (33.3)
        "VHAL_W_INA": i2c.get("ina219") if i2c.get("ina219") is not None else -1,
        "VHAL_W_MCP": i2c.get("mcp23017") if i2c.get("mcp23017") is not None else -1,    # P2c (34.5)
        "VHAL_W_MCP_INTA": g((i2c.get("mcp_int") or {}).get("inta")),
        "VHAL_W_MCP_INTB": g((i2c.get("mcp_int") or {}).get("intb")),
        "VHAL_W_PCA": i2c.get("pca9685") if i2c.get("pca9685") is not None else -1,
        "VHAL_MCP_DRV0": sum(1 << wiring.ext_bit(b["pin"]) for b in (w.get("buttons") or [])
                             if b and wiring.ext_bit(b["pin"]) is not None and b.get("active_low") is False),
        # F6 (21.3): mảng chân {..}, -1 = không nối (motor do runner ghép từ GPIO + PWM, không cần ở agent)
        "VHAL_W_STP": arr([g(e.get(r)) for e in pad(w.get("steppers"), 2) for r in ("in1", "in2", "in3", "in4")]),
        "VHAL_W_SR": arr([g(e.get(r)) for e in pad(w.get("sr595"), 2) for r in ("ds", "shcp", "stcp")]),
        "VHAL_W_ENC": arr([g(e.get(r)) for e in pad(w.get("encoders"), 2) for r in ("clk", "dt", "sw")]),
        "VHAL_W_KP": arr([g(x) for x in ((w.get("keypad") or {}).get("rows") or [None] * 4)]
                         + [g(x) for x in ((w.get("keypad") or {}).get("cols") or [None] * 4)]),
        "VHAL_W_TM_CLK": g((w.get("seg7") or {}).get("clk")), "VHAL_W_TM_DIO": g((w.get("seg7") or {}).get("dio")),
        "VHAL_W_DHT": g((w.get("dht") or {}).get("pin")),
        "VHAL_W_DHT_TYPE": 11 if (w.get("dht") or {}).get("type") == "DHT11" else 22,
        "VHAL_W_TRIG": g((w.get("hcsr04") or {}).get("trig")), "VHAL_W_ECHO": g((w.get("hcsr04") or {}).get("echo")),
        "VHAL_W_SERVO0": (mcu_servo + [-1, -1])[0],          # P2c: chỉ servo trên chân MCU (PCA do mô hình)
        "VHAL_W_SERVO1": (mcu_servo + [-1, -1])[1],
        "VHAL_W_OW": g((w.get("onewire") or {}).get("pin")),                              # P3 (35.4)
        "VHAL_W_OW_N": (w.get("onewire") or {}).get("sensors") or 0,
        "VHAL_W_OW_PU": 0 if (w.get("onewire") or {}).get("pullup") is False else 1,
        "VHAL_W_WS": g((w.get("ws2812") or {}).get("pin")),
        "VHAL_W_WS_N": (w.get("ws2812") or {}).get("count") or 0,
        # P4.0 (42.4): bus SPI (FSPI 1, HSPI 2, VSPI 3), CS + số module MAX7219, CS + Vref MCP3008
        "VHAL_W_SPI_BUS": {"FSPI": 1, "HSPI": 2, "VSPI": 3}.get(sp.get("bus"), -1),
        "VHAL_W_M72_CS": g((sp.get("max7219") or {}).get("cs")),
        "VHAL_W_M72_N": (sp.get("max7219") or {}).get("count") or 1,
        "VHAL_W_M38_CS": g((sp.get("mcp3008") or {}).get("cs")),
        "VHAL_W_M38_VREF": (sp.get("mcp3008") or {}).get("vref_mv") or 3300,
    }
    return [f"-D{k}={v}" if str(v).startswith("{") else f"-D{k}=({v})" for k, v in d.items()]   # mảng: không bọc ()
PRIME_SKETCH = """#include <Arduino.h>
#include <Wire.h>
#include <SPI.h>
void setup() { Wire.begin(); SPI.begin(); }
void loop() {}
"""
IDF_MAIN = """// Sinh tự động: chạy app_main() (ESP-IDF) của sinh viên trên core Arduino-ESP32.
#include <Arduino.h>
#include "esp_log.h"
extern "C" void vhal_user_app_main(void);
void setup() {
  esp_log_level_set("*", ESP_LOG_INFO);   // core Arduino mặc định tắt log; dự án IDF mặc định INFO
  vhal_user_app_main();
}
void loop() { vTaskDelete(NULL); }
"""


def _run(cmd, cwd=None):
    return tools.run_tool(cmd, cwd)


def _cli():
    cli = tools.arduino_cli()
    if not cli:
        raise BuildError("Không tìm thấy arduino-cli (C:\\vhal-tools\\arduino-cli)")
    return [cli, "--config-file", tools.arduino_cli_config()]


def prime_root(chip="esp32"):
    return tools.TOOLS / CHIPS[chip]["prime"]


def prime(adopt=None, chip="esp32"):
    """Build mồi một lần (arduino-cli) cho FQBN; trả về recipe (dict) với lệnh dịch/link đã tách.

    Thư mục mồi nằm cố định ở C:/vhal-tools/esp32-prime (không phải cache tạm). `adopt`: thư mục
    build mồi đã chạy thành công từ trước (có sketch/, build/, log.txt) -> chuyển vào chỗ cố định.
    """
    root = prime_root(chip)
    recipe_file = root / "recipe.json"
    if recipe_file.exists() and not adopt:
        recipe = json.loads(recipe_file.read_text(encoding="utf-8"))
        if recipe.get("fqbn", FQBN) != CHIPS[chip]["fqbn"]:
            raise BuildError(f"Build mồi {root} không phải của {chip} ({recipe.get('fqbn')}): xóa thư mục rồi build lại")
        return recipe
    if not adopt and (root / "log.txt").exists() and (root / "build" / "compile_commands.json").exists():
        text = (root / "log.txt").read_text(encoding="utf-8", errors="replace")   # M2: build mồi đã chạy sẵn tại chỗ
    elif adopt:
        adopt = Path(adopt)
        if root.exists():
            shutil.rmtree(root)
        shutil.move(str(adopt), str(root))
        text = (root / "log.txt").read_text(encoding="utf-8", errors="replace")
        old = str(adopt).replace("/", "\\")
        text = text.replace(old.replace("\\", "\\\\"), str(root).replace("\\", "\\\\"))
        text = text.replace(old, str(root))
        (root / "prime.log").write_text(text, encoding="utf-8")
        cc_path = root / "build" / "compile_commands.json"
        cc_text = cc_path.read_text(encoding="utf-8")
        cc_text = cc_text.replace(old.replace("\\", "\\\\"), str(root).replace("\\", "\\\\"))
        cc_text = cc_text.replace(old.replace("\\", "/"), str(root).replace("\\", "/"))
        cc_path.write_text(cc_text, encoding="utf-8")
    else:
        if root.exists():
            shutil.rmtree(root, ignore_errors=True)
        (root / "sketch").mkdir(parents=True)
        (root / "sketch" / "sketch.ino").write_text(PRIME_SKETCH, encoding="utf-8")
        log_path = root / "prime.log"
        with open(log_path, "w", encoding="utf-8", errors="replace") as log:
            # stdout ra FILE + stdin rỗng. Trên máy dev, chuỗi arduino-cli -> cmd -> esptool đôi khi
            # bị phần mềm bảo mật giữ rất lâu; bước này chỉ chạy một lần (xem setup trong STATUS).
            r = subprocess.run([str(c) for c in _cli()] + ["compile", "-v", "--fqbn", CHIPS[chip]["fqbn"], "--build-path",
                                                          str(root / "build"), str(root / "sketch")],
                               stdout=log, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, timeout=1800)
        text = log_path.read_text(encoding="utf-8", errors="replace")
        if r.returncode:
            raise BuildError("Build mồi ESP32 thất bại:\n" + text[-4000:])

    def line_with(*needles):
        for ln in text.splitlines():
            if all(n in ln for n in needles):
                return shlex.split(ln.replace("\\\\", "\\").replace("\\", "/"))
        raise BuildError(f"Không tìm thấy lệnh {needles} trong log build mồi")

    cc = json.loads((root / "build" / "compile_commands.json").read_text(encoding="utf-8"))
    cxx = next(e["arguments"] for e in cc if e["file"].endswith("sketch.ino.cpp"))
    c = next(e["arguments"] for e in cc if e["file"].endswith(".c"))
    recipe = {
        "build": str(root / "build").replace("\\", "/"),
        "cxx": [a.replace("\\", "/") for a in cxx],
        "c": [a.replace("\\", "/") for a in c],
        "link": line_with(CHIPS[chip]["gxx"], "sketch.ino.elf", "--start-group"),
        "elf2image": line_with("esptool", "elf2image", "sketch.ino.elf"),
        "merge": line_with("esptool", "merge-bin"),
        "fqbn": CHIPS[chip]["fqbn"],
        "chip": chip,
    }
    recipe_file.write_text(json.dumps(recipe, indent=1), encoding="utf-8")
    return recipe


def _compile_cmd(template, src, obj, extra=()):
    """Thay nguồn/đích trong lệnh dịch mẫu (lấy từ compile_commands.json)."""
    out, skip = [], False
    for a in template:
        if skip:
            skip = False
            continue
        if a == "-o":
            skip = True
            continue
        if a.endswith((".cpp", ".c", ".ino.cpp")) and not a.startswith("-"):
            continue
        if a in ("-MMD",):
            continue
        out.append(a)
    return out + list(extra) + [str(src).replace("\\", "/"), "-o", str(obj).replace("\\", "/")]


# Ghép .ino + prototype: dùng chung với Mô phỏng nhanh (c-runtime/project/project.py)
ino_to_cpp = wiring.project.ino_to_cpp


def board_buttons(board, w=None):
    """Chân nút theo đấu dây (để agent coi là input do host điều khiển) và mức nhả mặc định."""
    w = w or wiring.load(board)
    return [(wiring.gpio(b["pin"]), bool(b["active_low"])) for b in w["buttons"] if wiring.gpio(b["pin"]) >= 0]


IDF_FLAGS = ["-Dapp_main=vhal_user_app_main", "-DLOG_LOCAL_LEVEL=ESP_LOG_INFO"]


def build(src, board, out_dir):
    """Một file: trả về (log, đường dẫn merged.bin). Lỗi -> BuildError(log)."""
    src = Path(src)
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    recipe = prime(chip=chip_of(board))
    text = src.read_text(encoding="utf-8", errors="replace")
    units = []                      # (nguồn, đối tượng, mẫu lệnh, cờ thêm)
    if is_idf(board) or src.suffix == ".c":
        (out / "user.c").write_text(text, encoding="utf-8")
        units.append((out / "user.c", out / "user.c.o", recipe["c"], IDF_FLAGS))
    else:
        (out / "sketch.cpp").write_text(ino_to_cpp(text, "firmware.ino"), encoding="utf-8")
        units.append((out / "sketch.cpp", out / "sketch.cpp.o", recipe["cxx"], []))
    return _build_units(units, board, out, recipe, is_idf(board) or src.suffix == ".c", None)


def build_project(board, proj_dir, plan, out_dir):
    """Dự án nhiều file (PROJECT_SPEC 13.3): plan["units"] trong `proj_dir` (đã ghi, đường dẫn ASCII)."""
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    recipe = prime(chip=chip_of(board))
    proj = Path(proj_dir)
    incs = ["-I" + (proj / d).resolve().as_posix() for d in plan["include_dirs"]]
    # thư viện Arduino (13.7): chỉ cần thư mục thư viện (tuyệt đối), không cần thư mục dự án (tạm, đổi mỗi
    # lần build) -> object cache được giữa các lần build: Run sketch dùng thư viện ~45 s -> ~20 s
    lib_incs = ["-I" + Path(d).as_posix() for d in plan["include_dirs"] if Path(d).is_absolute()]
    lib_stamp = _lib_stamp([Path(d) for d in plan["include_dirs"] if Path(d).is_absolute()])
    idf = is_idf(board)
    units = []
    for i, u in enumerate(plan["units"]):
        src = (proj / u["path"]).resolve()
        if not str(src).isascii():
            raise BuildError(f"{u['path']}: tên file/thư mục có dấu, toolchain ESP32 không mở được. Hãy đổi sang tên không dấu.")
        tpl = recipe["cxx"] if u["lang"] == "cpp" else recipe["c"]
        if u.get("library"):
            extra = lib_incs + (IDF_FLAGS if idf else []) + ["-w"]
            key = hashlib.sha1(json.dumps([_compile_cmd(tpl, src, "x.o", extra), lib_stamp]).encode()).hexdigest()
            units.append((src, out / f"u{i}.o", tpl, extra, tools.cache_dir("esp32-lib") / f"{key[:20]}.o"))
        else:
            units.append((src, out / f"u{i}.o", tpl, incs + (IDF_FLAGS if idf else [])))
    return _build_units(units, board, out, recipe, idf, plan["wiring"])


def _lib_stamp(dirs):
    """Dấu vết nội dung các thư viện (đường dẫn + mtime + kích thước mọi file) cho khóa cache object."""
    h = hashlib.sha1()
    for d in sorted(set(dirs)):
        for f in sorted(d.rglob("*")) if d.is_dir() else []:
            if f.is_file():
                st = f.stat()
                h.update(f"{f}|{st.st_mtime_ns}|{st.st_size}\n".encode("utf-8", "replace"))
    return h.hexdigest()


def _build_units(units, board, out, recipe, idf, w):
    if idf:
        (out / "idf_main.cpp").write_text(IDF_MAIN, encoding="utf-8")
        units.append((out / "idf_main.cpp", out / "idf_main.cpp.o", recipe["cxx"], []))
    w = w or wiring.load(board)
    btns = board_buttons(board, w)
    mask = sum(1 << p for p, _ in btns)
    level = sum(1 << p for p, active_low in btns if active_low)      # nhả: active-low -> mức 1
    # cc1 không mở được path Unicode: chép agent + mô hình thiết bị sang thư mục build (ASCII)
    (out / "vhal_agent.c").write_bytes(AGENT.read_bytes())
    (out / "vhal_devices.c").write_bytes(DEVICES.read_bytes())
    (out / "vhal_devices.h").write_bytes(DEVICES_H.read_bytes())
    inc = "-I" + out.resolve().as_posix()
    # P3: shim thư viện (Adafruit_NeoPixel.h) chép sang thư mục ASCII; -I đặt SAU include của dự án / thư viện thật
    shim = out / "shims"
    shim.mkdir(exist_ok=True)
    for h in SHIMS.glob("*.h"):
        (shim / h.name).write_bytes(h.read_bytes())
    sinc = "-I" + shim.resolve().as_posix()
    units = [u if len(u) > 4 else (u[0], u[1], u[2], list(u[3]) + [sinc]) for u in units]
    units.append((out / "vhal_agent.c", out / "agent.o", recipe["c"],
                  [inc, "-w", f"-DVHAL_BTN_MASK={mask}ull", f"-DVHAL_BTN_LEVEL={level}ull",
                   f"-DVHAL_NPIN={CHIPS[chip_of(board)]['npin']}", *wiring_defines(w)]))
    units.append((out / "vhal_devices.c", out / "vhal_devices.o", recipe["c"], [inc, "-w"]))

    def comp(u):
        s, o, tpl, extra = u[:4]
        cached = u[4] if len(u) > 4 else None
        if cached is not None and cached.exists():
            return 0, ""
        rc, lg = _run(_compile_cmd(tpl, s, o, extra))
        if rc == 0 and cached is not None:
            tmp = cached.with_suffix(f".{os.getpid()}.tmp")
            shutil.copyfile(o, tmp)
            os.replace(tmp, cached)          # nhiều build song song: thay nguyên tử
        return rc, lg

    with ThreadPoolExecutor(max_workers=3) as ex:
        results = list(ex.map(comp, units))
    logs = "".join(lg for _, lg in results)
    if any(rc for rc, _ in results):
        raise BuildError(logs)

    link = []
    pb = recipe["build"]
    for a in recipe["link"]:
        if a.endswith("sketch.ino.cpp.o"):
            link += [str(u[4] if len(u) > 4 else u[1]).replace("\\", "/") for u in units]
            continue
        a = a.replace(f"{pb}/sketch.ino.map", str(out / "firmware.map").replace("\\", "/"))
        a = a.replace(f"{pb}/sketch.ino.elf", str(out / "firmware.elf").replace("\\", "/"))
        link.append(a)
    gi = link.index("-Wl,--start-group")
    link[gi:gi] = [f"-Wl,--wrap={w}" for w in WRAPS]
    rc, lg = _run(link)
    logs += lg
    if rc:
        raise BuildError(logs)

    def subst(cmd):
        return [a.replace(f"{pb}/sketch.ino.elf", str(out / "firmware.elf").replace("\\", "/"))
                 .replace(f"{pb}/sketch.ino.bin", str(out / "firmware.bin").replace("\\", "/"))
                 .replace(f"{pb}/sketch.ino.merged.bin", str(out / "firmware.merged.bin").replace("\\", "/"))
                for a in cmd]

    for step in ("elf2image", "merge"):
        rc, lg = _run(subst(recipe[step]))
        if rc:
            raise BuildError(logs + lg)
    return logs.strip(), out / "firmware.merged.bin"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--board", default="esp32_arduino")
    ap.add_argument("-o", "--out", default="build-esp32")
    ap.add_argument("--adopt-prime", help="nhận thư mục build mồi có sẵn rồi thoát")
    a = ap.parse_args()
    if a.adopt_prime:
        print(json.dumps(prime(a.adopt_prime), indent=1)[:2000])
        return 0
    try:
        log, img = build(Path(a.src).resolve(), a.board, Path(a.out).resolve())
    except BuildError as e:
        print(e.log, file=sys.stderr)
        return 1
    if log:
        print(log)
    print(img)
    return 0


if __name__ == "__main__":
    sys.exit(main())

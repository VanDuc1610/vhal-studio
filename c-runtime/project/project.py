"""Luật dự án nhiều file (PROJECT_SPEC mục 13): chọn file, nhận diện board, đấu dây.

    import sys; sys.path.insert(0, "c-runtime/project"); import project
    info = project.analyze(files)                        # files: {path: content} hoặc [{"path", "content"}]
    plan = project.plan(board, files, engine="native")   # lỗi -> project.ProjectError

Thuần Python, không phụ thuộc gì ngoài thư viện chuẩn. Bridge và runtime emulator đều gọi module
này, nên mọi luật chỉ nằm ở một chỗ.
"""
import json
import posixpath
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
CRUNTIME = HERE.parent
BOARDS_JSON = CRUNTIME / "boards" / "boards.json"

MAX_FILES = 300
MAX_TOTAL = 4 * 1024 * 1024
MAX_FILE = 1024 * 1024

IGNORE_DIRS = {".git", ".pio", ".vscode", ".settings", "build", "Debug", "Release", "Drivers",
               "Middlewares", "managed_components", "node_modules", "__pycache__"}
TEXT_EXT = {".c", ".h", ".cpp", ".hpp", ".hh", ".ino", ".ioc", ".ini", ".json", ".txt", ".md", ".csv", ".yaml", ".yml"}
HEADER_EXT = {".h", ".hpp", ".hh"}
# Thư mục con không biên dịch (ví dụ/kiểm thử của thư viện, test của PlatformIO)
NO_COMPILE_DIRS = {"examples", "example", "extras", "test", "tests", "docs"}
STM32_SKIP = re.compile(r"(^|/)(system_stm32(?:[fl]4|f1)xx\.c|syscalls\.c|sysmem\.c)$")

WIRING_KEYS = ("leds", "buttons", "adc", "buzzer", "seg7", "i2c", "dht", "servo", "hcsr04", "rgb", "hx711", "serial",
               "motors", "steppers", "sr595", "encoders", "keypad",     # F6 (21.2): 5 khóa trước
               "can",                                                    # G3 (25.2): transceiver CAN
               "joysticks",                                              # P1 (31.3): joystick KY-023
               "onewire", "ws2812",                                      # P3 (35.2): DS18B20 1-Wire, dải WS2812
               "spi")                                                    # P4.0 (42.3): bus SPI + MAX7219 / MCP3008
I2C_DEVICES = ("oled", "lm75", "lcd1602", "ds3231", "lcd2004", "ds1307",   # F5 (20.3): thêm lcd2004, ds1307
               "bme280", "bh1750",                                          # P2a (32.2)
               "ads1115", "ina219",                                         # P2b (33.2)
               "mcp23017", "pca9685")                                       # P2c (34.2): module mở rộng chân
I2C_ADDR_CHOICES = {"bme280": (0x76, 0x77), "bh1750": (0x23, 0x5C),         # P2a: chân SDO / ADDR
                    "ads1115": (0x48, 0x49, 0x4A, 0x4B), "ina219": (0x40, 0x41, 0x44, 0x45),   # P2b: ADDR / A0-A1
                    "mcp23017": tuple(range(0x20, 0x28)),                                     # P2c: A0-A2
                    "pca9685": tuple(a for a in range(0x40, 0x78) if a != 0x70)}              # P2c: A0-A5, trừ All Call
# P2c (34.2): chân mở rộng "MCP0:GPA3" / "PCA0:5" — module, khóa wiring được nối, mã chân cho VHAL_WIRING
EXT_DEV = {"MCP": "mcp23017", "PCA": "pca9685"}
EXT_NAME = {"MCP": "MCP23017", "PCA": "PCA9685"}
EXT_KEYS = {"MCP": ("leds", "buttons"), "PCA": ("leds", "servo")}
EXT_BASE = {"MCP": 1000, "PCA": 1100}
_EXT_RE = re.compile(r"(MCP|PCA)(\d+):(?:GP)?([AB]?)(\d{1,2})")
# Serial Monitor nối UART nào (15.3): tên -> số ô UART của shim (1 = USART1 ... 6 = USART6 / LPUART1)
STM32_FAMILIES = ("stm32f4", "stm32l4", "stm32f1", "stm32g0", "stm32g4", "stm32h7", "stm32h5")
SERIAL_UARTS = {"stm32f1": {"USART1": 1, "USART2": 2, "USART3": 3},
                "stm32f4": {"USART1": 1, "USART2": 2, "USART3": 3, "UART4": 4, "UART5": 5, "USART6": 6},
                "stm32l4": {"USART1": 1, "USART2": 2, "USART3": 3, "UART4": 4, "UART5": 5, "LPUART1": 6},
                # M5 (40.2): LPUART1 dùng ô 6 như L4 (shim: VHAL_UART_LP)
                "stm32g0": {"USART1": 1, "USART2": 2, "USART3": 3, "USART4": 4, "LPUART1": 6},
                "stm32g4": {"USART1": 1, "USART2": 2, "USART3": 3, "UART4": 4, "UART5": 5, "LPUART1": 6},
                # M6 (41.2): H743 Serial = USART3 (ô 3, ghi ser=3); LPUART1 ô 6 như L4/G4
                "stm32h7": {"USART1": 1, "USART2": 2, "USART3": 3, "UART4": 4, "UART5": 5, "LPUART1": 6},
                # M6 (41.10): H563 như H743 (Serial = USART3)
                "stm32h5": {"USART1": 1, "USART2": 2, "USART3": 3, "UART4": 4, "UART5": 5, "LPUART1": 6}}
_UART_INIT = re.compile(r"\bInstance\s*=\s*(USART[1-6]|UART[45]|LPUART1)\b")
LIMITS = {"leds": 8, "buttons": 8, "adc": 4, "servo": 18, "servo_mcu": 2, "hx711": 2,   # P2c: servo 2 MCU + 16 PCA
          "motors": 2, "steppers": 2, "sr595": 2, "encoders": 2, "can": 2,
          "joysticks": 2}     # P1 (31.2): trục joystick không chiếm slot adc / buttons
CAN_CHIPS = ("sn65hvd230", "tja1050")      # G3 (25.2): 3,3 V / 5 V   # = "max" của danh mục (16.2; F5 20.2: nút 8, ADC 4)


class ProjectError(ValueError):
    """Lỗi dự án / vhal.json / đấu dây. str(e) là thông điệp cho người dùng."""


# --------------------------------------------------------------------------- boards
_BOARDS = None


def boards():
    global _BOARDS
    if _BOARDS is None:
        data = json.loads(BOARDS_JSON.read_text(encoding="utf-8"))
        _BOARDS = {b["id"]: b for b in data["boards"]}
    return _BOARDS


def board_profile(board):
    b = boards().get(board)
    if b is None:
        raise ProjectError(f"Board không tồn tại: {board}")
    return b


# --------------------------------------------------------------------------- file
def _as_dict(files):
    if isinstance(files, dict):
        return dict(files)
    out = {}
    for f in files or []:
        if not isinstance(f, dict) or not isinstance(f.get("path"), str) or not isinstance(f.get("content"), str):
            raise ProjectError("Mỗi file phải có dạng {\"path\": chuỗi, \"content\": chuỗi}")
        if f["path"] in out:
            raise ProjectError(f"Trùng đường dẫn: {f['path']}")
        out[f["path"]] = f["content"]
    return out


def check_path(p):
    """Lỗi của đường dẫn (chuỗi) hoặc None."""
    if not p or len(p) > 260:
        return "đường dẫn rỗng hoặc quá dài"
    if any(ord(c) < 32 for c in p) or "\\" in p:
        return "đường dẫn có ký tự điều khiển hoặc dấu \\ (hãy dùng /)"
    if p.startswith("/") or re.match(r"^[A-Za-z]:", p):
        return "đường dẫn phải là tương đối"
    parts = p.split("/")
    if any(x in ("", ".", "..") for x in parts):
        return "đường dẫn không được chứa '..', '.' hoặc '//'"
    return None


def ignore_reason(p):
    """Lý do bỏ qua file theo danh sách 13.2, hoặc None."""
    parts = p.split("/")
    for d in parts[:-1]:
        if d in IGNORE_DIRS or d.startswith("cmake-build-"):
            return f"thư mục {d}/ không cần (HAL/CMSIS và file build do công cụ cung cấp)" if d in ("Drivers", "Middlewares") \
                else f"thư mục {d}/ bị bỏ qua"
    ext = posixpath.splitext(p)[1].lower()
    if ext not in TEXT_EXT:
        return f"loại file {ext or '(không đuôi)'} không dùng"
    if ext == ".json" and parts[-1] not in ("vhal.json", "scene.json", "system.json", "pinout.json"):
        return "chỉ đọc vhal.json, scene.json, system.json và pinout.json"
    if ext in (".yaml", ".yml") and parts[-1] not in ("sketch.yaml", "sketch.yml"):   # M3: sketch.yaml (arduino-cli)
        return "chỉ đọc sketch.yaml"
    return None


def _common_root(paths):
    """Thư mục gốc chung (khi người dùng kéo cả thư mục 'Blink/...'). '' nếu không có."""
    root = ""
    split = [p.split("/") for p in paths]
    while split and all(len(s) > 1 for s in split) and len({s[0] for s in split}) == 1:
        root = posixpath.join(root, split[0][0]) if root else split[0][0]
        split = [s[1:] for s in split]
    return root


def normalize(files):
    """-> (kept {rel_path: content} đã bỏ gốc chung, ignored [{path, reason}], root_name)."""
    raw = _as_dict(files)
    if not raw:
        raise ProjectError("Dự án không có file nào")
    errors = [f"{p}: {e}" for p in raw for e in [check_path(p)] if e]
    if errors:
        raise ProjectError("Đường dẫn không hợp lệ: " + "; ".join(errors[:5]))
    kept, ignored = {}, []
    for p, c in raw.items():
        r = ignore_reason(p)
        if r:
            ignored.append({"path": p, "reason": r})
        else:
            kept[p] = c
    if len(kept) > MAX_FILES:
        raise ProjectError(f"Dự án có {len(kept)} file (tối đa {MAX_FILES})")
    big = [p for p, c in kept.items() if len(c.encode("utf-8")) > MAX_FILE]
    if big:
        raise ProjectError(f"File quá lớn (> 1 MB): {big[0]}")
    total = sum(len(c.encode("utf-8")) for c in kept.values())
    if total > MAX_TOTAL:
        raise ProjectError(f"Dự án quá lớn: {total // 1024} KB (tối đa {MAX_TOTAL // 1024} KB)")
    if not kept:
        raise ProjectError("Không còn file nguồn nào sau khi bỏ qua thư mục/loại file không dùng")
    root = _common_root(list(kept))
    root_name = root.rsplit("/", 1)[-1] if root else ""
    if root:
        kept = {p[len(root) + 1:]: c for p, c in kept.items()}
    return kept, ignored, root_name


def _ext(p):
    return posixpath.splitext(p)[1].lower()


def _sources(kept):
    return [p for p in kept if _ext(p) in (".c", ".cpp", ".ino")]


# --------------------------------------------------------------------------- nhận diện
_PIO_BOARDS = {"nucleo_f446re": "nucleo_f446re", "nucleo_f411re": "nucleo_f411re", "nucleo_l476rg": "nucleo_l476rg",
               "bluepill_f103c8": "bluepill_f103", "bluepill_f103c6": "bluepill_f103",
               # M3 (38.3): Arduino AVR
               "uno": "uno_r3", "nanoatmega328": "nano_v3", "nanoatmega328new": "nano_v3",
               "megaatmega2560": "mega2560_r3",
               # M4 (39.3): Raspberry Pi Pico (PlatformIO: chỉ Arduino)
               "pico": "pico_arduino", "rpipico": "pico_arduino", "rpipico2": "pico2_arduino"}
# M3: FQBN (sketch.yaml / arduino-cli) -> board; khớp theo tiền tố, bỏ phần tùy chọn ":cpu=..."
_FQBN_BOARDS = {"arduino:avr:uno": "uno_r3", "arduino:avr:nano": "nano_v3", "arduino:avr:mega": "mega2560_r3",
                "esp32:esp32:esp32s3": "esp32s3_arduino", "esp32:esp32:esp32c3": "esp32c3_arduino",
                "esp32:esp32:esp32": "esp32_arduino",
                "rp2040:rp2040:rpipico2": "pico2_arduino", "rp2040:rp2040:rpipico": "pico_arduino",
                "arduino:mbed_rp2040:pico": "pico_arduino"}
AVR_FAMILY = "avr"          # dấu hiệu chỉ đủ họ (PORTB, avr/*, platform = atmelavr không board)
RP2_SDK, RP2_ARDUINO = "rp2:sdk", "rp2:arduino"   # M4: chỉ đủ họ Pico (+ framework), chưa rõ Pico hay Pico 2
_RP2_INO_SIGNS = re.compile(r"#\s*include\s*[<\"](?:pico/|hardware/)|\bARDUINO_ARCH_RP2040\b|\brp2040\s*\.|"
                            r"\bvoid\s+(?:setup1|loop1)\s*\(")
_RP2_C_SIGNS = re.compile(r"#\s*include\s*[<\"](?:pico/stdlib\.h|pico/stdio\.h|hardware/(?:gpio|pwm|adc|uart|i2c)\.h)")
_AVR_SIGNS = re.compile(r"#\s*include\s*<(?:avr|util)/|\b(?:PORT|DDR|PIN)[B-L]\b|\b(?:TCCR\d[A-C]?|TIMSK\d|OCR\d[A-C]?|"
                        r"ADMUX|UCSR\d[A-C]|SREG)\b|\bISR\s*\(")


def _fqbn_board(fqbn):
    f = str(fqbn or "").strip()
    for k, b in _FQBN_BOARDS.items():
        if f == k or f.startswith(k + ":"):
            return b
    return None


def _detect_sketch_yaml(kept):
    """M3: sketch.yaml (arduino-cli): default_fqbn, hoặc profiles có đúng một fqbn. -> (board|None|False, lý do).
    False = không có file; None = có file nhưng không chọn được (lý do ghi rõ)."""
    path = next((q for q in kept if q.split("/")[-1] in ("sketch.yaml", "sketch.yml")), None)
    if path is None:
        return False, ""
    text = kept[path]
    m = re.search(r"^\s*default_fqbn\s*:\s*['\"]?([\w:.=,-]+)", text, re.M)
    fq = [m.group(1)] if m else sorted(set(re.findall(r"^\s*fqbn\s*:\s*['\"]?([\w:.=,-]+)", text, re.M)))
    if not fq:
        return None, f"{path}: không có fqbn"
    if len(fq) > 1:
        return None, f"{path}: nhiều profile ({', '.join(fq)}) — hãy chọn board"
    b = _fqbn_board(fq[0])
    return (b, f"{path}: fqbn {fq[0]}") if b else (None, f"{path}: fqbn {fq[0]} chưa hỗ trợ")


def _cmake_text(text):
    """CMake: bỏ comment '#' tới cuối dòng (trừ '#' nằm trong chuỗi "...")."""
    out = []
    for line in text.splitlines():
        q, cut = False, len(line)
        for i, ch in enumerate(line):
            if ch == '"':
                q = not q
            elif ch == "#" and not q:
                cut = i
                break
        out.append(line[:cut])
    return "\n".join(out)


def _cmake_files(kept):
    return [(q, _cmake_text(c)) for q, c in kept.items() if q.split("/")[-1] == "CMakeLists.txt"]


def _detect_cmake_pico(kept):
    """M4 (39.3): CMakeLists.txt của Pico SDK -> (board | RP2_SDK | None | False, lý do). Chỉ đọc văn bản, không chạy CMake."""
    pico = [(q, t) for q, t in _cmake_files(kept)
            if re.search(r"\bpico_sdk_init\s*\(|\bpico_add_extra_outputs\s*\(|pico_sdk_import\.cmake", t)]
    if not pico:
        return False, ""
    for q, t in pico:
        m = re.search(r'\bset\s*\(\s*PICO_BOARD\s+"?([\w-]+)"?', t)
        if m:
            name = m.group(1).lower()
            if name in ("pico2", "pico2_w"):
                return "pico2_sdk", f"{q}: PICO_BOARD {m.group(1)}"
            if name in ("pico", "pico_w"):
                return "pico_sdk", f"{q}: PICO_BOARD {m.group(1)}"
            return None, f"{q}: PICO_BOARD {m.group(1)} chưa hỗ trợ (chỉ pico / pico2)"
        m = re.search(r'\bset\s*\(\s*PICO_PLATFORM\s+"?(rp2350[\w-]*|rp2040)"?', t, re.I)
        if m:
            b = "pico2_sdk" if m.group(1).lower().startswith("rp2350") else "pico_sdk"
            return b, f"{q}: PICO_PLATFORM {m.group(1)}"
    return RP2_SDK, f"{pico[0][0]}: dự án Pico SDK (pico_sdk_init)"


def cmake_stdio_usb(kept):
    """M4: pico_enable_stdio_usb(<t> 1) và không bật stdio UART -> console USB."""
    t = "\n".join(c for _, c in _cmake_files(kept))
    usb = re.search(r"\bpico_enable_stdio_usb\s*\(\s*\S+\s+1\s*\)", t)
    uart = re.search(r"\bpico_enable_stdio_uart\s*\(\s*\S+\s+1\s*\)", t)
    return bool(usb and not uart)


def _detect_ioc(kept):
    for p, c in kept.items():
        if _ext(p) != ".ioc":
            continue
        m = re.search(r"^Mcu\.(?:UserName|Name)=(\S+)", c, flags=re.M)
        if not m:
            continue
        mcu = m.group(1)
        if mcu.upper().startswith("STM32F446"):
            return "nucleo_f446re", f"Mcu {mcu} trong {p}"
        if mcu.upper().startswith("STM32F411"):
            return "nucleo_f411re", f"Mcu {mcu} trong {p}"
        if mcu.upper().startswith("STM32L476"):
            return "nucleo_l476rg", f"Mcu {mcu} trong {p}"
        if mcu.upper().startswith("STM32F103"):
            return "bluepill_f103", f"Mcu {mcu} trong {p}"
        for pre, bid in (("STM32G071", "nucleo_g071rb"), ("STM32G431", "nucleo_g431rb"),
                         ("STM32G474", "nucleo_g474re"), ("STM32H743", "nucleo_h743zi2"),
                         ("STM32H563", "nucleo_h563zi")):   # M5 (40.3), M6
            if mcu.upper().startswith(pre):
                return bid, f"Mcu {mcu} trong {p}"
        return None, (f"{p}: MCU {mcu} chưa hỗ trợ (chỉ STM32F446 / STM32F411 / STM32L476 / STM32F103 / "
                      "STM32G071 / STM32G431 / STM32G474 / STM32H743 / STM32H563)")
    return False, ""


def _detect_pio(kept):
    ini = kept.get("platformio.ini")
    if ini is None:
        return False, ""
    board = framework = None
    for line in ini.splitlines():
        line = line.split(";", 1)[0].strip()
        m = re.match(r"(board|framework)\s*=\s*(\S+)", line)
        if m and m.group(1) == "board" and board is None:
            board = m.group(2)
        elif m and m.group(1) == "framework" and framework is None:
            framework = m.group(2)
    if board in _PIO_BOARDS:
        return _PIO_BOARDS[board], f"platformio.ini: board = {board}"
    if board and board.startswith(("esp32", "nodemcu-32", "lolin32", "wemos_d1_mini32", "esp-wrover")):
        b = "esp32_idf" if framework == "espidf" else "esp32_arduino"
        return b, f"platformio.ini: board = {board}, framework = {framework or 'arduino'}"
    if board:
        return None, f"platformio.ini: board = {board} chưa hỗ trợ"
    if re.search(r"^\s*platform\s*=\s*atmelavr\b", ini, re.M):
        return AVR_FAMILY, "platformio.ini: platform = atmelavr (không có board)"
    return None, "platformio.ini không có board"


def _content_guess(texts):
    joined = "\n".join(texts)
    if "stm32l4xx" in joined:
        return "nucleo_l476rg", "code dùng HAL STM32L4 (stm32l4xx_hal.h)"
    if "stm32g0xx" in joined:                                         # M5 (40.3)
        return "nucleo_g071rb", "code dùng HAL STM32G0 (stm32g0xx_hal.h)"
    if "stm32g4xx" in joined:
        if re.search(r"G474|FDCAN[23]\b", joined):
            return "nucleo_g474re", "code dùng HAL STM32G4 (stm32g4xx_hal.h, có nhắc G474/FDCAN2-3)"
        return "nucleo_g431rb", "code dùng HAL STM32G4 (stm32g4xx_hal.h); G431 hay G474 không phân biệt được"
    if "stm32h7xx" in joined:                                         # M6 (41.9): họ H7 chỉ có một board
        return "nucleo_h743zi2", "code dùng HAL STM32H7 (stm32h7xx_hal.h): suy theo họ — chip H7 khác H743 chưa hỗ trợ"
    if "stm32h5xx" in joined:                                         # M6 (41.10): họ H5 chỉ có một board
        return "nucleo_h563zi", "code dùng HAL STM32H5 (stm32h5xx_hal.h): suy theo họ — chip H5 khác H563 chưa hỗ trợ"
    if "stm32f1xx" in joined or re.search(r"\bRCC_PLL_MUL\d+\b", joined):
        return "bluepill_f103", "code dùng HAL STM32F1 (stm32f1xx_hal.h / RCC_PLL_MULx)"
    if re.search(r"\bHAL_Init\s*\(", joined) or "stm32f4xx" in joined:
        # chỉ nhắc F411 (không nhắc F446) mới là F411; ví dụ dùng chung ghi "F446RE / F411RE" -> F446
        if re.search(r"STM32F411|F411", joined) and not re.search(r"F446", joined):
            return "nucleo_f411re", "code gọi HAL_Init (có nhắc F411)"
        return "nucleo_f446re", "code gọi HAL_Init (STM32)"
    if re.search(r"\bvoid\s+app_main\s*\(", joined):
        return "esp32_idf", "code có app_main()"
    if _RP2_C_SIGNS.search(joined):
        return RP2_SDK, "code dùng Pico SDK (pico/stdlib.h, hardware/...)"
    if re.search(r"\bvoid\s+setup\s*\(", joined) and re.search(r"\bvoid\s+loop\s*\(", joined):
        return "esp32_arduino", "code có setup() + loop()"
    if "vhal.h" in joined:
        return "generic", "code dùng vhal.h"
    return None, "không đoán được board từ nội dung"


def detect(kept):
    """-> (kind, board|None, reason)."""
    b, why = _detect_ioc(kept)
    if b is not False:
        return "cubemx", b, why
    b, why = _detect_pio(kept)
    if b is not False:
        return "platformio", b, why
    b, why = _detect_sketch_yaml(kept)
    if b is not False:
        return "arduino", b, why
    b, why = _detect_cmake_pico(kept)
    if b is not False:
        return ("single" if len(_sources(kept)) <= 1 else "files"), b, why
    if any(_ext(p) == ".ino" for p in kept):
        if any(_RP2_INO_SIGNS.search(c) for q, c in kept.items() if _ext(q) in (".ino", ".c", ".cpp", ".h")):
            return "arduino", RP2_ARDUINO, "code .ino dùng API Raspberry Pi Pico (pico/..., rp2040., setup1)"
        if any(_AVR_SIGNS.search(c) for q, c in kept.items() if _ext(q) in (".ino", ".c", ".cpp", ".h")):
            return "arduino", AVR_FAMILY, "code .ino dùng thanh ghi/thư viện AVR (PORTx, avr/...)"
        return "arduino", "esp32_arduino", "có file .ino"
    if "sdkconfig" in kept or any(p.startswith("main/") and re.search(r"\bapp_main\s*\(", c)
                                 for p, c in kept.items() if _ext(p) in (".c", ".cpp")):
        return "idf", "esp32_idf", "dự án ESP-IDF (main/ có app_main)"
    srcs = _sources(kept)
    b, why = _content_guess([kept[p] for p in srcs])
    return ("single" if len(srcs) <= 1 else "files"), b, why


# --------------------------------------------------------------------------- vhal.json
def parse_config(text):
    try:
        cfg = json.loads(text)
    except ValueError as e:
        raise ProjectError(f"vhal.json không phải JSON hợp lệ: {e}")
    if not isinstance(cfg, dict):
        raise ProjectError("vhal.json phải là một object {...}")
    extra = set(cfg) - {"board", "wiring", "power", "wifi", "$schema", "comment"}
    if extra:
        raise ProjectError(f"vhal.json có khóa lạ: {', '.join(sorted(extra))} (chỉ có board, wiring, power, wifi)")
    if "power" in cfg:                       # H1 (26.2): nguồn vào của board
        _check_power_cfg(cfg["power"])
    if "board" in cfg and cfg["board"] not in boards():
        raise ProjectError(f"vhal.json: board '{cfg['board']}' không tồn tại "
                           f"(có: {', '.join(boards())})")
    w = cfg.get("wiring")
    if w is not None and w != "default" and not isinstance(w, dict):
        raise ProjectError('vhal.json: "wiring" phải là object hoặc "default"')
    return cfg


# --------------------------------------------------------------------------- đấu dây
def _pin_table(profile):
    return {p["name"]: p for p in profile.get("pins", [])}


def _avr_a0(profile):
    """M3: số chân Arduino của A0 (Uno/Nano 14, Mega 54)."""
    return sum(1 for p in profile.get("pins", []) if p["name"].startswith("D"))


def _rp2_name(v):
    """M4 (39.2): 25 / "25" / "GP25" / "GPIO25" -> "GP25"; None nếu không phải dạng chân Pico."""
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        return None
    m = re.fullmatch(r"(?:GPIO|GP)?\s*(\d{1,2})", str(v).strip(), flags=re.I)
    return f"GP{int(m.group(1))}" if m else None


def _avr_name(profile, v):
    """M3 (38.2): 'D13' / 13 / '13' / 'A0' / 'D14' (alias A0 trên Uno/Nano) -> tên chuẩn 'D13' / 'A0'."""
    if isinstance(v, bool) or not isinstance(v, (int, str)):
        return None
    t = str(v).strip().upper()
    m = re.fullmatch(r"A(\d{1,2})", t)
    if m:
        return f"A{int(m.group(1))}"
    m = re.fullmatch(r"D?(\d{1,2})", t)
    if not m:
        return None
    n, a0 = int(m.group(1)), _avr_a0(profile)
    return f"A{n - a0}" if n >= a0 else f"D{n}"


def _norm_pin(profile, v, what):
    family = profile["family"]
    if family == "avr":
        name = _avr_name(profile, v)
    elif family == "rp2":
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            raise ProjectError(f"{what}: chân phải là số hoặc chuỗi 'GPx'")
        name = _rp2_name(v)
    elif family == "esp32":
        if isinstance(v, bool) or not isinstance(v, (int, str)):
            raise ProjectError(f"{what}: chân phải là số hoặc chuỗi 'GPIOx'")
        m = re.fullmatch(r"(?:GPIO|IO)?\s*(\d{1,2})", str(v).strip(), flags=re.I)
        name = f"GPIO{int(m.group(1))}" if m else None
    else:
        if not isinstance(v, str):
            raise ProjectError(f"{what}: chân phải là chuỗi như 'PA5'")
        m = re.fullmatch(r"P([A-H])(\d{1,2})", v.strip().upper())
        name = f"P{m.group(1)}{int(m.group(2))}" if m else None
    pins = _pin_table(profile)
    if not name or name not in pins:
        hint = {"esp32": "GPIO0…GPIO39", "avr": "D0…D13, A0…A5", "rp2": "GP0…GP22, GP25, GP26…GP28"}.get(family, "PA0…PD2")
        raise ProjectError(f"{what}: chân '{v}' không dùng được trên {profile['name']} ({hint}, xem bảng chân)")
    return name


def _is_ext(v):
    return isinstance(v, str) and re.match(r"\s*(MCP|PCA)", v, flags=re.I) is not None


def _norm_ext(v, what):
    """P2c (34.2): "mcp0:gpa03" -> "MCP0:GPA3", "PCA0:05" -> "PCA0:5"."""
    m = _EXT_RE.fullmatch(re.sub(r"\s+", "", v).upper())
    if not m:
        raise ProjectError(f"{what}: chân mở rộng '{v}' không hợp lệ (VD \"MCP0:GPA3\", \"PCA0:5\")")
    kind, idx, port, num = m.group(1), int(m.group(2)), m.group(3), int(m.group(4))
    if idx != 0:
        raise ProjectError(f"{what}: mỗi board chỉ có 1 {EXT_NAME[kind]}, dùng {kind}0 (nhận '{v}')")
    if kind == "MCP":
        if not port or num > 7:
            raise ProjectError(f"{what}: chân MCP23017 là GPA0…GPA7 hoặc GPB0…GPB7 (nhận '{v}')")
        return f"MCP0:GP{port}{num}"
    if port or num > 15:
        raise ProjectError(f"{what}: kênh PCA9685 là 0…15 (nhận '{v}')")
    return f"PCA0:{num}"


def _ext_code(name):
    """Mã chân mở rộng trong VHAL_WIRING: MCP 1000 + bit (GPB = 8..15), PCA 1100 + kênh."""
    kind, rest = name.split(":")
    if kind.startswith("MCP"):
        return EXT_BASE["MCP"] + (8 if rest[2] == "B" else 0) + int(rest[3:])
    return EXT_BASE["PCA"] + int(rest)


def _addr(v, what):
    if v is False or v is None:
        return None
    if isinstance(v, bool):
        raise ProjectError(f"{what}: địa chỉ phải là số (VD 39 hoặc \"0x27\") hoặc false")
    try:
        a = int(v, 0) if isinstance(v, str) else int(v)
    except (TypeError, ValueError):
        raise ProjectError(f"{what}: địa chỉ '{v}' không hợp lệ")
    if not 0x03 <= a <= 0x77:
        raise ProjectError(f"{what}: địa chỉ 7 bit phải trong 0x03..0x77 (nhận {v})")
    return a


def _obj(v, keys, what):
    if not isinstance(v, dict):
        raise ProjectError(f"{what}: phải là object có {', '.join(keys)} hoặc false")
    extra = set(v) - set(keys)
    if extra:
        raise ProjectError(f"{what}: khóa lạ {', '.join(sorted(extra))}")
    return v


class _Check:
    """Gom lỗi/cảnh báo đấu dây có cấu trúc (16.3) thay vì dừng ở lỗi đầu, kèm danh sách dây."""

    def __init__(self):
        self.issues, self.connections = [], []

    def add(self, level, message, slot=None, role=None, pin=None, field=None, code=None):
        it = {"level": level, "slot": slot, "role": role, "pin": pin, "message": message}
        if field is not None:
            it["field"] = field
        if code is not None:            # P4.0 (42.3): mã lỗi tùy chọn (spi_pin_role, spi_bus_mismatch, spi_cs_shared)
            it["code"] = code
        self.issues.append(it)

    def error(self, message, **kw):
        self.add("error", message, **kw)

    def errors(self):
        return [i["message"] for i in self.issues if i["level"] == "error"]

    def warnings(self):
        out = []
        for i in self.issues:
            if i["level"] == "warning" and i["message"] not in out:
                out.append(i["message"])
        return out


def _pin_str(v):
    return None if v is None or isinstance(v, bool) or not isinstance(v, (str, int)) else str(v)


def _resolve(profile, cfg_wiring, chk):
    """Phân giải đấu dây, ghi mọi lỗi vào chk (thứ tự lỗi giữ như bản dừng-ở-lỗi-đầu cũ).
    -> wiring đã phân giải (phần tử hỏng là None), hoặc None với board generic."""
    defaults = profile.get("wiring")
    if defaults is None:            # generic: linh kiện cố định, không đấu dây
        if isinstance(cfg_wiring, dict):
            chk.add("warning", "Board generic không đấu dây được: bỏ qua \"wiring\" trong vhal.json")
        return None
    user = cfg_wiring if isinstance(cfg_wiring, dict) else {}
    for k in sorted(set(user) - set(WIRING_KEYS)):
        near = [x for x in WIRING_KEYS if x.startswith(k[:3])]
        chk.error(f"vhal.json wiring: khóa lạ '{k}'" + (f" (ý bạn là '{near[0]}'?)" if near else "")
                  + f". Khóa hợp lệ: {', '.join(WIRING_KEYS)}")
    src = {k: user.get(k, defaults.get(k, False)) for k in WIRING_KEYS}
    pins, used = _pin_table(profile), {}
    esp = profile["family"] == "esp32"
    rp2 = profile["family"] == "rp2"            # M4: I2C chọn SDA/SCL tự do như ESP32, bus suy từ cặp chân

    def each(slots, fn):
        for s in slots or [None]:
            fn(s)

    ext_uses = []                   # P2c: (pin, owner, slots, role) — kiểm module sau khi đọc i2c

    def norm(v, what, slots, role):
        try:
            if _is_ext(v):
                return _norm_ext(v, what)
            return _norm_pin(profile, v, what)
        except ProjectError as e:
            each(slots, lambda s: chk.error(str(e), slot=s, role=role, pin=_pin_str(v)))
            return None

    def obj(v, keys, what, slot):
        try:
            return _obj(v, keys, what)
        except ProjectError as e:
            chk.error(str(e), slot=slot)
            return None

    def take(pin, owner, need, slots, role):
        if pin is None:
            return None
        if ":" in pin:              # P2c: chân mở rộng — trùng chân kiểm như chân MCU, module kiểm sau
            if pin in used:
                msg = f"Chân {pin} đang dùng cho cả {used[pin][0]} và {owner}"
                each(slots, lambda s: chk.error(msg, slot=s, role=role, pin=pin))
                each(used[pin][1], lambda s: chk.error(msg, slot=s, role=used[pin][2], pin=pin))
            else:
                used[pin] = (owner, slots, role)
            ext_uses.append((pin, owner, slots, role))
            for s in slots:
                chk.connections.append({"slot": s, "role": role, "pin": pin})
            return pin
        caps = pins[pin]["caps"]

        def err(msg):
            each(slots, lambda s: chk.error(msg, slot=s, role=role, pin=pin))
        if need == "out" and "input_only" in caps:
            err(f"{owner}: {pin} chỉ là chân vào (input-only), không xuất tín hiệu được")
        if need == "adc" and "adc" not in caps:
            ok = [n for n, p in pins.items() if "adc" in p["caps"]]
            err(f"{owner}: {pin} không có ADC (dùng: {', '.join(ok)})")
        if profile["family"] == "avr" and need != "adc" and "gpio" not in caps:     # M3: Nano A6/A7
            err(f"{owner}: {pin} chỉ đọc analog (A6/A7 của Nano không có chức năng số)")
        # M3: AVR tone()/Servo tạo xung bằng ngắt timer trên mọi chân -> không cảnh báo
        if need == "pwm" and "pwm" not in caps and profile["family"] != "avr":
            each(slots, lambda s: chk.add("warning", f"{owner}: {pin} không có kênh timer PWM; chỉ chạy nếu code tự tạo "
                                          "xung bằng phần mềm", slot=s, role=role, pin=pin))
        if pin in used:
            o_owner, o_slots, o_role = used[pin]
            msg = f"Chân {pin} đang dùng cho cả {o_owner} và {owner}"
            err(msg)
            each(o_slots, lambda s: chk.error(msg, slot=s, role=o_role, pin=pin))
        else:
            used[pin] = (owner, slots, role)
        for s in slots:
            chk.connections.append({"slot": s, "role": role, "pin": pin})
        return pin

    def lst(key, what, need):
        v = src[key]
        if v is False or v is None:
            return []
        if not isinstance(v, list):
            chk.error(f"wiring.{key}: phải là mảng chân")
            return []
        if len(v) > LIMITS[key]:
            chk.error(f"wiring.{key}: tối đa {LIMITS[key]} (nhận {len(v)})")
            v = v[:LIMITS[key]]
        out = []
        for i, x in enumerate(v):
            slot = [f"{key}.{i}"]
            out.append(take(norm(x, f"{what}{i}", slot, "pin"), f"{what}{i}", need, slot, "pin"))
        return out

    r = {}
    r["leds"] = lst("leds", "LED", "out")
    btns = src["buttons"] if src["buttons"] not in (False, None) else []
    if not isinstance(btns, list) or len(btns) > LIMITS["buttons"]:
        chk.error(f"wiring.buttons: phải là mảng tối đa {LIMITS['buttons']} nút")
        btns = btns[:LIMITS["buttons"]] if isinstance(btns, list) else []
    r["buttons"] = []
    for i, b in enumerate(btns):
        slot = f"buttons.{i}"
        b = {"pin": b} if not isinstance(b, dict) else obj(b, ("pin", "active_low"), f"Nút {i}", slot)
        if b is None:
            r["buttons"].append(None)
            continue
        p = norm(b.get("pin"), f"Nút {i}", [slot], "pin")
        al = b.get("active_low")
        if al is not None and not isinstance(al, bool):
            chk.error(f"Nút {i}: active_low phải là true/false", slot=slot, field="active_low")
        take(p, f"nút {i}", None, [slot], "pin")
        r["buttons"].append({"pin": p, "active_low": al})
    r["adc"] = lst("adc", "ADC", "adc")
    r["servo"] = lst("servo", "servo ", "pwm")

    v = src["buzzer"]
    r["buzzer"] = None
    if v not in (False, None):
        r["buzzer"] = take(norm(v, "buzzer", ["buzzer"], "pin"), "buzzer", "pwm", ["buzzer"], "pin")

    v = src["seg7"]
    r["seg7"] = None
    if v not in (False, None):
        v = obj(v, ("clk", "dio"), "seg7", "seg7")
        if v is not None:
            clk = norm(v.get("clk"), "seg7.clk", ["seg7"], "clk")
            dio = norm(v.get("dio"), "seg7.dio", ["seg7"], "dio")
            take(clk, "TM1637 CLK", "out", ["seg7"], "clk")
            take(dio, "TM1637 DIO", "out", ["seg7"], "dio")
            r["seg7"] = {"clk": clk, "dio": dio}

    v = src["i2c"]
    r["i2c"] = None
    if v not in (False, None):
        v = obj(v, (("sda", "scl") if esp or rp2 else ("bus",)) + I2C_DEVICES, "i2c", None)
        if v is not None:
            devs, bad_addr = {}, []
            mcp_int = {"inta": None, "intb": None}
            mv = v.get("mcp23017", False)
            if isinstance(mv, dict):                 # P2c (34.2): MCP23017 có nối INTA/INTB
                mo = obj(mv, ("addr", "inta", "intb"), "i2c.mcp23017", "i2c.mcp23017")
                v = dict(v, mcp23017=(mo or {}).get("addr"))
                for role in ("inta", "intb"):
                    if (mo or {}).get(role) not in (None, False):
                        p_ = norm(mo[role], f"MCP23017 {role.upper()}", ["i2c.mcp23017"], role)
                        if p_ is not None and ":" in p_:
                            chk.error(f"MCP23017 {role.upper()} phải nối chân MCU", slot="i2c.mcp23017", role=role)
                            p_ = None
                        mcp_int[role] = take(p_, f"MCP23017 {role.upper()}", None, ["i2c.mcp23017"], role)
            for k in I2C_DEVICES:
                try:
                    devs[k] = _addr(v.get(k, False), f"i2c.{k}")
                except ProjectError as e:
                    devs[k] = None
                    bad_addr.append((k, str(e)))
            slots = [f"i2c.{k}" for k, a in devs.items() if a is not None]
            if esp:
                sda = norm(v.get("sda"), "i2c.sda", slots, "sda")
                scl = norm(v.get("scl"), "i2c.scl", slots, "scl")
                bus = "I2C0"
            elif rp2:
                sda = norm(v.get("sda"), "i2c.sda", slots, "sda")
                scl = norm(v.get("scl"), "i2c.scl", slots, "scl")
                bus = next((n for n, b in (profile.get("i2cs") or {}).items()
                            if sda in b["sda"] and scl in b["scl"]), None)
                if bus is None and sda is not None and scl is not None:
                    each(slots, lambda s: chk.error(
                        f"i2c: {sda} (SDA) và {scl} (SCL) không cùng một bus I2C của RP2 "
                        "(I2C0: SDA GP0/4/8/12/16/20, SCL GP1/5/9/13/17/21; I2C1: SDA GP2/6/10/14/18/26, SCL GP3/7/11/15/19/27)",
                        slot=s))
                bus = bus or "I2C0"
            else:
                buses = profile.get("i2c_buses", {})
                bus = v.get("bus", "I2C1")
                if bus in buses:
                    scl, sda = buses[bus]
                else:
                    each(slots, lambda s: chk.error(f"i2c.bus '{bus}' không có (chọn: {', '.join(buses)})", slot=s))
                    scl = sda = None
            take(scl, f"{bus} SCL", "out", slots, "scl")
            take(sda, f"{bus} SDA", "out", slots, "sda")
            for k, msg in bad_addr:
                chk.error(msg, slot=f"i2c.{k}", field="address")
            seen = {}
            for k, a in devs.items():
                if a is not None:
                    seen.setdefault(a, []).append(f"i2c.{k}")
            for a, ss in seen.items():
                if len(ss) > 1:
                    msg = "i2c: hai thiết bị trùng địa chỉ"
                    if "i2c.ads1115" in ss:              # P2b (33.2): 0x48 trùng LM75 mặc định
                        msg += f" 0x{a:02X} (đổi chân ADDR của ADS1115 sang 0x49/0x4A/0x4B)"
                    elif "i2c.pca9685" in ss:            # P2c (34.2): 0x40 trùng INA219 mặc định
                        msg += f" 0x{a:02X} (đổi A0–A5 của PCA9685, VD 0x41)"
                    for s in ss:
                        chk.error(msg, slot=s, field="address")
            # F5 (20.3): một dự án một LCD, một đồng hồ; DS1307 cố định 0x68
            for pair, msg in ((("lcd1602", "lcd2004"), "Một dự án chỉ có một LCD (1602 hoặc 2004)"),
                              (("ds3231", "ds1307"), "Một dự án chỉ có một đồng hồ (DS3231 hoặc DS1307)")):
                if all(devs.get(k) is not None for k in pair):
                    for k in pair:
                        chk.error(msg, slot=f"i2c.{k}")
            if devs.get("ds1307") not in (None, 0x68):
                chk.error("DS1307 có địa chỉ cố định 0x68", slot="i2c.ds1307", field="address")
            for k, ok_addr in I2C_ADDR_CHOICES.items():           # P2a (32.2): chỉ 2 địa chỉ theo chân SDO/ADDR
                if devs.get(k) is not None and devs[k] not in ok_addr:
                    lst_ = (" hoặc ".join(f"0x{a:02X}" for a in ok_addr) if len(ok_addr) <= 4 else
                            f"0x{ok_addr[0]:02X}…0x{ok_addr[-1]:02X}" + (" (trừ 0x70)" if k == "pca9685" else ""))
                    chk.error(f"{k.upper()} chỉ có địa chỉ {lst_} (nhận 0x{devs[k]:02X})", slot=f"i2c.{k}", field="address")
            r["i2c"] = {"bus": bus, "scl": scl, "sda": sda, **devs, "mcp_int": mcp_int}

    v = src["dht"]
    r["dht"] = None
    if v not in (False, None):
        v = obj(v, ("pin", "type"), "dht", "dht")
        if v is not None:
            t = str(v.get("type", "DHT22")).upper().replace("AM2302", "DHT22")
            if t not in ("DHT11", "DHT22"):
                chk.error("dht.type phải là DHT11 hoặc DHT22", slot="dht", field="type")
            p = norm(v.get("pin"), "dht.pin", ["dht"], "pin")
            take(p, "DHT", "out", ["dht"], "pin")
            r["dht"] = {"pin": p, "type": t}

    v = src["hcsr04"]
    r["hcsr04"] = None
    if v not in (False, None):
        v = obj(v, ("trig", "echo"), "hcsr04", "hcsr04")
        if v is not None:
            trig = norm(v.get("trig"), "hcsr04.trig", ["hcsr04"], "trig")
            echo = norm(v.get("echo"), "hcsr04.echo", ["hcsr04"], "echo")
            take(trig, "HC-SR04 TRIG", "out", ["hcsr04"], "trig")
            take(echo, "HC-SR04 ECHO", None, ["hcsr04"], "echo")
            r["hcsr04"] = {"trig": trig, "echo": echo}

    v = src["rgb"]
    r["rgb"] = None
    if v not in (False, None):
        v = obj(v, ("r", "g", "b", "common_anode"), "rgb", "rgb")
        if v is not None:
            ch = {k: norm(v.get(k), f"rgb.{k}", ["rgb"], k) for k in ("r", "g", "b")}
            for k, p in ch.items():
                take(p, f"LED RGB kênh {k.upper()}", "pwm", ["rgb"], k)
            ca = v.get("common_anode", False)
            if not isinstance(ca, bool):
                chk.error("rgb.common_anode phải là true/false", slot="rgb", field="common_anode")
            r["rgb"] = {**ch, "common_anode": ca}

    # E4 (15.4): cân HX711, tối đa LIMITS["hx711"] kênh
    v = src["hx711"]
    r["hx711"] = []
    if v not in (False, None):
        n = LIMITS["hx711"]
        if not isinstance(v, list) or len(v) > n:
            chk.error(f"wiring.hx711: phải là mảng tối đa {n} kênh {{sck, dt, scale, offset, rate}}")
            v = v[:n] if isinstance(v, list) else []
        for i, ch in enumerate(v):
            slot = f"hx711.{i}"
            ch = obj(ch, ("sck", "dt", "scale", "offset", "rate"), f"hx711[{i}]", slot)
            if ch is None:
                r["hx711"].append(None)
                continue
            sck = norm(ch.get("sck"), f"hx711[{i}].sck", [slot], "sck")
            dt = norm(ch.get("dt"), f"hx711[{i}].dt", [slot], "dt")
            scale, offset, rate = ch.get("scale", 420), ch.get("offset", 0), ch.get("rate", 10)
            if isinstance(scale, bool) or not isinstance(scale, (int, float)) or not 0 < abs(scale) <= 1e6:
                chk.error(f"hx711[{i}].scale: số đếm / gam, khác 0 (nhận {scale!r})", slot=slot, field="scale")
            if isinstance(offset, bool) or not isinstance(offset, int) or not -8388608 <= offset <= 8388607:
                chk.error(f"hx711[{i}].offset: số nguyên 24 bit (nhận {offset!r})", slot=slot, field="offset")
            if rate not in (10, 80) or isinstance(rate, bool):
                chk.error(f"hx711[{i}].rate: 10 hoặc 80 (mẫu/giây)", slot=slot, field="rate")
            take(sck, f"HX711 {i} SCK", "out", [slot], "sck")
            take(dt, f"HX711 {i} DT", None, [slot], "dt")
            r["hx711"].append({"sck": sck, "dt": dt, "scale": scale, "offset": offset, "rate": rate})

    # F6 (21.2): danh sách object chân -> {role: chân}; role trong `opt` được để trống
    def objlist(key, roles, needs, what, opt=()):
        v = src[key]
        out = []
        if v in (False, None):
            return out
        n = LIMITS[key]
        if not isinstance(v, list) or len(v) > n:
            chk.error(f"wiring.{key}: phải là mảng tối đa {n} phần tử {{{', '.join(roles)}}}")
            v = v[:n] if isinstance(v, list) else []
        for i, el in enumerate(v):
            slot = f"{key}.{i}"
            el = obj(el, roles, f"{key}[{i}]", slot)
            if el is None:
                out.append(None)
                continue
            got = {}
            for role, need in zip(roles, needs):
                if role in opt and el.get(role) in (None, False):
                    got[role] = None
                    continue
                pin = norm(el.get(role), f"{key}[{i}].{role}", [slot], role)
                take(pin, f"{what} {i} {role.upper()}", need, [slot], role)
                got[role] = pin
            out.append(got)
        return out

    r["motors"] = objlist("motors", ("in1", "in2", "en"), ("out", "out", "pwm"), "Motor", opt=("en",))
    r["steppers"] = objlist("steppers", ("in1", "in2", "in3", "in4"), ("out",) * 4, "Stepper")
    r["sr595"] = objlist("sr595", ("ds", "shcp", "stcp"), ("out",) * 3, "74HC595")
    r["encoders"] = objlist("encoders", ("clk", "dt", "sw"), (None, None, None), "Encoder", opt=("sw",))
    r["joysticks"] = objlist("joysticks", ("x", "y", "sw"), ("adc", "adc", None), "Joystick", opt=("sw",))
    v = src["keypad"]
    r["keypad"] = None
    if v not in (False, None):
        v = obj(v, ("rows", "cols"), "keypad", "keypad")
        if v is not None:
            rows, cols = v.get("rows"), v.get("cols")
            if not (isinstance(rows, list) and len(rows) == 4 and isinstance(cols, list) and len(cols) == 4):
                chk.error("keypad: cần rows (4 chân) và cols (4 chân)", slot="keypad")
            else:
                rr = [norm(x, f"keypad.r{k + 1}", ["keypad"], f"r{k + 1}") for k, x in enumerate(rows)]
                cc = [norm(x, f"keypad.c{k + 1}", ["keypad"], f"c{k + 1}") for k, x in enumerate(cols)]
                for k, x in enumerate(rr):
                    take(x, f"Keypad R{k + 1}", "out", ["keypad"], f"r{k + 1}")
                for k, x in enumerate(cc):
                    take(x, f"Keypad C{k + 1}", None, ["keypad"], f"c{k + 1}")
                r["keypad"] = {"rows": rr, "cols": cc}

    # P3 (35.2): DS18B20 (1..4 cảm biến trên một dây) và dải WS2812; chân mở rộng bị _check_ext từ chối
    def int_in(v, lo, hi, dflt):
        if v is None:
            return dflt
        return v if isinstance(v, int) and not isinstance(v, bool) and lo <= v <= hi else None

    v = src["onewire"]
    r["onewire"] = None
    r["onewire_roms"] = []
    if v not in (False, None):
        v = obj(v, ("pin", "sensors", "pullup"), "onewire", "onewire")
        if v is not None:
            n = int_in(v.get("sensors"), 1, 4, 1)
            if n is None:
                chk.error("onewire.sensors phải là số nguyên 1..4 (số cảm biến DS18B20 trên dây)",
                          slot="onewire", field="sensors")
                n = 1
            pu = v.get("pullup", True)
            if not isinstance(pu, bool):
                chk.error("onewire.pullup phải là true/false", slot="onewire", field="pullup")
                pu = True
            p = norm(v.get("pin"), "onewire.pin", ["onewire"], "pin")
            take(p, "DS18B20 DQ", "out", ["onewire"], "pin")
            r["onewire"] = {"pin": p, "sensors": n, "pullup": pu}
            r["onewire_roms"] = [ds18b20_rom(i) for i in range(n)]
    v = src["ws2812"]
    r["ws2812"] = None
    if v not in (False, None):
        v = obj(v, ("pin", "count"), "ws2812", "ws2812")
        if v is not None:
            n = int_in(v.get("count"), 1, 64, 8)
            if n is None:
                chk.error("ws2812.count phải là số nguyên 1..64", slot="ws2812", field="count")
                n = 8
            p = norm(v.get("pin"), "ws2812.pin", ["ws2812"], "pin")
            take(p, "WS2812 DIN", "out", ["ws2812"], "pin")
            r["ws2812"] = {"pin": p, "count": n}

    # P4.0 (42.3): một bus SPI mỗi node, MAX7219 / MCP3008 chọn bằng CS
    v = src["spi"]
    r["spi"] = None
    if v not in (False, None):
        v = obj(v, ("bus", "sck", "miso", "mosi") + SPI_DEVICES, "spi", None)
        if v is not None:
            _resolve_spi(profile, v, chk, norm, take, obj, r)

    # G3 (25.2): transceiver CAN nối chân CAN TX/RX của chip
    v = src["can"]
    r["can"] = []
    if v not in (False, None):
        cans = profile.get("cans") or {}
        if not isinstance(v, list):
            chk.error("wiring.can: phải là mảng transceiver [{tx, rx, chip}]")
            v = []
        lim = 1 if esp else LIMITS["can"]
        if len(v) > lim:
            chk.error(f"wiring.can: tối đa {lim} transceiver (nhận {len(v)})")
            v = v[:lim]
        for i, x in enumerate(v):
            slot = f"can.{i}"
            x = obj(x, ("tx", "rx", "chip"), f"CAN {i}", slot)
            if x is None:
                r["can"].append(None)
                continue
            if not cans:
                chk.error(f"{profile['name']} không có bộ CAN", slot=slot)
                r["can"].append(None)
                continue
            chip = str(x.get("chip", "sn65hvd230")).lower()
            if chip not in CAN_CHIPS:
                chk.error(f"can.{i}.chip phải là {' hoặc '.join(CAN_CHIPS)}", slot=slot, field="chip")
            tx = norm(x.get("tx"), f"can.{i}.tx", [slot], "txd")
            rx = norm(x.get("rx"), f"can.{i}.rx", [slot], "rxd")
            port = None
            if esp:
                port = "TWAI"
            elif tx is not None and rx is not None:
                port = next((n for n, c in cans.items() if tx in c["tx"] and rx in c["rx"]), None)
                if port is None:
                    opts = "; ".join(f"{n} TX {'/'.join(c['tx'])} RX {'/'.join(c['rx'])}" for n, c in cans.items())
                    chk.error(f"CAN {i}: {tx}/{rx} không phải cặp chân CAN TX/RX của chip (chọn: {opts})", slot=slot,
                              role="txd", pin=tx)
            take(tx, f"CAN {i} TXD", "out", [slot], "txd")
            take(rx, f"CAN {i} RXD", None, [slot], "rxd")
            if esp and chip == "tja1050" and rx is not None:
                chk.add("warning", f"TJA1050 xuất 5 V vào {rx} (chân ESP32 chịu tối đa 3,6 V) — dùng SN65HVD230 "
                        "hoặc chia áp", slot=slot, role="rxd", pin=rx)
            r["can"].append({"tx": tx, "rx": rx, "chip": chip, "port": port})
        ports = [c["port"] for c in r["can"] if c and c["port"]]
        for dup in sorted({x for x in ports if ports.count(x) > 1}):
            chk.error(f"Hai transceiver cùng nối {dup}", slot="can.1")

    # E4 (15.3): UART nối Serial Monitor (chỉ STM32); None = runtime tự chọn theo code
    v = src["serial"]
    r["serial"] = None
    if v not in (False, None) and profile["family"] == "avr":
        # M3 (38.2): Serial Monitor = UART0 (USB); Mega có thể chọn UART1–3 nhưng Mô phỏng nhanh chỉ nối UART0
        if v not in profile.get("uarts", {}):
            chk.error(f"wiring.serial '{v}' không có (chọn: {', '.join(profile.get('uarts', {}))})", slot="serial")
        else:
            if v != "UART0":
                chk.add("warning", f"Serial Monitor nối {v}: Mô phỏng nhanh chỉ hiện UART0 (Serial); {v} dùng cho dây "
                        "sang board khác", slot="serial")
            r["serial"] = v
    elif v not in (False, None) and profile["family"] == "rp2":
        # M4 (39.3): Pico SDK: console UART0 (mặc định) | UART1 | USB; Arduino: Serial luôn là USB
        opts = list(profile.get("uarts", {})) + ["USB"]
        if v not in opts:
            chk.error(f"wiring.serial '{v}' không có (chọn: {', '.join(opts)})", slot="serial")
        elif profile.get("framework") == "arduino" and v != "USB":
            chk.add("warning", f"wiring.serial '{v}': với Arduino trên Pico, Serial Monitor luôn là USB (Serial); "
                    f"{v} dùng qua Serial1/Serial2 và dây sang board khác", slot="serial")
        else:
            r["serial"] = v
    elif v not in (False, None):
        uarts = SERIAL_UARTS.get(profile["family"])
        if not uarts:
            chk.error("wiring.serial chỉ dùng cho board STM32 (ESP32: Serial luôn là UART0)", slot="serial")
        elif v not in uarts:
            chk.error(f"wiring.serial '{v}' không có (chọn: {', '.join(uarts)})", slot="serial")
        else:
            r["serial"] = v
    _check_ext(r, ext_uses, chk)
    return r


SPI_DEVICES = ("max7219", "mcp3008")
SPI_ROLE_NAME = {"sck": "SCK", "miso": "MISO", "mosi": "MOSI"}
# vai trò chân thiết bị nối vào vai trò bus: MAX7219 DIN/CLK; MCP3008 DIN/DOUT/CLK
SPI_DEV_ROLES = {"max7219": {"clk": "sck", "din": "mosi"}, "mcp3008": {"clk": "sck", "dout": "miso", "din": "mosi"}}


def spi_bus_number(profile, bus):
    """Tên bus -> số ngoại vi cho VHAL_WIRING / shim (42.3): SPIn -> n; ESP32 FSPI 1, HSPI 2, VSPI 3; AVR SPI 0."""
    if bus in ("FSPI", "HSPI", "VSPI"):
        return {"FSPI": 1, "HSPI": 2, "VSPI": 3}[bus]
    m = re.fullmatch(r"SPI(\d*)", bus or "")
    return int(m.group(1)) if m and m.group(1) else 0


def _resolve_spi(profile, v, chk, norm, take, obj, r):
    spis = profile.get("spis") or {}
    esp = profile["family"] == "esp32"
    devs = {}
    for k in SPI_DEVICES:
        dv = v.get(k, False)
        if dv in (False, None):
            continue
        keys = ("cs", "count") if k == "max7219" else ("cs", "vref_mv")
        dv = obj(dv, keys, f"spi.{k}", f"spi.{k}")
        if dv is None:
            continue
        slot = f"spi.{k}"
        d = {"cs": None}
        if k == "max7219":
            n = dv.get("count", 1)
            if isinstance(n, bool) or not isinstance(n, int) or not 1 <= n <= 4:
                chk.error("max7219.count phải là 1, 2, 3 hoặc 4 (số module nối chuỗi)", slot=slot, field="count")
                n = 1
            d["count"] = n
        else:
            logic = 5000 if profile["family"] == "avr" else 3300
            vr = dv.get("vref_mv", logic)
            if isinstance(vr, bool) or not isinstance(vr, int) or not 1000 <= vr <= 5500:
                chk.error("mcp3008.vref_mv phải là số nguyên 1000..5500 (điện áp chân VREF, mV)", slot=slot, field="vref_mv")
                vr = logic
            d["vref_mv"] = vr
        devs[k] = (slot, d, dv.get("cs"))
    if not devs:
        return
    slots = [s for s, _, _ in devs.values()]
    if not spis:
        for s in slots:
            chk.error(f"{profile['name']} chưa có bus SPI trong dữ liệu board", slot=s)
        return
    need = {"sck": slots, "mosi": slots, "miso": [devs["mcp3008"][0]] if "mcp3008" in devs else []}
    pins = {}
    for role in ("sck", "mosi", "miso"):
        raw = v.get(role)
        if raw in (None, False):
            if need[role]:
                for s in need[role]:
                    chk.error(f"spi.{role}: chưa nối chân {SPI_ROLE_NAME[role]}", slot=s, code="spi_pin_role",
                              role=_spi_dev_role(s, role))
            pins[role] = None
            continue
        p_ = norm(raw, f"spi.{role}", need[role] or slots, _spi_dev_role((need[role] or slots)[0], role))
        if p_ is not None and ":" in p_:
            for s in slots:
                chk.error(f"spi.{role} phải nối chân MCU", slot=s, role=_spi_dev_role(s, role))
            p_ = None
        pins[role] = p_
    # bus: STM32/AVR/Pico theo spis (vai trò cố định); ESP32 GPIO matrix: chân mặc định -> bus đó, khác -> bus mặc định
    bus = None
    given = [r_ for r_ in ("sck", "mosi", "miso") if pins[r_] is not None]
    want = v.get("bus") if v.get("bus") not in (None, False) else None
    if esp and want is not None:          # ESP32: ma trận GPIO -> bus ghi rõ thắng, chân nào cũng được
        if want in spis:
            bus = want
        else:
            for s in slots:
                chk.error(f"spi.bus '{want}' không có trên {profile['name']} (chọn: {', '.join(spis)})", slot=s,
                          field="bus", code="spi_bus_mismatch")
    elif esp:
        for name, b in spis.items():
            if given and all(pins[r_] in b[r_] for r_ in given):
                bus = name
                break
        bus = bus or next(iter(spis))
    else:
        bad = False
        for r_ in given:
            ok = [n for n, b in spis.items() if pins[r_] in b[r_]]
            if not ok:
                bad = True
                hint = "; ".join(f"{n} {SPI_ROLE_NAME[r_]} {'/'.join(b[r_])}" for n, b in spis.items() if b[r_])
                for s in (need[r_] or slots):
                    chk.error(f"{pins[r_]} không phải chân {SPI_ROLE_NAME[r_]} của bus SPI nào (chọn: {hint})", slot=s,
                              role=_spi_dev_role(s, r_), pin=pins[r_], code="spi_pin_role")
        if not bad and given:
            common = [n for n, b in spis.items() if all(pins[r_] in b[r_] for r_ in given)]
            if common:
                bus = common[0]
            else:
                msg = ("Chân SPI thuộc hai bus khác nhau: " +
                       ", ".join(f"{SPI_ROLE_NAME[r_]} {pins[r_]}" for r_ in given) + " — mỗi node một bus SPI")
                for s in slots:
                    chk.error(msg, slot=s, code="spi_bus_mismatch")
    if not esp and want is not None and bus is not None and want != bus:
        for s in slots:
            chk.error(f"spi.bus '{v.get('bus')}' khác bus suy từ chân ({bus})", slot=s, code="spi_bus_mismatch")
    for r_ in ("sck", "mosi", "miso"):
        if pins[r_] is not None:
            take(pins[r_], f"{bus or 'SPI'} {SPI_ROLE_NAME[r_]}", "out" if r_ != "miso" else None,
                 need[r_] or slots, _spi_dev_role((need[r_] or slots)[0], r_))
    cs_seen = {}
    for k, (slot, d, raw) in devs.items():
        p_ = norm(raw, f"spi.{k}.cs", [slot], "cs")
        if p_ is not None and ":" in p_:
            chk.error(f"{k.upper()} CS phải nối chân MCU (không qua module mở rộng)", slot=slot, role="cs")
            p_ = None
        if p_ is None and raw in (None, False):
            chk.error(f"{k.upper()}: chưa nối chân CS", slot=slot, role="cs")
        if p_ is not None and p_ in cs_seen:
            msg = f"MAX7219 và MCP3008 cùng nối CS {p_}: mỗi thiết bị SPI cần chân CS riêng"
            chk.error(msg, slot=slot, role="cs", pin=p_, code="spi_cs_shared")
            chk.error(msg, slot=cs_seen[p_], role="cs", pin=p_, code="spi_cs_shared")
        elif p_ is not None:
            cs_seen[p_] = slot
            take(p_, f"{k.upper()} CS", "out", [slot], "cs")
        d["cs"] = p_
    r["spi"] = {"bus": bus, "sck": pins["sck"], "miso": pins["miso"], "mosi": pins["mosi"],
                **{k: (devs[k][1] if k in devs else None) for k in SPI_DEVICES}}


def _spi_dev_role(slot, bus_role):
    """Vai trò bus (sck/mosi/miso) -> tên chân trong danh mục của thiết bị ở slot (clk/din/dout)."""
    dev = (slot or "").split(".")[-1]
    for name, br in SPI_DEV_ROLES.get(dev, {}).items():
        if br == bus_role:
            return name
    return bus_role


def resolve_wiring(profile, cfg_wiring=None):
    """-> (wiring đã phân giải, warnings). Lỗi -> ProjectError (lỗi đầu tiên)."""
    chk = _Check()
    r = _resolve(profile, cfg_wiring, chk)
    errs = chk.errors()
    if errs:
        raise ProjectError(errs[0])
    return r, chk.warnings()


def check_wiring(board, wiring=None):
    """Kiểm đấu dây có cấu trúc (16.3), nhanh, không cần file dự án.
    -> {"ok", "wiring", "issues": [{level, slot, role, pin, message, field?}], "connections": [{slot, role, pin}]}.
    Board không tồn tại / wiring sai kiểu -> ProjectError."""
    profile = board_profile(board)
    if wiring is not None and wiring != "default" and not isinstance(wiring, dict):
        raise ProjectError('wiring phải là object, "default" hoặc null')
    chk = _Check()
    r = _resolve(profile, wiring if isinstance(wiring, dict) else None, chk)
    return {"ok": not chk.errors(), "wiring": r, "issues": chk.issues, "connections": chk.connections}


def _check_ext(r, ext_uses, chk):
    """P2c (34.2): chân mở rộng cần module trên node và đúng loại linh kiện; servo trên chân MCU tối đa 2."""
    i2c = (r or {}).get("i2c") or {}
    for pin, owner, slots, role in ext_uses:
        kind = pin[:3]
        key = (slots[0] if slots else "").split(".")[0]
        if i2c.get(EXT_DEV[kind]) is None:
            for s in slots:
                chk.error(f"{owner}: {pin} cần module {EXT_NAME[kind]} trên bus I2C của board (thêm i2c.{EXT_DEV[kind]})",
                          slot=s, role=role, pin=pin)
        elif key not in EXT_KEYS[kind] or role != "pin":
            hint = " (servo nối PCA9685)" if kind == "MCP" and key == "servo" else \
                " (PCA9685 chỉ xuất PWM: nối LED hoặc servo)" if kind == "PCA" else ""
            for s in slots:
                chk.error(f"{owner}: chân {pin} của {EXT_NAME[kind]} không dùng cho {key}{hint}", slot=s, role=role, pin=pin)
    mcu = [i for i, p in enumerate((r or {}).get("servo") or []) if p and ":" not in p]
    if len(mcu) > LIMITS["servo_mcu"]:
        for i in mcu[LIMITS["servo_mcu"]:]:
            chk.error(f"wiring.servo: tối đa {LIMITS['servo_mcu']} servo trên chân MCU; servo thêm nối PCA9685",
                      slot=f"servo.{i}", role="pin")


def _crc8_maxim(data):
    c = 0
    for b in data:
        for _ in range(8):
            mix = (c ^ b) & 1
            c >>= 1
            if mix:
                c ^= 0x8C
            b >>= 1
    return c


def ds18b20_rom(i):
    """P3 (35.2): ROM cố định của cảm biến id i: {"id", "rom" (8 byte hex theo thứ tự trên dây), "label"}."""
    rom = [0x28, i + 1, 0, 0, 0, 0, 0]
    rom.append(_crc8_maxim(rom))
    return {"id": i, "rom": "".join(f"{b:02x}" for b in rom), "label": f"28-{i + 1:012x}"}


# --------------------------------------------------------------------------- danh mục linh kiện (16.2)
PARTS_VERSION = 9          # F5 (20.2): 11; F6 (21.2): 5; P1 (31.2): 5; P2a (32.2): 2; P2b (33.2): 2; P2c (34.3): 2; P3: 2


def _pin(role, label, field=None, need=None, **kw):
    d = {"role": role, "label": label}
    if field is not None:
        d["field"] = field
    if need is not None:
        d["need"] = need
    d.update(kw)
    return d


def _build_parts():
    vcc, vcc5, gnd = (_pin("vcc", "VCC", power=True), _pin("vcc", "VCC (5V)", power=True),
                      _pin("gnd", "GND", power=True))
    i2c = [_pin("sda", "SDA", "sda", "out", bus=True), _pin("scl", "SCL", "scl", "out", bus=True), vcc, gnd]

    def addr(a):
        return [{"field": "address", "label": "Địa chỉ I2C", "type": "i2c_addr", "default": a, "min": 3, "max": 0x77}]

    def part(type_, name, key, shape, feature, pins, props=(), max_=None, **extra):
        d = {"type": type_, "name": name, "key": key, "shape": shape,
             "max": max_ if max_ is not None else (LIMITS[key] if shape == "list" else 1),
             "feature": feature, "pins": list(pins), "props": list(props)}
        d.update(extra)
        return d

    def active_low(default):
        return [{"field": "active_low", "label": "Kích mức thấp", "type": "bool", "default": default}]

    def digital(type_, name, pin_label, detect, low, pins_extra, mode=None):
        extra = {"detect_mode": mode} if mode else {}
        return part(type_, name, "buttons", "list", "btn", [_pin("pin", pin_label, "pin", "in")] + pins_extra,
                    active_low(low), detect=detect, ext=["MCP"], **extra)

    def analog(type_, name, label, unit, lo, hi, adc_lo, adc_hi, power=None):
        return part(type_, name, "adc", "list", "adc", [_pin("pin", "AO", ".", "adc"), power or vcc, gnd],
                    analog={"label": label, "unit": unit, "min": lo, "max": hi, "adc_at_min": adc_lo, "adc_at_max": adc_hi})

    return [
        part("led", "LED", "leds", "list", "gpio", [_pin("pin", "Anode (+)", ".", "out"), _pin("gnd", "Cathode (−)", power=True)],
             ext=["MCP", "PCA"]),
        part("button", "Nút nhấn", "buttons", "list", "btn", [_pin("pin", "Chân nút", "pin", "in"), gnd],
             [{"field": "active_low", "label": "Kích mức thấp (trống = theo pull của board)", "type": "bool",
               "default": None, "nullable": True}], ext=["MCP"]),
        part("pot", "Biến trở (ADC)", "adc", "list", "adc", [_pin("pin", "Con chạy", ".", "adc"), vcc, gnd]),
        part("servo", "Servo SG90", "servo", "list", "servo", [_pin("pin", "Tín hiệu", ".", "pwm"), vcc5, gnd], ext=["PCA"]),
        part("hx711", "Cân HX711", "hx711", "list", "hx711",
             [_pin("sck", "SCK", "sck", "out"), _pin("dt", "DT", "dt", "in"), vcc, gnd],
             [{"field": "scale", "label": "Hệ số (đếm/g)", "type": "number", "default": 420, "min": -1e6, "max": 1e6,
               "nonzero": True},
              {"field": "offset", "label": "Offset (đếm khi trống)", "type": "int", "default": 0,
               "min": -8388608, "max": 8388607},
              {"field": "rate", "label": "Tốc độ (mẫu/s)", "type": "enum", "values": [10, 80], "default": 10}]),
        part("buzzer", "Còi buzzer", "buzzer", "single", "tone", [_pin("pin", "+", ".", "pwm"), gnd]),
        part("seg7", "LED 7 đoạn TM1637", "seg7", "single", "seg7",
             [_pin("clk", "CLK", "clk", "out"), _pin("dio", "DIO", "dio", "out"), vcc, gnd]),
        part("dht", "Cảm biến DHT11/DHT22", "dht", "single", "dht", [_pin("pin", "DATA", "pin", "out"), vcc, gnd],
             [{"field": "type", "label": "Loại", "type": "enum", "values": ["DHT11", "DHT22"], "default": "DHT22"}]),
        part("hcsr04", "Cảm biến siêu âm HC-SR04", "hcsr04", "single", "hcsr04",
             [_pin("trig", "TRIG", "trig", "out"), _pin("echo", "ECHO", "echo", "in"), vcc5, gnd]),
        part("rgb", "LED RGB", "rgb", "single", "rgb",
             [_pin("r", "R", "r", "pwm"), _pin("g", "G", "g", "pwm"), _pin("b", "B", "b", "pwm"),
              _pin("com", "Chân chung", power=True)],
             [{"field": "common_anode", "label": "Anode chung", "type": "bool", "default": False}]),
        part("oled", "Màn OLED SSD1306", "i2c", "i2c", "oled", i2c, addr(0x3C)),
        part("lm75", "Cảm biến nhiệt LM75", "i2c", "i2c", "temp", i2c, addr(0x48)),
        part("lcd1602", "LCD 1602 I2C", "i2c", "i2c", "lcd", i2c, addr(0x27)),
        part("ds3231", "Đồng hồ DS3231", "i2c", "i2c", "ds3231", i2c, addr(0x68)),
        # ---- F5 đợt 1 (20.2): dùng lại cơ chế nút / ADC / LED, chỉ khác mô tả
        digital("pir", "Cảm biến chuyển động PIR HC-SR501", "OUT", "Có chuyển động", False, [vcc5, gnd]),
        digital("line", "Cảm biến dò line TCRT5000", "DO", "Thấy vạch đen", True, [vcc, gnd]),
        digital("obstacle", "Cảm biến vật cản hồng ngoại", "OUT", "Có vật cản", True, [vcc, gnd]),
        digital("reed", "Công tắc từ (reed)", "Chân", "Có nam châm", True, [gnd]),
        analog("ldr", "Cảm biến ánh sáng (quang trở)", "Độ sáng", "lux", 0, 1000, 4000, 300),
        analog("soil", "Cảm biến độ ẩm đất", "Độ ẩm đất", "%", 0, 100, 4095, 1500),
        analog("mq2", "Cảm biến khí gas MQ-2", "Nồng độ gas", "ppm", 200, 10000, 400, 3800, power=vcc5),
        analog("rain", "Cảm biến mưa", "Mức ướt", "%", 0, 100, 4095, 1000),
        part("relay", "Module relay 1 kênh", "leds", "list", "gpio", [_pin("pin", "IN", ".", "out"), vcc5, gnd],
             active_level=0, ext=["MCP"]),
        part("lcd2004", "LCD 2004 I2C", "i2c", "i2c", "lcd2004", i2c, addr(0x27)),
        part("bme280", "Cảm biến BME280 (nhiệt độ, độ ẩm, áp suất)", "i2c", "i2c", "bme280", i2c,   # P2a (32.2)
             [{"field": "address", "label": "Địa chỉ I2C (chân SDO)", "type": "enum", "values": [0x76, 0x77],
               "default": 0x76}]),
        part("bh1750", "Cảm biến ánh sáng BH1750", "i2c", "i2c", "bh1750", i2c,
             [{"field": "address", "label": "Địa chỉ I2C (chân ADDR)", "type": "enum", "values": [0x23, 0x5C],
               "default": 0x23}]),
        # P2b (33.2): đầu đo (a0..a3, vin+/vin-) không nối chân MCU, giá trị nhập ở bảng Thuộc tính
        part("ads1115", "ADC 16 bit ADS1115", "i2c", "i2c", "ads1115",
             i2c + [_pin(f"a{k}", f"A{k}", probe=True) for k in range(4)],
             [{"field": "address", "label": "Địa chỉ I2C (chân ADDR)", "type": "enum", "values": [0x48, 0x49, 0x4A, 0x4B],
               "default": 0x48}]),
        part("ina219", "Cảm biến dòng/áp INA219", "i2c", "i2c", "ina219",
             i2c + [_pin("vin+", "VIN+", probe=True), _pin("vin-", "VIN−", probe=True)],
             [{"field": "address", "label": "Địa chỉ I2C (chân A0/A1)", "type": "enum", "values": [0x40, 0x41, 0x44, 0x45],
               "default": 0x40}],
             shunt_mohm=100),
        part("ds1307", "Đồng hồ DS1307", "i2c", "i2c", "ds1307", i2c,
             [{"field": "address", "label": "Địa chỉ I2C", "type": "i2c_addr", "default": 0x68, "min": 0x68, "max": 0x68}]),
        # ---- F6 (21.2): mô hình mức chân, mỗi part một khóa riêng
        part("motor", "Động cơ DC + L298N (1 kênh)", "motors", "list", "motor",
             [_pin("in1", "IN1", "in1", "out"), _pin("in2", "IN2", "in2", "out"),
              _pin("en", "ENA (PWM, bỏ trống = jumper)", "en", "pwm", optional=True), vcc5, gnd]),
        part("stepper", "Động cơ bước 28BYJ-48 + ULN2003", "steppers", "list", "stepper",
             [_pin(f"in{k}", f"IN{k}", f"in{k}", "out") for k in range(1, 5)] + [vcc5, gnd],
             half_steps_per_rev=4096),
        part("sr595", "IC 74HC595 + 8 LED", "sr595", "list", "sr595",
             [_pin("ds", "DS (dữ liệu)", "ds", "out"), _pin("shcp", "SHCP (clock dịch)", "shcp", "out"),
              _pin("stcp", "STCP (chốt)", "stcp", "out"), vcc, gnd]),
        part("encoder", "Encoder xoay KY-040", "encoders", "list", "encoder",
             [_pin("clk", "CLK", "clk", "in"), _pin("dt", "DT", "dt", "in"),
              _pin("sw", "SW (nút, tùy chọn)", "sw", "in", optional=True), vcc, gnd]),
        part("keypad", "Bàn phím 4×4", "keypad", "single", "keypad",
             [_pin(f"r{k}", f"R{k}", f"r{k}", "out") for k in range(1, 5)]
             + [_pin(f"c{k}", f"C{k}", f"c{k}", "in") for k in range(1, 5)],
             layout="123A456B789C*0#D"),
        # ---- G3 (25.3): transceiver CAN; CANH/CANL là đầu dây sang transceiver ở board khác (system.json links)
        part("can_xcvr", "Transceiver CAN (SN65HVD230 / TJA1050)", "can", "list", "can",
             [_pin("txd", "TXD", "tx", "out"), _pin("rxd", "RXD", "rx", "in"), vcc, gnd,
              _pin("canh", "CANH", link=True), _pin("canl", "CANL", link=True)],
             [{"field": "chip", "label": "Chip", "type": "enum", "values": list(CAN_CHIPS), "default": "sn65hvd230"}]),
        # ---- P1 (31.2): 4 part một chân vào số dùng lại `buttons` / tin `btn`; joystick có khóa riêng
        digital("limit_switch", "Công tắc hành trình", "C", "Đang bị chạm", True, [gnd], mode="hold"),
        digital("hall_a3144", "Cảm biến Hall A3144", "OUT", "Có nam châm", True, [vcc, gnd], mode="toggle"),
        digital("vibration_sw420", "Cảm biến rung SW-420", "DO", "Đang rung", False, [vcc, gnd], mode="hold"),
        digital("tilt", "Cảm biến nghiêng SW-520D", "Chân", "Đang nghiêng", False, [gnd], mode="toggle"),
        part("joystick", "Joystick 2 trục KY-023", "joysticks", "list", "joystick",
             [_pin("x", "VRx", "x", "adc"), _pin("y", "VRy", "y", "adc"),
              _pin("sw", "SW (nút, tùy chọn)", "sw", "in", optional=True), vcc, gnd]),
        # ---- P2c (34.3): module mở rộng chân; chốt ext_pin là đích nối cho linh kiện khác, không nối về MCU
        part("mcp23017", "Mở rộng 16 GPIO MCP23017", "i2c", "i2c", "mcp23017",
             i2c + [_pin("inta", "INTA (tùy chọn)", "inta", "in", optional=True),
                    _pin("intb", "INTB (tùy chọn)", "intb", "in", optional=True)]
             + [_pin(f"gp{port.lower()}{k}", f"GP{port}{k}", ext_pin=True, ext_name=f"GP{port}{k}", ext_caps=["in", "out"])
                for port in "AB" for k in range(8)],
             [{"field": "address", "label": "Địa chỉ I2C (chân A0–A2)", "type": "enum", "values": list(range(0x20, 0x28)),
               "default": 0x20}], ext_prefix="MCP"),
        part("pca9685", "Mở rộng 16 kênh PWM PCA9685", "i2c", "i2c", "pca9685",
             i2c + [_pin("vplus", "V+ (nguồn servo)", power=True)]
             + [_pin(f"ch{k}", f"CH{k}", ext_pin=True, ext_name=str(k), ext_caps=["pwm"]) for k in range(16)],
             [{"field": "address", "label": "Địa chỉ I2C (chân A0–A5)", "type": "enum", "values": list(range(0x40, 0x48)),
               "default": 0x40}], ext_prefix="PCA"),
        # ---- P3 (35.1): một instance mỗi node; cần thời gian µs nên không nối chân mở rộng
        part("ds18b20", "Cảm biến nhiệt DS18B20 (1-Wire)", "onewire", "single", "ds18b20",
             [_pin("pin", "DQ", "pin", "out"), vcc, gnd],
             [{"field": "sensors", "label": "Số cảm biến trên dây", "type": "int", "min": 1, "max": 4, "default": 1},
              {"field": "pullup", "label": "Có điện trở kéo lên 4,7 kΩ (module)", "type": "bool", "default": True}]),
        part("ws2812", "Dải LED RGB WS2812 (NeoPixel)", "ws2812", "single", "ws2812",
             [_pin("pin", "DIN", "pin", "out"), vcc5, gnd],
             [{"field": "count", "label": "Số LED", "type": "int", "min": 1, "max": 64, "default": 8}]),
        # ---- P4.0 (42.3): thiết bị SPI, slot spi.<type>; SCK/MOSI/MISO theo bus (bus=True), CS chân GPIO riêng
        part("max7219", "Ma trận LED 8×8 — MAX7219", "spi", "spi", "max7219",
             [vcc5, gnd, _pin("din", "DIN", "mosi", "out", bus=True), _pin("cs", "CS", "cs", "out"),
              _pin("clk", "CLK", "sck", "out", bus=True), _pin("dout", "DOUT", visual_only=True)],
             [{"field": "count", "label": "Số module nối chuỗi", "type": "enum", "values": [1, 2, 3, 4], "default": 1}]),
        part("mcp3008", "Bộ chuyển đổi ADC 10 bit SPI — MCP3008", "spi", "spi", "mcp3008",
             [_pin("vcc", "VDD", power=True), _pin("vref", "VREF", power=True, rails=["3V3", "5V"]), gnd,
              _pin("clk", "CLK", "sck", "out", bus=True), _pin("dout", "DOUT", "miso", "in", bus=True),
              _pin("din", "DIN", "mosi", "out", bus=True), _pin("cs", "CS", "cs", "out")]
             + [_pin(f"ch{k}", f"CH{k}", probe=True) for k in range(8)]),
    ]


# F7 (22.2): nhóm hiển thị trong bảng linh kiện. Trường thêm vào, không đổi PARTS_VERSION.
PART_CATEGORIES = {
    "input": "Nút, núm, bàn phím",
    "sensor": "Cảm biến",
    "display": "Đèn và màn hình",
    "actuator": "Động cơ, còi, relay",
    "module": "Module khác",
}
_PART_CATEGORY = {
    "button": "input", "pot": "input", "encoder": "input", "keypad": "input",
    "hx711": "sensor", "dht": "sensor", "hcsr04": "sensor", "lm75": "sensor", "pir": "sensor", "line": "sensor",
    "obstacle": "sensor", "reed": "sensor", "ldr": "sensor", "soil": "sensor", "mq2": "sensor", "rain": "sensor",
    "led": "display", "rgb": "display", "seg7": "display", "oled": "display", "lcd1602": "display",
    "lcd2004": "display", "sr595": "display",
    "servo": "actuator", "buzzer": "actuator", "relay": "actuator", "motor": "actuator", "stepper": "actuator",
    "ds3231": "module", "ds1307": "module", "can_xcvr": "module",
    "limit_switch": "input", "joystick": "input",                              # P1 (31.2)
    "hall_a3144": "sensor", "vibration_sw420": "sensor", "tilt": "sensor",
    "bme280": "sensor", "bh1750": "sensor",                                    # P2a (32.2)
    "ads1115": "sensor", "ina219": "sensor",                                   # P2b (33.2)
    "mcp23017": "module", "pca9685": "module",                                 # P2c (34.3)
    "ds18b20": "sensor", "ws2812": "display",                                  # P3 (35.6)
    "max7219": "display", "mcp3008": "sensor",                                 # P4.0 (42.3)
}


def parts():
    """Danh mục linh kiện (16.2): {"version", "categories", "parts": [...]} (bản sao, sửa thoải mái).

    Mỗi part có "category" (22.2), là một khóa của "categories"."""
    ps = json.loads(json.dumps(_build_parts()))
    for p in ps:
        p["category"] = _PART_CATEGORY.get(p["type"], "module")
        if p["type"] in ELEC:                # H1 (26.2): thêm trường, không đổi PARTS_VERSION
            p["elec"] = json.loads(json.dumps(ELEC[p["type"]]))
    return {"version": PARTS_VERSION, "categories": dict(PART_CATEGORIES), "parts": ps}


def slot_of(part, slot):
    """slot (chuỗi) có hợp với part không (16.2: list key.i < max, single key, i2c i2c.<type>)."""
    if not isinstance(slot, str):
        return False
    if part["shape"] == "list":
        m = re.fullmatch(re.escape(part["key"]) + r"\.(\d{1,3})", slot)
        return bool(m) and int(m.group(1)) < part["max"]
    if part["shape"] == "i2c":
        return slot == f"i2c.{part['type']}"
    if part["shape"] == "spi":                     # P4.0 (42.3)
        return slot == f"spi.{part['type']}"
    return slot == part["key"]


# --------------------------------------------------------------------------- scene.json (16.4)
SCENE_VERSION = 4          # 1 = F1/F2; 2 = F3 (18.3): objects, attach, anim; 3 = F4 (19.4): prim, tilt, gắn tự do;
                           # 4 = G1 (23.4): boards[] + instance.node (dự án nhiều board)
SCENE_MAX = 256 * 1024
SCENE_MAX_OBJECTS = 200
SCENE_MAX_DEPTH = 8
_SCENE_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
_SCENE_MODEL = re.compile(r"[A-Za-z0-9_-]{1,64}")
_SCENE_MOUNT = re.compile(r"mount_[A-Za-z0-9_]{1,58}", re.I)
_SCENE_PIVOT = re.compile(r"pivot_[A-Za-z0-9_]{1,58}", re.I)
_SCENE_REF = re.compile(r"[a-z0-9_]{1,40}")
_SCENE_COLOR = re.compile(r"#[0-9a-fA-F]{6}")
PRIM_MATERIALS = ("foam", "mdf", "acrylic", "plastic")


def _check_prim(pr, where, bad):
    """prim (19.2, 19.2b): panel/bar {size [rộng, sâu], thick}, block {size [x,y,z]}, visual {ref, size?, label?}."""
    if not isinstance(pr, dict):
        bad.append(f"{where}: prim phải là object")
        return
    t = pr.get("type")
    allowed = {"panel": {"type", "size", "thick", "color", "material"},
               "bar": {"type", "size", "thick", "color", "material"},
               "block": {"type", "size", "color", "material"},
               "visual": {"type", "ref", "size", "label"}}
    if t not in allowed:
        bad.append(f"{where}: prim.type '{t}' không có (panel, bar, block, visual)")
        return
    extra = set(pr) - allowed[t]
    if extra:
        bad.append(f"{where}: prim có khóa lạ {', '.join(sorted(map(str, extra)))}")
    size = pr.get("size")
    rng = lambda v, lo, hi: _num(v) and lo <= v <= hi  # noqa: E731
    if t in ("panel", "bar"):
        if size is not None and not (isinstance(size, list) and len(size) == 2 and all(rng(x, 5, 1000) for x in size)):
            bad.append(f"{where}: prim.size của {t} phải là [rộng, sâu], mỗi cạnh 5–1000 mm")
        if pr.get("thick") is not None and not rng(pr["thick"], 1, 20):
            bad.append(f"{where}: prim.thick phải là 1–20 mm")
    elif t == "block":
        if size is not None and not (isinstance(size, list) and len(size) == 3 and all(rng(x, 2, 1000) for x in size)):
            bad.append(f"{where}: prim.size của block phải là [x, y, z], mỗi cạnh 2–1000 mm")
    else:
        if not isinstance(pr.get("ref"), str) or not _SCENE_REF.fullmatch(pr["ref"]):
            bad.append(f"{where}: prim.ref phải gồm 1–40 ký tự a-z 0-9 _")
        if size is not None and not (isinstance(size, list) and len(size) == 3 and all(rng(x, 1, 1000) for x in size)):
            bad.append(f"{where}: prim.size của visual phải là [x, y, z], mỗi cạnh 1–1000 mm")
        lb = pr.get("label")
        if lb is not None and (not isinstance(lb, str) or len(lb) > 40):
            bad.append(f"{where}: prim.label phải là chuỗi tối đa 40 ký tự")
    if t != "visual":
        if pr.get("material") is not None and pr["material"] not in PRIM_MATERIALS:
            bad.append(f"{where}: prim.material phải là {', '.join(PRIM_MATERIALS)}")
        if pr.get("color") is not None and not (isinstance(pr["color"], str) and _SCENE_COLOR.fullmatch(pr["color"])):
            bad.append(f"{where}: prim.color phải có dạng #rrggbb")


def _check_attach(v, where, self_is_object, objects, types, used, bad):
    """attach (18.3, 19.3). Ba dạng:
      {"object", "mount": "mount_*"}            (F3; mỗi mount một thứ)
      {"object", "at": [x,y,z], "normal": [..], "spin"?}   (F4: bề mặt tự do)
      {"inst": servo, "mount": "horn"}          (F4: chỉ vật thể, gắn vào trục servo)
    -> (cha dạng ("object"|"inst", id) hoặc None, có dùng tính năng F4 không)."""
    if not isinstance(v, dict):
        bad.append(f"{where}: attach phải là object")
        return None, False
    keys = set(v)
    if "inst" in keys:
        if keys != {"inst", "mount"} or v.get("mount") != "horn":
            bad.append(f"{where}: gắn vào servo phải là {{\"inst\": id servo, \"mount\": \"horn\"}}")
            return None, True
        if not self_is_object:
            bad.append(f"{where}: chỉ vật thể mới gắn được vào trục servo (horn)")
        if types.get(v.get("inst")) != "servo":
            bad.append(f"{where}: attach.inst '{v.get('inst')}' không phải linh kiện servo có trong scene")
            return None, True
        return ("inst", v["inst"]), True
    obj = v.get("object")
    if obj not in objects:
        bad.append(f"{where}: attach trỏ tới vật thể '{obj}' không có trong objects")
    if "mount" in keys and "at" in keys:
        bad.append(f"{where}: attach chỉ có một trong hai: mount hoặc at/normal")
        return None, True
    if "at" in keys or "normal" in keys:
        if keys - {"object", "at", "normal", "spin"}:
            bad.append(f"{where}: attach bề mặt chỉ có object, at, normal, spin")
        at, nrm = v.get("at"), v.get("normal")
        if not (isinstance(at, list) and len(at) == 3 and all(_num(x) for x in at)):
            bad.append(f"{where}: attach.at phải là [x, y, z] (mm, hệ của vật thể cha)")
        if not (isinstance(nrm, list) and len(nrm) == 3 and all(_num(x) for x in nrm)
                and abs(sum(x * x for x in nrm) ** 0.5 - 1) <= 0.01):
            bad.append(f"{where}: attach.normal phải là vector đơn vị [x, y, z]")
        if v.get("spin") is not None and not _num(v["spin"]):
            bad.append(f"{where}: attach.spin phải là số (độ)")
        return (("object", obj) if obj in objects else None), True
    if keys - {"object", "mount"}:
        bad.append(f"{where}: attach phải là {{\"object\": id, \"mount\": \"mount_…\"}} hoặc dạng bề mặt at/normal")
        return None, False
    mount = v.get("mount")
    if not isinstance(mount, str) or not _SCENE_MOUNT.fullmatch(mount):
        bad.append(f"{where}: attach.mount phải có dạng mount_<tên> (nhận {mount!r})")
        return None, False
    key = (obj, mount.lower())
    if key in used:
        bad.append(f"scene.json: {obj}/{mount} đã gắn {used[key]}, không gắn thêm {where}")
    else:
        used[key] = where
    return (("object", obj) if obj in objects else None), self_is_object


def _check_anim(v, where, types, bad):
    """anim (18.3): {"pivot_*": {"follow": {"inst": id servo, "map": [[µs, độ], …] µs tăng dần, >= 2 điểm}}}."""
    if not isinstance(v, dict):
        bad.append(f"{where}: anim phải là object")
        return
    for k, a in v.items():
        w = f"{where} anim.{k}"
        if not isinstance(k, str) or not _SCENE_PIVOT.fullmatch(k):
            bad.append(f"{w}: khóa phải có dạng pivot_<tên>")
            continue
        f = a.get("follow") if isinstance(a, dict) and set(a) <= {"follow"} else None
        if not isinstance(f, dict) or set(f) - {"inst", "map"}:
            bad.append(f"{w}: phải là {{\"follow\": {{\"inst\": id, \"map\": [[µs, độ], …]}}}}")
            continue
        if types.get(f.get("inst")) != "servo":
            bad.append(f"{w}: follow.inst '{f.get('inst')}' không phải linh kiện servo có trong scene")
        m = f.get("map")
        ok = (isinstance(m, list) and len(m) >= 2
              and all(isinstance(p, list) and len(p) == 2 and all(_num(x) for x in p) for p in m))
        if not ok or any(m[i][0] >= m[i + 1][0] for i in range(len(m) - 1)):
            bad.append(f"{w}: follow.map phải có >= 2 cặp [µs, độ], µs tăng dần")


def _num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and abs(x) < 1e9


def check_scene(text, connections=None, nodes=None):
    """Kiểm scene.json (16.4). Không bao giờ ném lỗi, không chặn build.
    -> {"ok": False nếu scene hỏng (UI không được ghi đè), "warnings": [...], "instances": n}.
    `connections` (16.3) có thì báo thêm chỗ lệch với đấu dây (ok vẫn True: UI tự đồng bộ).
    G1 (23.4): `connections` có thể là {node: [...]}; `nodes` = danh sách id node của system.json (None = không kiểm)."""
    out = {"ok": False, "warnings": [], "instances": 0}
    warn = out["warnings"]
    size = len(text.encode("utf-8"))
    if size > SCENE_MAX:
        warn.append(f"scene.json quá lớn ({size // 1024} KB, tối đa {SCENE_MAX // 1024} KB)")
        return out
    try:
        sc = json.loads(text)
    except ValueError as e:
        warn.append(f"scene.json không phải JSON hợp lệ: {e}")
        return out
    if not isinstance(sc, dict):
        warn.append("scene.json phải là một object {...}")
        return out
    ver = sc.get("schema_version")
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
        warn.append("scene.json thiếu schema_version (số nguyên ≥ 1)")
        return out
    if ver > SCENE_VERSION:
        warn.append(f"scene.json schema_version {ver}: dự án tạo bằng phiên bản mới hơn "
                    f"(bản này đọc được tới {SCENE_VERSION})")
        return out
    bad = []
    insts = sc.get("instances", [])
    if not isinstance(insts, list):
        bad.append("scene.json: instances phải là mảng")
        insts = []
    catalog = {p["type"]: p for p in _build_parts()}
    ids, slots, types = set(), {}, {}
    # F3 (18.3): vật thể trước, để attach của instance/board kiểm được object có thật
    objs = sc.get("objects", [])
    if not isinstance(objs, list):
        bad.append("scene.json: objects phải là mảng")
        objs = []
    obj_ids, anims, mounts = set(), [], {}
    attaches = []          # (node, attach, where, là vật thể?) — kiểm sau khi biết mọi id
    uses_f4 = False
    if len(objs) > SCENE_MAX_OBJECTS:
        bad.append(f"scene.json: tối đa {SCENE_MAX_OBJECTS} vật thể (có {len(objs)})")
    for n, ob in enumerate(objs):
        where = f"scene.json objects[{n}]"
        if not isinstance(ob, dict):
            bad.append(f"{where} phải là object")
            continue
        oid = ob.get("id")
        if not isinstance(oid, str) or not _SCENE_ID.fullmatch(oid):
            bad.append(f"{where}: id phải gồm 1–32 ký tự A-Z a-z 0-9 _ -")
        elif oid in ids:
            bad.append(f"scene.json: id trùng '{oid}'")
        else:
            ids.add(oid)
            obj_ids.add(oid)
            where = f"scene.json vật thể '{oid}'"
        has_model, has_prim = "model" in ob, "prim" in ob
        if has_model == has_prim:
            bad.append(f"{where}: vật thể phải có đúng một trong hai: model (file .glb) hoặc prim (vật liệu dựng sẵn)")
        elif has_model:
            if not isinstance(ob.get("model"), str) or not _SCENE_MODEL.fullmatch(ob["model"]):
                bad.append(f"{where}: model phải là tên model trong manifest (1–64 ký tự A-Z a-z 0-9 _ -)")
        else:
            uses_f4 = True
            _check_prim(ob["prim"], where, bad)
        if ob.get("tilt") is not None:
            if not _num(ob["tilt"]):
                bad.append(f"{where}: tilt phải là số (độ)")
            elif ob["tilt"] != 0:
                uses_f4 = True
        if ob.get("attach") is not None and isinstance(oid, str):
            attaches.append((("object", oid), ob["attach"], where, True))
        name = ob.get("name")
        if name is not None and (not isinstance(name, str) or len(name) > 40):
            bad.append(f"{where}: name phải là chuỗi tối đa 40 ký tự")
        pos = ob.get("pos")
        if pos is not None and not (isinstance(pos, list) and len(pos) in (2, 3) and all(_num(x) for x in pos)):
            bad.append(f"{where}: pos phải là [x, y] hoặc [x, y, z] (mm)")
        if ob.get("rot") is not None and not _num(ob.get("rot")):
            bad.append(f"{where}: rot phải là số (độ)")
        if ob.get("anim") is not None:
            anims.append((ob["anim"], where))
    uses_f3 = bool(objs)
    # G1 (23.4): boards[] thay cho board khi dự án có system.json
    uses_g1 = False
    board_nodes = []
    if "boards" in sc:
        uses_g1 = True
        if "board" in sc:
            bad.append("scene.json: có cả board lẫn boards (dự án nhiều board chỉ dùng boards)")
        bl = sc["boards"]
        if not isinstance(bl, list) or not bl:
            bad.append("scene.json: boards phải là mảng không rỗng")
            bl = []
        for n, bd in enumerate(bl):
            where = f"scene.json boards[{n}]"
            if not isinstance(bd, dict):
                bad.append(f"{where} phải là object")
                continue
            nd = bd.get("node")
            if not isinstance(nd, str) or not _NODE_ID.fullmatch(nd):
                bad.append(f"{where}: node phải gồm 1–16 ký tự a-z 0-9 _, bắt đầu bằng chữ")
                continue
            if nd in board_nodes:
                bad.append(f"scene.json: board của node '{nd}' xuất hiện hai lần")
                continue
            if nodes is not None and nd not in nodes:
                bad.append(f"{where}: node '{nd}' không có trong system.json")
            board_nodes.append(nd)
            pos = bd.get("pos")
            if pos is not None and not (isinstance(pos, list) and len(pos) in (2, 3) and all(_num(x) for x in pos)):
                bad.append(f"{where}: pos phải là [x, y] hoặc [x, y, z] (mm)")
            if bd.get("rot") is not None and not _num(bd.get("rot")):
                bad.append(f"{where}: rot phải là số (độ)")
            if bd.get("attach") is not None:
                uses_f3 = True
                attaches.append((("board", nd), bd["attach"], f"scene.json board '{nd}'", False))
    for n, it in enumerate(insts):
        where = f"scene.json instances[{n}]"
        if not isinstance(it, dict):
            bad.append(f"{where} phải là object")
            continue
        iid = it.get("id")
        if not isinstance(iid, str) or not _SCENE_ID.fullmatch(iid):
            bad.append(f"{where}: id phải gồm 1–32 ký tự A-Z a-z 0-9 _ -")
        elif iid in ids:
            bad.append(f"scene.json: id trùng '{iid}'")
        else:
            ids.add(iid)
            types[iid] = it.get("type")
            where = f"scene.json linh kiện '{iid}'"
        if it.get("attach") is not None:
            uses_f3 = True
            attaches.append((("inst", iid), it["attach"], where, False))
        part = catalog.get(it.get("type"))
        if part is None:
            bad.append(f"{where}: type '{it.get('type')}' không có trong danh mục linh kiện")
            continue
        name = it.get("name")
        if name is not None and (not isinstance(name, str) or len(name) > 40):
            bad.append(f"{where}: name phải là chuỗi tối đa 40 ký tự")
        pos = it.get("pos")
        if pos is not None and not (isinstance(pos, list) and len(pos) in (2, 3) and all(_num(x) for x in pos)):
            bad.append(f"{where}: pos phải là [x, y] hoặc [x, y, z] (mm)")
        if it.get("rot") is not None and not _num(it.get("rot")):
            bad.append(f"{where}: rot phải là số (độ)")
        slot, draft = it.get("slot"), it.get("draft")
        inode = it.get("node")
        if inode is not None:
            uses_g1 = True
            if not isinstance(inode, str) or not _NODE_ID.fullmatch(inode):
                bad.append(f"{where}: node phải gồm 1–16 ký tự a-z 0-9 _, bắt đầu bằng chữ")
                inode = None
            elif nodes is not None and inode not in nodes:
                bad.append(f"{where}: node '{inode}' không có trong system.json")
        elif "boards" in sc and (slot is not None or draft):
            bad.append(f"{where}: dự án nhiều board, linh kiện đã nối phải có node")
        if slot is None:
            if draft is not None and not (isinstance(draft, dict) and all(
                    isinstance(k, str) and _pin_str(v) is not None for k, v in draft.items())):
                bad.append(f"{where}: draft phải là object {{chân linh kiện: chân board}}")
        else:
            if draft is not None:
                bad.append(f"{where}: có draft trong khi đã có slot")
            skey = (inode, slot)          # G1: slot duy nhất trong từng node
            if not slot_of(part, slot):
                bad.append(f"{where}: slot '{slot}' không hợp với loại {part['type']}")
            elif skey in slots:
                bad.append(f"scene.json: slot {slot}{f' (node {inode})' if inode else ''} có hai linh kiện "
                           f"('{slots[skey]}' và '{iid}')")
            else:
                slots[skey] = iid
    if not isinstance(sc.get("wires", []), list):
        bad.append("scene.json: wires phải là mảng")
    for k in ("board", "view"):
        if not isinstance(sc.get(k, {}), dict):
            bad.append(f"scene.json: {k} phải là object")
    board = sc.get("board")
    if isinstance(board, dict) and board.get("attach") is not None:
        uses_f3 = True
        attaches.append((("board", "board"), board["attach"], "scene.json board", False))
    parent = {}
    for node, a, where, is_obj in attaches:
        par, f4 = _check_attach(a, where, is_obj, obj_ids, types, mounts, bad)
        uses_f4 = uses_f4 or f4
        if par is not None:
            parent[node] = par
    # 19.3: cấm vòng gắn (kể cả qua servo: thanh gắn vào horn của servo đang nằm trên chính thanh đó); tối đa 8 tầng
    deep, looped = [], []
    for start in parent:
        seen, cur, depth = {start}, start, 0
        while cur in parent:
            cur, depth = parent[cur], depth + 1
            if cur in seen:
                looped.append(start[1])
                break
            seen.add(cur)
        else:
            if depth > SCENE_MAX_DEPTH:
                deep.append(start[1])
    if looped:
        bad.append(f"scene.json: vòng gắn (A gắn B, B gắn lại A) ở {', '.join(sorted(set(looped)))}")
    if deep:
        bad.append(f"scene.json: gắn sâu quá {SCENE_MAX_DEPTH} tầng ở {', '.join(sorted(set(deep)))}")
    for a, where in anims:
        _check_anim(a, where, types, bad)
    if uses_g1 and ver < 4:
        bad.insert(0, f"scene.json dùng boards/node (nhiều board, G1) nhưng schema_version là {ver} (phải là 4)")
    elif uses_f4 and ver < 3:
        bad.insert(0, f"scene.json dùng tính năng F4 (prim/tilt/gắn tự do) nhưng schema_version là {ver} (phải là 3)")
    elif uses_f3 and ver < 2:
        bad.insert(0, "scene.json dùng objects/attach (F3) nhưng schema_version là 1 (phải là 2)")
    out["instances"] = len(insts)
    out["objects"] = len(objs)
    out["ok"] = not bad
    warn += bad[:20]
    if not bad and connections is not None:
        per_node = connections if isinstance(connections, dict) else {None: connections}
        for nd, conns in per_node.items():
            live = []
            for c in conns:
                if c["slot"] not in live:
                    live.append(c["slot"])
            tag = f" (node {nd})" if nd else ""
            # dự án một board: instance không ghi node; nhiều board: so theo node của instance
            mine = {s: iid for (n, s), iid in slots.items() if n == nd or (not isinstance(connections, dict))}
            for s, iid in mine.items():
                if s not in live:
                    warn.append(f"Linh kiện '{iid}': {s}{tag} không còn trong đấu dây (hiện là chưa nối)")
            missing = [s for s in live if s not in mine]
            if missing:
                warn.append(f"Đấu dây{tag} có {len(missing)} linh kiện chưa có trong scene (UI tự thêm): {', '.join(missing)}")
    return out


# --------------------------------------------------------------------------- G1: nhiều board (23.2–23.3)
SYSTEM_VERSION = 1
SYSTEM_MAX_NODES = 4
_NODE_ID = re.compile(r"[a-z][a-z0-9_]{0,15}")
_NODE_DIR = re.compile(r"[A-Za-z0-9_-]{1,32}")
_ROOT_ONLY = ("system.json", "scene.json")     # file của cả dự án, không thuộc node nào


def _parse_system(text):
    """system.json -> (nodes [{id, name, dir}], links, errors, warnings)."""
    errs, warns = [], []
    try:
        sy = json.loads(text)
    except ValueError as e:
        return [], [], [f"system.json không phải JSON hợp lệ: {e}"], warns
    if not isinstance(sy, dict):
        return [], [], ["system.json phải là một object {...}"], warns
    ver = sy.get("schema_version")
    if isinstance(ver, bool) or not isinstance(ver, int) or ver < 1:
        return [], [], ["system.json thiếu schema_version (số nguyên ≥ 1)"], warns
    if ver > SYSTEM_VERSION:
        return [], [], [f"system.json schema_version {ver}: dự án tạo bằng phiên bản mới hơn "
                         f"(bản này đọc được tới {SYSTEM_VERSION})"], warns
    extra = set(sy) - {"schema_version", "nodes", "links", "wifi", "comment", "$schema"}
    if extra:
        warns.append(f"system.json: bỏ qua khóa lạ {', '.join(sorted(extra))}")
    raw = sy.get("nodes")
    if not isinstance(raw, list) or not raw:
        return [], [], ["system.json: nodes phải là mảng có 1–4 board"], warns
    if len(raw) > SYSTEM_MAX_NODES:
        errs.append(f"system.json: tối đa {SYSTEM_MAX_NODES} board (có {len(raw)})")
    nodes, ids, dirs = [], set(), set()
    for n, nd in enumerate(raw):
        where = f"system.json nodes[{n}]"
        if not isinstance(nd, dict):
            errs.append(f"{where} phải là object")
            continue
        nid, name, d = nd.get("id"), nd.get("name", ""), nd.get("dir")
        if not isinstance(nid, str) or not _NODE_ID.fullmatch(nid):
            errs.append(f"{where}: id phải gồm 1–16 ký tự a-z 0-9 _, bắt đầu bằng chữ")
            continue
        if nid in ids:
            errs.append(f"system.json: id trùng '{nid}'")
            continue
        ids.add(nid)
        where = f"system.json node '{nid}'"
        if name is None:
            name = ""
        if not isinstance(name, str) or len(name) > 40:
            errs.append(f"{where}: name phải là chuỗi tối đa 40 ký tự")
            name = ""
        if not isinstance(d, str) or (d != "" and (not _NODE_DIR.fullmatch(d) or d in IGNORE_DIRS
                                                   or d.startswith("cmake-build-"))):
            errs.append(f"{where}: dir phải là \"\" hoặc tên một thư mục (1–32 ký tự A-Z a-z 0-9 _ -, "
                        f"không trùng thư mục bị bỏ qua như Drivers, build)")
            continue
        if d in dirs:
            errs.append(f"{where}: dir '{d}' đã dùng cho node khác" if d else
                        f"{where}: chỉ một node được có dir \"\" (thư mục gốc)")
            continue
        dirs.add(d)
        nodes.append({"id": nid, "name": name, "dir": d})
    raw_links = sy.get("links", [])
    links = []
    if not isinstance(raw_links, list):
        errs.append("system.json: links phải là mảng")
        raw_links = []
    if len(raw_links) > LINK_MAX:
        errs.append(f"system.json: tối đa {LINK_MAX} dây giữa board (có {len(raw_links)})")
    lids = set()
    for n, lk in enumerate(raw_links):        # G2 (24.2): chỉ kiểm cấu trúc ở đây; loại dây cần board -> _resolve_links
        where = f"system.json links[{n}]"
        if not isinstance(lk, dict):
            errs.append(f"{where} phải là object")
            continue
        lid = lk.get("id")
        if not isinstance(lid, str) or not _LINK_ID.fullmatch(lid):
            errs.append(f"{where}: id phải gồm 1–32 ký tự A-Z a-z 0-9 _ -")
            continue
        if lid in lids:
            errs.append(f"system.json: id dây trùng '{lid}'")
            continue
        lids.add(lid)
        ends = []
        for side in ("a", "b"):
            e = lk.get(side)
            if not (isinstance(e, dict) and isinstance(e.get("node"), str) and isinstance(e.get("pin"), (str, int))
                    and not isinstance(e.get("pin"), bool)):
                errs.append(f"dây '{lid}': đầu {side} phải là {{\"node\": …, \"pin\": …}}")
                break
            if e["node"] not in ids:
                errs.append(f"dây '{lid}': node '{e['node']}' không có trong nodes")
                break
            end = {"node": e["node"], "pin": str(e["pin"]).strip()}
            if "part" in e:                      # G3 (25.2): chân linh kiện (CANH/CANL của transceiver)
                if not (isinstance(e["part"], str) and re.fullmatch(r"can\.\d", e["part"])):
                    errs.append(f"dây '{lid}': đầu {side} part phải là slot transceiver CAN (VD \"can.0\")")
                    break
                end["part"] = e["part"]
            ends.append(end)
        else:
            if ends[0]["node"] == ends[1]["node"]:
                errs.append(f"dây '{lid}': hai đầu cùng board '{ends[0]['node']}' (dây trong một board không thuộc G2)")
                continue
            links.append({"id": lid, "a": ends[0], "b": ends[1]})
    return nodes, links, errs, warns


# --------------------------------------------------------------------------- G2: dây giữa board (24.2–24.3)
LINK_MAX = 32
_LINK_ID = re.compile(r"[A-Za-z0-9_-]{1,32}")
# chân nguồn trên header -> loại điện áp (GND chung một loại; 3V3 và 5V khác nhau)
_POWER_CLASS = {"GND": "GND", "AGND": "GND", "3V3": "3V3", "VDD": "3V3", "AVDD": "3V3", "IOREF": "3V3",
                "5V": "5V", "U5V": "5V", "E5V": "5V", "VIN": "VIN"}
_PIN_ALIAS = {"esp32": {"TX0": "GPIO1", "RX0": "GPIO3"}}


def _link_pin(profile, raw):
    """Chân một đầu dây -> (loại, tên chuẩn): loại 'GND'/'3V3'/'5V'/'VIN' (nguồn) hoặc 'signal'. Lỗi -> ProjectError."""
    header = {n for h in (profile.get("layout") or {}).get("headers", []) for n in h["pins"]}
    up = raw.upper()
    if up in _POWER_CLASS:
        if up not in header:
            raise ProjectError(f"{profile['name']} không có chân nguồn {up} trên header")
        return _POWER_CLASS[up], up
    up = _PIN_ALIAS.get(profile["family"], {}).get(up, raw)
    uart_pins = {p for u in (profile.get("uarts") or {}).values() for k in ("tx", "rx") for p in u[k]}
    if profile["family"] == "avr":                       # M3: D18 / 18 / A0
        name = _avr_name(profile, up)
    elif profile["family"] == "rp2":                     # M4: GP5 / 5
        name = _rp2_name(up)
    elif profile["family"] == "esp32":
        m = re.fullmatch(r"(?:GPIO|IO)?\s*(\d{1,2})", up.strip(), flags=re.I)
        name = f"GPIO{int(m.group(1))}" if m else None
    else:
        m = re.fullmatch(r"P([A-H])(\d{1,2})", up.strip().upper())
        name = f"P{m.group(1)}{int(m.group(2))}" if m else None
    if not name or (name not in _pin_table(profile) and name not in uart_pins):
        if raw.upper() in header:
            raise ProjectError(f"chân {raw} của {profile['name']} không nối dây giữa board được")
        raise ProjectError(f"{profile['name']} không có chân '{raw}'")
    return "signal", name


def _i2c_role(profile, pin, node_conns):
    """Vai trò I2C của chân tín hiệu: 'sda' | 'scl' | None. STM32 theo boards.json -> i2cs; ESP32 theo đấu dây
    i2c (vhal.json), không có thì chân mặc định của Wire (GPIO21/22)."""
    for c in node_conns:
        if c.get("pin") == pin and str(c.get("slot", "")).startswith("i2c.") and c.get("role") in ("sda", "scl"):
            return c["role"]
    if profile["family"] == "esp32" and any(str(c.get("slot", "")).startswith("i2c.") for c in node_conns):
        return None                               # ESP32 đã đấu I2C ở chân khác: chân này không phải SDA/SCL
    for bus in (profile.get("i2cs") or {}).values():
        for role in ("sda", "scl"):
            if pin in bus.get(role, []):
                return role
    return None


def _resolve_can_links(nodes_info, lk, conns):
    """Dây G3 có đầu là chân transceiver -> (link, lỗi | None)."""
    ea, eb = lk["a"], lk["b"]
    lab = f"{ea['node']} {ea.get('part', '')} {ea['pin']} ↔ {eb['node']} {eb.get('part', '')} {eb['pin']}".replace("  ", " ")
    if not ("part" in ea and "part" in eb):
        return None, f"dây '{lk['id']}': CANH/CANL chỉ nối với CANH/CANL của transceiver ở board khác ({lab})"
    for e in (ea, eb):
        if e["pin"].upper() not in ("CANH", "CANL"):
            return None, f"dây '{lk['id']}': {e['part']} của {e['node']} chỉ có chân CANH/CANL để nối dây ({lab})"
        if not any(c.get("slot") == e["part"] for c in conns.get(e["node"], [])):
            return None, f"dây '{lk['id']}': {e['node']} không có {e['part']} (thêm transceiver CAN vào board đó)"
    if ea["pin"].upper() != eb["pin"].upper():
        return None, f"dây '{lk['id']}': CANH nối CANL — bus CAN sẽ không chạy ({lab})"
    return {"id": lk["id"], "a": {"node": ea["node"], "part": ea["part"], "pin": ea["pin"].upper()},
            "b": {"node": eb["node"], "part": eb["part"], "pin": eb["pin"].upper()}, "kind": "can"}, None


def _resolve_links(nodes_info, links, conns):
    """nodes_info: {id: {"board": .., "name": ..}}; conns: {id: connections}. -> (links có kind, errors, warnings, env)."""
    errs, warns, out = [], [], []
    used = {}                                   # (node, pin tín hiệu) -> id dây đầu tiên
    part_pins = {nid: {c["pin"]: c for c in cs if c.get("pin")} for nid, cs in conns.items()}
    env_pins = {nid: [] for nid in nodes_info}
    gnd_pairs, sig_pairs = set(), set()
    can_wires = {}                              # frozenset(nodes) -> {"CANH", "CANL"}
    can_slots = {nid: set() for nid in nodes_info}
    i2c_pins = {nid: {} for nid in nodes_info}  # node -> {pin: role}
    for lk in links:
        if "part" in lk["a"] or "part" in lk["b"]:          # G3: dây CANH/CANL giữa transceiver
            if not all(nodes_info[e["node"]].get("board") for e in (lk["a"], lk["b"])):
                continue
            res, err = _resolve_can_links(nodes_info, lk, conns)
            if err:
                errs.append(err)
                continue
            pair = frozenset((res["a"]["node"], res["b"]["node"]))
            can_wires.setdefault(pair, set()).add(res["a"]["pin"])
            for e in (res["a"], res["b"]):
                can_slots[e["node"]].add(e["part"])
            sig_pairs.add(pair)
            out.append(res)
            continue
        ends, bad = [], False
        for e in (lk["a"], lk["b"]):
            info = nodes_info[e["node"]]
            if not info.get("board"):
                bad = True
                break
            prof = board_profile(info["board"])
            try:
                cls, name = _link_pin(prof, e["pin"])
            except ProjectError as ex:
                errs.append(f"dây '{lk['id']}' ({e['node']}): {ex}")
                bad = True
                break
            ends.append((e["node"], cls, name, prof))
        if bad:
            continue
        (na, ca, pa, fa), (nb, cb, pb, fb) = ends
        lab = f"{na} {pa} ↔ {nb} {pb}"
        if ca == "signal" and cb == "signal":
            kind = "signal"
        elif ca == cb == "GND":
            kind = "gnd"
        elif "signal" in (ca, cb):
            pw = ca if cb == "signal" else cb
            sig = (na, pa) if ca == "signal" else (nb, pb)
            errs.append(f"dây '{lk['id']}': chân {sig[1]} của {sig[0]} nối thẳng vào {pw} ({lab})")
            continue
        elif "GND" in (ca, cb):
            errs.append(f"dây '{lk['id']}': chập — GND nối {ca if cb == 'GND' else cb} ({lab})")
            continue
        elif ca != cb:
            errs.append(f"dây '{lk['id']}': nối hai nguồn khác điện áp {ca} và {cb} ({lab})")
            continue
        else:
            kind = "power"
        if kind == "signal":
            ra, rb = _i2c_role(fa, pa, conns.get(na, [])), _i2c_role(fb, pb, conns.get(nb, []))
            wired = any(str(c.get("slot", "")).startswith("i2c.") and c.get("pin") == pin
                        for nid, pin in ((na, pa), (nb, pb)) for c in conns.get(nid, []))
            if ra and rb and ra != rb and wired:    # G3 (25.2): SDA nối SCL (ít nhất một đầu đang là bus I2C)
                errs.append(f"dây '{lk['id']}': SDA nối SCL ({na} {pa} {ra.upper()} ↔ {nb} {pb} {rb.upper()}) — đổi hai dây")
                continue
            bus = ra is not None and ra == rb       # chân bus I2C nối chân cùng vai trò: dùng chung bus
            for nid, pin in ((na, pa), (nb, pb)):
                c = part_pins.get(nid, {}).get(pin)
                if c and not (bus and str(c["slot"]).startswith("i2c.")):
                    errs.append(f"dây '{lk['id']}': {pin} của {nid} đang nối {c['slot']} ({c['role']})")
                    bad = True
                if (nid, pin) in used and not (bus and i2c_pins[nid].get(pin)):
                    errs.append(f"dây '{lk['id']}': {pin} của {nid} đã có dây '{used[(nid, pin)]}' (mỗi chân tín hiệu một dây)")
                    bad = True
                used.setdefault((nid, pin), lk["id"])
            if bad:
                continue
            if bus:
                i2c_pins[na][pa] = ra
                i2c_pins[nb][pb] = rb
            sig_pairs.add(frozenset((na, nb)))
            for nid, pin, prof in ((na, pa, fa), (nb, pb, fb)):
                if (pin, _pin_id(prof, pin)) not in env_pins[nid]:
                    env_pins[nid].append((pin, _pin_id(prof, pin)))
        if kind == "gnd":
            gnd_pairs.add(frozenset((na, nb)))
        out.append({"id": lk["id"], "a": {"node": na, "pin": pa}, "b": {"node": nb, "pin": pb}, "kind": kind})
    for pair in sorted(sig_pairs - gnd_pairs, key=sorted):
        a, b = sorted(pair)
        warns.append(f"Thiếu dây GND chung giữa {a} và {b}: tín hiệu không có mốc điện áp chung, mạch thật có thể không chạy")
    for pair, have in sorted(can_wires.items(), key=lambda kv: sorted(kv[0])):
        if have != {"CANH", "CANL"}:
            a, b = sorted(pair)
            miss = "CANL" if "CANH" in have else "CANH"
            warns.append(f"Bus CAN giữa {a} và {b} thiếu dây {miss}: CAN là tín hiệu vi sai, cần đủ hai dây")
    env = {}
    for nid in nodes_info:
        pins = env_pins[nid]
        if not pins and not can_slots[nid]:
            continue
        prof = board_profile(nodes_info[nid]["board"])
        linked = {p for p, _ in pins}
        e = {}
        if pins:
            uarts = []
            for port, u in (prof.get("uarts") or {}).items():
                if linked & (set(u["tx"]) | set(u["rx"])):
                    tx = next((p for p in u["tx"] if p in linked), u["tx"][0])
                    rx = next((p for p in u["rx"] if p in linked), u["rx"][0])
                    uarts.append(f"{port}:{tx}:{rx}")
            e = {"VHAL_LINKS": ",".join(f"{p}:{i}" for p, i in pins), "VHAL_LINK_UARTS": ";".join(uarts)}
        roles = i2c_pins[nid]
        if roles:                                    # G3: bus I2C có dây
            buses = []
            if prof["family"] == "esp32":
                sda = next((p for p, r in roles.items() if r == "sda"), None)
                scl = next((p for p, r in roles.items() if r == "scl"), None)
                if sda and scl:
                    buses.append(f"I2C0:{sda}:{scl}")
            else:
                for bname, bus in (prof.get("i2cs") or {}).items():
                    sda = next((p for p in bus["sda"] if roles.get(p) == "sda"), None)
                    scl = next((p for p in bus["scl"] if roles.get(p) == "scl"), None)
                    if sda or scl:
                        k = bus["sda"].index(sda) if sda else bus["scl"].index(scl)
                        buses.append(f"{bname}:{sda or bus['sda'][k]}:{scl or bus['scl'][k]}")
            if buses:
                e["VHAL_LINK_I2C"] = ";".join(buses)
        cans = []
        for slot in sorted(can_slots[nid]):         # G3: transceiver có dây CANH/CANL
            tx = next((c["pin"] for c in conns.get(nid, []) if c.get("slot") == slot and c.get("role") == "txd"), None)
            rx = next((c["pin"] for c in conns.get(nid, []) if c.get("slot") == slot and c.get("role") == "rxd"), None)
            if not (tx and rx):
                continue
            if prof["family"] == "esp32":
                port = "TWAI"
            else:
                port = next((n for n, c in (prof.get("cans") or {}).items() if tx in c["tx"] and rx in c["rx"]), None)
            if port:
                cans.append(f"{port}:{tx}:{rx}")
        if cans:
            e["VHAL_LINK_CAN"] = ";".join(cans)
        if e:
            env[nid] = e
    return out, errs, warns, env


def _system_links(kept, nodes, split):
    """Kiểm dây của system.json đã tách node -> (links, errors, warnings, env, infos)."""
    infos, conns = {}, {}
    for nd in nodes:
        nf = split[nd["id"]]
        info = _analyze(nf) if nf else {"board": None, "kind": None, "errors": ["không có file nào"], "files": 0,
                                        "connections": []}
        infos[nd["id"]] = info
        conns[nd["id"]] = info.get("connections") or []
    _, links, _, _ = _parse_system(kept["system.json"])
    lks, errs, warns, env = _resolve_links({k: {"board": v["board"]} for k, v in infos.items()}, links, conns)
    return lks, errs, warns, env, infos, conns


def _node_of(path, nodes):
    first = path.split("/", 1)[0] if "/" in path else None
    for nd in nodes:
        if nd["dir"] and first == nd["dir"]:
            return nd["id"]
    for nd in nodes:
        if nd["dir"] == "":
            return nd["id"]
    return None


def _split_nodes(kept, nodes):
    """-> ({node_id: {path: content}}, [file không thuộc node nào])."""
    out = {nd["id"]: {} for nd in nodes}
    stray = []
    dir_of = {nd["id"]: nd["dir"] for nd in nodes}
    for p, c in kept.items():
        if p in _ROOT_ONLY or re.fullmatch(r"README[^/]*\.md", p, re.I):
            continue
        nid = _node_of(p, nodes)
        if nid is None:
            stray.append(p)
            continue
        d = dir_of[nid]
        rel = p[len(d) + 1:] if d else p
        if rel.split("/")[-1] in _ROOT_ONLY:
            stray.append(p)          # scene.json/system.json trong thư mục node: bỏ qua
            continue
        out[nid][rel] = c
    return out, stray


def node_files(files, node):
    """File của một node (23.3), đã bỏ tiền tố dir. Dự án không có system.json chỉ có node 'main'."""
    kept, _, _ = normalize(files)
    if "system.json" not in kept:
        if node != "main":
            raise ProjectError(f"Dự án một board chỉ có node 'main' (không có '{node}')")
        return {p: c for p, c in kept.items() if p != "system.json"}
    nodes, _, errs, _ = _parse_system(kept["system.json"])
    if errs:
        raise ProjectError(errs[0])
    if node not in {nd["id"] for nd in nodes}:
        raise ProjectError(f"system.json không có node '{node}'")
    split, _ = _split_nodes(kept, nodes)
    if not split[node]:
        raise ProjectError(f"Node '{node}' không có file nào")
    if '"links"' in kept["system.json"]:        # G2: dây lỗi (chập, chân không có...) -> không Run được
        _, lerrs, _, _, _, _ = _system_links(kept, nodes, split)
        if lerrs:
            raise ProjectError(lerrs[0])
    return split[node]


def node_env(files, node):
    """Env G2 (24.3) của node: {"VHAL_LINKS": "PA9:9,...", "VHAL_LINK_UARTS": "USART1:PA9:PA10"}; {} nếu không có dây.
    Bridge gộp vào plan.env khi chạy node đó."""
    kept, _, _ = normalize(files)
    if "system.json" not in kept:
        return {}
    nodes, _, errs, _ = _parse_system(kept["system.json"])
    if errs:
        raise ProjectError(errs[0])
    split, _ = _split_nodes(kept, nodes)
    _, lerrs, _, env, _, _ = _system_links(kept, nodes, split)
    if lerrs:
        raise ProjectError(lerrs[0])
    out = dict(env.get(node, {}))
    infos = {nd["id"]: _analyze(split[nd["id"]]).get("board") if split[nd["id"]] else None for nd in nodes}
    _, _, renv = _radio_info(split, infos)       # G4a (27.2): VHAL_WIFI_MAC
    out.update(renv.get(node, {}))
    try:                                         # H1 (26.4): VHAL_POWER theo scene của cả dự án
        el = _electrical_kept(kept)
        nd = next((x for x in el["nodes"] if x["node"] == node), None)
        if nd and nd.get("env"):
            out.update(nd["env"])
    except (ProjectError, KeyError, TypeError, ValueError):
        pass
    return out


def system(files):
    """Cấu trúc dự án nhiều board (23.3). Không ném lỗi."""
    out = {"ok": False, "multi": False, "nodes": [], "links": [], "errors": [], "warnings": [], "scene": None,
           "electrical": None, "radio": {"nodes": []}, "wifi": None}
    try:
        kept, _, _ = normalize(files)
    except ProjectError as e:
        out["errors"].append(str(e))
        return out

    def _node_info(nd, nfiles):
        info = _analyze(nfiles) if nfiles else {"board": None, "kind": None, "errors": ["không có file nào"],
                                                "files": 0, "connections": []}
        errs = list(info["errors"])
        if not info["board"] and not errs:
            errs.append("không nhận ra board (thêm vhal.json có \"board\")")
        return dict(nd, files=info["files"], board=info["board"], kind=info["kind"], errors=errs), info

    if "system.json" not in kept:
        node, _ = _node_info({"id": "main", "name": "", "dir": ""}, kept)
        out.update(ok=True, nodes=[node])
        out["electrical"] = _electrical_kept(kept) if node["board"] else None
        if out["electrical"] and out["electrical"]["errors"]:
            node["errors"] += [e for e in out["electrical"]["errors"] if e not in node["errors"]]
        radio, rwarns, renv = _radio_info({"main": kept}, {"main": node["board"]})     # G4a (27.2)
        try:
            raw_wifi = parse_config(kept["vhal.json"]).get("wifi") if "vhal.json" in kept else None
        except ProjectError:
            raw_wifi = None
        wcfg, werrs, wwarns, winfo = _wifi_info(raw_wifi, {"main": kept}, {"main": node["board"]})   # G4b (28.2)
        out["wifi"] = wcfg
        node["errors"] += [e for e in werrs if e not in node["errors"]]
        out["warnings"] += wwarns
        node["ip"], node["wifi"] = winfo["main"]["ip"], winfo["main"]["wifi"]
        out["radio"] = radio
        out["warnings"] += rwarns
        rn = next((r for r in radio["nodes"] if r["node"] == "main"), None)
        node["mac"], node["radio"] = (rn["mac"], rn["uses_espnow"]) if rn else (None, False)
        node["env"] = {**node.get("env", {}), **renv.get("main", {})}
        return out
    out["multi"] = True
    nodes, links, errs, warns = _parse_system(kept["system.json"])
    out["errors"] += errs
    out["warnings"] += warns
    if errs:
        return out
    split, stray = _split_nodes(kept, nodes)
    if stray:
        out["warnings"].append(f"{len(stray)} file không thuộc board nào, bị bỏ qua: {', '.join(stray[:5])}")
    lks, lerrs, lwarns, env, infos, conns = _system_links(kept, nodes, split)
    for nd in nodes:
        info_node, _ = _node_info(nd, split[nd["id"]])
        info_node["env"] = env.get(nd["id"], {})
        out["nodes"].append(info_node)
    if "scene.json" in kept:
        out["scene"] = check_scene(kept["scene.json"], conns, [nd["id"] for nd in nodes])
    out["links"] = lks
    out["errors"] += lerrs
    out["warnings"] += lwarns
    out["ok"] = not lerrs
    radio, rwarns, renv = _radio_info(split, {n["id"]: n["board"] for n in out["nodes"]})   # G4a (27.2)
    try:
        raw_wifi = json.loads(kept["system.json"]).get("wifi")
    except (ValueError, AttributeError):
        raw_wifi = None
    wcfg, werrs, wwarns, winfo = _wifi_info(raw_wifi, split, {n["id"]: n["board"] for n in out["nodes"]})  # G4b
    out["wifi"] = wcfg
    out["errors"] += werrs
    out["warnings"] += wwarns
    for nd in out["nodes"]:
        nd["ip"], nd["wifi"] = winfo[nd["id"]]["ip"], winfo[nd["id"]]["wifi"]
    out["radio"] = radio
    out["warnings"] += rwarns
    for nd in out["nodes"]:
        rn = next((r for r in radio["nodes"] if r["node"] == nd["id"]), None)
        nd["mac"], nd["radio"] = (rn["mac"], rn["uses_espnow"]) if rn else (None, False)
        nd["env"] = {**nd.get("env", {}), **renv.get(nd["id"], {})}
    out["electrical"] = _electrical_kept(kept)          # H1 (26.3)
    for nd in out["electrical"]["nodes"]:
        tgt = next((x for x in out["nodes"] if x["id"] == nd["node"]), None)
        if tgt is not None and nd.get("env"):
            tgt["env"] = {**tgt.get("env", {}), **nd["env"]}
    for e in out["electrical"]["errors"]:
        nid = next((nd["id"] for nd in out["nodes"] if f" {nd['id']} " in f" {e} "), None)
        tgt = next((nd for nd in out["nodes"] if nd["id"] == nid), None)
        if tgt is not None and e not in tgt["errors"]:
            tgt["errors"].append(e)
        elif tgt is None and e not in out["errors"]:
            out["errors"].append(e)
    return out


def resolve_serial(profile, wiring, texts):
    """Serial Monitor nối UART nào (15.3) -> (tên UART | None, cảnh báo | None). Bỏ trống trong vhal.json:
    code khởi tạo đúng một UART thì dùng UART đó, không thì USART2 (ST-LINK VCP)."""
    uarts = SERIAL_UARTS.get(profile["family"])
    if wiring is None or not uarts:
        return None, None
    if wiring.get("serial"):
        return wiring["serial"], None
    found = sorted({m.group(1) for t in texts for m in _UART_INIT.finditer(t)} & set(uarts))
    if len(found) == 1 and found[0] != "USART2":
        return found[0], f"Serial Monitor nối {found[0]} (code chỉ dùng {found[0]})"
    return "USART2", None


def _pin_id(profile, name):
    if profile["family"] == "esp32":
        return int(name[4:])
    if profile["family"] == "avr":                       # M3: số chân Arduino (A0 = 14 / 54)
        return int(name[1:]) + (_avr_a0(profile) if name[0] == "A" else 0)
    if profile["family"] == "rp2":                       # M4: GP n -> n
        return int(name[2:])
    return (ord(name[1]) - ord("A")) * 16 + int(name[2:])


def wiring_env(profile, w):
    """Mã hóa đấu dây cho firmware/runner: VHAL_WIRING (định dạng nội bộ, C đọc được dễ).

    v=1;led=5,6;btn=45L,10;adc=0,1;buz=20;seg=4,16;i2c=1:24,25;oled=60;lm75=72;lcd=39;dht=42:22;
    servo=11;sr04=28,29;rgb=40,41,15:0  (chân = cổng*16+chân với STM32, số GPIO với ESP32; '-' = không có)
    """
    if w is None:
        return {}
    pid = lambda n: str(_ext_code(n) if ":" in n else _pin_id(profile, n))  # noqa: E731
    parts = ["v=1",
             "led=" + (",".join(pid(p) for p in w["leds"]) or "-"),
             "btn=" + (",".join(pid(b["pin"]) + {True: "L", False: "H", None: ""}[b["active_low"]]
                                for b in w["buttons"]) or "-"),
             "adc=" + (",".join(pid(p) for p in w["adc"]) or "-"),
             "buz=" + (pid(w["buzzer"]) if w["buzzer"] else "-"),
             "seg=" + (f"{pid(w['seg7']['clk'])},{pid(w['seg7']['dio'])}" if w["seg7"] else "-")]
    i = w["i2c"]
    if i:
        num = int(i["bus"][3]) if profile["family"] not in ("esp32", "avr") else 0
        parts.append(f"i2c={num}:{pid(i['scl'])},{pid(i['sda'])}")
        lcd = i["lcd1602"] if i["lcd1602"] is not None else i.get("lcd2004")
        for short, a in (("oled", i["oled"]), ("lm75", i["lm75"]), ("lcd", lcd)):
            parts.append(f"{short}=" + (str(a) if a is not None else "-"))
    else:
        parts += ["i2c=-", "oled=-", "lm75=-", "lcd=-"]
    for short, k in (("bme", "bme280"), ("bhl", "bh1750"), ("ads", "ads1115"), ("ina", "ina219")):   # P2a / P2b
        if (i or {}).get(k) is not None:
            parts.append(f"{short}={i[k]}")
    if (i or {}).get("mcp23017") is not None:                  # P2c (34.2): mcp=địa chỉ:INTA,INTB (-1 = không nối)
        mi = i.get("mcp_int") or {}
        parts.append(f"mcp={i['mcp23017']}:" + ",".join(pid(mi[k]) if mi.get(k) else "-1" for k in ("inta", "intb")))
    if (i or {}).get("pca9685") is not None:
        parts.append(f"pca={i['pca9685']}")
    rtc = (i or {}).get("ds3231")
    rtc7 = (i or {}).get("ds1307")     # F5: DS1307 dùng chung khe rtc, kèm rtck=1307
    if rtc is None and rtc7 is not None:
        rtc = rtc7
    d = w["dht"]
    parts.append("dht=" + (f"{pid(d['pin'])}:{11 if d['type'] == 'DHT11' else 22}" if d else "-"))
    parts.append("servo=" + (",".join(pid(p) for p in w["servo"]) or "-"))
    h = w["hcsr04"]
    parts.append("sr04=" + (f"{pid(h['trig'])},{pid(h['echo'])}" if h else "-"))
    c = w["rgb"]
    parts.append("rgb=" + (f"{pid(c['r'])},{pid(c['g'])},{pid(c['b'])}:{1 if c['common_anode'] else 0}" if c else "-"))
    # E4: chỉ thêm khi có, để chuỗi mặc định giữ nguyên (C so với VHAL_WIRING_DEFAULT)
    if rtc is not None:
        parts.append(f"rtc={rtc}")
    if rtc7 is not None and (i or {}).get("ds3231") is None:
        parts.append("rtck=1307")
    if i and i.get("lcd2004") is not None and i["lcd1602"] is None:
        parts.append("lcdr=4")
    if w.get("hx711"):
        parts.append("hx=" + "/".join(f"{pid(h['sck'])},{pid(h['dt'])},{float(h['scale'])!r},{h['offset']},{h['rate']}"
                                      for h in w["hx711"]))
    # F6 (21.2): -1 = chân không nối (en / sw tùy chọn)
    pz = lambda n: pid(n) if n else "-1"  # noqa: E731
    groups = (("mot", "motors", ("in1", "in2", "en")), ("stp", "steppers", ("in1", "in2", "in3", "in4")),
              ("sr", "sr595", ("ds", "shcp", "stcp")), ("enc", "encoders", ("clk", "dt", "sw")),
              ("joy", "joysticks", ("x", "y", "sw")))
    for short, key, roles in groups:
        els = [e for e in (w.get(key) or []) if e]
        if els:
            parts.append(f"{short}=" + "/".join(",".join(pz(e[r_]) for r_ in roles) for e in els))
    if w.get("keypad"):
        k = w["keypad"]
        parts.append("kp=" + ",".join(pz(x) for x in k["rows"]) + ":" + ",".join(pz(x) for x in k["cols"]))
    ow = w.get("onewire")                 # P3 (35.2): ow=chân:số cảm biến:pull-up module, ws=chân:số LED
    if ow:
        parts.append(f"ow={pid(ow['pin'])}:{ow['sensors']}:{1 if ow['pullup'] else 0}")
    ws = w.get("ws2812")
    if ws:
        parts.append(f"ws={pid(ws['pin'])}:{ws['count']}")
    sp = w.get("spi")                     # P4.0 (42.3): spi=bus:sck,miso,mosi:TÊN; m72=cs:count:TÊN; m38=cs:vref:TÊN
    if sp and sp.get("bus"):
        pz1 = lambda n: pid(n) if n else "-1"  # noqa: E731
        parts.append(f"spi={spi_bus_number(profile, sp['bus'])}:{pz1(sp['sck'])},{pz1(sp['miso'])},{pz1(sp['mosi'])}"
                     f":{sp['bus']}")
        if sp.get("max7219") and sp["max7219"]["cs"]:
            parts.append(f"m72={pid(sp['max7219']['cs'])}:{sp['max7219']['count']}:{sp['max7219']['cs']}")
        if sp.get("mcp3008") and sp["mcp3008"]["cs"]:
            parts.append(f"m38={pid(sp['mcp3008']['cs'])}:{sp['mcp3008']['vref_mv']}:{sp['mcp3008']['cs']}")
    uarts = SERIAL_UARTS.get(profile["family"], {})
    if w.get("serial") in uarts and w["serial"] != "USART2":
        parts.append(f"ser={uarts[w['serial']]}")
    env = {"VHAL_WIRING": ";".join(parts)}
    if profile["family"] == "rp2" and w.get("serial") in ("UART1", "USB"):   # M4: console Pico SDK
        env["VHAL_RP2_CONSOLE"] = w["serial"]
    return env


# --------------------------------------------------------------------------- Arduino .ino
_FUNC = re.compile(r"^([A-Za-z_][\w:<>,\s\*&]*?[\s\*&])([A-Za-z_]\w*)\s*\(([^;{}()]*(?:\([^()]*\)[^;{}()]*)*)\)\s*(const)?\s*$")


def ino_to_cpp(text, name="firmware.ino"):
    """Như arduino-builder: #include <Arduino.h> + prototype cho hàm định nghĩa ở mức ngoài cùng.

    `text` có thể là nhiều file .ino đã nối, mỗi file mở đầu bằng dòng `#line 1 "<tên>"`.
    """
    clean = re.sub(r"//[^\n]*|/\*.*?\*/", lambda m: re.sub(r"[^\n]", " ", m.group(0)), text, flags=re.S)
    clean = re.sub(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'', lambda m: " " * len(m.group(0)), clean)
    protos, first_def, depth, start = [], None, 0, 0

    def sig_start(a, b):
        """Vị trí đầu dòng đầu tiên (không trống, không phải #...) trong clean[a:b]."""
        pos = a
        for ln in clean[a:b].splitlines(keepends=True):
            if ln.strip() and not ln.lstrip().startswith("#"):
                return clean.rfind("\n", 0, pos + len(ln) - len(ln.lstrip())) + 1
            pos += len(ln)
        return a

    for i, ch in enumerate(clean):
        if ch == "{":
            if depth == 0:
                s0 = sig_start(start, i)
                lines = [x for x in clean[s0:i].splitlines() if not x.strip().startswith("#")]
                sig = " ".join(" ".join(lines).split())
                m = _FUNC.match(sig)
                if m and m.group(2) not in ("if", "while", "for", "switch") and "=" not in m.group(3) \
                        and not sig.startswith(("struct", "class", "enum", "union", "namespace", "template")):
                    proto = f"{m.group(1).strip()} {m.group(2)}({m.group(3).strip()}){' const' if m.group(4) else ''};"
                    if proto not in protos:
                        protos.append(proto)
                    if first_def is None:
                        first_def = s0
            depth += 1
        elif ch == "}":
            depth = max(0, depth - 1)
            if depth == 0:
                start = i + 1
        elif ch == ";" and depth == 0:
            start = i + 1
    first_def = first_def or 0
    # #line sau khối prototype: tìm file + dòng gốc của vị trí first_def
    cur_name, base = name, 0
    for m in re.finditer(r'^#line 1 "([^"]+)"\n', text[:first_def], flags=re.M):
        cur_name, base = m.group(1), m.end()
    line_no = text.count("\n", base, first_def) + 1
    head = text[:first_def]
    if not head.startswith("#line"):
        head = f'#line 1 "{name}"\n' + head
    return ('#include <Arduino.h>\n%s\n%s\n#line %d "%s"\n%s'
            % (head, "\n".join(protos), line_no, cur_name, text[first_def:]))


def merge_ino(kept, root_name=""):
    """Gộp mọi .ino (cùng thư mục với file chính) theo luật Arduino IDE -> (tên file sinh, nội dung)."""
    inos = sorted(p for p in kept if _ext(p) == ".ino")
    if not inos:
        return None, None
    main = next((p for p in inos if posixpath.splitext(posixpath.basename(p))[0] == root_name), None) \
        or next((p for p in inos if re.search(r"\bvoid\s+setup\s*\(", kept[p])), inos[0])
    folder = posixpath.dirname(main)
    group = [main] + [p for p in inos if p != main and posixpath.dirname(p) == folder]
    text = "".join(f'#line 1 "{p}"\n{kept[p]}' + ("" if kept[p].endswith("\n") else "\n") for p in group)
    gen = posixpath.join(folder, posixpath.splitext(posixpath.basename(main))[0] + ".ino.cpp")
    return gen, ino_to_cpp(text, main)


# --------------------------------------------------------------------------- thư viện Arduino (13.7)
import os  # noqa: E402

LIB_SKIP_DIRS = {"examples", "example", "extras", "test", "tests", "docs", "doc", ".git", ".github"}
_INCLUDE = re.compile(r'^[ \t]*#[ \t]*include[ \t]*[<"]([^>"]+)[>"]', re.M)
_LIB_INDEX = None


def libs_root():
    return Path(os.environ.get("VHAL_ARDUINO_LIBS", r"C:\vhal-tools\arduino-libs"))


def _lib_src(d):
    """Thư mục mã nguồn của thư viện (định dạng 1.5: src/, cũ: gốc)."""
    return d / "src" if (d / "src").is_dir() else d


def _lib_files(src):
    out = []
    for p in sorted(src.rglob("*")):
        rel = p.relative_to(src).parts
        if p.is_file() and not any(x.lower() in LIB_SKIP_DIRS for x in rel[:-1]):
            out.append(p)
    return out


def library_index():
    """{tên header: {"name", "src", "files"}} của mọi thư viện trong libs_root()."""
    global _LIB_INDEX
    if _LIB_INDEX is None:
        idx = {}
        root = libs_root()
        for d in sorted(root.iterdir()) if root.is_dir() else []:
            if not d.is_dir() or not (d / "library.properties").exists():
                continue
            props = dict(re.findall(r"^\s*([\w.]+)\s*=\s*(.*?)\s*$",
                                    (d / "library.properties").read_text(encoding="utf-8", errors="replace"), re.M))
            src = _lib_src(d)
            files = _lib_files(src)
            info = {"name": props.get("name", d.name), "src": src, "files": files}
            for f in files:
                if f.suffix.lower() in HEADER_EXT and f.parent == src:
                    idx.setdefault(f.name, info)
        _LIB_INDEX = idx
    return _LIB_INDEX


def _board_headers(profile):
    """Header board tự cung cấp (shim Arduino ở Mô phỏng nhanh: Arduino.h, Wire.h, DHT.h...)."""
    out = set()
    for d in profile.get("include_dirs", []):
        p = CRUNTIME / d
        if p.is_dir():
            out.update(x.name for x in p.iterdir() if x.suffix.lower() in HEADER_EXT)
    return out


def resolve_libraries(profile, texts, project_headers, engine):
    """Thư viện cần cho các #include trong `texts` (lần cả phụ thuộc). -> [info] theo thứ tự phát hiện."""
    if profile["lang"] != "cpp":
        return []
    idx = library_index()
    provided = set(project_headers)
    if engine == "native":
        provided |= _board_headers(profile)
    queue = [h for t in texts for h in _INCLUDE.findall(t)]
    seen, out = set(), []
    while queue:
        base = queue.pop(0).replace("\\", "/").rsplit("/", 1)[-1]
        if base in seen or base in provided:
            continue
        seen.add(base)
        info = idx.get(base)
        if info is None or info in out:
            continue
        out.append(info)
        for f in info["files"]:
            if f.suffix.lower() in HEADER_EXT | {".c", ".cpp"}:
                queue += _INCLUDE.findall(f.read_text(encoding="utf-8", errors="replace"))
    return out


# --------------------------------------------------------------------------- plan
def _compile_set(kept, kind, profile):
    """-> (danh sách nguồn .c/.cpp, ignored thêm)."""
    out, ign = [], []
    for p in sorted(kept):
        ext = _ext(p)
        if ext not in (".c", ".cpp"):
            continue
        dirs = p.split("/")[:-1]
        if any(d.lower() in NO_COMPILE_DIRS for d in dirs):
            ign.append({"path": p, "reason": "ví dụ/kiểm thử trong thư viện, không biên dịch"})
            continue
        if profile["family"] in STM32_FAMILIES and STM32_SKIP.search(p):
            ign.append({"path": p, "reason": "đã có sẵn trong runtime (clock/syscalls)"})
            continue
        if kind == "platformio" and dirs and dirs[0] not in ("src", "lib", "include"):
            ign.append({"path": p, "reason": "PlatformIO chỉ biên dịch src/ và lib/"})
            continue
        if kind == "idf" and dirs and dirs[0] not in ("main", "components"):
            ign.append({"path": p, "reason": "ESP-IDF chỉ biên dịch main/ và components/"})
            continue
        out.append(p)
    return out, ign


def _include_dirs(kept):
    dirs = sorted({posixpath.dirname(p) for p in kept if _ext(p) in HEADER_EXT})
    dirs = [d for d in dirs if not any(x.lower() in NO_COMPILE_DIRS for x in d.split("/"))]
    if "" not in dirs:
        dirs.insert(0, "")         # gốc dự án luôn có (#include "x.h" cạnh file chính)
    return ["." if d == "" else d for d in dirs]


def _force_include(profile, lang):
    fi = list(profile.get("force_include", []))
    if lang == "c":
        fi = [h for h in fi if h != "Arduino.h"]
    return fi


def analyze(files, board_hint=None):
    """Phân tích nhanh (không biên dịch). Không ném lỗi: lỗi nằm trong 'errors'.
    H1 (26.3): dự án một board có thêm 'electrical' (bản node 'main'); nhiều board xem system()['electrical'].
    M3 (38.3): board_hint = board đang chọn ở UI; analysis/plan/H1 dùng chung board hiệu lực ('board')."""
    out = _analyze(files, board_hint)
    out["electrical"] = None
    try:
        kept, _, _ = normalize(files)
    except ProjectError:
        return out
    if "system.json" not in kept and out["board"]:
        el = _electrical_kept(kept)
        out["electrical"] = el["nodes"][0] if el["nodes"] else None
        if el["errors"]:
            out["errors"] += el["errors"]
    return out


def _effective_board(kind, detected, why, cfg_board, hint, kept):
    """M3 (38.3): thứ tự vhal.json -> sketch.yaml / platformio (board cụ thể) -> dấu hiệu họ AVR -> board_hint.
    -> (board, lý do, [ghi chú {code, message}])."""
    notes = []
    hint_ok = hint if hint in boards() else None
    hint_avr = hint_ok is not None and board_profile(hint_ok)["family"] == "avr"
    if cfg_board:
        if detected not in (None, AVR_FAMILY, RP2_SDK, RP2_ARDUINO, cfg_board) and \
                ((kind in ("arduino", "platformio") and ("fqbn" in why or "platformio" in why))
                 or "PICO_BOARD" in why or "PICO_PLATFORM" in why                # M4: CMake chỉ rõ board
                or (kind == "cubemx" and why.startswith("Mcu "))):               # M5 (40.3): .ioc chỉ rõ chip
            notes.append({"code": "board_conflict", "message": f"vhal.json chọn {cfg_board} nhưng {why} — dùng vhal.json"})
        return cfg_board, "vhal.json: board", notes
    if detected is None and kind == "arduino" and why.startswith(("sketch.y")) and "nhiều profile" in why:
        notes.append({"code": "board_ambiguous", "message": why})
    if detected == AVR_FAMILY:
        if hint_avr:
            return hint_ok, f"{why}; giữ board đang chọn {hint_ok}", notes
        notes.append({"code": "board_guess", "message": f"{why}: đoán Arduino Uno R3 — đổi board nếu bạn dùng Nano/Mega"})
        return "uno_r3", why, notes
    if detected in (RP2_SDK, RP2_ARDUINO):            # M4 (39.3): chỉ đủ họ Pico
        want = "pico_sdk" if detected == RP2_SDK else "arduino"
        hp = board_profile(hint_ok) if hint_ok else None
        if hp and hp["family"] == "rp2":
            if hp.get("framework") == want:
                return hint_ok, f"{why}; giữ board đang chọn {hint_ok}", notes
            same = ("pico2" if hp.get("chip") == "rp2350" else "pico") + ("_sdk" if want == "pico_sdk" else "_arduino")
            notes.append({"code": "board_conflict",
                          "message": f"{why} nhưng board đang chọn là {hint_ok} — dùng {same} (cùng chip, đúng framework)"})
            return same, why, notes
        guess = "pico_sdk" if want == "pico_sdk" else "pico_arduino"
        notes.append({"code": "board_guess", "message": f"{why}: đoán Raspberry Pi Pico (RP2040) — đổi sang Pico 2 nếu bạn dùng RP2350"})
        return guess, why, notes
    if detected == "nucleo_g431rb" and "không phân biệt" in why:          # M5 (40.3): header G4 chỉ đủ họ
        if hint_ok and board_profile(hint_ok)["family"] == "stm32g4":
            return hint_ok, f"{why}; giữ board đang chọn {hint_ok}", notes
        notes.append({"code": "board_guess", "message": f"{why}: đoán NUCLEO-G431RB — đổi sang G474RE nếu bạn dùng G474"})
        return detected, why, notes
    if kind == "arduino" and detected == "esp32_arduino" and why == "có file .ino" and hint_ok:
        prof = board_profile(hint_ok)
        if prof.get("lang") == "cpp" and prof.get("framework", "arduino") == "arduino" and prof["family"] in ("esp32", "avr", "rp2"):
            return hint_ok, f"có file .ino; giữ board đang chọn {hint_ok}", notes
        if prof["family"] == "rp2":                    # M4: .ino + đang chọn Pico SDK -> bản Arduino cùng chip
            same = "pico2_arduino" if prof.get("chip") == "rp2350" else "pico_arduino"
            notes.append({"code": "board_conflict", "message": f"có file .ino nhưng {hint_ok} là Pico SDK — dùng {same}"})
            return same, f"có file .ino; dùng {same}", notes
    if detected == "esp32_idf" and "app_main" in why and hint_ok:   # M2: app_main() chỉ đoán họ ESP32 → giữ S3/C3 IDF đang chọn
        prof = board_profile(hint_ok)
        if prof["family"] == "esp32" and prof.get("framework") == "idf":
            return hint_ok, f"{why}; giữ board đang chọn {hint_ok}", notes
    if detected is None and hint_ok and kind in ("arduino", "single", "files"):
        return hint_ok, f"{why}; dùng board đang chọn {hint_ok}", notes
    return detected, why, notes


def _analyze(files, board_hint=None):
    out = {"kind": None, "board": None, "board_reason": "", "config": None, "errors": [], "files": 0, "ignored": [],
           "issues": [], "connections": [], "scene": None, "board_notes": []}
    try:
        kept, ignored, root_name = normalize(files)
    except ProjectError as e:
        out["errors"].append(str(e))
        return out
    out["files"], out["ignored"], out["root"] = len(kept), ignored, root_name
    kind, board, why = detect(kept)
    out.update(kind=kind, board=board, board_reason=why)
    cfg_board = None
    if "vhal.json" in kept:
        try:
            cfg = parse_config(kept["vhal.json"])
            out["config"] = cfg
            cfg_board = cfg.get("board")
        except ProjectError as e:
            out["errors"].append(str(e))
    out["board"], out["board_reason"], out["board_notes"] = _effective_board(kind, board, why, cfg_board, board_hint, kept)
    profile = None
    if out["board"] and not out["errors"]:
        try:
            profile = board_profile(out["board"])
        except ProjectError as e:
            out["errors"].append(str(e))
    if profile is not None:
        chk = _Check()     # 16.3: mọi lỗi có cấu trúc + dây; errors (chuỗi) giữ lỗi đầu như trước
        _resolve(profile, (out["config"] or {}).get("wiring"), chk)
        out["issues"], out["connections"] = chk.issues, chk.connections
        if chk.errors():
            out["errors"].append(chk.errors()[0])
    if "scene.json" in kept:   # 16.4: chỉ cảnh báo, không bao giờ chặn build
        generic = profile is not None and profile.get("wiring") is None
        out["scene"] = check_scene(kept["scene.json"], None if profile is None or generic else out["connections"])
        if generic:
            out["scene"]["warnings"].append("Board generic không dùng scene.json (linh kiện cố định)")
    return out


def plan(board, files, engine="native"):
    """Kế hoạch build + chạy cho `board` (13.3). Lỗi -> ProjectError."""
    profile = board_profile(board)
    kept, ignored, root_name = normalize(files)
    kind, _, _ = detect(kept)
    cfg = parse_config(kept["vhal.json"]) if "vhal.json" in kept else {}
    warnings = []
    if cfg.get("board") and cfg["board"] != board:
        warnings.append(f"vhal.json ghi board {cfg['board']} nhưng đang build cho {board}")
    wiring, w = resolve_wiring(profile, cfg.get("wiring"))
    warnings += w

    generated, units = {}, []
    srcs, ign = _compile_set(kept, kind, profile)
    ignored += ign
    inos = [p for p in kept if _ext(p) == ".ino"]
    if inos:
        if profile["lang"] != "cpp":
            raise ProjectError(f"File .ino là sketch Arduino, nhưng board {board} không phải Arduino "
                               "(chọn board esp32_arduino)")
        gen, text = merge_ino(kept, root_name)
        generated[gen] = text
        units.append({"path": gen, "lang": "cpp", "user": True, "force_include": _force_include(profile, "cpp")})
        main_dir = posixpath.dirname(gen)
        for p in inos:
            if posixpath.dirname(p) != main_dir:
                ignored.append({"path": p, "reason": ".ino ngoài thư mục sketch chính"})
    for p in srcs:
        lang = "cpp" if _ext(p) == ".cpp" else "c"
        units.append({"path": p, "lang": lang, "user": True, "force_include": _force_include(profile, lang)})
    if not units:
        raise ProjectError("Không có file nguồn nào để biên dịch (.c / .cpp / .ino)")

    # Thư viện Arduino (13.7): theo #include, thư viện trong dự án được ưu tiên
    project_headers = {posixpath.basename(p) for p in kept if _ext(p) in HEADER_EXT}
    texts = [kept[u["path"]] if u["path"] in kept else generated[u["path"]] for u in units]
    texts += [c for p, c in kept.items() if _ext(p) in HEADER_EXT]
    libs = resolve_libraries(profile, texts, project_headers, engine)
    lib_dirs = []
    for lib in libs:
        lib_dirs.append(str(lib["src"]))
        for f in lib["files"]:
            if f.suffix.lower() in (".c", ".cpp"):
                lang = "cpp" if f.suffix.lower() == ".cpp" else "c"
                units.append({"path": str(f), "lang": lang, "user": False, "force_include": [],
                              "library": lib["name"]})
    if profile["family"] in STM32_FAMILIES and not any(re.search(r"\bint\s+main\s*\(", kept.get(u["path"], ""))
                                                  for u in units):
        warnings.append("Không thấy hàm main() trong dự án STM32")
    serial, why = resolve_serial(profile, wiring, texts)
    if wiring is not None and serial:
        wiring = {**wiring, "serial": serial}
    if why:
        warnings.append(why)
    if profile["family"] == "rp2" and wiring is not None and profile.get("framework") == "pico_sdk" \
            and cmake_stdio_usb(kept) and wiring.get("serial") in (None, "UART0"):
        wiring = {**wiring, "serial": "USB"}        # M4: pico_enable_stdio_usb(t 1) -> console USB
        warnings.append("CMakeLists.txt bật stdio USB (pico_enable_stdio_usb): Serial Monitor nối console USB")
    if profile["family"] == "rp2":                  # M4 (39.1): core1 không chạy
        for path, txt in kept.items():               # file gốc (.ino chưa đổi tên) để số dòng đúng
            if _ext(path) not in (".c", ".cpp", ".ino", ".cc", ".cxx"):
                continue
            m = re.search(r"\bmulticore_launch_core1\s*\(|\bvoid\s+(?:setup1|loop1)\s*\(", txt)
            if m:
                line = txt.count("\n", 0, m.start()) + 1
                warnings.append(f"{path}:{line}: core1 KHÔNG chạy trong Mô phỏng nhanh M4 "
                                "(multicore_launch_core1 / setup1 / loop1 bị bỏ qua) [rp2_core1_unsupported]")

    return {
        "board": board,
        "kind": kind,
        "root": root_name,
        "units": units,
        "generated": generated,
        "include_dirs": _include_dirs({**kept, **generated}) + lib_dirs,
        "defines": [],
        "ignored": ignored,
        "warnings": warnings,
        "wiring": wiring,
        "env": {**wiring_env(profile, wiring), **_power_env_single(kept),
                **({"VHAL_WIFI_MAC": node_macs(["main"])["main"]} if profile["family"] == "esp32" else {})},
        "libraries": [lib["name"] for lib in libs],
        "files": kept,
    }


def files_from_code(board, code, wiring=None):
    """`"code": "..."` (9.3) -> dự án một file. Board Arduino (lang cpp) dùng tên .ino để được
    tự sinh prototype như Arduino IDE (13.4); board khác dùng user_file trong boards.json.
    wiring: đấu dây riêng của lab (lab.json -> wiring, 15.8) -> thêm vhal.json."""
    profile = board_profile(board)
    name = "firmware.ino" if profile["lang"] == "cpp" else profile["user_file"]
    files = [{"path": name, "content": code}]
    # M6 (41.10): luôn ghi board vào vhal.json — code chỉ `#include "main.h"` thì config_report/analyze
    # không đoán được họ chip (VD H563 bị hiểu thành F446 mặc định ở config_status khi /api/run).
    meta = {"board": board}
    if wiring:
        meta["wiring"] = wiring
    files.append({"path": "vhal.json", "content": json.dumps(meta, ensure_ascii=False)})
    return files


def write_project(plan_, directory):
    """Ghi file dự án (đã bỏ gốc chung) + file sinh vào `directory` (đường dẫn ASCII)."""
    d = Path(directory)
    for p, c in {**plan_["files"], **plan_["generated"]}.items():
        f = d / p
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(c.encode("utf-8"))
    return d


# =========================================================================== H1: kiểm điện + báo cáo khả thi (26)
# Số liệu điển hình theo datasheet và module phổ biến. Mọi kết quả là ƯỚC LƯỢNG (26.1).
# `ma`: dòng part lấy từ đường nguồn của nó (idle / on / peak). `out`: chân ra và mức ("vcc" theo nguồn module,
# "3v3" có ổn áp trên module). `pullup`: chân có điện trở kéo lên VCC module. `vih`: ngưỡng mức cao của ngõ vào
# (≤ 1: tỉ lệ VCC, > 1: volt). `pin_ma`: dòng chân chip cấp khi chân bật. `by`: ghi đè theo prop (dht type, chip).
# Phải khớp bảng C k_elec trong src/vhal_power.c (check_project t_h1 so hai bảng).
ELEC_VERSION = 1
ESTIMATE_NOTE = ("Số liệu là ước lượng theo datasheet và các module phổ biến (giá trị điển hình), không phải đo "
                 "mạch thật. Module cùng tên của hãng khác có thể khác: kiểm lại datasheet của module bạn mua.")


def _e(vcc=None, idle=0.0, on=None, peak=None, when="always", out=None, pullup=(), vih=None, pin_ma=None,
       note=None, by=None):
    on = idle if on is None else on
    d = {"vcc": list(vcc) if vcc else None, "ma": {"idle": idle, "on": on, "peak": on if peak is None else peak},
         "on": when, "out": dict(out or {}), "pullup": list(pullup), "vih": dict(vih or {}),
         "pin_ma": dict(pin_ma or {})}
    if note:
        d["note"] = note
    if by:
        d["by"] = by
    return d


_ANALOG_MOD = dict(vcc=(3.3, 5.5), idle=5, out={"pin": "vcc"})
_I2C_PU = ("sda", "scl")
ELEC = {
    "led": _e(when="pin_high", pin_ma={"pin": 4}, note="giả định có điện trở 330 Ω nối tiếp"),
    "button": _e(),
    "pot": _e(vcc=(1.8, 5.5), idle=0.5, out={"pin": "vcc"}, note="biến trở 10 kΩ: dòng = VCC / 10 kΩ"),
    "servo": _e(vcc=(4.8, 6.0), idle=10, on=250, peak=650, when="moving",
                note="Servo SG90 dưới 4,8 V quay yếu, giật hoặc không giữ được góc"),
    "hx711": _e(vcc=(2.6, 5.5), idle=1.5, out={"dt": "vcc"}, vih={"sck": 0.7}),
    "buzzer": _e(when="tone", pin_ma={"pin": 20}, note="còi thụ động nối thẳng chân chip"),
    "seg7": _e(vcc=(3.3, 5.5), idle=3, on=80, peak=80, when="lit", pullup=("clk", "dio"), vih={"clk": 0.7, "dio": 0.7}),
    "dht": _e(vcc=(3.3, 6.0), idle=0.1, on=1.5, peak=2.5, out={"pin": "vcc"},
              by={"type": {"DHT11": {"vcc": [3.3, 5.5]}}}),
    "hcsr04": _e(vcc=(4.5, 5.5), idle=2, on=15, peak=15, out={"echo": "vcc"},
                 note="HC-SR04 dưới 4,5 V đo sai hoặc không trả ECHO"),
    "rgb": _e(when="pin_high", pin_ma={"r": 4, "g": 4, "b": 4}, note="giả định có điện trở 330 Ω mỗi kênh"),
    "oled": _e(vcc=(3.3, 5.5), idle=10, on=20, peak=30, note="module có ổn áp; điện trở kéo lên I2C tùy module"),
    "lm75": _e(vcc=(2.8, 5.5), idle=0.3, peak=1, pullup=_I2C_PU),
    "lcd1602": _e(vcc=(4.5, 5.5), idle=25, peak=30, pullup=_I2C_PU,
                  note="LCD 1602 (HD44780) ở 3,3 V chữ rất mờ hoặc không hiện"),
    "ds3231": _e(vcc=(2.3, 5.5), idle=2, peak=3, pullup=_I2C_PU),
    "pir": _e(vcc=(4.5, 20.0), idle=0.05, peak=0.1, out={"pin": "3v3"},
              note="HC-SR501 có ổn áp 3,3 V trên module: cấp dưới 4,5 V thì không chạy"),
    "line": _e(vcc=(3.3, 5.5), idle=20, peak=25, out={"pin": "vcc"}),
    "obstacle": _e(vcc=(3.3, 5.5), idle=20, peak=25, out={"pin": "vcc"}),
    "reed": _e(),
    "ldr": _e(**_ANALOG_MOD),
    "soil": _e(**_ANALOG_MOD),
    "mq2": _e(vcc=(4.9, 5.1), idle=150, peak=160, out={"pin": "vcc"},
              note="MQ-2 cần sưởi 5 V: cấp thấp hơn thì đọc sai nồng độ"),
    "rain": _e(**_ANALOG_MOD),
    "relay": _e(vcc=(4.5, 6.0), idle=2, on=72, peak=75, when="pin_high", vih={"pin": 0.8}, pin_ma={"pin": 1},
                note="relay 5 V dưới 4,5 V không hút (cuộn dây chịu tối đa khoảng 120 %, 6 V)"),
    "lcd2004": _e(vcc=(4.5, 5.5), idle=35, peak=40, pullup=_I2C_PU,
                  note="LCD 2004 (HD44780) ở 3,3 V chữ rất mờ hoặc không hiện"),
    "ds1307": _e(vcc=(4.5, 5.5), idle=1.5, peak=2, pullup=_I2C_PU, note="DS1307 dưới 4,5 V không chạy"),
    "motor": _e(vcc=(4.5, 7.0), idle=36, on=236, peak=1036, when="running",
                note="L298N sụt khoảng 2 V: cấp 5 V thì động cơ chỉ nhận khoảng 3 V"),
    "stepper": _e(vcc=(4.5, 5.5), idle=0, on=240, peak=260, when="moving"),
    "sr595": _e(vcc=(2.0, 6.0), idle=1, on=41, peak=41, when="lit", vih={"ds": 0.7, "shcp": 0.7, "stcp": 0.7}),
    "encoder": _e(vcc=(3.3, 5.5), idle=0.5, peak=1, pullup=("clk", "dt")),
    "keypad": _e(),
    # P1 (31.2)
    "limit_switch": _e(note="công tắc NO–COM không có điện trở kéo lên: bật pull-up trong code"),
    "hall_a3144": _e(vcc=(3.3, 5.5), idle=4, peak=4, pullup=("pin",), note="module KY-003 có điện trở kéo lên 10 kΩ"),
    "vibration_sw420": _e(vcc=(3.3, 5.5), idle=5, peak=5, out={"pin": "vcc"}),
    "tilt": _e(note="SW-520D chỉ là tiếp điểm: bật pull-up trong code"),
    # P2a (32.2): GY-BME280 có ổn áp + kéo lên 3,3 V; GY-302 kéo lên VCC
    "bme280": _e(vcc=(3.3, 5.5), idle=1, peak=1, out={"sda": "3v3", "scl": "3v3"},
                 note="module GY-BME280 có ổn áp 3,3 V và điện trở kéo lên I2C về 3,3 V"),
    "ads1115": _e(vcc=(2.0, 5.5), idle=0.2, peak=0.3, pullup=_I2C_PU,          # P2b (33.2)
                  note="module ADS1115: điện trở kéo lên I2C nối VCC của module"),
    "ina219": _e(vcc=(3.0, 5.5), idle=1, peak=1, pullup=_I2C_PU,
                 note="module INA219: điện trở kéo lên I2C nối VCC; shunt 0,1 Ω (R100)"),
    "mcp23017": _e(vcc=(1.8, 5.5), idle=1, peak=1, pullup=_I2C_PU,           # P2c (34.5)
                   note="module MCP23017: điện trở kéo lên I2C nối VCC; mỗi chân tối đa 25 mA, tổng 125 mA"),
    "pca9685": _e(vcc=(2.3, 5.5), idle=6, peak=10, pullup=_I2C_PU,
                  note="module PCA9685: VCC cho chip logic, V+ chỉ cấp cho servo/LED ở các cổng ra"),
    "bh1750": _e(vcc=(3.0, 5.5), idle=0.2, peak=0.2, pullup=_I2C_PU,
                 note="module GY-302: điện trở kéo lên I2C nối VCC của module"),
    "joystick": _e(vcc=(1.8, 5.5), idle=1.0, out={"x": "vcc", "y": "vcc"},
                   note="hai biến trở 10 kΩ: dòng = 2 × VCC / 10 kΩ"),
    # P3 (35.2): dòng nhân theo số cảm biến / số LED ở _node_power_model
    "ds18b20": _e(vcc=(3.0, 5.5), idle=0.001, on=1.5, peak=1.5, pullup=("pin",),
                  note="DS18B20: 1,5 mA khi chuyển đổi (mỗi cảm biến); module có điện trở kéo lên 4,7 kΩ về VCC",
                  by={"pullup": {"False": {"pullup": []}}}),
    "ws2812": _e(vcc=(3.5, 5.3), idle=1, on=20, peak=60, vih={"pin": 0.7},
                 note="WS2812B: tới 60 mA/LED khi trắng sáng tối đa; DIN cần mức cao ≥ 0,7 × VDD"),
    # P4.0 (42.3): dòng MAX7219 nhân theo count ở _node_power_model; VIH 3,5 V @5 V = 0,7 × VCC
    "max7219": _e(vcc=(4.0, 5.5), idle=8, on=100, peak=330, vih={"din": 0.7, "clk": 0.7, "cs": 0.7},
                  note="MAX7219 (ISET 10 kΩ): tới ~330 mA/module khi sáng hết, độ sáng tối đa; DIN/CLK/CS cần mức cao "
                       "≥ 3,5 V khi VCC 5 V — MCU 3,3 V thường vẫn chạy nhưng không đảm bảo"),
    "mcp3008": _e(vcc=(2.7, 5.5), idle=0.5, peak=0.5, out={"dout": "vcc"},
                  note="MCP3008: DOUT ra mức VDD; VREF ≤ VDD; tần số SCK tối đa 3,6 MHz @5 V, 1,35 MHz @2,7 V"),
    "can_xcvr": _e(vcc=(3.0, 3.6), idle=10, on=17, peak=20, out={"rxd": "vcc"},
                   by={"chip": {"tja1050": {"vcc": [4.75, 5.25], "ma": {"idle": 10, "on": 70, "peak": 75},
                                            "vih": {"txd": 0.7}}}}),
}
BATTERIES = {
    "aa4": {"name": "4×AA", "v": [4.4, 6.4], "mah": 2000},
    "aa6": {"name": "6×AA", "v": [6.6, 9.6], "mah": 2000},
    "liion1s": {"name": "Li-ion 1S", "v": [3.0, 4.2], "mah": 2000},
    "liion2s": {"name": "Li-ion 2S", "v": [6.0, 8.4], "mah": 2000},
    "9v": {"name": "pin 9 V", "v": [6.5, 9.6], "mah": 500},
    "lipo1s": {"name": "LiPo 1S", "v": [3.0, 4.2], "mah": 1000},
}
POWER_SOURCES = ("usb", "battery", "adapter", "link")
_LEVEL_ORDER = {"danger": 0, "error": 0, "warning": 1, "info": 2}


def _check_power_cfg(pw):
    """vhal.json -> power (26.2): kiểm cấu trúc (chân có trong board không thì kiểm trong electrical)."""
    if not isinstance(pw, dict):
        raise ProjectError('vhal.json: "power" phải là object {"source": ...}')
    extra = set(pw) - {"source", "pin", "battery", "v"}
    if extra:
        raise ProjectError(f"vhal.json power: khóa lạ {', '.join(sorted(extra))}")
    src = pw.get("source", "usb")
    if src not in POWER_SOURCES:
        raise ProjectError(f"vhal.json power.source phải là {', '.join(POWER_SOURCES)} (nhận {src!r})")
    if src in ("battery", "adapter") and not isinstance(pw.get("pin"), str):
        raise ProjectError(f"vhal.json power: nguồn {src} cần \"pin\" (chân cắm, VD \"VIN\")")
    if src == "battery":
        b = pw.get("battery")
        if not isinstance(b, dict) or b.get("kind") not in BATTERIES:
            raise ProjectError(f"vhal.json power.battery.kind phải là {', '.join(BATTERIES)}")
        mah = b.get("mah")
        if mah is not None and (isinstance(mah, bool) or not isinstance(mah, (int, float)) or not 10 <= mah <= 100000):
            raise ProjectError("vhal.json power.battery.mah phải là số 10–100000")
    if src == "adapter":
        v = pw.get("v")
        if isinstance(v, bool) or not isinstance(v, (int, float)) or not 1 <= v <= 30:
            raise ProjectError("vhal.json power.v (điện áp adapter) phải là số 1–30 V")


def part_elec(type_, props=None):
    """Dữ liệu điện của một part sau khi áp `by` theo prop (VD dht type, can chip). None nếu không có."""
    e = ELEC.get(type_)
    if e is None:
        return None
    e = json.loads(json.dumps(e))
    for prop, table in (e.pop("by", None) or {}).items():
        val = (props or {}).get(prop)
        if val is not None and str(val) in table:
            for k, v in table[str(val)].items():
                e[k] = v
    return e


def _fmt(x):
    """Số kiểu Việt: 4,5 — bỏ phần thập phân thừa."""
    if x is None:
        return "?"
    s = f"{x:.2f}".rstrip("0").rstrip(".") if isinstance(x, float) and not float(x).is_integer() else str(int(round(x)))
    return s.replace(".", ",")


def _vr(v):
    return f"{_fmt(v[0])}–{_fmt(v[1])} V" if v[0] != v[1] else f"{_fmt(v[0])} V"


def _default_type(slot):
    key = slot.split(".")[0]
    if key in ("i2c", "spi"):                  # P4.0: spi.<type>
        return slot.split(".", 1)[1]
    first = {"leds": "led", "buttons": "button", "adc": "pot", "servo": "servo", "hx711": "hx711",
             "motors": "motor", "steppers": "stepper", "sr595": "sr595", "encoders": "encoder", "can": "can_xcvr",
             "joysticks": "joystick", "onewire": "ds18b20"}
    return first.get(key, key)


def _slot_props(r, slot):
    """Prop của slot từ wiring đã phân giải (dht type, rgb common_anode, can chip)."""
    key, _, idx = slot.partition(".")
    v = (r or {}).get(key)
    if key == "i2c":
        return {}
    if key == "spi":                           # P4.0: prop của thiết bị (count, vref_mv)
        d = (v or {}).get(idx)
        return d if isinstance(d, dict) else {}
    if isinstance(v, list):
        try:
            v = v[int(idx)]
        except (ValueError, IndexError):
            v = None
    return v if isinstance(v, dict) else {}


class _Items:
    def __init__(self):
        self.items, self._seen = [], set()

    def add(self, level, code, node, message, why="", fix="", slot=None, pin=None):
        # P1 (31.2): quá áp kiểm trên TỪNG chân (VRx và VRy của joystick cùng slot)
        key = (code, node, slot, pin if slot is None or code in ("overvolt_pin", "no_pullup") else None)
        if key in self._seen:
            return
        self._seen.add(key)
        it = {"level": level, "code": code, "node": node, "message": message, "why": why, "fix": fix}
        if slot is not None:
            it["slot"] = slot
        if pin is not None:
            it["pin"] = pin
        self.items.append(it)


def _node_power_model(node, profile, cfg, conns, r, scene, scene_ok, wired_keys, items, errors, code_pull=None,
                      code_pull_all=None):
    """Mô hình nguồn của một node: rails, chân, nguồn vào. Ghi mục điện mức linh kiện vào `items`."""
    pw = profile.get("power")
    name = profile["name"]
    esp = profile["family"] == "esp32"
    avr = profile["family"] == "avr"            # M3 (38.5): chân 5 V, chịu 5,5 V
    model = {"node": node, "board": profile["id"], "rails": {}, "pins": [], "source": {"source": "usb"},
             "battery": None, "supported": bool(pw), "load_in": None}
    if not pw:
        return model
    pins_tab = _pin_table(profile)
    pcfg = (cfg or {}).get("power") or {"source": "usb"}
    src = pcfg.get("source", "usb")
    model["source"] = dict(pcfg)
    rails = {}
    for rn, rd in pw["rails"].items():
        rails[rn] = {"rail": rn, "limit_ma": rd["ma"], "from": rd["from"], "reg": rd.get("reg"),
                     "iq_ma": rd.get("iq_ma", 0), "v": [5.0, 5.0] if rn == "5V" else [3.3, 3.3], "parts": [],
                     "powered": True}
    # ---- nguồn vào (26.2, kiểm 8)
    if src in ("battery", "adapter"):
        inp = next((i for i in pw["inputs"] if i["pin"] == pcfg.get("pin")), None)
        if inp is None:
            errors.append(f"vhal.json power: {name} không nhận nguồn ở chân '{pcfg.get('pin')}' "
                          f"(chọn: {', '.join(i['pin'] for i in pw['inputs'])})")
            inp = None
        if src == "battery":
            bt = BATTERIES[pcfg["battery"]["kind"]]
            sv, label = list(bt["v"]), bt["name"]
            mah = pcfg["battery"].get("mah") or bt["mah"]
            model["battery"] = {"kind": pcfg["battery"]["kind"], "name": label, "mah": mah}
        else:
            sv, label = [float(pcfg["v"])] * 2, f"adapter {_fmt(float(pcfg['v']))} V"
        if inp is not None:
            lo, hi = inp["v"]
            where = f"{inp['pin']} của {node}"
            if sv[1] > hi + 1e-9:
                items.add("danger", "source_range", node, f"{label} ({_vr(sv)}) vào {where}: vượt {_fmt(hi)} V",
                          f"chân {inp['pin']} của {name} nhận {_fmt(lo)}–{_fmt(hi)} V; quá áp làm hỏng ổn áp hoặc chip",
                          "chọn chân nhận nguồn khác (VD VIN có ổn áp) hoặc thêm mạch hạ áp", pin=inp["pin"])
            elif sv[0] < lo - 1e-9:
                items.add("warning", "source_range", node,
                          f"{label} ({_vr(sv)}) vào {where} cần {_fmt(lo)}–{_fmt(hi)} V: board không lên hoặc chập chờn"
                          + (" khi pin yếu" if sv[1] >= lo else ""),
                          "ổn áp/chip cần điện áp vào tối thiểu để chạy", "dùng pin/adapter đúng dải hoặc mạch tăng áp",
                          pin=inp["pin"])
            feed = rails[inp["feeds"]]
            if inp.get("reg"):           # VIN qua ổn áp -> đường được ổn áp
                feed["from"], feed["reg"], feed["limit_ma"], feed["iq_ma"] = "input", inp["reg"], inp.get("ma"), \
                    inp.get("iq_ma", 0)
            else:                         # cắm thẳng vào đường nguồn: điện áp = điện áp nguồn
                feed["from"], feed["reg"], feed["limit_ma"], feed["v"] = "input", None, None, list(sv)
            if inp["feeds"] == "3V3":
                rails["5V"]["powered"] = False
                rails["3V3"]["from"] = "input"
    elif src == "link":
        model["load_in"] = "pending"     # nối sau khi biết dây power (electrical)
    # ---- linh kiện trên đường nguồn
    insts = {}
    if scene_ok and scene is not None:
        for it in scene.get("instances") or []:
            if not isinstance(it, dict) or it.get("slot") is None:
                continue
            if (it.get("node") or "main") != node and not (it.get("node") is None and node == "main"):
                continue
            insts[it["slot"]] = it
    wires = {}
    if scene_ok and scene is not None:
        for w in scene.get("wires") or []:
            if isinstance(w, dict) and w.get("to") in ("3V3", "5V", "GND") and isinstance(w.get("inst"), str):
                wires[(w["inst"], str(w.get("role", "")).lower())] = w["to"]
    slots = []
    for c in conns:
        if c["slot"] not in slots:
            slots.append(c["slot"])
    # linh kiện thật: có trên cảnh, hoặc khóa ghi rõ trong vhal.json (khóa bỏ trống nhận mặc định -> không tính)
    if (scene_ok and scene is not None) or wired_keys is not None:
        slots = [s for s in slots if s in insts or (wired_keys is not None and s.split(".")[0] in wired_keys)]
    catalog = {p["type"]: p for p in _build_parts()}
    unwired = 0
    pin_load = {}
    by_slot = {}
    for slot in slots:
        inst = insts.get(slot)
        type_ = (inst or {}).get("type") or _default_type(slot)
        part = catalog.get(type_)
        props = dict(_slot_props(r, slot))
        if inst and isinstance(inst.get("props"), dict):
            props.update(inst["props"])
        el = part_elec(type_, props)
        if part is None or el is None:
            continue
        pname = (inst or {}).get("name") or part["name"].split(" (")[0]
        sconns = [c for c in conns if c["slot"] == slot]
        # P1 (31.2): tiếp điểm trần (công tắc hành trình, SW-520D, reed) cần pull-up; code đặt chân vào thả nổi
        if type_ in ("limit_switch", "tilt", "reed") and code_pull:
            for c in sconns:
                pl = code_pull.get(c["pin"])
                if pl and pl[0] == "none":
                    items.add("warning", "no_pullup", node,
                              f"{pname} ở {c['pin']}: code đặt chân vào không có pull-up ({pl[1]}:{pl[2]})",
                              "tiếp điểm chỉ nối chân với GND: khi hở, chân thả nổi và đọc ngẫu nhiên",
                              "bật pull-up: INPUT_PULLUP / GPIO_PULLUP / GPIO_PULLUP_ENABLE", slot=slot, pin=c["pin"])
        rail = None
        assumed = False
        pw_pin = next((p for p in part["pins"] if p.get("power") and p["role"] != "gnd"), None)
        on_pca = any(c["pin"].startswith("PCA") for c in sconns)
        if el["vcc"] and pw_pin is not None and on_pca:          # P2c (34.5): servo ăn nguồn V+ của PCA9685
            pca = insts.get("i2c.pca9685")
            to = wires.get((pca.get("id"), "vplus")) if pca else None
            to = to or (wires.get(((inst or {}).get("id"), pw_pin["role"])) if inst else None)
            rail, assumed = (to, False) if to in ("3V3", "5V") else ("5V", True)
            if assumed:
                unwired += 1
        elif el["vcc"] and pw_pin is not None:
            to = wires.get(((inst or {}).get("id"), pw_pin["role"])) if inst else None
            if to in ("3V3", "5V"):
                rail = to
            else:
                rail, assumed = ("5V" if "5V" in pw_pin["label"] else "3V3"), True
                unwired += 1
        elif type_ == "rgb" and props.get("common_anode"):
            to = wires.get(((inst or {}).get("id"), "com")) if inst else None
            rail, assumed = (to, False) if to in ("3V3", "5V") else ("3V3", True)
        info = {"slot": slot, "type": type_, "name": pname, "rail": rail, "assumed": assumed, "ma": dict(el["ma"]),
                "on": el["on"]}
        mult = props.get("count") if type_ in ("ws2812", "max7219") else props.get("sensors") if type_ == "ds18b20" else None
        if isinstance(mult, int) and mult > 1:          # P3: dòng theo số LED / số cảm biến
            info["ma"] = {k: round(v * mult, 3) for k, v in info["ma"].items()}
        if type_ == "ds18b20" and code_pull_all is not None:   # P3 (35.2): dây 1-Wire cần kéo lên (chân vào hoặc OD)
            for c in sconns:
                pl = code_pull_all.get(c["pin"])
                if props.get("pullup") is False and (pl is None or pl[0] != "up"):
                    where = f" ({pl[1]}:{pl[2]})" if pl else ""
                    items.add("warning", "no_pullup", node,
                              f"{pname} ở {c['pin']}: dây 1-Wire không có điện trở kéo lên và code không bật pull-up{where}",
                              "DS18B20 chỉ kéo dây xuống (open-drain): không có kéo lên thì dây thả nổi, không có xung presence",
                              "lắp điện trở 4,7 kΩ từ DQ lên VCC (hoặc dùng module có sẵn điện trở)", slot=slot, pin=c["pin"])
                elif props.get("pullup") is False and pl and pl[0] == "up":
                    items.add("info", "weak_pullup", node,
                              f"{pname} ở {c['pin']}: chỉ có pull-up trong của chip (~40 kΩ)",
                              "mạch thật cần 4,7 kΩ; pull-up trong chỉ đủ cho dây rất ngắn, một cảm biến",
                              "lắp điện trở 4,7 kΩ từ DQ lên VCC", slot=slot, pin=c["pin"])
        if type_ == "relay" or (type_ == "led" and part.get("active_level") == 0):
            info["on"] = "pin_low"
        by_slot[slot] = info
        if not el["vcc"] and el["pin_ma"]:     # LED/còi nối thẳng chân: dòng đi qua chip, lấy từ 3V3
            pm = sum(el["pin_ma"].get(c["role"], 0) for c in sconns)
            if pm:
                via = next((EXT_NAME[c["pin"][:3]] for c in sconns if ":" in c["pin"]), "chân chip")
                pinfo = dict(info, name=f"{pname} (qua {via})", rail="3V3", ma={"idle": 0, "on": pm, "peak": pm})
                by_slot[slot] = pinfo
                rails["3V3"]["parts"].append(pinfo)
        if rail and rails[rail]["powered"] is False and el["vcc"]:
            items.add("warning", "rail_unpowered", node, f"{pname} ăn {rail} của {node} nhưng {rail} không có điện "
                      f"(board cấp nguồn vào 3V3)", "đường 5V chỉ có khi cấp USB/5V/VIN",
                      "cấp nguồn vào 5V/VIN, hoặc chuyển module sang 3V3 nếu nó chạy được", slot=slot)
        if rail and el["vcc"]:
            rails[rail]["parts"].append(info)
        rv = rails[rail]["v"] if rail and rails[rail]["powered"] else None
        if rail and not rails[rail]["powered"]:
            continue                      # đường không có điện: module không chạy, không kiểm mức
        # ---- 3, 4: điện áp nguồn của module
        if rv and el["vcc"]:
            pmin, pmax = el["vcc"]
            if rv[1] > pmax + 0.05:
                items.add("danger", "overvolt_supply", node,
                          f"{pname} tối đa {_fmt(pmax)} V, đang cấp {rail} ({_vr(rv)})",
                          "quá áp nguồn làm hỏng module", f"cấp {pname} từ đường {'3V3' if pmax < 4 else '5V'}",
                          slot=slot)
            elif rv[0] < pmin - 0.05:
                items.add("warning", "undervolt", node,
                          f"{pname} cần {_fmt(pmin)}–{_fmt(pmax)} V, đang cấp {rail}"
                          + (f" ({_vr(rv)})" if rv[0] != rv[1] else "") + (f": {el['note']}" if el.get("note") else ""),
                          "module dưới điện áp tối thiểu chạy sai hoặc không chạy",
                          f"cấp {pname} từ 5V" if pmin > 3.4 else "tăng điện áp nguồn", slot=slot)
        vmod = rv[1] if rv else 3.3
        # ---- M3 (38.5): chân AVR xuất / kéo lên 5 V -> module chỉ chịu 3,3 V bị quá mức ở chân vào
        if avr and el["vcc"] and el["vcc"][1] < 4.9:
            ins = [c for c in sconns if ":" not in c["pin"] and c["role"] not in ("vcc", "gnd")
                   and (c["role"] not in el["out"] or c["role"] in ("sda", "scl"))]
            if ins:
                items.add("danger" if el["vcc"][1] < 4 else "warning", "level_mismatch", node,
                          f"{pname} chỉ chịu {_fmt(el['vcc'][1])} V nhưng {'/'.join(c['pin'] for c in ins)} của {node} "
                          "xuất mức 5 V", "chân Arduino (5 V) lái thẳng hoặc kéo lên 5 V (Wire bật pull-up trong) vào "
                          "chân module 3,3 V", "module chuyển mức (level shifter) hoặc chia áp 1 kΩ/2 kΩ trên mỗi dây "
                          "vào module; I2C dùng module chuyển mức I2C", slot=slot)
        # ---- 1, 2: mức ra của module vào chân chip
        i2c_hit = []
        for c in sconns:
            if ":" in c["pin"]:               # P2c: chân mở rộng — mức do module, không vào chân MCU
                continue
            lvl = el["out"].get(c["role"])
            pulled = c["role"] in el["pullup"]
            if lvl is None and not pulled:
                continue
            v = 3.3 if lvl == "3v3" else vmod
            if v <= (5.5 if avr else 3.6):       # M3: chân AVR chịu tới Vcc + 0,5 V
                continue
            pin = c["pin"]
            ft = bool(pins_tab.get(pin, {}).get("ft"))
            analog = slot.startswith(("adc.", "joysticks."))
            if pulled and type_ in ("lcd1602", "lcd2004", "ds3231", "ds1307", "lm75", "oled", "bh1750", "ads1115", "ina219",
                                    "mcp23017", "pca9685"):
                i2c_hit.append((pin, ft))
                continue
            role_up = c["role"].upper() if c["role"] != "pin" else next(
                (p["label"].split(" (")[0] for p in part["pins"] if p["role"] == "pin"), "OUT")
            if ft and not analog and not esp and v <= 5.5:
                items.add("info", "overvolt_pin", node, f"{pin} chịu 5 V (FT): {role_up} của {pname} ({_fmt(v)} V) chạy được",
                          "chân FT của STM32 chịu tới 5,5 V ở chế độ số", "", slot=slot, pin=pin)
                continue
            if analog and ft and not esp:
                why = f"{pin} đang đọc ADC: ở chế độ analog chân không chịu 5 V (và ADC chỉ đo tới 3,3 V)"
            elif esp:
                why = "chân ESP32 chịu tối đa 3,6 V"
            elif ft:
                why = f"chân FT chịu tối đa 5,5 V, đang nhận {_fmt(v)} V"
            else:
                why = f"{pin} là chân loại TT/TTa (không chịu 5 V), tối đa khoảng 3,6 V"
            fix = ("chia áp (VD 10 kΩ/20 kΩ) để AO tối đa 3,3 V, hoặc cấp module 3,3 V nếu nó chạy được" if analog else
                   "chia áp 1 kΩ/2 kΩ, module chuyển mức" + ("" if esp else ", hoặc dùng chân FT (VD PA8)"))
            items.add("danger", "overvolt_pin", node,
                      f"{role_up} của {pname} ({_fmt(v)} V) vào {pin} của {node}: {pin} không chịu {_fmt(v)} V",
                      why, fix, slot=slot, pin=pin)
        if i2c_hit:
            bad = [p for p, ft in i2c_hit if esp or not ft]
            ps = "/".join(p for p, _ in i2c_hit)
            if bad:
                items.add("warning", "i2c_pullup_5v", node,
                          f"{pname} cấp {_fmt(vmod)} V kéo SDA/SCL lên {_fmt(vmod)} V vào {ps} của {node}",
                          "điện trở kéo lên trên module nối VCC module; chân " + ("ESP32 chịu tối đa 3,6 V" if esp else
                                                                                   "không chịu 5 V") +
                          " — thường vẫn chạy nhờ điện trở lớn nhưng vượt thông số, dễ hỏng dần",
                          "module chuyển mức I2C, hoặc tháo điện trở kéo lên trên module và kéo lên 3,3 V", slot=slot)
            else:
                items.add("info", "i2c_pullup_5v", node, f"{pname} kéo SDA/SCL lên {_fmt(vmod)} V; {ps} chịu 5 V (FT): chạy được",
                          "chân FT chịu 5 V ở chế độ số", "", slot=slot)
        # ---- 5: ngưỡng mức cao của ngõ vào module
        relay_or_rgb = type_ in ("relay",)
        for c in sconns:
            k = el["vih"].get(c["role"])
            if k is None:
                continue
            need = k * vmod if k <= 1 else k
            if need > (5.0 if avr else 3.3) + 1e-9:     # P4.0: chân AVR xuất 5 V
                if relay_or_rgb:
                    msg = (f"{pname} cấp {_fmt(vmod)} V kích mức thấp qua opto: mức cao 3,3 V của {c['pin']} "
                           "có thể không nhả relay (opto vẫn sáng)")
                    fix = "dùng relay 3,3 V, transistor đệm, hoặc nối JD-VCC/VCC riêng đúng cách"
                else:
                    msg = (f"{pname} cấp {_fmt(vmod)} V cần mức cao ≥ {_fmt(round(need, 2))} V; chân 3,3 V "
                           f"{c['pin']} của {node} ở sát ngưỡng — có lúc nhận sai")
                    fix = f"cấp {pname} 3,3 V (nếu chạy được) hoặc dùng module chuyển mức"
                items.add("warning", "weak_high", node, msg, "ngõ vào CMOS cần mức cao theo tỉ lệ VCC của nó", fix,
                          slot=slot)
                break
        if type_ == "mcp3008" and inst and rv:          # P4.0 (42.3): VREF phải ≤ VDD
            vto = wires.get((inst.get("id"), "vref"))
            vv = rails[vto]["v"] if vto in ("3V3", "5V") and rails[vto]["powered"] else None
            if vv and vv[1] > rv[1] + 0.05:
                items.add("warning", "mcp3008_vref_gt_vdd", node,
                          f"VREF của {pname} nối {vto} ({_vr(vv)}) cao hơn VDD ({rail}, {_vr(rv)})",
                          "MCP3008 cần VREF ≤ VDD: vượt thì mã đọc sai và dòng vào chân VREF vượt thông số",
                          "nối VREF cùng đường với VDD (hoặc thấp hơn)", slot=slot)
        if type_ == "rgb" and props.get("common_anode") and rail == "5V":
            items.add("warning", "weak_high", node, "LED RGB anode chung ở 5V: mức cao 3,3 V không tắt hẳn kênh",
                      "anode 5 V, chân 3,3 V vẫn còn chênh 1,7 V đủ làm LED sáng mờ",
                      "nối chân chung vào 3V3, hoặc dùng transistor", slot=slot)
        # ---- 7: dòng chân
        for c in sconns:
            ma = el["pin_ma"].get(c["role"])
            if ma:
                pin_load.setdefault(c["pin"], []).append((slot, ma))
        # ---- 10: chân strap ESP32
        if esp:
            for c in sconns:
                want = pw.get("strap", {}).get(c["pin"])
                if not want:
                    continue
                high = el["out"].get(c["role"]) is not None or c["role"] in el["pullup"]
                if want == "low" and high:
                    items.add("warning", "strap_pin", node,
                              f"{pname} kéo {c['pin']} lên mức cao: ESP32 chọn flash 1,8 V và không khởi động",
                              f"{c['pin']} là chân strap, phải ở mức thấp lúc cấp nguồn", "chuyển sang chân khác (VD GPIO13)",
                              slot=slot, pin=c["pin"])
                elif want == "low_or_float" and high:
                    items.add("warning", "strap_pin", node, f"{pname} kéo {c['pin']} lên mức cao: ESP32 không vào được chế độ nạp code",
                              f"{c['pin']} phải thấp hoặc để hở khi nạp", "chuyển sang chân khác", slot=slot, pin=c["pin"])
                elif want == "high" and c["pin"] == "GPIO0" and type_ == "button" and props.get("active_low") is not False:
                    items.add("info", "strap_pin", node, f"{pname} kích mức thấp trên GPIO0: nhấn lúc cấp nguồn thì vào chế độ nạp",
                              "GPIO0 thấp lúc khởi động = chế độ nạp (nút BOOT)", "", slot=slot, pin="GPIO0")
    ext_tot = {}
    for pin in [p for p in pin_load if ":" in p]:           # P2c (34.5): dòng chân MCP23017 / PCA9685
        loads = pin_load.pop(pin)
        tot = sum(m for _, m in loads)
        kind = pin[:3]
        ext_tot[kind] = ext_tot.get(kind, 0) + tot
        if tot > 25:
            items.add("danger", "pin_current", node, f"{pin} của {EXT_NAME[kind]} cấp {_fmt(tot)} mA, vượt 25 mA",
                      "quá dòng chân làm hỏng cổng ra của module", "dùng transistor/MOSFET", slot=loads[0][0], pin=pin)
    if ext_tot.get("MCP", 0) > 125:
        items.add("danger", "total_pin_current", node, f"Tổng dòng các chân MCP23017 {_fmt(ext_tot['MCP'])} mA, vượt 125 mA",
                  "MCP23017 giới hạn tổng dòng qua chân nguồn", "dùng transistor/IC kích (VD ULN2803)")
    for pin, loads in pin_load.items():
        tot = sum(m for _, m in loads)
        model["pins"].append({"pin": pin, "slot": loads[0][0], "ma": tot})
        if tot > pw["pin_ma_max"]:
            items.add("danger", "pin_current", node, f"{pin} của {node} cấp {_fmt(tot)} mA, vượt {pw['pin_ma_max']} mA",
                      "quá dòng chân làm hỏng cổng ra của chip", "dùng transistor/MOSFET hoặc module có mạch kích",
                      slot=loads[0][0], pin=pin)
        elif tot > pw["pin_ma_warn"]:
            items.add("warning", "pin_current", node, f"{pin} của {node} cấp {_fmt(tot)} mA (nên dưới {pw['pin_ma_warn']} mA)",
                      "dòng lớn làm sụt mức ra và nóng chip", "dùng transistor đệm", slot=loads[0][0], pin=pin)
    total_pin = sum(p["ma"] for p in model["pins"])
    if total_pin > pw["total_ma_max"]:
        items.add("danger", "total_pin_current", node, f"Tổng dòng các chân của {node} {_fmt(total_pin)} mA, vượt "
                  f"{pw['total_ma_max']} mA", "chip giới hạn tổng dòng qua chân nguồn", "dùng transistor/IC kích")
    if unwired and scene_ok and scene is not None:
        items.add("info", "unwired_power", node, f"{unwired} linh kiện của {node} chưa vẽ dây nguồn; báo cáo giả định theo "
                  "nhãn chân (VCC (5V) → 5V, còn lại → 3V3)", "", "nối VCC của linh kiện vào 3V3 hoặc 5V của board")
    elif unwired:
        items.add("info", "unwired_power", node, f"Không có scene.json: {unwired} linh kiện của {node} giả định nguồn theo "
                  "nhãn chân", "", "")
    # mcu + mạch USB
    rails["3V3"]["parts"].insert(0, {"slot": "mcu", "type": "mcu", "name": f"chip + board {name.split(' (')[0]}",
                                     "rail": "3V3", "assumed": False,
                                     "ma": {"idle": pw["mcu_ma"]["run"], "on": pw["mcu_ma"]["run"],
                                            "peak": pw["mcu_ma"]["peak"]}, "on": "always"})
    if src == "usb" and pw.get("usb_ma"):
        rails["5V"]["parts"].insert(0, {"slot": "usb", "type": "usb", "name": "mạch USB trên board", "rail": "5V",
                                        "assumed": False, "ma": {"idle": pw["usb_ma"], "on": pw["usb_ma"],
                                                                 "peak": pw["usb_ma"]}, "on": "always"})
    model["rails"] = rails
    model["by_slot"] = by_slot
    ent = [f"mcu:always:{_fmt_c(pw['mcu_ma']['run'])}:{_fmt_c(pw['mcu_ma']['run'])}:{_fmt_c(pw['mcu_ma']['peak'])}"]
    if src == "usb" and pw.get("usb_ma"):     # mạch USB trên board (ST-LINK, CP2102) ăn 5V
        u = _fmt_c(pw["usb_ma"])
        ent.append(f"usb:always:{u}:{u}:{u}")
    for slot, inf in by_slot.items():
        if inf["rail"] is None:
            continue
        m = inf["ma"]
        ent.append(f"{slot}:{inf['on']}:{_fmt_c(m['idle'])}:{_fmt_c(m['on'])}:{_fmt_c(m['peak'])}")
    model["env"] = {"VHAL_POWER": ";".join(ent)}
    return model


def _power_env_single(kept):
    """H1 (26.4): VHAL_POWER cho firmware native của dự án một board (dự án nhiều board: system().nodes[i].env)."""
    try:
        el = _electrical_kept({p: c for p, c in kept.items() if p != "system.json"})
    except (ProjectError, KeyError, TypeError, ValueError):
        return {}
    return el["nodes"][0]["env"] if el["nodes"] else {}


def _fmt_c(x):
    return f"{float(x):g}"


def _rail_totals(rails):
    """Cộng dòng: đường con (3V3 từ 5V) cộng vào đường mẹ, kèm dòng tĩnh ổn áp."""
    tot = {}

    def calc(rn):
        if rn in tot:
            return tot[rn]
        rd = rails[rn]
        t = {"idle": 0.0, "typ": 0.0, "peak": 0.0}
        for p in rd["parts"]:
            t["idle"] += p["ma"]["idle"]
            t["typ"] += p["ma"]["on"]
            t["peak"] += p["ma"]["peak"]
        for cn, cd in rails.items():
            if cd["from"] == rn and cn != rn:
                c = calc(cn)
                for k in t:
                    t[k] += c[k] + cd.get("iq_ma", 0)
        tot[rn] = {k: round(v, 2) for k, v in t.items()}
        return tot[rn]

    for rn in rails:
        calc(rn)
    return tot


def _finish_node(model, items, measured=None):
    """Từ mô hình -> bản electrical của node (26.3) + mục rail_over / battery_life."""
    node = model["node"]
    out = {"node": node, "board": model["board"], "rails": [], "pins": model["pins"], "source": model["source"],
           "battery": None, "env": model.get("env") or {}}
    if not model["supported"]:
        return out
    rails = model["rails"]
    tot = _rail_totals(rails)
    meas = ((measured or {}).get(node) or {})
    mrails = meas.get("rails") or {}
    for rn in ("5V", "3V3"):
        rd = rails[rn]
        t = tot[rn]
        out["rails"].append({"rail": rn, "limit_ma": rd["limit_ma"], "from": rd["from"], "reg": rd["reg"],
                             "v": rd["v"], "powered": rd["powered"],
                             "parts": [{k: p[k] for k in ("slot", "type", "name", "ma", "assumed")} for p in rd["parts"]],
                             "ma": t, "measured": mrails.get(rn)})
        lim = rd["limit_ma"]
        if not lim or not rd["powered"]:
            continue
        m = mrails.get(rn) or {}
        typ = m.get("avg_ma") if m.get("avg_ma") is not None else t["typ"]
        peak = m.get("peak_ma") if m.get("peak_ma") is not None else t["peak"]
        tag = f" (đo trong {_fmt(meas.get('seconds', 0))} giây chạy)" if m else ""
        big = [p["name"] for p in sorted(rd["parts"], key=lambda p: -p["ma"]["on"])
               if p["ma"]["on"] > 50 and p["type"] not in ("usb", "mcu")][:4]
        typ, peak = round(typ), round(peak)
        src = {"usb": "USB" + (" qua ST-LINK" if "ST-LINK" in str(rd["reg"]) else ""), "5V": "ổn áp từ 5V",
               "input": rd["reg"] or "nguồn ngoài"}.get(rd["from"], rd["from"])
        head = f"{rn} của {node} ({src}, {lim} mA)"
        if typ > lim:
            items.add("warning", "rail_over", node,
                      f"{head}: khoảng {_fmt(typ)} mA " + ("trung bình" if m else "khi mọi linh kiện cùng hoạt động")
                      + f", đỉnh {_fmt(peak)} mA{tag}"
                      + (f" — lớn nhất: {', '.join(big)}" if big else ""),
                      "quá dòng làm sụt áp, board reset hoặc ổn áp quá nhiệt",
                      "nguồn ngoài 5 V đủ dòng (VD ≥ 3 A) cho servo/động cơ, nối chung GND", pin=rn)
        elif peak > lim:
            items.add("info", "rail_over", node, f"{head}: điển hình {_fmt(typ)} mA, đỉnh {_fmt(peak)} mA{tag} — "
                      "lúc servo/động cơ khởi động có thể làm board reset", "dòng đỉnh ngắn vượt giới hạn",
                      "thêm tụ 470–1000 µF gần servo/động cơ hoặc nguồn ngoài", pin=rn)
    bt = model["battery"]
    if bt:
        feed = next((rn for rn in ("5V", "3V3") if rails[rn]["from"] == "input"), "5V")
        t = tot[feed]
        typ = t["typ"] + (rails[feed].get("iq_ma") or 0)
        peak = t["peak"] + (rails[feed].get("iq_ma") or 0)
        m = mrails.get(feed) or {}
        use = m.get("avg_ma") if m.get("avg_ma") is not None else typ
        cap = bt["mah"] * 0.8
        h_typ = cap / use if use > 0 else None
        h_min = cap / peak if peak > 0 else None
        out["battery"] = dict(bt, ma_typ=round(use, 1), ma_peak=round(peak, 1),
                              hours_typ=round(h_typ, 2) if h_typ else None, hours_min=round(h_min, 2) if h_min else None)
        tag = f"dòng đo trung bình {_fmt(round(use, 1))} mA trong {_fmt(meas.get('seconds', 0))} giây" if m else \
            f"dòng điển hình {_fmt(round(use))} mA"
        items.add("info", "battery_life", node,
                  f"{bt['name']} {bt['mah']} mAh: khoảng {_fmt(round(h_typ, 1)) if h_typ else '?'} giờ ({tag}), "
                  f"khoảng {_fmt(round(h_min, 1)) if h_min else '?'} giờ nếu chạy liên tục ở đỉnh",
                  "tính 80 % dung lượng; ổn áp tuyến tính nên dòng pin bằng dòng tải", "")
    return out


def _electrical_kept(kept, measured=None):
    """-> {"nodes": [...], "items": [...], "errors": [...]} cho dự án một hoặc nhiều board."""
    items = _Items()
    errors = []
    scene, scene_ok = None, False
    if "scene.json" in kept:
        try:
            scene = json.loads(kept["scene.json"])
            scene_ok = isinstance(scene, dict)
        except ValueError:
            scene = None
    nodes = []          # (id, files)
    links = []
    if "system.json" in kept:
        nds, _, errs, _ = _parse_system(kept["system.json"])
        if errs:
            return {"nodes": [], "items": [], "errors": errs}
        split, _ = _split_nodes(kept, nds)
        nodes = [(nd["id"], split[nd["id"]]) for nd in nds]
        try:
            lks, _, _, _, _, _ = _system_links(kept, nds, split)
            links = lks
        except ProjectError:
            links = []
    else:
        nodes = [("main", kept)]
    models = {}
    for nid, nf in nodes:
        info = _analyze(nf) if nf else None
        if not info or not info.get("board") or info["errors"]:
            continue
        profile = board_profile(info["board"])
        if profile.get("wiring") is None:
            continue
        cfg = info.get("config") or {}
        wiring = cfg.get("wiring")
        chk = _Check()
        r = _resolve(profile, wiring if isinstance(wiring, dict) else None, chk)
        wired_keys = {k for k, v in wiring.items() if v not in (False, None, [], {})} if isinstance(wiring, dict) else None
        default = not isinstance(wiring, dict) and not (scene_ok and scene is not None)
        conns = [] if default else info["connections"]
        if default and profile.get("power"):
            items.add("info", "default_wiring", nid, f"{nid} dùng đấu dây mặc định (bo ảo): chưa kiểm điện từng linh kiện",
                      "đấu dây mặc định là bo mạch ảo cố định, không phải mạch bạn sẽ lắp",
                      "đặt linh kiện và nối dây trong bàn làm việc để kiểm điện")
        node_errs = []
        code_pull, code_pull_all = {}, {}
        try:                                    # P1: pull của chân vào theo code (đọc tĩnh H2)
            for pin, recs in (config_from_code(nf, profile, info["board"]).get("pins") or {}).items():
                for rec in recs if isinstance(recs, list) else [recs]:
                    if isinstance(rec, dict) and rec.get("func") in ("gpio_in", "exti"):
                        code_pull[pin] = (rec.get("pull", "none"), rec.get("file", "?"), rec.get("line", 0))
                    if isinstance(rec, dict) and rec.get("func") in ("gpio_in", "exti", "gpio_out")                             and code_pull_all.get(pin, ("none",))[0] != "up":     # P3: 1-Wire (chân OD / vào)
                        code_pull_all[pin] = (rec.get("pull", "none"), rec.get("file", "?"), rec.get("line", 0))
        except Exception:                      # noqa: BLE001 — đọc code lỗi thì bỏ qua kiểm này
            code_pull, code_pull_all = {}, None
        models[nid] = _node_power_model(nid, profile, cfg, conns, r, scene, scene_ok, wired_keys, items, node_errs,
                                        code_pull, code_pull_all)
        errors += node_errs
    # ---- 11: nhiều board — nguồn qua dây, dòng ngược giữa hai USB
    plinks = [lk for lk in links if lk.get("kind") == "power"]
    for nid, m in models.items():
        if m["load_in"] != "pending":
            continue
        lk = next((lk for lk in plinks if nid in (lk["a"]["node"], lk["b"]["node"])), None)
        if lk is None:
            errors.append(f"vhal.json power: {nid} nhận nguồn từ board khác (source: link) nhưng không có dây nguồn "
                          "(5V–5V hoặc 3V3–3V3) sang board nào")
            continue
        me, other = (lk["a"], lk["b"]) if lk["a"]["node"] == nid else (lk["b"], lk["a"])
        cls = _POWER_CLASS.get(me["pin"], me["pin"])
        rails = m["rails"]
        feed = "3V3" if cls == "3V3" else "5V"
        rails[feed]["from"], rails[feed]["limit_ma"], rails[feed]["reg"] = "link", None, f"từ {other['node']}"
        if feed == "3V3":
            rails["5V"]["powered"] = False
        m["load_in"] = {"from": other["node"], "rail": "3V3" if _POWER_CLASS.get(other["pin"]) == "3V3" else "5V",
                        "feed": feed}
    for nid, m in models.items():
        li = m["load_in"]
        if isinstance(li, dict) and li["from"] in models and models[li["from"]]["supported"]:
            t = _rail_totals(m["rails"])[li["feed"]]
            src_rails = models[li["from"]]["rails"]
            src_rails[li["rail"]]["parts"].append({"slot": f"node:{nid}", "type": "board", "name": f"board {nid}",
                                                   "rail": li["rail"], "assumed": False, "on": "always",
                                                   "ma": {"idle": t["idle"], "on": t["typ"], "peak": t["peak"]}})
    for lk in plinks:
        a, b = lk["a"]["node"], lk["b"]["node"]
        if a in models and b in models:
            sa, sb = models[a]["source"].get("source", "usb"), models[b]["source"].get("source", "usb")
            if sa != "link" and sb != "link":
                both = "hai cổng USB" if sa == sb == "usb" else "hai nguồn"
                items.add("warning", "backfeed", a, f"Dây '{lk['id']}' nối {lk['a']['pin']} của {a} với {lk['b']['pin']} "
                          f"của {b} trong khi cả hai đều có nguồn riêng ({sa}, {sb}): {both} nối chung, dòng chạy ngược",
                          "hai nguồn chênh vài trăm mV là có dòng lớn chạy giữa chúng (cổng USB máy tính/sạc)",
                          "bỏ dây nguồn (chỉ nối GND chung), hoặc đặt một board 'Từ board khác' (source: link)",
                          pin=lk["id"])
    out_nodes = [_finish_node(models[nid], items, measured) for nid, _ in nodes if nid in models]
    its = sorted(items.items, key=lambda i: _LEVEL_ORDER.get(i["level"], 3))
    for nd in out_nodes:
        nd["items"] = [i for i in its if i["node"] == nd["node"]]
    return {"nodes": out_nodes, "items": its, "errors": errors}


def electrical(files, measured=None):
    """Kiểm điện (26.3): {"nodes": [{node, board, rails, pins, source, battery, items}], "items", "errors",
    "estimate_note"}. Không ném lỗi (lỗi cấu hình nằm trong "errors")."""
    try:
        kept, _, _ = normalize(files)
    except ProjectError as e:
        return {"nodes": [], "items": [], "errors": [str(e)], "estimate_note": ESTIMATE_NOTE}
    out = _electrical_kept(kept, measured)
    out["estimate_note"] = ESTIMATE_NOTE
    return out


def feasibility(files, measured=None):
    """Báo cáo khả thi (26.3). `measured` = {node: {"rails": {"5V": {"avg_ma", "peak_ma"}}, "seconds"}} của bridge."""
    import datetime
    el = electrical(files, measured)
    items = [dict(i) for i in el["items"]]
    sy = system(files)
    for e in sy["errors"] + el["errors"]:
        items.append({"level": "error", "code": "wiring", "node": None, "message": e, "why": "", "fix": ""})
    for nd in sy["nodes"]:
        for e in nd.get("errors") or []:
            if e not in el["errors"]:
                items.append({"level": "error", "code": "wiring", "node": nd["id"], "message": e, "why": "", "fix": ""})
    for w in sy["warnings"]:
        items.append({"level": "warning", "code": "wiring", "node": None, "message": w, "why": "", "fix": ""})
    if not sy["multi"]:
        a = analyze(files)
        for it in a.get("issues") or []:
            if it["level"] == "warning":
                items.append({"level": "warning", "code": "wiring", "node": "main", "message": it["message"],
                              "why": "", "fix": "", **({"slot": it["slot"]} if it.get("slot") else {})})
    seen, uniq = set(), []
    for it in items:
        k = (it["level"], it["code"], it["node"], it["message"])
        if k not in seen:
            seen.add(k)
            uniq.append(it)
    items = sorted(uniq, key=lambda i: _LEVEL_ORDER.get(i["level"], 3))
    n = {lv: sum(1 for i in items if i["level"] == lv) for lv in ("error", "danger", "warning", "info")}
    verdict = "fail" if n["error"] or n["danger"] else "risky" if n["warning"] else "ok"
    parts = []
    if n["error"]:
        parts.append(f"{n['error']} lỗi đấu dây/cấu hình (không Run được)")
    if n["danger"]:
        parts.append(f"{n['danger']} điểm có thể làm hỏng linh kiện hoặc chip")
    if n["warning"]:
        parts.append(f"{n['warning']} điểm mạch thật có thể không chạy hoặc chạy sai")
    summary = (", ".join(parts) if parts else "Không thấy vấn đề điện nào theo ước lượng") + "."
    summary = summary[0].upper() + summary[1:]
    return {"verdict": verdict, "summary": summary, "counts": n, "items": items, "electrical": el,
            "generated": datetime.datetime.now().astimezone().isoformat(timespec="seconds"),
            "estimate_note": ESTIMATE_NOTE}


_VERDICT_VI = {"ok": "OK — mạch có vẻ chạy được", "risky": "Rủi ro — mạch thật có thể không chạy đúng",
               "fail": "Sẽ lỗi — có điểm làm hỏng linh kiện hoặc dự án chưa chạy được"}
_LEVEL_VI = {"error": "Lỗi", "danger": "Nguy hiểm (có thể hỏng)", "warning": "Cảnh báo (có thể không chạy)",
             "info": "Cần biết"}


def feasibility_markdown(report, title="Báo cáo khả thi"):
    """Báo cáo (26.3) -> Markdown (bridge và UI dùng chung)."""
    L = [f"# {title}", "", f"**Kết luận:** {_VERDICT_VI.get(report['verdict'], report['verdict'])}", "",
         report["summary"], "", f"_Tạo lúc {report.get('generated', '')}._", ""]
    for nd in report["electrical"]["nodes"]:
        L += [f"## Nguồn — {nd['node']} ({nd['board']})", ""]
        src = nd["source"].get("source", "usb")
        desc = {"usb": "USB", "battery": "pin", "adapter": "adapter", "link": "từ board khác"}.get(src, src)
        if src in ("battery", "adapter"):
            desc += f" vào chân {nd['source'].get('pin')}"
        L += [f"Cấp nguồn: {desc}.", ""]
        if nd["rails"]:
            L += ["| Đường | Giới hạn | Nghỉ | Điển hình | Đỉnh | Linh kiện |", "| :--- | ---: | ---: | ---: | ---: | :--- |"]
            for rl in nd["rails"]:
                lim = f"{rl['limit_ma']} mA" if rl["limit_ma"] else ("không có điện" if not rl["powered"] else "theo nguồn")
                names = ", ".join(f"{p['name']} {_fmt(p['ma']['on'])} mA" + (" (giả định)" if p["assumed"] else "")
                                  for p in rl["parts"])
                L.append(f"| {rl['rail']} | {lim} | {_fmt(rl['ma']['idle'])} | {_fmt(rl['ma']['typ'])} | "
                         f"{_fmt(rl['ma']['peak'])} | {names or '—'} |")
            L.append("")
        if nd.get("battery"):
            b = nd["battery"]
            L += [f"Pin {b['name']} {b['mah']} mAh: khoảng {_fmt(b['hours_typ'])} giờ (điển hình), "
                  f"{_fmt(b['hours_min'])} giờ (luôn ở đỉnh).", ""]
    for lv in ("error", "danger", "warning", "info"):
        its = [i for i in report["items"] if i["level"] == lv]
        if not its:
            continue
        L += [f"## {_LEVEL_VI[lv]} ({len(its)})", ""]
        for i in its:
            where = " · ".join(x for x in (i.get("node"), i.get("slot"), i.get("pin")) if x)
            L.append(f"- **{i['message']}**" + (f" _({where})_" if where else ""))
            if i.get("why"):
                L.append(f"  - Vì sao: {i['why']}")
            if i.get("fix"):
                L.append(f"  - Cách sửa: {i['fix']}")
        L.append("")
    L += ["---", "", f"_{report.get('estimate_note', ESTIMATE_NOTE)}_", ""]
    return "\n".join(L)


# =========================================================================== G4a: ESP-NOW giữa các ESP32 (27.2–27.3)
_MAC_OUI = (0x24, 0x0A, 0xC4)
_ESPNOW_USE = re.compile(r"\besp_now_init\s*\(")
_MAC_ARRAY = re.compile(r"\{\s*((?:0[xX][0-9A-Fa-f]{1,2}\s*,\s*){5}0[xX][0-9A-Fa-f]{1,2})\s*\}")
_MAC_TEXT = re.compile(r"\b([0-9A-Fa-f]{2}(?::[0-9A-Fa-f]{2}){5})\b")


def node_macs(node_ids):
    """MAC station cố định theo id node (27.2): 24:0A:C4 + 3 byte băm của id; không trùng trong một dự án."""
    import hashlib
    out, used = {}, set()
    for nid in node_ids:
        h = hashlib.sha1(nid.encode("utf-8")).digest()
        b = [h[0], h[1], h[2]]
        while tuple(b) in used:
            b[2] = (b[2] + 1) & 0xFF
        used.add(tuple(b))
        out[nid] = ":".join(f"{x:02X}" for x in (*_MAC_OUI, *b))
    return out


def _code_texts(files):
    return {p: c for p, c in files.items() if _ext(p) in (".c", ".cpp", ".ino", ".h", ".hpp")}


def _uses_espnow(files):
    return any(_ESPNOW_USE.search(c) for c in _code_texts(files).values())


def _mac_constants(files):
    """MAC hằng trong code: mảng 6 byte hex hoặc chuỗi 'AA:BB:…'; bỏ broadcast FF:FF:…"""
    found = []
    for c in _code_texts(files).values():
        for m in _MAC_ARRAY.finditer(c):
            mac = ":".join(f"{int(x, 16):02X}" for x in re.split(r"\s*,\s*", m.group(1).strip()))
            if mac not in found:
                found.append(mac)
        for m in _MAC_TEXT.finditer(c):
            mac = m.group(1).upper()
            if mac not in found:
                found.append(mac)
    return [m for m in found if m != "FF:FF:FF:FF:FF:FF"]


def _radio_info(node_files_by_id, boards_by_id):
    """-> (radio {"nodes": [...]}, warnings, env {node: {"VHAL_WIFI_MAC": …}})."""
    esp = [n for n in node_files_by_id if (boards_by_id.get(n) or "").startswith("esp32")]
    macs = node_macs(esp)
    radio, warns, env = {"nodes": []}, [], {}
    for n in esp:
        uses = _uses_espnow(node_files_by_id[n])
        radio["nodes"].append({"node": n, "mac": macs[n], "uses_espnow": uses})
        env[n] = {"VHAL_WIFI_MAC": macs[n]}
        if uses:
            own = set(macs.values())
            others = ", ".join(f"{k} {v}" for k, v in macs.items())
            for mac in _mac_constants(node_files_by_id[n]):
                if mac not in own:
                    warns.append(f"{n} gửi ESP-NOW tới {mac} nhưng không board nào trong dự án có MAC này "
                                 f"(MAC các board: {others})")
    return radio, warns, env


# =========================================================================== G4b: Wi-Fi + TCP/UDP + MQTT (28.2)
WIFI_MAX_APS = 4
_WIFI_USE = re.compile(r"\bWiFi\s*\.\s*begin\s*\(|\besp_wifi_connect\s*\(")
_WIFI_BEGIN_SSID = re.compile(r"\bWiFi\s*\.\s*begin\s*\(\s*\"((?:[^\"\\]|\\.)*)\"")
# SSID qua hằng/biến (mẫu phổ biến): const char *SSID = "X";  char ssid[] = "X";  #define WIFI_SSID "X"
_WIFI_SSID_CONST = re.compile(r"(?:\b\w*ssid\w*\s*(?:\[\s*\d*\s*\])?\s*=|#\s*define\s+\w*ssid\w*)\s*\"((?:[^\"\\]|\\.)*)\"",
                              re.I)
_HTTPS_USE = re.compile(r"\bWiFiClientSecure\b|\"https://|\besp_tls_")


def wifi_config(raw):
    """Chuẩn hóa khóa `wifi` (28.2) -> ({"default": bool, "aps": [...], "allow_host": bool}, errors)."""
    errs = []
    out = {"default": True, "aps": [], "allow_host": False}
    if raw is None:
        return out, errs
    if not isinstance(raw, dict):
        return out, ['wifi phải là object {"aps": [...]}']
    extra = set(raw) - {"aps", "allow_host"}
    if extra:
        errs.append(f"wifi: khóa lạ {', '.join(sorted(extra))}")
    out["allow_host"] = raw.get("allow_host") is True
    aps = raw.get("aps", [])
    if not isinstance(aps, list) or len(aps) > WIFI_MAX_APS:
        errs.append(f"wifi.aps phải là mảng tối đa {WIFI_MAX_APS} AP")
        aps = aps[:WIFI_MAX_APS] if isinstance(aps, list) else []
    seen = set()
    for i, ap in enumerate(aps):
        where = f"wifi.aps[{i}]"
        if not isinstance(ap, dict):
            errs.append(f"{where} phải là object")
            continue
        ssid, pw = ap.get("ssid"), ap.get("password", "")
        ch, net = ap.get("channel", 1), ap.get("internet", False)
        if not isinstance(ssid, str) or not 1 <= len(ssid.encode("utf-8")) <= 32:
            errs.append(f"{where}: SSID phải là chuỗi 1–32 byte")
            continue
        if ssid in seen:
            errs.append(f"wifi: SSID '{ssid}' trùng")
            continue
        if not isinstance(pw, str) or not (pw == "" or 8 <= len(pw) <= 63):
            errs.append(f"{where} ('{ssid}'): mật khẩu phải rỗng (mạng mở) hoặc 8–63 ký tự (WPA2)")
            continue
        if isinstance(ch, bool) or not isinstance(ch, int) or not 1 <= ch <= 13:
            errs.append(f"{where} ('{ssid}'): kênh phải là 1–13")
            continue
        seen.add(ssid)
        out["aps"].append({"ssid": ssid, "password": pw, "channel": ch, "internet": net is True})
    out["default"] = not out["aps"]
    return out, errs


def node_ips(node_ids):
    """IP cố định (28.2): node thứ i -> 192.168.4.(10 + i)."""
    return {nid: f"192.168.4.{11 + i}" for i, nid in enumerate(node_ids)}


def _wifi_info(raw, node_files_by_id, boards_by_id):
    """-> (wifi chuẩn hóa, errors, warnings, {node: {"ip", "wifi"}})."""
    cfg, errs = wifi_config(raw)
    warns, info = [], {}
    ips = node_ips(list(node_files_by_id))
    for n, files in node_files_by_id.items():
        esp = (boards_by_id.get(n) or "").startswith("esp32")
        texts = _code_texts(files)
        uses = esp and any(_WIFI_USE.search(c) for c in texts.values())
        info[n] = {"ip": ips[n] if esp else None, "wifi": uses}
        if not uses:
            continue
        if cfg["aps"]:
            names = [a["ssid"] for a in cfg["aps"]]
            for c in texts.values():
                for m in list(_WIFI_BEGIN_SSID.finditer(c)) + list(_WIFI_SSID_CONST.finditer(c)):
                    ssid = m.group(1)
                    if ssid not in names:
                        w = (f"code {n} vào Wi-Fi '{ssid}' nhưng dự án chỉ có AP "
                             + ", ".join(f"'{x}'" for x in names) + " (sửa SSID trong code hoặc thêm AP)")
                        if w not in warns:
                            warns.append(w)
        if any(_HTTPS_USE.search(c) for c in texts.values()):
            w = f"{n} dùng HTTPS/WiFiClientSecure: HTTPS chưa có trong mô phỏng (kết nối sẽ báo lỗi), dùng http://"
            if w not in warns:
                warns.append(w)
    return cfg, errs, warns, info


# ---------------------------------------------------------------- U1 (30.3): nhóm/tags linh kiện, Nối theo code
PART_GROUPS = {
    "board": "Board", "sense": "Cảm nhận", "input": "Nhập liệu", "display": "Hiển thị",
    "actuator": "Điều khiển", "comm": "Giao tiếp & thời gian", "material": "Vật liệu", "visual": "Chỉ hình",
}
_PART_GROUP = {"ds3231": "comm", "ds1307": "comm", "can_xcvr": "comm"}
_PART_TITLE = {
    "dht": "Cảm biến nhiệt độ & độ ẩm — DHT11/DHT22",
    "hcsr04": "Cảm biến khoảng cách siêu âm — HC-SR04",
    "lm75": "Cảm biến nhiệt độ I2C — LM75",
    "pir": "Cảm biến chuyển động (có người) — PIR HC-SR501",
    "line": "Cảm biến dò line — TCRT5000",
    "relay": "Relay (rơ-le) 1 kênh — đóng ngắt tải",
    "hx711": "Cân điện tử — HX711 + loadcell",
    "seg7": "LED 7 đoạn 4 số — TM1637",
    "oled": "Màn OLED 0.96 inch — SSD1306",
    "lcd1602": "Màn LCD 16×2 I2C — LCD 1602",
    "lcd2004": "Màn LCD 20×4 I2C — LCD 2004",
    "ds3231": "Đồng hồ thời gian thực — DS3231",
    "ds1307": "Đồng hồ thời gian thực — DS1307",
    "ds18b20": "Cảm biến nhiệt độ 1-Wire — DS18B20 (tối đa 4 trên một dây)",
    "ws2812": "Dải LED RGB nối tiếp — WS2812 / NeoPixel",
    "max7219": "Ma trận LED 8×8 — MAX7219 (FC-16, nối chuỗi 1–4 module)",      # P4.0 (42.3)
    "mcp3008": "Bộ chuyển đổi ADC 10 bit SPI — MCP3008",
    "servo": "Servo — SG90",
    "motor": "Động cơ DC + mạch cầu — L298N",
    "stepper": "Động cơ bước — 28BYJ-48 + ULN2003",
    "sr595": "Mở rộng ngõ ra — 74HC595 + 8 LED",
    "encoder": "Núm xoay — Encoder KY-040",
    "limit_switch": "Công tắc hành trình",                    # P1 (31.2)
    "hall_a3144": "Cảm biến Hall — A3144",
    "vibration_sw420": "Cảm biến rung — SW-420",
    "tilt": "Cảm biến nghiêng — SW-520D",
    "joystick": "Joystick 2 trục — KY-023",
    "bme280": "Cảm biến nhiệt độ, độ ẩm, áp suất — BME280",      # P2a (32.2)
    "bh1750": "Cảm biến ánh sáng I2C — BH1750",
    "ads1115": "Bộ chuyển đổi ADC 16 bit — ADS1115",       # P2b (33.2)
    "ina219": "Cảm biến dòng/áp I2C — INA219",
    "mcp23017": "Mở rộng 16 chân GPIO I2C — MCP23017",          # P2c (34.3)
    "pca9685": "Mở rộng 16 kênh PWM / servo I2C — PCA9685",
}
_PART_TAGS = {
    "led": "den, đèn, light, led",
    "button": "nut, nút, bam, bấm, button, switch, công tắc",
    "pot": "bien tro, biến trở, nut xoay, núm, potentiometer, adc",
    "servo": "servo, motor, cua, cửa, góc",
    "hx711": "can, cân, khoi luong, khối lượng, loadcell, weight",
    "buzzer": "coi, còi, chuông, buzzer, tone, âm thanh",
    "seg7": "7 doan, 7 đoạn, so, số, display, tm1637",
    "dht": "nhiet do, nhiệt độ, do am, độ ẩm, temperature, humidity",
    "hcsr04": "khoang cach, khoảng cách, sieu am, siêu âm, distance, ultrasonic",
    "rgb": "den, đèn, mau, màu, rgb, led",
    "oled": "man hinh, màn hình, oled, display, screen",
    "lm75": "nhiet do, nhiệt độ, temperature, i2c",
    "lcd1602": "man hinh, màn hình, lcd, chu, chữ, display",
    "ds3231": "dong ho, đồng hồ, gio, giờ, rtc, clock, time",
    "pir": "chuyen dong, chuyển động, co nguoi, có người, motion, pir",
    "line": "do line, dò line, vach, vạch, xe do line, tracking",
    "obstacle": "vat can, vật cản, hong ngoai, hồng ngoại, ir, obstacle",
    "reed": "cong tac tu, công tắc từ, nam cham, nam châm, cua, cửa, door, magnet",
    "ldr": "anh sang, ánh sáng, quang tro, quang trở, light, lux",
    "soil": "do am dat, độ ẩm đất, tuoi cay, tưới cây, soil, moisture",
    "mq2": "gas, khi gas, khí gas, khoi, khói, smoke",
    "rain": "mua, mưa, nuoc, nước, rain",
    "relay": "ro le, rơ-le, relay, dong ngat, đóng ngắt, quat, quạt, bom, bơm",
    "lcd2004": "man hinh, màn hình, lcd, display",
    "ds1307": "dong ho, đồng hồ, rtc, clock, time",
    "ds18b20": "nhiet do, nhiệt độ, 1-wire, onewire, dallas, dau do, đầu dò, temperature, probe",
    "ws2812": "led day, led dây, dai led, dải led, neopixel, rgb, ws2812, led strip, pixel",
    "max7219": "ma tran led, ma trận led, led matrix, 8x8, max7219, fc-16, spi, hien thi, hiển thị, display",
    "mcp3008": "adc, adc 10 bit, chuyen doi, chuyển đổi, do dien ap, đo điện áp, mcp3008, analog, spi",
    "motor": "dong co, động cơ, motor, banh xe, bánh xe, xe, l298n",
    "stepper": "dong co buoc, động cơ bước, stepper, 28byj",
    "sr595": "mo rong, mở rộng, shift register, 74hc595, led",
    "encoder": "nut xoay, núm xoay, encoder, rotary",
    "keypad": "ban phim, bàn phím, keypad, mat khau, mật khẩu",
    "can_xcvr": "can bus, o to, ô tô, transceiver",
    "limit_switch": "hanh trinh, hành trình, cong tac hanh trinh, công tắc hành trình, can gat, cần gạt, "
                    "limit switch, endstop, micro switch",
    "hall_a3144": "hall, nam cham, nam châm, tu truong, từ trường, dem vong, đếm vòng, a3144, ky003, magnet",
    "vibration_sw420": "rung, chan dong, chấn động, vibration, sw420, sw-420",
    "tilt": "nghieng, nghiêng, do nghieng, đổ, tilt, sw520, sw-520d",
    "joystick": "joystick, can dieu khien, cần điều khiển, tay cam, tay cầm, 2 truc, 2 trục, ky023, ky-023",
    "bme280": "nhiet do, nhiệt độ, do am, độ ẩm, ap suat, áp suất, thoi tiet, thời tiết, bme280, gy-bme280, "
              "temperature, humidity, pressure, i2c",
    "bh1750": "anh sang, ánh sáng, do sang, độ sáng, lux, bh1750, gy-302, light, i2c",
    "ads1115": "adc, adc 16 bit, chuyen doi, chuyển đổi, do dien ap, đo điện áp, ads1115, ads1x15, analog, i2c",
    "ina219": "dong dien, dòng điện, dien ap, điện áp, cong suat, công suất, ampe, current, power, ina219, i2c",
    "mcp23017": "mo rong chan, mở rộng chân, gpio, io expander, them chan, thêm chân, nut, nút, led, mcp23017, i2c",
    "pca9685": "pwm, servo, 16 kenh, 16 kênh, dieu khien servo, điều khiển servo, led, pca9685, servo driver, i2c",
}
PART_POPULAR = ("led", "button", "pot", "pir", "dht", "relay", "servo", "lcd1602", "oled")
POPULAR_BOARDS = ("esp32_arduino", "nucleo_f446re")

_parts_f7 = parts


def parts():  # noqa: F811 — U1 bọc parts() của F7/H1, chỉ thêm trường
    """Danh mục linh kiện (16.2 + 22.2 + 26.2 + 30.3): thêm `group`, `title`, `tags`, `popular`;
    `groups` + `popular_boards` ở gốc. Không đổi `name`/`type`/`category`."""
    out = _parts_f7()
    for p in out["parts"]:
        cat = p.get("category")
        p["group"] = _PART_GROUP.get(p["type"], {"sensor": "sense"}.get(cat, cat if cat in PART_GROUPS else "comm"))
        p["title"] = _PART_TITLE.get(p["type"], p["name"])
        p["tags"] = [t.strip() for t in _PART_TAGS.get(p["type"], "").split(",") if t.strip()]
        p["popular"] = p["type"] in PART_POPULAR
    out["groups"] = dict(PART_GROUPS)
    out["popular_boards"] = list(POPULAR_BOARDS)
    return out


_CP_DEFINE = re.compile(r"^[ \t]*#[ \t]*define[ \t]+([A-Za-z_]\w*)[ \t]+\(?[ \t]*([A-Za-z_0-9]+)[ \t]*\)?[ \t]*(?://.*|/\*.*)?$",
                        re.M)
_CP_CONST = re.compile(r"^[ \t]*(?:static[ \t]+)?(?:const(?:expr)?[ \t]+)?(?:unsigned[ \t]+)?"
                       r"(?:int|uint8_t|uint16_t|uint32_t|int8_t|byte|short|long|gpio_num_t|pin_size_t)[ \t]+"
                       r"(?:const[ \t]+)?([A-Za-z_]\w*)[ \t]*=[ \t]*([A-Za-z_0-9]+)[ \t]*;", re.M)
# tên hằng -> (part type, role). Thứ tự quan trọng: TRIG/ECHO trước; LED sau cùng.
_CP_GUESS = (
    (r"TRIG", "hcsr04", "trig"), (r"ECHO", "hcsr04", "echo"), (r"PIR|MOTION", "pir", "pin"),
    (r"DHT", "dht", "pin"), (r"SERVO", "servo", "pin"), (r"RELAY|RELE", "relay", "pin"),
    (r"BUZ|BEEP|SPEAKER|COI", "buzzer", "pin"), (r"POT|KNOB", "pot", "pin"), (r"LDR|LIGHT|PHOTO", "ldr", "pin"),
    (r"SOIL", "soil", "pin"), (r"GAS|MQ2|SMOKE", "mq2", "pin"), (r"RAIN", "rain", "pin"),
    (r"LINE", "line", "pin"), (r"OBST", "obstacle", "pin"),
    (r"ONE_?WIRE|DS18B?20|DALLAS", "ds18b20", "pin"),                      # P3 (35.6): trước LED
    (r"NEO_?PIXEL|WS2812|LED_?STRIP|STRIP|PIXEL", "ws2812", "pin"),
    (r"MAX_?7219.*CS|MATRIX.*CS|^CS_?MAX|LOAD", "max7219", "cs"),            # P4.0 (42.3): trước LED
    (r"MCP_?3008.*CS|ADC.*CS|^CS_?(MCP|ADC)", "mcp3008", "cs"),
    # P1 (31.5): trước REED/MAGNET và BTN/SW
    (r"JOY.*X|VRX|^JX$", "joystick", "x"), (r"JOY.*Y|VRY|^JY$", "joystick", "y"),
    (r"JOY.*(SW|BTN)", "joystick", "sw"), (r"HALL", "hall_a3144", "pin"),
    (r"LIMIT|ENDSTOP|HANH_?TRINH", "limit_switch", "pin"), (r"TILT|NGHIENG", "tilt", "pin"),
    (r"VIB|RUNG|SW420|SHAKE", "vibration_sw420", "pin"),
    (r"REED|DOOR|MAGNET", "reed", "pin"),
    (r"BTN|BUTTON|NUT|KEY(?!PAD)|^B\d$|^SW\d?$", "button", "pin"), (r"LED|LAMP|DEN|^LD\d$", "led", "pin"),
)


def _cp_guess(name):
    up = name.upper()
    for pat, t, role in _CP_GUESS:
        if re.search(pat, up):
            return {"type": t, "role": role}
    return None


def _cp_pin_from_value(profile, v):
    """Giá trị hằng -> tên chân board (None nếu không phải chân của board)."""
    names = {p["name"] for p in profile.get("pins", [])}
    v = v.strip()
    m = re.fullmatch(r"GPIO_NUM_(\d+)", v)
    if m:
        v = m.group(1)
    if profile.get("family") == "rp2":                   # M4: 25 / GP25 / LED_BUILTIN / PICO_DEFAULT_LED_PIN
        if v.upper() in ("LED_BUILTIN", "PICO_DEFAULT_LED_PIN"):
            return "GP25"
        n = _rp2_name(v)
        return n if n in names else None
    if profile.get("family") == "avr":                   # M3: 13 / D13 / A0 / LED_BUILTIN
        if v.upper() == "LED_BUILTIN":
            return "D13"
        n = _avr_name(profile, v)
        return n if n in names else None
    if profile.get("family") == "esp32":
        if v.isdigit() and f"GPIO{int(v)}" in names:
            return f"GPIO{int(v)}"
        if v.upper().startswith("GPIO") and v.upper() in names:
            return v.upper()
        if v.upper() == "LED_BUILTIN":
            return "GPIO2"
        return None
    if re.fullmatch(r"P[A-K]\d{1,2}", v.upper()) and v.upper() in names:   # kiểu Arduino STM32: PA5
        return v.upper()
    return None


def _cp_scan(texts):
    """Mọi hằng (#define / const) trong code: [(name, value, file, line)]."""
    out = []
    for path, text in sorted(texts.items()):
        for rx in (_CP_DEFINE, _CP_CONST):
            for m in rx.finditer(text):
                const = rx is _CP_DEFINE or bool(re.match(r"\s*(?:static\s+)?const", m.group(0)))
                out.append((m.group(1), m.group(2), path, text.count("\n", 0, m.start()) + 1, const))
    return out


def _cp_node(files, node):
    """(profile, analysis, file của node, instance scene của node) cho dự án một/nhiều board."""
    kept, _, _ = normalize(files)
    multi = "system.json" in kept
    node = node or "main"
    nfiles = node_files(files, node)
    info = _analyze(nfiles)
    if not info.get("board"):
        raise ProjectError(f"Node '{node}' chưa nhận ra board")
    profile = board_profile(info["board"])
    raw_scene = kept.get("scene.json") if multi else nfiles.get("scene.json")
    scene = None
    if raw_scene:
        try:
            scene = json.loads(raw_scene)
        except ValueError:
            scene = None
    insts = []
    for it in (scene or {}).get("instances") or []:
        if isinstance(it, dict) and it.get("slot") is not None:
            if not multi or (it.get("node") or "main") == node:
                insts.append(it)
    return profile, info, nfiles, insts


def code_pins(files, node=None):
    """Hằng chân trong code của node (30.3) — cho ô "Nối theo code" của UI.

    {"board", "constants": [{"name","pin","file","line","guess":{"type","role"}|null}],
     "unresolved": [{"name","value","file","line","why"}]}.
    HAL: `#define X_Pin GPIO_PIN_n` + `#define X_GPIO_Port GPIOx` -> PXn (name = X)."""
    profile, info, nfiles, _ = _cp_node(files, node)
    found = _cp_scan(_code_texts(nfiles))
    names = {p["name"] for p in profile.get("pins", [])}
    hal_pin = {n[:-4]: (v, f, ln) for n, v, f, ln, _ in found if n.endswith("_Pin") and v.startswith("GPIO_PIN_")}
    hal_port = {n[:-10]: v for n, v, f, ln, _ in found if n.endswith("_GPIO_Port") and re.fullmatch(r"GPIO[A-K]", v)}
    consts, unresolved, seen = [], [], set()
    for base, (v, f, ln) in hal_pin.items():
        num = v[len("GPIO_PIN_"):]
        port = hal_port.get(base)
        pin = f"P{port[-1]}{num}" if port and num.isdigit() else None
        if pin and pin in names:
            consts.append({"name": base, "pin": pin, "file": f, "line": ln, "guess": _cp_guess(base)})
        else:
            unresolved.append({"name": base + "_Pin", "value": v, "file": f, "line": ln,
                               "why": f"{profile['name']} không có chân {pin} trên header" if pin
                               else f"thiếu #define {base}_GPIO_Port"})
    for n, v, f, ln, const in found:
        if n in seen or n.endswith("_GPIO_Port") or n.endswith("_Pin"):
            continue
        g = _cp_guess(n)
        named_pin = bool(re.search(r"PIN|GPIO", n.upper()))
        # chỉ coi là chân khi tên nói vậy (ledPin, PIR_GPIO) hoặc là hằng mang tên linh kiện (#define PIR 4);
        # biến thường như `uint32_t lightUntil = 0;` không phải chân
        if not (named_pin or (g is not None and const)):
            continue
        pin = _cp_pin_from_value(profile, v)
        if pin:
            consts.append({"name": n, "pin": pin, "file": f, "line": ln, "guess": g})
            seen.add(n)
        elif named_pin and re.fullmatch(r"\d+|GPIO_NUM_\d+|P[A-K]\d{1,2}", v):
            unresolved.append({"name": n, "value": v, "file": f, "line": ln,
                               "why": f"{profile['name']} không có chân '{v}' trên header"})
    consts.sort(key=lambda c: (c["file"], c["line"]))
    return {"board": info["board"], "constants": consts, "unresolved": unresolved}


def pin_defines(files, node=None, style=None):
    """Dòng #define cho các linh kiện đã nối của node (30.3, chiều ngược của Nối theo code).

    {"style": "arduino|idf|hal|pico_sdk", "lines": [...], "snippet": "..."}. HAL: `X_Pin GPIO_PIN_n` + `X_GPIO_Port GPIOx`.
    M4: pico_sdk / arduino trên Pico -> `X_PIN n` (số GP)."""
    if style is not None and style not in ("arduino", "idf", "hal", "pico_sdk"):
        raise ProjectError(f"style '{style}' không hợp lệ (arduino | idf | hal | pico_sdk)")
    profile, info, nfiles, insts = _cp_node(files, node)
    if style is None:
        style = ("hal" if str(profile.get("family", "")).startswith("stm32")
                 else "idf" if info["board"].endswith("_idf")
                 else "pico_sdk" if profile.get("framework") == "pico_sdk" else "arduino")
    by_slot = {it["slot"]: it for it in insts}
    counts, lines = {}, []
    for c in info.get("connections") or []:
        slot, role, pin = c.get("slot"), c.get("role"), c.get("pin")
        if not slot or not pin or str(slot).startswith("i2c") or ":" in str(pin):    # P2c: chân mở rộng không #define
            continue
        typ = (by_slot.get(slot) or {}).get("type") or _default_type(slot)
        base = re.sub(r"[^A-Z0-9]", "_", typ.upper())
        if role not in ("pin", "."):
            base = f"{base}_{re.sub(r'[^A-Z0-9]', '_', str(role).upper())}"
        counts[base] = counts.get(base, 0) + 1
        name = base if counts[base] == 1 else f"{base}{counts[base]}"
        if style == "hal":
            m = re.fullmatch(r"P([A-K])(\d{1,2})", pin)
            if not m:
                continue
            nm = name
            lines += [f"#define {nm}_Pin GPIO_PIN_{m.group(2)}", f"#define {nm}_GPIO_Port GPIO{m.group(1)}"]
        else:
            m = re.fullmatch(r"(?:GPIO|GP)(\d+)", pin)          # M4: GPn của Pico -> n
            val = (f"GPIO_NUM_{m.group(1)}" if style == "idf" else m.group(1)) if m else pin
            lines.append(f"#define {name}_PIN {val}")
    snippet = "// Chân theo đấu dây trong VHAL (Nối theo code)\n" + "".join(l + "\n" for l in lines)
    return {"style": style, "lines": lines, "snippet": snippet}


# =========================================================================== H2: cấu hình kiểu CubeMX (29)
class _SelfRef:
    """Cho config.py gọi ngược vào module này (dù bridge nạp project.py dưới tên khác, không có trong sys.modules)."""

    def __getattr__(self, name):
        try:
            return globals()[name]
        except KeyError:
            raise AttributeError(name) from None


def _load_h2():
    """Nạp config.py (H2) riêng cho bản module project này — ProjectError là cùng một lớp với module gọi."""
    import importlib.util
    spec = importlib.util.spec_from_file_location(f"{__name__}_h2config", Path(__file__).with_name("config.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    mod.P = _SelfRef()
    return mod


_h2 = _load_h2()
pin_choices = _h2.pin_choices
clock_tree = _h2.clock_tree
config_report = _h2.config_report
config_from_code = _h2.config_from_code
ioc_to_pinout = _h2.ioc_to_pinout
validate_pinout = _h2.validate_pinout
config_codegen = _h2.config_codegen


# --------------------------------------------------------------------------- M3 (38.4): kiểm AVR bằng avr-gcc thật
def avr_check(board, files, *, timeout=30, cancel=None):
    """Biên dịch thật cho chip AVR (không chạy): int16, flash/RAM, lỗi biên dịch. -> dict theo PROJECT_SPEC 38.4.
    `files`: file của MỘT node (dict path -> nội dung, hoặc danh sách {path, content}). Bridge gọi song song với
    build native (bridge/avr.py); hàm tự dừng gcc khi `cancel` (threading.Event) bật."""
    import importlib.util
    profile = board_profile(board)
    if profile.get("family") != "avr":
        raise ProjectError(f"avr_check chỉ dùng cho board AVR ({board} là {profile.get('family')})")
    kept, _, _ = normalize(files)
    spec = importlib.util.spec_from_file_location("vhal_avr_check", Path(__file__).with_name("avr_check.py"))
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod.avr_check(profile, kept, timeout=timeout, cancel=cancel)


def lab_wiring(lab, board):
    """M3 (38.3): đấu dây của lab cho `board`: lab.json "wiring" gộp nông với "wiring_by_board"[board] (nếu có).
    VD Lab 03 trên Uno/Nano: LED0 ở D9 (chân PWM) thay vì D13."""
    base = lab.get("wiring")
    over = (lab.get("wiring_by_board") or {}).get(board)
    if over is None:
        return base
    return {**(base or {}), **over}

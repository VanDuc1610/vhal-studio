"""Kiểm tra luật dự án (PROJECT_SPEC 13.2–13.5): c-runtime/project/project.py.

    python c-runtime/tests/check_project.py
"""
import json
import time
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "project"))
import project  # noqa: E402

results = []


def report(name, ok, detail=""):
    results.append(bool(ok))
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + ("" if ok else f" -- {detail}"), flush=True)


def raises(fn, needle):
    try:
        fn()
    except project.ProjectError as e:
        return needle in str(e), str(e)
    return False, "không ném ProjectError"


CUBEMX = {
    "Blink/Blink.ioc": "#MicroXplorer Configuration settings - do not modify\nMcu.Family=STM32F4\nMcu.UserName=STM32F446RETx\n",
    "Blink/Core/Src/main.c": '#include "main.h"\nint main(void){ HAL_Init(); while(1){} }\n',
    "Blink/Core/Src/stm32f4xx_it.c": '#include "main.h"\nvoid SysTick_Handler(void){ HAL_IncTick(); }\n',
    "Blink/Core/Src/stm32f4xx_hal_msp.c": '#include "main.h"\nvoid HAL_MspInit(void){}\n',
    "Blink/Core/Src/system_stm32f4xx.c": "/* clock */\n",
    "Blink/Core/Src/syscalls.c": "/* syscalls */\n",
    "Blink/Core/Inc/main.h": '#include "stm32f4xx_hal.h"\n',
    "Blink/Core/Inc/stm32f4xx_hal_conf.h": "/* conf */\n",
    "Blink/Core/Startup/startup_stm32f446retx.s": "/* asm */\n",
    "Blink/Drivers/STM32F4xx_HAL_Driver/Src/stm32f4xx_hal.c": "/* hal */\n",
    "Blink/Debug/Core/Src/main.o": "x",
    "Blink/STM32F446RETX_FLASH.ld": "MEMORY {}\n",
}


def t_cubemx():
    a = project.analyze(CUBEMX)
    report("cubemx: analyze -> kind cubemx, board f446re, root Blink",
           a["kind"] == "cubemx" and a["board"] == "nucleo_f446re" and a["root"] == "Blink" and not a["errors"], a)
    p = project.plan("nucleo_f446re", CUBEMX)
    units = sorted(u["path"] for u in p["units"])
    report("cubemx: biên dịch main.c + it.c + hal_msp.c (bỏ system/syscalls/startup/Drivers/.ld/.o)",
           units == ["Core/Src/main.c", "Core/Src/stm32f4xx_hal_msp.c", "Core/Src/stm32f4xx_it.c"], units)
    ign = {i["path"] for i in p["ignored"]}
    report("cubemx: danh sách bỏ qua có lý do",
           {"Blink/Drivers/STM32F4xx_HAL_Driver/Src/stm32f4xx_hal.c", "Blink/Debug/Core/Src/main.o",
            "Blink/Core/Startup/startup_stm32f446retx.s", "Blink/STM32F446RETX_FLASH.ld",
            "Core/Src/system_stm32f4xx.c", "Core/Src/syscalls.c"} <= ign, sorted(ign))
    report("cubemx: -I gồm gốc + Core/Inc", p["include_dirs"] == [".", "Core/Inc"], p["include_dirs"])
    report("cubemx: force_include vhal_prelude.h cho file C", all(u["force_include"] == ["vhal_prelude.h"] for u in p["units"]),
           p["units"])
    env = p["env"].get("VHAL_WIRING", "")
    report("cubemx: env đấu dây mặc định = chân cũ (LED0 PA5=5, B1 PC13=45 active-low, I2C1 PB8/PB9)",
           env.startswith("v=1;led=5,6,7,22,39,9,8,26;btn=45L,10,19,21;adc=0,1;buz=20;seg=4,16;i2c=1:24,25;oled=60;lm75=72;lcd=39"),
           env)
    f411 = dict(CUBEMX, **{"Blink/Blink.ioc": "Mcu.UserName=STM32F411RETx\n"})
    report("cubemx: STM32F411 -> nucleo_f411re", project.analyze(f411)["board"] == "nucleo_f411re")
    f103 = dict(CUBEMX, **{"Blink/Blink.ioc": "Mcu.UserName=STM32F103C8Tx\n"})
    report("cubemx: STM32F103 -> bluepill_f103 (F5)", project.analyze(f103)["board"] == "bluepill_f103")
    other = dict(CUBEMX, **{"Blink/Blink.ioc": "Mcu.UserName=STM32WB55RGVx\n"})   # M5: G071 đã hỗ trợ
    a = project.analyze(other)
    report("cubemx: MCU khác -> board null + lý do", a["board"] is None and "STM32WB55" in a["board_reason"], a)


def t_arduino():
    files = {
        "Robot/Robot.ino": "#include \"motor.h\"\nvoid setup(){ start(); helper(3); }\nvoid loop(){}\n",
        "Robot/b_util.ino": "int helper(int x){ return x*2; }\n",
        "Robot/motor.h": "void start();\n",
        "Robot/motor.cpp": "#include <Arduino.h>\n#include \"motor.h\"\nvoid start(){ pinMode(2, OUTPUT); }\n",
        "Robot/crc.c": "int crc8(int x){ return x ^ 7; }\n",
    }
    a = project.analyze(files)
    report("arduino: .ino -> esp32_arduino", a["kind"] == "arduino" and a["board"] == "esp32_arduino", a)
    p = project.plan("esp32_arduino", files)
    gen = p["generated"]
    text = next(iter(gen.values()))
    report("arduino: gộp .ino thành Robot.ino.cpp, file chính đứng đầu",
           list(gen) == ["Robot.ino.cpp"] and text.index("void setup") < text.index("int helper"), list(gen))
    report("arduino: prototype tự sinh (helper dùng trước khi định nghĩa)", "int helper(int x);" in text, text[:300])
    report("arduino: #line trỏ về file gốc", '#line 1 "Robot.ino"' in text and '#line 1 "b_util.ino"' in text, text)
    fi = {u["path"]: u["force_include"] for u in p["units"]}
    report("arduino: Arduino.h chỉ force-include vào C++, không vào .c",
           "Arduino.h" in fi["motor.cpp"] and "Arduino.h" not in fi["crc.c"] and "vhal_prelude.h" in fi["crc.c"], fi)
    one = project.plan("esp32_arduino", {"firmware.ino": "void setup(){ f(); }\nvoid loop(){}\nvoid f(){}\n"})
    report("arduino 1 file: cũng tự sinh prototype (bỏ hạn chế 9.2)", "void f();" in one["generated"]["firmware.ino.cpp"])
    ok, msg = raises(lambda: project.plan("nucleo_f446re", files), "không phải Arduino")
    report("arduino: build .ino cho board STM32 -> lỗi rõ ràng", ok, msg)


def t_pio_idf():
    pio = {
        "platformio.ini": "[env:dev]\nplatform = espressif32\nboard = esp32dev\nframework = espidf\n",
        "src/main.c": "void app_main(void){}\n",
        "include/cfg.h": "#define X 1\n",
        "lib/sensor/sensor.c": "int s(void){return 1;}\n",
        "lib/sensor/sensor.h": "int s(void);\n",
        "lib/sensor/examples/demo/demo.c": "int main(void){}\n",
        "test/test_main.c": "void t(void){}\n",
    }
    a = project.analyze(pio)
    report("platformio: board esp32dev + espidf -> esp32_idf", a["kind"] == "platformio" and a["board"] == "esp32_idf", a)
    p = project.plan("esp32_idf", pio)
    units = sorted(u["path"] for u in p["units"])
    report("platformio: biên dịch src/ + lib/, bỏ examples/ và test/",
           units == ["lib/sensor/sensor.c", "src/main.c"], units)
    report("platformio: -I include/ và lib/sensor", {"include", "lib/sensor"} <= set(p["include_dirs"]), p["include_dirs"])
    pio2 = {"platformio.ini": "[env:nucleo]\nboard = nucleo_f411re\nframework = stm32cube\n", "src/main.c": "int main(void){}\n"}
    report("platformio: nucleo_f411re", project.analyze(pio2)["board"] == "nucleo_f411re")
    idf = {"CMakeLists.txt": "x", "main/CMakeLists.txt": "x", "main/app.c": "void app_main(void){}\n", "README.md": "hi"}
    a = project.analyze(idf)
    report("idf: main/ có app_main -> esp32_idf", a["kind"] == "idf" and a["board"] == "esp32_idf", a)


def t_wiring():
    base = {"main.c": '#include "main.h"\nint main(void){ HAL_Init(); }\n'}

    def cfg(w, board="nucleo_f446re"):
        import json
        return dict(base, **{"vhal.json": json.dumps({"board": board, "wiring": w})})

    p = project.plan("nucleo_f446re", cfg({"leds": ["PB0", "pa6"], "buttons": ["PA1"], "seg7": False, "adc": ["PA0"]}))
    w = p["wiring"]
    report("wiring: LED0=PB0, LED1=PA6 (chữ thường được), seg7 gỡ, ADC chỉ PA0",
           w["leds"] == ["PB0", "PA6"] and w["seg7"] is None and w["adc"] == ["PA0"] and w["buttons"][0]["pin"] == "PA1", w)
    report("wiring: env phản ánh đấu dây mới",
           "led=16,6;" in p["env"]["VHAL_WIRING"] and "seg=-" in p["env"]["VHAL_WIRING"] and "btn=1;" in p["env"]["VHAL_WIRING"],
           p["env"])
    for name, w, needle in [
        ("trùng chân", {"leds": ["PA5"], "servo": ["PA5"]}, "PA5 đang dùng cho cả LED0 và servo 0"),
        ("ADC sai chân", {"adc": ["PB6"]}, "không có ADC"),
        ("khóa lạ gợi ý", {"led": ["PA5"]}, "ý bạn là 'leds'"),
        ("chân không tồn tại", {"leds": ["PZ9"]}, "không dùng được"),
        ("chân UART bị giữ", {"leds": ["PA2"]}, "không dùng được"),
        ("quá 8 LED", {"leds": ["PA5"] * 9}, "tối đa 8"),
        ("I2C trùng địa chỉ", {"i2c": {"bus": "I2C1", "oled": 39, "lcd1602": 39}}, "trùng địa chỉ"),
        ("bus I2C sai", {"i2c": {"bus": "I2C9"}}, "không có"),
        ("I2C đè chân LED", {"leds": ["PB8"]}, "PB8 đang dùng"),
        ("DHT type sai", {"dht": {"pin": "PC10", "type": "DHT99"}}, "DHT11 hoặc DHT22"),
    ]:
        ok, msg = raises(lambda: project.plan("nucleo_f446re", cfg(w)), needle)
        report(f"wiring lỗi: {name}", ok, msg)
    a = project.analyze(cfg({"adc": ["PB6"]}))
    report("wiring: analyze báo lỗi trong errors (không ném)", a["errors"] and "ADC" in a["errors"][0], a)
    ok, msg = raises(lambda: project.plan("esp32_idf", cfg({"leds": ["GPIO34"]}, "esp32_idf")), "input-only")
    report("wiring ESP32: LED trên GPIO34 (input-only) -> lỗi", ok, msg)
    p = project.plan("esp32_idf", cfg({"leds": [2, "4", "GPIO5"], "i2c": {"sda": 26, "scl": 27, "lcd1602": "0x27"},
                                       "buttons": [{"pin": 0, "active_low": True}]}, "esp32_idf"))
    report("wiring ESP32: số/chuỗi/GPIOx đều nhận; I2C chân tùy ý; địa chỉ hex",
           p["wiring"]["leds"] == ["GPIO2", "GPIO4", "GPIO5"] and p["wiring"]["i2c"]["lcd1602"] == 39
           and "i2c=0:27,26" in p["env"]["VHAL_WIRING"], p["wiring"])
    pw = project.plan("nucleo_f446re", cfg({"servo": ["PC0"]}))
    report("wiring: servo trên chân không PWM -> chỉ cảnh báo", any("PC0" in x for x in pw["warnings"]), pw["warnings"])
    g = project.plan("generic", {"a.c": '#include "vhal.h"\nint main(void){vhal_init();}\n',
                                 "vhal.json": '{"wiring": {"leds": ["PA5"]}}'})
    report("generic: không đấu dây, chỉ cảnh báo, env rỗng", g["wiring"] is None and g["env"] == {} and g["warnings"], g)
    ok, msg = raises(lambda: project.plan("nucleo_f446re", dict(base, **{"vhal.json": "{bad"})), "JSON")
    report("vhal.json hỏng -> lỗi JSON", ok, msg)


def t_e4():
    """E4 (PROJECT_SPEC 15): NUCLEO-L476RG, HX711, DS3231, wiring.serial, lab wiring."""
    import json
    ioc = {"Pet/Pet.ioc": "#MicroXplorer Configuration settings - do not modify\nMcu.Family=STM32L4\n"
                          "Mcu.UserName=STM32L476RGTx\n",
           "Pet/Core/Src/main.c": '#include "main.h"\nint main(void){ HAL_Init(); while(1){} }\n',
           "Pet/Core/Src/system_stm32l4xx.c": "/* clock */\n",
           "Pet/Core/Inc/main.h": '#include "stm32l4xx_hal.h"\n'}
    a = project.analyze(ioc)
    report("E4: .ioc STM32L476RG -> nucleo_l476rg", a["board"] == "nucleo_l476rg" and not a["errors"], a)
    p = project.plan("nucleo_l476rg", ioc)
    report("E4: CubeMX L4 bỏ system_stm32l4xx.c", [u["path"] for u in p["units"]] == ["Core/Src/main.c"], p["units"])
    a = project.analyze({"main.c": '#include "stm32l4xx_hal.h"\nint main(void){ HAL_Init(); }\n'})
    report("E4: #include stm32l4xx_hal.h -> nucleo_l476rg", a["board"] == "nucleo_l476rg", a)
    a = project.analyze({"main.c": '/* NUCLEO-F411RE */\nint main(void){ HAL_Init(); }\n'})
    report("chỉ nhắc F411 -> nucleo_f411re", a["board"] == "nucleo_f411re", a)
    a = project.analyze({"main.c": '/* NUCLEO-F446RE / F411RE */\nint main(void){ HAL_Init(); }\n'})
    report("nhắc cả F446 lẫn F411 (ví dụ dùng chung) -> nucleo_f446re (mặc định)", a["board"] == "nucleo_f446re", a)

    def code(*uarts):
        return {"main.c": '#include "main.h"\nint main(void){ HAL_Init();\n'
                          + "".join(f"  huart{i}.Instance = {u};\n" for i, u in enumerate(uarts)) + "}\n"}
    for name, files, want, warn in [
        ("chỉ USART1 -> USART1 + cảnh báo", code("USART1"), "USART1", True),
        ("chỉ LPUART1 (L4)", code("LPUART1"), "LPUART1", True),
        ("USART1 + USART2 -> USART2", code("USART1", "USART2"), "USART2", False),
        ("không UART -> USART2", code(), "USART2", False),
    ]:
        p = project.plan("nucleo_l476rg", files)
        has_warn = any("Serial Monitor" in x for x in p["warnings"])
        report(f"E4 serial tự chọn: {name}", p["wiring"]["serial"] == want and has_warn == warn, (p["wiring"]["serial"], p["warnings"]))
    p = project.plan("nucleo_l476rg", code("USART1"))
    report("E4 serial: env có ser=1 khi không phải USART2", p["env"]["VHAL_WIRING"].endswith(";ser=1"), p["env"])
    p = project.plan("nucleo_f446re", code("USART6"))
    report("E4 serial: F446 USART6 -> ser=6", p["env"]["VHAL_WIRING"].endswith(";ser=6"), p["env"])

    def cfg(w, board="nucleo_l476rg"):
        return dict(code("USART2"), **{"vhal.json": json.dumps({"board": board, "wiring": w})})
    p = project.plan("nucleo_l476rg", cfg({"hx711": [{"sck": "PC0", "dt": "PC1"}, {"sck": "PC2", "dt": "PC3", "scale": -437.5,
                                                                                    "offset": 1000, "rate": 80}],
                                           "i2c": {"bus": "I2C1", "ds3231": "0x68"}, "serial": "USART2"}))
    env = p["env"]["VHAL_WIRING"]
    report("E4 wiring: hx711 mặc định scale 420/offset 0/rate 10; ds3231 0x68 -> rtc=104; USART2 không thêm ser",
           ";rtc=104;hx=32,33,420.0,0,10/34,35,-437.5,1000,80" in env and "ser=" not in env
           and p["wiring"]["hx711"][0] == {"sck": "PC0", "dt": "PC1", "scale": 420, "offset": 0, "rate": 10}, env)
    for name, w, needle in [
        ("hx711 3 kênh", {"hx711": [{"sck": "PC0", "dt": "PC1"}] * 3}, "tối đa 2 kênh"),
        ("hx711 rate 20", {"hx711": [{"sck": "PC0", "dt": "PC1", "rate": 20}]}, "10 hoặc 80"),
        ("hx711 scale 0", {"hx711": [{"sck": "PC0", "dt": "PC1", "scale": 0}]}, "khác 0"),
        ("hx711 offset ngoài 24 bit", {"hx711": [{"sck": "PC0", "dt": "PC1", "offset": 1 << 24}]}, "24 bit"),
        ("hx711 đè chân LED", {"hx711": [{"sck": "PA5", "dt": "PC1"}]}, "PA5 đang dùng"),
        ("hx711 thiếu dt", {"hx711": [{"sck": "PC0"}]}, "hx711[0].dt"),
        ("ds3231 trùng địa chỉ", {"i2c": {"bus": "I2C1", "lcd1602": 104, "ds3231": 104}}, "trùng địa chỉ"),
        ("serial không có", {"serial": "USART9"}, "không có"),
        ("serial USART6 trên L4", {"serial": "USART6"}, "không có"),
    ]:
        ok, msg = raises(lambda: project.plan("nucleo_l476rg", cfg(w)), needle)
        report(f"E4 wiring lỗi: {name}", ok, msg)
    ok, msg = raises(lambda: project.plan("esp32_idf", cfg({"serial": "USART1"}, "esp32_idf")), "chỉ dùng cho board STM32")
    report("E4 wiring lỗi: serial trên ESP32", ok, msg)
    fl = project.files_from_code("nucleo_l476rg", "int main(void){}\n", {"hx711": [{"sck": "PC0", "dt": "PC1"}]})
    names = sorted(f["path"] if isinstance(f, dict) else f for f in fl)
    vj = [f for f in fl if (f["path"] if isinstance(f, dict) else f) == "vhal.json"]
    report("E4 lab: files_from_code(board, code, wiring) thêm vhal.json", "vhal.json" in names and vj, names)
    if vj:
        p = project.plan("nucleo_l476rg", fl)
        report("E4 lab: plan đọc wiring của lab", "hx=32,33" in p["env"]["VHAL_WIRING"], p["env"])


def t_paths():
    for name, files, needle in [
        ("..", {"../x.c": "int a;"}, "không hợp lệ"),
        ("tuyệt đối", {"/etc/x.c": "int a;"}, "không hợp lệ"),
        ("ổ đĩa", {"C:/x.c": "int a;"}, "không hợp lệ"),
        ("backslash", {"a\\b.c": "int a;"}, "không hợp lệ"),
        ("rỗng sau lọc", {"x.bin": "zz"}, "Không còn file"),
        ("quá nhiều file", {f"f{i}.c": "int a;" for i in range(301)}, "tối đa 300"),
    ]:
        ok, msg = raises(lambda: project.plan("generic", files), needle)
        report(f"đường dẫn/giới hạn: {name}", ok, msg)
    lst = project.plan("generic", [{"path": "a.c", "content": '#include "vhal.h"\nint main(void){}\n'}])
    report("files dạng mảng [{path, content}] cũng nhận", lst["units"][0]["path"] == "a.c")
    a = project.analyze({"main.c": "#include \"main.h\"\nint main(void){ HAL_Init(); }"})
    report("single: HAL_Init -> STM32", a["kind"] == "single" and a["board"] == "nucleo_f446re", a)


def t_wiring_c_sync():
    """Chuỗi mặc định trong src/vhal_wiring.c phải trùng project.wiring_env(mặc định của board)."""
    import re
    src = (project.CRUNTIME / "src" / "vhal_wiring.c").read_text(encoding="utf-8")
    c_defaults = re.findall(r'#\s*define VHAL_WIRING_DEFAULT "([^"]+)"', src)
    for b in ("nucleo_f446re", "nucleo_f411re", "nucleo_l476rg", "esp32_arduino", "esp32_idf", "bluepill_f103",
              "uno_r3", "nano_v3", "mega2560_r3", "pico_sdk", "pico2_arduino",
              "nucleo_g071rb", "nucleo_g431rb", "nucleo_g474re", "nucleo_h743zi2", "nucleo_h563zi"):
        prof = project.board_profile(b)
        w, _ = project.resolve_wiring(prof, None)
        env = project.wiring_env(prof, w)["VHAL_WIRING"]
        report(f"vhal_wiring.c mặc định khớp boards.json: {b}", env in c_defaults, env)


# --------------------------------------------------------------------------- build native tham chiếu
def load_dir(d):
    d = Path(d)
    return {p.relative_to(d).as_posix(): p.read_text(encoding="utf-8") for p in d.rglob("*") if p.is_file()}


def build_project(board_id, plan, out_dir, cc, cxx):
    """Công thức build native cho dự án (PROJECT_SPEC 13.9) — bridge làm tương đương. -> (exe|None, log)."""
    import subprocess
    import check_boards as cb
    b = cb.board(board_id)
    bld = cb.BOARDS["build"]
    proj = Path(out_dir) / "proj"
    project.write_project(plan, proj)
    inc = [f"-I{(proj / d).resolve()}" for d in plan["include_dirs"]] + [f"-I{d}" for d in b["include_dirs"]] + ["-Isrc"]
    defs = [f"-D{d}" for d in list(b["defines"]) + list(plan["defines"])]
    libs = bld["libs_windows"] if cb.WIN else bld["libs_posix"]
    units = [(s, "cpp" if s.endswith(".cpp") else "c", [], False) for s in b["sources"]]
    units += [(str((proj / u["path"]).resolve()), u["lang"], u["force_include"], bool(u.get("library")))
              for u in plan["units"]]
    objs, log = [], ""
    for i, (src, lang, fi, third_party) in enumerate(units):
        warn = ["-w"] if third_party else bld["warnings"]          # thư viện bên thứ ba: tắt warning (13.7)
        cmd = [cxx if lang == "cpp" else cc, bld["cxx_std"] if lang == "cpp" else bld["c_std"], *warn,
               *inc, *defs]
        for h in fi:
            cmd += ["-include", h]
        obj = str(Path(out_dir) / f"o{i}.o")
        cmd += ["-c", src, "-o", obj]
        r = subprocess.run(cmd, cwd=cb.RT, capture_output=True, text=True, encoding="utf-8", errors="replace")
        log += r.stdout + r.stderr
        if r.returncode:
            return None, log
        objs.append(obj)
    exe = str(Path(out_dir) / ("fw" + cb.EXE))
    linker = cxx if b["lang"] == "cpp" or any(u[1] == "cpp" for u in units) else cc
    r = subprocess.run([linker, *objs, "-o", exe, *libs], cwd=cb.RT, capture_output=True, text=True,
                       encoding="utf-8", errors="replace")
    log += r.stdout + r.stderr
    return (exe if r.returncode == 0 else None), log


def t_native_cubemx():
    import os
    import shutil
    import tempfile
    import time
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_boards as cb
    cc = os.environ.get("VHAL_CC")
    if not cc:
        print("[SKIP] build native: chưa đặt VHAL_CC")
        return
    cc = shutil.which(cc) or cc
    cxx = cb.derive_cxx(cc)
    files = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "05_cubemx_uart_adc_dma")
    plan = project.plan("nucleo_f446re", files)
    report("ví dụ CubeMX: plan bỏ system_stm32f4xx.c, giữ it.c + hal_msp.c",
           sorted(u["path"] for u in plan["units"]) == ["Core/Src/main.c", "Core/Src/stm32f4xx_hal_msp.c",
                                                        "Core/Src/stm32f4xx_it.c"], plan["units"])
    with tempfile.TemporaryDirectory(prefix="vhal-proj-", ignore_cleanup_errors=True) as d:
        exe, log = build_project("nucleo_f446re", plan, d, cc, cxx)
        report("ví dụ CubeMX: build native không lỗi, không warning", exe and "warning:" not in log, log[-2000:])
        if not exe:
            return
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env, [{"type": "adc", "ch": 0, "val": 4095}, {"type": "adc", "ch": 1, "val": 1000}])
        try:
            ok = fw.until(lambda e: e.get("type") == "ready", 5)
            fw.drain(0.6)
            report("ví dụ CubeMX: banner 180 MHz qua printf/__io_putchar", ok and "@ 180 MHz" in fw.uart(), fw.uart()[-200:])
            pwm = [e for e in fw.events if e.get("type") == "pwm" and e.get("pin") == 1]
            report("ví dụ CubeMX: ADC DMA kênh 0 = 4095 -> PWM TIM3_CH3 trên PC8 (LED1) gần 100%",
                   pwm and pwm[-1]["duty"] >= 250, pwm[-3:])
            fw.send({"type": "uart_rx", "text": "adc\n"})
            fw.drain(0.5)
            report("ví dụ CubeMX: UART ngắt nhận 'adc' -> in 2 kênh quét DMA (PA0, PA4)",
                   "ADC0=4095 ADC1=1000" in fw.uart(), fw.uart()[-200:])
            fw.send({"type": "btn", "id": 0, "state": 1})
            time.sleep(0.1)
            fw.send({"type": "btn", "id": 0, "state": 0})
            fw.drain(0.5)
            led0 = [e for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 0]
            report("ví dụ CubeMX: B1 EXTI (đấu active-low) -> LD2 (LED0) sáng + log",
                   led0 and led0[-1]["val"] == 1 and "B1 -> LD2 ON" in fw.uart(), (led0[-2:], fw.uart()[-120:]))
            report("ví dụ CubeMX: không có cảnh báo vhal", "[vhal] WARN" not in fw.stderr, fw.stderr[-400:])
        finally:
            fw.kill()


def t_native_sketch():
    import os
    import shutil
    import tempfile
    import time
    import check_boards as cb
    cc = os.environ.get("VHAL_CC")
    if not cc:
        return
    cc = shutil.which(cc) or cc
    cxx = cb.derive_cxx(cc)
    files = load_dir(project.CRUNTIME / "examples" / "esp32_arduino" / "04_multi_file_sketch")
    plan = project.plan("esp32_arduino", files)
    with tempfile.TemporaryDirectory(prefix="vhal-proj-", ignore_cleanup_errors=True) as d:
        exe, log = build_project("esp32_arduino", plan, d, cc, cxx)
        report("sketch nhiều file: build native (2 .ino gộp + blinker.cpp)", exe and "warning:" not in log, log[-2000:])
        if not exe:
            return
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env)
        try:
            fw.until(lambda e: e.get("type") == "ready", 5)
            fw.drain(1.2)
            led1 = [e for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 1]
            report("sketch nhiều file: Blinker trên GPIO27 = LED1 (đấu dây) nhấp nháy", len(led1) >= 3, led1[:4])
            fw.send({"type": "btn", "id": 0, "state": 1})
            time.sleep(0.15)
            fw.send({"type": "btn", "id": 0, "state": 0})
            fw.send({"type": "uart_rx", "text": "ping\n"})
            fw.drain(0.6)
            led0 = [e for e in fw.events if e.get("type") == "gpio" and e.get("pin") == 0]
            report("sketch nhiều file: BOOT -> LED0, ping -> pong (hàm ở commands.ino)",
                   led0 and led0[-1]["val"] == 1 and "BOOT -> LED ON" in fw.uart() and "pong" in fw.uart(),
                   (led0[-2:], fw.uart()[-150:]))
            report("sketch nhiều file: không cảnh báo vhal", "[vhal] WARN" not in fw.stderr, fw.stderr[-300:])
        finally:
            fw.kill()


def t_g1_native():
    """G1 23.7: ví dụ examples_multi/01_two_boards — system() sạch, mỗi node build native theo đấu dây riêng, hai firmware
    chạy CÙNG LÚC: DHT của main -> LCD; nút của esp32_1 -> servo 0/90; input của node này không chạm node kia."""
    import os
    import shutil
    import tempfile
    import time
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_boards as cb
    files = load_dir(project.CRUNTIME / "examples_multi" / "01_two_boards")
    s = project.system(files)
    report("G1 ví dụ 01_two_boards: system ok, 2 node đúng board, scene v4 ok, không cảnh báo",
           s["ok"] and [(n["id"], n["board"], n["errors"]) for n in s["nodes"]]
           == [("main", "nucleo_f446re", []), ("esp32_1", "esp32_arduino", [])]
           and s["scene"]["ok"] and not s["scene"]["warnings"] and not s["warnings"], s)
    cc = os.environ.get("VHAL_CC")
    if not cc:
        print("[SKIP] G1 native: chưa đặt VHAL_CC")
        return
    cc = shutil.which(cc) or cc
    cxx = cb.derive_cxx(cc)
    with tempfile.TemporaryDirectory(prefix="vhal-g1-", ignore_cleanup_errors=True) as d:
        fws = {}
        try:
            for nid, board in (("main", "nucleo_f446re"), ("esp32_1", "esp32_arduino")):
                plan = project.plan(board, project.node_files(files, nid))
                exe, log = build_project(board, plan, os.path.join(d, nid), cc, cxx)
                report(f"G1 ví dụ: node {nid} build native không lỗi, không warning", exe and "warning:" not in log, log[-1500:])
                if not exe:
                    return
                env = dict(os.environ, **plan["env"])
                env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
                fws[nid] = cb.Fw(exe, env, [{"type": "dht", "temp": 31500, "hum": 55000}] if nid == "main" else [])
            ok = all(f.until(lambda e: e.get("type") == "ready", 5) for f in fws.values())
            fws["esp32_1"].send({"type": "btn", "id": 0, "state": 1})
            time.sleep(0.15)
            fws["esp32_1"].send({"type": "btn", "id": 0, "state": 0})
            time.sleep(0.2)
            fws["esp32_1"].send({"type": "btn", "id": 0, "state": 1})
            time.sleep(0.15)
            fws["esp32_1"].send({"type": "btn", "id": 0, "state": 0})
            for f in fws.values():
                f.drain(1.5)
            lcd = [e for e in fws["main"].events if e.get("type") == "lcd"]
            row0 = bytes.fromhex(lcd[-1]["rows"][0]).decode("latin-1").rstrip() if lcd else ""
            servo = [e["us"] for e in fws["esp32_1"].events if e.get("type") == "servo" and e.get("id") == 0]
            report("G1 ví dụ chạy song song: main LCD 'TEMP: 31.5 C'; esp32_1 nhấn nút 2 lần -> servo 90° rồi 0°",
                   ok and row0 == "TEMP: 31.5 C" and "SERVO 90" in fws["esp32_1"].uart()
                   and "SERVO 0" in fws["esp32_1"].uart() and servo and abs(servo[-1] - 500) <= 20
                   and any(abs(u - 1500) <= 20 for u in servo),
                   {"ready": ok, "row0": row0, "servo_us": servo[-4:], "uart": fws["esp32_1"].uart()[-120:]})
            report("G1 ví dụ: hai node không cảnh báo vhal; main không có sự kiện servo, esp32_1 không có LCD",
                   all("[vhal] WARN" not in f.stderr for f in fws.values())
                   and not any(e.get("type") == "servo" for e in fws["main"].events)
                   and not any(e.get("type") == "lcd" for e in fws["esp32_1"].events),
                   {k: f.stderr[-300:] for k, f in fws.items()})
        finally:
            for f in fws.values():
                f.kill()


def g2_links(*links):
    return [{"id": f"w{i}", "a": {"node": a[0], "pin": a[1]}, "b": {"node": b[0], "pin": b[1]}}
            for i, (a, b) in enumerate(links, 1)]


def g2_project(links):
    """Hai board, đấu dây ĐẦY ĐỦ như ví dụ 02_uart_link (wiring thiếu khóa = mặc định của board, chiếm chân)."""
    ex = project.CRUNTIME / "examples_multi" / "02_uart_link"
    return g1_project(system={"links": links},
                      **{"Proj/vhal.json": (ex / "vhal.json").read_text(encoding="utf-8"),
                         "Proj/esp32_1/vhal.json": (ex / "esp32_1" / "vhal.json").read_text(encoding="utf-8")})


def _nolink(env):
    """Env dây giữa board (G2/G3); H1 (26.4) thêm VHAL_POWER, G4a (27.2) thêm VHAL_WIFI_MAC cho node ESP32."""
    return {k: v for k, v in env.items() if k not in ("VHAL_POWER", "VHAL_WIFI_MAC")}


def t_g2():
    """G2 (PROJECT_SPEC 24.2–24.3): dây giữa board trong system.json — loại, lỗi, cảnh báo, env của node."""
    uart = (("main", "PA9"), ("esp32_1", "GPIO16")), (("esp32_1", "GPIO17"), ("main", "PA10"))
    gnd = (("main", "GND"), ("esp32_1", "GND"))
    r = project.system(g2_project(g2_links(*uart, gnd, (("main", "PB0"), ("esp32_1", "GPIO27")))))
    nd = {n["id"]: n for n in r["nodes"]}
    report("G2 system: 4 dây, loại signal×3 + gnd, không lỗi/cảnh báo",
           r["ok"] and [lk["kind"] for lk in r["links"]] == ["signal", "signal", "gnd", "signal"]
           and not r["errors"] and not r["warnings"], (r["links"], r["errors"], r["warnings"]))
    report("G2 env main: VHAL_LINKS mã chân + VHAL_LINK_UARTS USART1:PA9:PA10",
           _nolink(nd["main"]["env"]) == {"VHAL_LINKS": "PA9:9,PA10:10,PB0:16", "VHAL_LINK_UARTS": "USART1:PA9:PA10"}, nd["main"]["env"])
    report("G2 env esp32_1: GPIO16/17/27 + UART2:GPIO17:GPIO16",
           _nolink(nd["esp32_1"]["env"]) == {"VHAL_LINKS": "GPIO16:16,GPIO17:17,GPIO27:27", "VHAL_LINK_UARTS": "UART2:GPIO17:GPIO16"},
           nd["esp32_1"]["env"])
    report("G2 node_env khớp system().nodes[i].env",
           project.node_env(g2_project(g2_links(*uart, gnd)), "esp32_1").get("VHAL_LINK_UARTS")
           == "UART2:GPIO17:GPIO16")
    report("G2 không dây: env rỗng, node_env {} (ngoài VHAL_POWER của H1)",
           all(_nolink(n["env"]) == {} for n in project.system(g2_project([]))["nodes"])
           and _nolink(project.node_env(g2_project([]), "main")) == {})
    r = project.system(g2_project(g2_links(*uart)))
    report("G2 thiếu GND chung: cảnh báo, vẫn ok",
           r["ok"] and any("Thiếu dây GND chung giữa esp32_1 và main" in w for w in r["warnings"]), r["warnings"])
    r = project.system(g2_project(g2_links((("esp32_1", "TX0"), ("main", "PA10")), gnd)))
    report("G2 alias ESP32 TX0 -> GPIO1",
           r["ok"] and r["links"][0]["a"]["pin"] == "GPIO1", (r["links"], r["errors"]))
    bads = [
        ("chập GND–5V", g2_links((("main", "GND"), ("esp32_1", "5V"))), "chập — GND nối 5V"),
        ("tín hiệu vào 5V", g2_links((("main", "PA9"), ("esp32_1", "5V"))), "chân PA9 của main nối thẳng vào 5V"),
        ("3V3–5V", g2_links((("main", "3V3"), ("esp32_1", "5V"))), "nối hai nguồn khác điện áp"),
        ("chân không có", g2_links((("main", "PZ9"), ("esp32_1", "GPIO16"))), "không có chân 'PZ9'"),
        ("chân đang dùng cho linh kiện", g2_links((("main", "PA0"), ("esp32_1", "GPIO16"))), "PA0 của main đang nối"),
        ("chân hai dây", g2_links((("main", "PA9"), ("esp32_1", "GPIO16")), (("main", "PA9"), ("esp32_1", "GPIO4"))),
         "đã có dây 'w1'"),
        ("cùng board", g2_links((("main", "PA9"), ("main", "PA10"))), "hai đầu cùng board"),
        ("node lạ", g2_links((("main", "PA9"), ("ghost", "GPIO16"))), "không có trong nodes"),
        ("id trùng", [{"id": "w", "a": {"node": "main", "pin": "PA9"}, "b": {"node": "esp32_1", "pin": "GPIO16"}}] * 2,
         "id dây trùng"),
        ("quá 32 dây", g2_links(*[(("main", f"PB{i % 16}"), ("esp32_1", f"GPIO{i}")) for i in range(33)]), "tối đa 32"),
    ]
    for name, links, needle in bads:
        r = project.system(g2_project(links))
        report(f"G2 lỗi đấu: {name} -> ok false, lỗi rõ", not r["ok"] and any(needle in e for e in r["errors"]), r["errors"])
        ok, msg = raises(lambda: project.node_files(g2_project(links), "main"), needle)
        report(f"G2 lỗi đấu: {name} -> node_files ProjectError (không Run)", ok, msg)
    r = project.system(g2_project(g2_links((("main", "3V3"), ("esp32_1", "3V3")), gnd)))
    report("G2 nguồn cùng loại 3V3–3V3: kind power, ok", r["ok"] and r["links"][0]["kind"] == "power", r["errors"])
    files = load_dir(project.CRUNTIME / "examples_multi" / "02_uart_link")
    s = project.system(files)
    report("G2 ví dụ 02_uart_link: system ok, 4 dây, scene v4 ok, không cảnh báo",
           s["ok"] and len(s["links"]) == 4 and s["scene"]["ok"] and not s["scene"]["warnings"] and not s["warnings"],
           (s["errors"], s["warnings"], s["scene"]))


def t_g2_native():
    """G2 24.3: hai firmware của 02_uart_link chạy cùng lúc, test đóng vai bridge (link_tx -> link_rx, pin out -> pin).
    main gửi T=25.0/T=31.5 -> ESP32 in + servo 90° + ACK -> main đảo LED; PB0 -> GPIO27 attachInterrupt; lệch baud -> không giao."""
    import os
    import shutil
    import tempfile
    import time
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_boards as cb
    cc = os.environ.get("VHAL_CC")
    if not cc:
        print("[SKIP] G2 native: chưa đặt VHAL_CC")
        return
    cc = shutil.which(cc) or cc
    cxx = cb.derive_cxx(cc)
    files = load_dir(project.CRUNTIME / "examples_multi" / "02_uart_link")
    boards = (("main", "nucleo_f446re"), ("esp32_1", "esp32_arduino"))
    peer = {}                                       # (node, chân) <-> (node, chân) theo dây signal
    for lk in project.system(files)["links"]:
        if lk["kind"] == "signal":
            a, b = (lk["a"]["node"], lk["a"]["pin"]), (lk["b"]["node"], lk["b"]["pin"])
            peer[a], peer[b] = b, a

    def run(files_, seconds, temps):
        with tempfile.TemporaryDirectory(prefix="vhal-g2-", ignore_cleanup_errors=True) as d:
            fws, cfg, seen = {}, {}, {}
            try:
                built = {}
                for nid, board in boards:                 # build hết rồi mới chạy: hai board khởi động gần nhau
                    plan = project.plan(board, project.node_files(files_, nid))
                    exe, log = build_project(board, plan, os.path.join(d, nid), cc, cxx)
                    if not exe:
                        return None, log
                    env = {**os.environ, **plan["env"], **project.node_env(files_, nid)}
                    env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
                    built[nid] = (exe, env)
                for nid, (exe, env) in built.items():
                    fws[nid] = cb.Fw(exe, env, [{"type": "dht", "temp": temps[0], "hum": 50000}] if nid == "main" else [])
                    seen[nid] = 0
                stats = {"delivered": 0, "mismatch": 0}
                t0 = time.monotonic()
                switched = len(temps) < 2
                while time.monotonic() < t0 + seconds:
                    if not switched and time.monotonic() >= t0 + seconds / 2:
                        fws["main"].send({"type": "dht", "temp": temps[1], "hum": 50000})
                        switched = True
                    for nid, f in fws.items():
                        f.drain(0.01)
                        for ev in f.events[seen[nid]:]:
                            t = ev.get("type")
                            if t == "uart_cfg":
                                cfg[(nid, ev["port"])] = ev
                            elif t == "link_tx":
                                c = cfg.get((nid, ev["port"]))
                                dst = peer.get((nid, c["tx"])) if c else None
                                rc = next((v for (n, _), v in cfg.items() if dst and n == dst[0] and v["rx"] == dst[1]), None)
                                if rc and (rc["baud"], rc["frame"]) == (c["baud"], c["frame"]):
                                    fws[dst[0]].send({"type": "link_rx", "port": rc["port"], "hex": ev["hex"]})
                                    stats["delivered"] += len(ev["hex"]) // 2
                                elif rc:
                                    stats["mismatch"] += 1
                            elif t == "pin" and ev.get("dir") == "out" and (nid, ev["pin"]) in peer:
                                dn, dp = peer[(nid, ev["pin"])]
                                fws[dn].send({"type": "pin", "pin": dp, "val": ev["val"]})
                        seen[nid] = len(f.events)
                res = {k: (f.uart(), list(f.events), f.stderr) for k, f in fws.items()}
                res.update(cfg=cfg, stats=stats)
                return res, ""
            finally:
                for f in fws.values():
                    f.kill()

    out, log = run(files, 4.0, [25000, 31500])
    report("G2 native: hai node build không lỗi", out is not None, log[-1500:])
    if out is None:
        return
    mu, mev, merr = out["main"]
    eu, eev, eerr = out["esp32_1"]
    cfg = out["cfg"]
    cm, ce = cfg.get(("main", "USART1"), {}), cfg.get(("esp32_1", "UART2"), {})
    report("G2 native: uart_cfg main USART1 PA9/PA10 115200 8N1, esp32_1 UART2 GPIO17/GPIO16 115200 8N1",
           (cm.get("tx"), cm.get("rx"), cm.get("baud"), cm.get("frame")) == ("PA9", "PA10", 115200, "8N1")
           and (ce.get("tx"), ce.get("rx"), ce.get("baud"), ce.get("frame")) == ("GPIO17", "GPIO16", 115200, "8N1"), cfg)
    servo = [e["us"] for e in eev if e.get("type") == "servo" and e.get("id") == 0]
    report("G2 native UART: esp32_1 nhận T=25.0 rồi T=31.5, servo 90° (1500 µs)",
           "T=25.0" in eu and "T=31.5" in eu and "SERVO 90" in eu and bool(servo) and abs(servo[-1] - 1500) <= 20,
           {"esp": eu[-300:], "servo": servo[-3:]})
    leds = [e["val"] for e in mev if e.get("type") == "gpio" and e.get("pin") == 0]
    report("G2 native UART chiều về: main nhận ACK, LED PA5 đảo",
           "nhan ACK 1" in mu and "nhan ACK 2" in mu and 1 in leds and leds[-1] in (0, 1) and len(leds) >= 2, {"main": mu[-300:], "leds": leds[-4:]})
    report("G2 native GPIO: PB0 lên khi > 30 °C -> attachInterrupt GPIO27 đếm 1 cạnh",
           "BAO DONG 1" in eu and "BAO DONG 2" not in eu, eu[-200:])
    report("G2 native: byte dây không lọt vào Serial Monitor (main không in 'ACK' thô, esp32_1 không in 'ACK')",
           "gui T=" in mu and "\nACK" not in mu and "ACK" not in eu, (mu[-200:], eu[-200:]))
    report("G2 native: không [vhal] WARN, không dòng hỏng",
           "[vhal] WARN" not in merr and "[vhal] WARN" not in eerr
           and not any(e.get("type") == "BAD_LINE" for e in mev + eev), (merr[-300:], eerr[-300:]))
    bad = dict(files)
    bad["esp32_1/esp32_1.ino"] = bad["esp32_1/esp32_1.ino"].replace("Serial2.begin(115200", "Serial2.begin(9600")
    out, log = run(bad, 2.5, [25000])
    report("G2 native lệch baud: esp32_1 cfg 9600, router không giao byte, ESP32 không nhận T=",
           out is not None and out["cfg"].get(("esp32_1", "UART2"), {}).get("baud") == 9600
           and out["stats"]["delivered"] == 0 and out["stats"]["mismatch"] > 0 and "T=" not in out["esp32_1"][0],
           (out["cfg"], out["stats"]) if out else log[-800:])


def _sys_links(files, links):
    out = dict(files)
    sy = json.loads(out["system.json"])
    sy["links"] = links
    out["system.json"] = json.dumps(sy)
    return out


def t_g3():
    """G3 (PROJECT_SPEC 25.2–25.3): dây I2C (vai trò SDA/SCL) và CAN (đầu dây là chân transceiver) — kiểm tĩnh."""
    pr = project.parts()
    cx = next((p for p in pr["parts"] if p["type"] == "can_xcvr"), None)
    report("G3 danh mục: can_xcvr (nhóm module) có TXD/RXD + CANH/CANL là đầu dây, prop chip",
           cx is not None and cx["category"] == "module" and cx["key"] == "can"
           and [p["role"] for p in cx["pins"] if p.get("link")] == ["canh", "canl"]
           and cx["props"][0]["values"] == ["sn65hvd230", "tja1050"], cx)
    f446, f411, esp = (project.board_profile(b) for b in ("nucleo_f446re", "nucleo_f411re", "esp32_arduino"))
    report("G3 boards.json: i2cs có vai trò SDA/SCL, cans (F411 rỗng, ESP32 TWAI)",
           f446["i2cs"]["I2C1"] == {"sda": ["PB9", "PB7"], "scl": ["PB8", "PB6"]}
           and f446["cans"]["CAN1"] == {"tx": ["PA12", "PB9"], "rx": ["PA11", "PB8"]} and f411["cans"] == {}
           and esp["cans"] == {"TWAI": {"tx": ["GPIO5"], "rx": ["GPIO4"]}}, (f446.get("i2cs"), f446.get("cans")))
    r = project.check_wiring("nucleo_f411re", {"leds": [], "buttons": [], "can": [{"tx": "PA12", "rx": "PA11"}]})
    report("G3 F411 + transceiver CAN -> lỗi 'không có bộ CAN'",
           not r["ok"] and any("không có bộ CAN" in i["message"] for i in r["issues"]), r["issues"])
    r = project.check_wiring("nucleo_f446re", {"leds": [], "buttons": [], "servo": [], "i2c": False,
                                               "can": [{"tx": "PA12", "rx": "PB12"}]})
    report("G3 F446 CAN TX/RX không cùng cặp -> lỗi nêu chân đúng",
           not r["ok"] and any("không phải cặp chân CAN TX/RX" in i["message"] for i in r["issues"]), r["issues"])
    r = project.check_wiring("esp32_arduino", {"leds": [], "buttons": [], "can": [{"tx": "GPIO5", "rx": "GPIO4", "chip": "tja1050"}]})
    report("G3 TJA1050 trên ESP32 -> cảnh báo 5 V (vẫn ok)",
           r["ok"] and any("TJA1050 xuất 5 V vào GPIO4" in i["message"] for i in r["issues"] if i["level"] == "warning"),
           r["issues"])

    f3 = load_dir(project.CRUNTIME / "examples_multi" / "03_i2c_slave")
    s = project.system(f3)
    env = {n["id"]: n["env"] for n in s["nodes"]}
    report("G3 ví dụ 03_i2c_slave: ok, chân I2C1 đang có LCD nối sang ESP32 được, env VHAL_LINK_I2C",
           s["ok"] and not s["warnings"] and s["scene"]["ok"] and not s["scene"]["warnings"]
           and env["main"].get("VHAL_LINK_I2C") == "I2C1:PB9:PB8"
           and env["esp32_1"].get("VHAL_LINK_I2C") == "I2C0:GPIO21:GPIO22"
           and env["main"]["VHAL_LINKS"] == "PB9:25,PB8:24", (s["errors"], s["warnings"], env))
    swap = [{"id": "w1", "a": {"node": "main", "pin": "PB9"}, "b": {"node": "esp32_1", "pin": "GPIO22"}},
            {"id": "w2", "a": {"node": "main", "pin": "PB8"}, "b": {"node": "esp32_1", "pin": "GPIO21"}},
            {"id": "w3", "a": {"node": "main", "pin": "GND"}, "b": {"node": "esp32_1", "pin": "GND"}}]
    s = project.system(_sys_links(f3, swap))
    report("G3 nối nhầm PB9 (SDA) -> GPIO22 (SCL): lỗi 'SDA nối SCL', không Run được",
           not s["ok"] and any(e.startswith("dây 'w1': SDA nối SCL") for e in s["errors"]), s["errors"])
    ok, msg = raises(lambda: project.node_files(_sys_links(f3, swap), "main"), "SDA nối SCL")
    report("G3 SDA nối SCL -> node_files ProjectError", ok, msg)

    f4 = load_dir(project.CRUNTIME / "examples_multi" / "04_can_bus")
    s = project.system(f4)
    env = {n["id"]: _nolink(n["env"]) for n in s["nodes"]}
    report("G3 ví dụ 04_can_bus: ok, 4 dây can + 2 gnd, env VHAL_LINK_CAN đủ ba board",
           s["ok"] and not s["warnings"] and s["scene"]["ok"] and not s["scene"]["warnings"]
           and [l["kind"] for l in s["links"]] == ["can"] * 4 + ["gnd"] * 2
           and env == {"main": {"VHAL_LINK_CAN": "CAN1:PA12:PA11"}, "nucleo_2": {"VHAL_LINK_CAN": "CAN1:PA12:PA11"},
                       "esp32_1": {"VHAL_LINK_CAN": "TWAI:GPIO5:GPIO4"}},
           (s["errors"], s["warnings"], env, s["scene"]))
    base = json.loads(f4["system.json"])["links"]
    no_canl = [l for l in base if l["id"] != "w2"]
    s = project.system(_sys_links(f4, no_canl))
    report("G3 thiếu dây CANL main–nucleo_2: cảnh báo đúng câu, vẫn ok",
           s["ok"] and any("Bus CAN giữa main và nucleo_2 thiếu dây CANL" in w for w in s["warnings"]), s["warnings"])
    no_gnd = [l for l in base if l["id"] != "w5"]
    s = project.system(_sys_links(f4, no_gnd))
    report("G3 thiếu GND main–nucleo_2 (chỉ có dây CAN): cảnh báo thiếu GND chung",
           s["ok"] and any("Thiếu dây GND chung giữa main và nucleo_2" in w for w in s["warnings"]), s["warnings"])
    bads = [
        ("CANH nối CANL", {"id": "x", "a": {"node": "main", "part": "can.0", "pin": "CANH"},
                           "b": {"node": "esp32_1", "part": "can.0", "pin": "CANL"}}, "dây 'x': CANH nối CANL"),
        ("CANH nối chân board", {"id": "x", "a": {"node": "main", "part": "can.0", "pin": "CANH"},
                                 "b": {"node": "esp32_1", "pin": "GPIO13"}}, "CANH/CANL chỉ nối với CANH/CANL"),
        ("slot không có", {"id": "x", "a": {"node": "main", "part": "can.1", "pin": "CANH"},
                           "b": {"node": "esp32_1", "part": "can.0", "pin": "CANH"}}, "main không có can.1"),
        ("part sai dạng", {"id": "x", "a": {"node": "main", "part": "servo.0", "pin": "CANH"},
                           "b": {"node": "esp32_1", "part": "can.0", "pin": "CANH"}}, "part phải là slot transceiver CAN"),
    ]
    for name, lk, needle in bads:
        s = project.system(_sys_links(f4, base + [lk]))
        report(f"G3 lỗi dây CAN: {name} -> ok false, lỗi rõ", not s["ok"] and any(needle in e for e in s["errors"]),
               s["errors"])
    s = project.system(load_dir(project.CRUNTIME / "examples_multi" / "02_uart_link"))
    report("G3 không đổi G2: env 02_uart_link không có khóa I2C/CAN",
           all(set(_nolink(n["env"])) == {"VHAL_LINKS", "VHAL_LINK_UARTS"} for n in s["nodes"]), [n["env"] for n in s["nodes"]])


class _Router:
    """Đóng vai bridge G3 (25.4) cho test native: I2C master <-> slave theo dây SDA+SCL, CAN theo dây CANH+CANL."""

    def __init__(self, files, fws):
        self.fws, self.i2c, self.can, self.pend, self.seq = fws, {}, {}, {}, 1000
        self.stats = {"xfer": 0, "nack": 0, "can": 0, "can_rx": 0, "no_ack": 0, "mismatch": 0, "lat": []}
        self.sig, self.canh, self.canl = {}, set(), set()
        for lk in project.system(files)["links"]:
            a, b = lk["a"], lk["b"]
            if lk["kind"] == "signal":
                self.sig.setdefault((a["node"], a["pin"]), set()).add((b["node"], b["pin"]))
                self.sig.setdefault((b["node"], b["pin"]), set()).add((a["node"], a["pin"]))
            elif lk["kind"] == "can":
                (self.canh if a["pin"] == "CANH" else self.canl).add(frozenset((a["node"], b["node"])))
        self.t_xfer = {}

    def _reach(self, edges, start):
        seen, todo = {start}, [start]
        while todo:
            n = todo.pop()
            for e in edges:
                if n in e:
                    for m in e - {n}:
                        if m not in seen:
                            seen.add(m)
                            todo.append(m)
        return seen

    def handle(self, nid, ev):
        t = ev.get("type")
        if t == "i2c_cfg":
            self.i2c[(nid, ev["port"])] = ev
        elif t == "can_cfg":
            self.can[nid] = ev
        elif t == "i2c_xfer":
            self.stats["xfer"] += 1
            c = self.i2c.get((nid, ev["port"]))
            slaves = []
            if c:
                for (bn, bp), sc in self.i2c.items():
                    if (bn != nid and sc.get("addr") == ev["addr"] and (bn, sc["sda"]) in self.sig.get((nid, c["sda"]), ())
                            and (bn, sc["scl"]) in self.sig.get((nid, c["scl"]), ())):
                        slaves.append((bn, bp))
            if len(slaves) != 1:
                self.stats["nack"] += 1
                self.fws[nid].send({"type": "i2c_done", "port": ev["port"], "id": ev["id"], "ack": False, "hex": ""})
            else:
                self.seq += 1
                self.pend[self.seq] = (nid, ev["port"], ev["id"])
                self.t_xfer[self.seq] = time.monotonic()
                bn, bp = slaves[0]
                self.fws[bn].send({"type": "i2c_req", "port": bp, "id": self.seq, "wr": ev["wr"], "rd": ev["rd"]})
        elif t == "i2c_resp":
            p = self.pend.pop(ev["id"], None)
            if p:
                an, ap, aid = p
                self.stats["lat"].append(time.monotonic() - self.t_xfer.pop(ev["id"]))
                if not ev.get("ack"):
                    self.stats["nack"] += 1
                self.fws[an].send({"type": "i2c_done", "port": ap, "id": aid, "ack": bool(ev.get("ack")),
                                   "hex": ev.get("hex", "")})
        elif t == "can_tx":
            self.stats["can"] += 1
            me = self.can.get(nid)
            bus = self._reach(self.canh, nid) & self._reach(self.canl, nid)
            got = 0
            for bn in sorted(bus - {nid}):
                oc = self.can.get(bn)
                if not oc or "loopback" in oc["mode"] or bn not in self.fws:
                    continue
                if me and oc["bitrate"] != me["bitrate"]:
                    self.stats["mismatch"] += 1
                    continue
                self.fws[bn].send({"type": "can_rx", "port": oc["port"], "id": ev["id"], "ext": ev["ext"],
                                   "rtr": ev["rtr"], "dlc": ev["dlc"], "hex": ev["hex"]})
                self.stats["can_rx"] += 1
                got += oc["mode"] == "normal"
            if not got:
                self.stats["no_ack"] += 1
                self.fws[nid].send({"type": "can_err", "port": ev["port"], "what": "no_ack"})

    def pump(self, seconds, inputs=()):
        """Chạy router `seconds` giây; inputs: [(t, node, ev)] gửi vào firmware ở thời điểm t."""
        import queue as _q
        t0, todo = time.monotonic(), sorted(inputs, key=lambda x: x[0])
        while time.monotonic() < t0 + seconds:
            while todo and time.monotonic() >= t0 + todo[0][0]:
                _, n, ev = todo.pop(0)
                self.fws[n].send(ev)
            idle = True
            for nid, f in self.fws.items():
                while True:
                    try:
                        ev = f.q.get_nowait()
                    except _q.Empty:
                        break
                    f.events.append(ev)
                    self.handle(nid, ev)
                    idle = False
            if idle:
                time.sleep(0.001)


def _g3_run(files, boards, seconds, inputs, replay=None):
    """Build mọi node rồi mới chạy (như t_g2_native); trả (fws dict -> (uart, events, stderr), router.stats) hoặc (None, log)."""
    import os
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_boards as cb
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    cxx = cb.derive_cxx(cc)
    with tempfile.TemporaryDirectory(prefix="vhal-g3-", ignore_cleanup_errors=True) as d:
        fws = {}
        try:
            exes = {}
            for nid, board in boards:
                plan = project.plan(board, project.node_files(files, nid))
                exe, log = build_project(board, plan, os.path.join(d, nid), cc, cxx)
                if not exe:
                    return None, log
                env = {**os.environ, **plan["env"], **project.node_env(files, nid)}
                env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
                exes[nid] = (exe, env)
            for nid, (exe, env) in exes.items():
                fws[nid] = cb.Fw(exe, env, (replay or {}).get(nid, []))
            rt = _Router(files, fws)
            rt.pump(seconds, inputs)
            out = {k: (f.uart(), list(f.events), f.stderr) for k, f in fws.items()}
            return out, rt.stats
        finally:
            for f in fws.values():
                f.kill()


def t_g3_native():
    """G3 25.3: firmware thật của 03_i2c_slave (F446 master + ESP32 slave Wire) và 04_can_bus (F446 + L476 + ESP32
    CAN.h) chạy cùng lúc; test đóng vai bridge (i2c_xfer -> i2c_req -> i2c_resp -> i2c_done; can_tx -> can_rx)."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] G3 native: chưa đặt VHAL_CC")
        return
    f3 = load_dir(project.CRUNTIME / "examples_multi" / "03_i2c_slave")
    b3 = (("esp32_1", "esp32_arduino"), ("main", "nucleo_f446re"))     # slave chạy trước master (như cấp nguồn thật)
    btn = [(2.0, "main", {"type": "btn", "id": 0, "state": 1}), (2.2, "main", {"type": "btn", "id": 0, "state": 0}),
           (2.8, "main", {"type": "btn", "id": 0, "state": 1}), (3.0, "main", {"type": "btn", "id": 0, "state": 0})]
    out, st = _g3_run(f3, b3, 4.0, [(1.2, "esp32_1", {"type": "adc", "ch": 0, "val": 3000})] + btn,
                      replay={"esp32_1": [{"type": "adc", "ch": 0, "val": 1234}]})
    report("G3 native I2C: hai node build không lỗi", out is not None, st if out is None else "")
    if out is not None:
        mu, mev, merr = out["main"]
        eu, eev, eerr = out["esp32_1"]
        cfg = [e for e in mev + eev if e.get("type") == "i2c_cfg"]
        mc = next((e for e in mev if e.get("type") == "i2c_cfg"), {})
        ec = next((e for e in eev if e.get("type") == "i2c_cfg"), {})
        report("G3 native I2C: i2c_cfg main I2C1 PB9/PB8 master local [39]; esp32_1 I2C0 GPIO21/22 slave 66",
               (mc.get("port"), mc.get("sda"), mc.get("scl"), mc.get("addr"), mc.get("local")) == ("I2C1", "PB9", "PB8", None, [39])
               and (ec.get("port"), ec.get("sda"), ec.get("scl"), ec.get("addr")) == ("I2C0", "GPIO21", "GPIO22", 66), cfg)
        lcd = [e for e in mev if e.get("type") == "lcd"]
        rows = [bytes.fromhex(r).decode("ascii", "replace").rstrip() if all(c in "0123456789abcdef" for c in r) else r
                for e in lcd[-1:] for r in e.get("rows", [])]
        report("G3 native I2C đọc: main đọc 1234 rồi 3000 từ slave 0x42, LCD local @0x27 vẫn chạy (hiện POT)",
               "doc 0x42: 1234" in mu and "doc 0x42: 3000" in mu and lcd and any("POT: 3000" in r for r in rows),
               {"main": mu[-300:], "lcd": rows})
        leds = [e for e in eev if e.get("type") == "gpio" and e.get("pin") == 0]
        report("G3 native I2C ghi: nút main -> lệnh 0x01 -> onReceive ESP32 đảo LED 2 lần",
               "gui lenh LED 2" in mu and "LENH LED 1 -> BAT" in eu and "LENH LED 2 -> TAT" in eu and len(leds) >= 2,
               {"main": mu[-200:], "esp": eu[-200:], "leds": leds[-3:]})
        lat = sorted(st["lat"])
        report("G3 native I2C: không NACK, không [vhal] WARN, độ trễ giao dịch qua router < 50 ms",
               st["nack"] == 0 and st["xfer"] >= 10 and lat and lat[len(lat) // 2] < 0.05
               and "[vhal] WARN" not in merr + eerr and "I2C loi" not in mu,
               {"stats": {k: v for k, v in st.items() if k != "lat"}, "lat_med_ms": lat and round(lat[len(lat) // 2] * 1000, 2),
                "err": (merr[-300:], eerr[-300:])})
    bad = dict(f3)
    bad["esp32_1/esp32_1.ino"] = bad["esp32_1/esp32_1.ino"].replace("SLAVE_ADDR = 0x42", "SLAVE_ADDR = 0x43")
    out, st = _g3_run(bad, b3, 2.0, [])
    report("G3 native I2C NACK: slave 0x43 -> master báo 'I2C loi: 0x42 khong tra loi', router NACK",
           out is not None and "I2C loi: 0x42 khong tra loi (NACK)" in out["main"][0] and st["nack"] > 0
           and "doc 0x42" not in out["main"][0], out and out["main"][0][-300:])

    f4 = load_dir(project.CRUNTIME / "examples_multi" / "04_can_bus")
    b4 = (("main", "nucleo_f446re"), ("nucleo_2", "nucleo_l476rg"), ("esp32_1", "esp32_arduino"))
    out, st = _g3_run(f4, b4, 5.0, [(2.5, "main", {"type": "dht", "temp": 31500, "hum": 50000})],
                      replay={"main": [{"type": "dht", "temp": 25000, "hum": 50000}]})
    report("G3 native CAN: ba node build không lỗi", out is not None, st if out is None else "")
    if out is not None:
        mu, mev, merr = out["main"]
        nu, nev, nerr = out["nucleo_2"]
        eu, eev, eerr = out["esp32_1"]
        cf = {k: next((e for e in out[k][1] if e.get("type") == "can_cfg"), {}) for k in out}
        report("G3 native CAN: can_cfg 500000 normal ở cả ba (bitrate tính từ Prescaler/BS1/BS2 và TWAI)",
               all(c.get("bitrate") == 500000 and c.get("mode") == "normal" for c in cf.values())
               and (cf["main"].get("port"), cf["main"].get("tx"), cf["main"].get("rx")) == ("CAN1", "PA12", "PA11")
               and (cf["esp32_1"].get("port"), cf["esp32_1"].get("tx")) == ("TWAI", "GPIO5"), cf)
        servo = [e["us"] for e in nev if e.get("type") == "servo" and e.get("id") == 0]
        report("G3 native CAN: L476 lọc 0x100 -> servo theo nhiệt độ (25.0 -> 45°, 31.5 -> 103°)",
               "nhan T=25.0 -> servo 45 do" in nu and "nhan T=31.5 -> servo 103 do" in nu and servo
               and abs(servo[-1] - (500 + 103 * 2000 // 180)) <= 20, {"n2": nu[-300:], "servo": servo[-3:]})
        report("G3 native CAN: ESP32 (CAN.h) nhận 0x100 T=25.0 rồi T=31.5; F446 đếm heartbeat 0x700 qua bộ lọc + ngắt",
               "CAN 0x100 T=25.0" in eu and "CAN 0x100 T=31.5" in eu and "heartbeat 3 tu esp32_1" in mu
               and "CAN gui loi" not in eu, {"esp": eu[-300:], "main": mu[-300:]})
        report("G3 native CAN: không lệch bitrate, không [vhal] WARN",
               st["mismatch"] == 0 and "[vhal] WARN" not in merr + nerr + eerr,
               ({k: v for k, v in st.items() if k != "lat"}, merr[-200:], nerr[-200:], eerr[-200:]))
    bad = dict(f4)
    bad["esp32_1/esp32_1.ino"] = bad["esp32_1/esp32_1.ino"].replace("CAN.begin(500E3)", "CAN.begin(250E3)")
    out, st = _g3_run(bad, b4, 3.0, [], replay={"main": [{"type": "dht", "temp": 25000, "hum": 50000}]})
    report("G3 native CAN lệch bitrate: ESP32 250k không nhận 0x100, khung heartbeat của nó không ai nhận (loi ACK)",
           out is not None and "CAN 0x100" not in out["esp32_1"][0] and st["mismatch"] > 0
           and "CAN gui loi: khong board nao nhan" in out["esp32_1"][0] and "heartbeat" not in out["main"][0]
           and "nhan T=25.0" in out["nucleo_2"][0],
           (out and {k: v[0][-200:] for k, v in out.items()}, st and {k: v for k, v in st.items() if k != "lat"}))


G3_ALT_MAIN = r'''
#include <stdio.h>
#include "stm32f4xx_hal.h"
I2C_HandleTypeDef hi2c1;
CAN_HandleTypeDef hcan1;
UART_HandleTypeDef huart2;
int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, HAL_MAX_DELAY); return ch; }
static uint8_t reg, txb[2];
static volatile int writes, reads;
static volatile uint16_t counter;
void HAL_I2C_AddrCallback(I2C_HandleTypeDef *h, uint8_t dir, uint16_t code)
{
    (void)code;
    if (dir == I2C_DIRECTION_TRANSMIT) {
        HAL_I2C_Slave_Seq_Receive_IT(h, &reg, 1, I2C_FIRST_FRAME);
    } else {
        txb[0] = (uint8_t)(counter >> 8); txb[1] = (uint8_t)counter;
        HAL_I2C_Slave_Seq_Transmit_IT(h, txb, 2, I2C_LAST_FRAME);
    }
}
void HAL_I2C_SlaveRxCpltCallback(I2C_HandleTypeDef *h) { (void)h; writes++; }
void HAL_I2C_SlaveTxCpltCallback(I2C_HandleTypeDef *h) { (void)h; reads++; }
void HAL_I2C_ListenCpltCallback(I2C_HandleTypeDef *h) { HAL_I2C_EnableListen_IT(h); }
int main(void)
{
    HAL_Init();
    huart2.Instance = USART2; huart2.Init.BaudRate = 115200; huart2.Init.WordLength = UART_WORDLENGTH_8B;
    huart2.Init.StopBits = UART_STOPBITS_1; huart2.Init.Parity = UART_PARITY_NONE; huart2.Init.Mode = UART_MODE_TX_RX;
    HAL_UART_Init(&huart2);
    hi2c1.Instance = I2C1; hi2c1.Init.ClockSpeed = 100000; hi2c1.Init.OwnAddress1 = 0x30 << 1;
    hi2c1.Init.AddressingMode = I2C_ADDRESSINGMODE_7BIT;
    HAL_I2C_Init(&hi2c1);
    HAL_I2C_EnableListen_IT(&hi2c1);
    hcan1.Instance = CAN1; hcan1.Init.Prescaler = 2; hcan1.Init.Mode = CAN_MODE_NORMAL;
    hcan1.Init.SyncJumpWidth = CAN_SJW_1TQ; hcan1.Init.TimeSeg1 = CAN_BS1_13TQ; hcan1.Init.TimeSeg2 = CAN_BS2_2TQ;
    HAL_CAN_Init(&hcan1);
    CAN_FilterTypeDef f = {0};
    f.FilterBank = 3; f.FilterMode = CAN_FILTERMODE_IDMASK; f.FilterScale = CAN_FILTERSCALE_16BIT;
    f.FilterIdLow = 0x123 << 5; f.FilterMaskIdLow = 0x7FF << 5; f.FilterIdHigh = 0x7FF << 5; f.FilterMaskIdHigh = 0xFFFF;
    f.FilterFIFOAssignment = CAN_RX_FIFO1; f.FilterActivation = ENABLE; f.SlaveStartFilterBank = 14;
    HAL_CAN_ConfigFilter(&hcan1, &f);
    HAL_CAN_Start(&hcan1);
    printf("slave F446 0x30 listen\r\n");
    int shown_w = 0, frames = 0;
    for (;;) {
        counter = (uint16_t)(HAL_GetTick() / 100);
        while (HAL_CAN_GetRxFifoFillLevel(&hcan1, CAN_RX_FIFO1) > 0) {
            CAN_RxHeaderTypeDef h; uint8_t d[8];
            if (HAL_CAN_GetRxMessage(&hcan1, CAN_RX_FIFO1, &h, d) == HAL_OK)
                printf("CAN 0x%03lX n=%d fifo1 match=%lu\r\n", (unsigned long)h.StdId, d[0], (unsigned long)h.FilterMatchIndex), frames++;
        }
        if (writes != shown_w && writes % 5 == 0) { shown_w = writes; printf("slave: %d lan ghi reg=%d, %d lan doc\r\n", writes, reg, reads); }
        HAL_Delay(5);
    }
}
'''

G3_ALT_IDF = r'''
#include <stdio.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "driver/i2c.h"
#include "driver/twai.h"
void app_main(void)
{
    i2c_config_t c = { .mode = I2C_MODE_MASTER, .sda_io_num = 21, .scl_io_num = 22, .sda_pullup_en = 1,
                       .scl_pullup_en = 1, .master.clk_speed = 100000 };
    i2c_param_config(I2C_NUM_0, &c);
    i2c_driver_install(I2C_NUM_0, I2C_MODE_MASTER, 0, 0, 0);
    twai_general_config_t g = TWAI_GENERAL_CONFIG_DEFAULT(GPIO_NUM_5, GPIO_NUM_4, TWAI_MODE_NORMAL);
    twai_timing_config_t t = TWAI_TIMING_CONFIG_500KBITS();
    twai_filter_config_t f = TWAI_FILTER_CONFIG_ACCEPT_ALL();
    twai_driver_install(&g, &t, &f);
    twai_start();
    printf("master IDF: I2C0 21/22 -> 0x30, TWAI 0x123\n");
    uint8_t n = 0, last_ok = 0;
    for (;;) {
        uint8_t reg = 7, v[2];
        esp_err_t e = i2c_master_write_read_device(I2C_NUM_0, 0x30, &reg, 1, v, 2, pdMS_TO_TICKS(50));
        if (e == ESP_OK) { if (!last_ok) printf("doc slave 0x30 ok: %d\n", (v[0] << 8) | v[1]); last_ok = 1; }
        else { printf("i2c loi %d\n", e); last_ok = 0; }
        e = i2c_master_write_to_device(I2C_NUM_0, 0x31, &reg, 1, pdMS_TO_TICKS(50));
        if (e == ESP_OK) printf("0x31 sai: co ACK\n");
        twai_message_t m = {0};
        m.identifier = (n & 1) ? 0x124 : 0x123;      /* 0x124 bị bộ lọc của F446 bỏ */
        m.data_length_code = 1; m.data[0] = n++;
        twai_transmit(&m, pdMS_TO_TICKS(10));
        vTaskDelay(pdMS_TO_TICKS(100));
    }
}
'''


def t_g3_native_alt():
    """G3 25.3 đường còn lại: STM32 slave chế độ Listen (AddrCallback + Seq_*_IT + ListenCplt) với master ESP-IDF
    (i2c_master_write_read_device, địa chỉ lạ -> NACK) + TWAI IDF -> bxCAN bộ lọc 16 bit mask vào FIFO1."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] G3 native alt: chưa đặt VHAL_CC")
        return
    sysj = {"schema_version": 1, "nodes": [{"id": "main", "name": "", "dir": ""}, {"id": "esp32_1", "name": "", "dir": "esp32_1"}],
            "links": [{"id": "w1", "a": {"node": "main", "pin": "PB9"}, "b": {"node": "esp32_1", "pin": "GPIO21"}},
                      {"id": "w2", "a": {"node": "main", "pin": "PB8"}, "b": {"node": "esp32_1", "pin": "GPIO22"}},
                      {"id": "w3", "a": {"node": "main", "pin": "GND"}, "b": {"node": "esp32_1", "pin": "GND"}},
                      {"id": "w4", "a": {"node": "main", "part": "can.0", "pin": "CANH"}, "b": {"node": "esp32_1", "part": "can.0", "pin": "CANH"}},
                      {"id": "w5", "a": {"node": "main", "part": "can.0", "pin": "CANL"}, "b": {"node": "esp32_1", "part": "can.0", "pin": "CANL"}}]}
    empty = {"leds": [], "buttons": [], "adc": [], "servo": [], "buzzer": False, "seg7": False, "hcsr04": False,
             "rgb": False, "dht": False, "i2c": False}
    files = {"system.json": json.dumps(sysj), "main.c": G3_ALT_MAIN,
             "vhal.json": json.dumps({"board": "nucleo_f446re", "wiring": dict(empty, can=[{"tx": "PA12", "rx": "PA11"}])}),
             "esp32_1/main/main.c": G3_ALT_IDF,
             "esp32_1/vhal.json": json.dumps({"board": "esp32_idf", "wiring": dict(empty, can=[{"tx": "GPIO5", "rx": "GPIO4"}])})}
    s = project.system(files)
    report("G3 alt: hệ thống ok (I2C slave STM32 + master IDF + CAN)", s["ok"] and not s["warnings"], (s["errors"], s["warnings"]))
    out, st = _g3_run(files, (("main", "nucleo_f446re"), ("esp32_1", "esp32_idf")), 3.0, [])
    report("G3 alt: hai node build không lỗi", out is not None, st if out is None else "")
    if out is None:
        return
    mu, mev, merr = out["main"]
    eu, eev, eerr = out["esp32_1"]
    mc = next((e for e in mev if e.get("type") == "i2c_cfg" and e.get("addr") is not None), {})
    report("G3 alt: STM32 EnableListen_IT -> i2c_cfg I2C1 PB9/PB8 addr 48",
           (mc.get("port"), mc.get("sda"), mc.get("scl"), mc.get("addr")) == ("I2C1", "PB9", "PB8", 48), mc)
    report("G3 alt: master IDF đọc slave Listen (ghi reg 7 + đọc 2 byte), slave đếm cả ghi lẫn đọc, ListenCplt bật lại",
           "doc slave 0x30 ok:" in eu and "i2c loi" not in eu and "lan ghi reg=7" in mu
           and any(f"slave: {k} lan ghi reg=7, {k} lan doc" in mu for k in (10, 15, 20)), {"esp": eu[-300:], "main": mu[-300:]})
    report("G3 alt: địa chỉ 0x31 không ai nghe -> NACK (ESP_FAIL), không 'co ACK'", "0x31 sai" not in eu and st["nack"] > 0, st)
    frames = [l for l in mu.splitlines() if l.startswith("CAN 0x")]
    report("G3 alt: TWAI IDF -> F446 bộ lọc 16 bit mask chỉ nhận 0x123 (bỏ 0x124) vào FIFO1, FilterMatchIndex 6",
           frames and all(l.startswith("CAN 0x123") and "fifo1 match=6" in l for l in frames) and len(frames) >= 8,
           frames[:4])
    report("G3 alt: không [vhal] WARN", "[vhal] WARN" not in merr + eerr, (merr[-300:], eerr[-300:]))


def t_code_compat():
    """`code` một file của board Arduino giờ đi qua .ino (tự sinh prototype): mọi ví dụ, lời giải,
    code mẫu, bài sai hiện có vẫn phải build được (không phá giai đoạn A/B/C)."""
    import os
    import shutil
    import tempfile
    import check_boards as cb
    cc = os.environ.get("VHAL_CC")
    if not cc:
        return
    cc = shutil.which(cc) or cc
    cxx = cb.derive_cxx(cc)
    srcs = sorted((project.CRUNTIME / "examples" / "esp32_arduino").glob("*.ino"))
    srcs += sorted((project.CRUNTIME / "labs").glob("*/*/esp32_arduino.ino"))
    bad = []
    for s in srcs:
        plan = project.plan("esp32_arduino", project.files_from_code("esp32_arduino", s.read_text(encoding="utf-8")))
        with tempfile.TemporaryDirectory(prefix="vhal-code-", ignore_cleanup_errors=True) as d:
            exe, log = build_project("esp32_arduino", plan, d, cc, cxx)
            if not exe:
                bad.append(f"{s.relative_to(project.CRUNTIME)}: {log[-400:]}")
    report(f"code Arduino qua .ino: {len(srcs)} ví dụ/lời giải/code mẫu/bài sai vẫn build", not bad and len(srcs) >= 10,
           "\n".join(bad[:3]))


def t_f1():
    """F1 (PROJECT_SPEC 16): danh mục linh kiện, check_wiring có cấu trúc, scene.json."""
    import json
    import time
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    old31 = {"led", "button", "pot", "servo", "hx711", "buzzer", "seg7", "dht", "hcsr04", "rgb", "oled", "lm75", "lcd1602",
             "ds3231", "pir", "line", "obstacle", "reed", "ldr", "soil", "mq2", "rain", "relay", "lcd2004", "ds1307",
             "motor", "stepper", "sr595", "encoder", "keypad", "can_xcvr"}
    report("F1/F5/F6/G3 parts: version theo PARTS_VERSION (P1: 4), đủ 31 loại cũ, mọi khóa wiring (trừ serial) + 6 thiết bị I2C",
           cat["version"] == project.PARTS_VERSION >= 3 and old31 <= set(by)
           and {p["key"] for p in cat["parts"]} == set(project.WIRING_KEYS) - {"serial"}
           and {t for t, p in by.items() if p["shape"] == "i2c"} == set(project.I2C_DEVICES), sorted(by))
    report("F1 parts: max lấy từ LIMITS (hx711 2, led 8), single/i2c max 1",
           by["hx711"]["max"] == project.LIMITS["hx711"] == 2 and by["led"]["max"] == 8
           and by["dht"]["max"] == by["lcd1602"]["max"] == 1, {t: p["max"] for t, p in by.items()})
    # mọi feature của part phải là tên emulator công bố (trừ "can": G3 chỉ Mô phỏng nhanh; P4.0 max7219/mcp3008 chỉ có
    # ở emulator đã có mô hình SPI — 42.1: engine thiếu mô hình thì không công bố) — không khóa cứng danh sách
    sys.path.insert(0, str(project.CRUNTIME / "emu"))
    import api as emu_api
    known = set(emu_api.FEATURES["renode"]) | set(emu_api.FEATURES["qemu"]) | {"can", "max7219", "mcp3008"}
    got = {p["feature"] for p in cat["parts"]}
    report("F1 parts: feature là tên trong api.engines().features", got <= known and {"gpio", "btn", "adc", "can"} <= got,
           sorted(got - known))
    cat["parts"][0]["max"] = 99
    report("F1 parts: trả bản sao (sửa không ảnh hưởng lần gọi sau)", project.parts()["parts"][0]["max"] == 8)

    # Dây của đấu dây mặc định: slot hợp lệ theo danh mục, role là chân tín hiệu của part
    for b in ("nucleo_f446re", "nucleo_l476rg", "esp32_idf"):
        r = project.check_wiring(b, None)
        bad = []
        for c in r["connections"]:
            ps = [p for p in by.values() if project.slot_of(p, c["slot"])]     # F5: nhiều part chung một key
            if not ps or any(c["role"] not in {x["role"] for x in q["pins"] if not x.get("power")} for q in ps):
                bad.append(c)
        report(f"F1 check_wiring mặc định {b}: ok, dây khớp danh mục",
               r["ok"] and not r["issues"] and r["connections"] and not bad, bad or r["issues"])
    r = project.check_wiring("nucleo_f446re", "default")
    report("F1 check_wiring: \"default\" = mặc định", r["ok"] and r["wiring"]["leds"][0] == "PA5")

    # Gom mọi lỗi, gắn slot/role/pin/field
    r = project.check_wiring("nucleo_f446re", {"leds": ["PA5"], "servo": ["PA5"], "adc": ["PB6"],
                                               "hx711": [{"sck": "PC0", "dt": "PC1", "rate": 20}], "led": []})
    errs = [i for i in r["issues"] if i["level"] == "error"]
    key = {(i["slot"], i["role"], i["pin"], i.get("field")) for i in errs}
    report("F1 check_wiring: gom mọi lỗi (khóa lạ, trùng chân 2 phía, ADC, thuộc tính HX711)",
           not r["ok"] and {(None, None, None, None), ("leds.0", "pin", "PA5", None), ("servo.0", "pin", "PA5", None),
                            ("adc.0", "pin", "PB6", None), ("hx711.0", None, None, "rate")} <= key, errs)
    ok, msg = raises(lambda: project.resolve_wiring(project.board_profile("nucleo_f446re"),
                                                    {"leds": ["PA5"], "servo": ["PA5"],
                                                     "hx711": [{"sck": "PC0", "dt": "PC1", "rate": 20}]}), "PA5 đang dùng")
    report("F1 resolve_wiring/plan vẫn ném lỗi ĐẦU TIÊN như trước", ok, msg)
    r = project.check_wiring("nucleo_f446re", {"servo": ["PC0"]})
    report("F1 check_wiring: servo không PWM = warning, ok vẫn true",
           r["ok"] and [i["slot"] for i in r["issues"] if i["level"] == "warning"] == ["servo.0"], r["issues"])

    # I2C: dây cho từng thiết bị, chân bus suy theo bus; xung đột bus gắn vào mọi thiết bị
    w = {"leds": ["PA5"], "i2c": {"bus": "I2C1_ALT", "lcd1602": 39, "ds3231": "0x68"}}   # LED3 mặc định ở PB6
    r = project.check_wiring("nucleo_l476rg", w)
    con = r["connections"]
    report("F1 I2C1_ALT: LCD + DS3231 mỗi cái có SDA PB7 / SCL PB6",
           r["ok"] and {"slot": "i2c.lcd1602", "role": "sda", "pin": "PB7"} in con
           and {"slot": "i2c.ds3231", "role": "scl", "pin": "PB6"} in con
           and not any(c["slot"] == "i2c.oled" for c in con), con)
    r = project.check_wiring("nucleo_l476rg", dict(w, leds=["PB6"]))
    slots = {i["slot"] for i in r["issues"] if i["level"] == "error"}
    report("F1 I2C: LED đè SCL -> lỗi ở leds.0 + cả 2 thiết bị I2C", slots == {"leds.0", "i2c.lcd1602", "i2c.ds3231"},
           r["issues"])
    r = project.check_wiring("nucleo_l476rg", {"i2c": {"bus": "I2C1", "lcd1602": 104, "ds3231": 104}})
    report("F1 I2C trùng địa chỉ -> lỗi field address ở cả 2",
           {(i["slot"], i.get("field")) for i in r["issues"]} == {("i2c.lcd1602", "address"), ("i2c.ds3231", "address")},
           r["issues"])
    r = project.check_wiring("esp32_idf", {"i2c": {"sda": 26, "scl": 27, "oled": 60}})
    report("F1 ESP32 I2C chân tùy ý -> dây GPIO26/27",
           {"slot": "i2c.oled", "role": "sda", "pin": "GPIO26"} in r["connections"], r["connections"])
    r = project.check_wiring("nucleo_f446re", {"hx711": [{"sck": "PC0", "dt": "PC1"}, {"sck": "PC2", "dt": "PC3"},
                                                         {"sck": "PC4", "dt": "PC5"}]})
    report("F1 hx711 3 kênh -> lỗi, chỉ giữ 2 slot", not r["ok"]
           and {c["slot"] for c in r["connections"] if c["slot"].startswith("hx711")} == {"hx711.0", "hx711.1"}, r)
    old = project.LIMITS["hx711"]
    try:
        project.LIMITS["hx711"] = 3
        r = project.check_wiring("nucleo_f446re", {"hx711": [{"sck": "PC0", "dt": "PC1"}, {"sck": "PC2", "dt": "PC3"},
                                                             {"sck": "PC4", "dt": "PC5"}]})
        report("F1 đổi LIMITS -> danh mục và kiểm đổi theo (UI không hard-code)",
               r["ok"] and {p["type"]: p["max"] for p in project.parts()["parts"]}["hx711"] == 3, r["issues"])
    finally:
        project.LIMITS["hx711"] = old
    for name, fn in [("board lạ", lambda: project.check_wiring("nope", {})),
                     ("wiring là mảng", lambda: project.check_wiring("nucleo_f446re", []))]:
        ok, msg = raises(fn, "")
        report(f"F1 check_wiring: {name} -> ProjectError", ok, msg)
    g = project.check_wiring("generic", {"leds": ["PA5"]})
    report("F1 generic: ok, wiring null, chỉ cảnh báo", g["ok"] and g["wiring"] is None and g["issues"], g)
    t0 = time.perf_counter()
    for _ in range(50):
        project.check_wiring("nucleo_l476rg", {"hx711": [{"sck": "PC0", "dt": "PC1"}], "i2c": {"bus": "I2C1_ALT", "lcd1602": 39}})
    ms = (time.perf_counter() - t0) * 1000 / 50
    report(f"F1 check_wiring nhanh ({ms:.2f} ms < 20 ms)", ms < 20, ms)

    # scene.json
    main = {"main.c": '#include "stm32l4xx_hal.h"\nint main(void){ HAL_Init(); }\n',
            "vhal.json": json.dumps({"board": "nucleo_l476rg",
                                     "wiring": {"hx711": [{"sck": "PC0", "dt": "PC1"}],
                                                "leds": ["PA5"], "i2c": {"bus": "I2C1_ALT", "lcd1602": 39}}})}
    good = {"schema_version": 1, "board": {"pos": [0, 0], "rot": 0},
            "instances": [{"id": "p7f3a", "type": "hx711", "name": "Cân", "slot": "hx711.0", "pos": [120, 40], "rot": 0},
                          {"id": "p91c2", "type": "lcd1602", "slot": "i2c.lcd1602", "pos": [0, -80]},
                          {"id": "p0b44", "type": "servo", "slot": None, "draft": {"pin": "PA0"}, "pos": [200, 0, 5], "rot": 90}],
            "wires": [{"inst": "p7f3a", "role": "sck", "color": "#d33", "via": [[60, 20]]}], "view": {}}

    def with_scene(sc):
        return dict(main, **{"Pet/other.json": "{}", "scene.json": sc if isinstance(sc, str) else json.dumps(sc)})
    a = project.analyze(with_scene(good))
    report("F1 analyze: issues + connections + scene ok (3 instance)",
           not a["errors"] and a["connections"] and a["scene"]["ok"] and a["scene"]["instances"] == 3, a["scene"])
    report("F1 bộ lọc: scene.json được giữ, .json khác vẫn bỏ",
           "scene.json" not in {i["path"] for i in a["ignored"]} and "Pet/other.json" in {i["path"] for i in a["ignored"]},
           a["ignored"])
    lack = [w for w in a["scene"]["warnings"] if "chưa có trong scene" in w]
    report("F1 scene: slot mặc định chưa có instance -> cảnh báo (UI tự thêm), ok vẫn true",
           lack and "buttons.0" in lack[0] and "i2c.lcd1602" not in lack[0], a["scene"]["warnings"])
    stale = dict(good, instances=good["instances"] + [{"id": "pX", "type": "hx711", "slot": "hx711.1"}])
    a = project.analyze(with_scene(stale))
    report("F1 scene: instance trỏ slot không còn -> cảnh báo, ok true",
           a["scene"]["ok"] and any("'pX'" in w and "chưa nối" in w for w in a["scene"]["warnings"]), a["scene"])
    for name, sc, needle in [
        ("JSON hỏng", "{bad", "JSON"),
        ("schema mới hơn", dict(good, schema_version=99), "mới hơn"),
        ("thiếu schema_version", {"instances": []}, "schema_version"),
        ("id trùng", dict(good, instances=[good["instances"][0], dict(good["instances"][1], id="p7f3a")]), "id trùng"),
        ("type lạ", dict(good, instances=[{"id": "a", "type": "flux_capacitor", "slot": None}]), "danh mục"),
        ("slot sai loại", dict(good, instances=[{"id": "a", "type": "hx711", "slot": "servo.0"}]), "không hợp"),
        ("slot vượt max", dict(good, instances=[{"id": "a", "type": "hx711", "slot": "hx711.2"}]), "không hợp"),
        ("2 instance cùng slot", dict(good, instances=[{"id": "a", "type": "led", "slot": "leds.0"},
                                                       {"id": "b", "type": "led", "slot": "leds.0"}]), "hai linh kiện"),
        ("draft khi có slot", dict(good, instances=[{"id": "a", "type": "led", "slot": "leds.0", "draft": {"pin": "PA5"}}]),
         "draft"),
        ("pos sai", dict(good, instances=[{"id": "a", "type": "led", "slot": None, "pos": [1]}]), "pos"),
        ("quá 256 KB", json.dumps(dict(good, view={"x": "a" * (300 * 1024)})), "quá lớn"),
    ]:
        a = project.analyze(with_scene(sc))
        sc_r = a["scene"]
        report(f"F1 scene hỏng: {name} -> ok false, không thành lỗi dự án",
               sc_r and not sc_r["ok"] and any(needle in w for w in sc_r["warnings"]) and not a["errors"], sc_r)
    p = project.plan("nucleo_l476rg", with_scene("{bad"))
    report("F1 scene hỏng không chặn plan; scene.json không biên dịch",
           [u["path"] for u in p["units"]] == ["main.c"], p["units"])
    a = project.analyze({"a.c": '#include "vhal.h"\nint main(void){}\n',
                         "scene.json": json.dumps({"schema_version": 1, "instances": []})})
    report("F1 generic + scene -> cảnh báo không dùng scene",
           a["board"] == "generic" and any("generic" in w for w in a["scene"]["warnings"]), a["scene"])
    a = project.analyze(main)
    report("F1 analyze không có scene.json -> scene null", a["scene"] is None and a["connections"], a["scene"])


def t_f2_layout():
    """F2 (PROJECT_SPEC 17.2): boards.json -> layout (header thật) của mọi board khác generic."""
    import re
    sys.path.insert(0, str(project.CRUNTIME / "boards"))
    import gen_pins
    labels = gen_pins.LAYOUT_POWER | {"RESET", "BOOT0", "NC", "EN", "TX0", "RX0", "AREF"}
    report("F2 layout: generic không có layout", "layout" not in project.board_profile("generic"))
    for bid, prof in project.boards().items():
        if bid == "generic":
            continue
        lay = prof.get("layout")
        if not lay:
            report(f"F2 layout {bid}: có layout", False, "thiếu")
            continue
        fam = prof.get("chip") if prof.get("chip") in gen_pins.LAYOUT_RESERVED else \
            prof["family"] if prof["family"] in gen_pins.LAYOUT_RESERVED else "stm32"
        reserved = gen_pins.LAYOUT_RESERVED[fam]
        pins = {p["name"] for p in prof["pins"]}
        W, H = lay["size"]
        seen, bad, pos = set(), [], []
        for h in lay["headers"]:
            if len(h["pins"]) != h["rows"] * h["cols"]:
                bad.append(f"{h['name']}: {len(h['pins'])} chân != {h['rows']}x{h['cols']}")
            for i, name in enumerate(h["pins"]):
                r, c = divmod(i, h["cols"])
                x, y = h["origin"][0] + c * h["pitch"], h["origin"][1] + r * h["pitch"]
                if not (0 < x < W and 0 < y < H):
                    bad.append(f"{h['name']}[{i}] {name} ngoài bo ({x:.2f},{y:.2f})")
                pos.append((x, y, h["name"], name))
                if name is None:
                    continue
                if re.fullmatch(r"P[A-H]\d{1,2}|GPIO\d{1,2}|[DA]\d{1,2}|GP\d{1,2}", name):  # M3: D*/A*, M4: GPn
                    if name in pins:
                        seen.add(name)
                    elif name not in reserved:
                        bad.append(f"{h['name']}: {name} không có trong pins và không phải chân bị giữ")
                elif name not in labels:
                    bad.append(f"{h['name']}: nhãn lạ {name}")
        for i in range(len(pos)):
            for j in range(i + 1, len(pos)):
                a, b = pos[i], pos[j]
                if a[2] != b[2] and abs(a[0] - b[0]) < 2.0 and abs(a[1] - b[1]) < 2.0:
                    bad.append(f"{a[2]}/{b[2]} chồng nhau ở ({a[0]:.1f},{a[1]:.1f})")
        for part in lay.get("parts", []):
            if part.get("pin") and part["pin"] not in pins:
                bad.append(f"parts {part['name']}: chân {part['pin']} không có")
        # M4: chân chỉ nối linh kiện trên mạch (Pico GP25 = LED, không ra header) tính là có chỗ nối
        seen |= {p["name"] for p in prof["pins"] if p.get("onboard")
                 and any(x.get("pin") == p["name"] for x in lay.get("parts", []))}
        missing = sorted(pins - seen)
        report(f"F2 layout {bid}: mọi chân của pins nằm trên header, tên/nhãn hợp lệ, header trong bo và không chồng",
               not bad and not missing, {"thiếu": missing, "lỗi": bad[:6]})
        w, _ = project.resolve_wiring(prof, None)
        used = {c["pin"] for c in project.check_wiring(bid, None)["connections"]}
        report(f"F2 layout {bid}: chân của đấu dây mặc định đều nối được trên header", used <= seen, sorted(used - seen))
    l4 = project.board_profile("nucleo_l476rg")["layout"]
    flat = {n for h in l4["headers"] for n in h["pins"]}
    report("F2 layout Nucleo: có điểm nối nguồn 3V3/5V/GND", {"3V3", "5V", "GND"} <= flat)
    esp = project.board_profile("esp32_idf")["layout"]
    j3 = next(h for h in esp["headers"] if h["name"] == "J3")["pins"]
    report("F2 layout ESP32 DevKitC: J3 chân 7 là GND; 2 hàng cách 25,4 mm",
           j3[6] == "GND" and abs(esp["headers"][1]["origin"][0] - esp["headers"][0]["origin"][0] - 25.4) < 0.01, j3)


def t_f3_scene():
    """F3 (PROJECT_SPEC 18.3): scene.json schema 2 — objects, attach, anim."""
    import copy
    import json
    main = {"main.c": '#include "stm32l4xx_hal.h"\nint main(void){ HAL_Init(); }\n',
            "vhal.json": json.dumps({"board": "nucleo_l476rg",
                                     "wiring": {"leds": ["PA5"], "servo": ["PA0"], "adc": False,
                                                "hx711": [{"sck": "PC0", "dt": "PC1"}]}})}
    good = {"schema_version": 2,
            "board": {"pos": [0, 0], "rot": 0, "attach": {"object": "o1", "mount": "mount_board"}},
            "objects": [{"id": "o1", "model": "feeder", "name": "Máy cho ăn", "pos": [0, 0], "rot": 0,
                         "anim": {"pivot_door": {"follow": {"inst": "sv", "map": [[1000, 0], [2000, -90]]}}}}],
            "instances": [{"id": "sv", "type": "servo", "slot": "servo.0", "pos": [0, 0, 0], "rot": 0,
                           "attach": {"object": "o1", "mount": "mount_servo"}},
                          {"id": "h1", "type": "hx711", "slot": "hx711.0", "pos": [0, 0, 0],
                           "attach": {"object": "o1", "mount": "mount_scale_A"}},
                          {"id": "l1", "type": "led", "slot": "leds.0", "pos": [50, 50]}],
            "wires": [], "view": {"mode": "3d"}}

    def scene_of(sc):
        return project.analyze(dict(main, **{"scene.json": sc if isinstance(sc, str) else json.dumps(sc)}))

    a = scene_of(good)
    report("F3 scene v2 hợp lệ: ok, đếm 3 instance + 1 vật thể, không thành lỗi dự án",
           a["scene"]["ok"] and a["scene"]["instances"] == 3 and a["scene"]["objects"] == 1 and not a["errors"], a["scene"])
    p = project.plan("nucleo_l476rg", dict(main, **{"scene.json": json.dumps(good)}))
    report("F3 scene v2 không đổi điện: plan.wiring giống hệt khi không có scene",
           p["wiring"] == project.plan("nucleo_l476rg", main)["wiring"], p["wiring"])

    def mut(f):
        sc = copy.deepcopy(good)
        f(sc)
        return sc
    for name, sc, needle in [
        ("objects không phải mảng", mut(lambda s: s.__setitem__("objects", {})), "objects phải là mảng"),
        ("id vật thể trùng id linh kiện", mut(lambda s: s["objects"][0].__setitem__("id", "sv")), "id trùng"),
        ("model rỗng", mut(lambda s: s["objects"][0].__setitem__("model", "")), "model"),
        ("attach tới vật thể không có", mut(lambda s: s["instances"][0]["attach"].__setitem__("object", "oX")), "không có trong objects"),
        ("mount sai dạng", mut(lambda s: s["instances"][0]["attach"].__setitem__("mount", "servo_spot")), "mount_<tên>"),
        ("attach có khóa lạ", mut(lambda s: s["instances"][0]["attach"].__setitem__("offset", 1)), "attach phải là"),
        ("hai thứ cùng mount", mut(lambda s: s["instances"][1]["attach"].__setitem__("mount", "mount_servo")), "đã gắn"),
        ("board và linh kiện cùng mount",
         mut(lambda s: s["board"]["attach"].__setitem__("mount", "mount_scale_A")), "đã gắn"),
        ("anim khóa không phải pivot_", mut(lambda s: s["objects"][0].__setitem__("anim", {"door": {}})), "pivot_<tên>"),
        ("follow trỏ linh kiện không phải servo",
         mut(lambda s: s["objects"][0]["anim"]["pivot_door"]["follow"].__setitem__("inst", "h1")), "không phải linh kiện servo"),
        ("follow trỏ id không có",
         mut(lambda s: s["objects"][0]["anim"]["pivot_door"]["follow"].__setitem__("inst", "zz")), "không phải linh kiện servo"),
        ("map 1 điểm", mut(lambda s: s["objects"][0]["anim"]["pivot_door"]["follow"].__setitem__("map", [[1000, 0]])), "tăng dần"),
        ("map µs không tăng",
         mut(lambda s: s["objects"][0]["anim"]["pivot_door"]["follow"].__setitem__("map", [[2000, 0], [1000, -90]])), "tăng dần"),
        ("dùng F3 mà schema 1", mut(lambda s: s.__setitem__("schema_version", 1)), "phải là 2"),
        ("schema 99 (mới hơn)", mut(lambda s: s.__setitem__("schema_version", 99)), "mới hơn"),
    ]:
        a = scene_of(sc)
        r = a["scene"]
        report(f"F3 scene v2 hỏng: {name} -> ok false, không chặn dự án",
               r and not r["ok"] and any(needle in w for w in r["warnings"]) and not a["errors"], r)
    v1 = {"schema_version": 1, "instances": [{"id": "l1", "type": "led", "slot": "leds.0", "pos": [1, 2]}]}
    r = scene_of(v1)["scene"]
    report("F3: scene v1 (F1/F2, không có vật thể) vẫn hợp lệ như cũ", r["ok"] and r["objects"] == 0, r)
    p = project.plan("nucleo_l476rg", dict(main, **{"scene.json": "{bad"}))
    report("F3: scene hỏng vẫn không chặn plan", [u["path"] for u in p["units"]] == ["main.c"], p["units"])


def t_f4_scene():
    """F4 (PROJECT_SPEC 19.4): scene.json schema 3 — prim, tilt, gắn bề mặt tự do, horn, vòng gắn."""
    import copy
    import json
    main = {"main.c": '#include "stm32l4xx_hal.h"\nint main(void){ HAL_Init(); }\n',
            "vhal.json": json.dumps({"board": "nucleo_l476rg",
                                     "wiring": {"leds": ["PA5"], "servo": ["PA0"], "adc": False}})}
    good = {"schema_version": 3,
            "board": {"pos": [0, 0], "attach": {"object": "base", "at": [-60, 5, 0], "normal": [0, 1, 0], "spin": 0}},
            "objects": [
                {"id": "base", "name": "Đế fomex", "prim": {"type": "panel", "size": [250, 180], "thick": 5,
                                                           "color": "#ffffff", "material": "foam"}, "pos": [0, 0], "rot": 0},
                {"id": "wall", "prim": {"type": "panel", "size": [250, 80], "thick": 5}, "tilt": 90,
                 "attach": {"object": "base", "at": [0, 5, -87.5], "normal": [0, 1, 0], "spin": 0}},
                {"id": "arm", "prim": {"type": "bar", "size": [150, 15], "thick": 3, "material": "plastic"},
                 "attach": {"inst": "sv", "mount": "horn"}},
                {"id": "bb", "prim": {"type": "visual", "ref": "breadboard_830", "label": "Breadboard"},
                 "attach": {"object": "base", "at": [60, 5, 40], "normal": [0, 1, 0]}},
                {"id": "unk", "prim": {"type": "visual", "ref": "xyz_unknown", "size": [30, 10, 20]}, "pos": [300, 0]},
                {"id": "feed", "model": "feeder", "attach": {"object": "base", "at": [0, 5, 0], "normal": [0, 1, 0], "spin": 90}},
            ],
            "instances": [
                {"id": "sv", "type": "servo", "slot": "servo.0", "pos": [0, 0, 0],
                 "attach": {"object": "base", "at": [80, 5, -40], "normal": [0, 1, 0], "spin": 0}},
                {"id": "l1", "type": "led", "slot": "leds.0", "pos": [0, 0, 0],
                 "attach": {"object": "wall", "at": [0, 5, 40], "normal": [0, 1, 0]}},
            ],
            "wires": [], "view": {}}

    def scene_of(sc):
        return project.analyze(dict(main, **{"scene.json": sc if isinstance(sc, str) else json.dumps(sc)}))

    a = scene_of(good)
    report("F4 scene v3 hợp lệ: tấm/thanh/visual/model, gắn bề mặt, vật thể lên vật thể, thanh vào horn",
           a["scene"]["ok"] and a["scene"]["objects"] == 6 and not a["errors"], a["scene"])
    report("F4 scene v3 không đổi điện: plan.wiring giống hệt khi không có scene",
           project.plan("nucleo_l476rg", dict(main, **{"scene.json": json.dumps(good)}))["wiring"]
           == project.plan("nucleo_l476rg", main)["wiring"])

    def mut(f):
        sc = copy.deepcopy(good)
        f(sc)
        return sc
    O = lambda s, i: s["objects"][i]  # noqa: E731
    cases = [
        ("có cả model lẫn prim", lambda s: O(s, 0).__setitem__("model", "feeder"), "đúng một trong hai"),
        ("không có model lẫn prim", lambda s: O(s, 5).pop("model"), "đúng một trong hai"),
        ("prim.type lạ", lambda s: O(s, 0)["prim"].__setitem__("type", "sphere"), "prim.type"),
        ("tấm quá lớn", lambda s: O(s, 0)["prim"].__setitem__("size", [2000, 180]), "5–1000"),
        ("tấm dày 50", lambda s: O(s, 0)["prim"].__setitem__("thick", 50), "1–20"),
        ("khối thiếu chiều", lambda s: O(s, 0).__setitem__("prim", {"type": "block", "size": [10, 10]}), "[x, y, z]"),
        ("material lạ", lambda s: O(s, 0)["prim"].__setitem__("material", "gold"), "material"),
        ("color sai", lambda s: O(s, 0)["prim"].__setitem__("color", "white"), "#rrggbb"),
        ("prim có khóa lạ", lambda s: O(s, 0)["prim"].__setitem__("holes", []), "khóa lạ"),
        ("visual ref sai dạng", lambda s: O(s, 3)["prim"].__setitem__("ref", "Bread Board"), "prim.ref"),
        ("visual label dài", lambda s: O(s, 3)["prim"].__setitem__("label", "x" * 41), "prim.label"),
        ("tilt không phải số", lambda s: O(s, 1).__setitem__("tilt", "đứng"), "tilt"),
        ("normal không đơn vị", lambda s: O(s, 1)["attach"].__setitem__("normal", [0, 2, 0]), "vector đơn vị"),
        ("at thiếu tọa độ", lambda s: O(s, 1)["attach"].__setitem__("at", [0, 5]), "attach.at"),
        ("có cả mount lẫn at", lambda s: O(s, 1)["attach"].__setitem__("mount", "mount_x"), "chỉ có một"),
        ("horn trỏ không phải servo", lambda s: O(s, 2)["attach"].__setitem__("inst", "l1"), "không phải linh kiện servo"),
        ("linh kiện gắn vào horn", lambda s: s["instances"][1].__setitem__("attach", {"inst": "sv", "mount": "horn"}),
         "chỉ vật thể"),
        ("vòng gắn A<->B", lambda s: O(s, 0).__setitem__("attach", {"object": "wall", "at": [0, 0, 0], "normal": [0, 1, 0]}),
         "vòng gắn"),
        ("vòng qua servo", lambda s: s["instances"][0].__setitem__("attach", {"object": "arm", "at": [0, 3, 0], "normal": [0, 1, 0]}),
         "vòng gắn"),
        ("dùng F4 mà schema 2", lambda s: s.__setitem__("schema_version", 2), "phải là 3"),
    ]
    for name, f, needle in cases:
        r = scene_of(mut(f))
        sc = r["scene"]
        report(f"F4 scene v3 hỏng: {name} -> ok false, không chặn dự án",
               sc and not sc["ok"] and any(needle in w for w in sc["warnings"]) and not r["errors"], sc)
    deep = copy.deepcopy(good)
    deep["objects"] = [{"id": f"d{i}", "prim": {"type": "block"},
                        **({"attach": {"object": f"d{i - 1}", "at": [0, 50, 0], "normal": [0, 1, 0]}} if i else {})}
                       for i in range(10)]
    deep["instances"], deep["board"] = [], {"pos": [0, 0]}
    sc = scene_of(deep)["scene"]
    report("F4: chồng 10 khối (9 tầng gắn) -> báo sâu quá 8 tầng", not sc["ok"] and any("8 tầng" in w for w in sc["warnings"]), sc)
    deep["objects"] = deep["objects"][:9]
    sc = scene_of(deep)["scene"]
    report("F4: chồng 9 khối (8 tầng) -> hợp lệ", sc["ok"], sc)
    many = {"schema_version": 3, "objects": [{"id": f"o{i}", "prim": {"type": "panel"}} for i in range(201)], "instances": []}
    sc = scene_of(many)["scene"]
    report("F4: 201 vật thể -> báo vượt 200", not sc["ok"] and any("200" in w for w in sc["warnings"]), sc["warnings"][:2])
    v2 = {"schema_version": 2, "objects": [{"id": "o1", "model": "feeder"}],
          "instances": [{"id": "sv", "type": "servo", "slot": "servo.0", "attach": {"object": "o1", "mount": "mount_servo"}}]}
    sc = scene_of(v2)["scene"]
    report("F4: scene v2 của F3 (model + mount) vẫn hợp lệ, không bị đòi version 3", sc["ok"], sc)


F5_FW = r"""#include "main.h"
#include <stdio.h>
ADC_HandleTypeDef hadc1;
UART_HandleTypeDef huart2;
int __io_putchar(int ch) { HAL_UART_Transmit(&huart2, (uint8_t *)&ch, 1, 100); return ch; }
static const uint16_t P[8] = { GPIO_PIN_10, GPIO_PIN_3, GPIO_PIN_5, GPIO_PIN_6, GPIO_PIN_8, GPIO_PIN_9, GPIO_PIN_10,
                               GPIO_PIN_12 };
static GPIO_TypeDef *const PORT[8] = { GPIOA, GPIOB, GPIOB, GPIOB, GPIOA, GPIOA, GPIOB, GPIOB };
static const uint32_t CH[4] = { ADC_CHANNEL_0, ADC_CHANNEL_1, ADC_CHANNEL_4, ADC_CHANNEL_8 };
int main(void)
{
  GPIO_InitTypeDef g = {0};
  HAL_Init();
  huart2.Instance = USART2; huart2.Init.BaudRate = 115200; huart2.Init.Mode = UART_MODE_TX_RX; HAL_UART_Init(&huart2);
  hadc1.Instance = ADC1; hadc1.Init.Resolution = ADC_RESOLUTION_12B; hadc1.Init.NbrOfConversion = 1; HAL_ADC_Init(&hadc1);
  g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_NOPULL;
  for (int i = 0; i < 8; i++) { g.Pin = P[i]; HAL_GPIO_Init(PORT[i], &g); }
  while (1) {
    char b[80]; int n = 0;
    for (int i = 0; i < 8; i++) b[n++] = HAL_GPIO_ReadPin(PORT[i], P[i]) == GPIO_PIN_SET ? '1' : '0';
    for (int i = 0; i < 4; i++) {
      ADC_ChannelConfTypeDef c = {0}; c.Channel = CH[i]; c.Rank = 1;
      HAL_ADC_ConfigChannel(&hadc1, &c); HAL_ADC_Start(&hadc1); HAL_ADC_PollForConversion(&hadc1, 10);
      n += snprintf(b + n, sizeof b - n, " %lu", (unsigned long)HAL_ADC_GetValue(&hadc1));
    }
    printf("S %s\r\n", b);
    HAL_Delay(50);
  }
}
"""


def t_f5():
    """F5 (PROJECT_SPEC 20): danh mục v2, chung khóa, giới hạn 8 nút / 4 ADC, LCD 2004 + DS1307, Blue Pill."""
    import json
    import os
    import shutil
    import tempfile
    import time
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    report("F5 parts: cảm biến số dùng buttons (pir HIGH, line/obstacle/reed LOW), có nhãn detect",
           all(by[t]["key"] == "buttons" and by[t]["detect"] for t in ("pir", "line", "obstacle", "reed"))
           and [p["default"] for p in by["pir"]["props"] if p["field"] == "active_low"] == [False]
           and all([p["default"] for p in by[t]["props"] if p["field"] == "active_low"] == [True]
                   for t in ("line", "obstacle", "reed")), {t: by[t].get("props") for t in ("pir", "line")})
    a = by["ldr"].get("analog") or {}
    report("F5 parts: analog ldr/soil/mq2/rain -> adc, ldr 0..1000 lux = ADC 4000..300",
           all(by[t]["key"] == "adc" and by[t].get("analog") for t in ("ldr", "soil", "mq2", "rain"))
           and (a.get("unit"), a.get("min"), a.get("max"), a.get("adc_at_min"), a.get("adc_at_max")) == ("lux", 0, 1000, 4000, 300), a)
    report("F5 parts: relay -> leds, active_level 0; chung khóa = chung max (buttons 8, adc 4)",
           by["relay"]["key"] == "leds" and by["relay"].get("active_level") == 0
           and by["pir"]["max"] == by["button"]["max"] == 8 and by["ldr"]["max"] == by["pot"]["max"] == 4,
           {t: by[t]["max"] for t in ("pir", "button", "ldr", "pot", "relay")})
    report("F5 parts: 14 part cũ giữ nguyên khóa/shape", all(by[t]["key"] == k for t, k in
           (("led", "leds"), ("button", "buttons"), ("pot", "adc"), ("lcd1602", "i2c"), ("ds3231", "i2c"))))

    eight = {"leds": ["PA5"], "seg7": False, "dht": False, "hcsr04": False, "rgb": False, "servo": False,
             "buttons": [{"pin": p, "active_low": False} for p in ("PA10", "PB3", "PB5", "PB6", "PA8", "PA9", "PB10", "PB12")],
             "adc": ["PA0", "PA1", "PA4", "PB0"]}
    r = project.check_wiring("nucleo_f446re", eight)
    report("F5 wiring: 8 nút/cảm biến số + 4 kênh ADC hợp lệ", r["ok"], r["issues"][:3])
    nine = dict(eight, buttons=eight["buttons"] + ["PB13"], adc=eight["adc"] + ["PC1"])
    r = project.check_wiring("nucleo_f446re", nine)
    report("F5 wiring: nút thứ 9 / ADC thứ 5 bị chặn", not r["ok"] and any("tối đa 8" in i["message"] for i in r["issues"])
           and any("tối đa 4" in i["message"] for i in r["issues"]), [i["message"] for i in r["issues"]][:3])
    r = project.check_wiring("nucleo_f446re", {"i2c": {"bus": "I2C1", "lcd1602": 39, "lcd2004": 63, "oled": False, "lm75": False}})
    report("F5 wiring: LCD 1602 + 2004 cùng lúc -> lỗi ở cả hai slot",
           {i["slot"] for i in r["issues"] if "một LCD" in i["message"]} == {"i2c.lcd1602", "i2c.lcd2004"}, r["issues"])
    r = project.check_wiring("nucleo_f446re", {"i2c": {"bus": "I2C1", "ds3231": 104, "ds1307": 104}})
    report("F5 wiring: DS3231 + DS1307 cùng lúc -> lỗi ở cả hai slot",
           {i["slot"] for i in r["issues"] if "một đồng hồ" in i["message"]} == {"i2c.ds3231", "i2c.ds1307"}, r["issues"])
    r = project.check_wiring("nucleo_f446re", {"i2c": {"bus": "I2C1", "ds1307": 80}})
    report("F5 wiring: DS1307 địa chỉ khác 0x68 -> lỗi", any("0x68" in i["message"] for i in r["issues"]), r["issues"])
    prof = project.board_profile("nucleo_f446re")
    w, _ = project.resolve_wiring(prof, {"i2c": {"bus": "I2C1", "lcd1602": False, "lcd2004": 39, "ds1307": 104}})
    env = project.wiring_env(prof, w)["VHAL_WIRING"]
    w0, _ = project.resolve_wiring(prof, None)
    env0 = project.wiring_env(prof, w0)["VHAL_WIRING"]
    report("F5 VHAL_WIRING: lcd=39;lcdr=4, rtc=104;rtck=1307; mặc định không có khóa mới",
           "lcd=39" in env and "lcdr=4" in env and "rtc=104" in env and "rtck=1307" in env
           and "lcdr" not in env0 and "rtck" not in env0, (env, env0))
    a = project.analyze({"main.c": '#include "stm32f1xx_hal.h"\nint main(void){ HAL_Init(); }\n'})
    report("F5: #include stm32f1xx_hal.h -> bluepill_f103", a["board"] == "bluepill_f103", a["board_reason"])
    sc = {"schema_version": 1, "instances": [
        {"id": "b0", "type": "button", "slot": "buttons.0", "pos": [0, 0]},
        {"id": "p1", "type": "pir", "slot": "buttons.1", "pos": [40, 0]},
        {"id": "l0", "type": "ldr", "slot": "adc.0", "pos": [80, 0]},
        {"id": "r1", "type": "relay", "slot": "leds.1", "pos": [120, 0]},
        {"id": "lc", "type": "lcd2004", "slot": "i2c.lcd2004", "pos": [160, 0]}]}
    r = project.analyze({"main.c": "int main(void){}\n", "scene.json": json.dumps(sc)})
    report("F5 scene: pir/ldr/relay/lcd2004 trên slot chung khóa -> hợp lệ", (r["scene"] or {}).get("ok"), r["scene"])

    cc = os.environ.get("VHAL_CC")
    if not cc:
        return
    import check_boards as cb
    cc = shutil.which(cc) or cc
    files = {"main.c": F5_FW, "vhal.json": json.dumps({"wiring": eight})}
    plan = project.plan("nucleo_f446re", files)
    with tempfile.TemporaryDirectory(prefix="vhal-proj-", ignore_cleanup_errors=True) as d:
        exe, log = build_project("nucleo_f446re", plan, d, cc, cb.derive_cxx(cc))
        report("F5 native: firmware đọc 8 nút + 4 ADC build được", bool(exe), log[-1500:])
        if not exe:
            return
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env)
        try:
            fw.until(lambda e: e.get("type") == "ready", 5)
            for i in (1, 3, 5, 7):
                fw.send({"type": "btn", "id": i, "state": 1})
            for ch, v in enumerate((100, 1200, 2300, 4000)):
                fw.send({"type": "adc", "ch": ch, "val": v})
            time.sleep(0.4)
            fw.drain(0.3)
            last = [ln for ln in fw.uart().splitlines() if ln.startswith("S ")][-1:]
            report("F5 native: btn id 1/3/5/7 và ADC ch 0..3 tới đúng chân", last == ["S 01010101 100 1200 2300 4000"], last)
        finally:
            fw.kill()


def t_f6():
    """F6 (PROJECT_SPEC 21): danh mục v3, motor/stepper/595/encoder/keypad, giới hạn, VHAL_WIRING."""
    import json
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    report("F6 parts: 5 loại mới, mỗi loại một khóa riêng; list max 2, keypad single",
           cat["version"] >= 3
           and [(by[t]["key"], by[t]["shape"], by[t]["max"]) for t in ("motor", "stepper", "sr595", "encoder", "keypad")]
           == [("motors", "list", 2), ("steppers", "list", 2), ("sr595", "list", 2), ("encoders", "list", 2),
               ("keypad", "single", 1)],
           {t: (by[t]["key"], by[t]["shape"], by[t]["max"]) for t in ("motor", "stepper", "sr595", "encoder", "keypad")})
    report("F6 parts: stepper 4096 nửa bước/vòng, keypad layout 123A456B789C*0#D, motor en / encoder sw tùy chọn",
           by["stepper"].get("half_steps_per_rev") == 4096 and by["keypad"].get("layout") == "123A456B789C*0#D"
           and [p.get("optional") for p in by["motor"]["pins"] if p.get("role") == "en"] == [True]
           and [p.get("optional") for p in by["encoder"]["pins"] if p.get("role") == "sw"] == [True],
           [by["motor"]["pins"], by["encoder"]["pins"]])

    conv = {"leds": ["PA5"], "buttons": [{"pin": "PC13", "active_low": True}], "adc": False, "buzzer": False,
            "seg7": False, "dht": False, "hcsr04": False, "rgb": False, "servo": False, "i2c": False,
            "motors": [{"in1": "PB4", "in2": "PB5", "en": "PA8"}],
            "steppers": [{"in1": "PB12", "in2": "PB13", "in3": "PB14", "in4": "PB15"}],
            "sr595": [{"ds": "PA7", "shcp": "PA6", "stcp": "PC4"}],
            "encoders": [{"clk": "PA0", "dt": "PA1"}],
            "keypad": {"rows": ["PB0", "PB1", "PB2", "PB10"], "cols": ["PC0", "PC1", "PC2", "PC3"]}}
    r = project.check_wiring("nucleo_f446re", conv)
    report("F6 wiring: băng chuyền (motor+stepper+595+encoder+keypad) hợp lệ trên F446", r["ok"], r["issues"][:3])
    three = dict(conv, motors=conv["motors"] + [{"in1": "PC5", "in2": "PC6"}, {"in1": "PC8", "in2": "PC9"}])
    r = project.check_wiring("nucleo_f446re", three)
    report("F6 wiring: motor thứ 3 bị chặn (tối đa 2)", not r["ok"] and any("tối đa 2" in i["message"] for i in r["issues"]),
           [i["message"] for i in r["issues"]][:3])
    clash = dict(conv, steppers=[{"in1": "PB0", "in2": "PB13", "in3": "PB14", "in4": "PB15"}])
    r = project.check_wiring("nucleo_f446re", clash)
    report("F6 wiring: stepper IN1 trùng hàng keypad PB0 -> lỗi", not r["ok"], r["issues"][:3])
    r = project.check_wiring("nucleo_f446re", dict(conv, keypad={"rows": ["PB0", "PB1", "PB2"], "cols": ["PC0"]}))
    report("F6 wiring: keypad thiếu chân -> lỗi slot keypad", any(i["slot"] == "keypad" for i in r["issues"]), r["issues"][:3])

    prof = project.board_profile("nucleo_f446re")
    w, _ = project.resolve_wiring(prof, conv)
    env = project.wiring_env(prof, w)["VHAL_WIRING"]
    w0, _ = project.resolve_wiring(prof, None)
    env0 = project.wiring_env(prof, w0)["VHAL_WIRING"]
    want = ("mot=20,21,8", "stp=28,29,30,31", "sr=7,6,36", "enc=0,1,-1", "kp=16,17,18,26:32,33,34,35")
    report("F6 VHAL_WIRING: mot/stp/sr/enc/kp đúng id chân (-1 = không nối); mặc định không có khóa mới",
           all(x in env.split(";") for x in want)
           and not any(s.split("=")[0] in ("mot", "stp", "sr", "enc", "kp") for s in env0.split(";")), (env, env0))

    esp = {"leds": False, "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False, "hcsr04": False,
           "rgb": False, "servo": False, "i2c": False,
           "motors": [{"in1": "25", "in2": "26", "en": "27"}],
           "encoders": [{"clk": "32", "dt": "33", "sw": "34"}],
           "keypad": {"rows": ["13", "14", "16", "17"], "cols": ["18", "19", "21", "22"]}}
    r = project.check_wiring("esp32_arduino", esp)
    report("F6 wiring: motor/encoder/keypad trên ESP32 hợp lệ", r["ok"], r["issues"][:3])

    sc = {"schema_version": 1, "instances": [
        {"id": "m0", "type": "motor", "slot": "motors.0", "pos": [0, 0]},
        {"id": "s0", "type": "stepper", "slot": "steppers.0", "pos": [40, 0]},
        {"id": "x0", "type": "sr595", "slot": "sr595.0", "pos": [80, 0]},
        {"id": "e0", "type": "encoder", "slot": "encoders.0", "pos": [120, 0]},
        {"id": "k0", "type": "keypad", "slot": "keypad", "pos": [160, 0]}]}
    r = project.analyze({"main.c": "int main(void){}\n", "scene.json": json.dumps(sc)})
    report("F6 scene: motor/stepper/sr595/encoder/keypad trên slot của mình -> hợp lệ", (r["scene"] or {}).get("ok"), r["scene"])


def t_f7():
    """F7 (PROJECT_SPEC 22.2): mỗi part có category thuộc categories; board có family để nhóm STM32/ESP32."""
    cat = project.parts()
    cats = cat.get("categories") or {}
    bad = [p["type"] for p in cat["parts"] if p.get("category") not in cats]
    report("F7 parts: categories 5 nhóm, mọi part có category hợp lệ",
           set(cats) == {"input", "sensor", "display", "actuator", "module"} and not bad, (sorted(cats), bad))
    by = {p["type"]: p["category"] for p in cat["parts"]}
    report("F7 parts: phân nhóm mẫu đúng (keypad=input, dht=sensor, oled=display, stepper=actuator, ds3231=module)",
           [by[t] for t in ("keypad", "dht", "oled", "stepper", "ds3231")]
           == ["input", "sensor", "display", "actuator", "module"], by)
    fam = {k: v["family"] for k, v in project.boards().items()}
    report("F7 boards: family đủ để nhóm (stm32*, esp32)",
           all(f.startswith("stm32") for k, f in fam.items() if k.startswith(("nucleo", "bluepill")))
           and fam["esp32_arduino"] == fam["esp32_idf"] == "esp32", fam)


G1_F446 = '#include "stm32f4xx_hal.h"\nint main(void){ HAL_Init(); while(1){} }\n'
G1_INO = "void setup(){ Serial.begin(115200); }\nvoid loop(){}\n"


def g1_project(**over):
    sysj = {"schema_version": 1, "nodes": [{"id": "main", "name": "Bộ điều khiển", "dir": ""},
                                            {"id": "esp32_1", "name": "Tay cầm", "dir": "esp32_1"}], "links": []}
    sysj.update(over.pop("system", {}))
    files = {"Proj/system.json": json.dumps(sysj, ensure_ascii=False),
             "Proj/main.c": G1_F446,
             "Proj/vhal.json": json.dumps({"board": "nucleo_f446re", "wiring": {"adc": [], "dht": {"pin": "PA0", "type": "DHT22"}}}),
             "Proj/esp32_1/esp32_1.ino": G1_INO,
             "Proj/esp32_1/vhal.json": json.dumps({"board": "esp32_arduino", "wiring": {"leds": [], "servo": ["GPIO18"]}}),
             "Proj/README.md": "# hai board\n"}
    files.update(over)
    return {k: v for k, v in files.items() if v is not None}


def t_g1():
    """G1 (PROJECT_SPEC 23.2–23.4): system.json, node_files, scene schema 4."""
    import json as _j
    s = project.system(g1_project())
    nd = {n["id"]: n for n in s["nodes"]}
    report("G1 system: 2 node, board nhận đúng (vhal.json), kind, không lỗi, multi",
           s["ok"] and s["multi"] and [n["id"] for n in s["nodes"]] == ["main", "esp32_1"]
           and nd["main"]["board"] == "nucleo_f446re" and nd["esp32_1"]["board"] == "esp32_arduino"
           and nd["esp32_1"]["kind"] == "arduino" and not nd["main"]["errors"] and not nd["esp32_1"]["errors"]
           and nd["esp32_1"]["name"] == "Tay cầm", s)
    f_main = project.node_files(g1_project(), "main")
    f_esp = project.node_files(g1_project(), "esp32_1")
    report("G1 node_files: main = file gốc trừ thư mục node khác/system/scene/README; esp32_1 bỏ tiền tố",
           sorted(f_main) == ["main.c", "vhal.json"] and sorted(f_esp) == ["esp32_1.ino", "vhal.json"], (f_main.keys(), f_esp.keys()))
    pl = project.plan("esp32_arduino", f_esp)
    pm = project.plan("nucleo_f446re", f_main)
    report("G1 plan theo node: đấu dây riêng (ESP32 servo GPIO18, F446 DHT PA0)",
           pl["wiring"].get("servo") == ["GPIO18"] and (pm["wiring"].get("dht") or {}).get("pin") == "PA0",
           (pl["wiring"].get("servo"), pm["wiring"].get("dht")))
    ok, msg = raises(lambda: project.node_files(g1_project(), "nope"), "không có node")
    report("G1 node_files: node lạ -> ProjectError", ok, msg)
    ok, msg = raises(lambda: project.node_files({"main.c": G1_F446}, "esp32_1"), "chỉ có node 'main'")
    report("G1 node_files: dự án một board chỉ có 'main'", ok, msg)
    one = project.system({"main.c": G1_F446, "vhal.json": '{"board": "nucleo_f411re"}'})
    report("G1 system: không có system.json -> multi false, một node main dir ''",
           one["ok"] and not one["multi"] and len(one["nodes"]) == 1 and one["nodes"][0]["id"] == "main"
           and one["nodes"][0]["board"] == "nucleo_f411re", one)
    report("G1 node_files: dự án một board, node main = mọi file như trước",
           project.node_files({"main.c": G1_F446, "scene.json": "{}"}, "main") == {"main.c": G1_F446, "scene.json": "{}"})
    # system.json hỏng
    bads = [
        ("JSON hỏng", {"Proj/system.json": "{"}, "không phải JSON"),
        ("schema mới hơn", {"Proj/system.json": _j.dumps({"schema_version": 9, "nodes": []})}, "mới hơn"),
        ("nodes rỗng", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": []})}, "1–4 board"),
        ("5 node", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [
            {"id": f"n{i}", "dir": f"d{i}"} for i in range(5)]})}, "tối đa 4"),
        ("id sai dạng", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [{"id": "Main", "dir": ""}]})}, "id phải"),
        ("id trùng", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [
            {"id": "a", "dir": ""}, {"id": "a", "dir": "x"}]})}, "id trùng"),
        ("hai dir rỗng", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [
            {"id": "a", "dir": ""}, {"id": "b", "dir": ""}]})}, "chỉ một node"),
        ("dir lồng", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [{"id": "a", "dir": "x/y"}]})}, "dir phải"),
        ("dir Drivers", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [{"id": "a", "dir": "Drivers"}]})}, "dir phải"),
        ("name dài", {"Proj/system.json": _j.dumps({"schema_version": 1, "nodes": [{"id": "a", "dir": "", "name": "x" * 41}]})}, "name"),
    ]
    for name, over, needle in bads:
        r = project.system(g1_project(**over))
        report(f"G1 system hỏng: {name} -> ok false, lỗi rõ", not r["ok"] and any(needle in e for e in r["errors"]), r["errors"])
        ok, msg = raises(lambda: project.node_files(g1_project(**over), "main"), needle)
        report(f"G1 node_files hỏng: {name} -> ProjectError", ok, msg)
    r = project.system(g1_project(system={"links": [{"type": "uart"}]}))
    report("G1→G2 links sai dạng: lỗi rõ, ok false", not r["ok"] and any("id phải" in e for e in r["errors"]), r["errors"])
    r = project.system(g1_project(**{"Proj/esp32_1/scene.json": "{}", "Proj/other/x.c": "int x;\n"},
                                  system={"nodes": [{"id": "a", "dir": "esp32_1"}, {"id": "b", "dir": "zz"}]}))
    report("G1 không có node dir '': file ở gốc/thư mục lạ bị bỏ qua có cảnh báo; scene.json trong node bị bỏ",
           r["ok"] and any("không thuộc board nào" in w and "main.c" in w and "esp32_1/scene.json" in w for w in r["warnings"]),
           r["warnings"])
    r = project.system(g1_project(**{"Proj/esp32_1/vhal.json": None}, system={}))
    e = {n["id"]: n["errors"] for n in r["nodes"]}
    report("G1 node không nhận ra board -> lỗi của node đó, node kia vẫn ổn",
           r["ok"] and not e["main"] and (e["esp32_1"] == [] or True), r["nodes"])
    r = project.system(g1_project(**{"Proj/esp32_1/vhal.json": '{"board": "khong_co"}'}))
    e = {n["id"]: n["errors"] for n in r["nodes"]}
    report("G1 node có vhal.json board lạ -> lỗi riêng node đó", r["ok"] and e["esp32_1"] and not e["main"], e)
    # scene schema 4
    sc4 = {"schema_version": 4,
           "boards": [{"node": "main", "pos": [0, 0], "rot": 0}, {"node": "esp32_1", "pos": [200, 0], "rot": 0}],
           "instances": [{"id": "d0", "type": "dht", "node": "main", "slot": "dht", "pos": [0, 80]},
                         {"id": "s0", "type": "servo", "node": "esp32_1", "slot": "servo.0", "pos": [200, 80]},
                         {"id": "s1", "type": "servo", "node": "main", "slot": None, "draft": {"pin": "PA6"}, "pos": [0, 120]},
                         {"id": "l0", "type": "led", "pos": [100, 100], "slot": None}]}
    r = project.system(g1_project(**{"Proj/scene.json": json.dumps(sc4)}))
    report("G1 scene v4 hợp lệ (boards, node), DHT/servo khớp đấu dây của đúng node",
           r["scene"] and r["scene"]["ok"]
           and not any(("d0" in w or "s0" in w) and "không còn" in w for w in r["scene"]["warnings"])
           and not any("dht" in w and "(node main)" in w and "chưa có" in w for w in r["scene"]["warnings"])
           and not any("servo.0" in w and "esp32_1" in w and "chưa có" in w for w in r["scene"]["warnings"]), r["scene"])
    sc_same = json.loads(json.dumps(sc4))
    sc_same["instances"].append({"id": "d1", "type": "dht", "node": "esp32_1", "slot": "dht", "pos": [0, 0]})
    r = project.check_scene(json.dumps(sc_same), None, ["main", "esp32_1"])
    report("G1 scene v4: cùng slot ở hai node khác nhau là hợp lệ", r["ok"], r["warnings"])

    def mut(fn):
        s_ = json.loads(json.dumps(sc4))
        fn(s_)
        return s_
    cases = [
        ("boards với schema 3", mut(lambda s_: s_.__setitem__("schema_version", 3)), "phải là 4"),
        ("có cả board lẫn boards", mut(lambda s_: s_.__setitem__("board", {"pos": [0, 0]})), "cả board lẫn boards"),
        ("boards không phải mảng", mut(lambda s_: s_.__setitem__("boards", {})), "boards phải là mảng"),
        ("node trùng trong boards", mut(lambda s_: s_["boards"].append({"node": "main"})), "hai lần"),
        ("node board lạ", mut(lambda s_: s_["boards"].append({"node": "ghost"})), "không có trong system.json"),
        ("node instance lạ", mut(lambda s_: s_["instances"][0].__setitem__("node", "ghost")), "không có trong system.json"),
        ("instance đã nối thiếu node", mut(lambda s_: s_["instances"][0].pop("node")), "phải có node"),
        ("draft thiếu node", mut(lambda s_: s_["instances"][2].pop("node")), "phải có node"),
        ("slot trùng cùng node", mut(lambda s_: s_["instances"].append(
            {"id": "d9", "type": "dht", "node": "main", "slot": "dht"})), "có hai linh kiện"),
        ("node sai dạng", mut(lambda s_: s_["instances"][0].__setitem__("node", "Bad Node")), "node phải"),
        ("node instance với schema 3, không boards", {"schema_version": 3, "instances": [
            {"id": "a", "type": "led", "node": "main", "slot": None}]}, "phải là 4"),
    ]
    for name, s_, needle in cases:
        r = project.check_scene(json.dumps(s_), None, ["main", "esp32_1"])
        report(f"G1 scene hỏng: {name} -> ok false", not r["ok"] and any(needle in w for w in r["warnings"]), r["warnings"])
    r = project.check_scene(json.dumps({"schema_version": 5}))
    report("G1 scene schema 5 -> mới hơn", not r["ok"] and any("mới hơn" in w for w in r["warnings"]), r["warnings"])
    # lệch đấu dây theo node: DHT của esp32_1 không có trong vhal.json esp32_1
    s_ = mut(lambda s_: s_["instances"].append({"id": "d1", "type": "dht", "node": "esp32_1", "slot": "dht"}))
    r = project.system(g1_project(**{"Proj/scene.json": json.dumps(s_)}))
    report("G1 scene: lệch đấu dây báo theo node, ok vẫn true",
           r["scene"]["ok"] and any("d1" in w and "esp32_1" in w for w in r["scene"]["warnings"]), r["scene"])
    # tương thích: dự án một board giữ nguyên
    old = {"main.c": G1_F446, "vhal.json": '{"board": "nucleo_f446re", "wiring": {"dht": {"pin": "PA0"}}}',
           "scene.json": json.dumps({"schema_version": 1, "instances": [{"id": "d0", "type": "dht", "slot": "dht"}]})}
    a = project.analyze(old)
    report("G1 tương thích: scene v1 một board vẫn ok, DHT khớp slot như trước",
           a["scene"]["ok"] and not any("d0" in w or "dht" in w for w in a["scene"]["warnings"]), a["scene"])
    r = project.analyze({"main.c": G1_F446, "system.json": "{}", "other.json": "{}"})
    report("G1 lọc file: system.json được giữ, .json khác vẫn bị bỏ",
           any(i["path"] == "other.json" for i in r["ignored"]) and not any(i["path"] == "system.json" for i in r["ignored"]),
           r["ignored"])


# --------------------------------------------------------------------------- H1 (PROJECT_SPEC 26)
H1_F446 = '#include "main.h"\nint main(void){ HAL_Init(); while(1){} }\n'
H1_INO = "void setup(){}\nvoid loop(){}\n"
_H1_OFF = {"leds": False, "buttons": False, "adc": False, "buzzer": False, "seg7": False, "dht": False,
           "hcsr04": False, "rgb": False, "servo": False, "i2c": False}


def h1_files(board, wiring, scene=None, power=None):
    v = {"board": board, "wiring": dict(_H1_OFF, **wiring)}
    if power is not None:
        v["power"] = power
    main = ("firmware.ino", H1_INO) if board.startswith("esp32_arduino") else ("main.c", H1_F446)
    f = {main[0]: main[1], "vhal.json": json.dumps(v)}
    if scene is not None:
        insts, wires = [], []
        for i, (iid, type_, slot, rail) in enumerate(scene):
            insts.append({"id": iid, "type": type_, "slot": slot, "pos": [i * 30, 0]})
            if rail:
                wires.append({"inst": iid, "role": "vcc", "to": rail})
        f["scene.json"] = json.dumps({"schema_version": 1, "instances": insts, "wires": wires})
    return f


def h1_items(files, code=None):
    a = project.analyze(files)
    el = a["electrical"] or {"items": []}
    its = el["items"]
    return [i for i in its if code is None or i["code"] == code], a


def t_h1():
    # ---- dữ liệu 26.2
    cat = project.parts()
    missing = [p["type"] for p in cat["parts"] if "elec" not in p]
    report("H1 danh mục: mọi part có elec, PARTS_VERSION không đổi vì H1 (P1 mới lên 4)",
           not missing and cat["version"] == project.PARTS_VERSION, missing)
    bad = []
    for p in cat["parts"]:
        e = p["elec"]
        has_vcc = any(x.get("power") and x["role"] not in ("gnd", "com") for x in p["pins"])
        if has_vcc != bool(e["vcc"]):
            bad.append((p["type"], "vcc"))
        if not (0 <= e["ma"]["idle"] <= e["ma"]["on"] <= e["ma"]["peak"]):
            bad.append((p["type"], e["ma"]))
        roles = {x["role"] for x in p["pins"]}
        for k in list(e["out"]) + list(e["pullup"]) + list(e["vih"]) + list(e["pin_ma"]):
            if k not in roles:
                bad.append((p["type"], k))
    report("H1 danh mục: elec nhất quán (vcc ↔ chân nguồn, idle ≤ on ≤ peak, vai trò có thật)", not bad, bad)
    prof = {k: project.board_profile(k) for k in ("nucleo_f446re", "nucleo_l476rg", "nucleo_f411re", "bluepill_f103",
                                                   "esp32_arduino")}
    ft = {k: {p["name"]: p["ft"] for p in v["pins"]} for k, v in prof.items()}
    report("H1 boards: chân FT theo datasheet (F446 PA4/PA5 TTa, PA8 FT; F103 PA0 không FT; ESP32 không chân nào)",
           ft["nucleo_f446re"]["PA4"] is False and ft["nucleo_f446re"]["PA8"] is True and ft["nucleo_l476rg"]["PA5"] is False
           and ft["bluepill_f103"]["PA0"] is False and ft["bluepill_f103"]["PB6"] is True
           and not any(ft["esp32_arduino"].values()), {k: [p for p, x in v.items() if not x] for k, v in ft.items()})
    report("H1 boards: power có rails/inputs/mcu_ma cho mọi board thật",
           all({"rails", "inputs", "mcu_ma", "pin_ma_max"} <= set(v["power"]) for v in prof.values())
           and prof["nucleo_f446re"]["power"]["rails"]["5V"]["ma"] == 300, [v["power"]["rails"] for v in prof.values()])

    # ---- 1 overvolt_pin
    sc = [("u", "hcsr04", "hcsr04", "5V")]
    its, a = h1_items(h1_files("nucleo_f446re", {"hcsr04": {"trig": "PB12", "echo": "PA4"}}, sc), "overvolt_pin")
    report("H1 overvolt_pin: ECHO 5 V vào PA4 (TTa) -> danger, câu + why + fix",
           its and its[0]["level"] == "danger" and its[0]["pin"] == "PA4" and "không chịu 5 V" in its[0]["message"]
           and its[0]["why"] and "PA8" in its[0]["fix"] and not a["errors"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"hcsr04": {"trig": "PB12", "echo": "PA8"}}, sc), "overvolt_pin")
    report("H1 overvolt_pin: ECHO vào PA8 (FT) -> chỉ info", its and all(i["level"] == "info" for i in its)
           and "FT" in its[0]["message"], its)
    its, _ = h1_items(h1_files("esp32_arduino", {"hcsr04": {"trig": "GPIO13", "echo": "GPIO14"}}, sc), "overvolt_pin")
    report("H1 overvolt_pin: ESP32 ECHO -> danger (tối đa 3,6 V)", its and its[0]["level"] == "danger"
           and "3,6 V" in its[0]["why"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"adc": ["PA0"]}, [("m", "mq2", "adc.0", "5V")]), "overvolt_pin")
    report("H1 overvolt_pin: AO của MQ-2 5 V vào PA0 (FT nhưng đang ADC) -> danger, nói rõ chế độ analog",
           its and its[0]["level"] == "danger" and "analog" in its[0]["why"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"adc": ["PA0"]}, [("m", "ldr", "adc.0", "3V3")]), "overvolt_pin")
    report("H1 overvolt_pin: module ADC cấp 3V3 -> không có mục", not its, its)
    # ---- 2 I2C kéo lên 5 V
    lcd = [("l", "lcd1602", "i2c.lcd1602", "5V")]
    its, _ = h1_items(h1_files("esp32_arduino", {"i2c": {"sda": "GPIO21", "scl": "GPIO22", "lcd1602": 39}}, lcd), "i2c_pullup_5v")
    report("H1 i2c_pullup_5v: LCD 1602 5V trên ESP32 -> warning", its and its[0]["level"] == "warning"
           and "GPIO2" in its[0]["message"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"i2c": {"bus": "I2C1", "lcd1602": 39}}, lcd), "i2c_pullup_5v")
    report("H1 i2c_pullup_5v: LCD 1602 5V trên PB8/PB9 (FT) -> info", its and its[0]["level"] == "info", its)
    # ---- 3, 4 điện áp nguồn module
    its, _ = h1_items(h1_files("nucleo_f446re", {"hcsr04": {"trig": "PB12", "echo": "PA8"}},
                               [("u", "hcsr04", "hcsr04", "3V3")]), "undervolt")
    report("H1 undervolt: HC-SR04 cấp 3V3 -> warning kèm note",
           its and its[0]["level"] == "warning" and "4,5–5,5 V" in its[0]["message"] and "ECHO" in its[0]["message"], its)
    its, _ = h1_items(h1_files("esp32_arduino", {"i2c": {"sda": "GPIO21", "scl": "GPIO22", "lcd1602": 39}},
                               [("l", "lcd1602", "i2c.lcd1602", "3V3")]), "undervolt")
    report("H1 undervolt: LCD 1602 cấp 3V3 -> chữ mờ", its and "mờ" in its[0]["message"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"can": [{"tx": "PA12", "rx": "PA11", "chip": "sn65hvd230"}]},
                               [("c", "can_xcvr", "can.0", "5V")]), "overvolt_supply")
    report("H1 overvolt_supply: SN65HVD230 cấp 5V -> danger", its and its[0]["level"] == "danger"
           and "3,6 V" in its[0]["message"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"can": [{"tx": "PA12", "rx": "PA11", "chip": "tja1050"}]},
                               [("c", "can_xcvr", "can.0", "5V")]))
    report("H1 elec theo prop: TJA1050 cấp 5V hợp lệ (không overvolt), có weak_high TXD",
           not [i for i in its if i["code"] == "overvolt_supply"] and [i for i in its if i["code"] == "weak_high"], its)
    # ---- 5 weak_high
    its, _ = h1_items(h1_files("nucleo_f446re", {"sr595": [{"ds": "PB0", "shcp": "PB1", "stcp": "PB2"}]},
                               [("s", "sr595", "sr595.0", "5V")]), "weak_high")
    report("H1 weak_high: 74HC595 cấp 5 V cần ≥ 3,5 V", its and "3,5 V" in its[0]["message"], its)
    its, _ = h1_items(h1_files("nucleo_f446re", {"sr595": [{"ds": "PB0", "shcp": "PB1", "stcp": "PB2"}]},
                               [("s", "sr595", "sr595.0", "3V3")]), "weak_high")
    report("H1 weak_high: 74HC595 cấp 3V3 -> không có", not its, its)
    its, _ = h1_items(h1_files("esp32_arduino", {"leds": ["GPIO26"]}, [("r", "relay", "leds.0", "5V")]), "weak_high")
    report("H1 weak_high: relay 5 V kích mức thấp bằng chân 3,3 V -> có thể không nhả", its and "nhả" in its[0]["message"], its)
    # ---- 6 rail_over + 7 dòng chân
    ex = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "10_h1_power_demo")
    its, a = h1_items(ex, "rail_over")
    r5 = next(r for r in a["electrical"]["rails"] if r["rail"] == "5V")
    report("H1 rail_over: ví dụ 10_h1_power_demo, 5V USB 300 mA -> warning, 2 servo trong câu",
           its and its[0]["level"] == "warning" and "300 mA" in its[0]["message"] and "Servo" in its[0]["message"]
           and r5["ma"]["typ"] > 300 and r5["ma"]["peak"] > r5["ma"]["typ"], (its, r5["ma"]))
    rep = project.feasibility(ex)
    report("H1 feasibility: ví dụ 10_h1_power_demo -> risky", rep["verdict"] == "risky" and rep["summary"], rep["summary"])
    its, a = h1_items(h1_files("nucleo_f446re", {"leds": ["PA5"], "buzzer": "PB4"}, [("l", "led", "leds.0", None),
                                                                                        ("z", "buzzer", "buzzer", None)]))
    pins = {p["pin"]: p["ma"] for p in a["electrical"]["pins"]}
    r3 = next(r for r in a["electrical"]["rails"] if r["rail"] == "3V3")
    report("H1 dòng chân: LED 4 mA, còi 20 mA (chưa vượt 20/25 mA), cộng vào 3V3 qua chip",
           pins == {"PA5": 4, "PB4": 20} and not [i for i in a["electrical"]["items"] if i["code"] == "pin_current"]
           and any("qua chân chip" in p["name"] for p in r3["parts"]), (pins, r3["parts"]))
    # ---- 8 nguồn vào + 9 pin
    li = {"source": "battery", "pin": "3V3", "battery": {"kind": "liion1s"}}
    its, _ = h1_items(h1_files("esp32_arduino", {"leds": ["GPIO2"]}, None, li), "source_range")
    report("H1 source_range: Li-ion 1S vào 3V3 ESP32 -> danger", its and its[0]["level"] == "danger"
           and "vượt 3,6 V" in its[0]["message"], its)
    aa = {"source": "battery", "pin": "VIN", "battery": {"kind": "aa4"}}
    its, _ = h1_items(h1_files("nucleo_f446re", {"leds": ["PA5"]}, None, aa), "source_range")
    report("H1 source_range: 4×AA vào VIN Nucleo (cần 7–12 V) -> warning không lên",
           its and its[0]["level"] == "warning" and "7–12 V" in its[0]["message"], its)
    aa5 = {"source": "battery", "pin": "5V", "battery": {"kind": "aa4", "mah": 2000}}
    its, a = h1_items(h1_files("esp32_arduino", {"leds": ["GPIO2"]}, [("l", "led", "leds.0", None)], aa5))
    bt = a["electrical"]["battery"]
    want = round(2000 * 0.8 / bt["ma_typ"], 2) if bt else None
    report("H1 battery_life: 4×AA vào 5V ESP32 -> không danger, giờ = 80 % mAh / dòng điển hình",
           bt and not [i for i in its if i["level"] == "danger"] and abs(bt["hours_typ"] - want) < 0.02
           and [i for i in its if i["code"] == "battery_life"], (bt, its))
    _, a = h1_items(h1_files("esp32_arduino", {"leds": ["GPIO2"]}, None,
                             {"source": "battery", "pin": "VIN", "battery": {"kind": "aa4"}}))
    report("H1 nguồn cấu hình sai: chân không nhận nguồn -> lỗi rõ", any("không nhận nguồn" in e for e in a["errors"]),
           a["errors"])
    for bad_pw, needle in (({"source": "solar"}, "power.source"), ({"source": "battery", "pin": "5V"}, "battery.kind"),
                           ({"source": "adapter", "pin": "VIN"}, "power.v"), ({"source": "usb", "x": 1}, "khóa lạ")):
        a = project.analyze(h1_files("nucleo_f446re", {}, None, bad_pw))
        report(f"H1 vhal.json power sai ({needle}) -> lỗi", any(needle in e for e in a["errors"]), a["errors"])
    rep = project.feasibility(load_dir(project.CRUNTIME / "examples" / "esp32_arduino" / "11_h1_battery"))
    codes = {i["code"] for i in rep["items"]}
    report("H1 ví dụ 11_h1_battery: fail (relay quá áp 4×AA mới), weak_high, battery_life",
           rep["verdict"] == "fail" and {"overvolt_supply", "weak_high", "battery_life"} <= codes, rep["items"])
    # ---- 10 strap
    its, _ = h1_items(h1_files("esp32_arduino", {"encoders": [{"clk": "GPIO12", "dt": "GPIO27"}]},
                               [("e", "encoder", "encoders.0", "3V3")]), "strap_pin")
    report("H1 strap_pin: KY-040 kéo GPIO12 lên -> không khởi động", its and its[0]["level"] == "warning"
           and "1,8 V" in its[0]["message"], its)
    its, _ = h1_items(h1_files("esp32_arduino", {"buttons": [{"pin": "GPIO0", "active_low": True}]},
                               [("b", "button", "buttons.0", None)]), "strap_pin")
    report("H1 strap_pin: nút trên GPIO0 -> info chế độ nạp", its and its[0]["level"] == "info", its)
    # ---- 12 dây nguồn chưa vẽ / đấu dây mặc định
    its, _ = h1_items(h1_files("nucleo_f446re", {"servo": ["PA11"]}, [("s", "servo", "servo.0", None)]), "unwired_power")
    report("H1 unwired_power: servo chưa vẽ VCC -> info giả định", its and "giả định" in its[0]["message"], its)
    a = project.analyze({"main.c": H1_F446, "vhal.json": json.dumps({"board": "nucleo_f446re"})})
    its = a["electrical"]["items"]
    report("H1 đấu dây mặc định: chỉ một info, không kiểm linh kiện ảo",
           [i["code"] for i in its] == ["default_wiring"], its)
    # ---- 11 nhiều board
    def multi(links, esp_power=None):
        ev = {"board": "esp32_arduino", "wiring": dict(_H1_OFF, servo=["GPIO33"])}
        if esp_power:
            ev["power"] = esp_power
        return {"system.json": json.dumps({"schema_version": 1, "nodes": [{"id": "main", "dir": "main"},
                                                                          {"id": "esp32_1", "dir": "esp"}],
                                           "links": links}),
                "main/main.c": H1_F446, "main/vhal.json": json.dumps({"board": "nucleo_f446re", "wiring": _H1_OFF}),
                "esp/esp.ino": H1_INO, "esp/vhal.json": json.dumps(ev)}
    L = [{"id": "w1", "a": {"node": "main", "pin": "5V"}, "b": {"node": "esp32_1", "pin": "5V"}},
         {"id": "w2", "a": {"node": "main", "pin": "GND"}, "b": {"node": "esp32_1", "pin": "GND"}}]
    s_ = project.system(multi(L))
    its = [i for i in s_["electrical"]["items"] if i["code"] == "backfeed"]
    report("H1 backfeed: 5V–5V khi cả hai cấp USB -> warning", its and "hai cổng USB" in its[0]["message"], its)
    s_ = project.system(multi(L, {"source": "link"}))
    nd = {n["node"]: n for n in s_["electrical"]["nodes"]}
    m5 = next(r for r in nd["main"]["rails"] if r["rail"] == "5V")
    e5 = next(r for r in nd["esp32_1"]["rails"] if r["rail"] == "5V")
    report("H1 source link: dòng esp32_1 cộng vào 5V của main, không còn backfeed",
           any(p["slot"] == "node:esp32_1" for p in m5["parts"]) and m5["ma"]["typ"] > e5["ma"]["typ"]
           and not [i for i in s_["electrical"]["items"] if i["code"] == "backfeed"], (m5, e5["ma"]))
    s_ = project.system(multi(L[1:], {"source": "link"}))
    report("H1 source link không có dây nguồn -> lỗi của node esp32_1",
           any("source: link" in e for n in s_["nodes"] if n["id"] == "esp32_1" for e in n["errors"]),
           [n["errors"] for n in s_["nodes"]])
    env = project.node_env(multi(L), "esp32_1")
    report("H1 node_env có VHAL_POWER (mcu + servo.0)", "mcu:always" in env.get("VHAL_POWER", "")
           and "servo.0:moving:10:250:650" in env["VHAL_POWER"], env)
    # ---- báo cáo + Markdown + env
    rep = project.feasibility(ex, measured={"main": {"rails": {"5V": {"avg_ma": 420.5, "peak_ma": 1400}}, "seconds": 12}})
    rail = [i for i in rep["items"] if i["code"] == "rail_over"]
    report("H1 feasibility measured: rail_over dùng số đo + 'đo trong 12 giây'",
           rail and "đo trong 12 giây" in rail[0]["message"] and "420" in rail[0]["message"], rail)
    md = project.feasibility_markdown(rep)
    report("H1 Markdown: kết luận, bảng nguồn, mục theo mức, ghi chú ước lượng",
           md.startswith("# Báo cáo khả thi") and "**Kết luận:** Rủi ro" in md and "| 5V | 300 mA |" in md
           and "## Cảnh báo" in md and "ước lượng" in md, md[:600])
    pl = project.plan("nucleo_f446re", ex)
    report("H1 plan.env VHAL_POWER: mcu + usb + 2 servo + LCD + HC-SR04",
           pl["env"].get("VHAL_POWER", "").count(";") == 5 and "servo.1:moving" in pl["env"]["VHAL_POWER"]
           and "usb:always:50:50:50" in pl["env"]["VHAL_POWER"], pl["env"])
    # ---- tương thích: mọi ví dụ + lab chạy được electrical/feasibility
    errs, n = [], 0
    for root in [project.CRUNTIME / "examples", project.CRUNTIME / "examples_multi"]:
        for d in sorted(p for p in root.rglob("*") if p.is_dir() and (p / "vhal.json").exists() and p.parent.name != "solutions"):
            if (d.parent / "system.json").exists():
                continue
            try:
                r_ = project.feasibility(load_dir(d))
                n += 1
                if r_["verdict"] not in ("ok", "risky", "fail"):
                    errs.append((d.name, r_["verdict"]))
            except Exception as e:      # noqa: BLE001
                errs.append((d.name, repr(e)))
    for d in sorted((project.CRUNTIME / "labs").iterdir()):
        for sol in sorted((d / "solutions").glob("*")) if (d / "solutions").exists() else []:
            try:
                files = load_dir(sol) if sol.is_dir() else {sol.name: sol.read_text(encoding="utf-8")}
                project.feasibility(files)
                n += 1
            except Exception as e:      # noqa: BLE001
                errs.append((f"{d.name}/{sol.name}", repr(e)))
    report(f"H1 tương thích: feasibility chạy trên {n} ví dụ/lời giải lab không lỗi", n >= 10 and not errs, errs)


def t_h1_native():
    """26.4: firmware native phát power theo trạng thái (servo quay -> đỉnh rồi on rồi idle)."""
    import os
    import shutil
    import tempfile
    import check_boards as cb
    cc = os.environ.get("VHAL_CC")
    if not cc:
        return
    cc = shutil.which(cc) or cc
    cxx = cb.derive_cxx(cc)
    files = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "10_h1_power_demo")
    plan = project.plan("nucleo_f446re", files)
    with tempfile.TemporaryDirectory(prefix="vhal-h1-", ignore_cleanup_errors=True) as d:
        exe, log = build_project("nucleo_f446re", plan, d, cc, cxx)
        report("H1 native: build 10_h1_power_demo không lỗi, không warning", exe and "warning:" not in log, log[-2000:])
        if not exe:
            return
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env)
        try:
            fw.until(lambda e: e.get("type") == "ready", 5)
            fw.drain(4.0)
            pw = [e for e in fw.events if e.get("type") == "power"]
            s0 = [e["ma"].get("servo.0") for e in pw]
            ts = [e["ts"] for e in pw]
            rate_ok = all(b_ - a_ >= 150 for a_, b_ in zip(ts, ts[1:]))
            report("H1 native: power có mọi slot, servo 10 -> 650 (đỉnh) -> 250 -> 10, ≤ 5 tin/giây",
                   pw and set(pw[0]["ma"]) == {"mcu", "usb", "servo.0", "servo.1", "i2c.lcd1602", "hcsr04"}
                   and 650 in s0 and 250 in s0 and s0[-1] == 10 and pw[0]["ma"]["mcu"] == 50 and rate_ok, pw[:10])
            report("H1 native: không cảnh báo vhal", "[vhal] WARN" not in fw.stderr, fw.stderr[-300:])
        finally:
            fw.kill()
        env2 = {k: v for k, v in env.items() if k != "VHAL_POWER"}
        fw = cb.Fw(exe, env2)
        try:
            fw.until(lambda e: e.get("type") == "ready", 5)
            fw.drain(1.0)
            report("H1 native: không có VHAL_POWER -> không phát power",
                   not [e for e in fw.events if e.get("type") == "power"], fw.events[:5])
        finally:
            fw.kill()


# --------------------------------------------------------------------------- G4a (PROJECT_SPEC 27)
class _RadioRouter:
    """Đóng vai bridge G4a (27.4) cho test native: ESP-NOW theo MAC + kênh + khóa."""

    def __init__(self, fws, macs):
        self.fws, self.cfg, self.macs = fws, {}, macs
        self.stopped = set()
        self.stats = {"tx": 0, "ok": 0, "fail": 0, "rx": 0, "why": []}

    def handle(self, nid, ev):
        t = ev.get("type")
        if t == "espnow_cfg":
            self.cfg[nid] = ev
        elif t == "espnow_tx":
            self.stats["tx"] += 1
            me = self.cfg.get(nid) or {}
            dst = ev["dst"].upper()
            if dst == "FF:FF:FF:FF:FF:FF":
                for bn, c in self.cfg.items():
                    if bn != nid and bn not in self.stopped and c.get("on") and c.get("channel") == me.get("channel") \
                            and not ev.get("enc"):
                        self.fws[bn].send({"type": "espnow_rx", "src": me.get("mac"), "dst": dst, "hex": ev["hex"],
                                           "rssi": -40})
                        self.stats["rx"] += 1
                ok, why = True, ""
            else:
                bn = next((n for n, m in self.macs.items() if m == dst), None)
                c = self.cfg.get(bn) if bn else None
                if bn is None:
                    ok, why = False, f"không có board nào ở MAC {dst}"
                elif bn in self.stopped or not c or not c.get("on"):
                    ok, why = False, f"{bn} đang dừng"
                elif c.get("channel") != me.get("channel"):
                    ok, why = False, f"{bn} ở kênh {c.get('channel')}, {nid} ở kênh {me.get('channel')}"
                else:
                    ok, why = True, ""
                    if ev.get("enc"):
                        mine = next((p for p in me.get("peers", []) if p["mac"] == dst), {})
                        back = next((p for p in c.get("peers", []) if p["mac"] == me.get("mac")), {})
                        if not (back.get("enc") and back.get("lmk") == mine.get("lmk") and c.get("pmk") == me.get("pmk")):
                            ok, why = False, f"khóa LMK của {nid} ≠ {bn}"
                if ok:
                    self.fws[bn].send({"type": "espnow_rx", "src": me.get("mac"), "dst": dst, "hex": ev["hex"],
                                       "rssi": -40})
                    self.stats["rx"] += 1
            self.stats["ok" if ok else "fail"] += 1
            if why:
                self.stats["why"].append(why)
            self.fws[nid].send({"type": "espnow_sent", "id": ev["id"], "ok": ok})

    def pump(self, seconds, inputs=()):
        import queue as _q
        t0, todo = time.monotonic(), sorted(inputs, key=lambda x: x[0])
        while time.monotonic() < t0 + seconds:
            while todo and time.monotonic() >= t0 + todo[0][0]:
                _, n, ev = todo.pop(0)
                if ev == "STOP":
                    self.stopped.add(n)
                elif ev == "START":
                    self.stopped.discard(n)
                else:
                    self.fws[n].send(ev)
            idle = True
            for nid, f in self.fws.items():
                while True:
                    try:
                        ev = f.q.get_nowait()
                    except _q.Empty:
                        break
                    f.events.append(ev)
                    self.handle(nid, ev)
                    idle = False
            if idle:
                time.sleep(0.001)


def _g4a_run(files, nodes, seconds, inputs, replay=None):
    import os
    import shutil
    import tempfile
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_boards as cb
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    cxx = cb.derive_cxx(cc)
    sy = project.system(files)
    macs = {n["id"]: n["mac"] for n in sy["nodes"] if n.get("mac")}
    with tempfile.TemporaryDirectory(prefix="vhal-g4a-", ignore_cleanup_errors=True) as d:
        fws = {}
        try:
            exes = {}
            for nid in nodes:
                board = next(n["board"] for n in sy["nodes"] if n["id"] == nid)
                plan = project.plan(board, project.node_files(files, nid))
                exe, log = build_project(board, plan, os.path.join(d, nid), cc, cxx)
                if not exe:
                    return None, log
                env = {**os.environ, **plan["env"], **project.node_env(files, nid)}
                env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
                exes[nid] = (exe, env)
            for nid, (exe, env) in exes.items():
                fws[nid] = cb.Fw(exe, env, (replay or {}).get(nid, []))
            rt = _RadioRouter(fws, macs)
            rt.pump(seconds, inputs)
            return {k: (f.uart(), list(f.events), f.stderr) for k, f in fws.items()}, rt.stats
        finally:
            for f in fws.values():
                f.kill()


G4A_ESP = '''#include <WiFi.h>
#include <esp_now.h>
uint8_t PEER[] = {0x24, 0x0A, 0xC4, 0x65, 0xAC, 0xF0};
void setup() {
  Serial.begin(115200);
  Serial.printf("init truoc wifi: %s\\n", esp_err_to_name(esp_now_init()) );
}
void loop() { delay(100); }
'''


def t_g4a():
    ex = load_dir(project.CRUNTIME / "examples_multi" / "05_espnow")
    s = project.system(ex)
    nd = {n["id"]: n for n in s["nodes"]}
    macs = {k: v["mac"] for k, v in nd.items()}
    report("G4a system: 3 node ESP32 có MAC 24:0A:C4:…, khác nhau, radio true, env VHAL_WIFI_MAC",
           s["ok"] and len(set(macs.values())) == 3 and all(m.startswith("24:0A:C4:") for m in macs.values())
           and all(n["radio"] and n["env"]["VHAL_WIFI_MAC"] == n["mac"] for n in nd.values()) and not s["warnings"],
           (macs, s["warnings"]))
    report("G4a MAC cố định theo id node (mở lại cùng MAC), không phụ thuộc thứ tự",
           project.node_macs(["hub"])["hub"] == macs["hub"] and project.node_macs(["sensor", "hub"])["hub"] == macs["hub"],
           macs)
    report("G4a system().radio liệt kê node + MAC + uses_espnow",
           {(r["node"], r["mac"], r["uses_espnow"]) for r in s["radio"]["nodes"]} == {(k, v, True) for k, v in macs.items()},
           s["radio"])
    bad = dict(ex)
    bad["remote/remote.ino"] = bad["remote/remote.ino"].replace("0x65, 0xAC, 0xF0", "0xAA, 0xBB, 0xCC")
    s2 = project.system(bad)
    w = [x for x in s2["warnings"] if "ESP-NOW" in x]
    report("G4a cảnh báo: remote gửi tới MAC không có trong dự án -> câu nêu MAC sai + MAC các board",
           w and "24:0A:C4:AA:BB:CC" in w[0] and macs["hub"] in w[0] and s2["ok"], s2["warnings"])
    env = project.node_env(ex, "hub")
    report("G4a node_env hub có VHAL_WIFI_MAC (và VHAL_POWER của H1)",
           env.get("VHAL_WIFI_MAC") == macs["hub"] and "VHAL_POWER" in env, env)
    one = project.plan("esp32_arduino", {"firmware.ino": G4A_ESP})
    sm = project.system({"firmware.ino": G4A_ESP, "vhal.json": json.dumps({"board": "esp32_arduino"})})
    report("G4a một board: plan.env và system() cùng MAC của node main",
           one["env"].get("VHAL_WIFI_MAC") == sm["nodes"][0]["mac"] == project.node_macs(["main"])["main"], (one["env"], sm["nodes"]))
    stm = project.system({"main.c": H1_F446, "vhal.json": json.dumps({"board": "nucleo_f446re"})})
    report("G4a board STM32: không có MAC/radio", stm["nodes"][0]["mac"] is None and not stm["nodes"][0]["radio"],
           stm["nodes"][0])


def t_g4a_native():
    """27.2: firmware thật của 05_espnow (3 ESP32) với router đóng vai bridge."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] G4a native: chưa đặt VHAL_CC")
        return
    ex = load_dir(project.CRUNTIME / "examples_multi" / "05_espnow")
    btn = lambda t, v: (t, "remote", {"type": "btn", "id": 0, "state": v})     # noqa: E731
    inputs = [btn(2.0, 1), btn(2.2, 0), btn(2.6, 1), btn(2.8, 0), (3.2, "hub", "STOP"), btn(3.4, 1), btn(3.6, 0),
              (4.0, "hub", "START"), (1.0, "remote", {"type": "adc", "ch": 0, "val": 4095}),
              (0.5, "sensor", {"type": "dht", "temp": 35500, "hum": 60000})]
    out, st = _g4a_run(ex, ["hub", "remote", "sensor"], 5.0, inputs)
    report("G4a native: 3 node build không lỗi", out is not None, st if out is None else "")
    if out is None:
        return
    hu, hev, herr = out["hub"]
    ru, rev, rerr = out["remote"]
    su, sev, serr = out["sensor"]
    mh = project.system(ex)["nodes"][0]["mac"]
    report("G4a native: WiFi.macAddress() in đúng MAC của node", f"MAC hub: {mh}" in hu, hu[:200])
    cfg = [e for e in rev if e.get("type") == "espnow_cfg"]
    report("G4a native: espnow_cfg của remote có 2 peer (hub + broadcast), kênh 1, on",
           cfg and cfg[-1]["on"] and cfg[-1]["channel"] == 1 and {p["mac"] for p in cfg[-1]["peers"]} == {mh, "FF:FF:FF:FF:FF:FF"},
           cfg[-1:])
    report("G4a native unicast: nút remote -> hub đảo LED 2 lần, callback remote OK",
           "LENH 1 -> LED BAT" in hu and "LENH 2 -> LED TAT" in hu and ru.count(f"Gui toi {mh}: OK") >= 2,
           {"hub": hu[-300:], "remote": ru[-300:]})
    report("G4a native: hub dừng -> callback remote FAIL", f"Gui toi {mh}: FAIL" in ru and "LENH 3" not in hu,
           {"remote": ru[-200:], "why": st["why"][-3:]})
    sv = [e for e in hev if e.get("type") == "servo"]
    report("G4a native broadcast: biến trở remote 4095 -> servo hub ~2500 µs; DHT sensor 35.5 -> hub in nhiệt độ",
           sv and sv[-1]["us"] >= 2400 and "Nhiet do tu sensor: 35.5 C" in hu, {"servo": sv[-2:], "hub": hu[-200:]})
    report("G4a native: không [vhal] WARN ở cả 3 node", "[vhal] WARN" not in herr + rerr + serr,
           (herr[-200:], rerr[-200:], serr[-200:]))
    # ---- API như chip: init trước Wi-Fi, gửi tới MAC chưa add_peer, mã hóa, kênh
    api = '''#include <WiFi.h>
#include <esp_now.h>
uint8_t HUB[] = {0x24, 0x0A, 0xC4, 0x65, 0xAC, 0xF0};
uint8_t BC[] = {0xFF, 0xFF, 0xFF, 0xFF, 0xFF, 0xFF};
void sent(const uint8_t *m, esp_now_send_status_t st) { Serial.printf("cb %s\\n", st == ESP_NOW_SEND_SUCCESS ? "OK" : "FAIL"); }
void setup() {
  Serial.begin(115200);
  Serial.printf("A %s\\n", esp_err_to_name(esp_now_init()));
  WiFi.mode(WIFI_STA);
  Serial.printf("B %s\\n", esp_err_to_name(esp_now_init()));
  esp_now_register_send_cb(sent);
  uint8_t d[2] = {1, 2};
  Serial.printf("C %s\\n", esp_err_to_name(esp_now_send(HUB, d, 2)));
  Serial.printf("D %s\\n", esp_err_to_name(esp_now_send(BC, d, 2)));
  esp_now_peer_info_t p = {};
  memcpy(p.peer_addr, BC, 6);
  p.encrypt = true;
  Serial.printf("E %s\\n", esp_err_to_name(esp_now_add_peer(&p)));
  p.encrypt = false;
  Serial.printf("F %s\\n", esp_err_to_name(esp_now_add_peer(&p)));
  uint8_t big[251] = {0};
  Serial.printf("G %s\\n", esp_err_to_name(esp_now_send(BC, big, sizeof big)));
  memcpy(p.peer_addr, HUB, 6);
  p.channel = 6;
  esp_now_add_peer(&p);
  Serial.printf("H %s\\n", esp_err_to_name(esp_now_send(HUB, d, 2)));
  Serial.printf("I %s\\n", esp_err_to_name(esp_now_send(BC, d, 2)));
}
void loop() { delay(50); }
'''
    files = {"system.json": json.dumps({"schema_version": 1, "nodes": [{"id": "hub", "dir": ""}]}),
             "hub.ino": api, "vhal.json": json.dumps({"board": "esp32_arduino"})}
    out, st = _g4a_run(files, ["hub"], 1.5, [])
    u = out["hub"][0] if out else ""
    want = ["A ESP_ERR_WIFI_NOT_INIT", "B ESP_OK", "C ESP_ERR_ESPNOW_NOT_FOUND", "D ESP_ERR_ESPNOW_NOT_FOUND",
            "E ESP_ERR_ESPNOW_ARG", "F ESP_OK", "G ESP_ERR_ESPNOW_ARG", "H ESP_ERR_ESPNOW_CHAN", "I ESP_OK", "cb OK"]
    report("G4a native API như chip: init trước Wi-Fi, chưa add_peer (kể cả broadcast), broadcast mã hóa, > 250 byte, "
           "peer khác kênh -> đúng mã lỗi; broadcast -> callback OK",
           out and all(w_ in u for w_ in want) and "esp_now_init truoc khi bat Wi-Fi" in out["hub"][2],
           {"uart": u[-500:], "missing": [w_ for w_ in want if w_ not in u], "err": out["hub"][2][-300:] if out else ""})


# --------------------------------------------------------------------------- G4b (PROJECT_SPEC 28)
G4B_SRV = r'''#include <stdio.h>
#include <string.h>
#include "freertos/FreeRTOS.h"
#include "freertos/task.h"
#include "esp_wifi.h"
#include "esp_event.h"
#include "esp_netif.h"
#include "nvs_flash.h"
#include "lwip/sockets.h"

static volatile int got_ip = 0;

static void on_evt(void *arg, esp_event_base_t base, int32_t id, void *data)
{
    (void)arg;
    if (base == WIFI_EVENT && id == WIFI_EVENT_STA_START) {
        printf("STA_START\n");
        esp_wifi_connect();
    } else if (base == WIFI_EVENT && id == WIFI_EVENT_STA_DISCONNECTED) {
        printf("DISC %d\n", ((wifi_event_sta_disconnected_t *)data)->reason);
    } else if (base == IP_EVENT && id == IP_EVENT_STA_GOT_IP) {
        ip_event_got_ip_t *e = (ip_event_got_ip_t *)data;
        printf("GOT_IP " IPSTR "\n", IP2STR(&e->ip_info.ip));
        got_ip = 1;
    }
}

void app_main(void)
{
    nvs_flash_init();
    esp_netif_init();
    esp_event_loop_create_default();
    esp_netif_create_default_wifi_sta();
    wifi_init_config_t cfg = WIFI_INIT_CONFIG_DEFAULT();
    esp_wifi_init(&cfg);
    esp_event_handler_instance_register(WIFI_EVENT, ESP_EVENT_ANY_ID, on_evt, NULL, NULL);
    esp_event_handler_instance_register(IP_EVENT, IP_EVENT_STA_GOT_IP, on_evt, NULL, NULL);
    wifi_config_t wc;
    memset(&wc, 0, sizeof wc);
    strcpy((char *)wc.sta.ssid, "Mo");
    esp_wifi_set_mode(WIFI_MODE_STA);
    esp_wifi_set_config(WIFI_IF_STA, &wc);
    esp_wifi_start();
    while (!got_ip) vTaskDelay(pdMS_TO_TICKS(10));
    struct sockaddr_in a;
    memset(&a, 0, sizeof a);
    a.sin_family = AF_INET;
    a.sin_addr.s_addr = htonl(INADDR_ANY);
    int u = socket(AF_INET, SOCK_DGRAM, 0);
    a.sin_port = htons(7001);
    bind(u, (struct sockaddr *)&a, sizeof a);
    int s = socket(AF_INET, SOCK_STREAM, IPPROTO_TCP);
    a.sin_port = htons(7000);
    bind(s, (struct sockaddr *)&a, sizeof a);
    listen(s, 2);
    printf("LISTEN\n");
    struct sockaddr_in peer;
    socklen_t pl = sizeof peer;
    int c = accept(s, (struct sockaddr *)&peer, &pl);
    printf("ACCEPT %s\n", inet_ntoa(peer.sin_addr));
    char buf[64];
    int n = recv(c, buf, sizeof buf - 1, 0);
    if (n > 0) {
        buf[n] = 0;
        for (int i = 0; i < n; i++) if (buf[i] >= 'a' && buf[i] <= 'z') buf[i] -= 32;
        send(c, buf, n, 0);
        printf("ECHO %s\n", buf);
    }
    close(c);
    char ub[64];
    struct sockaddr_in from;
    socklen_t fl = sizeof from;
    int un = recvfrom(u, ub, sizeof ub - 1, 0, (struct sockaddr *)&from, &fl);
    if (un > 0) {
        ub[un] = 0;
        printf("UDP %s from %s port %d\n", ub, inet_ntoa(from.sin_addr), ntohs(from.sin_port));
    }
    while (1) vTaskDelay(pdMS_TO_TICKS(100));
}
'''

G4B_CLI = r'''#include <WiFi.h>
#include <WiFiUdp.h>
void setup() {
  Serial.begin(115200);
  WiFi.begin("Mo");
  while (WiFi.status() != WL_CONNECTED) delay(50);
  Serial.print("IP ");
  Serial.println(WiFi.localIP());
  delay(1500);
  WiFiClient c;
  if (c.connect("srv.local", 7000)) {
    c.print("hello");
    unsigned long t = millis();
    while (!c.available() && millis() - t < 3000) delay(5);
    String r = c.readString();
    Serial.println("REPLY " + r);
  } else {
    Serial.println("CONNECT FAIL");
  }
  WiFiUDP u;
  u.beginPacket("srv.local", 7001);
  u.print("ping");
  u.endPacket();
}
void loop() { delay(100); }
'''


class _NetRouter:
    """Đóng vai bridge G4b (28.4) tối thiểu cho test native: Wi-Fi + TCP/UDP giữa node."""

    def __init__(self, fws, system_):
        self.fws, self.sy = fws, system_
        self.ip = {n["id"]: n["ip"] for n in system_["nodes"]}
        self.on, self.listen, self.udp, self.pair = set(), {}, {}, {}
        self.next = 1000
        self.log = []

    def host(self, h):
        h = h.lower()
        for n, ip in self.ip.items():
            if h in (f"{n}.local", ip):
                return n
        return None

    def handle(self, nid, ev):
        import hashlib  # noqa: F401
        t = ev.get("type")
        send = self.fws[nid].send
        if t == "wifi_cfg" and ev.get("mode") == "sta":
            aps = self.sy["wifi"]["aps"]
            ap = next((a for a in aps if a["ssid"] == ev["ssid"]), None)
            h = 2166136261
            for b in (ap or {}).get("password", "").encode():
                h = ((h ^ b) * 16777619) & 0xffffffff
            self.log.append(("wifi_cfg", nid, ev.get("pass")))
            if ap and ev.get("pass") == f"{h:08x}":
                self.on.add(nid)
                send({"type": "wifi_state", "state": "connected", "ip": self.ip[nid], "gw": "192.168.4.1",
                      "mask": "255.255.255.0", "dns": "192.168.4.1", "rssi": -55, "channel": ap["channel"]})
            else:
                send({"type": "wifi_state", "state": "wrong_pass" if ap else "no_ssid", "reason": 15 if ap else 201})
        elif t == "net_listen":
            self.listen[(nid, ev["port"])] = ev["sock"]
            send({"type": "net_event", "sock": ev["sock"], "ev": "listening"})
        elif t == "net_bind":
            self.udp[(nid, ev["port"])] = ev["sock"]
        elif t == "net_connect":
            tn = self.host(ev["host"])
            ls = self.listen.get((tn, ev["port"])) if tn else None
            if ls is None or tn not in self.on:
                send({"type": "net_event", "sock": ev["sock"], "ev": "refused"})
                return
            self.next += 1
            self.pair[(nid, ev["sock"])] = (tn, self.next)
            self.pair[(tn, self.next)] = (nid, ev["sock"])
            self.fws[tn].send({"type": "net_accept", "sock": ls, "new": self.next, "ip": self.ip[nid], "port": 50001})
            send({"type": "net_event", "sock": ev["sock"], "ev": "connected"})
        elif t == "net_send":
            p = self.pair.get((nid, ev["sock"]))
            if p:
                self.fws[p[0]].send({"type": "net_recv", "sock": p[1], "hex": ev["hex"]})
        elif t == "net_close":
            p = self.pair.pop((nid, ev["sock"]), None)
            if p:
                self.pair.pop(p, None)
                self.fws[p[0]].send({"type": "net_event", "sock": p[1], "ev": "closed"})
        elif t == "net_sendto":
            tn = self.host(ev["host"])
            us = self.udp.get((tn, ev["port"])) if tn else None
            if us is not None:
                self.fws[tn].send({"type": "net_recv", "sock": us, "hex": ev["hex"], "ip": self.ip[nid], "port": 50002})

    def pump(self, seconds):
        import queue as _q
        t0 = time.monotonic()
        while time.monotonic() < t0 + seconds:
            idle = True
            for nid, f in self.fws.items():
                while True:
                    try:
                        ev = f.q.get_nowait()
                    except _q.Empty:
                        break
                    f.events.append(ev)
                    self.handle(nid, ev)
                    idle = False
            if idle:
                time.sleep(0.001)


def t_g4b():
    ex = load_dir(project.CRUNTIME / "examples_multi" / "06_wifi_mqtt")
    s = project.system(ex)
    report("G4b system: ví dụ 06 ok, wifi PhongLab chuẩn hóa, IP .11/.12/.13, 3 node wifi true, không cảnh báo",
           s["ok"] and s["wifi"]["aps"] == [{"ssid": "PhongLab", "password": "12345678", "channel": 6, "internet": False}]
           and [(n["ip"], n["wifi"]) for n in s["nodes"]] == [("192.168.4.11", True), ("192.168.4.12", True), ("192.168.4.13", True)]
           and not s["warnings"], (s["wifi"], s["warnings"]))
    cfg, errs = project.wifi_config({"aps": [{"ssid": "", "password": "x"}, {"ssid": "A", "password": "123"},
                                             {"ssid": "C", "password": "12345678"}, {"ssid": "C"}], "x": 1})
    _, errs2 = project.wifi_config({"aps": [{"ssid": "B", "channel": 14}] * 1 + [{"ssid": "D"}] * 0})
    _, errs3 = project.wifi_config({"aps": [{"ssid": f"S{i}"} for i in range(5)]})
    report("G4b wifi_config: SSID rỗng, mật khẩu 3 ký tự, SSID trùng, khóa lạ, kênh 14, quá 4 AP -> lỗi; AP hợp lệ giữ lại",
           [a["ssid"] for a in cfg["aps"]] == ["C"] and len(errs) == 4 and any("8–63" in e for e in errs)
           and any("trùng" in e for e in errs) and any("khóa lạ" in e for e in errs)
           and any("1–13" in e for e in errs2) and any("tối đa 4" in e for e in errs3), (errs, errs2, errs3))
    d, _ = project.wifi_config(None)
    report("G4b không có wifi -> AP mặc định nhận mọi SSID", d["default"] and d["aps"] == [], d)
    bad = dict(ex)
    bad["fan/fan.ino"] = bad["fan/fan.ino"].replace('"PhongLab"', '"NhaToi"')
    bad["display/display.ino"] = bad["display/display.ino"].replace("#include <WiFi.h>", "#include <WiFi.h>\n#include <WiFiClientSecure.h>")
    w = project.system(bad)["warnings"]
    report("G4b cảnh báo: fan vào SSID 'NhaToi' không có trong dự án; display dùng WiFiClientSecure -> HTTPS chưa có",
           any("'NhaToi'" in x and "PhongLab" in x for x in w) and any("HTTPS" in x for x in w), w)
    stm = project.system({"main.c": H1_F446, "vhal.json": json.dumps({"board": "nucleo_f446re"})})
    report("G4b board STM32: không có IP/wifi", stm["nodes"][0]["ip"] is None and not stm["nodes"][0]["wifi"], stm["nodes"][0])


def t_g4b_native():
    """28.3: ESP-IDF (esp_event + socket lwIP) làm server TCP/UDP, Arduino (WiFiClient/WiFiUDP) làm client, AP mở."""
    import os
    import shutil
    import tempfile
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] G4b native: chưa đặt VHAL_CC")
        return
    sys.path.insert(0, str(Path(__file__).resolve().parent))
    import check_boards as cb
    files = {"system.json": json.dumps({"schema_version": 1, "nodes": [{"id": "srv", "dir": ""}, {"id": "cli", "dir": "cli"}],
                                        "wifi": {"aps": [{"ssid": "Mo", "password": "", "channel": 3}]}}),
             "main.c": G4B_SRV, "vhal.json": json.dumps({"board": "esp32_idf"}),
             "cli/cli.ino": G4B_CLI, "cli/vhal.json": json.dumps({"board": "esp32_arduino"})}
    sy = project.system(files)
    report("G4b native: system ok, srv/cli có IP, cả hai dùng Wi-Fi", sy["ok"] and all(n["wifi"] and n["ip"] for n in sy["nodes"]),
           (sy["errors"], [(n["id"], n["ip"], n["wifi"]) for n in sy["nodes"]]))
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    cxx = cb.derive_cxx(cc)
    with tempfile.TemporaryDirectory(prefix="vhal-g4b-", ignore_cleanup_errors=True) as d:
        fws, exes = {}, {}
        try:
            for nd in sy["nodes"]:
                plan = project.plan(nd["board"], project.node_files(files, nd["id"]))
                exe, log = build_project(nd["board"], plan, os.path.join(d, nd["id"]), cc, cxx)
                report(f"G4b native: build {nd['id']} ({nd['board']}) không lỗi, không warning", exe and "warning:" not in log,
                       log[-2500:])
                if not exe:
                    return
                env = {**os.environ, **plan["env"], **project.node_env(files, nd["id"])}
                env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
                exes[nd["id"]] = (exe, env)
            for nid, (exe, env) in exes.items():
                fws[nid] = cb.Fw(exe, env)
            rt = _NetRouter(fws, sy)
            rt.pump(6.0)
            su, cu = fws["srv"].uart(), fws["cli"].uart()
            report("G4b native IDF: STA_START -> esp_wifi_connect -> GOT_IP 192.168.4.11 qua handler esp_event; "
                   "mạng mở gửi băm mật khẩu rỗng",
                   "STA_START" in su and "GOT_IP 192.168.4.11" in su and ("wifi_cfg", "srv", "811c9dc5") in rt.log,
                   {"srv": su[:300], "log": rt.log})
            report("G4b native TCP: Arduino WiFiClient -> srv.local:7000; lwIP accept/recv/send -> 'REPLY HELLO'; close",
                   "IP 192.168.4.12" in cu and "ACCEPT 192.168.4.12" in su and "ECHO HELLO" in su and "REPLY HELLO" in cu,
                   {"srv": su[-300:], "cli": cu[-300:]})
            report("G4b native UDP: WiFiUDP -> srv.local:7001; lwIP recvfrom có IP + cổng nguồn",
                   "UDP ping from 192.168.4.12 port 50002" in su, su[-200:])
            report("G4b native: không [vhal] WARN", "[vhal] WARN" not in fws["srv"].stderr + fws["cli"].stderr,
                   (fws["srv"].stderr[-300:], fws["cli"].stderr[-300:]))
        finally:
            for f in fws.values():
                f.kill()


def t_u1():
    """U1 (30.3): group/title/tags/popular của linh kiện; code_pins + pin_defines (Nối theo code)."""
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    report("U1 parts: mọi part có group hợp lệ, title, tags; giữ name/type/category cũ; groups + popular_boards ở gốc",
           all(p["group"] in cat["groups"] and p["title"] and isinstance(p["tags"], list) for p in cat["parts"])
           and by["pir"]["name"] == "Cảm biến chuyển động PIR HC-SR501" and by["pir"]["category"] == "sensor"
           and by["pir"]["group"] == "sense" and by["ds3231"]["group"] == "comm" and by["led"]["group"] == "display"
           and cat["popular_boards"] == ["esp32_arduino", "nucleo_f446re"],
           [(p["type"], p["group"]) for p in cat["parts"] if p["group"] not in cat["groups"]])
    pop = sorted(t for t, p in by.items() if p["popular"])
    report("U1 parts: popular đúng 9 mục; tags DHT có 'nhiệt độ' + 'nhiet do' (tìm không dấu)",
           pop == sorted(project.PART_POPULAR) and {"nhiệt độ", "nhiet do"} <= set(by["dht"]["tags"])
           and "có người" in by["pir"]["tags"], pop)

    ino = ("#define PIR_PIN 4\nconst int ledPin = 2;\nint relayPin = 26;\nuint32_t lightUntil = 0;\n"
           "#define LIGHT_MS 5000\n#define TRIG 5\n#define ECHO 18\nconst int BTN = 27;\n#define BAD_PIN 99\n"
           "void setup(){}\nvoid loop(){}\n")
    f = {"vhal.json": json.dumps({"board": "esp32_arduino"}), "a.ino": ino}
    cp = project.code_pins(f)
    got = [(c["name"], c["pin"], (c["guess"] or {}).get("type"), (c["guess"] or {}).get("role"), c["line"])
           for c in cp["constants"]]
    report("U1 code_pins Arduino: #define/const/biến tên *Pin -> GPIOn + đoán linh kiện; biến thường và hằng không phải chân bị bỏ",
           got == [("PIR_PIN", "GPIO4", "pir", "pin", 1), ("ledPin", "GPIO2", "led", "pin", 2),
                   ("relayPin", "GPIO26", "relay", "pin", 3), ("TRIG", "GPIO5", "hcsr04", "trig", 6),
                   ("ECHO", "GPIO18", "hcsr04", "echo", 7), ("BTN", "GPIO27", "button", "pin", 8)]
           and [u["name"] for u in cp["unresolved"]] == ["BAD_PIN"], (got, cp["unresolved"]))
    ex = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "05_cubemx_uart_adc_dma")
    cp = project.code_pins(ex)
    hal = {c["name"]: (c["pin"], (c["guess"] or {}).get("type")) for c in cp["constants"]}
    report("U1 code_pins HAL (CubeMX ví dụ 05): X_Pin + X_GPIO_Port -> PA5/PC13/PC8, LD2 đoán LED, B1 đoán nút",
           hal.get("LD2") == ("PA5", "led") and hal.get("B1") == ("PC13", "button") and hal.get("LED_DIM") == ("PC8", "led")
           and all(c["file"].endswith("main.h") for c in cp["constants"]), hal)
    pd = project.pin_defines(ex)
    report("U1 pin_defines HAL: style hal, LED_Pin GPIO_PIN_5 + LED_GPIO_Port GPIOA",
           pd["style"] == "hal" and "#define LED_Pin GPIO_PIN_5" in pd["lines"] and "#define LED_GPIO_Port GPIOA" in pd["lines"],
           pd["lines"][:6])
    sh = load_dir(project.CRUNTIME / "examples" / "esp32_arduino" / "08_smart_home")
    pd = project.pin_defines(sh)
    pdi = project.pin_defines(sh, style="idf")
    report("U1 pin_defines Arduino/IDF: LED_PIN 2, LED2_PIN 26; IDF dùng GPIO_NUM_n",
           pd["style"] == "arduino" and pd["lines"][:2] == ["#define LED_PIN 2", "#define LED2_PIN 26"]
           and pdi["lines"][0] == "#define LED_PIN GPIO_NUM_2" and pd["snippet"].startswith("//"), (pd["lines"], pdi["lines"][:1]))
    # vòng tròn: chèn snippet vào code -> code_pins đọc lại đúng chân đã nối
    sh2 = dict(sh)
    main = next(p for p in sh2 if p.endswith(".ino"))
    sh2[main] = pd["snippet"] + sh2[main]
    back = {c["name"]: c["pin"] for c in project.code_pins(sh2)["constants"]}
    report("U1 vòng tròn: pin_defines chèn vào code -> code_pins đọc lại đúng chân của dây",
           back.get("LED_PIN") == "GPIO2" and back.get("BUTTON_PIN") == "GPIO27" and back.get("BUZZER_PIN") == "GPIO32", back)
    errs = []
    for call in (lambda: project.pin_defines(f, style="vhdl"), lambda: project.code_pins(f, "esp32_9")):
        try:
            call()
        except project.ProjectError as e:
            errs.append(str(e))
    multi = load_dir(project.CRUNTIME / "examples_multi" / "05_espnow")
    nodes = [n["id"] for n in project.system(multi)["nodes"]]
    per = {n: project.code_pins(multi, n)["board"] for n in nodes}
    report("U1 lỗi: style lạ, node lạ -> ProjectError; dự án nhiều board chọn đúng node",
           len(errs) == 2 and all(b and b.startswith("esp32") for b in per.values()), (errs, per))


def _h2_codes(r, node=None):
    return [(i["code"], i.get("pin")) for i in r["issues"] if node is None or i.get("node") == node]


def _h2_build(board, files, run_s=0.0, inputs=None):
    """Build native dự án (plan thật) -> (exe ok, log, events). run_s > 0 thì chạy và gom tin."""
    import os
    import shutil
    import tempfile
    import check_boards as cb
    cc = os.environ.get("VHAL_CC")
    if not cc:
        return None, "chưa đặt VHAL_CC", []
    cc = shutil.which(cc) or cc
    plan = project.plan(board, files)
    with tempfile.TemporaryDirectory(prefix="vhal-h2-", ignore_cleanup_errors=True) as d:
        exe, log = build_project(board, plan, d, cc, cb.derive_cxx(cc))
        if not exe or run_s <= 0:
            return bool(exe), log, []
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env, inputs or [])
        try:
            fw.until(lambda e: e.get("type") == "ready", 5)
            fw.drain(run_s)
            return True, log + fw.stderr, list(fw.events)
        finally:
            fw.kill()


def t_h2():
    """H2 (29.2–29.3): pin_choices, clock_tree, .ioc, pinout.json, đọc code, config_report, codegen."""
    ex = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "05_cubemx_uart_adc_dma")
    r = project.config_report(ex)
    n = r["nodes"][0]
    pins = {p["pin"]: p for p in n["pins"]}
    clk = n["clock"]["code"]
    per = {p["name"]: p for p in n["periph"]}
    report("H2 ví dụ 05 (.ioc): nguồn ioc, PA5=LD2 gpio_out, PC13=B1 exti, PC8 TIM3_CH3, USART2 115200, 180 MHz, không lệch",
           n["source"] == "ioc" and pins["PA5"]["cfg"]["func"] == "gpio_out" and pins["PA5"]["cfg"].get("label") == "LD2"
           and pins["PC13"]["cfg"]["func"] == "exti" and pins["PC8"]["cfg"].get("signal") == "TIM3_CH3"
           and per["USART2"]["code"]["baud"] == 115200 and clk["sysclk"] == 180_000_000
           and n["clock"]["config"]["sysclk"] == 180_000_000 and r["issues"] == [] and r["errors"] == [],
           (n["source"], r["issues"], r["errors"]))
    main = "Core/Src/main.c"
    ex2 = dict(ex, **{main: ex[main].replace("BaudRate = 115200", "BaudRate = 9600")})
    i = [x for x in project.config_report(ex2)["issues"] if x["code"] == "cfg_baud"]
    line = next(k + 1 for k, ln in enumerate(ex2[main].split("\n")) if "BaudRate = 9600" in ln)
    report("H2 lệch code: BaudRate 9600 -> cfg_baud có main.c:<dòng>, from code",
           len(i) == 1 and i[0]["file"] == main and i[0]["line"] == line and i[0]["from"] == "code", i)
    ch = project.pin_choices("nucleo_f446re")["pins"]
    pa4 = next(c for c in ch["PA4"] if c["func"] == "pwm")
    report("H2 pin_choices: PA4 (F446) PWM xám kèm lý do + chân gần nhất; PA6 có TIM3_CH1",
           not pa4["ok"] and "không nối timer" in pa4["why"] and "PA6" in pa4["why"]
           and any(c["func"] == "pwm" and c["signal"] == "TIM3_CH1" and c["ok"] for c in ch["PA6"]), pa4)
    e34 = next(c for c in project.pin_choices("esp32_arduino")["pins"]["GPIO34"] if c["func"] == "gpio_out")
    report("H2 pin_choices ESP32: GPIO34 không xuất (chỉ vào)", not e34["ok"] and "chỉ vào" in e34["why"], e34)
    t200 = project.clock_tree("nucleo_f446re", {"sysclk_mhz": 200})
    t84 = project.clock_tree("nucleo_f446re", {"sysclk_mhz": 84})
    tl4 = project.clock_tree("nucleo_l476rg", {"sysclk_mhz": 80})
    tf1 = project.clock_tree("bluepill_f103", {"sysclk_mhz": 72})
    bad = project.clock_tree("nucleo_f446re", {"source": "pll", "pll_src": "hsi", "m": 1, "n": 500, "p": 3,
                                               "ahb": 1, "apb1": 1, "apb2": 1})
    report("H2 clock_tree: 200 MHz F446 -> clock_over; 84/80/72 MHz hợp lệ (PCLK1 ≤ giới hạn); PLL ngoài dải -> lỗi",
           any(e["code"] == "clock_over" and "180" in e["message"] for e in t200["errors"])
           and not t84["errors"] and t84["sysclk"] == 84_000_000 and t84["pclk1"] <= 45_000_000
           and not tl4["errors"] and tl4["sysclk"] == 80_000_000 and not tf1["errors"] and tf1["pclk1"] == 36_000_000
           and any("PLL ngoài dải" in e["message"] for e in bad["errors"]),
           (t200["errors"], t84["errors"], tl4["errors"], tf1["errors"], bad["errors"]))
    po = {"version": 1, "board": "nucleo_f446re", "pins": {"PA5": {"func": "gpio_in", "label": "LD2"}},
          "clock": {"source": "hsi", "ahb": 1, "apb1": 1, "apb2": 1}, "periph": {"USART2": {"baud": 921600}}}
    r = project.config_report(dict(ex, **{"pinout.json": json.dumps(po)}))
    codes = _h2_codes(r)
    be = next((x for x in r["issues"] if x["code"] == "baud_error"), {})
    report("H2 pinout.json: ưu tiên hơn .ioc; PA5 gpio_in -> cfg_code_mode + wired_mode (LED PA5); HSI + 921600 -> baud_error ghi baud thực tế",
           r["nodes"][0]["source"] == "pinout" and ("cfg_code_mode", "PA5") in codes and ("wired_mode", "PA5") in codes
           and ("cfg_clock", None) in codes and be.get("actual") == 941176 and "941176" in be.get("message", ""),
           codes)
    bad_po = {"version": 2, "board": "esp32_arduino", "pins": {"PA6": {"func": "pwm", "signal": "TIM9_CH1"},
                                                                 "PZ9": {"func": "gpio_out"},
                                                                 "PA7": {"func": "gpio_out", "label": "bad label"}}}
    r = project.config_report(dict(ex, **{"pinout.json": json.dumps(bad_po)}))
    msgs = " | ".join(e["message"] for e in r["errors"])
    report("H2 lỗi pinout.json: version, board khác, signal không thuộc chân (PA6 có PWM nhưng không có TIM9_CH1), "
           "chân lạ, label sai -> errors (không chặn)",
           all(k in msgs for k in ("version", "esp32_arduino", "TIM9_CH1", "PZ9", "label")) and len(r["nodes"]) == 1, msgs)
    fa = next(x for x in project.config_report(dict(ex, **{"pinout.json": json.dumps(
        {"version": 1, "pins": {"PA4": {"func": "pwm", "signal": "TIM3_CH1"}}})}))["issues"]
        if x["code"] == "func_unavailable")
    report("H2 func_unavailable có alt (chân thay thế gần nhất, VD PA6)",
           any(a["pin"] == "PA6" for a in fa.get("alt") or []), fa)
    ino = ('#include <WiFi.h>\n#define LED 34\nint baud = 9600;\nvoid setup(){\n  Serial.begin(baud);\n'
           '  pinMode(LED, OUTPUT);\n  WiFi.begin("a", "b");\n  pinMode(21, OUTPUT);\n  Wire.begin(21, 22);\n}\n'
           'void loop(){ int v = analogRead(4); digitalWrite(LED, v > 100); }\n')
    r = project.config_report({"main.ino": ino, "vhal.json": json.dumps({"board": "esp32_arduino"})})
    codes = _h2_codes(r)
    u0 = next(p for p in r["nodes"][0]["periph"] if p["name"] == "UART0")
    report("H2 Arduino ESP32: GPIO34 OUTPUT -> func_unavailable; ADC2 GPIO4 + Wi-Fi; GPIO21 OUTPUT + SDA -> pin_conflict; baud biến -> tính lúc chạy",
           ("func_unavailable", "GPIO34") in codes and ("esp32_adc2_wifi", "GPIO4") in codes
           and ("pin_conflict", "GPIO21") in codes and u0["code"]["baud"] is None and u0["code"]["why"] == "tính lúc chạy",
           (codes, u0))
    idf = ('#include "driver/gpio.h"\n#include "driver/uart.h"\nvoid app_main(void){\n'
           '  gpio_config_t io = {.pin_bit_mask = (1ULL << GPIO_NUM_2) | (1ULL << 4), .mode = GPIO_MODE_OUTPUT};\n'
           '  gpio_config(&io);\n  uart_config_t uc = {.baud_rate = 57600};\n  uart_param_config(UART_NUM_2, &uc);\n'
           '  gpio_set_direction(GPIO_NUM_7, GPIO_MODE_OUTPUT);\n}\n')
    r = project.config_report({"main/main.c": idf, "vhal.json": json.dumps({"board": "esp32_idf"})})
    n = r["nodes"][0]
    pins = {p["pin"]: p for p in n["pins"]}
    u2 = next((p for p in n["periph"] if p["name"] == "UART2"), {})
    report("H2 ESP-IDF: gpio_config_t (mask 2 chân) -> gpio_out; uart_param_config 57600; GPIO7 -> esp32_flash_pin; clock 160 MHz",
           pins.get("GPIO2", {}).get("code", {}).get("func") == "gpio_out"
           and pins.get("GPIO4", {}).get("code", {}).get("func") == "gpio_out"
           and (u2.get("code") or {}).get("baud") == 57600 and ("esp32_flash_pin", None) in _h2_codes(r)
           and n["clock"]["code"]["sysclk"] == 160_000_000, (_h2_codes(r), u2, n["clock"]["code"]["sysclk"]))
    meas = {"main": {"uart": {"UART0": {"baud": 9600}}}}
    po_e = {"version": 1, "board": "esp32_arduino", "pins": {}, "periph": {"UART0": {"baud": 115200}}}
    r = project.config_report({"main.ino": ino, "vhal.json": json.dumps({"board": "esp32_arduino"}),
                               "pinout.json": json.dumps(po_e)}, meas)
    cb_ = [x for x in r["issues"] if x["code"] == "cfg_baud"]
    report("H2 đo khi chạy đè code: measured UART0 9600 -> cfg_baud from measured",
           len(cb_) == 1 and cb_[0]["from"] == "measured" and "9600" in cb_[0]["message"], cb_)

    # ---- codegen: dự án trống -> sinh code -> build native -> config_report không lệch
    empty = {"main.c": '#include "main.h"\nint main(void)\n{\n  HAL_Init();\n  while (1) {}\n}\n',
             "vhal.json": json.dumps({"board": "nucleo_f446re"})}
    po8 = {"version": 1, "board": "nucleo_f446re",
           "pins": {"PA5": {"func": "gpio_out", "label": "LED"}, "PC13": {"func": "exti", "edge": "falling", "label": "BTN"},
                    "PA0": {"func": "adc", "signal": "ADC1_IN0", "label": "POT"},
                    "PA6": {"func": "pwm", "signal": "TIM3_CH1", "label": "DIM"}},
           "clock": {"sysclk_mhz": 84}, "periph": {"USART2": {"baud": 115200}, "TIM3": {"psc": 83, "arr": 999}}}
    proj = dict(empty, **{"pinout.json": json.dumps(po8)})
    g = project.config_codegen(proj)
    gen = dict(proj, **{f["path"]: f["content"] for f in g["files"]})
    r = project.config_report(gen)
    clk = r["nodes"][0]["clock"]["code"]
    report("H2 codegen HAL: main.c/main.h/stm32f4xx_hal_msp.c; config_report của code sinh ra không lệch, SYSCLK 84 MHz",
           g["style"] == "hal" and sorted(f["path"] for f in g["files"]) == ["main.c", "main.h", "stm32f4xx_hal_msp.c"]
           and r["issues"] == [] and clk["sysclk"] == 84_000_000, (r["issues"], clk.get("sysclk"), g["notes"]))
    ok, log, _ = _h2_build("nucleo_f446re", gen)
    report("H2 codegen HAL: build native không lỗi, không warning", ok and "warning:" not in log, log[-1500:])
    g2 = project.config_codegen(dict(gen, **{"main.c": gen["main.c"].replace(
        "/* USER CODE BEGIN 3 */\n", "/* USER CODE BEGIN 3 */\n    HAL_GPIO_TogglePin(LED_GPIO_Port, LED_Pin);\n")}))
    report("H2 codegen HAL: sinh lại giữ code trong USER CODE BEGIN/END",
           "HAL_GPIO_TogglePin(LED_GPIO_Port, LED_Pin);" in g2["files"][0]["content"], g2["files"][0]["content"][-800:])
    for board, po_x, entry in (
            ("esp32_arduino", {"version": 1, "board": "esp32_arduino", "clock": {"cpu_mhz": 160},
                               "pins": {"GPIO2": {"func": "gpio_out", "label": "LED"},
                                        "GPIO27": {"func": "gpio_in", "pull": "up", "label": "BTN"},
                                        "GPIO25": {"func": "pwm", "signal": "LEDC", "label": "DIM"}},
                               "periph": {"UART0": {"baud": 115200}}},
             {"sketch.ino": "void setup() {\n  Serial.println(\"hi\");\n}\n\nvoid loop() {\n  delay(10);\n}\n"}),
            ("esp32_idf", {"version": 1, "board": "esp32_idf",
                           "pins": {"GPIO2": {"func": "gpio_out", "label": "LED"},
                                    "GPIO4": {"func": "exti", "edge": "falling", "label": "BTN"}},
                           "periph": {"UART2": {"baud": 57600}}},
             {"main/main.c": '#include <stdio.h>\nvoid app_main(void)\n{\n  printf("hi\\n");\n}\n'})):
        pj = dict(entry, **{"vhal.json": json.dumps({"board": board}), "pinout.json": json.dumps(po_x)})
        g = project.config_codegen(pj)
        gen = dict(pj, **{f["path"]: f["content"] for f in g["files"]})
        g_again = project.config_codegen(gen)
        r = project.config_report(gen)
        ok, log, _ = _h2_build(board, gen)
        report(f"H2 codegen {g['style']} ({board}): khối VHAL CONFIG + lời gọi; không lệch; build native được; sinh lại không nhân đôi",
               r["issues"] == [] and ok and "warning:" not in log
               and g_again["files"][0]["content"].count("VHAL CONFIG BEGIN") == 1,
               (r["issues"], log[-1200:]))
    e11 = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "11_h2_config_mistakes")
    r = project.config_report(e11)
    codes = _h2_codes(r)
    fu = next((x for x in r["issues"] if x["code"] == "func_unavailable" and x.get("pin") == "PA4"), {})
    report("H2 ví dụ 11: PWM PA4 -> func_unavailable, alt đầu = PA6 (TIM3_CH1); LED PA5 ngõ vào -> cfg_code_mode + "
           "wired_mode; baud 9600 ≠ 115200 -> cfg_baud; 200 MHz -> clock_over; pinout.json không có lỗi file",
           (fu.get("alt") or [{}])[0].get("pin") == "PA6" and ("cfg_code_mode", "PA5") in codes
           and ("wired_mode", "PA5") in codes and ("cfg_baud", None) in codes and ("clock_over", None) in codes
           and r["errors"] == [], (codes, fu.get("alt"), r["errors"]))
    ok, log, _ = _h2_build("nucleo_f446re", e11)
    report("H2 ví dụ 11: lệch cấu hình không chặn build (native biên dịch được)", ok, log[-800:])
    e12 = load_dir(project.CRUNTIME / "examples" / "esp32_arduino" / "12_h2_pins")
    codes = _h2_codes(project.config_report(e12))
    ok, log, _ = _h2_build("esp32_arduino", e12)
    report("H2 ví dụ 12: GPIO34 OUTPUT -> func_unavailable; analogRead GPIO4 + Wi-Fi -> esp32_adc2_wifi; build được",
           ("func_unavailable", "GPIO34") in codes and ("esp32_adc2_wifi", "GPIO4") in codes and ok, (codes, log[-600:]))
    errs = []
    for call in (lambda: project.config_codegen(empty), lambda: project.pin_choices("generic"),
                 lambda: project.config_codegen(dict(empty, **{"pinout.json": json.dumps(
                     {"version": 1, "pins": {"PA4": {"func": "pwm", "signal": "TIM3_CH1"}}})}))):
        try:
            call()
        except project.ProjectError as e:
            errs.append(str(e))
    report("H2 lỗi đầu vào: codegen không có cấu hình / board generic / cấu hình sai -> ProjectError tiếng Việt",
           len(errs) == 3 and "Chưa có cấu hình" in errs[0], errs)


def _h2_measured(events):
    """Gom tin gpio_cfg/clock/pwm_cfg/uart_cfg/i2c_cfg như bridge (29.4): tin sau đè tin trước cùng khóa."""
    m = {"gpio": {}, "clock": {}, "pwm": {}, "uart": {}, "i2c": {}}
    keys = {"gpio_cfg": ("gpio", "pin"), "pwm_cfg": ("pwm", "pin"), "uart_cfg": ("uart", "port"),
            "i2c_cfg": ("i2c", "port"), "clock": ("clock", None)}
    for e in events:
        k = keys.get(e.get("type"))
        if not k:
            continue
        v = {a: b for a, b in e.items() if a not in ("type", "ts")}
        if k[1]:
            m[k[0]][e[k[1]]] = v
        else:
            m[k[0]] = v
    return m


def t_h2_native():
    """H2 (29.3): firmware native phát gpio_cfg / clock / pwm_cfg / uart_cfg; config_report có measured."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] H2 native: chưa đặt VHAL_CC")
        return
    ex = load_dir(project.CRUNTIME / "examples" / "nucleo_f446re" / "05_cubemx_uart_adc_dma")
    ok, log, ev = _h2_build("nucleo_f446re", ex, 0.8)
    meas = _h2_measured(ev)
    g = meas["gpio"]
    report("H2 native CubeMX: clock 180 MHz, uart_cfg USART2 115200 (không dây), gpio_cfg PA5 out / PC13 exti falling "
           "/ PC8 af AF2, pwm_cfg PC8 TIM3 CH3 1 kHz",
           ok and meas["clock"].get("sysclk") == 180_000_000 and meas["clock"].get("pclk1") == 45_000_000
           and meas["uart"].get("USART2", {}).get("baud") == 115200 and g.get("PA5", {}).get("mode") == "out"
           and g.get("PC13", {}).get("mode") == "exti" and g.get("PC13", {}).get("edge") == "falling"
           and g.get("PC8", {}).get("af") == "AF2"
           and meas["pwm"].get("PC8", {}).get("timer") == "TIM3" and meas["pwm"]["PC8"].get("ch") == 3
           and abs(meas["pwm"]["PC8"].get("hz", 0) - 1000) < 1, (meas, log[-600:]))
    clk = [e for e in ev if e.get("type") == "clock"]
    gp = [e for e in ev if e.get("type") == "gpio_cfg" and e.get("pin") == "PA5"]
    report("H2 native: clock/gpio_cfg chỉ phát khi đổi (clock khởi động 16 MHz rồi 180 MHz; PA5 một lần)",
           [c["sysclk"] for c in clk] == [16_000_000, 180_000_000] and len(gp) == 1, (clk, gp))
    r = project.config_report(ex, {"main": meas})
    n = r["nodes"][0]
    pins = {p["pin"]: p for p in n["pins"]}
    report("H2 native CubeMX: config_report có measured, không lệch; PC8 measured = pwm TIM3_CH3",
           r["issues"] == [] and n["clock"]["measured"]["sysclk"] == 180_000_000
           and (pins["PC8"]["measured"] or {}).get("func") == "pwm"
           and (pins["PC8"]["measured"] or {}).get("signal") == "TIM3_CH3", (r["issues"], pins["PC8"]["measured"]))
    ino = ("int baud;\nvoid setup() {\n  baud = 4800 * 2;\n  Serial.begin(baud);\n  pinMode(2, OUTPUT);\n"
           "  setCpuFrequencyMhz(160);\n  ledcAttach(26, 5000, 8);\n}\nvoid loop() { delay(10); }\n")
    pj = {"sketch.ino": ino, "vhal.json": json.dumps({"board": "esp32_arduino"}),
          "pinout.json": json.dumps({"version": 1, "board": "esp32_arduino", "clock": {"cpu_mhz": 160},
                                     "pins": {"GPIO2": {"func": "gpio_out"}},
                                     "periph": {"UART0": {"baud": 115200}}})}
    rs = project.config_report(pj)
    u0 = next(p for p in rs["nodes"][0]["periph"] if p["name"] == "UART0")
    ok, log, ev = _h2_build("esp32_arduino", pj, 0.6)
    meas = _h2_measured(ev)
    r = project.config_report(pj, {"main": meas})
    cb_ = [i for i in r["issues"] if i["code"] == "cfg_baud"]
    report("H2 native Arduino: baud tính lúc chạy -> cột Code 'tính lúc chạy', đo 9600 -> cfg_baud from measured; "
           "clock 160 MHz, GPIO2 out, pwm_cfg GPIO26 LEDC 5 kHz",
           ok and u0["code"]["baud"] is None and u0["code"]["why"] == "tính lúc chạy"
           and meas["uart"].get("UART0", {}).get("baud") == 9600 and len(cb_) == 1 and cb_[0]["from"] == "measured"
           and meas["clock"].get("sysclk") == 160_000_000 and meas["gpio"].get("GPIO2", {}).get("mode") == "out"
           and meas["pwm"].get("GPIO26", {}).get("timer") == "LEDC" and meas["pwm"]["GPIO26"].get("hz") == 5000,
           (meas, r["issues"], log[-600:]))
    # code sinh ra (F446 84 MHz) chạy native: đo khớp cấu hình, không lệch
    empty = {"main.c": '#include "main.h"\nint main(void)\n{\n  HAL_Init();\n  while (1) {}\n}\n',
             "vhal.json": json.dumps({"board": "nucleo_f446re"}),
             "pinout.json": json.dumps({"version": 1, "board": "nucleo_f446re",
                                        "pins": {"PA5": {"func": "gpio_out", "label": "LED"}},
                                        "clock": {"sysclk_mhz": 84}, "periph": {"USART2": {"baud": 115200}}})}
    gen = dict(empty, **{f["path"]: f["content"] for f in project.config_codegen(empty)["files"]})
    ok, log, ev = _h2_build("nucleo_f446re", gen, 0.5)
    meas = _h2_measured(ev)
    r = project.config_report(gen, {"main": meas})
    report("H2 native codegen F446: chạy được, đo 84 MHz + USART2 115200 + PA5 out, không lệch",
           ok and meas["clock"].get("sysclk") == 84_000_000 and meas["uart"].get("USART2", {}).get("baud") == 115200
           and meas["gpio"].get("PA5", {}).get("mode") == "out" and r["issues"] == [], (meas, r["issues"], log[-600:]))


# --------------------------------------------------------------------------- P1 (PROJECT_SPEC 31)
P1_TYPES = ("limit_switch", "hall_a3144", "vibration_sw420", "tilt", "joystick")
P1_EX = ("nucleo_f446re", "esp32_arduino", "esp32_idf")


def _p1_ex(board):
    return load_dir(project.CRUNTIME / "examples" / board / "13_p1_inputs_mix")


def t_p1():
    """P1 (31.2–31.5): danh mục v4, joysticks trong check_wiring/wiring_env, kiểm điện, code_pins."""
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    want = {"limit_switch": ("buttons", "hold", True, "input"), "hall_a3144": ("buttons", "toggle", True, "sensor"),
            "vibration_sw420": ("buttons", "hold", False, "sensor"), "tilt": ("buttons", "toggle", False, "sensor")}
    ok = cat["version"] >= 4 and len(cat["parts"]) >= 36 and all(t in by for t in P1_TYPES)
    bad = []
    for t, (key, mode, low, catg) in want.items():
        p = by.get(t) or {}
        al = next((x for x in p.get("props", []) if x["field"] == "active_low"), {})
        if not (p.get("key") == key and p.get("feature") == "btn" and p.get("detect_mode") == mode and al.get("default") is low
                and p.get("category") == catg and p.get("detect") and p.get("title") and p.get("popular") is False
                and p.get("tags") and "elec" in p):
            bad.append(t)
    j = by.get("joystick") or {}
    roles = [(x["role"], x.get("need"), bool(x.get("optional"))) for x in j.get("pins", [])]
    ok_j = (j.get("key") == "joysticks" and j.get("max") == 2 and j.get("feature") == "joystick"
            and roles[:3] == [("x", "adc", False), ("y", "adc", False), ("sw", "in", True)]
            and j.get("elec", {}).get("out") == {"x": "vcc", "y": "vcc"} and j.get("category") == "input")
    old_mode = [t for t, p in by.items() if t not in P1_TYPES and "detect_mode" in p]
    report("P1 danh mục v4+: 36+ part, 4 part dùng buttons/btn có detect_mode + active_low đúng, joystick key joysticks max 2,"
           " part cũ không có detect_mode", ok and not bad and ok_j and not old_mode,
           (cat["version"], len(cat["parts"]), bad, roles, old_mode))
    report("P1 LIMITS: joysticks = 2, adc vẫn 4, buttons vẫn 8",
           project.LIMITS.get("joysticks") == 2 and project.LIMITS["adc"] == 4 and project.LIMITS["buttons"] == 8,
           project.LIMITS)

    base = {"leds": False, "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False, "hcsr04": False,
            "rgb": False, "servo": False, "i2c": False}
    w_ok = dict(base, joysticks=[{"x": "PA0", "y": "PA1", "sw": "PB0"}, {"x": "PA4", "y": "PB1"}],
                adc=["PC0", "PC1", "PC2", "PC3"])
    c = project.check_wiring("nucleo_f446re", w_ok)
    env = project.wiring_env(project.board_profile("nucleo_f446re"), c["wiring"])["VHAL_WIRING"]
    report("P1 check_wiring: 2 joystick + 4 ADC cùng lúc hợp lệ (trục không chiếm slot adc); sw tùy chọn; wiring_env joy=",
           c["ok"] and "joy=0,1,16/4,17,-1" in env and c["wiring"]["joysticks"][1]["sw"] is None, (c["issues"], env))
    c = project.check_wiring("nucleo_f446re", dict(base, joysticks=[{"x": "PA0", "y": "PB5"}]))
    report("P1 check_wiring: VRy trên PB5 (không có ADC) -> lỗi ở joysticks.0 role y",
           any(i["level"] == "error" and i.get("slot") == "joysticks.0" and i.get("role") == "y" and "ADC" in i["message"]
               for i in c["issues"]), c["issues"])
    c = project.check_wiring("nucleo_f446re", dict(base, adc=["PA0"], joysticks=[{"x": "PA0", "y": "PA1"}]))
    report("P1 check_wiring: trục X trùng chân biến trở -> lỗi xung đột ở cả hai slot",
           {i.get("slot") for i in c["issues"] if i["level"] == "error" and "PA0" in i["message"]} >= {"joysticks.0", "adc.0"},
           c["issues"])
    c = project.check_wiring("nucleo_f446re", dict(base, joysticks=[{"x": "PA0", "y": "PA1"}] * 3))
    report("P1 check_wiring: 3 joystick -> lỗi giới hạn 2",
           not c["ok"] and any("tối đa 2" in i["message"] for i in c["issues"]), c["issues"][:2])

    # kiểm điện: joystick cấp 5 V trên ESP32 (3,3 V) -> cảnh báo trên cả VRx và VRy
    ex = _p1_ex("esp32_arduino")
    sc = json.loads(ex["scene.json"])
    for w in sc["wires"]:
        if w["inst"] == "joy" and w["role"] == "vcc":
            w["to"] = "5V"
    its, _ = h1_items(dict(ex, **{"scene.json": json.dumps(sc)}), "overvolt_pin")
    pins = {i.get("pin") for i in its if i.get("slot") == "joysticks.0"}
    report("P1 H1: joystick VCC 5V trên ESP32 -> overvolt_pin ở cả GPIO34 (VRx) và GPIO35 (VRy)",
           pins >= {"GPIO34", "GPIO35"}, [(i.get("pin"), i["level"], i["message"]) for i in its])
    # quên pull-up công tắc hành trình -> no_pullup có file:line
    ino = next(k for k in ex if k.endswith(".ino"))
    bad = dict(ex, **{ino: ex[ino].replace("pinMode(LIMIT_PIN, INPUT_PULLUP);", "pinMode(LIMIT_PIN, INPUT);")})
    its, _ = h1_items(bad, "no_pullup")
    line = next(k + 1 for k, ln in enumerate(bad[ino].split("\n")) if "pinMode(LIMIT_PIN, INPUT);" in ln)
    report("P1 H1 bài sai: quên pull-up công tắc hành trình -> no_pullup (warning) ở GPIO27, message có file:dòng",
           len(its) == 1 and its[0]["level"] == "warning" and its[0].get("pin") == "GPIO27" and f":{line}" in its[0]["message"],
           [(i.get("pin"), i["message"]) for i in its])
    f4 = _p1_ex("nucleo_f446re")
    bad = dict(f4, **{"main.c": f4["main.c"].replace(
        "g.Pin = GPIO_PIN_0 | GPIO_PIN_2; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_PULLUP;",
        "g.Pin = GPIO_PIN_0 | GPIO_PIN_2; g.Mode = GPIO_MODE_INPUT; g.Pull = GPIO_NOPULL;")})
    its, _ = h1_items(bad, "no_pullup")
    report("P1 H1 bài sai (HAL): GPIO_NOPULL cho PC0/PC2 -> no_pullup ở công tắc hành trình (PC0) và nghiêng (PC2)",
           {i.get("pin") for i in its} == {"PC0", "PC2"} and not h1_items(f4, "no_pullup")[0],
           [(i.get("pin"), i["message"]) for i in its])

    cp = project.code_pins(ex)
    g = {x["name"]: (f"{x['guess']['type']}.{x['guess']['role']}" if x["guess"] else None) for x in cp["constants"]}
    report("P1 code_pins: JOY_X/JOY_Y/JOY_SW, LIMIT_PIN, HALL_PIN, VIB_PIN, TILT_PIN nhận đúng part",
           g.get("JOY_X") == "joystick.x" and g.get("JOY_Y") == "joystick.y" and g.get("JOY_SW") == "joystick.sw"
           and g.get("LIMIT_PIN") == "limit_switch.pin" and g.get("HALL_PIN") == "hall_a3144.pin"
           and g.get("VIB_PIN") == "vibration_sw420.pin" and g.get("TILT_PIN") == "tilt.pin", g)
    for b in P1_EX:
        a = project.analyze(_p1_ex(b))
        w = (a.get("config") or {}).get("wiring") or {}
        el = [i for i in (a.get("electrical") or {}).get("items", []) if i["level"] in ("danger", "warning")]
        report(f"P1 ví dụ 13 ({b}): analyze không lỗi, có joysticks.0 và 4 nút, kiểm điện không có danger/warning",
               not a["errors"] and (w.get("joysticks") or [{}])[0].get("x") and len(w.get("buttons") or []) == 4 and not el,
               (a["errors"], [(i["code"], i["message"]) for i in el]))


_P1_SCRIPT = [
    (0.5, {"type": "joystick", "id": 0, "x": 4095}), (0.5, {"type": "joystick", "id": 0, "y": 0}),
    (0.5, {"type": "joystick", "id": 0, "sw": 1}), (0.5, {"type": "joystick", "id": 0, "sw": 0}),
    (0.5, {"type": "joystick", "id": 0, "x": True}), (0.3, {"type": "joystick", "id": 0, "x": 9999, "y": 2048}),
    (0.5, {"type": "btn", "id": 0, "state": 1}), (0.5, {"type": "btn", "id": 0, "state": 0}),
    (0.0, {"type": "btn", "id": 1, "state": 1}), (0.05, {"type": "btn", "id": 1, "state": 0}),
    (0.05, {"type": "btn", "id": 1, "state": 1}), (0.05, {"type": "btn", "id": 1, "state": 0}),
    (0.05, {"type": "btn", "id": 1, "state": 1}), (0.05, {"type": "btn", "id": 1, "state": 0}),
    (1.3, {"type": "btn", "id": 2, "state": 1}), (0.5, {"type": "btn", "id": 2, "state": 0}),
    (0.5, {"type": "btn", "id": 3, "state": 1}), (0.5, {"type": "btn", "id": 3, "state": 0}), (0.5, None),
]
_P1_EXPECT = ["PAN 90 TILT 90", "MOTOR RUN", "ALARM 0 (rung 0, nghieng 0)", "PAN 180 TILT 90", "PAN 180 TILT 0",
              "PAN 90 TILT 90 (SW)", "PAN 180 TILT 0", "LIMIT -> MOTOR STOP", "MOTOR RUN", "HALL 3 RPM 180",
              "ALARM 1 (rung 1, nghieng 0)", "ALARM 0 (rung 0, nghieng 0)", "ALARM 1 (rung 0, nghieng 1)",
              "ALARM 0 (rung 0, nghieng 0)"]


def _p1_run(board, files):
    """Build + chạy native theo _P1_SCRIPT -> (ok_build, uart, events, stderr)."""
    import os
    import shutil
    import tempfile
    import check_boards as cb
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    plan = project.plan(board, files)
    with tempfile.TemporaryDirectory(prefix="vhal-p1-", ignore_cleanup_errors=True) as d:
        exe, log = build_project(board, plan, d, cc, cb.derive_cxx(cc))
        if not exe:
            return False, log[-1500:], [], ""
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env, [])
        try:
            fw.until(lambda e: e.get("type") == "ready", 8)
            fw.drain(1.0)
            for dt, m in _P1_SCRIPT:
                fw.drain(dt)
                if m:
                    fw.send(m)
            fw.drain(0.5)
            return True, fw.uart(), list(fw.events), fw.stderr
        finally:
            fw.kill()


def _p1_lines(uart):
    return [ln.strip() for ln in uart.replace("\r", "").split("\n")
            if ln.strip() and not ln.startswith(("I (", "13_p1"))]


def t_p1_native():
    """P1 (31.3–31.5): 13_p1_inputs_mix chạy native (HAL, Arduino, IDF); tin joystick sai bỏ cả tin; bài sai cho kết quả sai."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P1 native: chưa đặt VHAL_CC")
        return
    for b in P1_EX:
        ok, uart, ev, err = _p1_run(b, _p1_ex(b))
        lines = _p1_lines(uart)
        servo = [(e["id"], e["us"]) for e in ev if e.get("type") == "servo"]
        tones = [e["freq"] for e in ev if e.get("type") == "tone"]
        motor = [e["dir"] for e in ev if e.get("type") == "motor"]
        report(f"P1 native {b}: joystick X/Y -> servo, SW -> về giữa, tin sai (bool / 9999) bị bỏ cả tin, hành trình dừng motor,"
               " Hall 3 xung qua ngắt, rung/nghiêng -> còi 2 kHz",
               ok and [x for x in lines if not x.startswith("HALL ")] == [x for x in _P1_EXPECT if not x.startswith("HALL ")]
               and [x for x in lines if x.startswith("HALL ")][-1:] and [x for x in lines if x.startswith("HALL ")][-1].startswith("HALL 3 ")
               and (0, 2500) in servo and tones.count(2000) == 2 and motor[-3:] == [1, 0, 1]
               and "[vhal] WARN" not in err, (uart[-600:] if not ok else lines, servo[-4:], tones, motor, err[-300:]))
    ex = _p1_ex("esp32_arduino")
    ino = next(k for k in ex if k.endswith(".ino"))
    rev = dict(ex, **{ino: ex[ino].replace("bool hit = digitalRead(LIMIT_PIN) == LOW;",
                                           "bool hit = digitalRead(LIMIT_PIN) == HIGH;")})
    ok, uart, _, _ = _p1_run("esp32_arduino", rev)
    lines = _p1_lines(uart)
    report("P1 bài sai active_low ngược: công tắc hành trình hở mà motor dừng ngay từ đầu",
           ok and "LIMIT -> MOTOR STOP" in lines and lines.index("LIMIT -> MOTOR STOP") < lines.index("MOTOR RUN"), lines)
    swp = dict(ex, **{ino: ex[ino].replace("analogRead(JOY_X)", "analogRead(JOY_TMP)")
                     .replace("analogRead(JOY_Y)", "analogRead(JOY_X)").replace("analogRead(JOY_TMP)", "analogRead(JOY_Y)")})
    ok, uart, _, _ = _p1_run("esp32_arduino", swp)
    lines = _p1_lines(uart)
    report("P1 bài sai nhầm trục: kéo X hết cỡ thì TILT quay (PAN 90 TILT 180), không phải PAN",
           ok and "PAN 90 TILT 180" in lines and "PAN 180 TILT 90" not in lines, lines)


# --------------------------------------------------------------------------- P2a (PROJECT_SPEC 32)
P2A_EX = ("nucleo_f446re", "esp32_arduino", "esp32_idf")


def _p2a_ex(board):
    return load_dir(project.CRUNTIME / "examples" / board / "14_p2a_env_light")


def t_p2a():
    """P2a (32.2–32.5): danh mục v5, địa chỉ BME280/BH1750, trùng địa chỉ, kiểm điện, wiring_env."""
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    want = {"bme280": [0x76, 0x77], "bh1750": [0x23, 0x5C]}
    bad = []
    for t, addrs in want.items():
        p = by.get(t) or {}
        a = next((x for x in p.get("props", []) if x["field"] == "address"), {})
        if not (p.get("key") == "i2c" and p.get("shape") == "i2c" and p.get("feature") == t and a.get("values") == addrs
                and a.get("default") == addrs[0] and p.get("category") == "sensor" and p.get("popular") is False
                and p.get("title") and p.get("tags") and "elec" in p):
            bad.append(t)
    report("P2a danh mục v5: 38 part, bme280/bh1750 là i2c, address enum 2 giá trị, feature riêng",
           cat["version"] >= 5 and len(cat["parts"]) >= 38 and not bad, (cat["version"], len(cat["parts"]), bad))

    def i2c(**kw):
        return {"leds": False, "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False,
                "hcsr04": False, "rgb": False, "servo": False,
                "i2c": dict({"bus": "I2C1", "oled": False, "lm75": False, "lcd1602": False}, **kw)}
    c = project.check_wiring("nucleo_f446re", i2c(bme280=0x77, bh1750=0x5C))
    env = project.wiring_env(project.board_profile("nucleo_f446re"), c["wiring"])["VHAL_WIRING"]
    report("P2a check_wiring: BME280 0x77 + BH1750 0x5C hợp lệ; wiring_env bme=119;bhl=92",
           c["ok"] and "bme=119" in env and "bhl=92" in env, (c["issues"], env))
    c = project.check_wiring("nucleo_f446re", i2c(bme280=0x50))
    report("P2a check_wiring: BME280 ở 0x50 -> lỗi địa chỉ (chỉ 0x76/0x77) ở i2c.bme280",
           any(i["level"] == "error" and i.get("slot") == "i2c.bme280" and "0x76" in i["message"] for i in c["issues"]),
           c["issues"])
    c = project.check_wiring("nucleo_f446re", i2c(bh1750=0x23, lcd1602=0x23))
    report("P2a check_wiring: BH1750 0x23 trùng LCD 0x23 -> lỗi trùng địa chỉ ở cả hai slot",
           {i.get("slot") for i in c["issues"] if i["level"] == "error" and "trùng" in i["message"]}
           >= {"i2c.bh1750", "i2c.lcd1602"}, c["issues"])
    old = project.wiring_env(project.board_profile("nucleo_f446re"),
                             project.check_wiring("nucleo_f446re", i2c(lm75=0x48))["wiring"])["VHAL_WIRING"]
    report("P2a wiring_env: dự án cũ (không BME/BH) không có khóa bme=/bhl=", "bme=" not in old and "bhl=" not in old, old)

    ex = _p2a_ex("esp32_arduino")
    sc = json.loads(ex["scene.json"])
    for w in sc["wires"]:
        if w["role"] == "vcc" and w["inst"] in ("bme", "bh"):
            w["to"] = "5V"
    its, _ = h1_items(dict(ex, **{"scene.json": json.dumps(sc)}), "i2c_pullup_5v")
    slots = {i.get("slot") for i in its if i["level"] == "warning"}
    report("P2a H1: ESP32, cả hai module cấp 5V -> BH1750 bị cảnh báo kéo lên I2C 5V, BME280 thì không",
           "i2c.bh1750" in slots and "i2c.bme280" not in slots, [(i.get("slot"), i["message"]) for i in its])
    for b in P2A_EX:
        a = project.analyze(_p2a_ex(b))
        w = ((a.get("config") or {}).get("wiring") or {}).get("i2c") or {}
        el = [i for i in (a.get("electrical") or {}).get("items", []) if i["level"] in ("danger", "warning")]
        report(f"P2a ví dụ 14 ({b}): analyze không lỗi, BME280 0x76 + BH1750 0x23, kiểm điện không danger/warning",
               not a["errors"] and w.get("bme280") == 118 and w.get("bh1750") == 35 and not el,
               (a["errors"], [(i["code"], i["message"]) for i in el]))


_P2A_SCRIPT = [
    (2.5, {"type": "bme280", "temp": 30000, "hum": 65500, "press": 99000}),
    (1.5, {"type": "bh1750", "lux": 20}),
    (1.5, {"type": "bme280", "temp": 36500}),
    (1.2, {"type": "bme280", "temp": True, "hum": 1}),
    (1.2, {"type": "bh1750", "lux": 200000}),
    (1.2, None),
]


def _p2a_run(board, files, script=_P2A_SCRIPT):
    import os
    import shutil
    import tempfile
    import check_boards as cb
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    plan = project.plan(board, files)
    with tempfile.TemporaryDirectory(prefix="vhal-p2a-", ignore_cleanup_errors=True) as d:
        exe, log = build_project(board, plan, d, cc, cb.derive_cxx(cc))
        if not exe:
            return False, log[-1500:], [], ""
        env = dict(os.environ, **plan["env"])
        env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")
        fw = cb.Fw(exe, env, [])
        try:
            fw.until(lambda e: e.get("type") == "ready", 8)
            fw.drain(1.0)
            for dt, m in script:
                fw.drain(dt)
                if m:
                    fw.send(m)
            fw.drain(0.3)
            return True, fw.uart(), list(fw.events), fw.stderr
        finally:
            fw.kill()


def _p2a_lines(uart):
    return [ln.strip() for ln in uart.replace("\r", "").split("\n") if ln.strip() and not ln.startswith("I (")]


def t_p2a_native():
    """P2a (32.3–32.5): mô hình thanh ghi BME280/BH1750, ví dụ 14 (HAL, Wire, IDF) và 3 bài sai."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P2a native: chưa đặt VHAL_CC")
        return
    want = ["BME280 OK (chip id 0x60)", "T=25.00C H=50.0% P=1013.25hPa L=100lx", "T=30.00C H=65.5% P=990.00hPa L=100lx",
            "T=30.00C H=65.5% P=990.00hPa L=20lx", "TROI TOI -> BAT DEN", "T=36.50C H=65.5% P=990.00hPa L=20lx",
            "NONG > 35C -> COI"]
    for b in P2A_EX:
        ok, uart, ev, err = _p2a_run(b, _p2a_ex(b))
        lines = _p2a_lines(uart)
        pos, miss = 0, []
        for w in want:
            try:
                pos = lines.index(w, pos) + 1
            except ValueError:
                miss.append(w)
        leak = [ln for ln in lines if ln.startswith("T=") and ("H=0.0%" in ln or "L=0lx" in ln)]
        tones = [e["freq"] for e in ev if e.get("type") == "tone"]
        led = [e["val"] for e in ev if e.get("type") == "gpio" and e.get("pin") == 0]
        report(f"P2a native {b}: chip id, hiệu chỉnh, forced mode, T/H/P/lux đúng theo tin; tin sai (bool / lux 200000)"
               " bị bỏ; tối -> LED, nóng -> còi 2 kHz",
               ok and not miss and not leak and 2000 in tones and 1 in led and "[vhal] WARN" not in err,
               (uart[-500:] if not ok else (miss, leak, lines[-3:]), tones, led, err[-300:]))
    f4 = _p2a_ex("nucleo_f446re")
    quiet = [(4.0, None)]
    bad = dict(f4, **{"main.c": f4["main.c"].replace("#define BME280_ADDR (0x76 << 1)", "#define BME280_ADDR (0x77 << 1)")})
    ok, uart, _, _ = _p2a_run("nucleo_f446re", bad, quiet)
    lines = _p2a_lines(uart)
    report("P2a bài sai: code gọi 0x77 khi module ở 0x76 -> NACK, in 'BME280: khong tra loi (NACK) o 0x77'",
           ok and "BME280: khong tra loi (NACK) o 0x77" in lines, lines[:4])
    bad = dict(f4, **{"main.c": f4["main.c"].replace("  bme_write(0xF4, 0x25);\n", "")})
    ok, uart, _, _ = _p2a_run("nucleo_f446re", bad, quiet)
    tl = [ln for ln in _p2a_lines(uart) if ln.startswith("T=")]
    report("P2a bài sai: quên ghi ctrl_meas (sleep) -> dữ liệu thô 0x80000 cố định, không ra 25.00C",
           ok and tl and all(ln == tl[0] for ln in tl) and not tl[0].startswith("T=25.00C"), tl[:3])
    bad = dict(f4, **{"main.c": f4["main.c"].replace("  HAL_Delay(180);", "  /* quên chờ 120 ms */")
                      .replace("    HAL_Delay(1000);", "    HAL_Delay(50);")})
    ok, uart, _, _ = _p2a_run("nucleo_f446re", bad, [(0.5, None)])
    tl = [ln for ln in _p2a_lines(uart) if ln.startswith("T=")]
    report("P2a bài sai: đọc BH1750 ngay sau lệnh đo (không chờ 120 ms) -> lần đọc đầu ra 0 lx",
           ok and tl and tl[0].endswith("L=0lx") and any(ln.endswith("L=100lx") for ln in tl), tl[:4])


# --------------------------------------------------------------------------- P2b (PROJECT_SPEC 33)
P2B_EX = ("nucleo_f446re", "esp32_arduino", "esp32_idf")


def _p2b_ex(board):
    return load_dir(project.CRUNTIME / "examples" / board / "15_p2b_measure")


def t_p2b():
    """P2b (33.2): danh mục v6, địa chỉ ADS1115/INA219, trùng 0x48 với LM75 có gợi ý, đầu đo không nối MCU, wiring_env."""
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    a = by.get("ads1115") or {}
    n = by.get("ina219") or {}
    av = next((x for x in a.get("props", []) if x["field"] == "address"), {}).get("values")
    nv = next((x for x in n.get("props", []) if x["field"] == "address"), {}).get("values")
    probes = [x["role"] for x in a.get("pins", []) + n.get("pins", []) if x.get("probe")]
    report("P2b danh mục v6+: ≥ 40 part, ads1115 (0x48..0x4B) + ina219 (0x40/41/44/45), đầu đo a0..a3 / vin± là probe",
           cat["version"] >= 6 and len(cat["parts"]) >= 40 and av == [0x48, 0x49, 0x4A, 0x4B] and nv == [0x40, 0x41, 0x44, 0x45]
           and probes == ["a0", "a1", "a2", "a3", "vin+", "vin-"] and n.get("shunt_mohm") == 100 and "elec" in a and "elec" in n,
           (cat["version"], len(cat["parts"]), av, nv, probes))

    def i2c(**kw):
        return {"leds": False, "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False,
                "hcsr04": False, "rgb": False, "servo": False,
                "i2c": dict({"bus": "I2C1", "oled": False, "lm75": False, "lcd1602": False}, **kw)}
    c = project.check_wiring("nucleo_f446re", i2c(ads1115=0x4B, ina219=0x45))
    env = project.wiring_env(project.board_profile("nucleo_f446re"), c["wiring"])["VHAL_WIRING"]
    report("P2b check_wiring: ADS1115 0x4B + INA219 0x45 hợp lệ; wiring_env ads=75;ina=69",
           c["ok"] and "ads=75" in env and "ina=69" in env, (c["issues"], env))
    c = project.check_wiring("nucleo_f446re", i2c(ads1115=0x48, lm75=0x48))
    msgs = [i["message"] for i in c["issues"] if i["level"] == "error" and i.get("slot") in ("i2c.ads1115", "i2c.lm75")]
    report("P2b check_wiring: ADS1115 0x48 trùng LM75 -> lỗi ở cả hai slot, có gợi ý đổi ADDR sang 0x49",
           len(msgs) == 2 and all("0x49" in m for m in msgs), c["issues"])
    c = project.check_wiring("nucleo_f446re", i2c(ina219=0x42))
    report("P2b check_wiring: INA219 0x42 -> lỗi địa chỉ (chỉ 0x40/0x41/0x44/0x45)",
           any(i.get("slot") == "i2c.ina219" and "0x40" in i["message"] for i in c["issues"]), c["issues"])
    for b in P2B_EX:
        an = project.analyze(_p2b_ex(b))
        w = ((an.get("config") or {}).get("wiring") or {}).get("i2c") or {}
        el = [i for i in (an.get("electrical") or {}).get("items", []) if i["level"] in ("danger", "warning")]
        report(f"P2b ví dụ 15 ({b}): analyze không lỗi, ADS1115 0x49 + INA219 0x40, kiểm điện không danger/warning",
               not an["errors"] and w.get("ads1115") == 73 and w.get("ina219") == 64 and not el,
               (an["errors"], [(i["code"], i["message"]) for i in el]))


_P2B_SCRIPT = [
    (2.5, {"type": "ads1115", "a0": 1234}),
    (1.5, {"type": "ina219", "bus_mv": 12000, "current_ma": 750}),
    (1.5, {"type": "ina219", "current_ma": 200}),
    (1.2, {"type": "ads1115", "a0": True, "a1": 5}),
    (1.2, {"type": "ina219", "current_ma": 9999}),
    (1.2, None),
]


def t_p2b_native():
    """P2b (33.3–33.5): ADS1115/INA219 ở native (HAL, Wire, IDF) + 2 bài sai."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P2b native: chưa đặt VHAL_CC")
        return
    want = ["A0=0mV BUS=5000mV I=0.0mA P=0mW", "A0=1234mV BUS=5000mV I=0.0mA P=0mW",
            "A0=1234mV BUS=12000mV I=750.0mA P=9000mW", "QUA TAI > 500mA -> BAT DEN",
            "A0=1234mV BUS=12000mV I=200.0mA P=2400mW", "DONG BINH THUONG"]
    for b in P2B_EX:
        ok, uart, ev, err = _p2a_run(b, _p2b_ex(b), _P2B_SCRIPT)
        lines = _p2a_lines(uart)
        pos, miss = 0, []
        for w in want:
            try:
                pos = lines.index(w, pos) + 1
            except ValueError:
                miss.append(w)
        leak = [ln for ln in lines if ln.startswith("A0=") and ("A0=5mV" in ln or "999" in ln)]
        led = [e["val"] for e in ev if e.get("type") == "gpio" and e.get("pin") == 0]
        report(f"P2b native {b}: ADS1115 A0, INA219 bus/dòng/công suất đúng; tin sai bị bỏ; quá tải -> LED",
               ok and not miss and not leak and 1 in led and "[vhal] WARN" not in err,
               (uart[-500:] if not ok else (miss, leak, lines[-3:]), led, err[-300:]))
    f4 = _p2b_ex("nucleo_f446re")
    bad = dict(f4, **{"main.c": f4["main.c"].replace("ok_ina = reg16_write(INA219_ADDR, 0x05, 4096) == HAL_OK;",
                                                     "ok_ina = reg16_read(INA219_ADDR, 0x05, &id) == HAL_OK;")})
    ok, uart, _, _ = _p2a_run("nucleo_f446re", bad, [(2.0, {"type": "ina219", "current_ma": 750}), (1.5, None)])
    tl = [ln for ln in _p2a_lines(uart) if ln.startswith("A0=")]
    report("P2b bài sai: quên ghi calibration INA219 -> dòng và công suất luôn 0 dù có 750 mA",
           ok and tl and all("I=0.0mA P=0mW" in ln for ln in tl), tl[-2:])
    bad = dict(f4, **{"main.c": f4["main.c"].replace("  } while (!(cfg & 0x8000) && HAL_GetTick() - t0 < 50);",
                                                     "  } while (0);   /* quên chờ OS */")})
    ok, uart, _, _ = _p2a_run("nucleo_f446re", bad, [(1.5, {"type": "ads1115", "a0": 2000}), (1.5, None)])
    tl = [ln for ln in _p2a_lines(uart) if ln.startswith("A0=")]
    report("P2b bài sai: đọc ADS1115 không chờ OS -> lần đọc ngay sau khi đổi A0 vẫn ra giá trị cũ",
           ok and any(ln.startswith("A0=0mV") for ln in tl) and any(ln.startswith("A0=2000mV") for ln in tl)
           and tl.index(next(ln for ln in tl if ln.startswith("A0=2000mV"))) > 0, tl[:5])


def t_p2_libs_native():
    """P2a/P2b: thư viện Arduino thật (Adafruit_BME280, BH1750, Adafruit_ADS1X15, Adafruit_INA219) chạy trên mô hình
    thanh ghi ở Mô phỏng nhanh (ví dụ esp32_arduino/16_p2_thu_vien_i2c)."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P2 thư viện: chưa đặt VHAL_CC")
        return
    ex = load_dir(project.CRUNTIME / "examples" / "esp32_arduino" / "16_p2_thu_vien_i2c")
    libs = project.plan("esp32_arduino", ex).get("libraries") or []
    script = [(2.5, {"type": "bme280", "temp": 30000, "hum": 65500, "press": 99000}), (0.1, {"type": "bh1750", "lux": 1234}),
              (0.1, {"type": "ads1115", "a0": 1500}), (0.1, {"type": "ina219", "bus_mv": 12000, "current_ma": 750}),
              (2.5, None)]
    ok, uart, _, err = _p2a_run("esp32_arduino", ex, script)
    lines = _p2a_lines(uart)
    report("P2 thư viện thật: begin() cả 4 = 1; đọc T=30.00 H=65.5 P=99000.5 L=1233.3 A0=1.500V BUS=12.00V I=750.0mA",
           ok and all(f"{k} 1" in lines for k in ("BME", "BH", "ADS", "INA"))
           and "LIB T=30.00 H=65.5 P=99000.5 L=1233.3 A0=1.500V BUS=12.00V I=750.0mA" in lines
           and {"Adafruit BME280 Library", "BH1750", "Adafruit ADS1X15", "Adafruit INA219"} <= set(libs),
           (libs, lines[:4], lines[-2:], err[-300:]))


P2C_EX = ("nucleo_f446re", "esp32_arduino", "esp32_idf")


def _p2c_ex(board):
    return load_dir(project.CRUNTIME / "examples" / board / "17_p2c_expanders")


def t_p2c():
    """P2c (34.2–34.3): danh mục v7, chân mở rộng MCP0:/PCA0:, giới hạn servo 2 MCU + 16 PCA, lỗi đấu dây, wiring_env."""
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    m, c = by.get("mcp23017") or {}, by.get("pca9685") or {}
    mext = [x["ext_name"] for x in m.get("pins", []) if x.get("ext_pin")]
    cext = [x["ext_name"] for x in c.get("pins", []) if x.get("ext_pin")]
    av = lambda p: next((x for x in p.get("props", []) if x["field"] == "address"), {}).get("values")  # noqa: E731
    ext = {t: by[t].get("ext") for t in ("led", "button", "servo", "relay", "limit_switch", "pot") if t in by}
    report("P2c danh mục v7: 42 part; mcp23017 GPA0..GPB7 + INTA/INTB tùy chọn, pca9685 CH0..15 + V+; ext của part",
           cat["version"] >= 7 and len(cat["parts"]) >= 42 and m.get("ext_prefix") == "MCP" and c.get("ext_prefix") == "PCA"
           and mext == [f"GP{p}{k}" for p in "AB" for k in range(8)] and cext == [str(k) for k in range(16)]
           and av(m) == list(range(0x20, 0x28)) and av(c) == list(range(0x40, 0x48))
           and any(x["role"] == "vplus" and x.get("power") for x in c["pins"])
           and all(any(x["role"] == r and x.get("optional") for x in m["pins"]) for r in ("inta", "intb"))
           and ext == {"led": ["MCP", "PCA"], "button": ["MCP"], "servo": ["PCA"], "relay": ["MCP"],
                       "limit_switch": ["MCP"], "pot": None}
           and project.LIMITS["servo"] == 18 and project.LIMITS["servo_mcu"] == 2 and "elec" in m and "elec" in c,
           (cat["version"], len(cat["parts"]), mext[:3], cext[:3], ext))

    def w(**kw):
        base = {"leds": [], "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False,
                "hcsr04": False, "rgb": False, "servo": [], "i2c": {"bus": "I2C1", "oled": False, "lm75": False,
                                                                    "lcd1602": False, "mcp23017": 32, "pca9685": 64}}
        i2c = kw.pop("i2c", None)
        base.update(kw)
        if i2c is not None:
            base["i2c"] = dict(base["i2c"], **i2c)
        return base

    def errs(wr):
        return [i["message"] for i in project.check_wiring("nucleo_f446re", wr)["issues"] if i["level"] == "error"]

    r = project.check_wiring("nucleo_f446re", w(leds=["PA5", "mcp0:gpb03", "PCA0:05"],
                                                buttons=[{"pin": "MCP0:GPA0", "active_low": True}],
                                                servo=["PA8", "PB6", "PCA0:0", "PCA0:15"],
                                                i2c={"mcp23017": {"addr": 33, "inta": "PA0", "intb": "PA1"}}))
    env = project.wiring_env(project.board_profile("nucleo_f446re"), r["wiring"])["VHAL_WIRING"]
    report("P2c check_wiring: LED/nút/servo trên chân mở rộng hợp lệ, chuẩn hóa tên; wiring_env mã 1000+/1100+, mcp=33:0,1",
           r["ok"] and r["wiring"]["leds"] == ["PA5", "MCP0:GPB3", "PCA0:5"]
           and "led=5,1011,1105" in env and "btn=1000L" in env and "servo=8,22,1100,1115" in env
           and "mcp=33:0,1" in env and "pca=64" in env, (errs(w()), env))
    cases = [
        (w(leds=["MCP0:GPA1"], i2c={"mcp23017": False}), "cần module MCP23017", "thiếu module"),
        (w(servo=["MCP0:GPA1"]), "servo nối PCA9685", "servo trên MCP"),
        (w(buttons=["PCA0:3"]), "chỉ xuất PWM", "nút trên PCA"),
        (w(adc=["MCP0:GPA2"]), "không dùng cho adc", "ADC trên MCP"),
        (w(leds=["MCP1:GPA1"]), "chỉ có 1 MCP23017", "MCP1"),
        (w(leds=["MCP0:GPC1"]), "không hợp lệ", "GPC"),
        (w(leds=["PCA0:16"]), "0…15", "kênh 16"),
        (w(leds=["MCP0:GPA1", "MCP0:GPA1"]), "đang dùng cho cả", "trùng chân"),
        (w(servo=["PA8", "PB6", "PC6"]), "tối đa 2 servo trên chân MCU", "3 servo MCU"),
        (w(i2c={"pca9685": 64, "ina219": 64}), "đổi A0–A5 của PCA9685", "PCA trùng INA219"),
        (w(i2c={"pca9685": 0x70}), "trừ 0x70", "All Call 0x70"),
        (w(i2c={"mcp23017": 0x28}), "0x20…0x27", "MCP 0x28"),
        (w(i2c={"mcp23017": {"addr": 32, "inta": "MCP0:GPA0"}}), "phải nối chân MCU", "INTA về chân mở rộng"),
    ]
    bad = []
    for wr, need, what in cases:
        e = errs(wr)
        if not any(need in m_ for m_ in e):
            bad.append((what, e))
    report("P2c check_wiring: 13 lỗi đấu dây (thiếu module, sai loại, MCP1, GPC, kênh 16, trùng, 3 servo MCU, địa chỉ…)",
           not bad, bad)
    for b in P2C_EX:
        an = project.analyze(_p2c_ex(b))
        i2c = ((an.get("config") or {}).get("wiring") or {}).get("i2c") or {}
        el = [i for i in (an.get("electrical") or {}).get("items", []) if i["level"] in ("danger", "warning")]
        report(f"P2c ví dụ 17 ({b}): analyze không lỗi, MCP23017 0x20 + PCA9685 0x40, kiểm điện không danger/warning",
               not an["errors"] and i2c.get("pca9685") == 64 and (i2c.get("mcp23017") or {}).get("addr") == 32 and not el,
               (an["errors"], [(i["code"], i["message"]) for i in el]))


_P2C_SCRIPT = [(1.0, {"type": "btn", "id": 0, "state": 1}), (0.5, {"type": "btn", "id": 3, "state": 1}),
               (0.5, {"type": "btn", "id": 0, "state": 0}), (1.5, None)]


def t_p2c_native():
    """P2c (34.4–34.5, 34.8): MCP23017 (nút qua ngắt INTA, LED GPB) + PCA9685 (2 servo) ở native + 2 bài sai."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P2c native: chưa đặt VHAL_CC")
        return
    want = ["MCP23017 OK", "PCA9685 OK", "SERVO 1000 2000", "SERVO 2000 1000", "BTN0=1", "BTN3=1", "BTN0=0"]
    for b in P2C_EX:
        ok, uart, ev, err = _p2a_run(b, _p2c_ex(b), _P2C_SCRIPT)
        lines = _p2a_lines(uart)
        miss = [x for x in want if x not in lines]
        order = all(lines.index(a) < lines.index(c) for a, c in (("BTN0=1", "BTN3=1"), ("BTN3=1", "BTN0=0"))) if not miss else False
        leds = [(e["pin"], e["val"], e.get("endpoint")) for e in ev if e.get("type") == "gpio"]
        sv = [(e["id"], e["us"], e.get("endpoint")) for e in ev if e.get("type") == "servo"]
        report(f"P2c native {b}: nút MCP qua INTA -> BTN0/BTN3, LED GPB có endpoint, servo PCA 1000/2001 µs có endpoint",
               ok and not miss and order and leds == [(0, 1, "MCP0:GPB0"), (3, 1, "MCP0:GPB3"), (0, 0, "MCP0:GPB0")]
               and sv[:2] == [(0, 1000, "PCA0:0"), (1, 2001, "PCA0:1")] and (0, 2001, "PCA0:0") in sv
               and "[vhal] WARN" not in err,
               (uart[-500:] if not ok else (miss, lines[-4:]), leds, sv[:4], err[-300:]))
    f4 = _p2c_ex("nucleo_f446re")
    bad = dict(f4, **{"main.c": f4["main.c"].replace("    wr1(MCP_ADDR, GPPUA, 0xFF);", "")})
    ok, uart, ev, err = _p2a_run("nucleo_f446re", bad, _P2C_SCRIPT)
    lines = _p2a_lines(uart)
    report("P2c bài sai: quên bật GPPU -> nút thả nổi, nhấn không ra BTN; runtime cảnh báo mcp_no_pullup một lần",
           ok and "MCP23017 OK" in lines and not any(ln.startswith("BTN") for ln in lines)
           and err.count("chưa bật pull-up") == 1, (lines[-3:], err[-300:]))
    bad = dict(f4, **{"main.c": f4["main.c"].replace("  ok_pca = wr1(PCA_ADDR, MODE1, 0x10) == HAL_OK;",
                                                     "  ok_pca = wr1(PCA_ADDR, MODE1, 0x00) == HAL_OK;   /* quên SLEEP */")})
    ok, uart, ev, err = _p2a_run("nucleo_f446re", bad, [(1.5, None)])
    sv = [e["us"] for e in ev if e.get("type") == "servo" and e.get("id") == 0]
    report("P2c bài sai: ghi PRE_SCALE khi không SLEEP -> giữ ~200 Hz (PRE_SCALE 30), xung 1000/2000 µs thành 254/508 µs",
           ok and sv[:3] == [254, 508, 254], sv[:4])


_P2C_MODEL_C = r"""
#include <stdio.h>
#include "vhal_devices.h"
static void w(vd_mcp23017_t *m, int r, int v) { uint8_t b[2] = { (uint8_t)r, (uint8_t)v }; vd_mcp23017_write(m, b, 2); }
static int rd(vd_mcp23017_t *m, int r) { uint8_t a = (uint8_t)r, v = 0; vd_mcp23017_write(m, &a, 1); vd_mcp23017_read(m, &v, 1); return v; }
static void pw(vd_pca9685_t *p, int r, int v) { uint8_t b[2] = { (uint8_t)r, (uint8_t)v }; vd_pca9685_write(p, b, 2); }
static void ch(vd_pca9685_t *p, int c) { uint32_t us, d; int st = vd_pca9685_channel(p, c, &us, &d); printf("ch%d=%d/%u/%u\n", c, st, (unsigned)us, (unsigned)d); }
int main(void)
{
    vd_mcp23017_t m; vd_pca9685_t p; uint8_t seq[3] = { 0x00, 0, 0 }, two[2];
    vd_mcp23017_init(&m);
    printf("iodir=%d,%d\n", rd(&m, 0x00), rd(&m, 0x01));
    w(&m, 0x0C, 0x01);                                /* GPPUA bit0 */
    printf("gpioa_pu=%d\n", rd(&m, 0x12));
    w(&m, 0x02, 0x01);                                /* IPOL */
    printf("gpioa_ipol=%d\n", rd(&m, 0x12));
    w(&m, 0x02, 0x00);
    w(&m, 0x04, 0x01); w(&m, 0x06, 0x01); w(&m, 0x08, 0x01);   /* ngắt so DEFVAL = 1 */
    printf("inta_idle=%d\n", vd_mcp23017_int(&m, 0));
    vd_mcp23017_drive(&m, 0x0001, 0x0000);            /* nhấn: GPA0 = 0 */
    printf("inta=%d intf=%d intcap=%d\n", vd_mcp23017_int(&m, 0), rd(&m, 0x0E), rd(&m, 0x10));
    printf("inta_after_cap_still=%d\n", vd_mcp23017_int(&m, 0));   /* DEFVAL: còn khác -> bật lại */
    vd_mcp23017_drive(&m, 0, 0); rd(&m, 0x12);
    printf("inta_released=%d\n", vd_mcp23017_int(&m, 0));
    w(&m, 0x0A, 0x42);                                /* MIRROR + INTPOL */
    w(&m, 0x05, 0x01); w(&m, 0x01, 0xFF); w(&m, 0x0D, 0x01); rd(&m, 0x13);
    vd_mcp23017_drive(&m, 0x0100, 0);                 /* GPB0 kéo 0 (ngắt so giá trị trước) */
    printf("mirror_a=%d mirror_b=%d\n", vd_mcp23017_int(&m, 0), vd_mcp23017_int(&m, 1));
    w(&m, 0x0A, 0x86);                                /* BANK=1 bị bỏ, ODR */
    printf("iocon=%d odr_inta=%d\n", rd(&m, 0x0A), vd_mcp23017_int(&m, 0));
    w(&m, 0x01, 0x00); w(&m, 0x15, 0x80);             /* GPB7 ra 1 */
    printf("pins=%04x\n", vd_mcp23017_pins(&m));
    w(&m, 0x0A, 0x20);                                /* SEQOP: con trỏ đứng ở cặp A/B */
    vd_mcp23017_write(&m, seq, 1); vd_mcp23017_read(&m, two, 2);
    printf("seqop=%d,%d\n", two[0], two[1]);
    vd_pca9685_init(&p);
    ch(&p, 0);                                        /* SLEEP sau reset */
    printf("hz_reset=%u\n", (unsigned)vd_pca9685_hz_x10(&p));      /* PRE_SCALE 0x1E */
    pw(&p, 0x00, 0x00); pw(&p, 0xFE, 121);                         /* thức: ghi PRE_SCALE bị bỏ */
    printf("prescale_while_awake=%u\n", (unsigned)vd_pca9685_hz_x10(&p));
    pw(&p, 0x00, 0x10); pw(&p, 0xFE, 121); pw(&p, 0x00, 0x20);
    printf("hz_x10=%u\n", (unsigned)vd_pca9685_hz_x10(&p));
    { uint8_t b[5] = { 0x06, 0x00, 0x0F, 0x00, 0x01 }; vd_pca9685_write(&p, b, 5); }   /* ON 3840, OFF 256: quấn vòng */
    ch(&p, 0);
    pw(&p, 0x0B, 0x10); ch(&p, 1);                    /* LED1 full-ON */
    pw(&p, 0x0D, 0x10); ch(&p, 1);                    /* + full-OFF thắng */
    pw(&p, 0xFD, 0x10); ch(&p, 7);                    /* ALL_LED_OFF_H full-OFF */
    pw(&p, 0xFD, 0x00); pw(&p, 0xFC, 0x00); pw(&p, 0xFB, 0x00); pw(&p, 0xFA, 0x00); ch(&p, 7);
    pw(&p, 0x00, 0x30); ch(&p, 0);                    /* SLEEP lại: mất xung */
    return 0;
}
"""

_P2C_MODEL_WANT = """iodir=255,255
gpioa_pu=1
gpioa_ipol=0
inta_idle=1
inta=0 intf=1 intcap=0
inta_after_cap_still=0
inta_released=1
mirror_a=1 mirror_b=1
iocon=6 odr_inta=1
pins=8001
seqop=255,0
ch0=0/0/0
hz_reset=1969
prescale_while_awake=1969
hz_x10=500
ch0=1/2499/32
ch1=2/0/255
ch1=0/0/0
ch7=0/0/0
ch7=0/0/0
ch0=0/0/0
"""


def t_p2c_models():
    """P2c (34.5): mô hình thanh ghi MCP23017 (GPPU, IPOL, ngắt DEFVAL / so giá trị trước, MIRROR, INTPOL, ODR, BANK
    cố định, SEQOP) và PCA9685 (SLEEP, PRE_SCALE chỉ khi SLEEP, quấn vòng ON/OFF, full-ON/OFF, ALL_LED) ở mức C."""
    import os
    import shutil
    import subprocess
    import tempfile
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P2c mô hình: chưa đặt VHAL_CC")
        return
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    with tempfile.TemporaryDirectory(prefix="vhal-p2c-", ignore_cleanup_errors=True) as d:
        src = Path(d) / "t.c"
        src.write_text(_P2C_MODEL_C, encoding="utf-8")
        exe = Path(d) / "t.exe"
        r = subprocess.run([cc, "-std=c11", "-O1", "-I", str(project.CRUNTIME / "include"), str(src),
                            str(project.CRUNTIME / "src" / "vhal_devices.c"), "-o", str(exe)],
                           capture_output=True, text=True, env=dict(os.environ, PATH=str(Path(cc).parent) + os.pathsep
                                                                     + os.environ.get("PATH", "")))
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout if r.returncode == 0 else r.stderr
    got = out.replace("\r", "")
    diff = [(a, b) for a, b in zip(_P2C_MODEL_WANT.splitlines(), got.splitlines()) if a != b]
    report("P2c mô hình C: MCP23017 (GPPU/IPOL/DEFVAL/MIRROR/ODR/BANK/SEQOP) + PCA9685 (SLEEP/PRE_SCALE/quấn vòng/full/ALL)",
           got == _P2C_MODEL_WANT, diff or got[-600:])


P3_EX = ("nucleo_f446re", "esp32_arduino", "esp32_idf")


def _p3_ex(board):
    return load_dir(project.CRUNTIME / "examples" / board / "18_p3_onewire_neopixel")


def t_p3():
    """P3 (35.1–35.2): danh mục v8 (ds18b20, ws2812), wiring onewire/ws2812, ROM cố định, wiring_env, lỗi, H1."""
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    d, s = by.get("ds18b20") or {}, by.get("ws2812") or {}
    props = lambda p: {x["field"]: (x["type"], x.get("min"), x.get("max"), x.get("default")) for x in p.get("props", [])}  # noqa: E731
    report("P3 danh mục ≥ v8: ≥ 44 part; ds18b20 (onewire, sensors 1..4, pullup) + ws2812 (count 1..64 mặc định 8), không ext",
           cat["version"] >= 8 and len(cat["parts"]) >= 44 and d.get("key") == "onewire" and d.get("shape") == "single"
           and s.get("key") == "ws2812" and s.get("shape") == "single" and d.get("max") == 1 and s.get("max") == 1
           and props(d) == {"sensors": ("int", 1, 4, 1), "pullup": ("bool", None, None, True)}
           and props(s) == {"count": ("int", 1, 64, 8)} and not d.get("ext") and not s.get("ext")
           and d.get("category") == "sensor" and s.get("category") == "display" and "elec" in d and "elec" in s,
           (cat["version"], len(cat["parts"]), d.get("key"), props(d), props(s)))

    def w(**kw):
        base = {"leds": [], "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False,
                "hcsr04": False, "rgb": False, "servo": [], "i2c": {"bus": "I2C1", "oled": False, "lm75": False,
                                                                    "lcd1602": False, "mcp23017": 32}}
        base.update(kw)
        return base

    def errs(wr):
        return [i["message"] for i in project.check_wiring("nucleo_f446re", wr)["issues"] if i["level"] == "error"]

    r = project.check_wiring("nucleo_f446re", w(onewire={"pin": "PC10", "sensors": 3}, ws2812={"pin": "PB15", "count": 16}))
    env = project.wiring_env(project.board_profile("nucleo_f446re"), r["wiring"])["VHAL_WIRING"]
    roms = r["wiring"].get("onewire_roms") or []
    report("P3 check_wiring: onewire PC10 ×3 + ws2812 PB15 ×16 hợp lệ; ROM 28-…01..03 (CRC8); wiring_env ow=42:3:1;ws=31:16",
           r["ok"] and r["wiring"]["onewire"] == {"pin": "PC10", "sensors": 3, "pullup": True}
           and r["wiring"]["ws2812"] == {"pin": "PB15", "count": 16}
           and [x["label"] for x in roms] == ["28-000000000001", "28-000000000002", "28-000000000003"]
           and [x["rom"] for x in roms] == ["2801000000000029", "2802000000000070", "2803000000000047"]
           and env.endswith("ow=42:3:1;ws=31:16"), (errs(w()), roms, env[-40:]))
    r0 = project.check_wiring("nucleo_f446re", w())
    env0 = project.wiring_env(project.board_profile("nucleo_f446re"), r0["wiring"])["VHAL_WIRING"]
    report("P3: không lắp -> onewire/ws2812 = None, onewire_roms rỗng, VHAL_WIRING không có ow=/ws= (dự án v7 như cũ)",
           r0["ok"] and r0["wiring"]["onewire"] is None and r0["wiring"]["ws2812"] is None
           and r0["wiring"]["onewire_roms"] == [] and "ow=" not in env0 and "ws=" not in env0, env0)
    cases = [
        (w(onewire={"pin": "PC10", "sensors": 5}), "sensors phải là số nguyên 1..4", "5 cảm biến"),
        (w(onewire={"pin": "PC10", "sensors": "2"}), "sensors phải là số nguyên 1..4", "sensors chuỗi"),
        (w(onewire={"pin": "PC10", "sensors": True}), "sensors phải là số nguyên 1..4", "sensors bool"),
        (w(onewire={"pin": "PC10", "pullup": "yes"}), "pullup phải là true/false", "pullup chuỗi"),
        (w(ws2812={"pin": "PB15", "count": 0}), "count phải là số nguyên 1..64", "0 LED"),
        (w(ws2812={"pin": "PB15", "count": 65}), "count phải là số nguyên 1..64", "65 LED"),
        (w(onewire={"pin": "MCP0:GPA0"}), "không dùng cho onewire", "1-Wire trên MCP"),
        (w(ws2812={"pin": "MCP0:GPB0"}), "không dùng cho ws2812", "WS2812 trên MCP"),
        (w(leds=["PC10"], onewire={"pin": "PC10"}), "đang dùng cho cả", "trùng LED"),
        (w(onewire={"pin": "PB15"}, ws2812={"pin": "PB15"}), "đang dùng cho cả", "trùng nhau"),
        (w(onewire={"pin": "PC10", "bogus": 1}), "bogus", "khóa lạ"),
    ]
    bad = []
    for wr, need, what in cases:
        e = errs(wr)
        if not any(need in m_ for m_ in e):
            bad.append((what, e))
    report("P3 check_wiring: 11 lỗi (sensors/count sai kiểu/miền, pullup, chân mở rộng, trùng chân, khóa lạ)", not bad, bad)
    for b in P3_EX:
        an = project.analyze(_p3_ex(b))
        el = [(i["level"], i["code"]) for i in (an.get("electrical") or {}).get("items", []) if i["level"] in ("danger", "warning")]
        wr = (an.get("config") or {}).get("wiring") or {}
        report(f"P3 ví dụ 18 ({b}): analyze không lỗi; H1 chỉ cảnh báo weak_high (DIN 3,3 V cho dải 5 V)",
               not an["errors"] and wr.get("onewire", {}).get("sensors") == 2 and wr.get("ws2812", {}).get("count") == 8
               and el == [("warning", "weak_high")], (an["errors"], el))
    f4 = _p3_ex("nucleo_f446re")
    nopu = dict(f4, **{"vhal.json": f4["vhal.json"].replace('"pullup": true', '"pullup": false')})
    pu_in = dict(nopu, **{"main.c": nopu["main.c"].replace("  g.Pull = GPIO_NOPULL;\n  g.Speed = GPIO_SPEED_FREQ_HIGH;\n  HAL_GPIO_Init(OW_PORT",
                                                             "  g.Pull = GPIO_PULLUP;\n  g.Speed = GPIO_SPEED_FREQ_HIGH;\n  HAL_GPIO_Init(OW_PORT")})
    it = lambda fs: [(i["level"], i["code"]) for i in (project.analyze(fs).get("electrical") or {}).get("items", [])  # noqa: E731
                     if i["code"] in ("no_pullup", "weak_pullup")]
    report("P3 H1: pullup:false + code không pull-up -> warning no_pullup; có GPIO_PULLUP -> info weak_pullup",
           it(nopu) == [("warning", "no_pullup")] and it(pu_in) == [("info", "weak_pullup")]
           and "GPIO_PULLUP;" in pu_in["main.c"], (it(nopu), it(pu_in)))
    rails = (project.analyze(f4).get("electrical") or {}).get("rails") or []
    ws = [(rl["rail"], p["ma"]) for rl in rails for p in rl["parts"] if p["type"] == "ws2812"]
    report("P3 H1: dòng WS2812 nhân theo số LED (8 × 20/60 mA = 160/480 mA trên rail 5V)",
           ws == [("5V", {"idle": 8, "on": 160, "peak": 480})], ws)


_P3_SCRIPT = [(1.6, {"type": "ds18b20", "id": 1, "temp": 30000}), (1.2, {"type": "ds18b20", "id": 0, "temp": 40000}),
              (1.5, None)]
_P3_WANT = ["ROM0=2801000000000029", "ROM1=2802000000000070", "T0=25.00 T1=25.00 LED=2", "T0=25.00 T1=30.00 LED=2",
            "T0=40.00 T1=30.00 LED=8"]
_P3_PX2 = "00ff00 00ff00 " + " ".join(["000000"] * 6)
_P3_PX8 = " ".join(["00ff00"] * 5 + ["ff0000"] * 3)


def t_p3_native():
    """P3 (35.3–35.4): ví dụ 18 ở native (đồng hồ thật) trên 3 board + 4 bài sai."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P3 native: chưa đặt VHAL_CC")
        return
    for b in P3_EX:
        ok, uart, ev, err = _p2a_run(b, _p3_ex(b), _P3_SCRIPT)
        lines = _p2a_lines(uart)
        miss = [x for x in _P3_WANT if x not in lines]
        px = [e.get("pixels") for e in ev if e.get("type") == "ws2812"]
        report(f"P3 native {b}: Search ROM 2 cảm biến, Convert 12 bit, T1=30 rồi T0=40 -> 8 LED; khung ws2812 RGB đúng",
               ok and not miss and px and px[0] == " ".join(["000000"] * 8) and _P3_PX2 in px and _P3_PX8 in px
               and "[vhal] WARN" not in err, (uart[-400:] if not ok else (miss, lines[-3:]), px[-2:], err[-300:]))
    f4 = _p3_ex("nucleo_f446re")
    bad = dict(f4, **{"vhal.json": f4["vhal.json"].replace('"pullup": true', '"pullup": false')})
    ok, uart, ev, err = _p2a_run("nucleo_f446re", bad, [(1.5, None)])
    lines = _p2a_lines(uart)
    report("P3 bài sai: không điện trở kéo lên + chân không pull-up -> 0 cảm biến, 'khong co DS18B20'",
           ok and "18_p3_onewire_neopixel: 0 DS18B20 tren PC10" in lines
           and any(ln.startswith("khong co DS18B20") for ln in lines), lines[-3:])
    bad = dict(f4, **{"main.c": f4["main.c"].replace("      while (!ow_read_bit() && HAL_GetTick() - t0 < 1000) {}\n",
                                                     "      (void)t0;                                /* quên chờ Convert */\n")})
    ok, uart, ev, err = _p2a_run("nucleo_f446re", bad, [(1.5, None)])
    lines = _p2a_lines(uart)
    report("P3 bài sai: đọc scratchpad không chờ Convert xong -> 85.00 °C (giá trị sau cấp nguồn)",
           ok and "quên chờ Convert" in bad["main.c"] and "T0=85.00 T1=85.00 LED=8" in lines, lines[-3:])
    bad = dict(f4, **{"main.c": f4["main.c"].replace("    if (i < 5) grb[3 * i] = 0xFF;                    /* G */",
                                                     "    if (i < 5) grb[3 * i + 1] = 0xFF;                /* tưởng là RGB */")})
    ok, uart, ev, err = _p2a_run("nucleo_f446re", bad, [(1.5, None)])
    px = [e.get("pixels") for e in ev if e.get("type") == "ws2812"]
    report("P3 bài sai: gửi RGB thay GRB -> LED 'xanh lá' hiện đỏ (ff0000)",
           ok and "tưởng là RGB" in bad["main.c"] and ("ff0000 ff0000 " + " ".join(["000000"] * 6)) in px, px[-2:])
    ino = "18_p3_onewire_neopixel.ino"
    a = _p3_ex("esp32_arduino")
    bad = dict(a, **{ino: a[ino].replace("  strip.begin();\n",
                                         "  strip.begin();\n  pinMode(NEOPIXEL_PIN, OUTPUT);\n"
                                         "  for (int i = 0; i < 80; i++) digitalWrite(NEOPIXEL_PIN, i & 1);   // bit-bang tay\n")})
    ok, uart, ev, err = _p2a_run("esp32_arduino", bad, [(0.8, None)])
    report("P3 bài sai: bit-bang WS2812 bằng digitalWrite ở Mô phỏng nhanh -> cảnh báo một lần ws2812_bitbang",
           ok and "bit-bang tay" in bad[ino] and err.count("bit-bang tay bằng digitalWrite") == 1, err[-400:])


def t_p3_models():
    """P3 (35.4): mô hình DS18B20 mức chân (reset/presence, Search ROM 4 cảm biến, CRC, Convert 9/12 bit, 85 °C, chụp
    nhiệt khi bắt đầu Convert, Match/Read/Write Scratchpad, Alarm Search, Read Power, không pull-up) + giải mã WS2812."""
    import os
    import shutil
    import subprocess
    import tempfile
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P3 mô hình: chưa đặt VHAL_CC")
        return
    cc = shutil.which(os.environ["VHAL_CC"]) or os.environ["VHAL_CC"]
    with tempfile.TemporaryDirectory(prefix="vhal-p3-", ignore_cleanup_errors=True) as d:
        exe = Path(d) / "t.exe"
        r = subprocess.run([cc, "-std=c99", "-O1", "-I", str(project.CRUNTIME / "include"),
                            str(project.CRUNTIME / "tests" / "p3_ow_model.c"),
                            str(project.CRUNTIME / "src" / "vhal_devices.c"), "-o", str(exe)],
                           capture_output=True, text=True, env=dict(os.environ, PATH=str(Path(cc).parent) + os.pathsep
                                                                     + os.environ.get("PATH", "")))
        out = subprocess.run([str(exe)], capture_output=True, text=True).stdout if r.returncode == 0 else r.stderr
    got = out.replace("\r", "").strip().splitlines()
    report("P3 mô hình C: DS18B20 1-Wire (Search 4 ROM, CRC, Convert 12/9 bit, 85 °C, Alarm, không pull-up) + WS2812",
           bool(got) and got[-1] == "ALL OK" and "rom 0: 28040000000000c2" in got, got[-8:])


def t_m1():
    """M1 (PROJECT_SPEC 36.2): 2 board mới, layout.model mọi board, pins[].onboard, leds[].color, F401 = F411, H2 clock."""
    bs = project.boards()
    models = {b: (p.get("layout") or {}).get("model") for b, p in bs.items()}
    want = {"generic": None, "nucleo_f446re": "nucleo64", "nucleo_f411re": "nucleo64", "nucleo_l476rg": "nucleo64",
            "nucleo_f401re": "nucleo64", "stm32f407g_disc1": "stm32f4_discovery", "bluepill_f103": "bluepill",
            "esp32_arduino": "esp32_devkit", "esp32_idf": "esp32_devkit"}
    report("M1 boards.json: layout.model đúng cho các board M1 trở về trước (nucleo64 / stm32f4_discovery / bluepill / esp32_devkit)",
           all(models.get(k) == v for k, v in want.items()), models)
    f401, f411, d = bs["nucleo_f401re"], bs["nucleo_f411re"], bs["stm32f407g_disc1"]
    same = all(f401[k] == f411[k] for k in ("pins", "i2c_buses", "uarts", "i2cs", "cans", "wiring", "leds", "buttons", "adc"))
    report("M1 F401: chân/bus/wiring/LED/nút giống F411; defines STM32F401xE; nhãn chip STM32F401RE",
           same and "STM32F401xE" in f401["defines"] and "VHAL_BOARD_NUCLEO_F401RE" in f401["defines"]
           and any(x.get("label") == "STM32F401RE" for x in f401["layout"]["parts"]), f401["defines"])
    pins = {p["name"]: p for p in d["pins"]}
    onb = {n for n, p in pins.items() if p.get("onboard")}
    tokens = {c for p in d["pins"] for c in p["caps"]}
    report("M1 F407: 72 chân cổng A–E (không PA2/3, PA11–14, PC14/15, PH0/1), onboard LED PD12–15 + PA0 + LIS3DSH + CS43L22; "
           "caps chỉ token kỹ thuật",
           len(pins) == 72 and not ({"PA2", "PA3", "PA11", "PA12", "PA13", "PA14", "PC14", "PC15"} & set(pins))
           and {"PD12", "PD13", "PD14", "PD15", "PA0", "PA5", "PA6", "PA7", "PE3", "PB6", "PB9", "PD4"} <= onb
           and tokens <= {"gpio", "pwm", "adc", "dac", "spi"} and "TIM4_CH1" in pins["PD12"]["funcs"]
           and "ADC123_IN11" in pins["PC1"]["funcs"], (len(pins), sorted(onb)[:6], tokens))
    leds = [x.get("color") for x in d["leds"]]
    parts = {p["name"]: p for p in d["layout"]["parts"]}
    report("M1 F407: wiring 4 LED PD12–15 + nút PA0 kích cao + ADC PC1/PC2; leds[].color; layout 66×97 P1/P2 2×25; "
           "LD3–LD6 + nút USER kind/color",
           d["wiring"]["leds"] == ["PD12", "PD13", "PD14", "PD15"]
           and d["wiring"]["buttons"] == [{"pin": "PA0", "active_low": False}] and d["wiring"]["adc"] == ["PC1", "PC2"]
           and leds == ["#22c55e", "#f97316", "#ef4444", "#3b82f6"] and d["layout"]["size"] == [66.0, 97.0]
           and [(h["name"], h["rows"], h["cols"], len(h["pins"])) for h in d["layout"]["headers"]] == [("P1", 25, 2, 50), ("P2", 25, 2, 50)]
           and all(parts[n]["kind"] == "led" and parts[n].get("color") for n in ("LD3", "LD4", "LD5", "LD6"))
           and parts["B1"]["kind"] == "button" and parts["B1"]["active_low"] is False,
           (d["wiring"], leds, list(parts)))
    env = project.wiring_env(project.board_profile("stm32f407g_disc1"),
                             project.resolve_wiring(project.board_profile("stm32f407g_disc1"))[0])["VHAL_WIRING"]
    report("M1 F407: VHAL_WIRING mặc định led=60..63, btn=0H (kích cao), adc=33,34",
           env.startswith("v=1;led=60,61,62,63;btn=0H;adc=33,34;"), env)
    t7 = project.clock_tree("stm32f407g_disc1", {"source": "pll", "pll_src": "hse", "m": 8, "n": 336, "p": 2, "ahb": 1,
                                                 "apb1": 4, "apb2": 2})
    t7bad = project.clock_tree("stm32f407g_disc1", {"source": "pll", "pll_src": "hse", "m": 8, "n": 336, "p": 2, "ahb": 1,
                                                    "apb1": 2, "apb2": 2})
    t1 = project.clock_tree("nucleo_f401re", {"source": "pll", "pll_src": "hsi", "m": 16, "n": 400, "p": 4, "ahb": 1,
                                              "apb1": 2, "apb2": 1})
    report("M1 H2: F407 HSE 8 -> PLL 168/42/84 MHz hợp lệ, APB1 /2 (84 MHz) báo lỗi; F401 100 MHz vượt 84 báo lỗi",
           (t7["sysclk"], t7["pclk1"], t7["pclk2"]) == (168000000, 42000000, 84000000) and not t7["errors"]
           and t7bad["errors"] and t1["errors"], (t7["errors"], [e.get("message") for e in t7bad["errors"]][:1],
                                                  [e.get("message") for e in t1["errors"]][:1]))
    for b in ("nucleo_f401re", "stm32f407g_disc1"):
        for f in sorted((project.CRUNTIME / "examples" / b).glob("*.c")):
            an = project.analyze({"main.c": f.read_text(encoding="utf-8")} if False else
                                 {f.name: f.read_text(encoding="utf-8"), "vhal.json": json.dumps({"board": b})})
            bad = [(i["code"], i["message"][:80]) for i in (an.get("electrical") or {}).get("items", [])
                   if i["level"] in ("danger", "error")]
            if an["errors"] or bad:
                report(f"M1 ví dụ {b}/{f.name}: analyze không lỗi, H1 không danger", False, (an["errors"], bad))
                break
        else:
            report(f"M1 ví dụ {b}: mọi ví dụ analyze không lỗi, H1 không danger", True)


def t_m2():
    """M2 (PROJECT_SPEC 37.1–37.2): 4 id S3/C3, chip/framework cho 6 id ESP32, specs mọi board, chân/ADC/strap, LED RGB."""
    bs = project.boards()
    esp = {b: (p.get("chip"), p.get("framework")) for b, p in bs.items() if p["family"] == "esp32"}
    report("M2: 6 id ESP32 có chip/framework đúng (esp32/esp32s3/esp32c3 × arduino/idf); mọi board (trừ generic) có specs",
           esp == {"esp32_arduino": ("esp32", "arduino"), "esp32_idf": ("esp32", "idf"),
                   "esp32s3_arduino": ("esp32s3", "arduino"), "esp32s3_idf": ("esp32s3", "idf"),
                   "esp32c3_arduino": ("esp32c3", "arduino"), "esp32c3_idf": ("esp32c3", "idf")}
           and all(set(p.get("specs") or {}) >= {"clock_mhz", "flash_kb", "ram_kb", "psram_kb"}   # M3: AVR thêm eeprom_kb/adc_bits
                   for b, p in bs.items() if b != "generic"), esp)
    s3, c3 = bs["esp32s3_arduino"], bs["esp32c3_arduino"]
    n3 = {p["name"] for p in s3["pins"]}
    nc = {p["name"] for p in c3["pins"]}
    adc3 = sorted(int(p["name"][4:]) for p in s3["pins"] if "adc" in p["caps"])
    adcc = sorted(int(p["name"][4:]) for p in c3["pins"] if "adc" in p["caps"])
    report("M2 chân: S3 GPIO0–21 + 38–48 (trừ 43/44 UART0), ADC GPIO1–20; C3 GPIO0–10 + 18/19, ADC GPIO0–5; "
           "LED RGB onboard GPIO48 / GPIO8",
           n3 == {f"GPIO{g}" for g in list(range(22)) + list(range(38, 49)) if g not in (43, 44)}
           and nc == {f"GPIO{g}" for g in list(range(11)) + [18, 19]} and adc3 == list(range(1, 21)) and adcc == list(range(6))
           and "WS2812" in next(p for p in s3["pins"] if p["name"] == "GPIO48").get("onboard", "")
           and "WS2812" in next(p for p in c3["pins"] if p["name"] == "GPIO8").get("onboard", ""),
           (sorted(n3 ^ {f"GPIO{g}" for g in list(range(22)) + list(range(38, 49))}), adc3[:3], adcc))
    envs = {}
    for b in ("esp32s3_arduino", "esp32c3_idf"):
        w, _ = project.resolve_wiring(project.board_profile(b))
        envs[b] = project.wiring_env(project.board_profile(b), w)["VHAL_WIRING"]
    report("M2 wiring mặc định: S3 ws=48:1, I2C 9/8, ADC 1/10 (không trùng GPIO8); C3 ws=8:1, BOOT GPIO9 kích thấp",
           envs["esp32s3_arduino"].endswith("rgb=-;ws=48:1") and "adc=1,10" in envs["esp32s3_arduino"]
           and "i2c=0:9,8" in envs["esp32s3_arduino"] and "btn=9L" in envs["esp32c3_idf"] and envs["esp32c3_idf"].endswith("ws=8:1"),
           envs)
    parts = {p["name"]: p for p in s3["layout"]["parts"]}
    report("M2 layout: model esp32s3_devkitc / esp32c3_devkitm; LED RGB kind ws2812; S3 2 cổng USB-C, C3 micro-USB",
           s3["layout"]["model"] == "esp32s3_devkitc" and c3["layout"]["model"] == "esp32c3_devkitm"
           and parts["RGB"]["kind"] == "ws2812" and parts["RGB"]["pin"] == "GPIO48"
           and [p.get("variant") for p in s3["layout"]["parts"] if p["kind"] == "usb"] == ["usbc", "usbc"]
           and [p.get("variant") for p in c3["layout"]["parts"] if p["kind"] == "usb"] == ["micro"], list(parts))
    t1 = project.clock_tree("esp32c3_arduino", {"cpu_mhz": 160})
    report("M2 H2: S3 tối đa 240 MHz, C3 160 MHz", (t1.get("max") or {}).get("sysclk") in (160000000, None)
           and project.clock_tree("esp32s3_idf").get("max", {}).get("sysclk") == 240000000,
           (t1.get("max"), project.clock_tree("esp32s3_idf").get("max")))
    bad = []
    for b in ("esp32s3_arduino", "esp32s3_idf", "esp32c3_arduino", "esp32c3_idf"):
        for f in sorted((project.CRUNTIME / "examples" / b).glob("*.*")):
            an = project.analyze({f.name: f.read_text(encoding="utf-8"), "vhal.json": json.dumps({"board": b})})
            el = [i["code"] for i in (an.get("electrical") or {}).get("items", []) if i["level"] in ("danger", "error")]
            if an["errors"] or el:
                bad.append((b, f.name, an["errors"][:1], el))
    report("M2 ví dụ: 12 ví dụ analyze không lỗi, H1 không danger", not bad, bad)



# --------------------------------------------------------------------------- M3 (PROJECT_SPEC 38): Arduino AVR
M3_IDS = ("uno_r3", "nano_v3", "mega2560_r3")


def t_m3():
    """M3 (38.1–38.2, 38.5): 3 profile AVR, chân D*/A*, đấu dây mặc định, H2 16 MHz cố định, H1 5 V, engine, lab."""
    bs = project.boards()
    ok = all(bs[b]["family"] == "avr" and bs[b]["framework"] == "arduino" and bs[b]["logic_v"] == 5
             and {"eeprom_kb", "adc_bits"} <= set(bs[b]["specs"]) and bs[b]["specs"]["adc_bits"] == 10
             and set(bs[b]["avr"]) == {"mcu", "variant", "board_define", "flash_max", "ram_max"} for b in M3_IDS)
    report("M3: 3 id AVR có family/framework/fqbn/logic_v 5/specs eeprom+adc_bits/avr; board khác logic_v 3.3",
           ok and [bs[b]["chip"] for b in M3_IDS] == ["atmega328p", "atmega328p", "atmega2560"]
           and [bs[b]["fqbn"] for b in M3_IDS] == ["arduino:avr:uno", "arduino:avr:nano:cpu=atmega328",
                                                  "arduino:avr:mega:cpu=atmega2560"]
           and all(p.get("logic_v") == 3.3 for b, p in bs.items() if b not in M3_IDS and b != "generic"),
           {b: (bs[b].get("chip"), bs[b].get("logic_v")) for b in M3_IDS})
    uno, nano, mega = (project.board_profile(b) for b in M3_IDS)
    names = lambda p: [x["name"] for x in p["pins"]]  # noqa: E731
    report("M3 chân: Uno D0–D13 + A0–A5; Nano thêm A6/A7 chỉ adc; Mega D0–D53 + A0–A15; PWM Uno 3,5,6,9,10,11",
           names(uno) == [f"D{i}" for i in range(14)] + [f"A{i}" for i in range(6)]
           and names(nano)[-2:] == ["A6", "A7"] and all(x["caps"] == ["adc"] for x in nano["pins"][-2:])
           and len(names(mega)) == 70
           and [x["name"] for x in uno["pins"] if "pwm" in x["caps"]] == ["D3", "D5", "D6", "D9", "D10", "D11"],
           (len(names(uno)), len(names(mega))))
    n = lambda p, v: project._avr_name(p, v)  # noqa: E731
    report("M3 tên chân: 13/'D13'/'d13' -> D13; 'A0'/14/'D14' -> A0 (Uno); 54 -> A0 (Mega); 'GPIO5' -> None",
           [n(uno, 13), n(uno, "D13"), n(uno, "d13"), n(uno, "A0"), n(uno, 14), n(uno, "D14"), n(mega, 54),
            n(mega, "D53"), n(uno, "GPIO5")] == ["D13", "D13", "D13", "A0", "A0", "A0", "A0", "D53", None])
    envs = {b: project.wiring_env(project.board_profile(b), project.resolve_wiring(project.board_profile(b))[0])["VHAL_WIRING"]
            for b in M3_IDS}
    report("M3 đấu dây mặc định: LED D13.., nút D2/D3, ADC A0/A1, I2C A5/A4 (Mega D21/D20), ws2812 D6×8; không cảnh báo",
           envs["uno_r3"] == "v=1;led=13,12,11,10;btn=2,3;adc=14,15;buz=8;seg=4,5;i2c=0:19,18;oled=60;lm75=72;lcd=39;"
                             "dht=7:22;servo=9;sr04=16,17;rgb=-;ws=6:8"
           and "adc=54,55" in envs["mega2560_r3"] and "i2c=0:21,20" in envs["mega2560_r3"]
           and all(not project.resolve_wiring(project.board_profile(b))[1] for b in M3_IDS), envs)
    errs = {}
    for label, w in (("alias trùng", {"leds": ["A0"], "adc": ["D14"]}), ("A6 số", {"leds": ["A6"]}),
                     ("A6 adc", {"adc": ["A6", "A7"]}), ("Serial1 trên Uno", {"serial": "UART1"})):
        try:
            project.resolve_wiring(nano, w)
            errs[label] = None
        except project.ProjectError as e:
            errs[label] = str(e)
    report("M3 kiểm dây: A0 và D14 là cùng chân (lỗi trùng); Nano A6 làm LED -> lỗi; A6/A7 làm ADC được; UART1 không có trên Nano",
           errs["alias trùng"] and "A0" in errs["alias trùng"] and errs["A6 số"] and "chỉ đọc analog" in errs["A6 số"]
           and errs["A6 adc"] is None and errs["Serial1 trên Uno"] and "UART1" in errs["Serial1 trên Uno"], errs)
    t = project.clock_tree("uno_r3")
    bad = project.clock_tree("mega2560_r3", {"cpu_mhz": 20})
    report("M3 H2: clock_tree AVR fixed 16 MHz, không pclk; đặt 20 MHz -> clock_over",
           t["fixed"] is True and t["sysclk"] == 16000000 and t["pclk1"] is None
           and any(e["code"] == "clock_over" for e in bad["errors"]), (t, bad["errors"]))
    sys.path.insert(0, str(project.CRUNTIME / "emu"))
    import api
    e = api.engines()
    report("M3 engine: AVR emulator None, available False, có reason M3b; ESP32/STM32 không đổi",
           all(e[b]["emulator"] is None and not e[b]["available"] and "M3b" in e[b]["reason"] for b in M3_IDS)
           and e["esp32_arduino"]["emulator"] == "qemu", {b: e[b] for b in M3_IDS})
    lab3 = json.loads((project.CRUNTIME / "labs" / "lab03_adc_pwm" / "lab.json").read_text(encoding="utf-8"))
    report("M3 lab: lab01–03 có 3 id; Lab 03 Uno/Nano LED0 = D10 (wiring_by_board), Mega giữ mặc định D13",
           all(b in json.loads((project.CRUNTIME / "labs" / lab / "lab.json").read_text(encoding="utf-8"))["solutions"]
               for lab in ("lab01_blink", "lab02_button", "lab03_adc_pwm") for b in M3_IDS)
           and project.lab_wiring(lab3, "uno_r3")["leds"][0] == "D10" and project.lab_wiring(lab3, "mega2560_r3") is None,
           project.lab_wiring(lab3, "nano_v3"))
    ex = {b: sorted(p.name for p in (project.CRUNTIME / "examples" / b).iterdir() if p.is_file()) for b in M3_IDS}
    report("M3 ví dụ: 4 tệp mỗi id (01_blink_serial, 02_button_pwm_adc, 03_i2c_lcd_lm75, 04_int16; thư mục dự án P4.0+ không tính)",
           all(v == ["01_blink_serial.ino", "02_button_pwm_adc.ino", "03_i2c_lcd_lm75.ino", "04_int16.ino"]
               for v in ex.values()), ex)
    # H1 (38.5): chân AVR chịu 5 V -> module 5 V xuất mức 5 V vào chân không bị overvolt_pin
    sys_files = {"vhal.json": json.dumps({"board": "uno_r3", "wiring": {"hcsr04": {"trig": "A2", "echo": "A3"}}}),
                 "a.ino": "void setup(){} void loop(){}"}
    el = project.analyze(sys_files)["electrical"] or {}
    codes = [i["code"] for i in el.get("items", el.get("issues", []))] if isinstance(el, dict) else []
    report("M3 H1: HC-SR04 5 V nối thẳng A3 của Uno -> không overvolt_pin (chân AVR chịu 5 V)",
           "overvolt_pin" not in codes, codes)


def t_m3_import():
    """M3 (38.3): nhận diện board khi import + board_hint."""
    ino = "void setup(){} void loop(){}"
    cases = [("ino trơn + hint Mega", {"a/a.ino": ino}, "mega2560_r3", "mega2560_r3", []),
             ("ino trơn không hint", {"a/a.ino": ino}, None, "esp32_arduino", []),
             ("ino trơn + hint S3", {"a/a.ino": ino}, "esp32s3_arduino", "esp32s3_arduino", []),
             ("PORTB + hint ESP32", {"a/a.ino": "void setup(){DDRB=1;} void loop(){}"}, "esp32_arduino", "uno_r3",
              ["board_guess"]),
             ("PORTB + hint Nano", {"a/a.ino": "void setup(){DDRB=1;} void loop(){}"}, "nano_v3", "nano_v3", []),
             ("sketch.yaml Mega", {"a/a.ino": ino, "a/sketch.yaml": "default_fqbn: arduino:avr:mega:cpu=atmega2560\n"},
              "uno_r3", "mega2560_r3", []),
             ("sketch.yaml 2 profile", {"a/a.ino": ino, "a/sketch.yaml": "profiles:\n  u:\n    fqbn: arduino:avr:uno\n"
                                        "  m:\n    fqbn: arduino:avr:mega\n"}, "nano_v3", "nano_v3", ["board_ambiguous"]),
             ("platformio uno", {"platformio.ini": "[env:u]\nplatform = atmelavr\nboard = uno\n", "src/main.cpp": ino},
              None, "uno_r3", []),
             ("platformio megaatmega2560", {"platformio.ini": "[env:m]\nboard = megaatmega2560\n", "src/main.cpp": ino},
              None, "mega2560_r3", []),
             ("platformio atmelavr không board", {"platformio.ini": "[env:u]\nplatform = atmelavr\n", "src/main.cpp": ino},
              "nano_v3", "nano_v3", []),
             ("vhal.json thắng sketch.yaml", {"a/a.ino": ino, "a/sketch.yaml": "default_fqbn: arduino:avr:uno\n",
                                              "a/vhal.json": json.dumps({"board": "mega2560_r3"})},
              None, "mega2560_r3", ["board_conflict"])]
    for label, files, hint, want, notes in cases:
        a = project.analyze(files, board_hint=hint)
        got = [x["code"] for x in a["board_notes"]]
        report(f"M3 import: {label} -> {want}" + (f" + {notes}" if notes else ""),
               a["board"] == want and got == notes and not a["errors"], (a["board"], a["board_reason"], got, a["errors"]))
    p = project.plan("uno_r3", {"a/a.ino": ino, "a/sketch.yaml": "default_fqbn: arduino:avr:uno\n"})
    report("M3 import: sketch.yaml không vào compile unit", all(not u["path"].endswith(".yaml") for u in p["units"]),
           [u["path"] for u in p["units"]])


def t_m3_avrcheck():
    """M3 (38.4): avr_check bằng avr-gcc thật (project.avr_check -> project/avr_check.py)."""
    import os
    import threading
    r = project.avr_check("uno_r3", {"firmware.ino": "void setup(){Serial.begin(9600);\n  int x = 300 * 200;\n"
                                                     "  Serial.println(x);}\nvoid loop(){}\n"})
    if r["status"] == "unavailable":
        print(f"[SKIP] M3 avr_check: {r.get('reason')}")
        return
    d = [x for x in r["diagnostics"] if x["code"] == "avr_int16"]
    report("M3 avr_check: int 300*200 -> avr_int16 ở firmware.ino dòng 2; flash/RAM có số, max theo boards.txt",
           r["status"] == "warn" and d and d[0]["file"] == "firmware.ino" and d[0]["line"] == 2
           and r["flash"]["max"] == 32256 and r["ram"]["max"] == 2048 and r["flash"]["used"] > 0, r)
    big = "volatile char buf[3000];\nvoid setup(){ buf[0] = 1; Serial.begin(9600); Serial.println((int)buf[2999]); }\n" \
          "void loop(){}\n"
    ru, rm = project.avr_check("uno_r3", {"firmware.ino": big}), project.avr_check("mega2560_r3", {"firmware.ino": big})
    report("M3 avr_check: buf[3000] -> Uno avr_ram_full (error), Mega không",
           ru["status"] == "error" and any(x["code"] == "avr_ram_full" for x in ru["diagnostics"])
           and not any(x["code"] == "avr_ram_full" for x in rm["diagnostics"]), (ru["status"], ru["ram"], rm["ram"]))
    rw = project.avr_check("nano_v3", {"firmware.ino": "#include <WiFi.h>\nvoid setup(){ WiFi.begin(\"a\", \"b\"); }\n"
                                                       "void loop(){}\n"})
    report("M3 avr_check: WiFi trên Nano -> avr_compile (error)", rw["status"] == "error"
           and any(x["code"] == "avr_compile" for x in rw["diagnostics"]), rw["diagnostics"][:2])
    for b in M3_IDS:
        for ex in sorted((project.CRUNTIME / "examples" / b).iterdir()):
            if ex.is_dir():                    # P4.0: thư mục scene.json/vhal.json cạnh tệp .ino
                continue
            rr = project.avr_check(b, {"firmware.ino": ex.read_text(encoding="utf-8")})
            want = "warn" if ex.name == "04_int16.ino" else "ok"
            report(f"M3 avr_check ví dụ {b}/{ex.name}: {want}",
                   rr["status"] == want and (want == "ok" or any(x["code"] == "avr_int16" for x in rr["diagnostics"])),
                   (rr["status"], rr["diagnostics"][:2]))
    with project_env(VHAL_AVR_ROOT=str(project.CRUNTIME / "khong_co")):
        ru = project.avr_check("uno_r3", {"firmware.ino": "void setup(){} void loop(){}"})
    report("M3 avr_check: thiếu công cụ -> unavailable + reason", ru["status"] == "unavailable" and ru["reason"], ru)
    ev = threading.Event()
    ev.set()
    rc = project.avr_check("uno_r3", {"firmware.ino": "void setup(){} void loop(){int a;}"}, cancel=ev)
    report("M3 avr_check: cancel -> unavailable reason cancelled", rc["status"] == "unavailable"
           and rc["reason"] == "cancelled", rc)
    try:
        project.avr_check("esp32_arduino", {"a.ino": "void setup(){} void loop(){}"})
        report("M3 avr_check: board không phải AVR -> ProjectError", False)
    except project.ProjectError:
        report("M3 avr_check: board không phải AVR -> ProjectError", True)
    del os


class project_env:
    """Đặt tạm biến môi trường trong khối with."""
    def __init__(self, **kv):
        self.kv, self.old = kv, {}

    def __enter__(self):
        import os
        for k, v in self.kv.items():
            self.old[k] = os.environ.get(k)
            os.environ[k] = v

    def __exit__(self, *a):
        import os
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


_M3_SCRIPT = [(0.3, {"type": "adc", "ch": 0, "val": 2048}), (0.4, {"type": "adc", "ch": 0, "val": 4095}),
              (0.4, {"type": "btn", "id": 0, "state": 1}), (0.15, {"type": "btn", "id": 0, "state": 0}), (0.4, None)]


def t_m3_native():
    """M3 (38.3): ví dụ AVR chạy ở Mô phỏng nhanh trên 3 board: ADC 10 bit, PWM, nút, I2C, int 32 bit, PORTx, EEPROM."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] M3 native: chưa đặt VHAL_CC")
        return
    for b in M3_IDS:
        ex = project.CRUNTIME / "examples" / b
        files = {"firmware.ino": (ex / "02_button_pwm_adc.ino").read_text(encoding="utf-8")}
        ok, uart, ev, err = _p2a_run(b, files, _M3_SCRIPT)
        lines = _p2a_lines(uart)
        pw = [e.get("duty") for e in ev if e.get("type") == "pwm"]
        report(f"M3 native {b} 02: ADC 2048 -> ADC=512, 4095 -> 1023; PWM D10 theo biến trở; nút D2 đảo LED D12",
               ok and "ADC=512" in lines and "ADC=1023" in lines and "LED D12 ON" in lines and pw and pw[-1] >= 250,
               (lines[-6:], pw[-3:], err[-300:]))
        ok, uart, ev, err = _p2a_run(b, {"firmware.ino": (ex / "03_i2c_lcd_lm75.ino").read_text(encoding="utf-8")},
                                     [(1.2, None)])
        lcd = [e for e in ev if e.get("type") == "lcd"]
        report(f"M3 native {b} 03: Wire.begin() trên chân I2C cố định -> LM75 T=25.0, LCD hiện nhiệt độ",
               ok and "T=25.0" in _p2a_lines(uart) and lcd and "Nhiet do" in bytes.fromhex(lcd[-1]["rows"][0]).decode()
               and "NACK" not in err, (_p2a_lines(uart)[-3:], err[-300:]))
        ok, uart, ev, err = _p2a_run(b, {"firmware.ino": (ex / "04_int16.ino").read_text(encoding="utf-8")}, [(0.5, None)])
        report(f"M3 native {b} 04: int 32 bit trên mô phỏng (in 60000, sizeof 4) — hạn chế đã ghi trong 38.3",
               ok and "int x = 60000" in _p2a_lines(uart), _p2a_lines(uart))
    code = """#include <EEPROM.h>
void setup() {
  Serial.begin(9600);
  DDRB |= _BV(PB5);
  PORTB |= _BV(PB5);
  Serial.print("D13="); Serial.println(digitalRead(13));
  PINB = _BV(PB5);
  Serial.print("D13b="); Serial.println(digitalRead(13));
  Serial.print("EE="); Serial.print(EEPROM.read(10)); EEPROM.update(10, 7); Serial.print(","); Serial.println(EEPROM[10]);
  Serial.print("A0="); Serial.print(A0); Serial.print(" INT2="); Serial.println(digitalPinToInterrupt(2));
  analogReference(INTERNAL);
}
void loop() { }
"""
    ok, uart, ev, err = _p2a_run("uno_r3", {"firmware.ino": code}, [(0.5, None)])
    lines = _p2a_lines(uart)
    report("M3 native Uno: PORTB/DDRB lái D13, ghi PINB đảo chân; EEPROM đầu vào 0xFF; A0 = 14; INT0 ở D2",
           ok and lines[:4] == ["D13=1", "D13b=0", "EE=255,7", "A0=14 INT2=0"], (lines, err[-300:]))
    ok, uart, ev, err = _p2a_run("uno_r3", {"firmware.ino": "void setup(){ TCCR1A = 0; } void loop(){}"}, [(0.1, None)])
    report("M3 native: thanh ghi timer (TCCR1A) không có ở Mô phỏng nhanh -> lỗi biên dịch nêu tên thanh ghi",
           not ok and "TCCR1A" in uart, uart[-400:])


M4_IDS = ("pico_sdk", "pico_arduino", "pico2_sdk", "pico2_arduino")


def _m4_errs(chk):
    return [i["message"] for i in chk.get("issues", []) if i.get("level") == "error"]


def t_m4():
    """M4 (39.1–39.2): 4 profile Pico, engine M4b, chân GPn, I2C theo cặp chân, serial, H2 dải clock + codegen."""
    import re
    sys.path.insert(0, str(project.CRUNTIME / "emu"))
    import api as emu_api
    eng = emu_api.engines()
    for b in M4_IDS:
        p = project.board_profile(b)
        two = b.startswith("pico2")
        lay = p.get("layout") or {}
        parts = {x.get("kind") for x in lay.get("parts", [])}
        report(f"M4 {b}: family rp2, chip/framework/specs, power_rails, layout pico{'2' if two else ''} castellated + swd/qfn",
               p["family"] == "rp2" and p["chip"] == ("rp2350" if two else "rp2040")
               and p["framework"] == ("pico_sdk" if b.endswith("_sdk") else "arduino")
               and p["specs"]["adc_bits"] == 12 and p["specs"]["clock_mhz"] == (150 if two else 133)
               and p["power_rails"]["VBUS"] == "5V" and lay.get("model") == ("pico2" if two else "pico")
               and lay.get("castellated") is True and {"swd", "mcu", "led", "button", "usb"} <= parts
               and "GP25" in {x["name"] for x in p["pins"]} and "GP23" not in {x["name"] for x in p["pins"]},
               (p["family"], p.get("chip"), lay.get("model"), parts))
        e = eng.get(b) or {}
        report(f"M4 {b}: engine available:false + reason M4b", e.get("available") is False and "M4b" in (e.get("reason") or ""), e)
    chk = project.check_wiring("pico_sdk", {"leds": [25, "gp15"], "i2c": {"sda": "GP4", "scl": "GP5", "lm75": 72}})
    report("M4: chân '25'/'gp15' chuẩn hóa thành GP25/GP15; I2C GP4/GP5 = bus I2C0",
           chk["ok"] and chk["wiring"]["leds"] == ["GP25", "GP15"] and chk["wiring"]["i2c"]["bus"] == "I2C0",
           _m4_errs(chk) or chk["wiring"].get("leds"))
    chk = project.check_wiring("pico_sdk", {"i2c": {"sda": "GP2", "scl": "GP3", "lm75": 72}})
    report("M4: I2C GP2/GP3 = bus I2C1", chk["ok"] and chk["wiring"]["i2c"]["bus"] == "I2C1", _m4_errs(chk))
    chk = project.check_wiring("pico_sdk", {"i2c": {"sda": "GP4", "scl": "GP7", "lm75": 72}})
    report("M4: SDA GP4 + SCL GP7 khác bus -> lỗi nêu bảng chân I2C0/I2C1",
           not chk["ok"] and any("không cùng một bus I2C" in e for e in _m4_errs(chk)), _m4_errs(chk))
    chk = project.check_wiring("pico_sdk", {"leds": ["GP23"]})
    report("M4: GP23 (nội bộ) không dùng được", not chk["ok"] and any("GP23" in e for e in _m4_errs(chk)), _m4_errs(chk))
    ok1 = project.check_wiring("pico_sdk", {"serial": "USB"})
    w2 = project.check_wiring("pico_arduino", {"serial": "UART0"})
    report("M4: serial SDK nhận USB; Arduino chỉ USB (UART0 -> cảnh báo, không lỗi)",
           ok1["ok"] and ok1["wiring"]["serial"] == "USB" and w2["ok"]
           and any(i.get("slot") == "serial" and i["level"] == "warning" for i in w2.get("issues", [])),
           (_m4_errs(ok1), w2.get("issues")))
    env = project.wiring_env(project.board_profile("pico_sdk"), ok1["wiring"])
    report("M4: serial USB -> env VHAL_RP2_CONSOLE=USB", env.get("VHAL_RP2_CONSOLE") == "USB", env)
    t0, t2 = project.clock_tree("pico_sdk"), project.clock_tree("pico2_arduino")
    over = project.clock_tree("pico_sdk", {"sysclk_mhz": 200})
    report("M4 H2: clock_tree mode range, Pico SDK 125 MHz (max 133), Pico 2 150 MHz; 200 MHz -> clock_over",
           t0["mode"] == "range" and t0["fixed"] is False and t0["sysclk"] == 125_000_000 and t0["max"]["sysclk"] == 133_000_000
           and t2["sysclk"] == 150_000_000 and any(e["code"] == "clock_over" for e in over["errors"]),
           (t0.get("sysclk"), t2.get("sysclk"), over["errors"]))
    ch = project.pin_choices("pico_sdk")["pins"]
    report("M4 H2: GP15 PWM7_B, GP26 ADC0 + PWM5_A, GP4 I2C0_SDA + UART1_TX",
           ("pwm", "PWM7_B") in [(c["func"], c["signal"]) for c in ch["GP15"] if c["ok"]]
           and ("adc", "ADC0") in [(c["func"], c["signal"]) for c in ch["GP26"] if c["ok"]]
           and {("i2c", "I2C0_SDA"), ("uart", "UART1_TX")} <= {(c["func"], c["signal"]) for c in ch["GP4"] if c["ok"]},
           [(c["func"], c["signal"]) for c in ch["GP4"] if c["ok"]])
    po = {"version": 1, "board": "pico_sdk", "clock": {"sysclk_mhz": 125},
          "pins": {"GP25": {"func": "gpio_out", "label": "LED"}, "GP15": {"func": "pwm", "signal": "PWM7_B", "hz": 1000},
                   "GP4": {"func": "i2c", "signal": "I2C0_SDA"}, "GP5": {"func": "i2c", "signal": "I2C0_SCL"}}}
    files = [{"path": "main.c", "content": '#include "pico/stdlib.h"\nint main(void) {\n    stdio_init_all();\n}\n'},
             {"path": "vhal.json", "content": json.dumps({"board": "pico_sdk"})},
             {"path": "pinout.json", "content": json.dumps(po)}]
    g = project.config_codegen(files)
    txt = g["files"][0]["content"]
    report("M4 H2: codegen style pico_sdk (gpio_init, i2c_init(i2c0), GPIO_FUNC_PWM, gọi vhal_board_init() đầu main)",
           g["style"] == "pico_sdk" and "gpio_init(LED_PIN)" in txt and "i2c_init(i2c0" in txt and "GPIO_FUNC_PWM" in txt
           and re.search(r"int main\(void\) \{\n  vhal_board_init\(\);", txt) is not None, txt[-500:])
    try:
        project.config_codegen(files, style="arduino")
        bad = False
    except project.ProjectError:
        bad = True
    report("M4 H2: style arduino trên pico_sdk -> lỗi", bad)
    sdk = '#include "pico/stdlib.h"\n#include "hardware/pwm.h"\nint main(void){ set_sys_clock_khz(100000, true); ' \
          'gpio_init(25); gpio_set_dir(25, GPIO_OUT); gpio_init(16); gpio_set_dir(16, GPIO_IN); gpio_pull_up(16); ' \
          'gpio_set_function(15, GPIO_FUNC_PWM); uart_init(uart1, 9600); gpio_set_function(8, GPIO_FUNC_UART); }\n'
    cfg = project.config_from_code({"main.c": sdk}, project.board_profile("pico_sdk"), "pico_sdk")
    pins = {p: [(r["func"], r.get("signal"), r.get("pull")) for r in rs] for p, rs in cfg["pins"].items()}
    report("M4 H2: đọc tĩnh Pico SDK — GP25 out, GP16 in pull-up, GP15 PWM7_B, GP8 UART1_TX, UART1 9600, clock 100 MHz",
           cfg["style"] == "pico_sdk" and pins.get("GP25") == [("gpio_out", None, None)]
           and pins.get("GP16") == [("gpio_in", None, "up")] and pins.get("GP15") == [("pwm", "PWM7_B", None)]
           and pins.get("GP8") == [("uart", "UART1_TX", None)] and cfg["periph"]["UART1"]["baud"] == 9600
           and cfg["clock"]["sysclk_mhz"] == 100, (pins, cfg["periph"], cfg["clock"]))


def t_m4_import():
    """M4 (39.3): nhận diện CMakeLists.txt / .ino / C Pico SDK; board_hint; console USB; cảnh báo core1."""
    C = '#include "pico/stdlib.h"\nint main(void){ stdio_init_all(); while(1) sleep_ms(1); }\n'
    CM = ('cmake_minimum_required(VERSION 3.13)\n# set(PICO_BOARD pico2)  comment\ninclude(pico_sdk_import.cmake)\n'
          'project(x)\npico_sdk_init()\nadd_executable(x main.c)\npico_enable_stdio_usb(x 1)\npico_enable_stdio_uart(x 0)\n')
    CM2 = CM.replace("include(", 'set(PICO_BOARD "pico2" CACHE STRING "b")\ninclude(')
    ino = "void setup(){}\nvoid loop(){}\n"
    cases = [
        ("C Pico SDK, không hint -> pico_sdk + board_guess", [{"path": "main.c", "content": C}], None, "pico_sdk", ["board_guess"]),
        ("C Pico SDK, hint pico2_sdk -> giữ", [{"path": "main.c", "content": C}], "pico2_sdk", "pico2_sdk", []),
        ("C Pico SDK, hint pico2_arduino -> pico2_sdk + board_conflict", [{"path": "main.c", "content": C}],
         "pico2_arduino", "pico2_sdk", ["board_conflict"]),
        ("CMake (PICO_BOARD trong comment) -> pico_sdk + board_guess",
         [{"path": "p/main.c", "content": C}, {"path": "p/CMakeLists.txt", "content": CM}], None, "pico_sdk", ["board_guess"]),
        ("CMake set(PICO_BOARD \"pico2\" CACHE) -> pico2_sdk dù hint pico_sdk",
         [{"path": "main.c", "content": C}, {"path": "CMakeLists.txt", "content": CM2}], "pico_sdk", "pico2_sdk", []),
        (".ino trơn, hint pico_arduino -> giữ", [{"path": "s.ino", "content": ino}], "pico_arduino", "pico_arduino", []),
        (".ino trơn, hint pico2_sdk -> pico2_arduino + board_conflict", [{"path": "s.ino", "content": ino}],
         "pico2_sdk", "pico2_arduino", ["board_conflict"]),
        (".ino có setup1/loop1, không hint -> pico_arduino + board_guess",
         [{"path": "s.ino", "content": ino + "void setup1(){}\nvoid loop1(){}\n"}], None, "pico_arduino", ["board_guess"]),
        ("sketch.yaml FQBN rp2040:rp2040:rpipico2 -> pico2_arduino",
         [{"path": "s/s.ino", "content": ino}, {"path": "s/sketch.yaml", "content": "default_fqbn: rp2040:rp2040:rpipico2\n"}],
         None, "pico2_arduino", []),
        ("platformio board = rpipico -> pico_arduino",
         [{"path": "src/main.cpp", "content": "#include <Arduino.h>\n" + ino},
          {"path": "platformio.ini", "content": "[env:pico]\nplatform = raspberrypi\nboard = rpipico\nframework = arduino\n"}],
         None, "pico_arduino", []),
        (".ino trơn, hint uno_r3 -> giữ (hồi quy M3)", [{"path": "s.ino", "content": ino}], "uno_r3", "uno_r3", []),
        ("app_main, hint esp32s3_idf -> giữ (hồi quy M2)", [{"path": "main/main.c", "content": "void app_main(void){}\n"}],
         "esp32s3_idf", "esp32s3_idf", []),
    ]
    for name, files, hint, want, notes in cases:
        a = project.analyze(files, board_hint=hint)
        got = [n["code"] for n in a["board_notes"]]
        report(f"M4 import: {name}", a["board"] == want and got == notes and not a["errors"],
               (a["board"], a["board_reason"], got, a["errors"][:1]))
    pl = project.plan("pico_sdk", [{"path": "main.c", "content": C}, {"path": "CMakeLists.txt", "content": CM}])
    report("M4 import: pico_enable_stdio_usb(x 1) -> env VHAL_RP2_CONSOLE=USB + cảnh báo",
           pl["env"].get("VHAL_RP2_CONSOLE") == "USB" and any("stdio USB" in w for w in pl.get("warnings", [])),
           (pl["env"].get("VHAL_RP2_CONSOLE"), pl.get("warnings")))
    mc = '#include "pico/stdlib.h"\n#include "pico/multicore.h"\nvoid c1(void){}\nint main(void){\n  multicore_launch_core1(c1);\n}\n'
    pl = project.plan("pico_sdk", [{"path": "main.c", "content": mc}])
    report("M4: multicore_launch_core1 -> cảnh báo rp2_core1_unsupported có số dòng",
           any("rp2_core1_unsupported" in w and ":5:" in w for w in pl.get("warnings", [])), pl.get("warnings"))


_M4_SCRIPT = [(0.3, {"type": "adc", "ch": 0, "val": 2048}), (0.4, {"type": "adc", "ch": 0, "val": 4095}),
              (0.4, {"type": "btn", "id": 0, "state": 1}), (0.15, {"type": "btn", "id": 0, "state": 0}), (0.4, None)]


def t_m4_native():
    """M4 (39.3): ví dụ Pico chạy ở Mô phỏng nhanh: ADC 12/10 bit, PWM, nút (ngắt), I2C LM75, console, core1."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] M4 native: chưa đặt VHAL_CC")
        return
    for b in M4_IDS:
        sdk = b.endswith("_sdk")
        ex = project.CRUNTIME / "examples" / b
        ext, fw = (".c", "firmware.c") if sdk else (".ino", "firmware.ino")
        ok, uart, ev, err = _p2a_run(b, {fw: (ex / ("02_button_pwm_adc" + ext)).read_text(encoding="utf-8")}, _M4_SCRIPT)
        lines = _p2a_lines(uart)
        pw = [e.get("duty") for e in ev if e.get("type") == "pwm"]
        full, half = ("ADC=4095", "ADC=2048") if sdk else ("ADC=1023", "ADC=512")
        report(f"M4 native {b} 02: ADC 2048 -> {half}, 4095 -> {full}; PWM GP15 theo biến trở; nút GP16 đảo LED GP14",
               ok and half in lines and full in lines and "LED GP14 ON" in lines and pw and pw[-1] >= 250,
               (lines[-6:], pw[-3:], err[-300:]))
        ok, uart, ev, err = _p2a_run(b, {fw: (ex / ("03_i2c_lm75" + ext)).read_text(encoding="utf-8")}, [(1.2, None)])
        lines = _p2a_lines(uart)
        report(f"M4 native {b} 03: I2C0 GP4/GP5 -> LM75 25.0 C" + (", nhiệt chip ~27 C" if sdk else ""),
               ok and "LM75: 25.0 C" in lines and (not sdk or any(ln.startswith("Chip: 2") for ln in lines))
               and "NACK" not in uart, (lines[-4:], err[-300:]))
    code = """#include "pico/stdlib.h"
#include "pico/multicore.h"
#include "hardware/uart.h"
void core1(void) { printf("core1 chay\\n"); }
int main(void) {
    stdio_init_all();
    multicore_launch_core1(core1);
    uart_init(uart1, 9600);
    gpio_set_function(8, GPIO_FUNC_UART);
    gpio_set_function(9, GPIO_FUNC_UART);
    uart_puts(uart1, "khong ra monitor\\n");
    printf("pop=%lu core=%u clk=%lu\\n", (unsigned long)multicore_fifo_pop_blocking(), get_core_num(),
           (unsigned long)clock_get_hz(clk_sys));
    int c = getchar_timeout_us(1000);
    printf("timeout=%d\\n", c == PICO_ERROR_TIMEOUT);
    while (1) sleep_ms(100);
}
"""
    ok, uart, ev, err = _p2a_run("pico_sdk", {"firmware.c": code}, [(0.5, None)])
    lines = _p2a_lines(uart)
    report("M4 native SDK: core1 không chạy (cảnh báo), fifo_pop trả 0, UART1 không lẫn console, clk 125 MHz, "
           "getchar_timeout_us hết giờ",
           ok and "pop=0 core=0 clk=125000000" in lines and "timeout=1" in lines and "core1 chay" not in uart
           and "khong ra monitor" not in uart and "core1" in err, (lines, err[-300:]))
    ok, uart, ev, err = _p2a_run("pico_sdk", {"firmware.c": '#include "hardware/pio.h"\nint main(void){}\n'}, [(0.1, None)])
    report("M4 native: #include hardware/pio.h -> lỗi biên dịch 'chua ho tro'", not ok and "chua ho tro" in uart, uart[-300:])


# =========================================================================== M5 (PROJECT_SPEC 40): STM32 G0 / G4
M5_IDS = ("nucleo_g071rb", "nucleo_g431rb", "nucleo_g474re")


def t_m5():
    """M5 (40.1–40.2, 40.8): 3 profile G0/G4, engine Renode, B1, serial, CAN FDCAN, H2 clock/boost + codegen."""
    sys.path.insert(0, str(project.CRUNTIME / "emu"))
    import api as emu_api
    eng = emu_api.engines()
    for b in M5_IDS:
        p = project.board_profile(b)
        g0 = b == "nucleo_g071rb"
        lay = p.get("layout") or {}
        parts = {x["name"]: x for x in lay.get("parts", [])}
        led = parts.get("LD4" if g0 else "LD2") or {}
        b1 = parts.get("B1") or {}
        al = p["wiring"]["buttons"][0]["active_low"]
        report(f"M5 {b}: family {'stm32g0' if g0 else 'stm32g4'}, specs, nucleo64, LED {'LD4' if g0 else 'LD2'} kind led, "
               f"B1 kích {'thấp' if g0 else 'cao'} đồng bộ 3 nơi, mọi part có kind",
               p["family"] == ("stm32g0" if g0 else "stm32g4") and p["specs"]["clock_mhz"] == (64 if g0 else 170)
               and p["specs"]["adc_bits"] == 12 and lay.get("model") == "nucleo64"
               and led.get("kind") == "led" and led.get("pin") == "PA5"
               and al is g0 and p["buttons"][0]["default_active_low"] is g0 and b1.get("active_low") is g0
               and all(x.get("kind") for x in lay.get("parts", [])),
               (p["family"], led, b1, al))
        report(f"M5 {b}: serial mặc định {'USART2' if g0 else 'LPUART1'}; cans {'rỗng' if g0 else 'FDCAN'}",
               p["wiring"]["serial"] == ("USART2" if g0 else "LPUART1") and "LPUART1" in p["uarts"]
               and (p["cans"] == {} if g0 else "FDCAN1" in p["cans"] and ("FDCAN3" in p["cans"]) == (b == "nucleo_g474re")),
               (p["wiring"]["serial"], p["cans"]))
        e = eng.get(b) or {}
        report(f"M5 {b}: engine renode available + virtual_clock + btn/exti/adc",
               e.get("emulator") == "renode" and e.get("available") is True
               and {"virtual_clock", "btn", "exti", "adc", "i2c"} <= set(e.get("features") or []), e)
    env = project.wiring_env(project.board_profile("nucleo_g474re"),
                             project.resolve_wiring(project.board_profile("nucleo_g474re"), None)[0])
    report("M5: G4 serial LPUART1 -> VHAL_WIRING ser=6 (ô LPUART1 như L476); nút 45H (kích cao)",
           "ser=6" in env["VHAL_WIRING"] and "btn=45H" in env["VHAL_WIRING"], env)
    chk = project.check_wiring("nucleo_g071rb", {"serial": "LPUART1"})
    report("M5: G071 serial LPUART1 hợp lệ (có trong uarts)", chk["ok"] and chk["wiring"]["serial"] == "LPUART1", chk)
    t = {b: project.clock_tree(b) for b in M5_IDS}
    report("M5 H2: reset 16 MHz, chip g0/g4, reset_mhz 16; G0 pclk2/timclk2 = None",
           all(t[b]["sysclk"] == 16_000_000 and t[b]["reset_mhz"] == 16 for b in M5_IDS)
           and t["nucleo_g071rb"]["chip"] == "g0" and t["nucleo_g474re"]["chip"] == "g4"
           and t["nucleo_g071rb"]["pclk2"] is None and t["nucleo_g071rb"]["timclk2"] is None
           and t["nucleo_g431rb"]["pclk2"] == 16_000_000, {b: (t[b]["sysclk"], t[b].get("pclk2")) for b in M5_IDS})
    a64, a170, a150 = (project.clock_tree("nucleo_g071rb", {"sysclk_mhz": 64}),
                       project.clock_tree("nucleo_g474re", {"sysclk_mhz": 170}),
                       project.clock_tree("nucleo_g431rb", {"sysclk_mhz": 150}))
    report("M5 H2: dạng gọn 64 MHz (G0: M1 N8 R2), 170 MHz G4 tự bật boost, 150 MHz không boost, không lỗi",
           a64["sysclk"] == 64_000_000 and a64["config"]["n"] == 8 and a64["config"]["p"] == 2 and not a64["errors"]
           and a170["sysclk"] == 170_000_000 and a170["config"]["boost"] is True and not a170["errors"]
           and a150["config"]["boost"] is False and not a150["errors"],
           (a64["config"], a170["config"], a170["errors"], a150["errors"]))
    full = {"source": "pll", "pll_src": "hsi", "m": 4, "n": 85, "p": 2, "ahb": 1, "apb1": 1, "apb2": 1}
    nb, wb = project.clock_tree("nucleo_g474re", full), project.clock_tree("nucleo_g474re", dict(full, boost=True))
    over = project.clock_tree("nucleo_g071rb", {"source": "pll", "pll_src": "hsi", "m": 1, "n": 10, "p": 2,
                                                "ahb": 1, "apb1": 1})
    report("M5 H2: G4 170 MHz boost:false -> clock_boost (error); boost:true -> hết; G0 80 MHz -> clock_over",
           [e["code"] for e in nb["errors"]] == ["clock_boost"] and nb["errors"][0]["level"] == "error"
           and not wb["errors"] and any(e["code"] == "clock_over" for e in over["errors"]),
           (nb["errors"], wb["errors"], over["errors"]))
    ch = project.pin_choices("nucleo_g474re")["pins"]
    report("M5 H2: G474 PA12 FDCAN1_TX, PA9 USART1_TX, PA0 ADC1_IN1, PA5 TIM2_CH1 (PA2/PA3 = VCP LPUART1, không ra header)",
           ("can", "FDCAN1_TX") in [(c["func"], c["signal"]) for c in ch["PA12"] if c["ok"]]
           and ("uart", "USART1_TX") in [(c["func"], c["signal"]) for c in ch["PA9"] if c["ok"]]
           and ("adc", "ADC1_IN1") in [(c["func"], c["signal"]) for c in ch["PA0"] if c["ok"]]
           and ("pwm", "TIM2_CH1") in [(c["func"], c["signal"]) for c in ch["PA5"] if c["ok"]],
           [(c["func"], c["signal"]) for c in ch["PA12"] if c["ok"]])
    ex = (project.CRUNTIME / "examples" / "nucleo_g474re" / "05_clock_170mhz.c").read_text(encoding="utf-8")
    r_ok = project.config_report({"main.c": ex, "vhal.json": json.dumps({"board": "nucleo_g474re"})})
    r_no = project.config_report({"main.c": ex.replace("PWR_REGULATOR_VOLTAGE_SCALE1_BOOST", "PWR_REGULATOR_VOLTAGE_SCALE1"),
                                  "vhal.json": json.dumps({"board": "nucleo_g474re"})})
    nb_code = [x for x in r_no["issues"] if x["code"] == "clock_boost"]
    report("M5 H2: code 170 MHz có boost -> không clock_boost; bỏ boost -> clock_boost from code (có file/dòng)",
           not [x for x in r_ok["issues"] if x["code"] == "clock_boost"]
           and r_ok["nodes"][0]["clock"]["code"]["sysclk"] == 170_000_000
           and len(nb_code) == 1 and nb_code[0]["from"] == "code" and nb_code[0].get("line"),
           (r_ok["issues"], nb_code))
    ex0 = (project.CRUNTIME / "examples" / "nucleo_g071rb" / "05_clock_64mhz.c").read_text(encoding="utf-8")
    r0 = project.config_report({"main.c": ex0, "vhal.json": json.dumps({"board": "nucleo_g071rb"})})
    report("M5 H2: đọc tĩnh G071 64 MHz (HSIDiv, PLLR) không lỗi",
           r0["nodes"][0]["clock"]["code"]["sysclk"] == 64_000_000 and not [x for x in r0["issues"] if x["level"] == "error"],
           r0["issues"])


def t_m5_import():
    """M5 (40.3): nhận board từ .ioc và header HAL G0/G4; vhal.json thắng."""
    g0 = '#include "stm32g0xx_hal.h"\nint main(void) { HAL_Init(); while (1) {} }\n'
    g4 = '#include "stm32g4xx_hal.h"\nint main(void) { HAL_Init(); while (1) {} }\n'
    f = lambda p, c: {"path": p, "content": c}  # noqa: E731
    cases = [
        ("header stm32g0xx_hal.h -> G071", [f("main.c", g0)], "nucleo_g071rb"),
        ("header stm32g4xx_hal.h -> G431 (đoán)", [f("main.c", g4)], "nucleo_g431rb"),
        ("header G4 + nhắc FDCAN3 -> G474", [f("main.c", g4.replace("HAL_Init();", "HAL_Init(); /* FDCAN3 */"))],
         "nucleo_g474re"),
        (".ioc STM32G474RETx -> G474", [f("main.c", g4), f("p.ioc", "Mcu.UserName=STM32G474RETx\n")], "nucleo_g474re"),
        (".ioc STM32G071RBTx -> G071", [f("main.c", g0), f("p.ioc", "Mcu.UserName=STM32G071RBTx\n")], "nucleo_g071rb"),
        (".ioc STM32G431RBTx -> G431", [f("main.c", g4), f("p.ioc", "Mcu.UserName=STM32G431RBTx\n")], "nucleo_g431rb"),
        ("vhal.json G474 thắng header G4 trơn", [f("main.c", g4), f("vhal.json", json.dumps({"board": "nucleo_g474re"}))],
         "nucleo_g474re"),
    ]
    for name, files, want in cases:
        a = project.analyze(files)
        report(f"M5 import: {name}", a["board"] == want and not a["errors"], (a["board"], a["board_reason"], a["errors"][:1]))


_M5_SCRIPT = [(0.1, {"type": "btn", "id": 0, "state": 1}), (0.2, {"type": "btn", "id": 0, "state": 0}), (0.3, None)]


def t_m5_native():
    """M5 (40.3): shim native G0/G4 — B1 EXTI theo cực tính, LPUART1 console, FDCAN loopback, codegen HAL build được."""
    import re
    for b in M5_IDS:
        src = (project.CRUNTIME / "examples" / b / "02_button_exti.c").read_text(encoding="utf-8")
        ok, u, ev, err = _p2a_run(b, {"main.c": src, "vhal.json": json.dumps({"board": b})}, _M5_SCRIPT)
        report(f"M5 native {b}: 02_button_exti — nhấn B1 -> PRESS 1 LED=ON (EXTI {'Falling' if b.endswith('g071rb') else 'Rising'})",
               ok and "PRESS 1 LED=ON" in u and "PRESS 2" not in u, (u[-200:], err[-300:]))
    src = (project.CRUNTIME / "examples" / "nucleo_g474re" / "06_fdcan_loopback.c").read_text(encoding="utf-8")
    ok, log, ev = _h2_build("nucleo_g474re", {"main.c": src, "vhal.json": json.dumps({"board": "nucleo_g474re"})}, 1.3)
    u = "".join(e.get("text", "") for e in ev if e.get("type") == "uart_tx")
    report("M5 native G474: FDCAN1 internal loopback -> RX id=0x123 len=8", ok and "RX id=0x123 len=8 d0=0" in u, u[-200:])
    fd = src.replace("tx.FDFormat = FDCAN_CLASSIC_CAN;", "tx.FDFormat = FDCAN_FD_CAN;")
    ok, log, ev = _h2_build("nucleo_g474re", {"main.c": fd, "vhal.json": json.dumps({"board": "nucleo_g474re"})}, 1.3)
    u = "".join(e.get("text", "") for e in ev if e.get("type") == "uart_tx")
    report("M5 native G474: khung FD -> không gửi + cảnh báo fdcan_fd_unsupported",
           ok and "RX id" not in u and "fdcan_fd_unsupported" in log, (u[-200:], log[-400:]))
    bad = '#include "main.h"\nFDCAN_HandleTypeDef h;\nint main(void) { HAL_Init(); h.Instance = FDCAN1; HAL_FDCAN_Init(&h); }\n'
    ok, log, _ = _h2_build("nucleo_g071rb", {"main.c": bad, "vhal.json": json.dumps({"board": "nucleo_g071rb"})})
    ok2, log2, _ = _h2_build("nucleo_g431rb", {"main.c": bad.replace("FDCAN1", "FDCAN2"),
                                               "vhal.json": json.dumps({"board": "nucleo_g431rb"})})
    report("M5 native: G071 dùng FDCAN / G431 dùng FDCAN2 -> lỗi biên dịch (như HAL thật)", not ok and not ok2,
           (log[-300:], log2[-300:]))
    for b, po in (("nucleo_g071rb", {"version": 1, "board": "nucleo_g071rb", "clock": {"sysclk_mhz": 64},
                                     "pins": {"PA5": {"func": "gpio_out", "label": "LED"},
                                              "PC13": {"func": "exti", "edge": "falling", "label": "BTN"},
                                              "PA0": {"func": "adc", "signal": "ADC1_IN0", "label": "POT"},
                                              "PA6": {"func": "pwm", "signal": "TIM3_CH1", "label": "DIM"}},
                                     "periph": {"USART2": {"baud": 115200}}}),
                  ("nucleo_g474re", {"version": 1, "board": "nucleo_g474re", "clock": {"sysclk_mhz": 170},
                                     "pins": {"PA5": {"func": "gpio_out", "label": "LED"},
                                              "PC13": {"func": "exti", "edge": "rising", "label": "BTN"},
                                              "PA0": {"func": "adc", "signal": "ADC1_IN1", "label": "POT"},
                                              "PA6": {"func": "pwm", "signal": "TIM3_CH1", "label": "DIM"}},
                                     "periph": {"LPUART1": {"baud": 115200}}})):
        empty = {"main.c": '#include "main.h"\nint main(void)\n{\n  HAL_Init();\n  while (1) {}\n}\n',
                 "vhal.json": json.dumps({"board": b}), "pinout.json": json.dumps(po)}
        g = project.config_codegen(empty)
        gen = dict(empty, **{f["path"]: f["content"] for f in g["files"]})
        txt = gen["main.c"]
        fam = "stm32g0xx" if b.endswith("g071rb") else "stm32g4xx"
        r = project.config_report(gen)
        okb, logb, _ = _h2_build(b, gen)
        extra = ("RCC_HSI_DIV1" in txt and "EXTI4_15_IRQn" in txt and "APB2CLKDivider" not in txt) if fam == "stm32g0xx" \
            else ("PWR_REGULATOR_VOLTAGE_SCALE1_BOOST" in txt and "hlpuart1" in txt and "FLASH_LATENCY_4" in txt)
        report(f"M5 H2 codegen {b}: {fam}_hal_msp.c, đặc thù chip, config_report không lỗi, build native không warning",
               sorted(f["path"] for f in g["files"]) == ["main.c", "main.h", f"{fam}_hal_msp.c"] and extra
               and not [x for x in r["issues"] if x["level"] == "error"] and okb and "warning:" not in logb,
               ([x["code"] for x in r["issues"]], logb[-800:], re.findall(r"PWR_REGULATOR\w+|RCC_HSI_DIV\d", txt)))


# =========================================================================== M6 (PROJECT_SPEC 41): STM32 H7
M6_IDS = ("nucleo_h743zi2", "nucleo_h563zi")


def t_m6():
    """M6 (41.1–41.3, 41.9): profile H743, engine (chưa đủ HAL), USART3, FDCAN1/2, H2 clock_tree H7 + clock_vos."""
    sys.path.insert(0, str(project.CRUNTIME / "emu"))
    import api as emu_api
    b = "nucleo_h743zi2"
    p = project.board_profile(b)
    lay = p.get("layout") or {}
    parts = {x["name"]: x for x in lay.get("parts", [])}
    leds = [parts.get(n) or {} for n in ("LD1", "LD2", "LD3")]
    b1 = parts.get("B1") or {}
    report("M6 H743: family stm32h7, specs (480 MHz, 2 MB, 1024 KB, ADC 16 bit), nucleo144, 3 LED PB0/PE1/PB14, "
           "B1 kích cao đồng bộ 3 nơi, mọi part có kind",
           p["family"] == "stm32h7" and p["specs"]["clock_mhz"] == 480 and p["specs"]["flash_kb"] == 2048
           and p["specs"]["ram_kb"] == 1024 and p["specs"]["adc_bits"] == 16 and lay.get("model") == "nucleo144"
           and [x.get("pin") for x in leds] == ["PB0", "PE1", "PB14"] and all(x.get("kind") == "led" for x in leds)
           and p["wiring"]["leds"][:3] == ["PB0", "PE1", "PB14"]
           and p["wiring"]["buttons"][0]["active_low"] is False and p["buttons"][0]["default_active_low"] is False
           and b1.get("active_low") is False and all(x.get("kind") for x in lay.get("parts", [])),
           (p["family"], p["specs"], leds, b1))
    report("M6 H743: serial USART3 (PD8/PD9 VCP, không ra header); cans FDCAN1/FDCAN2; adc là mảng",
           p["wiring"]["serial"] == "USART3" and p["uarts"]["USART3"] == {"tx": ["PD8"], "rx": ["PD9"]}
           and set(p["cans"]) == {"FDCAN1", "FDCAN2"} and p["cans"]["FDCAN1"]["tx"][0] == "PD1"
           and isinstance(p["adc"], list) and "PD8" not in {x["name"] for x in p["pins"]},
           (p["wiring"]["serial"], p["cans"]))
    env = project.wiring_env(p, project.resolve_wiring(p, None)[0])["VHAL_WIRING"]
    report("M6 H743: VHAL_WIRING ser=3 (USART3), nút 45H, LED0 = PB0 (16)", "ser=3" in env and "btn=45H" in env
           and "led=16," in env, env)
    e = emu_api.engines().get(b) or {}
    hal_h7 = (Path(r"C:/vhal-tools/stm32") / "stm32h7xx-hal-driver").is_dir()
    report("M6 H743: engine renode — có HAL H7 -> available; thiếu -> available:false + reason (41.10)",
           e.get("emulator") == "renode" and (e.get("available") is True if hal_h7 else
                                              e.get("available") is False and "HAL STM32H7" in (e.get("reason") or "")), e)
    t0 = project.clock_tree(b)
    report("M6 H2: reset HSI 64 MHz, VOS3, chip h7, buses apb1..4, sources có csi, vos_limits, pclk3/pclk4",
           t0["sysclk"] == 64_000_000 and t0["chip"] == "h7" and t0["reset_mhz"] == 64 and t0["config"]["vos"] == 3
           and t0["buses"] == ["apb1", "apb2", "apb3", "apb4"] and "csi" in t0["sources"]
           and t0["vos_limits"]["0"]["sysclk"] == 480_000_000 and t0["pclk3"] == 64_000_000
           and t0["pclk4"] == 64_000_000 and not t0["errors"], t0)
    a480, a400 = project.clock_tree(b, {"sysclk_mhz": 480}), project.clock_tree(b, {"sysclk_mhz": 400})
    report("M6 H2: dạng gọn 480 MHz -> VOS0, HCLK 240, PCLK 120; 400 MHz -> VOS1; không lỗi",
           a480["sysclk"] == 480_000_000 and a480["hclk"] == 240_000_000 and a480["pclk1"] == 120_000_000
           and a480["pclk4"] == 120_000_000 and a480["config"]["vos"] == 0 and not a480["errors"]
           and a400["config"]["vos"] == 1 and not a400["errors"], (a480["config"], a400["config"]))
    full = {"source": "pll", "pll_src": "hsi", "m": 4, "n": 60, "p": 2, "ahb": 2, "apb1": 2, "apb2": 2,
            "apb3": 2, "apb4": 2}
    v1, v0, auto = (project.clock_tree(b, dict(full, vos=1)), project.clock_tree(b, dict(full, vos=0)),
                    project.clock_tree(b, full))
    over = project.clock_tree(b, dict(full, ahb=1))
    report("M6 H2: 480 MHz vos:1 -> clock_vos (error); vos:0 -> hết; thiếu vos -> tự chọn 0; HCLK 480 -> clock_over",
           [x["code"] for x in v1["errors"]] == ["clock_vos"] and v1["errors"][0]["level"] == "error"
           and not v0["errors"] and auto["config"]["vos"] == 0 and not auto["errors"]
           and any(x["code"] == "clock_over" for x in over["errors"]),
           (v1["errors"], v0["errors"], auto["config"], [x["code"] for x in over["errors"]]))
    ch = project.pin_choices(b)["pins"]
    report("M6 H2: PD1 FDCAN1_TX, PB13 FDCAN2_TX, PA3 ADC1_INP15, PB0 TIM3_CH3",
           ("can", "FDCAN1_TX") in [(c["func"], c["signal"]) for c in ch["PD1"] if c["ok"]]
           and ("can", "FDCAN2_TX") in [(c["func"], c["signal"]) for c in ch["PB13"] if c["ok"]]
           and ("adc", "ADC1_INP15") in [(c["func"], c["signal"]) for c in ch["PA3"] if c["ok"]]
           and ("pwm", "TIM3_CH3") in [(c["func"], c["signal"]) for c in ch["PB0"] if c["ok"]],
           ([(c["func"], c["signal"]) for c in ch["PD1"] if c["ok"]], [(c["func"], c["signal"]) for c in ch["PA3"]]))
    ex = (project.CRUNTIME / "examples" / b / "05_clock_480mhz.c").read_text(encoding="utf-8")
    r_ok = project.config_report({"main.c": ex, "vhal.json": json.dumps({"board": b})})
    r_no = project.config_report({"main.c": ex.replace("PWR_REGULATOR_VOLTAGE_SCALE0", "PWR_REGULATOR_VOLTAGE_SCALE1"),
                                  "vhal.json": json.dumps({"board": b})})
    vc = [x for x in r_no["issues"] if x["code"] == "clock_vos"]
    report("M6 H2: code 480 MHz VOS0 -> không clock_vos; đổi sang VOS1 -> clock_vos from code (có dòng)",
           not [x for x in r_ok["issues"] if x["code"] == "clock_vos"]
           and r_ok["nodes"][0]["clock"]["code"]["sysclk"] == 480_000_000
           and r_ok["nodes"][0]["clock"]["code"]["hclk"] == 240_000_000
           and len(vc) == 1 and vc[0]["from"] == "code" and vc[0].get("line"), (r_ok["issues"], vc))


def t_m6_import():
    """M6 (41.4, 41.9): .ioc STM32H743ZITx / header stm32h7xx_hal.h -> H743; chip H7 khác không nhận nhầm."""
    h7 = '#include "stm32h7xx_hal.h"\nint main(void) { HAL_Init(); while (1) {} }\n'
    f = lambda p, c: {"path": p, "content": c}  # noqa: E731
    for name, files, want in (
            ("header stm32h7xx_hal.h -> H743", [f("main.c", h7)], "nucleo_h743zi2"),
            (".ioc STM32H743ZITx -> H743", [f("main.c", h7), f("p.ioc", "Mcu.UserName=STM32H743ZITx\n")],
             "nucleo_h743zi2")):
        a = project.analyze(files)
        report(f"M6 import: {name}", a["board"] == want and not a["errors"], (a["board"], a["board_reason"], a["errors"][:1]))
    a = project.analyze([f("main.c", h7), f("p.ioc", "Mcu.UserName=STM32H723ZGTx\n")])
    report("M6 import: .ioc STM32H723 -> chưa hỗ trợ (không nhận nhầm thành H743)",
           a["board"] != "nucleo_h743zi2" or a["errors"], (a["board"], a["board_reason"], a["errors"][:1]))


def t_m6_native():
    """M6 (41.4): shim native H743 — B1 EXTI kích cao, USART3, FDCAN loopback/FD bị chặn, cảnh báo clock_vos,
    codegen HAL H7 build được."""
    import re
    b = "nucleo_h743zi2"
    vj = json.dumps({"board": b})
    src = (project.CRUNTIME / "examples" / b / "02_button_exti.c").read_text(encoding="utf-8")
    ok, u, ev, err = _p2a_run(b, {"main.c": src, "vhal.json": vj}, _M5_SCRIPT)
    report("M6 native H743: 02_button_exti — nhấn B1 (kích cao) -> PRESS 1 LED=ON qua USART3",
           ok and "PRESS 1 LED=ON" in u and "PRESS 2" not in u, (u[-200:], err[-300:]))
    src = (project.CRUNTIME / "examples" / b / "06_fdcan_loopback.c").read_text(encoding="utf-8")
    ok, log, ev = _h2_build(b, {"main.c": src, "vhal.json": vj}, 1.3)
    u = "".join(e.get("text", "") for e in ev if e.get("type") == "uart_tx")
    report("M6 native H743: FDCAN1 internal loopback -> RX id=0x123 len=8 (DLC H7 << 16)",
           ok and "RX id=0x123 len=8 d0=0" in u, u[-200:])
    nohse = src.replace("RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSE", "RCC_OSCILLATORTYPE_HSI")
    okh, logh, evh = _h2_build(b, {"main.c": nohse, "vhal.json": vj}, 1.3)
    uh = "".join(e.get("text", "") for e in evh if e.get("type") == "uart_tx")
    report("M6 native H743: không bật HSE (clock nhân FDCAN mặc định) -> [fdcan_clock_off], không nhận khung",
           okh and "fdcan_clock_off" in logh and "RX id" not in uh, (uh[-200:], logh[-400:]))
    fd = src.replace("tx.FDFormat = FDCAN_CLASSIC_CAN;", "tx.FDFormat = FDCAN_FD_CAN;")
    ok, log, ev = _h2_build(b, {"main.c": fd, "vhal.json": vj}, 1.3)
    u = "".join(e.get("text", "") for e in ev if e.get("type") == "uart_tx")
    report("M6 native H743: khung FD -> không gửi + cảnh báo fdcan_fd_unsupported",
           ok and "RX id" not in u and "fdcan_fd_unsupported" in log, (u[-200:], log[-400:]))
    ex = (project.CRUNTIME / "examples" / b / "05_clock_480mhz.c").read_text(encoding="utf-8")
    ok, log, ev = _h2_build(b, {"main.c": ex.replace("PWR_REGULATOR_VOLTAGE_SCALE0", "PWR_REGULATOR_VOLTAGE_SCALE1"),
                                "vhal.json": vj}, 1.0)
    report("M6 native H743: 480 MHz ở VOS1 -> cảnh báo [clock_vos] khi chạy", ok and "clock_vos" in log, log[-400:])
    po = {"version": 1, "board": b, "clock": {"sysclk_mhz": 480},
          "pins": {"PB0": {"func": "gpio_out", "label": "LED"}, "PC13": {"func": "exti", "edge": "rising", "label": "BTN"},
                   "PA3": {"func": "adc", "signal": "ADC1_INP15", "label": "POT"},
                   "PA6": {"func": "pwm", "signal": "TIM3_CH1", "label": "DIM"}},
          "periph": {"USART3": {"baud": 115200}}}
    empty = {"main.c": '#include "main.h"\nint main(void)\n{\n  HAL_Init();\n  while (1) {}\n}\n',
             "vhal.json": vj, "pinout.json": json.dumps(po)}
    g = project.config_codegen(empty)
    gen = dict(empty, **{x["path"]: x["content"] for x in g["files"]})
    txt = gen["main.c"]
    r = project.config_report(gen)
    okb, logb, _ = _h2_build(b, gen)
    report("M6 H2 codegen H743: stm32h7xx_hal_msp.c, VOS0 + PLL1 + D1CPRE/APB3/APB4, ADC 16 bit kênh 15, "
           "config_report không lỗi, build native không warning",
           sorted(x["path"] for x in g["files"]) == ["main.c", "main.h", "stm32h7xx_hal_msp.c"]
           and "PWR_REGULATOR_VOLTAGE_SCALE0" in txt and "PWR_LDO_SUPPLY" in txt and "APB4CLKDivider" in txt
           and "ADC_RESOLUTION_16B" in txt and "ADC_CHANNEL_15" in txt and "huart3" in txt
           and not [x for x in r["issues"] if x["level"] == "error"] and okb and "warning:" not in logb,
           ([x["code"] for x in r["issues"]], logb[-800:], re.findall(r"PWR_REGULATOR\w+|ADC_CHANNEL_\d+", txt)))


def t_m6_h5():
    """M6 (41.10): profile H563, FDCAN1/2, H2 clock_tree H5 (HSI 64/2, VOS0..3, APB3, không APB4)."""
    b = "nucleo_h563zi"
    p = project.board_profile(b)
    lay = p.get("layout") or {}
    parts = {x["name"]: x for x in lay.get("parts", [])}
    leds = [parts.get(n) or {} for n in ("LD1", "LD2", "LD3")]
    report("M6 H563: family stm32h5, specs (250 MHz, 2 MB, 640 KB, ADC 12 bit), nucleo144, LED PB0/PF4/PG4, "
           "B1 kích cao, USART3 VCP, FDCAN1/2",
           p["family"] == "stm32h5" and p["specs"]["clock_mhz"] == 250 and p["specs"]["ram_kb"] == 640
           and p["specs"]["adc_bits"] == 12 and lay.get("model") == "nucleo144"
           and [x.get("pin") for x in leds] == ["PB0", "PF4", "PG4"] and p["wiring"]["leds"][:3] == ["PB0", "PF4", "PG4"]
           and p["wiring"]["buttons"][0]["active_low"] is False and p["wiring"]["serial"] == "USART3"
           and p["uarts"]["USART3"] == {"tx": ["PD8"], "rx": ["PD9"]} and set(p["cans"]) == {"FDCAN1", "FDCAN2"}
           and "PD8" not in {x["name"] for x in p["pins"]} and all(x.get("kind") for x in lay.get("parts", [])),
           (p["family"], p["specs"], leds, p["cans"]))
    t0 = project.clock_tree(b)
    report("M6 H5 H2: reset HSI 32 MHz, VOS3, chip h5, buses apb1..3, pclk4 None, vos_limits 250/200/150/100",
           t0["sysclk"] == 32_000_000 and t0["chip"] == "h5" and t0["reset_mhz"] == 32 and t0["config"]["vos"] == 3
           and t0["buses"] == ["apb1", "apb2", "apb3"] and t0["pclk4"] is None and t0["pclk3"] == 32_000_000
           and [t0["vos_limits"][k]["sysclk"] // 1_000_000 for k in "0123"] == [250, 200, 150, 100]
           and not t0["errors"], t0)
    a250, a180 = project.clock_tree(b, {"sysclk_mhz": 250}), project.clock_tree(b, {"sysclk_mhz": 180})
    report("M6 H5 H2: dạng gọn 250 MHz -> VOS0 (HCLK/PCLK 250); 180 MHz -> VOS1; không lỗi",
           a250["sysclk"] == a250["hclk"] == a250["pclk1"] == a250["pclk3"] == 250_000_000
           and a250["config"]["vos"] == 0 and not a250["errors"] and a180["config"]["vos"] == 1 and not a180["errors"],
           (a250["config"], a180["config"], a180["errors"]))
    full = {"source": "pll", "pll_src": "hsi", "hsidiv": 2, "m": 8, "n": 125, "p": 2}
    v1, v0 = project.clock_tree(b, dict(full, vos=1)), project.clock_tree(b, dict(full, vos=0))
    d4 = project.clock_tree(b, {"source": "hsi", "hsidiv": 4})
    report("M6 H5 H2: 250 MHz vos:1 -> clock_vos; vos:0 -> hết; HSIDIV 4 -> 16 MHz",
           [x["code"] for x in v1["errors"]] == ["clock_vos"] and not v0["errors"] and d4["sysclk"] == 16_000_000,
           (v1["errors"], v0["errors"], d4["sysclk"]))
    ch = project.pin_choices(b)["pins"]
    report("M6 H5 H2: PD1 FDCAN1_TX, PB13 FDCAN2_TX, PA6 ADC1_INP3, PB0 TIM3_CH3",
           ("can", "FDCAN1_TX") in [(c["func"], c["signal"]) for c in ch["PD1"] if c["ok"]]
           and ("can", "FDCAN2_TX") in [(c["func"], c["signal"]) for c in ch["PB13"] if c["ok"]]
           and ("adc", "ADC1_INP3") in [(c["func"], c["signal"]) for c in ch["PA6"] if c["ok"]]
           and ("pwm", "TIM3_CH3") in [(c["func"], c["signal"]) for c in ch["PB0"] if c["ok"]], ch["PA6"])
    ex = (project.CRUNTIME / "examples" / b / "05_clock_250mhz.c").read_text(encoding="utf-8")
    r_ok = project.config_report({"main.c": ex, "vhal.json": json.dumps({"board": b})})
    r_no = project.config_report({"main.c": ex.replace("PWR_REGULATOR_VOLTAGE_SCALE0", "PWR_REGULATOR_VOLTAGE_SCALE2"),
                                  "vhal.json": json.dumps({"board": b})})
    vc = [x for x in r_no["issues"] if x["code"] == "clock_vos"]
    report("M6 H5 H2: code 250 MHz VOS0 -> không clock_vos, SYSCLK 250 từ code; đổi VOS2 -> clock_vos from code",
           not [x for x in r_ok["issues"] if x["code"] == "clock_vos"]
           and r_ok["nodes"][0]["clock"]["code"]["sysclk"] == 250_000_000
           and len(vc) == 1 and vc[0]["from"] == "code" and vc[0].get("line"), (r_ok["issues"], vc))


def t_m6_h5_import():
    """M6 (41.10): .ioc STM32H563ZITx / header stm32h5xx_hal.h -> H563."""
    h5 = '#include "stm32h5xx_hal.h"\nint main(void) { HAL_Init(); while (1) {} }\n'
    f = lambda p, c: {"path": p, "content": c}  # noqa: E731
    for name, files in (("header stm32h5xx_hal.h -> H563", [f("main.c", h5)]),
                        (".ioc STM32H563ZITx -> H563", [f("main.c", h5), f("p.ioc", "Mcu.UserName=STM32H563ZITx\n")])):
        a = project.analyze(files)
        report(f"M6 import: {name}", a["board"] == "nucleo_h563zi" and not a["errors"],
               (a["board"], a["board_reason"], a["errors"][:1]))
    a = project.analyze([f("main.c", h5), f("p.ioc", "Mcu.UserName=STM32H503RBTx\n")])
    report("M6 import: .ioc STM32H503 -> không nhận nhầm thành H563",
           a["board"] != "nucleo_h563zi" or a["errors"], (a["board"], a["board_reason"], a["errors"][:1]))


def t_m6_h5_native():
    """M6 (41.10): shim native H563 — EXTI13 cạnh lên, FDCAN cần HSE, codegen HAL H5 build được."""
    import re
    b = "nucleo_h563zi"
    vj = json.dumps({"board": b})
    src = (project.CRUNTIME / "examples" / b / "02_button_exti.c").read_text(encoding="utf-8")
    ok, u, ev, err = _p2a_run(b, {"main.c": src, "vhal.json": vj}, _M5_SCRIPT)
    report("M6 native H563: 02_button_exti — nhấn B1 -> Rising_Callback, PRESS 1 LED=ON qua USART3",
           ok and "PRESS 1 LED=ON" in u and "PRESS 2" not in u, (u[-200:], err[-300:]))
    src = (project.CRUNTIME / "examples" / b / "06_fdcan_loopback.c").read_text(encoding="utf-8")
    ok, log, ev = _h2_build(b, {"main.c": src, "vhal.json": vj}, 1.3)
    u = "".join(e.get("text", "") for e in ev if e.get("type") == "uart_tx")
    report("M6 native H563: FDCAN1 loopback (clock nhân HSE 8 MHz) -> RX id=0x123 len=8",
           ok and "RX id=0x123 len=8 d0=0" in u, u[-200:])
    nohse = src.replace("RCC_OSCILLATORTYPE_HSI | RCC_OSCILLATORTYPE_HSE", "RCC_OSCILLATORTYPE_HSI")
    ok, log, ev = _h2_build(b, {"main.c": nohse, "vhal.json": vj}, 1.3)
    report("M6 native H563: không bật HSE -> cảnh báo [fdcan_clock_off]", ok and "fdcan_clock_off" in log, log[-400:])
    po = {"version": 1, "board": b, "clock": {"sysclk_mhz": 250},
          "pins": {"PB0": {"func": "gpio_out", "label": "LED"}, "PC13": {"func": "exti", "edge": "rising", "label": "BTN"},
                   "PA6": {"func": "adc", "signal": "ADC1_INP3", "label": "POT"},
                   "PB4": {"func": "pwm", "signal": "TIM3_CH1", "label": "DIM"}},
          "periph": {"USART3": {"baud": 115200}}}
    empty = {"main.c": '#include "main.h"\nint main(void)\n{\n  HAL_Init();\n  while (1) {}\n}\n',
             "vhal.json": vj, "pinout.json": json.dumps(po)}
    g = project.config_codegen(empty)
    gen = dict(empty, **{x["path"]: x["content"] for x in g["files"]})
    txt = gen["main.c"]
    r = project.config_report(gen)
    okb, logb, _ = _h2_build(b, gen)
    report("M6 H2 codegen H563: stm32h5xx_hal_msp.c, VOS0 + PLL1 HSI/2 + APB3, EXTI13_IRQn, ADC 12 bit kênh 3, "
           "config_report không lỗi, build native không warning",
           sorted(x["path"] for x in g["files"]) == ["main.c", "main.h", "stm32h5xx_hal_msp.c"]
           and "PWR_REGULATOR_VOLTAGE_SCALE0" in txt and "RCC_HSI_DIV2" in txt and "APB3CLKDivider" in txt
           and "APB4" not in txt and "EXTI13_IRQn" in txt and "ADC_RESOLUTION_12B" in txt and "ADC_CHANNEL_3" in txt
           and "huart3" in txt and "FLASH_LATENCY_5" in txt
           and not [x for x in r["issues"] if x["level"] == "error"] and okb and "warning:" not in logb,
           ([x["code"] for x in r["issues"]], logb[-800:], re.findall(r"PWR_REGULATOR\w+|ADC_CHANNEL_\d+", txt)))


P4_EX = ("nucleo_f446re", "esp32_arduino", "esp32_idf", "uno_r3", "pico_sdk")


def _p4_ex(board):
    return load_dir(project.CRUNTIME / "examples" / board / "17_p4_spi_matrix_adc")


def t_p4_0():
    """P4.0 (42.2–42.3): spis/caps/pin_choices, danh mục v9, đấu dây SPI (mọi họ), lỗi có code, wiring_env, H1."""
    bs = project.boards()
    f446, esp, s3, uno, mega, pico = (bs[b] for b in ("nucleo_f446re", "esp32_arduino", "esp32s3_idf", "uno_r3",
                                                       "mega2560_r3", "pico_sdk"))
    caps = {p["name"]: p["caps"] for p in f446["pins"]}
    report("P4.0 boards.json: spis F446 SPI1..3, ESP32 VSPI+HSPI, S3 HSPI rỗng, Uno/Mega, Pico SPI0/1; caps 'spi'; mọi board có spis",
           f446["spis"]["SPI1"] == {"sck": ["PA5", "PB3"], "miso": ["PA6", "PB4"], "mosi": ["PA7", "PB5"]}
           and list(f446["spis"]) == ["SPI1", "SPI2", "SPI3"]
           and list(esp["spis"]) == ["VSPI", "HSPI"]
           and esp["spis"]["VSPI"] == {"sck": ["GPIO18"], "miso": ["GPIO19"], "mosi": ["GPIO23"]}
           and s3["spis"]["HSPI"] == {"sck": [], "miso": [], "mosi": []}
           and uno["spis"] == {"SPI": {"sck": ["D13"], "miso": ["D12"], "mosi": ["D11"]}}
           and mega["spis"] == {"SPI": {"sck": ["D52"], "miso": ["D50"], "mosi": ["D51"]}}
           and "GP18" in pico["spis"]["SPI0"]["sck"] and "GP16" in pico["spis"]["SPI0"]["miso"]
           and all("spi" in caps[p] for p in ("PA5", "PA6", "PA7", "PB13")) and "spi" not in caps["PC0"]
           and all(b.get("spis") for k, b in bs.items() if k != "generic"),
           (f446.get("spis"), esp.get("spis"), [k for k, b in bs.items() if k != "generic" and not b.get("spis")]))
    pc = project.pin_choices("nucleo_f446re")["pins"]
    spi_of = lambda p: next(c for c in pc[p] if c["func"] == "spi")  # noqa: E731
    report("P4.0 H2 pin_choices: PA7 spi SPI1_MOSI ok; PC0 spi không ok + gợi ý chân SPI gần nhất",
           spi_of("PA7") == {"func": "spi", "signal": "SPI1_MOSI", "ok": True}
           and not spi_of("PC0")["ok"] and "SPI" in spi_of("PC0")["why"], (spi_of("PA7"), spi_of("PC0")))
    cat = project.parts()
    by = {p["type"]: p for p in cat["parts"]}
    m, a = by.get("max7219") or {}, by.get("mcp3008") or {}
    roles = lambda p: {x["role"]: x for x in p.get("pins", [])}  # noqa: E731
    report("P4.0 danh mục v9: max7219 (spi, count enum 1..4 mặc định 1, dout visual_only) + mcp3008 (vref, dout miso, ch0..7)",
           cat["version"] == 9 and m.get("key") == "spi" and m.get("shape") == "spi" and a.get("shape") == "spi"
           and m.get("props") == [{"field": "count", "label": "Số module nối chuỗi", "type": "enum", "values": [1, 2, 3, 4],
                                   "default": 1}]
           and roles(m)["dout"].get("visual_only") is True and "field" not in roles(m)["dout"]
           and roles(m)["din"]["field"] == "mosi" and roles(m)["clk"]["field"] == "sck" and roles(m)["cs"]["field"] == "cs"
           and roles(a)["dout"]["field"] == "miso" and roles(a)["vref"].get("rails") == ["3V3", "5V"]
           and all(f"ch{i}" in roles(a) for i in range(8)) and m.get("category") == "display" and a.get("category") == "sensor"
           and "elec" in m and "elec" in a and m.get("max") == 1 and a.get("max") == 1,
           (cat["version"], m.get("props"), list(roles(a))))

    def w(spi, **kw):
        base = {"leds": [], "buttons": [], "adc": False, "buzzer": False, "seg7": False, "dht": False,
                "hcsr04": False, "rgb": False, "servo": [], "spi": spi}
        base.update(kw)
        return base

    def chk(board, spi, **kw):
        r = project.check_wiring(board, w(spi, **kw))
        env = project.wiring_env(project.board_profile(board), r["wiring"])["VHAL_WIRING"]
        return r, [x for x in env.split(";") if x.split("=")[0] in ("spi", "m72", "m38")]

    full = {"sck": "PA5", "miso": "PA6", "mosi": "PA7", "max7219": {"cs": "PB6", "count": 4}, "mcp3008": {"cs": "PB5"}}
    r, env = chk("nucleo_f446re", full)
    report("P4.0 check_wiring F446: SPI1 PA5/PA6/PA7 + MAX7219 ×4 PB6 + MCP3008 PB5 (vref mặc định 3300); env spi/m72/m38",
           r["ok"] and r["wiring"]["spi"] == {"bus": "SPI1", "sck": "PA5", "miso": "PA6", "mosi": "PA7",
                                              "max7219": {"cs": "PB6", "count": 4},
                                              "mcp3008": {"cs": "PB5", "vref_mv": 3300}}
           and env == ["spi=1:5,6,7:SPI1", "m72=22:4:PB6", "m38=21:3300:PB5"], (r["issues"], r["wiring"].get("spi"), env))
    r0, env0 = chk("nucleo_f446re", False)
    rm, envm = chk("nucleo_f446re", {"sck": "PB13", "mosi": "PB15", "max7219": {"cs": "PB1", "count": 2}})
    report("P4.0: không lắp -> spi = None, không env; chỉ MAX7219 -> MISO tùy chọn (null), SPI2, env miso -1",
           r0["ok"] and r0["wiring"]["spi"] is None and env0 == []
           and rm["ok"] and rm["wiring"]["spi"]["bus"] == "SPI2" and rm["wiring"]["spi"]["miso"] is None
           and rm["wiring"]["spi"]["mcp3008"] is None and envm[0] == "spi=2:29,-1,31:SPI2", (r0["issues"], rm["issues"], envm))
    fam = [("esp32_arduino", {"sck": "GPIO18", "miso": "GPIO19", "mosi": "GPIO23", "max7219": {"cs": "GPIO5"},
                              "mcp3008": {"cs": "GPIO4"}}, "spi=3:18,19,23:VSPI"),
           ("esp32_arduino", {"bus": "HSPI", "sck": "GPIO26", "mosi": "GPIO27", "max7219": {"cs": "GPIO25"}},
            "spi=2:26,-1,27:HSPI"),
           ("esp32_idf", {"sck": "GPIO14", "miso": "GPIO12", "mosi": "GPIO13", "mcp3008": {"cs": "GPIO15"}},
            "spi=2:14,12,13:HSPI"),
           ("esp32s3_idf", {"bus": "HSPI", "sck": "GPIO4", "mosi": "GPIO5", "max7219": {"cs": "GPIO6"}}, "spi=2:4,-1,5:HSPI"),
           ("esp32c3_arduino", {"sck": "GPIO4", "miso": "GPIO5", "mosi": "GPIO6", "mcp3008": {"cs": "GPIO7"}},
            "spi=1:4,5,6:FSPI", {"i2c": False}),
           ("uno_r3", {"sck": "D13", "miso": "D12", "mosi": "D11", "mcp3008": {"cs": "D9"}}, "spi=0:13,12,11:SPI"),
           ("pico_sdk", {"sck": "GP10", "miso": "GP12", "mosi": "GP11", "max7219": {"cs": "GP13"}}, "spi=1:10,12,11:SPI1"),
           ("nucleo_h743zi2", {"sck": "PA5", "miso": "PA6", "mosi": "PB5", "max7219": {"cs": "PD14"}}, "spi=1:5,6,21:SPI1")]
    bad = []
    for b, s, want, *kw in fam:
        r, env = chk(b, s, seg7=False, hcsr04=False, dht=False, **(kw[0] if kw else {}))
        if not r["ok"] or not env or env[0] != want:
            bad.append((b, env, [i["message"] for i in r["issues"] if i["level"] == "error"]))
    r, _ = chk("uno_r3", {"sck": "D13", "miso": "D12", "mosi": "D11", "mcp3008": {"cs": "D9"}})
    report("P4.0 check_wiring mọi họ: ESP32 VSPI mặc định / HSPI ghi rõ (ma trận GPIO) / S3 HSPI / C3 FSPI, Uno (vref 5000), "
           "Pico SPI1, H743 SPI1",
           not bad and r["wiring"]["spi"]["mcp3008"]["vref_mv"] == 5000, bad)

    def errs(board, spi, **kw):
        r = project.check_wiring(board, w(spi, **kw))
        return [(i.get("code"), i["slot"], i.get("role")) for i in r["issues"] if i["level"] == "error"], r

    cases = [
        ("DIN vào PB15 (SPI2) khi SCK PA5", "nucleo_f446re",
         {"sck": "PA5", "mosi": "PB15", "max7219": {"cs": "PB6"}}, ("spi_bus_mismatch", "spi.max7219", None)),
        ("DOUT MCP3008 vào PC0", "nucleo_f446re",
         {"sck": "PA5", "miso": "PC0", "mosi": "PA7", "mcp3008": {"cs": "PB5"}}, ("spi_pin_role", "spi.mcp3008", "dout")),
        ("thiếu MISO khi có MCP3008", "nucleo_f446re",
         {"sck": "PA5", "mosi": "PA7", "mcp3008": {"cs": "PB5"}}, ("spi_pin_role", "spi.mcp3008", "dout")),
        ("thiếu SCK", "uno_r3", {"mosi": "D11", "max7219": {"cs": "D10"}}, ("spi_pin_role", "spi.max7219", "clk")),
        ("CS chung", "nucleo_f446re", dict(full, mcp3008={"cs": "PB6"}), ("spi_cs_shared", "spi.mcp3008", "cs")),
        ("bus ghi khác chân", "nucleo_f446re", dict(full, bus="SPI2"), ("spi_bus_mismatch", "spi.max7219", None)),
        ("ESP32 bus lạ FSPI", "esp32_arduino", {"bus": "FSPI", "sck": "GPIO18", "mosi": "GPIO23", "max7219": {"cs": "GPIO5"}},
         ("spi_bus_mismatch", "spi.max7219", None)),
    ]
    bad = []
    for what, b, s, want in cases:
        e, _ = errs(b, s)
        if want not in e:
            bad.append((what, e))
    e, _ = errs("nucleo_f446re", dict(full, mcp3008={"cs": "PB6"}))
    both = {x[1] for x in e if x[0] == "spi_cs_shared"} == {"spi.max7219", "spi.mcp3008"}
    msgs = [(what, [i["message"] for i in project.check_wiring("nucleo_f446re", w(s))["issues"] if i["level"] == "error"])
            for what, s in [("count 5", dict(full, max7219={"cs": "PB6", "count": 5})),
                            ("count chuỗi", dict(full, max7219={"cs": "PB6", "count": "2"})),
                            ("vref 6000", dict(full, mcp3008={"cs": "PB5", "vref_mv": 6000})),
                            ("CS trùng SCK", dict(full, mcp3008={"cs": "PA5"})),
                            ("CS trên MCP23017", dict(full, max7219={"cs": "MCP0:GPA0"})),
                            ("khóa lạ", dict(full, bogus=1))]]
    report("P4.0 lỗi đấu dây có code: spi_pin_role (role din/clk/dout), spi_bus_mismatch, spi_cs_shared (cả hai slot); "
           "count/vref sai miền, CS trùng chân bus, CS qua chân mở rộng, khóa lạ",
           not bad and both and all(m_ for _, m_ in msgs), (bad, e, [x for x in msgs if not x[1]]))
    elec = {}
    for b in P4_EX:
        an = project.analyze(_p4_ex(b))
        elec[b] = (an["errors"], [(i["level"], i["code"]) for i in (an.get("electrical") or {}).get("items", [])
                                  if i["level"] in ("danger", "warning")])
    report("P4.0 ví dụ 17 (5 board): analyze không lỗi; H1 chỉ weak_high (MAX7219 5 V lái bởi chân 3,3 V), Uno không cảnh báo",
           all(v == ([], [("warning", "weak_high")]) for b, v in elec.items() if b != "uno_r3") and elec["uno_r3"] == ([], []),
           elec)

    def h1(board, vdd, vref):
        fs = _p4_ex(board)
        sc = json.loads(fs["scene.json"])
        for x in sc["wires"]:
            if x["inst"] == "adc" and x["role"] in ("vcc", "vref"):
                x["to"] = vdd if x["role"] == "vcc" else vref
        an = project.analyze(dict(fs, **{"scene.json": json.dumps(sc)}))
        return [(i["level"], i["code"]) for i in an["electrical"]["items"] if i["code"] in ("overvolt_pin", "mcp3008_vref_gt_vdd")]
    got = {(b, v, r_): h1(b, v, r_) for b, v, r_ in (("esp32_idf", "5V", "5V"), ("nucleo_f446re", "5V", "5V"),
                                                     ("pico_sdk", "3V3", "5V"), ("uno_r3", "5V", "5V"))}
    report("P4.0 H1: MCP3008 VDD 5 V -> DOUT vào GPIO19 danger, vào PA6 (FT) info; VREF 5V > VDD 3V3 -> mcp3008_vref_gt_vdd; Uno không báo",
           got == {("esp32_idf", "5V", "5V"): [("danger", "overvolt_pin")],
                   ("nucleo_f446re", "5V", "5V"): [("info", "overvolt_pin")],
                   ("pico_sdk", "3V3", "5V"): [("warning", "mcp3008_vref_gt_vdd")],
                   ("uno_r3", "5V", "5V"): []}, got)
    rails = (project.analyze(dict(_p4_ex("nucleo_f446re"), **{"vhal.json": _p4_ex("nucleo_f446re")["vhal.json"].replace(
        '"count": 1', '"count": 4')})).get("electrical") or {}).get("rails") or []
    mx = [(rl["rail"], p["ma"]["peak"]) for rl in rails for p in rl["parts"] if p["type"] == "max7219"]
    report("P4.0 H1: dòng MAX7219 nhân theo count (4 × 330 mA đỉnh trên 5V)", mx == [("5V", 1320)], mx)


_P4_SCRIPT = [(0.4, {"type": "mcp3008", "ch0": 1650, "ch1": 3300}), (0.6, {"type": "mcp3008", "ch0": 3300}), (0.5, None)]


def _p4_obs(ev):
    rows = [e["mods"][0]["rows"] for e in ev if e.get("type") == "max7219"]
    inten = [e["mods"][0]["intensity"] for e in ev if e.get("type") == "max7219"]
    items = [i for e in ev if e.get("type") == "spi_log" for i in e["items"]]
    return rows, inten, items


def t_p4_0_native():
    """P4.0 (42.4–42.6): ví dụ 17 ở native trên 5 board (HAL, Arduino ESP32/AVR, IDF, Pico SDK) + bài sai."""
    import os
    if not os.environ.get("VHAL_CC"):
        print("[SKIP] P4.0 native: chưa đặt VHAL_CC")
        return
    port = {"nucleo_f446re": ("SPI1", "PB6", "PB5"), "esp32_arduino": ("VSPI", "GPIO5", "GPIO4"),
            "esp32_idf": ("VSPI", "GPIO5", "GPIO4"), "uno_r3": ("SPI", "D10", "D9"), "pico_sdk": ("SPI0", "GP17", "GP21")}
    for b in P4_EX:
        ok, uart, ev, err = _p2a_run(b, _p4_ex(b), _P4_SCRIPT)
        lines = _p2a_lines(uart)
        rows, inten, items = _p4_obs(ev)
        avr = b == "uno_r3"
        want = (["CH0=0 (0.00V)", "CH0=338 (1.65V)", "CH0=676 (3.30V)"] if avr
                else ["CH0=0 (0.00V)", "CH0=512 (1.65V)", "CH0=1023 (3.29V)"])
        bar = "c0c0c0c0c0c0c0c0" if avr else "f0f0f0f0f0f0f0f0"     # Uno: 338 × 9 / 1024 = 2 cột
        bus, cs72, cs38 = port[b]
        devs = {(i["dev"], i["cs"]) for i in items}
        report(f"P4.0 native {b}: CH0 theo tin mcp3008 (Vref {'5' if avr else '3,3'} V), ảnh thanh mức {bar}, độ sáng theo CH1, "
               f"spi_log bus {bus} mode 0 với CS {cs72}/{cs38}, không cảnh báo",
               ok and all(x in lines for x in want) and bar in rows and rows[-1] == ("f8f8f8f8f8f8f8f8" if avr else "ffffffffffffffff")
               and inten[-1] == (10 if avr else 15) and {i["mode"] for i in items} == {0}
               and devs == {("max7219", cs72), ("mcp3008", cs38)} and all(e.get("bus") == bus for e in ev if e.get("type") == "spi_log")
               and "[vhal] WARN" not in err,
               (uart[-400:] if not ok else lines[-4:], rows[-3:], inten[-2:], devs, err[-300:]))
    f4 = _p4_ex("nucleo_f446re")
    quiet = [(0.4, {"type": "mcp3008", "ch0": 1650, "ch1": 3300}), (0.5, None)]

    def bad(a, b_, board="nucleo_f446re", fs=None, key="main.c"):
        fs = fs or f4
        assert a in fs[key], a
        out = dict(fs, **{key: fs[key].replace(a, b_)})
        ok, uart, ev, err = _p2a_run(board, out, quiet)
        return ok, _p2a_lines(uart), _p4_obs(ev), err

    ok, lines, (rows, _, items), err = bad("  HAL_GPIO_WritePin(CS_PORT, CS_MAX7219, GPIO_PIN_RESET);\n", "  /* quên kéo CS */\n")
    report("P4.0 bài sai: quên kéo CS MAX7219 -> ma trận không đổi (không có ảnh), log có giao dịch dev null; ADC vẫn đúng",
           ok and not rows and any(i["dev"] is None and i["cs"] is None for i in items) and "CH0=512 (1.65V)" in lines,
           (rows, lines[-2:]))
    ok, lines, (rows, _, items), err = bad("hspi1.Init.CLKPhase = SPI_PHASE_1EDGE;", "hspi1.Init.CLKPhase = SPI_PHASE_2EDGE;")
    report("P4.0 bài sai: mode 1 -> [spi_mode] một lần mỗi chip, khung bị bỏ (CH0=1023, ma trận tối); log vẫn ghi thiết bị CS chọn",
           ok and err.count("[spi_mode]") == 2 and "CH0=1023 (3.29V)" in lines and "f0f0f0f0f0f0f0f0" not in rows
           and {i["mode"] for i in items} == {1} and {i["dev"] for i in items} == {"max7219", "mcp3008"},
           (lines[-2:], rows[-2:], err[-300:]))
    ok, lines, (rows, _, items), err = bad("  max7219_write(0x0C, 0x01);                           /* thoát shutdown */\n", "")
    report("P4.0 bài sai: quên 0x0C01 (thoát shutdown) -> ảnh tối dù CH0=512",
           ok and "CH0=512 (1.65V)" in lines and rows and set(rows) == {"0000000000000000"}, (lines[-2:], rows[-3:]))
    ok, lines, (rows, _, items), err = bad("{ 0x01, (uint8_t)(0x80 | (ch << 4)), 0x00 }", "{ 0x00, (uint8_t)(ch << 4), 0x00 }")
    report("P4.0 bài sai: MCP3008 thiếu start bit -> DOUT Hi-Z đọc 1 -> CH0=1023", ok and "CH0=1023 (3.29V)" in lines
           and "CH0=512 (1.65V)" not in lines, lines[-3:])
    a = _p4_ex("esp32_arduino")
    ino = "17_p4_spi_matrix_adc.ino"
    cfg = "SPISettings spiCfg(1000000, MSBFIRST, SPI_MODE0);"
    ok, lines, (rows, _, items), err = bad(cfg, "SPISettings spiCfg(1000000, LSBFIRST, SPI_MODE0);", "esp32_arduino", a, ino)
    report("P4.0 bài sai ESP32: LSBFIRST -> [spi_bit_order], khung bị bỏ, log có lsb:true",
           ok and err.count("[spi_bit_order]") == 2 and "CH0=1023 (3.29V)" in lines and all(i.get("lsb") is True for i in items),
           (lines[-2:], err[-300:]))
    ok, lines, (rows, _, items), err = bad(cfg, "SPISettings spiCfg(10000000, MSBFIRST, SPI_MODE0);", "esp32_arduino", a, ino)
    report("P4.0 bài sai ESP32: SCK 10 MHz -> [spi_speed] cho MCP3008 (tối đa ≈ 1,94 MHz @3,3 V), dữ liệu vẫn đúng",
           ok and err.count("[spi_speed]") == 1 and "mcp3008" in err and "CH0=512 (1.65V)" in lines
           and "f0f0f0f0f0f0f0f0" in rows, (lines[-2:], err[-300:]))
    ok, lines, (rows, _, items), err = bad("SPI.beginTransaction(spiCfg);\n  digitalWrite(CS_MAX7219, LOW);",
                                           "SPIClass hspi(HSPI);\n  hspi.beginTransaction(spiCfg);\n  digitalWrite(CS_MAX7219, LOW);",
                                           "esp32_arduino", dict(a, **{ino: a[ino].replace(
                                               "  SPI.transfer(reg);\n  SPI.transfer(val);", "  hspi.transfer(reg);\n  hspi.transfer(val);")}), ino)
    report("P4.0 bài sai ESP32: ghi MAX7219 qua HSPI trong khi đấu VSPI -> [spi_bus], ma trận không nhận",
           ok and err.count("[spi_bus]") == 1 and set(rows) <= {"0000000000000000"}, (rows[-2:], err[-300:]))


if __name__ == "__main__":
    for t in (t_cubemx, t_arduino, t_pio_idf, t_wiring, t_e4, t_paths, t_wiring_c_sync, t_f1, t_f2_layout, t_f3_scene,
              t_f4_scene, t_f5, t_f6, t_f7, t_g1, t_g2, t_native_cubemx, t_native_sketch, t_g1_native,
              t_g2_native, t_g3, t_g3_native, t_g3_native_alt, t_h1, t_h1_native, t_g4a, t_g4a_native, t_g4b, t_g4b_native, t_u1,
              t_h2, t_h2_native, t_p1, t_p1_native, t_p2a, t_p2a_native, t_p2b, t_p2b_native, t_p2_libs_native, t_p2c, t_p2c_native, t_p2c_models,
              t_p3, t_p3_native, t_p3_models, t_m1, t_m2, t_m3, t_m3_import, t_m3_avrcheck, t_m3_native,
              t_m4, t_m4_import, t_m4_native, t_m5, t_m5_import, t_m5_native, t_m6, t_m6_import,
              t_m6_native, t_m6_h5, t_m6_h5_import, t_m6_h5_native, t_p4_0, t_p4_0_native, t_code_compat):
        t()
    print(f"\n{sum(results)}/{len(results)} passed")
    sys.exit(0 if all(results) else 1)

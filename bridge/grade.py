"""Virtual-clock scenario interpreter, adapted from the runtime reference.

Evaluation/consumption order deliberately matches check_labs.py (PROJECT_SPEC 10).
No runtime dependency on c-runtime/tests or its compiler.
"""
import argparse
from contextlib import nullcontext, suppress
from concurrent.futures import ThreadPoolExecutor
import json
import math
import os
from pathlib import Path
import queue
import re
import subprocess
import sys
import threading
import time

from .boards import ROOT, get_board, load_manifest
from .compiler import CompilationError, compile_code
from .avr import check as check_avr
from .launch import retry_launch
from .emulator import EMULATOR_SLOTS, EmulatorBackend, LeaseProxy, PoolThread
from .process_control import ProcessTree, spawn_options, stop_sync
from .grading_control import GradeControl, GradeCancelled, CANCELLED, current_control
from .sensors import parse_rtc_time
from .runner import I2C_SENSOR_FIELDS, OUTPUT_SLOTS, part_count, validate_input, validate_ws2812
from .spi import matrix_count, validate_max7219
from .projects import prepare, runtime as project_runtime, slot_limit

W, H = 128, 64
RESET_OUTPUTS = {"motor": {"dir": 0, "duty": 0, "brake": False},
                 "stepper": {"pos": 0, "deg": 0.0}, "sr595": {"q": 0}}
READY_TIMEOUT_S = 10.0   # chấm bài: rộng tay hơn Run (3 s) vì AV có thể quét exe mới build
REAL_TIMEOUT_S = 5.0
_EOF = object()

SEG7_CHARS = {
    0x3F: "0", 0x06: "1", 0x5B: "2", 0x4F: "3", 0x66: "4", 0x6D: "5", 0x7D: "6", 0x07: "7", 0x27: "7",
    0x7F: "8", 0x6F: "9", 0x67: "9", 0x77: "A", 0x7C: "b", 0x39: "C", 0x58: "c", 0x5E: "d", 0x79: "E",
    0x71: "F", 0x3D: "G", 0x76: "H", 0x74: "h", 0x30: "I", 0x1E: "J", 0x38: "L", 0x54: "n", 0x5C: "o",
    0x73: "P", 0x50: "r", 0x78: "t", 0x3E: "U", 0x1C: "u", 0x6E: "y", 0x40: "-",
    0x08: "_", 0x63: "°", 0x00: " ",
}


def seg7_text(data, on):
    """Decode TM1637 exactly as the reference: colon at digit 1, dots elsewhere."""
    if not on or data is None:
        return ""
    text = ""
    for index, byte in enumerate(data):
        text += SEG7_CHARS.get(byte & 0x7F, "?")
        if byte & 0x80:
            text += ":" if index == 1 else "."
    return text


class ScenarioError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Validate (10.3)
# ---------------------------------------------------------------------------

def _idx(v, n, what, where):
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < n:
        raise ScenarioError(f"{where}: {what} phải là số nguyên 0..{n - 1}, nhận {v!r}")


def _ms(v, what, where, minimum=0):
    if not isinstance(v, int) or isinstance(v, bool) or v < minimum:
        raise ScenarioError(f"{where}: {what} phải là số nguyên >= {minimum}, nhận {v!r}")


def _keys(d, allowed, where):
    extra = set(d) - set(allowed)
    if extra:
        raise ScenarioError(f"{where}: khóa lạ {sorted(extra)}")


def validate_temp(value, where):
    if type(value) not in (int, float) or not -55 <= value <= 125:
        raise ScenarioError(f"{where}: temp phải là số -55..125 (°C), nhận {value!r}")


def validate_dht(value, where):
    if not isinstance(value, dict) or set(value) != {"temp", "hum"}:
        raise ScenarioError(f"{where}: dht cần temp và hum")
    for key, low, high in (("temp", -40, 80), ("hum", 0, 100)):
        number = value[key]
        if type(number) not in (int, float) or not low <= number <= high:
            raise ScenarioError(f"{where}: dht.{key} ngoài {low}..{high}")


def validate_distance(value, where):
    if type(value) is not int or not (value == 0 or 20 <= value <= 4000):
        raise ScenarioError(f"{where}: distance cần 0 hoặc 20..4000 mm")


def validate_weight_g(value, where):
    if type(value) not in (int, float) or not -5000 <= value <= 50000:
        raise ScenarioError(f"{where}: khối lượng phải là số -5000..50000 (g), nhận {value!r}")


def validate_weight(value, where):
    if not isinstance(value, dict) or set(value) != {"ch", "g"}:
        raise ScenarioError(f"{where}: weight cần ch và g")
    _idx(value["ch"], slot_limit("hx711"), "weight.ch", where)
    validate_weight_g(value["g"], where + ".weight.g")


def validate_rtc(value, where):
    if parse_rtc_time(value) is None:
        raise ScenarioError(f"{where}: rtc cần giờ hợp lệ YYYY-MM-DDTHH:MM:SS, năm 2000..2099")


def weight_event(ch, grams):
    return {"type": "weight", "ch": ch, "mg": int(round(grams * 1000))}


def sensor_event(key, value):
    if key == "dht":
        return {"type": key, **{k: int(round(v * 1000)) for k, v in value.items()}}
    return {"type": key, "mm": value}


def validate_ds18b20(value, where, wiring=None):
    if not isinstance(value, dict) or set(value) != {"id", "temp"}:
        raise ScenarioError(f"{where}: ds18b20 cần id và temp (m°C)")
    event = validate_input(dict(value, type="ds18b20"), wiring)
    if event is None:
        raise ScenarioError(f"{where}: ds18b20 cần id nguyên trong bus đã lắp và temp nguyên -55000..125000 m°C")
    return event


def validate_mcp3008(value, where, wiring=None):
    event = validate_input(dict(value, type="mcp3008"), wiring) if isinstance(value, dict) else None
    if event is None:
        raise ScenarioError(f"{where}: mcp3008 cần ít nhất một kênh ch0..ch7 nguyên 0..5500 mV và part đã lắp")
    return event


def validate_cond(c, where, in_hold=False):
    if not isinstance(c, dict) or not c:
        raise ScenarioError(f"{where}: điều kiện phải là object")
    if "all" in c or "any" in c:
        k = "all" if "all" in c else "any"
        _keys(c, [k], where)
        if not isinstance(c[k], list) or not c[k]:
            raise ScenarioError(f"{where}: '{k}' phải là mảng không rỗng")
        for i, sub in enumerate(c[k]):
            validate_cond(sub, f"{where}.{k}[{i}]", in_hold)
    elif "max7219" in c:
        _keys(c, ["max7219"], where)
        value = c["max7219"]
        if not isinstance(value, dict):
            raise ScenarioError(f"{where}: max7219 cần mod và rows")
        _keys(value, ["mod", "rows"], where)
        _idx(value.get("mod"), 4, "max7219.mod", where)
        if not isinstance(value.get("rows"), str) or re.fullmatch(r"[0-9a-fA-F]{16}", value["rows"]) is None:
            raise ScenarioError(f"{where}: max7219.rows cần 16 ký tự hex")
    elif "ws2812" in c:
        _keys(c, ["ws2812", "rgb", "tol"], where)
        _idx(c["ws2812"], 64, "ws2812", where)
        if not isinstance(c.get("rgb"), str) or re.fullmatch(r"[0-9a-fA-F]{6}", c["rgb"]) is None:
            raise ScenarioError(f"{where}: ws2812.rgb cần 6 ký tự hex")
        _idx(c.get("tol", 0), 256, "ws2812.tol", where)
    elif any(k in c for k in OUTPUT_SLOTS):
        kind = next(k for k in OUTPUT_SLOTS if k in c)
        _keys(c, [kind, "dir", "min", "max"] if kind == "motor" else [kind, "min", "max"] if kind == "stepper" else [kind, "is"], where)
        _idx(c[kind], slot_limit(OUTPUT_SLOTS[kind]), kind, where)
        if kind == "sr595":
            _idx(c.get("is"), 256, "sr595.is", where)
        else:
            low, high = c.get("min", 0), c.get("max", 255)
            if kind == "motor":
                if "dir" in c and (type(c["dir"]) is not int or c["dir"] not in (-1, 0, 1)):
                    raise ScenarioError(f"{where}: motor.dir cần -1, 0 hoặc 1")
                _idx(low, 256, "motor.min", where)
                _idx(high, 256, "motor.max", where)
            elif type(c.get("min")) is not int or type(c.get("max")) is not int:
                raise ScenarioError(f"{where}: stepper cần min/max nguyên (nửa bước)")
            if low > high:
                raise ScenarioError(f"{where}: {kind}.min phải <= max")
    elif "gpio" in c:
        _keys(c, ["gpio", "is"], where)
        _idx(c["gpio"], slot_limit("leds"), "gpio", where)
        if c.get("is") not in (0, 1):
            raise ScenarioError(f"{where}: gpio cần 'is' = 0|1")
    elif "pwm" in c:
        _keys(c, ["pwm", "is", "min", "max"], where)
        _idx(c["pwm"], slot_limit("leds"), "pwm", where)
        if "is" in c:
            if "min" in c or "max" in c:
                raise ScenarioError(f"{where}: pwm dùng 'is' HOẶC 'min'/'max'")
            _idx(c["is"], 256, "is", where)
        else:
            if "min" not in c or "max" not in c:
                raise ScenarioError(f"{where}: pwm cần 'is' hoặc cả 'min' và 'max'")
            _idx(c["min"], 256, "min", where)
            _idx(c["max"], 256, "max", where)
    elif "uart" in c or "uart_re" in c:
        k = "uart" if "uart" in c else "uart_re"
        _keys(c, [k], where)
        if in_hold:
            raise ScenarioError(f"{where}: không dùng '{k}' trong 'hold'")
        if not isinstance(c[k], str) or not c[k]:
            raise ScenarioError(f"{where}: '{k}' phải là chuỗi không rỗng")
        if k == "uart_re":
            try:
                re.compile(c[k])
            except re.error as e:
                raise ScenarioError(f"{where}: regex sai: {e}") from None
    elif "tone" in c:
        _keys(c, ["tone"], where)
        tone = c["tone"]
        if isinstance(tone, dict):
            _keys(tone, ["min", "max"], where + ".tone")
            _ms(tone.get("min"), "tone.min", where)
            _ms(tone.get("max"), "tone.max", where)
        else:
            _ms(tone, "tone", where)
    elif "seg7" in c:
        _keys(c, ["seg7"], where)
        if not isinstance(c["seg7"], str):
            raise ScenarioError(f'{where}: seg7 phải là chuỗi ("" = màn hình tắt)')
    elif "lcd" in c:
        _keys(c, ["lcd", "is", "re"], where)
        _idx(c["lcd"], 4 if project_runtime().parts()["version"] >= 2 else 2, "lcd", where)
        if ("is" in c) == ("re" in c) or not isinstance(c.get("is", c.get("re")), str):
            raise ScenarioError(f"{where}: lcd cần is hoặc re dạng chuỗi")
        if "re" in c:
            try:
                re.compile(c["re"])
            except re.error as exc:
                raise ScenarioError(f"{where}: regex sai: {exc}") from exc
    elif "servo" in c:
        _keys(c, ["servo", "min", "max"], where)
        _idx(c["servo"], slot_limit("servo"), "servo", where)
        low, high = c.get("min"), c.get("max")
        if any(type(v) not in (int, float) for v in (low, high)) or not 0 <= low <= high <= 180:
            raise ScenarioError(f"{where}: servo cần min/max trong 0..180")
    elif "rgb" in c:
        _keys(c, ["rgb", "tol"], where)
        if not isinstance(c["rgb"], list) or len(c["rgb"]) != 3:
            raise ScenarioError(f"{where}: rgb cần [r,g,b]")
        for v in c["rgb"]:
            _idx(v, 256, "rgb", where)
        _ms(c.get("tol", 10), "tol", where)
    elif "oled" in c:
        _keys(c, ["oled", "is"], where)
        xy = c["oled"]
        if not (isinstance(xy, list) and len(xy) == 2):
            raise ScenarioError(f"{where}: oled cần [x, y]")
        _idx(xy[0], W, "x", where)
        _idx(xy[1], H, "y", where)
        if c.get("is") not in (0, 1):
            raise ScenarioError(f"{where}: oled cần 'is' = 0|1")
    else:
        raise ScenarioError(f"{where}: điều kiện không rõ {sorted(c)}")


ACTIONS = (*I2C_SENSOR_FIELDS, "mcp3008", "ds18b20", "joystick", "encoder", "encoder_sw", "key", "wait", "btn", "press", "adc", "temp", "dht", "distance", "weight", "rtc", "uart", "expect", "hold", "period")


def validate_step(s, where):
    if not isinstance(s, dict):
        raise ScenarioError(f"{where}: bước phải là object")
    acts = [k for k in ACTIONS if k in s]
    if len(acts) != 1:
        raise ScenarioError(f"{where}: cần đúng 1 hành động trong {ACTIONS}, có {acts}")
    a = acts[0]
    if "desc" in s and not isinstance(s["desc"], str):
        raise ScenarioError(f"{where}: desc phải là chuỗi")
    if a == "mcp3008":
        _keys(s, [a, "desc"], where)
        validate_mcp3008(s[a], where)
    elif a == "ds18b20":
        _keys(s, [a, "desc"], where)
        validate_ds18b20(s[a], where)
    elif a in I2C_SENSOR_FIELDS:
        _keys(s, [a, "desc"], where)
        value = s[a]
        if not isinstance(value, dict):
            raise ScenarioError(f"{where}: {a} phải là object chứa ít nhất một trường cảm biến")
        _keys(value, I2C_SENSOR_FIELDS[a], where + "." + a)
        if validate_input(dict(value, type=a)) is None:
            ranges = ", ".join(f"{key} nguyên {low}..{high}" for key, (low, high) in I2C_SENSOR_FIELDS[a].items())
            raise ScenarioError(f"{where}: {a} cần ít nhất một trường hợp lệ: {ranges}; không nhận bool")
    elif a == "joystick":
        _keys(s, ["joystick", "desc"], where)
        value = s[a]
        if not isinstance(value, dict):
            raise ScenarioError(f"{where}: joystick phải là object chứa id và ít nhất một trường x, y, sw")
        _keys(value, ["id", "x", "y", "sw"], where + ".joystick")
        if validate_input(dict(value, type="joystick")) is None:
            raise ScenarioError(f"{where}: joystick cần id hợp lệ, ít nhất một trường x/y nguyên 0..4095 hoặc sw nguyên 0/1; không nhận bool")
    elif a in ("encoder", "encoder_sw"):
        field = "steps" if a == "encoder" else "state"
        _keys(s, [a, field, "desc"], where)
        _idx(s[a], slot_limit("encoders"), a, where)
        event = {"type": "encoder", "id": s[a], "steps" if a == "encoder" else "sw": s.get(field)}
        if validate_input(event) is None:
            required = "số nguyên khác 0 trong -100..100" if a == "encoder" else "số nguyên 0/1"
            raise ScenarioError(f"{where}: {a}.{field} cần {required}, nhận {s.get(field)!r}")
    elif a == "key":
        _keys(s, ["key", "ms", "state", "desc"], where)
        if ("ms" in s) == ("state" in s):
            raise ScenarioError(f"{where}: key cần đúng một trong ms hoặc state")
        if validate_input({"type": "keypad", "key": s["key"], "state": s.get("state", 1)}) is None:
            raise ScenarioError(f"{where}: key cần một phím 0-9 A-D * # và state 0/1")
        if "ms" in s:
            _ms(s["ms"], "key.ms", where, 1)
    elif a == "wait":
        _keys(s, ["wait", "desc"], where); _ms(s["wait"], "wait", where, 1)
    elif a == "btn":
        _keys(s, ["btn", "state", "desc"], where); _idx(s["btn"], slot_limit("buttons"), "btn", where)
        if s.get("state") not in (0, 1):
            raise ScenarioError(f"{where}: btn cần 'state' = 0|1")
    elif a == "press":
        _keys(s, ["press", "ms", "desc"], where); _idx(s["press"], slot_limit("buttons"), "press", where)
        _ms(s.get("ms", 100), "ms", where, 1)
    elif a == "adc":
        _keys(s, ["adc", "val", "desc"], where); _idx(s["adc"], slot_limit("adc"), "adc", where)
        _idx(s.get("val"), 4096, "val", where)
    elif a == "uart":
        _keys(s, ["uart", "desc"], where)
        if not isinstance(s["uart"], str) or not s["uart"]:
            raise ScenarioError(f"{where}: uart phải là chuỗi không rỗng")
    elif a == "temp":
        _keys(s, ["temp", "desc"], where)
        validate_temp(s["temp"], where)
    elif a in ("dht", "distance"):
        _keys(s, [a, "desc"], where)
        (validate_dht if a == "dht" else validate_distance)(s[a], where)
    elif a in ("weight", "rtc"):
        _keys(s, [a, "desc"], where)
        (validate_weight if a == "weight" else validate_rtc)(s[a], where)
    elif a == "expect":
        _keys(s, ["expect", "within", "desc"], where)
        validate_cond(s["expect"], where + ".expect"); _ms(s.get("within", 0), "within", where)
    elif a == "hold":
        _keys(s, ["hold", "for", "desc"], where)
        validate_cond(s["hold"], where + ".hold", in_hold=True); _ms(s.get("for"), "for", where, 1)
    elif a == "period":
        _keys(s, ["period", "ms", "tol", "cycles", "within", "desc"], where)
        p = s["period"]
        if not isinstance(p, dict) or set(p) != {"gpio"}:
            raise ScenarioError(f"{where}: period cần {{\"gpio\": i}}")
        _idx(p["gpio"], slot_limit("leds"), "gpio", where)
        _ms(s.get("ms"), "ms", where, 1); _ms(s.get("tol"), "tol", where)
        _ms(s.get("cycles"), "cycles", where, 1); _ms(s.get("within"), "within", where, 1)


def validate_scenario(sc):
    if not isinstance(sc, dict) or type(sc.get("version")) is not int or sc["version"] != 1:
        raise ScenarioError("scenario: cần \"version\": 1")
    _keys(sc, ["version", "title", "tests", "real_timeout_s"], "scenario")
    timeout = sc.get("real_timeout_s", REAL_TIMEOUT_S)
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ScenarioError("scenario: real_timeout_s phải là số dương hữu hạn")
    if "title" in sc and not isinstance(sc["title"], str):
        raise ScenarioError("scenario: title phải là chuỗi")
    tests = sc.get("tests")
    if not isinstance(tests, list) or not tests:
        raise ScenarioError("scenario: 'tests' phải là mảng không rỗng")
    names = set()
    for ti, t in enumerate(tests):
        where = f"test {ti + 1}"
        if not isinstance(t, dict):
            raise ScenarioError(f"{where}: phải là object")
        _keys(t, ["name", "points", "initial", "steps"], where)
        if not isinstance(t.get("name"), str) or not t["name"]:
            raise ScenarioError(f"{where}: thiếu 'name'")
        if t["name"] in names:
            raise ScenarioError(f"{where}: trùng tên '{t['name']}'")
        names.add(t["name"])
        _ms(t.get("points", 1), "points", where)
        ini = t.get("initial", {})
        if not isinstance(ini, dict):
            raise ScenarioError(f"{where}: initial phải là object")
        _keys(ini, ["btn", "adc", "temp", "dht", "distance", "weight", "rtc", "keypad", "ds18b20", "mcp3008"], where + ".initial")
        if "mcp3008" in ini:
            validate_mcp3008(ini["mcp3008"], where + ".initial.mcp3008")
        if "ds18b20" in ini:
            values = ini["ds18b20"]
            if not isinstance(values, dict):
                raise ScenarioError(f"{where}.initial.ds18b20: cần map id chuỗi → m°C")
            for index, temp in values.items():
                if index not in ("0", "1", "2", "3"):
                    raise ScenarioError(f"{where}.initial.ds18b20: id phải là chuỗi 0..3")
                validate_ds18b20({"id": int(index), "temp": temp}, where + ".initial.ds18b20")
        if "keypad" in ini:
            keys = ini["keypad"]
            if not isinstance(keys, list) or any(validate_input({"type": "keypad", "key": k, "state": 1}) is None for k in keys):
                raise ScenarioError(f"{where}.initial.keypad: cần danh sách phím 0-9 A-D * #")
        if "rtc" in ini:
            validate_rtc(ini["rtc"], where + ".initial.rtc")
        if "weight" in ini:
            values = ini["weight"]
            context = where + ".initial.weight"
            if not isinstance(values, dict) or not values:
                raise ScenarioError(f"{context}: phải là object với kênh 0..1")
            for ch, grams in values.items():
                if ch not in {str(i) for i in range(slot_limit("hx711"))}:
                    raise ScenarioError(f"{context}: kênh phải là chuỗi 0 hoặc 1, nhận {ch!r}")
                validate_weight_g(grams, context + "." + ch)
        if "temp" in ini:
            validate_temp(ini["temp"], where + ".initial.temp")
        for sensor, validator in (("dht", validate_dht), ("distance", validate_distance)):
            if sensor in ini:
                validator(ini[sensor], where + ".initial")
        for kind, count, maximum in (("btn", slot_limit("buttons"), 2), ("adc", slot_limit("adc"), 4096)):
            values = ini.get(kind, {})
            context = where + ".initial." + kind
            if not isinstance(values, dict):
                raise ScenarioError(f"{context}: phải là object")
            for i, v in values.items():
                if not isinstance(i, str) or not i.isascii() or not i.isdigit():
                    raise ScenarioError(f"{context}: chỉ số không hợp lệ {i!r}")
                _idx(int(i), count, kind, context)
                _idx(v, maximum, "state" if kind == "btn" else "val", context)
        steps = t.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ScenarioError(f"{where}: 'steps' phải là mảng không rỗng")
        for si, s in enumerate(steps):
            validate_step(s, f"{where} '{t['name']}' bước {si + 1}")
    return sc


# ---------------------------------------------------------------------------
# Firmware chạy với đồng hồ ảo
# ---------------------------------------------------------------------------

class TestAbort(Exception):
    """Lỗi chạy (10.4): test được 0 điểm."""


class VFirmware:
    def __init__(self, exe, env, initial, real_timeout, *, emulator=False, wiring=None):
        env = dict(env)
        env["VHAL_CLOCK"] = "virtual"
        self.control = current_control.get()
        self.tree = ProcessTree(require_job=os.name == "nt") if emulator or os.name == "nt" or self.control else None
        self.proxy = None
        if emulator and env.get("VHAL_RENODE_POOL"):
            self.proxy = LeaseProxy(env["VHAL_RENODE_POOL"], self.tree)
            env = self.proxy.environment(env)
        command = [str(exe)] if isinstance(exe, (str, os.PathLike)) else list(exe)
        try:
            with self.control.spawning() if self.control else nullcontext():
                self.p = retry_launch(subprocess.Popen, command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.PIPE, env=env, **(spawn_options() if self.tree else {}))
                if self.tree:
                    self.tree.attach(self.p.pid)
                if self.control:
                    self.control.register(self.p, self.tree)
        except BaseException:
            if hasattr(self, "p") and self.tree:
                stop_sync(self.p, self.tree, grace=0)
                del self.p
            if self.proxy:
                self.proxy.close()
            if self.tree:
                self.tree.close()
            raise
        self.q = queue.Queue()
        self.emulator = emulator
        self.stderr = []
        self.real_timeout = real_timeout
        self.now = 0
        self.gpio = [0] * slot_limit("leds")
        self.gpio_changed = [0] * slot_limit("leds")
        self.pwm = [0] * slot_limit("leds")
        self.lcd = None
        self.outputs = {(kind, i): dict(reset, type=kind, id=i)
                        for kind, reset in RESET_OUTPUTS.items()
                        for i in range(slot_limit(OUTPUT_SLOTS[kind]))}
        self.servo = [None] * slot_limit("servo")
        self.rgb = None
        self.ws2812 = None  # No runtime frame is different from black.
        self.max7219 = None
        self.wiring = wiring
        self.oled = None
        self.tone = 0
        self.seg7 = None
        self.seg7_on = 0
        self.uart = ""            # văn bản UART (uart_tx không raw)
        self.cursor = 0
        self.edges = [[] for _ in range(slot_limit("leds"))]     # thời điểm cạnh lên
        self.readers = [threading.Thread(target=self._out, daemon=True),
                        threading.Thread(target=self._err, daemon=True)]
        for reader in self.readers:
            reader.start()
        ready_timeout = 60 if emulator else READY_TIMEOUT_S
        ev = self._next(ready_timeout)
        if ev is None or ev is _EOF or ev.get("type") != "ready":
            raise TestAbort(f"Firmware không gửi ready trong {ready_timeout:g} s (thiếu vhal_init() / HAL_Init() / setup()?)")
        if ev.get("clock") != "virtual":
            raise TestAbort("Runtime không hỗ trợ đồng hồ ảo (ready thiếu \"clock\":\"virtual\")")
        for i, v in sorted(initial.get("btn", {}).items()):
            self.send({"type": "btn", "id": int(i), "state": v})
        for i, v in sorted(initial.get("adc", {}).items()):
            self.send({"type": "adc", "ch": int(i), "val": v})
        if "temp" in initial:
            self.send({"type": "temp", "val": int(round(initial["temp"] * 1000))})
        for sensor in ("dht", "distance"):
            if sensor in initial:
                self.send(sensor_event(sensor, initial[sensor]))
        for ch, grams in sorted(initial.get("weight", {}).items()):
            self.send(weight_event(int(ch), grams))
        if "rtc" in initial:
            self.send({"type": "rtc", "time": initial["rtc"]})
        for key in initial.get("keypad", []):
            self.send({"type": "keypad", "key": key, "state": 1})
        for index in range(part_count(wiring, "onewire", "sensors", 4)):
            self.send({"type": "ds18b20", "id": index,
                       "temp": initial.get("ds18b20", {}).get(str(index), 25000)})
        if "mcp3008" in initial:
            self.send(validate_mcp3008(initial["mcp3008"], "initial.mcp3008", wiring))
        self.send({"type": "sync"})

    def _out(self):
        for raw in self.p.stdout:
            try:
                event = json.loads(raw)
                if isinstance(event, dict):
                    self.q.put(event)
            except ValueError:
                pass
        self.q.put(_EOF)

    def _err(self):
        for raw in self.p.stderr:
            self.stderr.append(raw.decode("utf-8", "replace").rstrip("\r\n"))

    def send(self, ev):
        if self.control:
            self.control.check()
        try:
            self.p.stdin.write((json.dumps(ev) + "\n").encode())
            self.p.stdin.flush()
        except OSError:
            pass

    def _next(self, timeout):
        if self.control:
            deadline = time.monotonic() + timeout
            while True:
                self.control.check()
                remaining = deadline - time.monotonic()
                if remaining <= 0:
                    return None
                try:
                    return self.q.get(timeout=min(0.05, remaining))
                except queue.Empty:
                    pass
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def _apply(self, ev):
        t = ev.get("type")
        if t == "max7219":
            event = validate_max7219(ev, matrix_count(self.wiring))
            if event is not None:
                self.max7219 = event["mods"]
        elif t == "ws2812":
            event = validate_ws2812(ev, part_count(self.wiring, "ws2812", "count", 64))
            if event is not None:
                self.ws2812 = event["pixels"].split(" ")
        elif isinstance(t, str) and t in OUTPUT_SLOTS:
            index = ev.get("id")
            if type(index) is int and 0 <= index < slot_limit(OUTPUT_SLOTS[t]):
                self.outputs[t, index] = dict(ev)
        elif t == "gpio":
            pin, val = ev["pin"], ev["val"]
            if 0 <= pin < slot_limit("leds"):
                if val and not self.gpio[pin]:
                    self.edges[pin].append(ev["ts"])
                self.gpio[pin] = val
                self.gpio_changed[pin] = ev["ts"]
        elif t == "lcd":
            self.lcd = ["".join("\u00b0" if b == 0xDF else chr(b) if b < 0x80 else "?" for b in bytes.fromhex(row)).rstrip() for row in ev["rows"]] if ev.get("on", 1) else [""] * len(ev["rows"])
        elif t == "servo":
            if type(ev.get("id")) is int and 0 <= ev["id"] < len(self.servo):
                us = ev["us"]
                self.servo[ev["id"]] = None if us <= 0 else max(0, min(180, (us - 500) / 2000 * 180))
        elif t == "rgb":
            self.rgb = [ev[k] for k in ("r", "g", "b")]
        elif t == "pwm":
            if 0 <= ev["pin"] < slot_limit("leds"):
                self.pwm[ev["pin"]] = ev["duty"]
        elif t == "oled":
            self.oled = bytes.fromhex(ev["data"])
        elif t == "tone":
            self.tone = ev["freq"]
        elif t == "seg7":
            self.seg7 = bytes.fromhex(ev["data"])
            self.seg7_on = ev.get("on", 1)
        elif t == "uart_tx" and not ev.get("raw"):
            self.uart += ev["text"]

    def run_to(self, t):
        """Cho chạy tới t ms ảo (t > now) và nhận hết output tới đó."""
        self.send({"type": "run", "until": t})
        while True:
            ev = self._next(self.real_timeout)
            if ev is None or ev is _EOF:
                code = self.p.poll()
                if code is None and ev is _EOF:
                    # Windows can close stdout during CRT teardown before the
                    # process handle becomes signalled. EOF is not a watchdog.
                    try:
                        code = self.p.wait(timeout=0.5)
                    except subprocess.TimeoutExpired:
                        pass
                if code is not None:
                    raise TestAbort(f"Firmware thoát (mã {code}) ở t={self.now} ms")
                raise TestAbort(f"Firmware treo ở t={self.now} ms (vòng lặp không gọi delay/API nào?)")
            if ev.get("type") == "time":
                if ev["t"] >= t:
                    self.now = ev["t"]
                    return
                continue
            self._apply(ev)

    def kill(self):
        if self.control:
            self.control.unregister(self.p)
        if self.emulator:
            stop_sync(self.p, self.tree)
        else:
            with suppress(OSError, ValueError):
                self.p.stdin.close()
            if self.p.poll() is None:
                self.p.kill()
            try:
                self.p.wait(timeout=5)
            finally:
                if self.tree:
                    self.tree.close()
        if self.proxy:
            self.proxy.close()
        for reader in self.readers:
            reader.join(timeout=1)
        for pipe in (self.p.stdin, self.p.stdout, self.p.stderr):
            pipe.close()


# ---------------------------------------------------------------------------
# Đánh giá điều kiện
# ---------------------------------------------------------------------------

def check(fw, c, consume=True):
    """(đúng?, mô tả hiện trạng)."""
    if "all" in c:
        res = [check(fw, s, consume) for s in c["all"]]
        bad = [d for ok, d in res if not ok]
        return not bad, "; ".join(bad) or "ok"
    if "any" in c:
        res = [check(fw, s, consume) for s in c["any"]]
        return any(ok for ok, _ in res), "; ".join(d for _, d in res)
    for kind in OUTPUT_SLOTS:
        if kind in c:
            event = fw.outputs.get((kind, c[kind]))
            if event is None:
                return False, f"{kind}{c[kind]} chưa có trạng thái"
            if kind == "motor":
                ok = ("dir" not in c or event["dir"] == c["dir"]) and c.get("min", 0) <= event["duty"] <= c.get("max", 255)
            elif kind == "stepper":
                ok = c["min"] <= event["pos"] <= c["max"]
            else:
                ok = event["q"] == c["is"]
            return ok, f"{kind}{c[kind]} = {event}"
    if "max7219" in c:
        mods, value = getattr(fw, "max7219", None), c["max7219"]
        if mods is None or value["mod"] >= len(mods):
            return False, "MAX7219 chưa có khung hợp lệ"
        actual = mods[value["mod"]]["rows"]
        return bytes.fromhex(actual) == bytes.fromhex(value["rows"]), f"MAX7219[{value['mod']}] = {actual}"
    if "ws2812" in c:
        pixels = getattr(fw, "ws2812", None)
        index = c["ws2812"]
        if pixels is None or index >= len(pixels):
            return False, "WS2812 chưa có khung hợp lệ"
        actual, wanted = bytes.fromhex(pixels[index]), bytes.fromhex(c["rgb"])
        return all(abs(a - b) <= c.get("tol", 0) for a, b in zip(actual, wanted)), f"WS2812[{index}] = {pixels[index]}"
    if "lcd" in c:
        text = fw.lcd[c["lcd"]] if fw.lcd is not None and c["lcd"] < len(fw.lcd) else ""
        ok = text == c["is"] if "is" in c else re.search(c["re"], text) is not None
        return ok, f"LCD dòng {c['lcd']} = {text!r}"
    if "servo" in c:
        angle = fw.servo[c["servo"]]
        return angle is not None and c["min"] <= angle <= c["max"], f"Servo {c['servo']} = {angle}°"
    if "rgb" in c:
        return fw.rgb is not None and all(abs(a-b) <= c.get("tol", 10) for a,b in zip(fw.rgb,c["rgb"])), f"RGB = {fw.rgb}"
    if "gpio" in c:
        i = c["gpio"]
        v = fw.gpio[i]
        return v == c["is"], f"LED{i} = {v} (đổi lần cuối ở t={fw.gpio_changed[i]} ms)"
    if "pwm" in c:
        i, d = c["pwm"], fw.pwm[c["pwm"]]
        lo, hi = (c["is"], c["is"]) if "is" in c else (c["min"], c["max"])
        return lo <= d <= hi, f"PWM{i} = {d} (cần {lo}..{hi})"
    if "uart" in c or "uart_re" in c:
        rest = fw.uart[fw.cursor:]
        if "uart" in c:
            k = rest.find(c["uart"])
            end = k + len(c["uart"]) if k >= 0 else -1
        else:
            m = re.search(c["uart_re"], rest)
            end = m.end() if m else -1
        if end >= 0:
            if consume:
                fw.cursor += end
            return True, "ok"
        tail = rest[-120:]
        return False, f"chưa thấy {c.get('uart', c.get('uart_re'))!r} trên UART (gần nhất: {tail!r})"
    if "oled" in c:
        x, y = c["oled"]
        if fw.oled is None:
            return c["is"] == 0, "OLED chưa có khung nào"
        v = (fw.oled[y * 16 + (x >> 3)] >> (7 - (x & 7))) & 1
        return v == c["is"], f"pixel ({x},{y}) = {v}"
    if "tone" in c:
        tone = c["tone"]
        low, high = (tone["min"], tone["max"]) if isinstance(tone, dict) else (tone, tone)
        detail = f"buzzer = {fw.tone} Hz (cần {low}..{high})" if low != high else f"buzzer = {fw.tone} Hz (cần {low})"
        return low <= fw.tone <= high, detail
    if "seg7" in c:
        text = seg7_text(fw.seg7, fw.seg7_on)
        return text.strip() == c["seg7"].strip(), f"LED 7 đoạn hiện {text!r} (cần {c['seg7']!r})"
    raise ScenarioError(f"điều kiện không rõ {c}")


def cond_text(c):
    if "all" in c:
        return " và ".join(cond_text(x) for x in c["all"])
    if "any" in c:
        return " hoặc ".join(cond_text(x) for x in c["any"])
    if "gpio" in c:
        return f"LED{c['gpio']} = {c['is']}"
    if "pwm" in c:
        return f"PWM{c['pwm']} = {c['is']}" if "is" in c else f"PWM{c['pwm']} trong {c['min']}..{c['max']}"
    if "uart" in c:
        return f"UART có {c['uart']!r}"
    if "uart_re" in c:
        return f"UART khớp /{c['uart_re']}/"
    if "oled" in c:
        return f"pixel ({c['oled'][0]},{c['oled'][1]}) = {c['is']}"
    if "tone" in c:
        tone = c["tone"]
        return f"buzzer {tone['min']}..{tone['max']} Hz" if isinstance(tone, dict) else ("buzzer tắt" if tone == 0 else f"buzzer {tone} Hz")
    if "seg7" in c:
        return f"LED 7 đoạn = {c['seg7']!r}"
    return str(c)


def describe(s):
    """Mô tả bước cho báo cáo: dùng "desc" nếu có, không thì tự sinh câu."""
    if "desc" in s:
        return s["desc"]
    for kind, fields in I2C_SENSOR_FIELDS.items():
        if kind in s:
            values = ", ".join(f"{key} = {s[kind][key]}" for key in fields if key in s[kind])
            return f"Đặt {kind}: {values}"
    if "joystick" in s:
        value = s["joystick"]
        fields = ", ".join(f"{k} = {value[k]}" for k in ("x", "y", "sw") if k in value)
        return f"Đặt joystick{value['id']}: {fields}"
    if "encoder" in s:
        return f"Quay encoder{s['encoder']} {s['steps']} nấc"
    if "encoder_sw" in s:
        return f"{'Nhấn' if s['state'] else 'Nhả'} nút encoder{s['encoder_sw']}"
    if "key" in s:
        return (f"Nhấn-nhả phím {s['key']} ({s['ms']} ms)" if "ms" in s
                else f"{'Nhấn' if s['state'] else 'Nhả'} phím {s['key']}")
    if "wait" in s:
        return f"Chờ {s['wait']} ms"
    if "btn" in s:
        return f"{'Nhấn' if s['state'] else 'Nhả'} BTN{s['btn']}"
    if "press" in s:
        return f"Nhấn-nhả BTN{s['press']} ({s.get('ms', 100)} ms)"
    if "adc" in s:
        return f"Đặt ADC{s['adc']} = {s['val']}"
    if "temp" in s:
        return f"Đặt nhiệt độ = {s['temp']} °C"
    if "weight" in s:
        return f"Đặt cân {s['weight']['ch']} = {s['weight']['g']} g"
    if "rtc" in s:
        return f"Đặt đồng hồ DS3231 = {s['rtc']}"
    if "uart" in s:
        return f"Gửi UART {s['uart']!r}"
    if "expect" in s:
        return f"Chờ {cond_text(s['expect'])} (≤ {s.get('within', 0)} ms)"
    if "hold" in s:
        return f"Giữ đúng {cond_text(s['hold'])} trong {s['for']} ms"
    if "period" in s:
        return f"Đo chu kỳ LED{s['period']['gpio']} = {s['ms']} ± {s['tol']} ms"
    return json.dumps(s, ensure_ascii=False)


def run_step(fw, s):
    """Trả về None nếu đạt, hoặc thông điệp lỗi."""
    if "mcp3008" in s:
        fw.send(validate_mcp3008(s["mcp3008"], "bước mcp3008", getattr(fw, "wiring", None)))
    elif "ds18b20" in s:
        fw.send(validate_ds18b20(s["ds18b20"], "bước ds18b20", getattr(fw, "wiring", None)))
    elif any(kind in s for kind in I2C_SENSOR_FIELDS):
        kind = next(kind for kind in I2C_SENSOR_FIELDS if kind in s)
        fw.send(validate_input(dict(s[kind], type=kind)))
    elif "joystick" in s:
        fw.send(validate_input(dict(s["joystick"], type="joystick")))
    elif "encoder" in s:
        fw.send({"type": "encoder", "id": s["encoder"], "steps": s["steps"]})
    elif "encoder_sw" in s:
        fw.send({"type": "encoder", "id": s["encoder_sw"], "sw": s["state"]})
    elif "key" in s:
        fw.send({"type": "keypad", "key": s["key"], "state": s.get("state", 1)})
        if "ms" in s:
            fw.run_to(fw.now + s["ms"])
            fw.send({"type": "keypad", "key": s["key"], "state": 0})
    elif "wait" in s:
        fw.run_to(fw.now + s["wait"])
    elif "dht" in s or "distance" in s:
        key = "dht" if "dht" in s else "distance"
        fw.send(sensor_event(key, s[key]))
    elif "btn" in s:
        fw.send({"type": "btn", "id": s["btn"], "state": s["state"]})
    elif "press" in s:
        fw.send({"type": "btn", "id": s["press"], "state": 1})
        fw.run_to(fw.now + s.get("ms", 100))
        fw.send({"type": "btn", "id": s["press"], "state": 0})
    elif "adc" in s:
        fw.send({"type": "adc", "ch": s["adc"], "val": s["val"]})
    elif "temp" in s:
        fw.send({"type": "temp", "val": int(round(s["temp"] * 1000))})
    elif "weight" in s:
        fw.send(weight_event(s["weight"]["ch"], s["weight"]["g"]))
    elif "rtc" in s:
        fw.send({"type": "rtc", "time": s["rtc"]})
    elif "uart" in s:
        fw.send({"type": "uart_rx", "text": s["uart"]})
    elif "expect" in s:
        deadline = fw.now + s.get("within", 0)
        while True:
            ok, detail = check(fw, s["expect"])
            if ok:
                return None
            if fw.now >= deadline:
                return f"sau {s.get('within', 0)} ms: {detail}"
            fw.run_to(fw.now + 1)
    elif "hold" in s:
        end = fw.now + s["for"]
        while True:
            ok, detail = check(fw, s["hold"], consume=False)
            if not ok:
                return f"sai ở t={fw.now} ms: {detail}"
            if fw.now >= end:
                return None
            fw.run_to(fw.now + 1)
    elif "period" in s:
        pin = s["period"]["gpio"]
        start, deadline = fw.now, fw.now + s["within"]
        need = s["cycles"] + 1
        while True:
            edges = [t for t in fw.edges[pin] if t > start]
            if len(edges) >= need:
                edges = edges[:need]
                gaps = [b - a for a, b in zip(edges, edges[1:])]
                bad = [g for g in gaps if abs(g - s["ms"]) > s["tol"]]
                if bad:
                    return f"chu kỳ LED{pin} đo được {gaps} ms, cần {s['ms']} ± {s['tol']}"
                return None
            if fw.now >= deadline:
                gaps = [b - a for a, b in zip(edges, edges[1:])]
                return (f"trong {s['within']} ms chỉ thấy {len(edges)} cạnh lên của LED{pin} "
                        f"(cần {need}); khoảng: {gaps}")
            fw.run_to(fw.now + 1)
    return None


def run_test(exe, env, test, real_timeout=REAL_TIMEOUT_S, *, emulator=False, wiring=None):
    control = current_control.get()
    if control and emulator:
        while not EMULATOR_SLOTS.acquire(timeout=0.05):
            control.check()
        try:
            control.check()
            return _run_test(exe, env, test, real_timeout, emulator=emulator, wiring=wiring)
        finally:
            EMULATOR_SLOTS.release()
    with EMULATOR_SLOTS if emulator else nullcontext():
        if control:
            control.check()
        return _run_test(exe, env, test, real_timeout, emulator=emulator, wiring=wiring)


def _run_test(exe, env, test, real_timeout, *, emulator=False, wiring=None):
    res = {"name": test["name"], "points": test.get("points", 1), "passed": False, "earned": 0,
           "t_end": 0, "failure": None, "uart": "", "warnings": []}
    fw = None
    step_no, step = 0, None
    try:
        fw = VFirmware.__new__(VFirmware)
        fw.now = 0
        p3_args = {"wiring": wiring} if wiring is not None else {}
        fw.__init__(exe, env, test.get("initial", {}), real_timeout, emulator=emulator, **p3_args)
        for step_no, step in enumerate(test["steps"], 1):
            msg = run_step(fw, step)
            if msg is not None:
                res["failure"] = {"step": step_no, "desc": describe(step), "message": msg, "t": fw.now}
                break
        else:
            res["passed"], res["earned"] = True, res["points"]
    except (TestAbort, OSError) as e:
        res["failure"] = {"step": step_no or 1, "desc": describe(step) if step else "khởi động",
                          "message": str(e) if isinstance(e, TestAbort) else f"Không thể chạy firmware: {e}",
                          "t": fw.now if fw else 0}
    finally:
        if fw is not None and hasattr(fw, "p"):
            if res["passed"] and not emulator:
                # The stdin reader can acknowledge the last virtual tick just
                # before main returns. Observe CRT teardown before killing it,
                # otherwise a nonzero exit is incorrectly reported as success.
                try:
                    code = fw.p.wait(timeout=0.02)
                except subprocess.TimeoutExpired:
                    code = None
                if code not in (None, 0):
                    res.update(passed=False, earned=0, failure={"step": step_no or 1,
                        "desc": describe(step) if step else "khởi động",
                        "message": f"Firmware thoát (mã {code}) ở t={fw.now} ms", "t": fw.now})
            res["t_end"] = fw.now
            res["uart"] = fw.uart[-2000:]
            fw.kill()
            res["warnings"] = [ln for ln in fw.stderr if ln.startswith("[vhal] WARN")]
            if emulator and res["failure"] and fw.stderr:
                res["failure"]["message"] += "\n" + "\n".join(fw.stderr)[-8192:]
    return res


def load_lab(lab_id: str, *, root: Path = ROOT):
    labs = Path(root) / "c-runtime" / "labs"
    directory = (labs / lab_id).resolve()
    if directory.parent != labs.resolve():
        raise ScenarioError(f"Mã bài lab không hợp lệ: {lab_id}")
    lab = json.loads((directory / "lab.json").read_text(encoding="utf-8"))
    scenario = validate_scenario(json.loads((directory / "scenario.json").read_text(encoding="utf-8")))
    return directory, lab, scenario


def list_labs(*, root: Path = ROOT) -> list[dict]:
    labs = Path(root) / "c-runtime" / "labs"
    result = []
    for directory in labs.glob("*"):
        if not (directory / "lab.json").is_file():
            continue
        directory, lab, scenario = load_lab(directory.name, root=root)
        result.append({
            "id": lab["id"], "title": lab["title"], "summary": lab.get("summary", ""),
            "order": lab.get("order", 0), "boards": list(lab["solutions"]),
            "readme": (directory / "README.md").read_text(encoding="utf-8"),
            "starters": {board: (directory / path).read_text(encoding="utf-8")
                         for board, path in lab.get("starters", {}).items()},
            "tests": [{"name": test["name"], "points": test.get("points", 1)} for test in scenario["tests"]],
            "max_score": sum(test.get("points", 1) for test in scenario["tests"]),
            "requires": lab.get("requires", []),
            "wiring": lab.get("wiring"),
            "wiring_by_board": lab.get("wiring_by_board"),
        })
    return sorted(result, key=lambda lab: (lab["order"], lab["id"]))


def p3_conditions(condition):
    if "ws2812" in condition:
        yield condition
    for key in ("all", "any"):
        for sub in condition.get(key, []):
            yield from p3_conditions(sub)


def validate_p3_test(test, wiring):
    for index, temp in test.get("initial", {}).get("ds18b20", {}).items():
        validate_ds18b20({"id": int(index), "temp": temp}, "initial.ds18b20", wiring)
    needs_ws = False
    for step in test["steps"]:
        if "ds18b20" in step:
            validate_ds18b20(step["ds18b20"], "bước ds18b20", wiring)
        for key in ("expect", "hold"):
            for condition in p3_conditions(step.get(key, {})):
                needs_ws = True
                _idx(condition["ws2812"], part_count(wiring, "ws2812", "count", 64), "ws2812", "wiring bài")
    return needs_ws


def p4_conditions(condition):
    if "max7219" in condition:
        yield condition["max7219"]
    for key in ("all", "any"):
        for sub in condition.get(key, []):
            yield from p4_conditions(sub)


def p4_features(test, wiring=None):
    needed = set()
    initial = test.get("initial", {})
    if "mcp3008" in initial:
        validate_mcp3008(initial["mcp3008"], "initial.mcp3008", wiring)
        needed.add("mcp3008")
    for step in test["steps"]:
        if "mcp3008" in step:
            validate_mcp3008(step["mcp3008"], "bước mcp3008", wiring)
            needed.add("mcp3008")
        for key in ("expect", "hold"):
            for value in p4_conditions(step.get(key, {})):
                needed.add("max7219")
                if wiring is not None:
                    _idx(value["mod"], matrix_count(wiring), "max7219.mod", "wiring bài")
    return needed


def grade_code(code: str | None = None, *, control=None, **kwargs) -> dict:
    if control is None:
        return _grade_code(code, **kwargs)
    try:
        with control.activate():
            return _grade_code(code, control=control, **kwargs)
    except GradeCancelled:
        return dict(CANCELLED)


def _grade_code(code: str | None = None, *, files=None, plan=None, board: str = "generic", lab: str | None = None,
               scenario: dict | None = None, root: Path = ROOT, jobs: int = 4,
               engine: str = "native", emulator_backend=None, pool_port=None, control=None) -> dict:
    if (lab is None) == (scenario is None):
        raise ScenarioError("Cần chọn đúng một trong lab hoặc scenario")
    if type(jobs) is not int or jobs < 1:
        raise ScenarioError("jobs phải là số nguyên dương")
    try:
        profile = get_board(load_manifest(root), board)
    except ValueError as exc:
        raise ScenarioError(str(exc)) from exc
    backend = emulator_backend or EmulatorBackend(root)
    engine_info = backend.validate(board, engine, grading=True)
    wiring = None
    required_ws = False
    required_spi = set()
    if lab is not None:
        _, metadata, scenario = load_lab(lab, root=root)
        wiring = project_runtime().lab_wiring(metadata, board)
        required_ws = "ws2812" in metadata.get("requires", [])
        required_spi = set(metadata.get("requires", [])) & {"max7219", "mcp3008"}
        if engine == "emulator":
            missing = sorted(set(metadata.get("requires", [])) - set(engine_info.get("features", [])) - {"ws2812", "max7219", "mcp3008"})
            if missing:
                raise ScenarioError("Emulator thiếu tính năng cần cho bài: " + ", ".join(missing))
        if board not in metadata["solutions"]:
            raise ScenarioError(f"Board {board} không thuộc lab {lab}")
    else:
        scenario = validate_scenario(scenario)
    tests = scenario["tests"]
    report = {"ok": True, "lab": lab, "board": board, "score": 0, "engine": engine,
              "max_score": sum(test.get("points", 1) for test in tests), "build_log": "", "tests": []}
    try:
        if control:
            control.emit(phase="build")
        source_args = {"files": files} if files is not None else {}
        if files is None and wiring is not None:
            if plan is None:
                plan = prepare(board, code, engine=engine, wiring=wiring)
            if engine == "emulator":
                source_args["files"] = project_runtime().files_from_code(board, code, wiring)
        uses_p3 = required_ws or any("ds18b20" in test.get("initial", {}) or any(
            "ds18b20" in step or any(any(p3_conditions(step.get(key, {}))) for key in ("expect", "hold"))
            for step in test["steps"]) for test in tests)
        # Resolve through runtime policy, including when grade_code is called
        # directly rather than through the HTTP prepared-plan path.
        uses_p4 = bool(required_spi) or any(p4_features(test) for test in tests)
        if (uses_p3 or uses_p4) and plan is None:
            plan = prepare(board, code, files, engine=engine, wiring=wiring)
        resolved_wiring = plan.get("wiring", {}) if plan is not None else {}
        needs_ws = {id(test): validate_p3_test(test, resolved_wiring) for test in tests} if uses_p3 else {}
        needs_spi = {id(test): required_spi | p4_features(test, resolved_wiring) for test in tests} if uses_p4 else {}
        if plan is not None:
            source_args["plan"] = plan
        if profile.get('family') == 'avr' and engine == 'native':
            if plan is None:
                plan = prepare(board, code, files, engine=engine, wiring=wiring)
            source_args['plan'] = plan
            report['avr_check'] = check_avr(board, plan['files'], cancel=control.cancelled if control else None)
            if control:
                control.check()
        program = backend.build(code, board=board, pool_port=pool_port, **source_args) if engine == "emulator" else compile_code(code, root=root, board=board, **source_args)
    except CompilationError as exc:
        if control:
            control.check()
        return dict(report, ok=False, error=str(exc), diagnostics=exc.diagnostics)
    try:
        if control:
            control.emit(phase="tests", done=0, total=len(tests))
        report["build_log"] = program.stdout + program.stderr
        timeout = 60 if engine == "emulator" else scenario.get("real_timeout_s", REAL_TIMEOUT_S)
        with ThreadPoolExecutor(max_workers=min(jobs, len(tests), 2 if engine == "emulator" else jobs)) as pool:
            # executor.map preserves scenario order regardless of completion order.
            done = 0
            def evaluate(item):
                nonlocal done
                index, test = item
                with control.activate() if control else nullcontext():
                    result = execute(test)
                if control:
                    with control.lock:
                        done += 1
                        control.emit(phase="tests", done=done, total=len(tests), index=index,
                                     test=test["name"], passed=result["passed"])
                return result
            def execute(test):
                missing_spi = needs_spi.get(id(test), set()) - set((engine_info or {}).get("features", [])) if engine == "emulator" else set()
                if missing_spi:
                    return {"name": test["name"], "points": test.get("points", 1), "passed": False,
                            "earned": 0, "t_end": 0, "uart": "", "warnings": [], "unsupported": True,
                            "failure": {"step": 1, "desc": "SPI", "message": "Engine không hỗ trợ " + ", ".join(sorted(missing_spi)), "t": 0}}
                if engine == "emulator" and (required_ws or needs_ws.get(id(test))) and "ws2812" not in engine_info.get("features", []):
                    return {"name": test["name"], "points": test.get("points", 1), "passed": False,
                            "earned": 0, "t_end": 0, "uart": "", "warnings": [], "unsupported": True,
                            "failure": {"step": 1, "desc": "WS2812", "message": "Engine không hỗ trợ ws2812", "t": 0}}
                p3_args = {"wiring": resolved_wiring} if uses_p3 or uses_p4 else {}
                if engine == "emulator":
                    return run_test(program.command, program.env, test, timeout, emulator=True, **p3_args)
                return run_test(program.executable, program.env, test, timeout, **p3_args)
            report["tests"] = list(pool.map(evaluate, enumerate(tests)))
        if control:
            control.check()
        report["score"] = sum(test["earned"] for test in report["tests"])
        return report
    finally:
        program.cleanup()


def _positive_integer(text):
    value = int(text)
    if value < 1:
        raise argparse.ArgumentTypeError("phải là số nguyên dương")
    return value


def main(argv=None) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser(description="Chấm firmware Embedded C bằng đồng hồ ảo")
    parser.add_argument("files", nargs="+", type=Path)
    parser.add_argument("--board", default="generic")
    parser.add_argument("--engine", choices=("native", "emulator"), default="native")
    selection = parser.add_mutually_exclusive_group(required=True)
    selection.add_argument("--lab")
    selection.add_argument("--scenario", type=Path)
    parser.add_argument("--json", type=Path, dest="output")
    parser.add_argument("--jobs", type=_positive_integer, default=4)
    args = parser.parse_args(argv)
    pool_owner = None
    try:
        backend = EmulatorBackend()
        backend.validate(args.board, args.engine, grading=True)
        pool_port = None
        if args.engine == "emulator":
            pool_owner = PoolThread(backend)
            pool_port = pool_owner.__enter__().port
        scenario = validate_scenario(json.loads(args.scenario.read_text(encoding="utf-8"))) if args.scenario else None
        reports = []
        for path in args.files:
            report = grade_code(path.read_text(encoding="utf-8"), board=args.board, lab=args.lab,
                                scenario=scenario, jobs=args.jobs, engine=args.engine,
                                emulator_backend=backend, pool_port=pool_port)
            reports.append(report)
            print(f"\n{path}: {report['score']}/{report['max_score']} điểm")
            if not report["ok"]:
                print(report["error"])
            for test in report["tests"]:
                print(f"  {'ĐẠT' if test['passed'] else 'KHÔNG ĐẠT':10} {test['earned']}/{test['points']}  {test['name']}")
                if test["failure"]:
                    failure = test["failure"]
                    print(f"    Bước {failure['step']} — {failure['desc']}: {failure['message']}")
        if args.output:
            args.output.write_text(json.dumps(reports[0] if len(reports) == 1 else reports,
                                              ensure_ascii=False, indent=2), encoding="utf-8")
        return 0 if all(report["ok"] and report["score"] == report["max_score"] for report in reports) else 1
    except (ScenarioError, ValueError, OSError) as exc:
        print(f"Lỗi: {exc}", file=sys.stderr)
        return 2
    finally:
        if pool_owner:
            pool_owner.__exit__(None, None, None)


if __name__ == "__main__":
    raise SystemExit(main())



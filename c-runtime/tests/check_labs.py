"""Bộ chấm THAM CHIẾU cho PROJECT_SPEC mục 10 (đồng hồ ảo + kịch bản chấm).

Kiểm tra mọi bài lab trong c-runtime/labs/:
  - Mọi lời giải tham chiếu (lab.json "solutions") đạt điểm tối đa trên đúng board.
  - Mọi bài sai mẫu (lab.json "mutants") trượt đúng các test trong "must_fail".
  - Kịch bản chấm hợp lệ (validate 10.3).

    python c-runtime/tests/check_labs.py [--cc gcc] [--cxx g++] [--only LAB] [--board BOARD]
    python c-runtime/tests/check_labs.py --grade FILE --board B --lab LAB    # in báo cáo JSON

Bridge (Codex) cài lại logic này trong bridge/grade.py; kết quả phải giống hệt.
"""
import argparse, datetime, json, os, queue, re, shutil, subprocess, sys, tempfile, threading, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_boards import RT, board, build, derive_cxx, retry_launch  # noqa: E402

LABS = RT / "labs"
N_LED, N_BTN, N_ADC, W, H = 8, 8, 4, 128, 64      # F5 (20.2): 8 nút/cảm biến số, 4 kênh ADC
READY_TIMEOUT_S = 10.0   # chấm bài: rộng tay hơn Run (3 s) vì AV có thể quét exe mới build
REAL_TIMEOUT_S = 5.0


SEG7_CHARS = {
    0x3F: "0", 0x06: "1", 0x5B: "2", 0x4F: "3", 0x66: "4", 0x6D: "5", 0x7D: "6", 0x07: "7", 0x27: "7",
    0x7F: "8", 0x6F: "9", 0x67: "9", 0x77: "A", 0x7C: "b", 0x39: "C", 0x58: "c", 0x5E: "d", 0x79: "E",
    0x71: "F", 0x3D: "G", 0x76: "H", 0x74: "h", 0x30: "I", 0x1E: "J", 0x38: "L", 0x54: "n", 0x5C: "o",
    0x73: "P", 0x50: "r", 0x78: "t", 0x3E: "U", 0x1C: "u", 0x6E: "y", 0x40: "-",
    0x08: "_", 0x63: "°", 0x00: " ",
}


def seg7_text(data, on):
    """4 byte TM1637 -> chữ hiển thị (PROJECT_SPEC 11.2). bit7: chữ số 1 = ':', còn lại = '.'."""
    if not on or data is None:
        return ""
    out = ""
    for i, b in enumerate(data):
        out += SEG7_CHARS.get(b & 0x7F, "?")
        if b & 0x80:
            out += ":" if i == 1 else "."
    return out


class ScenarioError(ValueError):
    pass


# ---------------------------------------------------------------------------
# Validate (10.3)
# ---------------------------------------------------------------------------

def _idx(v, n, what, where):
    if not isinstance(v, int) or isinstance(v, bool) or not 0 <= v < n:
        raise ScenarioError(f"{where}: {what} phai la so nguyen 0..{n - 1}, nhan {v!r}")


def _ms(v, what, where, minimum=0):
    if not isinstance(v, int) or isinstance(v, bool) or v < minimum:
        raise ScenarioError(f"{where}: {what} phai la so nguyen >= {minimum}, nhan {v!r}")


def _keys(d, allowed, where):
    extra = set(d) - set(allowed)
    if extra:
        raise ScenarioError(f"{where}: khoa la {sorted(extra)}")


def validate_cond(c, where, in_hold=False):
    if not isinstance(c, dict) or not c:
        raise ScenarioError(f"{where}: dieu kien phai la object")
    if "all" in c or "any" in c:
        k = "all" if "all" in c else "any"
        _keys(c, [k], where)
        if not isinstance(c[k], list) or not c[k]:
            raise ScenarioError(f"{where}: '{k}' phai la mang khong rong")
        for i, sub in enumerate(c[k]):
            validate_cond(sub, f"{where}.{k}[{i}]", in_hold)
    elif "gpio" in c:
        _keys(c, ["gpio", "is"], where)
        _idx(c["gpio"], N_LED, "gpio", where)
        if c.get("is") not in (0, 1):
            raise ScenarioError(f"{where}: gpio can 'is' = 0|1")
    elif "pwm" in c:
        _keys(c, ["pwm", "is", "min", "max"], where)
        _idx(c["pwm"], N_LED, "pwm", where)
        if "is" in c:
            if "min" in c or "max" in c:
                raise ScenarioError(f"{where}: pwm dung 'is' HOAC 'min'/'max'")
            _idx(c["is"], 256, "is", where)
        else:
            if "min" not in c or "max" not in c:
                raise ScenarioError(f"{where}: pwm can 'is' hoac ca 'min' va 'max'")
            _idx(c["min"], 256, "min", where)
            _idx(c["max"], 256, "max", where)
    elif "uart" in c or "uart_re" in c:
        k = "uart" if "uart" in c else "uart_re"
        _keys(c, [k], where)
        if in_hold:
            raise ScenarioError(f"{where}: khong dung '{k}' trong 'hold'")
        if not isinstance(c[k], str) or not c[k]:
            raise ScenarioError(f"{where}: '{k}' phai la chuoi khong rong")
        if k == "uart_re":
            try:
                re.compile(c[k])
            except re.error as e:
                raise ScenarioError(f"{where}: regex sai: {e}") from None
    elif "tone" in c:
        _keys(c, ["tone"], where)
        t = c["tone"]
        if isinstance(t, dict):
            _keys(t, ["min", "max"], where + ".tone")
            _ms(t.get("min"), "tone.min", where)
            _ms(t.get("max"), "tone.max", where)
        else:
            _ms(t, "tone", where)
    elif "seg7" in c:
        _keys(c, ["seg7"], where)
        if not isinstance(c["seg7"], str):
            raise ScenarioError(f"{where}: seg7 phai la chuoi (\"\" = man hinh tat)")
    elif "lcd" in c:
        _keys(c, ["lcd", "is", "re"], where)
        _idx(c["lcd"], 4, "lcd", where)          # F5: LCD 2004 có 4 hàng
        if ("is" in c) == ("re" in c):
            raise ScenarioError(f"{where}: lcd can dung MOT trong 'is' / 're'")
        v = c.get("is", c.get("re"))
        if not isinstance(v, str):
            raise ScenarioError(f"{where}: lcd 'is'/'re' phai la chuoi")
        if "re" in c:
            try:
                re.compile(c["re"])
            except re.error as e:
                raise ScenarioError(f"{where}: regex sai: {e}") from None
    elif "servo" in c:
        _keys(c, ["servo", "min", "max"], where)
        _idx(c["servo"], 2, "servo", where)
        for k in ("min", "max"):
            v = c.get(k)
            if isinstance(v, bool) or not isinstance(v, (int, float)) or not 0 <= v <= 180:
                raise ScenarioError(f"{where}: servo can '{k}' la goc 0..180")
    elif "rgb" in c:
        _keys(c, ["rgb", "tol"], where)
        v = c["rgb"]
        if not (isinstance(v, list) and len(v) == 3):
            raise ScenarioError(f"{where}: rgb can [r, g, b]")
        for x in v:
            _idx(x, 256, "rgb", where)
        _idx(c.get("tol", 10), 256, "tol", where)
    elif "oled" in c:
        _keys(c, ["oled", "is"], where)
        xy = c["oled"]
        if not (isinstance(xy, list) and len(xy) == 2):
            raise ScenarioError(f"{where}: oled can [x, y]")
        _idx(xy[0], W, "x", where)
        _idx(xy[1], H, "y", where)
        if c.get("is") not in (0, 1):
            raise ScenarioError(f"{where}: oled can 'is' = 0|1")
    elif "motor" in c:                       # F6 (21.4)
        _keys(c, ["motor", "dir", "min", "max"], where)
        _idx(c["motor"], 2, "motor", where)
        if "dir" in c and c["dir"] not in (-1, 0, 1):
            raise ScenarioError(f"{where}: motor 'dir' = -1|0|1")
        for k in ("min", "max"):
            if k in c:
                _idx(c[k], 256, k, where)
    elif "stepper" in c:
        _keys(c, ["stepper", "min", "max"], where)
        _idx(c["stepper"], 2, "stepper", where)
        for k in ("min", "max"):
            v = c.get(k)
            if isinstance(v, bool) or not isinstance(v, int):
                raise ScenarioError(f"{where}: stepper can '{k}' (nua buoc, so nguyen)")
    elif "sr595" in c:
        _keys(c, ["sr595", "is"], where)
        _idx(c["sr595"], 2, "sr595", where)
        _idx(c.get("is"), 256, "is", where)
    else:
        raise ScenarioError(f"{where}: dieu kien khong ro {sorted(c)}")


KEYPAD_KEYS = "123A456B789C*0#D"
ACTIONS = ("wait", "btn", "press", "adc", "temp", "dht", "distance", "weight", "rtc", "uart", "expect", "hold", "period",
           "encoder", "encoder_sw", "key")


def _check_dht(v, where):
    if not isinstance(v, dict) or not v or set(v) - {"temp", "hum"}:
        raise ScenarioError(f"{where}: dht can {{\"temp\": °C, \"hum\": %}}")
    t, h = v.get("temp", 25), v.get("hum", 60)
    for name, x, lo, hi in (("temp", t, -40, 80), ("hum", h, 0, 100)):
        if isinstance(x, bool) or not isinstance(x, (int, float)) or not lo <= x <= hi:
            raise ScenarioError(f"{where}: dht.{name} phai la so {lo}..{hi}")


def _check_distance(v, where):
    if isinstance(v, bool) or not isinstance(v, int) or not (v == 0 or 20 <= v <= 4000):
        raise ScenarioError(f"{where}: distance phai la so nguyen mm: 0 (khong co vat) hoac 20..4000")


def _check_weight(v, where, initial=False):
    """15.4: bước {"ch": 0, "g": 120}; initial {"0": g, "1": g}"""
    items = list(v.items()) if initial and isinstance(v, dict) else None
    if not initial:
        if not isinstance(v, dict) or set(v) != {"ch", "g"} or v["ch"] not in (0, 1):
            raise ScenarioError(f"{where}: weight can {{\"ch\": 0|1, \"g\": so}}")
        items = [(v["ch"], v["g"])]
    if not items:
        raise ScenarioError(f"{where}: weight can {{\"0\": g, \"1\": g}}")
    for ch, g in items:
        if str(ch) not in ("0", "1") or isinstance(g, bool) or not isinstance(g, (int, float)) or not -5000 <= g <= 50000:
            raise ScenarioError(f"{where}: weight kenh 0|1, khoi luong -5000..50000 g")


def _check_rtc(v, where):
    if not isinstance(v, str) or not re.fullmatch(r"20\d\d-\d\d-\d\dT\d\d:\d\d:\d\d", v):
        raise ScenarioError(f"{where}: rtc phai la \"YYYY-MM-DDTHH:MM:SS\" (2000..2099)")
    try:
        datetime.datetime.strptime(v, "%Y-%m-%dT%H:%M:%S")
    except ValueError:
        raise ScenarioError(f"{where}: rtc {v!r} khong phai ngay gio hop le")


def weight_msg(ch, g):
    return {"type": "weight", "ch": int(ch), "mg": int(round(g * 1000))}


def validate_step(s, where):
    if not isinstance(s, dict):
        raise ScenarioError(f"{where}: buoc phai la object")
    acts = [k for k in ACTIONS if k in s]
    if len(acts) != 1:
        raise ScenarioError(f"{where}: can dung 1 hanh dong trong {ACTIONS}, co {acts}")
    a = acts[0]
    if "desc" in s and not isinstance(s["desc"], str):
        raise ScenarioError(f"{where}: desc phai la chuoi")
    if a == "wait":
        _keys(s, ["wait", "desc"], where); _ms(s["wait"], "wait", where, 1)
    elif a == "btn":
        _keys(s, ["btn", "state", "desc"], where); _idx(s["btn"], N_BTN, "btn", where)
        if s.get("state") not in (0, 1):
            raise ScenarioError(f"{where}: btn can 'state' = 0|1")
    elif a == "press":
        _keys(s, ["press", "ms", "desc"], where); _idx(s["press"], N_BTN, "press", where)
        _ms(s.get("ms", 100), "ms", where, 1)
    elif a == "adc":
        _keys(s, ["adc", "val", "desc"], where); _idx(s["adc"], N_ADC, "adc", where)
        _idx(s.get("val"), 4096, "val", where)
    elif a == "temp":
        _keys(s, ["temp", "desc"], where)
        t = s["temp"]
        if isinstance(t, bool) or not isinstance(t, (int, float)) or not -55 <= t <= 125:
            raise ScenarioError(f"{where}: temp phai la so -55..125 (°C), nhan {t!r}")
    elif a == "dht":
        _keys(s, ["dht", "desc"], where)
        _check_dht(s["dht"], where)
    elif a == "distance":
        _keys(s, ["distance", "desc"], where)
        _check_distance(s["distance"], where)
    elif a == "weight":
        _keys(s, ["weight", "desc"], where)
        _check_weight(s["weight"], where)
    elif a == "rtc":
        _keys(s, ["rtc", "desc"], where)
        _check_rtc(s["rtc"], where)
    elif a == "uart":
        _keys(s, ["uart", "desc"], where)
        if not isinstance(s["uart"], str) or not s["uart"]:
            raise ScenarioError(f"{where}: uart phai la chuoi khong rong")
    elif a == "expect":
        _keys(s, ["expect", "within", "desc"], where)
        validate_cond(s["expect"], where + ".expect"); _ms(s.get("within", 0), "within", where)
    elif a == "hold":
        _keys(s, ["hold", "for", "desc"], where)
        validate_cond(s["hold"], where + ".hold", in_hold=True); _ms(s.get("for"), "for", where, 1)
    elif a == "encoder":
        _keys(s, ["encoder", "steps", "desc"], where); _idx(s["encoder"], 2, "encoder", where)
        st = s.get("steps")
        if isinstance(st, bool) or not isinstance(st, int) or st == 0 or abs(st) > 100:
            raise ScenarioError(f"{where}: encoder can 'steps' nguyen khac 0, |steps| <= 100")
    elif a == "encoder_sw":
        _keys(s, ["encoder_sw", "state", "desc"], where); _idx(s["encoder_sw"], 2, "encoder_sw", where)
        if s.get("state") not in (0, 1):
            raise ScenarioError(f"{where}: encoder_sw can 'state' = 0|1")
    elif a == "key":
        _keys(s, ["key", "ms", "state", "desc"], where)
        if not (isinstance(s["key"], str) and len(s["key"]) == 1 and s["key"] in KEYPAD_KEYS):
            raise ScenarioError(f"{where}: key phai la mot phim trong {KEYPAD_KEYS}")
        if ("ms" in s) == ("state" in s):
            raise ScenarioError(f"{where}: key dung 'ms' (nhan-tha) HOAC 'state' (giu/nha)")
        if "ms" in s:
            _ms(s["ms"], "ms", where, 1)
        elif s["state"] not in (0, 1):
            raise ScenarioError(f"{where}: key 'state' = 0|1")
    elif a == "period":
        _keys(s, ["period", "ms", "tol", "cycles", "within", "desc"], where)
        p = s["period"]
        if not isinstance(p, dict) or set(p) != {"gpio"}:
            raise ScenarioError(f"{where}: period can {{\"gpio\": i}}")
        _idx(p["gpio"], N_LED, "gpio", where)
        _ms(s.get("ms"), "ms", where, 1); _ms(s.get("tol"), "tol", where)
        _ms(s.get("cycles"), "cycles", where, 1); _ms(s.get("within"), "within", where, 1)


def validate_scenario(sc):
    if not isinstance(sc, dict) or sc.get("version") != 1:
        raise ScenarioError("scenario: can \"version\": 1")
    _keys(sc, ["version", "title", "tests", "real_timeout_s"], "scenario")
    tests = sc.get("tests")
    if not isinstance(tests, list) or not tests:
        raise ScenarioError("scenario: 'tests' phai la mang khong rong")
    names = set()
    for ti, t in enumerate(tests):
        where = f"test {ti + 1}"
        if not isinstance(t, dict):
            raise ScenarioError(f"{where}: phai la object")
        _keys(t, ["name", "points", "initial", "steps"], where)
        if not isinstance(t.get("name"), str) or not t["name"]:
            raise ScenarioError(f"{where}: thieu 'name'")
        if t["name"] in names:
            raise ScenarioError(f"{where}: trung ten '{t['name']}'")
        names.add(t["name"])
        _ms(t.get("points", 1), "points", where)
        ini = t.get("initial", {})
        if not isinstance(ini, dict):
            raise ScenarioError(f"{where}: initial phai la object")
        _keys(ini, ["btn", "adc", "temp", "dht", "distance", "weight", "rtc", "keypad"], where + ".initial")
        if "keypad" in ini and not (isinstance(ini["keypad"], list)
                                    and all(isinstance(k, str) and len(k) == 1 and k in KEYPAD_KEYS for k in ini["keypad"])):
            raise ScenarioError(f"{where}: initial.keypad phai la mang phim dang giu")
        if "weight" in ini:
            _check_weight(ini["weight"], where + ".initial", initial=True)
        if "rtc" in ini:
            _check_rtc(ini["rtc"], where + ".initial")
        if "dht" in ini:
            _check_dht(ini["dht"], where + ".initial")
        if "distance" in ini:
            _check_distance(ini["distance"], where + ".initial")
        if "temp" in ini:
            tv = ini["temp"]
            if isinstance(tv, bool) or not isinstance(tv, (int, float)) or not -55 <= tv <= 125:
                raise ScenarioError(f"{where}: initial.temp phai la so -55..125")
        for i, v in ini.get("btn", {}).items():
            _idx(int(i), N_BTN, "btn", where); _idx(v, 2, "state", where)
        for i, v in ini.get("adc", {}).items():
            _idx(int(i), N_ADC, "adc", where); _idx(v, 4096, "val", where)
        steps = t.get("steps")
        if not isinstance(steps, list) or not steps:
            raise ScenarioError(f"{where}: 'steps' phai la mang khong rong")
        for si, s in enumerate(steps):
            validate_step(s, f"{where} '{t['name']}' buoc {si + 1}")
    return sc


# ---------------------------------------------------------------------------
# Firmware chạy với đồng hồ ảo
# ---------------------------------------------------------------------------

EOF = object()   # stdout của firmware đã đóng


class TestAbort(Exception):
    """Lỗi chạy (10.4): test được 0 điểm."""


class VFirmware:
    def __init__(self, exe, env, initial, real_timeout):
        env = dict(env)
        env["VHAL_CLOCK"] = "virtual"
        self.p = retry_launch(subprocess.Popen, [exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, env=env)
        self.q = queue.Queue()
        self.stderr = []
        self.real_timeout = real_timeout
        self.now = 0
        self.gpio = [0] * N_LED
        self.gpio_changed = [0] * N_LED
        self.pwm = [0] * N_LED
        self.oled = None
        self.tone = 0
        self.seg7 = None
        self.seg7_on = 0
        self.lcd = None           # sự kiện lcd mới nhất
        self.servo = [0, 0]       # µs
        self.rgb = (0, 0, 0)
        self.uart = ""            # văn bản UART (uart_tx không raw)
        self.cursor = 0
        self.edges = [[] for _ in range(N_LED)]     # thời điểm cạnh lên
        self.motor = [(0, 0), (0, 0)]               # F6: (dir, duty)
        self.stepper = [0, 0]                       # nửa bước
        self.sr595 = [0, 0]
        threading.Thread(target=self._out, daemon=True).start()
        threading.Thread(target=self._err, daemon=True).start()
        try:                       # lỗi handshake: không để process mồ côi
            ev = self._next(READY_TIMEOUT_S)
            if ev is EOF:
                raise TestAbort(f"Firmware thoát (mã {self._exit_code()}) trước khi gửi ready "
                                "(thiếu vhal_init() / HAL_Init() / setup()?)")
            if ev is None or ev.get("type") != "ready":
                raise TestAbort("Firmware không gửi ready trong 10 s (thiếu vhal_init() / HAL_Init() / setup()?)")
            if ev.get("clock") != "virtual":
                raise TestAbort("Runtime không hỗ trợ đồng hồ ảo (ready thiếu \"clock\":\"virtual\")")
            for i, v in sorted(initial.get("btn", {}).items()):
                self.send({"type": "btn", "id": int(i), "state": v})
            for i, v in sorted(initial.get("adc", {}).items()):
                self.send({"type": "adc", "ch": int(i), "val": v})
            if "temp" in initial:
                self.send({"type": "temp", "val": int(round(initial["temp"] * 1000))})
            if "dht" in initial:
                self.send(dht_msg(initial["dht"]))
            if "distance" in initial:
                self.send({"type": "distance", "mm": initial["distance"]})
            for ch, g in sorted(initial.get("weight", {}).items()):
                self.send(weight_msg(ch, g))
            if "rtc" in initial:
                self.send({"type": "rtc", "time": initial["rtc"]})
            for k in initial.get("keypad", []):
                self.send({"type": "keypad", "key": k, "state": 1})
            self.send({"type": "sync"})
        except BaseException:
            self.kill()
            raise

    def _out(self):
        for raw in self.p.stdout:
            try:
                self.q.put(json.loads(raw))
            except ValueError:
                pass
        self.q.put(EOF)

    def _err(self):
        for raw in self.p.stderr:
            self.stderr.append(raw.decode("utf-8", "replace").rstrip("\r\n"))

    def send(self, ev):
        try:
            self.p.stdin.write((json.dumps(ev) + "\n").encode())
            self.p.stdin.flush()
        except OSError:
            pass

    def _exit_code(self):
        """Mã thoát sau EOF. Windows có thể đóng pipe trước khi handle process báo thoát."""
        try:
            return self.p.wait(0.5)
        except subprocess.TimeoutExpired:
            return None

    def _next(self, timeout):
        try:
            return self.q.get(timeout=timeout)
        except queue.Empty:
            return None

    def _apply(self, ev):
        t = ev.get("type")
        if t == "gpio":
            pin, val = ev["pin"], ev["val"]
            if 0 <= pin < N_LED:
                if val and not self.gpio[pin]:
                    self.edges[pin].append(ev["ts"])
                self.gpio[pin] = val
                self.gpio_changed[pin] = ev["ts"]
        elif t == "pwm":
            if 0 <= ev["pin"] < N_LED:
                self.pwm[ev["pin"]] = ev["duty"]
        elif t == "oled":
            self.oled = bytes.fromhex(ev["data"])
        elif t == "tone":
            self.tone = ev["freq"]
        elif t == "seg7":
            self.seg7 = bytes.fromhex(ev["data"])
            self.seg7_on = ev.get("on", 1)
        elif t == "lcd":
            self.lcd = ev
        elif t == "servo":
            if ev.get("id") in (0, 1):
                self.servo[ev["id"]] = ev["us"]
        elif t == "rgb":
            self.rgb = (ev["r"], ev["g"], ev["b"])
        elif t == "uart_tx" and not ev.get("raw"):
            self.uart += ev["text"]
        elif t == "motor" and ev.get("id") in (0, 1):
            self.motor[ev["id"]] = (ev.get("dir", 0), ev.get("duty", 0))
        elif t == "stepper" and ev.get("id") in (0, 1):
            self.stepper[ev["id"]] = ev.get("pos", 0)
        elif t == "sr595" and ev.get("id") in (0, 1):
            self.sr595[ev["id"]] = ev.get("q", 0)

    def run_to(self, t):
        """Cho chạy tới t ms ảo (t > now) và nhận hết output tới đó."""
        self.send({"type": "run", "until": t})
        while True:
            ev = self._next(self.real_timeout)
            if ev is EOF:
                self.q.put(EOF)    # các lần đọc sau cũng thấy EOF ngay
                raise TestAbort(f"Firmware thoát (mã {self._exit_code()}) ở t={self.now} ms")
            if ev is None:
                raise TestAbort(f"Firmware treo ở t={self.now} ms (vòng lặp không gọi delay/API nào?)")
            if ev.get("type") == "time":
                if ev["t"] >= t:
                    self.now = ev["t"]
                    return
                continue
            self._apply(ev)

    def kill(self):
        try:
            self.p.kill()
            self.p.wait(5)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Đánh giá điều kiện
# ---------------------------------------------------------------------------

def dht_msg(v):
    return {"type": "dht", "temp": int(round(v.get("temp", 25) * 1000)), "hum": int(round(v.get("hum", 60) * 1000))}


def lcd_row(ev, row):
    """Dòng LCD (13.6): bỏ khoảng trắng cuối; 0xDF -> '°'; CGRAM 0..7 -> \u0000..\u0007; LCD tắt -> ''."""
    if ev is None or not ev.get("on", 1):
        return ""
    if row >= len(ev["rows"]):                  # hàng 2/3 trên LCD 1602
        return ""
    b = bytes.fromhex(ev["rows"][row])
    return "".join("°" if c == 0xDF else chr(c) if c < 0x80 else "?" for c in b).rstrip()


def servo_angle(us):
    return max(0.0, min(180.0, (us - 500) / 2000 * 180))


def check(fw, c, consume=True):
    """(đúng?, mô tả hiện trạng)."""
    if "all" in c:
        res = [check(fw, s, consume) for s in c["all"]]
        bad = [d for ok, d in res if not ok]
        return not bad, "; ".join(bad) or "ok"
    if "any" in c:
        res = [check(fw, s, consume) for s in c["any"]]
        return any(ok for ok, _ in res), "; ".join(d for _, d in res)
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
    if "tone" in c:
        t = c["tone"]
        lo, hi = (t["min"], t["max"]) if isinstance(t, dict) else (t, t)
        return lo <= fw.tone <= hi, f"buzzer = {fw.tone} Hz (cần {lo}..{hi})" if lo != hi else f"buzzer = {fw.tone} Hz (cần {lo})"
    if "seg7" in c:
        txt = seg7_text(fw.seg7, fw.seg7_on)
        return txt.strip() == c["seg7"].strip(), f"LED 7 đoạn hiện {txt!r} (cần {c['seg7']!r})"
    if "lcd" in c:
        row = lcd_row(fw.lcd, c["lcd"])
        if "is" in c:
            return row == c["is"].rstrip(), f"LCD dòng {c['lcd']} = {row!r} (cần {c['is']!r})"
        return re.search(c["re"], row) is not None, f"LCD dòng {c['lcd']} = {row!r} (cần khớp /{c['re']}/)"
    if "servo" in c:
        us = fw.servo[c["servo"]]
        ang = servo_angle(us)
        return (us > 0 and c["min"] <= ang <= c["max"],
                f"servo {c['servo']} = {ang:.1f}° ({us} µs; cần {c['min']}..{c['max']}°)")
    if "rgb" in c:
        tol = c.get("tol", 10)
        ok = all(abs(a - b) <= tol for a, b in zip(fw.rgb, c["rgb"]))
        return ok, f"LED RGB = {list(fw.rgb)} (cần {c['rgb']} ± {tol})"
    if "oled" in c:
        x, y = c["oled"]
        if fw.oled is None:
            return c["is"] == 0, "OLED chua co khung nao"
        v = (fw.oled[y * 16 + (x >> 3)] >> (7 - (x & 7))) & 1
        return v == c["is"], f"pixel ({x},{y}) = {v}"
    if "motor" in c:
        i = c["motor"]
        d, duty = fw.motor[i]
        ok = (("dir" not in c or d == c["dir"]) and duty >= c.get("min", 0) and duty <= c.get("max", 255))
        return ok, f"motor {i}: chiều {d}, duty {duty}"
    if "stepper" in c:
        pos = fw.stepper[c["stepper"]]
        return c["min"] <= pos <= c["max"], f"stepper {c['stepper']} = {pos} nửa bước (cần {c['min']}..{c['max']})"
    if "sr595" in c:
        q = fw.sr595[c["sr595"]]
        return q == c["is"], f"74HC595 {c['sr595']} = {q:08b} (cần {c['is']:08b})"
    raise ScenarioError(f"dieu kien khong ro {c}")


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
    if "tone" in c:
        t = c["tone"]
        return f"buzzer {t['min']}..{t['max']} Hz" if isinstance(t, dict) else ("buzzer tắt" if t == 0 else f"buzzer {t} Hz")
    if "seg7" in c:
        return f"LED 7 đoạn = {c['seg7']!r}"
    if "oled" in c:
        return f"pixel ({c['oled'][0]},{c['oled'][1]}) = {c['is']}"
    if "lcd" in c:
        return f"LCD dòng {c['lcd']} = {c['is']!r}" if "is" in c else f"LCD dòng {c['lcd']} khớp /{c['re']}/"
    if "servo" in c:
        return f"servo {c['servo']} trong {c['min']}..{c['max']}°"
    if "rgb" in c:
        return f"LED RGB = {c['rgb']}"
    if "motor" in c:
        return f"motor {c['motor']} chiều {c.get('dir', '*')} duty {c.get('min', 0)}..{c.get('max', 255)}"
    if "stepper" in c:
        return f"stepper {c['stepper']} trong {c['min']}..{c['max']} nửa bước"
    if "sr595" in c:
        return f"74HC595 {c['sr595']} = {c['is']:08b}"
    return str(c)


def describe(s):
    """Mô tả bước cho báo cáo: dùng "desc" nếu có, không thì tự sinh câu."""
    if "desc" in s:
        return s["desc"]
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
    if "dht" in s:
        return f"Đặt DHT = {s['dht'].get('temp', 25)} °C, {s['dht'].get('hum', 60)} %"
    if "distance" in s:
        return f"Đặt khoảng cách = {s['distance']} mm" if s["distance"] else "Không có vật trước HC-SR04"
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
    if "encoder" in s:
        return f"Xoay encoder {s['encoder']} {s['steps']:+d} nấc"
    if "encoder_sw" in s:
        return f"{'Nhấn' if s['state'] else 'Nhả'} nút encoder {s['encoder_sw']}"
    if "key" in s:
        return f"Bấm phím {s['key']}" if "ms" in s else f"{'Giữ' if s['state'] else 'Nhả'} phím {s['key']}"
    return json.dumps(s, ensure_ascii=False)


def run_step(fw, s):
    """Trả về None nếu đạt, hoặc thông điệp lỗi."""
    if "wait" in s:
        fw.run_to(fw.now + s["wait"])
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
    elif "dht" in s:
        fw.send(dht_msg(s["dht"]))
    elif "distance" in s:
        fw.send({"type": "distance", "mm": s["distance"]})
    elif "weight" in s:
        fw.send(weight_msg(s["weight"]["ch"], s["weight"]["g"]))
    elif "rtc" in s:
        fw.send({"type": "rtc", "time": s["rtc"]})
    elif "uart" in s:
        fw.send({"type": "uart_rx", "text": s["uart"]})
    elif "encoder" in s:
        fw.send({"type": "encoder", "id": s["encoder"], "steps": s["steps"]})
    elif "encoder_sw" in s:
        fw.send({"type": "encoder", "id": s["encoder_sw"], "sw": s["state"]})
    elif "key" in s:
        if "ms" in s:
            fw.send({"type": "keypad", "key": s["key"], "state": 1})
            fw.run_to(fw.now + s["ms"])
            fw.send({"type": "keypad", "key": s["key"], "state": 0})
        else:
            fw.send({"type": "keypad", "key": s["key"], "state": s["state"]})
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


def run_test(exe, env, test, real_timeout=REAL_TIMEOUT_S):
    res = {"name": test["name"], "points": test.get("points", 1), "passed": False, "earned": 0,
           "t_end": 0, "failure": None, "uart": "", "warnings": []}
    fw = None
    step_no, step = 0, None
    try:
        fw = VFirmware(exe, env, test.get("initial", {}), real_timeout)
        for step_no, step in enumerate(test["steps"], 1):
            msg = run_step(fw, step)
            if msg is not None:
                res["failure"] = {"step": step_no, "desc": describe(step), "message": msg, "t": fw.now}
                break
        else:
            res["passed"], res["earned"] = True, res["points"]
    except TestAbort as e:
        res["failure"] = {"step": step_no or 1, "desc": describe(step) if step else "khởi động",
                          "message": str(e), "t": fw.now if fw else 0}
    finally:
        if fw is not None:
            res["t_end"] = fw.now
            res["uart"] = fw.uart[-2000:]
            fw.kill()
            time.sleep(0.05)
            res["warnings"] = [ln for ln in fw.stderr if ln.startswith("[vhal] WARN")]
    return res


def load_lab(lab_id):
    d = LABS / lab_id
    lab = json.loads((d / "lab.json").read_text(encoding="utf-8"))
    sc = validate_scenario(json.loads((d / "scenario.json").read_text(encoding="utf-8")))
    return d, lab, sc


def lab_wiring(lab, board_id):
    """M3: lab.json wiring + wiring_by_board[board] (project.lab_wiring)."""
    sys.path.insert(0, str(RT / "project"))
    import project
    return project.lab_wiring(lab, board_id)


def build_code(board_id, code, tmp, cc, cxx, wiring=None):
    """Build một file code như bridge (13.2/13.9): qua project.plan -> có thư viện Arduino, prototype .ino.
    -> (exe | None, log, có warning của code người dùng?, env của firmware)."""
    sys.path.insert(0, str(RT / "project"))
    import project
    from check_project import build_project
    plan = project.plan(board_id, project.files_from_code(board_id, code, wiring))   # wiring: lab.json (15.8)
    exe, log = build_project(board_id, plan, tmp, cc, cxx)
    return exe, log, "warning:" in log, plan["env"]


def grade(src, board_id, lab_id, cc, cxx, env):
    d, lab, sc = load_lab(lab_id)
    tests = sc["tests"]
    rep = {"ok": True, "lab": lab_id, "board": board_id, "score": 0,
           "max_score": sum(t.get("points", 1) for t in tests), "build_log": "", "tests": []}
    with tempfile.TemporaryDirectory(prefix="vhal-lab-", ignore_cleanup_errors=True) as tmp:
        exe, log, _, fw_env = build_code(board_id, Path(src).read_text(encoding="utf-8"), tmp, cc, cxx,
                                         lab_wiring(lab, board_id))
        env = dict(env, **fw_env)
        rep["build_log"] = log
        if not exe:
            return {"ok": False, "error": log, "lab": lab_id, "board": board_id, "score": 0,
                    "max_score": rep["max_score"], "tests": []}
        rt = sc.get("real_timeout_s", REAL_TIMEOUT_S)
        for t in tests:
            r = run_test(exe, env, t, rt)
            rep["tests"].append(r)
            rep["score"] += r["earned"]
    return rep


# ---------------------------------------------------------------------------

results = []


def report(name, ok, detail=""):
    results.append(ok)
    print(f"[{'PASS' if ok else 'FAIL'}] {name}" + (f" -- {detail}" if detail and not ok else ""), flush=True)


def summarize(rep):
    if not rep["ok"]:
        return "BUILD FAIL: " + rep["error"][-600:]
    lines = []
    for t in rep["tests"]:
        f = t["failure"]
        lines.append(f"    {'ok ' if t['passed'] else 'XX '} {t['name']}" +
                     (f"  [buoc {f['step']} '{f['desc']}': {f['message']}]" if f else ""))
    return f"{rep['score']}/{rep['max_score']}\n" + "\n".join(lines)


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("--cc", default=os.environ.get("VHAL_CC") or "gcc")
    ap.add_argument("--cxx", default=os.environ.get("VHAL_CXX"))
    ap.add_argument("--only")
    ap.add_argument("--board")
    ap.add_argument("--grade")
    ap.add_argument("--lab")
    a = ap.parse_args()
    cc = shutil.which(a.cc) or a.cc
    cxx = shutil.which(a.cxx or derive_cxx(cc)) or a.cxx or derive_cxx(cc)
    env = dict(os.environ)
    env["PATH"] = str(Path(cc).parent) + os.pathsep + env.get("PATH", "")

    if a.grade:
        rep = grade(a.grade, a.board or "generic", a.lab, cc, cxx, env)
        print(json.dumps(rep, ensure_ascii=False, indent=2))
        return 0 if rep["ok"] and rep["score"] == rep["max_score"] else 1

    print(f"CC={cc}\nCXX={cxx}")
    r = subprocess.run([sys.executable, str(LABS / "make_starters.py"), "--check"],
                       capture_output=True, text=True, encoding="utf-8", errors="replace")
    report("starter/ khop voi solutions/ (make_starters.py --check)", r.returncode == 0, r.stdout + r.stderr)
    for d in sorted(p for p in LABS.iterdir() if (p / "lab.json").exists()):
        if a.only and a.only != d.name:
            continue
        try:
            _, lab, sc = load_lab(d.name)
            report(f"{d.name}: scenario hop le", True)
        except (ScenarioError, ValueError, OSError) as e:
            report(f"{d.name}: scenario hop le", False, str(e))
            continue
        for bid, rel in lab["solutions"].items():
            if a.board and a.board != bid:
                continue
            t0 = time.monotonic()
            rep = grade(d / rel, bid, d.name, cc, cxx, env)
            full = rep["ok"] and rep["score"] == rep["max_score"]
            report(f"{d.name}/{bid}: loi giai dat {rep['score']}/{rep['max_score']} "
                   f"({time.monotonic() - t0:.1f}s)", full, summarize(rep))
            warns = [w for t in rep.get("tests", []) for w in t["warnings"]]
            report(f"{d.name}/{bid}: loi giai khong WARN", not warns, str(warns[:3]))
        for bid, rel in lab.get("starters", {}).items():
            if a.board and a.board != bid:
                continue
            with tempfile.TemporaryDirectory(prefix="vhal-st-", ignore_cleanup_errors=True) as tmp:
                exe, log, warn, _ = build_code(bid, (d / rel).read_text(encoding="utf-8"), tmp, cc, cxx,
                                               lab_wiring(lab, bid))
            report(f"{d.name}/{rel} [{bid}]: code mau build duoc" + (" (co warning)" if warn else ""),
                   exe is not None, log[-800:])
        for m in lab.get("mutants", []):
            if a.board and a.board != m["board"]:
                continue
            rep = grade(d / m["file"], m["board"], d.name, cc, cxx, env)
            failed = {t["name"] for t in rep.get("tests", []) if not t["passed"]}
            missing = set(m["must_fail"]) - failed
            report(f"{d.name}/{m['file']}: bat duoc loi ({rep['score']}/{rep['max_score']})",
                   rep["ok"] and not missing, f"khong fail: {sorted(missing)}\n{summarize(rep)}")
    print(f"\n{sum(results)}/{len(results)} passed")
    return 0 if all(results) else 1


if __name__ == "__main__":
    sys.exit(main())

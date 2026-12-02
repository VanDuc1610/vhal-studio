"""Tìm toolchain / emulator cho giai đoạn D (chạy firmware thật).

Mặc định mọi thứ nằm ở C:\\vhal-tools (đường dẫn ASCII). Đổi bằng biến môi trường:
  VHAL_TOOLS        thư mục gốc (renode_*/, qemu/, arduino-cli/, stm32/)
  VHAL_ARM_GCC      đường dẫn arm-none-eabi-gcc
  VHAL_RENODE       đường dẫn renode.exe
  VHAL_QEMU_XTENSA  đường dẫn qemu-system-xtensa.exe
  VHAL_ARDUINO_CLI  đường dẫn arduino-cli.exe
"""
import os
import shutil
import subprocess
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
CRUNTIME = HERE.parent
TOOLS = Path(os.environ.get("VHAL_TOOLS", r"C:\vhal-tools"))

# Phần mềm bảo mật trên máy dev (ReasonLabs, Avast) thỉnh thoảng chặn việc khởi chạy exe lớn
# (cc1/cc1plus ~30 MB) trong vài phút: gcc báo "cannot execute ... CreateProcess", hoặc exe bị khóa.
# Đây là lỗi môi trường, không phải lỗi code người dùng, nên thử lại.
_TRANSIENT = ("CreateProcess:", "cannot execute", "Permission denied", "being used by another process")


def no_timer_throttle(proc=None):
    """Windows 11 bỏ qua yêu cầu timer 1 ms (timeBeginPeriod) và hạ ưu tiên CPU (EcoQoS) với tiến trình chạy nền
    không có cửa sổ: mỗi lần chờ ngắn làm tròn lên ~15,6 ms. QEMU/Renode chạy thời gian thực khi đó chậm hẳn
    (F6 stepper QEMU không kịp, có lần watchdog reset, 2026-12-01). Tắt chế độ đó cho `proc` (Popen), hoặc cho
    chính tiến trình này khi `proc` là None. Không được thì thôi (chỉ chậm hơn)."""
    if os.name != "nt":
        return
    try:
        import ctypes
        from ctypes import wintypes

        class PPT(ctypes.Structure):
            _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG), ("StateMask", wintypes.ULONG)]

        # PROCESS_POWER_THROTTLING_EXECUTION_SPEED = 1, _IGNORE_TIMER_RESOLUTION = 4; ProcessPowerThrottling = 4
        st = PPT(1, 1 | 4, 0)
        k32 = ctypes.windll.kernel32
        handle = wintypes.HANDLE(int(proc._handle)) if proc is not None else k32.GetCurrentProcess()
        k32.SetProcessInformation(handle, 4, ctypes.byref(st), ctypes.sizeof(st))
    except Exception:
        pass


def run_tool(cmd, cwd=None, attempts=4):
    """Chạy một bước build. Trả (returncode, stdout+stderr), thử lại khi gặp lỗi khởi chạy tạm thời."""
    for i in range(attempts):
        try:
            r = subprocess.run([str(c) for c in cmd], cwd=cwd, capture_output=True, text=True,
                               encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL)
            rc, out = r.returncode, r.stdout + r.stderr
        except PermissionError as e:          # chính exe công cụ đang bị khóa
            rc, out = 1, f"{e}\n"
        if rc == 0 or i == attempts - 1 or not any(t in out for t in _TRANSIENT):
            return rc, out
        time.sleep(1.5 * (i + 1))


def _first(env, *cands):
    v = os.environ.get(env)
    if v:
        return Path(v)
    for c in cands:
        if c and Path(c).exists():
            return Path(c)
    return None


def arm_gcc():
    return _first("VHAL_ARM_GCC", shutil.which("arm-none-eabi-gcc"),
                  r"C:\msys64\ucrt64\bin\arm-none-eabi-gcc.exe")


def renode():
    found = sorted(TOOLS.glob("renode_*/renode.exe"))
    return _first("VHAL_RENODE", found[-1] if found else None, shutil.which("renode"))


def qemu_xtensa():
    return _first("VHAL_QEMU_XTENSA", TOOLS / "qemu" / "qemu" / "bin" / "qemu-system-xtensa.exe",
                  shutil.which("qemu-system-xtensa"))


def qemu_riscv32():
    """M2 (37.3): QEMU riscv32 của Espressif (ESP32-C3)."""
    return _first("VHAL_QEMU_RISCV32", TOOLS / "qemu-riscv32" / "qemu" / "bin" / "qemu-system-riscv32.exe",
                  shutil.which("qemu-system-riscv32"))


def arduino_cli():
    return _first("VHAL_ARDUINO_CLI", TOOLS / "arduino-cli" / "arduino-cli.exe", shutil.which("arduino-cli"))


def arduino_cli_config():
    return TOOLS / "arduino-cli" / "arduino-cli.yaml"


def stm32_root():
    return TOOLS / "stm32"


def cache_dir(name):
    base = Path(os.environ.get("LOCALAPPDATA") or os.environ.get("TEMP") or "/tmp")
    d = base / "vhal-emu-cache" / name
    d.mkdir(parents=True, exist_ok=True)
    return d


def status():
    """Dùng cho /api/boards: emulator nào sẵn sàng."""
    st = stm32_root()
    return {
        "stm32": bool(arm_gcc() and renode() and (st / "stm32f4xx-hal-driver").exists()),
        "esp32": bool(qemu_xtensa() and arduino_cli()),
    }

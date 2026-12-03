"""Build main.c (CubeMX / thanh ghi) thành ELF thật cho NUCLEO-F446RE / F411RE.

    python c-runtime/emu/build_stm32.py firmware.c --board nucleo_f446re -o out.elf

HAL của ST được biên dịch một lần thành libhal.a và cache theo (board, cờ, phiên bản gcc).
"""
import argparse
import hashlib
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import tools  # noqa: E402

BOARDS = {
    "nucleo_f446re": {"define": "STM32F446xx", "startup": "startup_stm32f446xx.s", "fam": "f4"},
    "nucleo_f411re": {"define": "STM32F411xE", "startup": "startup_stm32f411xe.s", "fam": "f4"},
    # M1 (PROJECT_SPEC 36.3)
    "nucleo_f401re": {"define": "STM32F401xE", "startup": "startup_stm32f401xe.s", "fam": "f4", "ld": "nucleo_f401.ld"},
    "stm32f407g_disc1": {"define": "STM32F407xx", "startup": "startup_stm32f407xx.s", "fam": "f4", "ld": "disc1_f407.ld"},
    "nucleo_l476rg": {"define": "STM32L476xx", "startup": "startup_stm32l476xx.s", "fam": "l4"},   # E4.2
    # F5 (PROJECT_SPEC 20.4): Cortex-M3, không FPU
    "bluepill_f103": {"define": "STM32F103xB", "startup": "startup_stm32f103xb.s", "fam": "f1",
                      "cpu": ["-mcpu=cortex-m3", "-mthumb", "-mfloat-abi=soft"], "ld": "bluepill_f1.ld"},
    # M5 (PROJECT_SPEC 40.4): G0 = Cortex-M0+ không FPU; G4 = Cortex-M4F
    "nucleo_g071rb": {"define": "STM32G071xx", "startup": "startup_stm32g071xx.s", "fam": "g0",
                      "cpu": ["-mcpu=cortex-m0plus", "-mthumb", "-mfloat-abi=soft"]},
    "nucleo_g431rb": {"define": "STM32G431xx", "startup": "startup_stm32g431xx.s", "fam": "g4", "ld": "nucleo_g431.ld"},
    "nucleo_g474re": {"define": "STM32G474xx", "startup": "startup_stm32g474xx.s", "fam": "g4", "ld": "nucleo_g474.ld"},
    # M6 (PROJECT_SPEC 41): H743 = Cortex-M7, FPU double precision; RAM = AXI SRAM (nucleo_h7.ld)
    "nucleo_h743zi2": {"define": "STM32H743xx", "startup": "startup_stm32h743xx.s", "fam": "h7",
                       "cpu": ["-mcpu=cortex-m7", "-mthumb", "-mfpu=fpv5-d16", "-mfloat-abi=hard"]},
}
CPU = ["-mcpu=cortex-m4", "-mthumb", "-mfpu=fpv4-sp-d16", "-mfloat-abi=hard"]


def _cpu(board):
    return BOARDS[board].get("cpu", CPU)


def _fam(board):
    """(fam, thư mục HAL, thư mục CMSIS device, thư mục target, linker script) theo dòng chip."""
    f = BOARDS[board]["fam"]
    ld = BOARDS[board].get("ld", f"nucleo_{f}.ld")
    return f, f"stm32{f}xx-hal-driver", f"cmsis-device-{f}", tools.CRUNTIME / "targets" / f"stm32{f}", ld


def available(board):
    """HAL/CMSIS của dòng chip đã có trong C:\\vhal-tools\\stm32 chưa."""
    _, hal, dev, _, _ = _fam(board)
    st = tools.stm32_root()
    return (st / hal / "Src").exists() and (st / dev / "Include").exists()


class BuildError(Exception):
    def __init__(self, log):
        super().__init__(log)
        self.log = log


def _run(cmd, cwd=None):
    return tools.run_tool(cmd, cwd)


def _gcc():
    g = tools.arm_gcc()
    if not g:
        raise BuildError("Không tìm thấy arm-none-eabi-gcc (cài: pacman -S mingw-w64-ucrt-x86_64-arm-none-eabi-toolchain)")
    return g


def _incs(board, target):
    st = tools.stm32_root()
    _, hal, dev, _, _ = _fam(board)
    return [target, st / hal / "Inc", st / dev / "Include", st / "CMSIS_5" / "CMSIS" / "Core" / "Include"]


def _common(board, target):
    return _cpu(board) + ["-D" + BOARDS[board]["define"], "-DUSE_HAL_DRIVER", "-DVHAL_TARGET_REAL", "-Os", "-g",
                  "-ffunction-sections", "-fdata-sections", "-Wall"] + ["-I" + str(i) for i in _incs(board, target)]


def _target_files(board):
    f, _, _, _, ld = _fam(board)
    extra = ["stm32l4xx_nucleo.h"] if f == "l4" else []      # BSP tối thiểu mà main.h của CubeIDE L4 hay include
    return ["main.h", f"stm32{f}xx_hal_conf.h", ld, "vhal_target_stm32.c", *extra]


def hal_lib(board):
    """libhal.a (+ startup.o, system.o, vhal_target.o) cho board, cache theo khóa nội dung."""
    gcc = _gcc()
    st = tools.stm32_root()
    f, hal, dev, TARGET, _ = _fam(board)
    TARGET_FILES = _target_files(board)
    if not available(board):
        raise BuildError(f"Thiếu HAL/CMSIS STM32{f.upper()} trong {st} ({hal}, {dev})")
    hal_src = sorted(p for p in (st / hal / "Src").glob(f"stm32{f}xx_*.c")
                     if "template" not in p.name)
    extra = [st / dev / "Source" / "Templates" / "gcc" / BOARDS[board]["startup"],
             st / dev / "Source" / "Templates" / f"system_stm32{f}xx.c",
             None]
    h = hashlib.sha256()
    h.update(repr((board, _common(board, "T"), _run([gcc, "--version"])[1])).encode())
    for p in hal_src + extra[:2] + [TARGET / f for f in TARGET_FILES]:
        h.update(p.name.encode())
        h.update(p.read_bytes())
    out = tools.cache_dir("stm32") / f"{board}-{h.hexdigest()[:16]}"
    if (out / "done").exists():
        return out
    tmp = Path(tempfile.mkdtemp(prefix="hal-", dir=out.parent))
    # ld/cc1 của arm-none-eabi không mở được đường dẫn Unicode (VD "vọc_code"):
    # chép phần target sang thư mục cache (ASCII) rồi dùng bản chép.
    tgt = tmp / "target"
    tgt.mkdir()
    for f in TARGET_FILES:
        (tgt / f).write_bytes((TARGET / f).read_bytes())
    extra[2] = tgt / "vhal_target_stm32.c"
    final_tgt = out / "target"
    objs = []
    for src in hal_src:
        o = tmp / (src.stem + ".o")
        rc, log = _run([gcc, *_common(board, final_tgt), "-I" + str(tgt), "-w", "-c", src, "-o", o])
        if rc:
            raise BuildError(f"Lỗi build HAL ({src.name}):\n{log}")
        objs.append(o)
    rc, log = _run([gcc.with_name("arm-none-eabi-ar.exe" if gcc.suffix == ".exe" else "arm-none-eabi-ar"),
                    "rcs", tmp / "libhal.a", *objs])
    if rc:
        raise BuildError(log)
    for src, name in zip(extra, ["startup.o", "system.o", "vhal_target.o"]):
        rc, log = _run([gcc, *_common(board, final_tgt), "-I" + str(tgt), "-c", src, "-o", tmp / name])
        if rc:
            raise BuildError(f"Lỗi build {src.name}:\n{log}")
    for o in objs:
        o.unlink()
    (tmp / "done").write_text("ok")
    try:
        tmp.rename(out)
    except OSError:          # build song song đã xong trước
        pass
    return out if (out / "done").exists() else tmp


def build(src, board, out_elf):
    """Trả về log compiler (warning). Lỗi -> BuildError(log)."""
    if board not in BOARDS:
        raise BuildError(f"Board {board} không có đích firmware thật")
    gcc = _gcc()
    lib = hal_lib(board)
    out_elf = Path(out_elf)
    work = out_elf.parent
    obj = work / "main.o"
    tgt = lib / "target"
    src = Path(src)
    if not src.name.isascii() or src.parent != work:
        local = work / ("main" + (src.suffix or ".c"))
        if src.resolve() != local.resolve():
            local.write_bytes(src.read_bytes())
        src = local
    rc, log1 = _run([gcc, *_common(board, tgt), "-c", src, "-o", obj])
    if rc:
        raise BuildError(log1)
    return _link(gcc, lib, [obj], out_elf, log1, cpp=False, ld=_fam(board)[4], cpu=_cpu(board))


def _link(gcc, lib, objs, out_elf, log1, cpp, ld, cpu=CPU):
    tgt = lib / "target"
    work = Path(out_elf).parent
    linker = gcc.with_name(gcc.name.replace("gcc", "g++")) if cpp else gcc
    # vhal_target.o đứng TRƯỚC startup.o: handler weak của nó thắng alias Default_Handler.
    rc, log2 = _run([linker, *cpu, "-T", tgt / ld, "--specs=nano.specs", "--specs=nosys.specs",
                     "-Wl,--gc-sections", "-Wl,-Map=" + str(work / "firmware.map"),
                     *objs, lib / "vhal_target.o", lib / "system.o", lib / "startup.o", lib / "libhal.a",
                     "-u", "_printf_float", "-o", out_elf])
    if rc:
        raise BuildError(log1 + log2)
    return (log1 + log2).strip()


def build_project(board, proj_dir, plan, out_elf):
    """Dự án nhiều file (PROJECT_SPEC 13.3): biên dịch plan["units"] trong `proj_dir` (đã ghi bằng
    project.write_project, đường dẫn ASCII). -I của dự án đứng trước HAL/target, nên main.h,
    stm32f4xx_hal_conf.h của người dùng thắng bản của ta. Trả về log warning."""
    if board not in BOARDS:
        raise BuildError(f"Board {board} không có đích firmware thật")
    gcc = _gcc()
    lib = hal_lib(board)
    tgt = lib / "target"
    proj = Path(proj_dir)
    out_elf = Path(out_elf)
    work = out_elf.parent
    incs = ["-I" + str((proj / d).resolve()) for d in plan["include_dirs"]]
    gxx = gcc.with_name(gcc.name.replace("gcc", "g++"))
    objs, logs, cpp = [], "", False
    for i, u in enumerate(plan["units"]):
        src = (proj / u["path"]).resolve()
        if not str(src).isascii():
            raise BuildError(f"{u['path']}: tên file/thư mục có dấu, toolchain ARM không mở được. Hãy đổi sang tên không dấu.")
        is_cpp = u["lang"] == "cpp"
        cpp = cpp or is_cpp
        extra = ["-std=gnu++17", "-fno-exceptions", "-fno-rtti"] if is_cpp else ["-std=gnu11"]
        obj = work / f"u{i}.o"
        rc, lg = _run([gxx if is_cpp else gcc, *incs, *_common(board, tgt), *extra, "-c", src, "-o", obj])
        logs += lg
        if rc:
            raise BuildError(logs)
        objs.append(obj)
    return _link(gcc, lib, objs, out_elf, logs, cpp, ld=_fam(board)[4], cpu=_cpu(board))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("--board", default="nucleo_f446re")
    ap.add_argument("-o", "--out", default="firmware.elf")
    a = ap.parse_args()
    try:
        log = build(Path(a.src).resolve(), a.board, Path(a.out).resolve())
    except BuildError as e:
        print(e.log, file=sys.stderr)
        return 1
    if log:
        print(log)
    return 0


if __name__ == "__main__":
    sys.exit(main())

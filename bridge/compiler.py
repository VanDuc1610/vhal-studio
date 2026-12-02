"""Compile firmware without a shell; caller owns the returned temporary build."""

from dataclasses import dataclass, field
from pathlib import Path
import os
import shutil
import subprocess
import sys
import tempfile
import time
import re

from .boards import ROOT, get_board, load_manifest
from .build_cache import RuntimeCache, runtime_key, library_dependencies, library_key
from .projects import prepare, runtime as project_runtime


class CompilationError(RuntimeError):
    def __init__(self, message: str, stdout: str = "", stderr: str = "", diagnostics=None):
        self.stdout = stdout
        self.stderr = stderr
        self.diagnostics = list(diagnostics or [])
        super().__init__("\n".join(part for part in (message, stdout, stderr) if part))


def native_diagnostics(log, project_dir):
    """Map unsupported AVR register errors, preserving source #line locations."""
    diagnostics = []
    register = re.compile(r"[‘'`]((?:TCCR|TIMSK|TIFR|OCR|ICR|TCNT|UCSR|UBRR|UDR|ADCSRA|ADCSRB|ADMUX|SPCR|SPSR|SPDR|SREG|EIMSK|EICRA|PCICR|PCMSK)[A-Z0-9]*)[’'`]")
    location = re.compile(r"^(.*?):(\d+):(\d+):\s*(?:fatal )?error:\s*(.*)$")
    for line in log.splitlines():
        match = location.match(line)
        if not match:
            continue
        symbol = register.search(match[4])
        if symbol is None or not any(word in match[4] for word in ('not declared', 'undeclared')):
            continue
        path = match[1].replace('\\', '/')
        prefix = project_dir.as_posix().rstrip('/') + '/'
        if path.startswith(prefix):
            path = path[len(prefix):]
        diagnostics.append(dict(code='avr_reg_unsupported', level='error', file=path,
                                line=int(match[2]), col=int(match[3]), symbol=symbol[1],
                                message=match[4], raw=line))
    return diagnostics


@dataclass
class CompiledProgram:
    executable: Path
    stdout: str = ""
    stderr: str = ""
    _directory: tempfile.TemporaryDirectory = field(repr=False, default=None)
    env: dict[str, str] | None = field(repr=False, default=None)
    cache_hit: bool = False

    @property
    def command(self) -> list[str]:
        return [str(self.executable)]

    def cleanup(self) -> None:
        if self._directory is not None:
            try:
                self._directory.cleanup()
            except PermissionError:
                # Processes are reaped by the owner before cleanup. AV may
                # still briefly hold the executable; do not fail stop/shutdown.
                pass


def find_compiler() -> str:
    configured = os.environ.get("VHAL_CC")
    if configured:
        executable = shutil.which(configured)
        if executable:
            return executable
        raise CompilationError(f"VHAL_CC compiler not found: {configured}")
    for name in ("gcc", "clang"):
        executable = shutil.which(name)
        if executable:
            return executable
    raise CompilationError("No C compiler found. Install gcc or clang and add it to PATH.")


def find_cxx(cc: str) -> str:
    configured = os.environ.get("VHAL_CXX")
    if configured:
        executable = shutil.which(configured)
        if executable:
            return executable
        raise CompilationError(f"VHAL_CXX compiler not found: {configured}")
    path = Path(cc)
    name = path.name
    for c_name, cxx_name in (("clang", "clang++"), ("gcc", "g++"), ("cc", "c++")):
        if c_name in name.lower():
            index = name.lower().rfind(c_name)
            candidate = str(path.with_name(name[:index] + cxx_name + name[index + len(c_name):]))
            executable = shutil.which(candidate)
            if executable:
                return executable
            raise CompilationError(f"C++ compiler not found beside CC: {candidate}. Set VHAL_CXX.")
    raise CompilationError(f"Cannot derive C++ compiler from {cc}. Set VHAL_CXX.")


def check_toolchain(cc: str, board: dict, env: dict, timeout: float) -> None:
    if sys.platform == "win32" and board["id"] != "generic" and "gcc" in Path(cc).stem.lower():
        result = subprocess.run([cc, "-dumpversion"], capture_output=True, encoding="utf-8",
                                errors="replace", check=False, timeout=timeout, env=env)
        try:
            major = int(result.stdout.strip().split(".")[0])
        except ValueError as exc:
            raise CompilationError("Cannot determine GCC version.", result.stdout, result.stderr) from exc
        if major < 8:
            raise CompilationError(
                f"Board {board['id']} needs mingw-w64 GCC >= 8 or clang; GCC {result.stdout.strip()} "
                "cannot link the required weak symbols. Set VHAL_CC to a supported compiler."
            )


def compile_code(code: str | None = None, *, files=None, plan: dict | None = None, root: Path = ROOT, board: str = "generic", timeout: float = 120,
                 use_cache: bool = True, cache_root: Path | None = None) -> CompiledProgram:
    try:
        manifest = load_manifest(root)
        profile = get_board(manifest, board)
    except (OSError, ValueError) as exc:
        raise CompilationError(f"Could not load board profile: {exc}") from exc
    try:
        if plan is None:
            plan = prepare(board, code, files)
    except ValueError as exc:
        raise CompilationError(str(exc)) from exc
    compiler = find_compiler()
    needs_cxx = profile["lang"] == "cpp" or any(u["lang"] == "cpp" for u in plan["units"]) or any(Path(src).suffix == ".cpp" for src in profile["sources"])
    cxx = find_cxx(compiler) if needs_cxx else None
    env = os.environ.copy()
    directories = [str(Path(executable).resolve().parent) for executable in (compiler, cxx) if executable]
    env["PATH"] = os.pathsep.join(dict.fromkeys(directories)) + os.pathsep + env.get("PATH", "")
    runtime = Path(root) / "c-runtime"
    directory = tempfile.TemporaryDirectory(prefix="vhal-", ignore_cleanup_errors=True)
    stdout, stderr = [], []
    deadline = time.monotonic() + timeout
    try:
        check_toolchain(compiler, profile, env, max(0.001, deadline - time.monotonic()))
        build = Path(directory.name)
        if not str(build).isascii():
            raise CompilationError("TEMP cần đường dẫn ASCII; hãy đặt TEMP/TMP sang thư mục ASCII")
        project_dir = build / "project"
        project_runtime().write_project(plan, project_dir)
        env.update(plan["env"])
        # Older MinGW CRTs cannot open Unicode argv paths. Python copies the
        # runtime with Unicode-aware filesystem APIs; GCC sees relative paths.
        folders = {"src", *profile["include_dirs"], *(str(Path(src).parent) for src in profile["sources"])}
        for folder in sorted(folders):
            shutil.copytree(runtime / folder, build / "c-runtime" / folder, dirs_exist_ok=True)
        executable = build / ("firmware.exe" if sys.platform == "win32" else "firmware")
        rules = manifest["build"]
        common = [*rules["warnings"], *("-Ic-runtime/" + path for path in profile["include_dirs"]),
                  "-Ic-runtime/src", *("-D" + define for define in profile["defines"])]

        def invoke(command):
            result = subprocess.run(command, capture_output=True, encoding="utf-8", errors="replace",
                                    timeout=max(0.001, deadline - time.monotonic()), check=False, cwd=build, env=env)
            stdout.append(result.stdout)
            stderr.append(result.stderr)
            if result.returncode:
                log = "".join(stderr)
                diagnostics = native_diagnostics(log, project_dir) if profile.get('family') == 'avr' else []
                raise CompilationError("Firmware compilation/link failed.", "".join(stdout), log, diagnostics)

        objects = []
        cache = RuntimeCache(cache_root)
        lib_cache = RuntimeCache(cache.root / "libraries-v1")
        cache_hit = False
        key = None
        runtime_objects = [f"source{i}.o" for i in range(len(profile["sources"]))]
        if use_cache and os.environ.get("VHAL_BUILD_CACHE") != "0":
            identities = []
            for executable_path in dict.fromkeys([compiler] + ([cxx] if cxx else [])):
                version = subprocess.run([executable_path, "--version"], capture_output=True,
                                         encoding="utf-8", errors="replace", check=False, env=env,
                                         timeout=max(0.001, deadline - time.monotonic()))
                if version.returncode:
                    raise CompilationError("Cannot identify compiler version.", version.stdout, version.stderr)
                identities.append({"path": str(Path(executable_path).resolve()),
                                   "version": version.stdout + version.stderr})
            key = runtime_key(build, profile, rules, identities, common)
            restored = cache.restore(key, build, runtime_objects)
            if restored is not None:
                cache_hit = True
                stdout.append(restored["stdout"])
                stderr.append(restored["stderr"])
        sources = [("c-runtime/" + path, None) for path in profile["sources"]] + [(str((project_dir / u["path"]).resolve()), u) for u in plan["units"]]
        dependencies = library_dependencies([Path(d) for d in plan["include_dirs"]], project_dir) if key and any(u.get("library") for u in plan["units"]) else []
        for index, (path, unit) in enumerate(sources):
            user = unit is not None
            if user and key is not None and not cache_hit:
                cache.publish(key, build, runtime_objects, "".join(stdout), "".join(stderr))
            if not user and cache_hit:
                objects.append(f"source{index}.o")
                continue
            cpp = (unit["lang"] == "cpp") if user else Path(path).suffix == ".cpp"
            command = [cxx if cpp else compiler, rules["cxx_std"] if cpp else rules["c_std"], *common]
            if user:
                insert = 2 + len(rules["warnings"])
                command[insert:insert] = ["-I" + str((Path(d) if Path(d).is_absolute() else project_dir / d).resolve()) for d in plan["include_dirs"]]
                command.extend("-D" + d for d in plan["defines"])
                for header in unit["force_include"]:
                    command.extend(["-include", header])
            if cpp and Path(path).suffix != ".cpp":
                command.extend(["-x", "c++"])
            obj = f"source{index}.o"
            if unit and unit.get("library"):
                command.append("-w")
                invocation = [*command, "-c", path, "-o", "library.o"]
                lib_key = library_key(invocation, build, key, dependencies) if key else None
                restored = lib_cache.restore(lib_key, build, ["library.o"]) if lib_key else None
                if restored is None:
                    out_start, err_start = len(stdout), len(stderr)
                    invoke(invocation)
                    if lib_key:
                        lib_cache.publish(lib_key, build, ["library.o"], "".join(stdout[out_start:]), "".join(stderr[err_start:]))
                else:
                    stdout.append(restored["stdout"])
                    stderr.append(restored["stderr"])
                (build / "library.o").replace(build / obj)
            else:
                invoke([*command, "-c", path, "-o", obj])
            objects.append(obj)
        libraries = rules["libs_windows"] if sys.platform == "win32" else rules["libs_posix"]
        invoke([cxx if needs_cxx else compiler, *objects, "-o", executable.name, *libraries])
        return CompiledProgram(executable, "".join(stdout), "".join(w + "\n" for w in plan["warnings"]) + "".join(stderr), directory, env, cache_hit)
    except subprocess.TimeoutExpired as exc:
        directory.cleanup()
        def decode(value):
            return value.decode("utf-8", errors="replace") if isinstance(value, bytes) else value or ""
        raise CompilationError("Firmware compilation timed out.", "".join(stdout) + decode(exc.stdout), "".join(stderr) + decode(exc.stderr)) from exc
    except OSError as exc:
        directory.cleanup()
        raise CompilationError(f"Could not compile firmware: {exc}") from exc
    except BaseException:
        directory.cleanup()
        raise

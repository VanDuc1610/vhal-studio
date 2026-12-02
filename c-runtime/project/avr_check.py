"""Kiểm tra AVR offline; prototype regex chỉ hỗ trợ hàm Arduino thông thường.

Caller truyền các file của đúng một node. Không chạy firmware và không tải thư viện.
"""
from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import subprocess
import tempfile
import time


_VERSION = 'm3-avr-3'   # 3: cảnh báo trong <lib>/<core> -> info
_FLAGS = ['-Os', '-Wall', '-Wextra', '-Woverflow', '-Wtype-limits',
          '-ffunction-sections', '-fdata-sections', '-DF_CPU=16000000L',
          '-DARDUINO=10819', '-DARDUINO_ARCH_AVR']
_INCLUDE = re.compile(r'^\s*#\s*include\s*[<"]([^>"]+)[>"]', re.M)
_DIAG = re.compile(r'^(.*?):(\d+)(?::(\d+))?:\s*(warning|error|fatal error|note):\s*(.*)$')
_SERVO_H = '''#pragma once
#include <Arduino.h>
class Servo { public:
 uint8_t attach(int); uint8_t attach(int,int,int); void detach();
 void write(int); void writeMicroseconds(int); int read();
 int readMicroseconds(); bool attached();
};
'''
_SERVO_CPP = '''#include "Servo.h"
uint8_t Servo::attach(int){return 1;}
uint8_t Servo::attach(int,int,int){return 1;}
void Servo::detach(){} void Servo::write(int){} void Servo::writeMicroseconds(int){}
int Servo::read(){return 0;} int Servo::readMicroseconds(){return 1500;}
bool Servo::attached(){return true;}
'''


class _Stopped(Exception):
    pass


def _hash(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def _fingerprint(directory):
    """Metadata toàn cây, gồm header và compiler support files, để vô hiệu cache."""
    return [(p.relative_to(directory).as_posix(), p.stat().st_size, p.stat().st_mtime_ns)
            for p in sorted(directory.rglob('*')) if p.is_file()]


def _publish(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(prefix='publish-', dir=path.parent)
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as stream:
            json.dump(value, stream, ensure_ascii=True)
        os.replace(name, path)
    finally:
        if os.path.exists(name):
            os.unlink(name)


def _prototypes(source):
    # Mask comments/strings without changing offsets. Templates, macros, custom
    # types/default arguments and conditional definitions need explicit prototypes.
    masked = re.sub(r'//[^\n]*|/\*.*?\*/|"(?:\\.|[^"\\])*"|\'(?:\\.|[^\'\\])*\'',
                    lambda m: ''.join('\n' if c == '\n' else ' ' for c in m[0]),
                    source, flags=re.S)
    pattern = r'(?:^|[;}\n])\s*((?:(?:static|inline|unsigned|signed|const|long|short)\s+)*(?:void|bool|char|int|float|double|byte|word|size_t|u?int(?:8|16|32|64)_t)\s+\**\s*[A-Za-z_]\w*\s*\([^{};]*\))\s*\{'
    return [m[1].strip() + ';' for m in re.finditer(pattern, masked)]


def avr_check(profile: dict, files: dict[str, str], *, timeout: float = 30,
              cancel=None, root: str | None = None) -> dict:
    """Trả schema PROJECT_SPEC 38.4; hủy/timeout luôn kill và reap compiler."""
    start = time.monotonic()
    result = dict(status='unavailable', reason=None, tool=None, flash=None, ram=None,
                  diagnostics=[], ms=0, cached=False)
    diagnostics = result['diagnostics']

    def check():
        if cancel is not None and cancel.is_set():
            raise _Stopped('cancelled')
        if time.monotonic() - start >= timeout:
            raise _Stopped('timeout')

    def run(args, cwd):
        check()
        # Temporary file avoids PIPE deadlocks on long compiler diagnostics.
        with tempfile.TemporaryFile() as output:
            proc = subprocess.Popen([str(x) for x in args], cwd=cwd,
                                    stdout=output, stderr=subprocess.STDOUT,
                                    creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))
            try:
                while proc.poll() is None:
                    check()
                    time.sleep(0.02)
                check()
            finally:
                if proc.poll() is None:
                    proc.kill()
                proc.wait()
            output.seek(0)
            return proc.returncode, output.read().decode('utf-8', errors='replace')

    def diagnostic(code, message, level='error', file=None, line=None, col=None, raw=None):
        item = dict(file=file, line=line, col=col, level=level, code=code,
                    message=message, raw=raw or message)
        if item not in diagnostics:
            diagnostics.append(item)

    try:
        check()
        target = profile['avr']
        avr_root = Path(root or os.environ.get('VHAL_AVR_ROOT') or r'C:\vhal-tools\avr')
        core = avr_root / 'core'
        gcc = avr_root / 'gcc'
        tools = {name: gcc / 'bin' / ('avr-' + name + ('.exe' if os.name == 'nt' else ''))
                 for name in ['g++', 'gcc', 'ar', 'size']}
        required = [*tools.values(), core / 'boards.txt', core / 'cores/arduino/Arduino.h',
                    core / 'variants' / target['variant'] / 'pins_arduino.h']
        missing = [str(p) for p in required if not p.is_file()]
        if missing:
            result['reason'] = 'missing AVR tools/core: ' + ', '.join(missing)
            return result
        temp_root = Path(tempfile.gettempdir())
        if not str(temp_root).isascii():
            result['reason'] = 'AVR requires an ASCII TEMP directory'
            return result
        cache = temp_root / 'vhal-avr-cache'
        cache.mkdir(exist_ok=True)
        external = Path(r'C:\vhal-tools\arduino-libs')
        libraries = {}
        for base in [core / 'libraries', external]:
            if not base.is_dir():
                continue
            for lib in sorted(base.iterdir()):
                props = lib / 'library.properties'
                if not props.is_file():
                    continue
                text = props.read_text(encoding='utf-8', errors='replace')
                arch = re.search(r'^architectures\s*=\s*(.*)$', text, re.M)
                if arch and {'avr', '*'}.intersection(x.strip() for x in arch[1].split(',')):
                    libraries[lib.name] = lib
        fingerprint = _hash([str(avr_root.resolve()), _fingerprint(core), _fingerprint(gcc),
                             [(str(p), _fingerprint(p)) for p in libraries.values()]])
        flags = _FLAGS + ['-mmcu=' + target['mcu'], '-D' + target['board_define']]
        key = _hash([_VERSION, fingerprint, profile['fqbn'], target, flags, files])
        result_path = cache / 'results' / (key + '.json')
        check()
        if result_path.exists():
            try:
                result = json.loads(result_path.read_text(encoding='utf-8'))
                result.update(cached=True, ms=round((time.monotonic() - start) * 1000))
                return result
            except (ValueError, OSError):
                pass
        with tempfile.TemporaryDirectory(prefix='vhal-avr-') as work_name:
            work = Path(work_name)
            # Mirror all compiler inputs to ASCII TEMP, including offline libraries.
            mirrored_core = work / 'core'
            shutil.copytree(core, mirrored_core)
            sketch = work / 'sketch'
            sketch.mkdir()
            path_map = {}
            for name, content in files.items():
                normalized = name.replace('\\', '/')
                rel = PurePosixPath(normalized)
                if rel.is_absolute() or '..' in rel.parts or ':' in normalized:
                    raise ValueError('invalid project path: ' + name)
                if rel.suffix.lower() not in {'.ino', '.cpp', '.c', '.h', '.hpp', '.hh', '.s'}:
                    continue
                if not normalized.isascii():
                    raise ValueError('non-ASCII source filename: ' + name)
                path = sketch.joinpath(*rel.parts)
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(content, encoding='utf-8')
                path_map[path.as_posix()] = name
                path_map[normalized] = name
            selected = {}
            pending = list(files.values())
            seen_headers = set()
            servo = False
            while pending:
                check()
                for header in _INCLUDE.findall(pending.pop()):
                    if header in seen_headers:
                        continue
                    seen_headers.add(header)
                    if header == 'Servo.h':
                        servo = True
                        continue
                    # Local/core headers take precedence; still inspect their includes.
                    local = [sketch / header, mirrored_core / 'cores/arduino' / header,
                             mirrored_core / 'variants' / target['variant'] / header]
                    found = next((p for p in local if p.is_file()), None)
                    if found:
                        pending.append(found.read_text(encoding='utf-8', errors='replace'))
                        continue
                    for name, lib in libraries.items():
                        if (lib / 'src' / header).is_file() or (lib / header).is_file():
                            if name not in selected:
                                dest = work / 'libs' / name
                                shutil.copytree(lib, dest)
                                selected[name] = dest
                                for p in dest.rglob('*'):
                                    if p.suffix.lower() in {'.h', '.hpp', '.cpp', '.c'} and p.is_file():
                                        pending.append(p.read_text(encoding='utf-8', errors='replace'))
                            break
            if servo:
                dest = work / 'libs/Servo'
                dest.mkdir(parents=True, exist_ok=True)
                (dest / 'Servo.h').write_text(_SERVO_H, encoding='ascii')
                (dest / 'Servo.cpp').write_text(_SERVO_CPP, encoding='ascii')
                selected['Servo'] = dest
                diagnostic('avr_lib_stub', 'Servo dùng stub AVR; flash ước lượng thấp hơn thư viện thật.', 'info')
            includes = [sketch, mirrored_core / 'cores/arduino',
                        mirrored_core / 'variants' / target['variant']]
            includes += sorted({p.parent for p in sketch.rglob('*') if p.is_file()})
            for lib in selected.values():
                includes.append(lib / 'src' if (lib / 'src').is_dir() else lib)
                if (lib / 'utility').is_dir():
                    includes.append(lib / 'utility')
            include_flags = ['-I' + str(p) for p in includes]

            def mapped(path):
                path = path.replace('\\', '/')
                if path in path_map:
                    return path_map[path]
                for base, prefix in [(mirrored_core, '<core>'), (work / 'libs', '<lib>')]:
                    if path.startswith(base.as_posix() + '/'):
                        return prefix + path[len(base.as_posix()):]
                return None

            def parse(output, failed=False):
                count = len(diagnostics)
                for line in output.splitlines():
                    match = _DIAG.match(line)
                    if not match:
                        continue
                    file, row, col, level, message = match.groups()
                    level = 'error' if 'error' in level else level
                    code = ('avr_int16' if level == 'warning' and
                            ('[-Woverflow]' in message or '[-Wtype-limits]' in message)
                            else 'avr_compile' if level == 'error' else 'avr_gcc')
                    where = mapped(file)
                    # Claude (M3): cảnh báo trong thư viện/core người học không sửa được (Arduino IDE mặc định
                    # cũng ẩn) -> giữ trong diagnostics ở mức info, không làm status thành warn.
                    if level == 'warning' and code == 'avr_gcc' and str(where or '').startswith(('<lib>', '<core>')):
                        level = 'info'
                    diagnostic(code, message, level, where, int(row),
                               int(col) if col else None, line)
                if failed and not any(d['level'] == 'error' for d in diagnostics[count:]):
                    diagnostic('avr_compile', output.strip() or 'AVR compilation failed')

            sources = sorted(p for p in sketch.rglob('*') if p.suffix.lower() in {'.cpp', '.c'})
            inos = sorted(sketch.rglob('*.ino'), key=lambda p: (
                0 if p.stem == p.parent.name else 1 if p.name == 'firmware.ino' else 2,
                p.relative_to(sketch).as_posix()))
            if inos:
                chunks = ['#include <Arduino.h>\n']
                for p in inos:
                    chunks.extend(proto + '\n' for proto in _prototypes(p.read_text(encoding='utf-8')))
                for p in inos:
                    chunks += ['#line 1 ' + json.dumps(p.relative_to(sketch).as_posix()) + '\n',
                               p.read_text(encoding='utf-8') + '\n']
                generated = work / 'ino.cpp'
                generated.write_text(''.join(chunks), encoding='utf-8')
                sources.append(generated)
            if not sources:
                diagnostic('avr_compile', 'Không có file .ino/.cpp/.c để kiểm tra.')
            objects = []
            failed = not sources

            def compile_one(source, output):
                compiler = tools['gcc' if source.suffix.lower() in {'.c', '.s'} else 'g++']
                language = (['-std=gnu11'] if source.suffix.lower() == '.c' else
                            ['-x', 'assembler-with-cpp'] if source.suffix.lower() == '.s' else
                            ['-std=gnu++11', '-fno-exceptions', '-fno-threadsafe-statics'])
                # The bundled core's placement-new tag parameters are intentionally
                # unused. Keep user/library -Wextra diagnostics intact.
                core_flags = ['-Wno-unused-parameter'] if source.is_relative_to(mirrored_core) else []
                rc, output_text = run([compiler, *flags, *language, *core_flags, *include_flags,
                                       '-c', source, '-o', output], work)
                parse(output_text, rc != 0)
                return rc == 0

            for index, source in enumerate(sources):
                obj = work / ('user%d.o' % index)
                if not compile_one(source, obj):
                    failed = True
                objects.append(obj)
            # User diagnostics are never hidden by object cache. Core/library warnings
            # are saved alongside each object so cold/warm results stay identical.
            support = list((mirrored_core / 'cores/arduino').glob('*'))
            for lib in selected.values():
                support += list((lib / 'src').rglob('*')) if (lib / 'src').is_dir() else (
                    list(lib.glob('*')) + list((lib / 'utility').glob('*')))
            if not failed:
                for source in sorted(p for p in support if p.suffix.lower() in {'.cpp', '.c', '.s'}):
                    check()
                    rel = source.relative_to(work).as_posix()
                    obj_key = _hash([_VERSION, fingerprint, profile['fqbn'], target, flags,
                                     [] if source.is_relative_to(mirrored_core) else sorted(selected),
                                     rel, _SERVO_H, _SERVO_CPP])
                    obj_dir = cache / 'objects' / obj_key
                    obj = obj_dir / 'code.o'
                    if obj.is_file() and (obj_dir / 'diagnostics.json').is_file():
                        diagnostics.extend(json.loads((obj_dir / 'diagnostics.json').read_text(encoding='utf-8')))
                    else:
                        obj_dir.parent.mkdir(parents=True, exist_ok=True)
                        with tempfile.TemporaryDirectory(prefix='object-', dir=obj_dir.parent) as staging:
                            stage = Path(staging)
                            before = len(diagnostics)
                            if not compile_one(source, stage / 'code.o'):
                                failed = True
                                break
                            (stage / 'diagnostics.json').write_text(json.dumps(diagnostics[before:]), encoding='utf-8')
                            try:
                                os.replace(stage, obj_dir)
                            except OSError:
                                if not obj.is_file():
                                    raise
                    objects.append(obj)
            flash = ram = None
            if not failed:
                elf = work / 'sketch.elf'
                archive = work / 'support.a'
                # Archive members are pulled only when referenced (like Arduino),
                # otherwise unrelated Serial objects inflate RAM/flash estimates.
                rc, output = run([tools['ar'], 'rcs', archive, *objects[len(sources):]], work)
                if rc:
                    raise RuntimeError('avr-ar failed: ' + output)
                rc, output = run([tools['g++'], '-mmcu=' + target['mcu'], '-Os',
                                  '-Wl,--gc-sections', '-Wl,--print-memory-usage',
                                  '-o', elf, *objects[:len(sources)],
                                  '-Wl,--start-group', archive, '-lm', '-Wl,--end-group'], work)
                parse(output, rc != 0)
                if elf.is_file():
                    size_rc, sizes = run([tools['size'], '-A', elf], work)
                    if size_rc:
                        raise RuntimeError('avr-size failed: ' + sizes)
                    sections = {m[1]: int(m[2]) for m in re.finditer(r'^\s*(\.\w+)\s+(\d+)\s+', sizes, re.M)}
                    if '.text' not in sections:
                        raise RuntimeError('avr-size did not report the ELF text section')
                    flash = sections.get('.text', 0) + sections.get('.data', 0)
                    ram = sections.get('.data', 0) + sections.get('.bss', 0)
                else:
                    # GNU ld region report still exists on most overflow failures.
                    for region, used, unit in re.findall(r'^\s*(text|data):\s*(\d+)\s*(B|KB|MB)\b', output, re.M):
                        value = int(used) * {'B': 1, 'KB': 1024, 'MB': 1048576}[unit]
                        if region == 'text':
                            flash = value
                        else:
                            ram = value
                for region, code in [('text', 'avr_flash_full'), ('data', 'avr_ram_full')]:
                    if re.search(r"region\s+[`'\"]?" + region + r"['`\"]?\s+overflowed|will not fit in region\s+[`'\"]?" + region, output):
                        diagnostic(code, 'Bộ nhớ AVR vượt vùng ' + region)
            result['flash'] = dict(used=flash, max=target['flash_max'])
            result['ram'] = dict(used=ram, max=target['ram_max'])
            for used, limit, code in [(flash, target['flash_max'], 'avr_flash_full'),
                                      (ram, target['ram_max'], 'avr_ram_full')]:
                if used is not None and used > limit:
                    diagnostic(code, 'Bộ nhớ AVR: %d / %d byte' % (used, limit))
            if ram is not None and 0.75 < ram / target['ram_max'] <= 1:
                diagnostic('avr_ram_low', 'RAM tĩnh vượt 75%; chưa tính stack/heap.', 'warning')
            result['status'] = ('error' if any(d['level'] == 'error' for d in diagnostics) else
                                'warn' if any(d['level'] == 'warning' for d in diagnostics) else 'ok')
            result['tool'] = 'avr-gcc 7.3.0 / arduino:avr 1.8.7'
            check()
            result['ms'] = round((time.monotonic() - start) * 1000)
            _publish(result_path, result)
    except _Stopped as exc:
        result.update(status='unavailable', reason=str(exc), cached=False)
    except Exception as exc:
        # Public runtime boundary: infrastructure/internal failures do not break
        # the independent native simulation workflow.
        result.update(status='unavailable', reason=str(exc), cached=False)
    finally:
        result['ms'] = round((time.monotonic() - start) * 1000)
    return result

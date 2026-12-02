"""Immutable runtime-object bundles published by atomic directory rename."""

import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile


def digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def runtime_key(build: Path, profile: dict, rules: dict, compilers: list[dict], flags: list[str]) -> str:
    runtime = build / "c-runtime"
    files = [(path.relative_to(runtime).as_posix(), digest(path))
             for path in sorted(runtime.rglob("*")) if path.is_file()]
    payload = {"schema": 1, "board": profile, "rules": rules, "compilers": compilers,
               "flags": flags, "platform": os.name, "files": files}
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=True).encode()).hexdigest()


def library_dependencies(include_dirs: list[Path], project: Path) -> list:
    """External library stats plus project headers that can override includes."""
    external = set()
    for directory in include_dirs:
        if directory.is_absolute():
            external.update(p for p in directory.rglob("*") if p.is_file())
    stats = [(str(p), p.stat().st_mtime_ns, p.stat().st_size) for p in sorted(external)]
    headers = [(p.relative_to(project).as_posix(), digest(p)) for p in sorted(project.rglob("*"))
               if p.is_file() and p.suffix.lower() not in (".c", ".cpp", ".ino")]
    return [stats, headers]


def library_key(command: list[str], build: Path, runtime: str, dependencies: list) -> str:
    source = Path(command[command.index("-c") + 1])
    stat = source.stat()
    payload = {"schema": 1, "runtime": runtime, "dependencies": dependencies,
               "source": [str(source), stat.st_mtime_ns, stat.st_size],
               "command": [part.replace(str(build), "<build>") for part in command]}
    return hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()


class RuntimeCache:
    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root is not None else Path(tempfile.gettempdir()) / "vhal-runtime-objects-v1"

    def restore(self, key: str, build: Path, objects: list[str]) -> dict | None:
        entry = self.root / key
        try:
            metadata = json.loads((entry / "metadata.json").read_text(encoding="utf-8"))
            if not isinstance(metadata, dict):
                return None
            if not isinstance(metadata.get("stdout"), str) or not isinstance(metadata.get("stderr"), str):
                return None
            if set(metadata["objects"]) != set(objects):
                return None
            for name in objects:
                if digest(entry / name) != metadata["objects"][name]:
                    return None
            for name in objects:
                shutil.copyfile(entry / name, build / name)
            return metadata
        except (OSError, ValueError, KeyError, TypeError):
            return None

    def publish(self, key: str, build: Path, objects: list[str], stdout: str, stderr: str) -> None:
        # Racing builders may do duplicate work, but readers only see a complete
        # immutable directory. No lock files, stale-lock recovery or user code.
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            with tempfile.TemporaryDirectory(prefix=".pending-", dir=self.root, ignore_cleanup_errors=True) as temp:
                pending = Path(temp)
                for name in objects:
                    shutil.copyfile(build / name, pending / name)
                metadata = {"objects": {name: digest(pending / name) for name in objects},
                            "stdout": stdout, "stderr": stderr}
                (pending / "metadata.json").write_text(json.dumps(metadata), encoding="utf-8")
                try:
                    os.rename(pending, self.root / key)
                except FileExistsError:
                    pass
        except OSError:
            # An unavailable cache must not turn a successful build into failure.
            pass

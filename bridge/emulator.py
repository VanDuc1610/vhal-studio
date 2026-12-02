"""The bridge's only adapter to the runtime-owned emu/api.py."""

import asyncio
from contextlib import suppress
from dataclasses import dataclass
import importlib.util
import os
from pathlib import Path
import socket
import socketserver
import sys
import tempfile
import threading

from .projects import prepare, runtime as project_runtime
from .boards import ROOT, get_board, load_manifest
from .compiler import CompilationError
from .launch import retry_launch, retry_launch_async
from .process_control import ProcessTree, spawn_options, stop_async

EMULATOR_SLOTS = threading.BoundedSemaphore(2)
_IMPORT_LOCK = threading.RLock()


class EngineError(ValueError):
    pass


class EmulatorBackend:
    def __init__(self, root=ROOT, api=None):
        self.root, self.api = Path(root), api

    def _api(self):
        if self.api is None:
            path = self.root / "c-runtime" / "emu" / "api.py"
            if not path.is_file():
                raise EngineError("Chưa có c-runtime/emu/api.py để chạy firmware thật")
            with _IMPORT_LOCK:
                name = "_vhal_emulator_api_" + str(abs(hash(str(path.resolve()))))
                if name not in sys.modules:
                    spec = importlib.util.spec_from_file_location(name, path)
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    sys.modules[name] = module
                self.api = sys.modules[name]
        return self.api

    def engines(self):
        try:
            return self._api().engines()
        except (EngineError, ImportError, OSError):
            return {}

    def validate(self, board, engine="native", *, grading=False):
        profile = get_board(load_manifest(self.root), board)
        if engine not in ("native", "emulator"):
            raise EngineError(f"Engine không hợp lệ: {engine}; chọn native hoặc emulator")
        if engine == "native":
            return None
        info = self.engines().get(board)
        if profile.get('family') == 'avr':
            raise EngineError(str((info or {}).get('reason') or f'Board {board} chưa có chế độ firmware thật'))
        if info is None:
            raise EngineError(f"Board {board} chưa có chế độ firmware thật")
        if not info.get("available"):
            if info.get("reason"):
                raise EngineError(str(info["reason"]))
            tools = "Renode + arm-none-eabi-gcc + CMSIS/HAL F4" if info.get("emulator") == "renode" else "QEMU-Espressif + toolchain/core ESP32"
            raise EngineError(f"Firmware thật cho {board} không sẵn sàng: kiểm tra {tools} (VHAL_TOOLS, c-runtime/emu/tools.py)")
        if grading and "virtual_clock" not in info.get("features", []):
            raise EngineError("Chấm bài trên QEMU chưa hỗ trợ, hãy dùng chế độ mô phỏng nhanh")
        return info

    def build(self, code=None, *, files=None, plan=None, board, pool_port=None):
        info = self.validate(board, "emulator")
        profile = get_board(load_manifest(self.root), board)
        directory = tempfile.TemporaryDirectory(prefix="vhal-emu-", ignore_cleanup_errors=True)
        try:
            work = Path(directory.name)
            if not str(work).isascii():
                raise CompilationError("TEMP của emulator cần đường dẫn ASCII; đặt TEMP/TMP sang thư mục ASCII")
            try:
                if plan is None:
                    plan = prepare(board, code, files, engine="emulator")
            except ValueError as exc:
                raise CompilationError(str(exc)) from exc
            source = work / "project"
            raw = project_runtime().files_from_code(board, code) if files is None else files
            raw = raw if isinstance(raw, dict) else {item["path"]: item["content"] for item in raw}
            project_runtime().write_project({"files": raw, "generated": {}}, source)
            api = self._api()
            try:
                log, command = api.build(board, source, work)
            except api.BuildError as exc:
                raise CompilationError("Biên dịch firmware thật thất bại.", stderr=exc.log) from exc
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            env.update(plan["env"])
            env.pop("VHAL_CLOCK", None)
            env.pop("VHAL_RENODE_POOL", None)
            if pool_port and info.get("emulator") == "renode":
                env["VHAL_RENODE_POOL"] = str(pool_port)
            return EmulatorProgram(list(command), log, env, directory)
        except BaseException:
            directory.cleanup()
            raise


@dataclass
class EmulatorProgram:
    command: list[str]
    stderr: str
    env: dict
    _directory: tempfile.TemporaryDirectory
    stdout: str = ""

    def cleanup(self):
        with suppress(PermissionError):
            self._directory.cleanup()


class LeaseProxy:
    """Forward the pool's documented GET protocol and retain borrowed process handles.

    A pooled Renode's parent is the pool, not the runner. Tracking that lease
    makes forced runner shutdown safe without killing other sessions/warm slots.
    """
    def __init__(self, port, tree):
        self.port, self.tree = int(port), tree
        owner = self
        class Handler(socketserver.StreamRequestHandler):
            def handle(self):
                self.connection.settimeout(5)
                request = self.rfile.readline(1024)
                if not request.startswith(b"GET "):
                    return
                with socket.create_connection(("127.0.0.1", owner.port), timeout=3) as upstream:
                    upstream.sendall(request)
                    response = upstream.makefile("rb").readline(8192)
                parts = response.decode("utf-8", "replace").split()
                if len(parts) >= 3 and parts[0] == "OK":
                    owner.tree.lease(int(parts[2]))
                self.wfile.write(response)
        class Server(socketserver.ThreadingTCPServer):
            allow_reuse_address = True
            # close() must join in-flight checkouts: a late pool reply may
            # transfer ownership after the runner has already been killed.
            daemon_threads = False
        self.server = Server(("127.0.0.1", 0), Handler)
        self.thread = threading.Thread(target=lambda: self.server.serve_forever(poll_interval=0.05), daemon=True)
        self.thread.start()

    def environment(self, env):
        return dict(env, VHAL_RENODE_POOL=str(self.server.server_address[1]))

    def close(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=1)


class RenodePool:
    def __init__(self, backend):
        self.backend = backend
        self.process = None
        self.tree = None
        self.port = None
        self.tasks = []
        self.stderr = ""

    async def start(self):
        if not any(info.get("available") and info.get("emulator") == "renode" for info in self.backend.engines().values()):
            return
        self.tree = ProcessTree()
        try:
            command = self.backend._api().pool_cmd()
            env = dict(os.environ, PYTHONIOENCODING="utf-8")
            try:
                self.process = await retry_launch_async(asyncio.create_subprocess_exec, *command,
                    stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                    env=env, **spawn_options())
            except NotImplementedError:
                # Uvicorn reload can use a Selector loop on Windows. Reuse the
                # runner's pipe adapter so pool startup works on that loop too.
                from .runner import _ThreadProcess
                self.process = await asyncio.to_thread(retry_launch, _ThreadProcess, command, env, spawn_options())
            self.tree.attach(self.process.pid)
            self.tasks.append(asyncio.create_task(self._drain(self.process.stderr, stderr=True)))
            async def advertised():
                pending = b""
                while chunk := await self.process.stdout.read(1):
                    pending += chunk
                    if len(pending) > 8192:
                        raise RuntimeError("Pool Renode thông báo port quá dài")
                    if pending.endswith(b"\n"):
                        parts = pending.decode("utf-8", "replace").split()
                        if len(parts) == 2 and parts[0] == "VHAL_RENODE_POOL":
                            return int(parts[1])
                        pending = b""
                raise RuntimeError("Pool Renode đóng stdout trước khi thông báo port")
            self.port = await asyncio.wait_for(advertised(), 15)
            self.tasks.append(asyncio.create_task(self._drain(self.process.stdout)))
        except (OSError, ValueError, RuntimeError, asyncio.TimeoutError) as exc:
            self.stderr += str(exc)
            await self.close()  # native/server still works; emulator may start cold

    async def _drain(self, stream, stderr=False):
        while chunk := await stream.read(4096):
            if stderr:
                self.stderr = (self.stderr + chunk.decode("utf-8", "replace"))[-8192:]

    async def close(self):
        if self.process is not None:
            process = self.process
            await stop_async(process, self.tree)
            self.process = None
        elif self.tree:
            self.tree.close()
        self.port = None
        if self.tasks:
            await asyncio.gather(*self.tasks, return_exceptions=True)
            self.tasks.clear()
        if 'process' in locals() and hasattr(process, "close_outputs"):
            process.close_outputs()


class PoolThread:
    """CLI owner for the same async pool used by the server lifespan."""
    def __init__(self, backend):
        self.pool = RenodePool(backend)
        self.ready = threading.Event()
        self.thread = None

    def __enter__(self):
        async def serve():
            self.loop = asyncio.get_running_loop()
            self.finished = asyncio.Event()
            try:
                await self.pool.start()
                self.ready.set()
                await self.finished.wait()
            finally:
                await self.pool.close()
                self.ready.set()
        self.thread = threading.Thread(target=lambda: asyncio.run(serve()), daemon=True)
        self.thread.start()
        if not self.ready.wait(20):
            self.__exit__(None, None, None)
            raise EngineError("Pool Renode không trả lời trong 20 s")
        return self.pool

    def __exit__(self, *args):
        if self.thread and self.thread.is_alive():
            self.loop.call_soon_threadsafe(self.finished.set)
            self.thread.join(timeout=20)
            if self.thread.is_alive():
                raise EngineError("Pool Renode chưa kết thúc sau shutdown")

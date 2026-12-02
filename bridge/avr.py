"""Runtime-owned AVR checks, with bridge-owned identity and worker lifetime."""

import asyncio
from copy import deepcopy
from dataclasses import dataclass, field
import threading
import time
from uuid import uuid4

from .projects import runtime


CHECK_TIMEOUT = 30
# Shared by interactive Run and synchronous grade (including CLI callers).
CHECK_SLOTS = threading.BoundedSemaphore(2)


def unavailable(reason):
    return dict(status="unavailable", reason=reason, tool=None, flash=None,
                ram=None, diagnostics=[], ms=0, cached=False)


def check(board, files, *, cancel=None, timeout=CHECK_TIMEOUT):
    cancel = cancel if cancel is not None else threading.Event()
    deadline = time.monotonic() + timeout
    while not CHECK_SLOTS.acquire(timeout=0.05):
        if cancel.is_set():
            return unavailable("cancelled")
        if time.monotonic() >= deadline:
            return unavailable('timeout')
    try:
        if cancel.is_set():
            return unavailable("cancelled")
        try:
            function = getattr(runtime(), "avr_check", None)
            if function is None:
                return unavailable("Runtime chưa hỗ trợ avr_check")
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return unavailable('timeout')
            return function(board, deepcopy(files), timeout=remaining, cancel=cancel)
        except TimeoutError:
            return unavailable('timeout')
        except Exception as exc:
            return unavailable(str(exc))
    finally:
        CHECK_SLOTS.release()


@dataclass
class CheckRun:
    node: str
    board: str
    files: object
    profile: dict
    build_id: str = field(default_factory=lambda: uuid4().hex)
    cancel: threading.Event = field(default_factory=threading.Event)
    result: dict | None = None
    task: asyncio.Task | None = None

    def response(self):
        return dict(build_id=self.build_id, avr_check=deepcopy(self.result),
                    avr_check_state="done" if self.result is not None else "pending")

    def event(self):
        return dict(type="avr_check", node=self.node, board=self.board,
                    build_id=self.build_id, avr_check=deepcopy(self.result))


class Checks:
    def __init__(self, broadcast):
        self.broadcast = broadcast
        self.current = {}
        self.tasks = set()

    def invalidate(self, node, *, forget=True):
        run = self.current.get(node)
        if run is not None:
            run.cancel.set()  # Runtime polls this and terminates its gcc tree.
            if forget or run.result is None:
                self.current.pop(node, None)

    def start(self, node, board, files, profile):
        self.invalidate(node)
        run = CheckRun(node, board, deepcopy(files), deepcopy(profile))
        self.current[node] = run
        run.task = asyncio.create_task(self._execute(run))
        self.tasks.add(run.task)
        run.task.add_done_callback(self.tasks.discard)
        return run

    async def _execute(self, run):
        # Never cancel to_thread: it owns a real compiler and must be drained.
        result = await asyncio.to_thread(check, run.board, run.files, cancel=run.cancel)
        if not run.cancel.is_set() and self.current.get(run.node) is run:
            run.result = result
            await self.broadcast(run.event())

    def snapshots(self):
        return [run.event() for run in self.current.values() if run.result is not None]

    async def close(self):
        for run in self.current.values():
            run.cancel.set()
        # Superseded workers have already received their cancellation event.
        if self.tasks:
            await asyncio.gather(*tuple(self.tasks), return_exceptions=True)


class UartActivity:
    """One coalesced indicator frame per 50 ms per node, across TX and RX."""
    def __init__(self, broadcast):
        self.broadcast = broadcast
        self.last = {}

    async def emit(self, node, direction):
        now = asyncio.get_running_loop().time()
        if now - self.last.get(node, float("-inf")) < 0.05:
            return
        self.last[node] = now
        await self.broadcast(dict(type="uart_activity", node=node, port="UART0", dir=direction))

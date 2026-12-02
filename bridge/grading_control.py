"""Cancellation and progress shared by one grade worker and its test threads."""
from contextlib import contextmanager
from contextvars import ContextVar
import threading


class GradeCancelled(Exception):
    pass


CANCELLED = {"ok": False, "cancelled": True, "error": "Đã hủy chấm bài"}
current_control = ContextVar("grade_control", default=None)


class GradeControl:
    def __init__(self, progress=None):
        self.cancelled = threading.Event()
        self.lock = threading.RLock()
        self.processes = {}
        self.progress = progress

    def check(self):
        if self.cancelled.is_set():
            raise GradeCancelled()

    @contextmanager
    def activate(self):
        token = current_control.set(self)
        try:
            self.check()
            yield
        finally:
            current_control.reset(token)

    @contextmanager
    def spawning(self):
        with self.lock:
            self.check()
            yield

    def register(self, process, tree):
        self.processes[process] = tree  # caller holds spawning lock

    def unregister(self, process):
        with self.lock:
            self.processes.pop(process, None)

    def cancel(self):
        self.cancelled.set()
        with self.lock:
            for process, tree in self.processes.items():
                tree.kill()

    def emit(self, **event):
        with self.lock:
            self.check()
            if self.progress:
                self.progress(event)

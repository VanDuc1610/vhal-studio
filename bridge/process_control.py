"""Own firmware trees, including Renode instances borrowed from another parent."""

import asyncio
from contextlib import suppress
import os
import signal
import subprocess
import threading


def spawn_options():
    # Attach the Windows job before Python's venv launcher (or any other
    # wrapper) can create descendants. Assigning a running wrapper races fork.
    return {"start_new_session": True} if os.name != "nt" else {"creationflags": 0x4}  # CREATE_SUSPENDED


class ProcessTree:
    def __init__(self, *, require_job=False):
        self.pid = None
        self.job = None
        self.leases = []
        self._lock = threading.RLock()
        self.closed = False
        self.require_job = require_job
        if os.name == "nt":
            import ctypes
            from ctypes import wintypes as w
            self.ctypes, self.w = ctypes, w
            self.kernel = ctypes.WinDLL("kernel32", use_last_error=True)
            for name, args, result in (
                ("CreateJobObjectW", [w.LPVOID, w.LPCWSTR], w.HANDLE),
                ("OpenProcess", [w.DWORD, w.BOOL, w.DWORD], w.HANDLE),
                ("AssignProcessToJobObject", [w.HANDLE, w.HANDLE], w.BOOL),
                ("TerminateJobObject", [w.HANDLE, w.UINT], w.BOOL),
                ("TerminateProcess", [w.HANDLE, w.UINT], w.BOOL),
                ("CloseHandle", [w.HANDLE], w.BOOL),
                ("WaitForSingleObject", [w.HANDLE, w.DWORD], w.DWORD),
                ("SetInformationJobObject", [w.HANDLE, ctypes.c_int, w.LPVOID, w.DWORD], w.BOOL),
            ):
                function = getattr(self.kernel, name)
                function.argtypes, function.restype = args, result
            self.job = self.kernel.CreateJobObjectW(None, None)
            if self.job:
                class Limits(ctypes.Structure):
                    _fields_ = [("process_time", ctypes.c_longlong), ("job_time", ctypes.c_longlong),
                                ("flags", w.DWORD), ("min_working_set", ctypes.c_size_t),
                                ("max_working_set", ctypes.c_size_t), ("active", w.DWORD),
                                ("affinity", ctypes.c_size_t), ("priority", w.DWORD), ("scheduling", w.DWORD)]
                class Extended(ctypes.Structure):
                    _fields_ = [("limits", Limits), ("io", ctypes.c_ulonglong * 6),
                                ("memory", ctypes.c_size_t * 4)]
                info = Extended()
                info.limits.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
                if not self.kernel.SetInformationJobObject(self.job, 9, ctypes.byref(info), ctypes.sizeof(info)) and require_job:
                    error = ctypes.WinError(ctypes.get_last_error())
                    self.kernel.CloseHandle(self.job)
                    self.job = None
                    raise error
            elif require_job:
                raise ctypes.WinError(ctypes.get_last_error())

    def attach(self, pid):
        self.pid = pid
        if os.name == "nt" and self.require_job and not self.job:
            raise OSError("Windows Job is required before starting firmware")
        if os.name == "nt" and self.job:
            handle = self.kernel.OpenProcess(0x0100 | 0x0001, False, pid)  # SET_QUOTA | TERMINATE
            if handle:
                try:
                    if not self.kernel.AssignProcessToJobObject(self.job, handle):
                        self.kernel.CloseHandle(self.job)
                        self.job = None
                        if self.require_job:
                            raise OSError("Cannot assign firmware to Windows Job")
                finally:
                    self.kernel.CloseHandle(handle)
            elif self.require_job:
                raise self.ctypes.WinError(self.ctypes.get_last_error())
        if os.name == "nt":
            self._resume(pid)

    def _resume(self, pid):
        """Resume the initial thread using documented Win32 thread APIs."""
        c, w, kernel = self.ctypes, self.w, self.kernel
        class ThreadEntry(c.Structure):
            _fields_ = [("size", w.DWORD), ("usage", w.DWORD), ("id", w.DWORD),
                        ("owner", w.DWORD), ("priority", w.LONG), ("delta", w.LONG), ("flags", w.DWORD)]
        kernel.CreateToolhelp32Snapshot.argtypes = [w.DWORD, w.DWORD]
        kernel.CreateToolhelp32Snapshot.restype = w.HANDLE
        kernel.Thread32First.argtypes = [w.HANDLE, c.POINTER(ThreadEntry)]
        kernel.Thread32Next.argtypes = [w.HANDLE, c.POINTER(ThreadEntry)]
        kernel.OpenThread.argtypes = [w.DWORD, w.BOOL, w.DWORD]
        kernel.OpenThread.restype = w.HANDLE
        kernel.ResumeThread.argtypes = [w.HANDLE]
        snapshot = kernel.CreateToolhelp32Snapshot(4, 0)  # TH32CS_SNAPTHREAD
        if snapshot == c.c_void_p(-1).value:
            raise c.WinError(c.get_last_error())
        found = False
        entry = ThreadEntry()
        entry.size = c.sizeof(entry)
        try:
            more = kernel.Thread32First(snapshot, c.byref(entry))
            while more:
                if entry.owner == pid:
                    thread = kernel.OpenThread(2, False, entry.id)  # THREAD_SUSPEND_RESUME
                    if not thread:
                        raise c.WinError(c.get_last_error())
                    try:
                        if kernel.ResumeThread(thread) == -1:
                            raise c.WinError(c.get_last_error())
                        found = True
                    finally:
                        kernel.CloseHandle(thread)
                more = kernel.Thread32Next(snapshot, c.byref(entry))
        finally:
            kernel.CloseHandle(snapshot)
        if not found:
            raise OSError(f"Cannot resume firmware process {pid}")

    def lease(self, pid):
        # Keep an OS handle rather than a bare PID: PID reuse cannot kill an
        # unrelated process after a successful graceful shutdown.
        with self._lock:
            if os.name == "nt":
                handle = self.kernel.OpenProcess(0x0001 | 0x100000, False, pid)
                if handle:
                    if self.closed:
                        self._terminate_lease(handle)
                        self.kernel.CloseHandle(handle)
                    else:
                        self.leases.append(handle)
            elif hasattr(os, "pidfd_open"):
                with suppress(ProcessLookupError):
                    handle = os.pidfd_open(pid)
                    if self.closed:
                        signal.pidfd_send_signal(handle, signal.SIGKILL)
                        os.close(handle)
                    else:
                        self.leases.append(handle)
            elif self.closed:
                with suppress(ProcessLookupError):
                    os.kill(pid, signal.SIGKILL)
            else:
                self.leases.append(pid)

    def kill(self):
        with self._lock:
            if not self.closed:
                self._kill()

    def _terminate_lease(self, handle):
        self.kernel.TerminateProcess(handle, 1)
        self.kernel.WaitForSingleObject(handle, 5000)

    def _kill(self):
        if self.pid:
            if os.name == "nt":
                # Required fallback, and also catches children if job assignment
                # is disallowed by an enclosing Windows job.
                with suppress(OSError, subprocess.TimeoutExpired):
                    subprocess.run(["taskkill", "/PID", str(self.pid), "/T", "/F"],
                                   capture_output=True, timeout=10, check=False)
                if self.job:
                    self.kernel.TerminateJobObject(self.job, 1)
            else:
                with suppress(ProcessLookupError):
                    os.killpg(self.pid, signal.SIGKILL)
        for handle in self.leases:
            if os.name == "nt":
                self._terminate_lease(handle)
            elif hasattr(signal, "pidfd_send_signal") and hasattr(os, "pidfd_open"):
                with suppress(ProcessLookupError):
                    signal.pidfd_send_signal(handle, signal.SIGKILL)
            else:
                with suppress(ProcessLookupError):
                    os.kill(handle, signal.SIGKILL)

    def close(self):
        with self._lock:
            if self.closed:
                return
            self.closed = True
            self._close()

    def _close(self):
        # Killing an empty job/ended lease is harmless; this also reaps descendants
        # that outlive an already-exited wrapper or a pool warmup race.
        if os.name == "nt":
            if self.job:
                self.kernel.TerminateJobObject(self.job, 1)
                self.kernel.CloseHandle(self.job)
                self.job = None
            for handle in self.leases:
                self._terminate_lease(handle)
                self.kernel.CloseHandle(handle)
        else:
            if self.pid:
                with suppress(ProcessLookupError):
                    os.killpg(self.pid, signal.SIGKILL)
            for handle in self.leases:
                if hasattr(signal, "pidfd_send_signal") and hasattr(os, "pidfd_open"):
                    with suppress(ProcessLookupError):
                        signal.pidfd_send_signal(handle, signal.SIGKILL)
                    os.close(handle)
                else:
                    with suppress(ProcessLookupError):
                        os.kill(handle, signal.SIGKILL)
        self.leases.clear()


def stop_sync(process, tree, grace=5):
    with suppress(OSError, ValueError):
        process.stdin.close()
    try:
        process.wait(timeout=grace)
    except subprocess.TimeoutExpired:
        tree.kill()
        if process.poll() is None:
            process.kill()
        process.wait(timeout=10)
    finally:
        tree.close()


async def stop_async(process, tree, grace=5):
    with suppress(OSError, ValueError):
        process.stdin.close()
    waiter = asyncio.create_task(process.wait())
    try:
        await asyncio.wait_for(asyncio.shield(waiter), grace)
    except asyncio.TimeoutError:
        await asyncio.to_thread(tree.kill)
        if process.returncode is None:
            with suppress(ProcessLookupError):
                process.kill()
        await asyncio.wait_for(waiter, 10)
    finally:
        await asyncio.to_thread(tree.close)

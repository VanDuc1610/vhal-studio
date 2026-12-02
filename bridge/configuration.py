"""Native configuration telemetry and paced, thread-computed node reports."""
import asyncio
from copy import deepcopy
from time import monotonic

from . import projects


class ConfigTracker:
    INTERVAL = .5
    KINDS = {"gpio_cfg": ("gpio", "pin"), "pwm_cfg": ("pwm", "pin"),
             "uart_cfg": ("uart", "port"), "i2c_cfg": ("i2c", "port"),
             "clock": ("clock", None)}

    def __init__(self, broadcast, now=monotonic):
        self.broadcast, self.now = broadcast, now
        self.files = None
        self.values, self.latest, self.tasks = {}, {}, {}
        self.active, self.revisions, self.sent = {}, {}, {}

    def measured(self):
        return deepcopy(self.values)

    def configure(self, files):
        if files == self.files:
            return
        self.files = deepcopy(files)
        for node in self.values:
            self._dirty(node)

    def begin(self, node, *, emulator=False):
        self.forget(node)
        self.active[node] = not emulator

    def forget(self, node):
        task = self.tasks.pop(node, None)
        if task:
            task.cancel()
        self.active.pop(node, None)
        self.values.pop(node, None)
        self.latest.pop(node, None)
        self.revisions.pop(node, None)
        # Keep the pacing deadline across Run so restarts cannot exceed 2/s.

    def stop(self, node):
        self.active[node] = False

    def receive(self, node, event):
        kind = event.get("type")
        if not self.active.get(node) or kind not in self.KINDS:
            return
        group, key = self.KINDS[kind]
        index = event.get(key) if key else None
        if key and (not isinstance(index, str) or not index):
            return
        value = deepcopy({k: v for k, v in event.items() if k not in ("type", "ts", "node")})
        if not value:
            return
        measured = self.values.setdefault(node, dict(gpio={}, clock={}, pwm={}, uart={}, i2c={}))
        old = measured[group].get(index) if key else measured[group]
        if old == value:
            return
        if key:
            measured[group][index] = value
        else:
            measured[group] = value
        self._dirty(node)

    def _dirty(self, node):
        self.revisions[node] = self.revisions.get(node, 0) + 1
        if node not in self.tasks or self.tasks[node].done():
            self.tasks[node] = asyncio.create_task(self._publish(node))

    async def _publish(self, node):
        try:
            while node in self.values:
                await asyncio.sleep(max(0, self.sent.get(node, -float('inf')) + self.INTERVAL - self.now()))
                revision = self.revisions[node]
                files, measured = deepcopy(self.files), self.measured()
                if files is None or not hasattr(projects.runtime(), "config_report"):
                    return
                try:
                    report = await asyncio.to_thread(projects.config_report, files, measured, node)
                except ValueError:
                    return  # Invalid projects are reported by the HTTP API.
                if revision != self.revisions.get(node):
                    continue  # A newer measurement arrived during calculation.
                event = dict(type="config_status", node=node, report=report)
                if event != self.latest.get(node):
                    self.latest[node] = deepcopy(event)
                    self.sent[node] = self.now()
                    await self.broadcast(event)
                if revision == self.revisions.get(node):
                    return
        finally:
            if self.tasks.get(node) is asyncio.current_task():
                self.tasks.pop(node, None)

    def snapshots(self):
        return [deepcopy(event) for node, event in self.latest.items() if node in self.values]

    async def close(self):
        tasks = list(self.tasks.values())
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)

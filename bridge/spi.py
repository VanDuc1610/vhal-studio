"""SPI schemas and per-run display/log state, independent of inter-board buses."""
import asyncio
from collections import deque
from copy import deepcopy
import re


def spi_part(wiring, kind):
    return ((wiring or {}).get("spi") or {}).get(kind)


def spi_identity(wiring, kind):
    spi = (wiring or {}).get("spi") or {}
    part = spi.get(kind)
    if not part:
        return None
    return (*[spi.get(k) for k in ("bus", "sck", "miso", "mosi")], part.get("cs"),
            *([part.get("count")] if kind == "max7219" else []))


def matrix_count(wiring):
    count = (spi_part(wiring, "max7219") or {}).get("count")
    return count if type(count) is int and 1 <= count <= 4 else 0


def validate_max7219(event, count):
    mods, ts = event.get("mods"), event.get("ts")
    if (type(count) is not int or not 1 <= count <= 4 or not isinstance(mods, list)
            or len(mods) != count or type(ts) is not int or ts < 0):
        return None
    result = []
    for mod in mods:
        if (not isinstance(mod, dict) or not isinstance(mod.get("rows"), str)
                or re.fullmatch(r"[0-9a-f]{16}", mod["rows"]) is None
                or type(mod.get("intensity")) is not int or not 0 <= mod["intensity"] <= 15):
            return None
        result.append({"rows": mod["rows"], "intensity": mod["intensity"]})
    return {"type": "max7219", "mods": result, "ts": ts}


def _uint(value):
    return type(value) is int and value >= 0


def _name(value):
    return isinstance(value, str) and re.fullmatch(r"[A-Za-z0-9_:.+-]{1,32}", value) is not None


def _hex(value):
    return (isinstance(value, str) and len(value) <= 128 and len(value) % 2 == 0
            and re.fullmatch(r"[0-9a-fA-F]*", value) is not None)


def validate_spi_item(item, node):
    if not isinstance(item, dict):
        return None
    dev, cs = item.get("dev"), item.get("cs")
    if (not _uint(item.get("t")) or "dev" not in item or "cs" not in item
            or (dev is not None and dev not in ("max7219", "mcp3008"))
            or (cs is not None and not _name(cs)) or ((dev is None) != (cs is None))
            or not _hex(item.get("tx")) or not _hex(item.get("rx"))
            or len(item["tx"]) != len(item["rx"])
            or type(item.get("mode")) is not int or not 0 <= item["mode"] <= 3
            or not _uint(item.get("hz")) or item["hz"] == 0):
        return None
    if "len" in item and (not _uint(item["len"]) or item["len"] < len(item["tx"]) // 2):
        return None
    if "lsb" in item and type(item["lsb"]) is not bool:
        return None
    if "selected" in item:
        selected = item["selected"]
        if (not isinstance(selected, list) or not 1 <= len(selected) <= 2
                or any(not isinstance(s, dict) or s.get("dev") not in ("max7219", "mcp3008")
                       or not _name(s.get("cs")) for s in selected)):
            return None
    result = {"t": item["t"], "from": node, "to": dev, "hex": item["tx"],
              **{k: item[k] for k in ("rx", "cs", "mode", "hz")}}
    result.update({k: deepcopy(item[k]) for k in ("len", "lsb", "selected") if k in item})
    return result


class SPIState:
    """Mixed into Runner; all timers are revoked at lifecycle boundaries."""
    def _init_spi(self, node):
        self.node = node
        # This sparse cache is also the next-ready replay; no separate pending
        # copy can resurrect channels after a wiring identity is revoked.
        self.mcp3008 = {}
        self.max7219 = None
        self._matrix_pending = self._matrix_timer = self._matrix_task = None
        self._matrix_generation = 0
        self._matrix_sent = None
        self._matrix_last = self._matrix_warning = self._spi_warning = float("-inf")
        self._spi_times = {}

    def _cancel_matrix(self):
        self._matrix_generation += 1
        if self._matrix_timer is not None:
            self._matrix_timer.cancel()
        if self._matrix_task is not None:
            self._matrix_task.cancel()
            self._matrix_task = None
        self._matrix_timer = self._matrix_pending = None

    def _schedule_matrix(self, delay):
        generation = self._matrix_generation
        def fire():
            if generation != self._matrix_generation:
                return
            task = asyncio.create_task(self._flush_matrix(generation))
            self._matrix_task = task
            def finished(done):
                if self._matrix_task is done:
                    self._matrix_task = None
            task.add_done_callback(finished)
        self._matrix_timer = asyncio.get_running_loop().call_later(
            delay, fire)

    async def _flush_matrix(self, generation):
        if generation != self._matrix_generation or self._matrix_pending is None:
            return
        self._matrix_timer = None
        remaining = 1 / 30 - (self._monotonic() - self._matrix_last)
        if remaining > 0:
            self._schedule_matrix(remaining)
            return
        event, self._matrix_pending = self._matrix_pending, None
        if event["mods"] != self._matrix_sent:
            self._matrix_sent = deepcopy(event["mods"])
            self._matrix_last = self._monotonic()
            await self.broadcast(event)

    async def _receive_max7219(self, event):
        event = validate_max7219(event, matrix_count(self._input_wiring))
        if event is None:
            now = self._monotonic()
            if now - self._matrix_warning >= 1:
                self._matrix_warning = now
                await self.broadcast({"type": "warning", "code": "max7219_format",
                                      "message": "Khung MAX7219 sai định dạng hoặc số module."})
            return
        self.max7219 = deepcopy(event)
        self._matrix_pending = event
        if self._matrix_timer is None:
            remaining = 1 / 30 - (self._monotonic() - self._matrix_last)
            if remaining <= 0:
                await self._flush_matrix(self._matrix_generation)
            else:
                self._schedule_matrix(remaining)

    async def _begin_spi(self):
        self._cancel_matrix()
        self._spi_times.clear()
        self._matrix_sent = self.max7219 = None
        self._matrix_last = self._matrix_warning = self._spi_warning = float("-inf")
        count = matrix_count(self._input_wiring)
        if count:
            await self._receive_max7219({"mods": [{"rows": "0000000000000000", "intensity": 0}
                                                  for _ in range(count)], "ts": 0})

    async def _receive_spi_log(self, event):
        port, items, dropped = event.get("bus"), event.get("items"), event.get("dropped", 0)
        now = self._monotonic()
        invalid = False
        if not _name(port) or not isinstance(items, list) or not _uint(dropped):
            invalid = True
            output = []
            dropped = 0
        else:
            times = self._spi_times.setdefault(port, deque())
            while times and times[0] <= now - 1:
                times.popleft()
            output = []
            for item in items:
                value = validate_spi_item(item, self.node)
                if value is None:
                    invalid = True
                    dropped += 1
                elif len(times) >= 200:
                    dropped += 1
                else:
                    times.append(now)
                    output.append(value)
            if output or dropped:
                await self.broadcast({"type": "bus_log", "bus": f"spi-{self.node}-{port}",
                                      "items": output, "dropped": dropped})
        if invalid and now - self._spi_warning >= 1:
            self._spi_warning = now
            await self.broadcast({"type": "warning", "code": "spi_log_format",
                                  "message": "Đã bỏ mục SPI log sai định dạng."})

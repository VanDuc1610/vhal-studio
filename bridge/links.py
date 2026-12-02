"""Native inter-board wires. Runtime owns validation of the physical topology."""
import asyncio
from copy import deepcopy
from .buses import BusRouter


EMULATOR_LINK_ERROR = "Dây nối giữa các board hiện chỉ chạy ở Mô phỏng nhanh"


def signal_pins(system, node):
    return sorted({end["pin"] for wire in (system or {}).get("links", [])
                   if wire.get("kind") in ("signal", "can") for end in (wire["a"], wire["b"])
                   if end["node"] == node})


class LinkRouter:
    INTERVAL = 0.2

    def __init__(self, send, broadcast):
        self.send, self.broadcast = send, broadcast
        self.wires = []
        self.warnings = []
        self.uarts, self.pins = {}, {}
        self.ready = set()
        self.counts = {}
        self.pending = {}  # (wire id, destination node, pin) -> last external level
        self.delivered = {}  # (destination node, pin) -> level in this process
        self._lock = asyncio.Lock()
        self._task = None
        self._dirty = self._closed = False
        self._last_time = float("-inf")
        self._last_snapshot = None
        self.buses = BusRouter(send, broadcast, self._notify)

    @staticmethod
    def identity(wire):
        return (wire["id"], wire["kind"], wire["a"]["node"], wire["a"]["pin"],
                wire["b"]["node"], wire["b"]["pin"])

    def linked(self, node, pin):
        return any(w["kind"] == "signal" and any(e["node"] == node and e["pin"] == pin
                   for e in (w["a"], w["b"])) for w in self.wires)

    def startup_inputs(self, node):
        """Called synchronously on the runner loop, before its initial sync."""
        replay = []
        for (_, destination, pin), value in self.pending.items():
            if destination == node:
                replay.append({"type": "pin", "pin": pin, "val": value})
                self.delivered[node, pin] = value
        return replay

    async def configure(self, system):
        await self.buses.configure(system)
        async with self._lock:
            before = {self.identity(w) for w in self.wires}
            self.wires = deepcopy([w for w in (system or {}).get("links", [])
                                   if w.get("kind") in ("signal", "gnd", "power", "can")])
            after = {self.identity(w) for w in self.wires}
            unchanged = {i[0] for i in before & after}
            self.counts = {w["id"]: self.counts.get(w["id"], [0, 0]) if w["id"] in unchanged else [0, 0]
                           for w in self.wires}
            self.pending = {key: val for key, val in self.pending.items() if key[0] in unchanged}
            changed = before ^ after
            affected = {(i[2], i[3]) for i in changed if i[1] == "signal"} | {(i[4], i[5]) for i in changed if i[1] == "signal"}
            self.delivered = {k: v for k, v in self.delivered.items() if k not in affected}
            self.warnings = deepcopy((system or {}).get("warnings", []))
            for node in tuple(self.uarts):
                self.uarts[node] = {p: c for p, c in self.uarts[node].items()
                                    if self.linked(node, c["tx"]) or self.linked(node, c["rx"])}
            self.pins = {key: val for key, val in self.pins.items() if self.linked(*key)}
            await self._refresh()
            if before or after:
                self._notify()

    async def begin(self, node, *, forget=False):
        """New firmware cannot inherit a stale UART configuration; GPIO inputs can replay."""
        async with self._lock:
            self.ready.discard(node)
            self.uarts.pop(node, None)
            self.pins = {k: v for k, v in self.pins.items() if k[0] != node}
            self.delivered = {k: v for k, v in self.delivered.items() if k[0] != node}
            if forget:
                incident = {w["id"] for w in self.wires if any(e["node"] == node for e in (w["a"], w["b"]))}
                self.pending = {k: v for k, v in self.pending.items() if k[0] not in incident}
                for key in incident:
                    self.counts[key] = [0, 0]
            await self._refresh()

    def _uart(self, endpoint, role):
        mode = self.pins.get((endpoint["node"], endpoint["pin"]), {}).get("dir")
        if mode is not None and mode != "af":
            return None
        return next((c for c in reversed(list(self.uarts.get(endpoint["node"], {}).values()))
                     if c[role] == endpoint["pin"]), None)

    def _routes(self, wire, *, include_unconfigured=False):
        routes = []
        for a, b in ((wire["a"], wire["b"]), (wire["b"], wire["a"])):
            tx, rx = self._uart(a, "tx"), self._uart(b, "rx")
            if tx and (rx is not None or include_unconfigured):
                routes.append((a, b, tx, rx))
        return sorted(routes, key=lambda r: r[3] is None)

    @staticmethod
    def compatible(tx, rx):
        return (tx["baud"], tx["frame"]) == (rx["baud"], rx["frame"])

    def _ground_warning(self, wire):
        a, b = wire["a"]["node"], wire["b"]["node"]
        for warning in self.warnings:
            message = warning if isinstance(warning, str) else warning.get("message", "")
            if any(message.startswith(f"Thiếu dây GND chung giữa {x} và {y}:") for x, y in ((a, b), (b, a))):
                return message
        return ""

    def _describe(self, wire):
        a, b = wire["a"], wire["b"]
        count = self.counts[wire["id"]]
        result = dict(id=wire["id"], kind=wire["kind"], state="ok", message="",
                      **{"from": dict(a, port=None), "to": dict(b, port=None)}, baud=[], bytes=count[0], dropped=count[1])
        if wire["kind"] != "signal":
            return result
        routes = self._routes(wire)
        result["kind"] = "uart" if routes else "gpio"
        if routes:
            a, b, tx, rx = routes[0]
            result.update({"from": dict(a, port=tx["port"]), "to": dict(b, port=rx["port"] if rx else None),
                           "baud": [tx["baud"], rx["baud"] if rx else None]})
            if rx is None:
                result["state"] = "idle"
            elif not self.compatible(tx, rx):
                result.update(state="baud_mismatch", message=(
                    f"{a['node']} {tx['port']} {tx['baud']} {tx['frame']} ≠ "
                    f"{b['node']} {rx['port']} {rx['baud']} {rx['frame']}: mạch thật sẽ nhận sai ký tự"))
                return result
        else:
            pa, pb = self.pins.get((a["node"], a["pin"])), self.pins.get((b["node"], b["pin"]))
            if pa and pb and pa["dir"] == pb["dir"] == "out":
                result.update(state="conflict", message="hai ngõ ra nối nhau: chập khi mức khác nhau")
                return result
            result["state"] = "ok" if self._drivers(wire) else "idle"
            drivers = self._drivers(wire)
            if drivers:
                a, b, _ = drivers[0]
                result.update({"from": dict(a, port=None), "to": dict(b, port=None)})
        if not all(e["node"] in self.ready for e in (a, b)):
            result.update(state="stopped", message="Board chưa chạy")
        elif warning := self._ground_warning(wire):
            result.update(state="no_gnd", message=warning)
        return result

    def snapshot(self):
        bus = self.buses.describe()
        return {"type": "link_status", "links": [dict(self._describe(w), **bus.get(w["id"], {})) for w in self.wires]}

    def _drivers(self, wire):
        a, b = wire["a"], wire["b"]
        pa, pb = self.pins.get((a["node"], a["pin"])), self.pins.get((b["node"], b["pin"]))
        if pa and pb and pa["dir"] == pb["dir"] == "out":
            return []
        drivers = []
        for src, dst, pin, peer in ((a, b, pa, pb), (b, a, pb, pa)):
            if (pin and pin["dir"] in ("out", "od") and src["node"] in self.ready
                    and ((peer and peer["dir"] in ("in", "od")) or (peer is None and dst["node"] not in self.ready))):
                drivers.append((src, dst, pin["val"]))
        if pa and pb and pa["dir"] == pb["dir"] == "od" and len(drivers) == 2:
            level = min(pa["val"], pb["val"])
            drivers = [(src, dst, level) for src, dst, _ in drivers]
        return drivers

    async def _refresh(self):
        for wire in self.wires:
            if wire["kind"] != "signal":
                continue
            if self._routes(wire):
                self.pending = {k: v for k, v in self.pending.items() if k[0] != wire["id"]}
                continue
            drivers = self._drivers(wire)
            if not drivers:
                # A conflict or AF reconfiguration must revoke old GPIO replay.
                a, b = wire["a"], wire["b"]
                modes = [self.pins.get((e["node"], e["pin"]), {}).get("dir") for e in (a, b)]
                if modes == ["out", "out"] or "af" in modes or modes == ["in", "in"]:
                    self.pending = {k: v for k, v in self.pending.items() if k[0] != wire["id"]}
                continue
            for src, dst, value in drivers:
                self.pending[wire["id"], dst["node"], dst["pin"]] = value
        for (wire_id, node, pin), value in tuple(self.pending.items()):
            mode = self.pins.get((node, pin), {}).get("dir")
            if node in self.ready and mode in (None, "in", "od") and self.delivered.get((node, pin)) != value:
                if await self.send(node, {"type": "pin", "pin": pin, "val": value}):
                    self.delivered[node, pin] = value
        if self.wires:
            self._notify()

    async def handle(self, node, event):
        await self.buses.handle(node, event)
        kind = event.get("type")
        if kind not in ("status", "ready", "uart_cfg", "pin", "link_tx"):
            return
        async with self._lock:
            if kind == "status":
                if event.get("state") != "running":
                    self.ready.discard(node)
                    self.delivered = {k: v for k, v in self.delivered.items() if k[0] != node}
                await self._refresh()
            elif kind == "ready":
                self.ready.add(node)
                await self._refresh()
            elif kind == "uart_cfg":
                if (not all(isinstance(event.get(k), str) and 0 < len(event[k]) <= 32 for k in ("port", "tx", "rx", "frame"))
                        or type(event.get("baud")) is not int or not 0 < event["baud"] <= 2147483647):
                    return
                configs = self.uarts.setdefault(node, {})
                configs.pop(event["port"], None)
                for port, cfg in tuple(configs.items()):
                    if {cfg["tx"], cfg["rx"]} & {event["tx"], event["rx"]}:
                        del configs[port]
                if self.linked(node, event["tx"]) or self.linked(node, event["rx"]):
                    configs[event["port"]] = {k: event[k] for k in ("port", "tx", "rx", "baud", "frame")}
                    # UART initialization supersedes earlier GPIO reports. A
                    # later pin report can still release either pin to GPIO.
                    for pin in (event["tx"], event["rx"]):
                        if self.linked(node, pin):
                            previous = self.pins.get((node, pin), {})
                            self.pins[node, pin] = {"dir": "af", "val": previous.get("val", 0)}
                await self._refresh()
            elif kind == "pin":
                pin, mode, value = event.get("pin"), event.get("dir"), event.get("val")
                if (not isinstance(pin, str) or not self.linked(node, pin) or mode not in ("out", "in", "od", "af")
                        or type(value) is not int or value not in (0, 1)):
                    return
                if self.pins.get((node, pin), {}).get("dir") != mode:
                    self.delivered.pop((node, pin), None)
                self.pins[node, pin] = {"dir": mode, "val": value}
                await self._refresh()
            else:
                data = event.get("hex")
                if not isinstance(event.get("port"), str) or not isinstance(data, str) or len(data) % 2:
                    return
                # Runtime emits <=256-byte frames. Tolerate larger JSON frames,
                # splitting at the firmware RX transport boundary without reordering.
                if any(c not in "0123456789abcdefABCDEF" for c in data):
                    return
                payload = bytes.fromhex(data)
                for wire in self.wires:
                    if wire["kind"] != "signal":
                        continue
                    for src, dst, tx, rx in self._routes(wire, include_unconfigured=True):
                        if src["node"] != node or tx["port"] != event["port"]:
                            continue
                        for offset in range(0, len(payload), 256):
                            chunk = payload[offset:offset + 256]
                            delivered = (rx is not None and self.compatible(tx, rx) and node in self.ready and dst["node"] in self.ready and
                                         await self.send(dst["node"], {"type": "link_rx", "port": rx["port"], "hex": chunk.hex()}))
                            self.counts[wire["id"]][0 if delivered else 1] += len(chunk)
                if self.wires:
                    self._notify()

    def _notify(self):
        if self._closed:
            return
        self._dirty = True
        if self._task is None:
            self._task = asyncio.create_task(self._flush())

    async def _flush(self):
        try:
            while self._dirty:
                await asyncio.sleep(max(0, self._last_time + self.INTERVAL - asyncio.get_running_loop().time()))
                async with self._lock:
                    self._dirty = False
                    snapshot = self.snapshot()
                if snapshot != self._last_snapshot:
                    self._last_time = asyncio.get_running_loop().time()
                    self._last_snapshot = deepcopy(snapshot)
                    await self.broadcast(snapshot)
        finally:
            self._task = None
            if self._dirty and not self._closed:
                self._task = asyncio.create_task(self._flush())

    async def close(self):
        await self.buses.close()
        self._closed = True
        if self._task:
            self._task.cancel()
            await asyncio.gather(self._task, return_exceptions=True)
            self._task = None



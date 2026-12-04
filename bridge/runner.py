"""One firmware process, validated input replay, and UTF-8 output events."""

import asyncio
from collections.abc import Awaitable, Callable, Sequence
from contextlib import suppress
from copy import deepcopy
from datetime import timedelta
import json
import os
import re
import subprocess
import time
from .launch import retry_launch, retry_launch_async
from .emulator import EMULATOR_SLOTS, LeaseProxy
from .process_control import ProcessTree, spawn_options, stop_async
from .sensors import parse_rtc_time
from .projects import slot_limit
from .spi import SPIState, spi_identity, spi_part

EventSink = Callable[[dict], Awaitable[None]]
LINE_LIMIT = 1024 * 1024
KEYPAD_KEYS = "0123456789ABCD*#"
OUTPUT_SLOTS = {"motor": "motors", "stepper": "steppers", "sr595": "sr595"}
I2C_SENSOR_FIELDS = {"bme280": {"temp": (-40000, 85000), "hum": (0, 100000),
                               "press": (30000, 110000)},
                     "bh1750": {"lux": (0, 100000)},
                     "ads1115": {f"a{i}": (-300, 6000) for i in range(4)},
                     "ina219": {"bus_mv": (0, 26000), "current_ma": (-3200, 3200)}}
INPUT_CACHE = {"btn": ("buttons", "id"), "adc": ("adcs", "ch"),
               "weight": ("weights", "ch"), "temp": ("temp_mc", None),
               "dht": ("dht", None), "distance": ("distance", None), "rtc": ("_rtc", None)}


def parse_object(text: str) -> dict | None:
    def reject_constant(value):
        raise ValueError(f"Invalid JSON constant: {value}")
    try:
        value = json.loads(text, parse_constant=reject_constant)
        return value if isinstance(value, dict) else None
    except (ValueError, RecursionError):
        return None


def part_count(wiring, key, field, maximum):
    part = (wiring or {}).get(key)
    count = part.get(field) if isinstance(part, dict) else None
    return count if type(count) is int and 1 <= count <= maximum else 0


def validate_ws2812(event, count):
    pixels, ts = event.get("pixels"), event.get("ts")
    if (not 1 <= count <= 64 or not isinstance(pixels, str)
            or len(pixels) != count * 7 - 1
            or re.fullmatch(r"[0-9a-f]{6}( [0-9a-f]{6})*", pixels) is None
            or type(ts) is not int or ts < 0):
        return None
    return {"type": "ws2812", "pixels": pixels, "ts": ts}


def validate_input(event: dict, wiring=None) -> dict | None:
    def integer(key, low, high):
        return type(event.get(key)) is int and low <= event[key] <= high
    kind = event.get("type")
    if kind == "mcp3008":
        fields = [f"ch{i}" for i in range(8) if f"ch{i}" in event]
        if (fields and all(integer(key, 0, 5500) for key in fields)
                and (wiring is None or spi_part(wiring, kind))):
            return {"type": kind, **{key: event[key] for key in fields}}
        return None
    if kind == "ds18b20":
        count = 4 if wiring is None else part_count(wiring, "onewire", "sensors", 4)
        if integer("id", 0, count - 1) and integer("temp", -55000, 125000):
            return {"type": kind, "id": event["id"], "temp": event["temp"]}
        return None
    if isinstance(kind, str) and kind in I2C_SENSOR_FIELDS:
        limits = I2C_SENSOR_FIELDS[kind]
        fields = [key for key in limits if key in event]
        if fields and all(integer(key, *limits[key]) for key in fields):
            return {"type": kind, **{key: event[key] for key in fields}}
        return None
    if kind == "joystick" and integer("id", 0, slot_limit("joysticks") - 1):
        fields = [key for key in ("x", "y", "sw") if key in event]
        if fields and all(integer(key, 0, 1 if key == "sw" else 4095) for key in fields):
            return {"type": kind, "id": event["id"], **{key: event[key] for key in fields}}
    if kind == "encoder" and integer("id", 0, slot_limit("encoders") - 1):
        if ("steps" in event) == ("sw" in event):
            return None
        if integer("steps", -100, 100) and event["steps"] != 0:
            return {"type": kind, "id": event["id"], "steps": event["steps"]}
        if integer("sw", 0, 1):
            return {"type": kind, "id": event["id"], "sw": event["sw"]}
    if kind == "keypad" and slot_limit("keypad") > 0:
        key = event.get("key")
        if isinstance(key, str) and len(key) == 1 and key in KEYPAD_KEYS and integer("state", 0, 1):
            return {"type": kind, "key": key, "state": event["state"]}
    if kind == "btn" and integer("id", 0, slot_limit("buttons") - 1) and integer("state", 0, 1):
        return {"type": kind, "id": event["id"], "state": event["state"]}
    if kind == "adc" and integer("ch", 0, slot_limit("adc") - 1) and integer("val", 0, 4095):
        return {"type": kind, "ch": event["ch"], "val": event["val"]}
    if kind == "temp" and integer("val", -55000, 125000):
        return {"type": kind, "val": event["val"]}
    if kind == "dht" and integer("temp", -40000, 80000) and integer("hum", 0, 100000):
        return {"type": kind, "temp": event["temp"], "hum": event["hum"]}
    if kind == "distance" and integer("mm", 0, 4000) and (event["mm"] == 0 or event["mm"] >= 20):
        return {"type": kind, "mm": event["mm"]}
    if kind == "weight" and integer("ch", 0, slot_limit("hx711") - 1) and integer("mg", -5000000, 50000000):
        return {"type": kind, "ch": event["ch"], "mg": event["mg"]}
    if kind == "rtc" and parse_rtc_time(event.get("time")) is not None:
        return {"type": kind, "time": event["time"]}
    if kind == "uart_rx" and isinstance(event.get("text"), str) and len(event["text"]) <= 2048:
        try:
            event["text"].encode("utf-8")
        except UnicodeEncodeError:
            return None
        return {"type": kind, "text": event["text"]}
    return None


class _ThreadReader:
    def __init__(self, pipe):
        self.pipe = pipe

    async def read(self, size):
        return await asyncio.to_thread(self.pipe.read, size)


class _ThreadWriter:
    def __init__(self, pipe):
        self.pipe = pipe
        self.pending = bytearray()

    def write(self, payload):
        self.pending.extend(payload)

    async def drain(self):
        payload = bytes(self.pending)
        self.pending.clear()
        await asyncio.to_thread(self.pipe.write, payload)

    def close(self):
        self.pipe.close()

    async def wait_closed(self):
        pass


class _ThreadProcess:
    """Fallback for Windows hosts running an asyncio Selector event loop."""
    def __init__(self, command, env, options=None):
        self.child = subprocess.Popen(
            command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
            stderr=subprocess.PIPE, bufsize=0, env=env, **(options or {}),
        )
        self.stdin = _ThreadWriter(self.child.stdin)
        self.stdout = _ThreadReader(self.child.stdout)
        self.stderr = _ThreadReader(self.child.stderr)

    @property
    def returncode(self):
        return self.child.poll()

    @property
    def pid(self):
        return self.child.pid

    async def wait(self):
        return await asyncio.to_thread(self.child.wait)

    def terminate(self):
        self.child.terminate()

    def kill(self):
        self.child.kill()

    def close_outputs(self):
        self.child.stdout.close()
        self.child.stderr.close()


class Runner(SPIState):
    def __init__(self, broadcast: EventSink, *, ready_timeout: float = 3, monotonic=None, node="main"):   # Run native: 3 s; chấm bài 10 s; emulator 60 s
        self.broadcast = broadcast
        self._init_spi(node)
        self.process = None
        self._monitor: asyncio.Task | None = None
        self._lock = asyncio.Lock()
        self._input_lock = asyncio.Lock()
        self._stopping = False
        self._ready = asyncio.Event()
        self._ready_timeout = ready_timeout
        self._timed_out = False
        self.buttons = [0] * slot_limit("buttons")
        self.adcs = [0] * slot_limit("adc")
        self.joysticks = {}  # Sparse slot -> explicitly set axes; never cache SW.
        self._pending_joystick_axes = set()
        self.i2c_sensors = {kind: {} for kind in I2C_SENSOR_FIELDS}
        self._pending_i2c_fields = set()
        self.lcd = None
        self.outputs = {}
        self.ds18b20 = []
        self.ws2812 = None
        self._ws_pending = self._ws_timer = None
        self._ws_generation = 0
        self._ws_sent = None
        self._ws_last = float("-inf")
        self._ws_warning = float("-inf")
        self.held_keys = set()
        self.temp_mc: int | None = None  # None preserves the firmware default 25 °C.
        self.dht = self.distance = None
        self.weights: dict[int, int] = {}
        self._input_board = None
        self._input_wiring = None
        self._pending_inputs = set()  # Values explicitly set for the next firmware.
        self.link_inputs = None  # Trusted GPIO replay, supplied by the bridge router.
        self._rtc = None  # (user-set datetime, monotonic receipt time), never firmware output.
        self._monotonic = monotonic if monotonic is not None else time.monotonic
        self.state = "stopped"
        self.message = "Firmware stopped."
        self.stderr = ""
        self._tree = self._proxy = None
        self._emulator = self._slot = False

    def status(self) -> dict:
        return {"type": "status", "state": self.state, "message": self.message}

    def output_events(self):
        images = [deepcopy(event) for event in (self.max7219, self.ws2812) if event is not None]
        return images + [deepcopy(self.outputs[key]) for key in sorted(self.outputs)]

    def _cancel_ws2812(self):
        self._ws_generation += 1
        if self._ws_timer is not None:
            self._ws_timer.cancel()
        self._ws_timer = self._ws_pending = None

    async def _flush_ws2812(self, generation):
        if generation != self._ws_generation or self._ws_pending is None:
            return
        self._ws_timer = None
        remaining = 1 / 30 - (self._monotonic() - self._ws_last)
        if remaining > 0:
            self._schedule_ws2812(remaining)
            return
        event, self._ws_pending = self._ws_pending, None
        if event["pixels"] != self._ws_sent:
            self._ws_sent = event["pixels"]
            self._ws_last = self._monotonic()
            await self.broadcast(event)

    def _schedule_ws2812(self, delay):
        generation = self._ws_generation
        self._ws_timer = asyncio.get_running_loop().call_later(
            delay, lambda: asyncio.create_task(self._flush_ws2812(generation)))

    async def _receive_ws2812(self, event):
        count = part_count(self._input_wiring, "ws2812", "count", 64)
        event = validate_ws2812(event, count)
        if event is None:
            now = self._monotonic()
            if now - self._ws_warning >= 1:
                self._ws_warning = now
                await self.broadcast({"type": "warning", "code": "ws2812_format",
                                      "message": "Khung WS2812 sai định dạng hoặc số LED."})
            return
        if self.ws2812 is not None and event["pixels"] == self.ws2812["pixels"]:
            # Keep the newest simulation timestamp for reconnect snapshots,
            # while deduplicating browser traffic by pixel content only.
            self.ws2812 = deepcopy(event)
            if self._ws_pending is not None:
                self._ws_pending = event
            return
        self.ws2812 = deepcopy(event)
        self._ws_pending = event
        if self._ws_timer is None:
            remaining = 1 / 30 - (self._monotonic() - self._ws_last)
            if remaining <= 0:
                await self._flush_ws2812(self._ws_generation)
            else:
                self._schedule_ws2812(remaining)

    def _rtc_time(self):
        if self._rtc is None:
            return None
        base, received = self._rtc
        elapsed = int(max(0, self._monotonic() - received))
        return (base + timedelta(seconds=elapsed)).isoformat(timespec="seconds")

    def input_state(self) -> dict:
        """Copy of shared inputs; reading never changes cache or sends stdin."""
        return {"buttons": list(self.buttons), "adcs": list(self.adcs),
                "joysticks": {str(i): {"x": axes.get("x", 2048), "y": axes.get("y", 2048)}
                              for i, axes in sorted(self.joysticks.items())},
                "temp_mc": self.temp_mc, "dht": deepcopy(self.dht),
                "distance": deepcopy(self.distance),
                "ds18b20": list(self.ds18b20),
                "mcp3008": dict(self.mcp3008),
                **deepcopy(self.i2c_sensors),
                "weight": {str(ch): self.weights.get(ch, 0) for ch in range(slot_limit("hx711"))},
                "rtc": self._rtc_time()}

    async def configure_inputs(self, board, wiring):
        """Invalidate input identities from resolved plans, never interpret scene."""
        async with self._input_lock:
            def cached():
                return (list(self.buttons), list(self.adcs), dict(self.weights),
                        self.temp_mc, self.dht, self.distance, self._rtc, deepcopy(self.joysticks),
                        deepcopy(self.i2c_sensors), list(self.ds18b20))
            previous = cached()
            protected_i2c = {(kind, field): self.i2c_sensors[kind][field]
                             for kind, field in self._pending_i2c_fields}
            protected_axes = {(i, axis): self.joysticks[i][axis]
                              for i, axis in self._pending_joystick_axes}
            protected = {}
            for name, index in self._pending_inputs:
                value = getattr(self, name)
                protected[name, index] = deepcopy(value[index] if index is not None else value)
            old, new = self._input_wiring or {}, wiring or {}
            changed_board = self._input_board is not None and self._input_board != board
            reset_adc = ((changed_board and bool(spi_part(old, "mcp3008") or spi_part(new, "mcp3008")))
                         or spi_identity(old, "mcp3008") != spi_identity(new, "mcp3008"))
            if reset_adc:
                self.mcp3008.clear()
            if changed_board or spi_identity(old, "max7219") != spi_identity(new, "max7219"):
                self._cancel_matrix()
                self.max7219 = self._matrix_sent = None
            def identity(config, key, field):
                part = config.get(key) or {}
                return part.get("pin"), part.get(field)
            reset_bus = (
                (changed_board and bool(old.get("onewire") or new.get("onewire")))
                or identity(old, "onewire", "sensors") != identity(new, "onewire", "sensors")
            )
            if reset_bus:
                self.ds18b20 = [25000] * part_count(new, "onewire", "sensors", 4)
            if changed_board or identity(old, "ws2812", "count") != identity(new, "ws2812", "count"):
                self._cancel_ws2812()
                self.ws2812 = None
                self._ws_sent = None
            if changed_board:
                self.buttons[:] = [0] * slot_limit("buttons")
                self.adcs[:] = [0] * slot_limit("adc")
                self.weights.clear()
                self.joysticks.clear()
                for values in self.i2c_sensors.values():
                    values.clear()
                self.temp_mc = self.dht = self.distance = self._rtc = None
            elif self._input_board is not None:
                def slot(config, key, index):
                    values = config.get(key) or []
                    return values[index] if index < len(values) else None
                def joystick_pins(config, index):
                    item = slot(config, "joysticks", index)
                    return None if item is None else tuple(item.get(k) for k in ("x", "y", "sw"))
                def button_identity(config, index):
                    item = slot(config, "buttons", index)
                    if item is None:
                        return None
                    # Plans already contain normalized pins. Only MCP address
                    # belongs to the button identity; INT routing does not.
                    pin = item.get("pin")
                    address = None
                    if isinstance(pin, str) and pin.startswith("MCP"):
                        address = (config.get("i2c") or {}).get("mcp23017")
                        if isinstance(address, dict):
                            address = address.get("addr")
                    return pin, item.get("active_low", True), address
                for index in list(self.joysticks):
                    if joystick_pins(old, index) != joystick_pins(new, index):
                        self.joysticks.pop(index)
                for key, cache in (("buttons", self.buttons), ("adc", self.adcs)):
                    for index in range(len(cache)):
                        before = button_identity(old, index) if key == "buttons" else slot(old, key, index)
                        after = button_identity(new, index) if key == "buttons" else slot(new, key, index)
                        if before != after:
                            cache[index] = 0
                for ch in range(slot_limit("hx711")):
                    def pins(config):
                        item = slot(config, "hx711", ch) or {}
                        return item.get("sck"), item.get("dt")
                    if pins(old) != pins(new):
                        self.weights.pop(ch, None)
                if old.get("dht") != new.get("dht"):
                    self.dht = None
                if old.get("hcsr04") != new.get("hcsr04"):
                    self.distance = None
                before, after = old.get("i2c") or {}, new.get("i2c") or {}
                bus = lambda value: tuple(value.get(k) for k in ("bus", "sda", "scl"))
                for kind, values in self.i2c_sensors.items():
                    if bus(before) != bus(after) or before.get(kind) != after.get(kind):
                        values.clear()
                if bus(before) != bus(after) or before.get("lm75") != after.get("lm75"):
                    self.temp_mc = None
                if bus(before) != bus(after) or any(before.get(k) != after.get(k) for k in ("ds3231", "ds1307")):
                    self._rtc = None
            for (kind, field), value in protected_i2c.items():
                self.i2c_sensors[kind][field] = value
            for (index, axis), value in protected_axes.items():
                self.joysticks.setdefault(index, {})[axis] = value
            for (name, index), value in protected.items():
                if index is None:
                    setattr(self, name, value)
                else:
                    getattr(self, name)[index] = value
            self._input_board = board
            self._input_wiring = deepcopy(wiring)
            return reset_adc or reset_bus or previous != cached()

    async def set_status(self, state: str, message: str) -> None:
        self.state, self.message = state, message
        await self.broadcast(self.status())

    async def start(self, command: Sequence[str], *, env=None, message="Firmware running.", emulator=False) -> None:
        async with self._lock:
            await self._stop()
            self.stderr = ""
            self._stopping = self._timed_out = False
            self._ready.clear()
            self.lcd = None
            self.outputs.clear()
            self._emulator = emulator
            await self._begin_spi()
            self._cancel_ws2812()
            self._ws_sent = None
            self._ws_last = self._ws_warning = float("-inf")
            count = part_count(self._input_wiring, "ws2812", "count", 64)
            self.ws2812 = None
            if count:
                await self._receive_ws2812({"pixels": " ".join(["000000"] * count), "ts": 0})
            self._active_ready_timeout = 60 if emulator else self._ready_timeout
            try:
                options = {}
                if emulator:
                    while not EMULATOR_SLOTS.acquire(blocking=False):
                        await asyncio.sleep(0.05)
                    self._slot = True
                if emulator or os.name == "nt":
                    self._tree = ProcessTree(require_job=os.name == "nt")
                    options = spawn_options()
                    if emulator and env and env.get("VHAL_RENODE_POOL"):
                        self._proxy = LeaseProxy(env["VHAL_RENODE_POOL"], self._tree)
                        env = self._proxy.environment(env)
                try:
                    self.process = await retry_launch_async(
                        asyncio.create_subprocess_exec, *command, stdin=asyncio.subprocess.PIPE,
                        stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.PIPE,
                        limit=LINE_LIMIT, env=env, **options,
                    )
                except NotImplementedError:
                    self.process = await asyncio.to_thread(retry_launch, _ThreadProcess, command, env, options)
                if self._tree:
                    self._tree.attach(self.process.pid)
            except BaseException as exc:
                try:
                    if self._tree and self.process is not None:
                        await stop_async(self.process, self._tree)
                finally:
                    if isinstance(self.process, _ThreadProcess):
                        self.process.close_outputs()
                    self.process = None
                    await self._release_resources()
                if isinstance(exc, OSError):
                    await self.set_status("error", f"Could not start firmware: {exc}")
                raise
            async with self._input_lock:
                # Only a successful spawn consumes next-run input. Failed
                # builds/launches and Stop do not revoke the user's settings.
                self._pending_inputs.clear()
                self._pending_joystick_axes.clear()
                self._pending_i2c_fields.clear()
            await self.set_status("running", message)
            self._monitor = asyncio.create_task(self._watch(self.process))

    async def _lines(self, stream, *, stderr=False):
        pending = bytearray()
        discarding = False
        while chunk := await stream.read(65536):
            if stderr:
                self._stderr_tail = (self._stderr_tail + chunk)[-8192:]
                self.stderr = self._stderr_tail.decode("utf-8", errors="replace")
            for index, part in enumerate(chunk.split(b"\n")):
                if index:
                    if not discarding:
                        yield bytes(pending).decode("utf-8", errors="replace").rstrip("\r")
                    pending.clear()
                    discarding = False
                if not discarding:
                    if len(pending) + len(part) > LINE_LIMIT:
                        pending.clear()
                        discarding = True
                    else:
                        pending.extend(part)
            # A fast producer must still yield to HTTP, timers and WS writers.
            await asyncio.sleep(0)
        if pending and not discarding:
            yield bytes(pending).decode("utf-8", errors="replace").rstrip("\r")

    async def _stdout(self, process) -> None:
        async for text in self._lines(process.stdout):
            event = parse_object(text)
            if event is None:
                event = {"type": "uart_tx", "text": text + "\n", "ts": None, "raw": True}
            elif event.get("type") == "ready" and not self._ready.is_set():
                # Separate lock avoids stop/monitor deadlock and orders replay
                # with input arriving during startup.
                async with self._input_lock:
                    replay = [
                        {"type": "btn", "id": i, "state": value}
                        for i, value in enumerate(self.buttons) if value
                    ] + [
                        {"type": "adc", "ch": i, "val": value}
                        for i, value in enumerate(self.adcs) if value
                    ]
                    replay.extend({"type": "joystick", "id": i, **axes}
                                  for i, axes in sorted(self.joysticks.items()))
                    replay.extend({"type": kind, **values}
                                  for kind, values in self.i2c_sensors.items() if values)
                    if self.mcp3008:
                        replay.append({"type": "mcp3008", **self.mcp3008})
                    replay.extend({"type": "ds18b20", "id": i, "temp": value}
                                  for i, value in enumerate(self.ds18b20))
                    if self.temp_mc is not None:
                        replay.append({"type": "temp", "val": self.temp_mc})
                    if self.dht is not None:
                        replay.append(self.dht)
                    if self.distance is not None:
                        replay.append(self.distance)
                    replay.extend({"type": "weight", "ch": ch, "mg": mg}
                                  for ch, mg in sorted(self.weights.items()))
                    if self._rtc is not None:
                        replay.append({"type": "rtc", "time": self._rtc_time()})
                    replay.extend({"type": "keypad", "key": key, "state": 1}
                                  for key in sorted(self.held_keys))
                    if self.link_inputs is not None:
                        replay.extend(self.link_inputs())
                    await self._write(process, [*replay, {"type": "sync"}])
                    self._ready.set()
            if event.get("type") in ("max7219", "spi_log"):
                if not self._stopping:
                    if event["type"] == "max7219":
                        await self._receive_max7219(event)
                    else:
                        await self._receive_spi_log(event)
                continue
            if event.get("type") == "ws2812":
                if not self._stopping:
                    await self._receive_ws2812(event)
                continue
            if event.get("type") == "lcd":
                self.lcd = deepcopy(event)
            kind, index = event.get("type"), event.get("id")
            if isinstance(kind, str) and kind in OUTPUT_SLOTS and type(index) is int and 0 <= index < slot_limit(OUTPUT_SLOTS[kind]):
                self.outputs[kind, index] = deepcopy(event)
            await self.broadcast(event)

    async def _stderr(self, process) -> None:
        async for text in self._lines(process.stderr, stderr=True):
            await self.broadcast({"type": "uart_tx", "text": text + "\n", "ts": None, "raw": True})

    async def _check_ready(self, process):
        try:
            await asyncio.wait_for(self._ready.wait(), self._active_ready_timeout)
        except asyncio.TimeoutError:
            if not self._stopping and process.returncode is None:
                self._timed_out = True
                if self._emulator:
                    await stop_async(process, self._tree)
                else:
                    with suppress(ProcessLookupError):
                        process.kill()
                    if self._tree:
                        await asyncio.to_thread(self._tree.close)

    async def _watch(self, process) -> None:
        self._stderr_tail = b""
        watchdog = asyncio.create_task(self._check_ready(process))
        try:
            await asyncio.gather(self._stdout(process), self._stderr(process))
            code = await process.wait()
            if not self._stopping:
                if self._timed_out:
                    await self.set_status("error", f"Không nhận ready trong {self._active_ready_timeout:g} giây. "
                                          + ("Kiểm tra Renode/QEMU và log hạ tầng." if self._emulator else "Firmware chưa gọi vhal_init()?"))
                elif code == 0:
                    await self.set_status("stopped", "Firmware exited (0).")
                else:
                    await self.set_status("error", f"Firmware exited ({code}). {self.stderr}".strip())
        finally:
            self._cancel_ws2812()
            self._cancel_matrix()
            watchdog.cancel()
            await asyncio.gather(watchdog, return_exceptions=True)
            process.stdin.close()
            with suppress(BrokenPipeError, ConnectionResetError, OSError):
                await process.stdin.wait_closed()
            if isinstance(process, _ThreadProcess):
                process.close_outputs()
            await self._release_resources()

    async def _release_resources(self):
        if self._proxy:
            await asyncio.to_thread(self._proxy.close)
            self._proxy = None
        if self._tree:
            await asyncio.to_thread(self._tree.close)
            self._tree = None
        if self._slot:
            self._slot = False
            EMULATOR_SLOTS.release()

    async def _write(self, process, events) -> bool:
        if process is None or process.returncode is not None:
            return False
        try:
            for event in events:
                process.stdin.write((json.dumps(event, ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))
            await asyncio.wait_for(process.stdin.drain(), timeout=1)
            return True
        except (BrokenPipeError, ConnectionResetError, OSError, ValueError, asyncio.TimeoutError):
            return False

    async def send(self, event: dict) -> bool:
        event = validate_input(event)
        if event is None:
            return False
        received = self._monotonic() if event["type"] == "rtc" else None
        async with self._input_lock:
            if event["type"] == "mcp3008":
                if validate_input(event, self._input_wiring or {}) is None:
                    return False
                self.mcp3008.update({k: v for k, v in event.items() if k != "type"})
            if event["type"] == "ds18b20":
                if validate_input(event, self._input_wiring or {}) is None:
                    return False
                self.ds18b20[event["id"]] = event["temp"]
            if event["type"] in I2C_SENSOR_FIELDS:
                kind = event["type"]
                for field in I2C_SENSOR_FIELDS[kind]:
                    if field not in event:
                        continue
                    self.i2c_sensors[kind][field] = event[field]
                    key = (kind, field)
                    if self.process is None or self.process.returncode is not None:
                        self._pending_i2c_fields.add(key)
                    else:
                        self._pending_i2c_fields.discard(key)
            if event["type"] == "joystick":
                for axis in ("x", "y"):
                    if axis not in event:
                        continue
                    self.joysticks.setdefault(event["id"], {})[axis] = event[axis]
                    key = (event["id"], axis)
                    if self.process is None or self.process.returncode is not None:
                        self._pending_joystick_axes.add(key)
                    else:
                        self._pending_joystick_axes.discard(key)
            if event["type"] == "keypad":
                if event["state"]:
                    self.held_keys.add(event["key"])
                else:
                    self.held_keys.discard(event["key"])
            if event["type"] == "btn":
                self.buttons[event["id"]] = event["state"]
            elif event["type"] == "adc":
                self.adcs[event["ch"]] = event["val"]
            elif event["type"] == "temp":
                self.temp_mc = event["val"]
            elif event["type"] == "dht":
                self.dht = event
            elif event["type"] == "distance":
                self.distance = event
            elif event["type"] == "weight":
                self.weights[event["ch"]] = event["mg"]
            elif event["type"] == "rtc":
                self._rtc = (parse_rtc_time(event["time"]), received)
            if event["type"] in INPUT_CACHE:
                name, index_key = INPUT_CACHE[event["type"]]
                key = (name, event[index_key] if index_key else None)
                if self.process is None or self.process.returncode is not None:
                    self._pending_inputs.add(key)
                else:
                    self._pending_inputs.discard(key)
            if not self._ready.is_set() or self._stopping:
                return False
            return await self._write(self.process, [event])

    async def send_link(self, event: dict) -> bool:
        """Trusted bridge routing only; never accepted by browser validate_input."""
        if event.get('type') in ('wifi_state', 'net_event', 'net_accept', 'net_recv'):
            from .network import valid_input
            payload = valid_input(event)
            if payload is None:
                return False
        elif event.get("type") in ("espnow_rx", "espnow_sent"):
            from .radio import valid_input
            payload = valid_input(event)
            if payload is None:
                return False
        elif event.get("type") in ("i2c_done", "i2c_req", "can_rx", "can_err"):
            from .buses import valid_input
            payload = valid_input(event)
            if payload is None:
                return False
        elif event.get("type") == "link_rx":
            port, data = event.get("port"), event.get("hex")
            if (not isinstance(port, str) or not 0 < len(port) <= 32 or not isinstance(data, str)
                    or not 0 < len(data) <= 512 or len(data) % 2
                    or any(c not in "0123456789abcdefABCDEF" for c in data)):
                return False
            payload = {"type": "link_rx", "port": port, "hex": data}
        elif event.get("type") == "pin":
            pin, val = event.get("pin"), event.get("val")
            if not isinstance(pin, str) or not 0 < len(pin) <= 32 or type(val) is not int or val not in (0, 1):
                return False
            payload = {"type": "pin", "pin": pin, "val": val}
        else:
            return False
        async with self._input_lock:
            if self._emulator or not self._ready.is_set() or self._stopping:
                return False
            return await self._write(self.process, [payload])

    async def _stop(self) -> None:
        self._stopping = True
        self._cancel_ws2812()
        self._cancel_matrix()
        self._ready.clear()
        process = self.process
        if process is not None:
            if self._emulator and self._tree is not None:
                await stop_async(process, self._tree)
            elif process.returncode is None:
                process.stdin.close()
                with suppress(ProcessLookupError):
                    process.terminate()
                try:
                    await asyncio.wait_for(process.wait(), timeout=1)
                except asyncio.TimeoutError:
                    with suppress(ProcessLookupError):
                        process.kill()
            await process.wait()
            if not self._emulator and self._tree:
                await asyncio.to_thread(self._tree.close)
            if self._monitor is not None:
                await self._monitor
            self.process = self._monitor = None

    async def stop(self) -> None:
        async with self._lock:
            await self._stop()
            await self.set_status("stopped", "Firmware stopped.")


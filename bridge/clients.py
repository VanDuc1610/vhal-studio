"""Bounded, paced per-browser output; firmware never waits for a browser."""

import asyncio
from collections import deque
from contextlib import suppress


class Client:
    MAX_PENDING = 256
    MAX_TOTAL = 4 * MAX_PENDING
    UART_LIMIT = 8192
    BATCH_SIZE = 64
    WINDOW = 0.03
    SEND_TIMEOUT = 2

    def __init__(self, websocket):
        self.websocket = websocket
        self.pending = deque()
        self.available = asyncio.Event()
        self.closed = False
        self.overflow = False

    @staticmethod
    def critical(event):
        return event.get("type") in ("status", "ready", "grade_progress", "input_state", "link_status", "radio_status", "net_status", "config_status", "avr_check")

    def enqueue(self, event):
        if self.closed or self.overflow:
            return
        kind = event.get("type")
        # Update in place only within the current control-event boundary.
        if kind in ("oled", "gpio", "pwm", "ws2812", "max7219"):
            for index in range(len(self.pending) - 1, -1, -1):
                previous = self.pending[index]
                if self.critical(previous):
                    break
                if previous.get("node", "main") == event.get("node", "main") and previous.get("type") == kind and (kind in ("oled", "ws2812", "max7219") or previous.get("pin") == event.get("pin")):
                    del self.pending[index]
                    break
        if kind == "uart_tx" and isinstance(event.get("text"), str):
            event = dict(event)
            if self.pending:
                previous = self.pending[-1]
                if previous.get("node", "main") == event.get("node", "main") and previous.get("type") == kind and previous.get("raw") == event.get("raw") and isinstance(previous.get("text"), str):
                    event["text"] = previous["text"] + event["text"]
                    self.pending.pop()
            # Under flood keep the newest serial output rather than unbounded text.
            event["text"] = event["text"][-self.UART_LIMIT:]
        node = event.get("node", "main")
        if sum(item.get("node", "main") == node for item in self.pending) >= self.MAX_PENDING:
            for index, previous in enumerate(self.pending):
                if previous.get("node", "main") == node and not self.critical(previous):
                    del self.pending[index]
                    break
            else:
                # Never silently discard status/ready: disconnect an overloaded
                # client so it reconnects and receives a fresh status snapshot.
                self.overflow = True
                self.available.set()
                return
        if len(self.pending) >= self.MAX_TOTAL:
            self.overflow = True
            self.available.set()
            return
        self.pending.append(event)
        self.available.set()

    async def close(self, code=1013):
        if not self.closed:
            self.closed = True
            with suppress(Exception):
                await asyncio.wait_for(self.websocket.close(code=code), self.SEND_TIMEOUT)
        self.pending.clear()
        self.available.set()

    async def run(self):
        try:
            while not self.closed:
                await self.available.wait()
                await asyncio.sleep(self.WINDOW)
                if self.overflow:
                    break
                # Freeze this window before awaiting sends. New firmware output
                # belongs to the next window, even while the socket is writable.
                batch = [self.pending.popleft() for _ in range(min(self.BATCH_SIZE, len(self.pending)))]
                for event in batch:
                    if self.closed:
                        break
                    await asyncio.wait_for(self.websocket.send_json(event), self.SEND_TIMEOUT)
                if not self.pending:
                    self.available.clear()
        except Exception:
            pass
        finally:
            await self.close()

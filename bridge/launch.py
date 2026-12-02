"""Retry transient executable locks without blocking the async event loop."""

import asyncio
import time

LAUNCH_ATTEMPTS = 40
LAUNCH_INTERVAL = 0.25


def retry_launch(function, *args, **kwargs):
    for attempt in range(LAUNCH_ATTEMPTS):
        try:
            return function(*args, **kwargs)
        except PermissionError:
            if attempt == LAUNCH_ATTEMPTS - 1:
                raise
            time.sleep(LAUNCH_INTERVAL)


async def retry_launch_async(function, *args, **kwargs):
    for attempt in range(LAUNCH_ATTEMPTS):
        try:
            return await function(*args, **kwargs)
        except PermissionError:
            if attempt == LAUNCH_ATTEMPTS - 1:
                raise
            await asyncio.sleep(LAUNCH_INTERVAL)

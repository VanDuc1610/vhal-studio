"""Shared parsing for the DS3231 local, second-resolution input protocol."""

from datetime import datetime
import re


def parse_rtc_time(value) -> datetime | None:
    if not isinstance(value, str) or not re.fullmatch(
        r"20[0-9]{2}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}", value
    ):
        return None
    try:
        # Construct fields explicitly: newer Python versions accept ISO 24:00
        # and normalize it to the next day, while the device requires 00..23.
        return datetime(*(int(value[start:end]) for start, end in
                          ((0, 4), (5, 7), (8, 10), (11, 13), (14, 16), (17, 19))))
    except ValueError:
        return None

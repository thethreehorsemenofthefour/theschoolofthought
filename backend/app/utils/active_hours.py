"""Normalize an agent's active_hours from generated configs into hours of the day.

Config generators (especially smaller local models) write active hours in
several shapes: [9, 10, 11], ["9", "10"], ["09:00-13:00", "16:00-18:00"] or a
single "09:00-17:00" string. The runners compare the current hour against a
list of ints, so anything else silently made every agent inactive.
"""

import re

_TIME = re.compile(r"^\s*(\d{1,2})(?::(\d{2}))?\s*(am|pm)?\s*$", re.IGNORECASE)


def _parse(text):
    match = _TIME.match(str(text))
    if not match:
        return None, 0
    hour, minutes, meridiem = int(match.group(1)), int(match.group(2) or 0), match.group(3)
    if meridiem:
        hour = hour % 12 + (12 if meridiem.lower() == "pm" else 0)
    if not 0 <= hour <= 24 or not 0 <= minutes < 60:
        return None, 0
    return hour % 24 if hour != 24 else 24, minutes


def normalize_active_hours(value, default=None):
    """Return sorted unique hours 0-23. A range "10:00-14:00" covers 10..13 (end exclusive
    unless it has minutes, e.g. "13:30" includes 13) and may wrap past midnight."""
    fallback = list(default) if default is not None else list(range(8, 23))
    if value is None:
        return fallback
    items = value if isinstance(value, (list, tuple, set)) else str(value).split(",")
    hours = set()
    for item in items:
        if isinstance(item, bool):
            continue
        if isinstance(item, (int, float)):
            hours.add(int(item) % 24)
            continue
        text = str(item).strip()
        if not text:
            continue
        if "-" in text:
            start_text, _, end_text = text.partition("-")
            start, _ = _parse(start_text)
            end, end_minutes = _parse(end_text)
            if start is None or end is None:
                continue
            start %= 24
            stop = (end + (1 if end_minutes else 0)) % 24
            if stop == start:
                hours.update(range(24))
                continue
            hour = start
            while hour != stop:
                hours.add(hour)
                hour = (hour + 1) % 24
        else:
            hour, _ = _parse(text)
            if hour is not None:
                hours.add(hour % 24)
    return sorted(hours) if hours else fallback

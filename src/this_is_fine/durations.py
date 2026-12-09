"""Durations in the format Prometheus and Alertmanager use, such as 30s, 5m or 1h30m."""

import re

_UNITS = (("d", 86400), ("h", 3600), ("m", 60), ("s", 1))
# Each unit is optional, but they have to be in order, e.g. 1h30m but not 30m1h
_DURATION = re.compile("".join(rf"(?:(?P<{unit}>\d+){unit})?" for unit, _ in _UNITS))


def format_duration(seconds: float) -> str:
    """Format a duration to the nearest second, e.g. 4000 as 1h6m40s."""
    remaining = round(seconds)
    if remaining <= 0:
        return "0s"
    parts = []
    for unit, size in _UNITS:
        count, remaining = divmod(remaining, size)
        if count:
            parts.append(f"{count}{unit}")
    return "".join(parts)


def parse_duration(text: str) -> float:
    """Parse a duration such as 30s, 5m or 1h30m into seconds. Raises ValueError if it isn't one."""
    match = _DURATION.fullmatch(text.strip())
    if not match or not match[0]:  # every unit is optional, so the regex matches ""
        raise ValueError(f"not a duration: {text!r}")
    return sum(int(match[unit] or 0) * size for unit, size in _UNITS)

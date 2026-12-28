"""Isolate differences in host OS naming, volumes and battery support."""

import os
import platform
from pathlib import Path


def inference_threads() -> int:
    """Leave CPU capacity for the desktop during serial foreground inference."""
    try:
        available = len(os.sched_getaffinity(0))
    except (AttributeError, OSError):
        available = os.cpu_count() or 2
    return min(4, max(1, available // 2))


def os_name() -> str:
    name = platform.system()
    return "macOS" if name == "Darwin" else name or "an unknown OS"


def system_volume() -> str:
    """Use the root of the current drive on Windows and / on Unix."""
    return Path.cwd().anchor


def battery_status() -> tuple[float, bool | None] | None:
    """Some psutil builds lack a battery sensor entirely."""
    import psutil

    read_battery = getattr(psutil, "sensors_battery", None)
    if read_battery is None:
        return None
    try:
        battery = read_battery()
    except NotImplementedError:
        return None
    if battery is None:
        return None
    return battery.percent, battery.power_plugged


class DesktopError(Exception):
    """A diagnostic safe to display and read aloud."""

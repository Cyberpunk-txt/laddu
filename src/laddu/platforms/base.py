"""Isolate differences in host OS naming, volumes and battery support."""

import platform
from pathlib import Path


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

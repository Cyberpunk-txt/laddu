"""Read host statistics on demand without an idle sampling loop."""

from laddu.platforms import base


def _gb(size: int) -> str:
    """Format byte counts in decimal gigabytes to one decimal place."""
    number = f"{size / 1_000_000_000:.1f}".removesuffix(".0")
    return f"{number} GB"


def cpu_usage() -> str:
    """Take a short sample so even the first query returns a real reading."""
    import psutil

    percent = psutil.cpu_percent(interval=0.1)
    return f"Your current CPU usage is {percent:g}%."


def ram_usage() -> str:
    import psutil

    memory = psutil.virtual_memory()
    return f"Your system is using {_gb(memory.used)} out of {_gb(memory.total)} RAM."


def disk_usage() -> str:
    import psutil

    disk = psutil.disk_usage(base.system_volume())
    return f"Your system is using {_gb(disk.used)} out of {_gb(disk.total)} disk space."


def system_info() -> str:
    import psutil

    total = psutil.virtual_memory().total
    return f"You are running {base.os_name()} with {_gb(total)} RAM."


def battery_info() -> str:
    status = base.battery_status()
    if status is None:
        return "Battery information is unavailable."
    percent, plugged = status
    power = {True: "plugged in", False: "unplugged", None: "power source unknown"}
    return f"Battery level is {percent:.0f}% ({power[plugged]})."

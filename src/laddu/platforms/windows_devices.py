"""One bounded, local Windows Core Audio or WMI operation."""

import sys

from laddu.platforms.windows_desktop import require_unlocked


def _brightness(value: int | None) -> int | None:
    from comtypes.client import CreateObject

    locator = CreateObject("WbemScripting.SWbemLocator", dynamic=True)
    service = locator.ConnectServer(".", r"root\wmi")
    kind = "WmiMonitorBrightness" if value is None else "WmiMonitorBrightnessMethods"
    monitors = list(service.ExecQuery(f"SELECT * FROM {kind} WHERE Active = TRUE"))
    if len(monitors) != 1:
        raise OSError("Expected one active backlight")
    monitor = monitors[0]
    if value is None:
        return int(monitor.Properties_.Item("CurrentBrightness").Value)
    method = monitor.Methods_.Item("WmiSetBrightness")
    params = method.InParameters.SpawnInstance_()
    params.Properties_.Item("Timeout").Value = 0
    params.Properties_.Item("Brightness").Value = value
    require_unlocked()
    output = monitor.ExecMethod_("WmiSetBrightness", params)
    if output.Properties_.Item("ReturnValue").Value != 0:
        raise OSError("Backlight unavailable")
    return None


def operate(control: str, raw: str) -> None:
    """Validate again inside the worker and recheck the lock before writing."""
    limits = {"brightness": (5, 100), "volume": (0, 100), "mute": (0, 1)}
    low, high = limits[control]
    value = int(raw) if raw else None
    if value is not None and not low <= value <= high:
        raise ValueError("Out of range")
    if control == "brightness":
        current = _brightness(value)
        if current is not None:
            print(current, 0)
        return

    from pycaw.pycaw import AudioUtilities

    endpoint = AudioUtilities.GetSpeakers().EndpointVolume
    if value is None:
        print(
            round(endpoint.GetMasterVolumeLevelScalar() * 100), int(endpoint.GetMute())
        )
    else:
        require_unlocked()
        if control == "mute":
            endpoint.SetMute(value, None)
        else:
            endpoint.SetMasterVolumeLevelScalar(value / 100, None)


if __name__ == "__main__":
    operate(*sys.argv[1:])

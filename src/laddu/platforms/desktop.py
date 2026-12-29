"""Select a desktop adapter on demand and share level safety rules."""

from types import ModuleType

from laddu.platforms import base

SUPPORTED = ("Linux", "Windows", "macOS")
_MINIMUM = {"volume": 0, "brightness": 5}


def backend() -> ModuleType:
    system = base.os_name()
    if system == "macOS":
        from laddu.platforms import macos_desktop

        return macos_desktop
    if system == "Windows":
        from laddu.platforms import windows_desktop

        return windows_desktop
    if system == "Linux":
        from laddu.platforms import linux_desktop

        return linux_desktop
    raise base.DesktopError("Desktop controls require Linux, Windows or macOS.")


def read_level(control: str) -> str:
    value, muted = backend().level(control)
    return f"{control.capitalize()} is {value} percent{' and muted' if muted else ''}."


def adjust(control: str, up: bool) -> str:
    current, _ = backend().level(control)
    value = min(100, max(_MINIMUM[control], current + (5 if up else -5)))
    if (up and value <= current) or (not up and value >= current):
        return f"{control.capitalize()} is already at the limit."
    return backend().set_level(control, value)


def validate_level(control: str, value: int) -> None:
    minimum = _MINIMUM[control]
    if not minimum <= value <= 100:
        raise base.DesktopError(
            f"Choose a {control} between {minimum} and 100 percent."
        )

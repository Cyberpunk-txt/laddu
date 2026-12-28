"""On-demand Linux controls. Only fixed tools and validated values reach argv."""

import os
import re
import shutil
import subprocess
from pathlib import Path

from laddu.platforms.base import DesktopError

_PATH = "/usr/local/bin:/usr/bin:/bin"
_SINK = "@DEFAULT_AUDIO_SINK@"
_FOLDERS = {
    "files": ".",
    "downloads": "Downloads",
    "documents": "Documents",
    "pictures": "Pictures",
}
_APPS = {
    "calculator": ("omacalc", "gnome-calculator", "kcalc", "galculator"),
    "terminal": (
        "xdg-terminal-exec",
        "x-terminal-emulator",
        "gnome-terminal",
        "konsole",
        "foot",
    ),
    "browser": ("firefox", "chromium", "google-chrome"),
}
_MINIMUM = {"volume": 0, "brightness": 5}


def _environment() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() != "OPENAI_API_KEY"}
    env["PATH"] = _PATH
    return env


def _tool(*choices: str) -> str:
    for name in choices:
        if path := shutil.which(name, path=_PATH):
            return path
    raise DesktopError(f"Missing desktop tool. Install {' or '.join(choices)}.")


def _run(tool: str, *args: str) -> str:
    """Bound short control calls and keep native output out of replies."""
    try:
        result = subprocess.run(
            [_tool(tool), *args],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=3,
            check=True,
            env={**_environment(), "LC_ALL": "C"},
        )
    except subprocess.TimeoutExpired:
        raise DesktopError(f"{tool} timed out. Check the desktop state.") from None
    except (OSError, subprocess.CalledProcessError):
        raise DesktopError(
            f"{tool} failed. Check your desktop session and permissions."
        ) from None
    return result.stdout.decode(errors="replace").strip()


def _omarchy() -> bool:
    return bool(os.environ.get("OMARCHY_PATH"))


def require_unlocked() -> None:
    """Check only on mutations. Unknown lock state also blocks the request."""
    if _omarchy():
        unlocked = _run("omarchy-shell", "lock", "isLocked") == "false"
    else:
        unlocked = (
            _run("loginctl", "show-session", "self", "-p", "LockedHint", "--value")
            == "no"
        )
    if not unlocked:
        raise DesktopError("I couldn't verify an unlocked desktop. No changes made.")


def open_target(target: str) -> str:
    """Start a fixed app or open a known directory without waiting for GUI exit."""
    require_unlocked()
    if target in _FOLDERS:
        folder = Path.home() / _FOLDERS[target]
        if not folder.is_dir():
            raise DesktopError(f"The {target} folder is unavailable.")
        argv = [_tool("xdg-open"), str(folder)]
    elif target == "browser" and _omarchy():
        argv = [_tool("omarchy"), "launch", "browser"]
    else:
        argv = [_tool(*_APPS[target])]
    try:
        process = subprocess.Popen(
            argv,
            cwd=Path.home(),
            env=_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
        if process.wait(timeout=0.1) != 0:
            raise DesktopError(f"I couldn't open {target}.")
    except subprocess.TimeoutExpired:
        pass  # A GUI may run for the rest of the user's session.
    except OSError:
        raise DesktopError(f"I couldn't open {target}.") from None
    return f"Opening {target}."


def _level(control: str) -> tuple[int, bool]:
    if control == "volume":
        output = _run("wpctl", "get-volume", _SINK)
        match = re.fullmatch(r"Volume: ([0-9]{1,2}(?:\.[0-9]+)?)( \[MUTED\])?", output)
        if match:
            return round(float(match[1]) * 100), bool(match[2])
    elif control == "brightness":
        output = _run(
            "brightnessctl", "--class=backlight", "--machine-readable", "info"
        )
        fields = output.split(",")
        if len(fields) == 5 and re.fullmatch(r"(?:100|[0-9]{1,2})%", fields[3]):
            return int(fields[3][:-1]), False
    raise DesktopError(f"I couldn't read the current {control}.")


def read_level(control: str) -> str:
    value, muted = _level(control)
    return f"{control.capitalize()} is {value} percent{' and muted' if muted else ''}."


def adjust(control: str, up: bool) -> str:
    """Keep the same safety limits for relative and absolute changes."""
    current, _ = _level(control)
    value = min(100, max(_MINIMUM[control], current + (5 if up else -5)))
    if (up and value <= current) or (not up and value >= current):
        return f"{control.capitalize()} is already at the limit."
    return set_level(control, value)


def set_level(control: str, value: int) -> str:
    minimum = _MINIMUM[control]
    if not minimum <= value <= 100:
        raise DesktopError(f"Choose a {control} between {minimum} and 100 percent.")
    require_unlocked()
    if control == "volume":
        _run("wpctl", "set-volume", "-l", "1.0", _SINK, f"{value}%")
    else:
        _run("brightnessctl", "--class=backlight", "set", f"{value}%")
    return f"{control.capitalize()} set to {value} percent."


def mute(enabled: bool) -> str:
    require_unlocked()
    _run("wpctl", "set-mute", _SINK, "1" if enabled else "0")
    return "Sound muted." if enabled else "Sound unmuted."


def media(action: str) -> str:
    replies = {
        "play": "Resuming playback.",
        "pause": "Pausing playback.",
        "next": "Next track.",
        "previous": "Previous track.",
    }
    reply = replies[action]
    require_unlocked()
    if _omarchy():
        if _run("omarchy-shell", "media", action) != "ok":
            raise DesktopError("No available media player handled that command.")
    else:
        _run("playerctl", action)
    return reply


def lock_screen() -> str:
    """Report only that a request was accepted, never guarantee a secure lock."""
    if _omarchy():
        if _run("omarchy-shell", "lock", "lock") != "ok":
            raise DesktopError("Screen lock failed. Please lock the screen manually.")
    else:
        _run("loginctl", "lock-session", "self")
    return "Screen lock requested. Ending this session."


def chromium_executable() -> str | None:
    """Prefer an installed system binary. Otherwise use Playwright's own Chromium."""
    for path in (
        "/usr/lib/chromium/chromium",
        "/usr/bin/chromium",
        "/usr/bin/chromium-browser",
    ):
        if os.access(path, os.X_OK):
            return path
    return None

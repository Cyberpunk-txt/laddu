"""Opt-in macOS actions using fixed application paths and AppleScript operations."""

import re
import subprocess
from pathlib import Path

from laddu.platforms import macos_native
from laddu.platforms.base import DesktopError
from laddu.platforms.desktop import validate_level
from laddu.platforms.macos_native import require_unlocked
from laddu.platforms.macos_runtime import environment

_APPS = {
    "calculator": "/System/Applications/Calculator.app",
    "terminal": "/System/Applications/Utilities/Terminal.app",
    "browser": "/Applications/Safari.app",
}
_FOLDERS = {
    "files": ".",
    "documents": "Documents",
    "downloads": "Downloads",
    "pictures": "Pictures",
}
_MEDIA = {
    "play": "play",
    "pause": "pause",
    "next": "next track",
    "previous": "previous track",
}
_VOLUME = """set settingsRecord to get volume settings
return {output volume of settingsRecord, output muted of settingsRecord}"""
_SET_VOLUME = """on run argv
    set volume output volume ((item 1 of argv) as integer)
end run"""
_LOCK = (
    'tell application "System Events" to keystroke "q" '
    "using {control down, command down}"
)


def _run(*argv: str, error: str) -> str:
    """Never expose child diagnostics, which may contain private paths."""
    try:
        result = subprocess.run(
            list(argv),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=True,
            timeout=5,
            env=environment(),
        )
    except (subprocess.SubprocessError, OSError):
        raise DesktopError(error) from None
    return result.stdout.decode(errors="replace").strip()


def open_target(target: str) -> str:
    if target in _FOLDERS:
        folder = Path.home() / _FOLDERS[target]
        if folder.is_symlink() or not folder.is_dir():
            raise DesktopError(f"The {target} folder is unavailable.")
        # Give the folder to Finder explicitly, even for an app-like path.
        args = ("-a", "/System/Library/CoreServices/Finder.app", str(folder))
    elif target in _APPS:
        args = ("-a", _APPS[target])
    else:
        raise DesktopError("Unsupported application.")
    require_unlocked()
    _run("/usr/bin/open", *args, error=f"I couldn't open {target} on this Mac.")
    return f"Opening {target}."


def level(control: str) -> tuple[int, bool]:
    if control == "brightness":
        return macos_native.brightness(), False
    error = "I couldn't read the current volume."
    reply = _run("/usr/bin/osascript", "-e", _VOLUME, error=error)
    match = re.fullmatch(r"(100|[0-9]{1,2}),\s*(true|false)", reply)
    if not match:
        raise DesktopError(error)
    return int(match[1]), match[2] == "true"


def set_level(control: str, value: int) -> str:
    validate_level(control, value)
    require_unlocked()
    if control == "volume":
        _run(
            "/usr/bin/osascript",
            "-e",
            _SET_VOLUME,
            str(value),
            error="This Mac couldn't change the output volume.",
        )
    else:
        macos_native.brightness(value)
    return f"{control.capitalize()} set to {value} percent."


def mute(enabled: bool) -> str:
    require_unlocked()
    script = (
        "set volume with output muted" if enabled else "set volume without output muted"
    )
    _run("/usr/bin/osascript", "-e", script, error="This Mac couldn't change mute.")
    return "Sound muted." if enabled else "Sound unmuted."


def media(action: str) -> str:
    command = _MEDIA[action]
    require_unlocked()
    # Only the fixed verbs above reach this script. Don't start a player.
    script = (
        'if application id "com.apple.Music" is not running then return "inactive"\n'
        f'tell application id "com.apple.Music" to {command}\n'
        'return "ok"'
    )
    reply = _run(
        "/usr/bin/osascript",
        "-e",
        script,
        error="Check Music and the Mac's Automation permissions.",
    )
    if reply != "ok":
        raise DesktopError("Open Music first to use playback controls.")
    return f"Sent {command} to Music."


def lock_screen() -> str:
    """Only reached after the shared single-use confirmation."""
    require_unlocked()
    _run(
        "/usr/bin/osascript",
        "-e",
        _LOCK,
        error="Lock manually. Check Automation and Accessibility permissions.",
    )
    return "Screen lock requested. Ending this session."


def chromium_executable() -> None:
    """Use the matching Chromium installed by Playwright."""
    return None

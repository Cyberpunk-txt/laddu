"""On-demand Windows 10/11 desktop controls. No shell command strings."""

import ctypes as ct
import os
import subprocess
import sys
from pathlib import Path
from uuid import UUID

from laddu.platforms.base import DesktopError
from laddu.platforms.desktop import validate_level
from laddu.platforms.launch import external_environment, system_libraries

_FOLDERS = {
    "files": "5E6C858F-0E22-4760-9AFE-EA3317B67173",
    "downloads": "374DE290-123F-4565-9164-39C4925E467B",
    "documents": "FDD39AD0-238F-46AF-ADB4-6C85480369C7",
    "pictures": "33E28130-4E1E-4676-835A-98395C3BC3BB",
}
_PROGRAM_FILES = (
    "6D809377-6AF0-444B-8957-A3773F02200E",
    "7C5A40EF-A0FB-4BFC-874A-C0F2E0B9FA8E",
)
_BROWSERS = (
    "Microsoft/Edge/Application/msedge.exe",
    "Google/Chrome/Application/chrome.exe",
    "Mozilla Firefox/firefox.exe",
)
_MEDIA = {"next": 11, "previous": 12, "play": 46, "pause": 47}


class _Session(ct.Structure):
    """Prefix of WTSINFOEXW. The Level1 union has 8-byte alignment."""

    _fields_ = [
        ("level", ct.c_uint32),
        ("padding", ct.c_uint32),
        ("session_id", ct.c_uint32),
        ("state", ct.c_uint32),
        ("flags", ct.c_int32),
    ]


def _unlocked() -> bool:
    wts = ct.WinDLL("wtsapi32", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    data = ct.POINTER(_Session)()
    size = ct.c_uint32()
    # WTS_CURRENT_SESSION, WTSSessionInfoEx
    if not wts.WTSQuerySessionInformationW(
        None, -1, 25, ct.byref(data), ct.byref(size)
    ):
        return False
    try:
        if not data or size.value < ct.sizeof(_Session):
            return False
        info = data.contents
        # Level 1, WTSActive and WTS_SESSIONSTATE_UNLOCK.
        return info.level == 1 and info.state == 0 and info.flags == 1
    finally:
        wts.WTSFreeMemory(data)


def require_unlocked() -> None:
    try:
        if _unlocked():
            return
    except OSError:
        pass
    raise DesktopError("I couldn't verify an unlocked desktop. No changes made.")


def lock_screen() -> str:
    require_unlocked()
    if not ct.windll.user32.LockWorkStation():
        raise DesktopError("Screen lock failed. Please lock the screen manually.")
    return "Screen lock requested. Ending this session."


def _known_folder(identifier: str) -> Path:
    """Honor localized and relocated Windows known folders."""
    guid = ct.create_string_buffer(UUID(identifier).bytes_le)
    result = ct.c_wchar_p()
    try:
        # KF_FLAG_DONT_VERIFY lets us reject UNC paths before probing them.
        status = ct.windll.shell32.SHGetKnownFolderPath(
            guid, 0x4000, None, ct.byref(result)
        )
        if status or not result.value:
            raise OSError
        path = Path(result.value)
        if not path.is_absolute() or path.drive.startswith("\\\\"):
            raise OSError
        return path
    finally:
        if result:
            ct.windll.ole32.CoTaskMemFree(result)


def _system_directory() -> Path:
    buffer = ct.create_unicode_buffer(32768)
    length = ct.windll.kernel32.GetSystemDirectoryW(buffer, len(buffer))
    if not 0 < length < len(buffer):
        raise OSError
    return Path(buffer.value)


def _browser() -> Path:
    for identifier in _PROGRAM_FILES:
        root = _known_folder(identifier)
        for relative in _BROWSERS:
            executable = root / relative
            if executable.is_file():
                return executable
    raise DesktopError("No supported browser found in Program Files.")


def _environment() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.upper() != "OPENAI_API_KEY"}


def open_target(target: str) -> str:
    """Use full executable paths. Only the terminal gets its own console."""
    require_unlocked()
    try:
        system = _system_directory()
        if target in _FOLDERS:
            folder = _known_folder(_FOLDERS[target])
            if not folder.is_dir():
                raise DesktopError(f"The {target} folder is unavailable.")
            argv = [str(system.parent / "explorer.exe"), str(folder)]
        elif target == "calculator":
            argv = [str(system / "calc.exe")]
        elif target == "terminal":
            argv = [str(system / "cmd.exe"), "/D"]  # Disable AutoRun.
        elif target == "browser":
            argv = [str(_browser())]
        else:
            raise DesktopError("Unsupported application.")
        with system_libraries():
            subprocess.Popen(
                argv,
                cwd=Path.home(),
                env=external_environment(),
                creationflags=subprocess.CREATE_NEW_CONSOLE
                if target == "terminal"
                else 0,
            )
    except OSError:
        raise DesktopError(f"I couldn't open {target}.") from None
    return f"Opening {target}."


def media(action: str) -> str:
    """Ask the shell to dispatch a discrete media command to a player."""
    code = _MEDIA[action]
    require_unlocked()
    user = ct.windll.user32
    user.GetShellWindow.restype = ct.c_void_p
    window = ct.c_void_p(user.GetShellWindow())
    # WM_APPCOMMAND, SMTO_ABORTIFHUNG. No keyboard simulation or toggles.
    if not window or not user.SendMessageTimeoutW(
        window, 0x0319, window, code << 16, 2, 1500, None
    ):
        raise DesktopError("The media command could not be delivered.")
    return f"Sent the {action} command to Windows."


def _device(control: str, value: str = "") -> str:
    """Isolate COM from Qt threads and bound waits for slow device drivers."""
    try:
        result = subprocess.run(
            [
                sys.executable,
                "-I",
                "-m",
                "laddu.platforms.windows_devices",
                control,
                value,
            ],
            env=_environment(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
            timeout=5,
            check=True,
        )
    except subprocess.TimeoutExpired:
        raise DesktopError(f"Windows {control} control timed out.") from None
    except (OSError, subprocess.CalledProcessError):
        raise DesktopError(f"Windows {control} control is unavailable.") from None
    return result.stdout.decode(errors="replace").strip()


def level(control: str) -> tuple[int, bool]:
    result = _device(control)
    value, _, mute_flag = result.partition(" ")
    if (
        not value.isdecimal()
        or not 0 <= int(value) <= 100
        or mute_flag not in ("0", "1")
    ):
        raise DesktopError(f"I couldn't read the current {control}.")
    return int(value), mute_flag == "1"


def set_level(control: str, value: int) -> str:
    validate_level(control, value)
    require_unlocked()
    _device(control, str(value))
    return f"{control.capitalize()} set to {value} percent."


def mute(enabled: bool) -> str:
    require_unlocked()
    _device("mute", "1" if enabled else "0")
    return "Sound muted." if enabled else "Sound unmuted."


def chromium_executable() -> None:
    """Use the Chromium revision installed by Playwright."""
    return None

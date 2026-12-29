"""Keep PyInstaller's private library paths out of host applications."""

import os
import sys
from collections.abc import Iterator
from contextlib import contextmanager


def external_environment() -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() != "OPENAI_API_KEY"}
    if not getattr(sys, "frozen", False):
        return env
    for key in ("QT_PLUGIN_PATH", "QML2_IMPORT_PATH", "LD_LIBRARY_PATH"):
        env.pop(key, None)
    if original := env.pop("LD_LIBRARY_PATH_ORIG", None):
        env["LD_LIBRARY_PATH"] = original
    for key in ("PATH", "DYLD_LIBRARY_PATH"):
        if key in env:
            env[key] = os.pathsep.join(
                item
                for item in env[key].split(os.pathsep)
                if item and not item.startswith(sys._MEIPASS)
            )
    return env


@contextmanager
def system_libraries() -> Iterator[None]:
    """Windows children inherit the bootloader's DLL directory at creation."""
    if sys.platform != "win32" or not getattr(sys, "frozen", False):
        yield
        return
    import ctypes

    set_directory = ctypes.windll.kernel32.SetDllDirectoryW
    set_directory.argtypes = [ctypes.c_wchar_p]
    if not set_directory(None):
        raise OSError("Could not restore the system DLL search path")
    try:
        yield
    finally:
        set_directory(sys._MEIPASS)

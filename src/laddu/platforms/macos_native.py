"""Small, lazy macOS bindings for the caller's session and built-in display."""

import ctypes as ct
import os
from functools import cache

from laddu.platforms.base import DesktopError

_GRAPHICS = "/System/Library/Frameworks/CoreGraphics.framework/CoreGraphics"
_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"
_DISPLAYS = (
    "/System/Library/PrivateFrameworks/DisplayServices.framework/DisplayServices"
)


@cache
def _graphics() -> ct.CDLL:
    graphics = ct.CDLL(_GRAPHICS)
    graphics.CGSessionCopyCurrentDictionary.argtypes = []
    graphics.CGSessionCopyCurrentDictionary.restype = ct.c_void_p
    graphics.CGGetActiveDisplayList.argtypes = [
        ct.c_uint32,
        ct.POINTER(ct.c_uint32),
        ct.POINTER(ct.c_uint32),
    ]
    graphics.CGDisplayIsBuiltin.argtypes = [ct.c_uint32]
    return graphics


@cache
def _foundation() -> ct.CDLL:
    cf = ct.CDLL(_FOUNDATION)
    cf.CFStringCreateWithCString.argtypes = [ct.c_void_p, ct.c_char_p, ct.c_uint32]
    cf.CFStringCreateWithCString.restype = ct.c_void_p
    cf.CFDictionaryGetValue.argtypes = [ct.c_void_p, ct.c_void_p]
    cf.CFDictionaryGetValue.restype = ct.c_void_p
    cf.CFRelease.argtypes = [ct.c_void_p]
    cf.CFRelease.restype = None
    return cf


def _session_flag(session: int, key: bytes) -> bool | None:
    cf = _foundation()
    name = cf.CFStringCreateWithCString(None, key, 0x08000100)  # kCFStringEncodingUTF8
    if not name:
        raise OSError
    try:
        value = cf.CFDictionaryGetValue(session, name)
        if not value:
            return None
        if value == ct.c_void_p.in_dll(cf, "kCFBooleanTrue").value:
            return True
        if value == ct.c_void_p.in_dll(cf, "kCFBooleanFalse").value:
            return False
        raise ValueError("Unexpected session flag")
    finally:
        cf.CFRelease(name)


def require_unlocked() -> None:
    """Reject switched users, non-GUI callers and incomplete session information."""
    try:
        cf = _foundation()
        session = _graphics().CGSessionCopyCurrentDictionary()
        if session:
            try:
                # Quartz normally omits the lock flag on an unlocked desktop.
                if (
                    os.stat("/dev/console").st_uid == os.getuid()
                    and _session_flag(session, b"kCGSSessionOnConsoleKey") is True
                    and _session_flag(session, b"kCGSessionLoginDoneKey") is True
                    and _session_flag(session, b"CGSSessionScreenIsLocked") is not True
                ):
                    return
            finally:
                cf.CFRelease(session)
    except (AttributeError, OSError, ValueError):
        pass
    raise DesktopError("I couldn't verify an unlocked Mac desktop. No changes made.")


def _internal_display() -> int:
    graphics = _graphics()
    displays = (ct.c_uint32 * 16)()
    count = ct.c_uint32()
    if graphics.CGGetActiveDisplayList(len(displays), displays, ct.byref(count)):
        raise OSError
    internal = [d for d in displays[: count.value] if graphics.CGDisplayIsBuiltin(d)]
    if len(internal) != 1:
        raise OSError
    return internal[0]


@cache
def _display_services() -> ct.CDLL:
    services = ct.CDLL(_DISPLAYS)
    services.DisplayServicesGetBrightness.argtypes = [
        ct.c_uint32,
        ct.POINTER(ct.c_float),
    ]
    services.DisplayServicesSetBrightness.argtypes = [ct.c_uint32, ct.c_float]
    return services


def brightness(percent: int | None = None) -> int:
    """Only use DisplayServices when the hardware and both symbols are available."""
    try:
        screen = _internal_display()
        services = _display_services()
        current = ct.c_float(-1)
        if services.DisplayServicesGetBrightness(screen, ct.byref(current)):
            raise OSError
        if not 0 <= current.value <= 1:
            raise OSError
        if percent is None:
            return round(100 * current.value)
        if services.DisplayServicesSetBrightness(screen, percent / 100):
            raise OSError
        return percent
    except (AttributeError, OSError, ValueError):
        raise DesktopError(
            "Brightness control is unavailable on this Mac display."
        ) from None

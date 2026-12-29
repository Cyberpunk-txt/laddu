"""Local macOS data, subprocess paths and privacy hints."""

import os
from pathlib import Path

_SYSTEM_PATH = "/usr/bin:/bin:/usr/sbin:/sbin"
_OLLAMA = (
    "/Applications/Ollama.app/Contents/Resources/ollama",
    "/opt/homebrew/bin/ollama",
    "/usr/local/bin/ollama",
)
MICROPHONE_HINT = (
    "Allow access for the launching app in "
    "System Settings > Privacy & Security > Microphone."
)


def local_data() -> Path:
    return Path.home() / "Library" / "Application Support"


def ollama_executable() -> str:
    for location in _OLLAMA:
        if Path(location).is_file() and os.access(location, os.X_OK):
            return location
    raise FileNotFoundError("Ollama unavailable")


def environment() -> dict[str, str]:
    """Only pass the system search path and the current user's runtime locations."""
    allowed = ("HOME", "USER", "LOGNAME", "LANG", "TMPDIR", "__CF_USER_TEXT_ENCODING")
    return {
        "PATH": _SYSTEM_PATH,
        **{k: os.environ[k] for k in allowed if k in os.environ},
    }

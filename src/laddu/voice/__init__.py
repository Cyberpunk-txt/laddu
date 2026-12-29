"""Optional offline voice input and output."""

import sys

SAMPLE_RATE = 16_000


def input_error(message: str) -> str:
    """Give the same microphone guidance for CLI and GUI capture failures."""
    if sys.platform == "darwin":
        from laddu.platforms.macos_runtime import MICROPHONE_HINT

        return f"{message} {MICROPHONE_HINT}"
    return message

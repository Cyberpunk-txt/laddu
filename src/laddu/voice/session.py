"""Bounded foreground operations for transcription and playback."""

import os
import subprocess
import sys
from importlib.util import find_spec

from laddu.core.command_router import MAX_COMMAND_LENGTH
from laddu.voice import input_error
from laddu.voice.models import models_ready

RECORD_SECONDS = 4


class VoiceError(Exception):
    """A safe, actionable diagnostic for the terminal."""


def check_setup() -> None:
    """Check for local assets without importing any native libraries."""
    if any(
        find_spec(name) is None
        for name in ("numpy", "sounddevice", "pywhispercpp", "sherpa_onnx")
    ):
        raise VoiceError("Install speech dependencies with 'uv sync --extra voice'.")
    if not models_ready():
        if getattr(sys, "frozen", False):
            raise VoiceError("Install local models with 'laddu --install-voice'.")
        raise VoiceError(
            "Run 'uv run python -m laddu.voice.models' in the project root."
        )


def worker_environment() -> dict[str, str]:
    """Limit native threads and remove provider credentials for both front ends."""
    env = {**os.environ, "OPENBLAS_NUM_THREADS": "1", "OMP_NUM_THREADS": "1"}
    return {k: v for k, v in env.items() if k.upper() != "OPENAI_API_KEY"}


def _run(action: str, *args: str, payload: bytes = b"", timeout: int) -> str:
    """Keep private text off the command line and silence native diagnostics."""
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-m", "laddu.voice.worker", action, *args],
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=timeout,
            check=True,
            env=worker_environment(),
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    except subprocess.TimeoutExpired:
        message = "Audio operation timed out. Check your audio devices."
        if action == "listen":
            message = input_error(message)
        raise VoiceError(message) from None
    except (OSError, subprocess.CalledProcessError):
        if action in ("listen", "transcribe"):
            message = (
                "Could not recognize speech. Check your microphone, "
                "PortAudio and Whisper model."
            )
            if action == "listen":
                message = input_error(message)
            raise VoiceError(message) from None
        raise VoiceError(
            "Could not speak. Check your speakers, PortAudio and Sherpa-ONNX model."
        ) from None
    return result.stdout.decode(errors="replace").strip()


def listen(audio: bytes | None = None) -> str:
    """Recognize a captured utterance or record one push-to-talk command."""
    if audio is None:
        command = _run("listen", str(RECORD_SECONDS), timeout=RECORD_SECONDS + 12)
    else:
        command = _run("transcribe", payload=audio, timeout=12)
    return validate_transcript(command)


def validate_transcript(command: str) -> str:
    """Reject unclear, oversized or non-printable transcripts before routing."""
    if not command or not command.isprintable() or len(command) > MAX_COMMAND_LENGTH:
        raise VoiceError(input_error("No clear command heard. Please try again."))
    return command


def spoken_text(text: str) -> str:
    """Read the reply aloud, omitting redundant aliases in the help listing."""
    if "\n" in text:
        heading, *commands = text.splitlines()
        phrases = [line.split(" / ")[0].strip() for line in commands]
        text = f"{heading} {', '.join(phrases)}."
    return text


def speak(text: str) -> None:
    _run("speak", payload=spoken_text(text).encode(), timeout=45)

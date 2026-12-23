"""Perform a single audio operation, then release all native resources."""

import sys

import numpy as np

from laddu.voice import SAMPLE_RATE
from laddu.voice.engines import synthesize, transcribe


def listen(seconds: int) -> str:
    """Close the microphone before loading the recognizer."""
    import sounddevice as sd

    frames = sd.rec(
        seconds * SAMPLE_RATE,
        samplerate=SAMPLE_RATE,
        channels=1,
        dtype="float32",
        blocking=True,
    )
    return transcribe(frames[:, 0])


def speak(text: str) -> None:
    """Wait for playback to finish before allowing another recording."""
    import sounddevice as sd

    sd.check_output_settings(channels=1, samplerate=SAMPLE_RATE, dtype="float32")
    samples, rate = synthesize(text)
    sd.play(samples, samplerate=rate, blocking=True)


if __name__ == "__main__":
    action = sys.argv[1]
    if action == "listen":
        sys.stdout.buffer.write(listen(int(sys.argv[2])).encode())
    elif action == "transcribe":
        samples = np.frombuffer(sys.stdin.buffer.read(), dtype=np.float32)
        # VAD trims silence. Pad short commands for Whisper's audio window.
        padded = np.pad(samples, (SAMPLE_RATE // 4, SAMPLE_RATE))
        sys.stdout.buffer.write(transcribe(padded).encode())
    elif action == "speak":
        speak(sys.stdin.buffer.read().decode())
    else:
        raise SystemExit(2)

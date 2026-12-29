"""Perform a single audio operation, then release all native resources."""

import sys

from laddu.voice import SAMPLE_RATE


def listen(seconds: int) -> str:
    """Close the microphone before loading the recognizer."""
    import sounddevice as sd

    from laddu.voice.engines import transcribe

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

    from laddu.voice.engines import synthesize

    sd.check_output_settings(channels=1, samplerate=SAMPLE_RATE, dtype="float32")
    samples, rate = synthesize(text)
    sd.play(samples, samplerate=rate, blocking=True)


def main(action: str, *args: str) -> None:
    if action == "wake":
        # Keep PCM separate from status notifications and native diagnostics.
        from laddu.voice.wake import WakeListener

        audio = WakeListener("Hey Laddu").capture(
            lambda state: print(state, file=sys.stderr, flush=True)
        )
        sys.stdout.buffer.write(audio)
    elif action == "listen":
        sys.stdout.buffer.write(listen(int(args[0])).encode())
    elif action == "transcribe":
        import numpy as np

        from laddu.voice.engines import transcribe

        samples = np.frombuffer(sys.stdin.buffer.read(), dtype=np.float32)
        # VAD trims silence. Pad short commands for Whisper's audio window.
        padded = np.pad(samples, (SAMPLE_RATE // 4, SAMPLE_RATE))
        sys.stdout.buffer.write(transcribe(padded).encode())
    elif action == "speak":
        speak(sys.stdin.buffer.read().decode())
    else:
        raise SystemExit(2)


if __name__ == "__main__":
    main(*sys.argv[1:])

"""Foreground wake detection and single-command capture at 16 kHz."""

import sys
from collections import deque
from collections.abc import Callable
from pathlib import Path

from laddu.voice import SAMPLE_RATE, input_error
from laddu.voice.models import KWS_FILES, VAD, wake_models_ready

FRAME = 512  # Silero expects 32 ms windows.
HISTORY = 18  # Preserve the beginning of speech while Silero confirms it.
QUIET_FRAMES = 32
WAIT_FRAMES = 5 * SAMPLE_RATE // FRAME
COMMAND_FRAMES = 8 * SAMPLE_RATE // FRAME
KEYWORDS = Path(__file__).with_name("keywords.txt")


class WakeError(Exception):
    """Listening must stop until device or model setup is corrected."""


class WakeListener:
    """Keep only the two small single-threaded detectors between commands."""

    def __init__(self, phrase: str) -> None:
        if " ".join(phrase.casefold().split()) != "hey laddu":
            raise WakeError("The bundled keywords require WAKE_WORD=Hey Laddu.")
        if not wake_models_ready() or not KEYWORDS.is_file():
            if getattr(sys, "frozen", False):
                raise WakeError("Install wake models with 'laddu --install-voice'.")
            raise WakeError(
                "Run 'uv run --extra voice python -m laddu.voice.models --wake'."
            )
        try:
            self._load_models()
        except (ImportError, OSError, RuntimeError, ValueError):
            raise WakeError("Could not load the local wake models.") from None

    def _load_models(self) -> None:
        import sherpa_onnx as sherpa

        self.kws = sherpa.KeywordSpotter(
            **{name: str(path) for name, path in KWS_FILES.items()},
            keywords_file=str(KEYWORDS),
            num_threads=1,
            provider="cpu",
            # A weaker boost lets competing pronunciations survive the beam.
            # Lowering the threshold alone also admitted "Hey laptop" in trials.
            keywords_score=1.25,
            keywords_threshold=0.08,
            max_active_paths=24,
        )
        config = sherpa.VadModelConfig(
            silero_vad=sherpa.SileroVadModelConfig(
                model=str(VAD),
                min_silence_duration=0.48,
                min_speech_duration=0.128,
                # Leave the command deadline in control of discarding long input.
                max_speech_duration=9.0,
                window_size=FRAME,
            ),
            sample_rate=SAMPLE_RATE,
            num_threads=1,
            provider="cpu",
        )
        self.vad = sherpa.VoiceActivityDetector(config, buffer_size_in_seconds=10)

    def _wait(self, read: Callable[[], memoryview]) -> None:
        """Run keyword decoding only during speech, with bounded pre-roll."""
        self.vad.reset()
        history = deque(maxlen=HISTORY)
        stream = None
        quiet = 0
        while True:
            frame = read()
            history.append(frame)
            # Stop running Silero through extended near-silence. Keep feeding
            # the trailing silence until any active utterance has ended.
            if max(frame) < 0.002 and min(frame) > -0.002:
                if quiet >= QUIET_FRAMES and stream is None:
                    continue
                quiet += 1
            else:
                quiet = 0
            self.vad.accept_waveform(frame)
            ended = not self.vad.empty()
            if ended:
                self.vad.pop()
            if stream is None:
                if not self.vad.is_speech_detected():
                    continue
                stream = self.kws.create_stream()
                for previous in history:
                    stream.accept_waveform(SAMPLE_RATE, previous)
            else:
                stream.accept_waveform(SAMPLE_RATE, frame)
            if ended:
                # Flush the final encoder chunk without waiting for more speech.
                stream.accept_waveform(SAMPLE_RATE, [0.0] * (SAMPLE_RATE // 2))
            while self.kws.is_ready(stream):
                self.kws.decode_stream(stream)
                if self.kws.get_result(stream):
                    self.kws.reset_stream(stream)
                    return
            if ended:
                stream = None

    def _command(self, read: Callable[[], memoryview]) -> bytes | None:
        """Discard the wake phrase, then take just the next complete utterance."""
        self.vad.reset()
        # Silero's segment start can omit initial consonants. Retain a short
        # history starting strictly after the trigger, including trailing silence.
        history = deque(maxlen=HISTORY)
        for _ in range(WAIT_FRAMES):
            frame = read()
            history.append(frame)
            self.vad.accept_waveform(frame)
            if self.vad.is_speech_detected():
                break
        else:
            return None
        audio = bytearray().join(history)
        for _ in range(COMMAND_FRAMES):
            frame = read()
            audio.extend(frame.cast("B"))
            self.vad.accept_waveform(frame)
            if not self.vad.empty():
                self.vad.pop()
                return bytes(audio)
        return None

    def capture(self, status: Callable[[str], None] | None = None) -> bytes:
        """Block on device reads and close the stream before transcription."""
        try:
            import sounddevice as sd
        except (ImportError, OSError):
            raise WakeError(
                "Check the sounddevice and PortAudio installation."
            ) from None

        try:
            with sd.RawInputStream(
                samplerate=SAMPLE_RATE, channels=1, dtype="float32"
            ) as mic:

                def read() -> memoryview:
                    data, overflow = mic.read(FRAME)
                    if overflow:
                        raise WakeError("Microphone input overflowed.")
                    return memoryview(data).cast("f")

                return self._listen(read, status)
        except (sd.PortAudioError, OSError, RuntimeError, ValueError):
            raise WakeError(
                input_error("Check the default microphone and PortAudio.")
            ) from None

    def _listen(
        self,
        read: Callable[[], memoryview],
        status: Callable[[str], None] | None = None,
    ) -> bytes:
        while True:
            if status:
                status("waiting")
            else:
                print('Listening for "Hey Laddu"... (Ctrl+C to stop)', flush=True)
            self._wait(read)
            if status:
                status("recording")
            else:
                print("Listening for your command...", flush=True)
            audio = self._command(read)
            if audio:
                return audio
            if not status:
                print("No complete command heard.")

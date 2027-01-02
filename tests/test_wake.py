"""Wake-mode tests without a physical microphone, speaker or network."""

import io
import sys
from functools import partial
from pathlib import Path
from unittest.mock import MagicMock, Mock

import pytest

from laddu.core.config import Settings
from laddu.main import main
from laddu.voice import models, session, wake


@pytest.fixture
def detector(monkeypatch: pytest.MonkeyPatch) -> wake.WakeListener:
    """Use deterministic model responses for state and timeout tests."""
    monkeypatch.setattr(wake, "wake_models_ready", lambda: True)
    monkeypatch.setattr(wake.WakeListener, "_load_models", lambda self: None)
    listener = wake.WakeListener("Hey Laddu")
    listener.kws = Mock()
    listener.vad = Mock()
    listener.vad.empty.return_value = True
    listener.vad.is_speech_detected.return_value = False
    return listener


def frame() -> memoryview:
    return memoryview(bytes(4 * wake.FRAME)).cast("f")


def test_requires_local_wake_files(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.chdir(tmp_path)
    with pytest.raises(wake.WakeError, match="models --wake"):
        wake.WakeListener("Hey Laddu")
    with pytest.raises(wake.WakeError, match="WAKE_WORD"):
        wake.WakeListener("another phrase")


def test_quiet_frames_skip_keyword_inference(detector: wake.WakeListener) -> None:
    frames = iter([frame()] * 200)
    with pytest.raises(StopIteration):
        detector._wait(frames.__next__)
    detector.kws.create_stream.assert_not_called()
    assert 0 < detector.vad.accept_waveform.call_count < 200


def test_keyword_reset_then_only_command_audio(detector: wake.WakeListener) -> None:
    detector.vad.is_speech_detected.side_effect = [False, True, False, True]
    detector.vad.empty.side_effect = [True, True, False]
    detector.kws.is_ready.return_value = True
    detector.kws.get_result.return_value = "HEY_LADDU"
    frames = [memoryview(bytes([i]) * (4 * wake.FRAME)).cast("f") for i in range(5)]
    audio = detector._listen(iter(frames).__next__)
    assert audio == b"".join(frames[2:])
    detector.kws.reset_stream.assert_called_once_with(
        detector.kws.create_stream.return_value
    )
    assert detector.vad.reset.call_count == 2


@pytest.mark.parametrize("talking", [True, False])
def test_command_capture_has_a_deadline(
    detector: wake.WakeListener, talking: bool
) -> None:
    detector.vad.is_speech_detected.return_value = talking
    read = Mock(return_value=frame())
    assert detector._command(read) is None
    assert read.call_count == (wake.COMMAND_FRAMES + 1 if talking else wake.WAIT_FRAMES)


def test_rearms_on_timeout(detector: wake.WakeListener) -> None:
    detector._wait = Mock()
    detector._command = Mock(side_effect=[None, b"next command"])
    assert detector._listen(frame) == b"next command"
    assert detector._wait.call_count == 2


def test_mic_closes_on_interruption(
    detector: wake.WakeListener, monkeypatch: pytest.MonkeyPatch
) -> None:
    sd = MagicMock()
    sd.PortAudioError = RuntimeError
    monkeypatch.setitem(sys.modules, "sounddevice", sd)
    stream = sd.RawInputStream.return_value
    stream.__enter__.return_value.read.side_effect = KeyboardInterrupt
    with pytest.raises(KeyboardInterrupt):
        detector.capture()
    stream.__exit__.assert_called_once()


def test_voice_worker_receives_pcm_via_pipe(monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock(return_value=Mock(stdout=b"Hello!"))
    monkeypatch.setattr(session.subprocess, "run", run)
    assert session.listen(b"audio") == "Hello!"
    args, kwargs = run.call_args
    assert args[0][-1] == "transcribe"
    assert kwargs["input"] == b"audio"
    assert kwargs["timeout"] > 0


@pytest.fixture
def wake_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mock:
    monkeypatch.chdir(tmp_path)
    for field in Settings.model_fields:
        monkeypatch.delenv(field, raising=False)
        monkeypatch.delenv(field.upper(), raising=False)
    listener = Mock()
    monkeypatch.setattr("laddu.main.WakeListener", Mock(return_value=listener))
    monkeypatch.setattr(session, "check_setup", lambda: None)
    monkeypatch.setattr(
        session, "speak", lambda text: pytest.fail("unexpected playback")
    )
    monkeypatch.setattr(
        session, "listen", lambda audio: pytest.fail("unexpected audio")
    )
    return listener


def test_wake_turns_and_spoken_exit(
    wake_cli: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    events = []

    def capture() -> bytes:
        events.append("capture")
        return b"pcm"

    wake_cli.capture.side_effect = capture
    monkeypatch.setattr(session, "listen", Mock(side_effect=["Hello!", "Quit."]))
    monkeypatch.setattr(session, "speak", events.append)
    assert main(["--wake"]) == 0
    assert events == ["capture", "Hello, Saurabh!", "capture", "Goodbye, Saurabh!"]


def test_wake_failure_returns_to_keyboard(
    wake_cli: Mock, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    wake_cli.capture.side_effect = wake.WakeError("Mic unavailable.")
    monkeypatch.setattr(sys, "stdin", io.StringIO("exit\n"))
    assert main(["--wake"]) == 0
    output = capsys.readouterr()
    assert "Using text mode" in output.err
    assert output.out.count("Goodbye") == 1


def test_interrupt_while_waiting(
    wake_cli: Mock, capsys: pytest.CaptureFixture[str]
) -> None:
    wake_cli.capture.side_effect = KeyboardInterrupt
    assert main(["--wake"]) == 0
    assert capsys.readouterr().out.count("Goodbye") == 1


@pytest.mark.skipif(
    not (models.models_ready() and models.wake_models_ready()),
    reason="Local speech and wake models not installed",
)
def test_real_wake_and_transcription(monkeypatch: pytest.MonkeyPatch) -> None:
    """Pass an unrelated utterance, wake phrase and command through both detectors."""
    np = pytest.importorskip("numpy")
    pytest.importorskip("pywhispercpp")
    sherpa = pytest.importorskip("sherpa_onnx", exc_type=ModuleNotFoundError)
    from laddu.voice.engines import synthesize

    detector = wake.WakeListener("Hey Laddu")
    # Remove random duration and pronunciation noise only in the test fixture.
    monkeypatch.setattr(
        sherpa,
        "OfflineTtsVitsModelConfig",
        partial(sherpa.OfflineTtsVitsModelConfig, noise_scale=0, noise_scale_w=0),
    )
    phrase, rate = synthesize("Hey Laddu!")
    near_miss, _ = synthesize("Hey laptop.")
    question, _ = synthesize("What time is it?")
    silence = np.zeros(rate, dtype=np.float32)

    def frames(*parts):
        audio = np.concatenate(parts)
        return iter(
            memoryview(audio[i : i + wake.FRAME])
            for i in range(0, len(audio) - wake.FRAME + 1, wake.FRAME)
        )

    negative = frames(silence, near_miss, silence, question, silence)
    with pytest.raises(StopIteration):
        detector._wait(negative.__next__)

    # Previous keyword boosting accepted these even without the full greeting.
    for text in ("Hey ladder.", "Hey, let us go.", "Laddu."):
        other, _ = synthesize(text)
        negative = frames(silence[: int(rate * 0.7)], other, silence)
        with pytest.raises(StopIteration):
            detector._wait(negative.__next__)

    # A slightly faster, higher-pitched greeting used to miss the wake word.
    faster = np.interp(
        np.arange(0, len(phrase), 1.05), np.arange(len(phrase)), phrase
    ).astype(np.float32)
    detector._wait(frames(silence[: int(rate * 0.7)], faster, silence).__next__)
    chunks = frames(silence, question, silence, phrase, silence, question, silence)
    detector._wait(chunks.__next__)
    command = detector._command(chunks.__next__)
    assert command
    assert session.listen(command).casefold().rstrip(".?!") == "what time is it"

"""Optional voice-extra tests, including a local, in-memory model round trip."""

import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from laddu.voice import models


def test_record_and_play(monkeypatch: pytest.MonkeyPatch) -> None:
    np = pytest.importorskip("numpy")
    from laddu.voice import engines, worker

    device = Mock()
    monkeypatch.setitem(sys.modules, "sounddevice", device)
    device.rec.return_value = np.zeros((64000, 1), dtype=np.float32)
    assert worker.listen(4) == ""
    device.rec.assert_called_once_with(
        64000, samplerate=16000, channels=1, dtype="float32", blocking=True
    )
    samples = np.ones(500, dtype=np.float32)
    monkeypatch.setattr(engines, "synthesize", lambda text: (samples, 16000))
    worker.speak("hello")
    device.play.assert_called_once_with(samples, samplerate=16000, blocking=True)


def test_no_implicit_download(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    np = pytest.importorskip("numpy")
    from laddu.voice.engines import transcribe

    monkeypatch.chdir(tmp_path)
    with pytest.raises(FileNotFoundError):
        transcribe(np.ones(16000, dtype=np.float32))


@pytest.mark.parametrize("trimmed", [False, True])
def test_noisy_command_measures_contrast_before_padding(
    monkeypatch: pytest.MonkeyPatch, trimmed: bool
) -> None:
    np = pytest.importorskip("numpy")
    from laddu.voice import engines

    model = Mock()
    model.return_value.transcribe.return_value = [Mock(text="Cancel.")]
    monkeypatch.setitem(sys.modules, "pywhispercpp.model", Mock(Model=model))
    monkeypatch.setattr(engines, "WHISPER", Path(__file__))
    rate = engines.SAMPLE_RATE
    samples = np.full(2 * rate + 1, 0.01, dtype=np.float32)
    samples[rate // 2 : rate] *= 3
    samples[0] = 0.8  # A single click should not dominate the contrast estimate.
    assert engines.transcribe(samples, vad_trimmed=trimmed) == "Cancel."
    model.assert_called_once()
    assert model.call_args.kwargs["audio_ctx"] == 512
    assert model.call_args.kwargs["initial_prompt"]
    decode = model.return_value.transcribe
    decode.assert_called_once()
    expected = np.pad(samples, (rate // 4, rate)) if trimmed else samples
    np.testing.assert_array_equal(decode.call_args.args[0], expected)


@pytest.mark.parametrize(
    ("floor", "peak", "seconds"),
    [(0, 0.05, 4), (0.01, 0.1, 2), (0.01, 0.01, 4), (0.01, 0.03, 8)],
)
def test_clean_steady_or_long_input_keeps_full_context(
    floor: float, peak: float, seconds: int
) -> None:
    np = pytest.importorskip("numpy")
    from laddu.voice import engines

    samples = np.full(engines.SAMPLE_RATE * seconds, floor, dtype=np.float32)
    samples[: samples.size // 3] = peak
    assert not engines._noisy_command(samples)


@pytest.mark.skipif(
    not models.models_ready(), reason="Local voice models not installed"
)
def test_local_speech_round_trip() -> None:
    np = pytest.importorskip("numpy")
    pytest.importorskip("pywhispercpp")
    pytest.importorskip("sherpa_onnx", exc_type=ModuleNotFoundError)
    from laddu.voice.engines import SAMPLE_RATE, synthesize, transcribe

    audio, rate = synthesize("What time is it?")
    assert rate == SAMPLE_RATE
    assert np.isfinite(audio).all() and np.max(np.abs(audio)) > 0.005
    recording = np.pad(audio, (rate // 2, rate * 2))
    assert transcribe(recording).casefold().rstrip(".?!") == "what time is it"

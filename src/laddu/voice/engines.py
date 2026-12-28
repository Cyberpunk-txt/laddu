"""CPU-only inference on short, mono, 16 kHz float32 recordings."""

import numpy as np
from numpy.typing import NDArray

from laddu.platforms.base import inference_threads
from laddu.voice import SAMPLE_RATE as SAMPLE_RATE
from laddu.voice.models import VOICE, WHISPER


def transcribe(samples: NDArray[np.float32]) -> str:
    """Ignore near-silence and decode one English command with whisper.cpp."""
    if not samples.size or np.max(np.abs(samples)) < 0.005:
        return ""
    if not WHISPER.is_file():
        # pywhispercpp can try to download a model when given a missing path.
        raise FileNotFoundError("Missing local Whisper model")

    from pywhispercpp.model import Model

    model = Model(
        str(WHISPER.resolve()),
        context_params={"use_gpu": False},
        n_threads=inference_threads(),
        language="en",
        print_progress=False,
        no_timestamps=True,
        single_segment=True,
        suppress_non_speech_tokens=True,
        max_tokens=48,
        temperature_inc=0.0,
        redirect_whispercpp_logs_to=None,
    )
    return " ".join(s.text.strip() for s in model.transcribe(samples)).strip()


def synthesize(text: str) -> tuple[NDArray[np.float32], int]:
    """Render a reply locally with Sherpa-ONNX's quantized Lessac voice."""
    import sherpa_onnx as sherpa

    vits = sherpa.OfflineTtsVitsModelConfig(
        model=str(VOICE / "en_US-lessac-low.onnx"),
        tokens=str(VOICE / "tokens.txt"),
        data_dir=str(VOICE / "espeak-ng-data"),
    )
    model = sherpa.OfflineTtsModelConfig(vits=vits, num_threads=2, provider="cpu")
    config = sherpa.OfflineTtsConfig(model=model, max_num_sentences=1)
    if not config.validate():
        raise ValueError("Invalid voice model")
    audio = sherpa.OfflineTts(config).generate(text)
    samples = np.asarray(audio.samples, dtype=np.float32)
    if not samples.size:
        raise ValueError("No audio generated")
    return samples, audio.sample_rate

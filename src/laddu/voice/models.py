"""Explicit, one-time setup of local English speech and wake models."""

from pathlib import Path

ROOT = Path(".models")
WHISPER = ROOT / "ggml-tiny.en-q5_1.bin"
VOICE = ROOT / "vits-piper-en_US-lessac-low-int8"
WHISPER_SHA256 = "c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b"
VOICE_SHA256 = "af63fbe60d8bdcfccdee61ba057304a11dfc077145da383d4d351ec3c594d5e2"
KWS = ROOT / "sherpa-onnx-kws-zipformer-gigaspeech-3.3M-2024-01-01"
KWS_SHA256 = "f170013b4716e41b62b9bfd809687c207cef798ef9bc6534d524e17af9b6561a"
VAD = ROOT / "silero_vad.int8.onnx"
VAD_SHA256 = "c36d490aff5ab924ca6c7aeec4d8f6bd3d22db6fa17611b9c5b17eae58ac3a20"
RELEASES = "https://github.com/k2-fsa/sherpa-onnx/releases/download"
KWS_FILES = {
    name: KWS / f"{name}-epoch-12-avg-2-chunk-16-left-64.int8.onnx"
    for name in ("encoder", "decoder", "joiner")
}
KWS_FILES["tokens"] = KWS / "tokens.txt"


def wake_models_ready() -> bool:
    """Wake mode needs the quantized keyword network and Silero VAD."""
    return VAD.is_file() and all(path.is_file() for path in KWS_FILES.values())


def models_ready() -> bool:
    """Check that both models and the phoneme data are available locally."""
    return (
        WHISPER.is_file()
        and (VOICE / "en_US-lessac-low.onnx").is_file()
        and (VOICE / "tokens.txt").is_file()
        and (VOICE / "espeak-ng-data" / "phondata").is_file()
    )


def download(url: str, path: Path, expected: str) -> None:
    """Stream to a staging directory and verify before use."""
    import hashlib
    from urllib.request import urlopen

    print(f"Downloading {path.name}", flush=True)
    digest = hashlib.sha256()
    with urlopen(url, timeout=60) as response, path.open("wb") as output:
        while chunk := response.read(256 * 1024):
            digest.update(chunk)
            output.write(chunk)
    if digest.hexdigest() != expected:
        raise ValueError(f"Checksum mismatch for {path.name}")


def _install_wake(stage: Path) -> None:
    import tarfile

    if not VAD.exists():
        download(f"{RELEASES}/asr-models/{VAD.name}", stage / VAD.name, VAD_SHA256)
        (stage / VAD.name).rename(VAD)
    if not KWS.exists():
        archive = stage / f"{KWS.name}.tar.bz2"
        download(f"{RELEASES}/kws-models/{archive.name}", archive, KWS_SHA256)
        with tarfile.open(archive, "r:bz2") as files:
            for path in KWS_FILES.values():
                files.extract(path.relative_to(ROOT).as_posix(), stage, filter="data")
        (stage / KWS.name).rename(KWS)
    if not wake_models_ready():
        raise ValueError("Incomplete wake models. Move the damaged models and retry.")


def install(*, wake: bool = False) -> None:
    """Stage each model on the destination filesystem for atomic installation."""
    import tarfile
    from tempfile import TemporaryDirectory

    ROOT.mkdir(exist_ok=True)
    with TemporaryDirectory(dir=ROOT) as directory:
        stage = Path(directory)
        if not WHISPER.exists():
            download(
                "https://huggingface.co/ggerganov/whisper.cpp/resolve/main/"
                f"{WHISPER.name}",
                stage / WHISPER.name,
                WHISPER_SHA256,
            )
            (stage / WHISPER.name).rename(WHISPER)
        if not VOICE.exists():
            archive = stage / f"{VOICE.name}.tar.bz2"
            download(
                f"{RELEASES}/tts-models/{archive.name}",
                archive,
                VOICE_SHA256,
            )
            with tarfile.open(archive, "r:bz2") as files:
                files.extractall(stage, filter="data")
            (stage / VOICE.name).rename(VOICE)
        if wake:
            _install_wake(stage)
    if not models_ready():
        raise ValueError("Incomplete models. Move .models aside and retry setup.")


def main(args: list[str] | None = None) -> None:
    import argparse
    from http.client import HTTPException
    from tarfile import TarError

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--wake", action="store_true", help="also install KWS and VAD")
    try:
        install(wake=parser.parse_args(args).wake)
    except (HTTPException, OSError, TarError, ValueError) as error:
        raise SystemExit(f"Speech model setup failed. {error}") from None
    print("Speech models installed in .models/")


if __name__ == "__main__":
    main()

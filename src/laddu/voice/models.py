"""Explicit, one-time setup of the two local English speech models."""

from pathlib import Path

ROOT = Path(".models")
WHISPER = ROOT / "ggml-tiny.en-q5_1.bin"
VOICE = ROOT / "vits-piper-en_US-lessac-low-int8"
WHISPER_SHA256 = "c77c5766f1cef09b6b7d47f21b546cbddd4157886b3b5d6d4f709e91e66c7c2b"
VOICE_SHA256 = "af63fbe60d8bdcfccdee61ba057304a11dfc077145da383d4d351ec3c594d5e2"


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


def install() -> None:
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
                "https://github.com/k2-fsa/sherpa-onnx/releases/download/"
                f"tts-models/{archive.name}",
                archive,
                VOICE_SHA256,
            )
            with tarfile.open(archive, "r:bz2") as files:
                files.extractall(stage, filter="data")
            (stage / VOICE.name).rename(VOICE)
    if not models_ready():
        raise ValueError("Incomplete models. Move .models aside and retry setup.")


if __name__ == "__main__":
    from http.client import HTTPException
    from tarfile import TarError

    try:
        install()
    except (HTTPException, OSError, TarError, ValueError) as error:
        raise SystemExit(f"Speech model setup failed. {error}") from None
    print("Speech models installed in .models/")

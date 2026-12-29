"""PyInstaller console entry point. Dispatch only Laddu's fixed child commands."""

import os
import sys
from pathlib import Path


def _browser_environment() -> None:
    from laddu.browser.session import _environment

    env = _environment()
    # The frozen Playwright default points inside the private driver package.
    env["PLAYWRIGHT_BROWSERS_PATH"] = str(Path.cwd() / ".browsers")
    os.environ.clear()
    os.environ.update(env)


def _check() -> None:
    """Exercise bundled assets, native imports and workers offline without devices."""
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    from playwright.sync_api import sync_playwright
    from PySide6.QtGui import QPixmap
    from PySide6.QtWidgets import QApplication
    from pywhispercpp.model import Model
    from sherpa_onnx import KeywordSpotter
    from sounddevice import get_portaudio_version

    from laddu.core.assistant import Assistant
    from laddu.core.config import Settings
    from laddu.gui.art import MASCOT
    from laddu.gui.window import Window
    from laddu.platforms.desktop import backend
    from laddu.platforms.launch import system_libraries
    from laddu.voice import models, session, wake

    backend()
    if sys.platform == "win32":
        from comtypes.client import CreateObject
        from pycaw.pycaw import AudioUtilities

        if not callable(CreateObject) or not callable(AudioUtilities.GetSpeakers):
            raise RuntimeError("Windows device support unavailable")
    elif sys.platform == "darwin":
        from laddu.platforms import macos_native

        macos_native._graphics()
        macos_native._foundation()

    app = QApplication(["laddu"])
    window = Window(
        Assistant(
            Settings(_env_file=None, offline=True, llm_provider="off"),
            memory_enabled=False,
        )
    )
    window.show()
    app.processEvents()
    if QPixmap(str(MASCOT)).isNull() or not wake.KEYWORDS.is_file():
        raise RuntimeError("Missing artwork or wake keywords")
    window.close()
    print(
        "GUI and voice libraries OK",
        Model.__name__,
        KeywordSpotter.__name__,
        get_portaudio_version()[0],
    )
    if models.models_ready():
        from laddu.voice.engines import synthesize

        audio, _ = synthesize("What time is it?")
        if (
            session.listen(audio.tobytes()).casefold().rstrip(".?!")
            != "what time is it"
        ):
            raise RuntimeError("Speech round trip failed")
        print("Speech round trip OK")
    if models.wake_models_ready():
        wake.WakeListener("Hey Laddu")
        print("Wake models OK")
    _browser_environment()
    with system_libraries(), sync_playwright() as api:
        if not api.chromium.executable_path:
            raise RuntimeError("Chromium driver unavailable")
    print("Playwright driver OK")


def dispatch(args: list[str]) -> int:
    """Mirror the existing subprocess argument lists without an interpreter."""
    match args:
        case ["-I", "-m", "laddu.voice.worker", action, *rest]:
            from laddu.voice.session import RECORD_SECONDS
            from laddu.voice.worker import main as audio

            if action == "listen" and rest == [str(RECORD_SECONDS)]:
                audio(action, *rest)
            elif action in ("transcribe", "speak", "wake") and not rest:
                audio(action)
            else:
                return 2
        case ["-I", "-m", "laddu.browser.worker"]:
            from laddu.browser.worker import run
            from laddu.platforms.launch import system_libraries

            _browser_environment()
            with system_libraries():
                run()
        case ["-I", "-m", "laddu.platforms.windows_devices", control, value] if (
            sys.platform == "win32"
        ):
            from laddu.platforms.windows_devices import operate

            operate(control, value)
        case ["--install-voice"]:
            from laddu.voice.models import main as setup

            setup(["--wake"])
        case ["--install-browser"]:
            from playwright.__main__ import main as install

            from laddu.platforms.launch import system_libraries

            _browser_environment()
            sys.argv[1:] = ["install", "--no-shell", "chromium"]
            with system_libraries():
                install()
        case ["--check"]:
            _check()
        case _:
            from laddu.main import main

            return main(args)
    return 0


if __name__ == "__main__":
    # Never read .env or speech models from an arbitrary launch directory.
    os.chdir(Path(sys.executable).resolve().parent)
    raise SystemExit(dispatch(sys.argv[1:]))

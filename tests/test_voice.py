"""Test voice mode without touching the host microphone, speakers or network."""

import io
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from laddu.core.config import Settings
from laddu.main import main
from laddu.voice import models, session


@pytest.fixture
def voice_cli(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
        monkeypatch.delenv(field, raising=False)
    monkeypatch.setattr(session, "check_setup", lambda: None)
    monkeypatch.setattr(session, "listen", lambda: pytest.fail("unexpected recording"))
    monkeypatch.setattr(session, "speak", lambda text: pytest.fail("unexpected audio"))


def test_text_mode_never_starts_audio(
    voice_cli: None, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(session, "check_setup", lambda: pytest.fail("voice check"))
    monkeypatch.setattr(sys, "stdin", io.StringIO("\nhello\nexit\n"))
    assert main([]) == 0


def test_voice_turns_and_spoken_exit(
    voice_cli: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("\nwhat is your name\n\n"))
    listen = Mock(side_effect=["Hello!", "Quit."])
    spoken: list[str] = []
    monkeypatch.setattr(session, "listen", listen)
    monkeypatch.setattr(session, "speak", spoken.append)
    assert main(["--voice"]) == 0
    assert listen.call_count == 2
    assert spoken == [
        "Hello, Saurabh!",
        "My name is Laddu. I am your personal AI assistant.",
        "Goodbye, Saurabh!",
    ]
    assert "Heard: Hello!" in capsys.readouterr().out


def test_voice_errors_leave_text_available(
    voice_cli: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("\nhello\nexit\n"))
    monkeypatch.setattr(
        session, "listen", Mock(side_effect=session.VoiceError("No mic"))
    )
    speak = Mock(side_effect=session.VoiceError("No speaker"))
    monkeypatch.setattr(session, "speak", speak)
    assert main(["--voice"]) == 0
    speak.assert_called_once_with("Hello, Saurabh!")
    output = capsys.readouterr()
    assert "No mic" in output.err and "No speaker" in output.err
    assert "Goodbye, Saurabh!" in output.out


def test_missing_setup_falls_back_to_text(
    voice_cli: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("hello\nquit\n"))
    monkeypatch.setattr(
        session, "check_setup", Mock(side_effect=session.VoiceError("Missing"))
    )
    assert main(["--voice"]) == 0
    output = capsys.readouterr()
    assert "Using text mode" in output.err
    assert "Hello, Saurabh!" in output.out


def test_interrupt_during_recording(
    voice_cli: None,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n"))
    monkeypatch.setattr(session, "listen", Mock(side_effect=KeyboardInterrupt))
    assert main(["--voice"]) == 0
    assert capsys.readouterr().out.count("Goodbye") == 1


def test_setup_diagnostics(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(session, "find_spec", lambda name: None)
    with pytest.raises(session.VoiceError, match="--extra voice"):
        session.check_setup()
    monkeypatch.setattr(session, "find_spec", lambda name: object())
    with pytest.raises(session.VoiceError, match="laddu.voice.models"):
        session.check_setup()


@pytest.mark.parametrize("invalid", [b"", b"  ", b"\x1b[2Jexit", b"a" * 257])
def test_unsafe_or_empty_transcript(
    monkeypatch: pytest.MonkeyPatch, invalid: bytes
) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(stdout=invalid)))
    with pytest.raises(session.VoiceError, match="No clear command"):
        session.listen()


@pytest.mark.parametrize(
    "error",
    [
        OSError("private"),
        subprocess.TimeoutExpired("private", 1),
        subprocess.CalledProcessError(1, "private"),
    ],
)
def test_worker_errors_do_not_expose_input(
    monkeypatch: pytest.MonkeyPatch,
    error: Exception,
) -> None:
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=error))
    with pytest.raises(session.VoiceError) as caught:
        session.speak("private")
    assert "private" not in str(caught.value)


def test_worker_uses_private_stdin_and_timeout(monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock(return_value=Mock(stdout=b""))
    monkeypatch.setattr(subprocess, "run", run)
    session.speak("Hello, private!")
    args, kwargs = run.call_args
    assert args[0] == [sys.executable, "-I", "-m", "laddu.voice.worker", "speak"]
    assert kwargs["input"] == b"Hello, private!"
    assert kwargs["timeout"] > 0
    assert kwargs["stderr"] == subprocess.DEVNULL
    assert not kwargs.get("shell")


def test_failed_checksum_leaves_no_model(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("urllib.request.urlopen", Mock(return_value=io.BytesIO(b"bad")))
    with pytest.raises(ValueError, match="Checksum"):
        models.install()
    assert not list(models.ROOT.iterdir())


def test_worker_caps_input(monkeypatch: pytest.MonkeyPatch) -> None:
    from laddu.voice import worker

    stream = io.BytesIO(b"x" * 100)
    monkeypatch.setattr(sys, "stdin", Mock(buffer=stream))
    with pytest.raises(SystemExit):
        worker._payload(8)
    assert stream.tell() == 9

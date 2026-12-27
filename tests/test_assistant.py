"""Exercise assistant behavior, configuration and the terminal boundary."""

import logging
from datetime import datetime
from pathlib import Path

import pytest

from laddu.core.assistant import Assistant, Reply
from laddu.core.config import Settings
from laddu.main import main, run_cli
from laddu.skills import system_info


@pytest.fixture(autouse=True)
def isolate_settings(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Never read the developer's local .env or depend on their preferences."""
    monkeypatch.chdir(tmp_path)
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
        monkeypatch.delenv(field, raising=False)


def test_defaults_and_welcome() -> None:
    settings = Settings()
    assert settings.model_dump() == {
        "assistant_name": "Laddu",
        "user_name": "Saurabh",
        "wake_word": "Hey Laddu",
        "log_level": "INFO",
        "debug": False,
        "llm_provider": "off",
        "openai_model": "gpt-6-luna",
    }
    assert Assistant(settings).welcome() == "Hello, Saurabh! How can I help you today?"


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("hello", "Hello, Saurabh!"),
        (" HI! ", "Hello, Saurabh!"),
        ("what is your name", "My name is Laddu. I am your personal AI assistant."),
        ("What's your name?", "My name is Laddu. I am your personal AI assistant."),
        ("what time is it", "It is 4:30 PM."),
        ("time", "It is 4:30 PM."),
        ("what is today's date", "Today is Tuesday, December 22, 2026."),
        ("WHAT’S TODAY’S DATE?", "Today is Tuesday, December 22, 2026."),
        ("date", "Today is Tuesday, December 22, 2026."),
    ],
)
def test_conversation(text: str, expected: str) -> None:
    assistant = Assistant(Settings(), clock=lambda: datetime(2026, 12, 22, 16, 30))
    assert assistant.respond(text) == Reply(expected)


def test_clock_is_read_for_each_query() -> None:
    times = iter(
        [
            datetime(2026, 1, 1, 12, 5),
            datetime(2026, 1, 2, 0, 1),
            datetime(2026, 1, 2),
        ]
    )
    assistant = Assistant(Settings(), clock=times.__next__)
    assert assistant.respond("time").text == "It is 12:05 PM."
    assert assistant.respond("time").text == "It is 12:01 AM."
    assert assistant.respond("date").text == "Today is Friday, January 2, 2026."


@pytest.mark.parametrize("command", ["EXIT", "quit"])
def test_exit(command: str) -> None:
    assert Assistant(Settings()).respond(command) == Reply("Goodbye, Saurabh!", True)


def test_help_and_unknown_input() -> None:
    assistant = Assistant(Settings())
    help_reply = assistant.respond("help")
    assert not help_reply.should_exit
    for phrase in (
        "hello",
        "what is your name",
        "what time is it",
        "what is today's date",
        "cpu usage",
        "ram usage",
        "system info",
        "disk usage",
        "battery info",
        "exit",
        "help",
    ):
        assert phrase in help_reply.text
    for invalid in ("", "   ", "unrecognized", "exit; echo hello", "a" * 1000):
        reply = assistant.respond(invalid)
        assert "help" in reply.text
        assert not reply.should_exit


def test_configuration_precedence_and_cli(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Path(".env").write_text(
        "ASSISTANT_NAME=Mira\nUSER_NAME=Local\nLOG_LEVEL=warning\nDEBUG=true\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("USER_NAME", "Kai")
    settings = Settings()
    assert settings.log_level == "WARNING"
    assert settings.debug is True
    commands = iter(["what is your name", "hello", "exit"])
    monkeypatch.setattr("builtins.input", lambda prompt: next(commands))
    assert main([]) == 0
    assert capsys.readouterr().out.splitlines() == [
        "Mira: Hello, Kai! How can I help you today?",
        "Mira: My name is Mira. I am your personal AI assistant.",
        "Mira: Hello, Kai!",
        "Mira: Goodbye, Kai!",
    ]


@pytest.mark.parametrize(
    ("key", "value"),
    [
        ("USER_NAME", "  "),
        ("ASSISTANT_NAME", "private\x1b[2J"),
        ("LOG_LEVEL", "private"),
        ("DEBUG", "private"),
    ],
)
def test_invalid_configuration_is_private(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    key: str,
    value: str,
) -> None:
    monkeypatch.setenv(key, value)
    assert main([]) == 2
    error = capsys.readouterr().err
    assert key in error
    assert "private" not in error


@pytest.mark.parametrize("stop", [KeyboardInterrupt, EOFError])
def test_interrupted_session(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    stop: type[BaseException],
) -> None:
    def interrupted(prompt: str) -> str:
        raise stop

    monkeypatch.setattr("builtins.input", interrupted)
    run_cli(Assistant(Settings()))
    assert capsys.readouterr().out.endswith("Laddu: Goodbye, Saurabh!\n")


def test_sensor_error_is_recoverable_and_private(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    def fail() -> str:
        raise PermissionError("private path")

    monkeypatch.setattr(system_info, "disk_usage", fail)
    assistant = Assistant(Settings(user_name="private name"))
    with caplog.at_level(logging.DEBUG):
        assistant.respond("private query")
        reply = assistant.respond("DISK USAGE")
    assert not reply.should_exit
    assert "try again" in reply.text
    assert "PermissionError" in caplog.text
    assert "private" not in caplog.text + reply.text
    assert assistant.respond("hello").text == "Hello, private name!"


def test_missing_gui_keeps_cli_available(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    import sys

    monkeypatch.setitem(sys.modules, "laddu.gui.window", None)
    assert main(["--gui"]) == 2
    assert "--extra gui" in capsys.readouterr().err
    monkeypatch.setattr("builtins.input", lambda _: "exit")
    assert main([]) == 0

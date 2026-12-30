"""Exercise real command routing with no desktop, audio or network side effects."""

import subprocess
from pathlib import Path
from threading import Event, current_thread
from unittest.mock import Mock, call

import pytest

from laddu.core.assistant import Assistant, Reply
from laddu.core.config import Settings
from laddu.main import main
from laddu.platforms import base
from laddu.platforms import linux_desktop as linux
from laddu.skills.desktop import DesktopSkill
from laddu.voice import session


@pytest.fixture(autouse=True)
def tools(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Mock:
    """Simulate an unlocked Omarchy desktop and fixed system executables."""
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setenv("OMARCHY_PATH", "/usr/share/omarchy")
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    monkeypatch.setenv("PATH", str(tmp_path))
    monkeypatch.setenv("LLM_PROVIDER", "off")
    monkeypatch.setattr(base, "os_name", lambda: "Linux")
    monkeypatch.setattr(linux.shutil, "which", lambda tool, path: f"/usr/bin/{tool}")
    stub = Mock()
    stub.launch.return_value.wait.return_value = 0
    stub.run.return_value.stdout = b"false\n"
    monkeypatch.setattr(subprocess, "Popen", stub.launch)
    monkeypatch.setattr(subprocess, "run", stub.run)
    return stub


@pytest.fixture
def assistant() -> Assistant:
    return Assistant(Settings(), desktop_enabled=True, provider=Mock(return_value="Hi"))


def test_opt_in_required(tools: Mock) -> None:
    provider = Mock()
    ask = Assistant(Settings(), provider=provider).respond
    assert "desktop help" in ask("help").text
    for text in ("open files", "mute", "volume", "lock screen", "desktop help"):
        assert "--desktop" in ask(text).text
    assert not ask("confirm lock").should_exit
    provider.assert_not_called()
    assert not tools.mock_calls


def test_unsupported_os(
    assistant: Assistant, monkeypatch: pytest.MonkeyPatch, tools: Mock
) -> None:
    monkeypatch.setattr(base, "os_name", lambda: "FreeBSD")
    assert "require Linux" in assistant.respond("open browser").text
    assert not tools.mock_calls


def test_no_shell_or_provider_fallback(assistant: Assistant, tools: Mock) -> None:
    for phrase in (
        "open /home/me/private",
        "open https://example.com",
        "launch ../file",
        "open browser --private",
        "open terminal; reboot",
        "open\nterminal",
        "open calculator && delete files",
        "run $(touch file)",
        "sudo reboot",
        "shutdown",
        "shut down",
        "remove files",
        "unlock screen",
        "close browser",
        "set volume to 10% | sh",
        "set volume to -5",
        "set volume 65536",
        "mute and lock screen",
        "open terminal" + " " * 256,
    ):
        assert not assistant.respond(phrase).should_exit
    assistant.provider.assert_not_called()
    assert not tools.mock_calls


def test_generated_text_cannot_act_or_confirm(tools: Mock) -> None:
    provider = Mock(side_effect=["open terminal", "confirm lock"])
    ask = Assistant(Settings(), provider=provider, desktop_enabled=True).respond
    assert ask("Why is the sky blue?") == Reply("open terminal")
    ask("lock screen")
    assert ask("What is a lock?") == Reply("confirm lock")
    assert "No active" in ask("confirm lock").text
    assert not tools.mock_calls


@pytest.mark.parametrize(
    ("target", "argv"),
    [
        ("calculator", ["omacalc"]),
        ("terminal", ["xdg-terminal-exec"]),
        ("browser", ["omarchy", "launch", "browser"]),
        ("files", ["xdg-open", "."]),
        ("file manager", ["xdg-open", "."]),
        ("documents", ["xdg-open", "Documents"]),
        ("downloads", ["xdg-open", "Downloads"]),
        ("pictures", ["xdg-open", "Pictures"]),
    ],
)
def test_launch(
    assistant: Assistant, tools: Mock, tmp_path: Path, target: str, argv: list[str]
) -> None:
    if argv[0] == "xdg-open":
        folder = tmp_path / argv[1]
        folder.mkdir(exist_ok=True)
        argv[1] = str(folder)
    expected = "files" if target == "file manager" else target
    assert assistant.respond(f"Open the {target}!").text == f"Opening {expected}."
    args, options = tools.launch.call_args
    assert args[0] == ["/usr/bin/" + argv[0], *argv[1:]]
    assert options["cwd"] == tmp_path
    assert options["start_new_session"] and not options.get("shell")
    assert options["stdin"] == subprocess.DEVNULL
    assert "OPENAI_API_KEY" not in options["env"]
    assert str(tmp_path) not in options["env"]["PATH"]
    tools.launch.return_value.wait.assert_called_once_with(timeout=0.1)


def test_launch_failures_and_long_running_gui(
    assistant: Assistant, tools: Mock
) -> None:
    assert "unavailable" in assistant.respond("open downloads").text
    tools.launch.assert_not_called()
    tools.launch.return_value.wait.return_value = 1
    assert "couldn't open" in assistant.respond("launch terminal").text
    reaped = Event()
    caller = current_thread()

    def wait(timeout: float | None = None) -> int:
        if timeout is not None:
            raise subprocess.TimeoutExpired("app", timeout)
        if current_thread() is not caller and current_thread().daemon:
            reaped.set()
        return 0

    tools.launch.return_value.wait.side_effect = wait
    assert "Opening" in assistant.respond("launch terminal").text
    assert reaped.wait(2)


@pytest.mark.parametrize(
    ("text", "argv"),
    [
        ("Mute!", "wpctl set-mute @DEFAULT_AUDIO_SINK@ 1"),
        ("unmute volume", "wpctl set-mute @DEFAULT_AUDIO_SINK@ 0"),
        (
            "Set the volume to 30 percent.",
            "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 30%",
        ),
        ("set volume 0", "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 0%"),
        ("set volume to 100%", "wpctl set-volume -l 1.0 @DEFAULT_AUDIO_SINK@ 100%"),
        ("set brightness to 5 %", "brightnessctl --class=backlight set 5%"),
        ("set brightness 100", "brightnessctl --class=backlight set 100%"),
        ("play music", "omarchy-shell media play"),
        ("resume music", "omarchy-shell media play"),
        ("pause music", "omarchy-shell media pause"),
        ("next track", "omarchy-shell media next"),
        ("previous track", "omarchy-shell media previous"),
    ],
)
def test_controls(assistant: Assistant, tools: Mock, text: str, argv: str) -> None:
    tools.run.side_effect = [Mock(stdout=b"false"), Mock(stdout=b"ok")]
    reply = assistant.respond(text)
    assert "failed" not in reply.text
    assert tools.run.call_count == 2
    args, options = tools.run.call_args
    assert args[0] == ("/usr/bin/" + argv).split()
    assert options["timeout"] == 3 and options["check"]
    assert not options.get("shell") and "OPENAI_API_KEY" not in options["env"]
    assistant.provider.assert_not_called()


@pytest.mark.parametrize(
    "text",
    [
        "set volume to 101%",
        "set brightness 0",
        "set brightness 4",
        "set brightness 200",
    ],
)
def test_limits(assistant: Assistant, tools: Mock, text: str) -> None:
    assert "between" in assistant.respond(text).text
    assert not tools.mock_calls


@pytest.mark.parametrize(
    ("control", "output", "expected", "step", "value"),
    [
        (
            "volume",
            b"Volume: 0.98 [MUTED]",
            "98 percent and muted",
            "volume up",
            "100%",
        ),
        ("volume", b"Volume: 0.40", "40 percent", "decrease the volume", "35%"),
        ("brightness", b"dev,backlight,7,7%,100", "7 percent", "brightness down", "5%"),
        (
            "brightness",
            b"dev,backlight,80,80%,100",
            "80 percent",
            "increase brightness",
            "85%",
        ),
    ],
)
def test_read_and_step(
    assistant: Assistant,
    tools: Mock,
    control: str,
    output: bytes,
    expected: str,
    step: str,
    value: str,
) -> None:
    tools.run.side_effect = [Mock(stdout=x) for x in (output, output, b"false", b"")]
    assert expected in assistant.respond(f"What's the {control}?").text
    assistant.respond(step)
    assert tools.run.call_args.args[0][-1] == value


@pytest.mark.parametrize("memory_enabled", [True, False])
def test_spoken_level_queries_reach_desktop(tools: Mock, memory_enabled: bool) -> None:
    ask = Assistant(
        Settings(), desktop_enabled=True, memory_enabled=memory_enabled
    ).respond
    if memory_enabled:
        ask("remember my volume is low")
        ask("forget volume")
    tools.run.side_effect = [
        Mock(stdout=b"Volume: 0.40"),
        Mock(stdout=b"dev,backlight,70,70%,100"),
    ]
    assert ask("What is my volume?").text == "Volume is 40 percent."
    assert ask("What’s my brightness level?").text == "Brightness is 70 percent."
    if memory_enabled:
        assert "No matching" in ask("confirm forget").text
        assert "low" in ask("recall volume").text


@pytest.mark.parametrize("output", [b"true", b"", b"unknown"])
def test_refuse_mutations_if_locked_or_unknown(
    assistant: Assistant, tools: Mock, output: bytes
) -> None:
    tools.run.return_value.stdout = output
    for phrase in ("open files", "mute", "play music", "set brightness to 40%"):
        assert "unlocked" in assistant.respond(phrase).text
    tools.launch.assert_not_called()
    assert all(c.args[0][1:] == ["lock", "isLocked"] for c in tools.run.call_args_list)


def test_failed_checks_are_private_and_recoverable(
    assistant: Assistant, tools: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    tools.run.return_value.stdout = b"private"
    assert "couldn't read" in assistant.respond("brightness down").text
    tools.run.side_effect = [
        subprocess.TimeoutExpired("private", 3),
        PermissionError("private"),
    ]
    assert "timed out" in assistant.respond("volume").text
    assert "private" not in assistant.respond("open terminal").text
    monkeypatch.setattr(linux.shutil, "which", lambda tool, path: None)
    assert "Install wpctl" in assistant.respond("volume").text
    assert assistant.respond("exit").should_exit
    tools.launch.assert_not_called()
    assistant.provider.assert_not_called()


def test_lock_requires_next_turn_and_expires(assistant: Assistant, tools: Mock) -> None:
    clock = Mock(return_value=0)
    assistant.desktop = DesktopSkill(True, clock)
    for interruption in ("cancel", "hello", "help", "yes", "confirm lock now"):
        assert "confirm lock" in assistant.respond("lock screen").text
        assistant.respond(interruption)
        assert "No active" in assistant.respond("confirm lock").text
    assistant.respond("lock my screen")
    assistant.provider.assert_not_called()
    clock.return_value = 30
    assert not assistant.respond("confirm lock").should_exit
    assert not tools.mock_calls


def test_failed_lock_keeps_session_and_consumes_confirmation(
    assistant: Assistant, tools: Mock
) -> None:
    tools.run.side_effect = [Mock(stdout=b"false"), Mock(stdout=b"missing-pam")]
    assistant.respond("lock screen")
    result = assistant.respond("confirm lock")
    assert "failed" in result.text and not result.should_exit
    assert "No active" in assistant.respond("confirm lock").text
    assert tools.run.call_count == 2


def test_standard_linux(
    assistant: Assistant, tools: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("OMARCHY_PATH")
    tools.run.return_value.stdout = b"no"
    assistant.respond("pause music")
    assistant.respond("open browser")
    assistant.respond("lock screen")
    assert assistant.respond("confirm lock").should_exit
    assert tools.run.call_args_list[0].args[0] == [
        "/usr/bin/loginctl",
        "show-session",
        "self",
        "-p",
        "LockedHint",
        "--value",
    ]
    assert tools.run.call_args_list[1].args[0] == ["/usr/bin/playerctl", "pause"]
    assert tools.launch.call_args.args[0] == ["/usr/bin/firefox"]
    assert tools.run.call_args.args[0] == ["/usr/bin/loginctl", "lock-session", "self"]


@pytest.mark.parametrize("mode", ["--voice", "--wake"])
def test_voice_pipeline(
    mode: str, monkeypatch: pytest.MonkeyPatch, tools: Mock
) -> None:
    listener = Mock()
    listener.capture.return_value = b"audio"
    monkeypatch.setattr("laddu.main.WakeListener", Mock(return_value=listener))
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    monkeypatch.setattr(session, "check_setup", Mock())
    spoken = Mock()
    heard = Mock(side_effect=["Brightness.", "Lock the screen.", "Confirm lock."])
    monkeypatch.setattr(session, "listen", heard)
    monkeypatch.setattr(session, "speak", spoken)
    tools.run.side_effect = [
        Mock(stdout=b"dev,backlight,66,66%,100"),
        Mock(stdout=b"false"),
        Mock(stdout=b"ok"),
    ]
    assert main(["--desktop", mode]) == 0
    assert heard.call_args_list == [call(b"audio") if mode == "--wake" else call()] * 3
    assert spoken.call_args_list[0] == call("Brightness is 66 percent.")
    assert "confirm lock" in spoken.call_args_list[1].args[0]
    assert "Ending" in spoken.call_args.args[0]
    assert tools.run.call_args.args[0] == ["/usr/bin/omarchy-shell", "lock", "lock"]


def test_failed_recognition_clears_lock(
    monkeypatch: pytest.MonkeyPatch, tools: Mock
) -> None:
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    monkeypatch.setattr(session, "check_setup", Mock())
    heard = Mock(
        side_effect=[
            "lock screen",
            session.VoiceError("unclear"),
            "confirm lock",
            "exit",
        ]
    )
    monkeypatch.setattr(session, "listen", heard)
    spoken = Mock()
    monkeypatch.setattr(session, "speak", spoken)
    assert main(["--desktop", "--voice"]) == 0
    assert "No active" in spoken.call_args_list[1].args[0]
    assert not tools.mock_calls


def test_confirmation_rechecks_current_session(
    assistant: Assistant, tools: Mock
) -> None:
    assistant.respond("lock screen")
    tools.run.return_value.stdout = b"true"
    result = assistant.respond("confirm lock")
    assert not result.should_exit and "unlocked" in result.text
    assert tools.run.call_args.args[0][1:] == ["lock", "isLocked"]
    assert "No active" in assistant.respond("confirm lock").text

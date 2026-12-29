"""Exercise Mac controls on any host, without sending desktop or audio events."""

import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from laddu import voice
from laddu.browser import Request
from laddu.browser import session as browser
from laddu.core import memory
from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.platforms import base, macos_native, macos_runtime
from laddu.platforms import macos_desktop as mac
from laddu.platforms.macos_runtime import local_data
from laddu.voice import session


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Assistant]:
    monkeypatch.setattr(base, "os_name", lambda: "macOS")
    monkeypatch.setattr(mac, "require_unlocked", Mock())
    monkeypatch.setattr(Path, "home", lambda: tmp_path)
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(stdout=b"")))
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    assistant = Assistant(
        Settings(_env_file=None, llm_provider="off"),
        desktop_enabled=True,
        memory_enabled=False,
        provider=Mock(return_value="ignored"),
    )
    assistant.browser.session = Mock(running=False)
    yield assistant
    assistant.provider.assert_not_called()


@pytest.mark.parametrize(
    ("target", "path"),
    [
        ("calculator", "/System/Applications/Calculator.app"),
        ("terminal", "/System/Applications/Utilities/Terminal.app"),
        ("browser", "/Applications/Safari.app"),
        ("files", "."),
        ("documents", "Documents"),
        ("downloads", "Downloads"),
        ("pictures", "Pictures"),
    ],
)
def test_open_targets(app: Assistant, tmp_path: Path, target: str, path: str) -> None:
    args = [path]
    if not path.startswith("/"):
        folder = tmp_path / path
        folder.mkdir(exist_ok=True)
        args = ["/System/Library/CoreServices/Finder.app", str(folder)]
    assert app.respond("open " + target).text == f"Opening {target}."
    mac.require_unlocked.assert_called_once_with()
    argv, options = subprocess.run.call_args
    assert argv[0] == ["/usr/bin/open", "-a", *args]
    assert options["timeout"] == 5 and not options.get("shell")
    assert "OPENAI_API_KEY" not in options["env"]


def test_reject_untrusted_requests(app: Assistant, tmp_path: Path) -> None:
    for command in (
        "open /Applications/Other.app",
        "open terminal -c something",
        'tell application "Finder" to quit',
        "osascript -e something",
        "do shell script something",
        "zsh -c something",
        "/Users/private/Documents",
        "~/Documents",
        "set volume 10; say something",
        "set volume 101",
        "set brightness 4",
    ):
        app.respond(command)
    assert "unavailable" in app.respond("open downloads").text
    if os.name == "posix":
        (tmp_path / "Downloads").symlink_to(tmp_path)
        assert "unavailable" in app.respond("open downloads").text
    mac.require_unlocked.assert_not_called()
    subprocess.run.assert_not_called()


def test_permissions_and_offline_mode(app: Assistant) -> None:
    app.desktop.enabled = False
    assert "--desktop" in app.respond("mute").text
    assert "--browser" in app.respond("open github").text
    offline = Assistant(
        Settings(_env_file=None, offline=True, llm_provider="off"),
        desktop_enabled=True,
        browser_enabled=True,
    )
    for command in ("open browser", "open github"):
        assert "offline" in offline.respond(command).text
    mac.require_unlocked.assert_not_called()
    subprocess.run.assert_not_called()


def test_browser_session(app: Assistant) -> None:
    app.browser.enabled = True
    app.browser.session.perform.return_value = "Done."
    assert app.respond("open github").text == "Done."
    mac.require_unlocked.assert_called_once_with()
    app.browser.session.perform.assert_called_once_with(Request("visit", "GitHub"))
    assert mac.chromium_executable() is None
    subprocess.run.assert_not_called()


def test_block_changes_on_locked_session(app: Assistant) -> None:
    mac.require_unlocked.side_effect = base.DesktopError("Mac locked.")
    app.browser.enabled = True
    for command in (
        "open files",
        "open github",
        "mute",
        "set volume 15",
        "set brightness 55",
        "pause music",
    ):
        assert app.respond(command).text == "Mac locked."
    app.respond("lock screen")
    assert not app.respond("confirm lock").should_exit
    app.browser.session.perform.assert_not_called()
    subprocess.run.assert_not_called()


def test_volume_read_and_adjust(app: Assistant) -> None:
    subprocess.run.return_value.stdout = b"97, true\n"
    assert app.respond("volume").text == "Volume is 97 percent and muted."
    assert app.respond("volume up").text == "Volume set to 100 percent."
    args, options = subprocess.run.call_args
    assert args[0] == ["/usr/bin/osascript", "-e", mac._SET_VOLUME, "100"]
    assert options["stderr"] == subprocess.DEVNULL
    assert "OPENAI_API_KEY" not in options["env"]
    subprocess.run.return_value.stdout = b"101, false"
    assert "couldn't read" in app.respond("volume down").text
    mac.require_unlocked.assert_called_once_with()


@pytest.mark.parametrize(("phrase", "mode"), [("mute", "with"), ("unmute", "without")])
def test_mute(app: Assistant, phrase: str, mode: str) -> None:
    assert app.respond(phrase).text == f"Sound {phrase}d."
    assert subprocess.run.call_args.args[0][-1] == f"set volume {mode} output muted"


@pytest.mark.parametrize(
    ("phrase", "verb"),
    [
        ("play music", "play"),
        ("pause music", "pause"),
        ("next track", "next track"),
        ("previous track", "previous track"),
    ],
)
def test_music(app: Assistant, phrase: str, verb: str) -> None:
    subprocess.run.return_value.stdout = b"inactive"
    assert "Open Music first" in app.respond(phrase).text
    subprocess.run.return_value.stdout = b"ok"
    assert "Sent" in app.respond(phrase).text
    script = subprocess.run.call_args.args[0][-1]
    assert "is not running" in script
    assert f'tell application id "com.apple.Music" to {verb}\n' in script


def test_lock_confirmation_and_permission_errors(app: Assistant) -> None:
    app.respond("lock screen")
    app.respond("cancel")
    assert not app.respond("confirm lock").should_exit
    subprocess.run.assert_not_called()
    subprocess.run.side_effect = [
        subprocess.CalledProcessError(1, "private"),
        subprocess.TimeoutExpired("private", 5),
        Mock(stdout=b""),
    ]
    for _ in range(2):
        app.respond("lock screen")
        reply = app.respond("confirm lock")
        assert not reply.should_exit
        assert "Accessibility" in reply.text and "private" not in reply.text
        assert not app.respond("confirm lock").should_exit
    app.respond("lock screen")
    assert app.respond("confirm lock").should_exit
    assert subprocess.run.call_args.args[0] == ["/usr/bin/osascript", "-e", mac._LOCK]


@pytest.mark.parametrize(
    ("owner", "flags", "allowed"),
    [
        (42, [True, True, None], True),
        (42, [True, True, False], True),
        (42, [True, True, True], False),
        (42, [False], False),
        (42, [True, None], False),
        (42, [True, True, ValueError()], False),
        (43, [], False),
    ],
)
def test_console_session(
    monkeypatch: pytest.MonkeyPatch, owner: int, flags: list, allowed: bool
) -> None:
    cf, graphics = Mock(), Mock()
    graphics.CGSessionCopyCurrentDictionary.return_value = 17
    identity = SimpleNamespace(
        getuid=lambda: 42, stat=lambda path: SimpleNamespace(st_uid=owner)
    )
    monkeypatch.setattr(macos_native, "os", identity)
    monkeypatch.setattr(macos_native, "_graphics", lambda: graphics)
    monkeypatch.setattr(macos_native, "_foundation", lambda: cf)
    monkeypatch.setattr(macos_native, "_session_flag", Mock(side_effect=flags))
    if allowed:
        macos_native.require_unlocked()
    else:
        with pytest.raises(base.DesktopError):
            macos_native.require_unlocked()
    cf.CFRelease.assert_called_once_with(17)
    graphics.CGSessionCopyCurrentDictionary.return_value = None
    with pytest.raises(base.DesktopError):
        macos_native.require_unlocked()
    cf.CFRelease.assert_called_once_with(17)


def test_session_flag_types_and_cleanup(monkeypatch: pytest.MonkeyPatch) -> None:
    cf = Mock()
    cf.CFStringCreateWithCString.return_value = 19
    cf.CFDictionaryGetValue.side_effect = [None, 11, 12, 13]
    booleans = {"kCFBooleanTrue": 11, "kCFBooleanFalse": 12}
    native = Mock()
    native.c_void_p.in_dll.side_effect = lambda lib, key: SimpleNamespace(
        value=booleans[key]
    )
    monkeypatch.setattr(macos_native, "ct", native)
    monkeypatch.setattr(macos_native, "_foundation", lambda: cf)
    key = b"CGSSessionScreenIsLocked"
    assert macos_native._session_flag(17, key) is None
    assert macos_native._session_flag(17, key) is True
    assert macos_native._session_flag(17, key) is False
    with pytest.raises(ValueError):
        macos_native._session_flag(17, key)
    assert cf.CFRelease.call_count == 4
    cf.CFRelease.assert_called_with(19)


def test_display_controls(app: Assistant, monkeypatch: pytest.MonkeyPatch) -> None:
    def displays(size, values, count):
        values[0], values[1], count._obj.value = 11, 12, 2
        return 0

    def read(screen, value):
        assert screen == 12
        value._obj.value = 0.07
        return 0

    graphics, services = Mock(), Mock()
    graphics.CGGetActiveDisplayList.side_effect = displays
    graphics.CGDisplayIsBuiltin.side_effect = lambda screen: screen == 12
    services.DisplayServicesGetBrightness.side_effect = read
    write = services.DisplayServicesSetBrightness
    write.return_value = 0
    monkeypatch.setattr(macos_native, "_graphics", lambda: graphics)
    load = Mock(return_value=services)
    monkeypatch.setattr(macos_native, "_display_services", load)
    assert app.respond("brightness").text == "Brightness is 7 percent."
    assert app.respond("brightness down").text == "Brightness set to 5 percent."
    write.assert_called_once_with(12, 0.05)
    write.return_value = 1
    assert "unavailable" in app.respond("set brightness 22").text
    load.side_effect = OSError("private")
    assert "unavailable" in app.respond("brightness").text
    assert write.call_count == 2
    load.reset_mock()
    graphics.CGDisplayIsBuiltin.side_effect = lambda screen: False
    assert "unavailable" in app.respond("set brightness 90").text
    load.assert_not_called()


def test_runtime_paths_and_environment(
    app: Assistant, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    darwin = SimpleNamespace(platform="darwin")
    monkeypatch.setattr(memory, "sys", darwin)
    monkeypatch.setattr(memory, "os", SimpleNamespace(name="posix"))
    monkeypatch.setattr(macos_runtime, "local_data", local_data)
    assert memory.database_path() == (
        tmp_path / "Library/Application Support/Laddu/memory.sqlite3"
    )
    monkeypatch.setattr(browser, "sys", darwin)
    monkeypatch.setenv("DYLD_INSERT_LIBRARIES", "private")
    env = browser._environment()
    assert "OPENAI_API_KEY" not in env and "DYLD_INSERT_LIBRARIES" not in env
    executable = tmp_path / "ollama"
    monkeypatch.setattr(macos_runtime, "_OLLAMA", (str(executable),))
    with pytest.raises(FileNotFoundError):
        macos_runtime.ollama_executable()
    executable.touch(mode=0o700)
    assert macos_runtime.ollama_executable() == str(executable)


def test_microphone_guidance(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(voice, "sys", SimpleNamespace(platform="darwin"))
    with pytest.raises(session.VoiceError, match="Privacy & Security > Microphone"):
        session.validate_transcript("")
    monkeypatch.setattr(subprocess, "run", Mock(side_effect=OSError("private")))
    with pytest.raises(session.VoiceError, match="Privacy & Security > Microphone"):
        session.listen()
    with pytest.raises(session.VoiceError) as error:
        session.speak("test")
    assert "Microphone" not in str(error.value)


@pytest.mark.skipif(sys.platform != "darwin", reason="Requires native macOS APIs")
def test_native_mac_tools() -> None:
    """Check bindings and script execution without changing any system settings."""
    assert Path("/usr/bin/open").is_file()
    script = "on run argv\nreturn (item 1 of argv) as integer\nend run"
    assert mac._run("/usr/bin/osascript", "-e", script, "42", error="Failed") == "42"
    cf = macos_native._foundation()
    current = macos_native._graphics().CGSessionCopyCurrentDictionary()
    if current:
        try:
            macos_native._session_flag(current, b"CGSSessionScreenIsLocked")
        finally:
            cf.CFRelease(current)

"""Exercise Windows routing on any host without launching apps or changing devices."""

import asyncio
import ctypes as ct
import io
import os
import subprocess
import sys
from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from laddu.browser import Request
from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.platforms import base, windows_devices, windows_runtime
from laddu.platforms import windows_desktop as win


@pytest.fixture
def app(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Iterator[Assistant]:
    monkeypatch.setattr(base, "os_name", lambda: "Windows")
    monkeypatch.setattr(win, "_unlocked", Mock(return_value=True))
    monkeypatch.setattr(win, "_system_directory", lambda: tmp_path / "System32")
    monkeypatch.setattr(win, "_known_folder", Mock(return_value=tmp_path))
    monkeypatch.setattr(ct, "windll", Mock(), raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NEW_CONSOLE", 16, raising=False)
    monkeypatch.setattr(subprocess, "CREATE_NO_WINDOW", 0x08000000, raising=False)
    monkeypatch.setattr(subprocess, "Popen", Mock())
    monkeypatch.setattr(subprocess, "run", Mock(return_value=Mock(stdout=b"")))
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    assistant = Assistant(
        Settings(_env_file=None, llm_provider="off"),
        desktop_enabled=True,
        provider=Mock(return_value="ignored"),
    )
    yield assistant
    assistant.provider.assert_not_called()


@pytest.mark.parametrize(
    "target",
    [
        "calculator",
        "terminal",
        "files",
        "documents",
        "downloads",
        "pictures",
        "browser",
    ],
)
def test_known_launch_targets(app: Assistant, tmp_path: Path, target: str) -> None:
    browser = tmp_path / "Microsoft/Edge/Application/msedge.exe"
    browser.parent.mkdir(parents=True)
    browser.touch()
    paths = {
        "calculator": [str(tmp_path / "System32/calc.exe")],
        "terminal": [str(tmp_path / "System32/cmd.exe"), "/D"],
        "browser": [str(browser)],
    }
    assert app.respond("open " + target).text == f"Opening {target}."
    args, options = subprocess.Popen.call_args
    assert args[0] == paths.get(target, [str(tmp_path / "explorer.exe"), str(tmp_path)])
    if target in win._FOLDERS:
        win._known_folder.assert_called_once_with(win._FOLDERS[target])
    assert not options.get("shell")
    assert "OPENAI_API_KEY" not in options["env"]
    assert options["creationflags"] == (16 if target == "terminal" else 0)


def test_untrusted_requests_and_missing_browser(app: Assistant) -> None:
    for phrase in (
        "open C:\\Windows\\cmd.exe",
        "open terminal /c whoami",
        "open downloads & del",
        "set volume to 102%",
        "set brightness 1",
        "powershell -command something",
        "cmd.exe /c whoami",
        r"C:\Users\Example\Documents",
        r"\\server\share",
    ):
        app.respond(phrase)
    assert "No supported browser" in app.respond("open browser").text
    subprocess.Popen.assert_not_called()
    subprocess.run.assert_not_called()


@pytest.mark.parametrize(
    ("command", "control", "value"),
    [
        ("volume up", "volume", "100"),
        ("brightness down", "brightness", "5"),
        ("mute", "mute", "1"),
        ("unmute", "mute", "0"),
        ("set brightness to 35 percent", "brightness", "35"),
        ("set volume 0", "volume", "0"),
    ],
)
def test_device_commands(
    app: Assistant, command: str, control: str, value: str
) -> None:
    subprocess.run.return_value.stdout = (
        b"97 1\r\n" if control == "volume" else b"6 0\n"
    )
    app.respond(command)
    argv, options = subprocess.run.call_args
    assert argv[0] == [
        sys.executable,
        "-I",
        "-m",
        "laddu.platforms.windows_devices",
        control,
        value,
    ]
    assert options["timeout"] == 5 and not options.get("shell")
    assert "OPENAI_API_KEY" not in options["env"]


def test_read_status_and_driver_errors(app: Assistant) -> None:
    subprocess.run.side_effect = [
        Mock(stdout=b"57 1\r\n"),
        Mock(stdout=b"41 0\r\n"),
        Mock(stdout=b"private"),
        subprocess.TimeoutExpired("private", 5),
        subprocess.CalledProcessError(1, "private"),
    ]
    assert app.respond("volume").text == "Volume is 57 percent and muted."
    assert app.respond("brightness").text == "Brightness is 41 percent."
    assert "couldn't read" in app.respond("volume").text
    assert "timed out" in app.respond("mute").text
    assert "unavailable" in app.respond("brightness").text


@pytest.mark.parametrize("state", [False, OSError("private")])
def test_uncertain_lock_state_blocks_changes(
    app: Assistant, state: bool | OSError
) -> None:
    if isinstance(state, OSError):
        win._unlocked.side_effect = state
    else:
        win._unlocked.return_value = state
    app.browser.enabled = True
    for phrase in (
        "open files",
        "play music",
        "set volume 20",
        "mute",
        "set brightness 50",
        "open github",
    ):
        assert "unlocked" in app.respond(phrase).text
    subprocess.Popen.assert_not_called()
    subprocess.run.assert_not_called()
    ct.windll.user32.SendMessageTimeoutW.assert_not_called()


@pytest.mark.parametrize(
    ("command", "code"),
    [
        ("pause music", 47),
        ("play music", 46),
        ("next track", 11),
        ("previous track", 12),
    ],
)
def test_media_controls(app: Assistant, command: str, code: int) -> None:
    ct.windll.user32.GetShellWindow.return_value = 123
    assert "Sent" in app.respond(command).text
    args = ct.windll.user32.SendMessageTimeoutW.call_args.args
    assert args[1] == 0x319 and args[3] == code << 16 and args[5] == 1500


def test_lock_confirmation_and_failure(app: Assistant) -> None:
    lock = ct.windll.user32.LockWorkStation
    lock.side_effect = [0, 1]
    app.respond("lock screen")
    app.respond("cancel")
    assert not app.respond("confirm lock").should_exit
    lock.assert_not_called()
    app.respond("lock screen")
    assert not app.respond("confirm lock").should_exit
    app.respond("lock screen")
    assert app.respond("confirm lock").should_exit
    assert lock.call_count == 2


@pytest.mark.parametrize(
    ("level", "state", "flags", "length", "unlocked"),
    [
        (1, 0, 1, 20, True),
        (1, 0, 0, 20, False),
        (1, 4, 1, 20, False),
        (1, 0, -1, 20, False),
        (2, 0, 1, 20, False),
        (1, 0, 1, 12, False),
    ],
)
def test_session_info(
    monkeypatch: pytest.MonkeyPatch,
    level: int,
    state: int,
    flags: int,
    length: int,
    unlocked: bool,
) -> None:
    wts = Mock()
    record = win._Session(level, 0, 2, state, flags)

    def query(server, session, kind, data, size):
        assert (server, session, kind) == (None, -1, 25)
        ct.cast(data, ct.POINTER(ct.POINTER(win._Session)))[0] = ct.pointer(record)
        size._obj.value = length
        return True

    wts.WTSQuerySessionInformationW.side_effect = query
    monkeypatch.setattr(ct, "WinDLL", Mock(return_value=wts), raising=False)
    assert win._unlocked() is unlocked
    wts.WTSFreeMemory.assert_called_once()


def test_core_audio_worker(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture
) -> None:
    audio = Mock()
    endpoint = audio.GetSpeakers.return_value.EndpointVolume
    endpoint.GetMasterVolumeLevelScalar.return_value = 0.37
    endpoint.GetMute.return_value = 1
    monkeypatch.setitem(
        sys.modules, "pycaw.pycaw", SimpleNamespace(AudioUtilities=audio)
    )
    unlocked = Mock()
    monkeypatch.setattr(windows_devices, "require_unlocked", unlocked)
    windows_devices.operate("volume", "")
    assert capsys.readouterr().out.strip() == "37 1"
    unlocked.assert_not_called()
    windows_devices.operate("volume", "33")
    windows_devices.operate("mute", "1")
    endpoint.SetMasterVolumeLevelScalar.assert_called_once_with(0.33, None)
    endpoint.SetMute.assert_called_once_with(1, None)
    assert unlocked.call_count == 2
    with pytest.raises(ValueError):
        windows_devices.operate("volume", "101")


def test_backlight_worker(monkeypatch: pytest.MonkeyPatch) -> None:
    client = Mock()
    service = client.CreateObject.return_value.ConnectServer.return_value
    panel = Mock()
    service.ExecQuery.return_value = [panel]
    panel.Properties_.Item.return_value.Value = 75
    params = panel.Methods_.Item.return_value.InParameters.SpawnInstance_.return_value
    props = {"Brightness": Mock(), "Timeout": Mock()}
    params.Properties_.Item.side_effect = props.__getitem__
    panel.ExecMethod_.return_value.Properties_.Item.return_value.Value = 0
    monkeypatch.setitem(sys.modules, "comtypes.client", client)
    monkeypatch.setattr(windows_devices, "require_unlocked", Mock())
    assert windows_devices._brightness(None) == 75
    windows_devices.operate("brightness", "20")
    panel.ExecMethod_.assert_called_once_with("WmiSetBrightness", params)
    assert props["Brightness"].Value == 20 and props["Timeout"].Value == 0
    with pytest.raises(ValueError):
        windows_devices.operate("brightness", "4")
    service.ExecQuery.return_value = []
    with pytest.raises(OSError):
        windows_devices.operate("brightness", "50")


def test_windows_browser_and_pipe_environment(
    app: Assistant, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr("importlib.util.find_spec", lambda _: object())
    monkeypatch.setenv("SYSTEMROOT", str(tmp_path))
    monkeypatch.setenv("NODE_OPTIONS", "private")
    process = subprocess.Popen.return_value
    process.poll.return_value = None
    process.stdin = io.BytesIO()
    process.stdout = io.BytesIO(b'["Opened GitHub.",false]\r\n')
    app.browser.enabled = True
    assert app.respond("open github").text == "Opened GitHub."
    env = subprocess.Popen.call_args.kwargs["env"]
    assert env["PATH"] == str(tmp_path / "System32")
    assert "OPENAI_API_KEY" not in env and "NODE_OPTIONS" not in env
    assert app.browser.session.perform(Request("quit")).startswith("Closed")
    assert process.stdin.closed and process.stdout.closed


def test_windows_pipes() -> None:
    async def transfer():
        reader = asyncio.StreamReader()
        read, write = os.pipe()
        try:
            pump = windows_runtime.feed_pipe(read, reader)
            with os.fdopen(write, "wb") as stream:
                stream.write(b"first\nsecond\n")
            pump.join(timeout=2)
            assert not pump.is_alive()
            assert await asyncio.wait_for(reader.read(), 2) == b"first\nsecond\n"
        finally:
            os.close(read)

    asyncio.run(transfer())
    read, write = os.pipe()
    with os.fdopen(read, "rb") as stream:
        try:
            assert windows_runtime.read_reply(stream, 0.05) is None
        finally:
            os.close(write)


def test_ollama_only_uses_known_locations(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.chdir(tmp_path)
    (tmp_path / "ollama.exe").touch()
    monkeypatch.setenv("ProgramFiles", str(tmp_path / "apps"))
    with pytest.raises(FileNotFoundError):
        windows_runtime.ollama_executable()
    binary = tmp_path / "data/Programs/Ollama/ollama.exe"
    binary.parent.mkdir(parents=True)
    binary.touch()
    assert windows_runtime.ollama_executable() == str(binary)


def test_windows_memory_path_and_reparse_guard(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    import stat

    from laddu.core import memory

    monkeypatch.setattr(memory, "os", SimpleNamespace(name="nt"))
    assert memory.database_path() == tmp_path / "data" / "Laddu" / "memory.sqlite3"
    path = Mock()
    path.lstat.return_value = SimpleNamespace(
        st_file_attributes=stat.FILE_ATTRIBUTE_REPARSE_POINT, st_mode=stat.S_IFDIR
    )
    with pytest.raises(OSError):
        memory._check_private(path, directory=True)


@pytest.mark.parametrize(
    "target", ["open browser", "search Google for test", "new tab"]
)
def test_windows_offline_blocks_both_browser_paths(app: Assistant, target: str) -> None:
    offline = Assistant(
        Settings(_env_file=None, offline=True),
        desktop_enabled=True,
        provider=app.provider,
    )
    assert "offline" in offline.respond(target).text
    subprocess.Popen.assert_not_called()
    win._unlocked.assert_not_called()


@pytest.mark.skipif(sys.platform != "win32", reason="Requires native Windows APIs")
def test_native_windows_paths_and_bindings() -> None:
    """Read-only integration check. Do not launch programs or change hardware."""
    from comtypes.client import CreateObject
    from pycaw.pycaw import AudioUtilities

    assert callable(AudioUtilities.GetSpeakers)
    assert callable(CreateObject)
    assert (win._system_directory() / "cmd.exe").is_file()
    assert win._known_folder(win._FOLDERS["files"]).is_dir()
    assert isinstance(win._unlocked(), bool)


def test_lock_rechecks_windows_session(app: Assistant) -> None:
    app.respond("lock screen")
    win._unlocked.return_value = False
    assert not app.respond("confirm lock").should_exit
    ct.windll.user32.LockWorkStation.assert_not_called()

"""Exercise Qt offscreen without a physical display, microphone or desktop actions."""

import sys
from collections.abc import Callable, Iterator
from pathlib import Path
from threading import Event
from time import monotonic, sleep
from unittest.mock import Mock

import pytest

from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.main import main
from laddu.platforms import base, linux_desktop
from laddu.voice import session

pytest.importorskip("PySide6.QtWidgets", exc_type=ImportError)

from PySide6.QtCore import QProcess, Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from laddu.gui import theme, view, window  # noqa: E402
from laddu.gui.window import Window  # noqa: E402


@pytest.fixture(scope="module")
def app() -> Iterator[QApplication]:
    with pytest.MonkeyPatch.context() as env:
        env.setenv("QT_QPA_PLATFORM", "offscreen")
        application = QApplication.instance() or QApplication(["test"])
        yield application
        application.closeAllWindows()


@pytest.fixture(autouse=True)
def isolated(app: QApplication, monkeypatch: pytest.MonkeyPatch, tmp_path: Path):
    from PySide6.QtCore import QSettings

    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        theme,
        "preferences",
        lambda: QSettings(str(tmp_path / "ui.ini"), QSettings.IniFormat),
    )
    for field in Settings.model_fields:
        monkeypatch.delenv(field.upper(), raising=False)
        monkeypatch.delenv(field, raising=False)
    monkeypatch.setattr(base, "os_name", lambda: "Linux")
    monkeypatch.setattr(linux_desktop, "_run", lambda *args: pytest.fail("real tool"))
    monkeypatch.setattr(QProcess, "start", lambda *args: pytest.fail("real audio"))
    yield
    app.closeAllWindows()
    app.processEvents()


def show(**kwargs) -> Window:
    widget = Window(Assistant(Settings(), **kwargs))
    widget.show()
    QApplication.processEvents()
    return widget


def wait_for(condition: Callable[[], bool]) -> None:
    until = monotonic() + 3
    while not condition():
        assert monotonic() < until, "GUI did not finish the turn"
        QApplication.processEvents()
        sleep(0.005)


def enter(widget: Window, text: str) -> None:
    widget.entry.setText(text)
    QTest.keyClick(widget.entry, Qt.Key_Return)
    wait_for(lambda: widget.task is None)


def test_flags(monkeypatch: pytest.MonkeyPatch) -> None:
    run = Mock(return_value=0)
    monkeypatch.setattr(window, "run_gui", run)
    assert main(["--gui", "--desktop", "--wake", "--llm", "ollama"]) == 0
    assistant = run.call_args.args[0]
    assert assistant.settings.llm_provider == "ollama"
    assert assistant.desktop.enabled
    assert run.call_args.kwargs == {"voice": False, "wake": True}


def test_text_shortcuts_and_clear() -> None:
    widget = show()
    assert not widget.send.isEnabled()
    assert not widget.wake.isChecked() and not widget.sound.isChecked()
    assert not widget.audio.action
    enter(widget, "hello")
    assert "Hello, Saurabh!" in widget.chat.toPlainText()
    widget.entry.setText("open terminal")
    widget.send.click()
    wait_for(lambda: widget.task is None)
    assert "--desktop" in widget.chat.toPlainText()
    widget.clear.click()
    assert widget.pages.currentIndex() == 0 and not widget.chat.toPlainText()
    widget.shortcuts[0].click()
    wait_for(lambda: widget.task is None)
    assert "It is " in widget.chat.toPlainText()
    widget.help.click()
    wait_for(lambda: widget.task is None)
    assert "desktop help" in widget.chat.toPlainText()
    enter(widget, "quit")
    assert not widget.isVisible()


def test_plain_text_and_bounded_session(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("ASSISTANT_NAME", "<b>Laddu</b>")
    provider = Mock(return_value="<b>open terminal</b>")
    widget = show(provider=provider, desktop_enabled=True)
    assert widget.notice.isVisible()
    enter(widget, "<i>question</i>")
    assert "<i>question</i>" in widget.chat.toPlainText()
    assert "<b>Laddu</b>" in widget.chat.toPlainText()
    assert "<b>open terminal</b>" in widget.chat.toPlainText()
    enter(widget, "open terminal" + " " * 256)
    provider.assert_called_once()
    assert "256" in widget.status.text()
    for i in range(60):
        widget.append("You", str(i), user=True)
    assert widget.chat.document().blockCount() <= 80
    assert "question" not in widget.chat.toPlainText()


def test_desktop_confirmation(monkeypatch: pytest.MonkeyPatch) -> None:
    lock = Mock(return_value="Screen lock requested.")
    monkeypatch.setattr(linux_desktop, "lock_screen", lock)
    widget = show(desktop_enabled=True)
    enter(widget, "lock screen")
    assert "confirm lock" in widget.chat.toPlainText()
    widget.clear.click()
    enter(widget, "confirm lock")
    lock.assert_not_called()
    enter(widget, "lock screen")
    enter(widget, "confirm lock")
    lock.assert_called_once()
    assert not widget.isVisible()


def test_in_flight_command_keeps_window_responsive_and_defers_close() -> None:
    started, release = Event(), Event()

    def slow(question: str) -> str:
        started.set()
        release.wait(3)
        return "done"

    widget = show(provider=slow)
    widget.entry.setText("question")
    widget.send.click()
    try:
        wait_for(started.is_set)
        assert not widget.send.isEnabled() and not widget.mic.isEnabled()
        assert not widget.close()
        assert "Finishing" in widget.status.text()
    finally:
        release.set()
        wait_for(lambda: widget.task is None)
    assert not widget.isVisible()


def test_missing_voice_leaves_keyboard_available(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr(session, "check_setup", Mock(side_effect=session.VoiceError()))
    widget = Window(Assistant(Settings()), wake=True)
    assert not widget.wake.isChecked() and not widget.sound.isChecked()
    assert "Voice needs" in widget.status.text()
    widget.mic.click()
    assert not widget.mic.isChecked()
    enter(widget, "hi")
    assert "Hello" in widget.chat.toPlainText()


@pytest.fixture
def audio(monkeypatch: pytest.MonkeyPatch) -> Mock:
    """Drive the actual Qt audio lifecycle with simulated process completion."""
    worker = Mock()
    monkeypatch.setattr(session, "check_setup", lambda: None)
    monkeypatch.setattr(window, "wake_models_ready", lambda: True)
    for method in ("start", "write", "closeWriteChannel", "readAllStandardOutput"):
        monkeypatch.setattr(QProcess, method, getattr(worker, method))
    worker.readAllStandardOutput.return_value = b""
    return worker


def test_mic_to_desktop_then_playback(audio: Mock, monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    adjust = Mock(return_value="Volume set.")
    monkeypatch.setattr(linux_desktop, "set_level", adjust)
    widget = show(desktop_enabled=True)
    widget.sound.click()
    widget.mic.click()
    process = widget.audio.process
    assert widget.audio.action == "listen"
    assert not process.processEnvironment().contains("OPENAI_API_KEY")
    audio.readAllStandardOutput.return_value = b"Set volume to 35%."
    process.finished.emit(0, QProcess.NormalExit)
    wait_for(lambda: widget.task is None)
    adjust.assert_called_once_with("volume", 35)
    assert widget.audio.action == "speak"
    audio.write.assert_called_once_with(b"Volume set.")
    assert "Volume set." not in str(audio.start.call_args)
    process.finished.emit(0, QProcess.NormalExit)
    assert not widget.audio.action and not widget.mic.isChecked()


def test_wake_cancel_and_rearm(audio: Mock) -> None:
    widget = show()
    widget.wake.click()
    assert widget.audio.action == "wake"
    enter(widget, "hello")
    assert widget.audio.action == "wake"
    audio.readAllStandardOutput.return_value = b"audio"
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    assert widget.audio.action == "transcribe"
    audio.write.assert_called_once_with(b"audio")
    audio.readAllStandardOutput.return_value = b"Time?"
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    wait_for(lambda: widget.task is None)
    assert widget.audio.action == "wake"
    assert "It is" in widget.chat.toPlainText()
    QTest.keyClick(widget, Qt.Key_Escape)
    assert not widget.audio.action and not widget.wake.isChecked()
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    assert widget.task is None


def test_voice_failure_cancels_confirmation(audio: Mock) -> None:
    widget = show(desktop_enabled=True)
    enter(widget, "lock screen")
    widget.mic.click()
    audio.readAllStandardOutput.return_value = b"confirm lock\x00"
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    assert "No clear command" in widget.status.text()
    enter(widget, "confirm lock")
    assert "No active" in widget.chat.toPlainText()
    widget.wake.click()
    widget.audio.deadline.timeout.emit()
    assert not widget.audio.action and not widget.wake.isChecked()
    assert "timed out" in widget.status.text()


def test_headless_diagnostic(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(sys, "platform", "linux")
    for key in ("QT_QPA_PLATFORM", "DISPLAY", "WAYLAND_DISPLAY"):
        monkeypatch.delenv(key, raising=False)
    assert main(["--gui"]) == 2


def test_keyboard_only_start_has_no_audio_process_or_transcript() -> None:
    widget = show()
    assert widget.pages.count() == 1
    assert widget.findChildren(QProcess) == []
    enter(widget, "date")
    assert widget.pages.count() == 2
    assert widget.findChildren(QProcess) == []
    document = widget.chat.document()
    assert document.firstBlock().blockFormat().alignment() & Qt.AlignRight
    assert document.lastBlock().blockFormat().alignment() & Qt.AlignLeft


def test_theme_default_toggle_and_restore_without_memory() -> None:
    widget = show(memory_enabled=False)
    assert widget.theme is theme.LIGHT
    assert not widget.preferences.contains("theme")
    assert widget.theme_button.accessibleName() == "Switch to dark theme"
    assert not widget.theme_button.icon().isNull()
    widget.entry.setText("draft")
    QTest.keyClick(widget.theme_button, Qt.Key_Space)
    assert widget.theme is theme.DARK
    assert widget.theme_button.accessibleName() == "Switch to light theme"
    assert widget.entry.text() == "draft"
    assert widget.pages.count() == 1
    assert not widget.findChildren(QProcess)
    widget.close()
    reopened = show()
    assert reopened.theme is theme.DARK
    assert reopened.palette().window().color().name() == theme.DARK.background
    reopened.theme_button.click()
    assert reopened.preferences.value("theme") == "light"
    assert reopened.palette().window().color().name() == theme.LIGHT.background
    reopened.preferences.setValue("theme", "invalid")
    assert show().theme is theme.LIGHT


def test_switch_theme_preserves_transcript_and_confirmation() -> None:
    widget = show()
    enter(widget, "remember my color is blue")
    enter(widget, "clear memories")
    assert widget.confirm.isVisible()
    original = widget.chat.toPlainText()
    document = widget.chat.document()
    for colors in (theme.DARK, theme.LIGHT):
        widget.theme_button.click()
        assert widget.chat.toPlainText() == original
        assert widget.confirm.text() == "Confirm clear"
        for index, color in [(0, colors.muted), (2, colors.accent)]:
            title = document.findBlockByNumber(index).begin().fragment()
            assert title.charFormat().foreground().color().name() == color
    widget.cancel.click()
    wait_for(lambda: widget.task is None)
    assert "cancelled" in widget.chat.toPlainText()


def test_theme_does_not_restart_wake_or_disable_speech(audio: Mock) -> None:
    widget = show()
    widget.sound.click()
    widget.wake.click()
    widget.theme_button.click()
    assert widget.audio.action == "wake"
    assert widget.mic.isChecked() and widget.sound.isChecked()
    assert widget.mic.icon().cacheKey() == widget._mic_icons[1].cacheKey()
    assert widget.sound.icon().cacheKey() == widget._sound_icons[1].cacheKey()
    audio.start.assert_called_once()


def test_wake_model_configuration_and_private_errors(
    monkeypatch: pytest.MonkeyPatch, audio: Mock
) -> None:
    monkeypatch.setattr(window, "wake_models_ready", lambda: False)
    widget = show()
    widget.wake.click()
    assert "wake models" in widget.status.text()
    assert not widget.wake.isChecked()
    audio.start.assert_not_called()
    widget.mic.click()
    audio.readAllStandardOutput.return_value = b"private"
    widget.audio.process.finished.emit(1, QProcess.CrashExit)
    assert "failed" in widget.status.text()
    assert "private" not in widget.status.text()
    assert not widget.audio.action and widget.entry.isEnabled()


def test_memory_controls_and_personalized_greeting() -> None:
    from PySide6.QtWidgets import QMenu

    widget = show()
    widget.memory_button.click()
    menu = widget.findChild(QMenu)
    menu.actions()[2].trigger()
    menu.hide()
    assert widget.entry.text() == "Call me "
    enter(widget, "Call me Sam")
    widget.clear.click()
    assert "Sam" in widget.greeting.text()
    enter(widget, "remember my color is green")
    enter(widget, "clear memories")
    assert widget.confirm.isVisible() and widget.confirm.text() == "Confirm clear"
    widget.cancel.click()
    wait_for(lambda: widget.task is None)
    assert not widget.confirm.isVisible()
    enter(widget, "show memories")
    assert "green" in widget.chat.toPlainText()
    widget.close()
    reopened = show()
    assert "Sam" in reopened.greeting.text()
    enter(reopened, "clear memories")
    reopened.confirm.click()
    wait_for(lambda: reopened.task is None)
    assert not reopened.confirm.isVisible()
    assert "Saurabh" in reopened.greeting.text()
    reopened.clear.click()
    enter(reopened, "show memories")
    assert "No memories" in reopened.chat.toPlainText()


def test_gui_memory_speech_and_context(audio: Mock) -> None:
    provider = Mock(return_value="A short reply.")
    widget = show(provider=provider)
    widget.mic.click()
    audio.readAllStandardOutput.return_value = b"Remember my city is London."
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    wait_for(lambda: widget.task is None)
    widget.sound.click()
    enter(widget, "show memories")
    assert "London" in widget.chat.toPlainText()
    audio.write.assert_called_once_with(b"Your saved memories are on screen.")
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    widget.sound.click()
    enter(widget, "an ordinary question")
    widget.clear.click()
    enter(widget, "follow up why?")
    assert "no previous" in widget.chat.toPlainText()
    provider.assert_called_once_with("an ordinary question")


def test_browser_menu_confirmation_and_voice(
    monkeypatch: pytest.MonkeyPatch, audio: Mock
) -> None:
    from PySide6.QtWidgets import QMenu

    from laddu.browser import Request

    monkeypatch.setattr(linux_desktop, "require_unlocked", Mock())
    widget = show(browser_enabled=True)
    client = Mock(running=True)
    client.perform.return_value = "Done."
    widget.assistant.browser.session = client
    assert widget.browser_button.isVisible()
    widget.browser_button.click()
    menu = widget.findChild(QMenu)
    next(a for a in menu.actions() if a.text() == "Search Google…").trigger()
    menu.hide()
    assert widget.entry.text() == "Search Google for "
    client.perform.assert_not_called()
    enter(widget, "Search Google for test")
    client.perform.assert_called_once_with(Request("search", "Google", "test"))
    widget.mic.click()
    audio.readAllStandardOutput.return_value = b"Open YouTube."
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    wait_for(lambda: widget.task is None)
    client.perform.assert_called_with(Request("visit", "YouTube"))
    enter(widget, "close tab")
    assert widget.confirm.isVisible() and widget.confirm.text() == "Confirm close"
    widget.clear.click()
    assert not widget.confirm.isVisible()
    enter(widget, "confirm close")
    assert "No active" in widget.chat.toPlainText()
    enter(widget, "close browser")
    widget.confirm.click()
    wait_for(lambda: widget.task is None)
    client.perform.assert_called_with(Request("quit"))
    widget.close()
    client.close.assert_called_once()


def test_offline_gui_and_reused_icons(monkeypatch: pytest.MonkeyPatch) -> None:
    from PySide6.QtWidgets import QLabel

    monkeypatch.setenv("LLM_PROVIDER", "openai")
    widget = Window(Assistant(Settings(offline=True), desktop_enabled=True))
    widget.show()
    assert "Offline" in widget.findChild(QLabel, "provider").text()
    assert not widget.browser_button.isVisible()
    assert not widget.notice.isVisible()
    monkeypatch.setattr(view, "icon", lambda *args: pytest.fail("re-render"))
    monkeypatch.setattr(window, "switch", lambda *args: pytest.fail("re-render"))
    enter(widget, "open browser")
    assert "offline" in widget.chat.toPlainText()
    enter(widget, "hello")
    assert "Hello," in widget.chat.toPlainText()


def test_windows_voice_and_desktop_reply(
    audio: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from laddu.platforms import windows_desktop

    monkeypatch.setattr(base, "os_name", lambda: "Windows")
    monkeypatch.setattr(windows_desktop, "_unlocked", Mock(return_value=True))
    device = Mock(return_value="")
    monkeypatch.setattr(windows_desktop, "_device", device)
    widget = show(desktop_enabled=True)
    widget.sound.click()
    widget.mic.click()
    audio.readAllStandardOutput.return_value = b"Set the volume to 35 percent."
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    wait_for(lambda: widget.task is None)
    device.assert_called_once_with("volume", "35")
    assert widget.audio.action == "speak"
    audio.write.assert_called_once_with(b"Volume set to 35 percent.")
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    assert not widget.audio.action


def test_macos_voice_and_desktop_reply(
    audio: Mock, monkeypatch: pytest.MonkeyPatch
) -> None:
    from laddu.platforms import macos_desktop

    monkeypatch.setattr(base, "os_name", lambda: "macOS")
    monkeypatch.setattr(macos_desktop, "require_unlocked", Mock())
    run = Mock(return_value="")
    monkeypatch.setattr(macos_desktop, "_run", run)
    widget = show(desktop_enabled=True)
    widget.sound.click()
    widget.mic.click()
    audio.readAllStandardOutput.return_value = b"Set the volume to 35 percent."
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    wait_for(lambda: widget.task is None)
    macos_desktop.require_unlocked.assert_called_once_with()
    assert run.call_args.args == (
        "/usr/bin/osascript",
        "-e",
        macos_desktop._SET_VOLUME,
        "35",
    )
    audio.write.assert_called_once_with(b"Volume set to 35 percent.")
    widget.audio.process.finished.emit(0, QProcess.NormalExit)
    assert not widget.audio.action


def test_macos_mic_denied(audio: Mock, monkeypatch: pytest.MonkeyPatch) -> None:
    from types import SimpleNamespace

    from laddu import voice

    monkeypatch.setattr(voice, "sys", SimpleNamespace(platform="darwin"))
    widget = show()
    widget.wake.click()
    widget.audio.process.finished.emit(1, QProcess.NormalExit)
    assert "Privacy & Security > Microphone" in widget.status.text()
    assert not widget.wake.isChecked() and not widget.audio.action


def test_packaged_voice_setup_hint(
    monkeypatch: pytest.MonkeyPatch, audio: Mock
) -> None:
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    unavailable = session.VoiceError("Install with 'laddu --install-voice'.")
    monkeypatch.setattr(session, "check_setup", Mock(side_effect=unavailable))
    widget = show()
    widget.mic.click()
    assert "laddu --install-voice" in widget.status.text()
    audio.start.assert_not_called()


def test_dismissed_menus_release_actions() -> None:
    from PySide6.QtCore import QCoreApplication, QEvent
    from PySide6.QtWidgets import QMenu

    widget = show(browser_enabled=True)
    for _ in range(5):
        for button in (widget.browser_button, widget.memory_button):
            button.click()
            menu = QApplication.activePopupWidget()
            assert isinstance(menu, QMenu)
            menu.hide()
            QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
            assert not widget.findChildren(QMenu)


def test_wake_progress_split_across_reads(audio: Mock, monkeypatch: pytest.MonkeyPatch):
    widget = show()
    widget.wake.click()
    read = Mock(side_effect=[b"wait", b"ing\r\nrec", b"ording\n"])
    monkeypatch.setattr(QProcess, "readAllStandardError", read)
    process = widget.audio.process
    process.readyReadStandardError.emit()
    assert widget.audio.deadline.isActive()
    process.readyReadStandardError.emit()
    assert not widget.audio.deadline.isActive()
    process.readyReadStandardError.emit()
    assert widget.audio.deadline.isActive()
    assert "command" in widget.status.text()


def test_credentials_stay_out_of_transcript() -> None:
    provider = Mock()
    widget = show(provider=provider)
    enter(widget, "my password is private-value")
    assert "private-value" not in widget.chat.toPlainText()
    assert "Sensitive input hidden" in widget.chat.toPlainText()
    provider.assert_not_called()

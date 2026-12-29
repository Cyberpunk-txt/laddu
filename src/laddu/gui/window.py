"""Coordinate the shared assistant, local audio and Qt event loop."""

import os
import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QCloseEvent, QShortcut
from PySide6.QtWidgets import QApplication

from laddu.core.assistant import Assistant
from laddu.core.command_router import MAX_COMMAND_LENGTH
from laddu.gui.art import icon, switch
from laddu.gui.tasks import Audio, CommandTask
from laddu.gui.view import View
from laddu.voice import session
from laddu.voice.models import wake_models_ready


class Window(View):
    """Serialize turns so voice and keyboard never compete for a confirmation."""

    def __init__(
        self, assistant: Assistant, *, voice: bool = False, wake: bool = False
    ) -> None:
        super().__init__(
            assistant.settings, assistant.desktop.enabled, assistant.browser.enabled
        )
        self.assistant = assistant
        # Render each state once per window, including during wake transitions.
        self._mic_icons = (self.mic.icon(), icon("stop", "white"))
        self._wake_icons = (switch(False), switch(True))
        self._sound_icons = (self.sound.icon(), icon("sound"))
        self.set_name(assistant.memory.name)
        self.memory_button.setVisible(assistant.memory.store is not None)
        self.browser_button.clicked.connect(self._browser_menu)
        self.memory_button.clicked.connect(self._memory_menu)
        self.confirm.clicked.connect(lambda: self._submit(self.confirm.text()))
        self.cancel.clicked.connect(lambda: self._submit("cancel"))
        self.task: CommandTask | None = None
        self.ending = False
        self.audio = Audio(self)
        self.audio.status.connect(self._show_status)
        self.audio.heard.connect(self._submit)
        self.audio.played.connect(self._ready)
        self.audio.failed.connect(self._voice_error)
        self.entry.returnPressed.connect(self._typed)
        self.entry.textChanged.connect(self._update_send)
        self.send.clicked.connect(self._typed)
        self.help.clicked.connect(lambda: self._submit("help"))
        self.clear.clicked.connect(self._clear)
        for item in self.shortcuts:
            item.clicked.connect(lambda _, b=item: self._submit(b.text().strip()))
        self.mic.clicked.connect(self._microphone)
        self.wake.clicked.connect(self._toggle_wake)
        self.sound.clicked.connect(self._toggle_sound)
        QShortcut(Qt.Key_Escape, self, activated=self._stop)
        self.sound.setChecked(voice or wake)
        self.wake.setChecked(wake)
        if (voice or wake) and not self._voice_ready():
            return
        self._ready()

    def _show_status(self, text: str) -> None:
        self.status.setText(text)
        self._refresh()

    def _update_send(self) -> None:
        self.send.setEnabled(
            self.task is None
            and not self.ending
            and self.audio.action in ("", "wake")
            and bool(self.entry.text().strip())
        )

    def _refresh(self) -> None:
        busy = self.task is not None or self.ending
        audio = self.audio.action
        available = not busy and audio in ("", "wake")
        self.entry.setEnabled(not busy)
        self._update_send()
        if not busy:
            confirmation = (
                self.assistant.memory.confirmation
                or self.assistant.browser.confirmation
            )
            self.confirm.setText(confirmation.capitalize() if confirmation else "")
            self.confirm.setVisible(bool(confirmation))
            self.cancel.setVisible(bool(confirmation))
        for item in [
            self.help,
            self.clear,
            self.memory_button,
            self.browser_button,
            self.confirm,
            self.cancel,
            *self.shortcuts,
        ]:
            item.setEnabled(available)
        self.mic.setEnabled(not busy or audio == "speak")
        self.mic.setChecked(bool(audio))
        title = "Stop audio (Esc)" if audio else "Record a command"
        self.mic.setToolTip(title)
        self.mic.setAccessibleName(title)
        self.mic.setIcon(self._mic_icons[bool(audio)])
        self.wake.setEnabled(not busy and audio in ("", "wake", "transcribe"))
        self.wake.setIcon(self._wake_icons[self.wake.isChecked()])
        self.sound.setEnabled(not busy)
        self.sound.setIcon(self._sound_icons[self.sound.isChecked()])

    def _voice_ready(self) -> bool:
        try:
            session.check_setup()
        except session.VoiceError as error:
            self._voice_error(
                str(error)
                if getattr(sys, "frozen", False)
                else "Voice needs the gui and voice extras plus local speech models. "
                "See the voice setup in README.md."
            )
            return False
        if self.wake.isChecked():
            phrase = " ".join(self.assistant.settings.wake_word.casefold().split())
            if phrase != "hey laddu" or not wake_models_ready():
                self._voice_error(
                    "Wake mode needs WAKE_WORD=Hey Laddu and the local wake models."
                )
                return False
        return True

    def _voice_error(self, message: str) -> None:
        self.audio.stop()
        self.assistant.cancel_pending()
        self.sound.setChecked(False)
        self.wake.setChecked(False)
        self._ready()
        self.status.setText(message)

    def _ready(self) -> None:
        if self.ending:
            self.close()
            return
        self.status.clear()
        if self.wake.isChecked():
            self.audio.start("wake")
        self._refresh()
        self.entry.setFocus()

    def _stop(self) -> None:
        if not self.audio.action:
            return
        self.audio.stop()
        self.assistant.cancel_pending()
        self.wake.setChecked(False)
        self._ready()

    def _toggle_sound(self, enabled: bool) -> None:
        if enabled:
            self._voice_ready()
        elif self.audio.action == "speak":
            self.audio.stop()
            self._ready()
        self._refresh()

    def _toggle_wake(self, enabled: bool) -> None:
        if not enabled:
            self._stop()
        elif self._voice_ready():
            self._ready()

    def _microphone(self) -> None:
        if self.audio.action:
            self._stop()
        elif self._voice_ready():
            self.audio.start("listen")
            self._refresh()

    def _typed(self) -> None:
        if self.send.isEnabled():
            text = self.entry.text()
            self.entry.clear()
            self._submit(text)

    def _submit(self, text: str) -> None:
        if self.ending or self.task or self.audio.action not in ("", "wake"):
            return
        if self.audio.action == "wake":
            self.audio.stop()
        if len(text) > MAX_COMMAND_LENGTH or not text.isprintable():
            self.assistant.cancel_pending()
            self._ready()
            self.status.setText(f"Use up to {MAX_COMMAND_LENGTH} printable characters.")
            return
        display = (
            "[Sensitive input hidden]"
            if self.assistant.contains_credential(text)
            else text
        )
        self.append("You", display, user=True)
        self.status.setText("Working…")
        self.task = CommandTask(self.assistant, text)
        self.task.finished.connect(self._answered)
        self._refresh()
        self.task.start()

    def _answered(self) -> None:
        assert self.task is not None
        reply = self.task.reply
        self.task.deleteLater()
        self.task = None
        if self.ending:
            self.close()
            return
        self.set_name(self.assistant.memory.name)
        self.append(self.assistant.settings.assistant_name, reply.text)
        # The confirmation row can shrink the transcript after layout.
        QTimer.singleShot(0, self, self.scroll_to_end)
        self.ending = reply.should_exit
        if self.sound.isChecked():
            self.audio.start("speak", session.spoken_text(reply.speech).encode())
            self._refresh()
        else:
            self._ready()

    def _browser_menu(self) -> None:
        """Submit fixed actions or draft an explicit search for review."""
        from PySide6.QtWidgets import QMenu

        from laddu.browser import SEARCHES, SITES

        menu = QMenu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        for site in SITES:
            menu.addAction(f"Open {site}", lambda s=site: self._submit(f"Open {s}"))
        menu.addSeparator()
        for site in SEARCHES:
            menu.addAction(
                f"Search {site}…", lambda s=site: self._draft(f"Search {s} for ")
            )
        menu.addSeparator()
        for title in (
            "Go back",
            "Go forward",
            "Refresh page",
            "New tab",
            "Previous tab",
            "Next tab",
            "Close tab",
            "Close browser",
            "Browser help",
        ):
            menu.addAction(title, lambda command=title: self._submit(command))
        menu.popup(
            self.browser_button.mapToGlobal(self.browser_button.rect().bottomLeft())
        )

    def _memory_menu(self) -> None:
        """Use the same commands and confirmation rules as spoken input."""
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import QMenu

        menu = QMenu(self)
        menu.aboutToHide.connect(menu.deleteLater)
        menu.addAction("View saved memories", lambda: self._submit("show memories"))
        menu.addAction(
            "Remember a detail…", lambda: self._draft("Remember my ", " is ")
        )
        menu.addAction("Preferred name…", lambda: self._draft("Call me "))
        style = menu.addMenu("Reply style")
        for choice in ("Brief", "Steps", "Standard"):
            style.addAction(
                choice, lambda c=choice: self._submit(f"Set reply style to {c}")
            )
        menu.addSeparator()
        menu.addAction("Forget a detail…", lambda: self._draft("Forget my "))
        menu.addAction("Clear all memories…", lambda: self._submit("clear memories"))
        menu.addAction("Memory help", lambda: self._submit("memory help"))
        menu.popup(self.memory_button.mapToGlobal(QPoint(0, -menu.sizeHint().height())))

    def _draft(self, prefix: str, suffix: str = "") -> None:
        self.entry.setText(prefix + suffix)
        self.entry.setCursorPosition(len(prefix))
        self.entry.setFocus()

    def _clear(self) -> None:
        self.assistant.clear_context()
        self._refresh()
        self.chat.clear()
        self.pages.setCurrentIndex(0)
        self.clear.hide()
        self.entry.setFocus()

    def closeEvent(self, event: QCloseEvent) -> None:
        """Stop audio immediately and let any in-flight command unwind safely."""
        self.ending = True
        self.audio.stop()
        if self.task is not None:
            self.status.setText("Finishing the current command before closing…")
            event.ignore()
        else:
            self.assistant.close()
            event.accept()


def run_gui(assistant: Assistant, *, voice: bool = False, wake: bool = False) -> int:
    """Start Qt only on request and keep the CLI usable on headless Linux."""
    if (
        sys.platform == "linux"
        and not (os.getenv("DISPLAY") or os.getenv("WAYLAND_DISPLAY"))
        and os.getenv("QT_QPA_PLATFORM") not in ("offscreen", "minimal")
    ):
        print("GUI unavailable. Start Laddu in a graphical session.", file=sys.stderr)
        return 2
    app = QApplication([sys.argv[0]])
    # A steady caret avoids periodic repaints while waiting for input.
    app.setCursorFlashTime(0)
    app.setApplicationName(assistant.settings.assistant_name)
    window = Window(assistant, voice=voice, wake=wake)
    window.show()
    return app.exec()

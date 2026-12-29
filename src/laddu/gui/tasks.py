"""One command or audio operation at a time, without polling the GUI thread."""

import logging
import sys
from functools import cached_property

from PySide6.QtCore import (
    QObject,
    QProcess,
    QProcessEnvironment,
    QThread,
    QTimer,
    Signal,
)

from laddu.core.assistant import Assistant, Reply
from laddu.voice import input_error, session

logger = logging.getLogger(__name__)


class CommandTask(QThread):
    """Leave the event loop free during a desktop action or model request."""

    def __init__(self, assistant: Assistant, text: str) -> None:
        super().__init__()
        self.assistant = assistant
        self.text = text
        self.reply = Reply("I couldn't complete that command. Please try again.")

    def run(self) -> None:
        try:
            self.reply = self.assistant.respond(self.text)
        except Exception as error:
            logger.error("Command failed (%s)", type(error).__name__)


class Audio(QObject):
    """Run the existing local workers with cancellable, asynchronous Qt pipes."""

    status = Signal(str)
    heard = Signal(str)
    played = Signal()
    failed = Signal(str)

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self.action = ""
        self._partial = b""
        self.deadline = QTimer(self, singleShot=True)
        self.deadline.timeout.connect(self._timeout)

    @cached_property
    def process(self) -> QProcess:
        """Create the audio transport only on the first voice request."""
        process = QProcess(self)
        env = QProcessEnvironment()
        for key, value in session.worker_environment().items():
            env.insert(key, value)
        process.setProcessEnvironment(env)
        process.readyReadStandardError.connect(self._progress)
        process.finished.connect(self._finished)
        process.errorOccurred.connect(self._error)
        return process

    def start(self, action: str, payload: bytes = b"") -> None:
        """Run one stage. Only an explicitly armed wake listener waits indefinitely."""
        if self.process.state() != QProcess.NotRunning:
            self.failed.emit("Previous audio operation is still stopping. Try again.")
            return
        self._partial = b""
        self.action = action
        seconds = session.RECORD_SECONDS
        args = ["-I", "-m", "laddu.voice.worker", action]
        if action == "listen":
            args.append(str(seconds))
        self.status.emit(
            {
                "wake": "Starting wake word…",
                "listen": f"Listening for {seconds} seconds…",
                "transcribe": "Transcribing…",
                "speak": "Speaking…",
            }[action]
        )
        limits = {"wake": 12, "listen": seconds + 12, "transcribe": 12, "speak": 45}
        self.deadline.start(limits[action] * 1000)
        self.process.start(sys.executable, args)
        if payload:
            self.process.write(payload)
        self.process.closeWriteChannel()

    def stop(self) -> None:
        """Discard any pending result before terminating our own audio process."""
        if not self.action:
            return
        self.action = ""
        self.deadline.stop()
        if self.process.state() != QProcess.NotRunning:
            self.process.kill()
            self.process.waitForFinished(500)

    def _progress(self) -> None:
        # Never display raw native diagnostics, which can contain local paths.
        data = self._partial + bytes(self.process.readAllStandardError())
        lines = data.split(b"\n")
        # Qt may split a worker status across reads. Never retain long diagnostics.
        tail = lines.pop()
        self._partial = tail if len(tail) <= 10 else b"?"
        for raw in lines:
            line = raw.removesuffix(b"\r")
            if self.action == "wake" and line == b"waiting":
                self.deadline.stop()
                self.status.emit("Listening for “Hey Laddu”…")
            elif self.action == "wake" and line == b"recording":
                self.deadline.start(16000)
                self.status.emit("Listening for your command…")

    def _timeout(self) -> None:
        message = "Audio timed out. Check your audio devices."
        if self.action in ("listen", "wake"):
            message = input_error(message)
        self.stop()
        self.failed.emit(message)

    def _error(self, error: QProcess.ProcessError) -> None:
        if error == QProcess.FailedToStart and self.action:
            self.stop()
            self.failed.emit("Could not start the voice worker.")

    def _finished(self, code: int, status: QProcess.ExitStatus) -> None:
        action, self.action = self.action, ""
        self.deadline.stop()
        data = bytes(self.process.readAllStandardOutput())
        if not action:
            return
        if code or status != QProcess.NormalExit:
            self.failed.emit(
                "Playback failed. Check the speaker and voice model."
                if action == "speak"
                else input_error(
                    "Voice input failed. Check the microphone and local models."
                )
            )
        elif action == "wake":
            self.start("transcribe", data)
        elif action == "speak":
            self.played.emit()
        else:
            try:
                text = session.validate_transcript(
                    data.decode(errors="replace").strip()
                )
            except session.VoiceError as error:
                self.failed.emit(str(error))
            else:
                self.heard.emit(text)

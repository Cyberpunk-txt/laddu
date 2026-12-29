"""Build the window from native widgets and bundled, static artwork."""

from functools import cached_property

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import (
    QColor,
    QFont,
    QPixmap,
    QTextBlockFormat,
    QTextCharFormat,
    QTextCursor,
)
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from laddu.core.config import Settings
from laddu.gui.art import MASCOT, ORANGE, icon
from laddu.skills.greetings import hello

_STYLE = """
QWidget { color: #302b28; font-size: 15px; }
#window { background: #fcfaf7; }
#header { border-bottom: 1px solid #eae5df; }
#brand { font-size: 21px; font-weight: 700; }
#name { font-size: 34px; font-weight: 700; }
#prompt { font-size: 18px; color: #766f68; }
#muted, #status, #provider, #notice { font-size: 13px; color: #706962; }
QMenu { background: #fffdfa; border: 1px solid #e5dfd8; padding: 5px; }
QMenu::item { padding: 8px 22px 8px 12px; border-radius: 6px; }
QMenu::item:selected { background: #ffebdd; color: #b43d12; }
QPushButton#choice { border: 1px solid #ded7d0; border-radius: 14px;
                      padding: 6px 14px; background: #ffffff; }
QPushButton#choice:hover { background: #f5eee7; }
QPushButton#confirm { background: #be451d; color: white; border-radius: 14px;
                       padding: 6px 14px; }
QPushButton#confirm:hover { background: #a43d19; }
#notice { color: #a43d19; }
#status { color: #ac4219; font-weight: 600; }
QPushButton { background: transparent; border: 1px solid transparent;
              border-radius: 9px; padding: 7px; font-size: 14px; }
QPushButton#chip { border-color: #e5dfd8; background: #fff;
                    border-radius: 19px; padding: 9px 15px; }
QPushButton:hover, QPushButton#chip:hover { background: #f5eee7; }
QPushButton:checked { color: #b43d12; background: #ffebdd; }
QPushButton:focus, QPushButton#chip:focus { border-color: #f38c5b; }
QPushButton:disabled { color: #978e87; }
#composer { border: 1px solid #ded7d0; background: white; border-radius: 24px; }
QLineEdit { background: transparent; font-size: 17px; border: none;
            selection-background-color: #ffdec4; selection-color: #302b28; }
QPushButton#send, QPushButton#mic { padding: 0; border-radius: 21px; }
QPushButton#send { background: #ed5c25; }
QPushButton#send:hover { background: #d64a18; }
QPushButton#send:disabled { background: #ede9e5; }
QPushButton#mic { background: #ffede1; }
QPushButton#mic:hover { background: #ffdeca; }
QPushButton#mic:checked { background: #bf3e20; }
QTextEdit { border: none; background: transparent; font-size: 16px;
               selection-background-color: #ffdec4; selection-color: #302b28; }
"""


def label(text: str, name: str) -> QLabel:
    result = QLabel(text, objectName=name)
    result.setTextFormat(Qt.PlainText)
    return result


def button(title: str, symbol: str, color: str = "#544f4a") -> QPushButton:
    result = QPushButton(icon(symbol, color), " " + title if title else "")
    result.setIconSize(QSize(18, 18))
    result.setCursor(Qt.PointingHandCursor)
    result.setAutoDefault(False)
    return result


class View(QWidget):
    """Keep the home screen and the bounded session transcript in one window."""

    def __init__(
        self, settings: Settings, desktop: bool, browser: bool = False
    ) -> None:
        super().__init__()
        self.setObjectName("window")
        self.setWindowTitle(settings.assistant_name)
        self.setWindowIcon(icon("wave", ORANGE))
        self.setStyleSheet(_STYLE)
        self.resize(850, 650)
        self.setMinimumSize(570, 560)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(self._header(settings, browser))
        center = QHBoxLayout()
        layout.addLayout(center, 1)
        panel = QWidget()
        panel.setMaximumWidth(770)
        center.addWidget(panel)
        body = QVBoxLayout(panel)
        body.setContentsMargins(24, 8, 24, 14)
        body.setSpacing(6)
        self.notice = label(
            "OpenAI receives unmatched questions, including speech transcripts.",
            "notice",
        )
        self.notice.setAlignment(Qt.AlignCenter)
        self.notice.setVisible(settings.llm_provider == "openai")
        body.addWidget(self.notice)
        self.pages = QStackedWidget()
        self.pages.addWidget(self._home(settings, desktop))
        body.addWidget(self.pages, 1)
        self.status = label("", "status")
        self.status.setAlignment(Qt.AlignCenter)
        self.status.setWordWrap(True)
        self.status.setMinimumHeight(22)
        body.addWidget(self.status)
        choices = QHBoxLayout()
        choices.addStretch()
        self.confirm = QPushButton()
        self.cancel = QPushButton("Cancel")
        for choice in (self.confirm, self.cancel):
            choice.setObjectName("confirm" if choice is self.confirm else "choice")
            choice.setCursor(Qt.PointingHandCursor)
            choice.hide()
            choices.addWidget(choice)
        choices.addStretch()
        body.addLayout(choices)
        body.addWidget(self._composer(settings))
        footer = QHBoxLayout()
        self.help = button("Commands", "commands")
        footer.addWidget(self.help)
        self.memory_button = button("Memory", "bookmark")
        footer.addWidget(self.memory_button)
        self.clear = button("Clear chat", "clear")
        self.clear.hide()
        footer.addWidget(self.clear)
        footer.addStretch()
        controls = label(f"Desktop controls {'on' if desktop else 'off'}", "muted")
        controls.setToolTip(
            "Start with --desktop to allow local Linux, Windows or macOS actions."
        )
        footer.addWidget(controls)
        body.addLayout(footer)
        self.entry.setFocus()

    def _header(self, settings: Settings, browser: bool) -> QWidget:
        header = QFrame(objectName="header")
        row = QHBoxLayout(header)
        row.setContentsMargins(24, 15, 24, 15)
        row.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(icon("wave", ORANGE).pixmap(30, 30))
        row.addWidget(logo)
        brand = label(settings.assistant_name, "brand")
        brand.ensurePolished()
        brand.setToolTip(settings.assistant_name)
        brand.setText(
            brand.fontMetrics().elidedText(settings.assistant_name, Qt.ElideRight, 110)
        )
        row.addWidget(brand)
        provider = {
            "off": "AI off" if browser else "Local only",
            "ollama": "Ollama",
            "openai": "OpenAI",
        }
        dot = QLabel()
        dot.setFixedSize(8, 8)
        color = "#30986d" if settings.llm_provider != "openai" else ORANGE
        dot.setStyleSheet(f"background: {color}; border-radius: 4px;")
        row.addSpacing(6)
        row.addWidget(dot)
        title = provider[settings.llm_provider]
        if settings.offline:
            title = "Offline" if settings.llm_provider == "off" else "Offline · Qwen"
        row.addWidget(label(title, "provider"))
        row.addStretch()
        self.browser_button = button("", "globe")
        self.browser_button.setAccessibleName("Browser controls")
        self.browser_button.setToolTip(
            "Browser controls · Searches go to the named site"
        )
        self.browser_button.setVisible(browser)
        row.addWidget(self.browser_button)
        self.sound = button("Read aloud", "silent")
        self.sound.setCheckable(True)
        self.sound.setToolTip("Speak replies using the local voice model")
        row.addWidget(self.sound)
        self.wake = QPushButton("Hey Laddu ", checkable=True)
        self.wake.setToolTip("Listen for the wake word while the window is running")
        self.wake.setLayoutDirection(Qt.RightToLeft)
        self.wake.setCursor(Qt.PointingHandCursor)
        self.wake.setIconSize(QSize(32, 18))
        row.addWidget(self.wake)
        return header

    def _home(self, settings: Settings, desktop: bool) -> QWidget:
        home = QWidget()
        box = QVBoxLayout(home)
        box.setContentsMargins(0, 0, 0, 0)
        box.setSpacing(0)
        box.addStretch(5)
        mascot = QLabel()
        picture = QPixmap(str(MASCOT))
        picture.setDevicePixelRatio(2)
        mascot.setPixmap(picture)
        box.addWidget(mascot, alignment=Qt.AlignCenter)
        box.addSpacing(16)
        self.greeting = label("", "name")
        self.greeting.ensurePolished()
        self.set_name(settings.user_name)
        box.addWidget(self.greeting, alignment=Qt.AlignCenter)
        box.addSpacing(6)
        box.addWidget(
            label("How can I help you today?", "prompt"), alignment=Qt.AlignCenter
        )
        box.addSpacing(26)
        shortcuts = QHBoxLayout()
        shortcuts.setSpacing(10)
        shortcuts.addStretch()
        self.shortcuts = [
            button("Time", "clock", "#ca5a23"),
            button("System info", "chip", "#30866c"),
            button("Desktop help", "screen", "#7163ac")
            if desktop
            else button("Date", "calendar", "#7163ac"),
        ]
        for item in self.shortcuts:
            item.setObjectName("chip")
            shortcuts.addWidget(item)
        shortcuts.addStretch()
        box.addLayout(shortcuts)
        box.addStretch(4)
        return home

    def set_name(self, name: str) -> None:
        text = hello(name)
        self.greeting.setToolTip(text)
        self.greeting.setText(
            self.greeting.fontMetrics().elidedText(text, Qt.ElideRight, 480)
        )

    def _composer(self, settings: Settings) -> QWidget:
        frame = QFrame(objectName="composer")
        row = QHBoxLayout(frame)
        row.setContentsMargins(12, 11, 12, 11)
        row.setSpacing(12)
        self.entry = QLineEdit()
        self.entry.setAccessibleName("Command or question")
        self.entry.setPlaceholderText(
            "Type a command…"
            if settings.llm_provider == "off"
            else "Ask a question or type a command…"
        )
        self.mic = button("", "mic", "#c74a19")
        self.send = button("", "up", "#ffffff")
        for item, name, title in (
            (self.mic, "mic", "Record a command"),
            (self.send, "send", "Send command"),
        ):
            item.setObjectName(name)
            item.setFixedSize(42, 42)
            item.setIconSize(QSize(22, 22))
            item.setAccessibleName(title)
            item.setToolTip(title)
        self.mic.setCheckable(True)
        self.send.setEnabled(False)
        row.addWidget(self.mic)
        row.addWidget(self.entry, 1)
        row.addWidget(self.send)
        return frame

    @cached_property
    def chat(self) -> QTextEdit:
        """Build the read-only transcript only when a command arrives."""
        chat = QTextEdit(readOnly=True, acceptRichText=False)
        chat.document().setMaximumBlockCount(80)
        chat.setAccessibleName("Conversation")
        self.pages.addWidget(chat)
        return chat

    def append(self, author: str, text: str, *, user: bool = False) -> None:
        """Insert literal text. Never interpret input or replies as rich text."""
        self.pages.setCurrentWidget(self.chat)
        self.clear.show()
        document = self.chat.document()
        cursor = QTextCursor(document)
        cursor.movePosition(QTextCursor.End)
        block = QTextBlockFormat()
        block.setAlignment(Qt.AlignRight if user else Qt.AlignLeft)
        block.setTopMargin(18)
        if document.isEmpty():
            cursor.setBlockFormat(block)
        else:
            cursor.insertBlock(block)
        title = QTextCharFormat()
        title.setFontWeight(QFont.Bold)
        title.setFontPointSize(10)
        title.setForeground(QColor("#716960" if user else "#c64718"))
        cursor.insertText(author, title)
        block.setTopMargin(5)
        cursor.insertBlock(block)
        cursor.insertText(text.replace("\n", "\u2028"), QTextCharFormat())
        self.scroll_to_end()

    def scroll_to_end(self) -> None:
        bar = self.chat.verticalScrollBar()
        bar.setValue(bar.maximum())

"""Window colors and the local appearance preference, independent of chat memory."""

from dataclasses import dataclass
from string import Template

from PySide6.QtCore import QSettings


@dataclass(frozen=True)
class Theme:
    background: str
    surface: str
    text: str
    muted: str
    icon: str
    border: str
    outline: str
    hover: str
    accent: str
    tint: str
    selection: str
    disabled: str
    inactive: str
    green: str
    purple: str

    def stylesheet(self) -> str:
        return _STYLE.substitute(vars(self))


LIGHT = Theme(
    background="#fcfaf7",
    surface="#ffffff",
    text="#302b28",
    muted="#706962",
    icon="#544f4a",
    border="#eae5df",
    outline="#ded7d0",
    hover="#f5eee7",
    accent="#b43d12",
    tint="#ffebdd",
    selection="#ffdec4",
    disabled="#978e87",
    inactive="#ede9e5",
    green="#30866c",
    purple="#7163ac",
)
DARK = Theme(
    background="#1c1b1e",
    surface="#29282d",
    text="#f7f3ed",
    muted="#c0b9b4",
    icon="#ded7d0",
    border="#37353b",
    outline="#49464d",
    hover="#38363d",
    accent="#ff9969",
    tint="#4c2e24",
    selection="#75412d",
    disabled="#948e98",
    inactive="#49464d",
    green="#70d3ae",
    purple="#b9a5ff",
)


def preferences() -> QSettings:
    return QSettings("Laddu", "Laddu")


_STYLE = Template("""
QWidget { color: $text; font-size: 15px; }
#window { background: $background; }
#header { border-bottom: 1px solid $border; }
#brand { font-size: 21px; font-weight: 700; }
#name { font-size: 34px; font-weight: 700; }
#prompt { font-size: 18px; color: $muted; }
#muted, #status, #provider, #notice { font-size: 13px; color: $muted; }
QMenu, QToolTip { background: $surface; color: $text;
                  border: 1px solid $outline; padding: 5px; }
QMenu::item { padding: 8px 22px 8px 12px; border-radius: 6px; }
QMenu::item:selected { background: $tint; color: $accent; }
QMenu::separator { height: 1px; background: $outline; margin: 4px 8px; }
QPushButton#choice { border: 1px solid $outline; border-radius: 14px;
                      padding: 6px 14px; background: $surface; }
QPushButton#confirm { background: #be451d; color: white; border-radius: 14px;
                       padding: 6px 14px; }
QPushButton#confirm:hover { background: #a43d19; }
#notice { color: $accent; }
#status { color: $accent; font-weight: 600; }
QPushButton { background: transparent; border: 1px solid transparent;
              border-radius: 9px; padding: 7px; font-size: 14px; }
QPushButton#theme { background: $surface; border-color: $outline;
                     border-radius: 17px; padding: 0; }
QPushButton#chip { border-color: $outline; background: $surface;
                    border-radius: 19px; padding: 9px 15px; }
QPushButton:hover, QPushButton#chip:hover, QPushButton#choice:hover,
QPushButton#theme:hover { background: $hover; }
QPushButton:checked { color: $accent; background: $tint; }
QPushButton:focus, QPushButton#chip:focus, QPushButton#theme:focus,
QPushButton#choice:focus { border-color: #f38c5b; }
QPushButton:disabled { color: $disabled; }
#composer { border: 1px solid $outline; background: $surface; border-radius: 24px; }
QLineEdit { background: transparent; font-size: 17px; border: none;
            placeholder-text-color: $muted; }
QLineEdit, QTextEdit { selection-background-color: $selection; selection-color: $text; }
QPushButton#send, QPushButton#mic { padding: 0; border-radius: 21px; }
QPushButton#send { background: #ed5c25; }
QPushButton#send:hover { background: #d64a18; }
QPushButton#send:disabled { background: $inactive; }
QPushButton#mic { background: $tint; }
QPushButton#mic:hover { background: $selection; }
QPushButton#mic:checked { background: #bf3e20; }
QTextEdit { border: none; background: transparent; font-size: 16px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 0; }
QScrollBar::handle:vertical { background: $disabled; min-height: 28px;
                               margin: 0 2px; border-radius: 4px; }
QScrollBar::handle:vertical:hover { background: $muted; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical,
QScrollBar::sub-page:vertical { background: transparent; }
""")

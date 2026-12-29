"""Resolve a small local command vocabulary before the question provider."""

import re
from collections.abc import Callable
from functools import partial
from time import monotonic

from laddu.core.command_router import MAX_COMMAND_LENGTH, Command, normalize
from laddu.platforms import base, desktop

_DISABLED = "Desktop controls are off. Restart Laddu with --desktop to enable them."
_HELP = (
    "Open calculator, terminal, browser, files, downloads, documents or pictures. "
    "Ask for volume or brightness, say volume up or brightness down, "
    "or say set volume to 30 percent. "
    "Mute, unmute, play music, pause music, next track, previous track, "
    "or lock screen."
)
_MEDIA = {
    "play music": "play",
    "resume music": "play",
    "pause music": "pause",
    "next track": "next",
    "previous track": "previous",
}
# Reserve malformed requests too, so a mistyped path or action stays local.
_RESERVED = re.compile(
    r"^(?:please )?(?:open|launch|run|execute|close|kill|delete|remove|sudo|"
    r"powershell|pwsh|cmd|wscript|cscript|rundll32|regedit|taskkill|"
    r"osascript|applescript|tell application|do shell script|zsh|bash|"
    r"shutdown|shut down|power off|restart|reboot|log out|logout|suspend|"
    r"lock|unlock|confirm lock|desktop|mute|unmute|play|pause|resume|"
    r"next track|previous track|(?:set |increase |decrease )?(?:the )?"
    r"(?:volume|brightness))\b"
)


def _message(text: str) -> Command:
    return Command(("desktop",), lambda: text)


class DesktopSkill:
    """Keep permission and a single expiring lock request scoped to one session."""

    def __init__(
        self,
        enabled: bool,
        clock: Callable[[], float] = monotonic,
        *,
        offline: bool = False,
    ) -> None:
        self.enabled = enabled
        self.offline = offline
        self._clock = clock
        self._lock_until: float | None = None

    def help_text(self) -> str:
        help_text = _HELP.replace("browser, ", "") if self.offline else _HELP
        return help_text if self.enabled else f"{_DISABLED} {help_text}"

    def cancel_pending(self) -> None:
        self._lock_until = None

    def resolve(self, text: str) -> Command | None:
        """Consume pending confirmation on every turn, even for other skills."""
        deadline, self._lock_until = self._lock_until, None
        if len(text) > MAX_COMMAND_LENGTH or not text.isprintable():
            return None
        phrase = normalize(text)
        if deadline is not None and phrase in ("cancel", "no", "yes", "confirm"):
            return _message("Screen lock cancelled.")
        if phrase == "confirm lock":
            if deadline is None or self._clock() >= deadline:
                return _message("No active lock request. Say lock screen first.")
            return Command(
                ("confirm lock",), lambda: desktop.backend().lock_screen(), exits=True
            )

        if self.offline and re.fullmatch(r"(open|launch) (the )?browser", phrase):
            return _message("Browser commands are unavailable in offline mode.")
        action = _action(phrase)
        lock = phrase in ("lock screen", "lock the screen", "lock my screen")
        if action is None and not lock:
            if _RESERVED.match(phrase) or re.match(
                r"^(?:[a-z]:[\\/]|\\\\|/|~/)", phrase
            ):
                return _message("Unsupported desktop command. Try 'desktop help'.")
            return None
        if not self.enabled:
            return _message(_DISABLED)
        if base.os_name() not in desktop.SUPPORTED:
            return _message("Desktop controls require Linux, Windows or macOS.")
        if lock:
            self._lock_until = self._clock() + 30
            return _message(
                "Say 'confirm lock' within 30 seconds to lock the screen "
                "and end this session, or say 'cancel'."
            )
        return action


def _action(phrase: str) -> Command | None:
    """Match complete phrases only. Never pass a free-form argument to the OS."""
    if match := re.fullmatch(
        r"(?:open|launch) (?:the )?"
        r"(calculator|terminal|browser|files|file manager|downloads|"
        r"documents|pictures)",
        phrase,
    ):
        target = "files" if match[1] == "file manager" else match[1]
        return Command(("open",), lambda: desktop.backend().open_target(target))
    if phrase in _MEDIA:
        return Command(("media",), lambda: desktop.backend().media(_MEDIA[phrase]))
    if phrase in ("mute", "mute volume", "unmute", "unmute volume"):
        return Command(
            ("mute",), lambda: desktop.backend().mute(phrase.startswith("mute"))
        )
    if match := re.fullmatch(
        r"(?:(?:what is|what's|check) (?:the |my )?)?(volume|brightness)(?: level)?",
        phrase,
    ):
        return Command(("level",), partial(desktop.read_level, match[1]))
    if match := re.fullmatch(r"(volume|brightness) (up|down)", phrase):
        return Command(("adjust",), partial(desktop.adjust, match[1], match[2] == "up"))
    if match := re.fullmatch(
        r"(increase|decrease) (?:the )?(volume|brightness)", phrase
    ):
        return Command(
            ("adjust",), partial(desktop.adjust, match[2], match[1] == "increase")
        )
    if match := re.fullmatch(
        r"set (?:the )?(volume|brightness) (?:to )?([0-9]{1,3})(?: ?%| percent)?",
        phrase,
    ):
        control, value = match[1], int(match[2])
        return Command(("set",), lambda: desktop.backend().set_level(control, value))
    return None

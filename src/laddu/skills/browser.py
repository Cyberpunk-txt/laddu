"""Recognize explicit browser commands before desktop and LLM fallback."""

import re
from collections.abc import Callable
from functools import partial
from time import monotonic

from laddu.browser import SEARCHES, SITES, Request
from laddu.browser.session import BrowserSession
from laddu.core.command_router import MAX_COMMAND_LENGTH, SENSITIVE, Command, normalize
from laddu.platforms import base, desktop

_DISABLED = "Browser automation is off. Start Laddu with --browser to enable it."
_OFFLINE = "Browser commands are unavailable in offline mode."
_HELP = (
    "Open Google, YouTube, Wikipedia or GitHub. Search Google or YouTube for a topic. "
    "Say go back, go forward, refresh page, new tab, next tab, previous tab, "
    "close tab or close browser. Searches go to the named site."
)
_ACTIONS = {
    "new tab": "new",
    "open new tab": "new",
    "open a new tab": "new",
    "next tab": "next",
    "previous tab": "previous",
    "go back": "back",
    "go forward": "forward",
    "refresh": "refresh",
    "refresh page": "refresh",
    "reload page": "refresh",
    "close tab": "close",
    "close browser": "quit",
}
_RESERVED = re.compile(
    r"^(?:(?:can|could|would) you )?(?:please )?(?:browser|search|google|"
    r"youtube|visit|navigate|go to|go back|go forward|refresh|reload|"
    r"(?:open|launch) (?:https?:|www\.|google|youtube|github|wikipedia)|"
    r"(?:new|next|previous|switch|close) tab|confirm close|"
    r"(?:https?|javascript|file|data):|www\.)",
    re.I,
)


def _message(text: str) -> Command:
    return Command(("browser",), lambda: text)


def _parse(text: str, phrase: str) -> Request | None:
    if phrase in _ACTIONS:
        return Request(_ACTIONS[phrase])
    for name in SITES:
        if phrase == f"open {name.casefold()}":
            return Request("visit", name)
    match = re.fullmatch(r"search (google|youtube) for (.+)", text, re.I)
    if match:
        query = match[2].strip()
        if (
            len(query) > 160
            or not query
            or SENSITIVE.search(query)
            or re.search(r"(?:https?|file|javascript|data):|www\.", query, re.I)
        ):
            return None
        for site in SEARCHES:
            if match[1].casefold() == site.casefold():
                return Request("search", site, query)
    return None


class BrowserSkill:
    """Only explicit requests may start or control Laddu's temporary browser."""

    def __init__(
        self,
        enabled: bool,
        clock: Callable[[], float] = monotonic,
        *,
        offline: bool = False,
    ) -> None:
        self.offline = offline
        self.enabled = enabled and not offline
        self.session = BrowserSession()
        self._clock = clock
        self._pending: tuple[Request, float] | None = None

    def help_text(self) -> str:
        if self.offline:
            return _OFFLINE
        return _HELP if self.enabled else f"{_DISABLED} {_HELP}"

    @property
    def confirmation(self) -> str | None:
        return "confirm close" if self._pending else None

    def cancel_pending(self) -> None:
        self._pending = None

    def resolve(self, text: str) -> Command | None:
        pending, self._pending = self._pending, None
        if len(text) > MAX_COMMAND_LENGTH or not text.isprintable():
            return None
        phrase = normalize(text)
        if pending and phrase in ("no", "yes", "cancel", "confirm"):
            return _message("Browser close cancelled.")
        if phrase == "confirm close":
            if not pending or self._clock() >= pending[1]:
                return _message("No active browser close request.")
            return Command(("confirm close",), partial(self._run, pending[0]))

        clean = " ".join(text.split()).rstrip("!?.").rstrip()
        request = _parse(clean, phrase)
        if self.enabled and re.fullmatch(r"(open|launch) (the )?browser", phrase):
            request = Request("new")
        if self.offline and (request or _RESERVED.match(phrase)):
            return _message(_OFFLINE)
        if not request:
            if _RESERVED.match(phrase):
                return _message("Unsupported browser request. Try 'browser help'.")
            return None
        if not self.enabled:
            return _message(_DISABLED)
        if base.os_name() not in desktop.SUPPORTED:
            return _message("Browser automation requires Linux, Windows or macOS.")
        if request.action in ("close", "quit"):
            if not self.session.running:
                return _message("No Laddu browser is open.")
            self._pending = request, self._clock() + 30
            target = (
                "the selected Laddu tab"
                if request.action == "close"
                else "all Laddu tabs"
            )
            return _message(
                f"To close {target}, say 'confirm close' next within 30 seconds "
                "or say 'cancel'."
            )
        return Command(("browser",), partial(self._run, request))

    def _run(self, request: Request) -> str:
        if not self.session.running and request.action not in (
            "visit",
            "search",
            "new",
        ):
            return "No Laddu browser is open."
        desktop.backend().require_unlocked()
        return self.session.perform(request)

"""Local, explicit memory commands shared by keyboard and speech."""

import re
from collections.abc import Callable
from dataclasses import dataclass
from time import monotonic

from laddu.core.command_router import MAX_COMMAND_LENGTH, Reply, normalize
from laddu.core.memory import MAX_KEY, MAX_VALUE, MemoryStore, MemoryUnavailable

HELP = (
    "Say 'call me Sam', 'remember my favorite color is blue', "
    "'recall favorite color', 'show memories', 'forget favorite color', "
    "or 'clear memories'. Set reply style to brief, steps or standard. "
    "With Ollama, try 'using my favorite color, suggest an outfit'."
)
_RESERVED = re.compile(
    r"^(?:follow[ -]up[,:]? )?(?:hey laddu,? )?"
    r"(?:(?:can|could|would|do) you )?(?:please )?"
    r"(?:remember|recall|forget|memory|memories|call me|my name is|save my|"
    r"tell me my|don't forget|my (?:password|api key|pin|token) is|"
    r"what (?:do you remember|do you know about me|do i like|do i prefer|"
    r"is my|are my)|what's my|who am i|"
    r"(?:show|list|clear|delete|erase|view) (?:all )?(?:my )?memor(?:y|ies)|"
    r"(?:set )?(?:my )?reply style|confirm (?:update|clear|forget)|"
    r"(?:using|use) (?:my|memory))\b"
)
_SECRET = re.compile(
    r"\b(?:passwords?|passphrases?|passcodes?|pin|secrets?|tokens?|"
    r"(?:api|private|access|secret)[ _-]?keys?|credit card|debit card|"
    r"card number|cvv|one.time code|otp|recovery phrase|seed phrase)\b|"
    r"\bsk-[\w-]{8,}|(?:\d[ -]?){13,}",
    re.I,
)
_LIST = {
    "show memories",
    "list memories",
    "show my memories",
    "what do you remember",
    "what do you remember about me",
    "what do you know about me",
    "list my memories",
}
_CLEAR = {
    "clear memories",
    "clear my memories",
    "clear all my memories",
    "clear memory",
    "clear all memories",
    "forget everything",
    "forget all memories",
}


@dataclass(frozen=True)
class LocalQuestion:
    """One explicitly selected detail for a single local model request."""

    question: str
    key: str
    value: str


@dataclass
class Pending:
    action: str
    until: float
    snapshot: dict[str, str]
    key: str | None
    value: str | None


class MemorySkill:
    def __init__(
        self,
        store: MemoryStore | None,
        default_name: str,
        clock: Callable[[], float] = monotonic,
    ) -> None:
        self.store = store
        self.default_name = default_name
        self._clock = clock
        self._pending: Pending | None = None
        self._profile: dict[str, str] = {}
        if store is not None:
            try:
                self._load(store.read())
            except MemoryUnavailable:
                # A bad database must not disable unrelated commands.
                pass

    def _load(self, rows: dict[str, str]) -> None:
        self._profile = {k: rows[k] for k in ("name", "reply style") if k in rows}

    @property
    def name(self) -> str:
        return self._profile.get("name", self.default_name)

    @property
    def style(self) -> str:
        return self._profile.get("reply style", "standard")

    @property
    def confirmation(self) -> str | None:
        return f"confirm {self._pending.action}" if self._pending else None

    def help_text(self) -> str:
        return HELP if self.store else "Memory is off for this session."

    def cancel_pending(self) -> None:
        self._pending = None

    def handle(self, text: str) -> Reply | LocalQuestion | None:
        """Consume pending consent on every input. Reserve malformed commands too."""
        pending, self._pending = self._pending, None
        if len(text) > MAX_COMMAND_LENGTH or not text.isprintable():
            return None
        phrase = normalize(text)
        if pending and phrase in {"cancel", "yes", "no", "confirm"}:
            return Reply("Memory change cancelled.")
        if not _RESERVED.match(phrase):
            return None
        if self.store is None:
            return Reply("Memory is off for this session.")
        if phrase in ("memory help", "memory commands", "memory"):
            return Reply(HELP)
        if _SECRET.search(phrase):
            return Reply("Keep passwords and sensitive details out of memory.")
        try:
            if phrase.startswith("confirm "):
                if (
                    not pending
                    or phrase != f"confirm {pending.action}"
                    or self._clock() >= pending.until
                ):
                    return Reply("No matching memory change is pending.")
                return self._change(pending)
            rows = self.store.read()
            self._load(rows)
            clean = " ".join(text.replace("’", "'").split()).rstrip("?.!").rstrip()
            return self._command(phrase, clean, rows)
        except MemoryUnavailable as error:
            return Reply(str(error))

    def _command(
        self, phrase: str, text: str, rows: dict[str, str]
    ) -> Reply | LocalQuestion:
        if phrase in _LIST:
            if not rows:
                return Reply("No memories saved. Try 'memory help'.")
            details = "\n".join(f"{k}: {v}" for k, v in rows.items())
            return Reply(
                "Saved on this device\n" + details,
                spoken="Your saved memories are on screen.",
            )
        if phrase in _CLEAR:
            if not rows:
                return Reply("No memories saved.")
            return self._request("clear", rows, None, None)
        if phrase in ("who am i", "what is my name", "what's my name"):
            return Reply(f"Your name is {self.name}.")
        if match := re.fullmatch(r"call me (.+)", text, re.I):
            return self._save("name", match[1], rows)
        if match := re.fullmatch(
            r"remember (?:that )?I (like|prefer) (.+)", text, re.I
        ):
            key = "likes" if match[1].casefold() == "like" else "preference"
            return self._save(key, match[2], rows)
        if phrase in ("what do i like", "what do i prefer"):
            key = "likes" if phrase.endswith("like") else "preference"
            if key in rows:
                return Reply(f"You {phrase.split()[-1]} {rows[key]}.")
            return Reply("I don't have that detail saved.")
        if match := re.fullmatch(r"set (?:my )?reply style to (.+)", phrase):
            return self._save("reply style", match[1], rows)
        if match := re.fullmatch(
            r"remember (?:that )?(?:my )?(.+?) is (.+)", text, re.I
        ):
            return self._save(match[1].casefold(), match[2], rows)
        if match := re.fullmatch(r"(recall|forget|what is my|what's my) (.+)", phrase):
            key = match[2].removeprefix("my ")
            if key not in rows:
                return Reply("I don't have that detail saved.")
            if match[1] == "forget":
                return self._request("forget", rows, key, None)
            return Reply(f"Your {key} is {rows[key]}.")
        if match := re.fullmatch(r"using my ([^,]+), (.+)", text, re.I):
            key = match[1].casefold()
            if key not in rows:
                return Reply("I don't have that detail saved.")
            return LocalQuestion(match[2], key, rows[key])
        return Reply("Try 'memory help' for supported memory commands.")

    def _save(self, key: str, value: str, rows: dict[str, str]) -> Reply:
        if len(key) > MAX_KEY or not re.fullmatch(r"[\w][\w '’-]*", key):
            return Reply(f"Use a simple memory label up to {MAX_KEY} characters.")
        limit = 80 if key == "name" else MAX_VALUE
        if not 1 <= len(value) <= limit:
            return Reply(f"Use a value of 1 to {limit} characters.")
        if key == "reply style":
            value = value.casefold()
            if value not in ("brief", "steps", "standard"):
                return Reply("Choose brief, steps or standard.")
        if key in rows:
            if rows[key] == value:
                return Reply("That detail is already saved.")
            return self._request("update", rows, key, value)
        return self._change(Pending("save", 0, rows, key, value))

    def _request(
        self, action: str, rows: dict[str, str], key: str | None, value: str | None
    ) -> Reply:
        self._pending = Pending(action, self._clock() + 30, rows, key, value)
        target = f"your {key}" if key else "all saved memories"
        return Reply(
            f"To {action} {target}, say 'confirm {action}' next "
            "within 30 seconds, or say 'cancel'."
        )

    def _change(self, change: Pending) -> Reply:
        assert self.store is not None
        rows = self.store.change(change.snapshot, change.key, change.value)
        self._load(rows)
        if change.key is None:
            return Reply("All saved memories cleared.")
        if change.value is None:
            return Reply(f"Forgot your {change.key}.")
        if change.key == "name":
            return Reply(f"I'll call you {self.name}.")
        return Reply(f"Saved your {change.key} on this device.")

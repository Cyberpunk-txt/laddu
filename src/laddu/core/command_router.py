"""Match complete phrases against a fixed set of local handlers."""

import re
from collections.abc import Callable
from dataclasses import dataclass

MAX_COMMAND_LENGTH = 256
# Exact device queries take precedence over the "what is my ..." memory alias.
LEVEL_QUERY = re.compile(
    r"(?:(?:what is|what's|check) (?:the |my )?)?(volume|brightness)(?: level)?"
)
# Reject credential-shaped values while allowing general questions about security.
CREDENTIAL = re.compile(
    r"\bsk-[\w-]{8,}|(?:\d[ -]?){13,}|"
    r"(?:\b|_)(?:password|passphrase|passcode|pin|token|otp|cvv|"
    r"(?:api|private|access|secret)[ _-]?key)\s*(?:[:=]|\bis\b)\s*\S+|"
    r"\bbearer\s+\S{8,}",
    re.I,
)
SENSITIVE = re.compile(
    r"\b(?:passwords?|passphrases?|passcodes?|pin|secrets?|tokens?|"
    r"(?:api|private|access|secret)[ _-]?keys?|credit card|debit card|"
    r"card number|cvv|one.time code|otp|recovery phrase|seed phrase)\b|"
    r"\bsk-[\w-]{8,}|(?:\d[ -]?){13,}",
    re.I,
)


@dataclass(frozen=True)
class Reply:
    """Signal when to end the session without matching the farewell text."""

    text: str
    should_exit: bool = False
    spoken: str | None = None

    @property
    def speech(self) -> str:
        """Allow a private on-screen result to have a shorter spoken reply."""
        return self.text if self.spoken is None else self.spoken


@dataclass(frozen=True)
class Command:
    """A primary phrase and any aliases share a single action."""

    phrases: tuple[str, ...]
    run: Callable[[], str]
    exits: bool = False


def normalize(text: str) -> str:
    words = text.casefold().replace("’", "'").split()
    return " ".join(words).rstrip("?!.").rstrip()


class CommandRouter:
    """Use the same command definitions for lookup and help."""

    def __init__(self, commands: list[Command]) -> None:
        self._commands = [*commands, Command(("help",), self.help_text)]
        self._lookup: dict[str, Command] = {}
        for command in self._commands:
            for phrase in command.phrases:
                key = normalize(phrase)
                if not key or key in self._lookup:
                    raise ValueError(f"Invalid or duplicate command phrase: {phrase!r}")
                self._lookup[key] = command

    def resolve(self, text: str) -> Command | None:
        """Ignore case and extra whitespace, rejecting oversized input."""
        if len(text) > MAX_COMMAND_LENGTH:
            return None
        return self._lookup.get(normalize(text))

    def help_text(self) -> str:
        """List every accepted phrase, grouping aliases together."""
        lines = ["Here are the commands I currently support."]
        lines.extend("  " + " / ".join(cmd.phrases) for cmd in self._commands)
        return "\n".join(lines)

"""Verify complete-phrase matching and registration invariants."""

import pytest

from laddu.core.command_router import MAX_COMMAND_LENGTH, Command, CommandRouter


@pytest.mark.parametrize("text", ["hello", "  HeLLo? ", "HI!", "hi."])
def test_normalization_and_aliases(text: str) -> None:
    command = Command(("hello", "hi"), lambda: "ok")
    router = CommandRouter([command])
    assert router.resolve(text) is command
    assert "hello / hi" in router.help_text()


def test_whitespace_and_apostrophes() -> None:
    command = Command(("what's today's date",), lambda: "ok")
    router = CommandRouter([command])
    assert router.resolve("  WHAT’S\t Today’s   Date ?") is command


@pytest.mark.parametrize(
    "text",
    [
        "",
        "exit now",
        "please exit",
        "exit && echo hello",
        "exit\x00",
        "exit" + " " * MAX_COMMAND_LENGTH,
    ],
)
def test_reject_partial_unsafe_or_oversized_text(text: str) -> None:
    router = CommandRouter([Command(("exit",), lambda: "bye", exits=True)])
    assert router.resolve(text) is None


@pytest.mark.parametrize("alias", ["", "  ", "help", "HELLO!"])
def test_reject_empty_and_duplicate_phrases(alias: str) -> None:
    with pytest.raises(ValueError):
        CommandRouter([Command(("hello", alias), lambda: "ok")])

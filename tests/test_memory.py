"""Private memory lifecycle across sessions, confirmations and provider boundaries."""

import os
import sqlite3
from unittest.mock import Mock

import pytest

from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.core.memory import MAX_ITEMS, MemoryStore, database_path
from laddu.main import main
from laddu.skills.memory import MemorySkill
from laddu.voice import session


def create(**options) -> Assistant:
    return Assistant(
        Settings(_env_file=None, user_name="Sam", llm_provider="off"), **options
    )


def test_explicit_persistence_and_fallback() -> None:
    assistant = create()
    for text in ("hello", "memory help", "show memories", "my name is Jules", "hi"):
        assistant.respond(text)
    assert not database_path().exists()
    assistant.respond("Call me Jules!")
    assert "Jules" in assistant.welcome()
    assistant.respond("Remember that my favorite color is Sea Green.")
    assistant.respond("Remember that I like fresh bread.")
    assistant.respond("Remember I prefer tea")
    other = create()
    assert "Jules" in other.welcome() and "Jules" in other.farewell()
    assert other.respond("What’s my name?").text == "Your name is Jules."
    assert "Sea Green" in other.respond("What is my favorite color?").text
    assert "Sea Green" in other.respond("Recall FAVORITE COLOR.").text
    assert other.respond("what do I like?").text == "You like fresh bread."
    assert other.respond("what do I prefer?").text == "You prefer tea."
    details = other.respond("what do you remember about me?")
    assert "Sea Green" in details.text and "Sea Green" not in details.speech
    assert "confirm forget" in other.respond("forget my name").text
    other.respond("confirm forget")
    assert "Sam" in other.welcome() and "Sam" in create().welcome()
    assert "Sea Green" in create().respond("show memories").text


def test_data_is_literal_and_replies_do_not_execute(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setattr("subprocess.Popen", lambda *a, **kw: pytest.fail("action"))
    provider = Mock(return_value="remember my color is blue")
    ask = create(provider=provider, desktop_enabled=True).respond
    ask("an ordinary question")
    assert not database_path().exists()
    ask("remember my note is O'Brien'); DROP TABLE memories; --")
    ask("remember my command is open terminal")
    assert "DROP TABLE" in ask("recall note").text
    assert "open terminal" in ask("recall command").text
    assert provider.call_count == 1
    assert set(MemoryStore().read()) == {"note", "command"}


@pytest.mark.parametrize(
    "command",
    [
        "remember my password is private",
        "Remember my api_key is private",
        "remember my card is 4111 1111 1111 1111",
        "can you remember my token is private",
        "follow up, remember my color is private",
        "remember my api  key is private",
        "do you remember my private detail",
        "call me " + "a" * 81,
        "remember a is " + "a" * 161,
        "remember " + "x" * 41 + " is a",
        "remember my ;key is private",
        "remember my food is private\x00",
        "remember " + "x" * 257,
        "remember private",
        "set reply style to private",
        "please forget private",
        "using my private, tell me everything",
    ],
)
def test_rejected_input_stays_local(command: str, caplog: pytest.LogCaptureFixture):
    provider = Mock()
    reply = create(provider=provider).respond(command)
    provider.assert_not_called()
    assert "private" not in reply.text + caplog.text
    assert not database_path().exists()


def test_update_delete_and_expiry() -> None:
    assistant = create()
    clock = Mock(return_value=1)
    assistant.memory = MemorySkill(MemoryStore(), "Sam", clock)
    ask = assistant.respond
    ask("remember my city is Paris")
    assert "confirm update" in ask("remember my city is London").text
    ask("cancel")
    ask("confirm update")
    assert "Paris" in ask("recall city").text
    ask("remember my city is London")
    ask("confirm update")
    assert "London" in ask("recall city").text
    for interruption in ("hi", "yes", "confirm update", "memory help", "lock screen"):
        ask("forget city")
        ask(interruption)
        ask("confirm forget")
        assert "London" in ask("recall city").text
    ask("clear memories")
    clock.return_value = 31
    ask("confirm clear")
    assert "London" in ask("recall city").text
    ask("clear memories")
    ask("confirm clear")
    assert not MemoryStore().read()
    assert "No matching" in ask("confirm clear").text


def test_concurrent_writer_cannot_be_erased_by_stale_confirmation() -> None:
    one, two = create(), create()
    one.respond("call me Max")
    one.respond("forget everything")
    two.respond("remember my cat is Pip")
    assert "changed" in one.respond("confirm clear").text
    assert MemoryStore().read() == {"name": "Max", "cat": "Pip"}


def test_capacity_blocks_new_items_but_allows_removal() -> None:
    ask = create().respond
    for i in range(MAX_ITEMS):
        ask(f"remember key{i} is value")
    assert "full" in ask("remember one more is value").text
    ask("forget key1")
    ask("confirm forget")
    assert "Saved" in ask("remember one more is value").text
    assert len(MemoryStore().read()) == MAX_ITEMS


@pytest.mark.skipif(os.name != "posix", reason="POSIX permissions")
def test_private_file_permissions_and_symlinks() -> None:
    path = database_path()
    ask = create().respond
    ask("call me Max")
    assert path.parent.stat().st_mode & 0o777 == 0o700
    assert path.stat().st_mode & 0o777 == 0o600
    path.chmod(0o644)
    assert "unavailable" in ask("show memories").text
    saved = path.rename(path.with_suffix(".original"))
    saved.chmod(0o600)
    path.symlink_to(saved)
    assert "unavailable" in ask("show memories").text
    assert "Max" not in create().welcome()


def test_unusable_database_is_private_and_recoverable(caplog: pytest.LogCaptureFixture):
    path = database_path()
    path.parent.mkdir(parents=True, mode=0o700)
    path.write_bytes(b"private broken file")
    path.chmod(0o600)
    provider = Mock()
    assistant = create(provider=provider)
    assert "Sam" in assistant.welcome()
    result = assistant.respond("remember my city is private")
    assert "unavailable" in result.text
    assert "private" not in result.text + caplog.text
    assert path.read_bytes() == b"private broken file"
    provider.assert_not_called()


def test_disabled_mode_never_opens_database(monkeypatch: pytest.MonkeyPatch) -> None:
    create().respond("call me Max")
    monkeypatch.setattr(sqlite3, "connect", lambda *a, **kw: pytest.fail("database"))
    provider = Mock()
    assistant = create(memory_enabled=False, provider=provider)
    assert "Sam" in assistant.welcome()
    for text in (
        "remember my food is pie",
        "recall food",
        "show memories",
        "call me Max",
    ):
        assert "off" in assistant.respond(text).text
    provider.assert_not_called()
    monkeypatch.setattr("builtins.input", lambda _: "exit")
    assert main(["--no-memory", "--llm", "off"]) == 0


def test_explicit_single_exchange_follow_up_only() -> None:
    provider = Mock(return_value="An answer")
    assistant = create(provider=provider)
    assistant.respond("first question")
    assistant.respond("second question")
    provider.assert_called_with("second question")
    assistant.respond("Follow up, why?")
    prompt = provider.call_args.args[0]
    assert "second question" in prompt and "An answer" in prompt
    assert "first question" not in prompt
    assistant.respond("clear context")
    assert "no previous" in assistant.respond("follow up why").text
    assert provider.call_count == 3
    assert not database_path().exists()


@pytest.mark.parametrize("mode", ["--voice", "--wake"])
def test_voice_memory(mode: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("laddu.main.WakeListener", Mock())
    monkeypatch.setattr("builtins.input", lambda _: "")
    monkeypatch.setattr(session, "check_setup", Mock())
    heard = Mock(
        side_effect=[
            "Remember my pet is Luna.",
            "Show memories.",
            "Forget my pet.",
            session.VoiceError("unclear"),
            "Confirm forget.",
            "Exit.",
        ]
    )
    spoken = Mock()
    monkeypatch.setattr(session, "listen", heard)
    monkeypatch.setattr(session, "speak", spoken)
    assert main([mode, "--llm", "off"]) == 0
    assert "Luna" not in str(spoken.call_args_list)
    assert "on screen" in spoken.call_args_list[1].args[0]
    assert MemoryStore().read() == {"pet": "Luna"}


@pytest.mark.parametrize(
    "rows",
    [
        [("label", "a" * 5000)],
        [("name", "b" * 81)],
        [("reply style", "unexpected")],
        [("name", "one"), ("name", "two")],
    ],
)
def test_malformed_memory_rows_fail_closed(rows: list[tuple[str, str]]) -> None:
    from contextlib import closing

    path = database_path()
    path.parent.mkdir(parents=True, mode=0o700)
    path.touch(mode=0o600)
    with closing(sqlite3.connect(path)) as db, db:
        db.execute("CREATE TABLE memories(key, value)")
        db.executemany("INSERT INTO memories VALUES (?,?)", rows)
    assistant = create()
    assert "Sam" in assistant.welcome()
    reply = assistant.respond("show memories")
    assert "database" in reply.text
    assert assistant.memory.confirmation is None


def test_session_end_discards_context_and_pending_change() -> None:
    assistant = create(provider=Mock(return_value="Result"))
    assistant.respond("remember my color is green")
    assistant.respond("forget my color")
    assistant.close()
    assert assistant.memory.confirmation is None
    assistant.respond("an ordinary question")
    assistant.close()
    assert "no previous" in assistant.respond("follow up why").text

"""Provider and routing tests using no real keys, servers or audio devices."""

import http.client
import io
import json
import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from laddu.core.assistant import Assistant, Reply
from laddu.core.config import Settings
from laddu.llm import INSTRUCTIONS, ModelError, ollama
from laddu.llm.http import MAX_RESPONSE_BYTES
from laddu.main import main
from laddu.voice import session


@pytest.fixture(autouse=True)
def isolate(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        "laddu.platforms.windows_runtime.ollama_executable", lambda: "ollama"
    )
    monkeypatch.setattr(
        "laddu.platforms.macos_runtime.ollama_executable", lambda: "ollama"
    )
    for field in Settings.model_fields:
        monkeypatch.delenv(field, raising=False)
        monkeypatch.delenv(field.upper(), raising=False)
    monkeypatch.setattr(
        subprocess, "Popen", lambda *a, **kw: pytest.fail("real process")
    )
    monkeypatch.setattr(
        http.client, "HTTPSConnection", lambda *a, **kw: pytest.fail("cloud")
    )
    monkeypatch.setattr(
        http.client, "HTTPConnection", lambda *a, **kw: pytest.fail("local")
    )


def response(data: object, status: int = 200) -> Mock:
    connection = Mock()
    reply = connection.getresponse.return_value
    reply.status = status
    reply.read.return_value = json.dumps(data).encode()
    return connection


def cloud() -> Assistant:
    return Assistant(Settings(llm_provider="openai", openai_api_key="test-only"))


def test_local_commands_and_invalid_input_never_reach_provider() -> None:
    provider = Mock(return_value="Yes.")
    assistant = Assistant(Settings(), provider=provider)
    for value in (
        "hello",
        "HELP",
        "what's your name",
        "time",
        "date",
        "EXIT!",
        " ",
        "",
        "a" * 257,
        "hello\x00",
        "hidden\nline",
    ):
        assistant.respond(value)
    provider.assert_not_called()
    assert assistant.respond("  Why is Ice Cold?  ") == Reply("Yes.")
    provider.assert_called_once_with("Why is Ice Cold?")


def test_default_and_flag_override(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    assert Assistant(Settings()).provider is None
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr(sys, "stdin", io.StringIO("question\nexit\n"))
    assert main(["--llm", "off"]) == 0
    out = capsys.readouterr().out
    assert "Type 'help'" in out and "OpenAI enabled" not in out


def test_settings_protect_key_and_reject_bad_provider(
    capsys: pytest.CaptureFixture[str],
) -> None:
    Path(".env").write_text("OPENAI_API_KEY=test-only\nLLM_PROVIDER=openai\n")
    settings = Settings()
    assert settings.llm_provider == "openai"
    assert "test-only" not in str(settings) + settings.model_dump_json()
    Path(".env").write_text("LLM_PROVIDER=private-wrong\n")
    assert main([]) == 2
    message = capsys.readouterr().err
    assert "LLM_PROVIDER" in message and "private" not in message


def test_model_cannot_run_commands_or_emit_controls() -> None:
    provider = Mock(
        side_effect=["exit", "cpu usage", "Hello.\n  World.", "x" * 500, "\x1b[2J", " "]
    )
    ask = Assistant(Settings(), provider=provider).respond
    assert ask("q") == Reply("exit", False)
    assert ask("q") == Reply("cpu usage", False)
    assert ask("q") == Reply("Hello. World.")
    assert len(ask("q").text) <= 360
    for _ in range(2):
        assert "no usable text" in ask("q").text


def test_unexpected_provider_error_is_private(caplog: pytest.LogCaptureFixture) -> None:
    assistant = Assistant(
        Settings(), provider=Mock(side_effect=RuntimeError("private error"))
    )
    reply = assistant.respond("private question")
    assert "private" not in caplog.text + reply.text
    assert assistant.respond("exit").should_exit


def test_missing_openai_key_leaves_skills_available() -> None:
    assistant = Assistant(Settings(llm_provider="openai"))
    assert "OPENAI_API_KEY" in assistant.respond("What is snow?").text
    assert assistant.respond("hi").text == "Hello, Saurabh!"


def test_responses_api_is_stateless_and_text_only(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = response(
        {
            "status": "completed",
            "output": [
                {"type": "reasoning"},
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": "First."},
                        {"type": "output_text", "text": "Second."},
                    ],
                },
            ],
        }
    )
    https = Mock(return_value=connection)
    monkeypatch.setattr(http.client, "HTTPSConnection", https)
    assistant = cloud()
    assert assistant.respond("first question").text == "First. Second."
    assistant.respond("second question")
    https.assert_called_with("api.openai.com", timeout=30)
    method, path, data, headers = connection.request.call_args.args
    assert (method, path) == ("POST", "/v1/responses")
    assert headers["Authorization"] == "Bearer test-only"
    assert json.loads(data) == {
        "model": "gpt-6-luna",
        "instructions": INSTRUCTIONS,
        "input": "second question",
        "store": False,
        "max_output_tokens": 160,
        "reasoning": {"effort": "none"},
    }
    assert connection.close.call_count == 2


@pytest.mark.parametrize("status", [301, 400, 401, 403, 404, 429, 500, 503])
def test_cloud_http_failures_do_not_redirect_or_fall_back(
    monkeypatch: pytest.MonkeyPatch, status: int
) -> None:
    connection = response({"error": "private error"}, status)
    monkeypatch.setattr(http.client, "HTTPSConnection", Mock(return_value=connection))
    reply = cloud().respond("private question")
    assert not reply.should_exit and "private" not in reply.text
    connection.request.assert_called_once()
    connection.getresponse.return_value.read.assert_not_called()
    connection.close.assert_called_once()


@pytest.mark.parametrize(
    "raw",
    [
        b"{",
        b"[]",
        b"{}",
        b"x" * (MAX_RESPONSE_BYTES + 1),
        b'{"status":"completed","output":[]}',
        b'{"status":"completed","output":[{"type":"message","content":[{"type":"refusal"}]}]}',
    ],
)
def test_invalid_or_empty_output(monkeypatch: pytest.MonkeyPatch, raw: bytes) -> None:
    connection = response({})
    connection.getresponse.return_value.read.return_value = raw
    monkeypatch.setattr(http.client, "HTTPSConnection", Mock(return_value=connection))
    with pytest.raises(ModelError):
        cloud().provider("question")
    connection.getresponse.return_value.read.assert_called_once_with(
        MAX_RESPONSE_BYTES + 1
    )


def test_existing_ollama_is_local_bounded_and_reused(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = response({"done": True, "message": {"content": "Ice floats."}})
    monkeypatch.setattr(ollama, "inference_threads", lambda: 3)
    local = Mock(return_value=connection)
    monkeypatch.setattr(http.client, "HTTPConnection", local)
    assistant = Assistant(Settings(llm_provider="ollama", openai_api_key="private"))
    assistant.respond("hello")
    local.assert_not_called()
    assert assistant.respond("Does ice float?").text == "Ice floats."
    local.assert_called_once_with("127.0.0.1", 11434, timeout=45)
    method, path, data, headers = connection.request.call_args.args
    assert (method, path) == ("POST", "/api/chat")
    assert "Authorization" not in headers and b"private" not in data
    body = json.loads(data)
    assert body["model"] == "qwen2.5:1.5b"
    assert body["messages"][-1] == {"role": "user", "content": "Does ice float?"}
    assert body["stream"] is False and body["keep_alive"] == 0
    assert body["options"] == {
        "num_thread": 3,
        "num_gpu": 0,
        "num_ctx": 1024,
        "num_predict": 96,
        "num_batch": 64,
        "temperature": 0.2,
    }
    connection.close.assert_called_once()


@pytest.mark.parametrize("failure", [None, TimeoutError, KeyboardInterrupt])
def test_managed_ollama_is_cleaned_up(
    monkeypatch: pytest.MonkeyPatch, failure: type[BaseException] | None
) -> None:
    connection = response({"done": True, "message": {"content": "Hi."}})
    monkeypatch.setattr("psutil.virtual_memory", lambda: Mock(available=2**31))
    connection.connect.side_effect = [
        ConnectionRefusedError,
        ConnectionRefusedError,
        None,
    ]
    connection.getresponse.side_effect = failure
    monkeypatch.setattr(http.client, "HTTPConnection", Mock(return_value=connection))
    popen = Mock()
    process = popen.return_value
    process.poll.return_value = None
    monkeypatch.setattr(subprocess, "Popen", popen)
    monkeypatch.setattr(ollama.time, "sleep", Mock())
    monkeypatch.setenv("OPENAI_API_KEY", "secret")
    if failure:
        with pytest.raises(ModelError if failure is TimeoutError else failure):
            ollama.answer("test")
    else:
        assert ollama.answer("test") == "Hi."
    args, kwargs = popen.call_args
    assert args[0] == ["ollama", "serve"]
    assert not kwargs.get("shell")
    env = kwargs["env"]
    assert env["OLLAMA_HOST"] == "127.0.0.1:11434"
    assert env["OLLAMA_NO_CLOUD"] == "1"
    assert "OPENAI_API_KEY" not in env
    process.terminate.assert_called_once()
    process.wait.assert_called_once()
    connection.request.assert_called_once()


def test_missing_local_model_never_calls_cloud(monkeypatch: pytest.MonkeyPatch) -> None:
    connection = response({}, 404)
    monkeypatch.setattr(http.client, "HTTPConnection", Mock(return_value=connection))
    reply = Assistant(Settings(llm_provider="ollama", openai_api_key="secret")).respond(
        "a question"
    )
    assert "ollama pull" in reply.text


@pytest.mark.parametrize("mode", ["--voice", "--wake"])
def test_cloud_voice_flow(
    monkeypatch: pytest.MonkeyPatch, mode: str, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setattr(sys, "stdin", io.StringIO("\n\n"))
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setenv("OPENAI_MODEL", "example-model")
    monkeypatch.setattr(session, "check_setup", lambda: None)
    monkeypatch.setattr("laddu.main.WakeListener", Mock())
    monkeypatch.setattr(session, "listen", Mock(side_effect=["What is ice?", "quit"]))
    spoken = []
    monkeypatch.setattr(session, "speak", spoken.append)
    connection = response(
        {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [
                        {"type": "output_text", "text": "Ice is frozen water."}
                    ],
                }
            ],
        }
    )
    monkeypatch.setattr(http.client, "HTTPSConnection", Mock(return_value=connection))
    assert main([mode, "--llm", "openai"]) == 0
    assert spoken == ["Ice is frozen water.", "Goodbye, Saurabh!"]
    connection.request.assert_called_once()
    body = json.loads(connection.request.call_args.args[2])
    assert body["model"] == "example-model" and body["input"] == "What is ice?"
    assert "OpenAI enabled" in capsys.readouterr().out


def test_openai_gets_style_but_no_stored_profile(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = response(
        {
            "status": "completed",
            "output": [
                {
                    "type": "message",
                    "content": [{"type": "output_text", "text": "Sunny."}],
                }
            ],
        }
    )
    monkeypatch.setattr(http.client, "HTTPSConnection", Mock(return_value=connection))
    setup = cloud()
    setup.respond("call me PrivateName")
    setup.respond("remember my city is PrivateCity")
    setup.respond("set reply style to brief")
    assistant = cloud()
    assert "PrivateName" in assistant.welcome()
    assert "Ollama" in assistant.respond("Using my city, suggest a walk").text
    assistant.respond("what is my city?")
    assistant.respond("remember my password is PrivatePassword")
    assistant.respond("show memories")
    connection.request.assert_not_called()
    assistant.respond("What is weather?")
    payload = connection.request.call_args.args[2]
    assert b"Private" not in payload
    assert (
        json.loads(payload)["input"] == "Answer in one short sentence. What is weather?"
    )


def test_ollama_selected_detail_is_scoped_to_one_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = response({"done": True, "message": {"content": "Open terminal."}})
    monkeypatch.setattr(http.client, "HTTPConnection", Mock(return_value=connection))
    assistant = Assistant(Settings(llm_provider="ollama"), desktop_enabled=True)
    assistant.respond("remember my hobby is Walking")
    assistant.respond("remember my city is PrivateCity")
    assistant.respond("set reply style to steps")
    assert (
        assistant.respond("Using my hobby, suggest a routine.").text == "Open terminal."
    )
    payload = json.loads(connection.request.call_args.args[2])
    assert payload["messages"][0]["content"] == ollama.INSTRUCTIONS
    prompt = payload["messages"][-1]["content"]
    assert "Walking" in prompt and "PrivateCity" not in prompt
    assert "numbered steps" in prompt
    assistant.respond("What is ice?")
    assert b"Walking" not in connection.request.call_args.args[2]
    assert connection.request.call_count == 2


def test_offline_overrides_cloud_and_preserves_local_commands(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    Path(".env").write_text("LLM_PROVIDER=openai\nOPENAI_API_KEY=private\n")
    monkeypatch.setenv("OPENAI_MODEL", "invalid model")
    settings = Settings(offline=True)
    assert settings.llm_provider == "ollama"
    assert settings.openai_api_key is None
    assert "private" not in repr(settings)
    connection = response({"done": True, "message": {"content": "Frozen water."}})
    local = Mock(return_value=connection)
    monkeypatch.setattr(http.client, "HTTPConnection", local)
    monkeypatch.setattr(sys, "stdin", io.StringIO("What is ice?\nhello\nexit\n"))
    assert main(["--offline"]) == 0
    out = capsys.readouterr().out
    assert "Offline mode" in out and "Frozen water." in out and "Hello," in out
    local.assert_called_once_with("127.0.0.1", 11434, timeout=45)


@pytest.mark.parametrize("options", [["--llm", "openai"], ["--browser"]])
def test_offline_rejects_conflicting_flags(options: list[str]) -> None:
    with pytest.raises(SystemExit) as error:
        main(["--offline", *options])
    assert error.value.code == 2


def test_offline_without_model_or_network(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setattr(
        sys,
        "stdin",
        io.StringIO("remember my color is blue\nrecall color\nquestion\nexit\n"),
    )
    assert main(["--offline", "--llm", "off"]) == 0
    out = capsys.readouterr().out
    assert "blue" in out and "Type 'help'" in out


def test_offline_low_memory_skips_temporary_server_and_recovers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = response({"done": True, "message": {"content": "Okay."}})
    connection.connect.side_effect = [ConnectionRefusedError, None]
    monkeypatch.setattr(http.client, "HTTPConnection", Mock(return_value=connection))
    monkeypatch.setattr("psutil.virtual_memory", lambda: Mock(available=1024**3))
    ask = Assistant(Settings(offline=True)).respond
    assert "Low memory" in ask("Question").text
    connection.request.assert_not_called()
    assert "Hello" in ask("hello").text
    assert ask("Retry question").text == "Okay."


def test_managed_server_startup_failure_stops_waiting(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    connection = response({})
    connection.connect.side_effect = ConnectionRefusedError
    monkeypatch.setattr(http.client, "HTTPConnection", Mock(return_value=connection))
    monkeypatch.setattr("psutil.virtual_memory", lambda: Mock(available=2**31))
    process = Mock()
    process.poll.return_value = 1
    monkeypatch.setattr(subprocess, "Popen", Mock(return_value=process))
    monkeypatch.setattr(ollama.time, "sleep", lambda _: pytest.fail("waiting"))
    assert "stopped" in Assistant(Settings(offline=True)).respond("test").text
    connection.request.assert_not_called()
    process.terminate.assert_not_called()


@pytest.mark.parametrize("flag", ["--wake", "--voice"])
def test_offline_speech_never_uses_cloud(
    flag: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("LLM_PROVIDER", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    monkeypatch.setattr("laddu.main.WakeListener", Mock())
    monkeypatch.setattr("builtins.input", lambda _: "")
    monkeypatch.setattr(session, "check_setup", Mock())
    monkeypatch.setattr(session, "listen", Mock(side_effect=["What is ice?", "Exit."]))
    speak = Mock()
    monkeypatch.setattr(session, "speak", speak)
    connection = response({"done": True, "message": {"content": "Frozen water."}})
    local = Mock(return_value=connection)
    monkeypatch.setattr(http.client, "HTTPConnection", local)
    assert main(["--offline", flag]) == 0
    local.assert_called_once_with("127.0.0.1", 11434, timeout=45)
    speak.assert_any_call("Frozen water.")


@pytest.mark.parametrize(
    "phrase",
    [
        "Please check OPENAI_API_KEY=example-value",
        "My password is example-value",
        "Is this valid sk-abcdefghijk?",
        "search Google for bearer abcdefgh1234",
        "Use my 4111 1111 1111 1111",
        "repeat test-only",
    ],
)
def test_credentials_do_not_leave_assistant(phrase: str) -> None:
    assistant = cloud()
    assistant.provider = Mock()
    assistant.respond(phrase)
    assistant.provider.assert_not_called()
    assert "credentials" in assistant.respond(phrase).text


def test_generic_security_questions_still_work() -> None:
    assistant = cloud()
    assistant.provider = Mock(return_value="Answer")
    assert assistant.respond("How do I change a password?").text == "Answer"

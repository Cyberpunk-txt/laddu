"""Browser routing, permission and lifecycle tests without network or display."""

import asyncio
import io
import json
import subprocess
import sys
from unittest.mock import AsyncMock, Mock

import pytest

from laddu.browser import Request
from laddu.browser.session import BrowserSession
from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.main import main
from laddu.platforms import base, linux_desktop
from laddu.skills.browser import BrowserSkill
from laddu.voice import session


@pytest.fixture(autouse=True)
def isolated(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(base, "os_name", lambda: "Linux")
    monkeypatch.setattr(linux_desktop, "require_unlocked", Mock())
    monkeypatch.setattr(
        subprocess, "Popen", lambda *a, **kw: pytest.fail("real process")
    )


@pytest.fixture
def app() -> Assistant:
    assistant = Assistant(
        Settings(_env_file=None, llm_provider="off"),
        browser_enabled=True,
        desktop_enabled=True,
        provider=Mock(return_value="hello"),
    )
    assistant.browser.session = Mock(running=True)
    assistant.browser.session.perform.return_value = "Done."
    return assistant


def test_permission_is_separate_from_desktop() -> None:
    provider = Mock()
    assistant = Assistant(
        Settings(_env_file=None), desktop_enabled=True, provider=provider
    )
    assert "browser help" in assistant.respond("help").text
    for phrase in (
        "browser help",
        "open Google",
        "search YouTube for kittens",
        "next tab",
        "close browser",
        "go back",
        "open new tab",
    ):
        assert "--browser" in assistant.respond(phrase).text
    provider.assert_not_called()
    linux_desktop.require_unlocked.assert_not_called()


@pytest.mark.parametrize(
    ("phrase", "expected"),
    [
        ("open Google!", Request("visit", "Google")),
        ("Open YouTube.", Request("visit", "YouTube")),
        ("open wikipedia", Request("visit", "Wikipedia")),
        ("  OPEN  Github ", Request("visit", "GitHub")),
        ("Open browser", Request("new")),
        ("New tab", Request("new")),
        ("Open a new tab", Request("new")),
        ("Go back", Request("back")),
        ("Go forward.", Request("forward")),
        ("Refresh page", Request("refresh")),
        ("Reload page", Request("refresh")),
        ("Next tab", Request("next")),
        ("Previous tab", Request("previous")),
        ("Search Google for C++ & Qt.", Request("search", "Google", "C++ & Qt")),
        ("Search YouTube for a song!", Request("search", "YouTube", "a song")),
    ],
)
def test_command_dispatch(app: Assistant, phrase: str, expected: Request) -> None:
    assert app.respond(phrase).text == "Done."
    app.provider.assert_not_called()
    app.browser.session.perform.assert_called_once_with(expected)
    linux_desktop.require_unlocked.assert_called_once()


def test_search_terms_do_not_change_origin_or_parameters() -> None:
    assert Request("search", "Google", "C++ &q=other#?").url() == (
        "https://www.google.com/search?q=C%2B%2B+%26q%3Dother%23%3F"
    )
    assert Request("search", "YouTube", "cat videos").url() == (
        "https://www.youtube.com/results?search_query=cat+videos"
    )


@pytest.mark.parametrize(
    "phrase",
    [
        "open https://example.org/",
        "open file:///etc/passwd",
        "open github.com.evil",
        "open youtube && reboot",
        "browser javascript:alert(1)",
        "visit localhost",
        "search google for",
        "search google for password test",
        "search youtube for 4111111111111111",
        "search google for https://example.org",
        "search google for " + "a" * 161,
        "search youtube for cat\nclose browser",
        "new tab" + " " * 256,
        "search bing for private",
        "close tab and open github",
        "javascript:alert(1)",
    ],
)
def test_invalid_inputs_stay_local(app: Assistant, phrase: str) -> None:
    app.respond(phrase)
    app.provider.assert_not_called()
    app.browser.session.perform.assert_not_called()
    linux_desktop.require_unlocked.assert_not_called()


def test_model_output_is_never_executed(app: Assistant) -> None:
    app.provider.return_value = "search google for private"
    assert app.respond("What is ice?").text == "search google for private"
    app.browser.session.perform.assert_not_called()


def test_no_launch_for_history_or_close(app: Assistant) -> None:
    app.browser.session.running = False
    for text in ("go back", "next tab", "close browser", "refresh", "close tab"):
        assert "No Laddu browser" in app.respond(text).text
    linux_desktop.require_unlocked.assert_not_called()
    app.browser.session.perform.assert_not_called()


def test_locked_or_unavailable_desktop(app: Assistant, monkeypatch: pytest.MonkeyPatch):
    linux_desktop.require_unlocked.side_effect = base.DesktopError("locked")
    assert app.respond("open youtube").text == "locked"
    monkeypatch.setattr(base, "os_name", lambda: "FreeBSD")
    assert "Linux" in app.respond("open google").text
    app.provider.assert_not_called()
    app.browser.session.perform.assert_not_called()


@pytest.mark.parametrize(
    ("text", "action"), [("close browser", "quit"), ("close tab", "close")]
)
def test_close_requires_matching_confirmation(
    app: Assistant, text: str, action: str
) -> None:
    for interrupt in (
        "cancel",
        "yes",
        "hi",
        "help",
        "remember my pet is Luna",
        "lock screen",
    ):
        assert "confirm close" in app.respond(text).text
        app.respond(interrupt)
        assert "No active" in app.respond("confirm close").text
    app.browser.session.perform.assert_not_called()
    app.respond(text)
    assert app.respond("Confirm close.").text == "Done."
    app.browser.session.perform.assert_called_once_with(Request(action))
    assert "No active" in app.respond("confirm close").text


def test_expired_and_cross_skill_confirmations(app: Assistant) -> None:
    clock = Mock(return_value=1)
    browser = BrowserSkill(True, clock)
    browser.session = app.browser.session
    app.browser = browser
    app.respond("close browser")
    clock.return_value = 31
    assert "No active" in app.respond("confirm close").text
    app.respond("lock screen")
    app.respond("browser help")
    assert "No active" in app.respond("confirm lock").text
    app.browser.session.perform.assert_not_called()


def test_missing_extra(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr("importlib.util.find_spec", lambda name: None)
    assert "browser extra" in BrowserSession().perform(Request("new"))


def test_private_worker_reused_and_timeout_reaped(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr("importlib.util.find_spec", lambda name: object())
    monkeypatch.setenv("OPENAI_API_KEY", "private")
    monkeypatch.setenv("CHROMIUM_USER_FLAGS", "private")
    monkeypatch.setattr(sys, "platform", "linux")
    process = Mock()
    process.poll.return_value = None
    process.stdin = io.BytesIO()
    process.stdout = io.BytesIO(b'["ok",false]\n["ok",false]\n')
    launch = Mock(return_value=process)
    monkeypatch.setattr(subprocess, "Popen", launch)
    monkeypatch.setattr(
        "select.select", Mock(side_effect=[([1], [], []), ([1], [], []), ([], [], [])])
    )
    client = BrowserSession()
    assert client.perform(Request("search", "Google", "sensitive query")) == "ok"
    assert client.perform(Request("next")) == "ok"
    launch.assert_called_once()
    assert launch.call_args.args[0] == [
        sys.executable,
        "-I",
        "-m",
        "laddu.browser.worker",
    ]
    assert "private" not in str(launch.call_args)
    assert "sensitive query" not in str(launch.call_args)
    payload = process.stdin.getvalue().splitlines()
    assert json.loads(payload[0]) == ["search", "Google", "sensitive query"]
    assert "timed out" in client.perform(Request("back"))
    assert process.stdin.closed and process.stdout.closed
    process.wait.assert_called_once_with(timeout=3)
    assert not client.running


@pytest.mark.parametrize("mode", ["--voice", "--wake"])
def test_voice_and_exit_cleanup(monkeypatch: pytest.MonkeyPatch, mode: str) -> None:
    monkeypatch.setattr("laddu.main.WakeListener", Mock())
    monkeypatch.setattr(session, "check_setup", Mock())
    monkeypatch.setattr("builtins.input", lambda _: "")
    monkeypatch.setattr(
        session, "listen", Mock(side_effect=["Open Wikipedia.", "Exit."])
    )
    speak = Mock()
    monkeypatch.setattr(session, "speak", speak)
    perform = Mock(return_value="Opened Wikipedia.")
    close = Mock()
    monkeypatch.setattr(BrowserSession, "perform", perform)
    monkeypatch.setattr(BrowserSession, "close", close)
    assert main(["--llm", "off", mode, "--browser"]) == 0
    perform.assert_called_once_with(Request("visit", "Wikipedia"))
    assert speak.call_args_list[0].args == ("Opened Wikipedia.",)
    close.assert_called_once()


def test_navigation_policy() -> None:
    pytest.importorskip("playwright.async_api")
    from laddu.browser.worker import _route, allowed

    assert allowed("https://www.youtube.com/results?search_query=test", document=True)
    assert allowed("https://i.ytimg.com/pic", document=False)
    for url in (
        "https://i.ytimg.com/pic",
        "http://github.com",
        "file:///tmp/a",
        "https://github.com.evil.org",
        "https://github.com:8080/",
        "https://localhost/",
        "https://user@github.com/",
        "javascript:alert(1)",
    ):
        assert not allowed(url, document=True)
    route = Mock(abort=AsyncMock(), fallback=AsyncMock())
    route.request.is_navigation_request.return_value = True
    route.request.method = "GET"
    route.request.url = "http://127.0.0.1"
    asyncio.run(_route(route))
    route.abort.assert_awaited_once()
    route.fallback.assert_not_awaited()
    route.reset_mock()
    route.request.method = "POST"
    route.request.url = "https://github.com/"
    asyncio.run(_route(route))
    route.abort.assert_awaited_once()
    route.fallback.assert_not_awaited()


def test_unapproved_redirect_closes_tab() -> None:
    pytest.importorskip("playwright.async_api")
    from laddu.browser.worker import Tabs

    page = Mock(
        url="https://other.example/",
        bring_to_front=AsyncMock(),
        goto=AsyncMock(),
        close=AsyncMock(),
    )
    page.is_closed.return_value = False
    context = Mock(new_page=AsyncMock(return_value=page))
    tabs = Tabs(context, asyncio.Event())
    reply = asyncio.run(tabs.execute(Request("visit", "GitHub")))
    assert "redirected" in reply
    page.close.assert_awaited_once()


def test_offline_blocks_managed_and_desktop_browsers(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(linux_desktop, "open_target", Mock())
    assistant = Assistant(
        Settings(offline=True), desktop_enabled=True, browser_enabled=True
    )
    assert not assistant.browser.enabled
    assert "browser" not in assistant.respond("desktop help").text
    for request in (
        "open browser",
        "launch the browser",
        "open Google",
        "search YouTube for test",
        "new tab",
        "browser help",
    ):
        assert "offline" in assistant.respond(request).text
    linux_desktop.open_target.assert_not_called()
    linux_desktop.require_unlocked.assert_not_called()
    assert not assistant.browser.session.running


def test_finished_browser_worker_releases_pipes() -> None:
    client = BrowserSession()
    process = Mock(stdin=io.BytesIO(), stdout=io.BytesIO())
    process.poll.return_value = 0
    client._process = process
    assert not client.running
    assert process.stdin.closed and process.stdout.closed
    client.close()
    process.wait.assert_called_once_with(timeout=3)


@pytest.mark.parametrize("payload", [b"null", b'["ok",0]', b'["bad\\u001b",false]'])
def test_bad_worker_reply_ends_session(
    payload: bytes, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = BrowserSession()
    process = Mock(stdin=io.BytesIO(), stdout=io.BytesIO(payload + b"\n"))
    process.poll.return_value = None
    client._process = process
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr("select.select", lambda *args: ([1], [], []))
    assert "Lost" in client.perform(Request("next"))
    assert process.stdin.closed and process.stdout.closed


def test_socket_closed_without_upstream_connection() -> None:
    pytest.importorskip("playwright.async_api")
    from laddu.browser.worker import _block_socket

    socket = Mock(close=AsyncMock())
    asyncio.run(_block_socket(socket))
    socket.close.assert_awaited_once()
    socket.connect_to_server.assert_not_called()

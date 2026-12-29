"""Opt-in sandboxed Chromium test using only in-memory fixture pages."""

import asyncio
import os
import subprocess
import sys
from pathlib import Path
from unittest.mock import patch

import pytest


async def offline_worker() -> None:
    """Use the production worker and routing policy with no external page traffic."""
    from playwright.async_api import Browser, BrowserType, Route

    from laddu.browser import worker

    original_launch = BrowserType.launch
    original_context = Browser.new_context

    async def launch(self, **kwargs):
        assert kwargs["chromium_sandbox"]
        assert "OPENAI_API_KEY" not in kwargs["env"]
        kwargs["headless"] = True
        if kwargs["executable_path"] is None:
            # Use the full browser installed with --no-shell.
            kwargs["channel"] = "chromium"
        return await original_launch(self, **kwargs)

    async def fixture(route: Route) -> None:
        await route.fulfill(content_type="text/html", body="<title>Local test</title>")

    async def context(self, **kwargs):
        assert not kwargs["accept_downloads"] and kwargs["service_workers"] == "block"
        result = await original_context(self, offline=True, **kwargs)
        await result.route("**/*", fixture)
        return result

    with (
        patch.object(BrowserType, "launch", launch),
        patch.object(Browser, "new_context", context),
    ):
        await worker.main()


@pytest.mark.skipif(
    os.getenv("LADDU_TEST_CHROMIUM") != "1",
    reason="Set LADDU_TEST_CHROMIUM=1 for the offline Chromium test",
)
def test_real_chromium(monkeypatch: pytest.MonkeyPatch) -> None:
    from laddu.core.assistant import Assistant
    from laddu.core.config import Settings
    from laddu.platforms.desktop import backend

    original = subprocess.Popen

    def launch(args, **kwargs):
        assert args == [sys.executable, "-I", "-m", "laddu.browser.worker"]
        return original([sys.executable, str(Path(__file__).resolve())], **kwargs)

    monkeypatch.setattr(subprocess, "Popen", launch)
    monkeypatch.setattr(backend(), "require_unlocked", lambda: None)
    monkeypatch.setenv("OPENAI_API_KEY", "test-only")
    app = Assistant(Settings(llm_provider="off"), browser_enabled=True)
    session = app.browser.session

    def ask(text: str) -> str:
        return app.respond(text).text

    try:
        assert "Opened Google" in ask("open google")
        process = session._process
        assert "search results" in ask("Search YouTube for test")
        assert "Went back" in ask("go back")
        assert "Went forward" in ask("go forward")
        assert "Refreshed" in ask("refresh page")
        assert "Opened" in ask("new tab")
        assert "Opened" in ask("new tab")
        assert "up to 3" in ask("new tab")
        assert "1 of 3" in ask("next tab")
        assert "3 of 3" in ask("previous tab")
        assert process is session._process
        for _ in range(3):
            assert "confirm close" in ask("close tab")
            assert "Closed" in ask("confirm close")
        assert not session.running and process.poll() == 0
    finally:
        app.close()


if __name__ == "__main__":
    asyncio.run(offline_worker())

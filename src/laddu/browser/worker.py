"""Keep Playwright and its asynchronous browser events out of the assistant process."""

import asyncio
import json
import os
import sys
from tempfile import TemporaryDirectory
from urllib.parse import urlsplit

from playwright.async_api import (
    BrowserContext,
    Error,
    Page,
    Route,
    WebSocketRoute,
    async_playwright,
)

from laddu.browser import MAX_TABS, SITES, Request
from laddu.platforms.desktop import backend

_HOSTS = {urlsplit(url).hostname for url in SITES.values()}
_ASSETS = (
    "gstatic.com",
    "googleapis.com",
    "googleusercontent.com",
    "ytimg.com",
    "ggpht.com",
    "wikimedia.org",
    "githubassets.com",
    "githubusercontent.com",
)
_START_ERROR = (
    "Could not launch sandboxed Chromium. Check the display and install Chromium "
    + (
        "with 'laddu --install-browser'."
        if getattr(sys, "frozen", False)
        else "with 'python -m playwright install --no-shell chromium'."
    )
)


def allowed(url: str, *, document: bool) -> bool:
    """Check exact HTTPS destinations. CDNs may supply assets, never documents."""
    try:
        parts = urlsplit(url)
        host = parts.hostname
        if (
            parts.scheme != "https"
            or not host
            or parts.port not in (None, 443)
            or parts.username is not None
        ):
            return False
    except ValueError:
        return False
    return host in _HOSTS or (
        not document
        and any(host == name or host.endswith("." + name) for name in _ASSETS)
    )


async def _block_socket(socket: WebSocketRoute) -> None:
    """Managed browsing does not require a separate page WebSocket channel."""
    await socket.close()


async def _route(route: Route) -> None:
    request = route.request
    document = request.is_navigation_request()
    if (document and request.method != "GET") or not allowed(
        request.url, document=document
    ):
        await route.abort()
    else:
        await route.fallback()


class Tabs:
    """Only control pages created explicitly by Laddu, never attach to user tabs."""

    def __init__(self, context: BrowserContext, stop: asyncio.Event) -> None:
        self.context = context
        self.stop = stop
        self.pages: list[Page] = []
        self.current: Page | None = None
        self.opening = False
        context.on("page", self._opened)

    def _opened(self, page: Page) -> None:
        if not self.opening:
            # A site popup or a manually created page is outside the managed set.
            asyncio.create_task(page.close())
        self.opening = False

    def _closed(self, page: Page) -> None:
        if page in self.pages:
            self.pages.remove(page)
        if self.current is page:
            self.current = None
        if not self.pages:
            self.stop.set()

    async def _new(self) -> Page:
        self.opening = True
        try:
            page = await self.context.new_page()
        finally:
            self.opening = False
        self.pages.append(page)
        self.current = page
        page.on("close", self._closed)
        return page

    async def execute(self, request: Request) -> str:
        action = request.action
        page = self.current
        if action == "new" or (not self.pages and action in ("visit", "search")):
            if len(self.pages) >= MAX_TABS:
                return f"Laddu can keep up to {MAX_TABS} tabs open. Close a tab first."
            page = await self._new()
            if action == "new":
                return "Opened a new Laddu tab."
        if action in ("next", "previous") and self.pages:
            step = 1 if action == "next" else -1
            index = self.pages.index(page) if page else (-1 if step == 1 else 0)
            index = (index + step) % len(self.pages)
            self.current = self.pages[index]
            await self.current.bring_to_front()
            return f"Selected tab {index + 1} of {len(self.pages)}."
        if not page or page.is_closed():
            return "That tab closed. Say 'next tab' to select another."
        if action == "close":
            await page.close()
            if self.pages:
                self.current = self.pages[-1]
                await self.current.bring_to_front()
            return "Closed the selected Laddu tab."

        await page.bring_to_front()
        if action in ("visit", "search"):
            response = await page.goto(request.url(), wait_until="domcontentloaded")
            reply = (
                f"Opened {request.site}."
                if action == "visit"
                else f"Opened search results on {request.site}."
            )
        elif action in ("back", "forward", "refresh"):
            if page.url != "about:blank" and not allowed(page.url, document=True):
                return "Choose an approved site first."
            navigate = {
                "back": page.go_back,
                "forward": page.go_forward,
                "refresh": page.reload,
            }[action]
            response = await navigate(wait_until="domcontentloaded")
            if response is None and action != "refresh":
                return f"No page to go {action} to."
            reply = {
                "back": "Went back.",
                "forward": "Went forward.",
                "refresh": "Refreshed the page.",
            }[action]
        else:
            return "Unsupported browser command."
        if page.url != "about:blank" and not allowed(page.url, document=True):
            await page.close()
            return "The site redirected outside the approved list. Tab closed."
        if response and not response.ok:
            return "The site returned an error. Check the browser."
        return reply


def _reply(message: str, done: bool) -> None:
    print(json.dumps([message, done]), flush=True)


async def serve(tabs: Tabs) -> None:
    """Keep dispatching page events while blocked on the next command."""
    reader = asyncio.StreamReader(limit=4096)
    transport = None
    if sys.platform == "win32":
        from laddu.platforms.windows_runtime import feed_pipe

        feed_pipe(sys.stdin.fileno(), reader)
    else:
        transport, _ = await asyncio.get_running_loop().connect_read_pipe(
            lambda: asyncio.StreamReaderProtocol(reader), sys.stdin.buffer
        )
    stopped = asyncio.create_task(tabs.stop.wait())
    try:
        while not tabs.stop.is_set():
            read = asyncio.create_task(reader.readline())
            await asyncio.wait((read, stopped), return_when=asyncio.FIRST_COMPLETED)
            if stopped.done():
                read.cancel()
                await asyncio.gather(read, return_exceptions=True)
                return
            line = read.result()
            if not line:
                return
            request = Request(*json.loads(line))
            try:
                message = await asyncio.wait_for(tabs.execute(request), timeout=10)
            except (Error, TimeoutError):
                message = "Browser action failed. Check the site or your connection."
            if not tabs.pages:
                tabs.stop.set()
            _reply(message, tabs.stop.is_set())
    finally:
        stopped.cancel()
        await asyncio.gather(stopped, return_exceptions=True)
        if transport is not None:
            transport.close()


async def main() -> None:
    with TemporaryDirectory(prefix="laddu-browser-") as home:
        env = {**os.environ, "HOME": home}
        if sys.platform == "darwin":
            env["CFFIXED_USER_HOME"] = home
        elif sys.platform == "win32":
            env.update(USERPROFILE=home, APPDATA=home, LOCALAPPDATA=home)
        async with async_playwright() as api:
            browser = await api.chromium.launch(
                executable_path=backend().chromium_executable(),
                headless=False,
                chromium_sandbox=True,
                timeout=8000,
                env=env,
            )
            try:
                context = await browser.new_context(
                    accept_downloads=False,
                    service_workers="block",
                    no_viewport=True,
                    permissions=[],
                    reduced_motion="reduce",
                )
                context.set_default_timeout(8000)
                await context.route("**/*", _route)
                await context.route_web_socket("**/*", _block_socket)
                stop = asyncio.Event()
                browser.on("disconnected", lambda _: stop.set())
                await serve(Tabs(context, stop))
            finally:
                await browser.close()


def run() -> None:
    try:
        asyncio.run(main())
    except (OSError, Error):
        _reply(_START_ERROR, True)


if __name__ == "__main__":
    run()

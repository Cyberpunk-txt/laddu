"""Commands for an isolated browser. Playwright is imported only in its worker."""

from dataclasses import dataclass

SITES = {
    "Google": "https://www.google.com/",
    "YouTube": "https://www.youtube.com/",
    "Wikipedia": "https://en.wikipedia.org/",
    "GitHub": "https://github.com/",
}
SEARCHES = {
    "Google": ("search", "q"),
    "YouTube": ("results", "search_query"),
}
MAX_TABS = 3


@dataclass(frozen=True)
class Request:
    """The browser accepts a fixed operation and site, never a supplied URL."""

    action: str
    site: str = ""
    query: str = ""

    def url(self) -> str:
        from urllib.parse import urlencode

        base = SITES[self.site]
        if self.action == "visit":
            return base
        path, key = SEARCHES[self.site]
        return base + path + "?" + urlencode({key: self.query})

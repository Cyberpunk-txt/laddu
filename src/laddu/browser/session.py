"""Own one on-demand Playwright worker across CLI and short-lived Qt threads."""

import os
import subprocess
import sys

from laddu.browser import Request


def _environment() -> dict[str, str]:
    """Pass display settings without provider keys, debug flags or shell overrides."""
    allowed = (
        "HOME",
        "LANG",
        "DISPLAY",
        "WAYLAND_DISPLAY",
        "XDG_RUNTIME_DIR",
        "XDG_SESSION_TYPE",
        "XAUTHORITY",
        "DBUS_SESSION_BUS_ADDRESS",
    )
    return {
        "PATH": "/usr/bin:/bin",
        **{k: os.environ[k] for k in allowed if k in os.environ},
    }


class BrowserSession:
    """Exchange one bounded request at a time. Never retry a submitted search."""

    def __init__(self) -> None:
        self._process: subprocess.Popen[bytes] | None = None

    @property
    def running(self) -> bool:
        return self._process is not None and self._process.poll() is None

    def perform(self, request: Request) -> str:
        import json
        from importlib.util import find_spec
        from select import select

        if request.action == "quit":
            self.close()
            return "Closed the Laddu browser."
        if not self.running:
            if request.action not in ("visit", "search", "new"):
                return "No Laddu browser is open."
            self.close()
            if find_spec("playwright") is None:
                return "Install the browser extra with 'uv sync --all-extras'."
            try:
                self._process = subprocess.Popen(
                    [sys.executable, "-m", "laddu.browser.worker"],
                    env=_environment(),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    start_new_session=True,
                )
            except OSError:
                return "Could not start the browser worker."

        process = self._process
        assert process and process.stdin and process.stdout
        try:
            payload = json.dumps([request.action, request.site, request.query])
            process.stdin.write(payload.encode() + b"\n")
            process.stdin.flush()
            if not select([process.stdout], [], [], 22)[0]:
                self.close()
                return "Browser timed out. The Laddu browser was stopped."
            line = process.stdout.readline(1024)
            message, done = json.loads(line)
            if done:
                self.close()
            return message
        except (OSError, ValueError):
            self.close()
            return "Lost the browser connection. Please try again."

    def close(self) -> None:
        """EOF requests graceful cleanup, even if the user exits mid-session."""
        process, self._process = self._process, None
        if process is None:
            return
        if process.stdin:
            try:
                process.stdin.close()
            except OSError:
                pass
        try:
            process.wait(timeout=3)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
        if process.stdout:
            process.stdout.close()

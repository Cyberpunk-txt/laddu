"""Own one on-demand Playwright worker across CLI and short-lived Qt threads."""

import os
import subprocess
import sys

from laddu.browser import Request


def _environment() -> dict[str, str]:
    """Pass display settings without provider keys, debug flags or shell overrides."""
    if sys.platform == "win32":
        from laddu.platforms.windows_runtime import browser_environment

        return browser_environment()
    if sys.platform == "darwin":
        from laddu.platforms.macos_runtime import environment

        return environment()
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
        if self._process is not None and self._process.poll() is not None:
            self.close()
        return self._process is not None

    def perform(self, request: Request) -> str:
        import json
        from importlib.util import find_spec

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
                    [sys.executable, "-I", "-m", "laddu.browser.worker"],
                    env=_environment(),
                    stdin=subprocess.PIPE,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    start_new_session=sys.platform != "win32",
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            except OSError:
                return "Could not start the browser worker."

        process = self._process
        assert process and process.stdin and process.stdout
        try:
            payload = json.dumps([request.action, request.site, request.query])
            process.stdin.write(payload.encode() + b"\n")
            process.stdin.flush()
            if sys.platform == "win32":
                from laddu.platforms.windows_runtime import read_reply

                line = read_reply(process.stdout, 22)
            else:
                from select import select

                ready = select([process.stdout], [], [], 22)[0]
                line = process.stdout.readline(1024) if ready else None
            if line is None:
                self.close()
                return "Browser timed out. The Laddu browser was stopped."
            reply = json.loads(line)
            if not (
                isinstance(reply, list)
                and len(reply) == 2
                and isinstance(reply[0], str)
                and reply[0].isprintable()
                and isinstance(reply[1], bool)
            ):
                raise ValueError("Invalid worker reply")
            message, done = reply
            if done:
                self.close()
            return message
        except (OSError, ValueError, RecursionError):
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
        finally:
            if process.stdout:
                process.stdout.close()

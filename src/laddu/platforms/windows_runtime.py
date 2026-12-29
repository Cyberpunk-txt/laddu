"""Windows paths, process settings and blocking anonymous pipe support."""

import os
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    import asyncio
    from threading import Thread
    from typing import BinaryIO


def local_data() -> Path:
    path = Path(os.environ.get("LOCALAPPDATA", ""))
    if not path.is_absolute() or path.drive.startswith("\\\\"):
        return Path.home() / "AppData" / "Local"
    return path


def ollama_executable() -> str:
    """Avoid Windows' current-directory executable search."""
    roots = [local_data() / "Programs", Path(os.environ.get("ProgramFiles", ""))]
    for root in roots:
        path = root / "Ollama" / "ollama.exe"
        if path.is_absolute() and not path.drive.startswith("\\\\") and path.is_file():
            return str(path)
    raise FileNotFoundError("Ollama is not installed in a standard location")


def browser_environment() -> dict[str, str]:
    """Keep the driver cache location and Windows runtime paths, never secrets."""
    keys = (
        "SYSTEMROOT",
        "WINDIR",
        "USERPROFILE",
        "LOCALAPPDATA",
        "APPDATA",
        "TEMP",
        "TMP",
        "PROGRAMDATA",
        "PROGRAMFILES",
        "PROGRAMFILES(X86)",
    )
    env = {key: os.environ[key] for key in keys if key in os.environ}
    if "SYSTEMROOT" in env:
        env["PATH"] = str(Path(env["SYSTEMROOT"]) / "System32")
    return env


def read_reply(stream: "BinaryIO", timeout: float) -> bytes | None:
    """Windows select only accepts sockets. Wait for one complete bounded reply."""
    from queue import Empty, Queue
    from threading import Thread

    replies: Queue[bytes] = Queue(maxsize=1)

    def receive() -> None:
        try:
            replies.put(stream.readline(1024))
        except (OSError, ValueError):
            replies.put(b"")

    Thread(target=receive, daemon=True).start()
    try:
        return replies.get(timeout=timeout)
    except Empty:
        return None


def feed_pipe(fd: int, reader: "asyncio.StreamReader") -> "Thread":
    """Forward synchronous stdin to Playwright's event loop without polling."""
    import asyncio
    from threading import Thread

    loop = asyncio.get_running_loop()

    def pump() -> None:
        try:
            while chunk := os.read(fd, 4096):
                loop.call_soon_threadsafe(reader.feed_data, chunk)
        except (OSError, RuntimeError):
            return
        finally:
            if not loop.is_closed():
                loop.call_soon_threadsafe(reader.feed_eof)

    thread = Thread(target=pump, daemon=True)
    thread.start()
    return thread

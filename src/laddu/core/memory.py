"""Small per-user SQLite store. No database or connection until needed."""

import os
import stat
import sys
from pathlib import Path

MAX_ITEMS = 32
MAX_KEY = 40
MAX_VALUE = 160


class MemoryUnavailable(Exception):
    """Only safe diagnostic messages may cross the storage boundary."""


def database_path() -> Path:
    if os.name == "nt":
        from laddu.platforms.windows_runtime import local_data

        return local_data() / "Laddu" / "memory.sqlite3"
    if sys.platform == "darwin":
        from laddu.platforms.macos_runtime import local_data

        return local_data() / "Laddu" / "memory.sqlite3"
    root = Path(os.environ.get("XDG_DATA_HOME", ""))
    if not root.is_absolute():
        root = Path.home() / ".local" / "share"
    return root / "laddu" / "memory.sqlite3"


def _check_private(path: Path, *, directory: bool) -> None:
    info = path.lstat()
    if getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT:
        raise OSError
    kind = stat.S_ISDIR if directory else stat.S_ISREG
    if not kind(info.st_mode) or (not directory and info.st_nlink != 1):
        raise OSError
    if os.name == "posix" and (info.st_uid != os.getuid() or info.st_mode & 0o077):
        raise OSError


class MemoryStore:
    """Open a short-lived connection on the calling thread for each operation."""

    def __init__(self, path: Path | None = None) -> None:
        self.path = path or database_path()

    def read(self) -> dict[str, str]:
        return self._access()

    def change(
        self, before: dict[str, str], key: str | None, value: str | None
    ) -> dict[str, str]:
        """Compare the snapshot before updating, forgetting a key or clearing all."""
        return self._access(before, key, value)

    def _access(
        self,
        before: dict[str, str] | None = None,
        key: str | None = None,
        value: str | None = None,
    ) -> dict[str, str]:
        path = self.path
        try:
            if before is None and not path.exists():
                return {}
            if value is not None:
                path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            _check_private(path.parent, directory=True)
            if value is not None and not path.exists():
                os.close(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600))
            _check_private(path, directory=False)
        except OSError:
            raise MemoryUnavailable(
                "Local memory is unavailable. Check private file permissions."
            ) from None

        import sqlite3
        from contextlib import closing

        try:
            mode = "ro" if before is None else "rw"
            uri = path.absolute().as_uri() + "?mode=" + mode
            # Each short transaction executes its statements just once.
            connection = sqlite3.connect(
                uri, uri=True, timeout=0.2, cached_statements=0
            )
            with closing(connection) as db, db:
                # Bound records before transferring them from SQLite into Python.
                db.setlimit(sqlite3.SQLITE_LIMIT_LENGTH, 4096)
                db.setlimit(sqlite3.SQLITE_LIMIT_ATTACHED, 0)
                db.execute("PRAGMA trusted_schema=OFF")
                if before is not None:
                    db.execute("PRAGMA secure_delete=ON")
                    db.execute("BEGIN IMMEDIATE")
                    db.execute(
                        "CREATE TABLE IF NOT EXISTS memories "
                        "(key TEXT PRIMARY KEY NOT NULL, value TEXT NOT NULL)"
                    )
                records = list(
                    db.execute(
                        "SELECT key, value FROM memories LIMIT ?",
                        (MAX_ITEMS + 1,),
                    )
                )
                if len(records) > MAX_ITEMS or any(
                    not isinstance(field, str)
                    or not field.isprintable()
                    or not 1 <= len(field) <= limit
                    for k, v in records
                    for field, limit in ((k, MAX_KEY), (v, MAX_VALUE))
                ):
                    raise MemoryUnavailable("Invalid memory data. Check the database.")
                rows = dict(sorted(records))
                if (
                    len(rows) != len(records)
                    or len(rows.get("name", "")) > 80
                    or rows.get("reply style", "standard")
                    not in ("standard", "brief", "steps")
                ):
                    raise MemoryUnavailable("Invalid memory data. Check the database.")
                if before is None:
                    return rows
                if rows != before:
                    raise MemoryUnavailable("Memories changed. Please try again.")
                if key is None:
                    db.execute("DELETE FROM memories")
                    return {}
                if value is None:
                    db.execute("DELETE FROM memories WHERE key = ?", (key,))
                    rows.pop(key, None)
                else:
                    if key not in rows and len(rows) >= MAX_ITEMS:
                        raise MemoryUnavailable(
                            "Memory is full. Forget a detail first."
                        )
                    db.execute(
                        "INSERT INTO memories(key, value) VALUES(?, ?) "
                        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
                        (key, value),
                    )
                    rows[key] = value
                return rows
        except sqlite3.Error:
            raise MemoryUnavailable(
                "Local memory is unavailable. Check the database and try again."
            ) from None

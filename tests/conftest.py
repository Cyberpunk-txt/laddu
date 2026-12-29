"""Never read or edit a developer's personal memories during tests."""

from pathlib import Path

import pytest


@pytest.fixture(autouse=True)
def private_data_home(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    monkeypatch.setattr(
        "laddu.platforms.macos_runtime.local_data", lambda: tmp_path / "data"
    )
    monkeypatch.setattr(
        "laddu.platforms.windows_runtime.local_data", lambda: tmp_path / "data"
    )

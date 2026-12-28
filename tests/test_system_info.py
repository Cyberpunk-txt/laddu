"""Exercise system commands independently of the host hardware."""

from types import SimpleNamespace

import psutil
import pytest

from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.platforms import base


@pytest.fixture
def assistant() -> Assistant:
    return Assistant(
        Settings(
            _env_file=None,
            assistant_name="Laddu",
            user_name="Sam",
            wake_word="Hey Laddu",
            debug=False,
            log_level="INFO",
        )
    )


def test_cpu_sample_on_each_request(
    assistant: Assistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    samples = iter([12.0, 3.4])

    def sample(interval: float) -> float:
        assert 0 < interval < 0.5
        return next(samples)

    monkeypatch.setattr(psutil, "cpu_percent", sample)
    assert assistant.respond("cpu usage").text == "Your current CPU usage is 12%."
    assert assistant.respond("cpu usage").text == "Your current CPU usage is 3.4%."


def test_ram_and_os(assistant: Assistant, monkeypatch: pytest.MonkeyPatch) -> None:
    memory = SimpleNamespace(used=3_200_000_000, total=8_000_000_000)
    monkeypatch.setattr(psutil, "virtual_memory", lambda: memory)
    monkeypatch.setattr(base.platform, "system", lambda: "Linux")
    assert assistant.respond("ram usage").text == (
        "Your system is using 3.2 GB out of 8 GB RAM."
    )
    assert (
        assistant.respond("system info").text == "You are running Linux with 8 GB RAM."
    )
    monkeypatch.setattr(base.platform, "system", lambda: "Darwin")
    assert assistant.respond("os info").text == "You are running macOS with 8 GB RAM."


def test_disk_uses_platform_volume(
    assistant: Assistant,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(base, "system_volume", lambda: "/volume")

    def read_disk(path: str) -> SimpleNamespace:
        assert path == "/volume"
        return SimpleNamespace(used=2_120_000_000, total=20_000_000_000)

    monkeypatch.setattr(psutil, "disk_usage", read_disk)
    assert assistant.respond("Disk USAGE").text == (
        "Your system is using 2.1 GB out of 20 GB disk space."
    )


@pytest.mark.parametrize(
    ("command", "plugged", "state"),
    [
        ("battery", True, "plugged in"),
        ("battery info", False, "unplugged"),
        ("battery status", None, "power source unknown"),
    ],
)
def test_battery(
    assistant: Assistant,
    monkeypatch: pytest.MonkeyPatch,
    command: str,
    plugged: bool | None,
    state: str,
) -> None:
    battery = SimpleNamespace(percent=54.8, power_plugged=plugged)
    monkeypatch.setattr(psutil, "sensors_battery", lambda: battery, raising=False)
    assert assistant.respond(command).text == f"Battery level is 55% ({state})."


def test_missing_battery(assistant: Assistant, monkeypatch: pytest.MonkeyPatch) -> None:
    def unsupported() -> None:
        raise NotImplementedError

    expected = "Battery information is unavailable."
    monkeypatch.setattr(psutil, "sensors_battery", lambda: None, raising=False)
    assert assistant.respond("battery").text == expected
    monkeypatch.setattr(psutil, "sensors_battery", unsupported)
    assert assistant.respond("battery").text == expected
    monkeypatch.delattr(psutil, "sensors_battery")
    assert assistant.respond("battery").text == expected


@pytest.mark.parametrize(("count", "threads"), [(1, 1), (4, 2), (6, 3), (12, 4)])
def test_inference_respects_cpu_affinity(
    monkeypatch: pytest.MonkeyPatch, count: int, threads: int
) -> None:
    monkeypatch.setattr(
        base.os, "sched_getaffinity", lambda _: set(range(count)), raising=False
    )
    assert base.inference_threads() == threads

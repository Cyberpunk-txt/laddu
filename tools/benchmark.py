"""Repeatable local benchmark. Run from the project root with the installed Python."""

import argparse
import os
import subprocess
import sys
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter, sleep

import psutil

COMMAND = [sys.executable, "-m", "laddu"]


def report(label: str, values: list[float], unit: str = "ms") -> None:
    print(
        f"{label} ({len(values)}) median {median(values):.3f} {unit}, "
        f"max {max(values):.3f} {unit}",
        flush=True,
    )


def prompt(proc: subprocess.Popen[bytes], command: str = "") -> bytes:
    assert proc.stdin and proc.stdout
    if command:
        proc.stdin.write((command + "\n").encode())
        proc.stdin.flush()
    data = bytearray()
    while not data.endswith(b"You: "):
        char = proc.stdout.read(1)
        if not char:
            raise RuntimeError("CLI exited before the next prompt")
        data.extend(char)
    return bytes(data)


def cli(runs: int) -> None:
    starts, commands, recalls, ram = [], [], [], []
    for i in range(runs):
        start = perf_counter()
        with subprocess.Popen(
            [*COMMAND, "--llm", "off"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            prompt(proc)
            starts.append((perf_counter() - start) * 1000)
            host = psutil.Process(proc.pid)
            if i == 0:
                print(
                    f"CLI CPU {host.cpu_percent(3)}%, children {len(host.children())}"
                )
            ram.append(host.memory_info().rss / 1e6)
            for command in ("time", "date", "system info", "ram usage", "cpu usage"):
                start = perf_counter()
                prompt(proc, command)
                commands.append((perf_counter() - start) * 1000)
            if i == 0:
                prompt(proc, "remember my color is blue")
            for _ in range(10):
                start = perf_counter()
                result = prompt(proc, "recall color")
                recalls.append((perf_counter() - start) * 1000)
                if b"blue" not in result:
                    raise RuntimeError("SQLite recall failed")
            proc.communicate(b"exit\n", timeout=5)
    report("CLI startup", starts)
    report("CLI idle RSS", ram, "MB")
    report("Built-ins", commands)
    report("SQLite recall", recalls)


def gui(runs: int) -> None:
    ram = []
    for i in range(runs):
        with subprocess.Popen([*COMMAND, "--gui", "--llm", "off", "--browser"]) as proc:
            try:
                sleep(1.25)
                host = psutil.Process(proc.pid)
                if i == 0:
                    print(f"GUI idle CPU {host.cpu_percent(3)}%")
                if proc.poll() is not None:
                    raise RuntimeError("GUI startup failed")
                ram.append(host.memory_info().rss / 1e6)
            finally:
                proc.terminate()
    report("GUI offscreen idle RSS", ram, "MB")

    if len(COMMAND) == 1:
        return  # Only measure the external GUI in executable mode.

    from PySide6.QtWidgets import QApplication

    from laddu.core.assistant import Assistant
    from laddu.core.config import Settings
    from laddu.gui.window import Window

    qt = QApplication([])
    qt.setCursorFlashTime(0)
    window = Window(Assistant(Settings(llm_provider="off"), browser_enabled=True))
    window.show()
    qt.processEvents()
    times = []
    for _ in range(100):
        start = perf_counter()
        window._refresh()
        times.append((perf_counter() - start) * 1000)
    report("GUI control refresh", times)
    window.close()


def voice(runs: int) -> None:
    from laddu.voice.engines import synthesize
    from laddu.voice.session import listen

    tts, stt = [], []
    for _ in range(runs):
        start = perf_counter()
        samples, _ = synthesize("What time is it?")
        tts.append((perf_counter() - start) * 1000)
        start = perf_counter()
        transcript = listen(samples.tobytes())
        stt.append((perf_counter() - start) * 1000)
        if transcript.casefold().rstrip("?.!") != "what time is it":
            raise RuntimeError("Unexpected local transcription")
    report("Speech synthesis in memory", tts)
    report("Transcription including worker", stt)


def qwen(runs: int) -> None:
    times, peaks = [], []
    for _ in range(runs):
        with subprocess.Popen(
            [*COMMAND, "--llm", "ollama", "--no-memory"],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
        ) as proc:
            prompt(proc)
            host = psutil.Process(proc.pid)
            start = perf_counter()
            assert proc.stdin
            proc.stdin.write(
                b"What is the capital of France? Answer with just the city.\nexit\n"
            )
            proc.stdin.flush()
            peak = 0
            while proc.poll() is None:
                current = 0
                for child in host.children(recursive=True):
                    try:
                        current += child.memory_info().rss
                    except psutil.NoSuchProcess:
                        pass
                peak = max(peak, current)
                sleep(0.05)
            result = proc.communicate()[0]
            if b"paris" not in result.lower() or proc.returncode:
                raise RuntimeError("Expected local Qwen reply missing")
            times.append(perf_counter() - start)
            peaks.append(peak / 1e6)
    report("Qwen turn through CLI exit", times, "s")
    report("Qwen peak child RSS (excludes external servers)", peaks, "MB")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("cli", "gui", "voice", "qwen"))
    parser.add_argument("--runs", type=int, default=5)
    parser.add_argument("--executable", type=Path, help="benchmark a standalone build")
    args = parser.parse_args()
    if args.executable:
        if args.mode == "voice":
            parser.error("Use the standalone --check for the speech round trip")
        COMMAND = [str(args.executable.resolve(strict=True))]
    if args.runs < 1:
        parser.error("Use at least one run")
    with TemporaryDirectory() as home:
        os.environ.update(
            XDG_DATA_HOME=home,
            QT_QPA_PLATFORM="offscreen",
            OPENBLAS_NUM_THREADS="1",
        )
        if args.mode != "qwen":
            os.environ["LOCALAPPDATA"] = home
            if sys.platform == "darwin":
                os.environ["HOME"] = home
        {"cli": cli, "voice": voice, "qwen": qwen, "gui": gui}[args.mode](args.runs)

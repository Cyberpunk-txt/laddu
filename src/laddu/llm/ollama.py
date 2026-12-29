"""Local CPU inference with the Qwen2.5 1.5B Instruct Q4_K_M build."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from collections.abc import Iterator
from contextlib import contextmanager
from typing import TYPE_CHECKING

from laddu.llm import ModelError
from laddu.platforms.base import inference_threads
from laddu.platforms.launch import external_environment, system_libraries

if TYPE_CHECKING:
    from http.client import HTTPConnection

HOST = "127.0.0.1"
PORT = 11434
# Same Ollama manifest as qwen2.5:1.5b-instruct-q4_K_M (65ec06548149).
MODEL = "qwen2.5:1.5b"
INSTRUCTIONS = (
    "You are Laddu. Reply in plain text, at most two sentences and 40 words. "
    "Admit uncertainty. No actions, computer access or live data."
)


@contextmanager
def _server() -> Iterator[subprocess.Popen[bytes]]:
    """Own a loopback-only Ollama server for one turn when none is running."""
    import psutil

    # Measured cold load is about 1.14 GB. Leave room for the desktop.
    if psutil.virtual_memory().available < 1536 * 1024**2:
        raise ModelError(
            "Low memory. Free up RAM before starting Qwen. Local commands still work."
        )
    env = {
        **external_environment(),
        "OLLAMA_HOST": f"{HOST}:{PORT}",
        "OLLAMA_NO_CLOUD": "1",
        "OLLAMA_NOPRUNE": "1",
        "OLLAMA_NUM_PARALLEL": "1",
        "OLLAMA_MAX_LOADED_MODELS": "1",
    }
    try:
        executable = "ollama"
        if os.name == "nt":
            from laddu.platforms.windows_runtime import ollama_executable

            executable = ollama_executable()
        elif sys.platform == "darwin":
            from laddu.platforms.macos_runtime import ollama_executable

            executable = ollama_executable()
        with system_libraries():
            process = subprocess.Popen(
                [executable, "serve"],
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                env=env,
            )
    except OSError:
        raise ModelError(
            "Could not start Ollama. Check the local installation."
        ) from None
    try:
        yield process
    finally:
        if process.poll() is None:
            process.terminate()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                process.wait()


@contextmanager
def _connect() -> Iterator[HTTPConnection]:
    """Reuse a running server. Only retry connection setup, never a question."""
    from http.client import HTTPConnection

    connection = HTTPConnection(HOST, PORT, timeout=45)
    try:
        connection.connect()
    except ConnectionRefusedError:
        with _server() as process:
            for _ in range(50):
                if process.poll() is not None:
                    raise ModelError(
                        "Ollama stopped during startup. Check the installation."
                    ) from None
                time.sleep(0.1)
                try:
                    connection.connect()
                except ConnectionRefusedError:
                    continue
                yield connection
                return
            raise ModelError(
                "Ollama did not start. Try running 'ollama serve'."
            ) from None
    else:
        yield connection


def answer(question: str) -> str:
    """Use a small context and request immediate model unloading after generation."""
    from laddu.llm.http import post

    body = {
        "model": MODEL,
        "messages": [
            {"role": "system", "content": INSTRUCTIONS},
            {"role": "user", "content": question},
        ],
        "stream": False,
        "keep_alive": 0,
        "options": {
            "num_gpu": 0,
            "num_thread": inference_threads(),
            "num_ctx": 1024,
            "num_batch": 64,
            "num_predict": 96,
            "temperature": 0.2,
        },
    }
    try:
        with _connect() as connection:
            result = post(connection, "/api/chat", body)
    except OSError:
        raise ModelError("Could not connect to Ollama on this computer.") from None
    message = result.get("message")
    if not result.get("done") or not isinstance(message, dict):
        raise ModelError("Ollama returned an incomplete answer.")
    content = message.get("content")
    if not isinstance(content, str):
        raise ModelError("Ollama returned no text.")
    return content

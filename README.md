# Laddu 0.1.0

Laddu is a local personal assistant for Python 3.12. It answers a fixed set of
commands by keyboard or voice. Both modes work offline after setup, with no
account, API key, GPU or background service. Text mode needs no speech models.

## Run

From the project root with [uv](https://docs.astral.sh/uv/) installed, run

```bash
uv sync
uv run python -m laddu
```

The first sync may need internet access for Python and packages. Once installed,
use `uv run --offline python -m laddu` to prevent uv from accessing the network.
On Linux, `.venv/bin/python -m laddu` also runs the installed app directly and
saves the memory used by the uv launcher.

Type `help` to see all phrases. Commands ignore case, extra spaces and trailing
question marks, periods and exclamation points.

| Try | Result |
| --- | --- |
| `hello`, `what is your name` | Personalized greeting or introduction |
| `what time is it`, `what is today's date` | Current local time or date |
| `cpu usage` | System-wide usage over a 100 ms sample |
| `ram usage`, `disk usage` | Used and total space in decimal GB |
| `system info` | OS name and memory visible to the OS |
| `battery info` | Charge and power source when available |
| `help` | Complete command list with aliases |
| `exit`, `quit` | Personalized goodbye |

Ctrl+C and end of input (Ctrl+D on Linux) also close the session. Unknown or
oversized commands return a help hint. Laddu has no shell command handler.

## Push-to-talk voice mode

Run from the project root. Linux needs the PortAudio shared library and working
default audio devices. For a fresh checkout, install the optional dependencies
and download the English models once.

```bash
uv sync --extra voice
uv run --extra voice python -m laddu.voice.models
```

Start a voice session offline.

```bash
uv run --offline --extra voice python -m laddu --voice
```

At `You:`, press **Enter on an empty line**, pause briefly for the microphone
to open, then say **“What time is it?”** within four seconds. Laddu prints
the transcript and reply, reads the reply aloud and waits for another Enter.
You can also type a command to hear the answer. Say or type `exit` to finish.
Ctrl+C stops the session, including during voice processing.

The microphone opens only for a requested recording. Speech and recognition
stay on the machine. The app saves no audio or transcript files. Transcripts
are visible in the terminal, including its scrollback.

- The [Whisper.cpp Tiny English model](https://huggingface.co/ggerganov/whisper.cpp/blob/main/ggml-tiny.en-q5_1.bin)
  and [Sherpa-ONNX Lessac low INT8 voice](https://github.com/k2-fsa/sherpa-onnx/releases/tag/tts-models)
  download about 53 MB in total. Setup verifies SHA-256 checksums and installs
  them in the ignored `.models/` folder. Ordinary sessions never run the downloader.
- If models are missing, run the setup commands from this directory. For a
  damaged installation, move `.models/` aside before rerunning setup.
- If audio fails, check the OS default input and output, microphone permissions
  and PortAudio. You can still type. Playback errors mute the rest of that session.
- A plain `uv sync` can remove optional packages. Keep `--extra voice` on voice
  runs. After voice setup, `.venv/bin/python -m laddu --voice` also works on Linux.

## Hands-free wake mode

Use the same voice extra and install the additional models once from the
project root. This setup also installs any missing speech models.

```bash
uv sync --extra voice
uv run --extra voice python -m laddu.voice.models --wake
```

Start the listener with the following command.

```bash
uv run --offline --extra voice python -m laddu --wake
```

1. When Laddu displays `Listening for "Hey Laddu"...`, say **“Hey Laddu”**.
2. Pause until you see `Listening for your command...`, then say one command
   such as **“What time is it?”**. Start within five seconds. Keep it under
   eight seconds and pause for about half a second at the end.
3. Laddu prints and speaks the answer, then waits for the next wake phrase.
   Say “Hey Laddu”, pause, then say “exit” to quit. Ctrl+C also stops listening.

Only `--wake` keeps the microphone open while waiting. It runs in the foreground
and processes speech locally. Laddu discards pre-trigger audio, closes the
microphone before transcription and playback, and listens again after playback.
If no command follows, it returns to waiting. A device or setup failure falls
back to keyboard input.

Setup downloads about 18 MB for [Sherpa-ONNX keyword spotting](https://github.com/k2-fsa/sherpa-onnx/releases/tag/kws-models)
and [Silero VAD](https://k2-fsa.github.io/sherpa/onnx/vad/silero-vad.html).
Only the required INT8 model files and tokens remain in `.models/`, about 5.3 MiB
extra. On Linux, run `.venv/bin/python -m laddu --wake` after setup to avoid the
memory overhead of the uv launcher.

## Personalize

Defaults work without a configuration file. To customize them, copy
[.env.example](.env.example) to `.env` in the directory where you run Laddu,
edit the copy and restart. Existing environment variables take precedence.

```dotenv
ASSISTANT_NAME=Laddu
USER_NAME=Saurabh
WAKE_WORD=Hey Laddu
LOG_LEVEL=INFO
DEBUG=false
```

Names accept 1–80 printable characters after trimming. The bundled keyword
tokens support only `WAKE_WORD=Hey Laddu`. Other phrases disable wake mode.
Log levels are DEBUG, INFO, WARNING, ERROR and CRITICAL.
Setting DEBUG to true enables debug logging regardless of LOG_LEVEL. Diagnostic
messages go to stderr. Laddu does not save conversations or log raw input.
Invalid settings produce a message naming the affected fields and exit status 2.

## Development

```bash
uv run pytest
uv run --extra voice pytest
uv run ruff check .
uv run ruff format --check .
```

Use `uv run ruff format .` to apply formatting. The lockfile pins dependencies.
Runtime dependencies are psutil for system readings and Pydantic with
pydantic-settings for configuration. The voice extra uses pywhispercpp,
Sherpa-ONNX and its matching core library, NumPy and sounddevice. The voice
tests include a real in-memory speech round trip when both models are present.
No test uses physical audio devices. pytest and Ruff are development tools.

See [architecture and measurements](docs/architecture.md), the
[roadmap](docs/roadmap.md) and the [project specification](PROJECT.md).

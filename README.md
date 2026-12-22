# Laddu 0.1.0

Laddu is a local, text-based personal assistant for Python 3.12. It answers a
fixed set of commands, reads the system clock and hardware counters on demand,
and waits for terminal input between requests. It needs no account, API key,
GPU, models or background service.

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

Names and the reserved wake word accept 1–80 printable characters after trimming.
The wake word is inactive. Log levels are DEBUG, INFO, WARNING, ERROR and CRITICAL.
Setting DEBUG to true enables debug logging regardless of LOG_LEVEL. Diagnostic
messages go to stderr. Laddu does not save conversations or log raw input.
Invalid settings produce a message naming the affected fields and exit status 2.

## Development

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

Use `uv run ruff format .` to apply formatting. The lockfile pins dependencies.
Runtime dependencies are psutil for system readings and Pydantic with
pydantic-settings for configuration. pytest and Ruff are development tools.

See [architecture and measurements](docs/architecture.md), the
[roadmap](docs/roadmap.md) and the [project specification](PROJECT.md).

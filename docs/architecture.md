# Laddu architecture

## A command from input to reply

1. `src/laddu/__main__.py` calls `main.py`. The installed `laddu` command uses
   the same entry point. Startup validates settings and configures logging.
2. `main.run_cli` prints the greeting and blocks in `input()`. It prints replies,
   handles Ctrl+C and EOF, and ends the session when a reply requests exit.
3. `core/assistant.py` binds settings and a callable clock to the skills.
   `Assistant.respond` returns a `Reply` containing text and an exit flag. The
   assistant can be tested without a terminal.
4. `core/command_router.py` looks up a complete normalized phrase in a dictionary.
   A 256-character limit applies before normalization. Each command groups its
   aliases with its handler. The router checks for duplicate phrases at startup
   and generates help from those same definitions.
5. A matched handler returns text. An unknown phrase invokes no handler. If a
   handler fails, Laddu logs only its registered phrase and the exception type,
   returns a short error and keeps the session running.

## Module responsibilities

All paths below are relative to `src/laddu/`. The package initializers have no
startup side effects.

| Module | Responsibility |
| --- | --- |
| `core/config.py` | Load immutable settings using Pydantic. Environment variables override the local UTF-8 .env file, which overrides defaults. |
| `utils/logger.py` | Set the stderr log level and format. No log files are created. |
| `skills/greetings.py` | Format a greeting, introduction or farewell from configured names. |
| `skills/datetime_skill.py` | Format fresh local clock readings, including noon and midnight. Tests pass a controlled clock to the assistant. |
| `skills/system_info.py` | Read psutil counters when requested and format usage, OS and battery replies. |
| `platforms/base.py` | Map OS names, choose the filesystem root and handle absent or unsupported battery sensors. |

## Adding a command

Write a focused function returning text in the appropriate skill module. Register
a `Command` with its phrases and callable in `Assistant`. Bind any dependencies
there so skills remain independent of terminal input. Keep host-specific logic in
`platforms/`. Test the response, aliases and relevant failure cases. Help updates
automatically. Never treat an input phrase as executable code.

## Resource use

The app runs in one thread. Only the CPU command waits for a sampling interval,
which gives a meaningful first reading without a polling task. There are no
model downloads, scheduled jobs or application network calls.

Local Linux measurements used Python 3.12.15, uv 0.13.0 and an already synced
environment. uv ran in offline mode. A separate driver timed the process and
read replies through pipes. These observations describe this host and workload.

| Measurement | Observed | Target |
| --- | ---: | ---: |
| Python process idle RSS | 35.3 MB | Below 100 MB |
| Idle CPU over 5 seconds | 0.0% | Below 1% |
| Launch through uv to first prompt, 5 runs | 194 ms median, 309 ms maximum | Below 2 s |
| Write command to next prompt, 55 requests | 101.1 ms maximum rounded up | Below 500 ms |

The uv launcher separately used 29.2 MB RSS and 0.0% idle CPU. RSS counts
resident pages and can include shared memory. The response sample covered five
runs of each primary query, help and an unknown phrase. The CPU sample was the
slowest. First installation time and cold-boot performance were not measured.

## Limits

- The assistant recognizes registered phrases only. It keeps no history.
- The OS may expose less RAM than the hardware label. Disk usage covers the
  root filesystem on Linux or the current drive root on Windows.
- Battery information depends on hardware and OS support.
- Linux was exercised locally. Windows and macOS still need native verification.

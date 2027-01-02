# Laddu architecture

## A command from input to reply

1. `src/laddu/__main__.py` calls `main.py`. The installed `laddu` command uses
   the same entry point. Startup validates settings and configures logging.
2. By default `main.run_cli` handles terminal input, replies, Ctrl+C and EOF.
   With `--gui`, `main` imports Qt and opens a window instead. Both front ends
   honor the same startup options and exit flag.
3. `core/assistant.py` binds settings and a callable clock to the skills.
   `Assistant.respond` returns a `Reply` containing text and an exit flag. The
   assistant can be tested without a terminal.
4. `core/command_router.py` looks up a complete normalized phrase in a dictionary.
   A 256-character limit applies before normalization. Each command groups its
   aliases with its handler. The router checks for duplicate phrases at startup
   and generates help from those same definitions.
5. After built-ins, the assistant checks memory, browser and desktop commands
   in that order before provider fallback. The memory skill can also select
   one saved detail for Ollama.
   A matched handler returns text. If a
   handler fails, Laddu logs only its registered phrase and the exception type,
   returns a short error and keeps the session running.

## Module responsibilities

All paths below are relative to `src/laddu/`. The package initializers have no
startup side effects.

| Module | Responsibility |
| --- | --- |
| `standalone.py` | Start a frozen application, route fixed worker commands, install optional assets on request and run offline checks. |
| `core/config.py` | Validate immutable settings with Pydantic. Explicit options override environment variables, then UTF-8 .env values and defaults. Import python-dotenv only when the file exists. |
| `core/memory.py` | Resolve the per-user SQLite path, enforce file permissions and apply parameterized changes inside short transactions. |
| `skills/memory.py` | Parse local memory commands, bound input, maintain name and reply style, and check confirmation before changing existing data. |
| `utils/logger.py` | Set the stderr log level and format. No log files are created. |
| `skills/greetings.py` | Format a greeting, introduction or farewell from configured names. |
| `skills/datetime_skill.py` | Format fresh local clock readings, including noon and midnight. Tests pass a controlled clock to the assistant. |
| `skills/system_info.py` | Read psutil counters when requested and format usage, OS and battery replies. |
| `skills/desktop.py` | Recognize desktop phrases, check session permission and manage lock confirmation. |
| `skills/browser.py` | Parse explicit browser commands, check session permission and confirm closing. |
| `browser/__init__.py` | Define supported sites, encoded search destinations and the tab limit. |
| `browser/session.py` | Start one optional worker on demand, bound waits for replies and release the worker on exit. |
| `browser/worker.py` | Own Playwright, the temporary Chromium session, request filtering and tab selection. |
| `platforms/base.py` | Map OS names, choose the filesystem root and handle absent or unsupported battery sensors. |
| `platforms/desktop.py` | Select the host adapter on demand and share volume and brightness limits. |
| `platforms/launch.py` | Keep packaged Qt and library search paths out of external desktop applications and Ollama. |
| `platforms/linux_desktop.py` | Select Linux utilities, check lock state and run fixed actions. |
| `platforms/windows_desktop.py` | Check the Windows session, resolve system apps and known folders, and dispatch media or lock requests. |
| `platforms/windows_devices.py` | Run one Windows Core Audio or WMI operation, then release COM resources. |
| `platforms/windows_runtime.py` | Resolve local data and Ollama paths, filter the browser environment and handle Windows pipes. |
| `platforms/macos_desktop.py` | Open approved apps and folders, control audio and Music, and request screen locking. |
| `platforms/macos_native.py` | Check the active Mac console session and control a supported built-in display. |
| `platforms/macos_runtime.py` | Resolve Application Support and Ollama paths, filter child environments and provide microphone guidance. |
| `gui/window.py` | Coordinate keyboard, microphone, wake, playback, errors and closing. |
| `gui/view.py` | Build the Qt Widgets layout and display a bounded plain-text transcript. |
| `gui/theme.py` | Define light and dark colors, widget styles and the local theme preference. |
| `gui/art.py`, `gui/laddu.svg` | Supply local icons and the home screen illustration. |
| `gui/tasks.py` | Dispatch one command on a temporary thread or one audio stage through Qt process pipes. |

## Desktop window

Only the optional `gui` extra needs PySide6 Essentials and its matching Shiboken
binding. The window uses Qt Widgets and a steady text caret to avoid periodic
repaints. The transcript and audio transport are created on first use. System
skills import psutil on demand. Each window reuses the six microphone,
wake and playback icons across control refreshes.

The header toggle applies a theme to the current window and updates speaker
labels in place. Qt stores the choice as `theme` in the user's Laddu settings
through `QSettings`. It defaults to light. This preference is independent
of SQLite, the assistant's context and the OS theme.

All widget access stays on the Qt event thread. A command temporarily disables
submission and calls the shared `Assistant.respond` on a `QThread`. Once it
finishes, the window inserts both names and messages as literal text. The
transcript is capped at 80 blocks, two per message. Clearing the chat drops
the last model exchange and cancels pending confirmations. Saved facts remain
until explicitly forgotten.

The GUI runs the existing `voice.worker` module through `QProcess`. Wake mode
reports listening state separately from its raw audio output. The wake process
exits before the transcription worker starts. Text and audio travel over pipes.
The next wake process starts after the reply and any playback. A typed command
can interrupt wake listening. Esc stops audio and disarms the listener.
Timeouts bound individual stages except the deliberate wait for a wake word.
Audio failures leave keyboard input available.

Close stops the audio worker and waits for any in-flight command to finish.
The window does not start a second command, resume listening or speak an answer
while closing. No tray service, conversation database or startup job is added.

## Local memory

Both front ends use the same assistant and memory skill. The GUI menu uses
the normal command path, including the same one-turn confirmation checks.
An explicit save creates the database. Starting without saved data performs
only a path check. With `--no-memory` Laddu skips storage entirely, leaves
personal commands local and keeps no previous model exchange.

The store uses a single `memories(key, value)` table, up to 32 rows. Each
connection caps SQLite record length at 4096 bytes before Python validates
the smaller field limits. Unexpected profile values and duplicate keys
stop the operation. On Linux and macOS
it uses an owner-only directory (0700) and file (0600) and rejects links or
insecure permissions on either. The data is plaintext. SQLite secure deletion
is enabled for changes and does not address external backups or snapshots.
Reads open SQLite in read-only mode. Each operation uses a fresh connection
on the calling thread, skips statement caching, uses a 200 ms busy timeout
and closes the connection immediately. There is no database service.
Startup retains only the name and response style. Memory commands reload the
small table. An unavailable store leaves ordinary commands usable.

A replacement, removal or reset holds a snapshot and a 30-second deadline.
The next input consumes the pending action. A matching confirmation takes an
immediate write transaction and checks that the snapshot still matches.
Another session's edits therefore invalidate stale confirmations. Recognition
errors and clearing chat invalidate memory, screen lock and browser close requests.
The `Reply.speech` property lets a list remain on screen without reading every
saved value aloud.

## Adding a command

Write a focused function returning text in the appropriate skill module. Register
a `Command` with its phrases and callable in `Assistant`. Bind any dependencies
there so skills remain independent of terminal input. Keep host-specific logic in
`platforms/`. Test the response, aliases and relevant failure cases. Help updates
automatically. Never treat an input phrase as executable code.

## Desktop actions

Both interfaces enable controls with `--desktop` for the current process. Keyboard and
voice input use the same `DesktopSkill`. It matches complete, printable phrases
and converts numeric arguments to integers. It reserves common action prefixes
such as `open` and `run` so malformed requests get a local diagnostic. This is
a limited vocabulary. Unrecognized input still follows the LLM setting.

### Linux

The platform module searches fixed system directories, uses argument lists
without a shell and removes the OpenAI key from child environments. Short
controls have a three-second timeout. GUI launches get a 100 ms check for
immediate failure, then run independently. A launch reply cannot verify that
a window appeared. Directory targets come from a fixed list relative to home.
Without `--browser`, the desktop browser launcher only starts the app.

Before launching apps or changing playback, volume or brightness, Laddu checks
Omarchy's lock state or logind's session lock hint. Missing or ambiguous results
block those actions. This relies on the desktop reporting its state accurately.
Read-only queries and normal question answering remain available. Lock requests
use a single-use 30-second monotonic deadline. A successful request ends the
session, including wake listening. No desktop poller or background worker runs.

### Windows

The adapter targets Windows 10 and 11 x64. Before mutations it requires an
active, unlocked session reported by [Windows session information](https://learn.microsoft.com/en-us/windows/win32/api/wtsapi32/ns-wtsapi32-wtsinfoex_level1_w).
An unavailable, truncated or unfamiliar result blocks the command. Screen
locking has the same expiring confirmation as Linux and calls
`LockWorkStation` only on confirmation.

Executables come from the Windows system directory, Windows directory or
fixed browser locations under Program Files. File Explorer accepts only the
selected [known folder](https://learn.microsoft.com/en-us/windows/win32/shell/knownfolderid).
UNC paths are rejected. The terminal receives only the argument to disable
AutoRun. Media commands use discrete [WM_APPCOMMAND messages](https://learn.microsoft.com/en-us/windows/win32/inputdev/wm-appcommand)
with a 1.5-second delivery timeout. Delivery does not confirm playback.

Volume and brightness each run in a short-lived Python process with a
five-second timeout and a second lock check before writes. This keeps COM
initialization off the GUI threads. [pycaw](https://github.com/AndreMiras/pycaw)
accesses the default audio endpoint. [comtypes](https://comtypes.readthedocs.io/en/stable/client.html)
accesses the local WMI backlight and its [brightness method](https://learn.microsoft.com/en-us/windows/win32/wmicoreprov/wmisetbrightness-method-in-class-wmimonitorbrightnessmethods).
Both packages are Windows-only dependencies. No persistent helper or
administrator permission is required.

SQLite uses the user's Local AppData directory on Windows and rejects
reparse points on the Laddu folder and database. Protection relies on the
existing local profile permissions. Temporary Ollama launches use an
absolute path to avoid searching the current directory for executables.

### macOS

The Mac adapter loads native libraries on demand using Python's `ctypes`.
Before desktop changes and browser actions, it checks that the user owns
`/dev/console` and that the [Quartz session](https://developer.apple.com/documentation/CoreGraphics/CGSessionCopyCurrentDictionary%28%29)
reports a completed login on the console. Missing session data, malformed
flags, a different console user or a reported lock block the action.
Quartz normally omits [the undocumented lock flag](https://github.com/jtroo/kanata/blob/main/src/oskbd/macos.rs)
when unlocked. The check accepts an absent or false lock flag only when
the other checks pass. A change in Apple's reporting could affect this
protection. The adapter releases copied session data and runs no polling loop.

The only desktop child programs are `/usr/bin/open` and `/usr/bin/osascript`.
They receive a restricted environment and a five-second timeout. Finder
gets only existing, non-symlink folders from the allowlist. For
[volume](https://developer.apple.com/library/archive/documentation/AppleScript/Conceptual/AppleScriptLangGuide/reference/ASLR_cmds.html)
the validated percentage is a separate argument. Music accepts four fixed
verbs and must already be running. After the shared confirmation, System
Events requests [Control-Command-Q](https://support.apple.com/en-ie/102650).
Success means the request was sent. macOS permissions and keyboard settings
can affect the result. Laddu never modifies privacy settings.

Brightness uses the optional, nonpublic [DisplayServices interface](https://github.com/Hammerspoon/hammerspoon/blob/master/extensions/brightness/libbrightness.m).
It requires exactly one active built-in display and a valid reading before a
write. Unsupported hardware or missing functions produce a local diagnostic.
No additional Python package, background service or privileged helper is needed.

Memory lives in the user's Library/Application Support directory. Managed
Ollama startup checks the application bundle and two standard Homebrew
paths. It retains the existing loopback, memory and concurrency limits.

## Browser automation

The CLI, GUI menu and voice transcripts use the same browser skill. Only
`--browser` enables it. The skill checks desktop lock state immediately before
each action. A close request also requires a matching next turn within 30
seconds. Search terms are encoded as one query parameter on a fixed HTTPS
endpoint. Browser requests never include saved facts or model output.

The first site, search or new tab starts a Python subprocess. It owns one
async Playwright event loop across commands, even when consecutive commands
come from different Qt threads. A restricted environment excludes provider
keys. JSON requests and replies use private pipes. The parent waits up to 22
seconds for a reply, then stops the worker without replaying the command.
The worker listens for browser closure while idle. Closing the last tab,
disconnecting Chromium or exiting Laddu ends the session.

macOS uses Playwright's installed Chromium with both `HOME` and
`CFFIXED_USER_HOME` pointing to the temporary directory. It shares the
Linux pipe implementation.

Windows uses Playwright's installed Chromium. A blocking reader thread feeds
the worker's asynchronous event loop. A short-lived thread in the parent
waits for each Windows pipe reply under the same deadline as Linux. These
threads only exist during browser use. Linux keeps its original pipe handling.

The worker launches sandboxed Chromium with a temporary home and a
nonpersistent context. It blocks service workers and page WebSockets,
declines downloads and
grants no extra permissions. It tracks up to three tabs in creation order.
Laddu selects tabs explicitly, independently of native window focus. Extra
pages and popups are closed. Only short status messages return to the
assistant. Page text and browser history never become commands or prompts.

The request handler limits document requests to GET on approved HTTPS hosts
and permits selected asset domains for subresources.
[Playwright routing](https://playwright.dev/python/docs/api/class-page#page-route)
only intercepts the first URL in a redirect chain. Laddu checks the final
URL after a navigation command and closes an unexpected destination. A
redirect can already have contacted another host by then. This filtering
doesn't provide network isolation. Sites can run their own scripts and
can store data during the session. Avoid signing in or entering secrets.

## Language models

The session-only `--offline` option overrides environment provider selection,
discards cloud configuration and chooses Ollama unless the caller specifies
`--llm off`. Incompatible flags fail before either front end starts. The
browser skill disables automation and the desktop skill blocks the browser
launcher. This policy covers Laddu's actions, without changing host network
settings or the policies of independently running applications.

The same `Assistant.respond` method accepts typed and transcribed questions.
Command matching always runs first. A failed skill stays local. When the router
finds no match, the assistant checks input length and printability before
invoking the selected provider. With no provider it returns the usual help hint.

| Module | Responsibility |
| --- | --- |
| `llm/__init__.py` | Select a callable provider and define shared instructions and safe errors. Tests can inject a callable directly. |
| `llm/http.py` | POST JSON with the Python standard library, bound responses to 64 KiB, close connections and discard error bodies. |
| `llm/ollama.py` | Connect to the loopback chat API, starting a temporary server only on connection refusal. Limit CPU and context, then request unloading. |
| `llm/openai.py` | Send one authenticated HTTPS Responses request with storage disabled and collect text from message items. |

The Ollama adapter uses the local Qwen2.5 1.5B Instruct Q4_K_M model. A
temporary server has cloud functionality disabled, accepts one request at a
time and loads at most one model. A ready server is reused. Only a process
started by Laddu is terminated by Laddu. Startup retries apply to connections
only. There is no question replay or automatic cloud fallback.

Before starting a temporary server, the adapter checks available RAM once.
The 1.5 GiB threshold leaves headroom over the measured 1.14 GB load.
Existing servers may already have the model loaded and are contacted
directly. Early server exit ends the startup wait. Qwen and Whisper take
half of the available logical CPUs rounded down, with a minimum of one
thread and maximum of four. CPU affinity takes precedence over host count.
Local instructions are kept short to limit prompt processing.

OpenAI credentials use a Pydantic secret excluded from settings dumps.
`llm.personalize` maps the selected style to a fixed instruction. Only an
explicit local request can include a named saved detail, serialized as user
data in Ollama's prompt. A follow-up explicitly adds the previous successful
model exchange to the selected provider's prompt. Ordinary questions include
neither. No provider receives audio, a whole profile or tools. A provider
response becomes a plain-text reply, limited to 360 characters for speech.
It cannot enter command routing again. The voice worker finishes transcription
before inference starts, and playback follows inference. No conversation
database, model-driven actions or persistent AI service is added.

## Voice mode

The CLI opts in with `--voice`. Transcripts use the same `Assistant.respond`
path as typed text. The command router never receives a recording. Text mode
starts without importing NumPy, PortAudio or either inference engine.

| Module | Responsibility |
| --- | --- |
| `voice/models.py` | Check local model paths. An explicit setup command downloads and verifies the models in temporary storage before moving them into place. |
| `voice/session.py` | Check the optional dependencies, limit worker lifetime, validate transcripts and send replies over stdin. |
| `voice/worker.py` | Use sounddevice for one four-second recording or one blocking playback. |
| `voice/engines.py` | Reject near-silence and run Whisper.cpp Tiny English Q5_1 or Sherpa-ONNX Lessac INT8 on the CPU. |

In push-to-talk mode, an empty Enter starts a recording. The microphone closes before inference.
Captured samples are mono float32 at 16 kHz. A recognized phrase is printed and
routed, then a separate worker speaks the reply. Help reads each primary phrase
once. Playback finishes before the next prompt. No wake word or passive listening
is active.

Each operation uses a fresh foreground process. Speech synthesis uses two
threads and recognition uses the bounded CPU count described above.
This adds model loading time but releases native memory after each operation,
keeps both models from occupying RAM together and isolates native library failures.
Workers have timeouts and no shell. Native stderr is suppressed to avoid exposing
private data. The CLI can continue with typed input or printed replies after an
audio error.

## Wake mode

`--wake` selects a foreground listener. `voice/wake.py` keeps one Sherpa-ONNX
GigaSpeech 3.3M keyword spotter and one Silero VAD instance loaded, each using
one CPU thread. The bundled `voice/keywords.txt` maps English subword spellings
of “Hey Laddu” to the same trigger. The listener reads 512 float32 samples
at a time from a blocking PortAudio stream. It uses raw buffers so the main
process can leave NumPy and Whisper in the short-lived voice workers.

1. During sustained near-silence the listener skips neural inference. Silero
   gates keyword processing during speech. An 18-frame rolling buffer preserves
   the beginning of the phrase while Silero confirms speech.
2. A keyword match resets the detectors and starts a fresh command buffer.
   The user has five seconds to start speaking. The listener retains up to
   576 ms before speech onset from **after** the trigger. This prevents clipping
   short initial words. About 480 ms of silence ends the command. A timeout
   after eight seconds of capture discards an incomplete command.
3. The microphone closes before the command enters the transcription worker
   over stdin. Replies follow the existing router and playback path. Only
   after playback completes does the next listening cycle begin.

## Packaging

`tools/release.py` builds a source distribution with the locked environment,
tests and build tools, then a platform-independent Python wheel. Its mandatory
runtime dependencies stay small. The optional packaging group adds PyInstaller
to the build environment. Each [native build](https://pyinstaller.org/en/stable/usage.html#supporting-multiple-operating-systems)
uses a console executable with a separate library directory. This avoids
extracting hundreds of megabytes at every CLI or worker launch. The runtime
hook in `tools/pyinstaller/` imports PyInstaller's Qt initializer only for
`--gui` and `--check`. The window, speech engines and Playwright load on demand.
The wheel and native build include the
SVG and keyword list. The standalone archive includes the Playwright driver.
Models and Chromium stay separate.

The frozen entry point uses the executable's directory for settings and
optional assets, independent of the caller's working directory. A fixed
dispatcher handles the existing isolated audio, browser and Windows device
subprocesses. It accepts no arbitrary Python module or source argument.
In source installations these workers start in Python's
[isolated mode](https://docs.python.org/3.12/using/cmdline.html#cmdoption-I).
Use the installed package in the project virtual environment.
External launches [restore host library lookup](https://pyinstaller.org/en/stable/common-issues-and-pitfalls.html#launching-external-programs-from-the-frozen-application).
The browser driver receives a restricted environment and a fixed browser cache.

The build checks archive paths, installs the wheel into a disposable core
environment and smoke-tests an extracted native archive with temporary memory.
Only successful checks produce a candidate directory. Review the
[release checklist](release.md) for additional native and distribution checks.

## Resource use

### Release dependency checks

Dry runs of the locked environment with all extras, development and packaging
tools found binary packages for all 40 dependencies on Windows x64 and
36 on macOS 14 Apple Silicon. Intel Mac resolution required allowing a
source build of pywhispercpp. Native builds remain unverified on these hosts.

### macOS verification

Dependency resolution on Linux targeted macOS 14 and Python 3.12. All 31
locked dependencies including extras and tools resolved to Apple Silicon
wheels. Intel resolved with a source build allowed for pywhispercpp 1.5.1.
The Intel keyboard, GUI and browser setup resolved with wheels alone.
These were dry runs. Native installation, permissions, hardware and
performance still need testing on a Mac.

Linux regression measurements with the Mac adapter present gave 33.0 MB
median CLI idle RSS, 130 ms median startup over five runs and 88.7 MB
median offscreen GUI idle RSS over three runs. Both sampled 0.0% idle CPU
for three seconds. The slowest of 25 built-in commands took 101 ms.
These idle readings exclude active voice, browser and AI processes.

After [macOS setup](../README.md#macos-setup) with all extras and Chromium,
run each check separately from the project directory. The Qwen measurement
requires a local model.

```bash
LADDU_TEST_CHROMIUM=1 .venv/bin/python -m pytest -q -rs
.venv/bin/python tools/benchmark.py cli
.venv/bin/python tools/benchmark.py gui --runs 3
.venv/bin/python tools/benchmark.py voice --runs 3
.venv/bin/python tools/benchmark.py qwen --runs 1
```

1. Check offline CLI and GUI commands, microphone denial and recovery,
   wake detection, spoken replies, memory after restart and local Qwen.
2. Try Calculator and Finder. Check output volume and built-in brightness,
   restore the original levels and test Music with and without a running player.
3. Cancel a lock request. Test a confirmed lock only when ready to sign in
   again. Verify the screen locks and Laddu exits.
4. Separately enable browser controls. Exercise tab creation, switching
   and confirmed closure. Check that Safari and existing tabs stay untouched.

### Windows verification

On Linux, dependency resolution found binary packages for all 34 locked
dependencies for Windows x64 and Python 3.12, including all extras and
developer tools. Simulations covered Windows desktop controls, voice through
the GUI, locked sessions, offline restrictions and device failures.
Anonymous pipe tests used real pipes on Linux.

Linux smoke measurements after adding the adapter showed 32.9 MB median
CLI idle RSS and 208 ms median startup over five runs. Offscreen GUI idle RSS
was 88.7 MB over three runs. Both sampled 0.0% idle CPU over three seconds.
The slowest of 25 built-in commands took 101 ms. These numbers exclude active
speech, models and browser processes.

Native Windows behavior and performance still need verification. After
[Windows setup](../README.md#windows-setup), use PowerShell in the project
root with all extras and Chromium installed.

```powershell
$env:LADDU_TEST_CHROMIUM = "1"
.\.venv\Scripts\python.exe -m pytest -q -rs
Remove-Item Env:LADDU_TEST_CHROMIUM
.\.venv\Scripts\python.exe tools\benchmark.py cli
.\.venv\Scripts\python.exe tools\benchmark.py gui --runs 3
.\.venv\Scripts\python.exe tools\benchmark.py voice --runs 3
.\.venv\Scripts\python.exe tools\benchmark.py qwen --runs 3
```

The native smoke test reads system paths and session information without
changing settings. Verify real hardware separately with the following checks.

1. Run offline with the window and local desktop controls. Check voice input,
   speech playback, wake detection, SQLite recall after restart and Qwen.
2. Try opening Calculator and Documents. Read volume and brightness. Test
   small level changes on a supported device and restore the starting levels.
   Check media controls with a player running.
3. Cancel a lock request and check the window stays open. Only test a
   confirmed lock when ready to sign back in.
4. In a separate session with browser controls enabled, open two blank tabs,
   switch tabs and confirm closing. Verify the ordinary browser stays open.

### Milestone 9 comparison

The baseline was commit `e1c0a6d`. Both runs used the installed Python 3.12
environment on the same Ryzen 5 4600HS Linux machine. See
[benchmark commands](../README.md#repeat-the-benchmarks) and
[`tools/benchmark.py`](../tools/benchmark.py). Times are medians unless noted.
Earlier measurements below describe their respective milestones.

| Measurement | Before | After |
| --- | ---: | ---: |
| CLI startup to prompt, 5 launches | 231 ms | 191 ms |
| CLI idle RSS, 5 launches | 36.8 MB | 33.1 MB |
| Offscreen GUI idle RSS, 3 launches | 92.9 MB | 88.7 MB |
| CLI and offscreen GUI idle CPU, 3 seconds each | 0.0% | 0.0% |
| Slowest of 25 built-in commands | 100.9 ms | 100.8 ms |
| SQLite recall, 50 commands | 0.447 ms | 0.274 ms |
| GUI control refresh, 100 calls | 0.586 ms | 0.021 ms |
| Whisper transcription including worker, 3 samples | 1.126 s | 0.849 s |
| Speech synthesis including model load, 3 samples | 2.615 s | 3.089 s |
| Short Qwen turn through CLI exit, 3 samples | 6.865 s | 7.062 s |
| Qwen peak summed child RSS, median of 3 runs | 1,137 MB | 1,136 MB |

The CLI had no idle children. The GUI ran with browser controls enabled
and no browser open. Refresh timing measures updating controls without
repainting. The voice benchmark synthesizes “What time is it?” and checks
the transcript. It excludes physical recording and playback. Shorter
Whisper windows caused repeated words in clean speech trials. The full window
remains the default. For 1–4 seconds of audio, Laddu estimates the 20th and
95th percentiles of 20 ms frame RMS before adding any padding. If the lower
level is at least 0.005 and the higher level is 2–4 times that, it uses
512 audio context positions and the cue “What is the question?” for a single
decode. The cue contains no command. No transcript correction or extra
inference pass runs.

Qwen answered a fixed question about France's capital with a fresh local
server each time. RSS was sampled about every 50 ms and includes shared
pages. Neither the Qwen turn nor synthesis got faster in this sample.
Model loading, CPU load and generated output vary. These small samples
cannot establish a general latency improvement for those stages. Keeping
the models unloaded between turns limits idle memory at the cost of startup
time. Wake listening, a native compositor and real websites add memory.

### Earlier baseline

The idle CLI runs in one thread. Only the CPU command waits for a sampling
interval for system information. Language models make requests only when enabled
and given a valid unmatched question.

The original text CLI measurements used Python 3.12.15, uv 0.13.0 and an already synced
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

In a separate Linux voice test, the Python process reached its first prompt
through uv in 286 ms, used 35.4 MB RSS and measured 0.0% CPU over three idle
seconds. uv used another 29.7 MB. A virtual ALSA device supplied a synthesized
“What time is it?” and captured the spoken answer. Sampling about every 25 ms
showed worker RSS peaks of 152.3 MB for recognition and 120.7 MB for speech
output. Both workers had exited at the next prompt. The Python process then
used 35.4 MB RSS.

That turn took 6.5 seconds with file-backed audio running faster than real
time. This includes worker startup and model loading. Real microphone capture
and speaker playback add wall time. Voice processing exceeds the 500 ms target
for simple text commands. These samples describe one machine and workload.

In a separate wake-mode test, the Python process reached the listening prompt
in 0.93 seconds with a virtual ALSA device and used 90.1 MB RSS. After a spoken
turn it used 98.2 MB. In a separate ten-turn detector replay, RSS settled around
99.3 MB. Ten seconds of paced silent frames used about 0.6% CPU. The silent-frame
test excludes physical device overhead. These figures exclude uv and the
temporary transcription and playback processes. Noise and speech increase CPU
use. Measurements vary with host load.

The earlier keyword decoder used 24 active paths, a boost of 2.0 and a threshold of
0.12. During tuning, it detected 14 of 15 synthesized “Hey Laddu” samples
with varying pronunciation and rejected five unrelated samples. These clips
helped select the settings and do not measure real-world accuracy.
The [internal microphone comparison](linux-hardware-check.md#paired-replay)
led to a boost of 1.25 and threshold of 0.08 with the same 24 paths and
single-threaded Silero and Sherpa models.
The [follow-up wake test](linux-hardware-check.md#wake-word-follow-up)
reduced the boost to 0.85. The threshold, path count, keyword spellings
and models stayed unchanged.

### Language model measurements

On this Linux machine, a text session with Ollama selected used 35.9 MB RSS
at its first prompt and measured 0.0% CPU over three idle seconds. The time
command took under 1 ms and started no children. A local question took 13.8 s
including model startup. Summed child RSS peaked near 1.13 GB.

In a separate virtual ALSA test the complete wake, transcription, Qwen and
playback cycle took about 27 seconds from launch until the listener resumed.
Summed RSS of Laddu and its children peaked near 1.10 GB. The host was under
memory pressure. These samples include shared pages and do not predict live
audio latency. No temporary model process remained. Cloud latency and live API
access were not measured.

### Desktop measurements

With the voice extra installed, five offline launches through uv using
`--desktop --llm off` in text mode reached the prompt in 267 ms median and
372 ms maximum. The Python process used 36.0 MB RSS, one thread, no idle
children and 0.0% CPU over five idle seconds. uv used another 28.9 MB RSS.
Across 25 live backlight queries, time to the next prompt was 3.7 ms median
and 5.5 ms maximum. These numbers exclude speech processing and launched apps.

Virtual push-to-talk audio exercised a real brightness query and spoken reply.
Synthetic wake audio exercised brightness, volume, calculator and both lock
turns with simulated desktop tools. The tests in `tests/test_desktop.py`
replace process calls to avoid changing desktop state.

### GUI measurements

On this Linux Wayland desktop with PySide6 Essentials 6.12.1, the keyboard-only
window launched directly from the virtual environment reported ready after
407 ms, including a 100 ms delay after showing it. During five idle seconds it
used 0.6% CPU and had no child processes. RSS was 100.5 MB, just over the
100 MB target. Private memory was 73.7 MB. Window size, display scaling, native
libraries and the compositor can affect these readings.

Five offscreen runs with desktop controls enabled took 294 ms median to first
paint. The Python process used about 94 MB RSS, rising to about 95 MB after
commands. Across 25 live brightness queries, submission to reply insertion
took 8.7 ms median and 11.9 ms maximum. These samples exclude uv and speech.
Virtual ALSA tests exercised both microphone modes with a synthesized
brightness question, the real local models and captured playback. Wake and
speech workers add memory while active. Physical devices and room acoustics
were not measured.

### Memory measurements

With two saved entries the database used 12,288 bytes. Across five launches
using the virtual environment directly, the median time to a personalized
CLI prompt was 235 ms. The Python process used 36.7 MB RSS and measured 0.0%
CPU over five idle seconds with one thread and no children. Across 50 recall
commands the median round trip was 0.24 ms, with a 1.21 ms upper bound in this
sample. The offscreen GUI with the same database used 93.7 MB RSS and measured
0.0% CPU over three idle seconds. Actual window memory varies by compositor.

Virtual ALSA input and playback exercised saving a synthetic preference in
wake mode and recalling it in a new GUI process with push-to-talk. A third
CLI session read the same test database. Provider request bodies were tested
with simulated connections and no real personal data.

### Browser measurements

With `--browser --desktop --llm off`, five direct CLI runs reached the first
prompt in 245 ms median and 342 ms maximum. The CLI used 35.3 MB RSS and the
offscreen GUI used 92.9 MB RSS. Both measured 0.0% CPU over five and three
idle seconds respectively, with no child processes. Across 25 CLI requests,
`browser help` took under 1 ms. These measurements exclude wake listening.

In a separate desktop run the first blank tab took 1.16 seconds, above the
simple command target. A second took 75 ms and switching took 52 ms. Combined
private memory for the worker, driver and Chromium processes was about 341 MB
with one blank tab and 348 MB with two. Confirming browser closure took 331 ms
and left no children. Live pages, media, network latency and system load can
increase memory or time substantially.

Virtual ALSA and synthetic speech exercised a Google search by push-to-talk
and opening Google by wake word in the GUI with browser actions simulated.
One misrecognized Wikipedia command opened nothing. The separate opt-in
Chromium integration test serves offline fixtures, so it does not measure
live site compatibility.

## Limits

- Built-in commands require registered phrases. Model answers can be inaccurate.
  Follow-up context is limited to one previous model exchange in RAM.
- The OS may expose less RAM than the hardware label. Disk usage covers the
  root filesystem on Linux and macOS or the current drive root on Windows.
- Battery information depends on hardware and OS support.
- Wake mode expects a pause between the phrase and the command. A real room
  may produce false activations or missed detections. Tests used synthetic
  speech and virtual devices.
- Linux was exercised locally. Windows and macOS still need native verification.

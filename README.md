# Laddu 0.1.0

Laddu is a local-first personal assistant for Python 3.12. Built-in commands
work offline by keyboard or voice. For general questions, choose local Qwen
through Ollama or opt in to the OpenAI API. Text mode needs no speech models.

**Local release candidate.** If you have an extracted Laddu archive, see the
[standalone guide](docs/release.md) for startup, optional downloads, native
checks and checksum verification. No public release has been published.

## Install from source

Start with the source files, then choose your platform. These instructions
have been tested on Omarchy Linux (Arch-based). Native verification is
pending on the other systems.

### Get the source

If you already have the project, open a terminal in the folder containing
`pyproject.toml` and `uv.lock`. Otherwise, download and extract the ZIP from
the [Laddu repository](https://github.com/Cyberpunk-txt/laddu) using
**Code → Download ZIP**, or use Git in PowerShell or a terminal.

```sh
git clone https://github.com/Cyberpunk-txt/laddu.git
cd laddu
```

Run the commands for your OS from this folder as a regular user. Stay
online for initial setup. [uv](https://docs.astral.sh/uv/getting-started/installation/)
can download Python 3.12 and creates a local `.venv`. Speech setup downloads
about 71 MB of models to `.models/`. Keep both folders with the project.

**Choose one installation** for your OS. Keyboard mode uses the least RAM.
The desktop option includes the window, microphone, speech output and wake
word. On an 8 GB PC, start with the microphone button and enable **Hey Laddu**
only when needed. Both options work offline without an API key or Ollama.

| Setup guide | Target systems |
| --- | --- |
| [Windows](#windows-setup) | Windows 10 or 11, x64 |
| [macOS](#macos-setup) | macOS 14 or later, Apple Silicon or Intel |
| [Linux](#linux-setup) | x86-64 desktops running Arch Linux, Manjaro, Ubuntu, Debian, Linux Mint, Pop!_OS, Fedora or openSUSE |

## Windows setup

Open PowerShell. If `uv --version` fails, install uv with WinGet, then
reopen PowerShell in the project folder. If WinGet is unavailable, use
the [Windows installer instructions](https://docs.astral.sh/uv/getting-started/installation/).

```powershell
winget install --id=astral-sh.uv -e
```

**Keyboard only**

```powershell
uv sync --locked --no-dev
.\.venv\Scripts\python.exe -m laddu --offline --llm off
```

**Desktop with voice**

```powershell
uv sync --locked --no-dev --extra gui --extra voice
.\.venv\Scripts\python.exe -m laddu.voice.models --wake
.\.venv\Scripts\python.exe -m laddu --gui --desktop --offline --llm off
```

Allow desktop apps to access your microphone in Windows settings if you
want voice input. Continue to [Check your installation](#check-your-installation).

For local AI, install [Ollama](https://ollama.com/download/windows), start it,
run `ollama pull qwen2.5:1.5b` once while connected, then omit `--llm off`.
Laddu can start a temporary server from the standard per-user or Program
Files installation. Start Ollama yourself for a custom installation path.

For online browser automation, install Playwright's Chromium separately.
This example enables browser controls and leaves cloud AI off.

```powershell
uv sync --locked --no-dev --all-extras
.\.venv\Scripts\python.exe -m playwright install --no-shell chromium
.\.venv\Scripts\python.exe -m laddu --gui --desktop --browser --llm off
```

Windows uses the [same command phrases](#desktop-controls) as Linux.
The [Windows verification checklist](docs/architecture.md#windows-verification)
covers native tests and device limitations.

## macOS setup

Open Terminal. If `uv --version` works, skip the installer. To install uv,
use the [macOS standalone installer](https://docs.astral.sh/uv/getting-started/installation/#standalone-installer)
or run this command if you have Homebrew.

```bash
brew install uv
```

**Keyboard only**

```bash
uv sync --locked --no-dev
.venv/bin/python -m laddu --offline --llm off
```

**Desktop with voice**

On Intel Macs, the locked Whisper package needs a
[source build](https://github.com/absadiki/pywhispercpp/blob/main/setup.py).
If Apple's Command Line Tools are missing, run `xcode-select --install`
and finish the installer first. The following commands work from the
project folder and limit compilation to two jobs.

```bash
CMAKE_BUILD_PARALLEL_LEVEL=2 uv sync --locked --no-dev --extra gui --extra voice
.venv/bin/python -m laddu.voice.models --wake
.venv/bin/python -m laddu --gui --desktop --offline --llm off
```

In **System Settings → Privacy & Security**, check access for the app
that launched Laddu, such as Terminal. Grant only what you use.

- **Microphone** enables voice input and wake detection.
- **Automation** allows control of Music or System Events when requested.
- **Accessibility** allows System Events to send the lock shortcut. If you
  prefer to leave this off, lock the Mac manually with Control-Command-Q.

Continue to [Check your installation](#check-your-installation).
For offline questions, install [Ollama](https://ollama.com/download/mac),
run `ollama pull qwen2.5:1.5b` once while connected and omit `--llm off`.
Start Ollama yourself if it lives outside Applications or Homebrew's
standard paths.

For optional online browser automation, add Playwright and its Chromium.
This example keeps the voice and GUI extras installed.

```bash
CMAKE_BUILD_PARALLEL_LEVEL=2 uv sync --locked --no-dev --all-extras
.venv/bin/python -m playwright install --no-shell chromium
.venv/bin/python -m laddu --gui --browser --desktop --llm off
```

See the [macOS verification checklist](docs/architecture.md#macos-verification)
for native tests, device limitations and resource measurements.

## Linux setup

For keyboard input alone, skip
to [Install and run on Linux](#install-and-run-on-linux). For the desktop
window and voice, use a graphical desktop with working audio and glibc 2.34
or newer, as required by the locked x86-64 PySide6 wheel. Check your version
with `getconf GNU_LIBC_VERSION`.

Run **only the block for your distribution** to install PortAudio and
common [Qt display libraries](https://doc.qt.io/qt-6/linux-requirements.html).
Then continue to [Install and run on Linux](#install-and-run-on-linux).

### Arch Linux and Manjaro

On an up-to-date system, including Omarchy, use pacman.

```bash
sudo pacman -S --needed portaudio libglvnd libxkbcommon-x11 \
  xcb-util-cursor xcb-util-keysyms xcb-util-wm
```

### Ubuntu, Debian, Linux Mint and Pop!_OS

```bash
sudo apt update
sudo apt install libportaudio2 libgl1 libxkbcommon-x11-0 \
  libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1 libxcb-xinerama0
```

### Fedora

```bash
sudo dnf install portaudio libglvnd-glx libxkbcommon-x11 \
  xcb-util-cursor xcb-util-keysyms xcb-util-wm
```

### openSUSE

```bash
sudo zypper refresh
sudo zypper install libportaudio2 libGL1 libxkbcommon-x11-0 \
  libxcb-cursor0 libxcb-icccm4 libxcb-keysyms1
```

### Install and run on Linux

If `uv --version` fails, install uv for your account with the
[official installer](https://docs.astral.sh/uv/getting-started/installation/#standalone-installer).
Reopen the terminal in the project folder afterward.

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

**Keyboard only**

```bash
uv sync --locked --no-dev
.venv/bin/python -m laddu --offline --llm off
```

**Desktop with voice**

```bash
uv sync --locked --no-dev --extra gui --extra voice
.venv/bin/python -m laddu.voice.models --wake
.venv/bin/python -m laddu --gui --desktop --offline --llm off
```

For volume, brightness, media or folder commands, check the optional
[Linux desktop utilities](#desktop-controls). If the window fails to open,
check the display session and the Qt packages above. If the microphone
fails, check your default input device and PortAudio.

## Check your installation

1. Type `hello` and then `system info`. Laddu should greet you and report
   your OS and memory. Type `exit` to end a terminal session.
2. In the desktop window, click the microphone and say “What time is it?”
   To try hands-free input, enable **Hey Laddu**, wait for the listening
   indicator, say “Hey Laddu” and pause for the command prompt.
3. For later launches, open the same project folder and repeat only the last
   command in your chosen block. Keep the same extras if you run `uv sync`
   again, since a plain sync can remove optional packages.

Add `--wake` to the desktop launch command to start listening immediately.
Omit `--desktop` to disable control of other applications and devices.
For general questions, see [local Qwen](#local-qwen-on-an-8-gb-machine).
For online browsing, see [browser controls](#browser-controls).

## Offline mode on an 8 GB machine

Use Laddu's `--offline` flag after installing the packages and models you need.
For Windows PowerShell, replace `.venv/bin/python` in these examples with
`.\.venv\Scripts\python.exe`.
For the lightest session, use the keyboard with AI off. For offline AI,
install [local Qwen](#local-qwen-on-an-8-gb-machine) once. For the window
and voice, also complete the [wake setup](#hands-free-wake-mode) and run
`uv sync --extra gui --extra voice` before disconnecting.

```bash
.venv/bin/python -m laddu --offline --llm off
.venv/bin/python -m laddu --offline
.venv/bin/python -m laddu --offline --gui --desktop --wake
```

- `--offline` selects local Ollama for general questions even when the
  environment or `.env` specifies OpenAI. Add `--llm off` to skip inference.
  Without `--offline`, the previous provider settings still apply.
- This mode rejects `--llm openai` and `--browser`. It also disables
  `open browser` through the desktop launcher. It controls Laddu's requests.
  Other desktop apps and independently managed servers have their own
  network settings.
- No automatic downloads or cloud fallback occur. If speech setup is missing,
  type commands. If the local model is missing or memory is low, built-in
  commands, SQLite memory and local desktop controls remain available.
- Omit `--wake` for lower idle RAM. In the GUI, the microphone still works
  on demand when the voice packages and models are installed.

## Commands

Type `help` to see the main commands. Commands ignore case, extra spaces and trailing
question marks, periods and exclamation points.

| Try | Result |
| --- | --- |
| `hello`, `what is your name` | Personalized greeting or introduction |
| `what time is it`, `what is today's date` | Current local time or date |
| `cpu usage` | System-wide usage over a 100 ms sample |
| `ram usage`, `disk usage` | Used and total space in decimal GB |
| `system info` | OS name and memory visible to the OS |
| `battery info` | Charge and power source when available |
| `memory help` | Save, recall or forget a detail |
| `help`, `desktop help`, `browser help` | Main command list, desktop examples or browser controls |
| `exit`, `quit` | Personalized goodbye |

Ctrl+C and end of input (Ctrl+D on Linux and macOS) also close the session. With language
models off, unknown commands return a help hint. Laddu has no shell command handler.

## Desktop window

For keyboard input alone, run `uv run --extra gui python -m laddu --gui`.
The GUI uses PySide6 Essentials. The CLI remains the default and never loads Qt.

For **voice and desktop controls on Linux**, run the following from the project root.
The model setup command is only needed if you have not already installed the
speech and wake models. It requires internet access for missing downloads.

```bash
uv sync --extra gui --extra voice
uv run --extra gui --extra voice python -m laddu.voice.models --wake
.venv/bin/python -m laddu --gui --desktop --llm off
```

- Use the moon or sun button at the top right to switch between **light**
  and **dark** themes. Laddu starts in light mode and remembers your choice
  locally, even with `--no-memory`. Clearing chat or memories leaves it unchanged.
- Type a command and press **Enter**, click a shortcut, or open **Commands**.
- Click the **microphone** to record one four-second command. Select **Read
  aloud** to hear replies. The `--voice` flag starts with spoken replies enabled.
- Turn on **Hey Laddu** to listen between commands. Wait for the listening
  indicator before saying the wake word. Pause for the command prompt, then
  speak. The `--wake` flag starts with both listening and playback enabled.
- Press **Esc** or the stop button to stop audio and disarm wake listening.
  Closing the window stops audio. An active desktop or model request finishes
  before the window closes.
- **Memory** opens the local memory menu. **Clear chat** removes the visible
  conversation, follow-up context and pending confirmations. Saved details
  remain available. The window keeps up to 20 recent exchanges in RAM.

The header shows the active provider. Use `--llm off` to disable model requests.
The same `--llm ollama`, `--llm openai`, `--browser` and `--desktop` options work in
both interfaces. Desktop and browser controls each require explicit opt-in.
For lower memory use, start directly from `.venv` as above and enable wake
listening only when you need it.

## Memory and personalization

Laddu stores only details you explicitly ask it to save. Use the **Memory**
menu, type a command or speak one after the wake word. The CLI and window
share the same local database. These commands work offline with `--llm off`.

| Say or type | Result |
| --- | --- |
| `Call me Sam` | Use Sam in greetings and farewells across sessions |
| `Remember my favorite color is blue` | Save a named detail |
| `Remember that I prefer tea` | Save a detail labeled `preference` |
| `What is my favorite color?` or `Recall favorite color` | Read one value, including aloud if speech is on |
| `Show memories` | Display all saved details. Speech only announces that the list is on screen |
| `Set reply style to brief` | Choose `brief`, `steps` or `standard` for model replies |
| `Forget my name` | Remove the preferred name and use the configured `USER_NAME` again |
| `Forget favorite color` | Remove a named detail |
| `Clear memories` | Remove all saved details, including name and reply style |

To change a saved value, repeat the save command with the new value.
Replacing and deleting require `confirm update`, `confirm forget` or
`confirm clear` as the next command within 30 seconds. In the GUI you can
click the matching button. In wake mode say “Hey Laddu” again first.
`Cancel` or another command discards the pending request.

**Privacy.** Start any interface with `--no-memory` to skip the database
and disable follow-up context for that session. For example, run
`.venv/bin/python -m laddu --gui --no-memory --llm off`. This leaves existing
memories intact. Memory is shared by sessions under the same OS user.
Anyone near an active microphone can request a detail. Stop listening in
shared spaces. Text already displayed can remain in the terminal or chat.

SQLite uses `$XDG_DATA_HOME/laddu/memory.sqlite3` or
`~/.local/share/laddu/memory.sqlite3` on Linux with owner-only permissions.
macOS uses `~/Library/Application Support/Laddu/memory.sqlite3` with the
same owner-only permissions.
On Windows the file is `%LOCALAPPDATA%\Laddu\memory.sqlite3` and inherits
the profile's access permissions. It is created on the first save.
**The database is unencrypted.**
Keep credentials, payment details and sensitive information out of Laddu.
Some common credential patterns are rejected, but this check is incomplete.
The limit is 32 details, with up to 40 characters per label, 160 per value
and 80 for a name. Audio, chat transcripts and model output are never written
to this database.

**Model context.** Both providers receive the selected reply-style instruction
when applicable. Laddu never automatically attaches saved facts or names.
With Ollama, ask `Using my favorite color, suggest an outfit` to include that
one detail in one local request. This feature is unavailable with OpenAI.
For either model, `Follow up, why?` explicitly includes the last model question
and answer from this session. Only one exchange is held for follow-ups.
Managing saved details also resets this context. Use `clear context`,
**Clear chat** or exit to discard it directly.

## Desktop controls

Add `--desktop` for one session. Controls are off by default. The following
commands keep questions offline too. For voice, complete the corresponding
model setup below first. See [Windows setup](#windows-setup) for PowerShell
commands and [macOS setup](#macos-setup) for Mac permissions.

```bash
uv run --offline python -m laddu --desktop --llm off
uv run --offline --extra voice python -m laddu --desktop --voice --llm off
uv run --offline --extra voice python -m laddu --desktop --wake --llm off
```

Try `desktop help` or say “Hey Laddu”, pause, then ask “What is the brightness?”

| Say or type | Result |
| --- | --- |
| `open calculator`, `open terminal`, `open browser` | Start a supported application with no user arguments |
| `open files`, `open file manager`, `open downloads`, `open documents`, `open pictures` | Open your home folder or an existing named folder there |
| `volume`, `brightness` | Read the current level |
| `volume up`, `decrease volume`, `brightness down`, `increase brightness` | Adjust by five percentage points within bounds |
| `set volume to 30%`, `set brightness to 50 percent` | Set volume from 0–100 or brightness from 5–100 using whole numbers |
| `mute`, `unmute` | Change speaker mute status, which also affects spoken replies |
| `play music`, `pause music`, `next track`, `previous track` | Control an existing media player |
| `lock screen` | Ask for confirmation before requesting a screen lock and ending Laddu |

To lock, give `confirm lock` as your **next command within 30 seconds**.
In wake mode say “Hey Laddu” again first. Say `cancel` to dismiss the request.
Any other command also clears it. Check that your desktop actually locks.

**Windows.** Calculator opens with `open calculator`. The terminal command opens
Command Prompt with AutoRun disabled. File Explorer uses Windows' configured
folders. The ordinary browser launcher checks Program Files for Edge, Chrome
or Firefox. Volume controls affect the default playback device. Brightness
requires a single active WMI backlight. Some external monitors lack one.
Media commands depend on the player. Unverified or locked sessions block
changes. Browser launching is disabled in offline mode.

**macOS.** Calculator, Terminal, Safari and Finder use fixed locations.
Music must already be open for playback commands. Volume uses the current
output device. Brightness needs one active built-in display and a compatible
macOS version. The lock shortcut requires permission and may fail, so check
that the screen actually locks. Desktop changes and browser commands check
the console session first. The lock indicator is undocumented and may
change across macOS releases. Stop listening before leaving the Mac.

**Linux.** Laddu uses installed utilities on demand. Volume needs WirePlumber
(`wpctl`), and display brightness needs `brightnessctl` and a writable backlight.
Folders use `xdg-open`. Omarchy uses its own shell for lock state, screen locking
and media. Other desktops need a working `loginctl` session and `playerctl` for media.
Launchers depend on installed apps. Missing tools produce a local error.

Desktop commands work with either LLM. Recognized requests stay local. A
misheard or unmatched phrase can still reach the selected provider. Laddu
accepts no arbitrary paths, URLs, program arguments, shutdown or deletion
commands. The wake word cannot identify the speaker. Use voice controls only
in a trusted room and stop listening when you leave.

## Browser controls

Use `--browser` for a temporary Chromium session on Linux, Windows or macOS.
It works independently of
`--desktop` and uses the same unlocked desktop check. With both flags,
`open browser` opens a new Laddu tab. With only `--desktop`, it still launches
your ordinary browser.

For the CLI alone, use `uv run --extra browser python -m laddu --browser --llm off`.
For the window with voice and desktop controls, complete the wake model setup
below, then run

```bash
uv sync --all-extras
.venv/bin/python -m laddu --gui --browser --desktop --wake --llm off
```

On Linux, Laddu uses installed Chromium when available. If it is missing, run
`.venv/bin/python -m playwright install --no-shell chromium` once with internet
access. [Windows](#windows-setup) and [macOS](#macos-setup) always use
Playwright's Chromium.
A working display and Chromium sandbox are required.

Click the **globe** in the window, type a command or say “Hey Laddu”, pause
and give a command. The menu drafts searches for you to finish and submit.
Spoken searches run as soon as the command is recognized.

| Say or type | Result |
| --- | --- |
| `open Google`, `open YouTube`, `open Wikipedia`, `open GitHub` | Open an approved site in the selected tab |
| `search Google for blue flowers`, `search YouTube for bird calls` | Send a search of up to 160 characters to that site |
| `go back`, `go forward`, `refresh page` | Navigate the selected tab |
| `new tab`, `next tab`, `previous tab` | Create a blank tab or switch between up to three Laddu tabs |
| `close tab`, `close browser` | Request closing the selected tab or the whole Laddu browser |

Use Laddu's tab commands to select a tab. Clicking another tab in Chromium
doesn't change Laddu's selection. Give `confirm close` as the next command
within 30 seconds, or click **Confirm close**. In wake mode, say “Hey Laddu”
again first. Any other command cancels. Exiting Laddu closes all managed tabs.
Closing the last tab releases Chromium. **Clear chat** leaves open tabs intact.

**Privacy.** Browser use is online even with `--llm off`. Sites can receive
your IP address and search terms. Avoid sensitive queries. Laddu rejects some
common credential patterns, but speech recognition and filtering can make
mistakes. The temporary session has no access to your regular browser tabs
or saved logins through Playwright. Laddu accepts no arbitrary URL, script,
login, form submission or purchase commands. Page content stays out of model
prompts. Some redirects, external links, media and sign-in flows may fail
under the [navigation restrictions](docs/architecture.md#browser-automation).

## Ask general questions

Language models are off by default. Set `LLM_PROVIDER` in `.env` or use
`--llm off`, `--llm ollama` or `--llm openai` for one session. The flag wins.
Try “Why does ice float on water?” Questions are independent by default.
Laddu handles local commands first. It can send unmatched printable input
of up to 256 characters to the selected provider, including typos and misheard speech.
Model answers can be wrong. They are displayed or spoken and never executed.

### Local Qwen on an 8 GB machine

Install [Ollama](https://ollama.com/download) if needed. Check `ollama show
qwen2.5:1.5b` with the Ollama server running. If missing, run
`ollama pull qwen2.5:1.5b` once (about 986 MB). If the CLI cannot find a
server during setup, run `ollama serve` in another terminal. The
[1.5b tag](https://ollama.com/library/qwen2.5:1.5b) and the
[explicit Instruct Q4_K_M tag](https://ollama.com/library/qwen2.5:1.5b-instruct-q4_K_M)
published the same model ID `65ec06548149` at verification time.

```bash
uv run --offline python -m laddu --llm ollama
uv run --offline --extra voice python -m laddu --voice --llm ollama
uv run --offline --extra voice python -m laddu --wake --llm ollama
```

For voice and wake commands, complete the corresponding model setup below.
Laddu uses Ollama on `127.0.0.1:11434`. If no server is listening, it starts
a temporary local server for the question and stops it before playback. An
existing server stays running. Before launching its own server, Laddu checks
for at least 1.5 GiB available RAM. Qwen uses one to four CPU threads, a
1,024-token context and up to 96 output tokens. Laddu requests immediate
unloading after each answer. Allow extra time for loading, especially if the
OS is swapping.

### OpenAI API

Set `OPENAI_API_KEY` in your environment or private `.env` file. Keep
`.env.example` free of credentials. The default is
[`gpt-6-luna`](https://developers.openai.com/api/docs/models/gpt-6-luna).
Choose a text model available to your API project with `OPENAI_MODEL`.

```bash
uv run python -m laddu --llm openai
uv run --extra voice python -m laddu --wake --llm openai
```

**Cloud privacy and cost.** OpenAI mode requires internet and may incur API
charges. Laddu sends the current unmatched question or transcript, instructions
and any explicitly requested follow-up context to the
[Responses API](https://developers.openai.com/api/docs/guides/text).
Audio and wake detection stay local. Laddu requests `store=false`.
Laddu rejects recognizable credentials and payment numbers before routing
and hides those inputs in the GUI. Filtering can miss secrets or reject
ordinary numbers. Do not enter secrets. Typed terminal input can remain
visible in your terminal history.
[OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
describe applicable retention. No provider switches automatically on failure.
`uv --offline` controls package access only. Pass `--offline` after
`python -m laddu` to enforce Laddu's offline mode too.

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

Only wake mode keeps the microphone open while waiting. It runs in the foreground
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
LLM_PROVIDER=off
OPENAI_MODEL=gpt-6-luna
OPENAI_API_KEY=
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
uv run --all-extras pytest
LADDU_TEST_CHROMIUM=1 uv run --extra browser pytest tests/test_browser_chromium.py
uv run ruff check .
uv run ruff format --check .
```

Use `uv run ruff format .` to apply formatting. The lockfile pins dependencies.
Runtime dependencies are psutil for system readings and Pydantic with
python-dotenv for configuration. Windows also installs pycaw and comtypes
for on-demand audio and brightness controls. Memory uses Python's built-in SQLite
support. Tests use a temporary data directory. The voice extra uses pywhispercpp,
Sherpa-ONNX and its matching core library, NumPy and sounddevice. The voice
tests include a real in-memory speech round trip when both models are present.
Provider tests simulate network responses without an API key or running model.
Desktop tests simulate system tools, including application launches and locking.
GUI tests use Qt's offscreen platform and skip when the GUI extra is absent.
Browser tests simulate the worker by default. The opt-in test above requires
Playwright and Chromium. It uses offline fixture pages in a headless browser.
No test uses physical audio devices. pytest and Ruff are development tools.

### Prepare a local release

Use Python 3.12 and uv 0.13 from a clean checkout on the target OS.
PyInstaller is isolated in the optional `package` group.

```bash
uv sync --locked --all-extras --group package
uv run --no-sync python tools/release.py
```

This produces a wheel, a source distribution, a native archive and
`SHA256SUMS` under `dist/`. A temporary environment tests the wheel.
The build also unpacks and tests the native archive. Follow the
[release checklist](docs/release.md#build-and-verify-from-source) for
the full suite and the separate Linux, Windows and macOS builds.

### Repeat the benchmarks

Run each measurement separately from the project root with the needed extras
installed. The benchmark uses a temporary memory database, an offscreen
window and synthetic speech. The Qwen test uses the local model and a fixed
question. It never selects a cloud provider.

```bash
.venv/bin/python tools/benchmark.py cli
.venv/bin/python tools/benchmark.py gui --runs 3
.venv/bin/python tools/benchmark.py voice --runs 3
.venv/bin/python tools/benchmark.py qwen --runs 3
```

See [architecture and measurements](docs/architecture.md), the
[roadmap](docs/roadmap.md) and the [project specification](PROJECT.md).

# Laddu 0.1.0 • local release candidate

This build is for private testing. It has not been published, signed for
distribution or notarized. Use an archive from a trusted build. Preserve
the entire extracted directory, including `_internal`. Keep it in a private,
writable location. Do not run it as an administrator.

## Start here

From the extracted `laddu` folder, run the commands for your OS in a terminal.
The offline check loads the GUI offscreen, tests the local speech libraries
and starts the bundled Playwright driver. It needs no microphone recording,
cloud key or Chromium download.

**Linux and macOS**

```bash
./laddu --version
./laddu --check
./laddu --offline --llm off
./laddu --gui --offline --llm off
```

**Windows PowerShell**

```powershell
.\laddu.exe --version
.\laddu.exe --check
.\laddu.exe --offline --llm off
.\laddu.exe --gui --offline --llm off
```

Try `help`, `system info`, `time` and `exit`. The keyboard-only CLI is the
lightest mode for an 8 GB system. Add `--no-memory` for a session that skips
personal data. Use `--desktop` only when you want local controls.
The normal launch reads an optional `.env` beside the executable. Environment
variables take priority. Keep credentials out of shared folders and archives.

## Optional setup

The following examples use `./laddu`. In PowerShell use `.\laddu.exe`.
Run setup commands individually while online. Speech and wake models,
Chromium, Ollama and Qwen are separate from the application archive.

- Run `./laddu --install-voice` once to download and verify the speech
  and wake models into `.models` beside the executable. Repeat `./laddu --check`
  for a synthetic speech round trip and wake model load. Start with
  `./laddu --gui --offline --llm off` and use the microphone on demand.
  Add `--wake` for “Hey Laddu”. Stop listening when you leave.
- For offline AI, install Ollama separately, run `ollama pull qwen2.5:1.5b`
  once and use `./laddu --offline`. This selects local Qwen with a small
  context. Close other heavy applications first. Keep `--llm off` for
  minimum RAM use. Cloud answers require explicit OpenAI configuration.
- For browser controls, run `./laddu --install-browser` to install matching
  Chromium into `.browsers` beside the executable. Linux can use system
  Chromium if available. Start `./laddu --gui --browser --llm off`.
  Browser commands require an unlocked desktop and are blocked offline.
- The SQLite memory database is unencrypted and separate from the program.
  Review it with `show memories`. Use `memory help` to remove entries.
  Upgrade by extracting into a fresh folder. Reinstall optional assets and
  transfer only settings you trust. Removing the program leaves saved memory
  and any independently installed Ollama models in place.

## Platform checks

- **Linux** requires a compatible CPU, glibc and desktop libraries.
  Use an archive built on a compatible distribution. Preserve symlinks
  when extracting with `tar -xzf`. Check PortAudio, Qt display support
  and desktop utilities when using voice and desktop commands.
- **Windows 10/11 x64** uses the ZIP build. Extract before running.
  Check desktop microphone access. Device controls depend on available
  Core Audio and WMI interfaces.
- **macOS 14+** uses a terminal executable built for the Mac's CPU.
  Check microphone access for Terminal. Music controls require Automation.
  The lock shortcut can require Automation and Accessibility. Only grant
  permissions you need. If execution is blocked, use a trusted local build
  or source installation. Leave platform protections enabled.

## Build and verify from source

Use a clean checkout on each target system with Python 3.12 and uv 0.13.
Start online to populate the package cache. On Intel Macs, install Apple's
Command Line Tools if needed and limit compilation with
`export CMAKE_BUILD_PARALLEL_LEVEL=2`. The locked Whisper package requires
a source build there. On Linux, install PortAudio and the Qt system libraries.
Run from the project root.

```text
uv sync --locked --all-extras --group package
uv pip check
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
uv run --no-sync pytest -q -rs
uv run --no-sync python tools/release.py
```

For complete integration coverage, install local test assets before pytest
with `uv run --no-sync python -m laddu.voice.models --wake` and
`uv run --no-sync python -m playwright install --no-shell chromium`.
Set `LADDU_TEST_CHROMIUM=1` for the test process. The real Chromium test
uses offline fixtures. Check the skip list for any missing dependencies.
The native Windows and Mac checks run on their respective systems.

The build runs locally with the cached dependencies. It builds a Python
source archive and wheel, installs the wheel into a separate core environment,
and runs CLI checks. PyInstaller builds a console program with an optional
GUI in a single directory. It tests the extracted archive before placing
the files under `dist/laddu-0.1.0-<system>-<architecture>/`. Use
`--output PATH` for a fresh location. The script refuses an existing target.
No upload or signing step runs. Windows uses ZIP. Linux and macOS use tar.gz.

Verify from the output folder with `sha256sum -c SHA256SUMS` on Linux or
`shasum -a 256 -c SHA256SUMS` on macOS. On Windows compare
`Get-FileHash -Algorithm SHA256 .\*.zip` against `SHA256SUMS`.
These checks detect damage. Trust in the build and its origin is separate.

## Before any public release

1. Repeat tests on each native target, including clean machines without a
   Python installation. Check CLI, GUI, sound devices, permissions, wake,
   opted-in desktop actions, browser sandbox and local Qwen. Test screen
   locking only when ready to sign in again. Verify denial paths too.
2. Measure idle memory, CPU and startup on 8 GB machines. For an extracted
   executable use `uv run --no-sync python tools/benchmark.py cli --executable PATH`
   and repeat with `gui --runs 3`. Measure active voice and AI separately.
3. Review the inventory and available notices in `notices/`, project licensing,
   native libraries, codecs and optional model redistribution terms.
   The collected notices are a starting point for that review.
4. Resolve any failures, decide distribution and signing requirements,
   sign and notarize as applicable, then retest and regenerate checksums
   for the exact final archives. Obtain explicit approval before publication.

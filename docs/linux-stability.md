# Laddu Linux integration and stability

Tested 30 December 2026 on Omarchy Linux x86-64, Hyprland/Wayland,
glibc 2.44, Python 3.12.15 and an AMD Ryzen 5 4600HS with 7,335 MiB
usable RAM. Inference ran on the CPU. This is a single-machine check.
The starting revision was `60adf76`. Both fixes below are in the working tree.
No dependency, version, model or feature was added. Nothing was published.

## Confirmed bugs

- **Device questions reached saved memory.** The packaged app answered
  “What is my volume?” with a missing detail, a saved value or the
  memory-disabled message. The router now gives exact volume and brightness
  questions to desktop controls. Explicit `recall volume` still reads a
  saved value. Regression tests cover both memory modes and cancellation
  of a pending deletion.
- **A closed calculator left a zombie process.** After Calculator exited,
  the CLI retained its process entry and Python reported a resource warning.
  For a Linux app still running after the startup check, one daemon thread
  now blocks on that child alone. It exits when the app closes and does
  not keep Laddu running. Source and packaged retests found no remaining
  child after closing the test calculator. The packaged CLI returned from
  two threads to one while it stayed open.

## Stability

The **final package** ran for 24 minutes after the Calculator check.
It completed 1,800 commands in one process with zero unexpected replies
and exited normally. The workload repeated 30 commands every 24 seconds,
including system and desktop queries, offline browser rejection, lock
cancellation, invalid levels and SQLite save, recall, update and deletion.
After each command there were four file descriptors, one thread and no
children. Peak sampled RSS was 39.03 MB. The parent averaged 0.145% CPU.
Response times were 0.86 ms median, 23.78 ms at the 95th percentile and
102.01 ms maximum. The lowest sampled system availability was 1,783 MB.

A **separate 30-minute CLI run** used the build with the routing fix,
before the calculator cleanup change. It completed 1,800 commands with
zero unexpected replies and exited normally. Parent CPU averaged 0.078%,
peak sampled RSS was 38.67 MB and maximum latency was 117.88 ms.
This run did not launch external apps.

The **offscreen GUI** completed 1,200 commands over 20 minutes and closed
without children. It averaged 1.08% CPU while processing one command per
second. At 20-turn checkpoints it had five file descriptors, one thread,
no leftover tasks or menus and a 12 KiB test database. Peak sampled RSS
with instrumentation was 100.56 MB. The system used compressed swap, so
a decline in RSS alone is not evidence of memory being freed. Across
these workloads there was no sustained growth in process resources.

One 7.9 s GUI timing outlier prompted a repeat. A reproduction showed
the test harness could attach its completion listener after a fast task
had already finished. An answer visible within 73 ms then took 8.35 s
to register in the harness. Timing the displayed result independently
over another 1,200 turns in two minutes gave a median of 10.65 ms, a
95th percentile of 105.64 ms and a maximum of 109.18 ms. This explains
a possible measurement error without establishing the cause of that
original sample.

The timed runs overlapped. An earlier interruption across a host restart
and a GUI runner terminated by signal after 240 turns are excluded from
the completed runs. Neither left a Laddu exception in the test logs.

The separate GUI stress test sent 1,000 commands and opened and dismissed
both menus after each command. At 100 and 1,000 turns RSS was 97.37 and
97.53 MB. Each 100-turn check found zero retained menus or completed
command tasks, five file descriptors and one thread. The transcript
stayed within 80 blocks. The test processed deferred Qt deletes and
collected Python garbage at each checkpoint.

## Performance on this host

| Metric | Python source | Final Linux package |
| --- | ---: | ---: |
| CLI startup to first prompt, median | 256 ms | 265 ms |
| CLI idle RSS, median | 33.0 MB | 37.8 MB |
| GUI idle RSS, offscreen median | 89.0 MB | 91.7 MB |
| GUI idle RSS, visible Wayland window | 96.1 MB | 98.8 MB |
| CLI and GUI idle CPU | 0.0% | 0.0% |
| Slowest of 15 built-in commands | 101 ms | 101 ms |
| SQLite recall, median | 0.39 ms | 0.48 ms |

The startup, idle and simple-command measurements met the project targets
in these samples. The visible package was close to the 100 MB limit.
A separate instrumented Wayland test reached 104 MB idle with the monitor
inside the Python process. Window size, display buffers and system load
affect RSS. The visible values in the table use an external monitor,
one sample per build. The standard benchmarks used three runs per mode
and a three-second idle CPU sample. RAM uses decimal MB. CPU percentages
are relative to one logical CPU and can exceed 100% during parallel work.

## Integration coverage

- **Local commands and memory** — Tested CLI, native window and offscreen
  Qt interactions, system readings, offline blocking, saved names and
  preferences, confirmations, cancellation, clearing chat and persistence
  after reopening. The test database had mode 0600. Profiles were disposable.
- **Desktop** — Read the live session lock state, volume and backlight,
  launched Calculator, and cancelled screen lock. A private PipeWire server
  with a verified virtual speaker passed eight checks for set, adjust, mute,
  unmute and limits. Other launches, physical brightness changes, media
  controls, lock execution and locked-session rejection used simulated tools.
- **Speech** — The host accepted 16 kHz mono input and output settings.
  File-backed ALSA devices sent synthetic speech through PortAudio,
  Sherpa-ONNX, Silero VAD, Whisper and playback. Three GUI wake cycles and
  three packaged CLI wake cycles read live volume correctly. The final
  packaged push-to-talk test with memory off peaked at 192 MB summed tree
  RSS and left no worker. In-memory synthesis took 2.82 s and transcription
  including worker startup took 1.20 s at the median.
- **Wake listening** — Feeding real-time frames to the detector for two
  one-minute quiet periods used 0.3% CPU. Two minutes of low-level synthetic
  noise used 3.2–3.5%. There were no early triggers. The subsequent wake
  phrase and time question succeeded. One synthetic “Exit” was repeatedly
  misheard, even when the full recording bypassed wake detection. It did
  not execute a command. This sample does not measure accuracy in a room.
- **Local AI** — Qwen used a synthetic saved preference and a follow-up
  correctly. Clearing context prevented subsequent follow-up recall.
  Three packaged Ollama turns took a median 6.81 s and a maximum 10.67 s,
  with median peak child RSS of 1,135 MB. The separate two-turn source
  check left no running model worker.
- **Browser** — Tested real Chromium from the CLI and GUI with disposable
  blank tabs. Selection, the three-tab limit, cancellation, confirmed
  closure, reopening and exit cleanup passed. The final package with three
  tabs used about 564 MB proportional set size across 15 processes and
  1.0% CPU over four seconds. Summed RSS was 1,529 MB because shared pages
  are counted multiple times. No observed browser children remained after
  closing. Navigation, search and history used offline fixture pages.
- **Limits** — No personal microphone recordings, audible speaker tests,
  real screen lock, public searches, paid OpenAI calls or fresh model
  downloads. The OpenAI provider used simulated responses. Results do not
  establish reliability for other devices, distributions or OS versions.

## Verification and local artifacts

- Full Linux suite with resource warnings enabled, installed speech models
  and real Chromium on offline fixtures — **371 passed, 2 skipped** for
  native macOS and Windows APIs.
- Separate core-only environment — **339 passed, 12 skipped** for optional
  integrations and platform requirements.
- Dependency lock, package compatibility, Ruff lint, formatting and Git
  whitespace checks passed. The fresh wheel and extracted package passed
  the builder's checks. With the existing models linked separately,
  `--check` passed GUI imports, the speech round trip, wake model loading
  and the Playwright driver. All three files matched `SHA256SUMS`.

The local release directory is `dist/linux-tested-x86_64/`. The Linux
archive SHA-256 is
`5d1b57e966e13bbf24bcb7343c51700d6f1b653fb22933315ee0a9296a344382`.
On 8 GB systems, keep browser tabs and wake listening off between uses
when memory is tight. For the lowest baseline use `--offline --llm off`.

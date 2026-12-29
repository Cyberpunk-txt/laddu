# Laddu 0.1.0 pre-release audit

**Decision — hold public release.** The audited Linux x86-64 build passed
the available automated checks and is ready for private testing on this
machine. Windows and macOS need native build and runtime verification.
No publication, signing, tagging or version change took place.

## Candidate and scope

The baseline was commit `d9dacba` and its original local Linux archive.
The fixes are in the working tree. Use the **new** candidate under
`dist/audited-linux-x86_64/`. The older directory and its verification
record describe the pre-audit build. Both builds report version 0.1.0.
The audited Linux archive has SHA-256
`87bcb5d1194a3973104e6da517fc9225bd47265396a99ebaa70acea30f05b0e2`.

The review covered CLI and GUI routing, configuration, memory, model and
voice workers, browser and desktop controls, permissions, the three OS
adapters, packaging, tests and benchmark tools. Measurements used Linux
x86-64, glibc 2.44, Python 3.12.15, uv 0.13.0 and PyInstaller 6.22.3 on
a machine reporting 7.7 GB of usable RAM. No new runtime dependency was added.

## Findings and fixes

| Area | Finding and resolution | Verification |
| --- | --- | --- |
| GUI lifetime | Dismissing popups left menus, actions and callbacks attached to the window. Both menus now schedule deletion when hidden. | Repeated popup regression test and 300-cycle stress run below. |
| Startup | Frozen console and worker processes initialized QtCore, and the packaging toolchain loaded setuptools on startup. The package defers Qt to the GUI and offline check, and excludes setuptools at runtime. | Extracted CLI, Qt, Playwright driver, wake models and actual speech worker passed. |
| Private input | Unmatched input could carry recognizable credentials into model requests. A shared check now rejects common credential assignments, bearer strings, key patterns and long payment-like numbers. It also suppresses the GUI transcript entry and speech echo for those inputs. | Synthetic credentials, general security questions and GUI transcript tests. |
| Worker isolation | Voice and browser child interpreters inherited import search settings. They now use [Python isolated mode](https://docs.python.org/3.12/using/cmdline.html#cmdoption-I) with matching fixed dispatch in the frozen executable. | Source and frozen worker argument tests, real transcription and browser fixtures. |
| Voice lifecycle | Split status messages could leave wake timeouts incorrect. The GUI buffers short partial lines and rejects overlapping starts while the previous process stops. Worker input reads have explicit byte limits. | Split-line, cancellation, input bound and synthetic audio tests. |
| SQLite and context | Oversized or malformed records could reach Python before validation. Connections now enforce [SQLite size limits](https://docs.python.org/3.12/library/sqlite3.html#sqlite3.Connection.setlimit) and reject duplicate keys and invalid profile fields. Session close drops pending actions and follow-up context. | Damaged database, oversized field, duplicate, permission, concurrent change and cleanup tests. |
| Browser lifecycle | Ended workers could keep pipe handles until another launch. Status checks now release dead workers. Malformed replies close the session and cancelled reader tasks are awaited. Managed pages also close [WebSocket routes](https://playwright.dev/python/docs/api/class-browsercontext#browser-context-route-web-socket) without connecting upstream. | Mocked worker exits, malformed replies, socket policy and real sandboxed Chromium with offline fixtures. |
| Desktop consent | Linux and Windows now verify the unlocked session again when executing a confirmed screen lock. CLI options require their full names, preventing abbreviated opt-ins. | Simulated session changes, single-use confirmation, expiry and platform tests. |
| Distribution | The builder rejects additional private file types and populated credential fields in the example configuration. It checks that source archives carry the deferred Qt hook. | Archive tests, clean wheel installation, extracted native smoke tests and independent wheel rebuild. |

## Verification results

| Check | Result |
| --- | --- |
| All extras, real local speech models, offline Chromium, resource warnings enabled | **369 passed, 2 skipped**. Only native Windows and macOS tests were skipped. |
| Fresh core-only environment | **337 passed, 12 skipped**. Optional integrations and host-specific tests were unavailable in this environment. |
| Lock and dependency compatibility, Ruff lint and formatting, Git whitespace | Passed |
| `uv audit --locked` against OSV | No known advisories or adverse project statuses reported. uv reported 41 packages for each target query covering Linux x64, Windows x64, Apple Silicon and Intel Mac. |
| Release files | Native Linux tarball, source tarball and Python wheel matched `SHA256SUMS`. The wheel rebuilt from the extracted source had identical contents in every entry. |
| Installed artifacts | The wheel passed in a clean core environment. The extracted Linux executable passed local CLI, SQLite persistence, offline blocking, GUI and driver checks. Adding existing local models separately verified the synthetic speech round trip and wake model load. |

The advisory result is a snapshot for the locked Python dependencies.
It does not cover every transitive native library, the system browser,
model files, Ollama or the host OS. PyInstaller reported the expected
custom Qt hook override and missing Windows-only shell32 and ole32 libraries
on Linux. These warnings did not prevent the Linux smoke checks from passing.

## Performance and memory

Three runs per mode on the same host. RAM is decimal process RSS. CPU
was sampled for three seconds in the first idle run of each interface.
Startup is time to the first CLI prompt. The simple-command figure is
the maximum across 15 built-in requests. Other times are medians.

| Linux standalone | Original | Audited | Target |
| --- | ---: | ---: | ---: |
| CLI idle RSS | 56.1 MB | **37.8 MB** | <100 MB |
| Offscreen GUI idle RSS | 97.4 MB | **91.7 MB** | <100 MB |
| Idle CPU for both interfaces | 0.0% | 0.0% | <1% |
| CLI startup | 438 ms | **253 ms** | <2 s |
| Slowest simple command | 101 ms | 101 ms | <500 ms |
| SQLite recall | 0.382 ms | 0.362 ms | — |
| Local Qwen turn through CLI exit | 7.70 s | 7.01 s | — |
| Peak Qwen child RSS, median | 1,136.7 MB | 1,136.5 MB | — |

The packaged CLI used about 33% less idle RAM and reached the prompt
about 42% sooner. GUI idle memory fell by about 5.8 MB. All measured
idle and simple-command targets passed here. The GUI is offscreen and
the figures exclude active AI, browser and audio workers. A visible
desktop, display drivers and active workloads can change the result.

| Python installation | Original | Audited |
| --- | ---: | ---: |
| CLI idle RSS | 32.5 MB | 32.9 MB |
| Offscreen GUI idle RSS | 88.6 MB | 88.9 MB |
| CLI startup | 282 ms | 201 ms |
| Slowest simple command | 101 ms | 101 ms |
| SQLite recall | 0.368 ms | 0.370 ms |
| GUI control refresh | 0.021 ms | 0.021 ms |
| Synthetic speech generation | 3.035 s | 2.668 s |
| Transcription including process startup | 858 ms | 863 ms |

The audited Python installation sampled 0.0% idle CPU. Three additional
Qwen turns through the Python CLI took a median 6.68 seconds with median
peak child RSS of 1,135.7 MB. The 3-run samples are small. Timing varies
with model cache and system load. The source memory and transcription
differences are small and do not establish an improvement.

**Leak check.** Each of 300 offscreen source GUI cycles opened and hid
the memory and browser menus and sent a time command. The test processed
deferred deletions, collected Python garbage and counted child menus and
command tasks. Before the fix, 900 menus remained and RSS rose from 95.9
to 142.4 MB. After the fix, zero menus and zero completed command tasks
remained. RSS was 98.65 MB at cycle 100 and 98.70 MB at cycle 300.
File descriptors stayed at five and the sampled thread count stayed at
one. The transcript stopped growing at 80 blocks. This verifies the
reported leak in this scenario. Longer hardware sessions remain useful.

## Remaining release gates

1. **Native systems.** Build and test on Windows x64, Apple Silicon and
   Intel Macs. Repeat on a clean Linux machine in each supported distribution
   family. The build host uses glibc 2.44. Older targets may require a local
   rebuild. Confirm GUI startup and memory with a visible window.
2. **Physical integration.** Test microphone permission denial and recovery,
   actual wake accuracy, audio playback, device controls, real screen lock
   and session switching. The Mac lock indicator is undocumented and
   brightness support depends on private system interfaces.
3. **Privacy and connectivity.** SQLite remains unencrypted. Credential
   filtering is heuristic and can miss secrets or flag ordinary numbers.
   Typed terminal input can remain visible. Browser filtering is not
   network isolation. Redirects can contact other hosts before a final
   URL is checked. Live OpenAI requests, public browsing and fresh model
   downloads were not exercised. Cloud tests used simulated responses.
4. **Distribution.** Review licenses and redistribution permissions for
   dependencies and optional assets. Complete any required signing and
   notarization. Retest exact final files and regenerate their checksums
   before a separately authorized publication.

## Reproduce

Follow [source setup and release checks](release.md#build-and-verify-from-source).
The commands below assume a Linux shell with all locked extras, the package
group, local models and working Chromium installed. Use a fresh output
directory and run the benchmark modes sequentially.

```bash
uv lock --check
uv pip check
uv audit --locked
uv run --no-sync ruff check .
uv run --no-sync ruff format --check .
LADDU_TEST_CHROMIUM=1 OPENBLAS_NUM_THREADS=1 .venv/bin/python -W error::ResourceWarning -m pytest -q -rs
.venv/bin/python tools/release.py --output dist/recheck
for mode in cli gui voice qwen; do
    .venv/bin/python tools/benchmark.py "$mode" --runs 3
done
```

Use `--executable PATH` with the CLI, GUI and Qwen benchmarks after
extracting the archive. Use the executable's `--check` with local speech
models for the packaged voice check. The regression test
`tests/test_gui.py::test_dismissed_menus_release_actions` covers the
popup cleanup independently of the manual stress measurement.

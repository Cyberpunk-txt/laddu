# Development roadmap

The CLI and PySide6 window support keyboard input, voice, wake detection,
optional question providers, local SQLite memory and opt-in desktop and
browser controls on Linux, Windows and macOS.
Version 0.1.0 is a local candidate. Publication remains on hold.

| Milestone | Objective | Status |
| --- | --- | --- |
| 1 | Python core and CLI | Implemented |
| 2 | Speech recognition and text-to-speech | Implemented |
| 3 | Wake word detection | Implemented |
| 4 | LLM integration | Implemented |
| 5 | Linux desktop automation | Implemented |
| 6 | Desktop GUI | Implemented |
| 7 | Memory and personalization | Implemented |
| 8 | Browser automation | Implemented |
| 9 | Offline AI and performance optimization | Implemented |
| 10 | Windows support | Implemented, native verification pending |
| 11 | macOS support | Implemented, native verification pending |
| 12 | Testing, packaging and release | Local packaging implemented, native verification and publication pending |

Follow the [release checklist](release.md) before distributing any build.

Only explicit memory commands persist user details. Chat and follow-up
context remain temporary. Playwright uses a separate, temporary Chromium session.
Offline mode disables browser access and cloud answers for the session.

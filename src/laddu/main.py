"""Select a front end and share configuration and command handling."""

import argparse
import logging
import sys
from collections.abc import Sequence

from pydantic import ValidationError

from laddu import __version__
from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.utils.logger import configure_logging
from laddu.voice import session
from laddu.voice.wake import WakeError, WakeListener

logger = logging.getLogger(__name__)


def _read_command(
    voice: bool, listener: WakeListener | None, assistant: Assistant
) -> str:
    """Use the selected input mode, returning only command text."""
    if listener is not None:
        command = session.listen(listener.capture())
    else:
        command = input("You: ")
        if command or not voice:
            return command
        print(
            f"Recording for {session.RECORD_SECONDS} seconds. "
            "Pause briefly, then speak.",
            flush=True,
        )
        command = session.listen()
    if not assistant.contains_credential(command):
        print(f"Heard: {command}")
    return command


def run_cli(assistant: Assistant, *, voice: bool = False, wake: bool = False) -> None:
    """Block on input between commands and sign off once on interruption."""
    name = assistant.settings.assistant_name
    print(f"{name}: {assistant.welcome()}", flush=True)
    if assistant.settings.offline:
        print("Offline mode. Cloud and browser controls are disabled.", flush=True)
    if assistant.browser.enabled:
        print(
            "Browser controls enabled. Searches go to the named site. "
            "Try 'browser help'.",
            flush=True,
        )
    if assistant.desktop.enabled:
        print("Desktop controls enabled. Try 'desktop help'.", flush=True)
    if assistant.settings.llm_provider == "openai":
        print(
            "OpenAI enabled. Unmatched questions, including voice transcripts, "
            "will be sent to OpenAI.",
            flush=True,
        )
    elif assistant.settings.llm_provider == "ollama":
        print("Ollama enabled. Questions are answered locally by Qwen.", flush=True)
    listener = None
    voice = voice or wake
    try:
        if voice:
            try:
                session.check_setup()
                if wake:
                    listener = WakeListener(assistant.settings.wake_word)
                else:
                    print("Press Enter to speak or type a command. Replies are spoken.")
            except (session.VoiceError, WakeError) as error:
                print(f"Voice unavailable. {error} Using text mode.", file=sys.stderr)
                voice = False
        playback = voice
        while True:
            try:
                command = _read_command(voice, listener, assistant)
            except session.VoiceError as error:
                assistant.cancel_pending()
                print(error, file=sys.stderr)
                continue
            except WakeError as error:
                assistant.cancel_pending()
                print(f"{error} Using text mode.", file=sys.stderr)
                listener = None
                voice = playback = False
                continue

            reply = assistant.respond(command)
            print(f"{name}: {reply.text}", flush=True)
            if playback:
                try:
                    session.speak(reply.speech)
                except session.VoiceError as error:
                    print(f"{error} Spoken replies disabled.", file=sys.stderr)
                    playback = False
            if reply.should_exit:
                return
    except (KeyboardInterrupt, EOFError):
        print(f"\n{name}: {assistant.farewell()}")
    finally:
        assistant.close()


def main(argv: Sequence[str] | None = None) -> int:
    """Validate configuration before starting the interactive session."""
    parser = argparse.ArgumentParser(
        prog="laddu", description="Local-first assistant", allow_abbrev=False
    )
    parser.add_argument("--version", action="version", version=f"Laddu {__version__}")
    if getattr(sys, "frozen", False):
        parser.epilog = (
            "Standalone commands (run separately): --check, "
            "--install-voice (includes wake), --install-browser (Chromium). "
            "Only the install commands download additional components."
        )
    parser.add_argument(
        "--offline",
        action="store_true",
        help="use local Ollama or --llm off and disable all browser commands",
    )
    parser.add_argument(
        "--gui", action="store_true", help="open the optional PySide6 desktop window"
    )
    parser.add_argument(
        "--no-memory",
        action="store_true",
        help="skip saved memories and follow-up context for this session",
    )
    parser.add_argument(
        "--browser",
        action="store_true",
        help="enable isolated Chromium controls and named web searches",
    )
    parser.add_argument(
        "--desktop",
        action="store_true",
        help="enable local Linux, Windows or macOS desktop commands for this session",
    )
    parser.add_argument(
        "--llm",
        choices=("off", "ollama", "openai"),
        help="provider for unmatched questions (overrides LLM_PROVIDER)",
    )
    parser.add_argument(
        "--voice",
        action="store_true",
        help="enable spoken replies and push-to-talk (Enter in the CLI)",
    )
    parser.add_argument(
        "--wake",
        action="store_true",
        help='listen for "Hey Laddu" and speak replies until exit or Ctrl+C',
    )
    args = parser.parse_args(argv)
    if args.offline and (args.browser or args.llm == "openai"):
        parser.error("--offline cannot be combined with --browser or --llm openai")
    try:
        settings = Settings(
            offline=args.offline, **({"llm_provider": args.llm} if args.llm else {})
        )
    except ValidationError as error:
        fields = ", ".join(str(e["loc"][0]).upper() for e in error.errors())
        print(f"Invalid configuration. Check {fields}.", file=sys.stderr)
        return 2
    except (OSError, UnicodeError):
        print("Could not read configuration. Check .env.", file=sys.stderr)
        return 2

    configure_logging(settings.log_level, settings.debug)
    assistant = Assistant(
        settings,
        desktop_enabled=args.desktop,
        browser_enabled=args.browser,
        memory_enabled=not args.no_memory,
    )
    if args.gui:
        try:
            from laddu.gui.window import run_gui
        except ImportError:
            print(
                "GUI unavailable. Run 'uv sync --extra gui' and check Qt libraries.",
                file=sys.stderr,
            )
            return 2
        return run_gui(assistant, voice=args.voice, wake=args.wake)

    logger.debug("Starting CLI")
    run_cli(assistant, voice=args.voice, wake=args.wake)
    logger.debug("Session ended")
    return 0

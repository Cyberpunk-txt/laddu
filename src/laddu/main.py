"""Interactive command-line entry point."""

import argparse
import logging
import sys
from collections.abc import Sequence

from pydantic import ValidationError
from pydantic_settings import SettingsError

from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.utils.logger import configure_logging
from laddu.voice import session

logger = logging.getLogger(__name__)


def run_cli(assistant: Assistant, *, voice: bool = False) -> None:
    """Block on input between commands and sign off once on interruption."""
    name = assistant.settings.assistant_name
    print(f"{name}: {assistant.welcome()}")
    if voice:
        try:
            session.check_setup()
        except session.VoiceError as error:
            print(f"Voice unavailable. {error} Using text mode.", file=sys.stderr)
            voice = False
    if voice:
        print("Press Enter to speak or type a command. Replies will be read aloud.")
    playback = voice
    try:
        while True:
            command = input("You: ")
            if voice and not command:
                print(
                    f"Recording for {session.RECORD_SECONDS} seconds. "
                    "Pause briefly, then speak.",
                    flush=True,
                )
                try:
                    command = session.listen()
                except session.VoiceError as error:
                    print(error, file=sys.stderr)
                    continue
                print(f"Heard: {command}")
            reply = assistant.respond(command)
            print(f"{name}: {reply.text}", flush=True)
            if playback:
                try:
                    session.speak(reply.text)
                except session.VoiceError as error:
                    print(f"{error} Spoken replies disabled.", file=sys.stderr)
                    playback = False
            if reply.should_exit:
                return
    except (KeyboardInterrupt, EOFError):
        print(f"\n{name}: {assistant.farewell()}")


def main(argv: Sequence[str] | None = None) -> int:
    """Validate configuration before starting the interactive session."""
    parser = argparse.ArgumentParser(prog="laddu", description="Offline assistant")
    parser.add_argument(
        "--voice",
        action="store_true",
        help="press Enter to record one command and hear replies aloud",
    )
    args = parser.parse_args(argv)
    try:
        settings = Settings()
    except ValidationError as error:
        fields = ", ".join(str(e["loc"][0]).upper() for e in error.errors())
        print(f"Invalid configuration. Check {fields}.", file=sys.stderr)
        return 2
    except (SettingsError, OSError, UnicodeError):
        print("Could not read configuration. Check .env.", file=sys.stderr)
        return 2

    configure_logging(settings.log_level, settings.debug)
    logger.debug("Starting CLI")
    run_cli(Assistant(settings), voice=args.voice)
    logger.debug("Session ended")
    return 0

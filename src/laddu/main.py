"""Interactive command-line entry point."""

import logging
import sys

from pydantic import ValidationError
from pydantic_settings import SettingsError

from laddu.core.assistant import Assistant
from laddu.core.config import Settings
from laddu.utils.logger import configure_logging

logger = logging.getLogger(__name__)


def run_cli(assistant: Assistant) -> None:
    """Block on input between commands and sign off once on interruption."""
    name = assistant.settings.assistant_name
    print(f"{name}: {assistant.welcome()}")
    try:
        while True:
            reply = assistant.respond(input("You: "))
            print(f"{name}: {reply.text}")
            if reply.should_exit:
                return
    except (KeyboardInterrupt, EOFError):
        print(f"\n{name}: {assistant.farewell()}")


def main() -> int:
    """Validate configuration before starting the interactive session."""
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
    run_cli(Assistant(settings))
    logger.debug("Session ended")
    return 0

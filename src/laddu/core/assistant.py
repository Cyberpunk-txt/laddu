"""Compose the local skills independently of terminal input and output."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from laddu.core.command_router import Command, CommandRouter
from laddu.core.config import Settings
from laddu.skills import datetime_skill, greetings, system_info

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reply:
    """Signal when to end the session without matching the farewell text."""

    text: str
    should_exit: bool = False


class Assistant:
    """Bind configured names and a local clock to the supported commands."""

    def __init__(
        self, settings: Settings, clock: Callable[[], datetime] = datetime.now
    ) -> None:
        self.settings = settings
        self.router = CommandRouter(
            [
                Command(("hello", "hi"), lambda: greetings.hello(settings.user_name)),
                Command(
                    ("what is your name", "what's your name"),
                    lambda: greetings.introduce(settings.assistant_name),
                ),
                Command(
                    ("what time is it", "time"),
                    lambda: datetime_skill.current_time(clock()),
                ),
                Command(
                    ("what is today's date", "what's today's date", "date"),
                    lambda: datetime_skill.current_date(clock()),
                ),
                Command(("cpu usage",), system_info.cpu_usage),
                Command(("ram usage",), system_info.ram_usage),
                Command(("disk usage",), system_info.disk_usage),
                Command(("system info", "os info"), system_info.system_info),
                Command(
                    ("battery info", "battery", "battery status"),
                    system_info.battery_info,
                ),
                Command(("exit", "quit"), self.farewell, exits=True),
            ]
        )

    def welcome(self) -> str:
        return f"{greetings.hello(self.settings.user_name)} How can I help you today?"

    def farewell(self) -> str:
        return greetings.goodbye(self.settings.user_name)

    def respond(self, text: str) -> Reply:
        """Keep the session usable after a failed skill without logging input."""
        command = self.router.resolve(text)
        if command is None:
            return Reply("I don't recognize that command. Type 'help' for a list.")
        try:
            return Reply(command.run(), should_exit=command.exits)
        except Exception as error:
            # The exception message may include paths or other personal data.
            logger.error(
                "Command %s failed (%s)", command.phrases[0], type(error).__name__
            )
            return Reply("I couldn't complete that command. Please try again.")

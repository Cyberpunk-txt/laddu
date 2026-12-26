"""Compose the local skills independently of terminal input and output."""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime

from laddu.core.command_router import MAX_COMMAND_LENGTH, Command, CommandRouter
from laddu.core.config import Settings
from laddu.llm import ModelError, Provider, get_provider
from laddu.platforms.base import DesktopError
from laddu.skills import datetime_skill, greetings, system_info
from laddu.skills.desktop import DesktopSkill

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Reply:
    """Signal when to end the session without matching the farewell text."""

    text: str
    should_exit: bool = False


class Assistant:
    """Bind configured names and a local clock to the supported commands."""

    def __init__(
        self,
        settings: Settings,
        clock: Callable[[], datetime] = datetime.now,
        *,
        provider: Provider | None = None,
        desktop_enabled: bool = False,
    ) -> None:
        self.settings = settings
        self.provider = provider if provider is not None else get_provider(settings)
        self.desktop = DesktopSkill(desktop_enabled)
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
                Command(("desktop help", "desktop commands"), self.desktop.help_text),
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
        if command is not None:
            self.desktop.cancel_pending()
        else:
            command = self.desktop.resolve(text)
        if command is None:
            if self.provider is not None:
                return self._answer_question(text)
            return Reply("I don't recognize that command. Type 'help' for a list.")
        try:
            return Reply(command.run(), should_exit=command.exits)
        except DesktopError as error:
            return Reply(str(error))
        except Exception as error:
            # The exception message may include paths or other personal data.
            logger.error(
                "Command %s failed (%s)", command.phrases[0], type(error).__name__
            )
            return Reply("I couldn't complete that command. Please try again.")

    def _answer_question(self, text: str) -> Reply:
        """Treat generated text as a final reply, never as another command."""
        if len(text) > MAX_COMMAND_LENGTH or not text.isprintable() or not text.strip():
            return Reply(
                f"Please enter a question of 1 to {MAX_COMMAND_LENGTH} characters."
            )
        assert self.provider is not None
        try:
            answer = self.provider(text.strip())
            # One short paragraph keeps terminal controls out and bounds TTS work.
            answer = " ".join(answer.split())
            if not answer or not answer.isprintable():
                raise ModelError("The model returned no usable text.")
            if len(answer) > 360:
                answer = (answer[:359].rsplit(" ", 1)[0]).rstrip() + "…"
            return Reply(answer)
        except ModelError as error:
            return Reply(str(error))
        except Exception as error:
            logger.error("Model request failed (%s)", type(error).__name__)
            return Reply("I couldn't answer that question. Please try again.")

"""Compose the local skills independently of terminal input and output."""

import logging
import re
from collections.abc import Callable
from datetime import datetime

from laddu.core.command_router import (
    CREDENTIAL,
    MAX_COMMAND_LENGTH,
    Command,
    CommandRouter,
    Reply,
)
from laddu.core.config import Settings
from laddu.core.memory import MemoryStore
from laddu.llm import ModelError, Provider, get_provider, personalize
from laddu.platforms.base import DesktopError
from laddu.skills import datetime_skill, greetings, system_info
from laddu.skills.browser import BrowserSkill
from laddu.skills.desktop import DesktopSkill
from laddu.skills.memory import LocalQuestion, MemorySkill

logger = logging.getLogger(__name__)


class Assistant:
    """Bind configured names and a local clock to the supported commands."""

    def __init__(
        self,
        settings: Settings,
        clock: Callable[[], datetime] = datetime.now,
        *,
        provider: Provider | None = None,
        desktop_enabled: bool = False,
        browser_enabled: bool = False,
        memory_enabled: bool = True,
    ) -> None:
        self.settings = settings
        self.provider = provider if provider is not None else get_provider(settings)
        self.desktop = DesktopSkill(desktop_enabled, offline=settings.offline)
        self.browser = BrowserSkill(browser_enabled, offline=settings.offline)
        self.memory = MemorySkill(
            MemoryStore() if memory_enabled else None, settings.user_name
        )
        self._previous: tuple[str, str] | None = None
        self.router = CommandRouter(
            [
                Command(("hello", "hi"), lambda: greetings.hello(self.memory.name)),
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
                Command(("browser help", "browser commands"), self.browser.help_text),
                Command(("memory help",), self.memory.help_text),
                Command(("clear context",), self._forget_exchange),
                Command(("exit", "quit"), self.farewell, exits=True),
            ]
        )

    def welcome(self) -> str:
        return f"{greetings.hello(self.memory.name)} How can I help you today?"

    def farewell(self) -> str:
        return greetings.goodbye(self.memory.name)

    def close(self) -> None:
        """Discard temporary context and release this session's browser."""
        self.clear_context()
        self.browser.session.close()

    def cancel_pending(self) -> None:
        self.browser.cancel_pending()
        self.desktop.cancel_pending()
        self.memory.cancel_pending()

    def clear_context(self) -> None:
        """Drop temporary conversation state independently of saved preferences."""
        self.cancel_pending()
        self._previous = None

    def _forget_exchange(self) -> str:
        self.clear_context()
        return "Follow-up context cleared."

    def contains_credential(self, text: str) -> bool:
        """Keep likely credentials out of saved details, searches and prompts."""
        key = self.settings.openai_api_key
        token = key.get_secret_value().strip() if key else ""
        return bool((len(token) >= 8 and token in text) or CREDENTIAL.search(text))

    def respond(self, text: str) -> Reply:
        """Keep the session usable after a failed skill without logging input."""
        if len(text) <= MAX_COMMAND_LENGTH and self.contains_credential(text):
            self.clear_context()
            return Reply("Please keep credentials and payment details out of Laddu.")
        command = self.router.resolve(text)
        if command is not None:
            self.cancel_pending()
            return self._run(command)

        memory = self.memory.handle(text)
        if memory is not None:
            self.browser.cancel_pending()
            self.desktop.cancel_pending()
            self._previous = None
            if isinstance(memory, LocalQuestion):
                if self.settings.llm_provider != "ollama" or self.provider is None:
                    return Reply("Using saved details requires local Ollama.")
                return self._answer_question(
                    memory.question, (memory.key, memory.value)
                )
            return memory
        command = self.browser.resolve(text)
        if command is not None:
            self.desktop.cancel_pending()
            return self._run(command)
        command = self.desktop.resolve(text)
        if command is not None:
            return self._run(command)
        if self.provider is not None:
            return self._answer_question(text)
        return Reply("I don't recognize that command. Type 'help' for a list.")

    def _run(self, command: Command) -> Reply:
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

    def _answer_question(
        self, text: str, detail: tuple[str, str] | None = None
    ) -> Reply:
        """Treat generated text as a final reply, never as another command."""
        if len(text) > MAX_COMMAND_LENGTH or not text.isprintable() or not text.strip():
            return Reply(
                f"Please enter a question of 1 to {MAX_COMMAND_LENGTH} characters."
            )
        assert self.provider is not None
        try:
            question = text.strip()
            previous = None
            if match := re.fullmatch(r"follow[ -]up[,:]? (.+)", question, re.I):
                if not self._previous:
                    return Reply("There is no previous answer to follow up on.")
                question, previous = match[1], self._previous
            prompt = personalize(
                question, self.memory.style, detail=detail, previous=previous
            )
            answer = self.provider(prompt)
            # One short paragraph keeps terminal controls out and bounds TTS work.
            answer = " ".join(answer.split())
            if not answer or not answer.isprintable():
                raise ModelError("The model returned no usable text.")
            if len(answer) > 360:
                answer = (answer[:359].rsplit(" ", 1)[0]).rstrip() + "…"
            if self.memory.store is not None:
                self._previous = (question, answer)
            return Reply(answer)
        except ModelError as error:
            return Reply(str(error))
        except Exception as error:
            logger.error("Model request failed (%s)", type(error).__name__)
            return Reply("I couldn't answer that question. Please try again.")

"""Read and validate local settings once at startup."""

import os
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, SecretStr, field_validator


class Settings(BaseModel):
    """Environment variables take precedence over a local .env and defaults."""

    model_config = ConfigDict(frozen=True, hide_input_in_errors=True)

    assistant_name: str = "Laddu"
    user_name: str = "Saurabh"
    wake_word: str = "Hey Laddu"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    debug: bool = False
    llm_provider: Literal["off", "ollama", "openai"] = "off"
    openai_model: str = Field(default="gpt-6-luna", pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    openai_api_key: SecretStr | None = Field(default=None, repr=False, exclude=True)
    offline: bool = Field(default=False, exclude=True)

    def __init__(
        self,
        *,
        _env_file: str | Path | None = ".env",
        offline: bool = False,
        **overrides: Any,
    ) -> None:
        """Load only known scalar settings. Offline mode is a session choice."""
        fields = type(self).model_fields.keys() - {"offline"}
        values = {}
        if _env_file is not None and Path(_env_file).is_file():
            from dotenv import dotenv_values

            values.update(
                (key.lower(), value)
                for key, value in dotenv_values(_env_file).items()
                if key.lower() in fields and value is not None
            )
        values.update(
            (key.lower(), value)
            for key, value in os.environ.items()
            if key.lower() in fields
        )
        values.update(overrides)
        if offline:
            if overrides.get("llm_provider") == "openai":
                raise ValueError("OpenAI requires online mode.")
            values["llm_provider"] = overrides.get("llm_provider", "ollama")
            values.pop("openai_api_key", None)
            values.pop("openai_model", None)
        super().__init__(offline=offline, **values)

    @field_validator("assistant_name", "user_name", "wake_word")
    @classmethod
    def validate_label(cls, value: str) -> str:
        """Keep labels short and prevent terminal control sequences."""
        value = value.strip()
        if not value.isprintable() or not 1 <= len(value) <= 80:
            raise ValueError("Expected 1 to 80 printable characters")
        return value

    @field_validator("log_level", mode="before")
    @classmethod
    def normalize_level(cls, value: str) -> str:
        return value.strip().upper()

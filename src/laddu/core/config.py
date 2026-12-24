"""Read and validate local settings once at startup."""

from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Environment variables take precedence over a local .env and defaults."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
        hide_input_in_errors=True,
    )

    assistant_name: str = "Laddu"
    user_name: str = "Saurabh"
    wake_word: str = "Hey Laddu"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    debug: bool = False
    llm_provider: Literal["off", "ollama", "openai"] = "off"
    openai_model: str = Field(default="gpt-6-luna", pattern=r"^[a-zA-Z0-9._:-]{1,128}$")
    openai_api_key: SecretStr | None = Field(default=None, repr=False, exclude=True)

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

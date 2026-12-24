from pathlib import Path
from typing import Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

PROJECT_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="WORK_INBOX_",
        env_file=PROJECT_ROOT / ".env",
        extra="forbid",
        hide_input_in_errors=True,
    )

    database_path: Path = Path("data/work-inbox.sqlite3")
    timezone: str = "Europe/Rome"
    connector_mode: Literal["mock"] = "mock"
    classifier_provider: Literal["mock", "ollama"] = "mock"
    ollama_model: str | None = Field(
        default=None,
        pattern=r"^[a-zA-Z0-9][a-zA-Z0-9_.-]*:[a-zA-Z0-9_.-]+$",
        max_length=100,
    )
    ollama_port: int = Field(default=11434, ge=1, le=65535)

    @model_validator(mode="after")
    def validate_ollama(self):
        if self.classifier_provider == "ollama" and (
            self.ollama_model is None or "cloud" in self.ollama_model.casefold()
        ):
            raise ValueError("È richiesto un modello Ollama installato in locale")
        return self

    @field_validator("timezone")
    @classmethod
    def validate_timezone(cls, value: str) -> str:
        try:
            ZoneInfo(value)
        except (ValueError, ZoneInfoNotFoundError) as error:
            raise ValueError("È richiesto un fuso orario IANA valido") from error
        return value

    @field_validator("database_path", mode="before")
    @classmethod
    def validate_database_path(cls, value: str | Path) -> str | Path:
        if isinstance(value, str) and not value.strip():
            raise ValueError("È richiesto un percorso SQLite locale")
        return value

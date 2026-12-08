"""Typed settings, read from REVI_* environment variables and validated at startup.

A missing or invalid setting raises ConfigError, whose message names the variables at fault
and never repeats their values: a database URL carries a password.
"""

from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_PREFIX = "REVI_"
MIN_PRODUCTION_PASSWORD = 16


class ConfigError(Exception):
    """The configuration can't be used. The message is safe to print."""


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix=ENV_PREFIX, frozen=True)

    # Declared first: the checks below depend on it, and production is the strict default.
    env: Literal["development", "production"] = "production"
    database_url: SecretStr
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    api_host: str = "127.0.0.1"  # Compose sets 0.0.0.0 inside the container
    api_port: int = Field(default=8000, ge=1, le=65535)

    @field_validator("database_url")
    @classmethod
    def _database_url_is_safe(cls, value: SecretStr, info: ValidationInfo) -> SecretStr:
        url = urlsplit(value.get_secret_value())
        has_database = bool(url.path.strip("/"))
        if url.scheme not in ("postgresql", "postgres") or not url.hostname or not has_database:
            raise PydanticCustomError(
                "invalid_setting", "must be a postgresql:// URL with a host and a database"
            )
        password = unquote(url.password or "")
        if info.data.get("env") == "production" and len(password) < MIN_PRODUCTION_PASSWORD:
            raise PydanticCustomError(
                "unsafe_setting",
                "in production the database password must be at least {minimum} characters",
                {"minimum": MIN_PRODUCTION_PASSWORD},
            )
        return value


def load_settings() -> Settings:
    try:
        return Settings()  # pyright: ignore[reportCallIssue]  # fields come from the environment
    except ValidationError as error:
        raise ConfigError(_describe(error)) from None


def _describe(error: ValidationError) -> str:
    lines = ["REVI cannot start: its configuration is invalid."]
    for problem in error.errors(include_input=False, include_url=False):
        name = ENV_PREFIX + "_".join(str(part) for part in problem["loc"]).upper()
        reason = "missing" if problem["type"] == "missing" else problem["msg"]
        lines.append(f"  {name}: {reason}")
    return "\n".join(lines)

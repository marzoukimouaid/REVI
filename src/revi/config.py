"""Typed settings, read from REVI_* environment variables and validated at startup.

A missing or invalid setting raises ConfigError, whose message names the variables at fault
and never repeats their values: a database URL carries a password.
"""

from typing import Literal
from urllib.parse import unquote, urlsplit

from pydantic import Field, SecretStr, ValidationError, ValidationInfo, field_validator
from pydantic_core import PydanticCustomError
from pydantic_settings import BaseSettings, SettingsConfigDict

from revi.llm import Limits

ENV_PREFIX = "REVI_"
# The primary model (D-27), pinned by the sha256 of its weights file. Ollama names the file by
# this hash and checks it when pulling.
# shortcut: nothing compares the served model to the pin yet; the benchmark runner must, before
# it records a result.
PRIMARY_MODEL = "qwen3.5:9b"
PRIMARY_MODEL_SHA256 = "02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d"
MIN_PRODUCTION_PASSWORD = 16
LOOPBACK_HOSTS = frozenset({"localhost", "127.0.0.1", "::1"})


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
    llm_base_url: str = "http://127.0.0.1:11434/v1"  # Ollama on this machine
    llm_model: str | None = None  # needed only by the commands that call a model
    llm_api_key: SecretStr | None = None
    llm_limits: Limits = Limits()  # JSON, e.g. {"requests_per_minute": 30}
    llm_timeout_s: float = Field(default=120.0, gt=0)
    github_token: SecretStr | None = None  # needed only by `revi mine`; read-only is enough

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

    @field_validator("llm_base_url")
    @classmethod
    def _llm_base_url_is_http(cls, value: str) -> str:
        url = urlsplit(value)
        if url.scheme not in ("http", "https") or not url.hostname:
            raise PydanticCustomError("invalid_setting", "must be an http:// or https:// URL")
        return value

    @field_validator("llm_api_key")
    @classmethod
    def _llm_api_key_travels_encrypted(
        cls, value: SecretStr | None, info: ValidationInfo
    ) -> SecretStr | None:
        if value is None or "llm_base_url" not in info.data:
            return value
        url = urlsplit(str(info.data["llm_base_url"]))
        if url.scheme != "https" and url.hostname not in LOOPBACK_HOSTS:
            raise PydanticCustomError(
                "unsafe_setting", "a key is sent only to an https:// endpoint or to this machine"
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

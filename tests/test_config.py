"""Settings are read from REVI_* variables and validated before anything starts."""

import pytest

from revi.config import ConfigError, load_settings

DEV_URL = "postgresql://revi:revi@localhost:5432/revi"


@pytest.fixture(autouse=True)
def clean_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Each test starts from an environment with no REVI_* variable."""
    import os

    for name in list(os.environ):
        if name.upper().startswith("REVI_"):
            monkeypatch.delenv(name)


def test_missing_database_url_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVI_ENV", "development")

    with pytest.raises(ConfigError) as refused:
        load_settings()

    assert "REVI_DATABASE_URL" in str(refused.value)
    assert "missing" in str(refused.value)


def test_production_refuses_a_weak_database_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVI_ENV", "production")
    monkeypatch.setenv("REVI_DATABASE_URL", "postgresql://revi:hunter2@db:5432/revi")

    with pytest.raises(ConfigError) as refused:
        load_settings()

    message = str(refused.value)
    assert "REVI_DATABASE_URL" in message
    assert "16 characters" in message
    assert "hunter2" not in message


def test_production_accepts_a_strong_database_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVI_ENV", "production")
    monkeypatch.setenv("REVI_DATABASE_URL", "postgresql://revi:v3ry-l0ng-and-rand0m@db:5432/revi")

    settings = load_settings()

    assert settings.env == "production"


def test_development_allows_the_compose_default_password(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVI_ENV", "development")
    monkeypatch.setenv("REVI_DATABASE_URL", DEV_URL)

    assert load_settings().database_url.get_secret_value() == DEV_URL


def test_every_invalid_setting_is_reported_at_once(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVI_ENV", "staging")
    monkeypatch.setenv("REVI_DATABASE_URL", "mysql://revi:revi@db/revi")
    monkeypatch.setenv("REVI_LOG_LEVEL", "LOUD")

    with pytest.raises(ConfigError) as refused:
        load_settings()

    message = str(refused.value)
    assert "REVI_ENV" in message
    assert "REVI_DATABASE_URL: must be a postgresql:// URL" in message
    assert "REVI_LOG_LEVEL" in message


def test_environment_defaults_to_production(monkeypatch: pytest.MonkeyPatch) -> None:
    """Forgetting REVI_ENV must not relax the production checks."""
    monkeypatch.setenv("REVI_DATABASE_URL", DEV_URL)

    with pytest.raises(ConfigError, match="REVI_DATABASE_URL"):
        load_settings()


@pytest.mark.parametrize(
    ("base_url", "refused"),
    [
        ("http://llm.example.com/v1", True),
        ("https://llm.example.com/v1", False),
        ("http://127.0.0.1:11434/v1", False),
    ],
)
def test_an_llm_key_is_never_sent_unencrypted_to_another_host(
    monkeypatch: pytest.MonkeyPatch, base_url: str, refused: bool
) -> None:
    monkeypatch.setenv("REVI_ENV", "development")
    monkeypatch.setenv("REVI_DATABASE_URL", DEV_URL)
    monkeypatch.setenv("REVI_LLM_BASE_URL", base_url)
    monkeypatch.setenv("REVI_LLM_API_KEY", "csk-0123456789abcdefghij")

    if refused:
        with pytest.raises(ConfigError, match=r"REVI_LLM_API_KEY: .*https") as refusal:
            load_settings()
        assert "csk-" not in str(refusal.value)
    else:
        assert load_settings().llm_api_key is not None


def test_llm_limits_are_read_as_json(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("REVI_ENV", "development")
    monkeypatch.setenv("REVI_DATABASE_URL", DEV_URL)
    monkeypatch.setenv("REVI_LLM_LIMITS", '{"requests_per_minute": 30, "tokens_per_day": 1000000}')

    limits = load_settings().llm_limits

    assert (limits.requests_per_minute, limits.tokens_per_day) == (30, 1_000_000)
    assert limits.tokens_per_minute is None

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

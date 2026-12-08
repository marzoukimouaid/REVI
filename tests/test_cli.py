"""The revi command stops before doing anything when its configuration is missing or unsafe."""

import json
import os
import socket
import subprocess
import sys
import time
import urllib.request

import psycopg
import pytest


def revi_env(settings: dict[str, str]) -> dict[str, str]:
    """This process's environment with its REVI_* variables replaced by `settings`."""
    base = {k: v for k, v in os.environ.items() if not k.upper().startswith("REVI_")}
    return base | settings


def run_revi(*args: str, env: dict[str, str]) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-m", "revi", *args],
        env=revi_env(env),
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )


@pytest.mark.parametrize("command", ["api", "migrate"])
def test_a_missing_setting_stops_the_process_with_a_clear_message(command: str) -> None:
    result = run_revi(command, env={"REVI_ENV": "development"})

    assert result.returncode == 2
    assert "REVI_DATABASE_URL: missing" in result.stderr
    assert "Traceback" not in result.stderr


def test_an_unsafe_setting_stops_the_process_without_echoing_it() -> None:
    result = run_revi(
        "api",
        env={"REVI_ENV": "production", "REVI_DATABASE_URL": "postgresql://revi:short@db/revi"},
    )

    assert result.returncode == 2
    assert "REVI_DATABASE_URL" in result.stderr
    assert "short" not in result.stderr + result.stdout


def test_migrate_brings_the_database_up_to_date(database_url: str) -> None:
    result = run_revi("migrate", env={"REVI_ENV": "development", "REVI_DATABASE_URL": database_url})

    assert result.returncode == 0, result.stderr
    with psycopg.connect(database_url) as conn:
        assert conn.execute("SELECT to_regclass('schema_migrations')").fetchone() != (None,)
    logs = [json.loads(line) for line in result.stderr.splitlines()]
    assert logs[-1]["message"].startswith("database schema is up to date")


def test_migrate_fails_cleanly_when_the_database_is_unreachable() -> None:
    unreachable = "postgresql://revi:revi@127.0.0.1:1/revi"
    result = run_revi("migrate", env={"REVI_ENV": "development", "REVI_DATABASE_URL": unreachable})

    assert result.returncode == 1
    [log] = [json.loads(line) for line in result.stderr.splitlines()]
    assert log["level"] == "ERROR"
    assert "Traceback" not in result.stderr


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_api_serves_health_and_logs_json(database_url: str) -> None:
    port = free_port()
    env = revi_env(
        {"REVI_ENV": "development", "REVI_DATABASE_URL": database_url, "REVI_API_PORT": str(port)}
    )
    server = subprocess.Popen(
        [sys.executable, "-m", "revi", "api"], env=env, stderr=subprocess.PIPE, text=True
    )
    try:
        body = None
        deadline = time.monotonic() + 15
        while body is None and time.monotonic() < deadline:
            try:
                with urllib.request.urlopen(f"http://127.0.0.1:{port}/healthz", timeout=1) as r:
                    body = json.load(r)
            except OSError:
                time.sleep(0.1)
    finally:
        server.terminate()
        _, stderr = server.communicate(timeout=15)

    assert body == {"status": "ok", "database": "reachable"}
    logs = [json.loads(line) for line in stderr.splitlines()]
    assert any("GET /healthz" in log["message"] for log in logs)


def test_llm_needs_a_model_setting(database_url: str) -> None:
    result = run_revi(
        "llm", "What is 2 + 2?", env={"REVI_ENV": "development", "REVI_DATABASE_URL": database_url}
    )

    assert result.returncode == 2
    assert "REVI_LLM_MODEL: missing" in result.stderr


def test_llm_in_replay_mode_fails_cleanly_without_a_recording(database_url: str) -> None:
    env = {"REVI_ENV": "development", "REVI_DATABASE_URL": database_url, "REVI_LLM_MODEL": "m"}
    assert run_revi("migrate", env=env).returncode == 0

    result = run_revi("llm", "--replay", "What is 2 + 2?", env=env)

    assert result.returncode == 1
    [log] = [json.loads(line) for line in result.stderr.splitlines()]
    assert log["level"] == "ERROR"
    assert "no recording" in log["message"]

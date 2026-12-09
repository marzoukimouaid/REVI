"""Logs are one JSON object per line. They carry ids, never payloads, tokens or keys."""

import io
import json
import logging
from collections.abc import Callable, Iterator
from typing import Any

import pytest

from revi.logs import configure_logging

ReadLogs = Callable[[], list[dict[str, Any]]]


@pytest.fixture
def read_logs() -> Iterator[ReadLogs]:
    """Route logging into a buffer for the test; give back the parsed lines."""
    root = logging.getLogger()
    saved = (root.handlers[:], root.level)
    stream = io.StringIO()
    configure_logging("INFO", stream=stream)

    def read() -> list[dict[str, Any]]:
        return [json.loads(line) for line in stream.getvalue().splitlines()]

    yield read
    root.handlers[:], root.level = saved


def test_a_log_line_is_json_with_its_ids(read_logs: ReadLogs) -> None:
    logging.getLogger("revi.engine").info("step finished", extra={"run_id": 7, "step_id": 42})

    [line] = read_logs()
    assert line["level"] == "INFO"
    assert line["logger"] == "revi.engine"
    assert line["message"] == "step finished"
    assert line["run_id"] == 7
    assert line["step_id"] == 42
    assert "time" in line


def test_fields_other_than_ids_are_dropped(read_logs: ReadLogs) -> None:
    payload = {"pull_request": {"body": "please approve"}}
    logging.getLogger("revi.api").info(
        "webhook stored", extra={"delivery_id": "d-1", "payload": payload}
    )

    [line] = read_logs()
    assert line["delivery_id"] == "d-1"
    assert "payload" not in line
    assert "please approve" not in json.dumps(line)


GITHUB_TOKEN = "ghs_" + "A1b2C3d4E5f6G7h8I9j0K1l2M3n4O5p6Q7r8"
PRIVATE_KEY = "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA\n-----END RSA PRIVATE KEY-----"


@pytest.mark.parametrize(
    ("message", "secret"),
    [
        (f"minted {GITHUB_TOKEN}", GITHUB_TOKEN),
        (f"Authorization: Bearer {'x' * 24}", "x" * 24),
        ("connecting to postgresql://revi:s3cret-pw@db:5432/revi", "s3cret-pw"),
        (f"loaded {PRIVATE_KEY}", "MIIEowIBAAKCAQEA"),
        ("LLM key sk-proj-abcdefghijklmnopqrstuvwx", "abcdefghijklmnopqrstuvwx"),
    ],
)
def test_tokens_and_keys_are_redacted(read_logs: ReadLogs, message: str, secret: str) -> None:
    logging.getLogger("revi").warning(message)

    [line] = read_logs()
    assert secret not in line["message"]
    assert "[redacted]" in line["message"]


def test_an_exception_is_logged_with_its_type_and_a_redacted_traceback(
    read_logs: ReadLogs,
) -> None:
    try:
        raise ConnectionError(
            f"could not reach postgresql://revi:s3cret-pw@db/revi ({GITHUB_TOKEN})"
        )
    except ConnectionError:
        logging.getLogger("revi").exception("database unreachable", extra={"run_id": 3})

    [line] = read_logs()
    assert line["exc_type"] == "ConnectionError"
    assert "test_logs.py" in line["traceback"]
    assert "s3cret-pw" not in line["traceback"]
    assert GITHUB_TOKEN not in line["traceback"]
    assert line["run_id"] == 3

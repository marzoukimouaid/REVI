"""Structured logs: one JSON object per line, carrying ids.

Only the fields named in ID_FIELDS travel with a record, so a payload passed as `extra=`
never reaches the output. Text that looks like a token or a key is redacted from everything
written, as a second line of defense: log ids, not values.
"""

import json
import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any, TextIO

ID_FIELDS = frozenset(
    {
        "run_id",
        "step_id",
        "candidate_id",
        "delivery_id",
        "installation_id",
        "repository_id",
        "execution_id",
        "llm_call_id",
        "attempt",
    }
)

REDACTED = "[redacted]"

# (pattern, replacement): credential shapes REVI handles or could plausibly meet.
_SECRET_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    (
        re.compile(
            r"-----BEGIN [A-Z ]*PRIVATE KEY-----.*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)", re.S
        ),
        REDACTED,
    ),
    (re.compile(r"(?<=://)([^:/@\s]+):[^@/\s]+@"), rf"\1:{REDACTED}@"),  # URL passwords
    (re.compile(r"(?i)\b(bearer|token)\s+[A-Za-z0-9._~+/=-]{8,}"), rf"\1 {REDACTED}"),
    (re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,})"), REDACTED),
    (re.compile(r"\b(?:sk|gsk|csk)[-_][A-Za-z0-9_-]{16,}"), REDACTED),  # LLM API keys
    (re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}"), REDACTED),  # JWTs
]


def redact(text: str) -> str:
    for pattern, replacement in _SECRET_PATTERNS:
        text = pattern.sub(replacement, text)
    return text


class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        entry: dict[str, Any] = {
            "time": datetime.fromtimestamp(record.created, UTC).isoformat(timespec="milliseconds"),
            "level": record.levelname,
            "logger": record.name,
            "message": redact(record.getMessage()),
        }
        for field in ID_FIELDS:
            if field in record.__dict__:
                entry[field] = record.__dict__[field]
        if record.exc_info and record.exc_info[0]:
            entry["exc_type"] = record.exc_info[0].__name__
            entry["traceback"] = redact(self.formatException(record.exc_info))
        return json.dumps(entry, default=str, ensure_ascii=False)


def configure_logging(level: str, stream: TextIO | None = None) -> None:
    """Send every logger's records, as JSON lines, to `stream` (standard error by default)."""
    handler = logging.StreamHandler(stream or sys.stderr)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers[:] = [handler]
    root.setLevel(level)

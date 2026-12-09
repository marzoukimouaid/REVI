"""Postgres connections (psycopg 3, plain SQL)."""

import logging
from typing import Any

import psycopg
from pydantic import SecretStr

log = logging.getLogger("revi.db")


def connect(url: SecretStr, *, timeout_s: int = 10) -> psycopg.Connection[Any]:
    """An autocommit connection; transactions are opened explicitly where they're needed."""
    return psycopg.connect(url.get_secret_value(), autocommit=True, connect_timeout=timeout_s)


def is_reachable(url: SecretStr) -> bool:
    """Whether the database answers a trivial query within 2 seconds."""
    try:
        with connect(url, timeout_s=2) as conn:
            conn.execute("SELECT 1")
    except psycopg.Error as error:
        log.warning("database unreachable (%s)", type(error).__name__)
        return False
    return True

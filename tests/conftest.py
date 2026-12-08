"""Shared fixtures. Database tests run against a real Postgres server.

Set TEST_DATABASE_URL to the postgresql:// URL of a server REVI may create and drop databases
on. CI runs a Postgres service. Locally:

    docker run -d --rm --name revi-test-pg -e POSTGRES_PASSWORD=test \\
        -p 127.0.0.1:55432:5432 postgres:16-alpine
    export TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55432/postgres

Without it, database tests are skipped locally and fail in CI, so CI can't go green without them.
"""

import os
import uuid
from collections.abc import Iterator
from typing import Any
from urllib.parse import urlsplit

import psycopg
import pytest
from psycopg import sql


def _server_url() -> str:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    if os.environ.get("CI"):
        pytest.fail("TEST_DATABASE_URL must be set in CI")
    pytest.skip("TEST_DATABASE_URL is not set")


@pytest.fixture
def database_url() -> Iterator[str]:
    """A new, empty database for one test, as a postgresql:// URL. Dropped afterwards."""
    server = _server_url()
    name = f"revi_test_{uuid.uuid4().hex[:12]}"
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
    yield urlsplit(server)._replace(path=f"/{name}").geturl()
    with psycopg.connect(server, autocommit=True) as admin:
        admin.execute(sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name)))


@pytest.fixture
def conn(database_url: str) -> Iterator[psycopg.Connection[Any]]:
    with psycopg.connect(database_url, autocommit=True) as connection:
        yield connection

"""Shared fixtures. Database tests run against a real Postgres server.

Set TEST_DATABASE_URL to the postgresql:// URL of a server REVI may create and drop databases
on. CI runs a Postgres service. Locally:

    docker run -d --rm --name revi-test-pg -e POSTGRES_PASSWORD=test \\
        -p 127.0.0.1:55432:5432 postgres:16-alpine
    export TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55432/postgres

Without it, database tests are skipped locally and fail in CI, so CI can't go green without them.

Tests marked slow run real Docker containers in a sandbox image: the pinned PYTHON_IMAGE (pulled
if missing, about 45 MB) with pytest added. Without Docker they are skipped locally and fail in CI.
"""

import os
import shutil
import subprocess
import uuid
from collections.abc import Iterator
from pathlib import Path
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


PYTHON_IMAGE = (
    "python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016"
)


def _docker_available() -> bool:
    if shutil.which("docker") is None:
        return False
    return subprocess.run(["docker", "info"], capture_output=True, check=False).returncode == 0


SANDBOX_DOCKERFILE = f"FROM {PYTHON_IMAGE}\nRUN pip install --no-cache-dir pytest==9.2.0\n"


@pytest.fixture(scope="session")
def sandbox_image() -> str:
    """A repository's pinned image in miniature: Python with pytest preinstalled, by image id."""
    if not _docker_available():
        if os.environ.get("CI"):
            pytest.fail("Docker must be available in CI")
        pytest.skip("Docker is not available")
    build = ["docker", "build", "-q", "-"]  # cached after the first run
    done = subprocess.run(
        build, input=SANDBOX_DOCKERFILE, capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


class FixtureRepo:
    """A git repository built commit by commit, standing in for a pull request's repository."""

    def __init__(self, path: Path) -> None:
        self.path = path
        path.mkdir(parents=True)
        self._git("init", "-q")

    def commit(self, files: dict[str, str]) -> str:
        """Write `files` over the working tree, commit everything, return the commit's SHA."""
        for name, content in files.items():
            (self.path / name).parent.mkdir(parents=True, exist_ok=True)
            (self.path / name).write_text(content)
        self._git("add", "-A")
        self._git("commit", "-q", "-m", "change")
        return self._git("rev-parse", "HEAD").strip()

    def _git(self, *args: str) -> str:
        settings = ["-c", "user.name=REVI", "-c", "user.email=revi@example.invalid"]
        settings += ["-c", "commit.gpgsign=false", "-c", "core.hooksPath=/dev/null"]
        return subprocess.run(
            ["git", "-C", str(self.path), *settings, *args],
            capture_output=True,
            text=True,
            check=True,
        ).stdout


@pytest.fixture
def fixture_repo(tmp_path: Path) -> FixtureRepo:
    return FixtureRepo(tmp_path / "repo")

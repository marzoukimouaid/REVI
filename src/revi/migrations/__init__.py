"""Numbered plain-SQL migrations: NNNN_name.sql files in this directory, applied in order.

`migrate` applies the files not yet recorded in `schema_migrations`, all in one transaction
under an advisory lock, so a failure leaves the database as it was and two processes
migrating at once can't interleave.
"""

import hashlib
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Any, LiteralString, cast

import psycopg

MIGRATIONS_DIR = Path(__file__).parent
_FILE_NAME = re.compile(r"^(\d{4})_[a-z0-9_]+\.sql$")
_LOCK_KEY = 0x5245_5649  # "REVI": the advisory lock that serialises migration runs


class MigrationError(Exception):
    """The migrations can't be applied. The database is left as it was."""


@dataclass(frozen=True)
class Migration:
    version: int
    name: str
    sql: str

    @property
    def checksum(self) -> str:
        return hashlib.sha256(self.sql.encode()).hexdigest()


def discover(directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """The migrations in `directory`, in version order. Refuses misnamed or duplicate files."""
    found: dict[int, Migration] = {}
    for path in sorted(directory.glob("*.sql")):
        match = _FILE_NAME.match(path.name)
        if not match:
            raise MigrationError(f"{path.name} is not named NNNN_name.sql (lowercase name)")
        version = int(match[1])
        if version in found:
            raise MigrationError(f"two migrations are numbered {version:04d}")
        found[version] = Migration(version, path.stem, path.read_text(encoding="utf-8"))
    return [found[version] for version in sorted(found)]


def migrate(conn: psycopg.Connection[Any], directory: Path = MIGRATIONS_DIR) -> list[Migration]:
    """Apply the migrations not yet applied, in version order; return those applied."""
    migrations = discover(directory)
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(%s)", (_LOCK_KEY,))
        conn.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations ("
            " version integer PRIMARY KEY,"
            " name text NOT NULL,"
            " checksum text NOT NULL,"
            " applied_at timestamptz NOT NULL DEFAULT now())"
        )
        applied: dict[int, str] = dict(
            conn.execute("SELECT version, checksum FROM schema_migrations").fetchall()
        )
        for migration in migrations:
            if applied.get(migration.version, migration.checksum) != migration.checksum:
                raise MigrationError(f"migration {migration.name} was edited after it was applied")
        pending = [m for m in migrations if m.version not in applied]
        latest = max(applied, default=0)
        for migration in pending:
            if migration.version < latest:
                raise MigrationError(
                    f"migration {migration.name} is older than the latest applied ({latest:04d})"
                )
        for migration in pending:
            try:
                conn.execute(cast(LiteralString, migration.sql))  # REVI's own files, never input
            except psycopg.Error as error:
                # The primary message only: Postgres puts row values in DETAIL.
                reason = error.diag.message_primary or type(error).__name__
                raise MigrationError(
                    f"migration {migration.name} failed: {reason} (SQLSTATE {error.sqlstate})"
                ) from error
            conn.execute(
                "INSERT INTO schema_migrations (version, name, checksum) VALUES (%s, %s, %s)",
                (migration.version, migration.name, migration.checksum),
            )
    return pending

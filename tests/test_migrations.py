"""Numbered plain-SQL migrations, applied in order against a real Postgres."""

from pathlib import Path
from typing import Any

import psycopg
import pytest

from revi.migrations import MigrationError, migrate


def write(directory: Path, files: dict[str, str]) -> Path:
    for name, body in files.items():
        (directory / name).write_text(body, encoding="utf-8")
    return directory


def columns(conn: psycopg.Connection[Any], table: str) -> list[str]:
    rows = conn.execute(
        "SELECT column_name FROM information_schema.columns"
        " WHERE table_schema = 'public' AND table_name = %s ORDER BY ordinal_position",
        (table,),
    ).fetchall()
    return [row[0] for row in rows]


def test_migrations_apply_in_version_order_to_an_empty_database(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    # Written out of order on purpose; 0002 only works after 0001.
    write(
        tmp_path,
        {
            "0002_add_state.sql": "ALTER TABLE thing ADD COLUMN state text NOT NULL;",
            "0001_create_thing.sql": "CREATE TABLE thing (id bigint PRIMARY KEY);",
        },
    )

    applied = migrate(conn, tmp_path)

    assert [m.name for m in applied] == ["0001_create_thing", "0002_add_state"]
    assert columns(conn, "thing") == ["id", "state"]


def schema(conn: psycopg.Connection[Any]) -> list[tuple[Any, ...]]:
    """Everything a rerun could change: tables, columns, types and the migration records."""
    tables = conn.execute(
        "SELECT table_name, column_name, data_type FROM information_schema.columns"
        " WHERE table_schema = 'public' ORDER BY table_name, ordinal_position"
    ).fetchall()
    records = conn.execute(
        "SELECT version, name, checksum, applied_at FROM schema_migrations ORDER BY version"
    ).fetchall()
    return tables + records


def test_rerunning_migrations_changes_nothing(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    write(tmp_path, {"0001_create_thing.sql": "CREATE TABLE thing (id bigint PRIMARY KEY);"})
    migrate(conn, tmp_path)
    before = schema(conn)

    assert migrate(conn, tmp_path) == []
    assert schema(conn) == before


def test_a_later_run_applies_only_the_new_migration(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    write(tmp_path, {"0001_create_thing.sql": "CREATE TABLE thing (id bigint PRIMARY KEY);"})
    migrate(conn, tmp_path)
    write(tmp_path, {"0002_add_state.sql": "ALTER TABLE thing ADD COLUMN state text;"})

    assert [m.name for m in migrate(conn, tmp_path)] == ["0002_add_state"]
    assert columns(conn, "thing") == ["id", "state"]


def test_a_failing_migration_leaves_the_database_as_it_was(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    write(
        tmp_path,
        {
            "0001_create_thing.sql": "CREATE TABLE thing (id bigint PRIMARY KEY);",
            "0002_broken.sql": "ALTER TABLE no_such_table ADD COLUMN x int;",
        },
    )

    with pytest.raises(MigrationError, match="0002_broken"):
        migrate(conn, tmp_path)

    assert conn.execute(
        "SELECT to_regclass('thing'), to_regclass('schema_migrations')"
    ).fetchone() == (
        None,
        None,
    )


def test_an_applied_migration_that_was_edited_is_refused(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    write(tmp_path, {"0001_create_thing.sql": "CREATE TABLE thing (id bigint PRIMARY KEY);"})
    migrate(conn, tmp_path)
    write(tmp_path, {"0001_create_thing.sql": "CREATE TABLE thing (id text PRIMARY KEY);"})

    with pytest.raises(MigrationError, match="0001_create_thing was edited after it was applied"):
        migrate(conn, tmp_path)


def test_a_new_migration_numbered_below_an_applied_one_is_refused(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    write(tmp_path, {"0002_create_thing.sql": "CREATE TABLE thing (id bigint PRIMARY KEY);"})
    migrate(conn, tmp_path)
    write(tmp_path, {"0001_create_other.sql": "CREATE TABLE other (id bigint PRIMARY KEY);"})

    with pytest.raises(MigrationError, match="0001_create_other is older than"):
        migrate(conn, tmp_path)


@pytest.mark.parametrize(
    ("files", "problem"),
    [
        ({"1_create_thing.sql": "SELECT 1;"}, "1_create_thing.sql is not named NNNN_name.sql"),
        ({"0001-Create Thing.sql": "SELECT 1;"}, "is not named NNNN_name.sql"),
        (
            {"0001_create_thing.sql": "SELECT 1;", "0001_create_other.sql": "SELECT 1;"},
            "two migrations are numbered 0001",
        ),
    ],
)
def test_a_badly_named_migration_set_is_refused_before_anything_runs(
    conn: psycopg.Connection[Any], tmp_path: Path, files: dict[str, str], problem: str
) -> None:
    write(tmp_path, files)

    with pytest.raises(MigrationError, match=problem):
        migrate(conn, tmp_path)

    assert conn.execute("SELECT to_regclass('schema_migrations')").fetchone() == (None,)


def test_revis_own_migrations_apply_to_an_empty_database_and_rerun_cleanly(
    conn: psycopg.Connection[Any],
) -> None:
    applied = migrate(conn)
    before = schema(conn)

    assert [m.version for m in applied] == sorted(m.version for m in applied)
    assert migrate(conn) == []
    assert schema(conn) == before


def test_a_migration_failure_names_the_migration_but_not_the_rows(
    conn: psycopg.Connection[Any], tmp_path: Path
) -> None:
    write(
        tmp_path,
        {
            "0001_create_thing.sql": (
                "CREATE TABLE thing (v text);"
                " INSERT INTO thing VALUES ('row-value-42'), ('row-value-42');"
            ),
            "0002_unique.sql": "ALTER TABLE thing ADD CONSTRAINT thing_v UNIQUE (v);",
        },
    )

    with pytest.raises(MigrationError) as refused:
        migrate(conn, tmp_path)

    assert "0002_unique" in str(refused.value)
    assert "row-value-42" not in str(refused.value)

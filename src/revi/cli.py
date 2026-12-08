"""The revi command: `revi api` serves the API, `revi migrate` brings the schema up to date.

Settings are loaded before anything else, so a missing or unsafe setting stops the process
with a readable message and exit status 2.
"""

import argparse
import logging
import sys
from collections.abc import Callable, Sequence
from typing import NamedTuple

import psycopg
import uvicorn

from revi import db
from revi.api import create_app
from revi.config import ConfigError, Settings, load_settings
from revi.logs import configure_logging
from revi.migrations import MigrationError, migrate

log = logging.getLogger("revi.cli")


def _api(settings: Settings) -> int:
    # log_config=None leaves uvicorn's loggers to the JSON handler on the root logger.
    uvicorn.run(
        create_app(settings),
        host=settings.api_host,
        port=settings.api_port,
        log_config=None,
        log_level=settings.log_level.lower(),
    )
    return 0


def _migrate(settings: Settings) -> int:
    try:
        with db.connect(settings.database_url) as conn:
            applied = migrate(conn)
    except (psycopg.Error, MigrationError) as error:
        log.error("migration failed: %s", error)
        return 1
    for migration in applied:
        log.info("applied migration %s", migration.name)
    log.info("database schema is up to date (%d applied now)", len(applied))
    return 0


class Command(NamedTuple):
    help: str
    run: Callable[[Settings], int]


COMMANDS = {
    "api": Command("serve the webhook and dashboard API", _api),
    "migrate": Command("apply the database migrations not yet applied", _migrate),
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="revi", description="Evidence-gated pull request review.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, command in COMMANDS.items():
        commands.add_parser(name, help=command.help)
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    configure_logging(settings.log_level)
    return COMMANDS[args.command].run(settings)

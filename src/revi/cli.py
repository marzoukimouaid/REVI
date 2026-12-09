"""The revi command: `revi api` serves the API, `revi migrate` brings the schema up to date,
`revi llm` asks the configured model one question and records the call, `revi execute` runs a
bundle of tests in Docker against a local clone and prints the results, `revi mine` finds a
benchmark repository's runnable pull requests and writes them to its pairs.json.

Settings are loaded before anything else, so a missing or unsafe setting stops the process
with a readable message and exit status 2.
"""

import argparse
import json
import logging
import sys
from collections.abc import Callable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import NamedTuple

import psycopg
import uvicorn
from pydantic import BaseModel, ValidationError

from revi import db, miner
from revi.api import create_app
from revi.config import ConfigError, Settings, load_settings
from revi.executor import Bundle, DockerExecutor, ExecutionError
from revi.llm import BudgetScope, Endpoint, LLMClient, LLMError, Message, RateLimiter
from revi.logs import configure_logging
from revi.migrations import MigrationError, migrate

log = logging.getLogger("revi.cli")


def _api(settings: Settings, _: argparse.Namespace) -> int:
    # log_config=None leaves uvicorn's loggers to the JSON handler on the root logger.
    uvicorn.run(
        create_app(settings),
        host=settings.api_host,
        port=settings.api_port,
        log_config=None,
        log_level=settings.log_level.lower(),
    )
    return 0


def _migrate(settings: Settings, _: argparse.Namespace) -> int:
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


class Answer(BaseModel):
    answer: str


def _llm(settings: Settings, args: argparse.Namespace) -> int:
    if not settings.llm_model:
        print("REVI cannot call a model.\n  REVI_LLM_MODEL: missing", file=sys.stderr)
        return 2
    endpoint = Endpoint(settings.llm_base_url, settings.llm_model, settings.llm_api_key)
    question: list[Message] = [{"role": "user", "content": args.prompt}]
    try:
        with db.connect(settings.database_url) as conn:
            client = LLMClient(
                conn,
                endpoint,
                limiter=RateLimiter(settings.llm_limits),
                timeout_s=settings.llm_timeout_s,
                replay=args.replay,
            )
            result = client.call(question, Answer, BudgetScope())
    except LLMError as error:
        log.error("llm call failed: %s", error)
        return 1
    except psycopg.Error as error:
        # The primary message only: DETAIL and CONTEXT can quote the recorded call.
        log.error("llm call failed: %s", error.diag.message_primary or type(error).__name__)
        return 1
    print(json.dumps({"answer": result.output.answer, **asdict(result.usage)}))
    return 0


def _llm_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("prompt", help="the question to ask")
    parser.add_argument("--replay", action="store_true", help="answer only from recorded calls")


def _execute(_: Settings, args: argparse.Namespace) -> int:
    try:
        bundle = Bundle.model_validate_json(Path(args.bundle).read_bytes())
    except (OSError, ValidationError) as error:
        print(f"REVI cannot read the bundle.\n{error}", file=sys.stderr)
        return 2
    try:
        executor = DockerExecutor(Path(args.source), args.image)
    except ValueError as error:
        print(f"REVI cannot run the bundle.\n  --image: {error}", file=sys.stderr)
        return 2
    try:
        results = executor.execute(bundle)
    except ExecutionError as error:
        log.error("execution failed: %s", error)
        # The detail is the sandbox's words: JSON-escaped on stdout, never in the logs.
        print(json.dumps({"error": str(error), "detail": error.detail}))
        return 1
    print(results.model_dump_json(indent=2))
    return 0


def _execute_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("bundle", help="the bundle, as a JSON file")
    parser.add_argument("--source", required=True, help="a local git clone of the repository")
    parser.add_argument(
        "--image", required=True, help="the repository's Docker image, by id or digest"
    )


def _mine(settings: Settings, args: argparse.Namespace) -> int:
    if settings.github_token is None:
        print("REVI cannot mine pull requests.\n  REVI_GITHUB_TOKEN: missing", file=sys.stderr)
        return 2
    directory = Path(args.repo)
    try:
        spec = miner.load_spec(directory)
    except miner.MinerError as error:
        print(error, file=sys.stderr)
        return 2
    clone = Path(args.clones).expanduser() / spec.github
    try:
        image = miner.build_image(directory)
        with miner.github_client(settings.github_token.get_secret_value()) as http:
            candidates, listed_out = miner.list_candidates(http, spec)
        remote = f"https://github.com/{spec.github}.git"
        executor = DockerExecutor(clone, image)
        pairs, checked_out = miner.select_pairs(candidates, clone, remote, executor, spec)
    except miner.MinerError as error:
        log.error("mining failed: %s", error)
        return 1
    found = miner.PairsFile(
        repo=spec.github,
        merged_since=spec.merged_since,
        image=image,
        pairs=pairs,
        excluded=sorted(listed_out + checked_out, key=lambda e: e.number, reverse=True),
    )
    (directory / "pairs.json").write_text(found.model_dump_json(indent=2) + "\n")
    # JSON-escaped: titles are the pull request authors' words.
    print(json.dumps([pair.model_dump(mode="json") for pair in pairs], indent=2))
    return 0


def _mine_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("repo", help="the repository's directory, holding repo.toml and Dockerfile")
    parser.add_argument(
        "--clones", default="~/.cache/revi/clones", help="where the repositories are cloned"
    )


class Command(NamedTuple):
    help: str
    run: Callable[[Settings, argparse.Namespace], int]
    arguments: Callable[[argparse.ArgumentParser], None] = lambda _: None


COMMANDS = {
    "api": Command("serve the webhook and dashboard API", _api),
    "migrate": Command("apply the database migrations not yet applied", _migrate),
    "llm": Command("ask the configured model one question, recorded", _llm, _llm_arguments),
    "execute": Command(
        "run a bundle in Docker against a local clone", _execute, _execute_arguments
    ),
    "mine": Command("find a benchmark repository's runnable pull requests", _mine, _mine_arguments),
}


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="revi", description="Evidence-gated pull request review.")
    commands = parser.add_subparsers(dest="command", required=True)
    for name, command in COMMANDS.items():
        command.arguments(commands.add_parser(name, help=command.help))
    args = parser.parse_args(argv)

    try:
        settings = load_settings()
    except ConfigError as error:
        print(error, file=sys.stderr)
        return 2
    configure_logging(settings.log_level)
    return COMMANDS[args.command].run(settings, args)

"""The REVI-Bench pull request miner.

For one repository it lists the recently merged pull requests that qualify, from the GitHub API,
then keeps those whose tests pass 3 times out of 3 at base and at head through an executor.
Each repository is configured by a directory: repo.toml (a `RepoSpec`) and the Dockerfile of its
pinned environment. `revi mine` writes what it found there, as pairs.json (a `PairsFile`).
"""

import logging
import subprocess
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import UTC, date, datetime, time
from itertools import takewhile
from pathlib import Path, PurePosixPath
from typing import Any

import httpx2
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from revi.executor import SHA, Bundle, ExecutionError, Executor, RepoConfig

log = logging.getLogger("revi.miner")

MIN_LINES, MAX_LINES = 10, 300
MAX_PAIRS = 12  # per repository, so that none dominates the results
GITHUB_API = "https://api.github.com"


class MinerError(Exception):
    """Mining stopped. The message is safe to print."""


class RepoSpec(BaseModel):
    """A benchmark repository's configuration: its repo.toml."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    # owner/name. Also the clone's path under the clones directory, so neither part is . or ..
    github: str = Field(pattern=r"^[\w-][\w.-]*/[\w-][\w.-]*$")
    merged_since: date
    source: list[str] = Field(min_length=1)  # path prefixes of the project's own code
    install: str = Field(min_length=1)
    test: str = Field(min_length=1)  # runs the whole suite when no test file is appended
    time_limit_s: int = Field(gt=0)  # for one check: install, then 3 runs at base and at head


@dataclass(frozen=True)
class Candidate:
    """A merged pull request that passed the API filters; its tests are not checked yet."""

    number: int
    title: str
    merged_at: datetime
    base_tip: str  # the base branch's commit as GitHub saw it, not yet the merge base
    head: str
    changed_lines: int


class Pair(BaseModel):
    """A pull request whose tests pass 3 times out of 3 at base and at head."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    number: int
    title: str
    merged_at: datetime
    base: str  # where the pull request branched off its base branch: its diff starts here
    head: str
    changed_lines: int


class Excluded(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    number: int
    reason: str


class PairsFile(BaseModel):
    """pairs.json: what mining found for one repository, in the environment it was checked in."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    repo: str
    merged_since: date
    image: str  # the image id built from the repository's Dockerfile
    pairs: list[Pair]
    excluded: list[Excluded]  # every other pull request merged since then, and why


def load_spec(directory: Path) -> RepoSpec:
    try:
        return RepoSpec.model_validate(tomllib.loads((directory / "repo.toml").read_text()))
    except (OSError, tomllib.TOMLDecodeError, ValidationError) as error:
        raise MinerError(f"REVI cannot read {directory / 'repo.toml'}.\n{error}") from None


def build_image(directory: Path) -> str:
    """Build the repository's environment from its Dockerfile and return the image's id."""
    # Named, because the id an unnamed build prints cannot always be run; without provenance,
    # which is stamped per build, so that an unchanged image keeps its id.
    name = f"revi-bench/{directory.resolve().name.lower()}"
    build = ["docker", "build", "--quiet", "--provenance=false", "--tag", name, str(directory)]
    try:
        # The build's own output goes straight to standard error: it is not for the logs.
        built = subprocess.run(build, stdout=subprocess.DEVNULL).returncode == 0
        inspect = ["docker", "image", "inspect", "--format", "{{.Id}}", name]
        image = subprocess.run(inspect, capture_output=True, text=True).stdout.strip()
    except FileNotFoundError:
        raise MinerError("docker is not installed") from None
    if not built or not image.startswith("sha256:"):
        raise MinerError(f"the image in {directory} does not build")
    return image


def github_client(token: str) -> httpx2.Client:
    return httpx2.Client(
        base_url=GITHUB_API,
        headers={
            "Accept": "application/vnd.github+json",
            "Authorization": f"Bearer {token}",
            "X-GitHub-Api-Version": "2022-11-28",
        },
        timeout=30.0,
    )


class _User(BaseModel):
    type: str


class _Ref(BaseModel):
    sha: str = Field(pattern=SHA)  # only ever a commit id, never a ref or an option to git


class _Pull(BaseModel):
    number: int
    title: str
    merged_at: datetime | None
    updated_at: datetime
    user: _User
    base: _Ref
    head: _Ref


class _File(BaseModel):
    filename: str
    additions: int
    deletions: int


def list_candidates(http: httpx2.Client, spec: RepoSpec) -> tuple[list[Candidate], list[Excluded]]:
    """The pull requests merged since `spec.merged_since` that pass the API filters, newest
    merge first, and every other one merged since then with the reason it was left out."""
    since = datetime.combine(spec.merged_since, time(), tzinfo=UTC)
    candidates: list[Candidate] = []
    excluded: list[Excluded] = []
    listing = {"state": "closed", "sort": "updated", "direction": "desc", "per_page": 100}
    pulls = _pages(http, f"/repos/{spec.github}/pulls", listing, _Pull)
    # A pull request merged since the cut-off was updated since then too.
    pulls = takewhile(lambda pull: pull.updated_at >= since, pulls)
    for pull in pulls:
        if pull.merged_at is None or pull.merged_at < since:
            continue
        if pull.user.type == "Bot":
            excluded.append(Excluded(number=pull.number, reason="authored by a bot"))
            continue
        path = f"/repos/{spec.github}/pulls/{pull.number}/files"
        files = list(_pages(http, path, {"per_page": 100}, _File))
        lines = sum(file.additions + file.deletions for file in files)
        if not any(_is_source(file.filename, spec) for file in files):
            reason = "changes no Python source"
        elif not MIN_LINES <= lines <= MAX_LINES:
            reason = f"{lines} changed lines, outside {MIN_LINES} to {MAX_LINES}"
        else:
            candidates.append(
                Candidate(
                    pull.number, pull.title, pull.merged_at, pull.base.sha, pull.head.sha, lines
                )
            )
            continue
        excluded.append(Excluded(number=pull.number, reason=reason))
    candidates.sort(key=lambda candidate: candidate.merged_at, reverse=True)
    return candidates, excluded


def select_pairs(
    candidates: list[Candidate], clone: Path, remote: str, executor: Executor, spec: RepoSpec
) -> tuple[list[Pair], list[Excluded]]:
    """Check each candidate's tests at base and at head, in order, until MAX_PAIRS pass 3 times
    out of 3. `clone` is a local clone of `remote`, made or brought up to date here, and the one
    `executor` runs bundles against."""
    _sync(clone, remote)
    pairs: list[Pair] = []
    excluded: list[Excluded] = []
    for candidate in candidates:
        if len(pairs) == MAX_PAIRS:
            reason = f"not checked: {MAX_PAIRS} pairs were already found"
            excluded.append(Excluded(number=candidate.number, reason=reason))
            continue
        base = _merge_base(clone, candidate)
        if base is None:
            excluded.append(
                Excluded(number=candidate.number, reason="its commits cannot be fetched")
            )
            continue
        bundle = Bundle(
            repo=spec.github,
            base=base,
            head=candidate.head,
            tests={},
            config=RepoConfig(install=spec.install, test=spec.test),
            time_limit_s=spec.time_limit_s,
        )
        log.info("checking pull request %d", candidate.number)
        try:
            results = executor.execute(bundle)
        except ExecutionError as error:
            # The reason only: the detail is the sandbox's words.
            excluded.append(Excluded(number=candidate.number, reason=f"tests did not run: {error}"))
            continue
        outcomes = {
            "base": [repeat.outcome for repeat in results.base],
            "head": [repeat.outcome for repeat in results.head],
        }
        if any(outcome != "passed" for side in outcomes.values() for outcome in side):
            reason = "tests do not pass 3 of 3: " + ", ".join(
                f"{side} {' '.join(runs)}" for side, runs in outcomes.items()
            )
            excluded.append(Excluded(number=candidate.number, reason=reason))
            continue
        pairs.append(
            Pair(
                number=candidate.number,
                title=candidate.title,
                merged_at=candidate.merged_at,
                base=base,
                head=candidate.head,
                changed_lines=candidate.changed_lines,
            )
        )
    return pairs, excluded


def _sync(clone: Path, remote: str) -> None:
    try:
        if (clone / ".git").exists():
            _git(clone, "fetch", "--quiet", "origin")
        else:
            _git(None, "clone", "--quiet", "--no-checkout", "--", remote, str(clone))
    except subprocess.CalledProcessError:
        raise MinerError(f"REVI cannot clone or update {remote} in {clone}") from None


def _merge_base(clone: Path, candidate: Candidate) -> str | None:
    """Fetch the pull request's head, kept under its own ref, and find where it branched off.
    None if either commit is missing."""
    ref = f"refs/pull/{candidate.number}/head"
    try:
        _git(clone, "fetch", "--quiet", "origin", f"+{ref}:{ref}")
        return _git(clone, "merge-base", candidate.base_tip, candidate.head)
    except subprocess.CalledProcessError:
        return None


def _git(repo: Path | None, *args: str) -> str:
    where = [] if repo is None else ["-C", str(repo)]
    done = subprocess.run(["git", *where, *args], capture_output=True, text=True, check=True)
    return done.stdout.strip()


def _pages[T: BaseModel](
    http: httpx2.Client, path: str, params: dict[str, Any] | None, model: type[T]
) -> Iterator[T]:
    """The items of a paged GitHub listing, requesting each page only when it is reached."""
    url: str | None = path
    while url is not None:
        try:
            response = http.get(url, params=params)
        except httpx2.HTTPError:
            raise MinerError("REVI cannot reach GitHub") from None
        if response.status_code != 200:
            raise MinerError(f"GitHub answered HTTP {response.status_code} for {path}")
        try:
            items = [model.model_validate(item) for item in response.json()]
        except ValueError:  # not JSON, or not the expected schema
            raise MinerError(f"GitHub's answer for {path} does not match the schema") from None
        yield from items
        params = None  # the next page's link carries them; even {} would drop its query
        url = response.links.get("next", {}).get("url")
        # The client sends the token with every request: only ever to GitHub's API.
        if url is not None and _origin(httpx2.URL(url)) != _origin(http.base_url):
            raise MinerError(f"GitHub linked the next page of {path} to another host")


def _origin(url: httpx2.URL) -> tuple[str, str, int | None]:
    return url.scheme, url.host, url.port


def _is_source(path: str, spec: RepoSpec) -> bool:
    """A .py file of the project's own code: under a source prefix, and not a test module."""
    parts = PurePosixPath(path).parts
    name = parts[-1]
    is_test = (
        {"test", "tests"} & set(parts[:-1])
        or name.startswith("test_")
        or name.endswith("_test.py")
        or name == "conftest.py"
    )
    return name.endswith(".py") and path.startswith(tuple(spec.source)) and not is_test

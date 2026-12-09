"""The pull request miner: listing qualifying pull requests from the GitHub API (a fake one),
and checking their tests at base and at head (a real git remote, a scripted executor).
"""

import subprocess
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any, Literal
from urllib.parse import parse_qs

import httpx2
import pytest

from conftest import FixtureRepo
from revi.executor import Bundle, ExecutionError, Repeat, RepoConfig, Results
from revi.miner import (
    Candidate,
    Excluded,
    MinerError,
    Pair,
    RepoSpec,
    list_candidates,
    select_pairs,
)

SPEC = RepoSpec(
    github="owner/lib",
    merged_since=date(2026, 6, 1),
    source=["src/lib/"],
    install="true",
    test="python -m pytest",
    time_limit_s=300,
)
SOURCE = {"filename": "src/lib/core.py", "status": "modified", "additions": 20, "deletions": 5}


def pull(
    number: int, *, merged: str | None = "2026-07-01T12:00:00Z", **changes: Any
) -> dict[str, Any]:
    return {
        "number": number,
        "title": f"change {number}",
        "merged_at": merged,
        "updated_at": merged or "2026-07-01T12:00:00Z",
        "user": {"login": "someone", "type": "User"},
        "base": {"sha": "b" * 40},
        "head": {"sha": f"{number:040x}"},
        **changes,
    }


class FakeGitHub:
    """GitHub's REST API for one repository: the pull request list in pages, and each pull
    request's changed files."""

    def __init__(self, pages: list[list[dict[str, Any]]], files: dict[int, list[dict[str, Any]]]):
        self.pages = pages
        self.files = files
        self.requests: list[httpx2.Request] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        path = request.url.path
        if path == "/repos/owner/lib/pulls":
            page = int(parse_qs(request.url.query.decode()).get("page", ["1"])[0])
            links: dict[str, str] = {}
            if page < len(self.pages):
                next_url = request.url.copy_merge_params({"page": page + 1})
                links["Link"] = f'<{next_url}>; rel="next"'
            return httpx2.Response(200, json=self.pages[page - 1], headers=links)
        number = int(path.removeprefix("/repos/owner/lib/pulls/").removesuffix("/files"))
        return httpx2.Response(200, json=self.files[number])


def client(github: FakeGitHub) -> httpx2.Client:
    return httpx2.Client(
        base_url="https://api.github.com",
        headers={"Authorization": "Bearer secret-token"},
        transport=httpx2.MockTransport(github.handle),
    )


def test_a_merged_pull_request_that_changes_python_source_is_a_candidate() -> None:
    github = FakeGitHub([[pull(7)]], {7: [SOURCE]})

    candidates, excluded = list_candidates(client(github), SPEC)

    assert [(c.number, c.title, c.head, c.changed_lines) for c in candidates] == [
        (7, "change 7", f"{7:040x}", 25)
    ]
    assert candidates[0].base_tip == "b" * 40
    assert excluded == []


def file(filename: str, lines: int = 25) -> dict[str, Any]:
    return {"filename": filename, "status": "modified", "additions": lines, "deletions": 0}


@pytest.mark.parametrize(
    ("changes", "files", "reason"),
    [
        ({"user": {"login": "bot[bot]", "type": "Bot"}}, [SOURCE], "authored by a bot"),
        ({}, [file("docs/index.rst"), file("docs/conf.py")], "changes no Python source"),
        (
            {},
            [file(".github/workflows/ci.yml"), file("pyproject.toml")],
            "changes no Python source",
        ),
        (
            {},
            [file("src/lib/tests/test_core.py"), file("src/lib/conftest.py")],
            "changes no Python source",
        ),
        (
            {},
            [file("src/lib/test_core.py"), file("src/lib/core_test.py")],
            "changes no Python source",
        ),
        ({}, [file("src/lib/data.json"), file("src/lib/core.pyi")], "changes no Python source"),
        ({}, [file("src/lib/core.py", 9)], "9 changed lines, outside 10 to 300"),
        (
            {},
            [file("src/lib/core.py", 200), file("README.md", 101)],
            "301 changed lines, outside 10 to 300",
        ),
    ],
)
def test_a_pull_request_outside_the_filters_is_excluded_with_its_reason(
    changes: dict[str, Any], files: list[dict[str, Any]], reason: str
) -> None:
    github = FakeGitHub([[pull(7, **changes)]], {7: files})

    candidates, excluded = list_candidates(client(github), SPEC)

    assert candidates == []
    assert excluded == [Excluded(number=7, reason=reason)]


@pytest.mark.parametrize("lines", [10, 300])
def test_the_size_limits_are_inclusive(lines: int) -> None:
    github = FakeGitHub([[pull(7)]], {7: [file("src/lib/core.py", lines)]})

    candidates, _ = list_candidates(client(github), SPEC)

    assert [c.changed_lines for c in candidates] == [lines]


def test_a_closed_pull_request_that_was_never_merged_is_not_listed() -> None:
    github = FakeGitHub([[pull(7, merged=None)]], {})

    assert list_candidates(client(github), SPEC) == ([], [])


def test_listing_follows_pages_until_pull_requests_predate_the_cut_off() -> None:
    # Pages come most recently updated first, so the first pull request updated before the
    # cut-off ends the listing: page 3 is never requested.
    github = FakeGitHub(
        [
            [pull(9, merged="2026-08-01T00:00:00Z"), pull(8, merged="2026-09-01T00:00:00Z")],
            [
                # Updated after the cut-off, but merged before it: not recent.
                pull(5, merged="2026-05-31T23:59:59Z", updated_at="2026-07-01T00:00:00Z"),
                pull(7, merged="2026-06-01T00:00:00Z"),
                pull(6, merged="2026-05-01T00:00:00Z"),
            ],
            [pull(4, merged="2026-07-01T00:00:00Z")],
        ],
        {n: [SOURCE] for n in (6, 7, 8, 9)},
    )

    candidates, excluded = list_candidates(client(github), SPEC)

    assert [c.number for c in candidates] == [8, 9, 7]  # newest merge first
    assert excluded == []
    assert len([r for r in github.requests if r.url.path.endswith("/pulls")]) == 2


def test_a_next_page_on_another_host_is_refused_before_the_token_is_sent() -> None:
    class Redirecting(FakeGitHub):
        def handle(self, request: httpx2.Request) -> httpx2.Response:
            self.requests.append(request)
            links = {"Link": '<https://evil.example/pulls?page=2>; rel="next"'}
            return httpx2.Response(200, json=[], headers=links)

    github = Redirecting([], {})

    with pytest.raises(MinerError, match="another host"):
        list_candidates(client(github), SPEC)

    assert {r.url.host for r in github.requests} == {"api.github.com"}


@pytest.mark.parametrize(
    "reply",
    [
        httpx2.Response(403, json={"message": "API rate limit exceeded"}),
        httpx2.Response(200, text="<html>not json</html>"),
        httpx2.Response(200, json=[{"number": "not a pull request"}]),
    ],
)
def test_an_unusable_answer_from_github_stops_mining_with_a_clear_message(
    reply: httpx2.Response,
) -> None:
    http = httpx2.Client(
        base_url="https://api.github.com", transport=httpx2.MockTransport(lambda _: reply)
    )

    with pytest.raises(MinerError, match="GitHub"):
        list_candidates(http, SPEC)


def test_an_unreachable_github_stops_mining_with_a_clear_message() -> None:
    def refuse(request: httpx2.Request) -> httpx2.Response:
        raise httpx2.ConnectError("refused", request=request)

    http = httpx2.Client(base_url="https://api.github.com", transport=httpx2.MockTransport(refuse))

    with pytest.raises(MinerError, match="cannot reach GitHub"):
        list_candidates(http, SPEC)


# The stability check.

Outcome = Literal["passed", "failed", "error"]
PASSING: dict[str, list[Outcome]] = {"base": ["passed"] * 3, "head": ["passed"] * 3}
MERGED = datetime(2026, 7, 1, tzinfo=UTC)


class ScriptedExecutor:
    """Answers every bundle with the same outcomes, or the same error, and keeps the bundles."""

    def __init__(
        self, outcomes: dict[str, list[Outcome]] = PASSING, error: ExecutionError | None = None
    ) -> None:
        self.outcomes = outcomes
        self.error = error
        self.bundles: list[Bundle] = []

    def execute(self, bundle: Bundle) -> Results:
        self.bundles.append(bundle)
        if self.error is not None:
            raise self.error

        def side(outcomes: list[Outcome]) -> list[Repeat]:
            return [Repeat(outcome=o, exception=None, frame=None, output="") for o in outcomes]

        return Results(base=side(self.outcomes["base"]), head=side(self.outcomes["head"]))


def git(repo: Path, *args: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo), *args], capture_output=True, text=True, check=True
    )
    return done.stdout.strip()


class Remote:
    """A repository standing in for GitHub's: a pull request branched from main at `fork`,
    with its head at `head` under refs/pull/7/head, and main moved on to `tip` since."""

    def __init__(self, repo: FixtureRepo) -> None:
        self.repo = repo
        self.path = repo.path
        self.fork = repo.commit({"lib.py": "x = 1\n"})
        self.head = repo.commit({"lib.py": "x = 2\n"})
        git(self.path, "update-ref", "refs/pull/7/head", self.head)
        git(self.path, "reset", "-q", "--hard", self.fork)
        self.tip = repo.commit({"other.py": "y = 1\n"})

    def candidate(self, number: int = 7) -> Candidate:
        return Candidate(number, f"change {number}", MERGED, self.tip, self.head, 25)


@pytest.fixture
def remote(fixture_repo: FixtureRepo) -> Remote:
    return Remote(fixture_repo)


def test_a_pull_request_whose_tests_pass_3_of_3_on_both_sides_is_a_pair(
    remote: Remote, tmp_path: Path
) -> None:
    executor = ScriptedExecutor()

    pairs, excluded = select_pairs(
        [remote.candidate()], tmp_path / "clone", str(remote.path), executor, SPEC
    )

    # The base is where the pull request branched off, not where main has got to since.
    assert pairs == [
        Pair(
            number=7,
            title="change 7",
            merged_at=MERGED,
            base=remote.fork,
            head=remote.head,
            changed_lines=25,
        )
    ]
    assert excluded == []
    [bundle] = executor.bundles
    assert (bundle.repo, bundle.base, bundle.head) == ("owner/lib", remote.fork, remote.head)
    assert (bundle.tests, bundle.repeats, bundle.time_limit_s) == ({}, 3, 300)
    assert bundle.config == RepoConfig(install="true", test="python -m pytest")


@pytest.mark.parametrize(
    ("executor", "reason"),
    [
        (
            ScriptedExecutor({"base": ["passed", "failed", "passed"], "head": ["passed"] * 3}),
            "tests do not pass 3 of 3: base passed failed passed, head passed passed passed",
        ),
        (
            ScriptedExecutor({"base": ["passed"] * 3, "head": ["error"] * 3}),
            "tests do not pass 3 of 3: base passed passed passed, head error error error",
        ),
        (
            ScriptedExecutor(error=ExecutionError("dependency install failed", detail="pip: …")),
            "tests did not run: dependency install failed",
        ),
    ],
)
def test_a_pull_request_whose_tests_fail_or_do_not_run_is_excluded_with_its_reason(
    remote: Remote, tmp_path: Path, executor: ScriptedExecutor, reason: str
) -> None:
    pairs, excluded = select_pairs(
        [remote.candidate()], tmp_path / "clone", str(remote.path), executor, SPEC
    )

    assert pairs == []
    assert excluded == [Excluded(number=7, reason=reason)]


def test_a_pull_request_whose_head_cannot_be_fetched_is_excluded_and_mining_goes_on(
    remote: Remote, tmp_path: Path
) -> None:
    gone = Candidate(8, "change 8", MERGED, remote.tip, "8" * 40, 25)  # no refs/pull/8/head

    pairs, excluded = select_pairs(
        [gone, remote.candidate()], tmp_path / "clone", str(remote.path), ScriptedExecutor(), SPEC
    )

    assert [pair.number for pair in pairs] == [7]
    assert excluded == [Excluded(number=8, reason="its commits cannot be fetched")]


def test_checking_stops_at_12_pairs_and_the_rest_are_listed_as_not_checked(
    remote: Remote, tmp_path: Path
) -> None:
    for number in range(1, 15):
        git(remote.path, "update-ref", f"refs/pull/{number}/head", remote.head)
    executor = ScriptedExecutor()

    pairs, excluded = select_pairs(
        [remote.candidate(n) for n in range(1, 15)],
        tmp_path / "clone",
        str(remote.path),
        executor,
        SPEC,
    )

    assert [pair.number for pair in pairs] == list(range(1, 13))
    assert excluded == [
        Excluded(number=n, reason="not checked: 12 pairs were already found") for n in (13, 14)
    ]
    assert len(executor.bundles) == 12


def test_an_existing_clone_is_brought_up_to_date(remote: Remote, tmp_path: Path) -> None:
    clone = tmp_path / "clone"
    select_pairs([remote.candidate()], clone, str(remote.path), ScriptedExecutor(), SPEC)
    newer_tip = remote.repo.commit({"other.py": "y = 2\n"})
    later = Candidate(7, "change 7", MERGED, newer_tip, remote.head, 25)

    pairs, excluded = select_pairs([later], clone, str(remote.path), ScriptedExecutor(), SPEC)

    assert ([pair.base for pair in pairs], excluded) == ([remote.fork], [])

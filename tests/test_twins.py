"""REVI-Bench twins: building a buggy twin as a commit on the pull request's head, validating it
(a scripted executor, and real Docker on a fixture repository, marked slow), the mutation
fallback, reading Claude's proposal, and the owner's review.
"""

import subprocess
from datetime import UTC, date, datetime

import pytest

from conftest import FixtureRepo
from revi.executor import Bundle, ExecutionError, Repeat, Results
from revi.miner import Pair, RepoSpec
from revi.twins import (
    ORACLE_PATH,
    Edit,
    Twin,
    TwinError,
    build_twin,
    mutants,
    parse_proposal,
    review,
    validate,
)

SPEC = RepoSpec(
    github="owner/calc",
    merged_since=date(2026, 6, 1),
    source=["calc.py"],
    install="true",  # the sandbox image has pytest
    test="python -m pytest -q",
    time_limit_s=300,
)
CALC = "def divide(a, b):\n    return a / b\n"
MEAN = "\n\ndef mean(values):\n    return sum(values) / len(values)\n"
TESTS = "from calc import divide\n\n\ndef test_divide():\n    assert divide(6, 3) == 2\n"
MEAN_TEST = "\n\ndef test_mean():\n    from calc import mean\n\n    assert mean([1, 2, 3]) == 2\n"
MEAN_LINE = "    return sum(values) / len(values)\n"
FLOOR = Edit(file="calc.py", old=MEAN_LINE, new="    return sum(values) // len(values)\n")
HALF = "from calc import mean\n\n\ndef test_mean_of_two():\n    assert mean([1, 2]) == 1.5\n"


def make_pair(repo: FixtureRepo) -> Pair:
    """A pull request that adds `mean` and its test to a small calculator."""
    base = repo.commit({"calc.py": CALC, "tests/test_calc.py": TESTS})
    head = repo.commit({"calc.py": CALC + MEAN, "tests/test_calc.py": TESTS + MEAN_TEST})
    merged = datetime(2026, 7, 1, tzinfo=UTC)
    return Pair(number=7, title="add mean", merged_at=merged, base=base, head=head, changed_lines=9)


def show(repo: FixtureRepo, sha: str, path: str) -> str:
    done = subprocess.run(
        ["git", "-C", str(repo.path), "show", f"{sha}:{path}"], capture_output=True, check=True
    )
    return done.stdout.decode()


def test_a_twin_is_the_head_commit_with_the_bug_injected(fixture_repo: FixtureRepo) -> None:
    pair = make_pair(fixture_repo)

    sha, lines = build_twin(fixture_repo.path, SPEC, pair, "7-1", FLOOR)

    assert show(fixture_repo, sha, "calc.py") == CALC + MEAN.replace(" / ", " // ")
    assert show(fixture_repo, sha, "tests/test_calc.py") == TESTS + MEAN_TEST
    assert lines == [6]  # in the buggy twin, where REVI's comment must point
    parent = ["git", "-C", str(fixture_repo.path), "rev-parse", f"{sha}^"]
    assert subprocess.run(parent, capture_output=True, text=True).stdout.strip() == pair.head


def test_the_same_bug_on_the_same_pull_request_is_the_same_commit(
    fixture_repo: FixtureRepo,
) -> None:
    pair = make_pair(fixture_repo)

    first, _ = build_twin(fixture_repo.path, SPEC, pair, "7-1", FLOOR)
    second, _ = build_twin(fixture_repo.path, SPEC, pair, "7-2", FLOOR)

    assert first == second


def test_a_twins_commit_reads_like_the_pull_requests_own(fixture_repo: FixtureRepo) -> None:
    pair = make_pair(fixture_repo)

    sha, _ = build_twin(fixture_repo.path, SPEC, pair, "7-1", FLOOR)

    fields = ["git", "-C", str(fixture_repo.path), "show", "-s", "--format=%an %ae %aI %cI %B"]
    described = [subprocess.run([*fields, c], capture_output=True).stdout for c in (pair.head, sha)]
    assert described[0] == described[1]


@pytest.mark.parametrize(
    ("edit", "reason"),
    [
        (Edit(file="calc.py", old="    return a / b\n", new="    return a // b\n"), "adds"),
        (Edit(file="calc.py", old="return", new="yield"), "2 times"),
        (Edit(file="calc.py", old="missing\n", new="x\n"), "0 times"),
        (Edit(file="tests/test_calc.py", old="== 2\n", new="== 3\n"), "source"),
        (Edit(file="nowhere.py", old="x", new="y"), "source"),
        (Edit(file="calc.py", old=MEAN_LINE, new=MEAN_LINE), "changes nothing"),
    ],
)
def test_a_bug_outside_the_pull_requests_source_lines_is_refused(
    fixture_repo: FixtureRepo, edit: Edit, reason: str
) -> None:
    pair = make_pair(fixture_repo)

    with pytest.raises(TwinError, match=reason):
        build_twin(fixture_repo.path, SPEC, pair, "7-1", edit)


Outcome = str


class ScriptedExecutor:
    """Answers each bundle with the next scripted outcomes, clean side then buggy side."""

    def __init__(self, *runs: tuple[list[Outcome], list[Outcome]] | ExecutionError) -> None:
        self.runs = list(runs)
        self.bundles: list[Bundle] = []

    def execute(self, bundle: Bundle) -> Results:
        self.bundles.append(bundle)
        run = self.runs.pop(0)
        if isinstance(run, ExecutionError):
            raise run
        clean, buggy = run
        return Results(base=[repeat(o) for o in clean], head=[repeat(o) for o in buggy])


def repeat(outcome: Outcome) -> Repeat:
    return Repeat.model_validate(
        {"outcome": outcome, "exception": None, "frame": None, "output": ""}
    )


PASS, FAIL = ["passed"] * 3, ["failed"] * 3
CLEAN, BUGGY = "c" * 40, "b" * 40


@pytest.mark.parametrize(
    ("runs", "reason"),
    [
        ([(PASS, FAIL), (PASS, PASS)], None),
        ([(PASS, FAIL), (PASS, FAIL)], "the existing tests catch the bug"),
        ([(PASS, PASS)], "the oracle passes on the buggy twin"),
        ([(PASS, ["failed", "passed", "failed"])], "vary across repeats"),
        ([(["failed", "passed", "passed"], FAIL)], "vary across repeats"),
        ([(FAIL, FAIL)], "does not pass on the clean twin"),
        ([(PASS, ["error"] * 3)], "does not run on the buggy twin"),
        ([(PASS, FAIL), (PASS, ["passed", "failed", "passed"])], "vary across repeats"),
        ([ExecutionError("dependency install failed")], "dependency install failed"),
    ],
)
def test_the_validator_keeps_a_twin_only_the_oracle_alone_tells_apart(
    runs: list[tuple[list[Outcome], list[Outcome]] | ExecutionError], reason: str | None
) -> None:
    executor = ScriptedExecutor(*runs)

    found = validate(executor, SPEC, CLEAN, BUGGY, HALF)

    if reason is None:
        assert found is None
    else:
        assert found is not None and reason in found
    oracle_run = executor.bundles[0]
    assert (oracle_run.base, oracle_run.head) == (CLEAN, BUGGY)
    assert oracle_run.tests == {ORACLE_PATH: HALF}
    assert all(bundle.tests == {} for bundle in executor.bundles[1:])  # the whole suite


def test_mutants_change_only_the_source_lines_the_pull_request_adds(
    fixture_repo: FixtureRepo,
) -> None:
    base = fixture_repo.commit({"calc.py": CALC, "tests/test_calc.py": TESTS})
    added = "    return x > 0 and True\n"
    test_positive = "\n\ndef test_positive():\n    assert 1 == 1\n"
    head = fixture_repo.commit(
        {
            "calc.py": CALC + "\n\ndef positive(x):\n" + added,
            "tests/test_calc.py": TESTS + test_positive,
        }
    )
    merged = datetime(2026, 7, 1, tzinfo=UTC)
    pair = Pair(number=8, title="positive", merged_at=merged, base=base, head=head, changed_lines=6)

    found = mutants(fixture_repo.path, SPEC, pair)

    assert found == [
        Edit(file="calc.py", old=added, new="    return x >= 0 and True\n"),
        Edit(file="calc.py", old=added, new="    return x > 0 or True\n"),
        Edit(file="calc.py", old=added, new="    return x > 0 and False\n"),
    ]


PROPOSAL = {
    "bug_type": "regression",
    "summary": "mean floors its result",
    "edit": FLOOR.model_dump(),
    "oracle": HALF,
}


def test_a_proposal_is_read_from_claudes_answer_even_inside_a_code_fence() -> None:
    import json

    answer = f"Here is the bug.\n```json\n{json.dumps(PROPOSAL)}\n```\n"

    proposal = parse_proposal(answer)

    assert (proposal.bug_type, proposal.edit, proposal.oracle) == ("regression", FLOOR, HALF)


@pytest.mark.parametrize(
    "answer",
    [
        "I cannot find a bug.",
        '{"bug_type": "typo", "summary": "s", "edit": {"file": "a.py", "old": "x", "new": "y"},'
        ' "oracle": "def test_x(): pass"}',
        '{"bug_type": "crash", "summary": "s", "edit": {"file": "../a.py", "old": "x", "new": "y"},'
        ' "oracle": "def test_x(): pass"}',
    ],
)
def test_an_answer_outside_the_schema_is_refused(answer: str) -> None:
    with pytest.raises(TwinError, match="schema"):
        parse_proposal(answer)


def test_a_twin_never_carries_its_oracle() -> None:
    assert not {"oracle", "test"} & set(Twin.model_fields)


def twin(twin_id: str, status: str) -> Twin:
    return Twin.model_validate(
        {
            "id": twin_id,
            "pair": 7,
            "source": "claude",
            "bug_type": "regression",
            "summary": "mean floors its result",
            "edit": FLOOR.model_dump(),
            "sha": BUGGY,
            "lines": [6],
            "status": status,
            "reason": None,
        }
    )


def test_the_owner_accepts_or_rejects_each_validated_twin(
    capsys: pytest.CaptureFixture[str],
) -> None:
    twins = [twin("7-1", "validated"), twin("7-2", "invalid"), twin("7-3", "validated")]
    answers = iter(["maybe", "a", "r"])
    saved: list[list[Twin]] = []

    reviewed = review(twins, {"7-1": HALF}, lambda _: next(answers), saved.append)

    assert [t.status for t in reviewed] == ["accepted", "invalid", "rejected"]
    assert reviewed[2].reason == "rejected by hand"
    assert len(saved) == 2 and saved[-1] == reviewed  # saved after each answer
    shown = capsys.readouterr().out
    assert "-    return sum(values) / len(values)" in shown
    assert "+    return sum(values) // len(values)" in shown
    assert "assert mean([1, 2]) == 1.5" in shown and "regression" in shown


def test_a_skipped_twin_stays_validated() -> None:
    reviewed = review([twin("7-1", "validated")], {}, lambda _: "s", lambda _: None)

    assert reviewed[0].status == "validated"


@pytest.mark.slow
@pytest.mark.parametrize(
    ("edit", "oracle", "reason"),
    [
        (FLOOR, HALF, None),
        (
            Edit(file="calc.py", old=MEAN_LINE, new="    return sum(values) / (len(values) + 1)\n"),
            HALF,
            "the existing tests catch the bug",
        ),
        (
            FLOOR,
            "from calc import mean\n\n\ndef test_mean_of_evens():\n    assert mean([2, 4]) == 3\n",
            "the oracle passes on the buggy twin",
        ),
        (
            FLOOR,
            # Fails on the first repeat of each side only: the marker outlives the repeat.
            "from pathlib import Path\n\n\ndef test_flaky():\n"
            "    marker = Path(__file__).with_suffix('.ran')\n"
            "    first = not marker.exists()\n"
            "    marker.touch()\n"
            "    assert not first\n",
            "vary across repeats",
        ),
    ],
    ids=["accepted", "caught-by-existing-tests", "oracle-passes-on-buggy", "flaky"],
)
def test_twin_validation_on_a_fixture_repository(
    fixture_repo: FixtureRepo, sandbox_image: str, edit: Edit, oracle: str, reason: str | None
) -> None:
    from revi.executor import DockerExecutor

    pair = make_pair(fixture_repo)
    buggy, _ = build_twin(fixture_repo.path, SPEC, pair, "7-1", edit)

    found = validate(
        DockerExecutor(fixture_repo.path, sandbox_image), SPEC, pair.head, buggy, oracle
    )

    if reason is None:
        assert found is None
    else:
        assert found is not None and reason in found


def test_claude_sees_the_diff_and_the_changed_source_but_never_a_test_file(
    fixture_repo: FixtureRepo,
) -> None:
    from revi.twins import prompt_for

    pair = make_pair(fixture_repo)

    prompt = prompt_for(fixture_repo.path, SPEC, pair, FLOOR)

    assert "+    return sum(values) / len(values)" in prompt  # the diff
    assert f"--- calc.py (at the pull request's head)\n{CALC + MEAN}" in prompt
    assert "--- tests/test_calc.py (at" not in prompt
    assert '"bug_type": "crash" | "regression" | "logic"' in prompt
    assert FLOOR.model_dump_json(indent=2) in prompt  # the mutant to copy

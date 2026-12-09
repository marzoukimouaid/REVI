"""The local Docker executor, run against real Docker and a fixture repository (marked slow),
plus the strict results schema both executor backends share.
"""

import json
import subprocess
import time
from typing import Any

import pytest
from pydantic import ValidationError

from conftest import FixtureRepo
from revi.executor import (
    MAX_RESULTS_BYTES,
    Bundle,
    DockerExecutor,
    ExecutionError,
    ExecutionTimeout,
    Frame,
    RepoConfig,
    parse_results,
)

NO_INSTALL = "true"  # the sandbox image has pytest
CALC = "def divide(a, b):\n    return a / b\n"


def bundle(base: str, head: str, tests: dict[str, str], **overrides: object) -> Bundle:
    fields: dict[str, object] = {
        "repo": "owner/calc",
        "base": base,
        "head": head,
        "tests": tests,
        "config": RepoConfig(install=NO_INSTALL, test="python -m pytest"),
        "time_limit_s": 300,
        **overrides,
    }
    return Bundle.model_validate(fields)


@pytest.mark.slow
def test_a_test_that_passes_passes_on_both_sides_every_repeat(
    fixture_repo: FixtureRepo, sandbox_image: str
) -> None:
    base = fixture_repo.commit({"calc.py": CALC})
    head = fixture_repo.commit({"README": "calc\n"})
    test = "from calc import divide\n\ndef test_divide():\n    assert divide(6, 3) == 2\n"

    results = DockerExecutor(fixture_repo.path, sandbox_image).execute(
        bundle(base, head, {"test_revi.py": test})
    )

    assert [repeat.outcome for repeat in results.base] == ["passed"] * 3
    assert [repeat.outcome for repeat in results.head] == ["passed"] * 3
    assert results.head[0].exception is None
    assert results.head[0].frame is None


STDLIB_RAISES = "import json\n\ndef divide(a, b):\n    return json.loads(a) / b\n"
CALC_RAISES = (
    "def divide(a, b):\n"
    "    if b == 3:\n"
    "        raise ValueError(\n"
    '            "no threes"\n'
    "        )\n"
    "    return a / b\n"
)
LAZY_IMPORT = "def divide(a, b):\n    from json import nope\n    return a / b\n"


@pytest.mark.slow
@pytest.mark.parametrize(
    ("head_calc", "exception", "frame"),
    [
        # json.loads(6) raises from a `raise` in the standard library, called from calc.py:4.
        (STDLIB_RAISES, "TypeError", Frame(file="calc.py", line=4, is_raise=False)),
        (CALC_RAISES, "ValueError", Frame(file="calc.py", line=3, is_raise=True)),
        # The pull request's own code fails to import: a crash, not a broken test.
        (LAZY_IMPORT, "ImportError", Frame(file="calc.py", line=2, is_raise=False)),
        # Only the test's own lines are in the traceback, and they are not the repository's.
        ("def divide(a, b):\n    return a * b\n", "AssertionError", None),
    ],
    ids=["called", "raised", "lazy-import", "asserted"],
)
def test_a_failure_on_head_names_the_exception_and_the_innermost_repository_frame(
    fixture_repo: FixtureRepo,
    sandbox_image: str,
    head_calc: str,
    exception: str,
    frame: Frame | None,
) -> None:
    base = fixture_repo.commit({"calc.py": CALC})
    head = fixture_repo.commit({"calc.py": head_calc})
    test = "from calc import divide\n\ndef test_divide():\n    assert divide(6, 3) == 2\n"

    results = DockerExecutor(fixture_repo.path, sandbox_image).execute(
        bundle(base, head, {"tests/test_revi.py": test}, repeats=1)
    )

    [on_base], [on_head] = results.base, results.head
    assert on_base.outcome == "passed"
    assert on_head.outcome == "failed"
    assert on_head.exception == exception
    assert on_head.frame == frame
    assert exception in on_head.output


BROKEN_FIXTURE = (
    "import pytest\n\n"
    "@pytest.fixture\ndef numbers():\n    raise RuntimeError('broken')\n\n"
    "def test_divide(numbers):\n    assert True\n"
)


@pytest.mark.slow
@pytest.mark.parametrize(
    ("test", "exception"),
    [
        (
            "from calc import multiply\n\ndef test_multiply():\n    assert multiply(2, 3) == 6\n",
            "ImportError",
        ),
        (
            "def test_multiply():\n    from calc import multiply\n    assert multiply(2, 3) == 6\n",
            "ImportError",
        ),
        (BROKEN_FIXTURE, "RuntimeError"),
    ],
    ids=["import-at-collection", "import-in-test", "broken-fixture"],
)
def test_a_test_that_cannot_reach_the_code_is_an_error_not_a_failure(
    fixture_repo: FixtureRepo, sandbox_image: str, test: str, exception: str
) -> None:
    base = fixture_repo.commit({"calc.py": CALC})
    head = fixture_repo.commit({"README": "calc\n"})

    results = DockerExecutor(fixture_repo.path, sandbox_image).execute(
        bundle(base, head, {"test_revi.py": test}, repeats=1)
    )

    assert [repeat.outcome for repeat in results.base + results.head] == ["error", "error"]
    assert results.head[0].exception == exception


@pytest.mark.slow
def test_a_test_file_never_replaces_the_repository_code(
    fixture_repo: FixtureRepo, sandbox_image: str
) -> None:
    base = fixture_repo.commit({"calc.py": CALC})
    head = fixture_repo.commit({"README": "calc\n"})
    planted = "def divide(a, b):\n    return 1 / 0\n\ndef test_divide():\n    divide(6, 3)\n"

    results = DockerExecutor(fixture_repo.path, sandbox_image).execute(
        bundle(base, head, {"calc.py": planted}, repeats=1)
    )

    assert [repeat.outcome for repeat in results.base + results.head] == ["error", "error"]
    assert "File exists" in results.head[0].output


@pytest.mark.slow
def test_dependencies_install_with_the_network_and_tests_run_without_it(
    fixture_repo: FixtureRepo, sandbox_image: str
) -> None:
    base = fixture_repo.commit({"calc.py": CALC})
    head = fixture_repo.commit({"README": "calc\n"})
    connect = "import socket; socket.create_connection(('pypi.org', 443), timeout=10)"
    config = RepoConfig(install=f'python -c "{connect}"', test="python -m pytest")
    test = (
        "import socket\n\nimport pytest\n\n"
        f"def test_offline():\n    with pytest.raises(OSError):\n        {connect}\n"
    )

    results = DockerExecutor(fixture_repo.path, sandbox_image).execute(
        bundle(base, head, {"test_revi.py": test}, repeats=1, config=config)
    )

    assert [repeat.outcome for repeat in results.base + results.head] == ["passed", "passed"]


@pytest.mark.slow
def test_the_time_limit_stops_the_execution_and_its_container(
    fixture_repo: FixtureRepo, sandbox_image: str
) -> None:
    base = fixture_repo.commit({"calc.py": CALC})
    head = fixture_repo.commit({"README": "calc\n"})
    hang = RepoConfig(install="true", test="sleep 600")
    started = time.monotonic()

    with pytest.raises(ExecutionTimeout):
        DockerExecutor(fixture_repo.path, sandbox_image).execute(
            bundle(base, head, {}, config=hang, time_limit_s=15)
        )

    assert time.monotonic() - started < 30
    containers = ["docker", "ps", "-aq", "--filter", "name=revi-exec-"]
    assert subprocess.run(containers, capture_output=True, text=True, check=True).stdout == ""


IMAGE_ID = "sha256:" + "0" * 64


def test_a_missing_docker_is_an_execution_error(fixture_repo: FixtureRepo) -> None:
    sha = fixture_repo.commit({"calc.py": CALC})
    executor = DockerExecutor(fixture_repo.path, IMAGE_ID, docker="revi-no-such-docker")

    with pytest.raises(ExecutionError, match="docker is not installed"):
        executor.execute(bundle(sha, sha, {}))


def repeat(**changes: Any) -> dict[str, Any]:
    return {"outcome": "passed", "exception": None, "frame": None, "output": "ok", **changes}


def test_results_that_fit_the_schema_are_parsed() -> None:
    failed = repeat(
        outcome="failed",
        exception="ZeroDivisionError",
        frame={"file": "calc.py", "line": 2, "is_raise": False},
    )
    raw = json.dumps({"base": [repeat()], "head": [failed]}).encode()

    results = parse_results(raw, repeats=1)

    assert results.head[0].frame == Frame(file="calc.py", line=2, is_raise=False)


@pytest.mark.parametrize(
    "results",
    [
        {"base": [repeat()], "head": [repeat(outcome="crashed")]},
        {"base": [repeat()], "head": [repeat(verdict="bug")]},
        {"base": [repeat()], "head": [repeat(output="x" * 5000)]},
        {"base": [repeat()], "head": [repeat(exception="Error</details>")]},
        {
            "base": [repeat()],
            "head": [repeat(frame={"file": "calc.py", "line": "2", "is_raise": False})],
        },
        {"base": [repeat()], "head": [repeat(), repeat()]},
        {"base": [repeat()]},
        {"base": [repeat()], "head": [repeat()], "verdict": "bug"},
    ],
    ids=[
        "unknown-outcome",
        "extra-field",
        "long-output",
        "exception-not-a-name",
        "line-as-text",
        "extra-repeat",
        "missing-side",
        "extra-key",
    ],
)
def test_results_outside_the_schema_are_rejected(results: dict[str, Any]) -> None:
    with pytest.raises(ExecutionError):
        parse_results(json.dumps(results).encode(), repeats=1)


def test_results_over_the_size_cap_are_rejected_before_parsing() -> None:
    with pytest.raises(ExecutionError, match="cap"):
        parse_results(b" " * (MAX_RESULTS_BYTES + 1), repeats=1)


SHA_A, SHA_B = "a" * 40, "b" * 40


@pytest.mark.parametrize(
    "path", ["../head/calc.py", "/work/results.json", "tests/../../x.py", "", "tests/notes.txt"]
)
def test_a_bundle_refuses_test_files_outside_the_repository_or_not_python(path: str) -> None:
    with pytest.raises(ValidationError):
        bundle(SHA_A, SHA_B, {path: "def test_x():\n    pass\n"})


@pytest.mark.parametrize("sha", ["main", "--output=/tmp/x", "abc123", "A" * 40])
def test_a_bundle_names_commits_by_full_sha_only(sha: str) -> None:
    with pytest.raises(ValidationError):
        bundle(sha, SHA_B, {})


@pytest.mark.parametrize("image", ["python:3.12-slim", "python", "sha256:abc"])
def test_the_executor_runs_only_pinned_images(fixture_repo: FixtureRepo, image: str) -> None:
    with pytest.raises(ValueError, match="pinned"):
        DockerExecutor(fixture_repo.path, image)


def test_the_static_job_is_refused_until_it_exists(fixture_repo: FixtureRepo) -> None:
    sha = fixture_repo.commit({"calc.py": CALC})

    with pytest.raises(ExecutionError, match="static"):
        DockerExecutor(fixture_repo.path, IMAGE_ID).execute(bundle(sha, sha, {}, static=True))

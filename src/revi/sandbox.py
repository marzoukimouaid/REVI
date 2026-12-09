"""The code REVI runs inside the sandbox, next to the pull request's code. Standard library only.

As a script, it installs dependencies or runs a bundle's tests:

    python sandbox.py install WORK    # network on: one virtualenv per side
    python sandbox.py test WORK       # network off: writes WORK/results.json

WORK holds bundle.json and the repository's checkouts at base/ and head/. As a pytest plugin
(PYTEST_PLUGINS), it notes what happened in one pytest session. Everything it writes is
untrusted on the way out: the pull request's code runs in the same process.
"""

from __future__ import annotations

import ast
import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    import pytest

SIDES = ("base", "head")
OUTPUT_LIMIT = 4000  # characters of test output kept per repeat, from the end
PLUGIN = "revi_sandbox"  # the name this file is imported under as a pytest plugin
REPORT_ENV = "REVI_SANDBOX_REPORT"
TESTS_ENV = "REVI_SANDBOX_TESTS"  # the bundle's test files, as a JSON list


def _venv_env(venv: Path) -> dict[str, str]:
    return {
        **os.environ,
        "PATH": f"{venv / 'bin'}{os.pathsep}{os.environ.get('PATH', '')}",
        "VIRTUAL_ENV": str(venv),
    }


def install(work: Path, bundle: dict[str, Any]) -> int:
    for side in SIDES:
        venv = work / f"venv-{side}"
        # System site-packages: a repository's pinned image may come with its dependencies.
        subprocess.run([sys.executable, "-m", "venv", "--system-site-packages", venv], check=True)
        command = bundle["config"]["install"]
        code = subprocess.run(command, shell=True, cwd=work / side, env=_venv_env(venv)).returncode
        if code != 0:
            print(f"revi: the install command failed on {side} (exit {code})", flush=True)
            return 1
    return 0


def run_tests(work: Path, bundle: dict[str, Any]) -> int:
    results: dict[str, list[dict[str, Any]]] = {}
    for side in SIDES:
        results[side] = _run_side(work, side, bundle)
    (work / "results.json").write_text(json.dumps(results))
    return 0


def _run_side(work: Path, side: str, bundle: dict[str, Any]) -> list[dict[str, Any]]:
    root = work / side
    paths: list[str] = list(bundle["tests"])
    for path, source in bundle["tests"].items():
        try:
            (root / path).parent.mkdir(parents=True, exist_ok=True)
            with (root / path).open("x") as file:  # never over the code under test
                file.write(source)
        except OSError as error:
            failure = _error(f"revi: the test file {path} cannot be written ({error.strerror})")
            return [failure] * bundle["repeats"]
    command = " ".join([bundle["config"]["test"], *map(shlex.quote, paths)])
    return [_run_once(work, side, command, paths, n) for n in range(bundle["repeats"])]


def _run_once(work: Path, side: str, command: str, paths: list[str], n: int) -> dict[str, Any]:
    report = work / f"report-{side}-{n}.json"
    # Each repeat starts clean: options such as --lf read pytest's cache from the last one.
    shutil.rmtree(work / side / ".pytest_cache", ignore_errors=True)
    env = _venv_env(work / f"venv-{side}")
    pythonpath = [str(work / "plugin"), *filter(None, [env.get("PYTHONPATH")])]
    env.update(
        {
            "PYTEST_PLUGINS": PLUGIN,
            "PYTHONPATH": os.pathsep.join(pythonpath),
            REPORT_ENV: str(report),
            TESTS_ENV: json.dumps(paths),
        }
    )
    completed = subprocess.run(
        command,
        shell=True,
        cwd=work / side,
        env=env,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    output = completed.stdout.decode("utf-8", "replace")[-OUTPUT_LIMIT:]
    try:
        plugin_report = json.loads(report.read_text())
    except (OSError, ValueError):  # pytest never got to the end of its session
        return _error(output)
    if plugin_report["outcome"] == "passed" and completed.returncode != 0:
        plugin_report["outcome"] = "error"
    return {**plugin_report, "output": output}


def _error(output: str) -> dict[str, Any]:
    return {"outcome": "error", "exception": None, "frame": None, "output": output}


# The pytest plugin. Its hooks run inside the pytest session of one repeat.

ROOT = Path.cwd().resolve()  # the side's checkout: the runner starts pytest there
# REVI's own test files: a frame in them belongs to the test, not to the repository.
TEST_FILES = {(ROOT / path).resolve() for path in json.loads(os.environ.get(TESTS_ENV, "[]"))}
_RANK = {"passed": 0, "failed": 1, "error": 2}
_session: dict[str, Any] = {"outcome": None, "passed": 0, "exception": None, "frame": None}
_raised: dict[tuple[str, str], BaseException] = {}  # (node id, phase): what it raised


def _note(outcome: str, error: BaseException | None) -> None:
    """Keep the worst outcome, with the first exception that caused it."""
    if _session["outcome"] is None or _RANK[outcome] > _RANK[_session["outcome"]]:
        _session["outcome"] = outcome
        _session["exception"] = type(error).__name__ if error is not None else None
        _session["frame"] = _repository_frame(error)


def _repository_frame(error: BaseException | None) -> dict[str, Any] | None:
    """The innermost frame in the repository's own files, and whether its line is a `raise`."""
    found = None
    tb = error.__traceback__ if error is not None else None
    while tb is not None:
        path = Path(tb.tb_frame.f_code.co_filename)
        if path.is_absolute() and tb.tb_lineno:
            path = path.resolve()
            if path.is_relative_to(ROOT) and path not in TEST_FILES:
                found = (path, tb.tb_lineno)
        tb = tb.tb_next
    if found is None:
        return None
    path, line = found
    return {
        "file": path.relative_to(ROOT).as_posix(),
        "line": line,
        "is_raise": _is_raise(path, line),
    }


def _is_raise(path: Path, line: int) -> bool:
    try:
        tree = ast.parse(path.read_bytes())
    except (OSError, SyntaxError, ValueError):
        return False
    return any(
        isinstance(node, ast.Raise) and node.lineno <= line <= (node.end_lineno or node.lineno)
        for node in ast.walk(tree)
    )


def pytest_exception_interact(
    node: pytest.Item | pytest.Collector,
    call: pytest.CallInfo[Any],
    report: pytest.CollectReport | pytest.TestReport,
) -> None:
    # Called before pytest_collectreport: keep what a failed collection raised.
    import pytest  # this hook only ever runs inside pytest

    if isinstance(report, pytest.CollectReport) and call.excinfo is not None:
        error = call.excinfo.value
        if isinstance(error, pytest.Collector.CollectError) and error.__cause__ is not None:
            error = error.__cause__  # a test module's import error, wrapped by pytest
        _raised[(node.nodeid, "collect")] = error


def pytest_collectreport(report: pytest.CollectReport) -> None:
    if report.failed:
        _note("error", _raised.get((report.nodeid, "collect")))


def pytest_runtest_makereport(item: pytest.Item, call: pytest.CallInfo[None]) -> None:
    # Returns None, so pytest's own hook still makes the report; this one keeps the exception.
    if call.excinfo is not None:
        _raised[(item.nodeid, call.when)] = call.excinfo.value


def pytest_runtest_logreport(report: pytest.TestReport) -> None:
    if report.failed:
        error = _raised.get((report.nodeid, report.when))
        # An import error raised from no repository line is the test's own import failing:
        # the test never reached the behavior it checks.
        cannot_reach = isinstance(error, ImportError) and _repository_frame(error) is None
        _note("failed" if report.when == "call" and not cannot_reach else "error", error)
    elif report.passed and report.when == "call":
        _session["passed"] += 1


def pytest_sessionfinish(session: pytest.Session, exitstatus: int) -> None:
    path = os.environ.get(REPORT_ENV)
    if not path:
        return
    outcome = _session["outcome"] or ("passed" if _session["passed"] else "error")
    noted = {"outcome": outcome, "exception": _session["exception"], "frame": _session["frame"]}
    Path(path).write_text(json.dumps(noted))


def main(argv: list[str]) -> int:
    command, work = argv[1], Path(argv[2])
    bundle = json.loads((work / "bundle.json").read_text())
    return {"install": install, "test": run_tests}[command](work, bundle)


if __name__ == "__main__":
    sys.exit(main(sys.argv))

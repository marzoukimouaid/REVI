"""REVI-Bench twins: a pair's clean twin is its merged pull request, and a buggy twin is the same
pull request with one injected bug.

Claude proposes the bug (a `Proposal`): one edit in lines the pull request adds or changes, its
type, and a hidden oracle test. Classic mutation operators are the fallback source of edits, and
Claude then writes only the oracle. A buggy twin is a commit on the pull request's head in the
repository's local clone, so the executor runs it like any other commit. The validator keeps it
only if the repository's tests still pass on it and the oracle fails 3 of 3 on it and passes 3 of
3 on the clean twin; the owner then accepts or rejects it by hand.

`revi twins` writes the twins to twins.json in the repository's directory. Their oracle tests go
to a separate file under bench/oracles, which only the benchmark's validator and scorer read: a
`Twin` never carries its oracle, so no review code path can see it.
"""

import difflib
import json
import os
import re
import subprocess
import tempfile
from collections.abc import Callable
from pathlib import Path, PurePosixPath
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, TypeAdapter, ValidationError, field_validator

from revi.executor import Bundle, ExecutionError, Executor, Repeat, RepoConfig, Results
from revi.miner import Pair, RepoSpec, is_source

BugType = Literal["crash", "regression", "logic"]  # logic: a logic error in new code
ORACLE_PATH = "test_revi_oracle.py"  # at the repository's root, so its conftest.py applies
TWIN_REFS = "refs/revi/twins/"  # keeps each twin's commit in the clone
MAX_ORACLE_CHARS = 20_000
MAX_FILE_CHARS = 60_000  # of each changed source file shown to Claude
# Not under prompts/: building the benchmark is no part of the review workflow's version.
PROMPT = Path(__file__).parent / "twin_prompt.txt"
CLAUDE_TIMEOUT_S = 600
# The head commit's identity, dates and message, as git show prints them.
HEAD_FIELDS = ["%an", "%ae", "%aI", "%cn", "%ce", "%cI", "%B"]
IDENTITY = [
    "GIT_AUTHOR_NAME",
    "GIT_AUTHOR_EMAIL",
    "GIT_AUTHOR_DATE",
    "GIT_COMMITTER_NAME",
    "GIT_COMMITTER_EMAIL",
    "GIT_COMMITTER_DATE",
]


class TwinError(Exception):
    """A twin cannot be proposed or built. The message is a short reason, safe to log and to
    record; `detail` holds Claude's own words, for the terminal only."""

    def __init__(self, reason: str, detail: str | None = None) -> None:
        super().__init__(reason)
        self.detail = detail


class Edit(BaseModel):
    """One bug: `old`, which appears exactly once in `file` at the pull request's head, becomes
    `new`."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    file: str = Field(min_length=1, max_length=500)  # relative to the repository's root
    old: str = Field(min_length=1, max_length=5000)
    new: str = Field(max_length=5000)

    @field_validator("file")
    @classmethod
    def _file_stays_in_the_repository(cls, file: str) -> str:
        path = PurePosixPath(file)
        if path.is_absolute() or ".." in path.parts or file.startswith("-"):
            raise ValueError("the file must be a path inside the repository")
        return file


class Proposal(BaseModel):
    """A bug and its oracle, as Claude proposes them."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    bug_type: BugType
    summary: str = Field(min_length=1, max_length=300)
    edit: Edit
    oracle: str = Field(min_length=1, max_length=MAX_ORACLE_CHARS)


class Twin(BaseModel):
    """A buggy twin, as twins.json holds it. Its oracle is stored apart, under the same id."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    id: str = Field(pattern=r"^\d+-\d+$")  # the pull request's number, then a counter
    pair: int
    source: Literal["claude", "mutation"]
    bug_type: BugType
    summary: str
    edit: Edit
    sha: str | None  # None when the edit could not be applied
    lines: list[int]  # the injected lines, numbered in the buggy twin
    # invalid: refused by the validator; rejected: refused by the owner.
    status: Literal["invalid", "validated", "accepted", "rejected"]
    reason: str | None  # why it is invalid or rejected


TWINS = TypeAdapter(list[Twin])
ORACLES = TypeAdapter(dict[str, str])


def build_twin(
    clone: Path, spec: RepoSpec, pair: Pair, twin_id: str, edit: Edit
) -> tuple[str, list[int]]:
    """Commit the pull request's head with `edit` applied, keep it under a ref, and return the
    commit's SHA and the injected lines as numbered in it."""
    if not is_source(edit.file, spec):
        raise TwinError(f"{edit.file} is not the project's Python source")
    try:
        text = _git(clone, "show", f"{pair.head}:{edit.file}")
    except subprocess.CalledProcessError:
        raise TwinError(f"{edit.file} does not exist at the pull request's head") from None
    count = text.count(edit.old)
    if count != 1:
        raise TwinError(f"the bug's original text appears {count} times in {edit.file}, not once")
    if edit.new == edit.old:
        raise TwinError("the bug changes nothing")
    first = text.count("\n", 0, text.index(edit.old)) + 1
    replaced = range(first, first + edit.old.rstrip("\n").count("\n") + 1)
    if not set(replaced) <= added_lines(clone, pair.base, pair.head).get(edit.file, set()):
        raise TwinError("the bug reaches beyond the lines the pull request adds or changes")

    blob = _git(clone, "hash-object", "-w", "--stdin", input=text.replace(edit.old, edit.new, 1))
    mode = _git(clone, "ls-tree", pair.head, "--", edit.file).split()[0]
    with tempfile.TemporaryDirectory(prefix="revi-twin-") as tmp:
        index = {"GIT_INDEX_FILE": str(Path(tmp) / "index")}
        _git(clone, "read-tree", pair.head, env=index)
        _git(clone, "update-index", "--cacheinfo", f"{mode},{blob.strip()},{edit.file}", env=index)
        tree = _git(clone, "write-tree", env=index).strip()
    # The head's author, dates and message: nothing in the commit tells the twins apart, and the
    # same bug on the same pull request gives the same SHA.
    *identity, message = _git(
        clone, "show", "-s", f"--format={'%x00'.join(HEAD_FIELDS)}", pair.head
    ).split("\0")
    env = dict(zip(IDENTITY, identity, strict=True))
    message = message.removesuffix("\n")  # the newline git show ends its output with
    sha = _git(clone, "commit-tree", tree, "-p", pair.head, input=message, env=env).strip()
    _git(clone, "update-ref", TWIN_REFS + twin_id, sha)
    return sha, list(range(first, first + edit.new.rstrip("\n").count("\n") + 1))


def added_lines(clone: Path, base: str, head: str) -> dict[str, set[int]]:
    """The lines each file has at `head` that it did not have at `base`, numbered at head."""
    diff = _git(clone, "diff", "--no-ext-diff", "--no-color", "-U0", base, head)
    lines: dict[str, set[int]] = {}
    current: set[int] = set()
    for line in diff.splitlines():
        if line.startswith("+++ "):
            # shortcut: paths git quotes (unusual characters) are not unquoted; none qualify yet.
            current = lines.setdefault(line[6:], set()) if line.startswith("+++ b/") else set()
        elif hunk := re.match(r"@@ -\S+ \+(\d+)(?:,(\d+))? @@", line):
            start, count = int(hunk[1]), int(hunk[2] or 1)
            current.update(range(start, start + count))
    return lines


def validate(executor: Executor, spec: RepoSpec, clean: str, buggy: str, oracle: str) -> str | None:
    """None if the twin is valid, otherwise why not. The oracle runs first, being the cheaper
    check; the repository's whole suite, the pull request's tests included, runs second."""
    try:
        oracle_run = _execute(executor, spec, clean, buggy, {ORACLE_PATH: oracle})
    except ExecutionError as error:
        return f"the oracle did not run: {error}"
    on_clean, on_buggy = _outcomes(oracle_run.base), _outcomes(oracle_run.head)
    seen = f"clean {' '.join(on_clean)}, buggy {' '.join(on_buggy)}"
    if len(set(on_clean)) > 1 or len(set(on_buggy)) > 1:
        return f"the oracle's results vary across repeats: {seen}"
    if on_clean[0] != "passed":
        return f"the oracle does not pass on the clean twin: {seen}"
    if on_buggy[0] == "passed":
        return "the oracle passes on the buggy twin"
    if on_buggy[0] != "failed":
        return f"the oracle does not run on the buggy twin: {seen}"
    try:
        suite = _execute(executor, spec, clean, buggy, {})
    except ExecutionError as error:
        return f"the repository's tests did not run: {error}"
    on_buggy = _outcomes(suite.head)
    if len(set(on_buggy)) > 1:
        return f"the repository's tests vary across repeats on the buggy twin: {on_buggy}"
    if on_buggy[0] != "passed":
        return "the existing tests catch the bug"
    return None


def mutants(clone: Path, spec: RepoSpec, pair: Pair) -> list[Edit]:
    """Classic mutation operators applied to the source lines the pull request adds or changes,
    one edit per operator and position, in a fixed order."""
    edits: list[Edit] = []
    for file, numbers in sorted(added_lines(clone, pair.base, pair.head).items()):
        if not is_source(file, spec):
            continue
        text = _git(clone, "show", f"{pair.head}:{file}")
        lines = text.splitlines(keepends=True)
        for number in sorted(numbers):
            line = lines[number - 1]
            if line.lstrip().startswith("#") or text.count(line) != 1:
                continue
            for pattern, replacement in MUTATIONS:
                for match in re.finditer(pattern, line):
                    new = line[: match.start()] + replacement + line[match.end() :]
                    edits.append(Edit(file=file, old=line, new=new))
    return edits


# shortcut: operators also fire inside strings and comments after code; the validator drops the
# equivalent mutants that gives (their oracle cannot fail).
MUTATIONS = [
    (r"==", "!="),
    (r"!=", "=="),
    (r"<=", "<"),
    (r">=", ">"),
    (r"(?<![<>=!-])<(?![<=])", "<="),
    (r"(?<![<>=!-])>(?![>=])", ">="),
    (r"\band\b", "or"),
    (r"\bor\b", "and"),
    (r"\bTrue\b", "False"),
    (r"\bFalse\b", "True"),
    (r" \+ ", " - "),
    (r" - ", " + "),
    (r"\bnot ", ""),
    (r"\b1\b", "0"),
]


def prompt_for(clone: Path, spec: RepoSpec, pair: Pair, mutant: Edit | None) -> str:
    """What Claude is asked: the pull request's diff and its changed source files, and either to
    propose a bug or, for a mutant, to type it and write its oracle."""
    diff = _git(clone, "diff", "--no-ext-diff", "--no-color", pair.base, pair.head)
    files: list[str] = []
    for file in sorted(added_lines(clone, pair.base, pair.head)):
        if is_source(file, spec):
            text = _git(clone, "show", f"{pair.head}:{file}")[:MAX_FILE_CHARS]
            files.append(f"--- {file} (at the pull request's head)\n{text}")
    if mutant is None:
        task = "Propose one bug."
    else:
        task = (
            "The bug is already chosen: copy this edit exactly into your answer, then type it "
            f"and write its oracle.\n{mutant.model_dump_json(indent=2)}"
        )
    return PROMPT.read_text(encoding="utf-8").format(
        repo=spec.github,
        title=pair.title,
        diff=diff,
        files="\n\n".join(files),
        oracle_path=ORACLE_PATH,
        task=task,
    )


def ask_claude(prompt: str) -> str:
    """Claude's answer, from the Claude Code command line, with no tools and no project."""
    command = ["claude", "-p", "--tools", "", "--no-session-persistence", "--output-format", "text"]
    with tempfile.TemporaryDirectory(prefix="revi-claude-") as empty:
        try:
            done = subprocess.run(
                command,
                input=prompt.encode(),
                capture_output=True,
                cwd=empty,
                timeout=CLAUDE_TIMEOUT_S,
                check=False,
            )
        except FileNotFoundError:
            raise TwinError("claude is not installed") from None
        except subprocess.TimeoutExpired:
            raise TwinError("claude did not answer in time") from None
    if done.returncode != 0:
        said = (done.stderr or done.stdout).decode("utf-8", "replace").strip()[-300:]
        raise TwinError(f"claude exited with status {done.returncode}", detail=said)
    return done.stdout.decode("utf-8", "replace")


def parse_proposal(answer: str) -> Proposal:
    """The proposal in Claude's answer: one JSON object, possibly inside a code fence."""
    start, end = answer.find("{"), answer.rfind("}")
    try:
        return Proposal.model_validate_json(answer[start : end + 1] if start >= 0 else answer)
    except ValidationError as error:
        problems = "; ".join(
            f"{'.'.join(map(str, problem['loc'])) or 'answer'}: {problem['msg']}"
            for problem in error.errors(include_input=False, include_url=False)
        )
        raise TwinError(f"the proposal does not match the schema: {problems}") from None


def review(
    twins: list[Twin],
    oracles: dict[str, str],
    ask: Callable[[str], str],
    save: Callable[[list[Twin]], None],
) -> list[Twin]:
    """Show each validated twin and record the owner's accept or reject, saving after each
    answer. A skipped twin stays validated."""
    twins = list(twins)
    for index, twin in enumerate(twins):
        if twin.status != "validated":
            continue
        print(_describe(twin, oracles.get(twin.id, "(missing)")))
        answer = ""
        while answer not in ("a", "r", "s"):
            answer = ask("accept, reject or skip? [a/r/s] ").strip().lower()
        if answer == "s":
            continue
        accepted = answer == "a"
        twins[index] = twin.model_copy(
            update={
                "status": "accepted" if accepted else "rejected",
                "reason": None if accepted else "rejected by hand",
            }
        )
        save(twins)
    return twins


def _describe(twin: Twin, oracle: str) -> str:
    diff = difflib.unified_diff(
        twin.edit.old.splitlines(keepends=True),
        twin.edit.new.splitlines(keepends=True),
        f"clean/{twin.edit.file}",
        f"buggy/{twin.edit.file}",
    )
    return "\n".join(
        [
            f"== twin {twin.id} · pull request {twin.pair} · {twin.bug_type} · from {twin.source}",
            twin.summary,
            f"lines {twin.lines}",
            "".join(diff),
            f"-- oracle ({ORACLE_PATH})",
            oracle,
        ]
    )


def load_twins(path: Path) -> list[Twin]:
    return TWINS.validate_json(path.read_bytes()) if path.exists() else []


def load_oracles(path: Path) -> dict[str, str]:
    return ORACLES.validate_json(path.read_bytes()) if path.exists() else {}


def save_json(path: Path, value: object) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, indent=2) + "\n", encoding="utf-8")


def _execute(
    executor: Executor, spec: RepoSpec, clean: str, buggy: str, tests: dict[str, str]
) -> Results:
    bundle = Bundle(
        repo=spec.github,
        base=clean,
        head=buggy,
        tests=tests,
        config=RepoConfig(install=spec.install, test=spec.test),
        time_limit_s=spec.time_limit_s,
    )
    return executor.execute(bundle)


def _outcomes(repeats: list[Repeat]) -> list[str]:
    return [repeat.outcome for repeat in repeats]


def _git(
    repo: Path, *args: str, input: str | None = None, env: dict[str, str] | None = None
) -> str:
    """Git's output, as text. Bytes on the pipes: text mode would rewrite newlines on Windows."""
    done = subprocess.run(
        ["git", "-C", str(repo), *args],
        input=None if input is None else input.encode(),
        capture_output=True,
        env=None if env is None else {**os.environ, **env},
        check=True,
    )
    return done.stdout.decode("utf-8", "replace")

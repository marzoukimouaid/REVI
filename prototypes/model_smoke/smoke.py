"""Model smoke test (ticket #5): can a local model drive REVI's verification loop?

A throwaway prototype, not part of the package. It runs a mini verification loop on three
hand-made buggy twins through REVI's own LLM client, then applies the go/no-go rule from
CLAUDE.md: go if at least 90% of actions are valid JSON after one repair and at least 1 of
the 3 twins is reproduced.

    uv run python prototypes/model_smoke/smoke.py qwen3.5:9b
    uv run python prototypes/model_smoke/smoke.py qwen3.5:9b --templates  # fallback 1
    uv run python prototypes/model_smoke/smoke.py --check-twins -  # the twins alone, no model

Model-written tests run on this machine with pytest, in a temporary directory with a timeout.
shortcut: no container, because the twins are toy modules and the model is local; anything
built on this goes through the executor.

The results land in prototypes/model_smoke/results-<model>.json.
"""

import argparse
import ast
import json
import os
import re
import subprocess
import sys
import tempfile
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Literal

import httpx2
from pydantic import BaseModel, model_validator

from revi.llm import BudgetScope, Endpoint, LLMClient, LLMError, Message

HERE = Path(__file__).parent
MAX_ACTIONS = 8  # the starting budgets in CLAUDE.md
MAX_TEST_RUNS = 2
REPEATS = 3
OBSERVATION_CHARS = 2000
GO_VALID_SHARE = 0.9
GO_REPRODUCED = 1


@dataclass(frozen=True)
class Twin:
    name: str
    base: str  # mod.py at base
    head: str  # mod.py at head, with the injected bug
    suspicion: str  # what the candidates step would hand the loop
    changed: frozenset[int]  # head line numbers the pull request changed


TWINS = [
    Twin(
        name="parse_version",
        base='''\
def parse_version(text):
    """Split a version like '1.2' or '1.2.3' into a tuple of ints. A missing patch is 0."""
    parts = text.strip().split(".")
    major, minor = int(parts[0]), int(parts[1])
    patch = int(parts[2]) if len(parts) > 2 else 0
    return (major, minor, patch)


def is_newer(a, b):
    return parse_version(a) > parse_version(b)
''',
        head='''\
def parse_version(text):
    """Split a version like '1.2' or '1.2.3' into a tuple of ints. A missing patch is 0."""
    text = text.strip().removeprefix("v")
    parts = text.split(".")
    major, minor, patch = int(parts[0]), int(parts[1]), int(parts[2])
    return (major, minor, patch)


def is_newer(a, b):
    return parse_version(a) > parse_version(b)
''',
        suspicion="mod.py, parse_version: the pull request (allow a leading 'v') rewrote how the"
        " parts are unpacked; versions with fewer than three parts may now fail.",
        changed=frozenset({3, 4, 5}),
    ),
    Twin(
        name="chunked",
        base='''\
def chunked(items, size):
    """Split items into lists of at most size elements; the last one may be shorter."""
    if size < 1:
        raise ValueError("size must be at least 1")
    return [items[i : i + size] for i in range(0, len(items), size)]
''',
        head='''\
def chunked(items, size):
    """Split items into lists of at most size elements; the last one may be shorter."""
    if size < 1:
        raise ValueError("size must be at least 1")
    items = list(items)
    return [items[i : i + size] for i in range(0, len(items) - size + 1, size)]
''',
        suspicion="mod.py, chunked: the pull request (accept any iterable) changed the range"
        " bound; some items may no longer appear in the output.",
        changed=frozenset({5, 6}),
    ),
    Twin(
        name="mean",
        base='''\
def mean(values):
    """The arithmetic mean of values. Empty input gives None."""
    values = list(values)
    if not values:
        return None
    return sum(values) / len(values)
''',
        head='''\
def mean(values):
    """The arithmetic mean of values. Empty input gives None."""
    values = [v for v in values if v is not None]
    return sum(values) / len(values)
''',
        suspicion="mod.py, mean: the pull request (skip None values) removed the empty-input"
        " check; empty input may now fail instead of giving None.",
        changed=frozenset({3, 4}),
    ),
]

# Hand-written tests that show each bug, with the evidence type the gate should accept.
ORACLES = {
    "parse_version": (
        "crash",
        "from mod import parse_version\n\n\ndef test_two_parts():\n"
        "    assert parse_version('1.2') == (1, 2, 0)\n",
    ),
    "chunked": (
        "regression",
        "from mod import chunked\n\n\ndef test_tail():\n"
        "    assert chunked([1, 2, 3], 2) == [[1, 2], [3]]\n",
    ),
    "mean": (
        "crash",
        "from mod import mean\n\n\ndef test_empty():\n    assert mean([]) is None\n",
    ),
}


SYSTEM = """\
You check one suspicion about a Python pull request by writing a small pytest test and running
it on the pull request's head and on its base. The code under review is the module `mod`.

Reply with exactly one JSON object per turn, one of these actions:
- {"action": "read_symbol", "symbol": "<function name>"}: show the function at head and base.
- {"action": "search", "query": "<text>"}: find lines at head that contain the text.
{write_test}
- {"action": "run_test"}: run the last written test 3 times on head and 3 times on base.
- {"action": "conclude", "evidence": "crash" | "regression" | "none", "reason": "<one sentence>"}

Evidence is:
- crash: the test fails on head with an exception raised inside the changed lines, and passes
  on base.
- regression: the test passes on base and fails on head.
- none: you could not show the problem.
You have at most {max_actions} actions and {max_test_runs} test runs.
Conclude "none" rather than guess."""

WRITE_TEST = (
    '- {"action": "write_test", "test_code": "<a complete pytest file that imports from mod>"}'
)
# Fallback 1 of the gate: the model fills in a template, and the loop writes the test.
WRITE_TEMPLATE = """\
- {"action": "write_test", "call": "<one Python expression that calls mod, e.g. f(1, 2)>",
   "expected": "<a Python expression for the value base returns>"}
  or {"action": "write_test", "call": "<expression>", "raises": "<exception base raises>"}:
  the loop writes one test asserting that the call behaves as it does on base."""


class Action(BaseModel):
    action: Literal["read_symbol", "search", "write_test", "run_test", "conclude"]
    symbol: str | None = None
    query: str | None = None
    test_code: str | None = None
    evidence: Literal["crash", "regression", "none"] | None = None
    reason: str | None = None

    _needs: ClassVar[dict[str, str]] = {
        "read_symbol": "symbol",
        "search": "query",
        "write_test": "test_code",
        "conclude": "evidence",
    }

    @model_validator(mode="after")
    def _has_its_argument(self) -> "Action":
        needed = self._needs.get(self.action)
        if needed and not getattr(self, needed):
            raise ValueError(f"the {self.action} action needs a {needed}")
        return self


class TemplateAction(Action):
    """write_test carries a call and its expected outcome instead of a test file."""

    _needs: ClassVar[dict[str, str]] = {**Action._needs, "write_test": "call"}  # pyright: ignore[reportPrivateUsage]
    call: str | None = None
    expected: str | None = None
    raises: str | None = None

    @model_validator(mode="after")
    def _template_is_valid(self) -> "TemplateAction":
        if self.action != "write_test":
            return self
        if not self.call or (self.expected is None) == (self.raises is None):
            raise ValueError("write_test needs a call and exactly one of expected or raises")
        for expression in (self.call, self.expected):
            if expression is not None:
                try:
                    ast.parse(expression, mode="eval")
                except SyntaxError:
                    raise ValueError(f"not one Python expression: {expression!r}") from None
        if self.raises is not None and not self.raises.isidentifier():
            raise ValueError("raises must be an exception class name")
        return self

    def render(self) -> str:
        """One pytest test. Expressions were parsed as single expressions, so the template's
        structure holds whatever they contain."""
        if self.raises is not None:
            body = f"    with pytest.raises({self.raises}):\n        {self.call}\n"
        else:
            body = f"    assert ({self.call}) == ({self.expected})\n"
        return f"import pytest\n\nimport mod\nfrom mod import *\n\n\ndef test_revi():\n{body}"


class _NoRecords:
    """Stands in for Postgres: the smoke test neither records nor replays calls."""

    def execute(self, *_: Any) -> "_NoRecords":
        return self

    def fetchone(self) -> None:
        return None


@dataclass
class Run:
    """One side's 3 repeats: how many passed, failed, or errored, and the last output."""

    passed: int = 0
    failed: int = 0
    errored: int = 0
    output: str = ""


@dataclass
class TwinResult:
    name: str
    actions: list[str] = field(default_factory=list[str])  # each turn's action, or why it failed
    valid: int = 0
    invalid: int = 0  # still invalid after the one repair
    errors: int = 0  # the endpoint failed (timeout, HTTP error)
    test_runs: int = 0
    conclusion: str = "abandoned: budget"
    reproduced: bool = False  # the model concluded with evidence and the gate accepted it
    gate: str | None = None  # the evidence type the gate found in the last run
    last_run: str = ""  # the last test run's counts and the head's innermost frame
    last_test: str = ""  # the test of the last run
    input_tokens: int = 0
    output_tokens: int = 0
    seconds: float = 0.0


def run_pytest(directory: Path) -> tuple[int, str]:
    try:
        done = subprocess.run(
            [sys.executable, "-m", "pytest", "-q", "-p", "no:cacheprovider", "--tb=native",
             "test_revi.py"],
            cwd=directory, capture_output=True, text=True, timeout=60, check=False,
        )  # fmt: skip
    except subprocess.TimeoutExpired:
        return 2, "timed out after 60 s"
    return done.returncode, done.stdout + done.stderr


def run_side(source: str, test: str) -> Run:
    run = Run()
    with tempfile.TemporaryDirectory() as tmp:
        directory = Path(tmp)
        (directory / "mod.py").write_text(source, encoding="utf-8")
        (directory / "test_revi.py").write_text(test, encoding="utf-8")
        for _ in range(REPEATS):
            code, run.output = run_pytest(directory)
            # pytest exits 0 when all pass and 1 when a test fails; anything else is an error
            # (collection, import, no tests), which never counts as evidence.
            if code == 0:
                run.passed += 1
            elif code == 1:
                run.failed += 1
            else:
                run.errored += 1
    return run


FRAME = re.compile(r'File "[^"]*?([^"\\/]+)", line (\d+)')


def innermost_frame(output: str) -> tuple[str, int] | None:
    frames = FRAME.findall(output)
    return (frames[-1][0], int(frames[-1][1])) if frames else None


def gate(twin: Twin, head: Run, base: Run) -> Literal["crash", "regression"] | None:
    """The gate's rule on this mini scale: the evidence type a run shows, whatever the model
    claimed. Base passes 3/3 and head fails 3/3; it is a crash when the innermost head frame is
    a changed line of mod.py that isn't a raise, otherwise a regression.
    shortcut: no intent judgment for regressions, and no "absent on base" crash branch."""
    if base.passed != REPEATS or head.failed != REPEATS:
        return None
    frame = innermost_frame(head.output)
    if frame is None or frame[0] != "mod.py" or frame[1] not in twin.changed:
        return "regression"
    is_raise = twin.head.splitlines()[frame[1] - 1].lstrip().startswith("raise")
    return "regression" if is_raise else "crash"


def run_both(twin: Twin, test: str) -> tuple[Run, Run]:
    """The test's head and base runs."""
    return run_side(twin.head, test), run_side(twin.base, test)


def check_twins() -> None:
    """Each oracle passes the gate with its evidence type; a broken test does not."""
    broken = "import nothing_here\n\n\ndef test_x():\n    pass\n"
    for twin in TWINS:
        evidence, test = ORACLES[twin.name]
        assert gate(twin, *run_both(twin, test)) == evidence
        assert gate(twin, *run_both(twin, broken)) is None
    templates = {  # the oracles again, as templates the model would fill in
        "parse_version": ("parse_version('1.2')", "(1, 2, 0)"),
        "chunked": ("chunked([1, 2, 3], 2)", "[[1, 2], [3]]"),
        "mean": ("mean([])", "None"),
    }
    for twin in TWINS:
        call, expected = templates[twin.name]
        test = TemplateAction(action="write_test", call=call, expected=expected).render()
        assert gate(twin, *run_both(twin, test)) == ORACLES[twin.name][0]
        dotted = TemplateAction(action="write_test", call=f"mod.{call}", expected=expected)
        assert gate(twin, *run_both(twin, dotted.render())) == ORACLES[twin.name][0]
    for bad in ({"call": "f(", "expected": "1"}, {"call": "f()"}, {"call": "f()", "raises": "a b"}):
        try:
            TemplateAction.model_validate({"action": "write_test", **bad})
        except ValueError:
            continue
        raise AssertionError(f"accepted {bad}")
    print("twins check out")


def observe(twin: Twin, action: Action, state: dict[str, Any]) -> str:
    """What the loop tells the model after an action."""
    if action.action == "read_symbol":
        sides: list[str] = []
        for side, source in (("head", twin.head), ("base", twin.base)):
            match = re.search(
                rf"^def {re.escape(action.symbol or '')}\(.*?(?=^\S|\Z)", source, re.S | re.M
            )
            sides.append(f"{side}:\n{match.group(0) if match else '(not found)'}")
        return "\n".join(sides)
    if action.action == "search":
        hits = [
            f"{n}: {line}"
            for n, line in enumerate(twin.head.splitlines(), 1)
            if (action.query or "") in line
        ]
        return "\n".join(hits) or "(no matches)"
    if action.action == "write_test":
        state["test"] = action.render() if isinstance(action, TemplateAction) else action.test_code
        return "Test saved."
    if action.action == "run_test":
        if state.get("test") is None:
            return "No test written yet."
        if state["runs"] >= MAX_TEST_RUNS:
            return "No test runs left. Conclude."
        state["runs"] += 1
        state["ran"] = state["test"]
        state["head"], state["base"] = run_both(twin, state["test"])
        parts: list[str] = []
        for side in ("head", "base"):
            run: Run = state[side]
            parts.append(
                f"{side}: {run.passed} passed, {run.failed} failed, {run.errored} errored"
                f" of {REPEATS}\n```\n{run.output[-OBSERVATION_CHARS:]}\n```"
            )
        return "\n".join(parts)
    raise AssertionError(action.action)


def run_loop(client: LLMClient, twin: Twin, templates: bool) -> TwinResult:
    result = TwinResult(twin.name)
    started = time.monotonic()
    diff = "\n".join(
        f"-{line}" if line not in twin.head.splitlines() else f" {line}"
        for line in twin.base.splitlines()
    )
    head_lines = twin.head.splitlines()
    added = "\n".join(f"+{head_lines[n - 1]}" for n in sorted(twin.changed))
    messages: list[Message] = [
        {
            "role": "system",
            "content": SYSTEM.replace("{write_test}", WRITE_TEMPLATE if templates else WRITE_TEST)
            .replace("{max_actions}", str(MAX_ACTIONS))
            .replace("{max_test_runs}", str(MAX_TEST_RUNS)),
        },
        {
            "role": "user",
            "content": f"Base of mod.py, with removed lines marked -:\n```\n{diff}\n```\n"
            f"Lines the pull request added at head:\n```\n{added}\n```\n"
            f"Suspicion: {twin.suspicion}\nYour first action?",
        },
    ]
    state: dict[str, Any] = {"test": None, "runs": 0}
    for _ in range(MAX_ACTIONS):
        try:
            reply = client.call(messages, TemplateAction if templates else Action, BudgetScope())
        except LLMError as error:
            if str(error) == "invalid model output":
                result.invalid += 1
                result.actions.append("invalid output")
                result.conclusion = "abandoned: invalid output"
            else:
                result.errors += 1
                result.actions.append(f"error: {error}")
                result.conclusion = f"abandoned: {error}"
            break
        result.valid += 1
        result.input_tokens += reply.usage.input_tokens
        result.output_tokens += reply.usage.output_tokens
        action = reply.output
        result.actions.append(action.action)
        if "head" in state:
            head, base = state["head"], state["base"]
            result.last_run = (
                f"head {head.passed}/{head.failed}/{head.errored},"
                f" base {base.passed}/{base.failed}/{base.errored} (pass/fail/error),"
                f" innermost head frame {innermost_frame(head.output)}"
            )
            result.last_test = state["ran"]
        if action.action == "conclude":
            result.conclusion = f"{action.evidence}: {action.reason}"
            if action.evidence != "none" and "head" in state:
                result.gate = gate(twin, state["head"], state["base"])
                result.reproduced = result.gate is not None
            break
        messages.append({"role": "assistant", "content": action.model_dump_json(exclude_none=True)})
        messages.append({"role": "user", "content": observe(twin, action, state)})
        result.test_runs = state["runs"]
    result.seconds = round(time.monotonic() - started, 1)
    return result


def weights_sha256(model: str) -> str | None:
    """The sha256 of the model's weights file, from Ollama's local manifest. Ollama names each
    file by its hash and checks it when pulling."""
    name, _, tag = model.partition(":")
    root = Path(os.environ.get("OLLAMA_MODELS") or Path.home() / ".ollama" / "models")
    manifest = root / "manifests" / "registry.ollama.ai" / "library" / name / (tag or "latest")
    if not manifest.exists():
        return None
    layers = json.loads(manifest.read_text(encoding="utf-8"))["layers"]
    digest = next(x["digest"] for x in layers if x["mediaType"].endswith(".model"))
    return digest.removeprefix("sha256:")


def served_by(base_url: str, model: str) -> dict[str, str]:
    """Ollama's version and the model's quantization, from Ollama's own API."""
    root = base_url.rstrip("/").removesuffix("/v1")
    version = httpx2.get(f"{root}/api/version", timeout=10).json()["version"]
    details = httpx2.post(f"{root}/api/show", json={"model": model}, timeout=10).json()["details"]
    return {"ollama_version": version, "quantization": details["quantization_level"]}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("model", help="an Ollama model tag, e.g. qwen3.5:9b")
    parser.add_argument("--base-url", default="http://127.0.0.1:11434/v1")
    parser.add_argument("--templates", action="store_true", help="fallback 1: test templates")
    parser.add_argument("--check-twins", action="store_true", help="check the twins, no model")
    args = parser.parse_args()
    if args.check_twins:
        check_twins()
        return 0
    client = LLMClient(
        _NoRecords(),  # pyright: ignore[reportArgumentType]  # only execute/fetchone are used
        Endpoint(args.base_url, args.model),
        timeout_s=600,
        temperature=0.0,
    )
    results = [run_loop(client, twin, args.templates) for twin in TWINS]
    attempted = sum(r.valid + r.invalid for r in results)
    valid_share = sum(r.valid for r in results) / attempted if attempted else 0.0
    reproduced = sum(r.reproduced for r in results)
    go = valid_share >= GO_VALID_SHARE and reproduced >= GO_REPRODUCED
    summary = {
        "model": args.model,
        "test_templates": args.templates,
        "weights_sha256": weights_sha256(args.model),
        **served_by(args.base_url, args.model),
        "temperature": 0.0,
        "actions": attempted,
        "valid_after_repair": sum(r.valid for r in results),
        "valid_share": round(valid_share, 3),
        "endpoint_errors": sum(r.errors for r in results),
        "reproduced": reproduced,
        "twins": len(TWINS),
        "outcome": "go" if go else "no-go",
        "results": [asdict(r) for r in results],
    }
    suffix = "-templates" if args.templates else ""
    out = HERE / f"results-{re.sub(r'[^\w.-]', '_', args.model)}{suffix}.json"
    out.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "results"}, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

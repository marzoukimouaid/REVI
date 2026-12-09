"""Executors run a bundle of tests against a repository at base and at head, and return
results in one strict schema shared by every backend.

`DockerExecutor` is the local backend: it exports both commits from a local git clone, installs
dependencies in a container with network access, then runs the tests in a second container
with the network disabled. The code that runs inside both containers is `revi.sandbox`.
"""

import io
import os
import re
import shutil
import stat
import subprocess
import tarfile
import tempfile
import time
import uuid
from pathlib import Path, PurePosixPath
from typing import IO, Literal, Protocol

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

from revi import sandbox

MAX_REPEATS = 5
MAX_TEST_FILES = 5
MAX_RESULTS_BYTES = 1_000_000
DETAIL_BYTES = 2000  # the end of a failed container's output, kept for the error's detail
SHA = r"^[0-9a-f]{40}([0-9a-f]{24})?$"  # full SHA-1 or SHA-256: never a ref or an option
# By image id, or by name and digest: a tag can move under a benchmark.
PINNED_IMAGE = re.compile(r"sha256:[0-9a-f]{64}|[^\s@]+@sha256:[0-9a-f]{64}")
# A runaway test must not take the host down with it.
PIDS_LIMIT = "512"
MEMORY_LIMIT = "4g"


class ExecutionError(Exception):
    """An execution that ended without results.

    The message is a short reason, safe to log. `detail` holds what went wrong in the words of
    the sandbox or of the archive, which the pull request's code controls.
    """

    def __init__(self, reason: str, detail: str | None = None) -> None:
        super().__init__(reason)
        self.detail = detail


class ExecutionTimeout(ExecutionError):
    """The bundle's time limit ran out."""


class RepoConfig(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)

    # A shell command, run in each side's virtualenv. It installs the project editable: frames
    # are matched to the repository by their path in the checkout.
    install: str = Field(min_length=1)
    test: str = Field(min_length=1)  # a shell command; the bundle's test files are appended


class Bundle(BaseModel):
    """Everything an executor needs to run tests on a pull request's base and head."""

    model_config = ConfigDict(extra="forbid", frozen=True)

    repo: str = Field(pattern=r"^[\w.-]+/[\w.-]+$")  # owner/name
    base: str = Field(pattern=SHA)
    head: str = Field(pattern=SHA)
    tests: dict[str, str] = Field(max_length=MAX_TEST_FILES)  # path in the repository: source
    static: bool = False  # whether to run the static job, which no backend runs yet
    repeats: int = Field(default=3, ge=1, le=MAX_REPEATS)
    config: RepoConfig
    time_limit_s: int = Field(gt=0)

    @field_validator("tests")
    @classmethod
    def _tests_stay_in_the_repository(cls, tests: dict[str, str]) -> dict[str, str]:
        for name in tests:
            path = PurePosixPath(name)
            if path.is_absolute() or ".." in path.parts or path.suffix != ".py":
                raise ValueError("a test file must be a .py path inside the repository")
        return tests


class Frame(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    file: str = Field(min_length=1, max_length=500)  # relative to the repository's root
    line: int = Field(ge=1)
    is_raise: bool  # the line is a `raise` statement


class Repeat(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    outcome: Literal["passed", "failed", "error"]
    exception: str | None = Field(max_length=200, pattern=r"^[A-Za-z_][\w.]*$")
    frame: Frame | None  # the innermost frame in the repository's own files
    output: str = Field(max_length=sandbox.OUTPUT_LIMIT)


class Results(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, frozen=True)

    base: list[Repeat] = Field(max_length=MAX_REPEATS)
    head: list[Repeat] = Field(max_length=MAX_REPEATS)


def parse_results(raw: bytes, repeats: int) -> Results:
    """Parse results a sandbox wrote. Anything outside the schema is rejected."""
    if len(raw) > MAX_RESULTS_BYTES:
        raise ExecutionError("the results are larger than the cap")
    try:
        results = Results.model_validate_json(raw)
    except ValidationError:
        raise ExecutionError("the results do not match the schema") from None
    if len(results.base) != repeats or len(results.head) != repeats:
        raise ExecutionError("the results do not have one entry per repeat")
    return results


class Executor(Protocol):
    """Runs a bundle's tests at base and at head. Raises ExecutionError when there are no
    results."""

    def execute(self, bundle: Bundle) -> Results: ...


class DockerExecutor:
    """Runs bundles for one repository: its local git clone, in its pinned image. A bundle for
    another repository fails on export: its commits are not in the clone."""

    def __init__(self, source: Path, image: str, *, docker: str = "docker") -> None:
        if not PINNED_IMAGE.fullmatch(image):
            raise ValueError("the image must be pinned, by image id or by digest")
        self._source = source
        self._image = image
        self._docker = docker

    def execute(self, bundle: Bundle) -> Results:
        if bundle.static:
            raise ExecutionError("the static job is not built yet")
        deadline = time.monotonic() + bundle.time_limit_s
        with tempfile.TemporaryDirectory(prefix="revi-exec-", ignore_cleanup_errors=True) as tmp:
            work = Path(tmp)
            for side, sha in (("base", bundle.base), ("head", bundle.head)):
                self._export(sha, work / side)
            (work / "plugin").mkdir()
            shutil.copyfile(sandbox.__file__, work / "plugin" / f"{sandbox.PLUGIN}.py")
            (work / "bundle.json").write_text(bundle.model_dump_json())
            self._run(work, "install", deadline)
            self._run(work, "test", deadline)
            return parse_results(_read_regular_file(work / "results.json"), bundle.repeats)

    def _export(self, sha: str, dest: Path) -> None:
        archive = subprocess.run(
            ["git", "-C", str(self._source), "archive", "--format=tar", sha],
            capture_output=True,
            check=False,
        )
        if archive.returncode != 0:
            raise ExecutionError(f"commit {sha} is not in the repository")
        # shortcut: an archive has no .git, so setuptools-scm projects need
        # SETUPTOOLS_SCM_PRETEND_VERSION in their install command; clone if one needs history.
        try:
            with tarfile.open(fileobj=io.BytesIO(archive.stdout)) as tar:
                tar.extractall(dest, filter="data")  # refuses links and paths leading outside
        except tarfile.TarError as error:
            raise ExecutionError(f"commit {sha} cannot be exported", detail=str(error)) from None

    def _run(self, work: Path, phase: Literal["install", "test"], deadline: float) -> None:
        """Run one phase of the sandbox. Only the install phase has the network."""
        name = f"revi-exec-{uuid.uuid4().hex[:12]}"
        command = [
            self._docker,
            "run",
            "--rm",
            "--name",
            name,
            "--pull",
            "never",
            "--user",
            f"{os.getuid()}:{os.getgid()}",
            "--cap-drop",
            "ALL",
            "--security-opt",
            "no-new-privileges",
            "--pids-limit",
            PIDS_LIMIT,
            "--memory",
            MEMORY_LIMIT,
            "--env",
            "HOME=/tmp",
            "--volume",
            f"{work}:/work",
            *([] if phase == "install" else ["--network", "none"]),
            self._image,
            "python",
            f"/work/plugin/{sandbox.PLUGIN}.py",
            phase,
            "/work",
        ]
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ExecutionTimeout("execution timeout")
        with tempfile.TemporaryFile() as output:
            try:
                done = subprocess.run(
                    command, stdout=output, stderr=subprocess.STDOUT, timeout=remaining, check=False
                )
            except FileNotFoundError:
                raise ExecutionError("docker is not installed") from None
            except BaseException as error:
                # The client is gone on a timeout or an interrupt; the container may not be.
                subprocess.run([self._docker, "rm", "-f", name], capture_output=True, check=False)
                if isinstance(error, subprocess.TimeoutExpired):
                    raise ExecutionTimeout("execution timeout") from None
                raise
            if done.returncode != 0:
                reason = (
                    "dependency install failed" if phase == "install" else "the tests did not run"
                )
                raise ExecutionError(reason, detail=_tail(output))


def _tail(file: IO[bytes]) -> str:
    file.seek(max(0, file.seek(0, io.SEEK_END) - DETAIL_BYTES))
    return file.read().decode("utf-8", "replace")


def _read_regular_file(path: Path) -> bytes:
    """Read a file the sandbox wrote: a link or a FIFO there must not touch the host."""
    try:
        fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    except OSError:
        raise ExecutionError("the sandbox wrote no results") from None
    with os.fdopen(fd, "rb") as file:
        if not stat.S_ISREG(os.fstat(fd).st_mode):
            raise ExecutionError("the results are not a regular file")
        return file.read(MAX_RESULTS_BYTES + 1)

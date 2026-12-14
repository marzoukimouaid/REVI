"""REVI's client for any OpenAI-compatible chat endpoint.

`LLMClient.call` sends messages, asks for JSON matching a Pydantic schema, and returns the
validated object plus its token usage.
"""

import hashlib
import json
import logging
import random
import threading
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal, TypedDict

import httpx2
import psycopg
from psycopg.types.json import Jsonb
from pydantic import BaseModel, ConfigDict, Field, SecretStr, ValidationError

from revi.logs import REDACTED, redact

log = logging.getLogger("revi.llm")

MAX_ATTEMPTS = 4  # one try and three retries
BACKOFF_BASE_S = 1.0
MAX_RETRY_AFTER_S = 120.0  # a longer wait would hold a worker; the call fails instead
MINUTE_S = 60.0
DAY_S = 86_400.0

PROMPTS_DIR = Path(__file__).parent / "prompts"
REPAIR_PROMPT = (PROMPTS_DIR / "repair.txt").read_text(encoding="utf-8").strip()

Outcome = Literal["ok", "invalid_output", "error"]


class LLMError(Exception):
    """A call that ended without a validated object.

    The message is a short reason, safe to log. `detail` holds the provider's own words, which
    may quote the request, so it goes only into the call's record.
    """

    def __init__(self, reason: str, detail: str | None = None) -> None:
        super().__init__(reason)
        self.detail = detail


class Message(TypedDict):
    role: Literal["system", "user", "assistant"]
    content: str


@dataclass(frozen=True)
class Endpoint:
    base_url: str  # e.g. http://127.0.0.1:11434/v1 for Ollama
    model: str
    api_key: SecretStr | None = None


@dataclass(frozen=True)
class BudgetScope:
    """What a call is charged to. The budget ledger hangs off this later."""

    run_id: int | None = None
    step_id: int | None = None


@dataclass(frozen=True)
class Usage:
    """The tokens the model reports for a call. A cached answer reports its recording's."""

    input_tokens: int
    output_tokens: int
    cached: bool = False  # every answer came from a recording, so nothing was spent

    def __add__(self, other: "Usage") -> "Usage":
        return Usage(
            self.input_tokens + other.input_tokens,
            self.output_tokens + other.output_tokens,
            self.cached and other.cached,
        )


class Limits(BaseModel):
    """A provider's limits for one API key. None means no limit."""

    model_config = ConfigDict(frozen=True)

    requests_per_minute: int | None = Field(default=None, gt=0)
    tokens_per_minute: int | None = Field(default=None, gt=0)
    requests_per_day: int | None = Field(default=None, gt=0)
    tokens_per_day: int | None = Field(default=None, gt=0)


@dataclass
class _Use:
    """One request in the limiter's windows. Its tokens start as an estimate."""

    at: float
    tokens: int


class RateLimiter:
    """Requests and tokens per minute and per day, for one API key: every client of a key
    shares its one limiter.

    A minute limit makes a request wait for room. A used-up daily limit fails the request at
    once, because waiting for it would hold a worker for hours.
    """

    # shortcut: the windows live in this process, so they restart empty and aren't shared
    # between processes; count from llm_calls (with a key fingerprint) once several run.

    def __init__(
        self,
        limits: Limits,
        *,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
    ) -> None:
        self._limits = limits
        self._clock = clock
        self._sleep = sleep
        self._uses: deque[_Use] = deque()  # the last day's requests, oldest first
        self._lock = threading.Lock()

    def acquire(self, tokens: int) -> _Use:
        """Wait for room for one request of about `tokens`. The caller corrects the count."""
        tpm = self._limits.tokens_per_minute
        if tpm is not None and tokens > tpm:
            raise LLMError("the call is larger than the key's tokens-per-minute limit")
        while True:
            with self._lock:
                now = self._clock()
                while self._uses and self._uses[0].at <= now - DAY_S:
                    self._uses.popleft()
                self._refuse_past_daily_limits(tokens)
                wait = self._minute_wait(now, tokens)
                if wait <= 0:
                    use = _Use(now, tokens)
                    self._uses.append(use)
                    return use
            self._sleep(wait)

    def settle(self, use: _Use, tokens: int) -> None:
        """Replace a request's estimate with the tokens it really used."""
        with self._lock:
            use.tokens = tokens

    def _refuse_past_daily_limits(self, tokens: int) -> None:
        rpd, tpd = self._limits.requests_per_day, self._limits.tokens_per_day
        if rpd is not None and len(self._uses) >= rpd:
            raise LLMError("the key's daily request limit is used up")
        if tpd is not None and sum(use.tokens for use in self._uses) + tokens > tpd:
            raise LLMError("the key's daily token limit is used up")

    def _minute_wait(self, now: float, tokens: int) -> float:
        """How long until a request of `tokens` fits in the last minute's limits."""
        minute = [use for use in self._uses if use.at > now - MINUTE_S]
        wait = 0.0
        rpm = self._limits.requests_per_minute
        if rpm is not None and len(minute) >= rpm:
            wait = minute[len(minute) - rpm].at + MINUTE_S - now
        tpm = self._limits.tokens_per_minute
        if tpm is not None:
            excess = sum(use.tokens for use in minute) + tokens - tpm
            for use in minute:  # oldest first: wait until enough of them leave the window
                if excess <= 0:
                    break
                excess -= use.tokens
                wait = max(wait, use.at + MINUTE_S - now)
        return wait


@dataclass(frozen=True)
class Result[T: BaseModel]:
    output: T
    usage: Usage


class _ChatMessage(BaseModel):
    content: str | None = None


class _Choice(BaseModel):
    message: _ChatMessage


class _TokenUsage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0


class _Completion(BaseModel):
    """The part of an OpenAI-compatible chat completion that REVI reads."""

    choices: list[_Choice] = Field(min_length=1)
    usage: _TokenUsage = _TokenUsage()


@dataclass(frozen=True)
class _Attempt:
    content: str
    usage: Usage
    problem: str | None  # why the content didn't validate


class LLMClient:
    def __init__(
        self,
        conn: psycopg.Connection[Any],
        endpoint: Endpoint,
        *,
        http: httpx2.Client | None = None,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], None] = time.sleep,
        rng: Callable[[], float] = random.random,  # jitter only, never security
        limiter: RateLimiter | None = None,
        timeout_s: float = 120.0,  # per request; a local model can take a while to answer
        temperature: float = 0.0,
        replay: bool = False,
    ) -> None:
        """In replay mode, every answer comes from a recording and the network is never used."""
        self._conn = conn
        self._endpoint = endpoint
        self._http = http or httpx2.Client()
        self._clock = clock
        self._sleep = sleep
        self._rng = rng
        self._temperature = temperature
        self._replay = replay
        self._limiter = limiter
        self._timeout = httpx2.Timeout(timeout_s, connect=min(timeout_s, 10.0))

    def call[T: BaseModel](
        self, messages: list[Message], schema: type[T], scope: BudgetScope
    ) -> Result[T]:
        """Ask for an object matching `schema`. Invalid output gets exactly one repair attempt."""
        output, first = self._attempt(messages, schema, scope)
        if output is not None:
            return Result(output, first.usage)
        repair: list[Message] = [
            *messages,
            {"role": "assistant", "content": first.content},
            {"role": "user", "content": REPAIR_PROMPT.format(problem=first.problem)},
        ]
        output, second = self._attempt(repair, schema, scope)
        if output is None:
            raise LLMError("invalid model output")
        return Result(output, first.usage + second.usage)

    def _attempt[T: BaseModel](
        self, messages: list[Message], schema: type[T], scope: BudgetScope
    ) -> tuple[T | None, _Attempt]:
        """One recorded call: the validated object, or None and the reason it didn't validate."""
        started = self._clock()
        prompt = {
            "messages": messages,
            "response_format": {
                "type": "json_schema",
                "json_schema": {"name": schema.__name__, "schema": schema.model_json_schema()},
            },
        }
        params = {"temperature": self._temperature}
        prompt_hash = _hash(prompt)
        body = {"model": self._endpoint.model, **prompt, **params}
        recording = None
        # Outside replay, only deterministic calls are answered from recordings: a sampled
        # call asked twice must give two samples.
        if self._replay or self._temperature == 0:
            recording = self._conn.execute(
                "SELECT response FROM llm_calls"
                " WHERE model = %s AND prompt_hash = %s AND params = %s AND response IS NOT NULL"
                " ORDER BY id LIMIT 1",
                (self._endpoint.model, prompt_hash, Jsonb(params)),
            ).fetchone()
        cache_hit = recording is not None
        if self._replay and not cache_hit:
            raise LLMError("replay: no recording for this call")

        def record(
            response: Any, usage: Usage, outcome: Outcome, error: LLMError | None = None
        ) -> None:
            row = self._conn.execute(
                "INSERT INTO llm_calls (run_id, step_id, model, prompt_hash, params, request,"
                " response, input_tokens, output_tokens, latency_ms, outcome, error, cache_hit)"
                " VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (
                    scope.run_id,
                    scope.step_id,
                    self._endpoint.model,
                    prompt_hash,
                    Jsonb(params),
                    Jsonb(body),
                    None if response is None else Jsonb(response),
                    usage.input_tokens,
                    usage.output_tokens,
                    round((self._clock() - started) * 1000),
                    outcome,
                    error and ": ".join(filter(None, [str(error), error.detail])),
                    cache_hit,
                ),
            ).fetchone()
            ids = {"llm_call_id": row and row[0], "run_id": scope.run_id, "step_id": scope.step_id}
            log.info("llm call ended: %s%s", outcome, " (cached)" if cache_hit else "", extra=ids)

        use = None
        try:
            if recording:
                raw = recording[0]
            else:
                response, use = self._post(body)
                raw = response.json()
            reply = _Completion.model_validate(raw)
        except LLMError as error:
            record(None, Usage(0, 0), "error", error)
            raise
        except (ValueError, ValidationError):  # the body isn't JSON, or isn't a completion
            error = LLMError("malformed response from the endpoint")
            record(None, Usage(0, 0), "error", error)
            raise error from None
        usage = Usage(reply.usage.prompt_tokens, reply.usage.completion_tokens, cache_hit)
        if self._limiter and use:
            self._limiter.settle(use, usage.input_tokens + usage.output_tokens)
        content = reply.choices[0].message.content or ""
        try:
            output = schema.model_validate_json(content)
        except ValidationError as error:
            record(raw, usage, "invalid_output")
            return None, _Attempt(content, usage, _describe(error))
        record(raw, usage, "ok")
        return output, _Attempt(content, usage, None)

    def _post(self, body: dict[str, Any]) -> tuple[httpx2.Response, _Use | None]:
        """POST the request, retrying only 429s, 5xx errors and timeouts. Each attempt waits
        for room in the key's rate limits; the last one's limiter entry is returned."""
        headers: dict[str, str] = {}
        if self._endpoint.api_key:
            headers["Authorization"] = f"Bearer {self._endpoint.api_key.get_secret_value()}"
        url = self._endpoint.base_url.rstrip("/") + "/chat/completions"
        estimate = len(json.dumps(body)) // 4  # about 4 characters a token
        for attempt in range(1, MAX_ATTEMPTS + 1):
            use = self._limiter.acquire(estimate) if self._limiter else None
            wait = None
            try:
                response = self._http.post(url, json=body, headers=headers, timeout=self._timeout)
            except httpx2.TimeoutException:
                problem = "timed out"
            except httpx2.HTTPError as error:
                raise LLMError(f"cannot reach the endpoint ({type(error).__name__})") from None
            else:
                if response.is_success:
                    return response, use
                problem = f"HTTP {response.status_code}"
                if response.status_code != 429 and response.status_code < 500:
                    raise LLMError(problem, detail=self._quote(response.text))
                wait = _retry_after(response)
                if wait is not None and wait > MAX_RETRY_AFTER_S:
                    raise LLMError(f"{problem}: the endpoint asked to wait {wait:.0f} s")
            if attempt == MAX_ATTEMPTS:
                raise LLMError(f"{problem} after {attempt} attempts")
            if wait is None:
                # Half the exponential delay is fixed and half random: waits grow, and spread.
                wait = BACKOFF_BASE_S * 2 ** (attempt - 1) * (0.5 + self._rng() / 2)
            self._sleep(wait)
        raise AssertionError("unreachable")

    def _quote(self, text: str) -> str:
        """The start of a provider's error text, with the key and anything key-like removed."""
        if self._endpoint.api_key:
            text = text.replace(self._endpoint.api_key.get_secret_value(), REDACTED)
        return redact(" ".join(text.split()))[:200]


def _retry_after(response: httpx2.Response) -> float | None:
    # shortcut: only the delay-in-seconds form is read; an HTTP date falls back to backoff.
    try:
        return max(0.0, float(response.headers["retry-after"]))
    except (KeyError, ValueError):
        return None


def _describe(error: ValidationError) -> str:
    """Where and how output failed validation, without quoting the output itself."""
    problems = error.errors(include_input=False, include_url=False)
    return "; ".join(
        f"{'.'.join(str(part) for part in p['loc']) or 'reply'}: {p['msg']}" for p in problems
    )


def _hash(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()

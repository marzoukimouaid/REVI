"""The LLM client, driven against a fake OpenAI-compatible server and a real Postgres.

The fake server answers from a script, one entry per request, and keeps every request it got.
Time is fake too: sleeping advances the clock, so waits are asserted, never waited.
"""

import json
from collections.abc import Callable
from typing import Any

import httpx2
import psycopg
import pytest
from psycopg.rows import dict_row
from pydantic import BaseModel, SecretStr

from revi.llm import BudgetScope, Endpoint, Limits, LLMClient, LLMError, Message, RateLimiter
from revi.migrations import migrate

KEY = "sk-test-0123456789abcdefSECRET"
QUESTION: list[Message] = [{"role": "user", "content": "What is 2 + 2?"}]


class Answer(BaseModel):
    answer: int


def completion(content: str, input_tokens: int = 10, output_tokens: int = 5) -> httpx2.Response:
    return httpx2.Response(
        200,
        json={
            "choices": [{"message": {"role": "assistant", "content": content}}],
            "usage": {"prompt_tokens": input_tokens, "completion_tokens": output_tokens},
        },
    )


Reply = httpx2.Response | type[httpx2.TransportError]


class FakeServer:
    """Answers each request with the next scripted reply; an exception class is raised."""

    def __init__(self, *replies: Reply) -> None:
        self.replies = list(replies)
        self.requests: list[httpx2.Request] = []

    def handle(self, request: httpx2.Request) -> httpx2.Response:
        self.requests.append(request)
        assert self.replies, "the client sent more requests than the script has replies"
        reply = self.replies.pop(0)
        if isinstance(reply, type):
            raise reply("timed out", request=request)
        return reply

    def bodies(self) -> list[dict[str, Any]]:
        return [json.loads(request.content) for request in self.requests]


class FakeTime:
    def __init__(self) -> None:
        self.now = 1000.0
        self.sleeps: list[float] = []

    def clock(self) -> float:
        return self.now

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.now += seconds


@pytest.fixture
def store(conn: psycopg.Connection[Any]) -> psycopg.Connection[Any]:
    migrate(conn)
    return conn


@pytest.fixture
def time() -> FakeTime:
    return FakeTime()


MakeClient = Callable[..., LLMClient]


@pytest.fixture
def client_for(store: psycopg.Connection[Any], time: FakeTime) -> MakeClient:
    def make(server: FakeServer, model: str = "test-model", **options: Any) -> LLMClient:
        endpoint = Endpoint("http://llm.test/v1", model, SecretStr(KEY))
        return LLMClient(
            store,
            endpoint,
            http=httpx2.Client(transport=httpx2.MockTransport(server.handle)),
            clock=time.clock,
            sleep=time.sleep,
            **options,
        )

    return make


def test_a_call_returns_the_validated_object_and_its_usage(client_for: MakeClient) -> None:
    server = FakeServer(completion('{"answer": 4}', input_tokens=12, output_tokens=3))

    result = client_for(server).call(QUESTION, Answer, BudgetScope())

    assert result.output == Answer(answer=4)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (12, 3)
    [request] = server.requests
    assert request.url == "http://llm.test/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {KEY}"
    [body] = server.bodies()
    assert body["model"] == "test-model"
    assert body["messages"] == QUESTION
    assert body["temperature"] == 0
    assert body["response_format"]["json_schema"]["schema"] == Answer.model_json_schema()


def recorded_calls(conn: psycopg.Connection[Any]) -> list[dict[str, Any]]:
    with conn.cursor(row_factory=dict_row) as cursor:
        return cursor.execute("SELECT * FROM llm_calls ORDER BY id").fetchall()


def test_every_call_is_recorded_for_replay_without_the_key(
    client_for: MakeClient, store: psycopg.Connection[Any]
) -> None:
    server = FakeServer(completion('{"answer": 4}', input_tokens=12, output_tokens=3))

    client_for(server).call(QUESTION, Answer, BudgetScope(run_id=7, step_id=42))

    [call] = recorded_calls(store)
    assert (call["run_id"], call["step_id"], call["model"]) == (7, 42, "test-model")
    assert len(call["prompt_hash"]) == 64
    assert (call["input_tokens"], call["output_tokens"]) == (12, 3)
    assert call["latency_ms"] >= 0
    assert (call["outcome"], call["cache_hit"]) == ("ok", False)
    assert call["request"] == server.bodies()[0]
    assert call["response"]["choices"][0]["message"]["content"] == '{"answer": 4}'
    assert KEY not in json.dumps(call, default=str)


def test_a_429_is_retried_after_the_delay_the_server_asks_for(
    client_for: MakeClient, time: FakeTime
) -> None:
    server = FakeServer(
        httpx2.Response(429, headers={"Retry-After": "7"}), completion('{"answer": 4}')
    )

    result = client_for(server).call(QUESTION, Answer, BudgetScope())

    assert result.output == Answer(answer=4)
    assert len(server.requests) == 2
    assert time.sleeps == [7]


def test_5xx_errors_and_timeouts_are_retried_with_growing_jittered_backoff(
    client_for: MakeClient, time: FakeTime
) -> None:
    server = FakeServer(
        httpx2.Response(500),
        httpx2.ReadTimeout,
        httpx2.Response(503),
        completion('{"answer": 4}'),
    )
    jitter = iter([0.0, 1.0, 0.5])

    result = client_for(server, rng=lambda: next(jitter)).call(QUESTION, Answer, BudgetScope())

    assert result.output == Answer(answer=4)
    # Each wait is between half and all of 1 s, 2 s, 4 s: exponential, then jittered.
    assert time.sleeps == [0.5, 2.0, 3.0]


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (httpx2.Response(401, json={"error": f"Incorrect API key: {KEY}"}), "HTTP 401"),
        (httpx2.Response(400, json={"error": "unsupported response_format"}), "HTTP 400"),
        (httpx2.ConnectError, "cannot reach the endpoint"),
        (httpx2.Response(200, text="<html>not a completion</html>"), "malformed response"),
    ],
)
def test_any_other_error_fails_fast_with_a_reason_that_never_shows_the_key(
    client_for: MakeClient,
    store: psycopg.Connection[Any],
    time: FakeTime,
    reply: Reply,
    reason: str,
) -> None:
    server = FakeServer(reply)

    with pytest.raises(LLMError, match=reason) as failed:
        client_for(server).call(QUESTION, Answer, BudgetScope())

    assert (len(server.requests), time.sleeps) == (1, [])
    assert KEY not in str(failed.value)
    [call] = recorded_calls(store)
    assert call["outcome"] == "error"
    assert call["error"].startswith(str(failed.value))
    assert KEY not in json.dumps(call, default=str)


def test_the_providers_error_text_is_recorded_but_kept_out_of_the_reason(
    client_for: MakeClient, store: psycopg.Connection[Any]
) -> None:
    """The reason is logged; the provider's words may quote the request, so only the record
    keeps them."""
    server = FakeServer(httpx2.Response(400, text="messages[0].content is too long"))

    with pytest.raises(LLMError) as failed:
        client_for(server).call(QUESTION, Answer, BudgetScope())

    assert str(failed.value) == "HTTP 400"
    [call] = recorded_calls(store)
    assert call["error"] == "HTTP 400: messages[0].content is too long"


def test_retries_stop_after_the_last_attempt(
    client_for: MakeClient, store: psycopg.Connection[Any], time: FakeTime
) -> None:
    server = FakeServer(*[httpx2.Response(503)] * 4)

    with pytest.raises(LLMError, match="HTTP 503 after 4 attempts"):
        client_for(server).call(QUESTION, Answer, BudgetScope())

    assert len(time.sleeps) == 3
    [call] = recorded_calls(store)
    assert call["outcome"] == "error"


def test_invalid_output_gets_one_repair_attempt(
    client_for: MakeClient, store: psycopg.Connection[Any]
) -> None:
    server = FakeServer(
        completion('{"answer": "four"}', input_tokens=10, output_tokens=5),
        completion('{"answer": 4}', input_tokens=20, output_tokens=3),
    )

    result = client_for(server).call(QUESTION, Answer, BudgetScope())

    assert result.output == Answer(answer=4)
    assert (result.usage.input_tokens, result.usage.output_tokens) == (30, 8)
    *conversation, repair = server.bodies()[1]["messages"]
    assert conversation == [*QUESTION, {"role": "assistant", "content": '{"answer": "four"}'}]
    assert repair["role"] == "user"
    assert "answer: Input should be a valid integer" in repair["content"]
    calls = recorded_calls(store)
    assert [(c["outcome"], c["response"] is None) for c in calls] == [
        ("invalid_output", False),
        ("ok", False),
    ]


def test_a_second_invalid_output_ends_as_invalid_model_output(
    client_for: MakeClient, store: psycopg.Connection[Any]
) -> None:
    server = FakeServer(completion("not json"), completion('{"answer": "four"}'))

    with pytest.raises(LLMError, match=r"^invalid model output$"):
        client_for(server).call(QUESTION, Answer, BudgetScope())

    assert len(server.requests) == 2
    assert [c["outcome"] for c in recorded_calls(store)] == ["invalid_output"] * 2


def test_a_failed_call_is_recorded_without_a_response(
    client_for: MakeClient, store: psycopg.Connection[Any]
) -> None:
    with pytest.raises(LLMError):
        client_for(FakeServer(httpx2.Response(400))).call(QUESTION, Answer, BudgetScope())

    assert store.execute("SELECT count(*) FROM llm_calls WHERE response IS NULL").fetchone() == (1,)


def test_an_identical_call_is_answered_from_the_cache(
    client_for: MakeClient, store: psycopg.Connection[Any]
) -> None:
    server = FakeServer(completion('{"answer": 4}', input_tokens=12, output_tokens=3))
    client = client_for(server)
    first = client.call(QUESTION, Answer, BudgetScope())

    again = client.call(QUESTION, Answer, BudgetScope())

    assert len(server.requests) == 1
    assert again.output == Answer(answer=4)
    assert (first.usage.cached, again.usage.cached) == (False, True)
    assert (again.usage.input_tokens, again.usage.output_tokens) == (12, 3)
    assert [c["cache_hit"] for c in recorded_calls(store)] == [False, True]


@pytest.mark.parametrize(
    ("first", "second"),
    [({"model": "model-a"}, {"model": "model-b"}), ({}, {"temperature": 0.7})],
)
def test_a_call_with_another_model_or_parameter_is_not_answered_from_the_cache(
    client_for: MakeClient, first: dict[str, Any], second: dict[str, Any]
) -> None:
    client_for(FakeServer(completion('{"answer": 4}')), **first).call(
        QUESTION, Answer, BudgetScope()
    )
    server = FakeServer(completion('{"answer": 4}'))

    client_for(server, **second).call(QUESTION, Answer, BudgetScope())

    assert len(server.requests) == 1


def test_replay_answers_a_repaired_call_exactly_without_the_network(client_for: MakeClient) -> None:
    live = client_for(
        FakeServer(
            completion('{"answer": "four"}', input_tokens=10, output_tokens=5),
            completion('{"answer": 4}', input_tokens=20, output_tokens=3),
        )
    ).call(QUESTION, Answer, BudgetScope())
    offline = FakeServer()

    replayed = client_for(offline, replay=True).call(QUESTION, Answer, BudgetScope())

    assert offline.requests == []
    assert replayed.output == live.output
    assert (replayed.usage.input_tokens, replayed.usage.output_tokens) == (30, 8)
    assert replayed.usage.cached


def test_replay_without_a_recording_is_an_error(client_for: MakeClient) -> None:
    offline = FakeServer()

    with pytest.raises(LLMError, match="no recording"):
        client_for(offline, replay=True).call(QUESTION, Answer, BudgetScope())

    assert offline.requests == []


def ask(n: int) -> list[Message]:
    """A distinct question each time, so no answer comes from the cache."""
    return [{"role": "user", "content": f"What is {n} + {n}?"}]


def test_the_limiter_waits_for_room_under_the_requests_per_minute(
    client_for: MakeClient, time: FakeTime
) -> None:
    server = FakeServer(*[completion('{"answer": 4}')] * 3)
    limiter = RateLimiter(Limits(requests_per_minute=2), clock=time.clock, sleep=time.sleep)
    client = client_for(server, limiter=limiter)

    for n in range(3):
        client.call(ask(n), Answer, BudgetScope())

    assert time.sleeps == [60]
    assert len(server.requests) == 3


def test_the_limiter_waits_for_room_under_the_tokens_per_minute(
    client_for: MakeClient, time: FakeTime
) -> None:
    server = FakeServer(*[completion('{"answer": 4}', input_tokens=70, output_tokens=10)] * 2)
    limiter = RateLimiter(Limits(tokens_per_minute=100), clock=time.clock, sleep=time.sleep)
    client = client_for(server, limiter=limiter)
    client.call(ask(1), Answer, BudgetScope())
    time.now += 45

    client.call(ask(2), Answer, BudgetScope())

    # The first call's 80 tokens leave the one-minute window 15 s later.
    assert time.sleeps == [15]


@pytest.mark.parametrize(
    "limits", [Limits(requests_per_day=1), Limits(tokens_per_day=100)], ids=["requests", "tokens"]
)
def test_a_used_up_daily_limit_fails_fast(
    client_for: MakeClient, time: FakeTime, limits: Limits
) -> None:
    server = FakeServer(completion('{"answer": 4}', input_tokens=70, output_tokens=10))
    client = client_for(server, limiter=RateLimiter(limits, clock=time.clock, sleep=time.sleep))
    client.call(ask(1), Answer, BudgetScope())

    with pytest.raises(LLMError, match=r"daily .* limit"):
        client.call(ask(2), Answer, BudgetScope())

    assert (len(server.requests), time.sleeps) == (1, [])


def test_a_retry_after_too_long_to_wait_for_fails_with_the_reason(
    client_for: MakeClient, time: FakeTime
) -> None:
    server = FakeServer(httpx2.Response(429, headers={"Retry-After": "3600"}))

    with pytest.raises(LLMError, match="HTTP 429: the endpoint asked to wait 3600 s"):
        client_for(server).call(QUESTION, Answer, BudgetScope())

    assert time.sleeps == []


def test_every_request_carries_the_client_timeout(client_for: MakeClient) -> None:
    server = FakeServer(completion('{"answer": 4}'))

    client_for(server, timeout_s=30).call(QUESTION, Answer, BudgetScope())

    [request] = server.requests
    assert request.extensions["timeout"]["read"] == 30


def test_a_call_above_temperature_0_is_never_answered_from_the_cache(
    client_for: MakeClient,
) -> None:
    """Sampling twice must give two samples: the repeatability run depends on it."""
    server = FakeServer(completion('{"answer": 4}'), completion('{"answer": 5}'))
    client = client_for(server, temperature=0.7)

    answers = [client.call(QUESTION, Answer, BudgetScope()).output.answer for _ in range(2)]

    assert answers == [4, 5]

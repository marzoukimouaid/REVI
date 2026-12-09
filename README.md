# REVI

REVI reviews Python pull requests and comments only when it can show the problem: it writes a test, runs it on your branch and on main, and posts what happened.

REVI is being rebuilt. The first version is kept under the `v0-legacy` tag.

## Running it locally

You need Docker with Compose, Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
docker compose up --build
```

Compose starts Postgres, applies the database migrations, then serves the API on port 8000 of 127.0.0.1. The health endpoint reports whether the database is reachable:

```bash
curl http://127.0.0.1:8000/healthz
```

## Settings

Every setting is an environment variable with the `REVI_` prefix. They are checked at startup, and a missing or unsafe value stops the process with a message naming the variable.

| Variable | Default | Meaning |
|---|---|---|
| `REVI_DATABASE_URL` | required | A `postgresql://` URL. In production its password must be at least 16 characters. |
| `REVI_ENV` | `production` | `development` or `production`. |
| `REVI_LOG_LEVEL` | `INFO` | `DEBUG`, `INFO`, `WARNING` or `ERROR`. Logs are JSON lines on standard error. |
| `REVI_API_HOST` | `127.0.0.1` | The address the API listens on. |
| `REVI_API_PORT` | `8000` | The port the API listens on. |
| `REVI_LLM_BASE_URL` | `http://127.0.0.1:11434/v1` | Any OpenAI-compatible endpoint. The default is Ollama on this machine. |
| `REVI_LLM_MODEL` | none | The model to call. Needed only by the commands that call a model. |
| `REVI_LLM_API_KEY` | none | The endpoint's key. It is sent only over `https://` or to this machine, and never logged or stored. |
| `REVI_LLM_LIMITS` | no limits | The key's rate limits as JSON, for example `{"requests_per_minute": 30, "tokens_per_day": 1000000}`. Also `tokens_per_minute` and `requests_per_day`. |
| `REVI_LLM_TIMEOUT_S` | `120` | Seconds to wait for one response. |
| `REVI_GITHUB_TOKEN` | none | A GitHub token for reading public repositories. Needed only to mine pull requests. |

## Asking a model

`revi llm` asks the configured model one question and prints the answer with its token usage. Every call is recorded in the database, so asking the same question again is answered from the recording, and `--replay` answers only from recordings, without the network. It needs a migrated database (`uv run revi migrate`) and the database settings above.

```bash
REVI_LLM_MODEL=qwen2.5:0.5b uv run revi llm "What is the capital of Tunisia?"
```

## Mining pull requests

`revi mine` finds a benchmark repository's runnable pull requests: recently merged, not by a bot, changing Python source, with 10 to 300 changed lines, and with tests that pass 3 times out of 3 at base and at head in the repository's pinned Docker environment. It keeps at most 12, writes them to the repository's pairs file with every other pull request and the reason it was left out, and prints them. A repository is a directory under `bench/repos`, holding its configuration and the Dockerfile of its environment: adding one takes no code.

```bash
REVI_GITHUB_TOKEN=$(gh auth token) uv run revi mine bench/repos/packaging
```

## Development

```bash
uv sync
uv run ruff check && uv run ruff format --check && uv run pyright
```

The tests need a Postgres server on which they can create and drop databases:

```bash
docker run -d --rm --name revi-test-pg -e POSTGRES_PASSWORD=test -p 127.0.0.1:55432:5432 postgres:16-alpine
```

```bash
TEST_DATABASE_URL=postgresql://postgres:test@127.0.0.1:55432/postgres uv run pytest
```

Without `TEST_DATABASE_URL`, the database tests are skipped locally and fail in CI.

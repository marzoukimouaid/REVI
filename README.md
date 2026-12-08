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

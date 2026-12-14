> ⚠️ **HISTORICAL REFERENCE ONLY, DO NOT FOLLOW**
> This file describes the OLD version of the project as it existed before the rewrite/fixes.
> It documents patterns, structure, and decisions that may be wrong, insecure, or deprecated.
> Do NOT use it as guidance for writing new code, fixing bugs, or choosing conventions.
> Use it only to understand what existed and why something may behave the way it does.

# REVI: Legacy Codebase Snapshot

Snapshot taken from the initial commit (`be30f30`, "first commit") of the REVI repository.

## Overview

REVI is an AI-assisted GitHub pull request reviewer. A GitHub App sends pull request webhooks to a Flask backend, which fetches the changed files, asks an LLM to route each file to specialized review agents, runs those agents, computes a verdict, posts a review and comment on the pull request, and may close it. A React dashboard lets users sign in with GitHub and browse their open pull requests, diffs and stored analysis.

### Tech stack

| Area | Technology (locked version) |
|---|---|
| Backend language | Python 3.12 (`.python-version`) |
| Web framework | Flask 3.1.2, Werkzeug 3.1.5, Flask-CORS 6.0.2 |
| Auth | Flask-JWT-Extended 4.7.1, PyJWT 2.11.0 (GitHub App JWT), GitHub OAuth |
| Persistence | Flask-SQLAlchemy 3.1.1, SQLAlchemy 2.0.46, SQLite by default |
| Serialization | marshmallow 4.2.2, Pydantic 2.12.5 (transitive, used directly) |
| LLM / agents | LangChain 1.2.10, langchain-core 1.2.13, langchain-groq 1.1.2, langchain-ollama 1.0.1, LangGraph 1.0.8 |
| HTTP client | requests 2.32.5 |
| Other declared | python-dotenv 1.2.1, dotenv 0.9.9, cryptography 46.0.5, uvicorn 0.40.0 (unused) |
| Backend packaging | `uv` (`pyproject.toml` + `uv.lock`), plus a separate unpinned `requirements.txt` |
| Frontend language | TypeScript 5.9 |
| Frontend framework | React 18.3, React Router 6.30, Vite 5.4 |
| State | Zustand 4.5 (client state), TanStack Query 5.90 (server state) |
| HTTP | axios 1.13 |
| Forms | react-hook-form 7.71, zod 3.25, @hookform/resolvers 3.10 |
| UI | Tailwind CSS 3.4, Recharts 2.15, clsx, tailwind-merge |
| Tooling | ESLint 9 (legacy config format), Prettier 3, Vitest 2.1, Testing Library |

LLM providers in use: Groq (routing, configured by `GROQ_MODEL`) and a local Ollama model `qwen3-vl:8b` (hardcoded for all agents).

## Directory structure

```
revi/
├── .env.example              # Backend env template (secrets are placeholders)
├── .gitignore
├── .python-version           # 3.12
├── __init__.py               # Empty; makes repo root a package (unused)
├── main.py                   # Leftover `uv init` stub that prints a greeting (unused)
├── pyproject.toml            # uv project "github-pr-code-reviewer", dependency list
├── uv.lock                   # Locked Python dependency graph
├── requirements.txt          # Unpinned pip requirements (diverges from pyproject)
├── README.md                 # Setup, auth flow, deploy notes
├── src/                      # Backend; must be the working directory when running
│   ├── __init__.py
│   ├── app.py                # Flask app: config, CORS, DB init, blueprint registration, dev server
│   ├── blueprints/
│   │   ├── auth.py           # /auth: GitHub OAuth, JWT refresh, logout, blocklist loader
│   │   ├── github.py         # /webhook, /pull_requests, /pull_requests/history, /pull_requests/<n>
│   │   └── users.py          # /users: list users, current user; JWT user lookup loader
│   ├── agents/
│   │   ├── __init__.py       # AGENT_REGISTRY: agent id -> class
│   │   ├── base_agent.py     # BaseAgent: LLM factory, prompt run, self-evaluation
│   │   ├── pr_summarizer_agent.py
│   │   ├── code_quality_agent.py
│   │   ├── security_agent.py
│   │   ├── performance_agent.py
│   │   └── architecture_agent.py
│   ├── core/
│   │   └── orchestrator/
│   │       ├── orchestrator_graph.py   # LangGraph: START -> route_files -> run_agents -> END
│   │       ├── orchestrator_node.py    # LLM file routing + sequential agent execution
│   │       └── orchestrator_state.py   # Pydantic state model
│   └── tools/
│       ├── database.py       # Shared SQLAlchemy `db` and JWTManager `jwt` singletons
│       ├── models.py         # User, TokenBlocklist, PullRequestReview
│       ├── schemas.py        # marshmallow UserSchema
│       └── github_webhooks.py  # GithubWebHook: signature check, event handlers, verdict, GitHub API calls
└── frontend/                 # React single-page app
    ├── .env.example          # VITE_API_URL, VITE_WS_URL, VITE_FRONTEND_URL, VITE_GITHUB_CLIENT_ID
    ├── .eslintrc.cjs, .eslintignore, .prettierrc.cjs, .prettierignore
    ├── index.html            # Loads Google Fonts and /src/main.tsx
    ├── package.json, package-lock.json
    ├── postcss.config.cjs, tailwind.config.cjs   # Tailwind theme mapped to CSS variables
    ├── tsconfig.json, tsconfig.app.json, tsconfig.node.json
    ├── vite.config.ts        # Dev server :5173, proxy to :5000, Vitest config
    └── src/
        ├── main.tsx          # React root, QueryClient, BrowserRouter, Query devtools
        ├── App.tsx           # /login route + AuthGate-protected layout
        ├── routes.tsx        # Lazy-loaded pages and nested protected routes
        ├── api/              # axios client and per-resource API modules
        ├── store/            # Zustand stores: auth, agents, notifications
        ├── hooks/            # TanStack Query hooks, useAuth, useWebSocket
        ├── pages/            # Dashboard, PullRequests, PRDetail, Repositories, AgentsMonitor,
        │                     # SecurityFindings, Analytics, Settings, Login
        ├── components/
        │   ├── layout/       # AppLayout, Sidebar, Topbar
        │   ├── common/       # AuthGate, LoadingOverlay, LoadingScreen, StatCard, RiskBadge, RepoChip, Timeline
        │   ├── pr/           # PRDetail header, PRListItem, DiffViewer, AIComment, VerdictCard, RiskScoreBar
        │   ├── agents/       # AgentStatusCard, AgentStatusPanel
        │   ├── analytics/    # Recharts components (not rendered anywhere)
        │   └── ui/           # Badge, Button, Card, Input, Skeleton
        ├── types/            # PR, analysis, diff, comment, agent types
        ├── utils/            # cn, date formatting, unified diff parser, risk score helper
        ├── styles/index.css  # Tailwind layers, CSS variables, custom animations
        └── test/setup.ts     # Imports jest-dom; there are no test files
```

## Architecture

### Components

1. **Flask app** (`src/app.py`): loads `.env` from the repo root, loads `FLASK_`-prefixed env vars into config, sets JWT cookie options, enables CORS for one frontend origin, initializes SQLAlchemy and JWT, runs `db.create_all()` at import time, registers three blueprints, and runs the Flask dev server on `0.0.0.0:5000`.
2. **Auth blueprint**: GitHub OAuth code exchange, user upsert, JWT issuance (header and cookie), refresh and logout with a database blocklist.
3. **GitHub blueprint**: the webhook endpoint plus read endpoints that proxy GitHub's API with the user's OAuth token taken from JWT claims.
4. **`GithubWebHook` class** (`src/tools/github_webhooks.py`): all webhook logic in one class.
5. **Orchestrator** (`src/core/orchestrator`): a two-node LangGraph graph.
6. **Agents** (`src/agents`): five prompt wrappers over a shared base class.
7. **Frontend**: SPA that authenticates through the backend and reads pull request data from it.

### Data flow: pull request webhook

```
GitHub ──POST /webhook──▶ handle_webhook (github.py)
   │                         │ verify X-Hub-Signature-256 (HMAC-SHA256, GITHUB_WEBHOOK_SECRET)
   │                         ▼
   │                 event == "installation" ─▶ store installation id on the matching User
   │                 event == "push"         ─▶ print payload
   │                 event == "pull_request" ─▶ handle_pull_request (any action)
   │                                              │
   │   1. find User by installation id; require stored OAuth token
   │   2. mint installation token (APP_ID + PRIVATE_KEY_PATH, RS256 app JWT); fall back to user OAuth token
   │   3. GET {pr}/files and GET {pr} (diff media type); backfill missing patches from the diff
   │   4. OrchestratorState(files, pr_metadata) ─▶ LangGraph
   │         route_files: Groq LLM returns {"file_agents": {file: [agent ids]}}; fallback = summarizer + quality
   │         run_agents:  for each agent with files: analysis LLM call + self-evaluation LLM call (sequential)
   │   5. _judge_decision(...): rule-based verdict from file names, line counts and regexes
   │      (does not read the agent outputs)
   │   6. save PullRequestReview(routing, agent_outputs, decision as JSON)
   │   7. POST review (APPROVE / COMMENT / REQUEST_CHANGES) and POST an issue comment with the same body
   │   8. if verdict == request_changes: PATCH the pull request to closed
   ▼
 200 {"success": "webhook received"}   (returned only after all of the above finishes)
```

### Data flow: dashboard

```
Login page ─▶ GitHub OAuth (frontend builds URL with VITE_GITHUB_CLIENT_ID, or backend /auth/github/authorize)
GitHub ─▶ redirect to {frontend}/login?code=...&state=...
Login page ─▶ POST /auth/github/callback {code}
Backend ─▶ exchange code, GET /user, upsert User, issue access + refresh JWTs
           (access JWT claims include the GitHub OAuth token), set cookies, return tokens in JSON
Frontend ─▶ keep tokens in Zustand memory, GET /users/current, navigate to /dashboard
Pages ─▶ GET /pull_requests (backend loops over user repos, open PRs, files, diffs on GitHub)
        GET /pull_requests/<n>?repo=owner/name (GitHub data + latest stored PullRequestReview)
```

## Key files

| File | Contents and role |
|---|---|
| `src/app.py` | App setup, env loading, cookie/CORS config, `db.create_all()`, blueprint registration, dev server entry point. |
| `src/tools/database.py` | Module-level `SQLAlchemy()` and `JWTManager()` instances shared by everything. |
| `src/tools/models.py` | ORM models and their `save()`/`delete()` helpers; JSON (de)serialization for review outputs. |
| `src/tools/schemas.py` | marshmallow schema exposing user id, username, email. |
| `src/tools/github_webhooks.py` | `parse_unified_diff()` helper and the `GithubWebHook` class: signature verification, installation/push/pull request handlers, rule-based `_judge_decision`, review/comment posting, PR closing, Markdown comment formatting, installation-token minting. |
| `src/blueprints/auth.py` | OAuth authorize redirect, callback (GET or POST), refresh, logout, `token_in_blocklist_loader`. |
| `src/blueprints/github.py` | Webhook route and three authenticated pull request read routes; module-level `GithubWebHook()` instance. |
| `src/blueprints/users.py` | `user_lookup_loader` (identity = username), `/users/all`, `/users/current`. |
| `src/core/orchestrator/orchestrator_node.py` | Groq LLM factory, routing prompt, JSON parsing with fallback, sequential agent loop. |
| `src/core/orchestrator/orchestrator_graph.py` | Builds and compiles the LangGraph state graph (rebuilt per webhook). |
| `src/core/orchestrator/orchestrator_state.py` | `OrchestratorState` (files, metadata, routing, file_agents, agent_outputs) and an unused `OrchestratorDecision`. |
| `src/agents/base_agent.py` | LLM factory (checks `GROQ_API_KEY`, returns Ollama), `run()` = analysis call + `evaluate()` call that asks for JSON score. |
| `src/agents/*_agent.py` | Each sets `name`, `purpose` (system prompt) and `build_prompt()` that embeds file patches. |
| `frontend/src/api/client.ts` | axios instance with bearer token injection, 401 handling with one refresh retry. |
| `frontend/src/store/auth.store.ts` | In-memory tokens and user; registers refresh/clear handlers with the client. |
| `frontend/src/hooks/useAuth.ts` | OAuth state check (optional) and code exchange. |
| `frontend/src/hooks/useWebSocket.ts` | Connects to `VITE_WS_URL?token=...` and maps events into stores. |
| `frontend/src/components/common/AuthGate.tsx` | Calls `/users/current`; redirects to `/login` on error. |
| `frontend/src/api/pullRequests.api.ts` | Maps backend snake_case PR payloads to the frontend `PullRequest` type; attaches `analysis`. |
| `frontend/src/utils/diff.parser.ts` | Unified diff parser producing files, hunks and numbered lines for `DiffViewer`. |
| `frontend/src/pages/*.tsx` | Route pages; several show hardcoded or placeholder content. |
| `frontend/vite.config.ts` | Dev proxy for `/auth`, `/pull_requests`, `/users`, `/webhook`; Vitest jsdom config. |

## Configuration and environment

### Backend (`.env` at repo root, template in `.env.example`)

| Variable | Read by | Purpose |
|---|---|---|
| `GITHUB_WEBHOOK_SECRET` | `github_webhooks.py` via `os.getenv` | HMAC secret for webhook signatures (**secret**) |
| `GITHUB_CLIENT_ID` | `auth.py` | GitHub OAuth App client id |
| `GITHUB_CLIENT_SECRET` | `auth.py` | GitHub OAuth App secret (**secret**) |
| `APP_ID` | `github_webhooks.py` | GitHub App id, used as JWT issuer |
| `PRIVATE_KEY_PATH` | `github_webhooks.py` | Path to the GitHub App private key PEM (**secret file**) |
| `FLASK_JWT_SECRET_KEY` | Flask config (`from_prefixed_env`) | JWT signing key (**secret**) |
| `FLASK_SQLALCHEMY_DATABASE_URI` | Flask config | Database URL (may contain credentials) |
| `FRONTEND_URL` | `auth.py` via `os.getenv`; `app.py` via `app.config` | OAuth redirect base and CORS origin. Without the `FLASK_` prefix it reaches only `auth.py`. |
| `JWT_COOKIE_SECURE`, `JWT_COOKIE_SAMESITE`, `JWT_COOKIE_CSRF_PROTECT` | `app.py` via `app.config` | Cookie options. Listed without the `FLASK_` prefix in the template, so they do not reach `app.config`. |
| `GROQ_API_KEY` | orchestrator and agents | Groq API key (**secret**); agents require it even though they call Ollama |
| `GROQ_MODEL` | orchestrator and agents | Groq model name; code default `mixtral-8x7b-32768`, template `openai/gpt-oss-120b` |

Ollama is expected at its default local address with the `qwen3-vl:8b` model pulled.

### Frontend (`frontend/.env`)

`VITE_API_URL`, `VITE_WS_URL`, `VITE_FRONTEND_URL`, `VITE_GITHUB_CLIENT_ID` (public client id).

### Commands

| Task | Command |
|---|---|
| Backend install | `uv sync` or `pip install -r requirements.txt` |
| Backend run | `cd src && python app.py` (imports are relative to `src/`) |
| Frontend install | `cd frontend && npm install` |
| Frontend dev | `npm run dev` (port 5173) |
| Frontend build | `npm run build` (`tsc -b && vite build`); fails at the type-check step in this snapshot |
| Frontend lint | `npm run lint`; ESLint 9 cannot find a flat config in this snapshot |
| Frontend test | `npm test` (Vitest); no test files exist |

There are no backend test, lint or format commands.

## Data models

### Database (SQLAlchemy, created with `db.create_all()`, no migrations)

**`users`** (`User`)

| Column | Type | Notes |
|---|---|---|
| `id` | String, PK | UUID4 string |
| `username` | String, not null | GitHub login; used as JWT identity; not unique |
| `email` | String, nullable | GitHub public email |
| `password` | Text, nullable | Hash helpers exist; never set by any route |
| `github_user_id` | BigInteger, unique | |
| `github_installation_id` | BigInteger, unique | Set by `installation` webhook |
| `github_access_token` | Text | GitHub OAuth token, stored as plain text |
| `is_active` | Boolean, default true | Never read |

**`token_blocklist`** (`TokenBlocklist`): `id` int PK, `jti` string (not indexed, nullable), `created_at` DateTime with default `datetime.now()` evaluated at import.

**`pull_request_reviews`** (`PullRequestReview`): `id` UUID string PK, `user_id` FK to `users.id`, `repository` ("owner/name"), `pr_number`, `pr_title`, `pr_url` (HTML URL), `action` (webhook action), `status` (always "completed"), `agent_outputs` (JSON text: `{"routing", "agent_outputs", "decision"}`), `created_at` (UTC naive).

### Orchestrator state (Pydantic)

```python
OrchestratorState(
    files: List[Dict[str, str]],            # filename, status, additions, deletions, patch (all strings)
    pr_metadata: Dict[str, str],            # id, number, title, summary(body), state, action, author, ...
    routing: Dict[str, List[str]],          # agent id -> filenames
    file_agents: Dict[str, List[str]],      # filename -> agent ids
    agent_outputs: Dict[str, Dict[str, str]]  # agent id -> {"agent", "analysis", "evaluation"(dict)}
)
```

### Decision object (from `_judge_decision`)

`final_decision` (`approve` | `comment` | `request_changes`), `confidence` (50–99), `summary` (first 300 chars of PR body or title), `change_overview` (files, file types, lines added/removed, up to 5 key changes), `impact_assessment` (`functional`, `security`, `performance`, `maintainability` in none/low/medium/high, `explanation`), `risk_analysis`, `recommendations`, `final_recommendation`, `suppression_mode`, `trivial_change`, optional `short_message`.

### API endpoints

| Method and path | Auth | Request | Response |
|---|---|---|---|
| `GET /auth/github/authorize` | none | none | 302 to GitHub OAuth (scope `read:user repo admin:repo_hook`, no `state`) |
| `GET/POST /auth/github/callback` | none | `?code=` or JSON `{code}` | `{message, access_token, refresh_token, github_user_id, username, is_new_user}` and JWT cookies |
| `POST /auth/refresh` | refresh JWT | none | `{access_token}` and access cookie (new token has no GitHub claims) |
| `POST /auth/logout` | access JWT | none | `{msg}`; blocklists access jti and refresh jti from cookie; clears cookies |
| `GET /users/all` | access JWT | `?page=&per_page=` (default 1) | `{users: [{id, username, email}]}` |
| `GET /users/current` | access JWT | none | `{user: {username, email}}` |
| `POST /webhook` | HMAC signature | GitHub event payload | `{success: "webhook received"}` or 403 |
| `GET /pull_requests` | access JWT with `github_access_token` claim | none | `{count, pull_requests: [{id, number, title, description, state, created_at, updated_at, author, repository, url, files: [{filename, status, additions, deletions, patch}], unified_diff}]}` |
| `GET /pull_requests/history` | access JWT with `github_user_id` claim | none | `{count, reviews: [{id, repository, pr_number, pr_title, pr_url, action, status, created_at, agent_outputs}]}` |
| `GET /pull_requests/<n>?repo=owner/name` | access JWT with `github_access_token` claim | none | PR fields as above plus `raw_url`/`contents_url` per file, `commits`, `changed_files`, `additions`, `deletions`, `analysis: {verdict, scores: {security, quality, performance, architecture}, timeline, decision, agent_outputs} or null` |

The frontend also calls `GET /agents/status`, `GET /repositories` and a WebSocket at `VITE_WS_URL`; none of these exist on the backend.

### Main frontend types

`PullRequest` (`id`, `number`, `title`, `body`, `state` OPEN/MERGED/CLOSED/ANALYZING, `author`, `baseRef`, `headRef`, `repositoryId` = "owner/name", dates, optional `analysis`), `PRAnalysis` (`verdict` APPROVE/REQUEST_CHANGES/NEEDS_DISCUSSION, `scores`, `riskLevel`, `summary`, `findings`, `timeline`), `DiffFile`/`DiffHunk`/`DiffLine`, `AIComment`, `AgentStatus`.

## Conventions observed

Described as what the old code does, not as recommendations.

**Naming**
- Python: snake_case modules and functions, PascalCase classes, agent ids in snake_case strings. Package name in `pyproject.toml` (`github-pr-code-reviewer`) differs from the product name.
- Frontend: PascalCase component files, camelCase hooks prefixed `use`, API modules named `*.api.ts`, stores `*.store.ts`, types `*.types.ts`, utils `*.utils.ts`. Backend snake_case payloads are mapped to camelCase in the API layer.

**Structure**
- Backend imports are absolute from `src/` (`from tools.models import ...`), so the process must start in `src/`.
- Shared singletons (`db`, `jwt`, the `GithubWebHook` instance) are created at module import; JWT callbacks are registered inside blueprint modules.
- Most webhook behavior lives in one large class; GitHub API calls are made inline with `requests` and repeated header dictionaries.
- Agents follow a template-method pattern: subclasses only provide `name`, `purpose` and `build_prompt()`.

**Error handling and logging**
- Route handlers wrap their whole body in `try/except Exception` and return `{"error": "... {str(e)}"}` with status 500.
- Webhook handlers catch all exceptions, print a message (sometimes a traceback) and return `False`; the HTTP response is 200 regardless.
- Logging is done with `print`, often with emoji and separators. No logging configuration.
- Outbound HTTP calls have no timeouts; non-2xx GitHub responses are often turned into empty lists.
- LLM JSON output is parsed with `json.loads` and falls back to `{"raw": ...}` or a default routing.

**Configuration**
- Mix of `os.getenv` reads at call time and `app.config` reads populated only from `FLASK_`-prefixed env vars.
- `load_dotenv` is called in two places.
- Database schema is created with `db.create_all()` at startup.

**State management (frontend)**
- Server data through TanStack Query hooks (`staleTime` 30 s, `retry` 1, PR list refetch every 30 s).
- Auth tokens and user in a Zustand store held in memory; on reload the session relies on JWT cookies.
- Agents and notifications stores are fed only by the WebSocket hook.
- Some response fields are accessed through `any` casts.

**Styling**
- Tailwind utilities with a dark theme defined as CSS variables and mapped in `tailwind.config.cjs`; `cn()` helper merges classes.

**Testing**
- No backend tests. Frontend has Vitest and Testing Library configured with a setup file but no test files, and `jsdom` is not installed.

**Formatting and linting**
- Frontend: Prettier (double quotes, semicolons, no trailing commas) and an ESLint legacy config. Python: no formatter or linter; indentation mixes spaces and tabs (the orchestrator graph and state files use tabs).

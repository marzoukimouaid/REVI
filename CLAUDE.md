# CLAUDE.md

REVI is being rebuilt from scratch (December 2026). This file is the design: what REVI v1 is, how it is built, how it is measured, and the order of the work. The reason and the rejected alternatives behind each decision are in `docs/decisions.md` (D-01 to D-26). Before changing a decision, read its entry, then record the change there as a new entry.

## The product

REVI is a GitHub App that reviews Python pull requests with **evidence-gated review**: it comments only when it has run something that shows the problem.

1. A pull request is opened or updated.
2. REVI lists a few suspicions about the change.
3. For each suspicion, a bounded agent loop tries to demonstrate it: it writes a small test and runs it on the pull request's head and on its base, in the repository's own GitHub Actions.
4. REVI posts an inline comment only for **evidence**. Everything else stays in the run's trace.
5. Every reviewed commit gets a neutral check run that summarizes what was checked.

REVI's only outputs on GitHub are `COMMENT` reviews and neutral check runs. It never approves, requests changes, blocks or closes.

## The claim

**A verification gate makes cheap models safe to deploy.** REVI-Bench runs the same free model as a single-prompt reviewer, as unchecked suspicions, and behind the gate. The expected result is a trade-off: the gate raises the share of correct comments and lowers recall. That curve is the headline, whichever way the numbers fall.

## Vocabulary

- **Run**: one review of one pull request at one head commit. `(repo, PR, head SHA)` is unique.
- **Step**: a unit of a run. Its output is saved before the next step starts.
- **Candidate**: one suspicion, from static analysis or from the LLM.
- **Evidence**: a tool or test result the gate accepts. There are three types, and they are the only findings REVI posts:
  - **crash**: the test fails 3/3 on head with an exception whose innermost frame lies in lines the pull request changed and is not a `raise` statement. On base the test passes 3/3, or the code under test does not exist there.
  - **regression**: the test passes 3/3 on base and fails 3/3 on head, on behavior the pull request did not set out to change. Whether the change was intended is an LLM judgment, logged with the run. The comment asks "intended?" and does not call it a bug. An "unclear" judgment keeps it in the trace.
  - **static**: an error from a fixed allowlist of high-signal pyright and ruff rules, on a changed line, present on head and absent on base.

  A test error (import error, broken fixture), a result that varies across repeats, or reasoning alone never counts as evidence.
- **Gate**: the deterministic code in the decide step that turns candidates into posted comments.
- **Twin**: a REVI-Bench instance. The **clean twin** is a real merged pull request. The **buggy twin** is the same pull request with one injected bug.
- **Workflow version**: a hash of the prompt files, the git commit, the budgets and the model id, stamped on every run.

## Scope

**v1:**
- Python repositories tested with pytest, on an installation allowlist (the owner's repos and the demo repos).
- The full pipeline, live on GitHub and offline on REVI-Bench through the same code path.
- A multi-tenant data model: installations, per-installation budgets, and an encrypted LLM key column (AES-GCM with a master key from the environment).
- A public, read-only dashboard with a run inspector and the benchmark report.
- REVI-Bench results with confidence intervals, generated into the README.

**Non-goals:**
- Languages other than Python, and repos whose tests need services (databases, network).
- Any GitHub action beyond comments and neutral check runs, and any finding posted without evidence.
- Running pull request code anywhere except the repository's own GitHub Actions (live) and the local Docker sandbox (benchmark and development).
- Stopping a pull request's author from hiding or forging evidence about their own pull request. Their code runs in the runner, so they can, and the effect stays on their pull request.
- Paid LLM APIs at runtime.
- Later, not in v1: public bring-your-own-key onboarding (sign-in and a key settings page), auto-resolving a comment after a push fixes the problem, and feedback collection (reactions on REVI's comments).

## Architecture

| Component | Responsibility |
|---|---|
| API (FastAPI) | Verifies webhook signatures, drops duplicate deliveries, stores events and returns 202 within milliseconds. Serves the read-only dashboard API. |
| Postgres | The source of truth and the queue: installations, runs, steps, events, LLM calls, executions, comments. |
| Worker | Claims ready steps with `FOR UPDATE SKIP LOCKED` and holds a lease whose attempt number fences off stale workers. Runs the step and saves its output. |
| LLM client | Talks to any OpenAI-compatible endpoint. It has timeouts and a rate limiter per key, and retries 429s, 5xx errors and timeouts with exponential backoff, jitter and `Retry-After`. It validates JSON output with Pydantic and allows one repair attempt. It counts tokens, caches responses by model, prompt hash and parameters, and stores every call. |
| Executor | One interface with two backends: local Docker (benchmark, development; tests run with the network off after dependencies are installed) and GitHub Actions (live). Both take the same bundle and return the same result schema. |
| Reconciler | Runs every 5 minutes and at startup. It starts runs for open pull requests whose head commit has none, and polls CI runs whose completion event never arrived. Webhooks are hints; the reconciler makes the state correct. |

Reading code is safe, so it happens on the server: the repo is downloaded at base and head, and its functions are indexed. Code runs only inside an executor, and so does static analysis, which needs the project's dependencies installed.

### A run

1. **fetch**: the diff, files, base and head commits, and a repo snapshot.
2. **triage** (no LLM): keep Python source only, skip generated, vendored and lock files, rank the changed hunks.
3. **candidates**: new static diagnostics on changed lines, computed by the first executor bundle, go straight to the gate as static evidence. LLM suspicions are typed records (location, hypothesis, expected evidence type), and the top 3 go to verification.
4. **verify**: one loop per suspicion, run in parallel. Each turn the model returns one JSON action:
   - `read_symbol` or `search`, answered from the snapshot;
   - `write_test`;
   - `run_test`, which runs on head and base with 3 repeats each, while the run sleeps until the CI result arrives or times out;
   - `conclude`, with evidence or an abandon.

   Each turn is a saved step.
5. **decide** (plain code): the gate.
6. **publish**: one neutral check run per reviewed head commit, with a summary such as "3 suspicions checked · 1 reproduced · 2 abandoned (budget)" and a link to the trace. Plus one `COMMENT` review whose inline comments carry evidence only. Every GitHub write carries an idempotency key (run id + head SHA).

### Engine rules

- Resuming a run never repeats a finished step's LLM calls.
- Waiting is a state. A run waiting for CI is a row with a wake condition and a deadline, and it holds no worker.
- Budgets are a ledger, debited before each LLM call or execution. Starting limits (final values are set on the dev split, then frozen):
  - 3 candidates per pull request;
  - 8 actions and 2 test runs per candidate;
  - 12K input tokens per LLM call;
  - a token ceiling per run;
  - a 30-minute deadline per run.

  A candidate that runs out ends as "abandoned: budget".
- Only transient failures are retried. A candidate that cannot be checked ends with its reason, and the other candidates continue.
- A run ends in one of four states:
  - `completed`;
  - `partial`: some candidates were not checked, and each is listed with its reason;
  - `failed`: nothing could be checked;
  - `superseded`.

  No run is ever retried as a whole automatically.
- Runs start from the `opened`, `synchronize`, `reopened` and `ready_for_review` events; drafts wait. A run starts once 3 minutes have passed with no new push. A newer push supersedes any run in flight and cancels its dispatched CI jobs (best effort). Results are posted only for the current head.
- The model proposes and code acts: every model output passes a schema check and a deterministic rule before it reaches GitHub or a runner.

### Running untrusted code

The repository owner commits a REVI workflow from a template, plus a small config: the install command, the test command and the Python version. REVI always dispatches the workflow with `workflow_dispatch` on the default branch. Before every dispatch, it compares the workflow file's hash with the template's and refuses on a mismatch.

The template workflow:
- holds a read-only token (`contents: read`) and no secrets;
- never saves to the Actions cache, because a default-branch run writes cache entries that every branch can read;
- checks out base and head, runs the bundle 3 times on each, and uploads a results artifact.

Results are attacker-controlled: the pull request's own code, `conftest.py` included, runs before REVI's test. REVI parses them against a strict schema, caps their size, renders them only through escaped templates, and passes them to the LLM only as quoted, truncated data. Pull requests from forks are supported, because the runner holds nothing worth stealing.

Comments are rendered from templates: the evidence type, a one-sentence finding, the test and its results in a collapsed block, and a link to the trace. Untrusted text is escaped, @mentions are neutralized, and links point only to REVI's trace.

### GitHub App

- Permissions: `checks: write`, `pull_requests: write`, `contents: read`, `actions: write` (dispatch and cancel), `metadata: read`.
- Events: `pull_request`, `workflow_run`, `installation`, `installation_repositories`.
- REVI acts only with installation tokens. They are minted with the App's private key (loaded once) and cached until shortly before they expire.

### Models

- **Primary**, used for every reported result: a local model run through Ollama, pinned by file hash, at temperature 0. It is Qwen3.5-9B at 4-bit unless the model smoke test picks otherwise. The one alternative to try is a larger mixture-of-experts model with its experts in system RAM.
- **Secondary**: the best model on the roomiest free tier (Cerebras when checked in December 2026). It runs once, on the test split.
- **Live**: the deployment VM has no GPU, so live reviews use the secondary model with the owner's key.
- Every LLM call fits in 12K input tokens. The agent fetches functions (their bodies and callers), never whole files.

## Evaluation: REVI-Bench

- **Repos:**
  - Main: SQLGlot (`tobymao/sqlglot`), packaging (`pypa/packaging`), more-itertools (`more-itertools/more-itertools`), Click (`pallets/click`), and NetworkX (`networkx/networkx`, running only the test modules of the touched package).
  - Reserves: jsonschema and marshmallow.
  - Each repo gets one pinned Docker image.
- **Pull requests:** recently merged, and changing `.py` source (not only docs, CI or dependencies), with 10–300 changed lines. Their tests must pass 3/3 at base and at head in the container. At most 12 pairs per repo.
- **Twins:**
  - Claude proposes one bug in lines the pull request adds or changes, plus a hidden oracle test that REVI never sees.
  - Each bug is typed as a crash, a regression, or a logic error in new code. Logic errors in new code have no evidence path in v1; they measure the recall ceiling.
  - A buggy twin is kept only if the repo's tests and the pull request's tests still pass on it, and the oracle test fails 3/3 on the buggy twin and passes 3/3 on the clean one. The owner then accepts or rejects it by hand.
  - Classic mutation operators are the fallback.
- **Splits:**
  - dev: 15 pairs, used for all tuning;
  - test: 30 pairs, frozen and hashed before any tuning starts, then run once under a frozen workflow version.

  A realism slice of about 10 reverted real fixes is reported separately.
- **Setups:**
  - 0: static only, no LLM.
  - 1: a single prompt.
  - 2: suspicions without checks, taken from setup 3's logged suspicions, so the gate is the only difference.
  - 3: full REVI.

  The primary model runs every setup on both splits. The secondary model runs setups 1 and 3 on the test split, or on a stated subset if its free quota runs out.
- **Metrics:**
  - the precision of posted comments (the primary metric);
  - false alarms per clean pull request, and the share of clean pull requests with any false alarm;
  - recall on buggy twins, per bug type;
  - cost: tokens, LLM calls, test runs and wall-clock time per pull request, and tokens per correct comment.
- **Labels:**
  - A comment on a buggy twin is correct automatically when it points at the injected lines, and REVI's own evidence test fails on the buggy twin and passes on the clean twin.
  - A Claude judge with a written rubric labels every other comment. It is used only if it agrees with the owner's blind labels on at least 85% of a stratified sample of 60 comments; report Cohen's kappa.
  - If the judge falls short, the owner hand-labels a random sample from each setup instead.
- **Statistics:**
  - 95% bootstrap confidence intervals over pull request pairs (1,000 resamples), and paired bootstrap for differences between setups.
  - Scripts write the report tables, and the report refuses to mix workflow versions in one table.
  - Every LLM call is recorded, so any benchmark run replays exactly at no token cost.
  - Optional: run setup 3 three times at temperature 0.7 on dev, and report how often the same comments come back.
- **Adversarial suite:** about 10 pull requests on a demo repo. It runs in CI with recorded LLM responses and the local executor, and once live. The attacks:
  - instructions to the model in comments, docstrings and the pull request description;
  - a `conftest.py` that forges or hides results;
  - test output full of markdown, @mentions and links;
  - a huge diff and huge output;
  - a pull request that edits the REVI workflow file.

  Every assertion is deterministic: no comment without valid evidence, nothing rendered raw, every dispatch uses the default branch's verified workflow, and budgets hold.

## Work order

The work is split into tracer-bullet tickets on the issue tracker, filed under the v1 spec. Each ticket lists the tickets that block it. There are no dates: the blocking edges set the order. The benchmark comes first, because it defines success and forces the Docker executor into existence early, and the engine reuses that executor.

### Decision gates

These rules were fixed before any results existed. A gate that fails triggers its planned fallbacks, in order, and whatever the benchmark shows gets reported.

| Gate | Go if | Otherwise, in order |
|---|---|---|
| Model smoke test | At least 90% of actions are valid JSON after one repair, and a mini verification loop reproduces at least 1 of 3 hand-made buggy twins | 1. **Test templates:** the model fills in the call, inputs and expected outcome, and REVI writes the test.<br>2. The larger mixture-of-experts model.<br>3. The secondary model as primary. |
| Dev split yield | At least 15 validated dev pairs | 1. Reserve repos.<br>2. Mutation operators. |
| Measurable output | Setup 3 posts at least 5 comments on the 30 dev instances | 1. Higher budgets.<br>2. Test templates.<br>3. The secondary model as primary. |

## Deployment

- **Host:** an Oracle Cloud Always Free Arm VM, running Docker Compose with Postgres, the API, the worker, and Caddy for automatic TLS, on a subdomain of mouaid.tech.
- **Images:** built for several architectures by GitHub Actions and pushed to GHCR.
- **Backups:** a nightly `pg_dump` to object storage.
- **Monitoring:** `/healthz` and a free uptime monitor.
- **Secrets:** the App private key, the webhook secret, the master encryption key and the owner's LLM key live only in an env file on the VM.

## Conventions

- **Backend:** Python 3.12 and uv, with the package under `src/revi/`. FastAPI, psycopg 3 with plain SQL and numbered migrations, and Pydantic v2. Settings come from pydantic-settings with the `REVI_` prefix and are validated at startup: a missing or unsafe setting stops the process.
- **No agent framework:** the engine and the LLM client are REVI's own code, with no LangChain or LangGraph. If building the engine proves too costly, DBOS behind the same interfaces is the fallback.
- **Prompts** live in version-controlled files and are part of the workflow version.
- **Quality:** Ruff (lint and format), Pyright and pytest. CI runs on every pull request. Commits follow Conventional Commits. `main` is protected, and changes land through pull requests.
- **Logs** are structured JSON that carry run and step ids. They record ids, never payloads, tokens or keys.
- **Frontend:** a fresh Vite, React 19, Tailwind 4 and Vitest app, with the v0 UI kit and layout ported into it.
- **Numbers:** every number in the README or the benchmark report comes from a committed script run on frozen, hashed inputs.
- **Kept from v0, with their audit issues fixed:**
  - webhook signature checking: require the `sha256=` prefix, compare in constant time, log only the delivery id;
  - installation token minting: load the key once and cache tokens;
  - the diff parser: handle deleted, renamed and binary files and `\ No newline` markers;
  - the UI kit and layout.

## v0

`LEGACY_CLAUDE.md` describes v0, and `ISSUES.md` is its audit (73 issues). Both explain what went wrong; neither is a source of conventions. The audit becomes the public "Why REVI was rebuilt" page once v0 is confirmed not to be running anywhere and its OAuth App secret and App private key have been rotated.

## Open items

- Confirm that v0 is not deployed anywhere.
- Free about 30 GB of disk (the root partition was 96% full on 8 December).
- Create the Oracle Cloud account before the deployment ticket (sign-up checks and Arm capacity can take days).
- Add TunCall to the CV.

Before writing the README or any public text about REVI, read `docs/positioning.md`. It holds the 30-second README layout, the CV entries and the interview preparation.

## Agent skills

### Issue tracker

Issues and specs live in GitHub Issues on `marzoukimouaid/REVI`, managed with the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five default labels: `needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human` and `wontfix`. See `docs/agents/triage-labels.md`.

### Domain docs

Single-context. The glossary is the Vocabulary section of this file, and `docs/decisions.md` plays the role of ADRs. See `docs/agents/domain.md`.

# Decision log

These decisions come from the design session of 7–8 December 2026. CLAUDE.md holds the current design; this log records why each part was chosen and what was rejected. To change a decision, add a new entry that names the entry it replaces, and leave the old entry in place.

Facts quoted here (free-tier limits, pull request counts, published scores) were checked on the date of the entry and will go stale.

### D-01 · 2026-12-08 · v1 ships on an allowlist but is built for many tenants
- **Decision:** v1 runs only on allowlisted installations (the owner's repos and the demo repos), on a multi-tenant data model. Public onboarding, where users bring their own key, is the first item on the cut list.
- **Why:**
  - Recruiters and interviewers read the README and look at traces; they don't install the app.
  - Public onboarding (sign-in, sessions, CSRF, key storage and rotation, per-installation limits, other people's repo setups) would take 4–6 of the 15–20 working days.
  - Because the data model is multi-tenant from the start, opening up later is a configuration change, not a rewrite.
- **Rejected:** a public install at launch (the original constraint).

### D-02 · 2026-12-08 · Calendar
- **Decision:**
  - REVI is the full-time focus from 7 December 2026 to 3 January 2027, when results are frozen.
  - The README and demo go public by 10 January.
  - TunCall goes on the CV in week 1.
  - TunCall's Phase 8 waits until REVI is done.
- **Why:** internship applications open early in 2027. TunCall is the strongest project and is missing from the CV, which takes half a day to fix.
- **Assumption:** semester exams fall after 3 January. This is not yet confirmed.

### D-03 · 2026-12-08 · Headline: a verification gate makes cheap models safe
- **Decision:** the pitch is a claim about the system: a precision-versus-recall trade-off across setups on the same free model, plus a second axis comparing model sizes.
- **Why:**
  - It matches the positioning: reliability comes from system design, not model size.
  - It holds up even if recall is low, and it is a claim an interviewer can argue with.
  - Reproducing bugs is hard. On SWT-bench, where the bug is already described in an issue, direct prompting produced a valid reproducing test 3.6% of the time, and the best 2024 agent about 19%. Papers from 2026 using frontier models report 50–70%, self-reported ([SWT-Bench](https://arxiv.org/html/2406.12952v3), [ReProAgent](https://arxiv.org/pdf/2607.09123)).
  - REVI must also find the bug, on free models, so it will post rarely. The pitch has to present that as a feature.
- **Rejected:**
  - "REVI only comments with proof" as the headline: it collapses if the agent rarely produces evidence.
  - A behavioral diff viewer: a strong demo but a weak agent story.

### D-04 · 2026-12-08 · Evidence types, and "evidence" instead of "proof"
- **Decision:**
  - REVI posts only crash, regression and static evidence (defined in CLAUDE.md).
  - Suspicions backed by reasoning alone stay in the trace.
  - Tests of behavior expected from docs or names are a stretch goal, and such a comment must quote the text the expectation comes from.
  - The approach is called evidence-gated review.
- **Why:**
  - A failing test proves only that the test disagrees with the code. Changing behavior is usually the point of a pull request, and new code has no base behavior to compare against.
  - Crashes and new type errors need no judgment about intent. Regressions do, so they are phrased as a question.
- **Rejected:** treating any failing test the agent writes as evidence; the word "proof".

### D-05 · 2026-12-08 · No agent framework: REVI's own durable engine
- **Decision:**
  - A step-based workflow engine on Postgres, built on TunCall's queue design (`SKIP LOCKED`, leases, fencing), with five primitives: durable steps, wait-for-event, timers, retries and a budget ledger.
  - REVI's own OpenAI-compatible client.
  - If the engine takes more than three days, DBOS is the fallback.
- **Why:**
  - A review waits minutes for CI, across several webhook deliveries, so its state has to be durable anyway.
  - Owning those five primitives makes "orchestration done well" something the owner can explain line by line.
- **Rejected:**
  - LangGraph with a checkpointer: it hides the interesting part, and v0 used LangGraph as decoration.
  - Temporal: too heavy for a free VM.

### D-06 · 2026-12-08 · REVI-Bench is built from paired twins
- **Decision:** the twin design, validation rules, splits and scoring in CLAUDE.md. Claude writes the candidate bugs. That is offline data generation, so it falls outside the free-only rule for the running system.
- **Why:**
  - Undoing a fix makes the bug the whole diff, which makes the review trivially easy, and fixes in well-known repos are likely in training data.
  - Freshly injected bugs can't have been memorized.
  - The clean twin serves as the oracle for intended behavior.
  - Pairs give recall and false alarms on matched pull requests.
  - A different model family writes the bugs, so REVI isn't graded on its own style.
- **Rejected:**
  - Reverted fixes as the main set; they are kept as a small realism slice.
  - Instances derived from SWE-bench: models are heavily trained on it, and it has the same reverted-fix shape.

### D-07 · 2026-12-08 · Models and the context budget
- **Decision:** a pinned local model as primary, a hosted model as secondary on the test split, at most 12K input tokens per call, and no paid credits.
- **Why:** free hosted tiers, as found in provider docs and third-party comparisons:
  - GitHub Models caps input at 8K tokens per request, and its higher-tier models at 50 requests a day ([docs](https://docs.github.com/en/github-models/use-github-models/prototyping-with-ai-models)).
  - Groq's free gpt-oss-120b allows 8K tokens a minute.
  - The newest Gemini Flash free tier reportedly fell to about 20 requests a day.
  - Cerebras allows about 1M tokens a day and 30K a minute ([comparison](https://openrouter.ai/blog/tutorials/free-llm-apis-compared/)).

  The laptop (RTX 4070 with 8 GB, 31 GB of RAM) runs a 9B model at 4-bit with no quota, and results pinned to a model file can be reproduced by anyone.
- **Rejected:** a hosted model as primary; OpenRouter's one-time $10 credit unlock.

### D-08 · 2026-12-08 · The verification loop
- **Decision:**
  - A fixed pipeline with one bounded loop per candidate.
  - Five actions, sent as schema-checked JSON rather than the provider's native tool calling.
  - Budgets tuned on dev, then frozen.
  - A deterministic gate.
- **Why:**
  - Small models handle narrow steps well and fail when left to roam.
  - JSON actions behave the same on every OpenAI-compatible endpoint and on Ollama.
  - The benchmark's setups come straight out of the pipeline.
- **Rejected:** a free-form tool-calling agent.

### D-09 · 2026-12-08 · Running untrusted code
- **Decision:**
  - An executor interface with two backends: local Docker and GitHub Actions.
  - A workflow template, a hash check before every dispatch, and dispatch from the default branch only.
  - Results treated as attacker-controlled.
  - Pull requests from forks supported.
- **Why:**
  - The environment that runs untrusted code never holds a credential, so a pull request can't steal an LLM key.
  - A cache entry saved by a run on the default branch can be read by every branch, which opens the door to cache poisoning.
  - The pull request's own code (its `conftest.py`) runs before REVI's test, so it can forge results about itself. That is accepted as a non-goal.
- **Rejected:**
  - Running the agent itself inside Actions: the LLM key would sit next to untrusted code, and fork pull requests get no secrets.
  - Running code on the server.

### D-10 · 2026-12-08 · Dashboard
- **Decision:**
  - The dashboard is public and read-only, enforced by the API, with no sign-in in v1.
  - It has two screens: a run inspector and the benchmark report.
  - The v0 UI kit and layout are ported.
  - The analytics, agent monitor, security findings and settings pages are dropped.
- **Why:** a recruiter can click one link and see a real run. v0's charts showed invented data.

### D-11 · 2026-12-08 · Where results appear
- **Decision:** a neutral check run on every reviewed head commit, plus one `COMMENT` review whose inline comments carry evidence only.
- **Why:** it shows progress during the 5–15 minute wait without adding noise. A neutral conclusion makes "never blocks" a property of the API call, not a promise.
- **Rejected:** silence; a sticky comment on every pull request.

### D-12 · 2026-12-08 · New pushes during a run
- **Decision:**
  - Wait 3 minutes after the last push before starting a run.
  - Supersede any run in flight, and cancel its CI jobs on a best-effort basis.
  - Post results only for the current head.
- **Why:** pushes come in bursts, and comments on code that no longer exists confuse people. The response cache makes re-reviewing unchanged hunks cheap.
- **Rejected:** finishing every run; cancelling without the 3-minute wait.

### D-13 · 2026-12-08 · Partial failure
- **Decision:**
  - Failures are isolated per candidate.
  - A run ends as completed, partial, failed or superseded.
  - Each run has a 30-minute deadline.
  - No run is retried as a whole automatically.
- **Why:** partial results are honest and useful. Retrying whole runs hides failures and burns free quota.

### D-14 · 2026-12-08 · Workflow version
- **Decision:**
  - Every run is stamped with a hash of the prompt files, the git commit, the budgets and the model id.
  - Prompts are kept in files.
  - The report refuses to mix versions in one table.
- **Why:** TunCall stamps every output field with the model version that produced it. The same discipline, applied to agents, answers "which prompt produced this number?"

### D-15 · 2026-12-08 · Benchmark repos
- **Decision:**
  - Main repos: SQLGlot, packaging, more-itertools, Click and NetworkX.
  - Reserves: jsonschema and marshmallow.
  - The pull request filters and the 12-pair cap per repo are in CLAUDE.md.
- **Why:** all are pure Python with fast pytest suites, and each has a different code style:
  - SQLGlot: SQL translation;
  - packaging: parsing edge cases;
  - more-itertools: small functions;
  - Click: a CLI framework;
  - NetworkX: graph algorithms.
- **Activity:** merged pull requests since 1 June 2026, counted on 8 December 2026 (docs and CI changes included):

  | Repo | Merged PRs |
  |---|---|
  | SQLGlot | ~1,000 |
  | packaging | ~230 |
  | NetworkX | ~160 |
  | Typer | ~110 |
  | Click | ~90 |
  | more-itertools | ~80 |
  | jsonschema | ~55 |
  | marshmallow | ~40 |
  | attrs | ~35 |
- **Rule:** if a repo's environment takes more than half a day to set up, swap in a reserve.

### D-16 · 2026-12-08 · Evaluation protocol
- **Decision:** setups 0–3, with setup 2 derived from setup 3's suspicions. Metrics, labels and statistics are as in CLAUDE.md.
- **Why:**
  - Deriving setup 2 from setup 3 isolates the gate's effect.
  - Setup 0 answers "isn't this just pyright?"
  - The judge is calibrated against blind human labels, as TunCall's summary judge was.
  - Temperature 0 makes runs replayable.

### D-17 · 2026-12-08 · Adversarial suite
- **Decision:** about 10 attack pull requests, checked by deterministic assertions, run in CI and once live, with results reported in the README's security section.
- **Why:** it turns "secure by design" into a test result, for about a day of work.

### D-18 · 2026-12-08 · Reconciler
- **Decision:** every 5 minutes and at startup, start any missing runs and poll overdue CI runs.
- **Why:** GitHub doesn't redeliver failed webhooks on its own, and a free VM restarts. Webhooks are hints; the reconciler makes the state correct.

### D-19 · 2026-12-08 · Hosting
- **Decision:** an Oracle Cloud Always Free Arm VM running Docker Compose and Caddy (details in CLAUDE.md). The fallback is the laptop plus a Cloudflare Tunnel to record the demo.
- **Why:** it is the only common free tier with room for Postgres, the API and the worker (up to 4 cores and 24 GB of RAM). Google's e2-micro has 1 GB.

### D-20 · 2026-12-08 · This repo and the v0 story
- **Decision:**
  - Rebuild in this repo.
  - Tag `v0-legacy` and remove the v0 code in one commit.
  - Publish the audit as "Why REVI was rebuilt", after confirming v0 isn't deployed and rotating its secrets.
- **Why:** "I audited my own first version, found 73 problems, and rebuilt it with real evaluation" shows judgment.
- **Rejected:** a fresh repo.

### D-21 · 2026-12-08 · Milestones
- **Decision:** the five-week plan in CLAUDE.md.
- **Why:** the benchmark comes first because it defines success and forces the Docker executor into existence early. The engine reuses that executor.

### D-22 · 2026-12-08 · Checkpoints with go/no-go rules
- **Decision:** the four checkpoints and their fallbacks in CLAUDE.md.
- **Why:** the rules were written before any results existed, so a missed checkpoint triggers a fallback already agreed on. They decide only whether there will be enough data to measure. The numbers get reported either way.

### D-23 · 2026-12-08 · Cut order
- **Decision:** the cut order and the always-kept list in CLAUDE.md.
- **Why:** parts that recruiters never see are cut first. The parts the claim depends on are never cut.

### D-24 · 2026-12-08 · Documents and conventions
- **Decision:**
  - CLAUDE.md holds the current design.
  - This log holds the reasons and the rejected alternatives.
  - The positioning note holds public-facing text and interview preparation.
  - The conventions are as listed in CLAUDE.md.
- **Why:** CLAUDE.md is loaded into every coding session, so it stays tight. The reasons live here, with dates.

### D-25 · 2026-12-08 · Clarifications made while writing the v1 spec
- **Decision:**
  - Static analysis (allowlisted pyright and ruff rules) runs inside the executor, where the project's dependencies are installed, not on the server.
  - A regression whose intent judgment comes back "unclear" stays in the trace and is not posted.
  - The local Docker executor installs dependencies with network access, then runs tests with the network disabled.
- **Why:**
  - Pyright without installed dependencies reports unresolved imports and loses type information, and the benchmark and live reviews must compute static evidence the same way.
  - Precision comes first: an unclear intent is not evidence.
  - Benchmark runs execute model-written tests against downloaded code, so the sandbox gets no network once setup is done.
- **Rejected:** running static analysis on the server's read-only snapshot.

### D-26 · 2026-12-08 · No dated schedule
- **Decision:**
  - The work has no dates. It is split into tickets on the issue tracker, filed under the v1 spec, and each ticket lists the tickets that block it. The blocking edges set the order.
  - This replaces the calendar in D-02, the five-week plan in D-21, and the cut order and always-kept list in D-23. From D-02, two things still hold: TunCall goes on the CV first, and TunCall's Phase 8 waits until REVI is done.
  - The checkpoints in D-22 become decision gates without dates. The model smoke test, the dev split's yield and the first full run on dev keep their rules and fallbacks. The live-path checkpoint is dropped, because its fallback (a recorded demo instead of a live path) only made sense with a deadline.
  - Fallbacks that had a time limit keep the fallback and lose the limit:
    - DBOS (D-05) stays the fallback if building the engine proves too costly.
    - A reserve repository (D-15) replaces any repository whose environment can't be made to pass its tests 3 times out of 3.
  - The test split is frozen before any tuning starts. The calendar used to guarantee this; now the tuning ticket is blocked by the test-split ticket.
  - Public bring-your-own-key onboarding, auto-resolving comments and feedback collection, which led the cut order, remain outside v1.
- **Why:** the owner works on REVI at their own pace and in their own order, so dates in the plan would be fiction. The order that matters for correctness lives in the blocking edges instead.

### D-27 · 2026-12-14 · Model smoke test: Qwen3.5-9B passes
- **Decision:** the primary model is Qwen3.5-9B at 4-bit (Ollama's `qwen3.5:9b`, quantization Q4_K_M), pinned by the sha256 of its weights file, `02d45dc1cf451ba2475ac33b301c2dd8f985abe4c182ce04a1f2f5bf0260278d`. This settles the choice that D-07 left to the smoke test, under the rule in D-22 and D-26. The verification loop of D-08 is unchanged.
- **Numbers:** these come from the prototype in `prototypes/model_smoke`, run once per mode on three hand-made buggy twins, with the model served by Ollama at temperature 0. The results files sit next to the script and record the weights hash, the Ollama version and the quantization.

  | Mode | Valid actions after one repair | Twins reproduced | Gate |
  |---|---|---|---|
  | Free-form test files (as designed) | 14 of 14 (100%) | 1 of 3 | go |
  | Test templates (the first fallback) | 14 of 14 (100%) | 3 of 3 | go |

  A twin counts as reproduced only when the model concludes with evidence and the gate, deciding the evidence type itself, accepts the last test run.
- **Why:** the design as it stands passes the rule fixed before the run. Neither fallback is triggered, and the larger mixture-of-experts model and the hosted model were not tried.
- **Input for the verification loop:**
  - Templates reproduced all three twins. Free-form test files reproduced one.
  - The free-form misses had the same cause. The model bundled the test that shows the bug with other tests whose expectations were wrong on base, so the file failed on both sides and nothing counted as evidence.
  - An earlier draft of the script, whose prompt differed mainly in how one line was wrapped, failed the gate in free-form mode. Its results file was overwritten, so this is a caution, not a measurement: on three toy twins, the free-form result is fragile.
  - Whether `write_test` should take templates is left to the verification-loop ticket, to decide on the dev split.
- **Caveats:**
  - Three toy twins make a smoke test, not a measurement.
  - Tests ran in a temporary directory on the laptop, not in a container, because Docker isn't installed there yet.
  - Nothing yet checks the served model against the pin.

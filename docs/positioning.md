# REVI: positioning

How REVI is presented to recruiters and interviewers. Every number shown as `__` is filled in from the frozen results, never by hand. If the results tell a different story from the one expected here, rewrite the text to match the results.

## The positioning in one sentence

TunCall shows I can train and evaluate models. REVI shows I can build a reliable system around a model I can afford. It measures how much an evidence gate improves a cheap model's code review, and it runs untrusted code without ever exposing a credential.

## The README's first 30 seconds

From top to bottom:

1. **Title and one line:** "REVI reviews Python pull requests and comments only when it can show the problem: it writes a test, runs it on your branch and on main, and posts what happened."
2. **Badges:** CI, Python 3.12, license.
3. **Headline table**, written by the benchmark script:

   | Reviewer (same free 9B model) | Comments that are correct | False alarms per clean PR | Injected bugs found |
   |---|---|---|---|
   | Static analysis only | __ | __ | __ |
   | Single prompt | __ | __ | __ |
   | Suspicions, unchecked | __ | __ | __ |
   | **REVI, evidence-gated** | **__** | **__** | **__** |

   Caption: "30 pairs of real pull requests from five Python projects, each one with and without an injected bug. 95% confidence intervals in the full results."
4. **A GIF** of a real evidence comment on the demo repo. The collapsed block opens to show the test and its base and head results, then the trace.
5. **A link** to that run's trace in the dashboard.
6. **"How it works"**: the six steps of a run in one diagram.
7. **Links** to the full benchmark, the security model and the adversarial suite results, and "Why REVI was rebuilt".

These keywords should appear naturally in that part of the page: GitHub App, LLM agent, durable workflow engine, PostgreSQL, GitHub Actions, sandboxing, prompt injection, evaluation, bootstrap confidence intervals.

## CV entry

**English**

**REVI: evidence-gated code review** · Python, FastAPI, PostgreSQL, GitHub Actions, Docker, React
- Built a GitHub App that reviews Python pull requests and comments only when an executed test demonstrates the problem. Raised the share of correct comments from __% (single prompt) to __% on a benchmark of 30 real pull request pairs, using a free local 9B model (95% bootstrap confidence intervals).
- Wrote a durable workflow engine on PostgreSQL, with leases, event waits, retries and per-review budgets, that survives LLM provider outages and restarts.
- Ran untrusted pull request code only in the repository's own GitHub Actions, with no secrets in the runner. An adversarial suite (prompt injection, forged results) runs in CI.

**Français**

**REVI : revue de code étayée par des tests exécutés** · Python, FastAPI, PostgreSQL, GitHub Actions, Docker, React
- Conçu une application GitHub qui relit les pull requests Python et ne commente que lorsqu'un test exécuté démontre le problème. Part de commentaires corrects portée de __ % (prompt unique) à __ % sur un benchmark de 30 paires de pull requests réelles, avec un modèle local gratuit de 9B (intervalles de confiance bootstrap à 95 %).
- Développé un moteur de workflows durable sur PostgreSQL (baux, attente d'événements, reprises, budgets par revue) qui résiste aux pannes du fournisseur LLM et aux redémarrages.
- Exécuté le code non fiable des pull requests uniquement dans les GitHub Actions du dépôt, sans aucun secret ; une suite de tests d'attaque (injection de prompt, résultats falsifiés) tourne en CI.

## Questions a senior engineer will ask

**"A failing test only proves your test disagrees with the code. Who says the test is right?"**
That's why REVI posts only three kinds of evidence. A crash counts only when the exception comes from lines the pull request changed and wasn't raised on purpose, so no opinion about intent is needed. A regression is behavior that passed on base and fails on head, and the comment asks whether the change was intended rather than calling it a bug. In the benchmark, the clean twin settles what the intended behavior is.

**"Why not LangGraph?"**
The workflow is fixed, and only one bounded loop has any freedom. A review waits minutes for CI across several webhook deliveries, so its state has to be durable anyway. The engine is five primitives on Postgres that I can explain line by line. The first version used LangGraph as decoration over a regex verdict.

**"What happens when the LLM provider goes down mid-review?"**
Every step's output is saved, so finished work is never repeated. Transient errors are retried with backoff until the step's deadline. After that, the candidate ends as "not checked: provider unavailable" and the others continue. The run ends as partial, and the check run gives the reason.

**"How do you keep costs bounded?"**
With a budget ledger that is charged before each LLM call and each test run. The limits are 3 candidates per pull request, 8 actions and 2 test runs per candidate, 12K input tokens per call, plus a token ceiling and a 30-minute deadline per run. Running out is an outcome, not an error.

**"How do you run untrusted code safely?"**
Never on my server. Tests run in the repository's own GitHub Actions, through a workflow that holds only a read-only token and no secrets, never writes to the cache, and is always dispatched from the default branch. Before every run, REVI checks the workflow file's hash against the template.

**"Can a malicious pull request fool REVI?"**
About itself, yes. Its own code runs before REVI's test, so it can forge or hide evidence, and the effect stays on that pull request. It can't make REVI post outside the gate's rules, inject markup or mentions into a comment, or reach any credential. The adversarial suite tests each of these.

**"What about prompt injection?"**
The model proposes and code acts. Everything the model outputs is schema-checked, and only the gate turns it into a comment. Text from the pull request and from test output reaches the model only as quoted, truncated data. The adversarial suite plants instructions in comments, docstrings and descriptions.

**"Isn't this just pyright?"**
Setup 0 is exactly that, and it's in the table.

**"Is your benchmark contaminated?"**
The bugs were injected fresh, so no model can have seen them. Reverted real fixes might be in training data, which is why that slice is reported separately.

**"Thirty pairs is small. Are the differences real?"**
The differences come with paired bootstrap confidence intervals over the pairs, and they are reported as they came out.

**"How did you decide which comments were correct?"**
On buggy twins it's automatic: REVI's own test must fail on the buggy twin and pass on the clean twin. Every other comment was labelled by a judge model, used only after it agreed with my blind labels on 60 comments, with Cohen's kappa reported.

**"Which prompt produced this number?"**
Every run carries a workflow version: a hash of the prompts, the code, the budgets and the model. The report won't put two versions in one table.

**"What if a webhook is lost?"**
A reconciler compares open pull requests with existing runs every 5 minutes. Webhooks are hints.

**"Why does REVI stay silent so often?"**
On purpose. Recall is reported per bug type, including the type v1 can't reach, so the cost of that silence is visible.

**"What would you do next?"**
Public onboarding where users bring their own key, tests of documented behavior that quote their source, incremental re-review, more languages, and stronger models.

## Limitations to state before anyone asks

These are the limitations expected now. Update them once the results are in.

- Injected bugs, even validated and reviewed by hand, aren't the same as bugs people write.
- Only Python and pytest are supported, and repos whose tests need services are out of scope.
- Recall is low by design, and v1 has no way to produce evidence for logic errors in new code.
- Thirty test pairs give wide confidence intervals.
- Regressions depend on a model's judgment of intent.
- A pull request's author can forge or hide evidence about their own pull request.

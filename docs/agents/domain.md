# Domain Docs

How the engineering skills should consume REVI's domain documentation when exploring the codebase. REVI is a single-context repo, and it keeps its glossary and its decisions in documents that already exist, not in a separate `GLOSSARY.md` and `docs/adr/`.

## Before exploring, read these

- **The Vocabulary section of `CLAUDE.md`**: the glossary (run, step, candidate, evidence, gate, twin, workflow version).
- **`docs/decisions.md`**: the decision log, entries D-01 onward. It plays the role of ADRs. Read the entries that touch the area you're about to work in.

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in the Vocabulary section. Don't drift to synonyms.

If the concept you need isn't there yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag decision conflicts

If your output contradicts a decision in the log, surface it explicitly rather than silently overriding:

> _Contradicts D-09 (running untrusted code), but worth reopening because…_

## Recording new terms and decisions

When `/domain-modeling` (or any other skill) settles a term or a decision:

- add the term to the Vocabulary section of `CLAUDE.md`;
- record the decision as a new `D-NN` entry at the end of `docs/decisions.md`, in the same format as the others. To change a decision, add a new entry that names the one it replaces, and leave the old entry in place.

Don't create `GLOSSARY.md`, `GLOSSARY-MAP.md` or `docs/adr/`.

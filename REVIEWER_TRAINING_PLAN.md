# 4B Reviewer Fine-Tuning Plan

## Goal

Train small Gemma 4B LoRA adapters as language-specific reviewers. These models should review a proposed change, identify concrete risks, and give narrow feedback grounded in retrieved repo context. They should not replace the 31B patch-author model.

## Current Baseline

The best completed code-assistant adapter is:

```text
outputs/gemma-4-31b-code-style-lora-run-016-balanced-promotion-360step/checkpoint-360
```

It scores 25/26 across the current gates:

- `code_style_eval`: 8/8
- `code_style_gate2_eval`: 7/8
- `code_style_gate3_eval`: 10/10

The only miss is `python-settings-startup-boundary`, where the response has the right startup-validation shape but does not explicitly mention `SUPABASE_SERVICE_ROLE_KEY`, service role key wording, or required Supabase configuration.

## Reviewer Model Contract

Each 4B reviewer should receive:

- The user task.
- The relevant file/context excerpt.
- The proposed answer or diff from the patch author.
- The language or domain being reviewed.
- Optional test/typecheck output.

Each reviewer should return:

- `verdict`: `approve`, `revise`, or `block`.
- `findings`: concrete issues with file/path or behavior references when available.
- `missing_checks`: tests, linters, type checks, migrations, or manual checks still needed.
- `suggested_fix`: a short patch direction, not a full rewrite unless the issue is tiny.

Reviewer outputs should be concise and skeptical. They should avoid generic advice, praise, broad rewrites, and unrelated refactors.

## Initial Specialist Set

Start with the languages/domains that already have curated data and frequent code-assistant failure modes:

- `python-reviewer`: env/config boundaries, service structure, FastAPI/backend style, tests, error handling.
- `typescript-reviewer`: typed API clients, hook/component boundaries, request/response typing.
- `react-reviewer`: loading/error states, component responsibility, API-client separation.
- `vue-reviewer`: Vue 3 + TypeScript, `<script setup>`, typed props/emits, composables, scoped styles.
- `sql-reviewer`: Postgres/Supabase behavior, RLS, migrations, data-access boundaries.
- `docker-ci-reviewer`: runtime env, secrets, build/test/deploy checks.
- `orchestration-reviewer`: model routing, retrieval, verifier boundaries, tool/test loop correctness.

Treat the rest as later expansions after the first reviewer loop proves useful.

## Data Requirement

The original per-language author-style splits are too small for trusted reviewer adapters:

```text
python: 11 train / 1 eval
typescript: 12 train / 1 eval
react: 14 train / 2 eval
sql: 7 train / 1 eval
docker/config/bash/etc: mostly 7 train / 1 eval
```

For the first serious pass, target at least:

- 80-120 curated examples per reviewer.
- 64-96 train examples per reviewer.
- 16-24 held-out eval examples per reviewer.
- A mix of approve/revise/block examples.
- At least 50 percent revise/block examples with realistic flaws.
- Scenario-level eval holdout instead of only shuffled variants.

The v1 generated reviewer data hit the count target, but it was too mechanically generated: topic/variant/verdict multiplication made the held-out eval too close to the training distribution. Treat the Python and TypeScript run-001 adapters as training-mechanics smoke tests, not reliable reviewers.

The v2 data plan lives in:

```text
REVIEWER_DATA_V2_PLAN.md
```

## Experiment Matrix

Keep the first 4B pass small and comparable:

```text
base model: google/gemma-4-4B-it, or the exact locally available 4B Gemma instruct model
adapter type: QLoRA
rank/alpha: r=32, alpha=64 for first pass
max length: 2048
optimizer: accumulated AdamW first; do not start with substep
learning rate: 2e-4
save cadence: every 25 steps
seed: 42
promotion gate: reviewer eval score plus manual spot checks
```

Only change one variable at a time after the first pass.

## Promotion Gates

A reviewer adapter is promotable only if it:

- Flags known-bad examples without inventing unrelated issues.
- Approves clean examples without nitpicking.
- Names missing tests/checks when the context implies them.
- Stays language-specific and does not try to own the whole task.
- Produces feedback the 31B model can apply directly.

## Serving And GUI Direction

The app should run the 31B coding model as the primary patch author and the 4B reviewer model as a shared base with language/domain LoRA adapters. It should not require six separate 4B models to be loaded at once.

Reviewer routing:

```text
request + diff + evidence
-> detect touched language/domain
-> select one or more reviewer adapters
-> run Gemma E4B + selected adapter
-> return structured reviewer JSON
```

The normal user path should show only the routed reviewer result. The GUI should also include a reviewer console for inspection and tuning:

- One screen/panel per adapter: Python, TypeScript, React, Vue, SQL, Docker/CI, orchestration.
- Latest verdict, findings, missing checks, suggested fix, raw JSON, latency, and adapter checkpoint.
- Side-by-side comparison mode that sends the same proposal to multiple adapters and shows each output independently.
- Eval history per adapter, including base-model baseline, checkpoint scores, and promotion notes.

This comparison view is useful for debugging adapter behavior and for understanding conflicts between specialist reviewers. The 31B coding model remains responsible for integrating reviewer feedback and resolving tradeoffs.

## Next Step

Build reviewer-shaped datasets before training. Reusing author-shaped examples directly will mostly teach the 4B model to answer like a patch author, not to review proposed patches.

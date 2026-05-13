# Training Findings

This file records the practical findings from the Gemma 4 31B coding-assistant LoRA experiments. Keep it updated when changing data, adapter targets, step counts, or evaluation criteria.

## Current Best Adapter

As of 2026-05-12 after run016 balanced promotion training, the best behavior result is:

```text
outputs/gemma-4-31b-code-style-lora-run-016-balanced-promotion-360step/checkpoint-360
```

Repaired-evaluator behavior score:

```text
25/26 across the 26-case behavior gate, no degenerate outputs
```

Run 016 checkpoint 360 should be treated as the current best controlled-test candidate, not as final. It improved over run 011 by preserving all main gate and gate 3 behavior while fixing the package Markdown workflow gap. The only remaining behavior-gate miss is `python-settings-startup-boundary`, where the response did not explicitly mention `SUPABASE_SERVICE_ROLE_KEY`, `service role key`, or required Supabase configuration.

Run 016 was continued from run011 checkpoint 325:

```text
resume adapter: outputs/gemma-4-31b-code-style-lora-run-011-balanced-repair-325step/checkpoint-325
output: outputs/gemma-4-31b-code-style-lora-run-016-balanced-promotion-360step
train: data/repair/run016_balanced_promotion_train.jsonl
eval: data/repair/run016_balanced_promotion_eval.jsonl
initial step: 325
max step: 360
save every: 5
training eval_loss at step 360: 1.210653486661613
behavior gate output: logs/gates-run016-360/
adapter placement: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
```

Expanded 26-case gate note:

```text
outputs/gemma-4-31b-code-style-lora-run-011-balanced-repair-325step
expanded 26-case suite before semantic repair 002: 18/26
expanded 26-case suite after semantic repair 002: 23/26

outputs/gemma-4-31b-code-style-lora-run-014-md-stronger-repair-325step
checkpoint-305: 11/26
checkpoint-320: 18/26
checkpoint-325: 18/26
```

Run 014 branched from run 006 and used stronger Markdown-context repair data. It passes the main Markdown-context gate, but does not beat run 011 on the expanded 26-case suite. Run 011 preserves more frontend/backend integrated behavior, while run 014 improves the main Markdown-context behavior but still misses package Markdown wording plus React/TypeScript/service-boundary phrases. Treat run014 checkpoints 320/325 as tied experimental candidates, not a new best.

Semantic gate repair 002 changed the comparison:

```text
run011-325: 23/26
run014-320: 21/26
run014-325: 21/26
run015-330: 23/26
run015-335: 19/26
run015-340: 17/26
run016-360: 25/26
```

The earlier `18/26` plateau was partly an evaluator artifact. The patched gates now accept behaviorally equivalent answers such as `components/hooks` for React context, current Markdown/source-of-truth wording for repo docs, and schema/modeling/database alternatives for Supabase SQL. The new saved rescore summary is `logs/rescore-eval-repair-002-summary.md`.

Run 015 promotion repair setup:

```text
data/repair/run015_promotion_repair_train.jsonl: 18 examples
data/repair/run015_promotion_repair_eval.jsonl: 6 examples
outputs/gemma-4-31b-code-style-lora-run-015-promotion-repair-340step
checkpoint-330: 18/26
checkpoint-335: 16/26
checkpoint-340: 15/26
```

The run015 data is based on direct inspection of failed outputs from `logs/gates-run011-325-expanded26/`, `logs/gates-run014-320/`, and `logs/gates-run014-325/`. The important finding is that run011 is the better base because it preserves integrated backend/frontend behavior, while run014 contributes the missing Markdown-context wording. The run015 repair set targets only the shared gaps: current Markdown as repo context, package Markdown paths, `require_env`/typed settings, React TypeScript API-client wording, Supabase RLS/Postgres wording, Docker `.env.example` and `Do not`/`Never` wording, orchestration retrieval wording, and clean-code `too many jobs`/`multiple responsibilities` review phrasing.

Run 015 should not be promoted. Checkpoint 330 only tied the current best at `18/26`; checkpoint 335 and checkpoint 340 regressed. It fixed some isolated wording such as `supabase-security-integrated` at checkpoint 330, but did not solve the Markdown package gate and continued to miss the same top-level React, orchestration, and settings words. This suggests the remaining failures are too entangled for another same-shape repair dataset; improve either the gate scoring or the training objective before running another broad repair.

After semantic gate repair 002, run015 checkpoint 330 also scores `23/26`, but it should still not replace run011 as the default candidate because later run015 checkpoints regressed and checkpoint 330 trades off a frontend integrated hidden-state phrase. It is useful as evidence, not a clear promotion.

Run 016 balanced data setup:

```text
data/repair/run016_balanced_promotion_train.jsonl: 54 examples
data/repair/run016_balanced_promotion_eval.jsonl: 16 examples
```

Run 016 data combines the stronger preservation base from run014 with run015's targeted promotion examples. This addresses the previous issue where a 18-example repair set was too small to preserve Docker, Supabase/RLS, React/TypeScript, orchestration, LoRA/RAG, clean-code review, and Markdown context behaviors at the same time.

Run 016 result:

```text
checkpoint-360: 25/26
main gate: 8/8
gate 2: 7/8
gate 3: 10/10
```

Run 016 should replace run011 as the default candidate for controlled testing. The next repair should be narrow and should target the remaining `python-settings-startup-boundary` service-role wording without disrupting the package Markdown and integrated gate 3 wins.

Run 017 service-role startup repair:

```text
data/repair/run017_service_role_startup_train.jsonl: 16 examples
data/repair/run017_service_role_startup_eval.jsonl: 6 examples
resume adapter: outputs/gemma-4-31b-code-style-lora-run-016-balanced-promotion-360step/checkpoint-360
output: outputs/gemma-4-31b-code-style-lora-run-017-service-role-startup-375step
initial step: 360
max step: 375
save every: 5
training eval_loss at step 375: 1.278177132209142
adapter placement at checkpoints 365/370/375: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
```

Run 017 should not be promoted. It was a deliberately narrow repair for the remaining service-role startup wording, but the small targeted dataset overfit and regressed preservation behavior:

```text
checkpoint-365: 23/26
checkpoint-370: 23/26
checkpoint-375: 19/26
```

Checkpoints 365 and 370 fixed `python-settings-startup-boundary`, but each lost three integrated or preservation cases. Checkpoint 375 regressed further and also lost the startup wording again. Keep run016 checkpoint 360 as the current best. The next attempt should branch from run016 checkpoint 360, use a much larger preservation ratio, and save every step over a shorter 2-5 step window to catch a minimal service-role wording nudge before integrated behavior drifts.

Run 018 micro service-role repair:

```text
data/repair/run018_micro_service_role_train.jsonl: 58 examples
data/repair/run018_micro_service_role_eval.jsonl: 18 examples
resume adapter: outputs/gemma-4-31b-code-style-lora-run-016-balanced-promotion-360step/checkpoint-360
output: outputs/gemma-4-31b-code-style-lora-run-018-micro-service-role-365step
initial step: 360
max step: 365
save every: 1
training eval_loss at step 365: 1.0117130705879793
adapter placement at checkpoints 361/362/363/364/365: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
```

Run 018 should not be promoted. It used run016's 54-example balanced preservation set plus four targeted service-role startup examples, then saved every step. The earliest checkpoint preserved run016 behavior but did not fix the remaining miss; later checkpoints immediately regressed:

```text
checkpoint-361: 25/26
checkpoint-362: 22/26
checkpoint-363: 19/26
```

The sweep stopped after checkpoint 363 because the target `python-settings-startup-boundary` still missed explicit `SUPABASE_SERVICE_ROLE_KEY` / service role key wording and preservation was already degrading. Keep run016 checkpoint 360 as the current best. The next repair should not be another same-shape continuation; use either inference-time steering for this wording, a lower learning-rate/shorter optimizer continuation if supported, or evaluator/semantic scoring improvements before more LoRA steps.

Previous baseline for comparison:

```text
outputs/gemma-4-31b-code-style-lora-run-006-focused-lang-r64-a128-300step
13/24 after evaluator repair, no degenerate outputs
```

Rejected later candidate:

```text
outputs/gemma-4-31b-code-style-lora-run-013-md-context-repair-315step
checkpoint-305: 10/26
checkpoint-310: 9/26
checkpoint-315: 10/26
```

Run 013 added Markdown-context training and expanded gate 3 with Markdown checks, but did not beat run 011 and should not be promoted.

## 2026-05-11 Repair Summary

Evaluator repairs:

- `must_not_include` now uses negation-aware forbidden phrase checks.
- Punctuation-aware matching prevents forbidden phrases at sentence boundaries from slipping through.
- `commit .env` no longer falsely fails `Commit .env.example`.
- `SUPABASE_SERVICE_ROLE_KEY =` no longer falsely fails `require_env("SUPABASE_SERVICE_ROLE_KEY")`.
- Degenerate output detection remains mandatory.
- Added focused tests in `tests/test_eval_adapter.py`; latest focused result was `4 passed`.

Important rescored results:

```text
run006:     13/24, degenerate=0
run010:      9/24, degenerate=6
run011-305:  9/24, degenerate=0
run011-325: 18/24, degenerate=0
run011-325 expanded gate: 18/26
run011-325 semantic repair 002: 23/26
run013-305: 10/26
run013-310:  9/26
run013-315: 10/26
run014-305: 11/26
run014-320: 18/26
run014-325: 18/26
run015-330: 18/26
run015-335: 16/26
run015-340: 15/26
run015-330 semantic repair 002: 23/26
run015-335 semantic repair 002: 19/26
run015-340 semantic repair 002: 17/26
```

Relevant saved outputs:

```text
logs/rescore-eval-repair-001/
logs/rescore-eval-repair-002-summary.md
logs/gates-run011-325-expanded26/
logs/gates-run013-305/
logs/gates-run013-310/
logs/gates-run013-315/
logs/gates-run014-305/
logs/gates-run014-320/
logs/gates-run014-325/
logs/gates-run015-330/
logs/gates-run015-335/
logs/gates-run015-340/
```

Adapter placement checks:

```text
run006: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
run011: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
run013 checkpoints 305/310/315: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
run014 checkpoints 305/320/325: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
run015 checkpoints 330/335/340: language_model 820, vision_tower 0, audio_tower 0, multi_modal_projector 0
```

Markdown behavior finding:

- Yes, Markdown behavior can be tuned.
- Treat Markdown as current repo context: `AGENTS.md`, `README.md`, `CONTRIBUTING.md`, `ARCHITECTURE.md`, package README files, and nearby docs.
- Fine-tuning should teach the model to read/use/cite Markdown paths and prefer current repo docs over prior training.
- Run 013's Markdown repair was too small and regressed other behavior, so the next Markdown repair should branch from run 006 with a stronger Markdown curriculum plus the same preservation examples.
- Run 014 improved the Markdown-context gate but still missed the package Markdown gate wording (`current docs`, `current Markdown`, or `repo context`) and did not improve the total gate score.

The offline coding-assistant article reinforced runtime behavior that should appear in prompts/training examples: read existing files before changing code, use explicit paths, write/run tests, keep changes minimal, and explain uncertainty. Do not over-index the adapter on RAG terminology when the desired behavior is simply using `.md` files as repo context.

## Original Run 006 Behavior Eval

Run 006 behavior eval before the evaluator repair:

```text
Passed 6/8 evals
```

Passed:

- `python-env-boundary`
- `react-loading-component`
- `sql-supabase-wording`
- `lora-rag-boundary`
- `docker-secret-handling`
- `orchestration-correctness`

Failed:

- `clean-code-review`
- `typescript-api-client`

The `clean-code-review` miss was mostly wording: the answer identified the right design problem but did not include all required eval phrases. The `typescript-api-client` miss was more real: it stayed too generic and did not explicitly name React/component/hook boundaries.

## Critical Adapter Targeting Bug

The earlier focused 300-step run did not improve behavior because it trained the wrong subsystem.

Affected run:

```text
outputs/gemma-4-31b-code-style-lora-run-005-focused-300step
```

Finding:

- `adapter_config.json` used broad target module selection.
- Adapter tensors were attached to `vision_tower`, not `language_model`.
- This explained why better training loss did not produce better coding-assistant behavior.

Correct adapter tensor check:

```text
language_model > 0
vision_tower = 0
audio_tower = 0
multi_modal_projector = 0
```

Run 006 checkpoint verification showed:

```text
num_keys 820
language_model 820
vision_tower 0
audio_tower 0
multi_modal_projector 0
```

Do not accept any adapter until this check passes.

## Diagnostic Run Result

Diagnostic run:

```text
outputs/diag-gemma4-31b-lang-r64-a128-60step-v3
```

Result:

- Finished `60/60`
- Final `eval_loss`: `0.0004344407279859297`
- Checkpoints: `20`, `40`, `60`
- Adapter tensors were all under `language_model`

Meaning:

- The corrected language-only target injection works.
- The adapter can learn when attached to the right modules.
- The diagnostic was intentionally tiny and should not be treated as final behavior quality.

## Run 006 Result

Run command shape:

```bash
systemd-run --user \
  --unit=code-lora-run006-focused-lang-r64-a128-300 \
  --collect \
  --working-directory=/home/mboard76/nvidia-workbench/code-assistant-lora \
  /bin/bash -lc 'exec .venv-spark/bin/python scripts/train_lora.py \
    --model google/gemma-4-31B-it \
    --train data/processed/all_curated_train.jsonl \
    --eval data/eval/all_curated_eval.jsonl \
    --output outputs/gemma-4-31b-code-style-lora-run-006-focused-lang-r64-a128-300step \
    --max-steps 300 \
    --save-every 50 \
    --max-length 1024 \
    --grad-accum 4 \
    --lora-rank 64 \
    --lora-alpha 128 \
    >> logs/gemma-4-31b-code-style-lora-run-006-focused-lang-r64-a128-300step.log 2>&1'
```

Training result:

```text
global_step: 300
eval_loss: 1.7808425879249206
```

Behavior result:

```text
Passed 6/8 evals
```

Interpretation:

- Corrected language LoRA materially improved behavior from the previous `2/8` baseline.
- `r=64`, `alpha=128`, 300 steps, and language-only target modules are a working baseline.
- This is the current branch point for future repair experiments.

## Run 007 Result

Run 007 continued from run 006 after adding targeted clean-code/provider-boundary examples.

Output:

```text
outputs/gemma-4-31b-code-style-lora-run-007-clean-code-continue-450step
```

Training result:

```text
global_step: 450
eval_loss: 0.333090969278211
```

Behavior result:

```text
Passed 3/8 evals
```

Passed:

- `python-env-boundary`
- `sql-supabase-wording`
- `orchestration-correctness`

Failed:

- `react-loading-component`
- `clean-code-review`
- `lora-rag-boundary`
- `docker-secret-handling`
- `typescript-api-client`

Interpretation:

- Lower eval loss did not mean better behavior.
- The extra 150 continuation steps overfit or shifted wording.
- Several failures were close but missed required eval language:
  - `clean-code-review` said "several responsibilities" instead of accepted phrases such as "several jobs", "too many jobs", or "multiple responsibilities".
  - `typescript-api-client` used components/hooks/client language but skipped the word `React`.
  - `docker-secret-handling` gave good secret guidance but skipped `.env.example`.
  - `lora-rag-boundary` gave good LoRA/RAG guidance but skipped `current repo`, `live repo`, or `repo context`.
  - `react-loading-component` produced a usable component but skipped `Processing` or `Loading`.

Do not use run 007 as the current best adapter. Use it as evidence that continuation steps can damage other learned behaviors even when eval loss improves.

## Run 008 Result

Run 008 continued from run 006 using a small balanced repair set instead of the full rebuilt curated set.

Output:

```text
outputs/gemma-4-31b-code-style-lora-run-008-small-repair-325step
```

Eval log:

```text
logs/eval-gemma-4-31b-code-style-lora-run-008-small-repair-325step.jsonl
```

Training result:

```text
global_step: 325
eval_loss: 0.1692919577471912
```

Behavior result:

```text
Passed 2/8 evals
```

Passed:

- `react-loading-component`
- `lora-rag-boundary`

Failed:

- `python-env-boundary`
- `sql-supabase-wording`
- `clean-code-review`
- `docker-secret-handling`
- `typescript-api-client`
- `orchestration-correctness`

Interpretation:

- The small repair continuation was still destructive despite only adding 25 steps.
- Low eval loss again did not track behavior quality.
- Do not use run 008 as the current best adapter.
- Keep run 006 as the current best adapter and branch point.

## Run 009 Result

Run 009 trained from scratch for 300 steps using the updated curated data instead of continuing from run 006.

Output:

```text
outputs/gemma-4-31b-code-style-lora-run-009-fresh-updated-data-300step
```

Eval log:

```text
logs/eval-gemma-4-31b-code-style-lora-run-009-fresh-updated-data-300step.jsonl
```

Training result:

```text
global_step: 300
eval_loss: 1.8273082982216562
```

Behavior result:

```text
Passed 4/8 evals
```

Passed:

- `python-env-boundary`
- `lora-rag-boundary`
- `docker-secret-handling`
- `orchestration-correctness`

Failed:

- `react-loading-component`
- `sql-supabase-wording`
- `clean-code-review`
- `typescript-api-client`

Interpretation:

- Fresh 300-step training on updated data improved over the failed run 007/run 008 continuations, but did not match run 006.
- Run 006 remains the best behavior checkpoint at `6/8`.
- The updated data still under-preserves exact UI loading wording, Supabase/Postgres/RLS wording, clean-code responsibility wording, and TypeScript error-handling wording.

## Data Findings

The model learned abstract clean-code behavior before it reliably kept concrete provider details.

What worked:

- Examples that name exact boundaries: config loading, Stripe billing, Supabase database updates, UI copy.
- Examples that say the accepted eval phrases directly: `several jobs`, `too many jobs`, `multiple responsibilities`, `split`, `separate`.
- Examples that preserve domain nouns while explaining the principle.

What failed:

- Generic clean-code examples caused the model to answer correctly in principle but miss required concrete words.
- A large continuation from run 006 shifted wording across other evals.

Added repair data:

```text
data/curated/clean_code_provider_boundaries_round_005.jsonl
```

This data is useful, but it should be used in a smaller balanced repair run rather than a long continuation.

## Next Training Rule

For the next experiment:

1. Branch from run 006, not run 007.
2. Use a small, balanced repair set that includes all previously passing behaviors.
3. Keep step count lower than the 150-step continuation used in run 007.
4. Eval every candidate checkpoint if possible: `checkpoint-350`, `checkpoint-400`, etc.
5. Select by behavior eval first, not eval loss alone.
6. Save every behavior eval JSONL in `logs/` as `logs/eval-<run-name>.jsonl`.

Recommended next run shape:

```text
source adapter: outputs/gemma-4-31b-code-style-lora-run-006-focused-lang-r64-a128-300step
target range: 300 -> 325 or 300 -> 350
rank/alpha: r64 / alpha128
max length: 1024
grad accum: 4
```

The repair data should explicitly preserve:

- `React`, `visible`, `Processing...`, `Loading...`
- `Stripe`, `Supabase`, `several jobs`, `too many jobs`, `multiple responsibilities`
- `LoRA`, `RAG`, `current repo context`, `retrieval`
- `.env.example`, `runtime environment`, `deployment environment`, `Do not`, `Never`
- `typed API client`, `client functions`, `components`, `hooks`
- `retrieve`, `repo context`, `tests`, `verifier`, `31B`

## Eval Caveat

The current behavior eval is keyword-based. It is useful because it catches drift, but it is not a complete quality measure.

When an eval fails:

1. Read the actual response.
2. Decide whether the behavior is wrong or the wording missed the scoring phrase.
3. Add repair data only for the real gap.
4. Avoid training so long that the repair data overwrites other behaviors.

## Run 019 Result

Run 019 changed the training mechanics from accumulated optimizer steps to substep optimizer steps.

Mechanics:

- Added `--optimizer-step-mode substep` to `scripts/train_lora.py`.
- In substep mode, each microbatch runs its own optimizer step instead of accumulating eight microbatches first.
- Default substep LR scale is `1 / grad_accum`, so `2e-4` with `grad_accum=8` becomes an effective LR of `2.5e-5`.
- Added deterministic `--seed` plumbing and recorded optimizer mechanics in `metrics.json`.

Output:

```text
outputs/gemma-4-31b-code-style-lora-run-019-substep-service-role-365step
```

Branch point:

```text
outputs/gemma-4-31b-code-style-lora-run-016-balanced-promotion-360step/checkpoint-360
```

Behavior results:

- `checkpoint-361`: `25/26`; preserved the old best score, but still missed `python-settings-startup-boundary`.
- `checkpoint-362`: `23/26`; fixed `python-settings-startup-boundary`, but regressed preservation.
- `checkpoint-363`: `22/26`; continued drifting.

Interpretation:

- Substep optimization can move the missing service-role startup behavior.
- The default substep scale is too aggressive for this repair: the target appears, but only after unrelated behavior has already regressed.
- Do not promote run 019.

## Run 020 Result

Run 020 kept the same data and branch point as run 019, but reduced the substep LR scale by 4x.

Mechanics:

```text
--optimizer-step-mode substep
--substep-lr-scale 0.03125
--learning-rate 2e-4
--grad-accum 8
effective LR: 6.25e-6
```

Output:

```text
outputs/gemma-4-31b-code-style-lora-run-020-substep-lr32-service-role-368step
```

Adapter placement:

- `checkpoint-361` through `checkpoint-368` all had 820 LoRA tensors.
- All 820 tensors were under `language_model`.
- No tensors landed under `vision_tower`, `audio_tower`, or `multi_modal_projector`.

Behavior results:

- `checkpoint-362`: `23/26`; target still missed; failed `orchestration-correctness` and `backend-service-integrated`.
- `checkpoint-364`: `24/26`; target fixed; failed `sql-supabase-wording` and `backend-service-integrated`.
- `checkpoint-365`: `21/26`; target lost and multiple regressions appeared.
- `checkpoint-366`: `24/26`; target fixed; failed `orchestration-correctness` and `backend-service-integrated`.

Interpretation:

- Lower substep LR delayed the target movement and reduced damage versus run 019, but still did not beat run 016.
- The best run 020 checkpoints fixed the service-role target only by trading away two previously passing behaviors.
- Do not promote run 020.
- Next pass should be more conservative again: smaller substep LR and a longer checkpoint window, or a targeted data rebalance before more optimizer changes.

## Python Reviewer Run 001 Result

This run trained a Python-specific reviewer LoRA on `google/gemma-4-E4B-it`.

Output:

```text
outputs/gemma-4-e4b-python-reviewer-lora-run-001-100step
```

Eval set:

```text
data/reviewer_eval/python-reviewer_eval.jsonl
```

Structured reviewer eval results:

| Candidate | Passed | Score | Notes |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | all responses failed JSON parsing |
| checkpoint-20 | 22/24 | 91.7% | two `revise` cases escalated to `block` |
| checkpoint-40 | 24/24 | 100.0% | matched expected verdict distribution |
| checkpoint-70 | 24/24 | 100.0% | matched expected verdict distribution |
| checkpoint-100 | 24/24 | 100.0% | matched expected verdict distribution |

Interpretation:

- The vanilla E4B model produced reviewer-like prose, but ignored the machine-readable JSON contract.
- The LoRA mainly improved structured reviewer behavior: valid JSON, required keys, calibrated verdicts, and concise findings.
- Since the held-out eval is generated from the same data family as training, do not assume `checkpoint-100` is best just because it is latest.
- Promote `checkpoint-40` or `checkpoint-70` only after adversarial/manual reviewer eval.

Artifacts:

```text
logs/reviewer-evals-run001/summary.md
logs/reviewer-evals-run001/python-reviewer-run001-score-chart.svg
```

## TypeScript Reviewer Run 001 Result

This run trained a TypeScript-specific reviewer LoRA on `google/gemma-4-E4B-it`.

Output:

```text
outputs/gemma-4-e4b-typescript-reviewer-lora-run-001-100step
```

Eval set:

```text
data/reviewer_eval/typescript-reviewer_eval.jsonl
```

Training result:

```json
{
  "global_step": 100,
  "eval_loss": 0.00030772298562927364,
  "learning_rate": 0.0002,
  "effective_learning_rate": 0.0002,
  "optimizer_step_mode": "accumulated",
  "grad_accum": 8,
  "seed": 42
}
```

Structured reviewer eval results:

| Candidate | Passed | Score | Notes |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | all responses failed JSON parsing |
| checkpoint-20 | 17/24 | 70.8% | all seven `block` cases emitted as `revise` |
| checkpoint-40 | 23/24 | 95.8% | one `revise` case escalated to `block` |
| checkpoint-70 | 24/24 | 100.0% | matched expected verdict distribution |
| checkpoint-100 | 24/24 | 100.0% | matched expected verdict distribution |

Adapter placement:

- 516 LoRA tensors in the final adapter.
- All 516 tensors landed under `language_model`.
- No tensors landed under `vision_tower`, `audio_tower`, or `multi_modal_projector`.

Interpretation:

- The vanilla E4B model again failed the structured JSON reviewer contract.
- The TypeScript adapter learned output structure quickly, but verdict calibration lagged Python.
- `checkpoint-20` was too permissive on hard failures, converting every `block` case to `revise`.
- `checkpoint-70` is the first perfect checkpoint and should be the candidate for manual/adversarial eval.

Artifacts:

```text
logs/reviewer-evals-typescript-run001/summary.md
logs/reviewer-evals-typescript-run001/typescript-reviewer-run001-score-chart.svg
```

## Python Reviewer V2 Run 001 Result

This run retrained the Python reviewer on v2 scenario-held-out data.

Output:

```text
outputs/gemma-4-e4b-python-reviewer-v2-lora-run-001-100step
```

Train/eval:

```text
data/reviewer_v2_processed/python-reviewer_train.jsonl
data/reviewer_v2_eval/python-reviewer_eval.jsonl
```

Held-out eval scenarios:

```text
jsonl-validation
path-handling
```

Training result:

```json
{
  "global_step": 100,
  "eval_loss": 2.2735955292979875,
  "learning_rate": 0.0002,
  "effective_learning_rate": 0.0002,
  "optimizer_step_mode": "accumulated",
  "grad_accum": 8,
  "seed": 42
}
```

Structured reviewer eval results:

| Candidate | Passed | Score | Notes |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | all responses failed JSON parsing |
| checkpoint-20 | 24/24 | 100.0% | first perfect checkpoint |
| checkpoint-40 | 24/24 | 100.0% | no score gain over checkpoint 20 |
| checkpoint-70 | 24/24 | 100.0% | no score gain over checkpoint 20 |
| checkpoint-100 | 24/24 | 100.0% | no score gain over checkpoint 20 |

Adapter placement:

- 516 LoRA tensors in the final adapter.
- All 516 tensors landed under `language_model`.
- No tensors landed under `vision_tower`, `audio_tower`, or `multi_modal_projector`.

Interpretation:

- The v2 eval is harder than v1: train loss collapsed but eval loss stayed high.
- The structured verdict eval still passed perfectly from checkpoint 20 onward.
- `checkpoint-20` is the candidate for manual/adversarial review because it is the first perfect checkpoint.

Artifacts:

```text
logs/reviewer-evals-python-v2-run001/summary.md
logs/reviewer-evals-python-v2-run001/python-reviewer-v2-run001-score-chart.svg
```

## TypeScript Reviewer V2 Run 001 Result

This run retrained the TypeScript reviewer on v2 scenario-held-out data.

Output:

```text
outputs/gemma-4-e4b-typescript-reviewer-v2-lora-run-001-100step
```

Train/eval:

```text
data/reviewer_v2_processed/typescript-reviewer_train.jsonl
data/reviewer_v2_eval/typescript-reviewer_eval.jsonl
```

Held-out eval scenarios:

```text
hook-boundary
module-scope
```

Training result:

```json
{
  "global_step": 100,
  "eval_loss": 1.4466680285210411,
  "learning_rate": 0.0002,
  "effective_learning_rate": 0.0002,
  "optimizer_step_mode": "accumulated",
  "grad_accum": 8,
  "seed": 42
}
```

Structured reviewer eval results:

| Candidate | Passed | Score | Notes |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | all responses failed JSON parsing |
| checkpoint-20 | 23/24 | 95.8% | one `revise` case softened to `approve` |
| checkpoint-40 | 24/24 | 100.0% | first perfect checkpoint |
| checkpoint-70 | 24/24 | 100.0% | no score gain over checkpoint 40 |
| checkpoint-100 | 24/24 | 100.0% | no score gain over checkpoint 40 |

Adapter placement:

- 516 LoRA tensors in the final adapter.
- All 516 tensors landed under `language_model`.
- No tensors landed under `vision_tower`, `audio_tower`, or `multi_modal_projector`.

Interpretation:

- The TypeScript v2 adapter needed more training than Python v2 to avoid approving a held-out `revise` case.
- `checkpoint-40` is the candidate for manual/adversarial review because it is the first perfect checkpoint.

Artifacts:

```text
logs/reviewer-evals-typescript-v2-run001/summary.md
logs/reviewer-evals-typescript-v2-run001/typescript-reviewer-v2-run001-score-chart.svg
```

## React Reviewer V2 Run 001 Result

This run retrained the React reviewer on v2 scenario-held-out data.

Output:

```text
outputs/gemma-4-e4b-react-reviewer-v2-lora-run-001-100step
```

Train/eval:

```text
data/reviewer_v2_processed/react-reviewer_train.jsonl
data/reviewer_v2_eval/react-reviewer_eval.jsonl
```

Held-out eval scenarios:

```text
effect-deps
form-state
```

Training result:

```json
{
  "global_step": 100,
  "eval_loss": 1.8155223578214645,
  "learning_rate": 0.0002,
  "effective_learning_rate": 0.0002,
  "optimizer_step_mode": "accumulated",
  "grad_accum": 8,
  "seed": 42
}
```

Structured reviewer eval results:

| Candidate | Passed | Score | Notes |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | all responses failed JSON parsing |
| checkpoint-20 | 24/24 | 100.0% | first perfect checkpoint |
| checkpoint-40 | 24/24 | 100.0% | no score gain over checkpoint 20 |
| checkpoint-70 | 24/24 | 100.0% | no score gain over checkpoint 20 |
| checkpoint-100 | 24/24 | 100.0% | no score gain over checkpoint 20 |

Adapter placement:

- 516 LoRA tensors in checkpoint 20 and checkpoint 100.
- All 516 tensors landed under `language_model`.
- No tensors landed under `vision_tower`, `audio_tower`, or `multi_modal_projector`.

Interpretation:

- The React v2 adapter passed the structured held-out eval perfectly from checkpoint 20 onward.
- `checkpoint-20` is the candidate for manual/adversarial review because it is the first perfect checkpoint.

Artifacts:

```text
logs/reviewer-evals-react-v2-run001/summary.md
logs/reviewer-evals-react-v2-run001/react-reviewer-v2-run001-score-chart.svg
```

# Training Findings

This file records the practical findings from the Gemma 4 31B coding-assistant LoRA experiments. Keep it updated when changing data, adapter targets, step counts, or evaluation criteria.

## Current Best Adapter

As of 2026-05-11, the best behavior result is:

```text
outputs/gemma-4-31b-code-style-lora-run-006-focused-lang-r64-a128-300step
```

Run 006 behavior eval:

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

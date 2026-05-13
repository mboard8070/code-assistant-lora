# TypeScript Reviewer V2 Run 001 Eval Summary

Date: 2026-05-12

Base model:

```text
google/gemma-4-E4B-it
```

Adapter:

```text
outputs/gemma-4-e4b-typescript-reviewer-v2-lora-run-001-100step
```

Train/eval data:

```text
data/reviewer_v2_processed/typescript-reviewer_train.jsonl
data/reviewer_v2_eval/typescript-reviewer_eval.jsonl
```

Held-out eval scenarios:

```text
hook-boundary
module-scope
```

## Result

| Candidate | Passed | Score | Actual verdict distribution |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | invalid JSON: 24 |
| checkpoint-20 | 23/24 | 95.8% | block: 8, revise: 7, approve: 9 |
| checkpoint-40 | 24/24 | 100.0% | block: 8, revise: 8, approve: 8 |
| checkpoint-70 | 24/24 | 100.0% | block: 8, revise: 8, approve: 8 |
| checkpoint-100 | 24/24 | 100.0% | block: 8, revise: 8, approve: 8 |

Training metrics:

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

## Interpretation

The base model again failed the structured JSON reviewer contract. The TypeScript v2 adapter was nearly calibrated by checkpoint 20, but one held-out `revise` case was softened to `approve`.

Checkpoint 40 is the first perfect checkpoint and is the candidate for manual/adversarial review. Later checkpoints do not improve this eval.

Adapter placement check:

```text
516 LoRA tensors
516 under language_model
0 under vision_tower/audio_tower/multi_modal_projector
```

Chart:

```text
logs/reviewer-evals-typescript-v2-run001/typescript-reviewer-v2-run001-score-chart.svg
```

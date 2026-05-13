# Python Reviewer V2 Run 001 Eval Summary

Date: 2026-05-12

Base model:

```text
google/gemma-4-E4B-it
```

Adapter:

```text
outputs/gemma-4-e4b-python-reviewer-v2-lora-run-001-100step
```

Train/eval data:

```text
data/reviewer_v2_processed/python-reviewer_train.jsonl
data/reviewer_v2_eval/python-reviewer_eval.jsonl
```

Held-out eval scenarios:

```text
jsonl-validation
path-handling
```

## Result

| Candidate | Passed | Score | Actual verdict distribution |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | invalid JSON: 24 |
| checkpoint-20 | 24/24 | 100.0% | revise: 8, approve: 8, block: 8 |
| checkpoint-40 | 24/24 | 100.0% | revise: 8, approve: 8, block: 8 |
| checkpoint-70 | 24/24 | 100.0% | revise: 8, approve: 8, block: 8 |
| checkpoint-100 | 24/24 | 100.0% | revise: 8, approve: 8, block: 8 |

Training metrics:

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

## Interpretation

The scenario-held-out v2 eval is materially harder than the v1 eval: training loss went near zero, while eval loss remained high. Despite that, the structured verdict eval was perfect from checkpoint 20 onward.

The base model again failed the reviewer JSON contract. The adapter learned the structured contract and held-out scenario verdict calibration quickly.

Recommended candidate for manual/adversarial review: `checkpoint-20`, because it is the first perfect checkpoint. Later checkpoints do not improve this eval and may carry more memorization risk.

Adapter placement check:

```text
516 LoRA tensors
516 under language_model
0 under vision_tower/audio_tower/multi_modal_projector
```

Chart:

```text
logs/reviewer-evals-python-v2-run001/python-reviewer-v2-run001-score-chart.svg
```

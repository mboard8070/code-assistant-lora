# React Reviewer V2 Run 001 Eval Summary

Date: 2026-05-12

Base model:

```text
google/gemma-4-E4B-it
```

Adapter:

```text
outputs/gemma-4-e4b-react-reviewer-v2-lora-run-001-100step
```

Train/eval data:

```text
data/reviewer_v2_processed/react-reviewer_train.jsonl
data/reviewer_v2_eval/react-reviewer_eval.jsonl
```

Held-out eval scenarios:

```text
effect-deps
form-state
```

## Result

| Candidate | Passed | Score | Actual verdict distribution |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | invalid JSON: 24 |
| checkpoint-20 | 24/24 | 100.0% | block: 8, approve: 8, revise: 8 |
| checkpoint-40 | 24/24 | 100.0% | block: 8, approve: 8, revise: 8 |
| checkpoint-70 | 24/24 | 100.0% | block: 8, approve: 8, revise: 8 |
| checkpoint-100 | 24/24 | 100.0% | block: 8, approve: 8, revise: 8 |

Training metrics:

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

## Interpretation

The base model again failed the structured JSON reviewer contract. The React v2 adapter passed the held-out eval perfectly from checkpoint 20 onward.

Checkpoint 20 is the first perfect checkpoint and is the candidate for manual/adversarial review. Later checkpoints do not improve this eval.

Adapter placement check:

```text
516 LoRA tensors
516 under language_model
0 under vision_tower/audio_tower/multi_modal_projector
```

Chart:

```text
logs/reviewer-evals-react-v2-run001/react-reviewer-v2-run001-score-chart.svg
```

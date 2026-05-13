# TypeScript Reviewer Run 001 Eval Summary

Date: 2026-05-12

Base model:

```text
google/gemma-4-E4B-it
```

Adapter:

```text
outputs/gemma-4-e4b-typescript-reviewer-lora-run-001-100step
```

Eval set:

```text
data/reviewer_eval/typescript-reviewer_eval.jsonl
```

## Result

| Candidate | Passed | Score | Actual verdict distribution |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | invalid JSON: 24 |
| checkpoint-20 | 17/24 | 70.8% | revise: 16, approve: 8, block: 0 |
| checkpoint-40 | 23/24 | 95.8% | revise: 8, approve: 8, block: 8 |
| checkpoint-70 | 24/24 | 100.0% | revise: 9, approve: 8, block: 7 |
| checkpoint-100 | 24/24 | 100.0% | revise: 9, approve: 8, block: 7 |

Expected verdict distribution:

```text
revise: 9, approve: 8, block: 7
```

## Interpretation

The vanilla E4B model again failed the structured reviewer contract: all 24 baseline responses were invalid JSON.

The TypeScript adapter learned schema obedience early, but verdict calibration lagged Python. At checkpoint 20 it under-blocked every `block` example as `revise`. By checkpoint 40 only one `revise` case was over-escalated to `block`. Checkpoints 70 and 100 matched all held-out generated eval cases.

Recommended candidate for the next pass: `checkpoint-70`, pending adversarial/manual eval. It is the first perfect checkpoint and should be preferred over `checkpoint-100` unless manual eval shows a reason to use the later adapter.

Adapter placement check:

```text
516 LoRA tensors
516 under language_model
0 under vision_tower/audio_tower/multi_modal_projector
```

Chart:

```text
logs/reviewer-evals-typescript-run001/typescript-reviewer-run001-score-chart.svg
```

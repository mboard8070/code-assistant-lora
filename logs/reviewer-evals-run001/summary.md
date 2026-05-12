# Python Reviewer Run 001 Eval Summary

Date: 2026-05-12

Base model:

```text
google/gemma-4-E4B-it
```

Adapter:

```text
outputs/gemma-4-e4b-python-reviewer-lora-run-001-100step
```

Eval set:

```text
data/reviewer_eval/python-reviewer_eval.jsonl
```

## Result

| Candidate | Passed | Score | Actual verdict distribution |
| --- | ---: | ---: | --- |
| Base E4B, no adapter | 0/24 | 0.0% | invalid JSON: 24 |
| checkpoint-20 | 22/24 | 91.7% | revise: 7, approve: 8, block: 9 |
| checkpoint-40 | 24/24 | 100.0% | revise: 9, approve: 8, block: 7 |
| checkpoint-70 | 24/24 | 100.0% | revise: 9, approve: 8, block: 7 |
| checkpoint-100 | 24/24 | 100.0% | revise: 9, approve: 8, block: 7 |

Expected verdict distribution:

```text
revise: 9, approve: 8, block: 7
```

## Interpretation

The vanilla E4B model was not useless as a reviewer. Its raw responses were reviewer-like prose and often identified the issue, but every eval failed because the response ignored the required JSON contract.

The LoRA primarily improved reviewer-interface behavior: valid structured JSON, required fields, calibrated verdict labels, and concise findings. By checkpoint 40, the adapter matched all 24 held-out generated eval cases.

Checkpoint 20 was conservative: both misses were expected `revise` cases emitted as `block`.

Recommended candidate for the next pass: `checkpoint-40` or `checkpoint-70`, pending adversarial/manual eval. Since the eval is generated from the same data family as training, `checkpoint-100` should not be assumed better just because it is later.

Chart:

```text
logs/reviewer-evals-run001/python-reviewer-run001-score-chart.svg
```

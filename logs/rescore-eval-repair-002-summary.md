# Rescore Eval Repair 002

Date: 2026-05-11

Purpose:

- Address brittle keyword gates by accepting equivalent good wording.
- Address undersized repair data by creating a larger balanced preservation/promotion dataset.

Patched gate results from saved responses:

```text
logs/gates-run011-325-expanded26: 23/26
logs/gates-run014-320:            21/26
logs/gates-run014-325:            21/26
logs/gates-run015-330:            23/26
logs/gates-run015-335:            19/26
logs/gates-run015-340:            17/26
```

Remaining failures:

```text
run011-325:
- orchestration-correctness: missing retrieve/repo-context wording
- supabase-security-integrated: missing RLS wording
- package-markdown-integrated: missing packages/web/README.md and package/API details

run015-330:
- orchestration-correctness: missing retrieve/repo-context wording
- frontend-api-integrated: missing visible/return-null hidden-state wording
- package-markdown-integrated: missing packages/web/README.md and package/API details
```

New balanced data:

```text
data/repair/run016_balanced_promotion_train.jsonl: 54 examples
data/repair/run016_balanced_promotion_eval.jsonl: 16 examples
```

Validation:

```text
evals/code_style_eval.jsonl: 8 records
evals/code_style_gate2_eval.jsonl: 8 records
evals/code_style_gate3_eval.jsonl: 10 records
run016 train: 54 records
run016 eval: 16 records
tests/test_eval_adapter.py: 4 passed
```

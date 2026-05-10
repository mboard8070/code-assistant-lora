# Eval Log: gemma-4-31b-code-style-lora-run-001

Date: 2026-05-09

## Adapter

- Base model: `google/gemma-4-31B-it`
- Adapter: `outputs/gemma-4-31b-code-style-lora-run-001`
- Training steps: `20`
- Training eval loss: `5.321280395283418`

## Eval Command

```bash
.venv-spark/bin/python scripts/eval_adapter.py \
  --base-model google/gemma-4-31B-it \
  --adapter outputs/gemma-4-31b-code-style-lora-run-001 \
  --out outputs/gemma-4-31b-code-style-lora-run-001/eval_results.jsonl \
  --max-new-tokens 384
```

The command was run as user systemd unit `code-lora-eval-001.service`, so console output is available with:

```bash
journalctl --user -u code-lora-eval-001.service -a --no-pager
```

## Result

- Keyword score: `0/8`
- Output file: `outputs/gemma-4-31b-code-style-lora-run-001/eval_results.jsonl`
- Runtime note: generation completed, GPU memory was released afterward.

## Failures

| Eval | Result | Missing keyword checks |
| --- | --- | --- |
| `python-env-boundary` | FAIL | `require_env`, `Missing required environment variable`, `dataclass` |
| `react-loading-component` | FAIL | `Processing` |
| `sql-supabase-wording` | FAIL | `row-level security` |
| `clean-code-review` | FAIL | `several jobs`, `split`, `billing` |
| `lora-rag-boundary` | FAIL | `current repo` |
| `docker-secret-handling` | FAIL | `Do not`, `runtime environment` |
| `typescript-api-client` | FAIL | `typed`, `API client`, `errors`, `React` |
| `orchestration-correctness` | FAIL | `tests`, `retrieve` |

## Readout

The keyword harness is currently too brittle to be the only quality gate. Several responses were useful but failed because the model used different phrasing than the expected keyword list. For example, the Supabase answer used `Row Level Security (RLS)`, while the eval expected the exact phrase `row-level security`.

The adapter did produce long, coherent answers, but it did not reliably mirror the exact repo-specific wording we are trying to teach. The next iteration should improve both sides:

- tighten the training examples around exact preferred phrases and repo-specific framing;
- add shorter, direct-answer examples so the model avoids generic tutorial-style intros;
- update the eval harness to support phrase aliases and qualitative checks, not only exact substring matches;
- add a base-model comparison run so we can measure whether the adapter improved behavior relative to untrained Gemma 4 31B.

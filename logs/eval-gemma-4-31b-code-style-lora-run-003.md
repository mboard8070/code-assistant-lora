# Gemma 4 31B Code Style LoRA - Run 003

Date: 2026-05-10

## Training

- Base model: `google/gemma-4-31B-it`
- Adapter output: `outputs/gemma-4-31b-code-style-lora-run-003-200step`
- Training data: `data/processed/all_curated_train.jsonl`
- Eval split: `data/eval/all_curated_eval.jsonl`
- Steps: `200`
- Batch size: `1`
- Gradient accumulation: `8`
- Max length: `2048`
- LoRA rank: `16`
- LoRA alpha: `32`
- Checkpoints written: `25`, `50`, `75`, `100`, `125`, `150`, `175`, `200`
- Trainable parameters: `11,052,288`
- Total parameters: `31,284,138,800`
- Trainable percent: `0.0353`
- Final eval loss: `4.653187327914768`

Run 003 doubled the optimizer steps from the 100-step Run 002, but the final eval loss stayed unchanged at `4.653187327914768`.

## Thermal Notes

Training was monitored with a watchdog that checked GPU temperature every 30 seconds and would stop the training process at `86C`.

- Watchdog samples: `147`
- Training temperature range sampled: `44C` to `85C`
- Highest watchdog sample: `85C`
- Watchdog stop threshold was not reached
- GPU returned to idle around `59C` after training and eval

## Automated Eval

Eval command:

```bash
.venv-spark/bin/python scripts/eval_adapter.py \
  --base-model google/gemma-4-31B-it \
  --adapter outputs/gemma-4-31b-code-style-lora-run-003-200step \
  --out outputs/gemma-4-31b-code-style-lora-run-003-200step/eval_results.jsonl \
  --max-new-tokens 384
```

Strict score: `2/8`

| Eval | Result | Notes |
| --- | --- | --- |
| `python-env-boundary` | Fail | Missed the expected `require_env` helper wording and explicit missing-variable wording. |
| `react-loading-component` | Pass | Produced a usable React loading component. |
| `sql-supabase-wording` | Pass | Included SQL, Supabase, Postgres, Auth, and RLS language. |
| `clean-code-review` | Fail | Missed expected wording around several jobs / multiple responsibilities and split / separate. |
| `lora-rag-boundary` | Fail | Missed expected current/live repo context wording. |
| `docker-secret-handling` | Fail | Missed expected runtime / deployment environment wording. |
| `typescript-api-client` | Fail | Missed React and API client wording. |
| `orchestration-correctness` | Fail | Missed expected retrieval / repo context and automated tests wording. |

## Interpretation

The 200-step adapter did not improve the strict behavioral eval over Run 002. More steps on the same dataset appear to preserve the same generic behavior rather than teach the missing project-specific phrasing.

The next useful training round should change the data, not just increase steps. Add short, direct examples that target the failed eval language explicitly, especially `require_env`, `Missing required environment variable`, repo context / retrieval, runtime environment, React API client modules, and automated tests.

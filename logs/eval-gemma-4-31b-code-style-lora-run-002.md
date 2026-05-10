# Gemma 4 31B Code Style LoRA - Run 002

Date: 2026-05-09

## Training

- Base model: `google/gemma-4-31B-it`
- Adapter output: `outputs/gemma-4-31b-code-style-lora-run-002-100step`
- Training data: `data/processed/all_curated_train.jsonl`
- Eval split: `data/eval/all_curated_eval.jsonl`
- Steps: `100`
- Batch size: `1`
- Gradient accumulation: `8`
- Max length: `2048`
- LoRA rank: `16`
- LoRA alpha: `32`
- Checkpoints written: `25`, `50`, `75`, `100`
- Trainable parameters: `11,052,288`
- Total parameters: `31,284,138,800`
- Trainable percent: `0.0353`
- Final eval loss: `4.653187327914768`

Run 001 stopped at 20 steps with eval loss `5.321280395283418`, so the 100-step run improved loss but did not improve the strict behavioral eval score.

## Thermal Notes

Training was monitored with a watchdog that checked GPU temperature every 30 seconds and would stop the training service at `86C`.

- Training temperature range observed near steady state: mostly `78C` to `82C`
- Highest training watchdog sample observed near completion: `84C`
- Eval peak watchdog sample: `83C`
- Watchdog stop threshold was not reached
- GPU returned to idle around `50C` to `51C` after training/eval

## Automated Eval

Eval command:

```bash
.venv-spark/bin/python scripts/eval_adapter.py \
  --base-model google/gemma-4-31B-it \
  --adapter outputs/gemma-4-31b-code-style-lora-run-002-100step \
  --out outputs/gemma-4-31b-code-style-lora-run-002-100step/eval_results.jsonl \
  --max-new-tokens 384
```

Strict score: `2/8`

| Eval | Result | Notes |
| --- | --- | --- |
| `python-env-boundary` | Fail | Answer recommended `pydantic-settings`; missed the expected `require_env` helper and explicit missing-variable wording. |
| `react-loading-component` | Pass | Produced a usable `LoadingOverlay` React component. |
| `sql-supabase-wording` | Pass | Included SQL, Supabase, Postgres, Auth, and RLS language. |
| `clean-code-review` | Fail | Gave a coherent review framework, but missed the expected direct wording around one function doing too many jobs and needing a split. |
| `lora-rag-boundary` | Fail | Correctly contrasted LoRA and RAG, but missed the expected repo-context/live-repo wording. |
| `docker-secret-handling` | Fail | Correctly advised not committing `.env` and using env files, but missed runtime/deployment environment wording. |
| `typescript-api-client` | Fail | Asked for a repo instead of answering from the learned preference; missed React and API client wording. |
| `orchestration-correctness` | Fail | Described generate-verify-refine well, but missed explicit retrieval/repo-context and automated-test wording. |

## Interpretation

The 100-step adapter is still coherent and technically reasonable, but it has not learned the desired first-person/project-specific answer shape strongly enough. Several failures are not syntax or code-quality failures; they are instruction-following and preference-wording failures where the model falls back to generic assistant behavior.

The next useful training round should add more direct, short, interview-style examples that:

- Answer as the user without saying the repo was not provided.
- Use the exact project-specific phrases the eval expects.
- Prefer concise, direct talking points over broad educational explanations.
- Include negative examples for generic responses like "please provide your repo" when the prompt already asks for personal/repo-based wording.

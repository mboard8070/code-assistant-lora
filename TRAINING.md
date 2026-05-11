# LoRA Training Process

This guide describes the training workflow for the code-assistant LoRA and the checks needed before spending hours on a full run.

The main lesson from the early Gemma 4 runs is simple: do not assume the adapter is attached to the right part of the model. Verify the saved adapter tensors before judging data quality.

## 1. Choose The Base Model

Start by selecting the model that will do the actual coding work.

For this project the baseline is:

```text
google/gemma-4-31B-it
```

Use the same base model for training and eval. A LoRA adapter is not portable across unrelated model architectures, and even nearby model variants can have different module names.

## 2. Choose The Adapter Type

Common PEFT adapter choices:

- `LoRA`: Adds small trainable low-rank matrices to selected linear layers. This is the default choice for changing style, response shape, and repeated task behavior.
- `QLoRA`: LoRA training while the base model is loaded in 4-bit quantized form. This keeps memory lower and is the practical default on Spark for a 31B model.
- `DoRA`: A LoRA variant that separates magnitude and direction updates. It can improve quality, but it is another variable and should not be the first debug path.
- `AdaLoRA`: Dynamically reallocates rank during training. Useful for research or larger sweeps, but harder to reason about for a first working pipeline.
- Prompt/prefix tuning: Trains virtual tokens instead of layer adapters. Usually weaker for code behavior changes than LoRA.
- Full fine-tuning: Updates the model weights directly. This is much more expensive and riskier; avoid unless LoRA cannot meet the target.

For this repo, start with QLoRA plus LoRA adapters.

## 3. Select Adapter Targets

Adapter target selection decides which model modules PEFT modifies.

For Gemma 4 language behavior, target the language model projection layers:

```text
q_proj
k_proj
v_proj
o_proj
gate_proj
up_proj
down_proj
```

For `google/gemma-4-31B-it`, avoid attaching adapters to multimodal components:

```text
vision_tower
audio_tower
multi_modal_projector
```

Important: Gemma 4 also contains `Gemma4ClippableLinear` wrapper modules in the vision tower. If target inference picks those wrappers, PEFT injection can fail or train the wrong subsystem. The training script should infer exact module names under:

```text
model.language_model.layers.*
```

Do not trust a successful training run until the adapter tensors confirm that LoRA weights were saved under `language_model`, not `vision_tower`.

For QLoRA, language projection modules may appear as `Linear4bit` after quantized loading. Target inference must include those modules and should fail closed if no exact `model.language_model.layers.*` targets are found. Do not silently fall back to broad names like `q_proj`, because those can match unsupported multimodal wrapper modules first.

## 4. What PEFT Injection Does

PEFT injection is the step where `get_peft_model(model, lora_config)` walks the model and replaces or wraps matching target modules with LoRA-enabled modules.

For a targeted linear layer, the original frozen weight remains in place. PEFT adds two small trainable matrices:

```text
lora_A
lora_B
```

During the forward pass, the layer output becomes roughly:

```text
base_output + scaled_lora_update
```

Only the adapter weights train. The base model weights stay frozen. That is why target selection matters: if PEFT injects adapters into the wrong modules, training can complete and loss can move while the text behavior barely changes.

## 5. Prepare Data

Curated examples start in:

```text
data/curated/
```

Each curated record should include:

```json
{"instruction":"Task","input":"Context","output":"Desired answer"}
```

Build the combined SFT split:

```bash
python3 scripts/build_all_sft.py
```

This writes:

```text
data/processed/all_curated_train.jsonl
data/eval/all_curated_eval.jsonl
```

Before a full run, create a tiny diagnostic split from focused examples. The goal is not final quality; the goal is proving the adapter can steer the model.

## 6. Run A Diagnostic First

Use a tiny focused dataset and a short run. Example:

```bash
systemd-run --user \
  --unit=code-lora-diag-r64-lang \
  --collect \
  --working-directory=/home/mboard76/nvidia-workbench/code-assistant-lora \
  /bin/bash -lc 'exec .venv-spark/bin/python scripts/train_lora.py \
    --model google/gemma-4-31B-it \
    --train data/diagnostic/tiny_focused_train.jsonl \
    --eval data/diagnostic/tiny_focused_eval.jsonl \
    --output outputs/diag-gemma4-31b-lang-r64-a128-60step \
    --max-steps 60 \
    --save-every 20 \
    --max-length 1024 \
    --grad-accum 4 \
    --lora-rank 64 \
    --lora-alpha 128 \
    >> logs/diag-gemma4-31b-lang-r64-a128-60step.log 2>&1'
```

Watch the service and log:

```bash
systemctl --user status code-lora-diag-r64-lang.service --no-pager
tail -120 logs/diag-gemma4-31b-lang-r64-a128-60step.log
```

## 7. Verify Adapter Placement

After the first checkpoint, inspect the adapter tensor names:

```bash
.venv-spark/bin/python - <<'PY'
from pathlib import Path
from safetensors.torch import safe_open

path = Path("outputs/diag-gemma4-31b-lang-r64-a128-60step/checkpoint-20/adapter_model.safetensors")
with safe_open(path, framework="pt", device="cpu") as f:
    keys = list(f.keys())

print("num_keys", len(keys))
print("language_model", sum("language_model" in key for key in keys))
print("vision_tower", sum("vision_tower" in key for key in keys))
for key in keys[:20]:
    print(key)
PY
```

Expected result:

```text
language_model > 0
vision_tower = 0
```

If `vision_tower` appears, stop the run. The adapter is attached to the wrong subsystem.

## 8. Evaluate The Diagnostic

First check training metrics:

```bash
jq . outputs/diag-gemma4-31b-lang-r64-a128-60step/metrics.json
```

Then run a small behavior eval:

```bash
.venv-spark/bin/python scripts/eval_adapter.py \
  --base-model google/gemma-4-31B-it \
  --adapter outputs/diag-gemma4-31b-lang-r64-a128-60step \
  --evals evals/code_style_eval.jsonl \
  --out logs/eval-diag-gemma4-31b-lang-r64-a128-60step.jsonl \
  --training-system-prompt
```

Do not overinterpret one eval suite. Use it to check whether the adapter changes behavior in the expected direction.

All behavior eval JSONL files must be written under `logs/` with the run name in the filename, for example `logs/eval-gemma-4-31b-code-style-lora-run-006-focused-lang-r64-a128-300step.jsonl`. Copies inside `outputs/` are optional, but `logs/` is the repo-level source for eval records.

## 9. Run The Full Training

Once the diagnostic proves that adapters are attached to `language_model` and behavior moves, scale up:

```bash
systemd-run --user \
  --unit=code-lora-run006-lang-r64 \
  --collect \
  --working-directory=/home/mboard76/nvidia-workbench/code-assistant-lora \
  /bin/bash -lc 'exec .venv-spark/bin/python scripts/train_lora.py \
    --model google/gemma-4-31B-it \
    --train data/processed/all_curated_train.jsonl \
    --eval data/eval/all_curated_eval.jsonl \
    --output outputs/gemma-4-31b-code-style-lora-run-006-lang-r64 \
    --max-steps 300 \
    --save-every 50 \
    --lora-rank 64 \
    --lora-alpha 128 \
    >> logs/run-006-lang-r64.log 2>&1'
```

For longer runs, keep the process under `systemd-run --user` so training continues if the terminal or SSH/Spark connection disconnects.

## 10. Resume Training

If a run stops at a checkpoint, resume from the adapter checkpoint:

```bash
.venv-spark/bin/python scripts/train_lora.py \
  --model google/gemma-4-31B-it \
  --train data/processed/all_curated_train.jsonl \
  --eval data/eval/all_curated_eval.jsonl \
  --output outputs/gemma-4-31b-code-style-lora-run-006-lang-r64 \
  --resume-adapter outputs/gemma-4-31b-code-style-lora-run-006-lang-r64/checkpoint-150 \
  --initial-step 150 \
  --max-steps 300 \
  --save-every 50
```

## 11. Decision Checklist

Before accepting a trained adapter:

- The adapter config targets language projections, not generic multimodal wrappers.
- Saved adapter tensor keys include `language_model`.
- Saved adapter tensor keys do not include `vision_tower`.
- Eval loss improves on a relevant eval split.
- Behavior evals improve on repo-style prompts.
- Manual samples show less generic best-practice prose and more repo-grounded answers.
- The run command, dataset versions, metrics, and eval output are saved.
- Each behavior eval JSONL is saved in `logs/` as `logs/eval-<run-name>.jsonl`.

Record run outcomes and lessons in `TRAINING_FINDINGS.md`. Do not rely on chat history for decisions about which adapter is currently best or which failure mode was already diagnosed.

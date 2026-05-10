# code-assistant-LoRA

Utilities for preparing a codebase-specific LoRA dataset for a coding assistant.

The goal is not to dump a repository directly into training. The goal is to curate examples that teach a model how to work in a repo: conventions, tool patterns, feature-request-to-patch behavior, bug-fix behavior, tests, and explanations.

## Workflow

1. Scan a source repo for candidate files:

```bash
python -m code_assistant_lora.scan_repo /path/to/repo --out data/raw/repo_chunks.jsonl
```

2. Curate examples by hand in `data/curated/examples.jsonl`.

Each record should describe a real task and the desired answer or patch:

```json
{"instruction":"Add a MAUDE tool that lists shared files.","input":"Relevant existing tool conventions and file context...","output":"Correct implementation or patch..."}
```

3. Convert curated examples into train/eval JSONL:

```bash
python -m code_assistant_lora.build_sft data/curated/examples.jsonl --train data/processed/train.jsonl --eval data/processed/eval.jsonl
```

4. Train a LoRA with a code-capable base model using PyTorch, Transformers, PEFT, Accelerate, and optionally bitsandbytes for QLoRA.

## Spark Setup

DGX Spark runs CUDA 13, so do not rely on a generic PyTorch install. Use the Spark-specific environment script:

```bash
scripts/setup_spark_env.sh
```

This creates `.venv-spark`, installs the project with the `spark`, `qlora`, and `dev` extras, and verifies that PyTorch can see the GB10 GPU.

To run tools from that environment:

```bash
source .venv-spark/bin/activate
python -m code_assistant_lora.build_sft data/curated/python_style_round_001.jsonl \
  --train data/processed/python_train.jsonl \
  --eval data/eval/python_eval.jsonl
```

## Training Dashboard

The Gradio dashboard presents the training process as a demo-friendly workflow: curated data, train/eval split generation, Spark environment checks, and the training command.

Install dashboard dependencies into the Spark environment:

```bash
.venv-spark/bin/python -m pip install -e ".[dashboard]"
```

Start the dashboard:

```bash
scripts/start_dashboard.sh
```

Open `http://localhost:7860`.

## Repo Layout

```text
code-assistant-lora/
  scripts/
    setup_spark_env.sh
    start_dashboard.sh
  configs/
    dataset.example.json
  data/
    curated/
    raw/
    processed/
    eval/
  src/code_assistant_lora/
    scan_repo.py
    build_sft.py
  examples/
    curated_examples.jsonl
```

## What Belongs In Training Data

Good examples:

- Feature request -> patch
- Bug report -> fix
- Test failure -> corrected code
- Existing file context -> edited file
- Repo convention question -> answer
- Code snippet -> explanation
- Review comment -> improved implementation

Avoid:

- Secrets, tokens, `.env` files, credentials
- `node_modules`, virtualenvs, caches, generated build output
- Low-quality experiments or abandoned code
- Repeated examples
- Whole-repo dumps with no task framing

## Interview Framing

For a code assistant, retrieval and tools usually matter more than fine-tuning. RAG keeps the assistant grounded in the current repo. LoRA is useful for teaching style, conventions, and repeated task patterns. The strongest system combines repo retrieval, tool access, tests, and optional LoRA.

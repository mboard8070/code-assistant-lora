from __future__ import annotations

import json
import random
import sys
from pathlib import Path

import gradio as gr

from code_assistant_lora.build_sft import load_records, to_messages, write_jsonl


PROJECT_ROOT = Path(__file__).resolve().parents[2]
CURATED_DIR = PROJECT_ROOT / "data" / "curated"
PROCESSED_DIR = PROJECT_ROOT / "data" / "processed"
EVAL_DIR = PROJECT_ROOT / "data" / "eval"


def rel(path: Path) -> str:
    return path.relative_to(PROJECT_ROOT).as_posix()


def curated_files() -> list[Path]:
    return sorted(CURATED_DIR.glob("*.jsonl"))


def record_count(path: Path) -> int:
    return len(load_records(path))


def dashboard_summary() -> tuple[str, list[list[str | int]]]:
    rows: list[list[str | int]] = []
    total = 0
    for path in curated_files():
        count = record_count(path)
        total += count
        rows.append([path.name, count, rel(path)])

    summary = f"""
## Training Pipeline

This dashboard shows the LoRA process as a sequence:

1. Curate task-shaped examples.
2. Convert them into chat-style SFT records.
3. Verify the Spark CUDA 13 training environment.
4. Train a correctness-first 31B coding adapter.
5. Use a separate verifier model plus tests to review proposed code.

Current curated files: **{len(rows)}**
Current curated examples: **{total}**
"""
    return summary, rows


def environment_report() -> str:
    lines = [
        f"Python: `{sys.version.split()[0]}`",
        f"Project: `{PROJECT_ROOT}`",
    ]
    try:
        import torch

        lines.append(f"PyTorch: `{torch.__version__}`")
        lines.append(f"CUDA available: `{torch.cuda.is_available()}`")
        if torch.cuda.is_available():
            lines.append(f"CUDA device: `{torch.cuda.get_device_name(0)}`")
    except Exception as exc:  # pragma: no cover - dashboard diagnostic
        lines.append(f"PyTorch check failed: `{exc}`")

    return "## Environment\n\n" + "\n".join(f"- {line}" for line in lines)


def preview_file(filename: str) -> str:
    path = CURATED_DIR / filename
    if not path.exists():
        return "Select a curated file."
    records = load_records(path)
    if not records:
        return "No records found."
    sample = records[0]
    return "```json\n" + json.dumps(sample, indent=2, ensure_ascii=False) + "\n```"


def build_split(filename: str, eval_ratio: float, seed: int) -> tuple[str, str]:
    path = CURATED_DIR / filename
    if not path.exists():
        return "Select a curated file first.", ""

    records = [to_messages(record) for record in load_records(path)]
    random.Random(seed).shuffle(records)
    eval_count = max(1, round(len(records) * eval_ratio)) if len(records) > 1 else 0
    eval_records = records[:eval_count]
    train_records = records[eval_count:]

    stem = path.stem
    train_path = PROCESSED_DIR / f"{stem}_train.jsonl"
    eval_path = EVAL_DIR / f"{stem}_eval.jsonl"
    write_jsonl(train_path, train_records)
    write_jsonl(eval_path, eval_records)

    status = f"""
## SFT Split Built

- Source: `{rel(path)}`
- Train records: **{len(train_records)}**
- Eval records: **{len(eval_records)}**
- Train file: `{rel(train_path)}`
- Eval file: `{rel(eval_path)}`
"""
    preview = train_path.read_text(encoding="utf-8").splitlines()[0] if train_records else ""
    return status, "```json\n" + json.dumps(json.loads(preview), indent=2) + "\n```"


def training_command(
    base_model: str,
    train_file: str,
    eval_file: str,
    output_dir: str,
    epochs: float,
    learning_rate: str,
    batch_size: int,
    lora_rank: int,
) -> str:
    command = f"""accelerate launch scripts/train_lora.py \\
  --model "{base_model}" \\
  --train "{train_file}" \\
  --eval "{eval_file}" \\
  --output "{output_dir}" \\
  --epochs {epochs} \\
  --learning-rate {learning_rate} \\
  --batch-size {batch_size} \\
  --lora-rank {lora_rank} \\
  --qlora"""
    return f"""
## Training Command

This is the command the dashboard is preparing for. The current repo has dataset preparation ready; the next implementation step is adding `scripts/train_lora.py`.

```bash
{command}
```

### What This Stage Demonstrates

- The base model stays frozen.
- LoRA adapter weights learn repo style and coding preferences.
- QLoRA keeps training memory lower by loading the base model quantized.
- Train/eval JSONL files come from curated examples, not raw repo dumps.
"""


def pipeline_markdown() -> str:
    return """
## Demonstration Flow

| Stage | Purpose | Output |
|---|---|---|
| Curate | Capture preferred coding behavior as task-shaped examples | `data/curated/*.jsonl` |
| Build SFT | Convert examples into chat messages | `data/processed/*_train.jsonl`, `data/eval/*_eval.jsonl` |
| Verify Spark | Confirm PyTorch CUDA 13 sees the GB10 GPU | `.venv-spark` |
| Train Adapter | Train LoRA/QLoRA weights on top of Gemma 4 31B | `outputs/...` |
| Verify | Use tests plus a separate verifier model to review changes | pass/fail evidence and review notes |
| Serve | Use the coding model as one component in an orchestration process | coding route plus verification route |

### Correctness First

The 31B coding model is the baseline because the goal is correct code. Speed optimizations are useful only when they do not materially reduce implementation accuracy. The assistant should be orchestrated with retrieval, tool use, tests, and a verifier model rather than trusted as a standalone generator.
"""


def create_app() -> gr.Blocks:
    files = [path.name for path in curated_files()]
    default_file = files[0] if files else ""
    summary, rows = dashboard_summary()

    with gr.Blocks(title="Code Assistant LoRA Training Dashboard") as app:
        gr.Markdown("# Code Assistant LoRA Training Dashboard")
        summary_display = gr.Markdown(summary)

        with gr.Tabs():
            with gr.Tab("Pipeline"):
                gr.Markdown(pipeline_markdown())
                env = gr.Markdown(environment_report())
                gr.Button("Refresh Environment").click(environment_report, outputs=env)

            with gr.Tab("Curated Data"):
                table = gr.Dataframe(
                    headers=["file", "records", "path"],
                    value=rows,
                    interactive=False,
                    label="Curated Training Sources",
                )
                refresh = gr.Button("Refresh Curated Files")
                file_choice = gr.Dropdown(files, value=default_file, label="Preview File")
                preview = gr.Markdown(preview_file(default_file) if default_file else "")
                refresh.click(dashboard_summary, outputs=[summary_display, table])
                file_choice.change(preview_file, inputs=file_choice, outputs=preview)

            with gr.Tab("Build SFT Split"):
                split_file = gr.Dropdown(files, value=default_file, label="Curated Source")
                eval_ratio = gr.Slider(0.05, 0.3, value=0.1, step=0.05, label="Eval Ratio")
                seed = gr.Number(value=7, precision=0, label="Shuffle Seed")
                build_button = gr.Button("Build Train/Eval JSONL", variant="primary")
                split_status = gr.Markdown()
                split_preview = gr.Markdown()
                build_button.click(
                    build_split,
                    inputs=[split_file, eval_ratio, seed],
                    outputs=[split_status, split_preview],
                )

            with gr.Tab("Training Plan"):
                gr.Markdown(
                    "The baseline coding model is `google/gemma-4-31B-it`. "
                    "Use smaller models only for experiments or helper tasks."
                )
                base_model = gr.Textbox(value="google/gemma-4-31B-it", label="Base Model")
                train_file = gr.Textbox(
                    value="data/processed/python_style_round_001_train.jsonl",
                    label="Train JSONL",
                )
                eval_file = gr.Textbox(
                    value="data/eval/python_style_round_001_eval.jsonl",
                    label="Eval JSONL",
                )
                output_dir = gr.Textbox(value="outputs/gemma-code-style-lora", label="Output Dir")
                epochs = gr.Number(value=1.0, label="Epochs")
                learning_rate = gr.Textbox(value="2e-4", label="Learning Rate")
                batch_size = gr.Number(value=1, precision=0, label="Batch Size")
                lora_rank = gr.Number(value=16, precision=0, label="LoRA Rank")
                command_button = gr.Button("Generate Training Command", variant="primary")
                command = gr.Markdown()
                command_button.click(
                    training_command,
                    inputs=[
                        base_model,
                        train_file,
                        eval_file,
                        output_dir,
                        epochs,
                        learning_rate,
                        batch_size,
                        lora_rank,
                    ],
                    outputs=command,
                )

    return app


def main() -> None:
    create_app().launch(server_name="0.0.0.0", server_port=7860)


if __name__ == "__main__":
    main()

#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import math
from dataclasses import dataclass
from pathlib import Path

import torch
from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
from torch.utils.data import DataLoader, Dataset
from tqdm.auto import tqdm
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, get_cosine_schedule_with_warmup


DEFAULT_LORA_TARGETS = ["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]


@dataclass
class SftExample:
    input_ids: list[int]
    attention_mask: list[int]
    labels: list[int]


class SftDataset(Dataset):
    def __init__(self, records: list[SftExample]) -> None:
        self.records = records

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, index: int) -> SftExample:
        return self.records[index]


def read_jsonl(path: Path) -> list[dict]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def tokenize_record(tokenizer, record: dict, max_length: int) -> SftExample:
    messages = record["messages"]
    prompt_messages = messages[:-1]
    full_text = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=False)
    prompt_text = tokenizer.apply_chat_template(prompt_messages, tokenize=False, add_generation_prompt=True)

    full = tokenizer(full_text, truncation=True, max_length=max_length, add_special_tokens=False)
    prompt = tokenizer(prompt_text, truncation=True, max_length=max_length, add_special_tokens=False)

    input_ids = full["input_ids"]
    attention_mask = full["attention_mask"]
    labels = input_ids.copy()
    prompt_len = min(len(prompt["input_ids"]), len(labels))
    labels[:prompt_len] = [-100] * prompt_len

    if all(label == -100 for label in labels) and labels:
        labels[-1] = input_ids[-1]

    return SftExample(input_ids=input_ids, attention_mask=attention_mask, labels=labels)


def collate_batch(examples: list[SftExample], pad_token_id: int) -> dict[str, torch.Tensor]:
    max_len = max(len(example.input_ids) for example in examples)
    input_ids = []
    attention_mask = []
    labels = []

    for example in examples:
        pad = max_len - len(example.input_ids)
        input_ids.append(example.input_ids + [pad_token_id] * pad)
        attention_mask.append(example.attention_mask + [0] * pad)
        labels.append(example.labels + [-100] * pad)

    return {
        "input_ids": torch.tensor(input_ids, dtype=torch.long),
        "attention_mask": torch.tensor(attention_mask, dtype=torch.long),
        "labels": torch.tensor(labels, dtype=torch.long),
    }


def infer_lora_targets(model) -> list[str]:
    module_class_names = {module.__class__.__name__ for module in model.modules()}
    if "Gemma4ClippableLinear" in module_class_names:
        return ["linear"]
    return DEFAULT_LORA_TARGETS


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Train a QLoRA adapter for the code assistant.")
    parser.add_argument("--model", default="google/gemma-4-31B-it")
    parser.add_argument("--train", type=Path, default=Path("data/processed/all_curated_train.jsonl"))
    parser.add_argument("--eval", type=Path, default=Path("data/eval/all_curated_eval.jsonl"))
    parser.add_argument("--output", type=Path, default=Path("outputs/gemma-4-31b-code-style-lora"))
    parser.add_argument("--epochs", type=float, default=1.0)
    parser.add_argument("--learning-rate", type=float, default=2e-4)
    parser.add_argument("--batch-size", type=int, default=1)
    parser.add_argument("--grad-accum", type=int, default=8)
    parser.add_argument("--max-length", type=int, default=2048)
    parser.add_argument("--max-steps", type=int, default=0, help="0 means train for the requested epochs.")
    parser.add_argument("--warmup-ratio", type=float, default=0.03)
    parser.add_argument("--lora-rank", type=int, default=16)
    parser.add_argument("--lora-alpha", type=int, default=32)
    parser.add_argument("--lora-dropout", type=float, default=0.05)
    parser.add_argument("--target-modules", nargs="+", default=None)
    parser.add_argument("--save-every", type=int, default=25)
    parser.add_argument("--no-qlora", action="store_true")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    args.output.mkdir(parents=True, exist_ok=True)

    tokenizer = AutoTokenizer.from_pretrained(args.model, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    quantization_config = None
    if not args.no_qlora:
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_use_double_quant=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
        )

    model = AutoModelForCausalLM.from_pretrained(
        args.model,
        device_map="auto",
        dtype=torch.bfloat16,
        quantization_config=quantization_config,
        trust_remote_code=True,
    )
    model.config.use_cache = False
    if not args.no_qlora:
        model = prepare_model_for_kbit_training(model)

    lora_config = LoraConfig(
        r=args.lora_rank,
        lora_alpha=args.lora_alpha,
        lora_dropout=args.lora_dropout,
        bias="none",
        task_type="CAUSAL_LM",
        target_modules=args.target_modules or infer_lora_targets(model),
    )
    model = get_peft_model(model, lora_config)
    model.print_trainable_parameters()

    train_records = [tokenize_record(tokenizer, record, args.max_length) for record in read_jsonl(args.train)]
    eval_records = [tokenize_record(tokenizer, record, args.max_length) for record in read_jsonl(args.eval)]

    train_loader = DataLoader(
        SftDataset(train_records),
        batch_size=args.batch_size,
        shuffle=True,
        collate_fn=lambda batch: collate_batch(batch, tokenizer.pad_token_id),
    )
    eval_loader = DataLoader(
        SftDataset(eval_records),
        batch_size=args.batch_size,
        shuffle=False,
        collate_fn=lambda batch: collate_batch(batch, tokenizer.pad_token_id),
    )

    steps_per_epoch = math.ceil(len(train_loader) / args.grad_accum)
    total_steps = args.max_steps or max(1, math.ceil(steps_per_epoch * args.epochs))
    warmup_steps = max(1, int(total_steps * args.warmup_ratio))

    optimizer = torch.optim.AdamW(model.parameters(), lr=args.learning_rate)
    scheduler = get_cosine_schedule_with_warmup(optimizer, warmup_steps, total_steps)

    global_step = 0
    model.train()
    progress = tqdm(total=total_steps, desc="training")

    while global_step < total_steps:
        for step, batch in enumerate(train_loader, start=1):
            batch = {key: value.to(model.device) for key, value in batch.items()}
            outputs = model(**batch)
            loss = outputs.loss / args.grad_accum
            loss.backward()

            if step % args.grad_accum == 0:
                torch.nn.utils.clip_grad_norm_(model.parameters(), 1.0)
                optimizer.step()
                scheduler.step()
                optimizer.zero_grad(set_to_none=True)
                global_step += 1
                progress.update(1)
                progress.set_postfix(loss=f"{loss.item() * args.grad_accum:.4f}")

                if args.save_every > 0 and global_step % args.save_every == 0:
                    checkpoint_dir = args.output / f"checkpoint-{global_step}"
                    model.save_pretrained(checkpoint_dir)
                    tokenizer.save_pretrained(checkpoint_dir)

                if global_step >= total_steps:
                    break

    progress.close()

    model.eval()
    eval_losses = []
    with torch.no_grad():
        for batch in eval_loader:
            batch = {key: value.to(model.device) for key, value in batch.items()}
            eval_losses.append(model(**batch).loss.item())
    eval_loss = sum(eval_losses) / len(eval_losses) if eval_losses else 0.0

    model.save_pretrained(args.output)
    tokenizer.save_pretrained(args.output)
    metrics = {"global_step": global_step, "eval_loss": eval_loss}
    (args.output / "metrics.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()

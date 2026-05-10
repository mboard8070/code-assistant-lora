#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig


def read_jsonl(path: Path) -> list[dict]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def build_prompt(tokenizer, prompt: str) -> str:
    messages = [{"role": "user", "content": prompt}]
    return tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)


def load_model(base_model: str, adapter: str | None, qlora: bool):
    tokenizer = AutoTokenizer.from_pretrained(base_model, trust_remote_code=True)
    if tokenizer.pad_token_id is None:
        tokenizer.pad_token = tokenizer.eos_token

    quantization_config = None
    if qlora:
        quantization_config = BitsAndBytesConfig(
            load_in_4bit=True,
            bnb_4bit_use_double_quant=True,
            bnb_4bit_quant_type="nf4",
            bnb_4bit_compute_dtype=torch.bfloat16,
        )

    model = AutoModelForCausalLM.from_pretrained(
        base_model,
        device_map="auto",
        dtype=torch.bfloat16,
        quantization_config=quantization_config,
        trust_remote_code=True,
    )
    if adapter:
        model = PeftModel.from_pretrained(model, adapter)
    model.eval()
    return tokenizer, model


def normalize_for_match(text: str) -> str:
    return " ".join(text.lower().replace("-", " ").split())


def contains_phrase(text: str, phrase: str) -> bool:
    return normalize_for_match(phrase) in normalize_for_match(text)


def score_text(
    text: str,
    must_include: list[str],
    must_not_include: list[str],
    must_include_any: list[list[str]] | None = None,
) -> tuple[bool, list[str]]:
    failures = []
    for phrase in must_include:
        if not contains_phrase(text, phrase):
            failures.append(f"missing: {phrase}")
    for phrases in must_include_any or []:
        if not any(contains_phrase(text, phrase) for phrase in phrases):
            failures.append(f"missing any: {' | '.join(phrases)}")
    for phrase in must_not_include:
        if contains_phrase(text, phrase):
            failures.append(f"forbidden: {phrase}")
    return not failures, failures


def main() -> None:
    parser = argparse.ArgumentParser(description="Run keyword-based regression evals against a base model or adapter.")
    parser.add_argument("--base-model", default="google/gemma-4-31B-it")
    parser.add_argument("--adapter", default=None)
    parser.add_argument("--evals", type=Path, default=Path("evals/code_style_eval.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("outputs/eval_results.jsonl"))
    parser.add_argument("--max-new-tokens", type=int, default=384)
    parser.add_argument("--no-qlora", action="store_true")
    args = parser.parse_args()

    tokenizer, model = load_model(args.base_model, args.adapter, qlora=not args.no_qlora)
    records = read_jsonl(args.evals)
    args.out.parent.mkdir(parents=True, exist_ok=True)

    passed = 0
    with args.out.open("w", encoding="utf-8") as f:
        for record in records:
            prompt = build_prompt(tokenizer, record["prompt"])
            encoded = tokenizer(prompt, return_tensors="pt").to(model.device)
            with torch.no_grad():
                output_ids = model.generate(
                    **encoded,
                    max_new_tokens=args.max_new_tokens,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                )
            generated = output_ids[0][encoded["input_ids"].shape[-1] :]
            text = tokenizer.decode(generated, skip_special_tokens=True)
            ok, failures = score_text(
                text,
                record.get("must_include", []),
                record.get("must_not_include", []),
                record.get("must_include_any", []),
            )
            passed += int(ok)
            result = {
                "id": record["id"],
                "passed": ok,
                "failures": failures,
                "response": text,
            }
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            status = "PASS" if ok else "FAIL"
            print(f"{status} {record['id']}")
            for failure in failures:
                print(f"  - {failure}")

    print(f"Passed {passed}/{len(records)} evals")


if __name__ == "__main__":
    main()

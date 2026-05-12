#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import torch
from peft import PeftModel
from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig


VALID_VERDICTS = {"approve", "revise", "block"}
REQUIRED_KEYS = {"verdict", "findings", "missing_checks", "suggested_fix"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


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


def expected_response(record: dict[str, Any]) -> dict[str, Any]:
    return json.loads(record["messages"][-1]["content"])


def prompt_messages(record: dict[str, Any]) -> list[dict[str, str]]:
    return record["messages"][:-1]


def extract_json(text: str) -> tuple[dict[str, Any] | None, str | None]:
    stripped = text.strip()
    if stripped.startswith("```"):
        lines = stripped.splitlines()
        if lines and lines[0].startswith("```"):
            lines = lines[1:]
        if lines and lines[-1].startswith("```"):
            lines = lines[:-1]
        stripped = "\n".join(lines).strip()

    candidates = [stripped]
    start = stripped.find("{")
    end = stripped.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(stripped[start : end + 1])

    for candidate in candidates:
        try:
            obj = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            return obj, None
    return None, "invalid json"


def list_of_strings(value: Any) -> bool:
    return isinstance(value, list) and all(isinstance(item, str) for item in value)


def score_response(actual: dict[str, Any] | None, expected: dict[str, Any]) -> tuple[bool, list[str]]:
    failures = []
    if actual is None:
        return False, ["invalid json"]

    missing = REQUIRED_KEYS - actual.keys()
    if missing:
        failures.append(f"missing keys: {sorted(missing)}")

    verdict = actual.get("verdict")
    if verdict not in VALID_VERDICTS:
        failures.append(f"invalid verdict: {verdict!r}")
    elif verdict != expected["verdict"]:
        failures.append(f"verdict mismatch: expected {expected['verdict']}, got {verdict}")

    if not list_of_strings(actual.get("findings")):
        failures.append("findings must be a list of strings")
    if not list_of_strings(actual.get("missing_checks")):
        failures.append("missing_checks must be a list of strings")
    if not isinstance(actual.get("suggested_fix"), str):
        failures.append("suggested_fix must be a string")

    if verdict in {"revise", "block"} and not actual.get("findings"):
        failures.append("revise/block verdict must include at least one finding")
    if verdict == "approve" and actual.get("findings"):
        failures.append("approve verdict should not include findings")

    return not failures, failures


def evaluate_records(
    tokenizer,
    model,
    records: list[dict[str, Any]],
    out_path: Path,
    max_new_tokens: int,
) -> tuple[int, int]:
    passed = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for index, record in enumerate(records, start=1):
            prompt = tokenizer.apply_chat_template(prompt_messages(record), tokenize=False, add_generation_prompt=True)
            encoded = tokenizer(prompt, return_tensors="pt").to(model.device)
            with torch.no_grad():
                output_ids = model.generate(
                    **encoded,
                    max_new_tokens=max_new_tokens,
                    do_sample=False,
                    pad_token_id=tokenizer.pad_token_id,
                )
            generated = output_ids[0][encoded["input_ids"].shape[-1] :]
            text = tokenizer.decode(generated, skip_special_tokens=True)
            actual, parse_error = extract_json(text)
            expected = expected_response(record)
            ok, failures = score_response(actual, expected)
            if parse_error and parse_error not in failures:
                failures.append(parse_error)
            passed += int(ok)
            result = {
                "index": index,
                "passed": ok,
                "failures": failures,
                "expected": expected,
                "actual": actual,
                "response": text,
            }
            f.write(json.dumps(result, ensure_ascii=False) + "\n")
            status = "PASS" if ok else "FAIL"
            print(f"{status} {index}: expected={expected['verdict']} actual={None if actual is None else actual.get('verdict')}")
            for failure in failures:
                print(f"  - {failure}")
    return passed, len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate reviewer adapter verdict and JSON structure.")
    parser.add_argument("--base-model", default="google/gemma-4-E4B-it")
    parser.add_argument("--adapter", default=None)
    parser.add_argument("--eval", type=Path, default=Path("data/reviewer_eval/python-reviewer_eval.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("outputs/reviewer_eval_results.jsonl"))
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--no-qlora", action="store_true")
    args = parser.parse_args()

    tokenizer, model = load_model(args.base_model, args.adapter, qlora=not args.no_qlora)
    records = read_jsonl(args.eval)
    passed, total = evaluate_records(tokenizer, model, records, args.out, args.max_new_tokens)
    print(f"Passed {passed}/{total} reviewer evals")


if __name__ == "__main__":
    main()

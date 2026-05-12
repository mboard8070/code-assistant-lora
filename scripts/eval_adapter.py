#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import re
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


DEFAULT_SYSTEM_PROMPT = (
    "You are a code assistant trained to follow repository conventions, explain tradeoffs, "
    "and produce maintainable changes grounded in the provided context."
)


def build_prompt(tokenizer, prompt: str, system_prompt: str | None = None) -> str:
    messages = []
    if system_prompt:
        messages.append({"role": "system", "content": system_prompt})
    messages.append({"role": "user", "content": prompt})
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
    text = text.lower()
    text = text.replace("don't", "dont").replace("can't", "cannot")
    text = text.replace("doesn't", "doesnt").replace("shouldn't", "shouldnt")
    text = text.replace("mustn't", "mustnt")
    text = text.replace("-", " ")
    text = re.sub(r"[^a-z0-9_]+", " ", text)
    return " ".join(text.split())


def contains_phrase(text: str, phrase: str) -> bool:
    return normalize_for_match(phrase) in normalize_for_match(text)


NEGATION_CUES = {
    "avoid",
    "cannot",
    "doesnt",
    "dont",
    "never",
    "no",
    "not",
    "shouldnt",
    "mustnt",
    "without",
}
NEGATION_PHRASES = {
    ("do", "not"),
    ("does", "not"),
    ("should", "not"),
    ("must", "not"),
    ("rather", "than"),
    ("instead", "of"),
}


def contains_forbidden_phrase(text: str, phrase: str) -> bool:
    if "=" in phrase:
        return contains_forbidden_assignment(text, phrase)

    text_words = normalize_for_match(text).split()
    phrase_words = normalize_for_match(phrase).split()
    if not phrase_words or len(phrase_words) > len(text_words):
        return False

    for index in range(len(text_words) - len(phrase_words) + 1):
        if text_words[index : index + len(phrase_words)] != phrase_words:
            continue
        if phrase.endswith(".env") and next_word_is_env_example(text_words, index, phrase_words):
            continue
        if not has_nearby_negation(text_words, index):
            return True
    return False


def contains_forbidden_assignment(text: str, phrase: str) -> bool:
    left, _, right = phrase.partition("=")
    left = left.strip()
    right = right.strip()
    if not left:
        return False

    pattern = re.escape(left).replace(r"\ ", r"\s+") + r"\s*="
    if right:
        pattern += r"\s*" + re.escape(right).replace(r"\ ", r"\s+")
    return re.search(pattern, text) is not None


def next_word_is_env_example(text_words: list[str], index: int, phrase_words: list[str]) -> bool:
    next_index = index + len(phrase_words)
    return (
        phrase_words[-1:] == ["env"]
        and next_index < len(text_words)
        and text_words[next_index] == "example"
    )


def has_nearby_negation(words: list[str], phrase_start: int) -> bool:
    context = words[max(0, phrase_start - 6) : phrase_start]
    if any(word in NEGATION_CUES for word in context):
        return True
    for negation_phrase in NEGATION_PHRASES:
        phrase_len = len(negation_phrase)
        for index in range(len(context) - phrase_len + 1):
            if tuple(context[index : index + phrase_len]) == negation_phrase:
                return True
    return False


def is_degenerate_output(text: str) -> bool:
    stripped = "".join(text.split())
    if len(stripped) < 80:
        return False
    most_common = max(stripped.count(char) for char in set(stripped))
    return most_common / len(stripped) >= 0.85


def score_text(
    text: str,
    must_include: list[str],
    must_not_include: list[str],
    must_include_any: list[list[str]] | None = None,
    forbidden_unless_negated: list[str] | None = None,
) -> tuple[bool, list[str]]:
    failures = []
    if is_degenerate_output(text):
        failures.append("degenerate output")
    for phrase in must_include:
        if not contains_phrase(text, phrase):
            failures.append(f"missing: {phrase}")
    for phrases in must_include_any or []:
        if not any(contains_phrase(text, phrase) for phrase in phrases):
            failures.append(f"missing any: {' | '.join(phrases)}")
    for phrase in [*must_not_include, *(forbidden_unless_negated or [])]:
        if contains_forbidden_phrase(text, phrase):
            failures.append(f"forbidden: {phrase}")
    return not failures, failures


def evaluate_records(
    tokenizer,
    model,
    records: list[dict],
    out_path: Path,
    system_prompt: str | None,
    max_new_tokens: int,
) -> tuple[int, int]:
    passed = 0
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with out_path.open("w", encoding="utf-8") as f:
        for record in records:
            prompt = build_prompt(tokenizer, record["prompt"], system_prompt=system_prompt)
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
            ok, failures = score_text(
                text,
                record.get("must_include", []),
                record.get("must_not_include", []),
                record.get("must_include_any", []),
                record.get("forbidden_unless_negated", []),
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
    return passed, len(records)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run keyword-based regression evals against a base model or adapter.")
    parser.add_argument("--base-model", default="google/gemma-4-31B-it")
    parser.add_argument("--adapter", default=None)
    parser.add_argument("--evals", type=Path, nargs="+", default=[Path("evals/code_style_eval.jsonl")])
    parser.add_argument("--out", type=Path, default=Path("outputs/eval_results.jsonl"))
    parser.add_argument("--max-new-tokens", type=int, default=384)
    parser.add_argument("--system-prompt", default=None)
    parser.add_argument("--training-system-prompt", action="store_true")
    parser.add_argument("--no-qlora", action="store_true")
    args = parser.parse_args()

    tokenizer, model = load_model(args.base_model, args.adapter, qlora=not args.no_qlora)
    system_prompt = DEFAULT_SYSTEM_PROMPT if args.training_system_prompt else args.system_prompt

    total_passed = 0
    total_records = 0
    for eval_path in args.evals:
        records = read_jsonl(eval_path)
        out_path = args.out
        if len(args.evals) > 1:
            out_path = args.out / f"{eval_path.stem}.jsonl"

        print(f"Running {eval_path} -> {out_path}")
        passed, total = evaluate_records(tokenizer, model, records, out_path, system_prompt, args.max_new_tokens)
        total_passed += passed
        total_records += total
        print(f"Passed {passed}/{total} evals")

    if len(args.evals) > 1:
        print(f"Passed {total_passed}/{total_records} evals across {len(args.evals)} suites")


if __name__ == "__main__":
    main()

#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.eval_reviewer_adapter import evaluate_records, load_model, read_jsonl


def checkpoint_key(path: Path) -> tuple[int, str]:
    name = path.name
    if name.startswith("checkpoint-"):
        try:
            return int(name.removeprefix("checkpoint-")), str(path)
        except ValueError:
            pass
    return 10**9, str(path)


def adapter_paths(paths: list[Path], include_checkpoints: bool) -> list[Path]:
    adapters = []
    for path in paths:
        if (
            include_checkpoints
            and path.is_dir()
            and any(child.name.startswith("checkpoint-") for child in path.iterdir() if child.is_dir())
        ):
            adapters.extend(sorted((child for child in path.iterdir() if child.is_dir()), key=checkpoint_key))
            adapters.append(path)
        else:
            adapters.append(path)
    return adapters


def main() -> None:
    parser = argparse.ArgumentParser(description="Evaluate reviewer checkpoints on a small behavioral set.")
    parser.add_argument("--base-model", default="google/gemma-4-E4B-it")
    parser.add_argument("--adapter", type=Path, nargs="+", required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, required=True)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--include-checkpoints", action="store_true")
    parser.add_argument("--no-qlora", action="store_true")
    args = parser.parse_args()

    records = read_jsonl(args.eval)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    summary = []
    for adapter in adapter_paths(args.adapter, args.include_checkpoints):
        print(f"Evaluating {adapter}")
        tokenizer, model = load_model(args.base_model, str(adapter), qlora=not args.no_qlora)
        out_path = args.out_dir / f"{adapter.name}.jsonl"
        passed, total = evaluate_records(tokenizer, model, records, out_path, args.max_new_tokens)
        result = {
            "adapter": str(adapter),
            "passed": passed,
            "total": total,
            "pass_rate": passed / total if total else 0.0,
            "out": str(out_path),
        }
        summary.append(result)
        print(json.dumps(result, indent=2))
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()

    summary_path = args.out_dir / "summary.json"
    summary_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    best = max(summary, key=lambda item: (item["passed"], item["pass_rate"]))
    print(f"Best: {best['adapter']} passed {best['passed']}/{best['total']}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python
from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from code_assistant_lora.build_sft import load_records, to_messages, write_jsonl


def main() -> None:
    parser = argparse.ArgumentParser(description="Build one combined train/eval split from curated JSONL files.")
    parser.add_argument("--curated-dir", type=Path, default=Path("data/curated"))
    parser.add_argument("--train", type=Path, default=Path("data/processed/all_curated_train.jsonl"))
    parser.add_argument("--eval", type=Path, default=Path("data/eval/all_curated_eval.jsonl"))
    parser.add_argument("--eval-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    records = []
    for path in sorted(args.curated_dir.glob("*.jsonl")):
        records.extend(to_messages(record) for record in load_records(path))

    random.Random(args.seed).shuffle(records)
    eval_count = max(1, round(len(records) * args.eval_ratio)) if len(records) > 1 else 0
    eval_records = records[:eval_count]
    train_records = records[eval_count:]

    write_jsonl(args.train, train_records)
    write_jsonl(args.eval, eval_records)
    print(f"Wrote {len(train_records)} train records to {args.train}")
    print(f"Wrote {len(eval_records)} eval records to {args.eval}")


if __name__ == "__main__":
    main()

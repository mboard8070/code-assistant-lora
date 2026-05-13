#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
from collections import defaultdict
from pathlib import Path
from typing import Any

from code_assistant_lora.build_reviewer_sft import read_jsonl, to_messages, write_jsonl


def group_by_key(records: list[dict[str, Any]], key: str) -> dict[str, list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for index, record in enumerate(records, start=1):
        value = str(record.get(key, "")).strip()
        if not value:
            raise ValueError(f"record {index} missing group key {key!r}")
        groups[value].append(record)
    return dict(groups)


def write_raw_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build scenario-held-out reviewer v2 SFT splits.")
    parser.add_argument("examples", type=Path)
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--raw-train", type=Path)
    parser.add_argument("--raw-eval", type=Path)
    parser.add_argument("--group-key", default="scenario_id")
    parser.add_argument("--eval-groups", type=int, default=2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    records = read_jsonl(args.examples)
    groups = group_by_key(records, args.group_key)
    if args.eval_groups < 1 or args.eval_groups >= len(groups):
        raise ValueError(f"--eval-groups must be between 1 and {len(groups) - 1}")

    group_names = sorted(groups)
    random.Random(args.seed).shuffle(group_names)
    eval_group_names = set(group_names[: args.eval_groups])

    eval_records: list[dict[str, Any]] = []
    train_records: list[dict[str, Any]] = []
    for group_name in group_names:
        target = eval_records if group_name in eval_group_names else train_records
        target.extend(groups[group_name])

    random.Random(args.seed).shuffle(train_records)
    random.Random(args.seed).shuffle(eval_records)

    write_jsonl(args.train, [to_messages(record) for record in train_records])
    write_jsonl(args.eval, [to_messages(record) for record in eval_records])
    if args.raw_train:
        write_raw_jsonl(args.raw_train, train_records)
    if args.raw_eval:
        write_raw_jsonl(args.raw_eval, eval_records)

    print(f"Wrote {len(train_records)} train records from {len(groups) - args.eval_groups} groups to {args.train}")
    print(f"Wrote {len(eval_records)} eval records from {args.eval_groups} groups to {args.eval}")
    print("Eval groups:", ", ".join(sorted(eval_group_names)))


if __name__ == "__main__":
    main()

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


SYSTEM_PROMPT = (
    "You are a code assistant trained to follow repository conventions, explain tradeoffs, "
    "and produce maintainable changes grounded in the provided context."
)


def load_records(path: Path) -> list[dict[str, str]]:
    records: list[dict[str, str]] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            obj = json.loads(line)
            missing = {"instruction", "output"} - obj.keys()
            if missing:
                raise ValueError(f"{path}:{line_no} missing required keys: {sorted(missing)}")
            records.append(
                {
                    "instruction": str(obj["instruction"]),
                    "input": str(obj.get("input", "")),
                    "output": str(obj["output"]),
                }
            )
    return records


def to_messages(record: dict[str, str]) -> dict[str, list[dict[str, str]]]:
    user = record["instruction"]
    if record["input"].strip():
        user = f"{user}\n\nContext:\n{record['input']}"
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user},
            {"role": "assistant", "content": record["output"]},
        ]
    }


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build train/eval SFT JSONL from curated examples.")
    parser.add_argument("examples", type=Path, help="Curated examples JSONL")
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--eval-ratio", type=float, default=0.1)
    parser.add_argument("--seed", type=int, default=7)
    args = parser.parse_args()

    records = [to_messages(record) for record in load_records(args.examples)]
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

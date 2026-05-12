from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any


SYSTEM_PROMPT = (
    "You are a language-specific code reviewer. Review the proposed change against "
    "the provided task and repository context. Give concise, concrete findings and "
    "avoid unrelated rewrites."
)

REQUIRED_KEYS = {"language", "task", "proposal", "verdict"}
VALID_VERDICTS = {"approve", "revise", "block"}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            record = json.loads(line)
            missing = REQUIRED_KEYS - record.keys()
            if missing:
                raise ValueError(f"{path}:{line_no} missing required keys: {sorted(missing)}")
            verdict = str(record["verdict"])
            if verdict not in VALID_VERDICTS:
                raise ValueError(f"{path}:{line_no} invalid verdict: {verdict!r}")
            records.append(record)
    return records


def normalize_list(value: Any) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [str(item) for item in value]
    return [str(value)]


def build_user_message(record: dict[str, Any]) -> str:
    parts = [
        f"Language/domain: {record['language']}",
        f"Task:\n{record['task']}",
    ]
    context = str(record.get("context", "")).strip()
    if context:
        parts.append(f"Repository context:\n{context}")
    checks = str(record.get("checks", "")).strip()
    if checks:
        parts.append(f"Checks/test output:\n{checks}")
    parts.append(f"Proposed change:\n{record['proposal']}")
    return "\n\n".join(parts)


def build_assistant_message(record: dict[str, Any]) -> str:
    response = {
        "verdict": str(record["verdict"]),
        "findings": normalize_list(record.get("findings")),
        "missing_checks": normalize_list(record.get("missing_checks")),
        "suggested_fix": str(record.get("suggested_fix", "")).strip(),
    }
    return json.dumps(response, ensure_ascii=False, indent=2)


def to_messages(record: dict[str, Any]) -> dict[str, list[dict[str, str]]]:
    return {
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": build_user_message(record)},
            {"role": "assistant", "content": build_assistant_message(record)},
        ]
    }


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build reviewer train/eval SFT JSONL from reviewer examples.")
    parser.add_argument("examples", type=Path, help="Reviewer examples JSONL")
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--eval-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    records = [to_messages(record) for record in read_jsonl(args.examples)]
    random.Random(args.seed).shuffle(records)

    eval_count = max(1, round(len(records) * args.eval_ratio)) if len(records) > 1 else 0
    write_jsonl(args.train, records[eval_count:])
    write_jsonl(args.eval, records[:eval_count])
    print(f"Wrote {len(records[eval_count:])} train records to {args.train}")
    print(f"Wrote {len(records[:eval_count])} eval records to {args.eval}")


if __name__ == "__main__":
    main()

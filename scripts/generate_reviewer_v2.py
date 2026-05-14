#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT))

from scripts.generate_reviewer_data import REVIEWERS, VALID_VERDICTS, extend_reviewers, record_for


V2_REVIEWERS = [
    "python-reviewer",
    "typescript-reviewer",
    "react-reviewer",
    "sql-reviewer",
    "docker-ci-reviewer",
    "orchestration-reviewer",
    "testing-reviewer",
]


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def v2_record(reviewer: str, topic, variant, verdict: str, variant_index: int, case_index: int) -> dict:
    row = record_for(reviewer, topic, variant, verdict)
    row["scenario_id"] = topic.name
    row["variant_id"] = f"{topic.name}-{verdict}-{variant_index + 1}"
    row["quality_tags"] = [reviewer, topic.name, verdict]
    row["task"] = (
        f"Review {reviewer} scenario {topic.name} case {case_index} for {variant.subject} "
        "and decide whether the proposed change should be approved, revised, or blocked."
    )
    row["context"] = (
        f"{row['context']}\n\n"
        "V2 data rule: focus only on this reviewer domain, cite the concrete boundary, "
        "and avoid generic broad rewrites."
    )
    row["proposal"] = (
        f"{row['proposal']}\n\n"
        f"V2 case marker: {reviewer}/{topic.name}/{verdict}/{variant_index + 1}/{case_index}."
    )
    return row


def generate_for(reviewer: str, variants_per_topic: int) -> list[dict]:
    config = REVIEWERS[reviewer]
    rows = []
    case_index = 1
    for topic in config["topics"]:
        for verdict in VALID_VERDICTS:
            for variant_index, variant in enumerate(config["variants"][:variants_per_topic]):
                rows.append(v2_record(reviewer, topic, variant, verdict, variant_index, case_index))
                case_index += 1
    random.Random(42).shuffle(rows)
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate focused v2 reviewer datasets.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/reviewer_v2_curated"))
    parser.add_argument("--variants-per-topic", type=int, default=4)
    parser.add_argument("--reviewer", choices=V2_REVIEWERS, action="append")
    args = parser.parse_args()

    extend_reviewers()
    reviewers = args.reviewer or V2_REVIEWERS
    for reviewer in reviewers:
        rows = generate_for(reviewer, args.variants_per_topic)
        path = args.out_dir / f"{reviewer}.jsonl"
        write_jsonl(path, rows)
        counts = {verdict: sum(row["verdict"] == verdict for row in rows) for verdict in sorted(VALID_VERDICTS)}
        scenarios = sorted({row["scenario_id"] for row in rows})
        print(f"{path}: {len(rows)} records {counts} scenarios={len(scenarios)}")


if __name__ == "__main__":
    main()

#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
from collections import Counter
from pathlib import Path
from typing import Any


VALID_VERDICTS = {"approve", "revise", "block"}
REQUIRED_KEYS = {
    "language",
    "task",
    "context",
    "checks",
    "proposal",
    "verdict",
    "findings",
    "missing_checks",
    "suggested_fix",
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    with path.open("r", encoding="utf-8") as f:
        for line_no, line in enumerate(f, start=1):
            if not line.strip():
                continue
            try:
                row = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(f"{path}:{line_no} invalid JSON: {exc}") from exc
            if not isinstance(row, dict):
                raise ValueError(f"{path}:{line_no} record must be an object")
            rows.append(row)
    return rows


def as_list(value: Any) -> list[Any]:
    return value if isinstance(value, list) else []


def audit(path: Path, min_records: int, max_records: int) -> tuple[bool, list[str]]:
    rows = read_jsonl(path)
    failures: list[str] = []

    if len(rows) < min_records:
        failures.append(f"too few records: {len(rows)} < {min_records}")
    if len(rows) > max_records:
        failures.append(f"too many records: {len(rows)} > {max_records}")

    verdict_counts: Counter[str] = Counter()
    languages: Counter[str] = Counter()
    task_texts: Counter[str] = Counter()
    proposal_texts: Counter[str] = Counter()

    for index, row in enumerate(rows, start=1):
        missing = REQUIRED_KEYS - row.keys()
        if missing:
            failures.append(f"record {index}: missing keys {sorted(missing)}")
            continue

        verdict = str(row["verdict"])
        verdict_counts[verdict] += 1
        languages[str(row["language"])] += 1
        task_texts[str(row["task"]).strip()] += 1
        proposal_texts[str(row["proposal"]).strip()] += 1

        if verdict not in VALID_VERDICTS:
            failures.append(f"record {index}: invalid verdict {verdict!r}")
        findings = as_list(row["findings"])
        missing_checks = as_list(row["missing_checks"])
        if verdict == "approve" and findings:
            failures.append(f"record {index}: approve record should not include findings")
        if verdict in {"revise", "block"} and not findings:
            failures.append(f"record {index}: {verdict} record needs at least one finding")
        if verdict in {"revise", "block"} and not str(row["suggested_fix"]).strip():
            failures.append(f"record {index}: {verdict} record needs a suggested_fix")
        if not missing_checks:
            failures.append(f"record {index}: missing_checks should name at least one check or explicit manual review")
        if len(str(row["proposal"]).strip()) < 80:
            failures.append(f"record {index}: proposal is too short to review")
        if len(str(row["context"]).strip()) < 80:
            failures.append(f"record {index}: context is too short to ground review")

    if len(languages) != 1:
        failures.append(f"expected exactly one language/domain, found {dict(languages)}")

    total = max(1, len(rows))
    for verdict in VALID_VERDICTS:
        ratio = verdict_counts[verdict] / total
        if ratio < 0.20:
            failures.append(f"{verdict} ratio too low: {verdict_counts[verdict]}/{len(rows)}")
        if ratio > 0.45:
            failures.append(f"{verdict} ratio too high: {verdict_counts[verdict]}/{len(rows)}")

    duplicate_tasks = sum(count - 1 for count in task_texts.values() if count > 1)
    duplicate_proposals = sum(count - 1 for count in proposal_texts.values() if count > 1)
    if duplicate_tasks > len(rows) * 0.25:
        failures.append(f"too many repeated task prompts: {duplicate_tasks} duplicates")
    if duplicate_proposals:
        failures.append(f"duplicate proposal texts found: {duplicate_proposals}")

    return not failures, failures


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit reviewer JSONL data quality before training.")
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("--min-records", type=int, default=80)
    parser.add_argument("--max-records", type=int, default=120)
    args = parser.parse_args()

    any_failed = False
    for path in args.paths:
        ok, failures = audit(path, args.min_records, args.max_records)
        status = "PASS" if ok else "FAIL"
        print(f"{status} {path}")
        for failure in failures:
            print(f"  - {failure}")
        any_failed = any_failed or not ok
    raise SystemExit(1 if any_failed else 0)


if __name__ == "__main__":
    main()

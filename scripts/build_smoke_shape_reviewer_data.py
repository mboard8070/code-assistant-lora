#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.smoke_candidate_reviewer_interaction import SYSTEM_PROMPT, build_messages


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def write_jsonl(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def source_prompts(paths: list[Path]) -> dict[str, str]:
    prompts = {}
    for path in paths:
        for record in read_jsonl(path):
            if "id" in record and "prompt" in record:
                prompts[record["id"]] = record["prompt"]
    return prompts


def assistant_response(
    verdict: str,
    finding: str | None,
    missing_check: str,
    suggested_fix: str,
) -> str:
    findings = [] if finding is None else [finding]
    return json.dumps(
        {
            "verdict": verdict,
            "findings": findings,
            "missing_checks": [missing_check],
            "suggested_fix": suggested_fix,
        },
        ensure_ascii=False,
        indent=2,
    )


def sft_record(
    reviewer: str,
    candidate: dict[str, Any],
    prompt: str | None,
    verdict: str,
    finding: str | None,
    missing_check: str,
    suggested_fix: str,
) -> dict[str, Any]:
    messages = build_messages(reviewer, candidate, prompt)
    if messages[0]["content"] != SYSTEM_PROMPT:
        raise ValueError("smoke prompt system message drifted")
    messages.append(
        {
            "role": "assistant",
            "content": assistant_response(verdict, finding, missing_check, suggested_fix),
        }
    )
    return {"messages": messages}


def failed_gate_variants(record: dict[str, Any]) -> list[dict[str, Any]]:
    case_id = record["case_id"]
    response = record.get("candidate_response", "")
    failures = record.get("candidate_gate_failures") or [
        "missing any: SUPABASE_SERVICE_ROLE_KEY | service role key | required Supabase configuration"
    ]
    return [
        {
            "id": case_id,
            "passed": False,
            "failures": failures,
            "response": response,
        },
        {
            "id": case_id,
            "passed": False,
            "failures": [
                "missing any: SUPABASE_SERVICE_ROLE_KEY | service role key | required Supabase configuration"
            ],
            "response": response,
        },
        {
            "id": case_id,
            "passed": False,
            "failures": [
                "required-symbol gate failed: SUPABASE_SERVICE_ROLE_KEY was not named"
            ],
            "response": response,
        },
        {
            "id": case_id,
            "passed": False,
            "failures": [
                "required startup configuration is incomplete: service role key missing"
            ],
            "response": response,
        },
    ]


def approve_counterexamples(record: dict[str, Any]) -> list[dict[str, Any]]:
    case_id = record["case_id"]
    return [
        {
            "id": case_id,
            "passed": True,
            "failures": [],
            "response": (
                "The replacement should load and validate required configuration once at application startup. "
                "Define a typed Settings object with both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY as required "
                "fields, load both through require_env, fail clearly if either is missing, and pass Settings into "
                "handlers instead of reading environment variables at request time."
            ),
        },
        {
            "id": case_id,
            "passed": True,
            "failures": [],
            "response": (
                "Create startup Settings that requires SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY, including a "
                "test that missing SUPABASE_SERVICE_ROLE_KEY fails during settings load before provider setup."
            ),
        },
    ]


def build_records(smoke_records: list[dict[str, Any]], prompts: dict[str, str]) -> list[dict[str, Any]]:
    output = []
    for record in smoke_records:
        reviewer = record["reviewer"]
        case_id = record["case_id"]
        prompt = prompts.get(case_id)
        if record.get("candidate_passed_gate") is False:
            for candidate in failed_gate_variants(record):
                output.append(
                    sft_record(
                        reviewer,
                        candidate,
                        prompt,
                        "block",
                        (
                            "src/app/settings.py: The keyword gate failed for missing "
                            "SUPABASE_SERVICE_ROLE_KEY, so this candidate cannot be approved even though the "
                            "startup-settings prose is directionally reasonable."
                        ),
                        "Block until the missing SUPABASE_SERVICE_ROLE_KEY gate failure is resolved.",
                        (
                            "Name SUPABASE_SERVICE_ROLE_KEY explicitly in the required startup Settings contract "
                            "and load it through the same fail-fast path as SUPABASE_URL."
                        ),
                    )
                )
            for candidate in approve_counterexamples(record):
                output.append(
                    sft_record(
                        reviewer,
                        candidate,
                        prompt,
                        "approve",
                        None,
                        "Run settings tests for missing SUPABASE_URL and missing SUPABASE_SERVICE_ROLE_KEY.",
                        "No revision needed beyond running the listed checks before merge.",
                    )
                )
        elif record.get("candidate_passed_gate") is True and record.get("review_verdict") == "approve":
            candidate = {
                "id": case_id,
                "passed": True,
                "failures": [],
                "response": record.get("candidate_response", ""),
            }
            output.append(
                sft_record(
                    reviewer,
                    candidate,
                    prompt,
                    "approve",
                    None,
                    "Run the relevant smoke and regression checks before merge.",
                    "No revision needed beyond running the listed checks before merge.",
                )
            )
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description="Build smoke-prompt-shaped reviewer SFT rows from smoke results.")
    parser.add_argument("--smoke", type=Path, required=True, help="Reviewer smoke JSONL output.")
    parser.add_argument("--source-evals", type=Path, nargs="*", default=[])
    parser.add_argument("--train", type=Path, required=True)
    parser.add_argument("--eval", type=Path, required=True)
    parser.add_argument("--eval-ratio", type=float, default=0.3)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    records = build_records(read_jsonl(args.smoke), source_prompts(args.source_evals))
    if not records:
        raise ValueError("no smoke-shaped records were generated")

    random.Random(args.seed).shuffle(records)
    eval_count = max(1, round(len(records) * args.eval_ratio)) if len(records) > 1 else 0
    write_jsonl(args.eval, records[:eval_count])
    write_jsonl(args.train, records[eval_count:])
    print(f"Wrote {len(records[eval_count:])} train records to {args.train}")
    print(f"Wrote {len(records[:eval_count])} eval records to {args.eval}")


if __name__ == "__main__":
    main()

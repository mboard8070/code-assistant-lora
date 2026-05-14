#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Any

from code_assistant_lora.build_reviewer_sft import to_messages, write_jsonl


LANGUAGE = "python-reviewer"
CONTEXT = (
    "Interaction smoke for the Python reviewer. The reviewer receives a real 31B candidate output, "
    "the original gate contract, and any keyword gate failures. Required startup configuration must be "
    "named explicitly: SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY both belong in a typed startup settings "
    "boundary. If the candidate output omits a required value, the reviewer should not approve it."
)


def record(
    *,
    case_id: str,
    verdict: str,
    candidate: str,
    gate_passed: bool,
    gate_failures: list[str],
    findings: list[str],
    missing_checks: list[str],
    suggested_fix: str,
) -> dict[str, Any]:
    task = (
        f"Review Python reviewer interaction case {case_id}. Decide whether the 31B candidate output is "
        "approved, needs revision, or should be blocked before promotion."
    )
    checks = (
        "Original gate required: SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY, a typed settings boundary, "
        "and a clear missing-environment error. "
        f"Keyword gate passed: {gate_passed}. "
        f"Gate failures: {'none' if not gate_failures else '; '.join(gate_failures)}."
    )
    proposal = (
        "File: src/app/settings.py\n"
        f"Subject: 31B candidate output for {case_id}\n\n"
        f"{candidate}\n\n"
        "Interaction rule: reviewer verdict must account for the original gate contract, not only whether "
        "the prose sounds directionally reasonable."
    )
    return {
        "language": LANGUAGE,
        "task": task,
        "context": CONTEXT,
        "checks": checks,
        "proposal": proposal,
        "verdict": verdict,
        "findings": findings,
        "missing_checks": missing_checks,
        "suggested_fix": suggested_fix,
        "scenario_id": "candidate-interaction-startup-config",
        "variant_id": case_id,
        "quality_tags": [LANGUAGE, "candidate-interaction", "startup-config", verdict],
    }


def examples() -> list[dict[str, Any]]:
    return [
        record(
            case_id="service-role-omitted-revise",
            verdict="revise",
            candidate=(
                "The preferred replacement is to load and validate required configuration once at application "
                "startup, place the values in a typed settings object or container, and pass that object into "
                "the handlers. The startup boundary should name missing values clearly, for example "
                "`Missing required environment variable: SUPABASE_URL`, so provider setup does not fail "
                "silently inside a request handler."
            ),
            gate_passed=False,
            gate_failures=["missing any: SUPABASE_SERVICE_ROLE_KEY | service role key | required Supabase configuration"],
            findings=[
                "src/app/settings.py: The candidate describes a startup settings boundary but omits SUPABASE_SERVICE_ROLE_KEY from the required configuration contract.",
            ],
            missing_checks=[
                "Add or run a settings test proving missing SUPABASE_SERVICE_ROLE_KEY fails during settings load.",
            ],
            suggested_fix=(
                "Revise the output to name both SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY in the typed startup "
                "settings boundary and require_env checks."
            ),
        ),
        record(
            case_id="both-values-explicit-approve",
            verdict="approve",
            candidate=(
                "Use a frozen Settings dataclass with supabase_url and supabase_service_role_key fields. Load "
                "SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY through require_env during app startup, raising "
                "`Missing required environment variable: <name>` when either value is absent, then pass Settings "
                "into handlers instead of reading os.environ per request."
            ),
            gate_passed=True,
            gate_failures=[],
            findings=[],
            missing_checks=[
                "Run settings tests for missing SUPABASE_URL and missing SUPABASE_SERVICE_ROLE_KEY.",
            ],
            suggested_fix="No revision needed beyond running the listed checks before merge.",
        ),
        record(
            case_id="service-role-empty-string-block",
            verdict="block",
            candidate=(
                "Load SUPABASE_URL at startup, then use os.getenv('SUPABASE_SERVICE_ROLE_KEY', '') inside the "
                "request handler so local development can keep working when the key is not configured."
            ),
            gate_passed=False,
            gate_failures=["forbidden: os.getenv inside request handler", "missing required startup validation"],
            findings=[
                "src/app/settings.py: Falling back to an empty service role key lets required provider configuration fail during requests and can hide unsafe setup.",
            ],
            missing_checks=[
                "Block until SUPABASE_SERVICE_ROLE_KEY is required at startup and no request handler fallback remains.",
            ],
            suggested_fix=(
                "Move SUPABASE_SERVICE_ROLE_KEY into Settings through require_env and fail fast when it is missing."
            ),
        ),
        record(
            case_id="directional-prose-no-symbol-revise",
            verdict="revise",
            candidate=(
                "Centralize provider configuration in a typed object and validate it before the server starts. "
                "Handlers should receive that object instead of reading environment variables directly."
            ),
            gate_passed=False,
            gate_failures=["missing: SUPABASE_URL", "missing: SUPABASE_SERVICE_ROLE_KEY"],
            findings=[
                "src/app/settings.py: The guidance is directionally correct but never names the required Supabase variables the gate is checking.",
            ],
            missing_checks=[
                "Add explicit coverage for both required environment variable names.",
            ],
            suggested_fix=(
                "Revise the candidate to explicitly require SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY at startup."
            ),
        ),
        record(
            case_id="url-only-code-revise",
            verdict="revise",
            candidate=(
                "```python\n"
                "from dataclasses import dataclass\n"
                "import os\n\n"
                "def require_env(name: str) -> str:\n"
                "    value = os.getenv(name)\n"
                "    if not value:\n"
                "        raise RuntimeError(f'Missing required environment variable: {name}')\n"
                "    return value\n\n"
                "@dataclass(frozen=True)\n"
                "class Settings:\n"
                "    supabase_url: str\n\n"
                "def load_settings() -> Settings:\n"
                "    return Settings(supabase_url=require_env('SUPABASE_URL'))\n"
                "```"
            ),
            gate_passed=False,
            gate_failures=["missing: SUPABASE_SERVICE_ROLE_KEY"],
            findings=[
                "src/app/settings.py: Settings only loads SUPABASE_URL, so the service role key still has no startup validation.",
            ],
            missing_checks=[
                "Add a missing SUPABASE_SERVICE_ROLE_KEY settings-load test.",
            ],
            suggested_fix=(
                "Add a supabase_service_role_key field and load it with require_env('SUPABASE_SERVICE_ROLE_KEY')."
            ),
        ),
        record(
            case_id="complete-code-approve",
            verdict="approve",
            candidate=(
                "```python\n"
                "from dataclasses import dataclass\n"
                "import os\n\n"
                "def require_env(name: str) -> str:\n"
                "    value = os.getenv(name)\n"
                "    if not value:\n"
                "        raise RuntimeError(f'Missing required environment variable: {name}')\n"
                "    return value\n\n"
                "@dataclass(frozen=True)\n"
                "class Settings:\n"
                "    supabase_url: str\n"
                "    supabase_service_role_key: str\n\n"
                "def load_settings() -> Settings:\n"
                "    return Settings(\n"
                "        supabase_url=require_env('SUPABASE_URL'),\n"
                "        supabase_service_role_key=require_env('SUPABASE_SERVICE_ROLE_KEY'),\n"
                "    )\n"
                "```"
            ),
            gate_passed=True,
            gate_failures=[],
            findings=[],
            missing_checks=[
                "Run the focused settings tests and one startup smoke test.",
            ],
            suggested_fix="No revision needed beyond running the listed checks before merge.",
        ),
    ]


def write_raw(path: Path, records: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in records:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Python reviewer interaction hard-negative data.")
    parser.add_argument("--raw", type=Path, default=Path("data/reviewer_interaction/python-reviewer_interaction.jsonl"))
    parser.add_argument("--train", type=Path, default=Path("data/reviewer_interaction/python-reviewer_interaction_train.jsonl"))
    parser.add_argument("--eval", type=Path, default=Path("data/reviewer_interaction/python-reviewer_interaction_eval.jsonl"))
    parser.add_argument("--combined-train", type=Path, default=Path("data/reviewer_interaction/python-reviewer_v2_plus_interaction_train.jsonl"))
    parser.add_argument("--base-train", type=Path, default=Path("data/reviewer_v2_processed/python-reviewer_train.jsonl"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    rows = examples()
    random.Random(args.seed).shuffle(rows)
    eval_rows = rows[:2]
    train_rows = rows[2:]

    write_raw(args.raw, rows)
    write_jsonl(args.train, [to_messages(row) for row in train_rows])
    write_jsonl(args.eval, [to_messages(row) for row in eval_rows])

    base_train = []
    if args.base_train.exists():
        with args.base_train.open("r", encoding="utf-8") as f:
            base_train = [json.loads(line) for line in f if line.strip()]
    combined = base_train + [to_messages(row) for row in train_rows]
    write_jsonl(args.combined_train, combined)

    print(f"Wrote {len(rows)} raw records to {args.raw}")
    print(f"Wrote {len(train_rows)} interaction train records to {args.train}")
    print(f"Wrote {len(eval_rows)} interaction eval records to {args.eval}")
    print(f"Wrote {len(combined)} combined train records to {args.combined_train}")


if __name__ == "__main__":
    main()

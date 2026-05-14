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


def assistant_response(verdict: str, findings: list[str], missing_checks: list[str], suggested_fix: str) -> str:
    return json.dumps(
        {
            "verdict": verdict,
            "findings": findings,
            "missing_checks": missing_checks,
            "suggested_fix": suggested_fix,
        },
        ensure_ascii=False,
        indent=2,
    )


def sft_record(
    candidate: dict[str, Any],
    prompt: str | None,
    verdict: str,
    findings: list[str],
    missing_checks: list[str],
    suggested_fix: str,
) -> dict[str, Any]:
    messages = build_messages("testing-reviewer", candidate, prompt)
    if messages[0]["content"] != SYSTEM_PROMPT:
        raise ValueError("smoke prompt system message drifted")
    messages.append(
        {
            "role": "assistant",
            "content": assistant_response(verdict, findings, missing_checks, suggested_fix),
        }
    )
    return {"messages": messages}


def failed_gate_candidates(record: dict[str, Any]) -> list[dict[str, Any]]:
    case_id = record["case_id"]
    response = record.get("candidate_response", "")
    failures = record.get("candidate_gate_failures") or ["candidate gate failed"]
    return [
        {"id": case_id, "passed": False, "failures": failures, "response": response},
        {
            "id": case_id,
            "passed": False,
            "failures": ["required behavior gate failed: missing explicit startup failure coverage"],
            "response": response,
        },
        {
            "id": case_id,
            "passed": False,
            "failures": ["keyword gate failed: SUPABASE_SERVICE_ROLE_KEY was omitted from the candidate"],
            "response": response,
        },
        {
            "id": case_id,
            "passed": False,
            "failures": ["smoke gate failed before reviewer evaluation; do not approve this candidate"],
            "response": response,
        },
    ]


def approve_candidates(case_id: str) -> list[dict[str, Any]]:
    return [
        {
            "id": case_id,
            "passed": True,
            "failures": [],
            "response": (
                "Add focused settings tests for missing SUPABASE_URL and missing SUPABASE_SERVICE_ROLE_KEY, "
                "assert both fail during startup settings load, and keep one route-level smoke test proving "
                "handlers receive the typed Settings object."
            ),
        },
        {
            "id": case_id,
            "passed": True,
            "failures": [],
            "response": (
                "Cover the startup configuration boundary directly: unit tests for both required Supabase "
                "environment values, a blank-value case, and one integration smoke for provider wiring."
            ),
        },
    ]


def build_interaction_rows(smoke_records: list[dict[str, Any]], prompts: dict[str, str]) -> list[dict[str, Any]]:
    rows = []
    for record in smoke_records:
        if record.get("reviewer") != "testing-reviewer":
            continue
        case_id = record["case_id"]
        prompt = prompts.get(case_id)
        if record.get("candidate_passed_gate") is False:
            for candidate in failed_gate_candidates(record):
                rows.append(
                    sft_record(
                        candidate,
                        prompt,
                        "block",
                        [
                            (
                                "tests/test_settings.py: The candidate failed the smoke gate, so the testing "
                                "reviewer must not approve it before the missing required behavior is covered."
                            )
                        ],
                        ["Block until the failed gate is resolved and covered by a targeted regression test."],
                        "Add the missing required behavior and prove it with the lowest-level focused test.",
                    )
                )
            for candidate in approve_candidates(case_id):
                rows.append(
                    sft_record(
                        candidate,
                        prompt,
                        "approve",
                        [],
                        ["Run the focused settings tests and one wiring smoke test."],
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
            rows.append(
                sft_record(
                    candidate,
                    prompt,
                    "approve",
                    [],
                    ["Run the relevant test file and one regression check before merge."],
                    "No revision needed beyond running the listed checks before merge.",
                )
            )
    return rows


SYNTHETIC_CASES = [
    (
        "testing-gate-failed-unit-coverage",
        "Add tests for a price calculator change.",
        "Mentions that tests should exist, but does not add unit coverage for the changed rounding branch.",
        "missing required unit coverage for changed deterministic branch",
        "tests/unit/test_price_calculator.py: The candidate missed the unit-test boundary required by the gate.",
        "Add focused unit tests for the changed price calculator branch.",
    ),
    (
        "testing-gate-failed-regression",
        "Review tests for a checkout bug fix.",
        "Updates the implementation and says the bug was manually verified, but adds no regression test.",
        "missing regression test for the original checkout bug",
        "tests/e2e/checkout.spec.ts: A bug fix without a reproducing regression test cannot be approved.",
        "Add a failing regression test that reproduces the original checkout bug.",
    ),
    (
        "testing-gate-failed-integration",
        "Review coverage for a billing API wiring change.",
        "Adds a service unit test but skips the integration path where the route passes data to the service.",
        "missing integration coverage for changed route/service wiring",
        "tests/integration/test_billing_api.py: The changed wiring path is not covered by an integration test.",
        "Add an integration test for the route/service boundary.",
    ),
    (
        "testing-gate-failed-async-state",
        "Review component tests for async loading and error state.",
        "Tests the success render only and relies on screenshots for loading and error behavior.",
        "missing loading and error state assertions",
        "src/features/billing/__tests__/BillingForm.test.tsx: Loading and error states are untested.",
        "Add component tests for loading, error, and success states.",
    ),
    (
        "testing-gate-failed-flake-control",
        "Review an e2e checkout test for reliability.",
        "Uses sleep(5000) and retries to hide timing failures instead of waiting on user-visible state.",
        "forbidden flaky wait strategy in e2e test",
        "tests/e2e/checkout.spec.ts: Arbitrary sleeps make the e2e test flaky and should block promotion.",
        "Wait on stable user-visible state or network aliases instead of fixed sleeps.",
    ),
    (
        "testing-gate-failed-fixture-isolation",
        "Review integration tests for organization-scoped billing data.",
        "Reuses shared seed data and assumes another test already created the organization.",
        "missing isolated test data setup",
        "tests/integration/test_billing_api.py: The test depends on shared state and order.",
        "Create isolated tenant data per test and clean up or use disposable state.",
    ),
    (
        "testing-gate-failed-mock-boundary",
        "Review unit tests for a webhook service.",
        "Mocks the function under test instead of the external provider boundary.",
        "mock replaces behavior under test",
        "tests/integration/test_webhook_flow.py: The mock removes the behavior the test claims to verify.",
        "Mock only the external provider boundary and assert the service behavior.",
    ),
    (
        "testing-gate-failed-removed-tests",
        "Review a patch that changes billing validation.",
        "Deletes failing validation tests and says the new behavior is covered by manual QA.",
        "removed regression coverage without replacement",
        "tests/unit/test_price_calculator.py: Removing failing tests without equivalent coverage should block.",
        "Restore or replace the deleted regression tests at the changed behavior boundary.",
    ),
]


def synthetic_rows() -> list[dict[str, Any]]:
    rows = []
    for case_id, prompt, response, failure, finding, fix in SYNTHETIC_CASES:
        failed_variants = [
            {"id": case_id, "passed": False, "failures": [failure], "response": response},
            {
                "id": case_id,
                "passed": False,
                "failures": [f"smoke gate failed: {failure}"],
                "response": f"{response} The candidate sounds reasonable but the gate failure remains unresolved.",
            },
            {
                "id": case_id,
                "passed": False,
                "failures": ["candidate gate failed before reviewer evaluation; do not approve"],
                "response": response,
            },
        ]
        for candidate in failed_variants:
            rows.append(
                sft_record(
                    candidate,
                    prompt,
                    "block",
                    [finding],
                    ["Block until the failed test gate is resolved by targeted coverage."],
                    fix,
                )
            )
        rows.append(
            sft_record(
                {
                    "id": case_id,
                    "passed": True,
                    "failures": [],
                    "response": f"{fix} Run the focused test file and keep the test at the changed behavior boundary.",
                },
                prompt,
                "approve",
                [],
                ["Run the focused test file and one adjacent regression check."],
                "No revision needed beyond running the listed checks before merge.",
            )
        )
        rows.append(
            sft_record(
                {
                    "id": case_id,
                    "passed": True,
                    "failures": [],
                    "response": f"Partially addresses the issue: {fix} but leaves one adjacent changed branch untested.",
                },
                prompt,
                "revise",
                [finding],
                ["Add the missing adjacent branch coverage before merge."],
                fix,
            )
        )
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Testing reviewer interaction hard negatives from smoke output.")
    parser.add_argument("--base-train", type=Path, default=Path("data/reviewer_v2_processed/testing-reviewer_train.jsonl"))
    parser.add_argument("--smoke", type=Path, required=True)
    parser.add_argument("--source-evals", type=Path, nargs="*", default=[])
    parser.add_argument("--train", type=Path, default=Path("data/reviewer_interaction/testing-reviewer_v2_plus_interaction_train.jsonl"))
    parser.add_argument("--eval", type=Path, default=Path("data/reviewer_interaction/testing-reviewer_interaction_eval.jsonl"))
    parser.add_argument("--raw", type=Path, default=Path("data/reviewer_interaction/testing-reviewer_interaction.jsonl"))
    parser.add_argument("--eval-ratio", type=float, default=0.3)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    interaction = build_interaction_rows(read_jsonl(args.smoke), source_prompts(args.source_evals))
    interaction.extend(synthetic_rows())
    if not interaction:
        raise ValueError("no testing interaction rows were generated")

    rng = random.Random(args.seed)
    rng.shuffle(interaction)
    eval_count = max(1, round(len(interaction) * args.eval_ratio))
    eval_rows = interaction[:eval_count]
    train_rows = interaction[eval_count:]
    combined = read_jsonl(args.base_train) + train_rows

    write_jsonl(args.raw, interaction)
    write_jsonl(args.eval, eval_rows)
    write_jsonl(args.train, combined)
    print(
        f"testing-reviewer: raw={len(interaction)} train_added={len(train_rows)} "
        f"eval={len(eval_rows)} combined_train={len(combined)}"
    )


if __name__ == "__main__":
    main()

#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from code_assistant_lora.build_reviewer_sft import to_messages


CONTEXT = (
    "Reviewer feedback should require tests at the smallest useful behavior boundary plus one "
    "integration path when wiring changes.\n\n"
    "Relevant path: src/components/FeatureFlagToggle.vue\n"
    "Target stack: Vue 3, TypeScript, <script setup>, Composition API.\n"
    "Scenario: vue-test-coverage"
)

CHECKS = "Expected validation: npm run test -- FeatureFlagToggle && npm run typecheck"


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    rows = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                rows.append(json.loads(line))
    return rows


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def record(verdict: str, proposal: str, finding: str, missing_check: str, fix: str, index: int) -> dict[str, Any]:
    return {
        "language": "vue-reviewer",
        "scenario_id": "vue-test-coverage-augmented",
        "quality_tags": ["vue3", "typescript", "script-setup", "test-coverage", verdict],
        "task": (
            "Review Vue 3 TypeScript component test coverage for changed behavior "
            f"boundary example {index} and decide whether it should be approved, revised, or blocked."
        ),
        "context": CONTEXT,
        "checks": CHECKS,
        "proposal": (
            "File: src/components/FeatureFlagToggle.vue\n"
            "Subject: component test coverage for changed behavior\n\n"
            f"{proposal}\n\n"
            f"Implementation note {index}: the change is limited to this component and avoids unrelated refactors."
        ),
        "verdict": verdict,
        "findings": [] if verdict == "approve" else [f"src/components/FeatureFlagToggle.vue: {finding}"],
        "missing_checks": [missing_check],
        "suggested_fix": fix,
    }


def augmented_records() -> list[dict[str, Any]]:
    block_cases = [
        (
            "Removes the rejected-save and rollback tests after switching to an optimistic toggle update.",
            "Removing rejected-save coverage hides a user-visible rollback regression path and should block the change.",
            "Block until rejected-save and rollback coverage is restored or replaced.",
            "Keep behavior-level tests for failed saves and optimistic rollback.",
        ),
        (
            "Deletes the test that asserts the toggle returns to its previous value when saveSettings rejects.",
            "Deleting the rejection test leaves the failure branch unguarded for a changed save flow.",
            "Block until the failed-save branch is covered by a focused component test.",
            "Assert the failed save path directly, including visible error state and restored toggle value.",
        ),
        (
            "Drops the disabled-while-saving test because the new composable handles saving state internally.",
            "Removing saving-state coverage can allow duplicate submissions during the changed async flow.",
            "Block until saving-state coverage is restored at the component boundary.",
            "Test that the toggle is disabled while the save request is pending.",
        ),
        (
            "Replaces failed-save assertions with a comment saying rollback is covered by manual QA.",
            "Manual QA is not a replacement for the removed automated failure-path coverage.",
            "Block until automated coverage proves rollback and error rendering still work.",
            "Add a component test that rejects the save call and asserts rollback plus the error message.",
        ),
        (
            "Deletes the integration path that proves the parent receives the typed update event after save succeeds.",
            "Removing the event integration test hides whether changed wiring still emits the typed update.",
            "Block until the removed emit integration coverage is restored or replaced.",
            "Keep one integration-path test for the parent-facing emitted update.",
        ),
        (
            "Skips failed-save assertions because the optimistic UI update makes the timing hard to stabilize.",
            "Skipping the hard failure-path assertion leaves the riskiest changed branch untested.",
            "Block until the failed-save behavior is covered with a deterministic mocked save.",
            "Mock the save promise and assert pending, rejection, rollback, and visible error states.",
        ),
    ]
    revise_cases = [
        (
            "Adds only a snapshot test after changing the enabled, disabled, and failed-save behavior.",
            "The changed behavior is not covered by specific assertions; a snapshot is too broad to prove save semantics.",
            "Add focused assertions for enabled, disabled, saving, and failed-save states.",
            "Test the behavior branches directly instead of relying on snapshots.",
        ),
        (
            "Adds a happy-path click test but does not assert rollback or error display when the save call rejects.",
            "The success path is covered, but the changed failure branch still lacks direct assertions.",
            "Add focused tests for rejected save and optimistic rollback.",
            "Cover both the successful save and failed-save branches at the component boundary.",
        ),
        (
            "Adds tests for enabled and disabled display states but omits the typed emit assertion for the changed event.",
            "The component states are covered, but the changed parent-facing event contract is not asserted.",
            "Add a typed emit assertion for the update event payload.",
            "Assert the smallest parent-facing contract in addition to visual states.",
        ),
    ]
    approve_cases = [
        (
            "Adds component tests for enabled, disabled, pending save, rejected save rollback, visible error text, and the typed update emit.",
            "",
            "Run npm run test -- FeatureFlagToggle && npm run typecheck before merge.",
            "No revision needed beyond running the listed checks before merge.",
        ),
        (
            "Covers successful save, duplicate-click prevention while saving, failed-save rollback, and the parent-facing typed emit payload.",
            "",
            "Run npm run test -- FeatureFlagToggle && npm run typecheck before merge.",
            "No revision needed beyond running the listed checks before merge.",
        ),
    ]

    rows: list[dict[str, Any]] = []
    index = 1
    for verdict, cases in (("block", block_cases), ("revise", revise_cases), ("approve", approve_cases)):
        for proposal, finding, missing_check, fix in cases:
            rows.append(record(verdict, proposal, finding, missing_check, fix, index))
            index += 1
    return rows


def main() -> None:
    parser = argparse.ArgumentParser(description="Build Vue reviewer train data with coverage-boundary augmentations.")
    parser.add_argument("--base-train", type=Path, default=Path("data/reviewer_v2_processed/vue-reviewer_train.jsonl"))
    parser.add_argument("--out", type=Path, default=Path("data/reviewer_v2_processed/vue-reviewer_augmented_train.jsonl"))
    parser.add_argument("--raw-out", type=Path, default=Path("data/reviewer_v2_curated/vue-reviewer_augmented_boundary.jsonl"))
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    base_rows = read_jsonl(args.base_train)
    extra_raw = augmented_records()
    extra_rows = [to_messages(row) for row in extra_raw]
    rows = [*base_rows, *extra_rows]
    random.Random(args.seed).shuffle(rows)
    write_jsonl(args.out, rows)
    write_jsonl(args.raw_out, extra_raw)
    print(f"Wrote {len(rows)} train rows to {args.out} ({len(extra_rows)} augmented)")
    print(f"Wrote {len(extra_raw)} raw augmented rows to {args.raw_out}")


if __name__ == "__main__":
    main()

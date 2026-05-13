from __future__ import annotations

import json

from scripts.audit_reviewer_data import audit


def write_rows(path, rows):
    path.write_text("\n".join(json.dumps(row) for row in rows) + "\n", encoding="utf-8")


def base_row(verdict: str, index: int) -> dict:
    findings = [] if verdict == "approve" else [f"src/example_{index}.ts: concrete issue"]
    return {
        "language": "vue-reviewer",
        "task": f"Review Vue scenario {index}.",
        "context": "Vue 3 TypeScript <script setup> component context with repo-specific API-client and scoped-style rules.",
        "checks": "Run npm run test -- ComponentSpec and npm run typecheck.",
        "proposal": f"File: src/components/Example{index}.vue\nThis proposal changes a Vue 3 component using TypeScript and script setup with enough detail to review.",
        "verdict": verdict,
        "findings": findings,
        "missing_checks": ["Run focused component tests."],
        "suggested_fix": "No revision needed." if verdict == "approve" else "Move the behavior to the expected boundary.",
    }


def test_audit_accepts_balanced_reviewer_file(tmp_path):
    path = tmp_path / "vue-reviewer.jsonl"
    rows = []
    for index in range(30):
        rows.append(base_row("approve", index))
    for index in range(30, 60):
        rows.append(base_row("revise", index))
    for index in range(60, 90):
        rows.append(base_row("block", index))
    write_rows(path, rows)

    ok, failures = audit(path, min_records=80, max_records=120)

    assert ok
    assert failures == []


def test_audit_rejects_tiny_or_unbalanced_file(tmp_path):
    path = tmp_path / "bad-reviewer.jsonl"
    rows = [base_row("approve", index) for index in range(10)]
    write_rows(path, rows)

    ok, failures = audit(path, min_records=80, max_records=120)

    assert not ok
    assert any("too few records" in failure for failure in failures)
    assert any("revise ratio too low" in failure for failure in failures)

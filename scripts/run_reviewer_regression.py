from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from code_assistant_lora.cli import review_diff  # noqa: E402


def load_fixture(path: Path) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description="Run deterministic reviewer regression fixtures.")
    parser.add_argument("--fixtures", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    results = []
    failures = []
    for path in sorted(args.fixtures.glob("*.json")):
        fixture = load_fixture(path)
        findings = review_diff(fixture["diff"])
        titles = [finding.title for finding in findings]
        expected_titles = fixture.get("expected_titles", [])
        passed = titles == expected_titles
        result = {
            "fixture": path.name,
            "passed": passed,
            "expected_titles": expected_titles,
            "actual_titles": titles,
        }
        results.append(result)
        if not passed:
            failures.append(result)

    payload = {
        "passed": len(results) - len(failures),
        "total": len(results),
        "results": results,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(payload, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())

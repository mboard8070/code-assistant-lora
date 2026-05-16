from __future__ import annotations

import argparse
import json
import re
import shlex
import subprocess
import sys
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from code_assistant_lora.scan_repo import DEFAULT_EXTENSIONS, iter_records


@dataclass
class Finding:
    severity: str
    file: str
    line: int | None
    title: str
    rationale: str
    suggested_fix: str


@dataclass
class CommandResult:
    command: str
    returncode: int | None
    log_path: str | None
    skipped: bool


SECRET_ASSIGNMENT = re.compile(
    r"(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{6,}",
    re.IGNORECASE,
)


def utc_now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(payload, indent=2, sort_keys=True) + "\n", encoding="utf-8")


def run_git(repo: Path, args: list[str]) -> str:
    result = subprocess.run(
        ["git", *args],
        cwd=repo,
        check=False,
        text=True,
        capture_output=True,
    )
    if result.returncode != 0:
        raise RuntimeError(result.stderr.strip() or f"git {' '.join(args)} failed")
    return result.stdout


def read_diff(repo: Path, base: str | None, head: str | None, diff_file: Path | None) -> str:
    if diff_file:
        return diff_file.read_text(encoding="utf-8")
    if base and head:
        return run_git(repo, ["diff", f"{base}...{head}"])
    if base:
        return run_git(repo, ["diff", base])
    return run_git(repo, ["diff"])


def changed_files(repo: Path, base: str | None, head: str | None) -> list[str]:
    if base and head:
        output = run_git(repo, ["diff", "--name-only", f"{base}...{head}"])
    elif base:
        output = run_git(repo, ["diff", "--name-only", base])
    else:
        output = run_git(repo, ["diff", "--name-only"])
    return [line.strip() for line in output.splitlines() if line.strip()]


def review_added_line(file_path: str, line_no: int | None, text: str) -> list[Finding]:
    stripped = text.strip()
    findings: list[Finding] = []
    if SECRET_ASSIGNMENT.search(stripped):
        findings.append(
            Finding(
                severity="high",
                file=file_path,
                line=line_no,
                title="Possible hard-coded secret",
                rationale="The added line looks like a credential or token assignment.",
                suggested_fix="Move the value to environment/configuration and commit only placeholder names.",
            )
        )
    if re.search(r"\bexcept\s*:\s*(pass)?$", stripped):
        findings.append(
            Finding(
                severity="high",
                file=file_path,
                line=line_no,
                title="Broad exception handler hides failures",
                rationale="A bare except can swallow unrelated runtime errors and make regressions hard to debug.",
                suggested_fix="Catch the specific exception and either handle it explicitly or re-raise with context.",
            )
        )
    if ".only(" in stripped or re.search(r"\bfit\s*\(", stripped):
        findings.append(
            Finding(
                severity="high",
                file=file_path,
                line=line_no,
                title="Focused test committed",
                rationale="Focused tests can skip the rest of the suite in CI.",
                suggested_fix="Remove the focused-test marker before merging.",
            )
        )
    if "eval(" in stripped:
        findings.append(
            Finding(
                severity="high",
                file=file_path,
                line=line_no,
                title="Dynamic evaluation introduced",
                rationale="eval executes arbitrary code and can create security and debugging risks.",
                suggested_fix="Replace eval with a parser or explicit dispatch table.",
            )
        )
    if "console.log" in stripped or re.search(r"\bprint\s*\(", stripped):
        findings.append(
            Finding(
                severity="low",
                file=file_path,
                line=line_no,
                title="Debug output added",
                rationale="Unscoped debug output can pollute logs and snapshots.",
                suggested_fix="Use the project logger or remove the debug statement before merging.",
            )
        )
    if "TODO" in stripped or "FIXME" in stripped:
        findings.append(
            Finding(
                severity="low",
                file=file_path,
                line=line_no,
                title="Follow-up marker added",
                rationale="TODO/FIXME comments in changed code should be intentional and trackable.",
                suggested_fix="Link the follow-up to an issue or resolve it in this patch.",
            )
        )
    return findings


def review_diff(diff: str) -> list[Finding]:
    findings: list[Finding] = []
    current_file = "<unknown>"
    new_line: int | None = None
    for line in diff.splitlines():
        if line.startswith("+++ b/"):
            current_file = line.removeprefix("+++ b/")
            new_line = None
            continue
        if line.startswith("@@"):
            match = re.search(r"\+(\d+)", line)
            new_line = int(match.group(1)) if match else None
            continue
        if line.startswith("+") and not line.startswith("+++"):
            findings.extend(review_added_line(current_file, new_line, line[1:]))
            if new_line is not None:
                new_line += 1
        elif line.startswith("-") and not line.startswith("---"):
            continue
        elif new_line is not None:
            new_line += 1
    return findings


def command_review(args: argparse.Namespace) -> int:
    repo = args.repo.expanduser().resolve()
    artifacts = args.artifacts.expanduser().resolve()
    diff = read_diff(repo, args.base, args.head, args.diff_file)
    findings = review_diff(diff)
    payload = {
        "schema_version": 1,
        "generated_at": utc_now(),
        "repo": str(repo),
        "base": args.base,
        "head": args.head,
        "summary": {
            "findings": len(findings),
            "high": sum(1 for item in findings if item.severity == "high"),
            "medium": sum(1 for item in findings if item.severity == "medium"),
            "low": sum(1 for item in findings if item.severity == "low"),
        },
        "findings": [asdict(item) for item in findings],
    }
    out = artifacts / "review.json"
    write_json(out, payload)
    if args.format == "github":
        for finding in findings:
            line = f",line={finding.line}" if finding.line else ""
            annotation = {"high": "error", "medium": "warning", "low": "notice"}[
                finding.severity
            ]
            print(
                f"::{annotation} file={finding.file}{line},title={finding.title}::{finding.rationale}"
            )
    else:
        print(json.dumps(payload, indent=2))
    return 1 if args.fail_on_findings and findings else 0


def tokenize(text: str) -> set[str]:
    return {part.lower() for part in re.findall(r"[A-Za-z0-9_]{3,}", text)}


def retrieve_context(repo: Path, query: str, limit: int) -> list[dict[str, Any]]:
    terms = tokenize(query)
    scored: list[tuple[int, dict[str, Any]]] = []
    for record in iter_records(repo, 80_000, set(DEFAULT_EXTENSIONS)):
        path_terms = tokenize(record["path"])
        text = str(record["text"]).lower()
        score = len(terms & path_terms) * 4 + sum(1 for term in terms if term in text)
        if score > 0:
            scored.append((score, {k: v for k, v in record.items() if k != "text"} | {"excerpt": record["text"][:1800]}))
    scored.sort(key=lambda item: (-item[0], item[1]["path"]))
    return [record | {"score": score} for score, record in scored[:limit]]


def command_write(args: argparse.Namespace) -> int:
    repo = args.repo.expanduser().resolve()
    artifacts = args.artifacts.expanduser().resolve()
    constraints = args.constraints.read_text(encoding="utf-8") if args.constraints else ""
    query = f"{args.task}\n{constraints}"
    context = retrieve_context(repo, query, args.context_limit)
    payload = {
        "schema_version": 1,
        "generated_at": utc_now(),
        "repo": str(repo),
        "task": args.task,
        "constraints": constraints,
        "context": context,
        "patch_plan": [
            "Review the retrieved files and nearby tests before editing.",
            "Keep the patch scoped to the requested task.",
            "Run targeted tests for changed files before broader checks.",
            "Ask the reviewer workflow to inspect the final diff.",
        ],
    }
    write_json(artifacts / "write-context.json", payload)
    plan = [
        "# Patch Plan",
        "",
        f"Task: {args.task}",
        "",
        "## Retrieved Context",
        *[f"- `{item['path']}` score={item['score']}" for item in context],
        "",
        "## Workflow",
        *[f"- {step}" for step in payload["patch_plan"]],
        "",
    ]
    (artifacts / "patch-plan.md").write_text("\n".join(plan), encoding="utf-8")
    print(f"Wrote write-context.json and patch-plan.md to {artifacts}")
    return 0


def load_package_json(repo: Path) -> dict[str, Any]:
    path = repo / "package.json"
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def detect_test_commands(repo: Path, changed: list[str]) -> list[list[str]]:
    commands: list[list[str]] = []
    package = load_package_json(repo)
    scripts = package.get("scripts", {}) if isinstance(package.get("scripts"), dict) else {}
    if "test" in scripts:
        commands.append(["npm", "test"])
    if "lint" in scripts:
        commands.append(["npm", "run", "lint"])
    if "build" in scripts:
        commands.append(["npm", "run", "build"])
    if any(path.endswith(".py") for path in changed) or (repo / "pyproject.toml").exists():
        commands.append([sys.executable, "-m", "pytest"])
    return commands


def command_test(args: argparse.Namespace) -> int:
    repo = args.repo.expanduser().resolve()
    artifacts = args.artifacts.expanduser().resolve()
    artifacts.mkdir(parents=True, exist_ok=True)
    changed = changed_files(repo, args.base, args.head) if args.target == "changed" else []
    commands = detect_test_commands(repo, changed)
    results: list[CommandResult] = []
    for index, command in enumerate(commands, start=1):
        log_path = artifacts / f"test-{index}.log"
        if args.dry_run:
            results.append(CommandResult(shlex.join(command), None, None, True))
            continue
        result = subprocess.run(command, cwd=repo, check=False, text=True, capture_output=True)
        log_path.write_text(result.stdout + result.stderr, encoding="utf-8")
        results.append(CommandResult(shlex.join(command), result.returncode, str(log_path), False))
        if result.returncode != 0 and args.stop_on_failure:
            break
    payload = {
        "schema_version": 1,
        "generated_at": utc_now(),
        "repo": str(repo),
        "target": args.target,
        "changed_files": changed,
        "results": [asdict(item) for item in results],
    }
    write_json(artifacts / "test-report.json", payload)
    print(json.dumps(payload, indent=2))
    return 1 if any(item.returncode not in (0, None) for item in results) else 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="code-assistant",
        description="Deterministic repo assistant workflows around LoRA code/reviewer adapters.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    write = subparsers.add_parser("write", help="Retrieve context and produce a patch plan.")
    write.add_argument("--repo", type=Path, default=Path("."))
    write.add_argument("--task", required=True)
    write.add_argument("--constraints", type=Path)
    write.add_argument("--context-limit", type=int, default=8)
    write.add_argument("--artifacts", type=Path, default=Path("artifacts/code-assistant"))
    write.set_defaults(func=command_write)

    review = subparsers.add_parser("review", help="Review a branch, commit range, or raw diff.")
    review.add_argument("--repo", type=Path, default=Path("."))
    review.add_argument("--base")
    review.add_argument("--head")
    review.add_argument("--diff-file", type=Path)
    review.add_argument("--format", choices=["json", "github"], default="json")
    review.add_argument("--fail-on-findings", action="store_true")
    review.add_argument("--artifacts", type=Path, default=Path("artifacts/code-assistant"))
    review.set_defaults(func=command_review)

    test = subparsers.add_parser("test", help="Detect and run test commands.")
    test.add_argument("--repo", type=Path, default=Path("."))
    test.add_argument("--base")
    test.add_argument("--head")
    test.add_argument("--target", choices=["changed", "all"], default="changed")
    test.add_argument("--dry-run", action="store_true")
    test.add_argument("--stop-on-failure", action="store_true")
    test.add_argument("--artifacts", type=Path, default=Path("artifacts/code-assistant"))
    test.set_defaults(func=command_test)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())

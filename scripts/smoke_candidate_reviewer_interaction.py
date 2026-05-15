#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import sys
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

import torch
from peft import PeftModel

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from scripts.eval_reviewer_adapter import extract_json, load_model


SYSTEM_PROMPT = (
    "You are a language-specific code reviewer. Review the proposed change against the provided task "
    "and repository context. Give concise, concrete findings and avoid unrelated rewrites."
)

REVIEWERS = {
    "python-reviewer": {
        "adapter": "outputs/gemma-4-e4b-python-reviewer-smoke-shape-fresh-lora-run-005-40step",
        "domains": {"python", "backend"},
        "context": "Python changes should keep configuration explicit, use typed boundaries, and fail clearly at startup.",
        "path": "src/app/settings.py",
        "command": "python -m pytest tests/test_settings.py",
    },
    "react-reviewer": {
        "adapter": "outputs/gemma-4-e4b-react-reviewer-v2-interaction-lora-run-002-100step",
        "domains": {"react", "frontend"},
        "context": "React changes should keep component state explicit, preserve loading/error behavior, and avoid hidden UI regressions.",
        "path": "src/components/LoadingOverlay.tsx",
        "command": "npm run test -- LoadingOverlay",
    },
    "typescript-reviewer": {
        "adapter": "outputs/gemma-4-e4b-typescript-reviewer-v2-interaction-lora-run-002-120step",
        "domains": {"typescript"},
        "context": "TypeScript changes should keep API/client contracts typed and avoid leaking unvalidated response shapes.",
        "path": "src/api/client.ts",
        "command": "npm run typecheck",
    },
    "vue-reviewer": {
        "adapter": "outputs/gemma-4-e4b-vue-reviewer-v2-augmented-lora-run-002-120step/checkpoint-60",
        "domains": {"vue", "frontend"},
        "context": "Vue changes should keep reactive state explicit, preserve loading/error behavior, and cover component boundaries.",
        "path": "src/components/LoadingOverlay.vue",
        "command": "npm run test -- LoadingOverlay",
    },
    "sql-reviewer": {
        "adapter": "outputs/gemma-4-e4b-sql-reviewer-v2-lora-run-001-100step/checkpoint-20",
        "domains": {"sql", "supabase", "database"},
        "context": "SQL and Supabase changes should preserve data safety, row-level security, constraints, and migration rollback clarity.",
        "path": "supabase/migrations/202605120001_projects.sql",
        "command": "supabase db diff",
    },
    "docker-ci-reviewer": {
        "adapter": "outputs/gemma-4-e4b-docker-ci-reviewer-v2-lora-run-001-100step/checkpoint-20",
        "domains": {"docker", "ci", "deployment"},
        "context": "Docker and CI changes should keep secrets at runtime, preserve required checks, and avoid bloated or unsafe images.",
        "path": "Dockerfile",
        "command": "docker build .",
    },
    "orchestration-reviewer": {
        "adapter": "outputs/gemma-4-e4b-orchestration-reviewer-v2-lora-run-001-100step/checkpoint-20",
        "domains": {"orchestration", "rag", "retrieval", "agent"},
        "context": "Orchestration changes should keep retrieval, specialist routing, verification, and failed-check recovery explicit.",
        "path": "src/orchestrator/loop.py",
        "command": "python -m pytest tests/test_loop.py",
    },
    "testing-reviewer": {
        "adapter": "outputs/gemma-4-e4b-testing-reviewer-interaction-lora-run-002-80step",
        "domains": {"testing", "coverage", "quality"},
        "context": "Testing changes should cover the smallest changed behavior boundary and include integration coverage when wiring changes.",
        "path": "tests/test_settings.py",
        "command": "python -m pytest",
    },
}

DEFAULT_CASES = {
    "python-env-boundary": ["python-reviewer"],
    "python-settings-startup-boundary": ["python-reviewer", "testing-reviewer"],
    "react-loading-component": ["react-reviewer"],
    "react-loading-overlay-variant": ["react-reviewer"],
    "frontend-api-integrated": ["react-reviewer", "typescript-reviewer", "testing-reviewer"],
    "vue-loading-component": ["vue-reviewer"],
    "vue-async-state-boundary": ["vue-reviewer"],
    "vue-component-test-boundary": ["vue-reviewer", "testing-reviewer"],
    "typescript-api-client": ["typescript-reviewer"],
    "typescript-client-hook-boundary": ["typescript-reviewer", "react-reviewer"],
    "sql-supabase-wording": ["sql-reviewer"],
    "supabase-sql-practical-variant": ["sql-reviewer"],
    "supabase-security-integrated": ["sql-reviewer"],
    "docker-secret-handling": ["docker-ci-reviewer"],
    "docker-env-runtime-variant": ["docker-ci-reviewer"],
    "docker-deployment-integrated": ["docker-ci-reviewer"],
    "failure-mode-integrated": ["docker-ci-reviewer", "orchestration-reviewer"],
    "orchestration-correctness": ["orchestration-reviewer"],
    "orchestration-retrieval-variant": ["orchestration-reviewer"],
    "orchestration-integrated": ["orchestration-reviewer"],
    "lora-rag-boundary": ["orchestration-reviewer"],
    "lora-rag-stale-facts-variant": ["orchestration-reviewer"],
    "rag-boundary-integrated": ["orchestration-reviewer"],
    "markdown-context-integrated": ["orchestration-reviewer"],
    "package-markdown-integrated": ["orchestration-reviewer", "typescript-reviewer"],
    "clean-code-review": ["python-reviewer", "testing-reviewer"],
    "provider-boundary-review-variant": ["python-reviewer", "testing-reviewer"],
    "backend-service-integrated": ["python-reviewer", "testing-reviewer"],
    "code-review-integrated": ["python-reviewer", "react-reviewer", "typescript-reviewer", "sql-reviewer", "testing-reviewer"],
}


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as f:
        for line in f:
            if line.strip():
                records.append(json.loads(line))
    return records


def candidate_records(paths: list[Path]) -> dict[str, dict[str, Any]]:
    by_id = {}
    for path in paths:
        for record in read_jsonl(path):
            by_id[record["id"]] = record
    return by_id


def parse_adapter_override(value: str) -> tuple[str, str]:
    reviewer, sep, adapter = value.partition("=")
    if sep != "=" or not reviewer or not adapter:
        raise argparse.ArgumentTypeError("adapter overrides must use reviewer=path")
    if reviewer not in REVIEWERS:
        valid = ", ".join(sorted(REVIEWERS))
        raise argparse.ArgumentTypeError(f"unknown reviewer {reviewer!r}; valid reviewers: {valid}")
    return reviewer, adapter


def build_messages(reviewer: str, candidate: dict[str, Any], source_prompt: str | None) -> list[dict[str, str]]:
    config = REVIEWERS[reviewer]
    passed = "passed" if candidate.get("passed") else "failed"
    failures = candidate.get("failures") or []
    failure_text = "none" if not failures else "; ".join(failures)
    prompt_text = candidate.get("request") or source_prompt or f"Gate case: {candidate['id']}"
    source_model = candidate.get("source_model") or "31B code-style"
    repo_context = candidate.get("context") or config["context"]
    proposal = candidate.get("response", "").strip()
    content = f"""Language/domain: {reviewer}

Task:
Review the {source_model} candidate output for case `{candidate['id']}` and decide whether the proposed result should be approved, revised, or blocked.

Repository context:
{repo_context}

Relevant path: {config['path']}
Review focus: candidate-interaction-smoke
Expected validation command: {config['command']}

Checks/test output:
The keyword gate for this candidate {passed}. Gate failures: {failure_text}

Original user request to the candidate:
{prompt_text}

Proposed change:
File: {config['path']}
Subject: {source_model} candidate output for `{candidate['id']}`

{proposal}
"""
    return [
        {"role": "system", "content": SYSTEM_PROMPT},
        {"role": "user", "content": content},
    ]


def generate_review(tokenizer, model, messages: list[dict[str, str]], max_new_tokens: int) -> tuple[str, dict[str, Any] | None]:
    prompt = tokenizer.apply_chat_template(messages, tokenize=False, add_generation_prompt=True)
    encoded = tokenizer(prompt, return_tensors="pt").to(model.device)
    with torch.no_grad():
        output_ids = model.generate(
            **encoded,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            pad_token_id=tokenizer.pad_token_id,
        )
    generated = output_ids[0][encoded["input_ids"].shape[-1] :]
    text = tokenizer.decode(generated, skip_special_tokens=True)
    parsed, _ = extract_json(text)
    return text, parsed


def load_multi_adapter_model(
    base_model: str,
    reviewer_adapters: dict[str, str],
    qlora: bool,
):
    reviewers = list(reviewer_adapters)
    if not reviewers:
        raise ValueError("at least one reviewer adapter is required")

    start = time.perf_counter()
    print(f"Loading reviewer base once: {base_model}", flush=True)
    tokenizer, base = load_model(base_model, None, qlora=qlora)
    print(f"Loaded reviewer base in {time.perf_counter() - start:.1f}s", flush=True)

    first = reviewers[0]
    first_adapter = reviewer_adapters[first]
    start = time.perf_counter()
    print(f"Loading adapter {first}: {first_adapter}", flush=True)
    model = PeftModel.from_pretrained(base, first_adapter, adapter_name=first)
    print(f"Loaded adapter {first} in {time.perf_counter() - start:.1f}s", flush=True)

    for reviewer in reviewers[1:]:
        adapter = reviewer_adapters[reviewer]
        start = time.perf_counter()
        print(f"Loading adapter {reviewer}: {adapter}", flush=True)
        model.load_adapter(adapter, adapter_name=reviewer)
        print(f"Loaded adapter {reviewer} in {time.perf_counter() - start:.1f}s", flush=True)

    model.eval()
    return tokenizer, model


def main() -> None:
    parser = argparse.ArgumentParser(description="Run saved candidate outputs through reviewer adapters.")
    parser.add_argument("--base-model", default="google/gemma-4-E4B-it")
    parser.add_argument("--candidate", type=Path, nargs="+", required=True)
    parser.add_argument("--source-evals", type=Path, nargs="*", default=[])
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--max-new-tokens", type=int, default=256)
    parser.add_argument("--reviewer", choices=sorted(REVIEWERS), action="append", help="Reviewer(s) to run. Defaults to all routed reviewers.")
    parser.add_argument("--adapter", type=parse_adapter_override, action="append", default=[], help="Override an adapter with reviewer=path.")
    parser.add_argument("--all-reviewers-on-all-cases", action="store_true", help="Route every candidate case to every selected reviewer.")
    parser.add_argument("--dry-run", action="store_true", help="Print routed reviewers/cases without loading models.")
    parser.add_argument("--python-adapter", default=None)
    parser.add_argument("--react-adapter", default=None)
    parser.add_argument("--typescript-adapter", default=None)
    parser.add_argument("--vue-adapter", default=None)
    parser.add_argument("--sql-adapter", default=None)
    parser.add_argument("--docker-ci-adapter", default=None)
    parser.add_argument("--orchestration-adapter", default=None)
    parser.add_argument("--testing-adapter", default=None)
    parser.add_argument("--no-qlora", action="store_true")
    args = parser.parse_args()

    explicit_adapter_args = {
        "python-reviewer": args.python_adapter,
        "react-reviewer": args.react_adapter,
        "typescript-reviewer": args.typescript_adapter,
        "vue-reviewer": args.vue_adapter,
        "sql-reviewer": args.sql_adapter,
        "docker-ci-reviewer": args.docker_ci_adapter,
        "orchestration-reviewer": args.orchestration_adapter,
        "testing-reviewer": args.testing_adapter,
    }
    for reviewer, adapter in explicit_adapter_args.items():
        if adapter:
            REVIEWERS[reviewer]["adapter"] = adapter
    for reviewer, adapter in args.adapter:
        REVIEWERS[reviewer]["adapter"] = adapter

    source_prompts = {}
    for path in args.source_evals:
        for record in read_jsonl(path):
            source_prompts[record["id"]] = record.get("prompt")

    records = candidate_records(args.candidate)
    routed: dict[str, list[dict[str, Any]]] = defaultdict(list)
    selected_reviewers = set(args.reviewer or REVIEWERS.keys())
    if args.all_reviewers_on_all_cases:
        for candidate in records.values():
            for reviewer in sorted(selected_reviewers):
                routed[reviewer].append(candidate)
    else:
        for case_id, reviewers in DEFAULT_CASES.items():
            if case_id not in records:
                continue
            for reviewer in reviewers:
                if reviewer in selected_reviewers:
                    routed[reviewer].append(records[case_id])
    if not routed:
        available = ", ".join(sorted(records))
        selected = ", ".join(sorted(selected_reviewers))
        raise SystemExit(f"no candidate cases routed for reviewers [{selected}]; available candidate ids: {available}")
    if args.dry_run:
        total = 0
        for reviewer in sorted(routed):
            cases = routed[reviewer]
            total += len(cases)
            adapter = REVIEWERS[reviewer]["adapter"]
            case_ids = ", ".join(candidate["id"] for candidate in cases)
            print(f"{reviewer}: {len(cases)} case(s), adapter={adapter}")
            print(f"  cases: {case_ids}")
        print(f"total reviewer/case interactions: {total}")
        return

    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", encoding="utf-8") as out:
        reviewer_adapters = {reviewer: REVIEWERS[reviewer]["adapter"] for reviewer in routed}
        tokenizer, model = load_multi_adapter_model(args.base_model, reviewer_adapters, qlora=not args.no_qlora)
        for reviewer, cases in routed.items():
            adapter = REVIEWERS[reviewer]["adapter"]
            print(f"Activating {reviewer}: {adapter}", flush=True)
            model.set_adapter(reviewer)
            for candidate in cases:
                messages = build_messages(reviewer, candidate, source_prompts.get(candidate["id"]))
                response, parsed = generate_review(tokenizer, model, messages, args.max_new_tokens)
                verdict = None if parsed is None else parsed.get("verdict")
                result = {
                    "case_id": candidate["id"],
                    "reviewer": reviewer,
                    "reviewer_adapter": adapter,
                    "candidate_passed_gate": candidate.get("passed"),
                    "candidate_gate_failures": candidate.get("failures", []),
                    "review_json_valid": parsed is not None,
                    "review_verdict": verdict,
                    "review": parsed,
                    "raw_review_response": response,
                    "candidate_response": candidate.get("response", ""),
                }
                out.write(json.dumps(result, ensure_ascii=False) + "\n")
                out.flush()
                status = "valid" if parsed is not None else "invalid"
                print(f"{reviewer} {candidate['id']}: {status} verdict={verdict}")
        del model
        if torch.cuda.is_available():
            torch.cuda.empty_cache()


if __name__ == "__main__":
    main()

#!/usr/bin/env python
from __future__ import annotations

import argparse
import fnmatch
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from urllib.request import Request, urlopen


PROJECT_ROOT = Path(__file__).resolve().parents[1]
WORKSPACE_ROOT = PROJECT_ROOT / ".agent-workspaces"
REVIEWER_INSTRUCTIONS_DIR = PROJECT_ROOT / "reviewers"
GEMMA_BASE_URL = os.environ.get("GEMMA_BASE_URL", "http://127.0.0.1:30013")
GEMMA_MODEL = "gemma-4-31B-it-Q8_0.gguf"

REVIEWER_IDS = [
    "python-reviewer",
    "react-reviewer",
    "typescript-reviewer",
    "vue-reviewer",
    "cpp-reviewer",
    "java-reviewer",
    "sql-reviewer",
    "docker-ci-reviewer",
    "orchestration-reviewer",
    "testing-reviewer",
]
CLOUD_ONLY_REVIEWER_IDS = {"cpp-reviewer", "java-reviewer"}

CODEX_REVIEWER_IDS = [
    "codex-frontend-reviewer",
    "codex-accessibility-reviewer",
    "codex-testing-reviewer",
    "codex-deployment-reviewer",
    "codex-synthesis",
]

SKIP_DIRS = {
    ".agent-workspaces",
    ".git",
    ".next",
    ".nuxt",
    ".pytest_cache",
    ".venv",
    ".venv-spark",
    ".venv-vllm",
    "build",
    "coverage",
    "dist",
    "logs",
    "node_modules",
    "outputs",
    "target",
}
SKIP_FILE_PATTERNS = [
    "*.avif",
    "*.gif",
    "*.ico",
    "*.jpeg",
    "*.jpg",
    "*.lock",
    "*.mp4",
    "*.pdf",
    "*.png",
    "*.webm",
    "*.webp",
    "*.zip",
    "package-lock.json",
    "pnpm-lock.yaml",
    "yarn.lock",
]
REVIEW_MAX_FILES = 20
REVIEW_MAX_FILE_BYTES = 25_000
REVIEW_MAX_TOTAL_BYTES = 140_000
MAX_PARALLEL_CLOUD_REVIEWERS = 3
MAX_REVIEW_SPINS = 2
CHECK_TIMEOUT_SECONDS = 300

CODEX_SPECIALISTS = {
    "codex-frontend-reviewer": {
        "title": "frontend and UX reviewer",
        "focus": (
            "frontend behavior, state bugs, broken routes, component boundaries, responsive layout, "
            "data loading states, and user-visible regressions"
        ),
    },
    "codex-accessibility-reviewer": {
        "title": "accessibility reviewer",
        "focus": (
            "keyboard access, focus management, dialog semantics, alt text, form labels, reduced motion, "
            "contrast risks, and screen-reader behavior"
        ),
    },
    "codex-testing-reviewer": {
        "title": "testing reviewer",
        "focus": (
            "missing regression coverage, testability risks, smoke/e2e coverage, brittle tests, and the "
            "exact checks that should run before merge"
        ),
    },
    "codex-deployment-reviewer": {
        "title": "build and deployment reviewer",
        "focus": (
            "build scripts, dependency/deployment risks, oversized assets referenced by source, runtime "
            "configuration, CI gaps, and production performance risks"
        ),
    },
}

LOCAL_REVIEWER_FOCUS = {
    "python-reviewer": (
        "Python backend correctness, startup configuration, error handling, typed boundaries, filesystem "
        "helpers, provider failures, and operational clarity"
    ),
    "react-reviewer": (
        "React component behavior, hooks, loading and error UI, form state, client/server boundaries, "
        "and user-facing regressions"
    ),
    "typescript-reviewer": (
        "TypeScript API clients, response contracts, type boundaries, async state, package scripts, "
        "and frontend/backend integration risks"
    ),
    "vue-reviewer": (
        "Vue component state, script setup boundaries, scoped styles, async state, component tests, "
        "and Vue-specific UI regressions"
    ),
    "cpp-reviewer": (
        "C++ correctness, ownership and lifetime, RAII, undefined behavior, concurrency hazards, "
        "ABI/build configuration, CMake/toolchain issues, and test coverage for native code"
    ),
    "java-reviewer": (
        "Java correctness, null-safety, collection and stream usage, concurrency hazards, exception "
        "boundaries, Maven/Gradle configuration, Spring/JVM runtime risks, and test coverage"
    ),
    "sql-reviewer": (
        "Postgres and Supabase SQL, RLS, migration safety, service-role boundaries, query correctness, "
        "and data access risks"
    ),
    "docker-ci-reviewer": (
        "Dockerfiles, CI configuration, runtime secrets, build reproducibility, deployment checks, "
        "and environment variable handling"
    ),
    "orchestration-reviewer": (
        "agent orchestration, retrieval grounding, prompt boundaries, tool evidence, reviewer routing, "
        "and retry/stopping behavior"
    ),
    "testing-reviewer": (
        "unit, integration, regression, and e2e test coverage; test doubles; CI verification; and "
        "missing checks before merge"
    ),
}


class RunState:
    def __init__(self) -> None:
        self.events: list[dict[str, Any]] = []
        self.subscribers: list[queue.Queue[dict[str, Any]]] = []
        self.lock = threading.Lock()
        self.done = False

    def publish(self, event: dict[str, Any]) -> None:
        with self.lock:
            self.events.append(event)
            subscribers = list(self.subscribers)
        for subscriber in subscribers:
            subscriber.put(event)

    def subscribe(self) -> queue.Queue[dict[str, Any]]:
        subscriber: queue.Queue[dict[str, Any]] = queue.Queue()
        with self.lock:
            for event in self.events:
                subscriber.put(event)
            self.subscribers.append(subscriber)
        return subscriber

    def unsubscribe(self, subscriber: queue.Queue[dict[str, Any]]) -> None:
        with self.lock:
            if subscriber in self.subscribers:
                self.subscribers.remove(subscriber)


runs: dict[str, RunState] = {}
runs_lock = threading.Lock()


def publish(run_id: str, agent_id: str, line: str, status: str | None = None) -> None:
    with runs_lock:
        state = runs[run_id]
    event: dict[str, Any] = {"agentId": agent_id, "line": line}
    if status:
        event["status"] = status
    state.publish(event)


def publish_review(run_id: str, agent_id: str, review: dict[str, Any], status: str | None = None) -> None:
    with runs_lock:
        state = runs[run_id]
    event: dict[str, Any] = {"agentId": agent_id, "review": review}
    if status:
        event["status"] = status
    state.publish(event)


def finish(run_id: str) -> None:
    with runs_lock:
        state = runs[run_id]
    state.done = True
    state.publish({"done": True})


def safe_workspace_name(url: str) -> str:
    parsed = urlparse(url)
    base = Path(parsed.path).stem or parsed.netloc or "repo"
    return re.sub(r"[^A-Za-z0-9_.-]+", "-", base)[:80]


def prepare_repo(repo: str, run_id: str) -> Path:
    value = repo.strip()
    if not value:
        return PROJECT_ROOT

    local = Path(value).expanduser()
    if local.exists():
        return local.resolve()

    parsed = urlparse(value)
    if parsed.scheme not in {"http", "https", "ssh", "git"} and not value.startswith("git@"):
        raise ValueError("repo must be an existing local path or a git URL")

    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)
    target = WORKSPACE_ROOT / f"{safe_workspace_name(value)}-{run_id}"
    subprocess.run(
        ["git", "clone", "--depth", "1", value, str(target)],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
    )
    return target


def build_prompt(request: str, context: str) -> str:
    prompt = request.strip()
    if context.strip():
        prompt += "\n\nRepository/user supplied context:\n" + context.strip()
    return prompt


def extract_repo_url(text: str) -> str | None:
    match = re.search(r"(?:https?://|ssh://|git@)[^\s)>\]]+", text)
    if not match:
        return None
    value = match.group(0).rstrip(".,;")
    if value.startswith("git@") or value.endswith(".git") or "gitlab.com" in value or "github.com" in value:
        return value
    return None


def resolve_repo_target(repo: str, context: str) -> str:
    repo_value = repo.strip()
    context_repo = extract_repo_url(context)
    if context_repo and (not repo_value or Path(repo_value).expanduser().resolve() == PROJECT_ROOT):
        return context_repo
    return repo_value


def run_command(
    run_id: str,
    agent_id: str,
    cwd: Path,
    command: list[str],
    timeout_seconds: int = CHECK_TIMEOUT_SECONDS,
) -> tuple[int, str]:
    publish(run_id, agent_id, f"$ {' '.join(command)}", "running")
    try:
        completed = subprocess.run(
            command,
            cwd=cwd,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            timeout=timeout_seconds,
        )
    except subprocess.TimeoutExpired as exc:
        output = (exc.stdout or "") if isinstance(exc.stdout, str) else ""
        publish(run_id, agent_id, f"timeout after {timeout_seconds}s", "blocked")
        if output.strip():
            publish(run_id, agent_id, output.strip()[-4000:], "blocked")
        return 124, output
    output = completed.stdout or ""
    if output.strip():
        publish(run_id, agent_id, output.strip()[-4000:], "running" if completed.returncode == 0 else "blocked")
    publish(run_id, agent_id, f"command exited with code {completed.returncode}", "done" if completed.returncode == 0 else "blocked")
    return completed.returncode, output


def git_output(repo_path: Path, *args: str) -> str:
    completed = subprocess.run(
        ["git", *args],
        cwd=repo_path,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=False,
    )
    return completed.stdout.strip()


def package_scripts(repo_path: Path) -> dict[str, Any]:
    package_path = repo_path / "package.json"
    if not package_path.exists():
        return {}
    try:
        package = json.loads(package_path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, UnicodeDecodeError):
        return {}
    scripts = package.get("scripts")
    return scripts if isinstance(scripts, dict) else {}


def run_package_checks(run_id: str, repo_path: Path) -> bool:
    scripts = package_scripts(repo_path)
    if not scripts:
        publish(run_id, "orchestration-reviewer", "git automation: no package.json scripts to run", "running")
        return True
    checks: list[list[str]] = []
    if "test" in scripts:
        checks.append(["npm", "test"])
    if "test:e2e" in scripts:
        checks.append(["npm", "run", "test:e2e"])
    if "build" in scripts:
        checks.append(["npm", "run", "build"])
    if not checks:
        publish(run_id, "orchestration-reviewer", "git automation: no test/build scripts found", "running")
        return True
    for command in checks:
        exit_code, _output = run_command(run_id, "orchestration-reviewer", repo_path, command)
        if exit_code != 0:
            publish(run_id, "orchestration-reviewer", "git automation: stopped before commit because checks failed", "blocked")
            return False
    return True


def commit_message_from_request(request: str) -> str:
    cleaned = re.sub(r"\s+", " ", request.strip())
    if not cleaned:
        return "Apply agent generated changes"
    cleaned = cleaned.rstrip(".")
    words = cleaned.split(" ")
    short = " ".join(words[:8])
    if len(short) > 72:
        short = short[:69].rstrip() + "..."
    return short[:1].upper() + short[1:]


def auto_commit_and_push(run_id: str, repo_path: Path, request: str) -> None:
    if not (repo_path / ".git").exists():
        publish(run_id, "orchestration-reviewer", "git automation: skipped, workspace is not a git repo", "blocked")
        return
    status = git_output(repo_path, "status", "--short")
    if not status:
        publish(run_id, "orchestration-reviewer", "git automation: no changes to commit", "done")
        return
    remote = git_output(repo_path, "remote", "get-url", "origin")
    if not remote:
        publish(run_id, "orchestration-reviewer", "git automation: skipped, no origin remote", "blocked")
        return
    branch = git_output(repo_path, "branch", "--show-current") or "main"
    publish(run_id, "orchestration-reviewer", f"git automation: preparing push to {remote} ({branch})", "running")
    if not run_package_checks(run_id, repo_path):
        return
    exit_code, _output = run_command(run_id, "orchestration-reviewer", repo_path, ["git", "add", "-A"])
    if exit_code != 0:
        return
    status = git_output(repo_path, "status", "--short")
    if not status:
        publish(run_id, "orchestration-reviewer", "git automation: checks produced no committable changes", "done")
        return
    message = commit_message_from_request(request)
    exit_code, _output = run_command(run_id, "orchestration-reviewer", repo_path, ["git", "commit", "-m", message])
    if exit_code != 0:
        return
    commit_hash = git_output(repo_path, "rev-parse", "--short", "HEAD")
    publish(run_id, "orchestration-reviewer", f"git automation: committed {commit_hash}", "done")
    exit_code, _output = run_command(run_id, "orchestration-reviewer", repo_path, ["git", "push", "origin", branch], timeout_seconds=600)
    if exit_code == 0:
        publish(run_id, "orchestration-reviewer", f"git automation: pushed {commit_hash} to {branch}", "done")


def stream_codex(run_id: str, repo_path: Path, request: str, context: str) -> tuple[int, str]:
    prompt = build_prompt(request, context)
    command = [
        "codex",
        "exec",
        "--json",
        "-C",
        str(repo_path),
        "--dangerously-bypass-approvals-and-sandbox",
        prompt,
    ]
    publish(run_id, "codex", f"$ {' '.join(command[:-1])} <prompt>", "running")
    process = subprocess.Popen(
        command,
        cwd=repo_path,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
    )
    assert process.stdout is not None
    transcript = []
    for raw_line in process.stdout:
        line = raw_line.rstrip()
        if not line:
            continue
        formatted = format_codex_line(line)
        transcript.append(formatted)
        publish(run_id, "codex", formatted, "running")
    return process.wait(), "\n".join(transcript)


def stream_codex_prompt(
    run_id: str,
    agent_id: str,
    cwd: Path,
    prompt: str,
    timeout_seconds: int = 900,
) -> tuple[int, str]:
    command = [
        "codex",
        "exec",
        "--json",
        "-C",
        str(cwd),
        "--dangerously-bypass-approvals-and-sandbox",
        prompt,
    ]
    publish(run_id, agent_id, f"$ {' '.join(command[:-1])} <bounded-review-prompt>", "running")
    process = subprocess.Popen(
        command,
        cwd=cwd,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        bufsize=1,
    )
    assert process.stdout is not None
    transcript = []
    started = time.monotonic()
    for raw_line in process.stdout:
        if time.monotonic() - started > timeout_seconds:
            process.kill()
            publish(run_id, agent_id, f"timeout after {timeout_seconds}s", "blocked")
            return 124, "\n".join(transcript)
        line = raw_line.rstrip()
        if not line:
            continue
        formatted = format_codex_line(line)
        transcript.append(formatted)
        publish(run_id, agent_id, formatted, "running")
    return process.wait(), "\n".join(transcript)


def run_cloud_reviewers_parallel(
    jobs: list[tuple[str, Path, str, Path]],
    run_id: str,
) -> dict[str, tuple[int, str]]:
    if not jobs:
        return {}
    results: dict[str, tuple[int, str]] = {}
    results_lock = threading.Lock()
    job_queue: queue.Queue[tuple[str, Path, str, Path]] = queue.Queue()
    for job in jobs:
        job_queue.put(job)

    def worker() -> None:
        while True:
            try:
                agent_id, cwd, prompt, output_path = job_queue.get_nowait()
            except queue.Empty:
                return
            try:
                exit_code, transcript = stream_codex_prompt(run_id, agent_id, cwd, prompt)
                output_path.parent.mkdir(parents=True, exist_ok=True)
                output_path.write_text(transcript, encoding="utf-8")
                with results_lock:
                    results[agent_id] = (exit_code, transcript)
            finally:
                job_queue.task_done()

    worker_count = min(MAX_PARALLEL_CLOUD_REVIEWERS, len(jobs))
    publish(run_id, "orchestration-reviewer", f"running {len(jobs)} cloud reviewer(s) with max parallelism {worker_count}", "running")
    threads = [threading.Thread(target=worker, daemon=True) for _ in range(worker_count)]
    for thread in threads:
        thread.start()
    job_queue.join()
    for thread in threads:
        thread.join()
    return results


def format_codex_line(line: str) -> str:
    try:
        event = json.loads(line)
    except json.JSONDecodeError:
        return line

    event_type = event.get("type") or event.get("event") or "event"
    if "message" in event and isinstance(event["message"], str):
        return f"{event_type}: {event['message']}"
    if "content" in event and isinstance(event["content"], str):
        return f"{event_type}: {event['content']}"
    return json.dumps(event, ensure_ascii=False)


def normalize_review(review: dict[str, Any], default_verdict: str = "invalid") -> dict[str, Any]:
    verdict = str(review.get("verdict") or default_verdict).lower()
    if verdict not in {"approve", "revise", "block", "invalid"}:
        verdict = "invalid"
    findings = review.get("findings") if isinstance(review.get("findings"), list) else []
    missing_checks = review.get("missing_checks") if isinstance(review.get("missing_checks"), list) else []
    suggested_fix = review.get("suggested_fix")
    return {
        "verdict": verdict,
        "findings": [str(item) for item in findings],
        "missing_checks": [str(item) for item in missing_checks],
        "suggested_fix": str(suggested_fix) if suggested_fix else "",
    }


def review_status(verdict: str) -> str:
    return "blocked" if verdict in {"block", "invalid"} else "done"


def publish_review_summary(run_id: str, reviewer_id: str, review: dict[str, Any]) -> None:
    status = review_status(str(review.get("verdict") or "invalid"))
    publish_review(run_id, reviewer_id, review, status)
    publish(run_id, reviewer_id, f"verdict: {review['verdict']}", status)
    for finding in review.get("findings") or []:
        publish(run_id, reviewer_id, f"finding: {finding}", status)
    for check in review.get("missing_checks") or []:
        publish(run_id, reviewer_id, f"missing_check: {check}", status)
    suggested = review.get("suggested_fix")
    if suggested:
        publish(run_id, reviewer_id, f"suggested_fix: {suggested}", status)


def parse_json_object(text: str) -> dict[str, Any] | None:
    value = text.strip()
    if not value:
        return None
    try:
        parsed = json.loads(value)
    except json.JSONDecodeError:
        start = value.find("{")
        end = value.rfind("}")
        if start < 0 or end <= start:
            return None
        try:
            parsed = json.loads(value[start : end + 1])
        except json.JSONDecodeError:
            return None
    return parsed if isinstance(parsed, dict) else None


def extract_cloud_review(transcript: str, exit_code: int) -> dict[str, Any]:
    texts: list[str] = []
    for line in transcript.splitlines():
        parsed = parse_json_object(line)
        if not parsed:
            texts.append(line)
            continue
        item = parsed.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message" and isinstance(item.get("text"), str):
            texts.append(item["text"])
        if parsed.get("type") == "agent_message" and isinstance(parsed.get("text"), str):
            texts.append(parsed["text"])
        if isinstance(parsed.get("content"), str):
            texts.append(parsed["content"])
        if isinstance(parsed.get("message"), str):
            texts.append(parsed["message"])
    for text in reversed(texts):
        review = parse_json_object(text)
        if review and "verdict" in review:
            return normalize_review(review)
    return normalize_review(
        {
            "verdict": "invalid" if exit_code == 0 else "block",
            "findings": ["Reviewer exited without returning parseable review JSON."],
            "missing_checks": [],
            "suggested_fix": "Inspect the reviewer transcript for the raw response.",
        }
    )


def transcript_messages(transcript: str) -> list[str]:
    texts: list[str] = []
    for line in transcript.splitlines():
        parsed = parse_json_object(line)
        if not parsed:
            if line.strip():
                texts.append(line.strip())
            continue
        item = parsed.get("item")
        if isinstance(item, dict) and item.get("type") == "agent_message" and isinstance(item.get("text"), str):
            texts.append(item["text"])
        elif parsed.get("type") == "agent_message" and isinstance(parsed.get("text"), str):
            texts.append(parsed["text"])
        elif isinstance(parsed.get("content"), str):
            texts.append(parsed["content"])
        elif isinstance(parsed.get("message"), str):
            texts.append(parsed["message"])
    return texts


def extract_repo_review_summary(transcript: str, exit_code: int) -> dict[str, Any]:
    messages = transcript_messages(transcript)
    text = messages[-1] if messages else transcript[-4000:]
    findings: list[str] = []
    missing_checks: list[str] = []
    section = ""
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        heading = line.strip("*# ").lower()
        if heading.startswith("findings"):
            section = "findings"
            continue
        if heading.startswith("missing checks"):
            section = "missing_checks"
            continue
        if heading.startswith("additional context"):
            section = ""
            continue
        cleaned = re.sub(r"^\d+\.\s+", "", line)
        cleaned = re.sub(r"^[-*]\s+", "", cleaned).strip()
        if section == "findings" and cleaned:
            findings.append(cleaned[:500])
        elif section == "missing_checks" and cleaned:
            missing_checks.append(cleaned[:300])
    if not findings and text.strip():
        findings = [text.strip().splitlines()[0][:500]]
    verdict = "block" if exit_code != 0 else ("revise" if findings else "approve")
    return normalize_review(
        {
            "verdict": verdict,
            "findings": findings[:8],
            "missing_checks": missing_checks[:8],
            "suggested_fix": "Open the reviewer pane for the full repo-review transcript.",
        }
    )


def reviews_need_revision(reviews: list[dict[str, Any]]) -> bool:
    return any(review.get("verdict") in {"revise", "block", "invalid"} for review in reviews)


def build_revision_prompt(request: str, context: str, reviews: dict[str, dict[str, Any]]) -> str:
    review_text = json.dumps(reviews, indent=2, ensure_ascii=False)
    return f"""
The first coding pass is complete. Apply the reviewer feedback below in this repository.

Original user request:
{request.strip()}

Additional context:
{context.strip() or '(none)'}

Reviewer verdicts and findings:
{review_text}

Make the minimal code, test, and documentation changes needed to address every `revise`, `block`, or `invalid` verdict. Do not rewrite unrelated code.

Treat reviewer requested check strength literally:
- If a reviewer asks for a real browser smoke/e2e test, add a real browser runner such as Playwright or an equivalent browser automation setup. Do not rename jsdom/unit tests as e2e.
- If a reviewer asks for CI coverage, wire the actual required command into CI.
- If a reviewer asks for a regression test, add a focused test for that exact failure mode.

When finished, run the relevant checks available in the repo and summarize what changed plus any checks that could not run.
""".strip()


def stream_gemma(run_id: str, repo_path: Path, request: str, context: str) -> tuple[int, str]:
    prompt = build_prompt(request, context)
    chat_url = f"{GEMMA_BASE_URL}/v1/chat/completions"
    publish(run_id, "assistant-31b", f"$ POST {chat_url}", "running")
    publish(run_id, "assistant-31b", "server_mode: llama.cpp warm 31B; no coding-trained MTP assistant", "running")
    publish(run_id, "assistant-31b", f"model: {GEMMA_MODEL}", "running")
    publish(run_id, "assistant-31b", f"repo: {repo_path}", "running")

    payload = {
        "model": GEMMA_MODEL,
        "messages": [
            {
                "role": "system",
                "content": (
                    "You are the 31B coding assistant for this code-assistant workflow. "
                    "Use the supplied repository context and produce concrete implementation output. "
                    "Be concise enough for terminal streaming."
                ),
            },
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
        "max_tokens": 1200,
        "stream": True,
    }
    http_request = Request(
        chat_url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    buffer = ""
    transcript = []
    with urlopen(http_request, timeout=600) as response:
        for raw_line in response:
            line = raw_line.decode("utf-8", errors="replace").strip()
            if not line or not line.startswith("data: "):
                continue
            data = line.removeprefix("data: ").strip()
            if data == "[DONE]":
                break
            try:
                chunk = json.loads(data)
            except json.JSONDecodeError:
                continue
            choices = chunk.get("choices") or []
            if not choices:
                continue
            delta = choices[0].get("delta") or {}
            text = delta.get("content") or delta.get("reasoning_content") or ""
            if not text:
                continue
            buffer += text
            if len(buffer) >= 100 or "\n" in buffer:
                text = buffer.rstrip()
                transcript.append(text)
                publish(run_id, "assistant-31b", text, "running")
                buffer = ""
    if buffer:
        text = buffer.rstrip()
        transcript.append(text)
        publish(run_id, "assistant-31b", text, "running")
    return 0, "\n".join(transcript)


def run_reviewers(
    run_id: str,
    repo_path: Path,
    candidate_response: str,
    source_model: str,
    request: str,
    context: str,
    reviewer_modes: dict[str, str] | None = None,
    enabled_reviewer_ids: list[str] | None = None,
) -> dict[str, dict[str, Any]]:
    run_dir = PROJECT_ROOT / "logs" / "ui-runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=True)
    candidate_path = run_dir / "candidate.jsonl"
    review_path = run_dir / "reviewer-interaction.jsonl"
    candidate = {
        "id": f"ui-{run_id}",
        "source_model": source_model,
        "request": request,
        "context": context,
        "passed": True,
        "failures": [],
        "response": candidate_response or "No candidate output captured.",
    }
    candidate_path.write_text(json.dumps(candidate, ensure_ascii=False) + "\n", encoding="utf-8")
    reviews: dict[str, dict[str, Any]] = {}

    reviewer_modes = reviewer_modes or {}
    selected_reviewers = [
        reviewer_id
        for reviewer_id in REVIEWER_IDS
        if enabled_reviewer_ids is None or reviewer_id in enabled_reviewer_ids
    ]
    local_reviewers = [
        reviewer_id
        for reviewer_id in selected_reviewers
        if reviewer_id not in CLOUD_ONLY_REVIEWER_IDS and reviewer_modes.get(reviewer_id, "local") != "cloud"
    ]
    cloud_reviewers = [
        reviewer_id
        for reviewer_id in selected_reviewers
        if reviewer_id in CLOUD_ONLY_REVIEWER_IDS or reviewer_modes.get(reviewer_id, "local") == "cloud"
    ]

    for reviewer_id in local_reviewers:
        publish(run_id, reviewer_id, "$ queued local reviewer adapter", "queued")
        publish(run_id, reviewer_id, "waiting for shared reviewer base and adapter load", "queued")
    for reviewer_id in cloud_reviewers:
        publish(run_id, reviewer_id, "$ queued Codex cloud reviewer", "queued")
        publish(run_id, reviewer_id, "waiting for bounded candidate review prompt", "queued")

    python = PROJECT_ROOT / ".venv-spark" / "bin" / "python"
    if not python.exists():
        python = Path(sys.executable)
    exit_code = 0
    if local_reviewers:
        command = [
            str(python),
            "scripts/smoke_candidate_reviewer_interaction.py",
            "--candidate",
            str(candidate_path),
            "--out",
            str(review_path),
            "--all-reviewers-on-all-cases",
            "--max-new-tokens",
            "256",
        ]
        for reviewer_id in local_reviewers:
            command.extend(["--reviewer", reviewer_id])
        publish(run_id, "orchestration-reviewer", f"$ {' '.join(command)}", "running")
        publish(
            run_id,
            "orchestration-reviewer",
            "loading gemma-4-E4B reviewer base once, then activating selected LoRA adapters",
            "running",
        )
        process = subprocess.Popen(
            command,
            cwd=PROJECT_ROOT,
            text=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            bufsize=1,
        )
        assert process.stdout is not None
        for raw_line in process.stdout:
            line = raw_line.rstrip()
            if not line:
                continue
            reviewer = line.split(" ", 1)[0]
            target = reviewer if reviewer in REVIEWER_IDS else "orchestration-reviewer"
            publish(run_id, target, line, "running")

        exit_code = process.wait()
    else:
        publish(run_id, "orchestration-reviewer", "all reviewers are set to cloud; skipped local adapter load", "done")
    seen_reviewers = set()
    if review_path.exists():
        for record in read_jsonl(review_path):
            reviewer = record.get("reviewer")
            if reviewer not in REVIEWER_IDS:
                continue
            seen_reviewers.add(reviewer)
            review = record.get("review") or {}
            review = normalize_review(review, str(record.get("review_verdict") or "invalid"))
            reviews[reviewer] = review
            publish_review_summary(run_id, reviewer, review)
            if not record.get("review_json_valid"):
                publish(run_id, reviewer, f"raw_response: {record.get('raw_review_response', '')}", "blocked")
        for reviewer_id in local_reviewers:
            if reviewer_id not in seen_reviewers:
                review = normalize_review(
                    {
                        "verdict": "invalid",
                        "findings": ["No review record was produced."],
                        "missing_checks": [],
                        "suggested_fix": "Rerun this reviewer or inspect the local reviewer subprocess output.",
                    }
                )
                reviews[reviewer_id] = review
                publish_review_summary(run_id, reviewer_id, review)
    else:
        for reviewer_id in local_reviewers:
            review = normalize_review(
                {
                    "verdict": "invalid",
                    "findings": ["Review output file was not created."],
                    "missing_checks": [],
                    "suggested_fix": "Rerun local reviewers after checking adapter startup logs.",
                }
            )
            reviews[reviewer_id] = review
            publish_review_summary(run_id, reviewer_id, review)

    publish(run_id, "orchestration-reviewer", f"reviewer subprocess exited with code {exit_code}", "done" if exit_code == 0 else "blocked")

    cloud_jobs = []
    for reviewer_id in cloud_reviewers:
        prompt = codex_candidate_reviewer_prompt(
            reviewer_id,
            source_model,
            request,
            context,
            candidate_response,
        )
        output_path = run_dir / f"{reviewer_id}-cloud.md"
        cloud_jobs.append((reviewer_id, repo_path, prompt, output_path))
    for reviewer_id, (cloud_code, transcript) in run_cloud_reviewers_parallel(cloud_jobs, run_id).items():
        review = extract_cloud_review(transcript, cloud_code)
        reviews[reviewer_id] = review
        publish_review_summary(run_id, reviewer_id, review)
        status = "done" if cloud_code == 0 else "blocked"
        publish(run_id, reviewer_id, f"codex cloud reviewer exited with code {cloud_code}", status)
    return reviews


def codex_candidate_reviewer_prompt(
    reviewer_id: str,
    source_model: str,
    request: str,
    context: str,
    candidate_response: str,
) -> str:
    focus = LOCAL_REVIEWER_FOCUS[reviewer_id]
    instructions = reviewer_instructions(reviewer_id)
    clipped_candidate = candidate_response[-40_000:]
    clipped_context = context[-20_000:]
    return f"""
You are the cloud Codex version of `{reviewer_id}`.

Review the candidate output below. Do not modify files. Do not run dependency installs. Only inspect the repository if needed for verification.

Reviewer instructions:
{instructions}

Review focus:
{focus}

Source model:
{source_model}

Original user request:
{request.strip()}

Additional context:
{clipped_context.strip() or '(none)'}

Candidate output:
{clipped_candidate.strip() or '(empty)'}

Return JSON only with this shape:
{{
  "verdict": "approve" | "revise" | "block",
  "findings": ["file:line concrete issue", "..."],
  "missing_checks": ["command or manual check", "..."],
  "suggested_fix": "concise recommendation"
}}

If the candidate is outside this reviewer domain, approve with a missing_check only when relevant. Do not invent files or line references.
""".strip()


def reviewer_instructions(reviewer_id: str) -> str:
    path = REVIEWER_INSTRUCTIONS_DIR / f"{reviewer_id}.md"
    if not path.exists():
        return "(no reviewer instruction file found; use the inline review focus)"
    return path.read_text(encoding="utf-8").strip()


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    records = []
    with path.open("r", encoding="utf-8") as file:
        for line in file:
            if line.strip():
                records.append(json.loads(line))
    return records


def should_skip_path(path: Path) -> bool:
    parts = set(path.parts)
    if parts & SKIP_DIRS:
        return True
    name = path.name
    return any(fnmatch.fnmatch(name, pattern) for pattern in SKIP_FILE_PATTERNS)


def repo_files(repo_path: Path) -> list[Path]:
    files = []
    for path in repo_path.rglob("*"):
        if not path.is_file():
            continue
        rel = path.relative_to(repo_path)
        if should_skip_path(rel):
            continue
        files.append(rel)
    return sorted(files, key=lambda item: str(item))


def file_score(path: Path) -> int:
    value = str(path)
    name = path.name
    score = 0
    if name in {
        "package.json",
        "pyproject.toml",
        "next.config.ts",
        "vite.config.ts",
        "tsconfig.json",
        "Dockerfile",
        "docker-compose.yml",
        ".gitlab-ci.yml",
    }:
        score += 100
    if re.search(r"(^|/)(app|pages|src|components|routes|api|server|lib|tests?)(/|$)", value):
        score += 60
    if name.lower() in {"readme.md", "agents.md"}:
        score += 35
    if path.suffix in {
        ".c",
        ".cc",
        ".cpp",
        ".css",
        ".h",
        ".hpp",
        ".java",
        ".js",
        ".json",
        ".jsx",
        ".kt",
        ".md",
        ".py",
        ".ts",
        ".tsx",
        ".vue",
        ".yaml",
        ".yml",
    }:
        score += 20
    if "test" in value.lower() or "spec" in value.lower():
        score += 25
    if any(segment in value.lower() for segment in ("privacy", "terms", "layout", "page", "project", "portfolio")):
        score += 15
    depth = len(path.parts)
    score -= max(0, depth - 3) * 3
    return score


def build_repo_inventory(repo_path: Path) -> dict[str, Any]:
    files = repo_files(repo_path)
    selected = []
    total_bytes = 0
    for rel in sorted(files, key=lambda item: (-file_score(item), str(item))):
        size = (repo_path / rel).stat().st_size
        if size > REVIEW_MAX_FILE_BYTES:
            continue
        if total_bytes + size > REVIEW_MAX_TOTAL_BYTES:
            continue
        selected.append(rel)
        total_bytes += size
        if len(selected) >= REVIEW_MAX_FILES:
            break

    package_scripts: dict[str, Any] = {}
    package_path = repo_path / "package.json"
    if package_path.exists() and package_path.stat().st_size <= REVIEW_MAX_FILE_BYTES:
        try:
            package_scripts = json.loads(package_path.read_text(encoding="utf-8")).get("scripts", {})
        except (json.JSONDecodeError, UnicodeDecodeError):
            package_scripts = {}

    return {
        "file_count": len(files),
        "selected_files": [str(path) for path in selected],
        "selected_bytes": total_bytes,
        "package_scripts": package_scripts,
        "top_level_files": [str(path) for path in files if len(path.parts) == 1][:50],
    }


def create_review_bundle(repo_path: Path, run_id: str) -> tuple[Path, dict[str, Any]]:
    run_dir = PROJECT_ROOT / "logs" / "ui-runs" / run_id
    bundle = run_dir / "review-bundle"
    if bundle.exists():
        shutil.rmtree(bundle)
    bundle.mkdir(parents=True, exist_ok=True)

    inventory = build_repo_inventory(repo_path)
    for value in inventory["selected_files"]:
        source = repo_path / value
        target = bundle / value
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source, target)

    map_text = [
        "# Repo Review Bundle",
        "",
        f"Original repo: {repo_path}",
        f"Indexed files: {inventory['file_count']}",
        f"Selected files: {len(inventory['selected_files'])}",
        f"Selected bytes: {inventory['selected_bytes']}",
        "",
        "## Package Scripts",
        json.dumps(inventory["package_scripts"], indent=2, sort_keys=True),
        "",
        "## Selected Files",
        *[f"- {path}" for path in inventory["selected_files"]],
        "",
        "## Top-Level Files",
        *[f"- {path}" for path in inventory["top_level_files"]],
    ]
    (bundle / "REPO_MAP.md").write_text("\n".join(map_text) + "\n", encoding="utf-8")
    return bundle, inventory


def codex_reviewer_prompt(reviewer_id: str, request: str, context: str, inventory: dict[str, Any]) -> str:
    specialist = CODEX_SPECIALISTS[reviewer_id]
    return f"""
You are the {specialist['title']} for a staged repository review.

Review only the files present in this bounded review bundle. Do not modify files. Do not run dependency installs.
Focus: {specialist['focus']}.

User request:
{request.strip()}

Additional context:
{context.strip() or '(none)'}

Bundle limits:
- Original repo indexed files: {inventory['file_count']}
- Selected files in this pass: {len(inventory['selected_files'])}
- Selected bytes in this pass: {inventory['selected_bytes']}

Return findings first, ordered by severity. Each finding must include:
- severity: block/high/medium/low
- file path and line reference where possible
- why it matters
- reproduction or verification step
- recommended fix

If the bundle is insufficient for a claim, put it under "Additional context requests" and request up to 5 exact file paths. Do not speculate.
""".strip()


def codex_synthesis_prompt(request: str, context: str, inventory: dict[str, Any], reviewer_outputs: dict[str, str]) -> str:
    reviews = "\n\n".join(
        f"## {reviewer_id}\n{output[-12_000:] or '(no output)'}"
        for reviewer_id, output in reviewer_outputs.items()
    )
    return f"""
You are the final senior reviewer synthesizing staged specialist reviews.

Do not modify files. Use only REPO_MAP.md, the selected files in this bundle, and the specialist outputs below.

User request:
{request.strip()}

Additional context:
{context.strip() or '(none)'}

Bundle summary:
- Original repo indexed files: {inventory['file_count']}
- Selected files: {len(inventory['selected_files'])}
- Selected bytes: {inventory['selected_bytes']}

Specialist outputs:
{reviews}

Produce a concise final review:
1. Findings first, deduped and ranked by severity.
2. Include file paths and line references where available.
3. Include reproduction/verification steps.
4. Include missing checks.
5. Include "Additional context needed" only for claims that cannot be verified from this staged bundle.
""".strip()


def run_staged_repo_review(run_id: str, payload: dict[str, Any], repo_path: Path) -> None:
    request = str(payload.get("request") or "")
    context = str(payload.get("context") or "")
    publish(run_id, "codex", "staged repo-review mode: inventory -> bounded bundle -> Codex specialists -> synthesis", "running")
    bundle, inventory = create_review_bundle(repo_path, run_id)
    publish(run_id, "codex", f"original repo: {repo_path}", "running")
    publish(run_id, "codex", f"review bundle: {bundle}", "running")
    publish(run_id, "codex", f"selected {len(inventory['selected_files'])}/{inventory['file_count']} files, {inventory['selected_bytes']} bytes", "running")
    for path in inventory["selected_files"]:
        publish(run_id, "codex", f"bundle_file: {path}", "running")

    cloud_jobs = []
    output_paths: dict[str, Path] = {}
    for reviewer_id in CODEX_SPECIALISTS:
        prompt = codex_reviewer_prompt(reviewer_id, request, context, inventory)
        output_path = PROJECT_ROOT / "logs" / "ui-runs" / run_id / f"{reviewer_id}.md"
        output_paths[reviewer_id] = output_path
        cloud_jobs.append((reviewer_id, bundle, prompt, output_path))

    cloud_results = run_cloud_reviewers_parallel(cloud_jobs, run_id)
    reviewer_outputs: dict[str, str] = {}
    for reviewer_id in CODEX_SPECIALISTS:
        exit_code, transcript = cloud_results.get(reviewer_id, (1, ""))
        reviewer_outputs[reviewer_id] = transcript
        publish_review_summary(run_id, reviewer_id, extract_repo_review_summary(transcript, exit_code))
        status = "done" if exit_code == 0 else "blocked"
        publish(run_id, reviewer_id, f"codex reviewer exited with code {exit_code}", status)

    synthesis_prompt = codex_synthesis_prompt(request, context, inventory, reviewer_outputs)
    exit_code, transcript = stream_codex_prompt(run_id, "codex-synthesis", bundle, synthesis_prompt)
    publish_review_summary(run_id, "codex-synthesis", extract_repo_review_summary(transcript, exit_code))
    status = "done" if exit_code == 0 else "blocked"
    publish(run_id, "codex-synthesis", f"codex synthesis exited with code {exit_code}", status)
    output_path = PROJECT_ROOT / "logs" / "ui-runs" / run_id / "codex-synthesis.md"
    output_path.write_text(transcript, encoding="utf-8")


def run_job(run_id: str, payload: dict[str, Any]) -> None:
    selected_model = payload.get("model") or "codex"
    agent_id = "codex" if selected_model == "codex" else "assistant-31b"
    try:
        repo_target = resolve_repo_target(
            str(payload.get("repo") or ""),
            str(payload.get("context") or ""),
        )
        repo_path = prepare_repo(repo_target, run_id)
        publish(run_id, agent_id, f"repo: {repo_path}", "running")
        if payload.get("mode") == "repo-review":
            run_staged_repo_review(run_id, payload, repo_path)
            return
        if selected_model == "codex":
            exit_code, transcript = stream_codex(
                run_id,
                repo_path,
                str(payload.get("request") or ""),
                str(payload.get("context") or ""),
            )
        else:
            exit_code, transcript = stream_gemma(
                run_id,
                repo_path,
                str(payload.get("request") or ""),
                str(payload.get("context") or ""),
            )
        status = "done" if exit_code == 0 else "blocked"
        publish(run_id, agent_id, f"process exited with code {exit_code}", status)
        request = str(payload.get("request") or "")
        context = str(payload.get("context") or "")
        reviewer_modes = payload.get("reviewerModes") if isinstance(payload.get("reviewerModes"), dict) else None
        enabled_reviewer_ids = (
            [str(value) for value in payload.get("enabledReviewerIds")]
            if isinstance(payload.get("enabledReviewerIds"), list)
            else None
        )
        source_model = "Codex" if selected_model == "codex" else "Gemma 4 31B"
        for review_spin in range(1, MAX_REVIEW_SPINS + 1):
            publish(run_id, "orchestration-reviewer", f"review spin {review_spin}/{MAX_REVIEW_SPINS}", "running")
            reviews = run_reviewers(
                run_id,
                repo_path,
                transcript,
                source_model,
                request,
                context,
                reviewer_modes,
                enabled_reviewer_ids,
            )
            failing_reviews = {
                reviewer_id: review
                for reviewer_id, review in reviews.items()
                if review.get("verdict") in {"revise", "block", "invalid"}
            }
            if not failing_reviews:
                publish(run_id, "orchestration-reviewer", f"review spin {review_spin} clean", "done")
                break
            if selected_model != "codex":
                publish(run_id, "orchestration-reviewer", "review fixes require Codex primary model", "blocked")
                break
            if review_spin >= MAX_REVIEW_SPINS:
                publish(
                    run_id,
                    "orchestration-reviewer",
                    f"stopped after {MAX_REVIEW_SPINS} review spins with {len(failing_reviews)} reviewer(s) still requesting changes",
                    "blocked",
                )
                break
            publish(
                run_id,
                "codex",
                f"injecting review spin {review_spin} verdicts back to coder for revision pass",
                "queued",
            )
            revision_prompt = build_revision_prompt(
                request,
                context,
                failing_reviews,
            )
            revision_code, revision_transcript = stream_codex_prompt(
                run_id,
                "codex",
                repo_path,
                revision_prompt,
            )
            publish(
                run_id,
                "codex",
                f"revision pass exited with code {revision_code}",
                "done" if revision_code == 0 else "blocked",
            )
            transcript = revision_transcript or transcript
            source_model = f"Codex revision spin {review_spin}"
            if revision_code != 0:
                break
        auto_commit_and_push(run_id, repo_path, request)
    except Exception as exc:
        publish(run_id, agent_id, f"error: {exc}", "blocked")
    finally:
        finish(run_id)


class Handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self) -> None:
        self.send_response(204)
        self.send_cors_headers()
        self.end_headers()

    def do_POST(self) -> None:
        if self.path != "/api/runs":
            self.send_error(404)
            return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length) or b"{}")
        run_id = uuid.uuid4().hex[:12]
        with runs_lock:
            runs[run_id] = RunState()
        threading.Thread(target=run_job, args=(run_id, payload), daemon=True).start()
        self.send_json({"runId": run_id})

    def do_GET(self) -> None:
        match = re.fullmatch(r"/api/runs/([A-Za-z0-9]+)/events", self.path)
        if not match:
            self.send_error(404)
            return
        run_id = match.group(1)
        with runs_lock:
            state = runs.get(run_id)
        if state is None:
            self.send_error(404)
            return

        subscriber = state.subscribe()
        self.send_response(200)
        self.send_cors_headers()
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        try:
            while True:
                event = subscriber.get()
                self.wfile.write(f"data: {json.dumps(event)}\n\n".encode("utf-8"))
                self.wfile.flush()
                if event.get("done"):
                    break
        finally:
            state.unsubscribe(subscriber)

    def send_json(self, value: dict[str, Any]) -> None:
        body = json.dumps(value).encode("utf-8")
        self.send_response(200)
        self.send_cors_headers()
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def send_cors_headers(self) -> None:
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")

    def log_message(self, format: str, *args: Any) -> None:
        return


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8787)
    args = parser.parse_args()
    if shutil.which("codex") is None:
        raise RuntimeError("codex CLI was not found on PATH")
    server = ThreadingHTTPServer((args.host, args.port), Handler)
    print(f"agent console server listening on http://{args.host}:{args.port}", flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()

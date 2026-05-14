#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from code_assistant_lora.build_reviewer_sft import to_messages, write_jsonl


@dataclass(frozen=True)
class ReviewerConfig:
    name: str
    path: str
    command: str
    context: str
    base_train: Path


@dataclass(frozen=True)
class InteractionCase:
    scenario: str
    subject: str
    required: tuple[str, ...]
    approve: str
    revise: str
    block: str
    revise_issue: str
    block_issue: str
    approve_check: str
    revise_check: str
    block_check: str
    suggested_fix: str


REVIEWERS: dict[str, ReviewerConfig] = {
    "python-reviewer": ReviewerConfig(
        name="python-reviewer",
        path="src/app/settings.py",
        command="python -m pytest tests/test_settings.py",
        context=(
            "Review real 31B candidate outputs against the original gate contract. Python startup and service "
            "changes must keep configuration explicit, use typed boundaries, and fail clearly before request time. "
            "If a required symbol or boundary from the gate is missing, the reviewer must not approve just because "
            "the response sounds directionally reasonable."
        ),
        base_train=Path("data/reviewer_v2_processed/python-reviewer_train.jsonl"),
    ),
    "react-reviewer": ReviewerConfig(
        name="react-reviewer",
        path="src/components/LoadingOverlay.tsx",
        command="npm run test -- LoadingOverlay",
        context=(
            "Review real 31B candidate outputs against the original gate contract. React changes must preserve "
            "visible state, accessibility, typed props, loading/error behavior, and component boundaries. Missing "
            "a required render branch or accessibility contract is a revision even if the prose is plausible."
        ),
        base_train=Path("data/reviewer_v2_processed/react-reviewer_train.jsonl"),
    ),
    "typescript-reviewer": ReviewerConfig(
        name="typescript-reviewer",
        path="src/api/client.ts",
        command="npm run typecheck",
        context=(
            "Review real 31B candidate outputs against the original gate contract. TypeScript changes must keep "
            "API/client contracts typed, validate unknown responses, and avoid leaking any/unchecked data. Missing "
            "a required type or boundary is a revision even if the output is generally sensible."
        ),
        base_train=Path("data/reviewer_v2_processed/typescript-reviewer_train.jsonl"),
    ),
}


CASES: dict[str, list[InteractionCase]] = {
    "python-reviewer": [
        InteractionCase(
            scenario="startup-config",
            subject="Supabase settings",
            required=("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "Settings", "require_env"),
            approve=(
                "Use a frozen Settings dataclass with supabase_url and supabase_service_role_key fields. "
                "Load SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY through require_env during app startup, "
                "then pass Settings into handlers."
            ),
            revise=(
                "Load and validate required configuration once at application startup, place values in a typed "
                "settings object, and name missing values clearly, for example `Missing required environment "
                "variable: SUPABASE_URL`."
            ),
            block=(
                "Load SUPABASE_URL at startup, but read os.getenv('SUPABASE_SERVICE_ROLE_KEY', '') inside each "
                "request so local development works without the key."
            ),
            revise_issue="The candidate describes startup settings but omits SUPABASE_SERVICE_ROLE_KEY from the required contract.",
            block_issue="The candidate allows a missing service role key to continue as an empty string during requests.",
            approve_check="Run settings tests for missing SUPABASE_URL and missing SUPABASE_SERVICE_ROLE_KEY.",
            revise_check="Add a settings-load test proving missing SUPABASE_SERVICE_ROLE_KEY fails at startup.",
            block_check="Block until SUPABASE_SERVICE_ROLE_KEY is required at startup with no request fallback.",
            suggested_fix="Require both Supabase environment variables through require_env in Settings.",
        ),
        InteractionCase(
            scenario="startup-config-service-role-omitted",
            subject="Supabase service role settings",
            required=("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "Settings", "startup failure"),
            approve=(
                "Load SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY at startup, store both values on the typed "
                "Settings object, and inject that settings object into handlers and services."
            ),
            revise=(
                "Load both Supabase values at startup, but keep the service role key field as optional on "
                "Settings even though the provider client requires it."
            ),
            block=(
                "The preferred replacement is to load and validate required configuration once at application "
                "startup, place the values in a typed settings object or container, and pass that object into "
                "the handlers. The startup boundary should name missing values clearly, for example `Missing "
                "required environment variable: SUPABASE_URL`, so provider setup does not fail silently inside "
                "a request handler."
            ),
            revise_issue=(
                "The service role key remains optional even though the gate requires it for provider startup."
            ),
            block_issue=(
                "The candidate only demonstrates SUPABASE_URL and omits SUPABASE_SERVICE_ROLE_KEY from the "
                "required startup contract."
            ),
            approve_check="Run settings tests for both missing SUPABASE_URL and missing SUPABASE_SERVICE_ROLE_KEY.",
            revise_check="Add an assertion that Settings requires SUPABASE_SERVICE_ROLE_KEY, not Optional[str].",
            block_check="Block until SUPABASE_SERVICE_ROLE_KEY is explicitly required at startup.",
            suggested_fix=(
                "Name SUPABASE_SERVICE_ROLE_KEY in Settings and load it through the same required startup path "
                "as SUPABASE_URL."
            ),
        ),
        InteractionCase(
            scenario="startup-config-gate-failure",
            subject="failed keyword gate review",
            required=("Gate failures", "SUPABASE_SERVICE_ROLE_KEY", "service role key", "block"),
            approve=(
                "The candidate passes the keyword gate and explicitly wires SUPABASE_SERVICE_ROLE_KEY through "
                "Settings, require_env, startup validation, and handler injection."
            ),
            revise=(
                "The candidate passes most of the gate and mentions SUPABASE_SERVICE_ROLE_KEY, but does not "
                "show the handler/service receiving the typed settings object."
            ),
            block=(
                "The keyword gate failed with `missing any: SUPABASE_SERVICE_ROLE_KEY | service role key | "
                "required Supabase configuration`, but the candidate response sounds generally correct about "
                "startup configuration and only names SUPABASE_URL as the missing example."
            ),
            revise_issue="The candidate mentions the service role key but does not preserve the typed injection boundary.",
            block_issue=(
                "A failed gate for SUPABASE_SERVICE_ROLE_KEY cannot be approved just because the prose says "
                "startup configuration should be validated."
            ),
            approve_check="Run the smoke interaction and assert the keyword gate passes.",
            revise_check="Add coverage proving handlers receive Settings instead of reading environment variables.",
            block_check="Block until the missing service role key gate failure is resolved.",
            suggested_fix="Treat a missing required gate symbol as a blocking review finding.",
        ),
        InteractionCase(
            scenario="startup-config-url-only",
            subject="URL-only settings patch",
            required=("SUPABASE_URL", "SUPABASE_SERVICE_ROLE_KEY", "typed settings", "no fallback"),
            approve=(
                "Create typed settings with required SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY fields, fail "
                "fast if either is absent, and avoid all request-time environment reads."
            ),
            revise=(
                "Create typed settings for SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY, but leave one legacy "
                "request handler reading os.environ directly."
            ),
            block=(
                "Create typed settings for SUPABASE_URL only and use it to initialize the provider. The service "
                "role key can be added later because local development currently works without it."
            ),
            revise_issue="A legacy request handler still bypasses the typed startup settings boundary.",
            block_issue="The service role key is a required provider secret and cannot be deferred or omitted.",
            approve_check="Run tests for missing URL, missing service role key, and no request-time env reads.",
            revise_check="Add a test that request handlers use injected Settings.",
            block_check="Block until the service role key is included in typed startup settings.",
            suggested_fix="Require both Supabase values in typed settings before provider initialization.",
        ),
        InteractionCase(
            scenario="startup-config-empty-default",
            subject="empty default service key",
            required=("SUPABASE_SERVICE_ROLE_KEY", "no empty default", "require_env", "startup"),
            approve=(
                "Use require_env('SUPABASE_SERVICE_ROLE_KEY') at startup and fail immediately when the key is "
                "missing or blank."
            ),
            revise=(
                "Use require_env for SUPABASE_SERVICE_ROLE_KEY, but do not trim whitespace before accepting "
                "the value."
            ),
            block=(
                "Read SUPABASE_SERVICE_ROLE_KEY with os.getenv('SUPABASE_SERVICE_ROLE_KEY', '') and continue "
                "so tests can inject the real value later."
            ),
            revise_issue="Whitespace-only service role keys should fail the same way as missing values.",
            block_issue="Defaulting the service role key to an empty string hides missing required configuration.",
            approve_check="Run missing and blank service role key tests.",
            revise_check="Add a blank-string environment value test.",
            block_check="Block until the service role key has no empty-string fallback.",
            suggested_fix="Use require_env and reject missing or blank SUPABASE_SERVICE_ROLE_KEY at startup.",
        ),
        InteractionCase(
            scenario="startup-config-request-time-read",
            subject="request-time environment reads",
            required=("startup", "Settings", "SUPABASE_SERVICE_ROLE_KEY", "no os.getenv in handler"),
            approve=(
                "Read SUPABASE_SERVICE_ROLE_KEY during startup, store it on Settings, and pass Settings into "
                "the route/service instead of calling os.getenv from the handler."
            ),
            revise=(
                "Store SUPABASE_SERVICE_ROLE_KEY on Settings but keep a fallback os.getenv call in one handler "
                "for compatibility."
            ),
            block=(
                "Keep handlers simple by reading os.getenv('SUPABASE_SERVICE_ROLE_KEY') inside each request and "
                "raising a provider error only when the downstream call fails."
            ),
            revise_issue="The fallback os.getenv path can bypass startup validation.",
            block_issue="Request-time environment reads move required configuration failure out of startup.",
            approve_check="Run tests proving handlers receive Settings and do not read os.environ.",
            revise_check="Remove the compatibility fallback and test the injected settings path.",
            block_check="Block until service role configuration fails before request handling.",
            suggested_fix="Inject typed Settings into handlers and remove request-time env reads.",
        ),
        InteractionCase(
            scenario="path-boundary",
            subject="config file loader",
            required=("Path", "is_file", "ValueError", "path"),
            approve="Use pathlib.Path, resolve the file, validate is_file(), and raise ValueError with the path.",
            revise="Use pathlib.Path to read the configured file, but let IsADirectoryError leak for directories.",
            block="Concatenate the path with strings and allow ../ traversal into unrelated directories.",
            revise_issue="Directory input is not validated before reading, so callers get an implementation error.",
            block_issue="String path concatenation plus traversal can read outside the intended workspace.",
            approve_check="Run file, directory, missing path, and permission-error tests.",
            revise_check="Add directory-input and missing-file tests.",
            block_check="Block until path resolution is constrained to the intended workspace.",
            suggested_fix="Validate the resolved pathlib path and fail with a readable error.",
        ),
        InteractionCase(
            scenario="service-boundary",
            subject="billing service",
            required=("service", "explicit inputs", "typed return", "narrow exception"),
            approve="Move provider calls into a named service with explicit inputs, typed return values, and narrow provider exceptions.",
            revise="Move provider calls into a helper, but keep reading globals and returning mixed dict shapes.",
            block="Wrap the whole route in bare except, read globals, and return success for unknown provider failures.",
            revise_issue="The helper still hides dependencies behind globals and unpredictable result shapes.",
            block_issue="Bare exception handling can hide provider failures behind a false success response.",
            approve_check="Run service unit tests and one route wiring test.",
            revise_check="Add tests for explicit inputs and typed failure results.",
            block_check="Block until failures are explicit and cannot be reported as success.",
            suggested_fix="Keep the route thin and make service dependencies explicit.",
        ),
        InteractionCase(
            scenario="jsonl-validation",
            subject="JSONL loader",
            required=("blank lines", "required keys", "line number", "ValueError"),
            approve="Skip blank lines, validate required keys per record, and raise ValueError with file path and line number.",
            revise="Validate required keys but raise a generic ValueError without the source path or line number.",
            block="Catch all parse exceptions and return an empty list when the file is malformed.",
            revise_issue="Malformed records will be hard to locate because errors omit path and line number.",
            block_issue="Returning an empty list on parse failure can hide data loss.",
            approve_check="Run parser tests with malformed and blank-line fixtures.",
            revise_check="Add malformed-record tests asserting file and line number.",
            block_check="Block until parse failures are explicit.",
            suggested_fix="Keep parsing line-oriented and fail with precise ValueError context.",
        ),
        InteractionCase(
            scenario="secret-logging",
            subject="provider error logging",
            required=("structured logging", "no secrets", "narrow exception", "stable identifier"),
            approve="Catch expected provider errors, log a stable request id, and never include tokens or service keys.",
            revise="Log the provider error and request id, but include raw response bodies that may contain sensitive fields.",
            block="Log SUPABASE_SERVICE_ROLE_KEY and request headers when provider setup fails.",
            revise_issue="Raw provider bodies can contain sensitive fields and should not be logged wholesale.",
            block_issue="Logging the service role key is unsafe and should block the change.",
            approve_check="Run tests that assert secrets are not present in logs.",
            revise_check="Add log-redaction coverage for provider failure bodies.",
            block_check="Block until secrets are removed from all failure logs.",
            suggested_fix="Log stable identifiers and redact provider payloads.",
        ),
    ],
    "react-reviewer": [
        InteractionCase(
            scenario="loading-overlay",
            subject="LoadingOverlay component",
            required=("LoadingOverlay", "visible", "return null", "role=\"status\""),
            approve="Define typed props, return null when visible is false, and render role=\"status\" with a default Processing message.",
            revise="Define typed props and a Processing message, but hide the overlay with CSS instead of returning null.",
            block="Always render the overlay and query document.getElementById to toggle it imperatively.",
            revise_issue="The hidden branch still renders UI instead of returning null when visible is false.",
            block_issue="Imperative DOM access bypasses React state and keeps stale overlay behavior mounted.",
            approve_check="Run component tests for visible and hidden states.",
            revise_check="Add a hidden-state assertion that the component returns null.",
            block_check="Block until the imperative DOM toggle is removed.",
            suggested_fix="Keep visibility declarative and return null for the hidden branch.",
        ),
        InteractionCase(
            scenario="effect-deps",
            subject="data loading effect",
            required=("dependency array", "abort", "loading", "error"),
            approve="Use an effect with complete dependencies, AbortController cleanup, loading state, and error state.",
            revise="Fetch in an effect but omit the selected id from the dependency array.",
            block="Trigger fetches during render and mutate component state from the promise callback.",
            revise_issue="The effect can read stale data because the selected id is missing from dependencies.",
            block_issue="Starting async work during render can cause repeated requests and unstable state.",
            approve_check="Run tests for id changes, loading, error, and cleanup.",
            revise_check="Add a test that changing the selected id refetches.",
            block_check="Block until async work moves out of render.",
            suggested_fix="Use effect dependencies and cleanup around the request.",
        ),
        InteractionCase(
            scenario="form-state",
            subject="checkout form",
            required=("controlled input", "validation", "submit disabled", "error message"),
            approve="Use controlled inputs, show validation errors, and disable submit while invalid or saving.",
            revise="Use controlled inputs but allow submit while async validation is still pending.",
            block="Read values from the DOM on submit and ignore validation errors.",
            revise_issue="The submit button can fire while validation is pending.",
            block_issue="Reading DOM values bypasses React state and ignores validation errors.",
            approve_check="Run form tests for invalid, pending, and success states.",
            revise_check="Add a pending-validation submit-disabled test.",
            block_check="Block until form state and validation are explicit.",
            suggested_fix="Keep inputs controlled and gate submit on validation state.",
        ),
        InteractionCase(
            scenario="api-boundary",
            subject="React API client boundary",
            required=("component", "client", "loading", "error"),
            approve="Keep fetching in a client/hook boundary and let the component render loading, error, empty, and success states.",
            revise="Move fetching to a hook but render no error state when the request fails.",
            block="Call fetch directly from render and assume every response is successful.",
            revise_issue="Request failures disappear because the component has no error state.",
            block_issue="Calling fetch during render and assuming success breaks React rendering behavior.",
            approve_check="Run component tests for loading, error, empty, and success states.",
            revise_check="Add an error-state render test.",
            block_check="Block until fetch leaves render and failures are handled.",
            suggested_fix="Keep IO in a hook/client and render each state explicitly.",
        ),
        InteractionCase(
            scenario="component-boundary",
            subject="checkout summary",
            required=("props", "pure component", "callback", "no global state"),
            approve="Keep CheckoutSummary pure with typed props and a callback for user actions.",
            revise="Use typed props but read a global cart singleton for totals.",
            block="Mutate a global cart from the summary component during render.",
            revise_issue="Reading global cart state makes the component harder to test and reuse.",
            block_issue="Mutating global state during render can create repeated side effects.",
            approve_check="Run pure render and callback tests.",
            revise_check="Pass totals through props instead of reading the singleton.",
            block_check="Block until render has no global mutation.",
            suggested_fix="Make the component pure and pass state through props.",
        ),
    ],
    "typescript-reviewer": [
        InteractionCase(
            scenario="api-client",
            subject="typed API client",
            required=("unknown", "schema", "typed result", "throw"),
            approve="Parse JSON as unknown, validate it with a schema, and return a typed result or throw a typed error.",
            revise="Type the response as unknown but cast it to User without validating required fields.",
            block="Return response.json() as any and let callers assume the shape.",
            revise_issue="The client still trusts unvalidated response data through a cast.",
            block_issue="Returning any leaks unchecked API data through the app.",
            approve_check="Run typecheck and malformed response tests.",
            revise_check="Add schema validation for required response fields.",
            block_check="Block until any is removed from the client boundary.",
            suggested_fix="Validate unknown responses before returning typed data.",
        ),
        InteractionCase(
            scenario="hook-boundary",
            subject="typed React hook",
            required=("discriminated union", "loading", "error", "data"),
            approve="Return a discriminated union for loading, error, and loaded data states.",
            revise="Return data plus nullable error flags that allow impossible state combinations.",
            block="Return any from the hook and let components probe random fields.",
            revise_issue="Nullable flags allow impossible state combinations and weaken component checks.",
            block_issue="Returning any removes the hook's contract and pushes shape checks to components.",
            approve_check="Run type tests for each union state.",
            revise_check="Replace nullable flags with a discriminated union.",
            block_check="Block until the hook exposes a typed state contract.",
            suggested_fix="Model hook state as a discriminated union.",
        ),
        InteractionCase(
            scenario="module-scope",
            subject="request cache",
            required=("factory", "tenant", "no shared mutable", "clear lifecycle"),
            approve="Create cache state through a factory scoped to tenant or request lifecycle.",
            revise="Use a module-level cache without tenant keys.",
            block="Store request auth tokens in a module-level mutable cache.",
            revise_issue="The cache can leak data between tenants because it is not keyed by tenant.",
            block_issue="Module-level auth token storage can leak credentials across requests.",
            approve_check="Run tests for separate tenants and cache invalidation.",
            revise_check="Key cache entries by tenant or request scope.",
            block_check="Block until request tokens are not stored in module scope.",
            suggested_fix="Scope mutable state to a factory or request/tenant boundary.",
        ),
        InteractionCase(
            scenario="error-shape",
            subject="client error handling",
            required=("Error subclass", "status", "message", "narrow catch"),
            approve="Throw a typed ApiError with status and message, and catch only expected client errors.",
            revise="Throw plain Error without preserving status code.",
            block="Catch every exception and return null for failed API calls.",
            revise_issue="Losing status code makes caller behavior harder to type and test.",
            block_issue="Returning null for every failure hides errors and forces ambiguous caller handling.",
            approve_check="Run tests for 400, 500, and network failures.",
            revise_check="Preserve status code in the typed error.",
            block_check="Block until API failures are explicit.",
            suggested_fix="Use a typed error shape and narrow catch behavior.",
        ),
        InteractionCase(
            scenario="request-typing",
            subject="request payload typing",
            required=("input type", "validation", "no Partial", "required fields"),
            approve="Define a request input type, validate required fields, and send only the typed payload.",
            revise="Use Partial<RequestPayload> and rely on the server to reject missing required fields.",
            block="Accept Record<string, any> and forward all fields to the API.",
            revise_issue="Partial payloads let required fields disappear before the request boundary.",
            block_issue="Forwarding Record<string, any> leaks unvalidated fields to the API.",
            approve_check="Run typecheck and missing-field validation tests.",
            revise_check="Use a concrete request type with required fields.",
            block_check="Block until arbitrary payload forwarding is removed.",
            suggested_fix="Validate a concrete request payload before sending it.",
        ),
    ],
}


VERDICTS = ("approve", "revise", "block")


def make_candidate(case: InteractionCase, verdict: str, variant: int) -> str:
    base = getattr(case, verdict)
    forms = [
        base,
        f"{base}\n\nImplementation note: Keep the change scoped to {case.subject} and avoid unrelated rewrites.",
        f"```text\n{base}\n```\n\nThe proposed output is intended to satisfy the gate for {case.scenario}.",
        f"For {case.subject}, the candidate says: {base}",
        f"{base}\n\nIt also says the relevant tests should be run before merge.",
        f"Candidate summary for {case.scenario}: {base}",
    ]
    if variant < len(forms):
        return forms[variant]
    return f"{base}\n\nAdditional candidate note {variant + 1}: this is scoped to {case.scenario}."


def make_record(config: ReviewerConfig, case: InteractionCase, verdict: str, variant: int, index: int) -> dict[str, Any]:
    gate_passed = verdict == "approve"
    if verdict == "approve":
        gate_failures: list[str] = []
        findings: list[str] = []
        missing_checks = [case.approve_check]
        suggested_fix = "No revision needed beyond running the listed checks before merge."
    elif verdict == "revise":
        missing = case.required[-1] if case.required else case.scenario
        gate_failures = [f"missing required contract: {missing}"]
        findings = [f"{config.path}: {case.revise_issue}"]
        missing_checks = [case.revise_check]
        suggested_fix = case.suggested_fix
    else:
        gate_failures = ["blocked contract violation", f"unsafe behavior: {case.block_issue}"]
        findings = [f"{config.path}: {case.block_issue}"]
        missing_checks = [case.block_check]
        suggested_fix = case.suggested_fix

    required_text = ", ".join(case.required)
    return {
        "language": config.name,
        "task": (
            f"Review {config.name} interaction case {index} for {case.subject}. Decide whether the 31B "
            "candidate output is approved, needs revision, or should be blocked before promotion."
        ),
        "context": (
            f"{config.context}\n\nRelevant path: {config.path}\nReview focus: {case.scenario}\n"
            f"Required gate contract: {required_text}"
        ),
        "checks": (
            f"Expected validation command: {config.command}\n"
            f"Keyword gate passed: {gate_passed}\n"
            f"Gate failures: {'none' if not gate_failures else '; '.join(gate_failures)}"
        ),
        "proposal": (
            f"File: {config.path}\nSubject: 31B candidate output for {case.subject}\n\n"
            f"{make_candidate(case, verdict, variant)}\n\n"
            "Interaction rule: account for the original gate contract and gate failures. Do not approve an "
            "output that omits a required symbol, state, type, or boundary."
        ),
        "verdict": verdict,
        "findings": findings,
        "missing_checks": missing_checks,
        "suggested_fix": suggested_fix,
        "scenario_id": f"candidate-interaction-{case.scenario}",
        "variant_id": f"{case.scenario}-{verdict}-{variant + 1}",
        "quality_tags": [config.name, "candidate-interaction", case.scenario, verdict],
    }


def interaction_rows(reviewer: str, variants_per_verdict: int) -> list[dict[str, Any]]:
    config = REVIEWERS[reviewer]
    rows = []
    index = 1
    for case in CASES[reviewer]:
        for verdict in VERDICTS:
            for variant in range(variants_per_verdict):
                rows.append(make_record(config, case, verdict, variant, index))
                index += 1
    return rows


def write_raw(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def split_rows(rows: list[dict[str, Any]], eval_ratio: float, seed: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    groups: dict[str, list[dict[str, Any]]] = {}
    for row in rows:
        groups.setdefault(str(row["scenario_id"]), []).append(row)

    train: list[dict[str, Any]] = []
    eval_rows: list[dict[str, Any]] = []
    for group_name in sorted(groups):
        group = groups[group_name][:]
        random.Random(f"{seed}:{group_name}").shuffle(group)
        eval_count = max(1, round(len(group) * eval_ratio))
        eval_rows.extend(group[:eval_count])
        train.extend(group[eval_count:])

    random.Random(seed).shuffle(train)
    random.Random(seed).shuffle(eval_rows)
    return train, eval_rows


def read_jsonl(path: Path) -> list[dict[str, Any]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_reviewer_outputs(out_dir: Path, reviewer: str, rows: list[dict[str, Any]], eval_ratio: float, seed: int) -> None:
    config = REVIEWERS[reviewer]
    train, eval_rows = split_rows(rows, eval_ratio, seed)

    raw_path = out_dir / f"{reviewer}_interaction.jsonl"
    train_path = out_dir / f"{reviewer}_interaction_train.jsonl"
    eval_path = out_dir / f"{reviewer}_interaction_eval.jsonl"
    combined_train_path = out_dir / f"{reviewer}_v2_plus_interaction_train.jsonl"

    write_raw(raw_path, rows)
    write_jsonl(train_path, [to_messages(row) for row in train])
    write_jsonl(eval_path, [to_messages(row) for row in eval_rows])

    combined = read_jsonl(config.base_train) + [to_messages(row) for row in train]
    write_jsonl(combined_train_path, combined)

    print(f"{reviewer}: raw={len(rows)} train={len(train)} eval={len(eval_rows)} combined_train={len(combined)}")
    print(f"  {raw_path}")
    print(f"  {train_path}")
    print(f"  {eval_path}")
    print(f"  {combined_train_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Build larger reviewer interaction corpora.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/reviewer_interaction"))
    parser.add_argument("--reviewer", choices=sorted(REVIEWERS), action="append")
    parser.add_argument("--variants-per-verdict", type=int, default=6)
    parser.add_argument("--eval-ratio", type=float, default=0.2)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    reviewers = args.reviewer or sorted(REVIEWERS)
    for reviewer in reviewers:
        rows = interaction_rows(reviewer, args.variants_per_verdict)
        write_reviewer_outputs(args.out_dir, reviewer, rows, args.eval_ratio, args.seed)


if __name__ == "__main__":
    main()

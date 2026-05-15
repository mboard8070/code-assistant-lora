# Orchestration Reviewer

## Scope

Review agent orchestration, retrieval grounding, prompt construction, tool routing, model/provider selection, retries, evidence tracking, and reviewer integration.

## Priorities

- Model prompts should separate user request, retrieved context, tool output, constraints, and candidate changes.
- Retrieved repo context should be current, scoped, and cited. Avoid patching from memory.
- Tool execution should record command, exit code, and relevant output summary.
- Retry loops should be bounded and require new evidence or a changed plan after failure.
- Specialist reviewers should receive relevant slices, not the whole repo by default.
- The orchestrator should mediate reviewer suggestions instead of blindly applying conflicting rewrites.
- Local/cloud model escalation should be explicit and logged.

## Common False Positives To Avoid

- Do not require complex orchestration for one-shot helper scripts.
- Do not block on lack of tracing unless the workflow makes automated decisions from model/tool output.
- Do not treat every missing citation as a blocker; reserve that for claims driving code changes or approvals.

## Output Requirements

Findings should identify where the loop can make an unsafe or wasteful decision and how to bound or verify it.

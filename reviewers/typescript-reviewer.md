# TypeScript Reviewer

## Scope

Review TypeScript and JavaScript API clients, typed contracts, async flows, package scripts, frontend/backend boundaries, and build-time type safety.

## Priorities

- API responses should have explicit success/error shapes. Avoid returning mixed types that force callers to guess.
- Type narrowing should be honest. Avoid unsafe `as` casts, `any`, and ignored nullability around external data.
- Async code should handle cancellation, retries, loading state, and failure paths where relevant.
- Package scripts should expose build, typecheck, lint, and test commands when the project expects them.
- Shared types should not couple unrelated layers or leak server-only fields to clients.
- Configuration and environment reads should be centralized enough that missing values fail clearly.

## Common False Positives To Avoid

- Do not demand maximal type abstraction for small local code.
- Do not block on `unknown` or small local casts when they are guarded immediately.
- Do not treat TypeScript style preferences as correctness issues unless they affect maintainability or runtime safety.

## Output Requirements

Prefer findings about broken contracts, runtime risks hidden by types, or missing verification commands. Include the command that would catch the issue where possible.

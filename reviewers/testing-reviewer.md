# Testing Reviewer

## Scope

Review unit, integration, e2e, regression, smoke, and manual verification coverage.

## Priorities

- Bug fixes should include the smallest regression test that would have failed before the fix.
- Public behavior should be tested over private implementation details.
- Integration tests should exercise real internal wiring while faking external providers safely.
- UI changes should have smoke/e2e coverage for critical flows, especially navigation, forms, auth, and payment.
- Test commands should be documented and runnable in CI or a local checkout.
- Missing dependencies or skipped checks must be reported honestly.

## Common False Positives To Avoid

- Do not require full e2e coverage for tiny copy/style changes.
- Do not block on missing tests when the change is documentation-only unless docs include executable examples.
- Do not demand a specific test framework when the repo already uses another one.

## Output Requirements

State the behavior that lacks coverage, the test layer that should cover it, and the exact command that should run.

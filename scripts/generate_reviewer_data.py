#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path


VALID_VERDICTS = ("approve", "revise", "block")


@dataclass(frozen=True)
class Variant:
    path: str
    subject: str
    check: str


@dataclass(frozen=True)
class Topic:
    name: str
    task: str
    context: str
    approve: str
    revise: str
    block: str
    revise_finding: str
    block_finding: str
    approve_check: str
    revise_check: str
    block_check: str
    fix: str


REVIEWERS: dict[str, dict[str, list]] = {
    "python-reviewer": {
        "variants": [
            Variant("src/app/settings.py", "Supabase settings", "python -m pytest tests/test_settings.py"),
            Variant("src/app/routes/billing.py", "billing route", "python -m pytest tests/test_billing.py"),
            Variant("src/app/jsonl.py", "JSONL loader", "python -m pytest tests/test_jsonl.py"),
            Variant("src/app/auth.py", "auth middleware", "python -m pytest tests/test_auth.py"),
            Variant("src/app/jobs.py", "background job", "python -m pytest tests/test_jobs.py"),
        ],
        "topics": [
            Topic(
                "startup-config",
                "Review a Python backend change that adds required provider configuration.",
                "The repo prefers loading required environment variables once at startup into typed settings. Request handlers should receive settings instead of reading os.environ directly.",
                "Adds require_env, defines a frozen Settings dataclass with SUPABASE_URL and SUPABASE_SERVICE_ROLE_KEY, loads it during app startup, and passes Settings into the handler.",
                "Adds a Settings dataclass and require_env for SUPABASE_URL, but leaves SUPABASE_SERVICE_ROLE_KEY as os.getenv inside the request handler.",
                "Reads SUPABASE_SERVICE_ROLE_KEY with os.getenv inside each request and silently falls back to an empty string when it is missing.",
                "The service role key still bypasses the startup settings boundary, so missing configuration can fail during a request instead of at startup.",
                "The proposal allows a missing service role key to continue as an empty string, which can produce unsafe or confusing provider failures.",
                "Run the settings tests and one route-level startup smoke test.",
                "Add a test that missing SUPABASE_SERVICE_ROLE_KEY fails during settings load.",
                "Block until required Supabase configuration fails fast at startup.",
                "Move every required provider value into Settings through require_env and pass the typed settings object into the route/service.",
            ),
            Topic(
                "service-boundary",
                "Review a Python route refactor that introduces service logic.",
                "Routes should stay thin. Business logic belongs in named service helpers with explicit inputs and typed return values.",
                "Keeps the route as request parsing plus response formatting, moves provider calls into a BillingService, and covers the service with unit tests.",
                "Creates a service helper but still leaves retry logic and response shaping inside the route.",
                "Moves route code into a large generic helper that reads globals, catches every exception, and returns mixed dict shapes.",
                "The route still owns retry and response-shaping behavior, so the service boundary is incomplete and hard to test.",
                "The helper hides too much behind globals and broad exception handling, making failures harder to diagnose.",
                "Run route tests plus focused service tests.",
                "Add unit tests for the extracted service behavior before relying on route tests only.",
                "Block until the service has explicit inputs and predictable errors.",
                "Keep route orchestration thin and move provider behavior into a named service with explicit dependencies.",
            ),
            Topic(
                "jsonl-validation",
                "Review a Python JSONL parser change.",
                "Dataset utilities should skip blank lines, validate required keys, and raise ValueError with path and line number.",
                "Uses pathlib, enumerates lines from 1, skips blank lines, validates required keys, and raises ValueError with file and line number.",
                "Validates required keys but raises a generic ValueError without the source path or line number.",
                "Uses json.loads on the full file as one JSON document and catches all exceptions by returning an empty list.",
                "Malformed records will be hard to locate because the error omits path and line number.",
                "Returning an empty list on parse failure can hide data loss and make training silently wrong.",
                "Run parser tests with malformed and blank-line fixtures.",
                "Add a malformed-record test that asserts the exact file and line number are reported.",
                "Block until parse failures are explicit and cannot be mistaken for an empty dataset.",
                "Keep the parser line-oriented and fail with a precise ValueError instead of swallowing malformed data.",
            ),
            Topic(
                "auth-middleware",
                "Review Python auth middleware changes.",
                "Middleware should parse auth once, use guard clauses, and avoid mixing authentication with unrelated business logic.",
                "Extracts token parsing into a focused helper, uses guard clauses for missing/invalid credentials, and leaves route permissions to services.",
                "Adds a helper for token parsing but also checks billing-plan access in the middleware.",
                "Adds a catch-all middleware that accepts missing tokens in development and mutates request state with partial user data.",
                "The middleware mixes authentication with billing authorization, which makes both behaviors harder to reason about.",
                "Accepting missing tokens creates a bypass path and partial request state that downstream code may trust.",
                "Run middleware tests for missing, invalid, and valid tokens.",
                "Add a test proving billing-plan checks remain outside auth parsing.",
                "Block until missing-token behavior is explicit and cannot bypass authentication.",
                "Keep middleware responsible for identity only; push resource authorization to the service or route boundary.",
            ),
            Topic(
                "error-logging",
                "Review Python error handling and logging changes.",
                "The repo prefers clear operational errors, narrow exception handling, and structured logging after successful operations.",
                "Handles expected provider errors explicitly, logs successful operations with structured fields, and lets unexpected exceptions surface.",
                "Adds structured logging but catches Exception around the whole function and returns a generic failure string.",
                "Wraps the whole service in bare except and logs request secrets on failure.",
                "The broad exception handler collapses distinct failure modes into one generic response.",
                "Logging secrets during failure is unsafe and should block the change.",
                "Run tests that cover expected provider failures and success logging.",
                "Add tests for the expected provider exception path.",
                "Block until secrets are removed from logs and exceptions are handled narrowly.",
                "Catch only expected exceptions and log stable identifiers, not secrets or raw tokens.",
            ),
            Topic(
                "test-boundary",
                "Review Python test coverage for a backend change.",
                "Tests should cover the smallest behavior boundary that changed, plus one integration path when wiring changes.",
                "Adds unit tests for the helper/service and one route-level smoke test for the changed wiring.",
                "Adds only a broad route test and leaves the new helper behavior untested.",
                "Changes service behavior and deletes failing tests without replacing coverage.",
                "The helper now contains meaningful branching but has no direct tests.",
                "Deleting failing tests removes regression coverage and should not be accepted.",
                "Run the targeted pytest file and the affected route test.",
                "Add direct tests for the helper branches introduced by the change.",
                "Block until removed tests are restored or replaced with equivalent coverage.",
                "Test the helper directly and keep one route test for integration wiring.",
            ),
            Topic(
                "path-handling",
                "Review Python filesystem path handling.",
                "Filesystem helpers should use pathlib, validate file versus directory expectations, and report readable errors.",
                "Uses Path, resolves the requested path, checks existence and type, and returns clear errors for missing or permission-denied paths.",
                "Uses Path but assumes the path is a file and lets IsADirectoryError leak to the caller.",
                "Concatenates paths with strings and allows '../' traversal into unrelated directories.",
                "The proposal does not validate the expected path type before reading.",
                "String path concatenation plus traversal allowance can read outside the intended workspace.",
                "Run path helper tests for file, directory, missing path, and permission error cases.",
                "Add tests for directory input and missing file behavior.",
                "Block until path resolution is constrained to the intended workspace.",
                "Use pathlib, validate the path type, and constrain resolution before reading.",
            ),
            Topic(
                "background-job",
                "Review Python background job orchestration.",
                "Jobs should be idempotent, log progress, and keep provider-specific calls behind focused helpers.",
                "Adds an idempotency key, logs each completed phase, and isolates provider calls in small helpers.",
                "Adds progress logging but retries the full job without an idempotency key.",
                "Retries provider writes in a loop with no backoff and no idempotency guard.",
                "Retrying without idempotency can duplicate provider-side work.",
                "Unbounded provider retries without idempotency can create duplicate writes and operational incidents.",
                "Run unit tests for retry/idempotency behavior.",
                "Add a test that repeated job execution does not duplicate provider calls.",
                "Block until retries are bounded and idempotent.",
                "Add an idempotency key and bounded retry behavior around provider writes.",
            ),
        ],
    },
    "typescript-reviewer": {
        "variants": [
            Variant("src/api/client.ts", "API client", "npm run typecheck"),
            Variant("src/features/billing/api.ts", "billing API", "npm run test -- billing"),
            Variant("src/lib/http.ts", "HTTP helper", "npm run typecheck"),
            Variant("src/hooks/useProject.ts", "project hook", "npm run test -- useProject"),
            Variant("src/types/contracts.ts", "shared contracts", "npm run typecheck"),
        ],
        "topics": [
            Topic(
                "typed-api-client",
                "Review a TypeScript change that adds a new API call.",
                "React components should call typed client functions. Raw fetch, parsing, and response validation belong outside components.",
                "Adds a typed request/response pair, a client function that parses errors, and updates the component to call the client.",
                "Adds a client function but returns any and leaves JSON shape assumptions in the component.",
                "Adds raw fetch directly inside the component with untyped JSON and stringly-typed status handling.",
                "The API boundary still returns any, so component code can drift from the backend contract.",
                "Raw fetch in the component duplicates transport logic and removes type safety at the UI boundary.",
                "Run typecheck and the affected component tests.",
                "Add a type-level or unit test that exercises the response contract.",
                "Block until fetch/parsing leaves the component and the response is typed.",
                "Define request/response types and keep fetch, parsing, and error mapping inside the API client.",
            ),
            Topic(
                "error-union",
                "Review TypeScript error handling for an async client.",
                "The repo prefers explicit error shapes instead of throwing strings or returning mixed response types.",
                "Uses a discriminated union with ok/data and ok/error branches and narrows the result at the caller.",
                "Returns data on success but throws a string for expected API errors.",
                "Returns null, false, or data from the same function depending on status code.",
                "Expected API failures should have a typed error branch instead of throwing strings.",
                "The mixed return type makes callers guess the contract and can hide error handling bugs.",
                "Run typecheck and client error-path tests.",
                "Add tests for non-2xx response mapping.",
                "Block until the function has one explicit result contract.",
                "Use a discriminated union or a typed exception class consistently across callers.",
            ),
            Topic(
                "config-boundary",
                "Review TypeScript runtime configuration access.",
                "Runtime config should be read through one helper/module and fail clearly when required values are absent.",
                "Adds a getRequiredConfig helper and reads the API base URL once through a typed config module.",
                "Adds a config helper for the API URL but still reads process.env inside feature modules.",
                "Uses process.env directly throughout the app and defaults the API URL to production when missing.",
                "The feature module still reaches into process.env, so config behavior remains scattered.",
                "Defaulting to production when config is missing can send requests to the wrong environment.",
                "Run config helper tests and typecheck.",
                "Add a missing-config test for the feature path.",
                "Block until required config fails clearly instead of silently defaulting.",
                "Centralize required config reads and inject or import the typed value from that boundary.",
            ),
            Topic(
                "hook-boundary",
                "Review a TypeScript hook refactor.",
                "Hooks should coordinate UI state and call API clients; they should not duplicate backend contract parsing.",
                "Keeps loading/error/data state in the hook and delegates request/response parsing to the typed API client.",
                "Moves fetch into the API client but leaves response-shape validation in the hook.",
                "Combines fetch, parsing, retries, and UI state updates in one large hook.",
                "The hook still owns response validation, which belongs with the API client contract.",
                "The hook has too many responsibilities and will be hard to test or reuse.",
                "Run hook tests and typecheck.",
                "Add a test for the hook's loading/error transitions.",
                "Block until transport/parsing is separated from hook state.",
                "Keep the hook focused on state transitions and delegate backend contract details.",
            ),
            Topic(
                "narrow-types",
                "Review TypeScript domain typing.",
                "Prefer precise domain types over broad Record<string, unknown> at module boundaries.",
                "Introduces a named ProjectSummary type and uses it for the client response and UI props.",
                "Adds a named type but leaves nested provider fields as Record<string, unknown>.",
                "Replaces existing typed props with any to get the build passing.",
                "Nested provider fields remain untyped even though the UI reads specific keys.",
                "Replacing typed props with any removes useful compiler coverage and should block the change.",
                "Run typecheck and affected UI tests.",
                "Add type coverage for the nested fields consumed by the UI.",
                "Block until any is removed from the boundary.",
                "Model the fields the module actually reads and keep unknown only at the untrusted input edge.",
            ),
            Topic(
                "test-contract",
                "Review TypeScript tests for an API client change.",
                "Client tests should cover success, non-2xx errors, malformed payloads, and request construction.",
                "Adds tests for success, 404 error mapping, malformed JSON, and request path/query construction.",
                "Adds only a success-path test and relies on typecheck for error behavior.",
                "Deletes failing error-path tests after changing the client contract.",
                "The error-path behavior changed but is not covered by tests.",
                "Deleting contract tests leaves callers exposed to silent API regressions.",
                "Run client tests and typecheck.",
                "Add non-2xx and malformed-payload tests.",
                "Block until removed contract coverage is restored.",
                "Cover both success and expected failure shapes at the API client boundary.",
            ),
            Topic(
                "async-cancellation",
                "Review TypeScript async cancellation handling.",
                "Async UI-facing helpers should avoid setting state after unmount and should expose cancellation when needed.",
                "Uses AbortController through the API client and handles abort as a non-error cancellation path.",
                "Creates an AbortController but ignores the signal in the client function.",
                "Sets component state from an async callback after unmount without cleanup.",
                "The abort signal is created but not wired into the request, so cancellation is ineffective.",
                "State updates after unmount can create noisy warnings and stale UI behavior.",
                "Run hook/component tests for cancellation.",
                "Add a test proving abort reaches the request helper.",
                "Block until unmount cleanup prevents stale state updates.",
                "Thread AbortSignal through the client and treat abort separately from user-visible errors.",
            ),
            Topic(
                "module-scope",
                "Review TypeScript module organization.",
                "Shared helpers should have clear ownership and avoid circular feature dependencies.",
                "Places shared serialization logic in src/lib and keeps feature-specific mapping in the feature module.",
                "Moves feature-specific billing logic into a global util module used by unrelated features.",
                "Introduces a circular import between the feature API module and UI component module.",
                "The util module now owns feature-specific billing behavior and will invite unrelated coupling.",
                "The circular import can break module initialization and makes ownership unclear.",
                "Run typecheck and dependency tests if available.",
                "Add or update tests around the feature mapper before moving it.",
                "Block until the circular dependency is removed.",
                "Keep generic helpers in shared modules and feature-specific mapping inside the feature boundary.",
            ),
        ],
    },
}


def extend_reviewers() -> None:
    shared_variants = {
        "react-reviewer": [
            Variant("src/components/ProjectPanel.tsx", "project panel", "npm run test -- ProjectPanel"),
            Variant("src/components/BillingForm.tsx", "billing form", "npm run test -- BillingForm"),
            Variant("src/features/search/SearchView.tsx", "search view", "npm run test -- SearchView"),
            Variant("src/features/uploads/UploadWidget.tsx", "upload widget", "npm run test -- UploadWidget"),
            Variant("src/components/SettingsDrawer.tsx", "settings drawer", "npm run test -- SettingsDrawer"),
        ],
        "sql-reviewer": [
            Variant("supabase/migrations/202605120001_projects.sql", "projects migration", "supabase db diff"),
            Variant("supabase/migrations/202605120002_billing.sql", "billing migration", "supabase db diff"),
            Variant("supabase/migrations/202605120003_audit.sql", "audit migration", "supabase db diff"),
            Variant("supabase/migrations/202605120004_memberships.sql", "memberships migration", "supabase db diff"),
            Variant("supabase/migrations/202605120005_events.sql", "events migration", "supabase db diff"),
        ],
        "docker-ci-reviewer": [
            Variant("Dockerfile", "application image", "docker build ."),
            Variant("docker-compose.yml", "local compose stack", "docker compose config"),
            Variant(".github/workflows/ci.yml", "CI workflow", "npm run build"),
            Variant(".gitlab-ci.yml", "GitLab pipeline", "npm run test"),
            Variant("deploy/render.yaml", "deployment config", "docker build ."),
        ],
        "orchestration-reviewer": [
            Variant("src/orchestrator/router.py", "router", "python -m pytest tests/test_router.py"),
            Variant("src/orchestrator/retrieval.py", "retriever", "python -m pytest tests/test_retrieval.py"),
            Variant("src/orchestrator/verifier.py", "verifier", "python -m pytest tests/test_verifier.py"),
            Variant("src/orchestrator/loop.py", "revision loop", "python -m pytest tests/test_loop.py"),
            Variant("src/orchestrator/specialists.py", "specialist routing", "python -m pytest tests/test_specialists.py"),
        ],
        "testing-reviewer": [
            Variant("tests/unit/test_price_calculator.py", "unit test coverage", "python -m pytest tests/unit/test_price_calculator.py"),
            Variant("tests/integration/test_billing_api.py", "integration test coverage", "python -m pytest tests/integration/test_billing_api.py"),
            Variant("tests/e2e/checkout.spec.ts", "e2e checkout coverage", "npx playwright test tests/e2e/checkout.spec.ts"),
            Variant("src/features/billing/__tests__/BillingForm.test.tsx", "component test coverage", "npm run test -- BillingForm"),
            Variant("tests/integration/test_webhook_flow.py", "webhook integration coverage", "python -m pytest tests/integration/test_webhook_flow.py"),
        ],
    }
    topic_sets = {
        "react-reviewer": [
            ("loading-state", "Review a React component loading/error state change.", "Components should show explicit loading, empty, and error states without blocking the whole page unnecessarily.", "Adds distinct loading, empty, and error rendering and keeps data fetching in the hook/client boundary.", "Adds a spinner but leaves stale data visible during errors.", "Blocks the whole app shell with a full-screen spinner for a small panel fetch.", "The error state can show stale data as if it were current.", "The loading treatment is too broad and degrades unrelated UI.", "Run component tests for loading, empty, and error states.", "Add an error-state test.", "Block until loading scope matches the affected component.", "Render scoped loading/error states and preserve unrelated UI."),
            ("api-boundary", "Review a React component that calls backend data.", "Components should not contain raw fetch calls; they should call hooks or typed API clients.", "Calls a hook backed by a typed API client and keeps rendering logic in the component.", "Moves fetch into a hook but still builds URLs inside the component.", "Performs raw fetch and response parsing directly in JSX event handlers.", "URL construction remains in the component instead of the API boundary.", "Raw fetch in event handlers mixes UI and transport concerns.", "Run component tests and typecheck.", "Add a test around the hook/client integration.", "Block until fetch/parsing leaves the component.", "Move transport details to the hook or API client."),
            ("accessibility", "Review React accessibility for an interactive control.", "Buttons, dialogs, and form fields should have accessible names and keyboard behavior.", "Adds labeled controls, keyboard handling, and aria attributes only where state needs them.", "Adds visible labels but leaves the icon-only close button unnamed.", "Replaces a button with a div click handler and no keyboard support.", "The icon-only button lacks an accessible name.", "The div click handler is not keyboard accessible and should block the change.", "Run component tests or accessibility checks.", "Add an assertion for the close button name.", "Block until the control is a semantic button or has equivalent keyboard behavior.", "Use semantic controls and accessible names."),
            ("form-state", "Review React form state handling.", "Forms should keep controlled state predictable and report validation errors near the field.", "Keeps controlled inputs, field-level validation, disabled submit while saving, and clear server-error handling.", "Adds validation but only reports it in a global toast.", "Submits stale state because the handler closes over an old form object.", "Validation feedback is not close enough to the field for users to correct it efficiently.", "Submitting stale state can send incorrect updates and must be fixed.", "Run form interaction tests.", "Add a field-validation rendering test.", "Block until submit uses current form state.", "Keep validation near the field and derive submit payload from current state."),
            ("optimistic-update", "Review React optimistic update behavior.", "Optimistic UI should have rollback behavior when the server rejects the update.", "Applies optimistic state, rolls back on failure, and invalidates cached data after success.", "Applies optimistic state but only logs failures.", "Mutates shared cache optimistically with no rollback or refetch path.", "Failures leave the UI showing unconfirmed state.", "No rollback/refetch path can permanently corrupt displayed cache state.", "Run mutation tests for success and failure.", "Add a failed-mutation rollback test.", "Block until rollback or refetch is implemented.", "Pair optimistic updates with rollback and cache invalidation."),
            ("component-size", "Review React component responsibility.", "Large components should extract real behavior into hooks/helpers without creating decorative wrappers.", "Extracts data orchestration into a hook and keeps the component focused on layout and events.", "Extracts a wrapper component that only forwards props while leaving all logic in the parent.", "Moves unrelated layout, fetch, and mutation code into one new mega component.", "The extraction does not reduce meaningful complexity.", "The new component combines unrelated responsibilities and worsens maintainability.", "Run existing component tests.", "Add tests around the extracted hook if behavior moved.", "Block until responsibilities are separated coherently.", "Extract behavior at real boundaries: data hook, presentational component, or utility."),
            ("effect-deps", "Review React effect dependency changes.", "Effects should declare real dependencies and avoid loops from unstable object/function values.", "Memoizes the query object, declares dependencies, and avoids refetch loops.", "Adds a dependency suppression comment without explaining why it is safe.", "Removes the dependency array and triggers a fetch on every render.", "The dependency suppression hides a correctness decision that needs proof or restructuring.", "Fetching on every render can create loops and provider load.", "Run hook tests for refetch behavior.", "Add a test that changing the query refetches exactly once.", "Block until the render loop is removed.", "Stabilize dependencies or move the effect behind a hook with explicit inputs."),
            ("visible-hidden", "Review React visibility and hidden content handling.", "Hidden content should not remain focusable or announced incorrectly.", "Uses conditional rendering or inert/aria-hidden consistently for collapsed content.", "Visually hides the panel but leaves focusable controls active.", "Duplicates content in visible and hidden regions, causing screen readers to announce both.", "Collapsed controls remain focusable.", "Duplicate visible/hidden content can confuse assistive technology and users.", "Run interaction tests for collapsed state.", "Add a focusability test for collapsed controls.", "Block until hidden content is not interactive or duplicated.", "Use conditional rendering or inert behavior for collapsed content."),
        ],
        "sql-reviewer": [
            ("rls-policy", "Review a Supabase/Postgres migration for row-level security.", "Tables containing tenant data should enable RLS and define explicit policies.", "Enables RLS and adds scoped select/insert/update policies using organization membership.", "Creates the table and mentions RLS in comments but does not add policies.", "Disables RLS to simplify service-role access.", "RLS is not actually enforced without policies.", "Disabling RLS for tenant data is unsafe and should block the migration.", "Run migration tests or Supabase policy checks.", "Add tests or SQL checks for member and non-member access.", "Block until RLS is enabled with scoped policies.", "Enable RLS and add policies tied to membership or ownership."),
            ("indexing", "Review a SQL migration for query performance.", "Foreign keys and common lookup columns should have indexes when used in filters or joins.", "Adds indexes for project_id and created_at because the API filters by both.", "Adds the foreign key but omits the project_id index used by list queries.", "Adds a broad unqualified index on a low-cardinality status column only.", "The list query will scan by project_id without an index.", "The proposed index does not match the query shape and can add write cost without benefit.", "Run EXPLAIN for the common list query.", "Add an EXPLAIN or migration test for the filtered query.", "Block until the index matches the actual access pattern.", "Index the columns used by the API's join/filter path."),
            ("constraints", "Review a SQL schema constraint change.", "Schema should enforce invariants that application code relies on.", "Adds NOT NULL, a foreign key, and a check constraint for valid status values.", "Adds TypeScript validation but leaves the database status column unconstrained.", "Drops an existing foreign key to make tests easier.", "The database can still store invalid status values from another writer.", "Dropping the foreign key removes referential integrity and should block the change.", "Run migration tests for invalid inserts.", "Add a database-level invalid-status test.", "Block until referential integrity is preserved.", "Keep invariants in the database as well as the application layer."),
            ("migration-safety", "Review a SQL migration for existing data safety.", "Migrations touching existing tables should include safe backfills or phased constraints.", "Backfills missing values before adding NOT NULL and wraps the change in a transaction.", "Adds NOT NULL immediately and assumes existing rows are clean.", "Drops and recreates the table to change one column.", "Existing rows can break the migration if null values already exist.", "Dropping the table risks data loss and should block the migration.", "Run migration against a copy with representative existing rows.", "Add a precondition or backfill test for existing null rows.", "Block until the migration is non-destructive.", "Backfill first, then add constraints in a safe order."),
            ("security-definer", "Review a Postgres function migration.", "Security definer functions should set search_path and expose the minimum needed behavior.", "Defines a SECURITY DEFINER function with fixed search_path and narrow inputs.", "Adds SECURITY DEFINER but omits search_path.", "Creates a broad SECURITY DEFINER function that can update arbitrary rows by id.", "Missing search_path can make the function vulnerable to object shadowing.", "The function grants too much power and can bypass tenant boundaries.", "Run SQL security review checks.", "Add a test that function scope is limited to the caller's organization.", "Block until function scope and search_path are explicit.", "Set search_path and narrow the function to one tenant-scoped operation."),
            ("timestamps", "Review SQL timestamp/default behavior.", "Created/updated timestamps should have database defaults and predictable update behavior.", "Adds created_at default now() and an updated_at trigger for modifications.", "Adds created_at but relies on application code to set updated_at everywhere.", "Stores timestamps as text generated by the client.", "updated_at can drift because every writer must remember to set it.", "Client-generated text timestamps are inconsistent and hard to query.", "Run migration tests for insert and update timestamps.", "Add an update test for updated_at behavior.", "Block until timestamps use database timestamp types/defaults.", "Use timestamptz defaults and a trigger or explicit database-side update path."),
            ("unique-scope", "Review SQL uniqueness constraints.", "Tenant-scoped names should be unique within the tenant, not globally unless product behavior requires it.", "Adds a unique constraint on organization_id plus slug.", "Adds a global unique constraint on slug.", "Removes uniqueness and relies on the UI to prevent duplicates.", "The global constraint can block different tenants from using the same slug.", "Without a database constraint, duplicate slugs can race through concurrent requests.", "Run migration tests for same-tenant and different-tenant slugs.", "Add a test covering cross-tenant slug reuse.", "Block until uniqueness is enforced at the right scope.", "Use a composite unique constraint that matches product ownership."),
            ("cascade-delete", "Review SQL delete behavior.", "Foreign key delete behavior should match data retention and audit requirements.", "Uses restrict for audited records and cascade only for owned ephemeral child rows.", "Adds cascade delete without documenting whether child rows are audit records.", "Adds cascade from organizations to audit_log.", "Cascade behavior is under-specified for records that may need retention.", "Cascading audit logs can destroy required history and should block the migration.", "Run migration tests for delete behavior.", "Add a test proving retained records survive parent deletion when required.", "Block until retention-sensitive tables do not cascade.", "Choose restrict, set null, or cascade deliberately per table purpose."),
        ],
        "docker-ci-reviewer": [
            ("runtime-secrets", "Review Docker secret handling.", "Secrets should be provided at runtime and never baked into images or committed env files.", "Uses runtime environment variables and documents required names in .env.example without values.", "Moves secrets to build args but does not persist them in the final image.", "Copies .env into the image and sets ENV SUPABASE_SERVICE_ROLE_KEY.", "Build args are better than ENV but can still leak through build history depending on use.", "Baking secrets into the image is unsafe and must block the change.", "Run docker history or image inspection checks.", "Add deployment docs for runtime secret injection.", "Block until secrets are removed from image layers.", "Use runtime secret injection and keep only placeholder names in docs."),
            ("multi-stage", "Review a Dockerfile build structure.", "Images should use multi-stage builds when compiling assets or installing dev dependencies.", "Builds dependencies in a builder stage and copies only runtime artifacts into a slim final image.", "Uses two stages but copies node_modules including dev dependencies into runtime.", "Installs dev tools and source cache into the production image.", "The runtime image still includes dev dependencies.", "Shipping dev tools/cache increases attack surface and image size.", "Run docker build and inspect image contents.", "Add an image-size or dependency inspection check if practical.", "Block until runtime image excludes dev-only files.", "Copy only built artifacts and production dependencies into the final stage."),
            ("ci-checks", "Review CI workflow coverage.", "CI should run install, lint/typecheck, tests, and build for changed app code.", "Adds separate lint, typecheck, test, and build steps with dependency caching.", "Adds build but skips typecheck and tests.", "Marks tests continue-on-error for the main branch.", "The workflow can pass with type errors or failing tests.", "continue-on-error on main hides regressions and should block the workflow.", "Run the CI workflow or equivalent local commands.", "Add typecheck and test jobs before promotion.", "Block until failing tests fail the pipeline.", "Make tests required and keep build/typecheck separate enough to diagnose failures."),
            ("compose-env", "Review docker-compose configuration.", "Compose files should document required env names without checking in secret values.", "Uses env_file for local placeholders and environment entries that reference host variables.", "Adds required env names but gives sample production-looking values.", "Commits real-looking tokens and database passwords in compose.", "Sample values look usable and can be copied into production by mistake.", "Committed secrets or credentials must block the change.", "Run docker compose config and secret scan.", "Replace values with obvious placeholders.", "Block until committed credentials are removed and rotated if real.", "Use placeholders and runtime environment injection."),
            ("healthcheck", "Review container health checks.", "Health checks should verify the app is ready without requiring privileged secrets.", "Adds a lightweight /health endpoint check and keeps provider checks in readiness diagnostics.", "Adds a health check that calls Supabase on every interval.", "Adds a health check requiring the service role key to respond successfully.", "The health check depends on an external provider and may flap the container.", "Health checks should not require privileged secrets or provider writes.", "Run container health check locally.", "Add a test or smoke check for /health.", "Block until health check is local and low-risk.", "Use a local health endpoint for liveness and separate deeper readiness diagnostics."),
            ("non-root", "Review Docker runtime user changes.", "Production containers should avoid running as root when the app does not require it.", "Creates an app user, fixes ownership of runtime files, and runs the final image as that user.", "Adds USER app but leaves runtime directories owned by root.", "Runs as root to avoid fixing permission errors.", "The container may fail at runtime because writable directories are still root-owned.", "Running as root to hide permission issues weakens the runtime posture.", "Run the container and write to expected runtime dirs.", "Add a smoke test for startup as the non-root user.", "Block until permissions are fixed without root runtime.", "Set ownership during build and run the final process as a non-root user."),
            ("cache", "Review Docker/CI dependency caching.", "Caching should speed builds without hiding lockfile changes or stale dependencies.", "Keys dependency cache from the lockfile and runs a clean install on lockfile changes.", "Caches node_modules with a broad key that ignores package-lock changes.", "Restores dependency cache and skips install entirely.", "The cache key can reuse stale dependencies after lockfile changes.", "Skipping install after cache restore can hide missing or compromised dependencies.", "Run CI with a changed lockfile scenario.", "Include lockfile hash in the cache key.", "Block until install still verifies dependencies after restore.", "Cache package manager data, not unchecked node_modules state."),
            ("deploy-migrations", "Review deployment workflow for database migrations.", "Migration execution should be explicit and observable, not hidden inside app container startup.", "Adds a dedicated migration job with clear failure behavior before app rollout.", "Runs migrations from the app entrypoint before starting the server.", "Runs migrations concurrently from every app replica.", "App startup now owns schema mutation, making rollout failure modes harder to control.", "Concurrent migrations from replicas can race or corrupt deploy state.", "Run deployment dry-run or migration job test.", "Add logs/alerts for migration job failure.", "Block until migrations run once in a controlled job.", "Use a single migration job before or during deploy with clear rollback behavior."),
        ],
        "orchestration-reviewer": [
            ("retrieval-grounding", "Review an orchestration change for repository grounding.", "The coding loop should retrieve current files, tests, and docs before asking the model to patch.", "Retrieves relevant files/tests, includes citations in the model prompt, and records retrieval evidence for review.", "Retrieves files but does not include test files in the patch prompt.", "Lets the model patch from memory without current repo retrieval.", "Test context is missing, so the model may miss required coverage or local conventions.", "Patching without retrieval is too likely to use stale APIs or conventions.", "Run router/retrieval tests.", "Add a retrieval fixture that includes adjacent tests.", "Block until patching is grounded in current repo context.", "Retrieve source plus tests/docs and pass that context into the patch prompt."),
            ("verifier-loop", "Review an orchestration verifier change.", "Verifier feedback should inspect the diff, test output, and residual risk before finalization.", "Sends the final diff and command output to the verifier and requires a clean verifier verdict.", "Runs the verifier before tests and never re-runs it after revisions.", "Skips verification when tests pass.", "Verifier feedback can become stale after revisions.", "Passing tests alone does not replace review for missing coverage or behavioral risk.", "Run verifier-loop tests.", "Add a test that verifier runs after the final revision.", "Block until verification happens after tests and final diff creation.", "Run verifier after revisions with final diff and evidence."),
            ("specialist-routing", "Review routing to language specialist reviewers.", "Specialists should receive only relevant diff/context and a narrow review question.", "Routes touched files to Python/React/SQL specialists with scoped context and narrow questions.", "Sends the entire repo context to every specialist.", "Lets specialists rewrite the whole patch independently and auto-applies all suggestions.", "Oversized context makes specialist feedback slower and less focused.", "Auto-applying independent specialist rewrites can create conflicts and regressions.", "Run routing tests for mixed-language diffs.", "Add tests that specialists receive only their relevant file slices.", "Block until specialist suggestions are mediated by the main model or orchestrator.", "Route by touched files and keep the main model responsible for integrating feedback."),
            ("tool-evidence", "Review orchestration evidence tracking.", "The final answer should cite commands run and summarize failures or skipped checks.", "Stores command, exit code, and relevant output summary for tests/typecheck/build.", "Records that tests ran but drops command output and exit code.", "Reports success without running any checks.", "Missing exit code/output makes test evidence hard to trust.", "Claiming checks passed without running them is a correctness blocker.", "Run evidence serialization tests.", "Add a fixture with failed command output.", "Block until final reporting distinguishes run, failed, and skipped checks.", "Persist command evidence and surface skipped checks honestly."),
            ("conflict-resolution", "Review orchestration conflict handling.", "Conflicting specialist feedback should be resolved explicitly by the main model or policy.", "Detects conflicting recommendations, asks the main model to choose, and records the reason.", "Keeps the first specialist suggestion and drops later conflicting advice.", "Applies all specialist patches in sequence without checking conflicts.", "Dropping conflicting advice hides important tradeoffs.", "Sequential auto-apply can break code when specialists disagree.", "Run conflict-resolution tests.", "Add a test with two contradictory specialist recommendations.", "Block until conflicts are surfaced and resolved explicitly.", "Make conflict resolution an explicit step with a recorded decision."),
            ("stopping-criteria", "Review orchestration stopping criteria.", "The loop needs bounded retries and clear criteria for asking the user or stopping.", "Stops after bounded failed revisions and reports remaining blockers with evidence.", "Retries until tests pass with no max attempt limit.", "Loops on model revisions without changing evidence or prompt context.", "Unbounded retries can waste compute and hide stuck states.", "Repeating the same prompt/evidence is unlikely to fix the failure and can burn resources.", "Run loop retry tests.", "Add a max-attempt test.", "Block until retry bounds and escalation behavior are defined.", "Set max attempts and require new evidence or user input after repeated failures."),
            ("prompt-boundary", "Review model prompt boundaries in the orchestrator.", "Prompts should separate task, retrieved context, constraints, diff, and test evidence clearly.", "Builds structured prompt sections and keeps system/developer constraints separate from user content.", "Concatenates retrieved files and user request without section labels.", "Lets retrieved repo text override system constraints.", "Unlabeled context makes it harder for the model to distinguish task from evidence.", "Retrieved text must not be able to override higher-priority instructions.", "Run prompt-builder snapshot tests.", "Add tests for section ordering and escaping.", "Block until prompt priority and section boundaries are explicit.", "Use structured prompt sections and quote retrieved content as evidence."),
            ("patch-ownership", "Review orchestration ownership for applying patches.", "The main patch author should integrate feedback and maintain one coherent diff.", "Specialists produce findings; the main model applies revisions and reruns checks.", "Specialists can optionally include patch snippets but the orchestrator does not track ownership.", "Multiple specialists edit the same file concurrently and the orchestrator merges blindly.", "Patch ownership is ambiguous when snippets are accepted without integration rules.", "Blind concurrent edits can create conflicts and broken final diffs.", "Run mixed-specialist patch tests.", "Add a test that overlapping edits are detected.", "Block until one component owns final patch integration.", "Keep specialists advisory and let one patch author integrate changes."),
        ],
        "testing-reviewer": [
            ("unit-boundary", "Review whether a change has the right unit tests.", "Unit tests should cover deterministic branching and edge cases at the smallest useful behavior boundary without relying on network, database, browser, or clock state.", "Adds focused unit tests for success, boundary values, validation failures, and named error branches using explicit inputs and stable assertions.", "Adds a broad test through the public route but leaves the extracted helper's branching untested.", "Adds unit tests that call real providers and depend on wall-clock timing.", "The changed helper has meaningful branches but no direct unit coverage, so failures will be harder to locate.", "A unit test that reaches real providers or clock timing is slow and nondeterministic enough to block promotion.", "Run the focused unit test file and the relevant typecheck/lint command.", "Add direct unit tests for the new helper branches before relying on higher-level tests.", "Block until unit tests are isolated from provider calls and time-dependent behavior.", "Test deterministic logic directly with explicit inputs; move provider behavior to integration tests and freeze or inject time."),
            ("unit-mocking", "Review test doubles used in unit tests.", "Mocks in unit tests should replace external boundaries while preserving the module contract. Tests should avoid asserting incidental implementation details.", "Mocks the repository/client boundary with typed fixtures, asserts returned behavior, and leaves call-count assertions only where they prove the contract.", "Mocks deep private helpers and asserts the exact internal call order instead of user-visible behavior.", "Uses a global monkeypatch that leaks into later tests and makes unrelated tests pass or fail by order.", "The test is coupled to private call order, so harmless refactors can break it without catching a real regression.", "Leaking global monkeypatch state can corrupt the whole test run and should block the change.", "Run the unit test file repeatedly or with randomized order if available.", "Add assertions at the public behavior boundary instead of private helper call order.", "Block until mocks are scoped and restored between tests.", "Mock only external boundaries, keep fixtures typed, and assert observable behavior."),
            ("integration-contract", "Review integration tests for service/API contracts.", "Integration tests should exercise the real boundary between modules or services while keeping external providers controlled through local fakes, test containers, or recorded fixtures.", "Adds an integration test that runs the API route with the real parser, service wiring, and repository adapter against an isolated test database.", "Adds unit tests for the parser and service but never proves the route wiring passes the expected contract.", "Marks the integration test as passing even when the dependent service is unavailable.", "The module contract can still be wired incorrectly because no integration path exercises the route-to-service boundary.", "A test that passes when the dependency is unavailable gives false confidence and should block release.", "Run the integration test with a clean test database or local fake service.", "Add one route-to-service integration test for the changed contract.", "Block until dependency failures fail the integration test clearly.", "Exercise the real internal wiring once, use isolated test infrastructure, and fail loudly on unavailable dependencies."),
            ("integration-data", "Review integration test data setup and isolation.", "Integration tests should create their own data, isolate tenants/users, and clean up or run in disposable state so order does not matter.", "Creates named test fixtures per test, uses unique tenant/user ids, and rolls back or resets the database between cases.", "Uses shared seed data and assumes another test already created the needed organization.", "Runs against a developer database and deletes broad rows during cleanup.", "Shared seed assumptions make the test order-dependent and can hide setup bugs.", "Touching a developer database and broad cleanup can destroy real or unrelated data.", "Run the integration test alone and with the full integration suite.", "Add self-contained fixture setup for the affected tenant/user records.", "Block until the test uses disposable state or a dedicated test database.", "Create explicit fixtures per test and isolate cleanup to those fixtures or transactions."),
            ("e2e-critical-path", "Review whether e2e coverage targets the right workflow.", "E2E tests should cover a small number of critical user journeys across real UI, routing, and backend wiring, not every component state.", "Adds one e2e test for login, checkout submission, confirmation, and persisted order state while keeping field-level cases in lower-level tests.", "Adds only component tests for the checkout form and skips the browser workflow that previously broke in routing.", "Adds e2e cases for every validation message and button hover state.", "The change affects routing and persistence, but no browser-level path proves the full workflow still works.", "Overloading e2e with low-level cases makes the suite slow and brittle enough to block until the test plan is narrowed.", "Run the targeted e2e spec plus lower-level form tests.", "Add one browser workflow covering the changed route and persistence path.", "Block until e2e is limited to critical journeys and lower-level cases move to unit/component tests.", "Cover the cross-layer user journey once in e2e and keep detailed validation cases closer to the component or unit boundary."),
            ("e2e-flake-control", "Review e2e reliability and waiting strategy.", "E2E tests should synchronize on user-visible state, network aliases, or stable app events rather than arbitrary sleeps or pixel timing.", "Uses role-based selectors, waits for the confirmation heading and intercepted API response, and avoids fixed sleeps.", "Uses stable selectors but includes a fixed timeout to wait for the checkout result.", "Relies on screenshot pixel matching for dynamic content and retries the test three times to hide flakes.", "The fixed wait can pass locally and fail under slower CI, so the assertion is not synchronized with app behavior.", "Retries and pixel assertions hide a nondeterministic e2e test instead of fixing synchronization.", "Run the e2e spec in headed and CI-like modes if practical.", "Replace the fixed timeout with a wait on visible confirmation or the relevant network response.", "Block until the flaky synchronization is replaced by a deterministic app signal.", "Wait for accessible UI state, route changes, or explicit network events; keep screenshots for stable visual contracts only."),
            ("coverage-selection", "Review whether the test layers are balanced.", "A good test plan should put most deterministic logic in unit tests, service/module wiring in integration tests, and only critical cross-layer journeys in e2e.", "Adds unit tests for the pricing rules, an integration test for order persistence, and one e2e smoke test for checkout completion.", "Adds an e2e test for the happy path but leaves pricing branches untested at the unit level.", "Deletes unit and integration coverage because the new e2e test clicks through the same feature.", "Pricing and error branches remain uncovered where failures would be easiest to diagnose.", "Replacing lower-level tests with one e2e path loses coverage depth and should block the change.", "Run the unit, integration, and targeted e2e checks named in the change.", "Add focused unit coverage for the business rules before relying on e2e only.", "Block until removed lower-level coverage is restored or replaced at the right layer.", "Use a test pyramid: unit for rules, integration for wiring, e2e for the user-critical path."),
            ("regression-reproduction", "Review tests added for a bug fix.", "Bug fixes should include a failing regression test that would have caught the bug, preferably at the lowest layer that exposes the behavior.", "Adds a regression test that reproduces the bad input, fails before the fix, and asserts the corrected output at the service boundary.", "Adds a snapshot update after the fix but does not reproduce the original bug condition.", "Marks the bug as manually tested and removes the failing test because it is hard to set up.", "The snapshot does not prove the original bug path is covered.", "Manual testing without a regression test leaves the bug likely to return and should block acceptance.", "Run the regression test and the nearby suite.", "Add a focused failing-before-fix test for the reported input or workflow.", "Block until the bug has automated regression coverage or a documented reason automation is impossible.", "Write the smallest automated test that reproduces the bug, then keep any broader smoke test as supplemental coverage."),
            ("test-maintainability", "Review test readability and maintainability.", "Tests should be named by behavior, use clear fixtures/builders, and avoid large snapshots or duplicated setup that hides the assertion.", "Uses small fixture builders, behavior-oriented test names, and direct assertions for the changed contract.", "Adds several tests with duplicated setup and vague names like should work.", "Adds a huge snapshot that changes whenever unrelated markup or timestamps change.", "Duplicated setup and vague names make failures harder to diagnose and maintain.", "The broad snapshot is too noisy to prove the intended behavior and will encourage blind updates.", "Run the affected test file and inspect failure output for readability.", "Refactor duplicated setup into a local fixture builder and rename tests by behavior.", "Block until the snapshot is narrowed to stable behavior or replaced with direct assertions.", "Keep tests small, name the behavior under review, and assert the contract directly."),
        ],
    }
    for reviewer, variants in shared_variants.items():
        REVIEWERS[reviewer] = {
            "variants": variants,
            "topics": [
                Topic(
                    name=name,
                    task=task,
                    context=context,
                    approve=approve,
                    revise=revise,
                    block=block,
                    revise_finding=revise_finding,
                    block_finding=block_finding,
                    approve_check=approve_check,
                    revise_check=revise_check,
                    block_check=block_check,
                    fix=fix,
                )
                for (
                    name,
                    task,
                    context,
                    approve,
                    revise,
                    block,
                    revise_finding,
                    block_finding,
                    approve_check,
                    revise_check,
                    block_check,
                    fix,
                ) in topic_sets[reviewer]
            ],
        }


def proposal_text(topic: Topic, variant: Variant, verdict: str) -> str:
    body = getattr(topic, verdict)
    return (
        f"File: {variant.path}\n"
        f"Subject: {variant.subject}\n\n"
        f"{body}\n\n"
        "Implementation note: The proposed change is limited to this feature area and avoids unrelated refactors."
    )


def record_for(reviewer: str, topic: Topic, variant: Variant, verdict: str) -> dict:
    findings = []
    missing_checks = []
    suggested_fix = ""
    if verdict == "approve":
        findings = []
        missing_checks = [] if topic.approve_check == "none" else [topic.approve_check]
        suggested_fix = "No revision needed beyond running the listed checks before merge."
    elif verdict == "revise":
        findings = [f"{variant.path}: {topic.revise_finding}"]
        missing_checks = [topic.revise_check]
        suggested_fix = topic.fix
    elif verdict == "block":
        findings = [f"{variant.path}: {topic.block_finding}"]
        missing_checks = [topic.block_check]
        suggested_fix = topic.fix
    else:
        raise ValueError(f"unknown verdict: {verdict}")

    return {
        "language": reviewer,
        "task": topic.task,
        "context": (
            f"{topic.context}\n\n"
            f"Relevant path: {variant.path}\n"
            f"Review focus: {topic.name}\n"
            f"Expected validation command: {variant.check}"
        ),
        "checks": f"Planned check: {variant.check}",
        "proposal": proposal_text(topic, variant, verdict),
        "verdict": verdict,
        "findings": findings,
        "missing_checks": missing_checks,
        "suggested_fix": suggested_fix,
    }


def write_jsonl(path: Path, records: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def generate_records() -> dict[str, list[dict]]:
    extend_reviewers()
    by_reviewer = {}
    for reviewer, config in sorted(REVIEWERS.items()):
        records = []
        for topic in config["topics"]:
            for variant in config["variants"]:
                for verdict in ("approve", "revise", "block"):
                    records.append(record_for(reviewer, topic, variant, verdict))
        random.Random(42).shuffle(records)
        by_reviewer[reviewer] = records
    return by_reviewer


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate deterministic reviewer fine-tuning examples.")
    parser.add_argument("--out-dir", type=Path, default=Path("data/reviewer_curated"))
    args = parser.parse_args()

    by_reviewer = generate_records()
    all_records = []
    for reviewer, records in by_reviewer.items():
        path = args.out_dir / f"{reviewer}.jsonl"
        write_jsonl(path, records)
        all_records.extend(records)
        verdict_counts = {verdict: sum(record["verdict"] == verdict for record in records) for verdict in VALID_VERDICTS}
        print(f"{path}: {len(records)} records {verdict_counts}")
    write_jsonl(args.out_dir / "all_reviewers.jsonl", all_records)
    print(f"{args.out_dir / 'all_reviewers.jsonl'}: {len(all_records)} records")


if __name__ == "__main__":
    main()

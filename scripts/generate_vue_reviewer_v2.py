#!/usr/bin/env python
from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Scenario:
    scenario_id: str
    path: str
    subject: str
    check: str
    context: str
    approve: str
    revise: str
    block: str
    revise_finding: str
    block_finding: str
    revise_check: str
    block_check: str
    fix: str


SCENARIOS = [
    Scenario(
        "vue-script-setup-props",
        "src/components/ProjectCard.vue",
        "typed props in a project summary card",
        "npm run test -- ProjectCard && npm run typecheck",
        "Vue components in this repo use Vue 3, TypeScript, and <script setup>. Props should be typed with named interfaces when reused and defaults should use withDefaults only when a default is real product behavior.",
        "Defines a ProjectCardProps interface, uses defineProps<ProjectCardProps>(), keeps display formatting in a computed value, and adds a focused component test for the optional owner label.",
        "Defines props inline but leaves owner as any because the API response is not fully typed yet. The template reads owner.name directly.",
        "Replaces defineProps typing with an untyped props object and relies on runtime checks in the template to avoid errors.",
        "owner is typed as any even though the template reads owner.name, so the component can drift from the API contract.",
        "The component removed compile-time prop coverage and now depends on runtime template checks for required data shape.",
        "Add type coverage for the owner shape and a component test for missing owner.",
        "Block until defineProps is typed and required display fields are represented in TypeScript.",
        "Model the prop shape explicitly and keep unknown data at the API/client boundary, not inside the component.",
    ),
    Scenario(
        "vue-typed-emits",
        "src/components/BillingPlanPicker.vue",
        "typed emits for plan selection",
        "npm run test -- BillingPlanPicker && npm run typecheck",
        "Vue components should type emits with named event payloads. Parent components should receive domain IDs or typed objects, not raw DOM events.",
        "Uses defineEmits<{ select: [planId: string] }>(), emits the selected plan id, and tests keyboard and click selection.",
        "Uses defineEmits but emits the whole plan object with an untyped nested provider payload.",
        "Emits the raw click event and expects the parent to inspect dataset attributes to find the plan.",
        "The emitted payload includes untyped provider fields that the parent should not depend on.",
        "Emitting DOM events leaks template structure into parent logic and breaks the component contract.",
        "Add an emit payload test that asserts only the plan id is emitted.",
        "Block until the emitted event has a typed domain payload instead of a DOM event.",
        "Type the emit contract and send the smallest domain payload the parent needs.",
    ),
    Scenario(
        "vue-composable-boundary",
        "src/composables/useProjectSearch.ts",
        "search composable state boundary",
        "npm run test -- useProjectSearch && npm run typecheck",
        "Composables should coordinate reactive state and call typed API clients. They should not duplicate backend parsing or embed component-specific rendering decisions.",
        "Keeps query/loading/error/results in the composable, delegates request parsing to searchProjects(), and exposes a small typed state object.",
        "Moves fetch into searchProjects() but still validates response shape inside the composable with ad hoc property checks.",
        "Combines fetch, response parsing, toast rendering, and component-specific empty text in one composable.",
        "Response validation still lives in the composable instead of the typed API client boundary.",
        "The composable mixes transport, parsing, and rendering policy, making it hard to reuse or test.",
        "Add a test for loading/error transitions and move response validation coverage to the API client.",
        "Block until rendering decisions and transport parsing are separated from composable state.",
        "Keep the composable focused on reactive state and delegate API contract parsing to the client module.",
    ),
    Scenario(
        "vue-api-client-boundary",
        "src/views/ProjectSettingsView.vue",
        "component data loading through API client",
        "npm run test -- ProjectSettingsView && npm run typecheck",
        "Views should call composables or typed API clients. Raw fetch, URL building, and error mapping should not live in .vue templates or event handlers.",
        "Calls useProjectSettings(projectId), which uses a typed API client and exposes explicit loading/error/save state to the view.",
        "Moves fetch into a helper but still constructs the settings URL in the view from route params.",
        "Runs raw fetch inside onMounted in the view and parses untyped JSON before assigning it to reactive state.",
        "The view still owns URL construction, so routing and transport details remain coupled to UI rendering.",
        "Raw fetch plus untyped JSON in the view bypasses the API-client boundary and weakens type coverage.",
        "Add a component test that exercises the composable contract and route parameter handling.",
        "Block until fetch, parsing, and error mapping leave the view component.",
        "Route data through a typed composable/API client and keep the view responsible for rendering and events.",
    ),
    Scenario(
        "vue-scoped-style-leak",
        "src/components/StatusBadge.vue",
        "scoped style behavior",
        "npm run test -- StatusBadge && npm run typecheck",
        "Component styles should be scoped or use a local module/class convention. A component should not introduce broad global selectors unless the design system owns them.",
        "Keeps styles scoped, uses a local status class map, and avoids changing global badge or button selectors.",
        "Uses scoped styles but adds :global(.badge) to override padding for this one component.",
        "Adds an unscoped style block that changes .button and .badge across the app.",
        "The global badge override lets a local component leak styling into unrelated badge instances.",
        "Unscoped .button and .badge rules can change unrelated UI and should block the component change.",
        "Add a visual/component regression check for another badge instance.",
        "Block until local component styles cannot affect unrelated buttons or badges.",
        "Keep styling scoped to the component or move shared style changes into the design-system layer.",
    ),
    Scenario(
        "vue-loading-error-empty",
        "src/views/SearchResultsView.vue",
        "loading, error, and empty states",
        "npm run test -- SearchResultsView && npm run typecheck",
        "Vue views should represent loading, empty, and error states explicitly without hiding unrelated page chrome.",
        "Renders scoped loading, empty, and error regions while preserving the page shell and last successful search metadata where appropriate.",
        "Adds an error message but leaves stale result rows visible without indicating they are stale.",
        "Uses a full-page loading overlay for the results panel and blocks navigation/sidebar controls during every search.",
        "The error state can present stale results as current results.",
        "A full-page overlay for a panel fetch blocks unrelated UI and makes the app feel broken.",
        "Add tests for loading, empty, error, and stale-results behavior.",
        "Block until the loading state is scoped to the affected results region.",
        "Render state at the results boundary and make stale data explicit when it remains visible.",
    ),
    Scenario(
        "vue-accessible-dialog",
        "src/components/InviteMemberDialog.vue",
        "accessible dialog controls",
        "npm run test -- InviteMemberDialog && npm run typecheck",
        "Dialogs and icon-only controls need accessible names, focus behavior, and semantic buttons. ARIA should describe state, not paper over non-semantic markup.",
        "Uses a semantic dialog wrapper, gives the icon-only close button an aria-label, and tests keyboard close behavior.",
        "Adds a visible dialog title but leaves the icon-only close button unnamed.",
        "Builds the dialog with div click handlers, no focus management, and no keyboard close path.",
        "The close button lacks an accessible name, so screen reader users cannot identify it.",
        "The dialog is not keyboard accessible and relies on non-semantic click handlers.",
        "Add accessibility assertions for the close button and keyboard dismissal.",
        "Block until the dialog can be operated with keyboard and semantic controls.",
        "Use semantic buttons, name icon-only controls, and test keyboard behavior.",
    ),
    Scenario(
        "vue-watch-effect-loop",
        "src/composables/useBillingPreview.ts",
        "watch dependencies and refetch behavior",
        "npm run test -- useBillingPreview && npm run typecheck",
        "Watchers should depend on stable refs/computed values and should not refetch on every render or mutation loop.",
        "Uses a computed request key, watches that key, cancels stale requests, and tests that one query change triggers one fetch.",
        "Adds a watchEffect that works in manual testing but refetches when unrelated reactive state changes.",
        "Watches the whole form object deeply and mutates that object inside the watcher after every response.",
        "watchEffect depends on too much reactive state and can refetch for unrelated UI changes.",
        "The deep watcher mutates its own dependency and can create repeated fetch loops.",
        "Add a test proving unrelated form changes do not refetch billing preview.",
        "Block until the watcher cannot loop by mutating its own dependency.",
        "Watch a stable computed key and keep response state separate from request inputs.",
    ),
    Scenario(
        "vue-form-validation",
        "src/components/ProfileForm.vue",
        "form validation and submit state",
        "npm run test -- ProfileForm && npm run typecheck",
        "Vue forms should keep controlled state predictable, report validation near the field, and derive submit payloads from current reactive state.",
        "Uses typed reactive form state, field-level validation messages, disabled submit while saving, and a tested server-error branch.",
        "Adds validation but only reports all failures in a top-level alert after submit.",
        "Builds the submit payload from an initial props copy and ignores later user edits in reactive state.",
        "Validation is too far from the fields, making correction harder and leaving field state ambiguous.",
        "Submitting from stale props can send old values and lose the user's edits.",
        "Add tests for field-level validation messages and server-error rendering.",
        "Block until submit derives payload from current reactive form state.",
        "Keep validation near fields and compute the submit payload from current state at submit time.",
    ),
    Scenario(
        "vue-test-coverage",
        "src/components/FeatureFlagToggle.vue",
        "component test coverage for changed behavior",
        "npm run test -- FeatureFlagToggle && npm run typecheck",
        "Reviewer feedback should require tests at the smallest useful behavior boundary plus one integration path when wiring changes.",
        "Adds component tests for enabled, disabled, saving, and failed-save states, plus a typed emit assertion.",
        "Adds only a snapshot test after changing save and failed-save behavior.",
        "Deletes the failed-save test because the new optimistic update makes it hard to assert.",
        "The changed behavior is not covered by assertions; a snapshot is too broad to prove save semantics.",
        "Deleting failed-save coverage hides a user-visible regression path and should block the change.",
        "Add focused tests for failed save and optimistic rollback.",
        "Block until removed failure-path coverage is restored or replaced.",
        "Test the behavior branches directly instead of relying on snapshots.",
    ),
]


def response_for(scenario: Scenario, verdict: str, variant: int, index: int) -> dict:
    if verdict == "approve":
        findings: list[str] = []
        missing_checks = [f"Run {scenario.check} before merge."]
        suggested_fix = "No revision needed beyond running the listed checks before merge."
        proposal = scenario.approve
    elif verdict == "revise":
        findings = [f"{scenario.path}: {scenario.revise_finding}"]
        missing_checks = [scenario.revise_check]
        suggested_fix = scenario.fix
        proposal = scenario.revise
    elif verdict == "block":
        findings = [f"{scenario.path}: {scenario.block_finding}"]
        missing_checks = [scenario.block_check]
        suggested_fix = scenario.fix
        proposal = scenario.block
    else:
        raise ValueError(f"unknown verdict: {verdict}")

    return {
        "language": "vue-reviewer",
        "scenario_id": scenario.scenario_id,
        "quality_tags": ["vue3", "typescript", "script-setup", verdict],
        "task": (
            f"Review Vue 3 TypeScript {scenario.subject} change "
            f"case {index} variant {variant + 1} and decide whether it should be approved, revised, or blocked."
        ),
        "context": (
            f"{scenario.context}\n\n"
            f"Relevant path: {scenario.path}\n"
            "Target stack: Vue 3, TypeScript, <script setup>, Composition API.\n"
            f"Scenario: {scenario.scenario_id}"
        ),
        "checks": f"Expected validation: {scenario.check}",
        "proposal": (
            f"File: {scenario.path}\n"
            f"Subject: {scenario.subject}\n\n"
            f"{proposal}\n\n"
            f"Implementation note {index}: the change is limited to this component/composable and avoids unrelated refactors."
        ),
        "verdict": verdict,
        "findings": findings,
        "missing_checks": missing_checks,
        "suggested_fix": suggested_fix,
    }


def generate_records() -> list[dict]:
    records = []
    index = 1
    for scenario in SCENARIOS:
        for verdict in ("approve", "revise", "block"):
            for variant in range(3):
                row = response_for(scenario, verdict, variant, index)
                row["variant_id"] = f"{scenario.scenario_id}-{verdict}-{variant + 1}"
                records.append(row)
                index += 1
    random.Random(42).shuffle(records)
    return records


def write_jsonl(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for row in rows:
            f.write(json.dumps(row, ensure_ascii=False) + "\n")


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate focused Vue reviewer v2 examples.")
    parser.add_argument("--out", type=Path, default=Path("data/reviewer_v2_curated/vue-reviewer.jsonl"))
    args = parser.parse_args()

    records = generate_records()
    write_jsonl(args.out, records)
    print(f"Wrote {len(records)} records to {args.out}")


if __name__ == "__main__":
    main()

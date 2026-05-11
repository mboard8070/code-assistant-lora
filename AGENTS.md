# Agent Rules

These rules come from the prior Claude memory files and apply to documentation, code, training notes, and repo maintenance.

## Writing Rules

- Do not use em dashes. Use periods, commas, colons, or rewrite the sentence.
- Avoid AI prose tells: generic grand openings, perfectly balanced coverage, formulaic intro-body-conclusion structure, and repeated 3-item or 5-item lists.
- Avoid the blacklist words and phrases from the Claude memory writing rules.
- Start specific. Do not mirror the prompt back in the first sentence.
- Make concrete claims tied to files, runs, evals, commands, or observed behavior.
- Never stretch the truth. If a claim is not verified, either verify it or leave it out.
- Prefer concise prose over decorative structure. Use bullets only when they make the information easier to scan.

## Coding Rules

- Read the existing code before changing a pattern. Do not assume the convention.
- Follow the existing repo style before adding new abstractions.
- Keep code small and focused. Avoid bloated helpers, broad rewrites, or speculative architecture.
- Verification is required. Run the narrowest useful check after a code change, then broaden when the risk is shared or user-facing.
- Do not let agents or scripts rewrite their own prompts, security policy, or tool permissions.
- Do not skirt security boundaries to make a task easier.

## Secret Handling

- Never read, cat, sed, print, or log files that may contain API keys, tokens, credentials, or `.env` values.
- Only check whether secret files or variables exist. Do not inspect their contents.
- Safe checks include filename matches, key-name listings, or counts that do not reveal values.
- Never rely on regex redaction for secrets. Treat arbitrary secret formats as unredactable.

## Training Documentation

- Every training run needs a repo-visible log trail.
- Behavior eval JSONL files belong in `logs/` as `logs/eval-<run-name>.jsonl`.
- Record training results with concrete adapter path, data path, step count, eval loss, behavior score, pass list, fail list, and interpretation.
- Select adapters by behavior eval first, not eval loss alone.

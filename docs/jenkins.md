# Jenkins Integration

This repository includes a declarative `Jenkinsfile` for Jenkins or a GitLab-connected
Jenkins multibranch pipeline.

## Pipeline Stages

- Install the Python package in an isolated `.venv-ci` environment.
- Run Ruff over `src` and `tests`.
- Run the Python unit test suite with `pytest`.
- Run deterministic `code-assistant review` and `code-assistant test --dry-run` against the changed range.
- Run reviewer regression fixtures from `evals/reviewer_regression`.
- Build the Vue console in `frontend/` when `frontend/package-lock.json` is present.
- Archive JSON/log/markdown artifacts under `artifacts/`.

The Jenkins pipeline does not train LoRA adapters. Training remains a GPU/Spark workflow
because it needs local model weights, CUDA, and run-specific data decisions.

## Jenkins Setup

1. Install Jenkins with Git, Pipeline, and a Python 3.11+ runtime available to agents.
2. Add Node.js 20+ to agents if the `Frontend Build` stage should run.
3. Create a multibranch pipeline or pipeline job pointed at:

```text
https://gitlab.com/mboard8070/code-assistant-lora
```

4. Configure Jenkins to use the repository `Jenkinsfile`.
5. In GitLab, add a webhook or Jenkins integration that triggers builds on merge requests and pushes.

For merge request builds, Jenkins should expose `CHANGE_TARGET`. The pipeline uses that target
branch to compute the review base. For branch builds, it falls back to `HEAD~1`.

## Artifacts

Jenkins archives:

```text
artifacts/code-assistant/
artifacts/reviewer-regression.json
```

These artifacts are the CI handoff for review findings, test-plan output, and deterministic
reviewer regression results.

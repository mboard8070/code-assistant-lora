from __future__ import annotations

import json

from code_assistant_lora.cli import detect_test_commands, retrieve_context, review_diff


def test_review_diff_reports_structured_findings() -> None:
    diff = """diff --git a/app.py b/app.py
--- a/app.py
+++ b/app.py
@@ -1,2 +1,4 @@
 def handler():
+    api_key = "secret-value"
+    print("debug")
     return True
"""

    findings = review_diff(diff)

    assert [finding.title for finding in findings] == [
        "Possible hard-coded secret",
        "Debug output added",
    ]
    assert findings[0].severity == "high"
    assert findings[0].file == "app.py"
    assert findings[0].line == 2


def test_retrieve_context_scores_matching_files(tmp_path) -> None:
    (tmp_path / "src").mkdir()
    (tmp_path / "src" / "billing.py").write_text(
        "def calculate_invoice_total():\n    return 42\n",
        encoding="utf-8",
    )
    (tmp_path / "README.md").write_text("Unrelated documentation\n", encoding="utf-8")

    context = retrieve_context(tmp_path, "fix invoice total calculation", limit=2)

    assert context
    assert context[0]["path"] == "src/billing.py"
    assert "calculate_invoice_total" in context[0]["excerpt"]


def test_detect_test_commands_uses_package_scripts_and_pytest(tmp_path) -> None:
    (tmp_path / "package.json").write_text(
        json.dumps({"scripts": {"test": "vitest", "build": "vite build"}}),
        encoding="utf-8",
    )
    (tmp_path / "pyproject.toml").write_text("[project]\nname = 'demo'\n", encoding="utf-8")

    commands = detect_test_commands(tmp_path, ["src/app.py"])

    assert ["npm", "test"] in commands
    assert ["npm", "run", "build"] in commands
    assert any(command[-2:] == ["-m", "pytest"] for command in commands)

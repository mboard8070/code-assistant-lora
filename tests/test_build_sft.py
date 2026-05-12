from __future__ import annotations

import json

import pytest

from code_assistant_lora.build_sft import SYSTEM_PROMPT, load_records, to_messages, write_jsonl


def test_load_records_normalizes_optional_input(tmp_path):
    source = tmp_path / "examples.jsonl"
    source.write_text(
        json.dumps({"instruction": "Fix the bug.", "output": "Patch applied."}) + "\n",
        encoding="utf-8",
    )

    assert load_records(source) == [
        {"instruction": "Fix the bug.", "input": "", "output": "Patch applied."}
    ]


def test_load_records_rejects_missing_required_keys(tmp_path):
    source = tmp_path / "examples.jsonl"
    source.write_text(json.dumps({"instruction": "Fix the bug."}) + "\n", encoding="utf-8")

    with pytest.raises(ValueError, match="missing required keys"):
        load_records(source)


def test_to_messages_includes_context_when_present():
    record = {
        "instruction": "Update the helper.",
        "input": "Existing helper uses pathlib.",
        "output": "Use pathlib in the patch.",
    }

    messages = to_messages(record)["messages"]

    assert messages[0] == {"role": "system", "content": SYSTEM_PROMPT}
    assert messages[1]["role"] == "user"
    assert messages[1]["content"] == "Update the helper.\n\nContext:\nExisting helper uses pathlib."
    assert messages[2] == {"role": "assistant", "content": "Use pathlib in the patch."}


def test_write_jsonl_creates_parent_and_writes_utf8(tmp_path):
    out = tmp_path / "processed" / "train.jsonl"
    records = [{"messages": [{"role": "assistant", "content": "Use café in docs."}]}]

    write_jsonl(out, records)

    assert out.exists()
    assert json.loads(out.read_text(encoding="utf-8")) == records[0]

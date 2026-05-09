from __future__ import annotations

import argparse
import json
import re
from pathlib import Path


DEFAULT_EXTENSIONS = {
    ".py",
    ".ts",
    ".tsx",
    ".js",
    ".jsx",
    ".md",
    ".toml",
    ".json",
    ".yaml",
    ".yml",
}

EXCLUDED_DIRS = {
    ".git",
    ".venv",
    "venv",
    "node_modules",
    "__pycache__",
    ".pytest_cache",
    ".ruff_cache",
    "dist",
    "build",
    ".next",
    "outputs",
    "checkpoints",
}

SECRET_PATTERNS = [
    re.compile(r"sk-[A-Za-z0-9_-]{20,}"),
    re.compile(r"(api[_-]?key|secret|token|password)\s*[:=]\s*['\"][^'\"]{8,}", re.I),
    re.compile(r"-----BEGIN (RSA |OPENSSH |EC )?PRIVATE KEY-----"),
]


def should_skip(path: Path, root: Path, max_bytes: int, extensions: set[str]) -> bool:
    rel_parts = path.relative_to(root).parts
    if any(part in EXCLUDED_DIRS for part in rel_parts):
        return True
    if path.suffix not in extensions:
        return True
    try:
        return path.stat().st_size > max_bytes
    except OSError:
        return True


def looks_sensitive(text: str) -> bool:
    return any(pattern.search(text) for pattern in SECRET_PATTERNS)


def iter_records(root: Path, max_bytes: int, extensions: set[str]):
    for path in sorted(root.rglob("*")):
        if not path.is_file() or should_skip(path, root, max_bytes, extensions):
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            continue
        if looks_sensitive(text):
            continue
        rel = path.relative_to(root).as_posix()
        yield {
            "path": rel,
            "extension": path.suffix,
            "bytes": len(text.encode("utf-8")),
            "text": text,
        }


def main() -> None:
    parser = argparse.ArgumentParser(description="Scan a repo for LoRA dataset candidate chunks.")
    parser.add_argument("repo", type=Path, help="Repository path to scan")
    parser.add_argument("--out", type=Path, required=True, help="Output JSONL path")
    parser.add_argument("--max-file-bytes", type=int, default=120_000)
    parser.add_argument(
        "--extensions",
        nargs="*",
        default=sorted(DEFAULT_EXTENSIONS),
        help="File extensions to include",
    )
    args = parser.parse_args()

    repo = args.repo.expanduser().resolve()
    out = args.out.expanduser().resolve()
    out.parent.mkdir(parents=True, exist_ok=True)
    extensions = set(args.extensions)

    count = 0
    with out.open("w", encoding="utf-8") as f:
        for record in iter_records(repo, args.max_file_bytes, extensions):
            f.write(json.dumps(record, ensure_ascii=False) + "\n")
            count += 1

    print(f"Wrote {count} records to {out}")


if __name__ == "__main__":
    main()

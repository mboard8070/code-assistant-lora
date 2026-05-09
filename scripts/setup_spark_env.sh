#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
VENV_DIR="${VENV_DIR:-$PROJECT_DIR/.venv-spark}"
PYTHON_BIN="${PYTHON_BIN:-python3.12}"

cd "$PROJECT_DIR"

uv venv "$VENV_DIR" --python "$PYTHON_BIN"
uv pip install --python "$VENV_DIR/bin/python" -e ".[spark,qlora,dev]"

"$VENV_DIR/bin/python" - <<'PY'
import torch

print(f"torch={torch.__version__}")
print(f"cuda_available={torch.cuda.is_available()}")
if torch.cuda.is_available():
    print(f"cuda_device={torch.cuda.get_device_name(0)}")
PY

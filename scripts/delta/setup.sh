#!/bin/bash
# One-time setup on the Delta LOGIN node (no GPU, no charge). Safe to rerun: finished steps
# are skipped. Run from the repo copy:  bash scripts/delta/setup.sh
set -euo pipefail
source "$(dirname "$0")/env.sh"
cd "$ODTR_REPO"
mkdir -p "$ODTR_LOGS" "$ODTR_OUT" "$UV_CACHE_DIR" "$HF_HOME" "$ODTR_FAST"

echo "== 1/5 uv"
command -v uv >/dev/null || curl -LsSf https://astral.sh/uv/install.sh | sh
uv --version

echo "== 2/5 project environment in $UV_PROJECT_ENVIRONMENT (Python 3.12, torch, retrieval extra)"
uv sync --extra retrieval
odtr_run python -c "import torch; print('torch', torch.__version__, 'CUDA build', torch.version.cuda)"

echo "== 3/5 vLLM environment in $VLLM_ENV (version from configs/models.yaml)"
eval "$(odtr_check model-info qwen3-8b-vllm)"
if [ ! -x "$VLLM_ENV/bin/vllm" ] || [ "$(vllm_version 2>/dev/null)" != "$BACKEND_VERSION" ]; then
  uv venv --python 3.12 "$VLLM_ENV"
  uv pip install --python "$VLLM_ENV/bin/python" "vllm==$BACKEND_VERSION"
fi
echo "vllm $(vllm_version) installed; timing one import (the first one also compiles bytecode):"
time "$VLLM_ENV/bin/python" -c "import vllm, torch; print('torch', torch.__version__, 'CUDA build', torch.version.cuda)"

echo "== 4/5 models at their pinned revisions (about 21 GB)"
odtr_run python - <<'EOF'
from huggingface_hub import snapshot_download
from odtr.config import load_models
m = load_models()
for group, key in [("embedders", "qwen3-embedding-0.6b"), ("selectors", "qwen3-8b-vllm"),
                   ("selectors", "qwen3-1.7b-vllm")]:
    e = m[group][key]
    print(key, "->", snapshot_download(e["model_id"], revision=e["revision"]), flush=True)
EOF
odtr_check models-cached qwen3-embedding-0.6b qwen3-8b-vllm qwen3-1.7b-vllm

echo "== 5/5 data matches WS-B's"
odtr_check data

echo "Setup done. Next: bash scripts/delta/dryrun.sh"

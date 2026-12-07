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

echo "== 4/5 every Hugging Face-pinned model in configs/models.yaml, at its revision"
# Selectors, the generator and the embedders (about 30 GB with Qwen3-4B and Tool-Embed). Already
# downloaded snapshots are skipped, so adding a model to models.yaml and rerunning is enough.
odtr_run python - <<'PY'
import subprocess, sys
from huggingface_hub import snapshot_download
from odtr.config import load_models
keys = subprocess.run([sys.executable, "scripts/delta/check.py", "hf-models"], check=True,
                      capture_output=True, text=True).stdout.split()
entries = {k: e for group in load_models().values() for k, e in group.items()}
for key in keys:
    e = entries[key]
    print(key, "->", snapshot_download(e["model_id"], revision=e["revision"]), flush=True)
PY
odtr_check models-cached
# E-B1 only (WS-B's -inst retrievers): the raw ToolRet query files, at the revision in
# docs/replication.md section 8.
odtr_run python -c "
from huggingface_hub import snapshot_download
print(snapshot_download('mangopy/ToolRet-Queries', repo_type='dataset',
      revision='b8c76ad3349ff17497b6bdb28bb5b8f61a0f6445',
      local_dir='$ODTR_DATA_ROOT/raw/toolret/queries'))"

echo "== 5/5 data matches WS-B's"
odtr_check data

echo "Setup done. Next: bash scripts/delta/dryrun.sh"

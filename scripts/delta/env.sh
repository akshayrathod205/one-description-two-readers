# Settings shared by every Delta script (docs/serving.md section 9). Source it, don't run it:
#   source scripts/delta/env.sh
# Everything large (packages, models, data, runs) lives under $ODTR on /work/hdd, never in the
# 100 GB home directory. No secrets here: Delta needs no API key.

export ODTR="${ODTR:-/work/hdd/bjff/$USER/odtr}"
export ODTR_REPO="$ODTR/repo"
export ODTR_DATA_ROOT="$ODTR_REPO/data"
export ODTR_LOGS="$ODTR/logs"   # job logs (the #SBATCH --output lines point here)
export ODTR_OUT="$ODTR/out"     # one archive per job, fetched with a single scp
export UV_CACHE_DIR="$ODTR/uv-cache"
export UV_PYTHON_INSTALL_DIR="$ODTR/uv-python"
export HF_HOME="$ODTR/hf"
export VLLM_ENV="$ODTR/vllm-env"  # vLLM pins its own torch, so it gets its own environment
export PATH="$HOME/.local/bin:$PATH"

# `uv run` must not change the environment inside a job: setup.sh syncs it once.
odtr_run() { uv run --no-sync "$@"; }
odtr_check() { uv run --no-sync python "$ODTR_REPO/scripts/delta/check.py" "$@"; }

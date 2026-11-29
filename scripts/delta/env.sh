# Settings shared by every Delta script (docs/serving.md section 9). Source it, don't run it:
#   source scripts/delta/env.sh
# Everything large (packages, models, data, runs) lives under $ODTR on /work/hdd, never in the
# 100 GB home directory. The two Python environments live on the NVMe filesystem instead
# ($ODTR_FAST): importing vLLM from /work/hdd took about 14 minutes (2026-11-28), time a GPU job
# would pay before doing any work. No secrets here: Delta needs no API key.

export ODTR="${ODTR:-/work/hdd/bjff/$USER/odtr}"
export ODTR_FAST="${ODTR_FAST:-/work/nvme/bjff/$USER/odtr}"
export ODTR_REPO="$ODTR/repo"
export ODTR_DATA_ROOT="$ODTR_REPO/data"
export ODTR_LOGS="$ODTR/logs"   # job logs (the #SBATCH --output lines point here)
export ODTR_OUT="$ODTR/out"     # one archive per job, fetched with a single scp
export UV_CACHE_DIR="$ODTR/uv-cache"
export UV_PYTHON_INSTALL_DIR="$ODTR/uv-python"
export HF_HOME="$ODTR/hf"
export UV_PROJECT_ENVIRONMENT="$ODTR_FAST/venv"  # the project's packages (instead of repo/.venv)
export UV_LINK_MODE=copy  # the uv cache is on another filesystem, so copy instead of hard-linking
export VLLM_ENV="$ODTR_FAST/vllm-env"  # vLLM pins its own torch, so it gets its own environment
export PATH="$HOME/.local/bin:$PATH"
# vLLM samples with FlashInfer by default, whose prebuilt kernels aren't installed; on a GPU node it
# then tries to compile them and fails (no nvcc/ninja; job 24730571, 2026-11-29). Use the PyTorch
# sampler instead. Results are unchanged: every call uses temperature 0 (greedy).
export VLLM_USE_FLASHINFER_SAMPLER=0

# `uv run` must not change the environment inside a job: setup.sh syncs it once.
odtr_run() { uv run --no-sync "$@"; }
odtr_check() { uv run --no-sync python "$ODTR_REPO/scripts/delta/check.py" "$@"; }
# The installed vLLM version, read from its metadata: instant, unlike `import vllm`.
vllm_version() { "$VLLM_ENV/bin/python" -c "from importlib.metadata import version; print(version('vllm'))"; }

#!/bin/bash
# WS-B's Qwen3-Embedding-0.6B rankings (docs/replication.md section 6) on one A40, for the views
# in VIEWS (default: all five static index views). `bash scripts/delta/submit.sh embed` checks
# first and submits one 1-hour job per view still missing: short jobs start sooner (Slurm
# backfill) and run in parallel. Each view writes only its own files. Resumable.
#SBATCH --job-name=odtr-embed
#SBATCH --account=bjff-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=32g
#SBATCH --time=02:00:00
#SBATCH --output=/work/hdd/bjff/%u/odtr/logs/%x-%j.log
set -euo pipefail
VIEWS="${VIEWS:-d0 d0_func d0_tags d0_whenlim dfull}"
source "$SLURM_SUBMIT_DIR/scripts/delta/env.sh"
cd "$ODTR_REPO"
export HF_HUB_OFFLINE=1   # use the pinned snapshot downloaded by setup.sh
echo "job $SLURM_JOB_ID on $(hostname), $(date -Is): views $VIEWS"

# Stop within seconds, before loading anything, if the inputs are wrong or the GPU is missing.
odtr_check data
odtr_check models-cached qwen3-embedding-0.6b
odtr_run python -c "import torch; assert torch.cuda.is_available(), 'no GPU visible: stopping'; print(torch.cuda.get_device_name(0), 'CUDA', torch.version.cuda)"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

# The log should show `encoder: Qwen/Qwen3-Embedding-0.6B on cuda:0, fp32` for each view.
view_args=()
for v in $VIEWS; do view_args+=(--view "$v"); done
odtr_run odtr retrieval build --retriever qwen3-emb "${view_args[@]}"

# One archive per job for WS-B (about 6 MB per view): ranking caches, source.json, this log.
cd "$ODTR_DATA_ROOT"
files=()
for v in $VIEWS; do files+=("cache/qwen3-emb/$v.parquet" "indexes/qwen3-emb/$v/source.json"); done
OUT="$ODTR_OUT/qwen3-emb-${VIEWS// /+}-$SLURM_JOB_ID.tgz"
tar czf "$OUT" "${files[@]}" -C "$ODTR_LOGS" "$SLURM_JOB_NAME-$SLURM_JOB_ID.log"
echo "done $(date -Is): $OUT ($(du -h "$OUT" | cut -f1))"

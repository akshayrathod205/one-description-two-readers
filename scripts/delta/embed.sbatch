#!/bin/bash
# WS-B's Qwen3-Embedding-0.6B rankings for the five static index views (docs/replication.md
# section 6), on one A40. Submit with `bash scripts/delta/submit.sh embed`, which checks first.
# Resumable: views whose document embeddings exist are not re-embedded.
#SBATCH --job-name=odtr-embed
#SBATCH --account=bjff-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=32g
#SBATCH --time=02:00:00
#SBATCH --output=/work/hdd/bjff/%u/odtr/logs/%x-%j.log
set -euo pipefail
source "$SLURM_SUBMIT_DIR/scripts/delta/env.sh"
cd "$ODTR_REPO"
export HF_HUB_OFFLINE=1   # use the pinned snapshot downloaded by setup.sh
echo "job $SLURM_JOB_ID on $(hostname), $(date -Is)"

# Stop within seconds, before loading anything, if the inputs are wrong or the GPU is missing.
odtr_check data
odtr_check models-cached qwen3-embedding-0.6b
odtr_run python -c "import torch; assert torch.cuda.is_available(), 'no GPU visible: stopping'; print(torch.cuda.get_device_name(0), 'CUDA', torch.version.cuda)"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

# The log should show `encoder: Qwen/Qwen3-Embedding-0.6B on cuda:0, fp32` for each view.
odtr_run odtr retrieval build --retriever qwen3-emb \
  --view d0 --view d0_func --view d0_tags --view d0_whenlim --view dfull

# One archive for WS-B (about 30 MB): ranking caches, source.json files, this log.
cd "$ODTR_DATA_ROOT"
OUT="$ODTR_OUT/qwen3-emb-$SLURM_JOB_ID.tgz"
tar czf "$OUT" cache/qwen3-emb indexes/qwen3-emb/*/source.json \
  -C "$ODTR_LOGS" "odtr-embed-$SLURM_JOB_ID.log"
echo "done $(date -Is): $OUT ($(du -h "$OUT" | cut -f1))"

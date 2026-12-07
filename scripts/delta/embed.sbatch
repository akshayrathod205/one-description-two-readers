#!/bin/bash
# WS-B's dense rankings (docs/replication.md sections 6 and 8) for one retriever on one A40, for
# the views in VIEWS. `bash scripts/delta/submit.sh embed <retriever> [views]` checks first and
# submits one job per view still missing: each view takes about 15 minutes, so every job ends
# well under the 60-minute limit, short jobs start sooner (Slurm backfill), and they run in
# parallel. Each view writes only its own files. Resumable: rerunning skips built views.
# The retriever's embedder comes from configs/base.yaml (qwen3-emb, qwen3-emb-inst, tool-embed).
#SBATCH --job-name=odtr-embed
#SBATCH --account=bjff-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=32g
#SBATCH --time=00:50:00
#SBATCH --output=/work/hdd/bjff/%u/odtr/logs/%x-%j.log
set -euo pipefail
: "${RETRIEVER:?pass RETRIEVER, e.g. via scripts/delta/submit.sh}"
: "${VIEWS:?pass VIEWS, e.g. via scripts/delta/submit.sh}"
source "$SLURM_SUBMIT_DIR/scripts/delta/env.sh"
cd "$ODTR_REPO"
export HF_HUB_OFFLINE=1   # use the pinned snapshot downloaded by setup.sh
echo "job $SLURM_JOB_ID on $(hostname), $(date -Is): $RETRIEVER on $VIEWS"

# Stop within seconds, before loading anything, if the inputs are wrong or the GPU is missing.
odtr_check data
odtr_check models-cached "$(odtr_check embedder "$RETRIEVER")"
odtr_check embed-todo "$RETRIEVER" $VIEWS
odtr_run python -c "import torch; assert torch.cuda.is_available(), 'no GPU visible: stopping'; print(torch.cuda.get_device_name(0), 'CUDA', torch.version.cuda)"
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader

# The log should show `encoder: <model> on cuda:0, fp32` for each view.
view_args=()
for v in $VIEWS; do view_args+=(--view "$v"); done
odtr_run odtr retrieval build --retriever "$RETRIEVER" "${view_args[@]}"

# One archive per job for WS-B (about 6 MB per view): ranking caches, source.json, this log.
cd "$ODTR_DATA_ROOT"
files=()
for v in $VIEWS; do files+=("cache/$RETRIEVER/$v.parquet" "indexes/$RETRIEVER/$v/source.json"); done
OUT="$ODTR_OUT/$RETRIEVER-${VIEWS// /+}-$SLURM_JOB_ID.tgz"
tar czf "$OUT" "${files[@]}" -C "$ODTR_LOGS" "$SLURM_JOB_NAME-$SLURM_JOB_ID.log"
echo "done $(date -Is): $OUT ($(du -h "$OUT" | cut -f1))"

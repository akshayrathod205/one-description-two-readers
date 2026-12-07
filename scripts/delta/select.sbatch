#!/bin/bash
# Selection runs for ONE block and ONE selector on one A40 (PLAN.md Phases 6 and 10), as a link
# in a chain of jobs under 60 minutes. Submit with `bash scripts/delta/submit.sh select <block>
# <selector>`, which checks first, then queues the chain (each job starts after the previous
# one ends). Replaces the FP3 pilot job.
#
# Each job: stop at once (cancelling the rest of the chain) if no run of the block is ready;
# else start vLLM with the selector's pinned revision, check that thinking is off, run the
# block until a few minutes before the time limit, then archive the block's run directories.
# Stopping mid-run is safe: every finished call is a record, a half-written last record is
# dropped and its query called again, and the next job resumes (the kill-and-restart test).
#
# Variables (passed by submit.sh): BLOCK, SELECTOR; RUNS_DIR (default runs; one directory per
# E-C1 prompt revision, because tune's oracle/d0 run has the DEC-6 run's ID); CONCURRENCY
# (calls in flight, default 16 as in the FP3 pilot).
#SBATCH --job-name=odtr-select
#SBATCH --account=bjff-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=48g
#SBATCH --time=00:55:00
#SBATCH --output=/work/hdd/bjff/%u/odtr/logs/%x-%j.log
set -euo pipefail
: "${BLOCK:?pass BLOCK, e.g. via scripts/delta/submit.sh}"
: "${SELECTOR:?pass SELECTOR, e.g. via scripts/delta/submit.sh}"
RUNS_DIR="${RUNS_DIR:-runs}"
CONCURRENCY="${CONCURRENCY:-16}"
MARGIN_S=180   # archive and vLLM shutdown after the runs stop
source "$SLURM_SUBMIT_DIR/scripts/delta/env.sh"
source "$ODTR_REPO/scripts/delta/vllm.sh"
cd "$ODTR_REPO"
export HF_HUB_OFFLINE=1
echo "job $SLURM_JOB_ID on $(hostname), $(date -Is): block $BLOCK, $SELECTOR, runs in $RUNS_DIR"
cp -R results/pilot/data/pools/. "$ODTR_DATA_ROOT/pools/"   # WS-B's pools; never the pilot views

finish() {  # one archive: the block's run directories for this selector, its report, the logs
  local tag=$1 files=() logs=()
  odtr_run odtr selection plan --block "$BLOCK" --selector "$SELECTOR" --runs-dir "$RUNS_DIR" || true
  for id in $(odtr_check block-runs "$BLOCK" "$SELECTOR"); do
    [ -d "$RUNS_DIR/$id" ] && files+=("$RUNS_DIR/$id")
  done
  [ -f "$RUNS_DIR/_blocks/${BLOCK}__$SELECTOR.json" ] && files+=("$RUNS_DIR/_blocks/${BLOCK}__$SELECTOR.json")
  for f in "vllm-$SLURM_JOB_ID.log" "$SLURM_JOB_NAME-$SLURM_JOB_ID.log"; do
    [ -f "$ODTR_LOGS/$f" ] && logs+=("$f")
  done
  [ "${#files[@]}" -gt 0 ] || { echo "no run directories to archive"; return 0; }
  local out="$ODTR_OUT/select-$BLOCK-$SELECTOR-$tag-$SLURM_JOB_ID.tgz"
  tar czf "$out" "${files[@]}" ${logs[@]:+-C "$ODTR_LOGS" "${logs[@]}"} || echo "archive incomplete (see above)"
  echo "archive $(date -Is): $out ($(du -h "$out" | cut -f1))"
}

# --- Before vLLM (seconds) -------------------------------------------------------------------
set +e; odtr_run odtr selection plan --block "$BLOCK" --selector "$SELECTOR" --runs-dir "$RUNS_DIR"; rc=$?; set -e
if [ "$rc" -eq 1 ]; then echo "plan failed: stopping"; cancel_rest_of_chain; exit 1; fi
if [ "$rc" -eq 3 ]; then
  echo "no run of $BLOCK is ready for $SELECTOR: stopping before vLLM"
  cancel_rest_of_chain
  finish complete
  exit 0
fi

# --- vLLM and the runs -----------------------------------------------------------------------
start_vllm "$SELECTOR"
odtr_run odtr selection check-endpoint --selector "$SELECTOR"   # stops the job if thinking is on
budget=$(( $(seconds_left) - MARGIN_S ))
echo "running $BLOCK for up to $budget s"
# The environment's own odtr (not `uv run`), so timeout's TERM reaches the Python process.
set +e
timeout --signal=TERM --kill-after=30 "$budget" "$UV_PROJECT_ENVIRONMENT/bin/odtr" selection run-block \
  --block "$BLOCK" --selector "$SELECTOR" --runs-dir "$RUNS_DIR" --concurrency "$CONCURRENCY"
rc=$?
set -e
case "$rc" in
  0)       echo "every run of the block is complete"; tag=done ;;
  1)       echo "the block ran; some runs are not complete (blocked or failed: see above)"; tag=done ;;
  124|137) echo "stopped at the time budget; the next job in the chain resumes"; tag=partial ;;
  *)       echo "run-block failed (exit $rc): cancelling the chain"; cancel_rest_of_chain; finish failed; exit "$rc" ;;
esac
finish "$tag"

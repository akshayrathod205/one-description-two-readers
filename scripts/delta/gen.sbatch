#!/bin/bash
# WS-A's generation (docs/data_audit.md section 10) for ONE view on one A40, as a link in a chain
# of jobs under 60 minutes. Submit with `bash scripts/delta/submit.sh gen <view> ...`, which
# checks first, then queues the chain (each job starts after the previous one ends).
#
# Each job: stop at once (cancelling the rest of the chain) if nothing is left to generate;
# else start vLLM with the pinned generator, generate until a few minutes before the time
# limit, then write the report and one archive. Stopping mid-run is safe: the log keeps every
# finished call, and the next job resumes from it (WS-A's resume test). The view file is
# rewritten from the log by the job that finishes the list (or by the next one, without vLLM).
#
# Variables (passed by submit.sh): VIEW; TOOLS (a tool-list file; empty = the whole catalog);
# FALLBACK=1 (--fallback-d0, DEC-5; the default for the catalog); CONCURRENCY (default 16);
# GUIDELINES_RECORDS (d_errfb only: the DEC-6 records, if the guidelines aren't written yet).
#SBATCH --job-name=odtr-gen
#SBATCH --account=bjff-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=48g
#SBATCH --time=00:55:00
#SBATCH --output=/work/hdd/bjff/%u/odtr/logs/%x-%j.log
set -euo pipefail
: "${VIEW:?pass VIEW, e.g. via scripts/delta/submit.sh}"
TOOLS="${TOOLS:-}"
FALLBACK="${FALLBACK:-$([ -z "$TOOLS" ] && echo 1 || echo 0)}"
CONCURRENCY="${CONCURRENCY:-16}"
GUIDELINES_RECORDS="${GUIDELINES_RECORDS:-}"
MARGIN_S=240   # report, archive, and vLLM shutdown after generation stops
source "$SLURM_SUBMIT_DIR/scripts/delta/env.sh"
source "$ODTR_REPO/scripts/delta/vllm.sh"
cd "$ODTR_REPO"
export HF_HUB_OFFLINE=1
echo "job $SLURM_JOB_ID on $(hostname), $(date -Is): generate $VIEW for ${TOOLS:-the catalog}, fallback $FALLBACK"

gen_args=(--view "$VIEW" --concurrency "$CONCURRENCY")
[ -n "$TOOLS" ] && gen_args+=(--tool-ids "$TOOLS")
[ "$FALLBACK" = 1 ] && gen_args+=(--fallback-d0)
GENERATOR=$(odtr_run python -c "from odtr.config import load_base; print(load_base()['views']['generation']['generator'])")

write_view() {  # the view file from the log, with NO calls (never `views generate` for this)
  local rc=0
  odtr_check write-view "$VIEW" $([ "$FALLBACK" = 1 ] && echo --fallback-d0) || rc=$?
  [ "$rc" -eq 0 ] || [ "$rc" -eq 3 ]
}

finish() {  # report and one archive; the view file but never the full log (about 107 MB)
  local tag=$1 extra=()
  if [ -f "$ODTR_DATA_ROOT/views/$VIEW.parquet" ]; then
    odtr_run odtr views report --view "$VIEW" >"$ODTR_OUT/gen-$VIEW-$SLURM_JOB_ID-report.json" ||
      echo "report failed (see above)"
  else
    echo "{\"view\": \"$VIEW\", \"note\": \"no view file yet\"}" >"$ODTR_OUT/gen-$VIEW-$SLURM_JOB_ID-report.json"
  fi
  extra+=("gen-$VIEW-$SLURM_JOB_ID-report.json")
  if [ -n "$TOOLS" ] && [ -f "$ODTR_DATA_ROOT/views/$VIEW.parquet" ] && odtr_run odtr views samples --view "$VIEW" >"$ODTR_OUT/gen-$VIEW-$SLURM_JOB_ID-samples.md"; then
    extra+=("gen-$VIEW-$SLURM_JOB_ID-samples.md")   # a short list (the generation pilot)
  fi
  local files=()
  [ -f "$ODTR_DATA_ROOT/views/$VIEW.parquet" ] && files+=("views/$VIEW.parquet")
  [ -n "$TOOLS" ] && files+=("views/logs/$VIEW.jsonl")
  [ "$VIEW" = d_errfb ] && [ -f "$ODTR_DATA_ROOT/views/logs/d_errfb_guidelines.json" ] &&
    files+=(views/logs/d_errfb_guidelines.json)
  local out="$ODTR_OUT/gen-$VIEW-$tag-$SLURM_JOB_ID.tgz" log=()
  [ -f "$ODTR_LOGS/$SLURM_JOB_NAME-$SLURM_JOB_ID.log" ] && log=(-C "$ODTR_LOGS" "$SLURM_JOB_NAME-$SLURM_JOB_ID.log")
  tar czf "$out" -C "$ODTR_DATA_ROOT" "${files[@]}" -C "$ODTR_OUT" "${extra[@]}" "${log[@]}" ||
    echo "archive incomplete (see above)"
  echo "archive $(date -Is): $out ($(du -h "$out" | cut -f1))"
}

# --- Before vLLM (seconds) -------------------------------------------------------------------
set +e; odtr_check gen-todo "$VIEW" $TOOLS; rc=$?; set -e
if [ "$rc" -eq 1 ]; then cancel_rest_of_chain; exit 1; fi   # e.g. the pilot logs not moved aside
if [ "$rc" -eq 3 ]; then
  # Nothing left to call: rewrite the view from the log, report, stop the chain.
  write_view
  cancel_rest_of_chain
  finish complete
  exit 0
fi

# --- vLLM and generation ---------------------------------------------------------------------
start_vllm "$GENERATOR"
if [ "$VIEW" = d_errfb ] && [ ! -f "$ODTR_DATA_ROOT/views/logs/d_errfb_guidelines.json" ]; then
  : "${GUIDELINES_RECORDS:?d_errfb needs GUIDELINES_RECORDS (the DEC-6 records.jsonl, HO-10)}"
  odtr_run odtr views errfb-guidelines --records "$GUIDELINES_RECORDS"
fi
budget=$(( $(seconds_left) - MARGIN_S ))
echo "generating for up to $budget s"
# The environment's own odtr (not `uv run`), so timeout's TERM reaches the Python process.
set +e; timeout --signal=TERM --kill-after=30 "$budget" "$UV_PROJECT_ENVIRONMENT/bin/odtr" views generate "${gen_args[@]}"; rc=$?; set -e
case "$rc" in
  0)   echo "generation finished the list"; tag=done ;;
  124|137) echo "stopped at the time budget; the next job in the chain resumes"; tag=partial
           write_view || echo "could not write the view from the log (see above)" ;;
  *)   echo "generation failed (exit $rc): cancelling the chain"; cancel_rest_of_chain; finish failed; exit "$rc" ;;
esac
finish "$tag"

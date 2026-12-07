#!/bin/bash
# Check, show the plan and the worst-case charge, ask, then submit. Run on the LOGIN node:
#   bash scripts/delta/submit.sh embed <retriever> [view ...]   # one job per view still missing
#   bash scripts/delta/submit.sh gen <view> [tool-list]         # a chain of jobs; no list = catalog
#   bash scripts/delta/submit.sh select <block> <selector>      # a chain of jobs (configs/matrix.yaml)
# Every job is under 60 minutes (professor's FP3 feedback). Options, as environment variables:
#   PARTITION=gpuA40x4-interactive   short critical-path jobs; charged twice the gpuA40x4 rate.
#                                    One submitted job per user at a time (QOSMaxSubmitJobPerUserLimit,
#                                    2026-12-07), so: embed puts its views in one job (at most 3),
#                                    gen submits one job (no chain), and nothing else may be queued there
#   JOBS=n                           chain length for gen and select (default: from the work left)
#   RUNS_DIR=dir                     select only: where runs go (default runs). One directory per
#                                    E-C1 prompt revision (e.g. runs_tune/r1): tune's oracle/d0 run
#                                    has the same ID as the DEC-6 run
#   CONCURRENCY=n                    parallel calls to vLLM for gen (default 16, WS-A's runbook)
#   GUIDELINES_RECORDS=path          gen d_errfb only: the DEC-6 records.jsonl (HO-10)
# Nothing is submitted when there is nothing to do, or if you don't type y.
set -uo pipefail
source "$(dirname "$0")/env.sh"
cd "$ODTR_REPO"
JOB=${1:-}
PARTITION=${PARTITION:-gpuA40x4}
STATIC_VIEWS="d0 d0_func d0_tags d0_whenlim dfull"
TOOLS_PER_GEN_JOB=4000   # conservative: the FP3 pilot generated about 2.5 tools/s at concurrency 16
case "$PARTITION" in
  gpuA40x4) RATE=1; SINGLE=0 ;;
  gpuA40x4-interactive) RATE=2; SINGLE=1 ;;
  *) echo "PARTITION must be gpuA40x4 or gpuA40x4-interactive"; exit 1 ;;
esac

confirm() {  # confirm <worst-case GPU-hours> <job name>
  echo
  echo "Partition $PARTITION (charged ${RATE}x). Worst case: $1 GPU-hour(s) of time limits,"
  echo "charged as $(awk "BEGIN{print $1 * $RATE}") gpuA40x4 GPU-hours; usually much less."
  echo "Balance left on the account:"
  accounts 2>/dev/null | grep -E 'Account|delta-gpu' || echo "  (run \`accounts\` to see it)"
  if [ "$SINGLE" = 1 ] && squeue -u "$USER" -h -p "$PARTITION" | grep -q .; then
    echo "You already have a job on $PARTITION (one per user):"; squeue -u "$USER" -p "$PARTITION"
    echo "Wait for it to end, or use the default partition."; exit 1
  fi
  if squeue -u "$USER" -h -n "$2" | grep -q .; then
    echo "A $2 job is already queued or running:"; squeue -u "$USER" -n "$2"
    echo "Not submitting a second one."; exit 1
  fi
  read -r -p "Submit? [y/N] " answer
  [ "$answer" = y ] || { echo "Not submitted."; exit 0; }
}

case "$JOB" in
embed)
  RETRIEVER=${2:?usage: submit.sh embed <qwen3-emb|qwen3-emb-inst|tool-embed> [view ...]}
  shift 2
  views_wanted=${*:-$STATIC_VIEWS}
  EMB=$(odtr_check embedder "$RETRIEVER") || exit 1
  odtr_check data || { echo "Data does not match WS-B's: not submitting."; exit 1; }
  odtr_check models-cached "$EMB" || { echo "Run setup.sh first."; exit 1; }
  if [ "$RETRIEVER" = qwen3-emb-inst ] && ! ls "$ODTR_DATA_ROOT"/raw/toolret/queries/*/*.parquet >/dev/null 2>&1; then
    echo "No raw ToolRet queries under $ODTR_DATA_ROOT/raw/toolret/queries: run setup.sh first."; exit 1
  fi
  todo=$(odtr_check embed-todo "$RETRIEVER" $views_wanted); rc=$?
  echo "$todo"
  [ "$rc" -eq 3 ] && { echo "Every cache exists: nothing to do."; exit 0; }
  [ "$rc" -eq 0 ] || exit 1
  views=($(echo "$todo" | tail -1 | sed 's/.*: //'))
  if [ "$SINGLE" = 1 ]; then
    [ "${#views[@]}" -le 3 ] || { echo "At most 3 views (about 15 min each) fit one interactive job; name them."; exit 1; }
    echo "One 50-minute job for all ${#views[@]} view(s) (one job per user on $PARTITION): ${views[*]}"
    confirm "$(awk "BEGIN{print 50 / 60}")" "odtr-embed-$RETRIEVER"
    sbatch --job-name="odtr-embed-$RETRIEVER" --partition="$PARTITION" \
      --export=ALL,RETRIEVER="$RETRIEVER",VIEWS="${views[*]}" scripts/delta/embed.sbatch || exit 1
  else
    echo "One 50-minute job per view (about 15 minutes each): ${views[*]}"
    confirm "$(awk "BEGIN{print ${#views[@]} * 50 / 60}")" "odtr-embed-$RETRIEVER"
    for v in "${views[@]}"; do
      sbatch --job-name="odtr-embed-$RETRIEVER" --partition="$PARTITION" \
        --export=ALL,RETRIEVER="$RETRIEVER",VIEWS="$v" scripts/delta/embed.sbatch ||
        { echo "sbatch refused the job for $v: stopping (see the error above)"; exit 1; }
    done
  fi
  ;;
gen)
  VIEW=${2:?usage: submit.sh gen <d0_queries|dcon|d_errfb> [tool-list]}
  TOOLS=${3:-}
  [ -z "$TOOLS" ] || [ -f "$TOOLS" ] || { echo "No tool list at $TOOLS"; exit 1; }
  GEN=$(odtr_run python -c "from odtr.config import load_base; print(load_base()['views']['generation']['generator'])")
  odtr_check models-cached "$GEN" || { echo "Run setup.sh first."; exit 1; }
  if [ "$VIEW" = d_errfb ] && [ ! -f "$ODTR_DATA_ROOT/views/logs/d_errfb_guidelines.json" ]; then
    [ -f "${GUIDELINES_RECORDS:-}" ] || { echo "d_errfb: set GUIDELINES_RECORDS to the DEC-6 records.jsonl (HO-10)."; exit 1; }
  fi
  todo=$(odtr_check gen-todo "$VIEW" $TOOLS); rc=$?
  echo "$todo"
  [ "$rc" -eq 1 ] && exit 1
  if [ "$rc" -eq 3 ]; then
    echo "Every tool was called. To rewrite the view file and report without vLLM, submit one job:"
    echo "  JOBS=1 bash scripts/delta/submit.sh gen $VIEW $TOOLS   (it stops in about a minute)"
    [ "${JOBS:-}" = 1 ] || exit 0
  fi
  left=$(echo "$todo" | sed -E 's/^[^:]*: ([0-9]+) .*/\1/')
  jobs=${JOBS:-$(( (left + TOOLS_PER_GEN_JOB - 1) / TOOLS_PER_GEN_JOB + 1 ))}
  if [ "$SINGLE" = 1 ] && [ "$jobs" -gt 1 ]; then
    echo "$PARTITION takes one job per user, so no chain: submitting 1 job (rerun after it ends if needed)."
    jobs=1
  fi
  echo "A chain of $jobs job(s) of 55 minutes for $VIEW on ${TOOLS:-the catalog}: each starts after"
  echo "the previous one ends and resumes its log; a job that finds nothing left cancels the rest."
  confirm "$(awk "BEGIN{print $jobs * 55 / 60}")" "odtr-gen-$VIEW"
  name="odtr-gen-$VIEW" prev=""
  for i in $(seq 1 "$jobs"); do
    dep=(); [ -n "$prev" ] && dep=(--dependency="afterany:$prev")
    prev=$(sbatch --parsable --job-name="$name" --partition="$PARTITION" "${dep[@]}" \
      --export=ALL,VIEW="$VIEW",TOOLS="$TOOLS",CONCURRENCY="${CONCURRENCY:-16}",GUIDELINES_RECORDS="${GUIDELINES_RECORDS:-}" \
      scripts/delta/gen.sbatch) || { echo "sbatch failed at job $i"; exit 1; }
    echo "queued $name job $i/$jobs: $prev"
  done
  ;;
select)
  BLOCK=${2:?usage: submit.sh select <block> <selector>}
  SELECTOR=${3:?usage: submit.sh select <block> <selector>}
  RUNS_DIR=${RUNS_DIR:-runs}
  odtr_check models-cached "$SELECTOR" || { echo "Not a Delta selector, or run setup.sh first."; exit 1; }
  cp -R results/pilot/data/pools/. "$ODTR_DATA_ROOT/pools/"
  out=$(odtr_run odtr selection plan --block "$BLOCK" --selector "$SELECTOR" --runs-dir "$RUNS_DIR"); rc=$?
  echo "$out"
  [ "$rc" -eq 1 ] && exit 1
  [ "$rc" -eq 3 ] && { echo "No run of $BLOCK is ready for $SELECTOR: nothing to submit."; exit 0; }
  calls=$(echo "$out" | tail -1 | sed -E 's/.*ready \(([0-9]+) calls\).*/\1/')
  # Calls one 55-minute job gets through, conservatively, from the FP3 pilot (docs/pilot.md §7:
  # 8B about 5,700 calls/hour at concurrency 16; 1.7B about four times that).
  case "$SELECTOR" in
    *1.7b*) per_job=10000 ;; *4b*) per_job=4000 ;; *) per_job=3000 ;;
  esac
  jobs=${JOBS:-$(( (calls + per_job - 1) / per_job + 1 ))}
  if [ "$SINGLE" = 1 ] && [ "$jobs" -gt 1 ]; then
    echo "$PARTITION takes one job per user, so no chain: submitting 1 job (rerun after it ends if needed)."
    jobs=1
  fi
  echo "A chain of $jobs job(s) of 55 minutes for $BLOCK / $SELECTOR ($calls calls, runs in $RUNS_DIR);"
  echo "each resumes the block; a job that finds nothing ready cancels the rest."
  confirm "$(awk "BEGIN{print $jobs * 55 / 60}")" "odtr-select-$BLOCK-$SELECTOR"
  name="odtr-select-$BLOCK-$SELECTOR" prev=""
  for i in $(seq 1 "$jobs"); do
    dep=(); [ -n "$prev" ] && dep=(--dependency="afterany:$prev")
    prev=$(sbatch --parsable --job-name="$name" --partition="$PARTITION" "${dep[@]}" \
      --export=ALL,BLOCK="$BLOCK",SELECTOR="$SELECTOR",RUNS_DIR="$RUNS_DIR",CONCURRENCY="${CONCURRENCY:-16}" \
      scripts/delta/select.sbatch) || { echo "sbatch failed at job $i"; exit 1; }
    echo "queued $name job $i/$jobs: $prev"
  done
  ;;
*)
  sed -n '2,15p' "$0"; exit 1
  ;;
esac
echo "Check with: squeue -u $USER   (logs: $ODTR_LOGS/, archives: $ODTR_OUT/)"

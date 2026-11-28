#!/bin/bash
# Check, show the plan and the worst-case cost, ask, then submit. Run on the LOGIN node:
#   bash scripts/delta/submit.sh embed                 # one 1-hour job per view (EMBED_HOURS=2 for 2)
#   bash scripts/delta/submit.sh pilot qwen3-8b-vllm     # also generates d0_queries and dcon
#   bash scripts/delta/submit.sh pilot qwen3-1.7b-vllm
# Nothing is submitted when there is nothing to do, or if you don't type y.
set -uo pipefail
source "$(dirname "$0")/env.sh"
cd "$ODTR_REPO"
JOB=${1:-}
GENERATOR=qwen3-8b-vllm   # configs/base.yaml views.generation.generator (DEC-5)

confirm() {  # confirm <worst-case GPU-hours> <job name...>
  echo
  echo "Worst case: $1 GPU-hour(s) in all, on one A40 per job (the time limits); usually less."
  echo "Balance left on the account:"
  accounts 2>/dev/null | grep -E 'Account|delta-gpu' || echo "  (run \`accounts\` to see it)"
  shift
  for name in "$@"; do
    if squeue -u "$USER" -h -n "$name" | grep -q .; then
      echo "A $name job is already queued or running:"; squeue -u "$USER" -n "$name"
      echo "Not submitting a second one."; exit 1
    fi
  done
  read -r -p "Submit? [y/N] " answer
  [ "$answer" = y ] || { echo "Not submitted."; exit 0; }
}

case "$JOB" in
embed)
  odtr_check data || { echo "Data does not match WS-B's: not submitting."; exit 1; }
  odtr_check models-cached qwen3-embedding-0.6b || { echo "Run setup.sh first."; exit 1; }
  todo=$(odtr_check embed-todo); rc=$?
  echo "$todo"
  [ "$rc" -eq 3 ] && { echo "All five caches exist: nothing to do."; exit 0; }
  [ "$rc" -eq 0 ] || exit 1
  views=(${todo#*: })
  # One job per view. A view that hits the limit starts over, so rerun with EMBED_HOURS=2.
  hours=${EMBED_HOURS:-1}
  echo "One $hours-hour job per view: ${views[*]}"
  confirm "$(( ${#views[@]} * hours ))" odtr-embed "${views[@]/#/odtr-embed-}"
  for v in "${views[@]}"; do
    sbatch --job-name="odtr-embed-$v" --time="0$hours:00:00" --export=ALL,VIEWS="$v" scripts/delta/embed.sbatch
  done
  ;;
pilot)
  SELECTOR=${2:?usage: submit.sh pilot <qwen3-8b-vllm|qwen3-1.7b-vllm>}
  odtr_check models-cached "$SELECTOR" || { echo "Run setup.sh first."; exit 1; }
  cp -R results/pilot/data/. "$ODTR_DATA_ROOT/"
  GENERATE=0
  if [ "$SELECTOR" = "$GENERATOR" ]; then
    odtr_check gen-todo; rc=$?
    [ "$rc" -eq 0 ] && GENERATE=1
    [ "$rc" -eq 1 ] && exit 1
  fi
  plan=(--block pilot --selector "$SELECTOR")
  [ "$GENERATE" = 1 ] && plan+=(--will-generate d0_queries --will-generate dcon)
  odtr_run odtr selection plan "${plan[@]}"; rc=$?
  [ "$rc" -eq 1 ] && exit 1
  if [ "$rc" -eq 3 ] && [ "$GENERATE" = 0 ]; then echo "Nothing to do for $SELECTOR."; exit 0; fi
  HOURS=2; [ "$SELECTOR" = "$GENERATOR" ] || HOURS=1
  confirm "$HOURS" "odtr-pilot-$SELECTOR"
  sbatch --job-name="odtr-pilot-$SELECTOR" --time="0$HOURS:00:00" --export=ALL,SELECTOR="$SELECTOR",GENERATE="$GENERATE" \
    scripts/delta/pilot.sbatch
  ;;
*)
  sed -n '2,6p' "$0"; exit 1
  ;;
esac
echo "Check it with: squeue -u $USER   (log: $ODTR_LOGS/)"

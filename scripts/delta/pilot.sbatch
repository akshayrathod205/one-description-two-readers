#!/bin/bash
# The FP3 pilot for one selector on one A40: start vLLM once (bf16, pinned revision), check it,
# optionally generate WS-A's d0_queries and dcon (GENERATE=1, Qwen3-8B only), run every pilot
# run whose inputs exist, stop vLLM. Submit with `bash scripts/delta/submit.sh pilot <selector>`,
# which runs the same checks first and passes SELECTOR and GENERATE.
# Resumable: finished runs and generated tools are skipped, so resubmitting does only new work.
#SBATCH --job-name=odtr-pilot
#SBATCH --account=bjff-delta-gpu
#SBATCH --partition=gpuA40x4
#SBATCH --nodes=1 --ntasks=1 --cpus-per-task=8 --gpus-per-node=1 --mem=48g
#SBATCH --time=02:00:00
#SBATCH --output=/work/hdd/bjff/%u/odtr/logs/%x-%j.log
set -euo pipefail
: "${SELECTOR:?pass SELECTOR, e.g. via scripts/delta/submit.sh}"
GENERATE="${GENERATE:-0}"
source "$SLURM_SUBMIT_DIR/scripts/delta/env.sh"
cd "$ODTR_REPO"
export HF_HUB_OFFLINE=1
echo "job $SLURM_JOB_ID on $(hostname), $(date -Is): $SELECTOR, GENERATE=$GENERATE"
eval "$(odtr_check model-info "$SELECTOR")"

# --- Checks before vLLM starts (seconds) ---------------------------------------------------
odtr_check models-cached "$SELECTOR"
got=$(vllm_version)
[ "$got" = "$BACKEND_VERSION" ] || { echo "vllm $got, models.yaml pins $BACKEND_VERSION: stopping"; exit 1; }
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
cp -R results/pilot/data/. "$ODTR_DATA_ROOT/"   # = make pilot-inputs
plan=(--block pilot --selector "$SELECTOR")
[ "$GENERATE" = 1 ] && plan+=(--will-generate d0_queries --will-generate dcon)
set +e; odtr_run odtr selection plan "${plan[@]}"; rc=$?; set -e
[ "$rc" -eq 1 ] && { echo "plan failed: stopping"; exit 1; }
if [ "$rc" -eq 3 ] && [ "$GENERATE" != 1 ]; then echo "nothing to do: stopping before vLLM"; exit 0; fi

# --- vLLM --------------------------------------------------------------------------------
PORT=$(odtr_run python -c "import socket; s=socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")
VLLM_LOG="$ODTR_LOGS/vllm-$SLURM_JOB_ID.log"
# --served-model-name: offline, vLLM names the model by its snapshot path, and the client asks
# for the model_id in configs/models.yaml.
"$VLLM_ENV/bin/vllm" serve "$MODEL_ID" --revision "$REVISION" --dtype bfloat16 \
  --max-model-len "$CONTEXT_LENGTH" --served-model-name "$MODEL_ID" \
  --host 127.0.0.1 --port "$PORT" >"$VLLM_LOG" 2>&1 &
VLLM_PID=$!
trap 'kill "$VLLM_PID" 2>/dev/null; wait "$VLLM_PID" 2>/dev/null; echo "vLLM stopped $(date -Is)"' EXIT
echo "vLLM starting (pid $VLLM_PID, port $PORT, log $VLLM_LOG)"
for i in $(seq 1 120); do   # up to 20 minutes
  curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null && break
  kill -0 "$VLLM_PID" 2>/dev/null || { echo "vLLM exited:"; tail -40 "$VLLM_LOG"; exit 1; }
  sleep 10
done
curl -sf "http://127.0.0.1:$PORT/v1/models" >/dev/null || { echo "vLLM not ready after 20 min"; tail -40 "$VLLM_LOG"; exit 1; }
echo "vLLM ready after about $((i * 10)) s"
curl -sf "http://127.0.0.1:$PORT/v1/models" | MODEL_ID="$MODEL_ID" odtr_run python -c "
import json, os, sys
names = [m['id'] for m in json.load(sys.stdin)['data']]
print('vLLM serves', names)
sys.exit(0 if os.environ['MODEL_ID'] in names else 'not the model_id the client asks for: stopping')"
export BASE_URL="http://127.0.0.1:$PORT/v1" API_KEY=unused
odtr_run odtr selection check-endpoint --selector "$SELECTOR"   # stops the job if thinking is on

# --- WS-A generation (docs/data_audit.md section 10) -----------------------------------------
if [ "$GENERATE" = 1 ]; then
  for view in d0_queries dcon; do
    odtr_run odtr views generate --view "$view" --tool-ids results/pilot/pilot_tools.json --concurrency 16
  done
  for view in d0_queries dcon; do
    odtr_run odtr views export --view "$view" --tool-ids results/pilot/pilot_tools.json ||
      echo "export of $view refused (some tools failed; see the log); runs needing it are skipped"
  done
fi

# --- Pilot runs ----------------------------------------------------------------------------
set +e
odtr_run odtr selection run-block --block pilot --selector "$SELECTOR" --concurrency 16
set -e

# --- One archive to fetch ----------------------------------------------------------------
shopt -s nullglob
files=(runs/_blocks/pilot__"$SELECTOR".json runs/pilot__*__"$SELECTOR"__t*)
[ "$GENERATE" = 1 ] && files+=(results/pilot/data/views results/pilot/logs/views)
OUT="$ODTR_OUT/pilot-$SELECTOR-$SLURM_JOB_ID.tgz"
tar czf "$OUT" "${files[@]}" -C "$ODTR_LOGS" "vllm-$SLURM_JOB_ID.log" "$SLURM_JOB_NAME-$SLURM_JOB_ID.log"
echo "done $(date -Is): $OUT ($(du -h "$OUT" | cut -f1))"

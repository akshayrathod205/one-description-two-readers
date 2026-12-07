# vLLM for a GPU job, shared by gen.sbatch and select.sbatch. Source it after env.sh, then:
#   start_vllm <models.yaml key>   # pinned revision, bf16; exports BASE_URL and API_KEY
# vLLM is stopped when the job script exits (trap). Taken from the FP3 pilot job, which ran
# 0.33.0 on Delta's A40s (2026-11-29/30): ready about 180 s after start.

start_vllm() {
  local key=$1 got port i
  eval "$(odtr_check model-info "$key")"
  odtr_check models-cached "$key"
  got=$(vllm_version)
  [ "$got" = "$BACKEND_VERSION" ] || { echo "vllm $got, models.yaml pins $BACKEND_VERSION: stopping"; exit 1; }
  nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv,noheader
  port=$(odtr_run python -c "import socket; s=socket.socket(); s.bind(('127.0.0.1', 0)); print(s.getsockname()[1])")
  VLLM_LOG="$ODTR_LOGS/vllm-$SLURM_JOB_ID.log"
  # --served-model-name: offline, vLLM names the model by its snapshot path, and the client
  # asks for the model_id in configs/models.yaml (job 24730571).
  "$VLLM_ENV/bin/vllm" serve "$MODEL_ID" --revision "$REVISION" --dtype bfloat16 \
    --max-model-len "$CONTEXT_LENGTH" --served-model-name "$MODEL_ID" \
    --host 127.0.0.1 --port "$port" >"$VLLM_LOG" 2>&1 &
  VLLM_PID=$!
  # `|| true`: under `set -e` a failing `wait` (vLLM killed: 143) would end the trap, and the
  # job, with that status, so Slurm would mark a finished job FAILED.
  trap 'kill "$VLLM_PID" 2>/dev/null; wait "$VLLM_PID" 2>/dev/null || true; echo "vLLM stopped $(date -Is)"' EXIT
  echo "vLLM starting: $MODEL_ID @ ${REVISION:0:12} (pid $VLLM_PID, port $port, log $VLLM_LOG)"
  for i in $(seq 1 60); do   # up to 10 minutes
    curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null && break
    kill -0 "$VLLM_PID" 2>/dev/null || { echo "vLLM exited:"; tail -40 "$VLLM_LOG"; exit 1; }
    sleep 10
  done
  curl -sf "http://127.0.0.1:$port/v1/models" >/dev/null || { echo "vLLM not ready after 10 min"; tail -40 "$VLLM_LOG"; exit 1; }
  echo "vLLM ready after about $((i * 10)) s"
  curl -sf "http://127.0.0.1:$port/v1/models" | MODEL_ID="$MODEL_ID" odtr_run python -c "
import json, os, sys
names = [m['id'] for m in json.load(sys.stdin)['data']]
print('vLLM serves', names)
sys.exit(0 if os.environ['MODEL_ID'] in names else 'not the model_id the client asks for: stopping')"
  export BASE_URL="http://127.0.0.1:$port/v1" API_KEY=unused
}

# Seconds left before this job's time limit (Slurm's end time), for `timeout`.
seconds_left() {
  local end
  end=$(squeue -h -j "$SLURM_JOB_ID" -o %e)
  echo $(( $(date -d "$end" +%s) - $(date +%s) ))
}

# A job in a chain that finds nothing left to do (or fails) cancels the chain's pending rest,
# so no GPU time is spent starting jobs that would stop at once.
cancel_rest_of_chain() {
  local rest
  rest=$(odtr_check pending-chain "$SLURM_JOB_NAME")
  [ -n "$rest" ] && { echo "cancelling the rest of the chain: $rest"; scancel $rest; }
  return 0
}

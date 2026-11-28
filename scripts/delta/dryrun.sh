#!/bin/bash
# Dry run on the Delta LOGIN node: every step of the GPU jobs except loading a model.
# No GPU, no charge. Run after setup.sh:  bash scripts/delta/dryrun.sh
# Ends with PASS/FAIL per check; submit nothing until every check passes.
set -uo pipefail
source "$(dirname "$0")/env.sh"
cd "$ODTR_REPO"
DRY="$ODTR/dryrun"
rm -rf "$DRY" && mkdir -p "$DRY"
results=()
check() {  # check <name> <command...>: run it, log it, remember PASS/FAIL
  local name=$1; shift
  echo; echo "== $name"
  if "$@" 2>&1 | tee "$DRY/${name// /_}.log"; [ "${PIPESTATUS[0]}" -eq 0 ]; then
    results+=("PASS  $name")
  else
    results+=("FAIL  $name   (log: $DRY/${name// /_}.log)")
  fi
}

check "tests" odtr_run pytest -q
check "fixture pipeline" odtr_run python tests/fixtures/pipeline.py
check "data hashes" odtr_check data
check "models cached" odtr_check models-cached qwen3-embedding-0.6b qwen3-8b-vllm qwen3-1.7b-vllm
check "embedding imports" odtr_run python -c "
import faiss, sentence_transformers, torch
from odtr.config import load_base
from odtr.retrieval import retriever_settings
s = retriever_settings('qwen3-emb', load_base())
print('torch', torch.__version__, 'CUDA build', torch.version.cuda, '| qwen3-emb:', s['type'])"
# vLLM can't start without a GPU (it fails with "Failed to infer device type" on a login node),
# so this checks the install and times the import; the first pilot job is the real test.
vllm_check() {
  eval "$(odtr_check model-info qwen3-8b-vllm)"
  local got site
  got=$(vllm_version) || return 1
  echo "vllm $got (models.yaml: $BACKEND_VERSION)"
  [ "$got" = "$BACKEND_VERSION" ] || return 1
  site=$("$VLLM_ENV/bin/python" -c "import sysconfig; print(sysconfig.get_paths()['purelib'])")
  ls "$site"/vllm/_C*.so || { echo "vLLM's compiled kernels are missing"; return 1; }
  local start=$SECONDS
  "$VLLM_ENV/bin/python" -c "import vllm" || return 1
  echo "import vllm: $((SECONDS - start)) s (a GPU job pays this before vLLM starts)"
}
check "vllm install" vllm_check

# The pilot inputs the jobs copy (pools from WS-B, generated views once exported).
check "pilot inputs" bash -c 'cp -R results/pilot/data/. "$ODTR_DATA_ROOT/" && ls -R "$ODTR_DATA_ROOT/pools" | head -20'

# What each real job would do: the same `plan` the jobs run before starting vLLM.
check "plan 8b" bash -c 'uv run --no-sync odtr selection plan --block pilot --selector qwen3-8b-vllm \
  --will-generate d0_queries --will-generate dcon; [ $? -ne 1 ]'
check "plan 1.7b" bash -c 'uv run --no-sync odtr selection plan --block pilot --selector qwen3-1.7b-vllm; [ $? -ne 1 ]'
check "generation todo" bash -c 'uv run --no-sync python scripts/delta/check.py gen-todo; [ $? -ne 1 ]'
check "embedding todo" bash -c 'uv run --no-sync python scripts/delta/check.py embed-todo; [ $? -ne 1 ]'

# The pilot block end to end on real data, with the mock selector instead of a model.
mock_block() {
  odtr_run odtr selection expand --block pilot --selector qwen3-8b-vllm --out "$DRY/configs" || return 1
  sed -i 's/^selector: .*/selector: mock/' "$DRY"/configs/*.yaml
  local ok=0
  for cfg in "$DRY"/configs/*.yaml; do
    if odtr_run odtr selection run "$cfg" --runs-dir "$DRY/runs" >/dev/null 2>&1; then
      echo "complete  $(basename "$cfg")"; ok=$((ok + 1))
    else
      echo "skipped   $(basename "$cfg") (inputs not there yet)"
    fi
  done
  echo "$ok mock runs complete"; [ "$ok" -gt 0 ] || return 1
  odtr_run odtr contracts check --runs "$DRY/runs" &&
  odtr_run odtr report analyze --runs "$DRY/runs" --out "$DRY/report"
}
check "mock pilot runs" mock_block

# Generation with fake replies (written under views/_mock/, removed afterwards).
mock_generation() {
  for view in d0_queries dcon; do
    odtr_run odtr views generate --view "$view" --tool-ids results/pilot/pilot_tools.json --mock || return 1
  done
  rm -rf "$ODTR_DATA_ROOT/views/_mock"
  odtr_run odtr views check
}
check "mock generation" mock_generation

echo; echo "================ dry run summary ================"
printf '%s\n' "${results[@]}"
if printf '%s\n' "${results[@]}" | grep -q '^FAIL'; then
  echo "Fix the failures before submitting any GPU job."; exit 1
fi
echo "All checks passed. Next: bash scripts/delta/submit.sh embed"

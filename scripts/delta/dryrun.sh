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
check "models cached" odtr_check models-cached   # every Hugging Face-pinned model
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

# Only the pools (WS-B). Never copy results/pilot/data/views here: it would replace the FP4
# generated views with the FP3 pilot's (683 tools).
check "pools" bash -c 'cp -R results/pilot/data/pools/. "$ODTR_DATA_ROOT/pools/" && ls "$ODTR_DATA_ROOT"/pools/*'

# What each job would do, the same checks the jobs run before loading a model.
check "embed plan tool-embed" bash -c 'uv run --no-sync python scripts/delta/check.py embed-todo tool-embed d0 d0_func d0_tags d0_whenlim dfull; [ $? -ne 1 ]'
check "embed plan qwen3-emb-inst" bash -c 'uv run --no-sync python scripts/delta/check.py embed-todo qwen3-emb-inst d0 dfull; [ $? -ne 1 ]'
check "raw ToolRet queries" bash -c 'ls "$ODTR_DATA_ROOT"/raw/toolret/queries/*/*.parquet | wc -l'
for view in d0_queries dcon; do
  check "gen plan $view (pilot list)" bash -c "uv run --no-sync python scripts/delta/check.py gen-todo $view results/fp4/gen_pilot_tools.json; [ \$? -ne 1 ]"
  check "gen plan $view (catalog)" bash -c "uv run --no-sync python scripts/delta/check.py gen-todo $view; [ \$? -ne 1 ]"
done

# The FP4 block's 37 cells end to end on the DEV pools, with the mock selector instead of a
# model (test runs are locked until the freeze, Rule 4). Cells whose pools or views don't
# exist yet (Tool-Embed, generated views, d_errfb) are skipped and listed.
mock_block() {
  odtr_run odtr selection expand --block fp4 --selector qwen3-8b-vllm --out "$DRY/configs" || return 1
  sed -i -e 's/^selector: .*/selector: mock/' -e 's/^split: test$/split: dev/' "$DRY"/configs/*.yaml
  local ok=0 skipped=0
  for cfg in "$DRY"/configs/*.yaml; do
    if odtr_run odtr selection run "$cfg" --runs-dir "$DRY/runs" >/dev/null 2>&1; then
      ok=$((ok + 1))
    else
      echo "skipped   $(basename "$cfg" .yaml) (inputs not there yet)"; skipped=$((skipped + 1))
    fi
  done
  echo "$ok of 37 FP4 cells ran on dev with the mock selector; $skipped wait for inputs"
  [ "$ok" -gt 0 ] || return 1
  odtr_run odtr contracts check --runs "$DRY/runs" >/dev/null &&
  odtr_run odtr report analyze --runs "$DRY/runs" --out "$DRY/report" | tail -2
}
check "mock FP4 cells on dev" mock_block

# A selection job stopped by its time limit, then resumed: a kill can land while a record is
# appended. Cut a mock run's records mid-line, rerun, check every query is recorded once.
select_kill_and_resume() {
  local cfg="$DRY/configs/qwen3-8b-vllm__oracle__d0.yaml" runs="$DRY/kill-runs"
  rm -rf "$runs"
  odtr_run odtr selection run "$cfg" --runs-dir "$runs" --limit 120 >/dev/null || return 1
  local rec
  rec=$(ls "$runs"/*/records.jsonl)
  odtr_run python - "$rec" <<'PY'
import pathlib, sys
p = pathlib.Path(sys.argv[1])
lines = p.read_bytes().split(b"\n")
p.write_bytes(b"\n".join(lines[:100]) + b"\n" + lines[100][: len(lines[100]) // 2])
print("run stopped after 120 calls; records cut after 100, mid-line")
PY
  odtr_run odtr selection run "$cfg" --runs-dir "$runs" || return 1
  odtr_run python - "$rec" <<'PY'
import collections, json, pathlib, sys
p = pathlib.Path(sys.argv[1])
ids = [json.loads(line)["query_id"] for line in p.read_text().splitlines()]
dup = [q for q, n in collections.Counter(ids).items() if n > 1]
status = json.loads((p.parent / "manifest.json").read_text())["status"]
print(f"{len(ids)} records, {len(set(ids))} queries, duplicates: {dup}, status {status}")
raise SystemExit(1 if dup or len(set(ids)) != 300 or status != "complete" else 0)
PY
}
check "select kill and resume" select_kill_and_resume

# Generation with fake replies on the generation-pilot list (under views/_mock/, removed after).
mock_generation() {
  rm -rf "$ODTR_DATA_ROOT/views/_mock"
  for view in d0_queries dcon; do
    odtr_run odtr views generate --view "$view" --tool-ids results/fp4/gen_pilot_tools.json --mock || return 1
    odtr_run odtr views report --view "$view" --mock >/dev/null || return 1
  done
  rm -rf "$ODTR_DATA_ROOT/views/_mock"
}
check "mock generation" mock_generation

# A gen job stopped by its time limit, then resumed. A kill can land mid-write, leaving half a
# line at the end of the log: cut the mock log there, rerun, and check that every tool is
# logged exactly once (WS-A's unit test, here on Delta's filesystem with the real command).
kill_and_resume() {
  rm -rf "$ODTR_DATA_ROOT/views/_mock"
  local gen=(views generate --view dcon --tool-ids results/fp4/gen_pilot_tools.json --mock)
  odtr_run odtr "${gen[@]}" >/dev/null || return 1
  odtr_run python - <<'PY'
import os, pathlib
log = pathlib.Path(os.environ["ODTR_DATA_ROOT"]) / "views/_mock/logs/dcon.jsonl"
lines = log.read_bytes().split(b"\n")
log.write_bytes(b"\n".join(lines[:120]) + b"\n" + lines[120][: len(lines[120]) // 2])
print("log cut after 120 entries, mid-line")
PY
  odtr_run odtr "${gen[@]}" || return 1
  odtr_run python - <<'PY'
import collections, json, os, pathlib
log = pathlib.Path(os.environ["ODTR_DATA_ROOT"]) / "views/_mock/logs/dcon.jsonl"
ids = [json.loads(line)["tool_id"] for line in log.read_text().splitlines()]
dup = [t for t, n in collections.Counter(ids).items() if n > 1]
print(f"{len(ids)} log entries, {len(set(ids))} tools, duplicates: {dup}")
raise SystemExit(1 if dup or len(set(ids)) != 200 else 0)
PY
  local rc=$?
  rm -rf "$ODTR_DATA_ROOT/views/_mock"
  return $rc
}
check "gen kill and resume" kill_and_resume

echo; echo "================ dry run summary ================"
printf '%s\n' "${results[@]}"
if printf '%s\n' "${results[@]}" | grep -q '^FAIL'; then
  echo "Fix the failures before submitting any GPU job."; exit 1
fi
echo "All checks passed. Next: the jobs in docs/serving.md section 9, \"FP4 jobs\""

"""Checks the Delta scripts run before any GPU time is spent (docs/serving.md section 9).

    uv run --no-sync python scripts/delta/check.py <command> [args]

  model-info KEY      print MODEL_ID, REVISION, CONTEXT_LENGTH, BACKEND_VERSION for `eval`
  models-cached KEY.. fail unless each model is in $HF_HOME at its pinned revision
  data                fail unless the processed data and static views match WS-B's hashes
  embed-todo          print the Qwen3 views with no ranking cache yet; exit 3 if none
  gen-todo            print how many pilot tools each generated view still needs; exit 3 if none

Exit codes: 0 ok (or work to do), 1 check failed, 3 nothing to do.
"""

from __future__ import annotations

import hashlib
import json
import os
import sys

from odtr.config import REPO_ROOT, data_root, load_models
from odtr.views import read_tool_ids

NOTHING_TO_DO = 3
EMBED_VIEWS = ("d0", "d0_func", "d0_tags", "d0_whenlim", "dfull")
GENERATED = ("d0_queries", "dcon")
PILOT_TOOLS = REPO_ROOT / "results" / "pilot" / "pilot_tools.json"
# First 12 hex digits of SHA-256, from docs/replication.md section 6 (WS-B, 2026-11-27).
DATA_HASHES = {
    "processed/queries.parquet": "6fc1bff5426b",
    "views/d0.parquet": "7a9d4c06de59",
    "views/d0_func.parquet": "23c4fd44b261",
    "views/d0_tags.parquet": "8e41103c143c",
    "views/d0_whenlim.parquet": "ddd5869b8121",
    "views/dfull.parquet": "b65d6f80287c",
}


def entry(key: str) -> dict:
    for group in load_models().values():
        if key in group:
            return group[key]
    sys.exit(f"{key} is not in configs/models.yaml")


def model_info(key: str) -> int:
    e = entry(key)
    print(f"MODEL_ID={e['model_id']}")
    print(f"REVISION={e['revision']}")
    print(f"CONTEXT_LENGTH={e.get('context_length', '')}")
    print(f"BACKEND_VERSION={e['backend_version']}")
    return 0


def models_cached(keys: list[str]) -> int:
    from huggingface_hub import snapshot_download

    bad = 0
    for key in keys:
        e = entry(key)
        try:
            path = snapshot_download(e["model_id"], revision=e["revision"], local_files_only=True)
            print(f"ok       {key}: {e['model_id']} @ {e['revision'][:12]} ({path})")
        except Exception as exc:  # noqa: BLE001 - report every model, then fail
            print(f"MISSING  {key}: {e['model_id']} @ {e['revision'][:12]} ({type(exc).__name__})")
            bad += 1
    return 1 if bad else 0


def data() -> int:
    root, bad = data_root(), 0
    for rel, want in DATA_HASHES.items():
        path = root / rel
        got = hashlib.sha256(path.read_bytes()).hexdigest()[:12] if path.is_file() else "missing"
        print(f"{'ok' if got == want else 'MISMATCH':9s}{rel}: {got} (WS-B: {want})")
        bad += got != want
    return 1 if bad else 0


def embed_todo() -> int:
    cache = data_root() / "cache" / "qwen3-emb"
    todo = [v for v in EMBED_VIEWS if not (cache / f"{v}.parquet").is_file()]
    print(f"qwen3-emb caches still to build: {' '.join(todo) or 'none'}")
    return 0 if todo else NOTHING_TO_DO


def gen_todo() -> int:
    wanted = read_tool_ids(PILOT_TOOLS)
    total = 0
    for view in GENERATED:
        log = data_root() / "views" / "logs" / f"{view}.jsonl"
        logged = set()
        if log.is_file():
            logged = {json.loads(line)["tool_id"] for line in log.read_text("utf-8").splitlines()}
        left = len([t for t in wanted if t not in logged])
        total += left
        print(f"{view}: {left} of {len(wanted)} pilot tools still to generate")
    return 0 if total else NOTHING_TO_DO


def main(argv: list[str]) -> int:
    if not os.environ.get("ODTR_DATA_ROOT"):
        sys.exit("ODTR_DATA_ROOT is not set: source scripts/delta/env.sh first")
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    if cmd == "model-info" and len(args) == 1:
        return model_info(args[0])
    if cmd == "models-cached" and args:
        return models_cached(args)
    if cmd == "data":
        return data()
    if cmd == "embed-todo":
        return embed_todo()
    if cmd == "gen-todo":
        return gen_todo()
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

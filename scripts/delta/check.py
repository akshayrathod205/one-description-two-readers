"""Checks the Delta scripts run before any GPU time is spent (docs/serving.md section 9).

    uv run --no-sync python scripts/delta/check.py <command> [args]

  model-info KEY            print MODEL_ID, REVISION, CONTEXT_LENGTH, BACKEND_VERSION for `eval`
  models-cached [KEY..]     fail unless each model is in $HF_HOME at its pinned revision
                            (no KEY: every Hugging Face-pinned model in configs/models.yaml)
  hf-models                 print every Hugging Face-pinned model key (what setup.sh downloads)
  data                      fail unless the processed data and static views match WS-B's hashes
  embedder RETRIEVER        print the embedder key of a dense retriever (configs/base.yaml)
  embed-todo RETRIEVER V..  print the views with no ranking cache for RETRIEVER yet; fail if a
                            view is missing or does not cover the catalog; exit 3 if none
  gen-todo VIEW [TOOLS]     print how many tools of the list (default: the whole catalog) were
                            never called for VIEW; fail if the log was written with another
                            max_tokens (move it aside, docs/data_audit.md section 10); exit 3 if none
  write-view VIEW [--fallback-d0]
                            rewrite views/VIEW.parquet from its generation log, with NO model
                            calls (what `odtr views generate` does after its calls); for a job
                            stopped at its time budget, so the view and report are current
  block-runs BLOCK SELECTOR print the run IDs (directory names) of one block for one selector
  pending-chain NAME        print the IDs of this user's pending jobs named NAME (a chain's rest)

Exit codes: 0 ok (or work to do), 1 check failed, 3 nothing to do.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from odtr.config import data_root, load_base, load_models
from odtr.views import read_tool_ids

NOTHING_TO_DO = 3
HF_REVISION = re.compile(r"^[0-9a-f]{40}$")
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


def hf_models() -> list[str]:
    """Every model pinned to a Hugging Face commit (not Ollama tags or API snapshots), once."""
    keys: list[str] = []
    seen: set[tuple[str, str]] = set()
    for group in load_models().values():
        for key, e in group.items():
            pin = (e["model_id"], e.get("revision", ""))
            if HF_REVISION.match(pin[1]) and pin not in seen:
                seen.add(pin)
                keys.append(key)
    return keys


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
    for key in keys or hf_models():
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


def _settings(retriever: str) -> dict:
    retrievers = load_base()["retrieval"]["retrievers"]
    if retriever not in retrievers:
        sys.exit(f"{retriever} is not a retriever in configs/base.yaml: {sorted(retrievers)}")
    return retrievers[retriever]


def embedder(retriever: str) -> int:
    s = _settings(retriever)
    if s.get("type") != "dense":
        sys.exit(f"{retriever} is not a dense retriever (type {s.get('type')}): no GPU job needed")
    print(s["embedder"])
    return 0


def _parquet_ids(path: Path) -> list[str]:
    import pyarrow.parquet as pq

    return pq.read_table(path, columns=["tool_id"]).column("tool_id").to_pylist()


def catalog_ids() -> list[str]:
    return _parquet_ids(data_root() / "processed" / "tools.parquet")


def embed_todo(retriever: str, views: list[str]) -> int:
    _settings(retriever)
    root, catalog, bad, todo = data_root(), set(catalog_ids()), [], []
    for view in views:
        path = root / "views" / f"{view}.parquet"
        if not path.is_file():
            bad.append(f"{view}: no views/{view}.parquet")
            continue
        missing = len(catalog - set(_parquet_ids(path)))
        if missing:  # a partial generated view would be indexed without those tools
            bad.append(f"{view}: {missing} catalog tools have no text (generation not finished)")
        elif not (root / "cache" / retriever / f"{view}.parquet").is_file():
            todo.append(view)
    for line in bad:
        print(f"NOT READY  {line}")
    print(f"{retriever} caches still to build: {' '.join(todo) or 'none'}")
    if bad:
        return 1
    return 0 if todo else NOTHING_TO_DO


def gen_todo(view: str, tool_list: str | None) -> int:
    wanted = read_tool_ids(Path(tool_list)) if tool_list else catalog_ids()
    log = data_root() / "views" / "logs" / f"{view}.jsonl"
    want_tokens = load_base()["views"]["generation"]["max_tokens"]
    logged: set[str] = set()
    other_tokens: set = set()
    if log.is_file():
        for line in log.read_text("utf-8").split("\n")[:-1]:  # the last piece may be cut off
            if line.strip():
                e = json.loads(line)
                logged.add(e["tool_id"])
                if e.get("max_tokens") != want_tokens:
                    other_tokens.add(e.get("max_tokens"))
    if other_tokens:
        print(
            f"{log} was written with max_tokens {sorted(other_tokens, key=str)}, not {want_tokens}: "
            "generation would refuse it (LogMismatchError). Move the old logs aside first "
            "(docs/data_audit.md section 10):\n"
            f"  mv {log.parent} {log.parent}_pilot && rm -rf {data_root() / 'views' / '_mock'}"
        )
        return 1
    left = len([t for t in wanted if t not in logged])
    source = tool_list or "the catalog"
    print(f"{view}: {left} of {len(wanted)} tools in {source} still to generate")
    return 0 if left else NOTHING_TO_DO


def write_view(view: str, fallback_d0: bool) -> int:
    """The last step of `odtr views generate` (WS-A's `assemble`, then the file write), without
    the calls. Never run `generate` for this: it would call, and log as failed, every tool not
    yet in the log."""
    from odtr.contracts import ToolRow, read_parquet, write_parquet
    from odtr.views import assemble

    root = data_root() / "views"
    log = root / "logs" / f"{view}.jsonl"
    if not log.is_file():
        print(f"no log at {log}: nothing to write")
        return NOTHING_TO_DO
    tools = read_parquet(data_root() / "processed" / "tools.parquet", ToolRow)
    rows = assemble(tools, log, fallback_d0=fallback_d0)
    if not rows:
        print(f"{view}: no tool has text yet")
        return NOTHING_TO_DO
    write_parquet(root / f"{view}.parquet", rows)
    print(f"{view}: {len(rows)} tools written to {root / f'{view}.parquet'} (no calls)")
    return 0


def block_runs(block: str, selector: str) -> int:
    from odtr.config import resolve
    from odtr.selection import expand_block, make_run_id

    print(" ".join(make_run_id(resolve(c), 0) for c in expand_block(block, selector)))
    return 0


def pending_chain(name: str) -> int:
    out = subprocess.run(
        ["squeue", "-h", "-u", os.environ["USER"], "-n", name, "-t", "PENDING", "-o", "%i"],
        capture_output=True,
        text=True,
        check=True,
    ).stdout
    print(" ".join(out.split()))
    return 0


def main(argv: list[str]) -> int:
    if not os.environ.get("ODTR_DATA_ROOT"):
        sys.exit("ODTR_DATA_ROOT is not set: source scripts/delta/env.sh first")
    if not argv:
        sys.exit(__doc__)
    cmd, args = argv[0], argv[1:]
    if cmd == "model-info" and len(args) == 1:
        return model_info(args[0])
    if cmd == "models-cached":
        return models_cached(args)
    if cmd == "hf-models" and not args:
        print(" ".join(hf_models()))
        return 0
    if cmd == "data" and not args:
        return data()
    if cmd == "embedder" and len(args) == 1:
        return embedder(args[0])
    if cmd == "embed-todo" and len(args) >= 2:
        return embed_todo(args[0], args[1:])
    if cmd == "gen-todo" and len(args) in (1, 2):
        return gen_todo(args[0], args[1] if len(args) == 2 else None)
    if cmd == "write-view" and len(args) in (1, 2) and args[1:] in ([], ["--fallback-d0"]):
        return write_view(args[0], fallback_d0=bool(args[1:]))
    if cmd == "block-runs" and len(args) == 2:
        return block_runs(*args)
    if cmd == "pending-chain" and len(args) == 1:
        return pending_chain(args[0])
    sys.exit(__doc__)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

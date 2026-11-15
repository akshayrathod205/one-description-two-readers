# One Description, Two Readers

CS 6983 (Agentic AI), Group VII. Do tool-description edits that help an embedding retriever hurt the LLM that selects among the retrieved tools, and do separate index and prompt descriptions avoid the trade-off?

The full plan is in `PLAN.md`.

## Setup

1. Install uv: https://docs.astral.sh/uv/getting-started/installation/
2. Clone the repo and run:

   ```bash
   make setup   # creates .venv with Python 3.12 and installs everything
   make test    # runs the tests
   make lint    # checks style
   ```

uv downloads Python 3.12 itself if you don't have it.

## How we work

1. Create a branch: `git switch -c ws-x/<short-topic>` (your workstream letter).
2. Do the work, with or without Claude Code. Claude Code edits files but never commits.
3. Run `make test` and `make lint`. Run `make format` if lint complains about formatting.
4. Review `git diff`, then commit, push, and open a PR. Another member reviews it.
5. Update your file in `docs/status/` in the same PR.

## Adding a dependency

`uv add <package>`, then commit both `pyproject.toml` and `uv.lock` in a PR labeled `infra`.

# Thin wrapper over the `odtr` CLI. Local settings come from .env (see .env.example).
-include .env
export

RUNS ?= runs
OUT ?= results

.PHONY: setup test lint format pipeline-fixtures pilot-inputs data views retrieve pools run analyze freeze

setup:
	uv sync

test:
	uv run pytest

lint:
	uv run ruff check .
	uv run ruff format --check .

format:
	uv run ruff format .
	uv run ruff check --fix .

# Whole pipeline on fixtures in a temporary directory: CPU only, no network.
pipeline-fixtures:
	uv run python tests/fixtures/pipeline.py

# Copy the committed pilot pools and generated views into $ODTR_DATA_ROOT (TEAM.md §5, DEC-13).
pilot-inputs:
	@test -n "$(ODTR_DATA_ROOT)" || (echo "set ODTR_DATA_ROOT in .env" && exit 1)
	@test -d results/pilot/data || (echo "nothing to copy: results/pilot/data/ does not exist yet" && exit 1)
	mkdir -p "$(ODTR_DATA_ROOT)"
	cp -R results/pilot/data/. "$(ODTR_DATA_ROOT)/"

# Stage targets. Pass stage options with ARGS="...".
data:
	uv run odtr data build $(ARGS)

views:
	uv run odtr views build $(ARGS)

retrieve:
	uv run odtr retrieval build $(ARGS)

pools:
	uv run odtr pools build $(ARGS)

# make run RUN=path/to/run_config.yaml
run:
	@test -n "$(RUN)" || (echo "usage: make run RUN=<run config>" && exit 1)
	uv run odtr selection run $(RUN) --runs-dir $(RUNS) $(ARGS)

# make analyze RUNS=<dir>
analyze:
	uv run odtr report analyze --runs $(RUNS) --out $(OUT)

# Human action only, after the all-member sign-off (PLAN.md §3, Rule 4).
freeze:
	uv run odtr manifest freeze

.PHONY: install ingest ask eval scorecard smoke test lint

ARM ?= A
TIER ?= all
REPEATS ?= 1
Q ?= What were grocery store sales in the latest month?

install:
	uv sync

ingest:
	uv run python -m ingest.run

ask:
	uv run python -m ric.ask "$(Q)"

eval:
	uv run python -m evals.run_eval --arm $(ARM) --tier $(TIER) --repeats $(REPEATS)

scorecard:
	uv run python -m scripts.scorecard

smoke:
	uv run python -m scripts.smoke_models

test:
	uv run pytest -q

lint:
	uv run ruff check .
	uv run ruff format --check .

.PHONY: install ingest ask eval eval-final scorecard compare smoke test lint

ARM ?= A
TIER ?= all
REPEATS ?= 1
FIRST_REPEAT ?= 0
Q ?= What were grocery store sales in the latest month?

install:
	uv sync

ingest:
	uv run python -m ingest.run

ask:
	uv run python -m ric.ask "$(Q)" $(ARM)

eval:
	uv run python -m evals.run_eval --arm $(ARM) --tier $(TIER) --repeats $(REPEATS) --first-repeat $(FIRST_REPEAT)

# Final runs only: the holdout tier is never used for tuning.
eval-final:
	uv run python -m evals.run_eval --arm $(ARM) --tier holdout --final --repeats $(REPEATS) --first-repeat $(FIRST_REPEAT)

scorecard:
	uv run python -m scripts.scorecard

# ADR 001 decision rule, one arm against Arm A (holdout tier unless TIER=hard|base).
compare:
	uv run python -m scripts.compare --arm $(ARM) --tier $(if $(filter all,$(TIER)),holdout,$(TIER))

smoke:
	uv run python -m scripts.smoke_models

test:
	uv run pytest -q

lint:
	uv run ruff check .
	uv run ruff format --check .

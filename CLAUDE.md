# CLAUDE.md — working conventions for retail-insights-copilot

## What this project is
An experiment: WHEN does multi-agent orchestration beat a strong single agent? Measured over
public U.S. retail data (Census Monthly Retail Trade, BLS CPI / average prices), with per-agent
traces in LangSmith. Honest measurement first: "tie" or "single agent wins" are valid results.

## Code style (the simplicity bar)
- Plain, readable Python a teammate understands in one pass.
- No base classes, plugin systems, factories, DI frameworks or "manager" classes unless a
  concrete need shows up in two or more places. Prefer plain functions and small modules.
- Functions under ~30 lines, one job, type hints, short docstring. Comments explain WHY.
- No metaprogramming, deep nesting, dense one-liners, unused config or future-proofing.
- If complexity is added, justify it in the commit message.

## Hard constraints
- Public data only: Census MRTS and BLS CPI / average prices. No employer data or terminology.
  Do not use the 84.51 Complete Journey or Instacart datasets.
- Never commit raw data, secrets or `.env`. Ingest scripts must be idempotent.
- Before writing LangChain / LangGraph / LangSmith code, check the current official docs.
  Direct dependencies are pinned exactly in `pyproject.toml`.

## Architecture decisions already made
- Graph state is a `TypedDict` whose values are Pydantic models. Nodes validate LLM output
  into Pydantic models before writing to state. (LangGraph docs default; `create_agent`
  requires TypedDict state.)
- All boundary models live in `src/ric/schemas.py`. Field descriptions are prompt text.
- No `langgraph-supervisor` (deprecated). Arm C is an explicit `StateGraph` with a router
  node, conditional edges and `Send` fan-out, so routing can be scored on its own.
- Structured output: bounded repair (max 2 retries feeding the validation error back), then a
  safe fallback with a caveat. Never swallow errors; count failures and repairs.
- Models are configured per role (`ROUTER_MODEL`, `ANALYST_MODEL`, `SINGLE_AGENT_MODEL`,
  `JUDGE_MODEL`) as `"<provider>:<model>"`. Changing models is a config change only.
- Dev cache is OFF for all evaluation runs (repeats measure variance).
- Expected eval values come from hand-written SQL, never from an LLM.

## Tracing conventions (details in docs/observability.md)
- Run name `{arm}.{agent}`, e.g. `armC.router`.
- Tags: `arm:<X>`, `agent:<name>`, `model:<name>`, `provider:<p>`, `tools:<n>`.
- Metadata: `RunMetadata` fields + `data_vintage`, `repeat_idx`, `cache_enabled`.
- Experiment prefix: `arm<X>__<model>__t<tools>__r<repeat>`.

## Commands
`make install | ingest | ask Q="..." | eval ARM=A | scorecard | smoke | test | lint`

## Workflow
- Small, reviewable commits. Phase 2 (multi-agent) only after Phase 1 results.
- ADR 001 (hypothesis) is committed before any arm comparison.
- No UI or deployment in early phases.

# retail-insights-copilot

An experiment-driven project that tests **when multi-agent orchestration beats a single agent**,
over public U.S. retail data, with per-agent performance traces in LangSmith.

> Status: Phase 1 (data + single-agent baseline) in progress. No results yet.

## Question
Given the same data, tools, models and evaluation, does a router + specialists design (or a
sequential pipeline) answer retail-analytics questions more accurately than one well-prompted
agent, and at what cost and latency? The hypothesis and the result that would make us say
"multi-agent is not worth it" are written down in `docs/adr/001-hypothesis.md` before any
comparison is run.

## Data (public only)
- U.S. Census Bureau, Monthly Retail Trade: sales by kind of business.
- U.S. Bureau of Labor Statistics: CPI food at home and average prices.

See `docs/data-sources.md` for series IDs, terms and the data vintage used.

## Quick start
```bash
cp .env.example .env      # add model + LangSmith keys (data sources need none)
make install
make ingest               # downloads public data into data/retail.duckdb (cached in data/raw/)
make ask Q="How did grocery store sales change year over year?"
make eval ARM=A
make test                 # no API keys needed
```

## Layout
| Folder | What lives there |
|---|---|
| `src/ric/` | The app: settings, schemas, guarded SQL tool, model setup, agent arms. |
| `ingest/` | Idempotent downloads of Census and BLS data into DuckDB, plus data-quality checks. |
| `semantic/` | `metrics.yaml`: table/column descriptions, metric definitions and glossary, injected into prompts. |
| `evals/` | Eval questions, hand-written SQL for expected values, evaluators and the eval runner. |
| `scripts/` | Model smoke test and the LangSmith scorecard generator. |
| `docs/` | Data sources, observability conventions, ADRs. |
| `tests/` | Unit tests using a fake LLM, so CI needs no API keys. |

## Results
None yet. Conclusions will apply only to the models tested.

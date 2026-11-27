# Observability

Every agent run is traced to LangSmith, in the project named by `LANGSMITH_PROJECT`.
`ric.settings.export_env()` turns tracing on only when `LANGSMITH_API_KEY` is set. Names,
tags and metadata are built in one place, `ric/tracing.py`, so every arm follows the same
conventions.

## Conventions

| What | Format | Example |
|---|---|---|
| Run name | `arm{X}.{agent}` | `armA.single_agent`, `armC.router` |
| Tags | `arm:<X>`, `agent:<name>`, `model:<name>`, `provider:<p>`, `tools:<n>` | `arm:A`, `provider:google_genai` |
| Metadata | `RunMetadata` fields + `data_vintage`, `repeat_idx`, `cache_enabled` | `data_vintage: bls:2026-10-01@50dc8509,census_mrts:2026-09-01@a56a014e` |
| Experiment prefix | `arm<X>__<model>__t<tools>__r<repeat>` | `armA__gemini-flash-lite-latest__t1__r0` |

- `git_sha` ends in `-dirty` when the run used uncommitted code. Commit before an eval run.
- `data_vintage` is built from the `data_vintage` table: each source's latest month and the
  first 8 characters of the raw file's hash.

## Evaluation runs

`make eval ARM=A [TIER=base|hard] [REPEATS=n]` runs one LangSmith experiment per repeat
over a dataset named
`ric-eval-<hash>`. The hash covers the questions, the expected values and the tolerances,
so a new data vintage or a changed question creates a new dataset rather than reusing stale
references. The run records these feedback keys per question:
- `value_correct`: the primary metric. It is null for clarify and refuse questions.
- `behavior_correct`: whether the arm answered, clarified or refused as expected.
- `input_tokens` and `output_tokens`.
- `tool_calls` and `sql_errors`.
- `repairs` and `fallback`.
- `latency_s`.

A local copy of each experiment goes to `reports/raw/eval-arm<X>-r<i>-<time>.jsonl`, which
is not committed. `make scorecard` summarizes those files offline, with accuracy split by
tier and category. Provider errors, such as
free-tier 503s, appear in the scorecard as their own count, so they are not mistaken for
wrong answers.

Latency includes time spent waiting on the client-side rate limiter, which is set under
free-tier limits. Comparisons between arms are only fair at the same model and provider.

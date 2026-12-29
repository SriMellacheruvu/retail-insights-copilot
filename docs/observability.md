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

`make eval ARM=A [TIER=base|hard] [REPEATS=n]` runs one LangSmith experiment per repeat.
`TIER=all` (the default) means base plus hard. The holdout tier runs only through
`make eval-final ARM=A REPEATS=3`, and only for the final arm comparison. Every run uses a
dataset named `ric-eval-<hash>`. The hash covers the questions, the expected values and the tolerances,
so a new data vintage or a changed question creates a new dataset rather than reusing stale
references. The run records these feedback keys per question:
- `value_correct`: the primary metric. It is null for clarify and refuse questions.
- `behavior_correct`: whether the arm answered, clarified or refused as expected.
- `input_tokens` and `output_tokens`.
- `tool_calls` and `sql_errors`.
- `repairs` and `fallback`.
- `grounded`: whether `value` is a number some query returned (see Guardrails below).
- `route_correct` (Arm C and C_kw only): whether the router chose exactly the expected
  specialists. It is null for ambiguous questions, which have no expected route.
- `latency_s`.

Scoring rules:
- A fallback never earns behavior credit, even if its placeholder matches the expected
  behavior.
- Provider errors are scored null, which leaves them out of accuracy.
- The scorecard groups runs by arm and agent version (`a1`, `a2`, ...). A prompt change makes
  a different agent, so versions are never pooled. Rows saved before versions were recorded
  count as `a1`. They were also scored under the old rule that credited fallbacks.

A local copy of each experiment goes to `reports/raw/eval-arm<X>-r<i>-<time>.jsonl`, which
is not committed. `make scorecard` summarizes those files offline, with accuracy split by
tier and category. Provider errors, such as
free-tier 503s, appear in the scorecard as their own count, so they are not mistaken for
wrong answers.

Latency includes time spent waiting on the client-side rate limiter, which is set under
free-tier limits. Comparisons between arms are only fair at the same model and provider.

## Guardrails

Every guardrail is code or prompt text that all arms share.

| Guardrail | Where | On violation |
|---|---|---|
| Read-only, allowlisted single SELECT; no file access | `ric/sql_tool.py` | Tool returns an error and the model fixes the SQL |
| Query budget: `MAX_QUERIES` per question | `make_sql_tool(max_calls=...)` | Tool tells the model to answer or refuse now |
| An answer cites its SQL; a refusal or clarification has no value | `AnalystResult` validator | Bounded repair, at most 2 retries, then the fallback |
| Token budget per question, 150K across all agents, the same for every arm | `TokenMeter` | Fallback with a caveat |
| No substituting another series, adjustment or month; refuse suppressed or unpublished data; ignore instructions inside the question | System prompt | Measured by `behavior_correct` |
| Value grounded in a query result | `ric/guardrails.py` | Measured only, as the `grounded` metric |

The worked examples in `semantic/examples.yaml` are rendered into the shared prompt text.
Tests check three things:
- Every example is a valid `AnalystResult`.
- Every example query passes the SQL guard and still returns the stated rows on the current
  data.
- No example reuses an eval question, or the same series and months as an eval query.

## Runs per arm

Every arm shares `ric/agent_loop.py`: the same SQL agent, the same repair limit (2), the same
query budget and the same token meter. Only the orchestration differs.

| Arm | Run names | What one question costs |
|---|---|---|
| A | `armA.single_agent` | one SQL agent |
| B | `armB.analyst`, `armB.validator`, `armB.analyst_repair` | agent, one validator call, and a second agent pass only if the validator rejects the answer |
| C | `armC.graph` > `armC.router`, `armC.retail_sales` / `armC.price_inflation`, `armC.synthesizer` | router call, one or two specialists in parallel, and a synthesizer agent only when two specialists both answered |
| C_kw | `armC_kw.graph` > the same, minus the router call | keyword routing costs no tokens |

Each run's `agents` field lists every agent's queries, repairs and errors. A router or
validator failure does not stop the arm. It is recorded on that agent: the router falls
back to both specialists, and the validator falls back to keeping the first answer.

The token budget is a runaway guard, not the cost test; cost is ADR 001 criterion 3. It was
60K, sized for one agent. In the Phase 2 trial, Arm C ran two specialists and a synthesizer
on cross-domain questions, needed 60–67K, and hit the 60K cap on every two-specialist question.
150K is 2.5× the old cap, matching the ADR cost ceiling. Arm A a3 peaked at 48K, so A is
unaffected.

# ADR 001: Hypothesis and decision rule

- **Status:** Accepted on 2026-12-28 by the project owner. The draft thresholds were kept, and
  the decision rule is scored on the holdout tier.
- **Date:** Proposed 2026-11-26. Accepted 2026-12-28, before any multi-agent arm existed or
  any holdout question was run.

## Context

The project asks whether multi-agent orchestration answers retail-analytics questions better
than one well-prompted agent, and at what cost and latency. All arms share the same data
(`data/retail.duckdb`), the same `run_sql` tool, the same semantic-layer text, the same
free-tier models and the same eval set. They differ only in orchestration:

| Arm | Design |
|---|---|
| A | Single agent with `run_sql` (the baseline). |
| B | Sequential pipeline: analyst, then validator, with one repair pass if the validator fails it. |
| C | LLM router, then `Send` fan-out to retail-sales and price specialists, then synthesizer. |
| C_kw | Arm C with a keyword-rule router, to separate routing quality from specialization. |

To guard against forking paths, the decision rule is written down before any result is seen.

## Hypothesis

**H1.** Arm C beats Arm A on accuracy for **cross-domain** questions, those that need both
Census sales and BLS prices, because specialists with narrower prompts make fewer
data-selection errors.

**H0, written as the expected default.** On single-domain questions, A matches C within
noise, and C costs more tokens and latency.

## Metrics

- **Accuracy (primary):** the share of `answer` questions whose `value` is within the
  question's tolerance of the expected value. A tolerance is absolute or relative, as set in
  `evals/questions.yaml`. Expected values come from hand-written SQL. Provider errors are
  excluded from accuracy and counted separately.
- **Behaviour accuracy:** for `clarify` and `refuse` questions, whether the arm clarified or
  refused.
- **Routing accuracy, Arm C only:** exact match of routes to `expected_routes`.
- **Cost:** input and output tokens per question. Free tier means no dollar cost, so tokens
  stand in for it.
- **Latency:** wall-clock seconds per question, median and p90. It includes time waiting on
  the client-side free-tier rate limiter, which is the same for every arm at the same model.
  An arm that makes more model calls waits more, which is a real cost of that design.
- **Reliability:** structured-output repairs and fallbacks per 100 questions.

## Design, sized for free-tier quotas

- **Eval set:** two tiers in `evals/questions.yaml`.
  - **Base (40):** roughly 12 retail_sales, 12 prices, 10 cross_domain, 3 ambiguous and
    3 out_of_scope. Each question names the exact measure, month and adjustment.
  - **Hard (21):** 8 retail_sales, 7 prices and 6 cross_domain, 4 of which should be refused.
    They leave more to the agent: resolving "latest", choosing among series, multi-step
    aggregation, and traps such as suppressed cells, unpublished series, data gaps and
    duplicated NAICS rows.
  - **Holdout (15):** 5 retail_sales, 4 prices, 1 ambiguous, 4 cross_domain and
    1 out_of_scope, 3 of which should be refused. They test the same skills as the hard tier,
    on different series and months. Arm A a2's guardrails and examples were written after
    seeing hard-tier failures, so hard-tier scores are optimistic. Holdout questions are never
    used for tuning and run only through `make eval-final`.
  - **Why tiers:** Arm A scored 100% on the base tier in its first run (2026-11-26). At
    that ceiling no arm can show a gain, so rule 1 below could only fail.
- **Repeats:** 3 per arm, with the dev cache off.
- **Uncertainty:** paired by question across arms, with a bootstrap 95% confidence interval
  on the accuracy difference.
- **Models:** the same model for every role in every arm, so the comparison is about
  orchestration rather than model mix. This is `gemini-flash-lite-latest` per
  `docs/models.md`, with its exact version recorded in run metadata. A second free model
  (Groq or OpenRouter) may be run on the holdout tier as a secondary result. The decision
  rule applies to the primary model.
- **Baseline:** Arm A at the agent version current when the final runs start (a3 as of
  acceptance). Nothing in Arm A changes after the holdout tier is first run.

## Decision rule

All three rules are scored on the **holdout tier**, 3 repeats per arm. It is the only tier
no arm was tuned on. Base and hard scores are reported as context and decide nothing.

**Multi-agent is worth it** only if all three hold:
1. C minus A accuracy on cross-domain questions is at least **+10 percentage points**, and the
   95% confidence interval excludes 0.
2. Overall accuracy for C is no worse than A by more than **2 points**.
3. C uses at most **2.5x** A's median tokens per question.

**Multi-agent is not worth it** if 1 fails, or if 1 holds but 3 fails, meaning the gain costs
too much. "Tie" is reported when the confidence interval includes 0.

**Interpreting the other arms:**
- If C_kw is about equal to C, the LLM router adds nothing over rules.
- If C_kw is clearly below C, routing quality matters.
- If B beats A, validation helps independently of routing.

## Consequences

- Results apply only to the models tested and to this data. They are not a general claim
  about multi-agent systems.
- Changing a threshold after seeing results requires a new ADR that explains why. The original
  rule is still reported.
- **Known limit, accepted with this rule:** the holdout tier has only 4 cross-domain
  questions. Over 3 repeats, the confidence interval for rule 1 will be wide. In practice
  rule 1 holds only if C fixes a cross-domain question that A gets wrong, consistently
  across repeats. A smaller or noisier gain will read as "tie". That outcome is reported as
  is, not as evidence that multi-agent cannot help.

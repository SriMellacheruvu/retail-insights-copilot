# Models

**Rule: free-tier models only.** Every role (`ROUTER_MODEL`, `ANALYST_MODEL`,
`SINGLE_AGENT_MODEL`, `JUDGE_MODEL`) uses a model that is free to call: Gemini API free tier,
Groq free plan, or OpenRouter `:free` models. `ric/models.py` only builds models for these
providers, and each gets a client-side rate limiter set under its free-tier requests per
minute.

Free tiers have low per-minute and per-day limits, so:
- Runs are paced instead of retried into 429s. The limiter is shared per provider, because
  limits apply per project or org, not per model.
- Eval sets and repeat counts are sized to fit a day's quota.
- Free-tier capacity varies. A model that times out today is recorded as such, not quietly
  replaced mid-experiment.

## How defaults are chosen

`make smoke` runs two capability checks on each candidate in `scripts/smoke_models.py`:
1. **structured:** route a question into a valid `RouterDecision`.
2. **tool_call:** call `run_sql` and get the expected value. The expected value comes from
   hand-written SQL.

This is a pass/fail gate, one call per check, not an accuracy measurement. Raw results are
saved to `reports/raw/smoke-*.json`, which is not committed. Use `--only <text>` to rerun
some of the candidates.

## Smoke results

### 2026-11-26 (Gemini key only)

| Model | structured | tool_call | Notes |
|---|---|---|---|
| `google_genai:gemini-flash-lite-latest` | PASS, 0.9 s, 24 in / 61 out tokens | PASS, 8.8 s, 1,427 in / 103 out | SQL filtered on `naics_code = '4451'` and adjusted data, as the semantic layer instructs |
| `google_genai:gemini-flash-latest` | FAIL | FAIL | 504 DEADLINE_EXCEEDED, then 503 "high demand" on a retry; free-tier capacity, not a code issue |
| `groq:openai/gpt-oss-20b` | skipped | skipped | no `GROQ_API_KEY` |
| `groq:openai/gpt-oss-120b` | skipped | skipped | no `GROQ_API_KEY` |
| `groq:qwen/qwen3.8-27b` | skipped | skipped | no `GROQ_API_KEY` |

**Provisional default:** `google_genai:gemini-flash-lite-latest` for every role. It is the
only candidate that passed.

**Known limitations of this default:**
- **The judge is the same model it judges,** which risks self-preference bias. Once a Groq key
  is set, move `JUDGE_MODEL` to a passing Groq model so judge and subject come from different
  families.
- **One provider means one model family.** Conclusions apply only to the models tested.
- **The `-latest` aliases are hot-swapped by Google,** with two weeks' notice. Record the
  model version from the response metadata with each eval run, and pin a dated model code
  before final runs.

### 2026-11-26 (Groq key added)

| Model | structured | tool_call |
|---|---|---|
| `groq:openai/gpt-oss-20b` | PASS, 3.8 s | PASS, 2.5 s |
| `groq:openai/gpt-oss-120b` | PASS, 2.8 s | PASS, 2.5 s |
| `groq:qwen/qwen3.8-27b` | PASS, 2.8 s | PASS, 3.1 s |

**Why Groq is not the subject model (yet):** the Groq free plan caps each model at 8K tokens
per minute and 200K per day. One Arm A question uses about 4K–19K tokens, because the
semantic layer is resent with every model call. That means:
- one question can exceed the per-minute limit;
- one full repeat of 40 questions (about 400K tokens) exceeds the daily limit.

Gemini flash-lite stays the subject model for every role, and Groq is the natural
**judge**, which makes few calls and comes from a different model family. If a Groq model is
added as a second subject later, run its eval over several days or on a subset.

Rerun `make smoke` after adding keys and update these tables.

## Daily quota in practice

The Gemini free-tier daily quota for `gemini-flash-lite-latest` (429 RESOURCE_EXHAUSTED)
has run out at different points:
- On 2026-11-28, after about two repeats of the 61 base and hard questions.
- On 2026-12-28, after **one** repeat. Nothing else used the quota that day.

At about 6 model calls per question for Arm A, one repeat is roughly 370 calls. The daily
limit therefore appears to be roughly 400 to 750 calls, and it may have been lowered. Arms B
and C make more calls per question than A.

Plan for **one repeat of the 61 questions per day** with `FIRST_REPEAT` set, or about four
arm-repeats of the 15 holdout questions. The quota resets at midnight Pacific time.

The runner protects results from quota failures:
- A repeat where more than 10% of questions hit provider errors is saved as `infra-*`.
- The scorecard ignores `infra-*` files.
- The run stops instead of using up the remaining repeats on instant failures.

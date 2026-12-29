"""Arm B: the single agent, then a validator, then one repair pass if the validator rejects.

Tests whether checking the work helps on its own, without routing or specialists. The analyst
is exactly Arm A's agent (same prompt and limits); only the review step is new. The validator
has no tools: it judges the answer against the query results the analyst saw.
"""

import time

import duckdb
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage

from ric.agent_loop import TokenMeter, arm_output, invoke_structured, run_sql_agent
from ric.arm_a import MAX_QUERIES, RECURSION_LIMIT, system_prompt
from ric.models import build_chat_model
from ric.schemas import AgentTrace, AnalystResult, ArmOutput, ValidatorVerdict
from ric.semantic import load_semantic_text
from ric.settings import Settings
from ric.sql_tool import make_sql_tool
from ric.tracing import data_vintage, run_config

AGENT_VERSION = "b1"
# The validator sees the last few query results, capped, so one review stays a small call.
RESULTS_SHOWN = 3
RESULT_CHARS = 1500

VALIDATOR_PROMPT = """You review a data analyst's answer to a question about U.S. retail \
sales and prices. You cannot run queries; judge only from the question, the answer, its SQL \
and the query results shown.

Reject the answer (passed = false) if any of these is true:
- The SQL measures something other than what was asked: a different business, item or \
series, a different adjustment (seasonally adjusted vs not), different months, or a metric \
computed differently from the definitions below.
- `value` is not supported by the query results (rounding to the stated precision is fine).
- The question asks for data that is missing, suppressed or not published, but the answer \
gives a number anyway, for example from a substitute series.
Otherwise pass it. List each problem in `issues` as one specific, fixable sentence.

{semantic}"""


def validator_messages(question: str, answer: AnalystResult, outputs: list[str]) -> list:
    """The validator's input: the question, the answer, and the latest query results."""
    shown = "\n".join(out[:RESULT_CHARS] for out in outputs[-RESULTS_SHOWN:]) or "(none)"
    return [
        SystemMessage(VALIDATOR_PROMPT.format(semantic=load_semantic_text())),
        HumanMessage(
            f"Question: {question}\n\nAnalyst answer (JSON): {answer.model_dump_json()}\n\n"
            f"Query results the analyst saw, latest last:\n{shown}"
        ),
    ]


def repair_message(question: str, answer: AnalystResult, verdict: ValidatorVerdict) -> str:
    """The analyst's second-pass prompt: the question plus the reviewer's issues."""
    issues = "\n".join(f"- {issue}" for issue in verdict.issues) or "- (no detail given)"
    return (
        f"{question}\n\nA reviewer rejected your earlier answer:\n{issues}\n\n"
        f"Earlier answer (JSON): {answer.model_dump_json()}\n"
        "Answer the question again, fixing these issues and following every rule."
    )


def _config(agent: str, spec: str, vintage: str, repeat_idx: int, meter: TokenMeter) -> dict:
    """Trace config for one of Arm B's agents."""
    config = run_config("B", agent, AGENT_VERSION, spec, 1, vintage, repeat_idx, False)
    return config | {"callbacks": [meter], "recursion_limit": RECURSION_LIMIT}


def _review(
    model: BaseChatModel, question: str, first: AnalystResult, trace: AgentTrace, config: dict
) -> tuple[ValidatorVerdict | None, AgentTrace]:
    """Validate an answer. Refusals and clarifications pass through unreviewed: the validator
    has no data access, so it cannot tell a justified refusal from a lazy one."""
    if first.behavior != "answer":
        return None, AgentTrace(name="validator", error=None)
    messages = validator_messages(question, first, trace.sql_outputs)
    verdict, repairs, error = invoke_structured(model, ValidatorVerdict, messages, config)
    return verdict, AgentTrace(name="validator", repairs=repairs, error=error)


def run_arm_b(
    question: str,
    con: duckdb.DuckDBPyConnection,
    settings: Settings,
    repeat_idx: int = 0,
    model: BaseChatModel | None = None,
) -> ArmOutput:
    """Analyst, validator, and at most one repair pass. Provider errors propagate."""
    meter, spec, vintage = (
        TokenMeter(settings.run_token_budget),
        settings.analyst_model,
        data_vintage(con),
    )
    model = model or build_chat_model(spec, settings.temperature)

    def analyst(message: str, name: str) -> tuple[AnalystResult | None, AgentTrace]:
        # A fresh tool per pass, so the repair pass gets its own query budget.
        tool = make_sql_tool(con, settings.sql_row_limit, settings.sql_timeout_seconds, MAX_QUERIES)
        config = _config(name, spec, vintage, repeat_idx, meter)
        return run_sql_agent(model, tool, system_prompt(), message, name, config)

    start = time.perf_counter()
    first, first_trace = analyst(question, "analyst")
    if first is None:
        return arm_output(None, [first_trace], meter, time.perf_counter() - start)
    config = _config("validator", spec, vintage, repeat_idx, meter)
    verdict, review_trace = _review(model, question, first, first_trace, config)
    traces, final = [first_trace, review_trace], first
    if verdict is not None and not verdict.passed:
        second, second_trace = analyst(repair_message(question, first, verdict), "analyst_repair")
        traces.append(second_trace)
        final = second or _flagged(first, verdict)
    passed = None if verdict is None else verdict.passed
    return arm_output(final, traces, meter, time.perf_counter() - start, validator_passed=passed)


def _flagged(answer: AnalystResult, verdict: ValidatorVerdict) -> AnalystResult:
    """The first answer, kept when the repair pass itself failed, with the issues attached."""
    caveats = [*answer.caveats, *(f"Reviewer flagged: {issue}" for issue in verdict.issues)]
    return answer.model_copy(update={"caveats": caveats})

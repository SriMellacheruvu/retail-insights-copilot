"""The control logic every arm shares: a SQL agent with bounded repair, a structured-output
call with bounded repair, and a token meter. All arms use it, so that any difference between
arms comes from orchestration, not from different retry or budget rules.
"""

import json
import threading
from collections.abc import Callable

from langchain.agents import create_agent
from langchain.agents.structured_output import ToolStrategy
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, HumanMessage, ToolMessage
from langchain_core.tools import BaseTool
from langgraph.errors import GraphRecursionError
from pydantic import BaseModel

from ric.guardrails import is_grounded
from ric.schemas import AgentTrace, AnalystResult, ArmOutput

MAX_REPAIRS = 2


class TokenBudgetExceeded(RuntimeError):
    """The run used more tokens than RUN_TOKEN_BUDGET allows."""


class RepairLimitExceeded(RuntimeError):
    """The model failed structured-output validation more than MAX_REPAIRS times."""


class TokenMeter(BaseCallbackHandler):
    """Counts tokens for every model call and stops the run when the budget is exceeded.
    One meter covers a whole question, including parallel branches, hence the lock."""

    raise_error = True  # otherwise LangChain logs callback exceptions and carries on

    def __init__(self, budget: int) -> None:
        self.budget = budget
        self.input_tokens = 0
        self.output_tokens = 0
        self._lock = threading.Lock()

    def on_llm_end(self, response, **kwargs) -> None:
        with self._lock:
            for generations in response.generations:
                for gen in generations:
                    usage = getattr(getattr(gen, "message", None), "usage_metadata", None) or {}
                    self.input_tokens += usage.get("input_tokens", 0)
                    self.output_tokens += usage.get("output_tokens", 0)
            total = self.input_tokens + self.output_tokens
        if total > self.budget:
            raise TokenBudgetExceeded(f"used {total} tokens")


def repair_handler(counter: dict) -> Callable[[Exception], str]:
    """ToolStrategy error handler: feed the error back twice, then give up loudly."""

    def handle(err: Exception) -> str:
        if counter["repairs"] >= MAX_REPAIRS:
            raise RepairLimitExceeded(f"still invalid after {MAX_REPAIRS} repairs: {err}")
        counter["repairs"] += 1
        return f"Your answer did not validate: {err}\nFix it and return the answer again."

    return handle


def count_tool_use(messages: list) -> tuple[int, int]:
    """(run_sql calls, run_sql calls whose result carried an error)."""
    calls = sum(
        1
        for m in messages
        if isinstance(m, AIMessage)
        for tc in m.tool_calls
        if tc["name"] == "run_sql"
    )
    errors = sum(
        1
        for m in messages
        if isinstance(m, ToolMessage) and m.name == "run_sql" and json.loads(m.content).get("error")
    )
    return calls, errors


def sql_outputs(messages: list) -> list[str]:
    """Raw JSON results of every run_sql call, for the grounding check."""
    return [m.content for m in messages if isinstance(m, ToolMessage) and m.name == "run_sql"]


def fallback_result(reason: str | None) -> AnalystResult:
    """Safe answer when no validated result exists: no number, and a caveat saying why.
    It is marked 'refuse' (the arm declined to answer); scoring never credits a fallback."""
    return AnalystResult(
        behavior="refuse",
        answer="I could not produce a validated answer to this question.",
        rows_summary="",
        caveats=[f"Fallback: {reason}"],
    )


def run_sql_agent(
    model: BaseChatModel,
    tool: BaseTool,
    system_prompt: str,
    user_message: str,
    name: str,
    config: dict,
) -> tuple[AnalystResult | None, AgentTrace]:
    """Run one tool-calling agent to a validated AnalystResult. Budget, repair and recursion
    failures come back as a None result with the error in the trace; provider errors raise."""
    counter = {"repairs": 0}
    agent = create_agent(
        model,
        tools=[tool],
        system_prompt=system_prompt,
        response_format=ToolStrategy(AnalystResult, handle_errors=repair_handler(counter)),
        name=name,
    )
    messages, result, error = [], None, None
    try:
        state = agent.invoke({"messages": [HumanMessage(user_message)]}, config=config)
        messages, result = state["messages"], state.get("structured_response")
        error = None if result is not None else "agent ended without a structured answer"
    except (RepairLimitExceeded, TokenBudgetExceeded, GraphRecursionError) as err:
        error = f"{type(err).__name__}: {err}"
    calls, sql_errors = count_tool_use(messages)
    trace = AgentTrace(
        name=name,
        tool_calls=calls,
        sql_errors=sql_errors,
        repairs=counter["repairs"],
        sql_outputs=sql_outputs(messages),
        error=error,
    )
    return result, trace


def invoke_structured[T: BaseModel](
    model: BaseChatModel, schema: type[T], messages: list, config: dict
) -> tuple[T | None, int, str | None]:
    """One structured-output call with bounded repair: the validation error is fed back at
    most MAX_REPAIRS times. Returns (parsed or None, repairs used, error or None)."""
    runnable = model.with_structured_output(schema, include_raw=True)
    messages = list(messages)
    for repairs in range(MAX_REPAIRS + 1):
        try:
            out = runnable.invoke(messages, config=config)
        except TokenBudgetExceeded as err:
            return None, repairs, f"TokenBudgetExceeded: {err}"
        if out["parsed"] is not None:
            return out["parsed"], repairs, None
        error = out["parsing_error"]
        messages += [out["raw"], HumanMessage(f"That did not validate: {error}\nTry again.")]
    return None, MAX_REPAIRS, f"RepairLimitExceeded: {error}"


def arm_output(
    result: AnalystResult | None,
    traces: list[AgentTrace],
    meter: TokenMeter,
    latency_s: float,
    **extra,
) -> ArmOutput:
    """Sum per-agent traces into one ArmOutput. A None result becomes the safe fallback,
    carrying the first agent error as its reason."""
    error = next((t.error for t in traces if t.error), None) if result is None else None
    final = result or fallback_result(error or "no answer")
    outputs = [out for t in traces for out in t.sql_outputs]
    return ArmOutput(
        result=final,
        tool_calls=sum(t.tool_calls for t in traces),
        sql_errors=sum(t.sql_errors for t in traces),
        repairs=sum(t.repairs for t in traces),
        fallback=result is None,
        error=(error or "no answer") if result is None else None,
        input_tokens=meter.input_tokens,
        output_tokens=meter.output_tokens,
        latency_s=round(latency_s, 2),
        grounded=is_grounded(final.value, outputs),
        agents=traces,
        **extra,
    )

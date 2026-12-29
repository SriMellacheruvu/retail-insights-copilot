"""Arm C (and C_kw): router, `Send` fan-out to specialists, then a synthesizer.

An explicit LangGraph StateGraph, so routing is a separate, scoreable step:

    START -> router -(Send per route)-> specialist x1..2 -> synthesizer -> END
                    \\-> out_of_scope -> END

Specialists are Arm A's agent with a focus paragraph in front of the same prompt, so they
know the same rules and data; only their scope is narrower. A single specialist's answer
passes straight through. For two, the synthesizer (also a SQL agent) computes the combined
number in SQL from the specialists' queries, so the final value stays grounded.
"""

import time
from functools import partial

import duckdb
from langchain_core.language_models import BaseChatModel
from langgraph.graph import END, START, StateGraph
from langgraph.types import Send

from ric.agent_loop import TokenMeter, arm_output, run_sql_agent
from ric.arm_a import MAX_QUERIES, RECURSION_LIMIT, system_prompt
from ric.models import build_chat_model
from ric.routing import keyword_route, llm_route
from ric.schemas import (
    AgentTrace,
    AnalystResult,
    Arm,
    ArmCState,
    ArmOutput,
    SpecialistFinding,
    SpecialistTask,
)
from ric.settings import Settings
from ric.sql_tool import make_sql_tool
from ric.tracing import data_vintage, run_config

AGENT_VERSION = "c1"
GRAPH_RECURSION_LIMIT = 10  # router, specialists, synthesizer: a few steps, never loops

FOCUS = {
    "retail_sales": """You are the RETAIL SALES specialist on a team. Work only with \
mrts_sales. If the question also involves prices or inflation, another specialist handles \
that part: answer only the retail-sales part, giving the sales measure the question needs \
(for example year-over-year sales growth for the month asked). Do not refuse because of the \
other part.""",
    "price_inflation": """You are the PRICES specialist on a team. Work only with \
bls_series and bls_values. If the question also involves retail sales, another specialist \
handles that part: answer only the price part, giving the price measure the question needs \
(for example year-over-year CPI inflation for the month asked). Do not refuse because of \
the other part.""",
    "synthesizer": """You are the SYNTHESIZER on a team. Two specialists each answered part \
of the question; their findings, with SQL, are below the question. Check that each part \
measures what the question asks (fix it if not), then compute the final number in ONE SQL \
query that reuses their queries (for example as CTEs), so the value is a query result.""",
}


def specialist_prompt(role: str) -> str:
    """A specialist's prompt: its focus, then Arm A's full prompt (rules, examples, data)."""
    return f"{FOCUS[role]}\n\n{system_prompt()}"


def synthesis_message(question: str, findings: list[SpecialistFinding]) -> str:
    """The synthesizer's input: the question, then each specialist's answer as JSON."""
    parts = [f"{f.route}: {f.result.model_dump_json()}" for f in findings if f.result]
    return f"{question}\n\nSpecialist findings:\n" + "\n".join(parts)


def combine(findings: list[SpecialistFinding]) -> AnalystResult | None:
    """The final answer when no synthesis is needed, or None when it is. A clarification or
    refusal from either part decides the whole answer; one answer passes through."""
    for behavior in ("clarify", "refuse"):
        for f in findings:
            if f.result.behavior == behavior:
                return f.result
    return findings[0].result if len(findings) == 1 else None


def dispatch(state: ArmCState) -> list[Send] | str:
    """Conditional edge after the router: one Send per specialist, or the refusal node."""
    routes = [r for r in state["decision"].routes if r != "out_of_scope"]
    if not routes:
        return "out_of_scope"
    return [Send("specialist", {"question": state["question"], "route": r}) for r in routes]


def out_of_scope(state: ArmCState) -> dict:
    """The router found no specialist whose data could answer: refuse, saying why."""
    reason = state["decision"].rationale
    answer = f"The available data (Census retail sales, BLS prices) cannot answer this. {reason}"
    return {"final": AnalystResult(behavior="refuse", answer=answer, rows_summary="")}


def build_graph(router, specialist, synthesizer):
    """Wire the nodes. Each node is a plain function closed over the run's settings."""
    builder = StateGraph(ArmCState)
    builder.add_node("router", router)
    builder.add_node("specialist", specialist, input_schema=SpecialistTask)
    builder.add_node("synthesizer", synthesizer)
    builder.add_node("out_of_scope", out_of_scope)
    builder.add_edge(START, "router")
    builder.add_conditional_edges("router", dispatch, ["specialist", "out_of_scope"])
    builder.add_edge("specialist", "synthesizer")
    builder.add_edge("synthesizer", END)
    builder.add_edge("out_of_scope", END)
    return builder.compile()


def make_nodes(arm: Arm, con, settings: Settings, models: dict, repeat_idx: int) -> tuple:
    """Router, specialist and synthesizer node functions for one question."""
    vintage = data_vintage(con)

    def config(agent: str, spec: str) -> dict:
        # No callbacks here: nested runs inherit the graph's token meter and tracer.
        cfg = run_config(arm, agent, AGENT_VERSION, spec, 1, vintage, repeat_idx, False)
        return cfg | {"recursion_limit": RECURSION_LIMIT}

    def sql_agent(role: str, message: str) -> tuple[AnalystResult | None, AgentTrace]:
        tool = make_sql_tool(con, settings.sql_row_limit, settings.sql_timeout_seconds, MAX_QUERIES)
        return run_sql_agent(
            models["analyst"],
            tool,
            specialist_prompt(role),
            message,
            role,
            config(role, settings.analyst_model),
        )

    def router(state: ArmCState) -> dict:
        if arm == "C_kw":
            return {"decision": keyword_route(state["question"])}
        decision, trace = llm_route(
            models["router"], state["question"], config("router", settings.router_model)
        )
        return {"decision": decision, "traces": [trace]}

    def specialist(task: SpecialistTask) -> dict:
        result, trace = sql_agent(task["route"], task["question"])
        return {
            "findings": [SpecialistFinding(route=task["route"], result=result)],
            "traces": [trace],
        }

    def synthesizer(state: ArmCState) -> dict:
        findings = sorted(state["findings"], key=lambda f: f.route)  # stable order
        if any(f.result is None for f in findings):
            return {}  # a specialist failed: no final answer, so the arm falls back
        final = combine(findings)
        if final is not None:
            return {"final": final}
        result, trace = sql_agent("synthesizer", synthesis_message(state["question"], findings))
        return {"traces": [trace]} | ({"final": result} if result else {})

    return router, specialist, synthesizer


def run_arm_c(
    question: str,
    con: duckdb.DuckDBPyConnection,
    settings: Settings,
    repeat_idx: int = 0,
    model: BaseChatModel | None = None,
    arm: Arm = "C",
) -> ArmOutput:
    """Answer one question with the router-specialists-synthesizer graph.

    `model` overrides every role (tests pass a fake). Provider errors propagate."""
    meter = TokenMeter(settings.run_token_budget)
    models = {
        "router": model or build_chat_model(settings.router_model, settings.temperature),
        "analyst": model or build_chat_model(settings.analyst_model, settings.temperature),
    }
    graph = build_graph(*make_nodes(arm, con, settings, models, repeat_idx))
    config = run_config(
        arm, "graph", AGENT_VERSION, settings.analyst_model, 1, data_vintage(con), repeat_idx, False
    )
    config |= {"callbacks": [meter], "recursion_limit": GRAPH_RECURSION_LIMIT}
    start = time.perf_counter()
    state = graph.invoke({"question": question}, config=config)
    decision = state["decision"]
    return arm_output(
        state.get("final"),
        state.get("traces", []),
        meter,
        time.perf_counter() - start,
        routes=decision.routes,
    )


run_arm_c_kw = partial(run_arm_c, arm="C_kw")

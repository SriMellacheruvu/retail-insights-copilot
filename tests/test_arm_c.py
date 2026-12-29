"""Arm C and C_kw control logic: routing, fan-out, pass-through, synthesis and fallbacks."""

from ric.arm_c import run_arm_c, run_arm_c_kw
from ric.routing import keyword_route, normalize
from ric.schemas import RouterDecision
from tests.fakes import PRICES, QUERY, RETAIL, ROUTER, SYNTH, VALID, ByRoleModel, call, settings

BOTH = {"routes": ["retail_sales", "price_inflation"], "confidence": 0.9, "rationale": "r"}
PRICE_ANSWER = VALID | {"answer": "CPI up.", "value": 3.0, "sql": "SELECT 3"}
REAL_GROWTH = VALID | {"answer": "Real growth -1.6.", "value": 76009.0}


def test_single_route_answer_passes_through(con):
    route = {"routes": ["retail_sales"], "confidence": 1, "rationale": "sales"}
    model = ByRoleModel(
        scripts={
            ROUTER: [call("RouterDecision", route)],
            RETAIL: [call("run_sql", QUERY), call("AnalystResult", VALID, "2")],
        }
    )
    out = run_arm_c("q", con, settings(), model=model)
    assert out.routes == ["retail_sales"] and not out.fallback
    assert out.result.value == 76009.0 and out.grounded
    assert [a.name for a in out.agents] == ["router", "retail_sales"]
    assert out.input_tokens == 300  # router + 2 specialist calls, counted across nodes


def test_two_routes_fan_out_then_synthesize(con):
    model = ByRoleModel(
        scripts={
            ROUTER: [call("RouterDecision", BOTH)],
            RETAIL: [call("AnalystResult", VALID)],
            PRICES: [call("AnalystResult", PRICE_ANSWER)],
            SYNTH: [call("run_sql", QUERY), call("AnalystResult", REAL_GROWTH, "2")],
        }
    )
    out = run_arm_c("q", con, settings(), model=model)
    assert sorted(a.name for a in out.agents) == [
        "price_inflation",
        "retail_sales",
        "router",
        "synthesizer",
    ]
    assert out.result.answer == "Real growth -1.6." and out.tool_calls == 1


def test_a_refusing_part_decides_without_synthesis(con):
    refuse = {"behavior": "refuse", "answer": "Not published.", "rows_summary": ""}
    model = ByRoleModel(
        scripts={
            ROUTER: [call("RouterDecision", BOTH)],
            RETAIL: [call("AnalystResult", refuse)],
            PRICES: [call("AnalystResult", PRICE_ANSWER)],
        }
    )
    out = run_arm_c("q", con, settings(), model=model)
    assert out.result.behavior == "refuse" and not out.fallback
    assert "synthesizer" not in [a.name for a in out.agents]


def test_out_of_scope_refuses_without_specialists(con):
    route = {"routes": ["out_of_scope"], "confidence": 1, "rationale": "a single company"}
    model = ByRoleModel(scripts={ROUTER: [call("RouterDecision", route)]})
    out = run_arm_c("q", con, settings(), model=model)
    assert out.routes == ["out_of_scope"] and out.result.behavior == "refuse"
    assert "single company" in out.result.answer


def test_router_failure_falls_back_to_both_specialists(con):
    bad = {"routes": "nope"}
    model = ByRoleModel(
        scripts={
            ROUTER: [call("RouterDecision", bad, str(i)) for i in range(3)],
            RETAIL: [call("AnalystResult", VALID)],
            PRICES: [call("AnalystResult", PRICE_ANSWER)],
            SYNTH: [call("AnalystResult", REAL_GROWTH)],
        }
    )
    out = run_arm_c("q", con, settings(), model=model)
    assert out.routes == ["retail_sales", "price_inflation"]
    assert "RepairLimitExceeded" in out.agents[0].error and not out.fallback


def test_failed_specialist_means_fallback(con):
    invalid = {"value": "nope"}
    route = {"routes": ["retail_sales"], "confidence": 1, "rationale": "sales"}
    model = ByRoleModel(
        scripts={
            ROUTER: [call("RouterDecision", route)],
            RETAIL: [call("AnalystResult", invalid, str(i)) for i in range(3)],
        }
    )
    out = run_arm_c("q", con, settings(), model=model)
    assert out.fallback and "RepairLimitExceeded" in out.error


def test_keyword_arm_makes_no_router_call(con):
    model = ByRoleModel(scripts={RETAIL: [call("AnalystResult", VALID)]})
    out = run_arm_c_kw("What were grocery store sales?", con, settings(), model=model)
    assert out.routes == ["retail_sales"] and out.input_tokens == 100
    assert [a.name for a in out.agents] == ["retail_sales"]


def test_keyword_routes():
    assert keyword_route("Did sales beat inflation?").routes == ["retail_sales", "price_inflation"]
    assert keyword_route("What will prices do next year?").routes == ["out_of_scope"]
    assert keyword_route("How is it going?").routes == ["retail_sales", "price_inflation"]


def test_normalize_prefers_a_specialist_over_out_of_scope():
    mixed = RouterDecision(routes=["out_of_scope", "retail_sales"], confidence=1, rationale="r")
    assert normalize(mixed).routes == ["retail_sales"]

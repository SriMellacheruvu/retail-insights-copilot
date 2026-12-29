"""Arm A control logic with a scripted fake model: tool use, bounded repair, token budget."""

from ric.agent_loop import MAX_REPAIRS
from ric.arm_a import MAX_QUERIES, run_arm_a
from tests.fakes import VALID, ScriptedModel
from tests.fakes import call as _call
from tests.fakes import settings as _settings


def test_queries_then_answers(con):
    model = ScriptedModel(
        messages=iter(
            [
                _call(
                    "run_sql",
                    {"query": "SELECT max(sales_musd) FROM mrts_sales", "purpose": "x"},
                    "1",
                ),
                _call("run_sql", {"query": "SELECT * FROM nope", "purpose": "x"}, "2"),
                _call("AnalystResult", VALID, "3"),
            ]
        )
    )
    out = run_arm_a("q", con, _settings(), model=model)
    assert not out.fallback
    assert out.result.value == 76009.0
    assert out.grounded  # 76009 is what the first query returned
    assert (out.tool_calls, out.sql_errors, out.repairs) == (2, 1, 0)
    assert (out.input_tokens, out.output_tokens) == (300, 30)


def test_repair_is_bounded_then_falls_back(con):
    invalid = {"value": "not a number"}  # missing required fields, wrong type
    model = ScriptedModel(
        messages=iter([_call("AnalystResult", invalid, str(i)) for i in range(MAX_REPAIRS + 1)])
    )
    out = run_arm_a("q", con, _settings(), model=model)
    assert out.fallback and out.repairs == MAX_REPAIRS
    assert "RepairLimitExceeded" in out.error
    assert out.result.value is None and out.result.caveats
    assert out.result.behavior == "refuse" and out.grounded is None


def test_repair_succeeds_within_limit(con):
    model = ScriptedModel(
        messages=iter(
            [
                _call("AnalystResult", {"value": 1.0}, "1"),
                _call("AnalystResult", VALID, "2"),
            ]
        )
    )
    out = run_arm_a("q", con, _settings(), model=model)
    assert not out.fallback and out.repairs == 1


def test_token_budget_stops_the_run(con):
    model = ScriptedModel(
        messages=iter(
            [
                _call("run_sql", {"query": "SELECT 1", "purpose": "x"}, "1"),
                _call("AnalystResult", VALID, "2"),
            ]
        )
    )
    out = run_arm_a("q", con, _settings(run_token_budget=50), model=model)
    assert out.fallback and "TokenBudgetExceeded" in out.error


def test_answer_without_sql_is_repaired(con):
    no_sql = {k: v for k, v in VALID.items() if k != "sql"}  # schema guardrail rejects this
    model = ScriptedModel(
        messages=iter([_call("AnalystResult", no_sql, "1"), _call("AnalystResult", VALID, "2")])
    )
    out = run_arm_a("q", con, _settings(), model=model)
    assert not out.fallback and out.repairs == 1


def test_value_not_returned_by_any_query_is_ungrounded(con):
    model = ScriptedModel(messages=iter([_call("AnalystResult", VALID | {"value": 3.3}, "1")]))
    out = run_arm_a("q", con, _settings(), model=model)
    assert out.grounded is False


def test_query_budget_tells_the_model_to_stop(con):
    query = {"query": "SELECT 1", "purpose": "x"}
    calls = [_call("run_sql", query, str(i)) for i in range(MAX_QUERIES + 1)]
    model = ScriptedModel(messages=iter([*calls, _call("AnalystResult", VALID, "z")]))
    out = run_arm_a("q", con, _settings(), model=model)
    assert not out.fallback
    assert (out.tool_calls, out.sql_errors) == (MAX_QUERIES + 1, 1)  # the over-budget call

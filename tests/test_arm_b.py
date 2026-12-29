"""Arm B control logic: the validator gates a single repair pass, and refusals skip review."""

from ric.agent_loop import MAX_REPAIRS
from ric.arm_b import run_arm_b
from tests.fakes import QUERY, VALID, call, scripted, settings

REFUSE = {"behavior": "refuse", "answer": "Not published.", "rows_summary": ""}


def test_passed_answer_is_kept_without_repair(con):
    model = scripted(
        call("run_sql", QUERY),
        call("AnalystResult", VALID, "2"),
        call("ValidatorVerdict", {"passed": True}, "3"),
    )
    out = run_arm_b("q", con, settings(), model=model)
    assert out.validator_passed is True and not out.fallback
    assert [a.name for a in out.agents] == ["analyst", "validator"]
    assert out.result.value == 76009.0 and out.grounded
    assert (out.input_tokens, out.tool_calls) == (300, 1)


def test_rejected_answer_gets_one_repair_pass(con):
    fixed = VALID | {"answer": "Fixed.", "value": 76001.0, "sql": "SELECT 76001"}
    model = scripted(
        call("AnalystResult", VALID | {"value": 5.0}, "1"),
        call("ValidatorVerdict", {"passed": False, "issues": ["wrong month"]}, "2"),
        call("AnalystResult", fixed, "3"),
    )
    out = run_arm_b("q", con, settings(), model=model)
    assert out.validator_passed is False
    assert [a.name for a in out.agents] == ["analyst", "validator", "analyst_repair"]
    assert out.result.answer == "Fixed."


def test_failed_repair_keeps_first_answer_with_the_issues(con):
    invalid = {"value": "nope"}
    model = scripted(
        call("AnalystResult", VALID, "1"),
        call("ValidatorVerdict", {"passed": False, "issues": ["wrong series"]}, "2"),
        *[call("AnalystResult", invalid, str(i)) for i in range(3, 4 + MAX_REPAIRS)],
    )
    out = run_arm_b("q", con, settings(), model=model)
    assert not out.fallback and out.result.value == 76009.0
    assert "Reviewer flagged: wrong series" in out.result.caveats
    assert "RepairLimitExceeded" in out.agents[-1].error


def test_refusal_is_not_reviewed(con):
    out = run_arm_b("q", con, settings(), model=scripted(call("AnalystResult", REFUSE)))
    assert out.result.behavior == "refuse" and out.validator_passed is None
    assert out.input_tokens == 100  # one model call: no validator


def test_validator_repair_is_bounded(con):
    bad_verdict = {"issues": "not a list"}
    model = scripted(
        call("AnalystResult", VALID, "1"),
        *[call("ValidatorVerdict", bad_verdict, str(i)) for i in range(2, 3 + MAX_REPAIRS)],
    )
    out = run_arm_b("q", con, settings(), model=model)
    assert out.validator_passed is None and not out.fallback  # first answer stands
    assert out.agents[1].repairs == MAX_REPAIRS and "RepairLimitExceeded" in out.agents[1].error

"""Schema validation: valid inputs parse, invalid ones fail with a clear error."""

import pytest
from pydantic import ValidationError

from ric.schemas import AnalystResult, EvalExample, RouterDecision, SqlQueryResult


def test_router_decision_valid():
    decision = RouterDecision(
        routes=["retail_sales", "price_inflation"], confidence=0.8, rationale="Both domains."
    )
    assert decision.routes == ["retail_sales", "price_inflation"]


@pytest.mark.parametrize(
    "bad",
    [
        {"routes": [], "confidence": 0.5, "rationale": "x"},  # no route
        {"routes": ["weather"], "confidence": 0.5, "rationale": "x"},  # unknown route
        {"routes": ["retail_sales"], "confidence": 1.5, "rationale": "x"},  # out of range
        {"routes": ["retail_sales"], "confidence": 0.5},  # missing rationale
    ],
)
def test_router_decision_invalid(bad):
    with pytest.raises(ValidationError):
        RouterDecision.model_validate(bad)


def test_analyst_result_defaults_and_json():
    result = AnalystResult.model_validate_json(
        '{"answer": "Up 3%.", "value": 3.0, "unit": "percent", "sql": "SELECT 3",'
        ' "rows_summary": "1 row"}'
    )
    assert result.behavior == "answer"
    assert result.caveats == [] and result.assumptions == []


def test_analyst_result_rejects_non_numeric_value():
    with pytest.raises(ValidationError):
        AnalystResult(answer="a", value="about three", rows_summary="r")


def test_sql_result_error_shape():
    result = SqlQueryResult(error="Only SELECT statements are allowed.")
    assert result.rows == [] and result.row_count == 0


def test_eval_example_rejects_bad_behavior():
    with pytest.raises(ValidationError):
        EvalExample(question_id="q1", question="?", category="prices", expected_behavior="guess")


def test_schema_descriptions_reach_json_schema():
    # Descriptions are prompt text for structured output, so they must survive export.
    schema = RouterDecision.model_json_schema()
    assert "out_of_scope" in schema["properties"]["routes"]["description"]


def test_answer_must_cite_sql_and_refusal_has_no_value():
    with pytest.raises(ValidationError, match="sql"):
        AnalystResult(answer="a", value=1.0, rows_summary="r")
    with pytest.raises(ValidationError, match="must be null"):
        AnalystResult(behavior="refuse", answer="a", value=1.0, sql="SELECT 1", rows_summary="r")
    AnalystResult(behavior="clarify", answer="Which month?", rows_summary="")

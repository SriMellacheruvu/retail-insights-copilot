"""Deterministic scoring. LangSmith evaluators are thin wrappers over plain functions."""


def is_value_correct(
    predicted: float | None, expected: float, tolerance_pct: float, tolerance_abs: float
) -> bool:
    """True if `predicted` is within the absolute OR the relative tolerance of `expected`."""
    if predicted is None:
        return False
    error = abs(predicted - expected)
    return error <= tolerance_abs or error <= abs(expected) * tolerance_pct / 100


def value_correct(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Primary metric. Scored only for questions whose expected behavior is 'answer'."""
    if reference_outputs["expected_behavior"] != "answer":
        return {"key": "value_correct", "score": None, "comment": "not an answer question"}
    result = outputs["result"]
    correct = is_value_correct(
        result.get("value"),
        reference_outputs["expected_value"],
        reference_outputs["tolerance_pct"],
        reference_outputs["tolerance_abs"],
    )
    comment = f"predicted={result.get('value')} expected={reference_outputs['expected_value']}"
    return {"key": "value_correct", "score": int(correct), "comment": comment}


def behavior_correct(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Did the arm answer, clarify or refuse as expected?"""
    got, want = outputs["result"]["behavior"], reference_outputs["expected_behavior"]
    return {"key": "behavior_correct", "score": int(got == want), "comment": f"{got} vs {want}"}


def run_stats(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Cost and reliability numbers as feedback, so they show as experiment columns."""
    keys = ("input_tokens", "output_tokens", "tool_calls", "sql_errors", "repairs", "latency_s")
    results = [{"key": k, "score": outputs[k]} for k in keys]
    results.append({"key": "fallback", "score": int(outputs["fallback"])})
    return {"results": results}


EVALUATORS = [value_correct, behavior_correct, run_stats]

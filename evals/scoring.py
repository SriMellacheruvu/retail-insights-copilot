"""Deterministic scoring. LangSmith evaluators are thin wrappers over plain functions."""


def is_value_correct(
    predicted: float | None, expected: float, tolerance_pct: float, tolerance_abs: float
) -> bool:
    """True if `predicted` is within the absolute OR the relative tolerance of `expected`."""
    if predicted is None:
        return False
    error = abs(predicted - expected)
    return error <= tolerance_abs or error <= abs(expected) * tolerance_pct / 100


def is_provider_error(outputs: dict) -> bool:
    """A free-tier outage, not an answer: excluded from accuracy and counted separately."""
    return (outputs.get("error") or "").startswith("provider:")


def value_correct(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Primary metric. Scored only for questions whose expected behavior is 'answer'."""
    if reference_outputs["expected_behavior"] != "answer":
        return {"key": "value_correct", "score": None, "comment": "not an answer question"}
    if is_provider_error(outputs):
        return {"key": "value_correct", "score": None, "comment": "provider error, excluded"}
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
    """Did the arm answer, clarify or refuse as expected? A fallback never counts as correct:
    the arm failed, even when its placeholder happens to match the expected behavior."""
    if is_provider_error(outputs):
        return {"key": "behavior_correct", "score": None, "comment": "provider error, excluded"}
    got, want = outputs["result"]["behavior"], reference_outputs["expected_behavior"]
    if outputs.get("fallback"):
        return {"key": "behavior_correct", "score": 0, "comment": f"fallback vs {want}"}
    return {"key": "behavior_correct", "score": int(got == want), "comment": f"{got} vs {want}"}


def route_correct(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Arm C only: did the router pick exactly the expected specialists? Null for arms without
    a router, provider errors, and questions with no expected route (ambiguous ones)."""
    routes, expected = outputs.get("routes"), reference_outputs.get("expected_routes") or []
    if routes is None or not expected or is_provider_error(outputs):
        return {"key": "route_correct", "score": None}
    correct = set(routes) == set(expected)
    return {"key": "route_correct", "score": int(correct), "comment": f"{routes} vs {expected}"}


def run_stats(inputs: dict, outputs: dict, reference_outputs: dict) -> dict:
    """Cost and reliability numbers as feedback, so they show as experiment columns."""
    keys = ("input_tokens", "output_tokens", "tool_calls", "sql_errors", "repairs", "latency_s")
    results = [{"key": k, "score": outputs[k]} for k in keys]
    results.append({"key": "fallback", "score": int(outputs["fallback"])})
    grounded = outputs.get("grounded")  # guardrail metric: value came from a query result
    results.append({"key": "grounded", "score": None if grounded is None else int(grounded)})
    return {"results": results}


EVALUATORS = [value_correct, behavior_correct, route_correct, run_stats]

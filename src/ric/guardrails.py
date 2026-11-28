"""Deterministic output checks shared by every arm.

The schema guardrail (an answer cites SQL, a refusal has no number) lives on AnalystResult so
the repair loop can enforce it. Grounding is measured here, not enforced: a number the model
computed in its head is reported as ungrounded, which the eval tracks as its own metric.
"""

import json

# A value counts as grounded if it is a returned number rounded for display: within 0.05
# (one decimal place) or 0.5% (large dollar levels quoted in round millions).
ABS_SLACK = 0.05 + 1e-9
REL_SLACK = 0.005


def _numbers(cell) -> list[float]:
    """Numbers in one result cell; nested lists are flattened, other types are ignored."""
    if isinstance(cell, bool):
        return []
    if isinstance(cell, int | float):
        return [float(cell)]
    if isinstance(cell, list):
        return [n for item in cell for n in _numbers(item)]
    return []


def returned_numbers(tool_outputs: list[str]) -> list[float]:
    """Every number in the rows of successful run_sql results (their JSON strings)."""
    numbers = []
    for raw in tool_outputs:
        result = json.loads(raw)
        if not result.get("error"):
            numbers += _numbers(result.get("rows", []))
    return numbers


def is_grounded(value: float | None, tool_outputs: list[str]) -> bool | None:
    """Whether `value` matches a returned number; None when there is no value to check."""
    if value is None:
        return None
    return any(
        abs(value - n) <= max(ABS_SLACK, abs(n) * REL_SLACK) for n in returned_numbers(tool_outputs)
    )

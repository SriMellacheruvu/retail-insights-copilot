"""Grounding: is the reported value a number some query actually returned?"""

import json

import pytest

from ric.guardrails import is_grounded


def _result(rows, error=None) -> str:
    return json.dumps({"columns": [], "rows": rows, "row_count": len(rows), "error": error})


@pytest.mark.parametrize(
    ("value", "outputs", "grounded"),
    [
        (2.0, [_result([[2.036]])], True),  # rounded to one decimal for display
        (76774.0, [_result([["2026-08-01", 76774.0]])], True),
        (46800.0, [_result([[46829.0]])], True),  # within 0.5% of a large level
        (0.2, [_result([[1.1], [2.7]])], False),  # computed outside SQL
        (4.0, [_result([[4]], error="boom")], False),  # failed queries do not count
        (1.0, [_result([[True]])], False),  # booleans are not numbers
        (None, [_result([[1.0]])], None),
    ],
)
def test_is_grounded(value, outputs, grounded):
    assert is_grounded(value, outputs) is grounded

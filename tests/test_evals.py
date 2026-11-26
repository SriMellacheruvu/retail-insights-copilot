"""Eval set integrity and scoring. Expected values need the real database, so that test is
skipped when `make ingest` has not been run (e.g. in CI)."""

from collections import Counter
from pathlib import Path

import pytest
import yaml

from evals.dataset import QUESTIONS_PATH, SQL_DIR, load_examples
from evals.scoring import behavior_correct, is_value_correct, value_correct
from ric.settings import Settings
from ric.sql_tool import check_query, connect_read_only

QUESTIONS = yaml.safe_load(QUESTIONS_PATH.read_text())["questions"]


def test_ids_unique_and_mix_matches_adr():
    ids = [q["id"] for q in QUESTIONS]
    assert len(ids) == len(set(ids))
    # ADR 001 design: ~12 retail, ~12 prices, ~10 cross-domain, 3 ambiguous, 3 out of scope.
    counts = Counter(q["category"] for q in QUESTIONS)
    assert counts == {
        "retail_sales": 12,
        "prices": 12,
        "cross_domain": 10,
        "ambiguous": 3,
        "out_of_scope": 3,
    }


def test_every_answer_question_has_guarded_sql_and_no_orphans():
    answer_ids = {q["id"] for q in QUESTIONS if q.get("behavior", "answer") == "answer"}
    sql_ids = {p.stem for p in SQL_DIR.glob("*.sql")}
    assert answer_ids == sql_ids
    for path in SQL_DIR.glob("*.sql"):
        assert check_query(path.read_text()) is None, path  # agents must be able to run it too


@pytest.mark.skipif(not Path(Settings().db_path).exists(), reason="run `make ingest` first")
def test_expected_values_compute_against_real_data():
    with connect_read_only(Settings().db_path) as con:
        examples = load_examples(con)
    assert all(e.expected_value is not None for e in examples if e.expected_behavior == "answer")


@pytest.mark.parametrize(
    ("predicted", "expected", "pct", "abs_", "ok"),
    [
        (1.8, 1.8086, 0.0, 0.06, True),  # rounded to one decimal
        (1.7, 1.8086, 0.0, 0.06, False),
        (76774.0, 76774.0, 0.5, 0.0, True),
        (77300.0, 76774.0, 0.5, 0.0, False),  # 0.69% off
        (None, 1.0, 0.5, 0.06, False),
    ],
)
def test_is_value_correct(predicted, expected, pct, abs_, ok):
    assert is_value_correct(predicted, expected, pct, abs_) is ok


def test_evaluators_skip_value_on_non_answer_questions():
    ref = {
        "expected_behavior": "refuse",
        "expected_value": None,
        "tolerance_pct": 0.5,
        "tolerance_abs": 0.0,
    }
    outputs = {"result": {"behavior": "refuse", "value": None}}
    assert value_correct({}, outputs, ref)["score"] is None
    assert behavior_correct({}, outputs, ref)["score"] == 1

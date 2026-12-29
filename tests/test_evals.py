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
    counts = Counter(q["category"] for q in QUESTIONS if q.get("tier", "base") == "base")
    assert counts == {
        "retail_sales": 12,
        "prices": 12,
        "cross_domain": 10,
        "ambiguous": 3,
        "out_of_scope": 3,
    }


def test_hard_tier_mix():
    hard = [q for q in QUESTIONS if q.get("tier") == "hard"]
    assert all(q["id"].startswith("h") for q in hard)
    counts = Counter((q["category"], q.get("behavior", "answer")) for q in hard)
    assert counts == {
        ("retail_sales", "answer"): 6,
        ("retail_sales", "refuse"): 2,
        ("prices", "answer"): 6,
        ("prices", "refuse"): 1,
        ("cross_domain", "answer"): 5,
        ("cross_domain", "refuse"): 1,
    }


def test_holdout_tier_mix():
    holdout = [q for q in QUESTIONS if q.get("tier") == "holdout"]
    assert all(q["id"].startswith("ho") for q in holdout)
    counts = Counter(q["category"] for q in holdout)
    assert counts == {
        "retail_sales": 5,
        "prices": 4,
        "ambiguous": 1,
        "cross_domain": 4,
        "out_of_scope": 1,
    }


def test_default_selection_never_includes_holdout():
    from types import SimpleNamespace

    from evals.run_eval import select

    def ex(qid, tier):
        return SimpleNamespace(inputs={"question_id": qid}, metadata={"tier": tier})

    data = [ex("r01", "base"), ex("hr01", "hard"), ex("ho01", "holdout")]
    assert [e.inputs["question_id"] for e in select(data, "", "all")] == ["r01", "hr01"]
    assert [e.inputs["question_id"] for e in select(data, "", "holdout")] == ["ho01"]


def test_scorecard_splits_tiers_and_reads_untiered_rows():
    from scripts.scorecard import summarize

    def row(tier, score):
        out = {"error": None, "input_tokens": 1, "output_tokens": 1, "latency_s": 1.0}
        out |= {"fallback": False, "repairs": 0}
        scores = {"value_correct": score, "behavior_correct": 1}
        return {"category": "prices", "outputs": out, "scores": scores} | tier

    lines = summarize([row({}, 1), row({"tier": "hard"}, 0)])
    assert "| base | prices | 100% (n=1) | 100% (n=1) |" in lines
    assert "| hard | prices | 0% (n=1) | 100% (n=1) |" in lines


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


def test_fallback_never_scores_and_provider_errors_are_excluded():
    ref = {"expected_behavior": "refuse", "expected_value": None}
    fallback = {"result": {"behavior": "refuse", "value": None}, "fallback": True, "error": "x"}
    assert behavior_correct({}, fallback, ref)["score"] == 0
    provider = fallback | {"error": "provider: RemoteProtocolError"}
    assert behavior_correct({}, provider, ref)["score"] is None
    answer_ref = {"expected_behavior": "answer", "expected_value": 1.0}
    answer_ref |= {"tolerance_pct": 0.0, "tolerance_abs": 0.1}
    assert value_correct({}, provider, answer_ref)["score"] is None


def test_repeat_with_many_provider_errors_is_saved_as_infra():
    from types import SimpleNamespace

    from evals.run_eval import run_kind

    def row(error):
        return {"run": SimpleNamespace(outputs={"error": error})}

    quota = [row("provider: GoogleRateLimitError: 429")] * 2 + [row(None)] * 8
    assert run_kind(quota, "") == "infra"  # 20% > 10%
    assert run_kind([row("provider: x")] + [row(None)] * 19, "") == "eval"  # 5%
    assert run_kind([row(None)], "r01") == "partial"


def test_price_tolerance_accepts_a_price_quoted_to_the_cent():
    spec = yaml.safe_load(QUESTIONS_PATH.read_text())["defaults"]["price"]
    assert is_value_correct(0.66, 0.656, spec["tolerance_pct"], spec["tolerance_abs"])
    assert not is_value_correct(0.68, 0.656, spec["tolerance_pct"], spec["tolerance_abs"])


def test_route_correct_scores_only_routed_arms():
    from evals.scoring import route_correct

    ref = {"expected_routes": ["retail_sales", "price_inflation"]}
    routed = {"routes": ["price_inflation", "retail_sales"], "error": None}
    assert route_correct({}, routed, ref)["score"] == 1  # order does not matter
    assert route_correct({}, routed | {"routes": ["retail_sales"]}, ref)["score"] == 0
    assert route_correct({}, {"routes": None, "error": None}, ref)["score"] is None  # Arm A/B
    assert route_correct({}, routed, {"expected_routes": []})["score"] is None  # ambiguous


def test_every_arm_is_registered_with_a_version():
    from evals.run_eval import ARMS

    assert set(ARMS) == {"A", "B", "C", "C_kw"}
    assert all(callable(fn) and version for fn, version in ARMS.values())


def _row(arm_q, score, category="cross_domain", tokens=100, tier="holdout"):
    out = {"input_tokens": tokens, "output_tokens": 0, "error": None}
    return {
        "question_id": arm_q,
        "category": category,
        "tier": tier,
        "scores": {"value_correct": score},
        "outputs": out,
    }


def test_compare_pairs_questions_and_applies_the_rule():
    from scripts.compare import median_tokens, paired_diff, per_question, verdict

    base = [_row("q1", 0), _row("q2", 1), _row("q3", 1), _row("q4", 1)]
    arm = [_row("q1", 1), _row("q2", 1), _row("q3", 1), _row("q4", 1, tokens=300)]
    cross = paired_diff(
        per_question(arm, "holdout", "cross_domain"), per_question(base, "holdout", "cross_domain")
    )
    assert cross[0] == 25.0 and cross[3] == 4
    assert cross[1] == 0.0  # 1 fixed question out of 4: the CI touches 0, so it is a tie
    ratio = median_tokens(arm, "holdout") / median_tokens(base, "holdout")
    assert verdict(cross, cross, ratio)[-1].startswith("=> Tie")


def test_compare_ignores_other_tiers_and_provider_errors():
    from scripts.compare import per_question

    rows = [_row("q1", 1), _row("q1", None), _row("q2", 0, tier="hard")]
    assert per_question(rows, "holdout", None) == {"q1": 1}

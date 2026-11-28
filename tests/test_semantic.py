"""The semantic layer must describe exactly the tables agents can query."""

import re
from pathlib import Path

import pytest
import yaml

from ingest.load import SCHEMA
from ric.schemas import AnalystResult, SqlQueryArgs
from ric.semantic import load_semantic_text
from ric.settings import Settings
from ric.sql_tool import ALLOWED_TABLES, check_query, connect_read_only, run_query

SPEC = yaml.safe_load(Path("semantic/metrics.yaml").read_text())


def test_describes_every_allowed_table():
    assert set(SPEC["tables"]) == ALLOWED_TABLES


def test_columns_match_the_loaded_schema():
    # A renamed column must fail here, not mislead the model at eval time.
    for table, info in SPEC["tables"].items():
        for column in info.get("columns", {}):
            assert f"    {column} " in SCHEMA, f"{table}.{column} not in ingest/load.py SCHEMA"


def test_rendered_text_has_all_sections():
    text = load_semantic_text()
    for heading in ("## Tables", "## Metrics", "## Rules", "## Glossary"):
        assert heading in text
    assert "sales_yoy_pct" in text and "naics_code" in text


EXAMPLES = yaml.safe_load(Path("semantic/examples.yaml").read_text())["examples"]
EVAL_QUESTIONS = yaml.safe_load(Path("evals/questions.yaml").read_text())["questions"]
EVAL_SQL = [path.read_text() for path in Path("evals/sql").glob("*.sql")]


def _literals(sql: str) -> set[str]:
    """Quoted literals in a query: the codes, series IDs and dates it pins down."""
    return set(re.findall(r"'([^']*)'", sql))


def test_examples_are_valid_outputs_and_safe_queries():
    for ex in EXAMPLES:
        AnalystResult.model_validate(ex["output"])
        for step in ex["steps"]:
            assert check_query(step["sql"]) is None, ex["name"]


def test_examples_do_not_leak_eval_questions():
    # Same wording, or the same series and months as an eval query, would hand over answers.
    asked = {q["question"].lower() for q in EVAL_QUESTIONS}
    for ex in EXAMPLES:
        assert ex["question"].lower() not in asked, ex["name"]
        for step in ex["steps"]:
            pinned = _literals(step["sql"])
            for sql in EVAL_SQL:
                assert not (len(pinned) > 1 and pinned <= _literals(sql)), (ex["name"], sql)


@pytest.mark.skipif(not Path(Settings().db_path).exists(), reason="run `make ingest` first")
def test_example_results_match_the_current_data():
    # A new data vintage can change these numbers; the prompt must never show a wrong one.
    with connect_read_only(Settings().db_path) as con:
        for ex in EXAMPLES:
            for step in ex["steps"]:
                got = run_query(con, SqlQueryArgs(query=step["sql"], purpose="test"), 50, 10.0)
                assert got.rows == step["result"], ex["name"]


def test_rendered_text_includes_examples():
    assert "## Worked examples" in load_semantic_text()


@pytest.mark.skipif(not Path(Settings().db_path).exists(), reason="run `make ingest` first")
def test_aggregate_labels_listed_match_the_data():
    # Aggregate rows have no NAICS code, so the prompt must list their exact labels.
    described = SPEC["tables"]["mrts_sales"]["columns"]["kind_of_business"]
    listed = set(re.findall(r"'([^']+)'", described.split("labels are")[1]))
    with connect_read_only(Settings().db_path) as con:
        sql = "SELECT DISTINCT kind_of_business FROM mrts_sales WHERE naics_code IS NULL"
        actual = {row[0] for row in con.execute(sql).fetchall()}
    assert listed == actual

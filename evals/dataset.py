"""Load eval questions and compute expected values from their hand-written SQL."""

import hashlib
import json
from pathlib import Path

import duckdb
import yaml

from ric.schemas import EvalExample

QUESTIONS_PATH = Path("evals/questions.yaml")
SQL_DIR = Path("evals/sql")


def expected_value(con: duckdb.DuckDBPyConnection, sql_file: Path) -> float:
    """Run one expected-value query; it must return exactly one non-null number."""
    rows = con.execute(sql_file.read_text()).fetchall()
    if len(rows) != 1 or len(rows[0]) != 1 or rows[0][0] is None:
        raise ValueError(f"{sql_file} must return one non-null value, got {rows!r}")
    return float(rows[0][0])


def _to_example(con: duckdb.DuckDBPyConnection, raw: dict, defaults: dict) -> EvalExample:
    """Build one EvalExample; answerable questions get their value from SQL."""
    behavior = raw.get("behavior", "answer")
    fields = {
        "question_id": raw["id"],
        "question": raw["question"],
        "category": raw["category"],
        "tier": raw.get("tier", "base"),
        "expected_behavior": behavior,
        "expected_routes": raw.get("routes", []),
    }
    if behavior == "answer":
        sql_file = SQL_DIR / f"{raw['id']}.sql"
        fields |= defaults[raw["tolerance"]]
        fields |= {
            "expected_sql_file": str(sql_file),
            "expected_value": expected_value(con, sql_file),
        }
    return EvalExample(**fields)


def load_examples(con: duckdb.DuckDBPyConnection, path: Path = QUESTIONS_PATH) -> list[EvalExample]:
    """All eval examples, with expected values matching the database `con` points at."""
    spec = yaml.safe_load(path.read_text())
    return [_to_example(con, raw, spec["defaults"]) for raw in spec["questions"]]


def dataset_fingerprint(examples: list[EvalExample]) -> str:
    """Short hash of the examples, so a changed question or data vintage gets a new dataset."""
    payload = json.dumps([e.model_dump() for e in examples], sort_keys=True)
    return hashlib.sha256(payload.encode()).hexdigest()[:8]

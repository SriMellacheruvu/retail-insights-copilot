"""The semantic layer must describe exactly the tables agents can query."""

from pathlib import Path

import yaml

from ingest.load import SCHEMA
from ric.semantic import load_semantic_text
from ric.sql_tool import ALLOWED_TABLES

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

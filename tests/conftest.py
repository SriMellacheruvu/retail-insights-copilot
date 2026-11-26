"""Shared fixtures: a tiny file-backed retail database opened the way agents open it."""

from datetime import date

import duckdb
import pytest

from ingest.bls import SERIES
from ingest.load import write_all
from ric.sql_tool import connect_read_only

MRTS = [
    ("4451", "Grocery stores", True, date(2026, m, 1), 76000.0 + m, None, False)
    for m in range(1, 10)
]


@pytest.fixture
def con(tmp_path):
    """Read-only connection to a small database: grocery sales Jan-Sep 2026, one BLS month."""
    path = tmp_path / "test.duckdb"
    with duckdb.connect(str(path)) as rw:
        bls_rows = [(sid, date(2026, 1, 1), 100.0) for sid in SERIES]
        write_all(rw, MRTS, bls_rows, [("x", "u", "2026-11-26T00:00:00", "h", "2026-09-01")])
    ro = connect_read_only(path)
    yield ro
    ro.close()

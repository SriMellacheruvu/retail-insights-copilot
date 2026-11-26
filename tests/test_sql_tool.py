"""The SQL tool allows plain SELECTs and refuses everything else, with useful messages."""

from datetime import date

import duckdb
import pytest

from ingest.bls import SERIES
from ingest.load import write_all
from ric.schemas import SqlQueryArgs
from ric.sql_tool import check_query, connect_read_only, run_query

MRTS = [
    ("4451", "Grocery stores", True, date(2026, m, 1), 76000.0 + m, None, False)
    for m in range(1, 10)
]


@pytest.fixture
def con(tmp_path):
    """A small file-backed database opened the way agents will open it."""
    path = tmp_path / "test.duckdb"
    with duckdb.connect(str(path)) as rw:
        bls_rows = [(sid, date(2026, 1, 1), 100.0) for sid in SERIES]
        write_all(rw, MRTS, bls_rows, [("x", "u", "2026-11-26T00:00:00", "h", "2026-09-01")])
    ro = connect_read_only(path)
    yield ro
    ro.close()


def _run(con, sql, row_limit=200, timeout_s=5.0):
    return run_query(con, SqlQueryArgs(query=sql, purpose="test"), row_limit, timeout_s)


@pytest.mark.parametrize(
    "sql",
    [
        "SELECT * FROM mrts_sales",
        "WITH g AS (SELECT * FROM mrts_sales) SELECT count(*) FROM g",
        "SELECT v.value FROM bls_values v JOIN bls_series s USING (series_id)",
        "SELECT 1 UNION ALL SELECT 2",
    ],
)
def test_allowed(sql):
    assert check_query(sql) is None


@pytest.mark.parametrize(
    ("sql", "reason"),
    [
        ("DELETE FROM mrts_sales", "Only SELECT"),
        ("SELECT 1; SELECT 2", "exactly one"),
        ("SELECT * FROM read_csv('/etc/passwd')", "Table functions"),
        ("SELECT * FROM information_schema.tables", "Unknown table"),
        ("SELECT * FROM secrets", "Unknown table"),
        ("ATTACH 'other.db'", "Only SELECT"),
        ("SELEC 1 FROM", "parse"),
    ],
)
def test_rejected(sql, reason):
    assert reason in check_query(sql)


def test_returns_rows_with_plain_types(con):
    result = _run(con, "SELECT month, sales_musd FROM mrts_sales ORDER BY month LIMIT 1")
    assert result.error is None
    assert result.columns == ["month", "sales_musd"]
    assert result.rows == [["2026-01-01", 76001.0]]


def test_truncates_at_row_limit(con):
    result = _run(con, "SELECT * FROM mrts_sales", row_limit=3)
    assert result.row_count == 3 and result.truncated


def test_database_error_is_returned_not_raised(con):
    result = _run(con, "SELECT no_such_column FROM mrts_sales")
    assert "no_such_column" in result.error


def test_timeout_interrupts_runaway_query(con):
    sql = "WITH RECURSIVE t(n) AS (SELECT 1 UNION ALL SELECT n + 1 FROM t) SELECT count(*) FROM t"
    assert "longer than" in _run(con, sql, timeout_s=0.2).error


def test_connection_blocks_writes_and_files_even_without_the_guard(con):
    with pytest.raises(duckdb.Error):
        con.execute("DELETE FROM mrts_sales")
    with pytest.raises(duckdb.Error):
        con.execute("SELECT * FROM read_csv('/etc/hosts')")
    with pytest.raises(duckdb.Error):
        con.execute("SET enable_external_access = true")

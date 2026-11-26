"""Ingest parsing, loading and checks, on small hand-made inputs (no network)."""

from datetime import date

import duckdb
import pytest

from ingest import bls, census_mrts
from ingest.checks import run_checks
from ingest.load import write_all

# Shaped like one year's sheet of the real workbook, trimmed to two kinds of business.
SHEET = [
    ("Estimates of Monthly Retail and Food Services Sales by Kind of Business: 2026",),
    (None, None),
    ("NAICS  Code", "Kind of Business", "", ""),
    ("", "", "Jan. 2026", "Feb. 2026(p)", "CY CUM"),
    ("", "NOT ADJUSTED", "", "", ""),
    ("", "Retail and food services sales, total", 640890, 625789, 1266679),
    (4451, "Grocery stores", 70000, "(S)", 70000),
    ("", "ADJUSTED(2)", "", "", ""),
    ("", "Retail and food services sales, total", 701860, 707959, None),
    ("(1) GAFO represents firms which specialize in department store merchandise.", None),
]


def test_parse_month_header():
    assert census_mrts.parse_month_header("Jan. 2026") == (date(2026, 1, 1), False)
    assert census_mrts.parse_month_header("May 2026") == (date(2026, 5, 1), False)
    assert census_mrts.parse_month_header("Sep. 2026(p)") == (date(2026, 9, 1), True)
    assert census_mrts.parse_month_header("CY CUM") is None
    assert census_mrts.parse_month_header("TOTAL") is None


def test_parse_value_rejects_unknown_text():
    assert census_mrts.parse_value(12) == (12.0, None)
    assert census_mrts.parse_value("(S)") == (None, "(S)")
    with pytest.raises(ValueError):
        census_mrts.parse_value("n/a")


def test_parse_sheet_flattens_sections():
    rows = census_mrts.parse_sheet(SHEET)
    assert len(rows) == 6  # 3 data rows x 2 months; CY CUM column and footnote ignored
    assert (
        None,
        "Retail and food services sales, total",
        True,
        date(2026, 2, 1),
        707959.0,
        None,
        True,
    ) in rows
    assert ("4451", "Grocery stores", False, date(2026, 2, 1), None, "(S)", True) in rows


def test_year_windows():
    assert bls.year_windows(2010, 2026) == [(2010, 2019), (2020, 2026)]
    assert bls.year_windows(2020, 2020) == [(2020, 2020)]


def test_parse_payload_skips_annual_and_missing():
    payload = {
        "Results": {
            "series": [
                {
                    "seriesID": "CUUR0000SAF11",
                    "data": [
                        {"year": "2026", "period": "M10", "value": "322.876"},
                        {"year": "2025", "period": "M13", "value": "310.0"},
                        {"year": "2025", "period": "M10", "value": "-"},
                    ],
                }
            ]
        }
    }
    assert bls.parse_payload(payload) == [("CUUR0000SAF11", date(2026, 10, 1), 322.876)]


BLS_ROWS = [(sid, date(2026, 1, 1), 100.0) for sid in bls.SERIES]
VINTAGE = [("census_mrts", "url", "2026-11-26T00:00:00", "abc", "2026-02-01")]


def _load_sample(mrts_rows, con=None):
    """Load sample rows into DuckDB (in-memory by default); every BLS series gets one value."""
    con = con or duckdb.connect(":memory:")
    write_all(con, mrts_rows, BLS_ROWS, VINTAGE)
    return con


def test_checks_pass_on_clean_data():
    # Pad to pass the minimum-row check with distinct kinds of business.
    rows = census_mrts.parse_sheet(SHEET)
    rows += [(f"9{i}", f"kind {i}", False, date(2026, 1, 1), 1.0, None, False) for i in range(1000)]
    assert run_checks(_load_sample(rows)) == []


def test_checks_catch_duplicates_and_gaps():
    rows = census_mrts.parse_sheet(SHEET)
    rows.append(rows[0])  # duplicate key
    rows.append(
        (None, "Retail and food services sales, total", False, date(2026, 5, 1), 1.0, None, False)
    )  # gap: Mar and Apr missing
    failures = " ".join(run_checks(_load_sample(rows)))
    assert "mrts_unique_key" in failures
    assert "mrts_total_no_gaps" in failures
    assert "mrts_has_rows" in failures


def test_write_all_is_idempotent():
    rows = census_mrts.parse_sheet(SHEET)
    con = _load_sample(rows)
    _load_sample(rows, con)  # second load replaces, never appends
    for table, expected in [("mrts_sales", len(rows)), ("bls_values", len(BLS_ROWS))]:
        assert con.execute(f"SELECT count(*) FROM {table}").fetchone()[0] == expected

"""Write parsed rows into DuckDB. Every table is fully replaced, so reruns are idempotent."""

import duckdb

from ingest.bls import SERIES, BlsRow
from ingest.census_mrts import MrtsRow

SCHEMA = """
CREATE OR REPLACE TABLE mrts_sales (
    naics_code VARCHAR,              -- NULL for aggregate rows like 'Retail sales, total'
    kind_of_business VARCHAR NOT NULL,
    seasonally_adjusted BOOLEAN NOT NULL,
    month DATE NOT NULL,             -- first day of the month
    sales_musd DOUBLE,               -- millions of dollars; NULL when suppressed
    flag VARCHAR,                    -- '(S)' suppressed, '(NA)' not available, else NULL
    is_preliminary BOOLEAN NOT NULL
);
CREATE OR REPLACE TABLE bls_series (
    series_id VARCHAR PRIMARY KEY,
    title VARCHAR NOT NULL,
    measure VARCHAR NOT NULL,        -- 'cpi' or 'avg_price'
    unit VARCHAR NOT NULL,
    seasonally_adjusted BOOLEAN NOT NULL
);
CREATE OR REPLACE TABLE bls_values (
    series_id VARCHAR NOT NULL,
    month DATE NOT NULL,
    value DOUBLE NOT NULL
);
CREATE OR REPLACE TABLE data_vintage (
    source VARCHAR NOT NULL,
    url VARCHAR NOT NULL,
    retrieved_at TIMESTAMP NOT NULL, -- when the raw file was downloaded
    sha256 VARCHAR NOT NULL,
    latest_month DATE NOT NULL
);
"""

# (source, url, retrieved_at ISO timestamp, sha256, latest_month)
VintageRow = tuple[str, str, str, str, str]


def write_all(
    con: duckdb.DuckDBPyConnection,
    mrts_rows: list[MrtsRow],
    bls_rows: list[BlsRow],
    vintage: list[VintageRow],
) -> None:
    """Replace all tables in one transaction, so a failed run leaves the old data intact."""
    con.execute("BEGIN")
    try:
        con.execute(SCHEMA)
        con.executemany("INSERT INTO mrts_sales VALUES (?, ?, ?, ?, ?, ?, ?)", mrts_rows)
        series = [(sid, *meta) for sid, meta in SERIES.items()]
        con.executemany("INSERT INTO bls_series VALUES (?, ?, ?, ?, ?)", series)
        con.executemany("INSERT INTO bls_values VALUES (?, ?, ?)", bls_rows)
        con.executemany("INSERT INTO data_vintage VALUES (?, ?, ?, ?, ?)", vintage)
        con.execute("COMMIT")
    except Exception:
        con.execute("ROLLBACK")
        raise

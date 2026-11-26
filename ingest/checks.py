"""Data-quality checks, written as SQL that counts bad rows (0 means the check passes).

Ingest fails if any check fails: bad data would silently corrupt every eval that follows.
"""

import duckdb

# Each check is (name, SQL returning a single count of bad rows).
CHECKS: list[tuple[str, str]] = [
    (
        "mrts_has_rows",
        "SELECT CASE WHEN count(*) > 1000 THEN 0 ELSE 1 END FROM mrts_sales",
    ),
    (
        "mrts_unique_key",
        """SELECT count(*) FROM (
             SELECT 1 FROM mrts_sales
             -- naics_code identifies a business; labels vary between sections.
             GROUP BY coalesce(naics_code, kind_of_business), seasonally_adjusted, month
             HAVING count(*) > 1)""",
    ),
    (
        "mrts_value_or_flag",
        "SELECT count(*) FROM mrts_sales WHERE (sales_musd IS NULL) = (flag IS NULL)",
    ),
    (
        "mrts_sales_positive",
        "SELECT count(*) FROM mrts_sales WHERE sales_musd <= 0",
    ),
    (
        # The headline total must have every month, adjusted and not, with no gaps.
        "mrts_total_no_gaps",
        """SELECT count(*) FROM (
             SELECT seasonally_adjusted,
                    datediff('month', min(month), max(month)) + 1 - count(*) AS missing
             FROM mrts_sales
             WHERE kind_of_business = 'Retail and food services sales, total'
               AND sales_musd IS NOT NULL
             GROUP BY seasonally_adjusted)
           WHERE missing <> 0""",
    ),
    (
        "bls_all_series_present",
        """SELECT count(*) FROM bls_series s
           WHERE NOT EXISTS (SELECT 1 FROM bls_values v WHERE v.series_id = s.series_id)""",
    ),
    (
        "bls_unique_key",
        """SELECT count(*) FROM (
             SELECT 1 FROM bls_values GROUP BY series_id, month HAVING count(*) > 1)""",
    ),
    (
        "bls_values_positive",
        "SELECT count(*) FROM bls_values WHERE value <= 0",
    ),
]


def run_checks(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Run every check and return descriptions of the ones that failed."""
    failures = []
    for name, sql in CHECKS:
        bad = con.execute(sql).fetchone()[0]
        if bad:
            failures.append(f"{name}: {bad} bad row(s)")
    return failures

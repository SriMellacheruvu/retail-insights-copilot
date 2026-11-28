"""Read-only SQL over the retail DuckDB, guarded so an LLM can call it safely.

Two layers: sqlglot rejects anything but one SELECT over allowed tables (with a message the
model can act on), and the DuckDB connection itself is read-only with external access off,
so even a query that slipped past the parser cannot write or read files.
"""

import threading
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import duckdb
import sqlglot
from langchain_core.tools import StructuredTool
from sqlglot import exp

from ric.schemas import SqlQueryArgs, SqlQueryResult

ALLOWED_TABLES = frozenset({"mrts_sales", "bls_series", "bls_values", "data_vintage"})


def check_query(sql: str) -> str | None:
    """Return why `sql` is not allowed, or None if it is a single SELECT on allowed tables."""
    try:
        statements = [s for s in sqlglot.parse(sql, read="duckdb") if s is not None]
    except sqlglot.errors.ParseError as err:
        return f"SQL does not parse: {err}"
    if len(statements) != 1:
        return "Send exactly one SQL statement."
    query = statements[0]
    if not isinstance(query, exp.Query):
        return "Only SELECT queries are allowed."
    cte_names = {cte.alias_or_name.lower() for cte in query.find_all(exp.CTE)}
    for table in query.find_all(exp.Table):
        if not isinstance(table.this, exp.Identifier):
            return "Table functions (e.g. read_csv) are not allowed; query the tables directly."
        name = table.name.lower()
        if table.db or (name not in ALLOWED_TABLES and name not in cte_names):
            return f"Unknown table {table.sql()!r}. Allowed: {', '.join(sorted(ALLOWED_TABLES))}."
    return None


def connect_read_only(db_path: Path) -> duckdb.DuckDBPyConnection:
    """Open the database read-only, with no file or network access and locked settings."""
    config = {"enable_external_access": False, "lock_configuration": True}
    return duckdb.connect(str(db_path), read_only=True, config=config)


def _to_jsonable(value: Any) -> Any:
    """Dates and decimals become plain types so results serialize into prompts and traces."""
    if isinstance(value, date | datetime):
        return value.isoformat()
    if isinstance(value, Decimal):
        return float(value)
    return value


BUDGET_MESSAGE = (
    "Query budget used up ({n} queries). Do not call run_sql again. Give your final answer "
    "from the results you have, or refuse and say what the data could not show."
)


def run_query(
    con: duckdb.DuckDBPyConnection, args: SqlQueryArgs, row_limit: int, timeout_s: float
) -> SqlQueryResult:
    """Run one guarded query. Failures come back in `error`, never as exceptions,
    so the agent can read the message and repair its SQL."""
    problem = check_query(args.query)
    if problem:
        return SqlQueryResult(error=problem)
    # DuckDB has no statement timeout, so interrupt the connection from a timer thread.
    timer = threading.Timer(timeout_s, con.interrupt)
    timer.start()
    try:
        cursor = con.execute(args.query)
        columns = [d[0] for d in cursor.description]
        rows = cursor.fetchmany(row_limit + 1)
    except duckdb.InterruptException:
        return SqlQueryResult(error=f"Query took longer than {timeout_s}s; simplify it.")
    except duckdb.Error as err:
        return SqlQueryResult(error=f"{type(err).__name__}: {err}")
    finally:
        timer.cancel()
    truncated = len(rows) > row_limit
    rows = [[_to_jsonable(v) for v in row] for row in rows[:row_limit]]
    return SqlQueryResult(columns=columns, rows=rows, row_count=len(rows), truncated=truncated)


def make_sql_tool(
    con: duckdb.DuckDBPyConnection, row_limit: int, timeout_s: float, max_calls: int | None = None
) -> StructuredTool:
    """Wrap run_query as the LangChain tool every arm uses, so all arms get identical I/O.

    Build one tool per question: `max_calls` counts calls on this tool. Past the budget the
    tool tells the model to finish, so a looping agent answers or refuses instead of running
    into the recursion limit with nothing to show.
    """
    calls = {"n": 0}

    def run_sql(query: str, purpose: str) -> str:
        calls["n"] += 1
        if max_calls is not None and calls["n"] > max_calls:
            return SqlQueryResult(error=BUDGET_MESSAGE.format(n=max_calls)).model_dump_json()
        result = run_query(con, SqlQueryArgs(query=query, purpose=purpose), row_limit, timeout_s)
        return result.model_dump_json()

    return StructuredTool.from_function(
        run_sql,
        name="run_sql",
        description=(
            "Run one read-only DuckDB SELECT over mrts_sales, bls_series, bls_values and "
            "data_vintage. Returns JSON with columns, rows, row_count, truncated and error. "
            "If error is set, fix the query and try again."
        ),
        args_schema=SqlQueryArgs,
    )

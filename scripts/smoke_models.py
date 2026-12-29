"""`make smoke`: can each free-tier candidate model do the two things every arm needs?

1. Structured output: route a question into a valid RouterDecision.
2. Tool use: call run_sql with a query that returns the right number.

This is a capability gate for choosing defaults (see docs/models.md), not an evaluation: one
call per check, so it says nothing about accuracy or variance.
"""

import argparse
import json
import os
import time
from datetime import UTC, datetime
from pathlib import Path

import httpx
from langchain_core.messages import HumanMessage, SystemMessage

from ric.models import build_chat_model, provider_of
from ric.schemas import RouterDecision, SqlQueryResult
from ric.semantic import load_semantic_text
from ric.settings import export_env, get_settings
from ric.sql_tool import connect_read_only, make_sql_tool

# Free-tier models only (project rule). Add candidates here; providers without a key are skipped.
CANDIDATES = [
    "google_genai:gemini-flash-latest",
    "google_genai:gemini-flash-lite-latest",
    "groq:openai/gpt-oss-20b",
    "groq:openai/gpt-oss-120b",
    "groq:qwen/qwen3.8-27b",
    "ollama:llama3.2:3b",  # local: needs `ollama serve` running and the model pulled
    "ollama:qwen3:4b",
]
PROVIDER_KEYS = {
    "google_genai": "GOOGLE_API_KEY",
    "groq": "GROQ_API_KEY",
    "openrouter": "OPENROUTER_API_KEY",
}
OLLAMA_URL = "http://localhost:11434/api/version"

ROUTE_QUESTION = "How much did the average price of a dozen eggs change over the past year?"
SQL_QUESTION = (
    "What were seasonally adjusted grocery store sales in August 2026, in millions of dollars? "
    "Use the run_sql tool."
)
# Hand-written SQL for the expected value (never ask an LLM for it).
EXPECTED_SQL = """SELECT sales_musd FROM mrts_sales
WHERE naics_code = '4451' AND seasonally_adjusted AND month = DATE '2026-08-01'"""


def _usage(message) -> tuple[int | None, int | None]:
    """Input and output tokens, if the provider reported them."""
    usage = getattr(message, "usage_metadata", None) or {}
    return usage.get("input_tokens"), usage.get("output_tokens")


def check_structured(model, spec: str) -> dict:
    """Route one question; pass if the output validates as a RouterDecision."""
    runnable = model.with_structured_output(RouterDecision, include_raw=True)
    result = runnable.invoke(
        [HumanMessage(f"Route this retail-data question: {ROUTE_QUESTION}")],
        config={"run_name": "smoke.structured", "tags": [f"model:{spec}"]},
    )
    parsed, error = result["parsed"], result["parsing_error"]
    detail = f"routes={parsed.routes}" if parsed else f"parse error: {error}"
    return {"ok": parsed is not None, "detail": detail, "usage": _usage(result["raw"])}


def check_tool_call(model, spec: str, tool, expected: float) -> dict:
    """Ask a SQL question; pass if the model's single tool call returns the expected value."""
    messages = [
        SystemMessage(f"Answer with data from the database.\n\n{load_semantic_text()}"),
        HumanMessage(SQL_QUESTION),
    ]
    reply = model.bind_tools([tool]).invoke(
        messages, config={"run_name": "smoke.tool_call", "tags": [f"model:{spec}"]}
    )
    if not reply.tool_calls:
        return {"ok": False, "detail": "no tool call", "usage": _usage(reply)}
    call = reply.tool_calls[0]
    result = SqlQueryResult.model_validate_json(tool.invoke(call["args"]))
    found = any(expected in row for row in result.rows)
    detail = result.error or ("value found" if found else f"value missing; rows={result.rows[:3]}")
    return {"ok": found, "detail": detail, "usage": _usage(reply), "sql": call["args"]["query"]}


def skip_reason(spec: str) -> str | None:
    """Why a candidate cannot run here: a missing key, or no local Ollama server."""
    provider = provider_of(spec)
    if provider == "ollama":
        try:
            httpx.get(OLLAMA_URL, timeout=2).raise_for_status()
        except httpx.HTTPError:
            return "skipped: Ollama server not running"
        return None
    return None if os.environ.get(PROVIDER_KEYS[provider]) else "skipped: no key"


def run_check(name: str, spec: str, fn, *args) -> dict:
    """Time one check. Errors are recorded as failures, not swallowed or raised."""
    start = time.perf_counter()
    try:
        outcome = fn(*args)
    except Exception as err:  # a failing model must not stop the other candidates
        outcome = {"ok": False, "detail": f"{type(err).__name__}: {str(err)[:200]}"}
    tokens = outcome.pop("usage", (None, None))
    return {
        "model": spec,
        "check": name,
        "latency_s": round(time.perf_counter() - start, 2),
        "input_tokens": tokens[0],
        "output_tokens": tokens[1],
        **outcome,
    }


def main() -> None:
    """Run both checks for every candidate with a key, print a table, save JSON."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", default="", help="only candidates containing this text")
    only = parser.parse_args().only
    settings = get_settings()
    export_env(settings)
    con = connect_read_only(settings.db_path)
    expected = con.execute(EXPECTED_SQL).fetchone()[0]
    tool = make_sql_tool(con, settings.sql_row_limit, settings.sql_timeout_seconds)
    results = []
    for spec in [c for c in CANDIDATES if only in c]:
        reason = skip_reason(spec)
        if reason:
            results.append({"model": spec, "check": "-", "ok": None, "detail": reason})
            continue
        model = build_chat_model(spec, settings.temperature)
        results.append(run_check("structured", spec, check_structured, model, spec))
        results.append(run_check("tool_call", spec, check_tool_call, model, spec, tool, expected))
    for r in results:
        status = {True: "PASS", False: "FAIL", None: "SKIP"}[r["ok"]]
        print(
            f"{status}  {r['model']:<40} {r['check']:<11} {r.get('latency_s', ''):>6}  "
            f"{r['detail']}"
        )
    out = Path("reports/raw") / f"smoke-{datetime.now(UTC):%Y%m%dT%H%M%SZ}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(results, indent=2))
    print(f"\nSaved {out}")


if __name__ == "__main__":
    main()

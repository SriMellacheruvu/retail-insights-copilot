"""`make ask Q="..."`: answer one question with Arm A and print the evidence."""

import sys

from ric.arm_a import run_arm_a
from ric.settings import export_env, get_settings
from ric.sql_tool import connect_read_only


def main() -> None:
    """Print the answer, value, SQL, caveats and run stats for one question."""
    if len(sys.argv) != 2:
        raise SystemExit('usage: python -m ric.ask "your question"')
    settings = get_settings()
    export_env(settings)
    with connect_read_only(settings.db_path) as con:
        out = run_arm_a(sys.argv[1], con, settings)
    r = out.result
    print(f"[{r.behavior}] {r.answer}")
    if r.value is not None:
        print(f"value: {r.value} {r.unit or ''}")
    if r.sql:
        print(f"sql:\n{r.sql}")
    for caveat in r.assumptions + r.caveats:
        print(f"- {caveat}")
    print(
        f"\n{out.tool_calls} queries ({out.sql_errors} errors), {out.repairs} repairs, "
        f"{out.input_tokens}+{out.output_tokens} tokens, {out.latency_s}s"
        + (f", FALLBACK: {out.error}" if out.fallback else "")
    )


if __name__ == "__main__":
    main()

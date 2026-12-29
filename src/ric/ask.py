"""`make ask Q="..." [ARM=B]`: answer one question with one arm and print the evidence."""

import sys

from ric.arm_a import run_arm_a
from ric.arm_b import run_arm_b
from ric.arm_c import run_arm_c, run_arm_c_kw
from ric.settings import export_env, get_settings
from ric.sql_tool import connect_read_only


def main() -> None:
    """Print the answer, value, SQL, caveats and run stats for one question."""
    arms = {"A": run_arm_a, "B": run_arm_b, "C": run_arm_c, "C_kw": run_arm_c_kw}
    if len(sys.argv) not in (2, 3) or (len(sys.argv) == 3 and sys.argv[2] not in arms):
        raise SystemExit(f'usage: python -m ric.ask "your question" [{"|".join(arms)}]')
    run = arms[sys.argv[2] if len(sys.argv) == 3 else "A"]
    settings = get_settings()
    export_env(settings)
    with connect_read_only(settings.db_path) as con:
        out = run(sys.argv[1], con, settings)
    r = out.result
    print(f"[{r.behavior}] {r.answer}")
    if r.value is not None:
        print(f"value: {r.value} {r.unit or ''}")
    if r.sql:
        print(f"sql:\n{r.sql}")
    for caveat in r.assumptions + r.caveats:
        print(f"- {caveat}")
    if out.routes is not None:
        print(f"routes: {out.routes}")
    for agent in out.agents:
        print(
            f"  {agent.name}: {agent.tool_calls} queries, {agent.repairs} repairs"
            + (f", error: {agent.error}" if agent.error else "")
        )
    print(
        f"\n{out.tool_calls} queries ({out.sql_errors} errors), {out.repairs} repairs, "
        f"{out.input_tokens}+{out.output_tokens} tokens, {out.latency_s}s"
        + (f", FALLBACK: {out.error}" if out.fallback else "")
    )


if __name__ == "__main__":
    main()

"""`make scorecard`: summarize saved eval runs (reports/raw/eval-*.jsonl) per arm, tier, category.

Reads the local copies the eval runner writes, so it works offline. Infra failures (provider
errors on the free tier) are counted separately so they are not mistaken for wrong answers.
"""

import json
import statistics
from collections import defaultdict
from pathlib import Path

from evals.scoring import is_provider_error

RAW_DIR = Path("reports/raw")
CATEGORIES = ["retail_sales", "prices", "cross_domain", "ambiguous", "out_of_scope"]
TIERS = ["base", "hard", "holdout"]


def load_rows(raw_dir: Path = RAW_DIR) -> dict[str, list[dict]]:
    """Rows grouped by arm and agent version, e.g. "A a2", from eval-arm<X>-*.jsonl files.

    Versions are never pooled: a prompt change makes a different agent. Rows saved before
    versions were recorded are the a1 baseline.
    """
    by_arm: dict[str, list[dict]] = defaultdict(list)
    for path in sorted(raw_dir.glob("eval-arm*.jsonl")):
        arm = path.name.split("-")[1].removeprefix("arm")
        for line in path.read_text().splitlines():
            row = json.loads(line)
            by_arm[f"{arm} {row.get('agent_version', 'a1')}"].append(row)
    return by_arm


def _mean(values: list) -> str:
    vals = [v for v in values if v is not None]
    return f"{100 * statistics.mean(vals):.0f}% (n={len(vals)})" if vals else "-"


def _p90(values: list[float]) -> float:
    return sorted(values)[max(0, round(0.9 * len(values)) - 1)]


def summarize(rows: list[dict]) -> list[str]:
    """Markdown lines for one arm: overall stats, then accuracy by category."""
    outs = [r["outputs"] for r in rows]
    infra = sum(1 for o in outs if is_provider_error(o))
    # Provider errors fail instantly with no tokens, so they would drag both medians down.
    ok = [o for o in outs if not is_provider_error(o)] or [{"input_tokens": 0, "latency_s": 0}]
    tokens = [o["input_tokens"] + o.get("output_tokens", 0) for o in ok]
    latency = [o["latency_s"] for o in ok]
    lines = [
        f"- runs: {len(rows)} (provider errors: {infra}, other fallbacks: "
        f"{sum(o['fallback'] for o in outs) - infra}, repairs: {sum(o['repairs'] for o in outs)})",
        f"- value accuracy: {_mean([r['scores'].get('value_correct') for r in rows])}",
        f"- behavior accuracy: {_mean([r['scores'].get('behavior_correct') for r in rows])}",
        f"- grounded values: {_mean([r['scores'].get('grounded') for r in rows])}",
        f"- routing accuracy: {_mean([r['scores'].get('route_correct') for r in rows])}",
        f"- tokens/question: median {statistics.median(tokens):,.0f}",
        f"- latency: median {statistics.median(latency):.1f}s, p90 {_p90(latency):.1f}s",
        "",
        "| tier | category | value acc | behavior acc |",
        "|---|---|---|---|",
    ]
    for tier in TIERS:
        # Rows saved before tiers existed have no "tier" key; they are all base questions.
        in_tier = [r for r in rows if r.get("tier", "base") == tier]
        for cat in ["all", *CATEGORIES]:
            sub = [r for r in in_tier if cat in ("all", r["category"])]
            if sub:
                lines.append(f"| {tier} | {cat} | {_accuracy(sub)} |")
    return lines


def _accuracy(rows: list[dict]) -> str:
    """Value and behavior accuracy cells for one table row."""
    value = _mean([r["scores"].get("value_correct") for r in rows])
    behavior = _mean([r["scores"].get("behavior_correct") for r in rows])
    return f"{value} | {behavior}"


def main() -> None:
    """Print a scorecard for every arm with saved runs."""
    by_arm = load_rows()
    if not by_arm:
        raise SystemExit(f"no eval runs in {RAW_DIR}; run `make eval ARM=A` first")
    for arm, rows in sorted(by_arm.items()):
        print(f"## Arm {arm}\n" + "\n".join(summarize(rows)) + "\n")


if __name__ == "__main__":
    main()

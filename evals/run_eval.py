"""`make eval ARM=A`: run one arm over the eval set as LangSmith experiments, one per repeat.

Expected values are recomputed from hand-written SQL on every run, and the LangSmith dataset
name includes a hash of the examples, so a changed question or data vintage never silently
reuses stale references. Concurrency is 1 because only free-tier models are used.
"""

import argparse
import json
from datetime import UTC, datetime
from pathlib import Path

from langsmith import Client

from evals.dataset import dataset_fingerprint, load_examples
from evals.scoring import EVALUATORS, is_provider_error
from ric.arm_a import AGENT_VERSION, run_arm_a
from ric.schemas import ArmOutput, EvalExample
from ric.settings import export_env, get_settings
from ric.sql_tool import connect_read_only
from ric.tracing import data_vintage, experiment_prefix, git_sha

ARMS = {"A": run_arm_a}  # Phase 2 adds B, C and C_kw here
# A repeat with more provider errors than this (e.g. the free-tier daily quota ran out) is
# not a measurement: it is saved as "infra-", which the scorecard skips, and the run stops.
MAX_PROVIDER_ERROR_SHARE = 0.1


def sync_dataset(client: Client, examples: list[EvalExample]) -> str:
    """Create the dataset for this exact set of examples if it does not exist yet."""
    name = f"ric-eval-{dataset_fingerprint(examples)}"
    if client.has_dataset(dataset_name=name):
        return name
    dataset = client.create_dataset(name, description="retail-insights-copilot eval set")
    client.create_examples(
        dataset_id=dataset.id,
        examples=[
            {
                "inputs": {"question": e.question, "question_id": e.question_id},
                "outputs": e.model_dump(exclude={"question", "question_id"}),
                "metadata": {
                    "category": e.category,
                    "tier": e.tier,
                    "question_id": e.question_id,
                },
            }
            for e in examples
        ],
    )
    return name


def make_target(arm: str, con, settings, repeat_idx: int):
    """Wrap an arm as a LangSmith target. A provider error becomes a recorded fallback."""

    def target(inputs: dict) -> dict:
        try:
            out = ARMS[arm](inputs["question"], con, settings, repeat_idx)
        except Exception as err:  # e.g. a free-tier 503; recorded and counted, not hidden
            out = ArmOutput.model_validate(
                {
                    "result": {
                        "behavior": "refuse",
                        "answer": "provider error",
                        "rows_summary": "",
                        "caveats": [f"Fallback: {type(err).__name__}"],
                    },
                    "fallback": True,
                    "error": f"provider: {type(err).__name__}: {str(err)[:300]}",
                }
            )
        return out.model_dump(mode="json")

    return target


def select(data: list, only: str, tier: str) -> list:
    """Filter LangSmith examples by question ids and tier. "all" never includes the holdout
    tier, so it cannot leak into tuning runs by default."""
    if only:
        wanted = set(only.split(","))
        data = [ex for ex in data if ex.inputs["question_id"] in wanted]
    tiers = {"base", "hard"} if tier == "all" else {tier}
    # A whole tier is a complete result, so it is still saved as "eval-", not "partial-".
    return [ex for ex in data if ex.metadata.get("tier", "base") in tiers]


def main() -> None:
    """Parse args, sync the dataset and run one experiment per repeat."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", choices=sorted(ARMS), default="A")
    parser.add_argument("--repeats", type=int, default=1)
    parser.add_argument("--only", default="", help="comma-separated question ids, e.g. r01,p03")
    parser.add_argument(
        "--tier", choices=["all", "base", "hard", "holdout"], default="all", help="all = base+hard"
    )
    parser.add_argument("--final", action="store_true", help="required to run the holdout tier")
    # Free-tier quotas allow about two repeats a day, so repeats are spread over days.
    parser.add_argument("--first-repeat", type=int, default=0, help="index of the first repeat")
    args = parser.parse_args()
    if args.tier == "holdout" and not args.final:
        raise SystemExit("The holdout tier is for final runs only; pass --final to run it.")
    settings = get_settings()
    export_env(settings)
    if settings.dev_cache:
        raise SystemExit("DEV_CACHE must be false for evaluation runs (repeats measure variance).")
    client = Client()
    con = connect_read_only(settings.db_path)
    examples = load_examples(con)
    dataset = sync_dataset(client, examples)
    data = select(list(client.list_examples(dataset_name=dataset)), args.only, args.tier)
    spec = settings.single_agent_model
    for repeat_idx in range(args.first_repeat, args.first_repeat + args.repeats):
        results = client.evaluate(
            make_target(args.arm, con, settings, repeat_idx),
            data=data,
            evaluators=EVALUATORS,
            experiment_prefix=experiment_prefix(args.arm, spec, 1, repeat_idx),
            metadata={
                "arm": args.arm,
                "models": [spec],
                "agent_version": AGENT_VERSION,
                "git_sha": git_sha(),
                "data_vintage": data_vintage(con),
                "repeat_idx": repeat_idx,
                "cache_enabled": False,
                "dataset": dataset,
                "tier": args.tier,
            },
            max_concurrency=1,
        )
        rows = list(results)
        kind = run_kind(rows, args.only)
        save_local(rows, results.experiment_name, kind, args.arm, repeat_idx)
        if kind == "infra":
            raise SystemExit(f"Repeat {repeat_idx}: too many provider errors; stopping.")


def run_kind(rows: list, only: str) -> str:
    """File prefix for a saved repeat. Only "eval-" files count in the scorecard."""
    errors = sum(is_provider_error(row["run"].outputs or {}) for row in rows)
    if rows and errors / len(rows) > MAX_PROVIDER_ERROR_SHARE:
        return "infra"
    return "partial" if only else "eval"  # subsets never mix into full results


def save_local(rows: list, experiment: str, kind: str, arm: str, repeat_idx: int) -> None:
    """Keep a local JSONL copy of every row so the scorecard can work offline."""
    stamp = f"{datetime.now(UTC):%Y%m%dT%H%M%SZ}"
    out = Path("reports/raw") / f"{kind}-arm{arm}-r{repeat_idx}-{stamp}.jsonl"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w") as f:
        for row in rows:
            scores = {r.key: r.score for r in row["evaluation_results"]["results"]}
            f.write(
                json.dumps(
                    {
                        "question_id": row["example"].inputs["question_id"],
                        "category": row["example"].metadata.get("category"),
                        "tier": row["example"].metadata.get("tier", "base"),
                        "agent_version": AGENT_VERSION,
                        "outputs": row["run"].outputs,
                        "scores": scores,
                    }
                )
                + "\n"
            )
    print(f"{experiment}: saved {out}")


if __name__ == "__main__":
    main()

"""`make compare ARM=C`: apply ADR 001's decision rule to one arm against Arm A.

Reads saved runs (reports/raw/eval-*.jsonl), offline. Accuracy is paired by question: each
question's accuracy is its mean over repeats, the arm difference is taken per question, and
a bootstrap over questions gives the 95% confidence interval. The rule (ADR 001):
  1. cross-domain accuracy gain >= +10 points, with the CI above 0;
  2. overall accuracy no worse than -2 points;
  3. median tokens per question at most 2.5x Arm A's.
It is scored on the holdout tier; other tiers can be printed for context only.
"""

import argparse
import random
import statistics
from collections import defaultdict

from evals.scoring import is_provider_error
from scripts.scorecard import load_rows

MIN_CROSS_GAIN, MAX_OVERALL_LOSS, MAX_TOKEN_RATIO = 10.0, -2.0, 2.5
BOOTSTRAP_SAMPLES, SEED = 10_000, 0  # fixed seed: the same runs always give the same CI


def latest_version(by_arm: dict[str, list[dict]], arm: str) -> list[dict]:
    """Rows of the newest agent version saved for `arm` (keys look like "C c1")."""
    keys = sorted(k for k in by_arm if k.split(" ")[0] == arm)
    if not keys:
        raise SystemExit(f"no saved eval runs for arm {arm}")
    return by_arm[keys[-1]]


def per_question(rows: list[dict], tier: str, category: str | None) -> dict[str, float]:
    """Mean value accuracy per question over repeats; provider errors are left out."""
    scores: dict[str, list[int]] = defaultdict(list)
    for r in rows:
        score = r["scores"].get("value_correct")
        if r.get("tier", "base") != tier or score is None:
            continue
        if category in (None, r["category"]):
            scores[r["question_id"]].append(score)
    return {qid: statistics.mean(s) for qid, s in scores.items()}


def paired_diff(arm: dict[str, float], base: dict[str, float]) -> tuple[float, float, float, int]:
    """(mean difference in points, CI low, CI high, questions paired)."""
    diffs = [100 * (arm[q] - base[q]) for q in arm.keys() & base.keys()]
    if not diffs:
        return float("nan"), float("nan"), float("nan"), 0
    rng = random.Random(SEED)
    means = sorted(
        statistics.mean(rng.choices(diffs, k=len(diffs))) for _ in range(BOOTSTRAP_SAMPLES)
    )
    low, high = means[int(0.025 * BOOTSTRAP_SAMPLES)], means[int(0.975 * BOOTSTRAP_SAMPLES) - 1]
    return statistics.mean(diffs), low, high, len(diffs)


def median_tokens(rows: list[dict], tier: str) -> float:
    """Median tokens per question on a tier, leaving out provider errors."""
    outs = [r["outputs"] for r in rows if r.get("tier", "base") == tier]
    tokens = [o["input_tokens"] + o["output_tokens"] for o in outs if not is_provider_error(o)]
    return statistics.median(tokens) if tokens else float("nan")


def verdict(cross: tuple, overall: tuple, ratio: float) -> list[str]:
    """Each rule's result and the ADR's conclusion, as printable lines."""
    gain, low, high, n = cross
    rule1 = gain >= MIN_CROSS_GAIN and low > 0
    rule2 = overall[0] >= MAX_OVERALL_LOSS
    rule3 = ratio <= MAX_TOKEN_RATIO
    lines = [
        f"1. cross-domain gain {gain:+.1f} pts, 95% CI [{low:+.1f}, {high:+.1f}], n={n}: "
        f"{'PASS' if rule1 else 'FAIL'}",
        f"2. overall change {overall[0]:+.1f} pts (n={overall[3]}): {'PASS' if rule2 else 'FAIL'}",
        f"3. token ratio {ratio:.2f}x: {'PASS' if rule3 else 'FAIL'}",
    ]
    if rule1 and rule2 and rule3:
        lines.append("=> Multi-agent is worth it (by ADR 001).")
    elif low <= 0 <= high:
        lines.append("=> Tie: the cross-domain CI includes 0.")
    else:
        lines.append("=> Multi-agent is not worth it (by ADR 001).")
    return lines


def main() -> None:
    """Print the ADR 001 comparison of one arm against Arm A."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--arm", required=True, choices=["B", "C", "C_kw"])
    parser.add_argument("--tier", default="holdout", choices=["holdout", "hard", "base"])
    args = parser.parse_args()
    by_arm = load_rows()
    arm, base = latest_version(by_arm, args.arm), latest_version(by_arm, "A")
    cross = paired_diff(
        per_question(arm, args.tier, "cross_domain"), per_question(base, args.tier, "cross_domain")
    )
    overall = paired_diff(per_question(arm, args.tier, None), per_question(base, args.tier, None))
    ratio = median_tokens(arm, args.tier) / median_tokens(base, args.tier)
    print(f"## Arm {args.arm} vs Arm A, {args.tier} tier")
    if args.tier != "holdout":
        print("(context only: ADR 001 decides on the holdout tier)")
    print("\n".join(verdict(cross, overall, ratio)))


if __name__ == "__main__":
    main()

"""Analyse a simulation run against the pre-registered decision rule.

For each arm: played_again rate with a 95% interval, the difference from control, and the
probability of beating control from Beta(1 + successes, 1 + failures) posteriors (the same kind
of quantity Flagsmith Experimentation reports). Also the A/A check (humanlike vs adaptive, which
are identical in the simulation), the sample ratio, the manipulation check and the rating bands.

    uv run python -m odyssey.analyze runs/datasim-confirmatory2.jsonl
"""
from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np

ARMS = ("fixed", "adaptive", "humanlike")
CONFIGURED_SPLIT = {"fixed": 0.34, "adaptive": 0.33, "humanlike": 0.33}
BANDS = ("<1200", "1200-1599", "1600-1999", "2000+")


def rate_ci(k: int, n: int) -> tuple[float, float, float]:
    p = k / n
    half = 1.96 * math.sqrt(p * (1 - p) / n)
    return p, p - half, p + half


def prob_beats(k_a: int, n_a: int, k_b: int, n_b: int, draws: int = 200_000, seed: int = 0) -> float:
    """P(rate_a > rate_b) under independent Beta(1+k, 1+n-k) posteriors."""
    rng = np.random.default_rng(seed)
    a = rng.beta(1 + k_a, 1 + n_a - k_a, draws)
    b = rng.beta(1 + k_b, 1 + n_b - k_b, draws)
    return float((a > b).mean())


def chi_square_split(counts: dict[str, int]) -> tuple[float, float]:
    total = sum(counts.values())
    stat = sum((counts[a] - total * CONFIGURED_SPLIT[a]) ** 2 / (total * CONFIGURED_SPLIT[a]) for a in ARMS)
    return stat, math.exp(-stat / 2)  # survival function of chi-square with 2 degrees of freedom


def arm_stats(rows: list[dict]) -> dict:
    out = {}
    for arm in ARMS:
        sub = [r for r in rows if r["policy"] == arm]
        n, k = len(sub), sum(r["played_again"] for r in sub)
        if not n:
            continue
        p, lo, hi = rate_ci(k, n)
        out[arm] = {"n": n, "played_again": k, "rate": p, "ci": (lo, hi),
                    "games_per_session": sum(r["games"] for r in sub) / n,
                    "first_game_score": sum(r["scores"][0] for r in sub) / n}
    return out


def compare(stats: dict, a: str, b: str) -> dict:
    sa, sb = stats[a], stats[b]
    diff = sa["rate"] - sb["rate"]
    se = math.sqrt(sa["rate"] * (1 - sa["rate"]) / sa["n"] + sb["rate"] * (1 - sb["rate"]) / sb["n"])
    return {"diff_pp": 100 * diff, "ci_pp": (100 * (diff - 1.96 * se), 100 * (diff + 1.96 * se)),
            "prob_a_beats_b": prob_beats(sa["played_again"], sa["n"], sb["played_again"], sb["n"])}


def report(rows: list[dict]) -> dict:
    stats = arm_stats(rows)
    counts = {a: stats[a]["n"] for a in ARMS}
    chi, p_srm = chi_square_split(counts)
    result = {
        "players": len(rows),
        "sample_ratio": {"counts": counts, "chi_square": round(chi, 3), "p": round(p_srm, 3)},
        "arms": stats,
        "h1_adaptive_vs_fixed": compare(stats, "adaptive", "fixed"),
        "humanlike_vs_fixed": compare(stats, "humanlike", "fixed"),
        "aa_humanlike_vs_adaptive": compare(stats, "humanlike", "adaptive"),
        "bands": {},
    }
    for band in BANDS:
        sub = [r for r in rows if r["band"] == band]
        bstats = arm_stats(sub)
        if all(a in bstats for a in ARMS):
            result["bands"][band] = {"arms": bstats, "adaptive_vs_fixed": compare(bstats, "adaptive", "fixed")}
    return result


def print_report(r: dict) -> None:
    sr = r["sample_ratio"]
    print(f"Players: {r['players']:,}. Sample ratio vs the 34/33/33 split: chi2={sr['chi_square']}, p={sr['p']}")
    print(f"\n{'arm':<10} {'n':>7} {'played again':>13} {'95% CI':>17} {'games/session':>14} {'1st-game score':>15}")
    for arm, s in r["arms"].items():
        print(f"{arm:<10} {s['n']:>7,} {s['rate']:>12.2%} {s['ci'][0]:>8.2%}-{s['ci'][1]:<7.2%} "
              f"{s['games_per_session']:>14.3f} {s['first_game_score']:>15.3f}")
    for key, label in (("h1_adaptive_vs_fixed", "H1 adaptive vs fixed"),
                       ("humanlike_vs_fixed", "humanlike vs fixed"),
                       ("aa_humanlike_vs_adaptive", "A/A humanlike vs adaptive")):
        c = r[key]
        print(f"{label:<27} diff {c['diff_pp']:+.2f} pp (95% CI {c['ci_pp'][0]:+.2f} to {c['ci_pp'][1]:+.2f}), "
              f"P(first beats second) = {c['prob_a_beats_b']:.3f}")
    print("\nH3, by rating band (adaptive vs fixed):")
    for band, b in r["bands"].items():
        f, a, c = b["arms"]["fixed"], b["arms"]["adaptive"], b["adaptive_vs_fixed"]
        print(f"  {band:<10} fixed {f['rate']:.2%} (n={f['n']:,}, score {f['first_game_score']:.2f}) | "
              f"adaptive {a['rate']:.2%} (n={a['n']:,}, score {a['first_game_score']:.2f}) | "
              f"diff {c['diff_pp']:+.2f} pp [{c['ci_pp'][0]:+.2f}, {c['ci_pp'][1]:+.2f}], P(adaptive>fixed)={c['prob_a_beats_b']:.3f}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("rows", help="a datasim JSONL file")
    parser.add_argument("--out", default=None, help="write the report as JSON here")
    args = parser.parse_args(argv)
    rows = [json.loads(x) for x in Path(args.rows).read_text(encoding="utf-8").splitlines() if x.strip()]
    r = report(rows)
    print_report(r)
    if args.out:
        Path(args.out).write_text(json.dumps(r, indent=2, default=list), encoding="utf-8")
        print(f"\nSaved {args.out}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Game outcomes by rating gap, measured from real Lichess games.

For rated rapid games between humans, this records, per 100-point bucket of
(opponent rating - player rating):
- how often the player won, drew and lost
- the game length (plies) distribution for each result, as quantiles

The data-driven simulator draws results and game lengths from this table, so nothing in a
simulated game is invented: it's what real players at that rating gap did.

    uv run python -m odyssey.outcomes --out data/outcomes_by_gap.json < oct2026_300mb.pgn.zst
"""
from __future__ import annotations

import argparse
import io
import json
import random
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Iterable

import numpy as np

from .fit_return import Game, iter_games

BUCKET = 100
MAX_GAP = 800
QUANTILES = 41  # 0%, 2.5%, ..., 100%
RESULTS = ("win", "draw", "loss")


def bucket_of(gap: float) -> int:
    clipped = max(-MAX_GAP, min(MAX_GAP, gap))
    return int(round(clipped / BUCKET)) * BUCKET


def collect(games: Iterable[Game], speed: str = "rapid") -> dict[int, dict[str, list[int]]]:
    """bucket -> result -> list of plies, from each player's side of each game."""
    table: dict[int, dict[str, list[int]]] = {}
    for g in games:
        if not g.usable or g.speed != speed:
            continue
        for elo, opp, white_side in ((g.white_elo, g.black_elo, True), (g.black_elo, g.white_elo, False)):
            if g.result == "1/2-1/2":
                res = "draw"
            else:
                res = "win" if (g.result == "1-0") == white_side else "loss"
            table.setdefault(bucket_of(opp - elo), {r: [] for r in RESULTS})[res].append(g.plies)
    return table


@dataclass(frozen=True)
class OutcomeTable:
    buckets: dict[int, dict]

    @classmethod
    def from_collected(cls, collected: dict[int, dict[str, list[int]]], min_games: int = 200) -> "OutcomeTable":
        out = {}
        qs = np.linspace(0, 1, QUANTILES)
        for b, by_res in sorted(collected.items()):
            n = sum(len(v) for v in by_res.values())
            if n < min_games:
                continue
            out[b] = {
                "n": n,
                "p": {r: len(by_res[r]) / n for r in RESULTS},
                "plies_quantiles": {r: [int(x) for x in np.quantile(by_res[r], qs)] if by_res[r] else []
                                    for r in RESULTS},
            }
        return cls(out)

    def nearest(self, gap: float) -> dict:
        b = bucket_of(gap)
        if b in self.buckets:
            return self.buckets[b]
        return self.buckets[min(self.buckets, key=lambda k: abs(k - b))]

    def sample(self, gap: float, rng: random.Random) -> tuple[float, int]:
        """Draw (player's score, plies) for a game at this rating gap."""
        row = self.nearest(gap)
        res = rng.choices(RESULTS, weights=[row["p"][r] for r in RESULTS], k=1)[0]
        qs = row["plies_quantiles"][res] or row["plies_quantiles"]["loss"]
        # Interpolate inside the quantiles: a smooth draw from the empirical distribution.
        u = rng.random() * (len(qs) - 1)
        lo = int(u)
        hi = min(lo + 1, len(qs) - 1)
        plies = int(round(qs[lo] + (qs[hi] - qs[lo]) * (u - lo)))
        return {"win": 1.0, "draw": 0.5, "loss": 0.0}[res], max(plies, 1)

    def expected_score(self, gap: float) -> float:
        p = self.nearest(gap)["p"]
        return p["win"] + 0.5 * p["draw"]

    def save(self, path: str | Path, meta: dict) -> None:
        Path(path).write_text(json.dumps({"bucket": BUCKET, "meta": meta,
                                          "buckets": {str(k): v for k, v in self.buckets.items()}}, indent=2),
                              encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "OutcomeTable":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls({int(k): v for k, v in payload["buckets"].items()})


def main(argv: list[str] | None = None) -> int:
    import zstandard

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", default="Lichess open database 2026-10, first 300 MB")
    parser.add_argument("--out", default="data/outcomes_by_gap.json")
    args = parser.parse_args(argv)

    reader = zstandard.ZstdDecompressor().stream_reader(sys.stdin.buffer, read_size=1 << 20, read_across_frames=True)
    text = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")

    def tolerant(lines):
        try:
            yield from lines
        except zstandard.ZstdError:
            print("Stream ended (truncated archive, expected for a partial download).", file=sys.stderr)

    table = OutcomeTable.from_collected(collect(iter_games(tolerant(text))))
    table.save(args.out, {"source": args.source, "rows": "rated rapid games between humans, both sides"})
    print(f"{'gap':>6} {'n':>7} {'win':>6} {'draw':>6} {'loss':>6} {'median plies (win/draw/loss)':>30}")
    for b, row in table.buckets.items():
        med = [row["plies_quantiles"][r][QUANTILES // 2] if row["plies_quantiles"][r] else "-" for r in RESULTS]
        print(f"{b:>6} {row['n']:>7} {row['p']['win']:>6.3f} {row['p']['draw']:>6.3f} {row['p']['loss']:>6.3f} "
              f"{'/'.join(map(str, med)):>30}")
    print(f"Saved {args.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

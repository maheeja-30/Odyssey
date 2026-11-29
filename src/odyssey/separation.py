"""Check that simulated players of different ratings actually differ in strength.

Plays Maia-2 at a low rating against Maia-2 at a high rating at several sampling temperatures,
and reports the higher-rated side's score next to the Elo prediction. Used to choose the
temperature for simulated players.

    uv run odyssey-separation --low 1200 --high 1800 --games 20
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path


def main(argv: list[str] | None = None) -> int:
    import chess

    from .game import play_game
    from .players import Maia2Picker, load_maia2
    from .policies import expected_score

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--low", type=int, default=1200)
    parser.add_argument("--high", type=int, default=1800)
    parser.add_argument("--temperatures", default="1.0,0.5,0.25,0.0")
    parser.add_argument("--games", type=int, default=20)
    parser.add_argument("--seed", type=int, default=21)
    parser.add_argument("--out", default="data/separation.json")
    args = parser.parse_args(argv)

    model, prepared = load_maia2()
    rng = random.Random(args.seed)
    report = {"low": args.low, "high": args.high,
              "elo_expected_high_score": round(expected_score(args.high, args.low), 3), "temperatures": []}
    for t in (float(x) for x in args.temperatures.split(",")):
        scores = []
        for g in range(args.games):
            low = Maia2Picker(model, prepared, args.low, args.high, rng, temperature=t)
            high = Maia2Picker(model, prepared, args.high, args.low, rng, temperature=t)
            high_white = g % 2 == 0
            record = play_game(high, low) if high_white else play_game(low, high)
            scores.append(record.score_for(chess.WHITE if high_white else chess.BLACK))
        row = {"temperature": t, "games": len(scores), "high_score": round(sum(scores) / len(scores), 3)}
        report["temperatures"].append(row)
        print(json.dumps(row), flush=True)
    Path(args.out).write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

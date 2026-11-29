"""Calibrate the machine-like opponent's blunder rate to Lichess ratings.

Why: Stockfish's own strength limit (UCI_Elo) bottoms out at 1320, and a first calibration showed
that even Stockfish at 1320 beat Maia-2 players rated 1200-2100 about 80-95% of the time
(see data/calibration_uci_elo_games.jsonl). So the machine-like opponent plays Stockfish's move,
except a random legal move with probability p.

This plays Maia-2 at Lichess rating R against Stockfish at several blunder rates p, then fits one
logistic model to Maia's score (draws count as half a point):

    logit(score) = c0 + c1 * (R - 1800) / 400 + c2 * p

The blunder rate for an even game against a player rated R is where the logit is 0:

    p(R) = -(c0 + c1 * (R - 1800) / 400) / c2

    uv run --env-file .env odyssey-calibrate --games-per-cell 8
"""
from __future__ import annotations

import argparse
import json
import random
from dataclasses import dataclass
from pathlib import Path

import numpy as np

CENTER = 1800.0
SCALE = 400.0


@dataclass(frozen=True)
class BlunderMapping:
    c0: float
    c1: float
    c2: float
    meta: dict

    def blunder_rate_for(self, lichess_rating: float) -> float:
        """Blunder rate giving a player of this rating an even game (may fall outside 0-1)."""
        return -(self.c0 + self.c1 * (lichess_rating - CENTER) / SCALE) / self.c2

    def maia_score(self, lichess_rating: float, blunder_rate: float) -> float:
        z = self.c0 + self.c1 * (lichess_rating - CENTER) / SCALE + self.c2 * blunder_rate
        return 1.0 / (1.0 + np.exp(-z))

    def save(self, path: str | Path) -> None:
        Path(path).write_text(json.dumps(
            {"c0": self.c0, "c1": self.c1, "c2": self.c2, "meta": self.meta}, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "BlunderMapping":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(float(payload["c0"]), float(payload["c1"]), float(payload["c2"]), payload.get("meta", {}))


# For wiring tests only: blunder rate 0.6 at 1200, 0.4 at 1800, 0.2 at 2400.
PLACEHOLDER = BlunderMapping(-2.0, 2.0 / 3.0, 5.0, {"placeholder": True})


def features(ratings: np.ndarray, blunder_rates: np.ndarray) -> np.ndarray:
    return np.column_stack([np.ones_like(ratings, dtype=float), (ratings - CENTER) / SCALE, blunder_rates])


def fit(ratings: np.ndarray, blunder_rates: np.ndarray, maia_scores: np.ndarray) -> BlunderMapping:
    from .fit_return import fit_logistic

    w = fit_logistic(features(ratings, blunder_rates), maia_scores, ridge=1e-6)
    return BlunderMapping(float(w[0]), float(w[1]), float(w[2]), {})


def main(argv: list[str] | None = None) -> int:
    import chess
    import chess.engine

    from .config import Settings
    from .game import play_game
    from .players import Maia2Picker, StockfishPicker, load_maia2

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--ratings", default="1200,1500,1800,2100,2400", help="Maia Lichess ratings to test")
    parser.add_argument("--blunder-rates", default="0.1,0.2,0.3,0.45,0.6,0.75",
                        help="Stockfish blunder rates to play against")
    parser.add_argument("--games-per-cell", type=int, default=8)
    parser.add_argument("--think-time", type=float, default=0.05, help="must match the experiment")
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--out", default="data")
    parser.add_argument("--resume", action="store_true",
                        help="keep games already in calibration_games.jsonl and only play the missing ones")
    args = parser.parse_args(argv)

    settings = Settings.from_env()
    ratings = [int(r) for r in args.ratings.split(",")]
    rates = [round(float(p), 4) for p in args.blunder_rates.split(",")]
    engine = chess.engine.SimpleEngine.popen_uci(settings.stockfish_path)
    engine_name = engine.id.get("name", "stockfish")
    model, prepared = load_maia2()

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    games_path = out / "calibration_games.jsonl"
    rows: list[tuple[int, float, float]] = []
    played: dict[tuple[int, float], int] = {}
    if args.resume and games_path.exists():
        for line in games_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            row = json.loads(line)
            key = (int(row["maia_rating"]), round(float(row["blunder_rate"]), 4))
            if key[0] in ratings and key[1] in rates and played.get(key, 0) < args.games_per_cell:
                rows.append((key[0], key[1], float(row["maia_score"])))
                played[key] = played.get(key, 0) + 1
        print(f"Resuming: {len(rows)} games already played", flush=True)
    rng = random.Random(args.seed + len(rows))
    total = len(ratings) * len(rates) * args.games_per_cell
    done = len(rows)
    try:
        with games_path.open("a" if args.resume else "w", encoding="utf-8") as log:
            for r in ratings:
                for p in rates:
                    for g in range(played.get((r, p), 0), args.games_per_cell):
                        maia_white = g % 2 == 0
                        for attempt in (1, 2):
                            maia = Maia2Picker(model, prepared, r, r, rng)
                            sf = StockfishPicker(engine, p, rng, think_time=args.think_time)
                            try:
                                record = play_game(maia, sf) if maia_white else play_game(sf, maia)
                                break
                            except chess.engine.EngineTerminatedError:
                                if attempt == 2:
                                    raise
                                print("Stockfish died; restarting it and replaying this game", flush=True)
                                try:
                                    engine.quit()
                                except Exception:
                                    pass
                                engine = chess.engine.SimpleEngine.popen_uci(settings.stockfish_path)
                        score = record.score_for(chess.WHITE if maia_white else chess.BLACK)
                        rows.append((r, p, score))
                        log.write(json.dumps({"maia_rating": r, "blunder_rate": p, "maia_white": maia_white,
                                              "maia_score": score, "plies": record.plies,
                                              "termination": record.termination}) + "\n")
                        log.flush()
                        done += 1
                        print(f"[{done}/{total}] Maia {r} vs Stockfish p={p}: {score}", flush=True)
    finally:
        engine.quit()

    r_arr = np.array([x[0] for x in rows], dtype=float)
    p_arr = np.array([x[1] for x in rows], dtype=float)
    s_arr = np.array([x[2] for x in rows], dtype=float)
    mapping = fit(r_arr, p_arr, s_arr)
    cells = []
    for r in ratings:
        for p in rates:
            mask = (r_arr == r) & (p_arr == p)
            cells.append({"maia_rating": r, "blunder_rate": p, "games": int(mask.sum()),
                          "observed": round(float(s_arr[mask].mean()), 3),
                          "fitted": round(float(mapping.maia_score(r, p)), 3)})
    even = {r: round(mapping.blunder_rate_for(r), 3) for r in (1000, 1200, 1500, 1800, 2100, 2400, 2700)}
    mapping = BlunderMapping(mapping.c0, mapping.c1, mapping.c2, {
        "method": "Maia-2 (rapid, sampled moves) at Lichess rating R vs Stockfish playing a random legal move "
                  "with probability p; logistic fit of Maia's score on (R, p)",
        "stockfish": engine_name,
        "think_time_s": args.think_time,
        "games_per_cell": args.games_per_cell,
        "even_game_blunder_rate": even,
        "cells": cells,
    })
    mapping.save(out / "stockfish_calibration.json")
    print(json.dumps({"c0": mapping.c0, "c1": mapping.c1, "c2": mapping.c2,
                      "even_game_blunder_rate": even}, indent=2))
    print(f"Saved {out / 'stockfish_calibration.json'} and raw games to {games_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

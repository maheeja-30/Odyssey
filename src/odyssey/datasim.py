"""Layer 1: a data-driven simulation built entirely from real Lichess games.

Each simulated player:
- has a rating drawn from real Lichess rapid players (data/ratings.json)
- gets a variant from Flagsmith (the `simulation` environment)
- faces an opponent whose strength the variant sets (fixed: 1500 for everyone; adaptive: the
  player's own rating)
- gets each game's result and length drawn from real games at that rating gap
  (data/outcomes_by_gap.json)
- decides whether to play again using the model fitted on real players (data/return_model.json)

`humanlike` can't be modelled from game data (style isn't in the database), so in this layer it
behaves exactly like `adaptive`. That makes it a built-in A/A check: Flagsmith should find no
difference between those two arms. Human-likeness is tested on real opponents by the live bot.

    uv run --env-file .env odyssey-datasim --players 30000            # sends events to Flagsmith
    uv run --env-file .env odyssey-datasim --players 30000 --offline  # local estimate only
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import time
import uuid
from collections import defaultdict
from pathlib import Path

from .flags import ExperimentClient, FlagsmithExperiment, RecordingExperiment
from .identity import rating_band, sim_identity, traits_for
from .outcomes import OutcomeTable
from .policies import Policy
from .returnmodel import GameFeatures, LogisticReturnModel


def opponent_rating(policy: Policy, rating: int, fixed_rating: int) -> int:
    return fixed_rating if policy is Policy.FIXED else rating


def run_player(identity: str, rating: int, client: ExperimentClient, table: OutcomeTable,
               model: LogisticReturnModel, fixed_rating: int, rng: random.Random, max_games: int = 10) -> dict:
    policy = client.assign(identity, traits_for(rating, source="simulation"))
    gap = opponent_rating(policy, rating, fixed_rating) - rating
    scores, plies = [], []
    for game_index in range(1, max_games + 1):
        score, n_plies = table.sample(gap, rng)
        scores.append(score)
        plies.append(n_plies)
        client.game_completed(identity, score, {"game_index": game_index, "plies": n_plies, "policy": policy.value})
        if game_index == max_games:
            break
        # Rating gap is 0 in the return model for every variant (see the pre-registration).
        if rng.random() >= model.probability(GameFeatures(score, 0.0, n_plies, game_index)):
            break
        if game_index == 1:
            client.played_again(identity, {"policy": policy.value})
    return {"identity": identity, "rating": rating, "band": rating_band(rating), "policy": policy.value,
            "gap": gap, "games": len(scores), "played_again": len(scores) > 1, "scores": scores, "plies": plies}


def summarise(rows: list[dict]) -> dict:
    by = defaultdict(lambda: {"players": 0, "played_again": 0, "games": 0, "score_first": 0.0})
    for r in rows:
        for key in (("all", r["policy"]), (r["band"], r["policy"])):
            s = by[key]
            s["players"] += 1
            s["played_again"] += r["played_again"]
            s["games"] += r["games"]
            s["score_first"] += r["scores"][0]
    out = {}
    for (band, policy), s in sorted(by.items()):
        n = s["players"]
        out.setdefault(band, {})[policy] = {
            "players": n,
            "played_again_rate": round(s["played_again"] / n, 4),
            "games_per_session": round(s["games"] / n, 3),
            "first_game_score": round(s["score_first"] / n, 3),
        }
    return out


def main(argv: list[str] | None = None) -> int:
    from .config import Settings

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--players", type=int, default=3000)
    parser.add_argument("--max-games", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--offline", action="store_true", help="don't contact Flagsmith (even 3-way split locally)")
    parser.add_argument("--workers", type=int, default=8, help="parallel Flagsmith calls")
    parser.add_argument("--resume", action="store_true",
                        help="keep players already in the run's JSONL and only simulate the missing ones")
    parser.add_argument("--data", default="data")
    parser.add_argument("--out", default="runs")
    args = parser.parse_args(argv)

    data = Path(args.data)
    table = OutcomeTable.load(data / "outcomes_by_gap.json")
    model = LogisticReturnModel.load(data / "return_model.json")
    ratings = json.loads((data / "ratings.json").read_text())
    settings = Settings.from_env()
    run_id = args.run_id or uuid.uuid4().hex[:8]
    rng = random.Random(args.seed)
    client: ExperimentClient = (
        RecordingExperiment() if args.offline
        else FlagsmithExperiment(settings.environment_key, settings.api_url, settings.flag_name)
    )

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    from concurrent.futures import ThreadPoolExecutor, as_completed

    # Every player gets its own seeded RNG and rating, so results don't depend on thread timing.
    player_ratings = [rng.choice(ratings) for _ in range(args.players)]

    def one(i: int) -> dict:
        return run_player(sim_identity(run_id, i), player_ratings[i], client, table, model,
                          settings.fixed_elo, random.Random(args.seed * 1_000_003 + i), args.max_games)

    rows = []
    rows_path = out_dir / f"datasim-{run_id}.jsonl"
    todo = list(range(args.players))
    if args.resume and rows_path.exists():
        # Identities end in the player index, and each player's rating and RNG depend only on that
        # index, so the missing players are exactly the ones the interrupted run didn't finish.
        for line in rows_path.read_text(encoding="utf-8").splitlines():
            if line.strip():
                rows.append(json.loads(line))
        done = {int(r["identity"].rsplit("-", 1)[1]) for r in rows}
        todo = [i for i in todo if i not in done]
        print(f"Resuming: {len(done):,} players already done, {len(todo):,} to go", file=sys.stderr, flush=True)
    started = time.time()
    try:
        with rows_path.open("a" if args.resume else "w", encoding="utf-8") as out, \
                ThreadPoolExecutor(max_workers=max(1, args.workers)) as pool:
            for future in as_completed(pool.submit(one, i) for i in todo):
                row = future.result()
                rows.append(row)
                out.write(json.dumps(row) + "\n")
                if len(rows) % 1000 == 0:
                    out.flush()
                    print(f"  {len(rows):,} players ({time.time() - started:.0f}s)", file=sys.stderr, flush=True)
    finally:
        client.close()

    summary = {"run_id": run_id, "players": args.players, "offline": args.offline,
               "fixed_rating": settings.fixed_elo, "by_band": summarise(rows)}
    (out_dir / f"datasim-{run_id}-summary.json").write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(json.dumps(summary["by_band"]["all"], indent=2))
    print(f"Wrote {out_dir / f'datasim-{run_id}.jsonl'} and the summary ({time.time() - started:.0f}s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

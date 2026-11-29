"""Layer 1: simulated players (Maia-2) against the flagged opponent policy.

Usage (after setting up .env and the Flagsmith `simulation` environment):

    uv run --extra sim odyssey-sim --players 300 --return-model data/return_model.json

Use --offline for a dry run that never contacts Flagsmith.
"""
from __future__ import annotations

import argparse
import json
import random
import sys
import uuid
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Callable

import chess

from .flags import ExperimentClient, FlagsmithExperiment, RecordingExperiment
from .game import GameRecord, play_game
from .identity import sim_identity, traits_for
from .players import MovePicker
from .policies import OpponentSpec, Policy
from .returnmodel import PLACEHOLDER, GameFeatures, LogisticReturnModel

# (policy, player_rating) -> (opponent spec, opponent picker)
OpponentFactory = Callable[[Policy, int], tuple[OpponentSpec, MovePicker]]
# (player_rating, opponent_elo) -> player picker
PlayerFactory = Callable[[int, int], MovePicker]


@dataclass
class SessionResult:
    identity: str
    rating: int
    policy: str
    opponent_engine: str
    opponent_elo: int            # target, Lichess scale
    opponent_setting: float      # Stockfish blunder rate, or the rating Maia-2 plays at
    opponent_clamped: bool
    games: int
    scores: list[float]
    plies: list[int]
    terminations: list[str]

    @property
    def played_again(self) -> bool:
        return self.games > 1


def run_session(
    identity: str,
    rating: int,
    client: ExperimentClient,
    make_opponent: OpponentFactory,
    make_player: PlayerFactory,
    return_model: LogisticReturnModel,
    rng: random.Random,
    max_games: int = 10,
) -> SessionResult:
    policy = client.assign(identity, traits_for(rating, source="simulation"))
    spec, opponent = make_opponent(policy, rating)
    player = make_player(rating, spec.elo)

    scores: list[float] = []
    plies: list[int] = []
    terminations: list[str] = []
    for game_index in range(1, max_games + 1):
        player_color = chess.WHITE if game_index % 2 == 1 else chess.BLACK
        white, black = (player, opponent) if player_color == chess.WHITE else (opponent, player)
        record: GameRecord = play_game(white, black)
        score = record.score_for(player_color)
        scores.append(score)
        plies.append(record.plies)
        terminations.append(record.termination)
        client.game_completed(
            identity, score, {"game_index": game_index, "plies": record.plies, "policy": policy.value}
        )

        if game_index == max_games:
            break
        # Rating gap is 0 for every variant. A Lichess bot shows one fixed rating to everyone, so a
        # gap built from our target Elo would add an effect real players never see. Variants can
        # change returning only through what happens in the games: result and length.
        features = GameFeatures(score, 0.0, record.plies, game_index)
        if rng.random() >= return_model.probability(features):
            break
        if game_index == 1:
            # Conversion event: sent once per identity, on the first return.
            client.played_again(identity, {"policy": policy.value})

    return SessionResult(
        identity, rating, policy.value, spec.engine, spec.elo, spec.setting, spec.clamped,
        len(scores), scores, plies, terminations,
    )


def sample_rating(rng: random.Random, ratings: list[int] | None) -> int:
    if ratings:
        return rng.choice(ratings)
    return int(min(max(rng.gauss(1500, 350), 600), 2700))


def _build_engines(settings, seed: int, mapping):
    """Real engines for a live run: Stockfish for fixed/adaptive, Maia-2 for humanlike and players."""
    import chess.engine

    from .players import Maia2Picker, StockfishPicker, load_maia2
    from .policies import opponent_for

    stockfish = chess.engine.SimpleEngine.popen_uci(settings.stockfish_path)
    maia_model, prepared = load_maia2()
    engine_rng = random.Random(seed + 1)

    def make_opponent(policy: Policy, rating: int):
        spec = opponent_for(policy, rating, settings.fixed_elo, mapping.blunder_rate_for)
        if spec.engine == "stockfish":
            return spec, StockfishPicker(stockfish, spec.setting, engine_rng)
        return spec, Maia2Picker(maia_model, prepared, int(spec.setting), rating, engine_rng)

    def make_player(rating: int, opponent_elo: int):
        return Maia2Picker(maia_model, prepared, rating, opponent_elo, engine_rng)

    return make_opponent, make_player, stockfish.quit


def main(argv: list[str] | None = None) -> int:
    from .config import Settings

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--players", type=int, default=30)
    parser.add_argument("--max-games", type=int, default=10)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--run-id", default=None)
    parser.add_argument("--return-model", default=None, help="JSON from the return-model fit")
    parser.add_argument("--ratings", default=None, help="JSON list of real Lichess ratings to sample from")
    parser.add_argument("--calibration", default=None, help="JSON from odyssey-calibrate (rating -> blunder rate)")
    parser.add_argument("--offline", action="store_true", help="don't contact Flagsmith")
    parser.add_argument("--smoke", action="store_true", help="allow the placeholder return model (wiring test)")
    parser.add_argument("--out", default="runs")
    args = parser.parse_args(argv)

    model = LogisticReturnModel.load(args.return_model) if args.return_model else PLACEHOLDER
    if model.is_placeholder and not args.smoke:
        print("No fitted return model given. Fit one from Lichess data, or pass --smoke for a wiring test.",
              file=sys.stderr)
        return 2
    ratings = json.loads(Path(args.ratings).read_text()) if args.ratings else None

    from .calibration import PLACEHOLDER as PLACEHOLDER_MAPPING
    from .calibration import BlunderMapping

    mapping = BlunderMapping.load(args.calibration) if args.calibration else PLACEHOLDER_MAPPING
    if mapping is PLACEHOLDER_MAPPING and not args.smoke:
        print("No Stockfish calibration given. Run odyssey-calibrate, or pass --smoke for a wiring test.",
              file=sys.stderr)
        return 2

    settings = Settings.from_env()
    run_id = args.run_id or uuid.uuid4().hex[:8]
    rng = random.Random(args.seed)
    client: ExperimentClient = (
        RecordingExperiment() if args.offline
        else FlagsmithExperiment(settings.environment_key, settings.api_url, settings.flag_name)
    )
    make_opponent, make_player, shutdown = _build_engines(settings, args.seed, mapping)

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / f"{run_id}.jsonl"
    try:
        with out_path.open("w", encoding="utf-8") as out:
            for i in range(args.players):
                result = run_session(
                    sim_identity(run_id, i), sample_rating(rng, ratings), client,
                    make_opponent, make_player, model, rng, args.max_games,
                )
                out.write(json.dumps(asdict(result) | {"placeholder_model": model.is_placeholder}) + "\n")
                out.flush()
                print(f"[{i + 1}/{args.players}] {result.policy:<9} rating={result.rating} games={result.games}")
    finally:
        client.close()
        shutdown()
    print(f"Wrote {out_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

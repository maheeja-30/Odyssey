"""Move pickers: Stockfish at a capped Elo, and Maia-2 playing like a human of a given rating."""
from __future__ import annotations

import random
from typing import Protocol

import chess
import chess.engine


class MovePicker(Protocol):
    def choose(self, board: chess.Board) -> chess.Move: ...


def stockfish_elo_range(engine: chess.engine.SimpleEngine) -> tuple[int, int]:
    """Read the UCI_Elo range from the engine itself rather than hard-coding a version's limits."""
    option = engine.options.get("UCI_Elo")
    if option is None or option.min is None or option.max is None:
        raise RuntimeError("This Stockfish build doesn't support UCI_Elo")
    return int(option.min), int(option.max)


class StockfishPicker:
    """A machine-like opponent: Stockfish's move, except a uniformly random legal move with
    probability `blunder_rate`.

    Stockfish's own UCI_Elo bottoms out at 1320, which still beats most Lichess players (see
    docs/PLAN.md, calibration). Random blunders make strength continuously adjustable, and they
    differ in kind from Maia-2's human-like mistakes.
    """

    def __init__(self, engine: chess.engine.SimpleEngine, blunder_rate: float, rng: random.Random,
                 think_time: float = 0.05):
        self._engine = engine
        self._blunder_rate = blunder_rate
        self._rng = rng
        self._limit = chess.engine.Limit(time=think_time)

    def choose(self, board: chess.Board) -> chess.Move:
        if self._rng.random() < self._blunder_rate:
            return self._rng.choice(list(board.legal_moves))
        # Full strength: the same engine process serves many games, so reset any strength limit.
        self._engine.configure({"UCI_LimitStrength": False})
        result = self._engine.play(board, self._limit)
        if result.move is None:
            raise RuntimeError("Stockfish returned no move")
        return result.move


class Maia2Picker:
    """Samples a move from Maia-2's human move distribution at the given ratings.

    Sampling (instead of always taking the top move) keeps the variety of real human play.
    """

    def __init__(self, model, prepared, elo_self: int, elo_oppo: int, rng: random.Random,
                 temperature: float = 1.0):
        from maia2 import inference  # optional dependency: pip install "odyssey[sim]"

        self._inference = inference
        self._model = model
        self._prepared = prepared
        self._elo_self = elo_self
        self._elo_oppo = elo_oppo
        self._rng = rng
        self._temperature = temperature

    def choose(self, board: chess.Board) -> chess.Move:
        move_probs, _ = self._inference.inference_each(
            self._model, self._prepared, board.fen(), self._elo_self, self._elo_oppo
        )
        legal = {m.uci() for m in board.legal_moves}
        candidates = [(uci, p) for uci, p in move_probs.items() if uci in legal and p > 0]
        if not candidates:
            return next(iter(board.legal_moves))
        return chess.Move.from_uci(sample_move(candidates, self._temperature, self._rng))


def sample_move(candidates: list[tuple[str, float]], temperature: float, rng: random.Random) -> str:
    """Sample from p^(1/T). T=1 is Maia's raw distribution, lower T is sharper, T=0 is the top move.

    Raw sampling adds occasional bad moves at every rating and flattens strength differences
    between ratings (see docs/PLAN.md). A lower temperature keeps variety while restoring them.
    """
    if temperature <= 0:
        return max(candidates, key=lambda c: c[1])[0]
    moves, probs = zip(*candidates)
    top = max(probs)
    weights = [(p / top) ** (1.0 / temperature) for p in probs]
    return rng.choices(moves, weights=weights, k=1)[0]


def load_maia2(model_type: str = "rapid", device: str = "auto"):
    """Download (first run) and load Maia-2. Returns (model, prepared)."""
    from maia2 import inference, model

    return model.from_pretrained(type=model_type, device=device), inference.prepare()

"""Whether a player starts another game: a logistic model fitted on real Lichess games.

Features only use things that exist both in the Lichess database and in simulated games:
result, rating gap, game length, and position in the session.
"""
from __future__ import annotations

import json
import math
from dataclasses import dataclass
from pathlib import Path

FEATURES = ("intercept", "won", "drew", "rating_gap_400", "log_plies", "games_before")


@dataclass(frozen=True)
class GameFeatures:
    score: float          # player's score: 1, 0.5 or 0
    rating_gap: float     # opponent rating minus player rating
    plies: int
    game_index: int       # 1 for the first game of the session

    def vector(self) -> list[float]:
        return [
            1.0,
            1.0 if self.score == 1.0 else 0.0,
            1.0 if self.score == 0.5 else 0.0,
            self.rating_gap / 400.0,
            math.log(max(self.plies, 1)),
            float(self.game_index - 1),
        ]


@dataclass(frozen=True)
class LogisticReturnModel:
    weights: tuple[float, ...]
    meta: dict

    @property
    def is_placeholder(self) -> bool:
        return bool(self.meta.get("placeholder"))

    def probability(self, features: GameFeatures) -> float:
        z = sum(w * x for w, x in zip(self.weights, features.vector()))
        return 1.0 / (1.0 + math.exp(-z))

    def save(self, path: str | Path) -> None:
        payload = {"features": FEATURES, "weights": list(self.weights), "meta": self.meta}
        Path(path).write_text(json.dumps(payload, indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: str | Path) -> "LogisticReturnModel":
        payload = json.loads(Path(path).read_text(encoding="utf-8"))
        if tuple(payload["features"]) != FEATURES:
            raise ValueError(f"Model features {payload['features']} don't match {FEATURES}")
        return cls(tuple(float(w) for w in payload["weights"]), payload.get("meta", {}))


# For wiring tests only: a constant 50% chance. Never use it for reported results.
PLACEHOLDER = LogisticReturnModel((0.0,) * len(FEATURES), {"placeholder": True})

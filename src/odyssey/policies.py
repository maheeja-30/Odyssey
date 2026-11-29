"""The three opponent policies behind the `opponent_policy` flag."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Callable


class Policy(str, Enum):
    FIXED = "fixed"          # control: machine-like, as strong as one fixed Lichess rating, for everyone
    ADAPTIVE = "adaptive"    # machine-like, as strong as the player's own Lichess rating
    HUMANLIKE = "humanlike"  # Maia-2 playing at the player's rating

    @classmethod
    def parse(cls, value: object, default: "Policy | None" = ...) -> "Policy | None":
        """Parse a flag value. Unknown values give `default` (the control unless told otherwise)."""
        if default is ...:
            default = cls.FIXED
        if value is None:
            return default
        try:
            return cls(str(value).strip().lower())
        except ValueError:
            return default


@dataclass(frozen=True)
class OpponentSpec:
    engine: str          # "stockfish" or "maia2"
    elo: int             # target strength on the Lichess rating scale
    setting: float       # Stockfish: blunder rate (0-1). Maia-2: the rating it plays at.
    clamped: bool        # True if the engine couldn't reach the target


BLUNDER_RANGE = (0.0, 0.9)
MAIA_RANGE = (800, 2600)


def clamp(value: float, low: float, high: float) -> tuple[float, bool]:
    clamped = min(max(value, low), high)
    return clamped, clamped != value


def opponent_for(
    policy: Policy,
    player_rating: int,
    fixed_rating: int,
    blunder_rate_for: Callable[[float], float],
) -> OpponentSpec:
    """Work out who the player faces under each policy.

    Targets are on the Lichess rating scale. `blunder_rate_for` comes from `odyssey-calibrate` and
    gives the Stockfish blunder rate that plays like a given Lichess rating.
    """
    if policy is Policy.HUMANLIKE:
        rating, clamped = clamp(player_rating, *MAIA_RANGE)
        return OpponentSpec("maia2", player_rating, int(rating), clamped)
    target = fixed_rating if policy is Policy.FIXED else player_rating
    rate, clamped = clamp(blunder_rate_for(target), *BLUNDER_RANGE)
    return OpponentSpec("stockfish", target, round(rate, 4), clamped)


def expected_score(player_rating: float, opponent_rating: float) -> float:
    """Elo expected score for the player, used in the manipulation check."""
    return 1.0 / (1.0 + 10 ** ((opponent_rating - player_rating) / 400.0))

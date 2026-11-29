"""Identities and traits sent to Flagsmith. Real usernames never leave this module unhashed."""
from __future__ import annotations

import hashlib
import hmac

RATING_BANDS = ((1200, "<1200"), (1600, "1200-1599"), (2000, "1600-1999"))


def rating_band(rating: int) -> str:
    for upper, label in RATING_BANDS:
        if rating < upper:
            return label
    return "2000+"


def lichess_identity(username: str, salt: str) -> str:
    """Stable, non-reversible identity for a Lichess player."""
    if not salt:
        raise ValueError("ODYSSEY_ID_SALT must be set before handling real players")
    digest = hmac.new(salt.encode(), username.lower().encode(), hashlib.sha256).hexdigest()
    return f"lichess-{digest[:20]}"


def sim_identity(run_id: str, index: int) -> str:
    return f"sim-{run_id}-{index:06d}"


def traits_for(rating: int, source: str, time_control: str = "rapid") -> dict[str, object]:
    return {
        "rating": rating,
        "rating_band": rating_band(rating),
        "source": source,
        "time_control": time_control,
    }

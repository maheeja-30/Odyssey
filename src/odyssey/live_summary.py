"""Summarise the live Lichess layers from the bot's own records (hashed identities only).

    uv run python -m odyssey.live_summary --out runs/live-summary.json
"""
from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

ARMS = ("fixed", "adaptive", "humanlike")


def summarise(games: list[dict], sessions: dict) -> dict:
    out = {}
    for source in ("bot", "human"):
        rows = [g for g in games if g["source"] == source]
        by_arm = defaultdict(list)
        for g in rows:
            by_arm[g["policy"]].append(g)
        arms = {}
        for arm in ARMS:
            gs = by_arm.get(arm, [])
            players = sorted({g["identity"] for g in gs})
            arms[arm] = {
                "games": len(gs),
                "players": len(players),
                # Opponent's average score: 0.5 means even games (the manipulation check).
                "opponent_avg_score": round(sum(g["score"] for g in gs) / len(gs), 3) if gs else None,
                "came_back": sum(1 for p in players if sessions.get(p, {}).get("returned")),
            }
        players = sorted({g["identity"] for g in rows})
        out[source] = {
            "games": len(rows),
            "players": len(players),
            "came_back": sum(1 for p in players if sessions.get(p, {}).get("returned")),
            "by_arm": arms,
        }
    return out


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", default="data")
    parser.add_argument("--out", default=None)
    args = parser.parse_args(argv)
    data = Path(args.data)
    games = [json.loads(l) for l in (data / "lichess_games.jsonl").read_text(encoding="utf-8").splitlines() if l.strip()]
    sessions = json.loads((data / "lichess_sessions.json").read_text(encoding="utf-8"))
    s = summarise(games, sessions)
    text = json.dumps(s, indent=2)
    print(text)
    if args.out:
        Path(args.out).write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

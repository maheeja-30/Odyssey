"""Fit the "plays again" return model from a Lichess PGN stream.

Reads a zstd-compressed Lichess database export from stdin, so nothing large touches disk:

    curl -s -r 0-1499999999 https://database.lichess.org/standard/lichess_db_standard_rated_2026-10.pgn.zst \
      | uv run python -m odyssey.fit_return --source "2026-10, first 1.5 GB" --out data

What counts as "played again": the same player starts another rated game (any speed) within
SESSION_GAP_SECONDS of this game's estimated end. The game's end is its start plus the clock
time both players used. Rows are rapid games between humans (no BOT title, not abandoned),
which matches the rapid Maia-2 model used for simulated players.

Usernames are only held in memory, as integer ids. They're never written out.
"""
from __future__ import annotations

import argparse
import io
import json
import re
import sys
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable, Iterator

import numpy as np

from .returnmodel import FEATURES, LogisticReturnModel

SESSION_GAP_SECONDS = 600
CENSOR_SECONDS = 2 * 3600       # drop games near the end of the window: their "next game" may be cut off
HEADER = re.compile(r'^\[(\w+) "(.*)"\]$')
CLOCK = re.compile(r"%clk (\d+):(\d{2}):(\d{2})")


@dataclass(frozen=True)
class Game:
    white: str
    black: str
    white_elo: int
    black_elo: int
    result: str
    start: float          # unix seconds
    duration: float       # seconds of clock time used by both players
    plies: int
    speed: str            # "rapid", "blitz", ...
    usable: bool          # human vs human, not abandoned, has clocks


def iter_games(lines: Iterable[str]) -> Iterator[Game]:
    headers: dict[str, str] = {}
    for raw in lines:
        line = raw.strip()
        if not line:
            continue
        match = HEADER.match(line)
        if match:
            headers[match.group(1)] = match.group(2)
            continue
        # Movetext: one line per game in Lichess exports.
        game = _build(headers, line)
        headers = {}
        if game is not None:
            yield game


def _build(h: dict[str, str], movetext: str) -> Game | None:
    try:
        start = datetime.strptime(f'{h["UTCDate"]} {h["UTCTime"]}', "%Y.%m.%d %H:%M:%S")
        start_ts = start.replace(tzinfo=timezone.utc).timestamp()
        white_elo, black_elo = int(h["WhiteElo"]), int(h["BlackElo"])
        white, black, result, event = h["White"], h["Black"], h["Result"], h["Event"]
    except (KeyError, ValueError):
        return None
    speed = next((s for s in ("rapid", "blitz", "bullet", "classical", "correspondence")
                  if s in event.lower()), "other")
    clocks = [int(a) * 3600 + int(b) * 60 + int(c) for a, b, c in CLOCK.findall(movetext)]
    plies = len(clocks)
    base, inc = _time_control(h.get("TimeControl", "-"))
    is_bot = "BOT" in (h.get("WhiteTitle", ""), h.get("BlackTitle", ""))
    usable = (not is_bot and h.get("Termination") != "Abandoned" and base is not None and plies >= 2
              and result in ("1-0", "0-1", "1/2-1/2") and "Rated" in event)
    duration = 0.0
    if base is not None and plies >= 2:
        last_white = clocks[-1] if plies % 2 == 1 else clocks[-2]
        last_black = clocks[-1] if plies % 2 == 0 else clocks[-2]
        duration = max(0.0, 2 * base - last_white - last_black + inc * plies)
    return Game(white, black, white_elo, black_elo, result, start_ts, duration, plies, speed, usable)


def _time_control(tc: str) -> tuple[int | None, int]:
    if "+" not in tc:
        return None, 0
    base, inc = tc.split("+", 1)
    return int(base), int(inc)


@dataclass
class Rows:
    x: np.ndarray        # features, shape (n, len(FEATURES))
    y: np.ndarray        # 1 if the player started another game within the session gap
    start: np.ndarray    # game start, for the time-based train/test split


def build_rows(games: Iterable[Game], speed: str = "rapid") -> tuple[Rows, list[int]]:
    """Turn games into one row per (game, player). Returns the rows and the players' ratings."""
    ids: dict[str, int] = {}
    # Per player: list of (start, end, is_target_row, score, gap, plies)
    timeline: dict[int, list[tuple]] = {}
    first_start = last_start = None
    ratings: dict[int, int] = {}

    for g in games:
        if not g.usable:
            # Unusable games still count as "playing again" for the player before them.
            for name in (g.white, g.black):
                pid = ids.setdefault(name, len(ids))
                timeline.setdefault(pid, []).append((g.start, g.start + g.duration, False, 0, 0, 0))
            continue
        first_start = g.start if first_start is None else min(first_start, g.start)
        last_start = g.start if last_start is None else max(last_start, g.start)
        target = g.speed == speed
        for name, elo, opp_elo, white_side in ((g.white, g.white_elo, g.black_elo, True),
                                               (g.black, g.black_elo, g.white_elo, False)):
            pid = ids.setdefault(name, len(ids))
            score = 0.5 if g.result == "1/2-1/2" else float((g.result == "1-0") == white_side)
            timeline.setdefault(pid, []).append(
                (g.start, g.start + g.duration, target, score, opp_elo - elo, g.plies))
            if target:
                ratings.setdefault(pid, elo)

    if first_start is None:
        raise ValueError("No usable games found in the stream")
    censor_after = last_start - CENSOR_SECONDS

    xs, ys, starts = [], [], []
    for events in timeline.values():
        events.sort(key=lambda e: e[0])
        session_index = 1
        for i, (start, end, target, score, gap, plies) in enumerate(events):
            if i > 0:
                prev_end = events[i - 1][1]
                session_index = session_index + 1 if 0 <= start - prev_end <= SESSION_GAP_SECONDS else 1
            if not target or start > censor_after:
                continue
            nxt = events[i + 1][0] if i + 1 < len(events) else None
            played_again = nxt is not None and nxt - end <= SESSION_GAP_SECONDS
            xs.append([1.0, float(score == 1.0), float(score == 0.5), gap / 400.0,
                       float(np.log(max(plies, 1))), float(session_index - 1)])
            ys.append(1.0 if played_again else 0.0)
            starts.append(start)

    if not ys:
        raise ValueError(
            f"No {speed} rows left after censoring the last {CENSOR_SECONDS // 3600}h of the window. "
            "Use a larger slice of the archive.")
    rows = Rows(np.asarray(xs, dtype=float), np.asarray(ys, dtype=float), np.asarray(starts, dtype=float))
    return rows, list(ratings.values())


def fit_logistic(x: np.ndarray, y: np.ndarray, ridge: float = 1e-4, iterations: int = 50) -> np.ndarray:
    """Newton/IRLS logistic regression with a tiny ridge penalty (not applied to the intercept)."""
    w = np.zeros(x.shape[1])
    penalty = np.full(x.shape[1], ridge)
    penalty[0] = 0.0
    for _ in range(iterations):
        p = 1.0 / (1.0 + np.exp(-(x @ w)))
        grad = x.T @ (p - y) / len(y) + penalty * w
        hess = (x * (p * (1 - p))[:, None]).T @ x / len(y) + np.diag(penalty)
        step = np.linalg.solve(hess, grad)
        w -= step
        if np.max(np.abs(step)) < 1e-8:
            break
    return w


def evaluate(w: np.ndarray, x: np.ndarray, y: np.ndarray) -> dict:
    p = np.clip(1.0 / (1.0 + np.exp(-(x @ w))), 1e-9, 1 - 1e-9)
    base = float(y.mean())
    log_loss = float(-np.mean(y * np.log(p) + (1 - y) * np.log(1 - p)))
    base_loss = float(-(base * np.log(base) + (1 - base) * np.log(1 - base)))
    # AUC via ranks (Mann-Whitney)
    order = np.argsort(p)
    ranks = np.empty(len(p))
    ranks[order] = np.arange(1, len(p) + 1)
    pos = y == 1
    n_pos, n_neg = int(pos.sum()), int((~pos).sum())
    auc = float((ranks[pos].sum() - n_pos * (n_pos + 1) / 2) / (n_pos * n_neg)) if n_pos and n_neg else float("nan")
    deciles = np.quantile(p, np.linspace(0, 1, 11))
    calibration = []
    for lo, hi in zip(deciles[:-1], deciles[1:]):
        mask = (p >= lo) & (p <= hi)
        if mask.any():
            calibration.append({"predicted": round(float(p[mask].mean()), 4),
                                "observed": round(float(y[mask].mean()), 4), "n": int(mask.sum())})
    return {"n": int(len(y)), "base_rate": round(base, 4), "log_loss": round(log_loss, 5),
            "log_loss_constant_model": round(base_loss, 5), "auc": round(auc, 4), "calibration": calibration}


def main(argv: list[str] | None = None) -> int:
    import zstandard

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--source", required=True, help="describe the data, e.g. '2026-10, first 1.5 GB'")
    parser.add_argument("--out", default="data")
    parser.add_argument("--train-share", type=float, default=0.7, help="earliest share of time used for fitting")
    parser.add_argument("--plain", action="store_true", help="stdin is uncompressed PGN (for tests)")
    parser.add_argument("--url", help="stream this .pgn.zst with curl instead of reading stdin")
    parser.add_argument("--bytes", type=int, default=None, help="with --url: only the first N bytes")
    args = parser.parse_args(argv)

    curl = None
    if args.url:
        # Let curl handle TLS (it uses the system's certificate store) and read its output through
        # a native pipe in large chunks. Piping through some shells on Windows is very slow.
        import subprocess

        command = ["curl", "-sS", "-A", "odyssey-research/0.1"]
        if args.bytes:
            command += ["-r", f"0-{args.bytes - 1}"]
        curl = subprocess.Popen(command + [args.url], stdout=subprocess.PIPE, bufsize=1 << 20)
        source = curl.stdout
    else:
        source = sys.stdin.buffer

    if args.plain:
        text = io.TextIOWrapper(source, encoding="utf-8", errors="replace")
    else:
        reader = zstandard.ZstdDecompressor().stream_reader(source, read_size=1 << 20, read_across_frames=True)
        text = io.TextIOWrapper(reader, encoding="utf-8", errors="replace")

    counted = {"games": 0}

    def tolerant(lines):
        # A byte-range download ends mid-frame; stop cleanly at the truncation.
        try:
            for line in lines:
                yield line
        except zstandard.ZstdError:
            print("Stream ended (truncated archive, expected for a partial download).", file=sys.stderr)

    def counting(games):
        for g in games:
            counted["games"] += 1
            if counted["games"] % 250_000 == 0:
                print(f"  parsed {counted['games']:,} games", file=sys.stderr, flush=True)
            yield g

    rows, ratings = build_rows(counting(iter_games(tolerant(text))))
    if curl is not None:
        curl.wait()
    cut =np.quantile(rows.start, args.train_share)
    train, test = rows.start <= cut, rows.start > cut
    w = fit_logistic(rows.x[train], rows.y[train])
    meta = {
        "source": f"Lichess open database ({args.source})",
        "rows": "rated rapid games between humans, one row per player",
        "label": f"another game started within {SESSION_GAP_SECONDS}s of this game's estimated end",
        "games_parsed": counted["games"],
        "train": evaluate(w, rows.x[train], rows.y[train]),
        "test_later_in_time": evaluate(w, rows.x[test], rows.y[test]),
        "weights": dict(zip(FEATURES, (round(float(v), 5) for v in w))),
    }
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    LogisticReturnModel(tuple(float(v) for v in w), meta).save(out / "return_model.json")
    (out / "ratings.json").write_text(json.dumps(ratings))
    print(json.dumps({k: v for k, v in meta.items() if k not in ("train",)}, indent=2))
    print(f"Saved {out / 'return_model.json'} and {len(ratings):,} player ratings to {out / 'ratings.json'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

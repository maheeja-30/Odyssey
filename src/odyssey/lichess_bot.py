"""OdysseyBot: a Lichess bot whose playing style is chosen per opponent by a Flagsmith experiment.

Layers 2 and 3 of the study (see docs/PLAN.md):
- opponents that are BOT accounts report to the `lichess-bots` Flagsmith environment
- human opponents report to the `lichess-humans` environment

Rules it enforces: casual games only, standard chess, blitz/rapid/classical, at most
MAX_GAMES at once. Usernames are hashed (identity.lichess_identity) before reaching Flagsmith.

    uv run --env-file .env odyssey-bot                # play
    uv run --env-file .env odyssey-bot --dry-run      # play, but record events locally only
    uv run --env-file .env odyssey-bot --seek-bots    # also challenge online bots when idle
    uv run --env-file .env odyssey-bot --upgrade      # one-time, irreversible BOT upgrade
"""
from __future__ import annotations

import argparse
import json
import logging
import os
import random
import threading
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Iterator

import chess

from .flags import ExperimentClient, FlagsmithExperiment, RecordingExperiment
from .identity import lichess_identity, traits_for
from .policies import OpponentSpec, Policy, opponent_for

API = "https://lichess.org"
ACCEPTED_SPEEDS = {"blitz", "rapid", "classical"}
MAX_GAMES = 2
SESSION_GAP_SECONDS = 600   # same definition as the return model
GREETING = ("Hi {name}! I'm a research bot for a Flagsmith experiment: casual games only, and my "
            "playing style may differ between players. Usernames are hashed. Good luck!")

log = logging.getLogger("odyssey.bot")


# --------------------------------------------------------------------------- decisions (pure)

def decline_reason(challenge: dict[str, Any], active_games: int, own_id: str) -> str | None:
    """None to accept, otherwise one of Lichess's decline reasons."""
    if challenge.get("challenger", {}).get("id", "").lower() == own_id.lower():
        return None  # our own outgoing challenge, not ours to judge
    if challenge.get("variant", {}).get("key") != "standard":
        return "standard"
    if challenge.get("rated"):
        return "casual"
    speed = challenge.get("speed")
    if speed in ("ultraBullet", "bullet"):
        return "tooFast"
    if speed not in ACCEPTED_SPEEDS:
        return "timeControl"
    if active_games >= MAX_GAMES:
        return "later"
    return None


@dataclass
class PlayerRecord:
    last_end: float | None = None
    games: int = 0
    returned: bool = False


@dataclass
class SessionTracker:
    """Who came back. Keyed by hashed identity only. Persisted so a restart keeps sessions."""
    path: Path | None = None
    players: dict[str, PlayerRecord] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path) -> "SessionTracker":
        tracker = cls(path)
        if path.exists():
            raw = json.loads(path.read_text(encoding="utf-8"))
            tracker.players = {k: PlayerRecord(**v) for k, v in raw.items()}
        return tracker

    def game_started(self, identity: str, now: float) -> bool:
        """Record a game start. True if this is the identity's first return within a session."""
        rec = self.players.setdefault(identity, PlayerRecord())
        came_back = (rec.last_end is not None and not rec.returned
                     and now - rec.last_end <= SESSION_GAP_SECONDS)
        if came_back:
            rec.returned = True
        rec.games += 1
        self._save()
        return came_back

    def game_finished(self, identity: str, now: float) -> None:
        self.players.setdefault(identity, PlayerRecord()).last_end = now
        self._save()

    def _save(self) -> None:
        if self.path:
            self.path.write_text(json.dumps({k: vars(v) for k, v in self.players.items()}), encoding="utf-8")


def score_for(state: dict[str, Any], opponent_is_white: bool) -> float | None:
    """The opponent's score from a finished game state, or None if the game didn't really happen."""
    status = state.get("status")
    if status in ("aborted", "noStart", "created", "started"):
        return None
    winner = state.get("winner")
    if winner is None:
        return 0.5
    return 1.0 if (winner == "white") == opponent_is_white else 0.0


# --------------------------------------------------------------------------- Lichess client

class Lichess:
    def __init__(self, token: str):
        import requests

        self._s = requests.Session()
        self._s.headers.update({"Authorization": f"Bearer {token}", "User-Agent": "OdysseyBot/0.1"})

    def stream(self, path: str) -> Iterator[dict[str, Any]]:
        with self._s.get(API + path, stream=True, timeout=(10, None)) as r:
            r.raise_for_status()
            for line in r.iter_lines():
                if line:
                    yield json.loads(line)

    def post(self, path: str, **kwargs) -> Any:
        r = self._s.post(API + path, timeout=15, **kwargs)
        r.raise_for_status()
        return r.json() if r.content else None

    def get(self, path: str) -> Any:
        r = self._s.get(API + path, timeout=15)
        r.raise_for_status()
        return r.json()


# --------------------------------------------------------------------------- the bot

class OdysseyBot:
    def __init__(self, lichess: Lichess, experiments: dict[str, ExperimentClient],
                 make_mover: Callable[[OpponentSpec, int], Any], blunder_rate_for: Callable[[float], float],
                 fixed_rating: int, id_salt: str, sessions: SessionTracker, results_path: Path):
        self.li = lichess
        self.experiments = experiments          # "bot" / "human" -> client
        self.make_mover = make_mover
        self.blunder_rate_for = blunder_rate_for
        self.fixed_rating = fixed_rating
        self.salt = id_salt
        self.sessions = sessions
        self.results_path = results_path
        self.me = lichess.get("/api/account")["id"]
        self.active: set[str] = set()
        self.lock = threading.Lock()

    def run(self, seek_bots: bool = False) -> None:
        if seek_bots:
            threading.Thread(target=self._seek_loop, daemon=True).start()
        log.info("OdysseyBot online as %s", self.me)
        while True:
            try:
                for event in self.li.stream("/api/stream/event"):
                    self._on_event(event)
            except Exception as exc:  # network blips: reconnect
                log.warning("event stream dropped (%s); reconnecting in 5s", exc)
                time.sleep(5)

    def _on_event(self, event: dict[str, Any]) -> None:
        kind = event.get("type")
        if kind == "challenge":
            ch = event["challenge"]
            with self.lock:
                reason = decline_reason(ch, len(self.active), self.me)
            if ch.get("challenger", {}).get("id", "").lower() == self.me.lower():
                return
            if reason:
                self.li.post(f"/api/challenge/{ch['id']}/decline", data={"reason": reason})
                log.info("declined %s from %s (%s)", ch["id"], ch["challenger"]["name"], reason)
            else:
                self.li.post(f"/api/challenge/{ch['id']}/accept")
                log.info("accepted %s from %s%s", ch["id"], ch["challenger"]["name"],
                         " (rematch)" if ch.get("rematchOf") else "")
        elif kind == "gameStart":
            game_id = event["game"]["gameId"]
            with self.lock:
                if game_id in self.active:
                    return
                self.active.add(game_id)
            threading.Thread(target=self._play, args=(game_id,), daemon=True).start()

    def _play(self, game_id: str) -> None:
        try:
            self._play_inner(game_id)
        except Exception:
            log.exception("game %s crashed", game_id)
        finally:
            with self.lock:
                self.active.discard(game_id)

    def _play_inner(self, game_id: str) -> None:
        stream = self.li.stream(f"/api/bot/game/stream/{game_id}")
        full = next(stream)
        if full.get("type") != "gameFull" or full.get("rated"):
            log.info("game %s is rated or unexpected; resigning to stay casual-only", game_id)
            self.li.post(f"/api/bot/game/{game_id}/resign")
            return
        we_are_white = full["white"].get("id", "").lower() == self.me.lower()
        opp = full["black"] if we_are_white else full["white"]
        name, rating = opp.get("name", "?"), int(opp.get("rating") or 1500)
        source = "bot" if opp.get("title") == "BOT" else "human"
        identity = lichess_identity(opp.get("id", name), self.salt)
        client = self.experiments[source]

        policy = client.assign(identity, traits_for(rating, source=f"lichess-{source}", time_control=full.get("speed", "")))
        spec = opponent_for(policy, rating, self.fixed_rating, self.blunder_rate_for)
        mover = self.make_mover(spec, rating)
        if self.sessions.game_started(identity, time.time()):
            client.played_again(identity, {"policy": policy.value, "source": source})
        log.info("game %s vs %s (%s, %d): %s", game_id, name, source, rating, policy.value)
        if source == "human":
            try:
                self.li.post(f"/api/bot/game/{game_id}/chat", data={"room": "player", "text": GREETING.format(name=name)})
            except Exception:
                pass

        state = full["state"]
        while True:
            if state.get("type") == "gameState" or "moves" in state:
                if state.get("status", "started") != "started":
                    break
                board = chess.Board()
                for uci in state.get("moves", "").split():
                    board.push_uci(uci)
                if not board.is_game_over() and (board.turn == chess.WHITE) == we_are_white:
                    move = mover.choose(board)
                    self.li.post(f"/api/bot/game/{game_id}/move/{move.uci()}")
            try:
                state = next(stream)
            except StopIteration:
                break

        score = score_for(state, opponent_is_white=not we_are_white)
        self.sessions.game_finished(identity, time.time())
        if score is not None:
            plies = len(state.get("moves", "").split())
            client.game_completed(identity, score, {"policy": policy.value, "plies": plies, "source": source})
            with self.results_path.open("a", encoding="utf-8") as out:
                out.write(json.dumps({"identity": identity, "source": source, "rating": rating, "policy": policy.value,
                                      "opponent_setting": spec.setting, "clamped": spec.clamped,
                                      "score": score, "plies": plies, "status": state.get("status"),
                                      "ended_at": time.time()}) + "\n")
        log.info("game %s over: %s, opponent scored %s", game_id, state.get("status"), score)

    def _seek_loop(self) -> None:
        """Layer 2: when idle, challenge an online bot to a casual 5+3 game."""
        while True:
            time.sleep(90)
            with self.lock:
                if self.active:
                    continue
            try:
                bots = [b for b in self._online_bots() if b["id"] != self.me.lower()]
                if not bots:
                    continue
                target = random.choice(bots)
                self.li.post(f"/api/challenge/{target['username']}",
                             data={"rated": "false", "clock.limit": 300, "clock.increment": 3, "variant": "standard"})
                log.info("challenged bot %s", target["username"])
            except Exception as exc:
                log.warning("seek failed: %s", exc)

    def _online_bots(self) -> list[dict[str, Any]]:
        import requests

        r = requests.get(API + "/api/bot/online?nb=100", timeout=15, headers={"User-Agent": "OdysseyBot/0.1"})
        r.raise_for_status()
        return [json.loads(line) for line in r.text.splitlines() if line.strip()]


# --------------------------------------------------------------------------- entry point

def main(argv: list[str] | None = None) -> int:
    from .calibration import BlunderMapping
    from .config import Settings

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--calibration", default="data/live_mapping.json",
                        help="rating -> blunder rate rule (see docs/PREREGISTRATION.md, known limits)")
    parser.add_argument("--dry-run", action="store_true", help="record events locally, don't send to Flagsmith")
    parser.add_argument("--seek-bots", action="store_true", help="challenge online bots when idle (Layer 2)")
    parser.add_argument("--upgrade", action="store_true", help="upgrade this account to a BOT (irreversible)")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(message)s", datefmt="%H:%M:%S")

    token = os.environ.get("LICHESS_BOT_TOKEN", "")
    if not token:
        print("LICHESS_BOT_TOKEN is not set in .env")
        return 2
    li = Lichess(token)

    if args.upgrade:
        account = li.get("/api/account")
        print(f"Account: {account['username']}, games played: {account.get('count', {}).get('all')}, "
              f"title: {account.get('title')}")
        if input("This is irreversible. Type UPGRADE to make it a BOT account: ").strip() != "UPGRADE":
            print("Not upgraded.")
            return 1
        li.post("/api/bot/account/upgrade")
        print("Upgraded. Title is now:", li.get("/api/account").get("title"))
        return 0

    settings = Settings.from_env()
    mapping = BlunderMapping.load(args.calibration)
    if args.dry_run:
        experiments: dict[str, ExperimentClient] = {"bot": RecordingExperiment(), "human": RecordingExperiment()}
    else:
        keys = {"bot": os.environ.get("FLAGSMITH_KEY_LICHESS_BOTS", ""),
                "human": os.environ.get("FLAGSMITH_KEY_LICHESS_HUMANS", "")}
        missing = [k for k, v in keys.items() if not v]
        if missing:
            print("Set FLAGSMITH_KEY_LICHESS_BOTS and FLAGSMITH_KEY_LICHESS_HUMANS in .env, or use --dry-run")
            return 2
        experiments = {k: FlagsmithExperiment(v, settings.api_url, settings.flag_name) for k, v in keys.items()}

    import chess.engine

    from .players import Maia2Picker, StockfishPicker, load_maia2

    maia_model, prepared = load_maia2()
    rng = random.Random()
    engine_lock = threading.Lock()

    class LockedMover:
        """Serialise engine use across the (at most MAX_GAMES) game threads."""

        def __init__(self, inner):
            self.inner = inner

        def choose(self, board):
            with engine_lock:
                return self.inner.choose(board)

    stockfish = chess.engine.SimpleEngine.popen_uci(settings.stockfish_path)

    def make_mover(spec: OpponentSpec, opponent_rating: int):
        if spec.engine == "stockfish":
            return LockedMover(StockfishPicker(stockfish, spec.setting, rng))
        return LockedMover(Maia2Picker(maia_model, prepared, int(spec.setting), opponent_rating, rng))

    data = Path("data")
    data.mkdir(exist_ok=True)
    bot = OdysseyBot(li, experiments, make_mover, mapping.blunder_rate_for, settings.fixed_elo,
                     settings.id_salt, SessionTracker.load(data / "lichess_sessions.json"),
                     data / "lichess_games.jsonl")
    try:
        bot.run(seek_bots=args.seek_bots)
    finally:
        for client in experiments.values():
            client.close()
        stockfish.quit()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

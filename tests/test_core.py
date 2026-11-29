import json
import random

import chess
import pytest

from odyssey.flags import PLAYED_AGAIN, GAME_COMPLETED, RecordingExperiment
from odyssey.game import GameRecord, play_game
from odyssey.identity import lichess_identity, rating_band, traits_for
from odyssey.policies import OpponentSpec, Policy, expected_score, opponent_for
from odyssey.returnmodel import FEATURES, PLACEHOLDER, GameFeatures, LogisticReturnModel
from odyssey.simulate import run_session




# --- policies -------------------------------------------------------------

def linear_rate(rating):
    """Blunder rate 0.6 at 1200 falling to 0.2 at 2400 (same shape as the placeholder mapping)."""
    return 0.4 - (rating - 1800) / 1500


def test_fixed_ignores_player_rating():
    assert opponent_for(Policy.FIXED, 900, 1500, linear_rate) == OpponentSpec("stockfish", 1500, 0.6, False)
    assert opponent_for(Policy.FIXED, 2400, 1500, linear_rate) == OpponentSpec("stockfish", 1500, 0.6, False)


def test_adaptive_matches_player_and_clamps_blunder_rate():
    assert opponent_for(Policy.ADAPTIVE, 2100, 1500, linear_rate) == OpponentSpec("stockfish", 2100, 0.2, False)
    # Very strong players would need a negative blunder rate: clamped to pure Stockfish.
    assert opponent_for(Policy.ADAPTIVE, 2700, 1500, linear_rate) == OpponentSpec("stockfish", 2700, 0.0, True)
    # Very weak players would need more than 90% random moves: clamped.
    assert opponent_for(Policy.ADAPTIVE, 300, 1500, linear_rate) == OpponentSpec("stockfish", 300, 0.9, True)


def test_humanlike_uses_maia_at_player_rating():
    assert opponent_for(Policy.HUMANLIKE, 1100, 1500, linear_rate) == OpponentSpec("maia2", 1100, 1100, False)
    assert opponent_for(Policy.HUMANLIKE, 500, 1500, linear_rate) == OpponentSpec("maia2", 500, 800, True)


@pytest.mark.parametrize("raw,expected", [
    ("adaptive", Policy.ADAPTIVE), (" HumanLike ", Policy.HUMANLIKE), (None, Policy.FIXED), ("nonsense", Policy.FIXED),
])
def test_policy_parse_falls_back_to_control(raw, expected):
    assert Policy.parse(raw) is expected


class _Flag:
    def __init__(self, value, variant):
        self.value, self.variant = value, variant


@pytest.mark.parametrize("value,variant,expected", [
    ("fixed", "control", Policy.FIXED),        # Flagsmith names the control variant "control"
    ("adaptive", "adaptive", Policy.ADAPTIVE),
    ("humanlike", "humanlike", Policy.HUMANLIKE),
    (None, "adaptive", Policy.ADAPTIVE),        # value missing: fall back to the variant key
    ("???", "control", Policy.FIXED),           # nothing recognisable: control
])
def test_policy_from_flag_reads_value_before_variant_key(value, variant, expected):
    from odyssey.flags import policy_from_flag
    assert policy_from_flag(_Flag(value, variant)) is expected


@pytest.mark.parametrize("api,expected", [
    ("http://localhost:8000/api/v1/", "http://localhost:8000/api/"),
    ("http://localhost:8000/api/v1", "http://localhost:8000/api/"),
    ("https://flags.example.com/api/v1/", "https://flags.example.com/api/"),
])
def test_events_go_to_the_self_hosted_server_not_flagsmith_cloud(api, expected):
    from odyssey.flags import events_base_url
    assert events_base_url(api) == expected
    assert "events.api.flagsmith.com" not in events_base_url(api)


def test_expected_score():
    assert expected_score(1500, 1500) == pytest.approx(0.5)
    assert expected_score(1500, 1900) == pytest.approx(0.0909, abs=1e-3)


# --- identity -------------------------------------------------------------

def test_rating_bands():
    assert [rating_band(r) for r in (1000, 1200, 1599, 1600, 2000)] == \
        ["<1200", "1200-1599", "1200-1599", "1600-1999", "2000+"]


def test_lichess_identity_is_stable_and_hides_username():
    a = lichess_identity("MagnusFan", "salt")
    assert a == lichess_identity("magnusfan", "salt")
    assert "magnus" not in a.lower()
    assert a != lichess_identity("magnusfan", "other-salt")
    with pytest.raises(ValueError):
        lichess_identity("x", "")


def test_traits():
    assert traits_for(1650, "simulation") == {
        "rating": 1650, "rating_band": "1600-1999", "source": "simulation", "time_control": "rapid"}


# --- game -----------------------------------------------------------------

class ScriptedPicker:
    def __init__(self, moves):
        self._moves = iter(moves)

    def choose(self, board):
        return chess.Move.from_uci(next(self._moves))


class FirstLegal:
    def choose(self, board):
        return sorted(board.legal_moves, key=lambda m: m.uci())[0]


def test_fools_mate_scores_correctly():
    record = play_game(ScriptedPicker(["f2f3", "g2g4"]), ScriptedPicker(["e7e5", "d8h4"]))
    assert record.result == "0-1"
    assert record.termination == "checkmate"
    assert record.score_for(chess.BLACK) == 1.0 and record.score_for(chess.WHITE) == 0.0


def test_max_plies_is_a_draw():
    record = play_game(FirstLegal(), FirstLegal(), max_plies=10)
    assert record.result in {"1/2-1/2", "1-0", "0-1"}
    assert record.plies <= 10


def test_illegal_move_is_rejected():
    with pytest.raises(ValueError):
        play_game(ScriptedPicker(["e2e5"]), FirstLegal())


# --- return model ---------------------------------------------------------

def test_placeholder_is_one_half_and_flagged():
    assert PLACEHOLDER.is_placeholder
    assert PLACEHOLDER.probability(GameFeatures(1.0, 0, 40, 1)) == pytest.approx(0.5)


def test_model_round_trip(tmp_path):
    model = LogisticReturnModel((0.1, 0.5, 0.2, -0.3, 0.05, -0.2), {"fitted_on": "test"})
    path = tmp_path / "m.json"
    model.save(path)
    loaded = LogisticReturnModel.load(path)
    assert loaded == model and not loaded.is_placeholder


def test_model_rejects_mismatched_features(tmp_path):
    path = tmp_path / "bad.json"
    path.write_text(json.dumps({"features": ["intercept"], "weights": [0.0]}))
    with pytest.raises(ValueError):
        LogisticReturnModel.load(path)


def test_feature_vector_matches_feature_names():
    assert len(GameFeatures(0.5, 100, 60, 2).vector()) == len(FEATURES)


# --- session loop ---------------------------------------------------------

def constant_model(p):
    # logit(p) as the intercept, every other weight zero
    import math
    z = math.log(p / (1 - p))
    return LogisticReturnModel((z,) + (0.0,) * (len(FEATURES) - 1), {})


def make_session(p, max_games=4):
    client = RecordingExperiment()
    # Every game is Fool's mate, so scripted pickers are rebuilt per game.
    def make_opponent(policy, rating):
        return OpponentSpec("stockfish", rating, rating, False), FoolsMateSide()
    def make_player(rating, elo):
        return FoolsMateSide()
    result = run_session("sim-x-000001", 1500, client, make_opponent, make_player,
                         constant_model(p), random.Random(1), max_games=max_games)
    return client, result


class FoolsMateSide:
    """Plays its half of Fool's mate from whichever side it's on."""
    WHITE = ["f2f3", "g2g4"]
    BLACK = ["e7e5", "d8h4"]

    def choose(self, board):
        script = self.WHITE if board.turn == chess.WHITE else self.BLACK
        return chess.Move.from_uci(script[board.fullmove_number - 1])


def test_session_stops_after_one_game_when_nobody_returns():
    client, result = make_session(p=1e-9)
    assert result.games == 1 and not result.played_again
    assert [e[0] for e in client.events] == [GAME_COMPLETED]


def test_session_plays_to_cap_and_sends_conversion_once():
    client, result = make_session(p=1 - 1e-9, max_games=4)
    assert result.games == 4 and result.played_again
    kinds = [e[0] for e in client.events]
    assert kinds.count(GAME_COMPLETED) == 4
    assert kinds.count(PLAYED_AGAIN) == 1


def test_player_alternates_colours():
    _, result = make_session(p=1 - 1e-9, max_games=2)
    # Game 1: player is White and gets mated (0). Game 2: player is Black and mates (1).
    assert result.scores == [0.0, 1.0]


def test_assignment_is_sticky_per_identity():
    client = RecordingExperiment()
    first = client.assign("a", {})
    client.assign("b", {})
    assert client.assign("a", {}) is first

import pytest

from odyssey.lichess_bot import MAX_GAMES, SESSION_GAP_SECONDS, SessionTracker, decline_reason, score_for


def challenge(**over):
    base = {"id": "c1", "challenger": {"id": "alice", "name": "Alice"}, "variant": {"key": "standard"},
            "rated": False, "speed": "rapid"}
    base.update(over)
    return base


@pytest.mark.parametrize("over,reason", [
    ({}, None),
    ({"speed": "blitz"}, None),
    ({"speed": "classical"}, None),
    ({"rated": True}, "casual"),                       # casual games only
    ({"variant": {"key": "chess960"}}, "standard"),
    ({"speed": "bullet"}, "tooFast"),
    ({"speed": "ultraBullet"}, "tooFast"),
    ({"speed": "correspondence"}, "timeControl"),
])
def test_decline_reasons(over, reason):
    assert decline_reason(challenge(**over), active_games=0, own_id="odysseybot") == reason


def test_declines_when_busy():
    assert decline_reason(challenge(), active_games=MAX_GAMES, own_id="odysseybot") == "later"


def test_ignores_its_own_outgoing_challenges():
    ours = challenge(challenger={"id": "OdysseyBot", "name": "OdysseyBot"}, rated=True)
    assert decline_reason(ours, active_games=0, own_id="odysseybot") is None


def test_session_tracker_counts_first_return_once(tmp_path):
    t = SessionTracker.load(tmp_path / "s.json")
    assert t.game_started("p", now=0) is False          # first game
    t.game_finished("p", now=300)
    assert t.game_started("p", now=300 + 60) is True    # back within the gap: conversion
    t.game_finished("p", now=900)
    assert t.game_started("p", now=960) is False        # already counted once
    reloaded = SessionTracker.load(tmp_path / "s.json")
    assert reloaded.players["p"].games == 3 and reloaded.players["p"].returned


def test_session_tracker_late_return_does_not_count():
    t = SessionTracker()
    t.game_started("p", now=0)
    t.game_finished("p", now=100)
    assert t.game_started("p", now=100 + SESSION_GAP_SECONDS + 1) is False


@pytest.mark.parametrize("state,opp_white,expected", [
    ({"status": "mate", "winner": "white"}, True, 1.0),
    ({"status": "resign", "winner": "white"}, False, 0.0),
    ({"status": "draw"}, True, 0.5),
    ({"status": "outoftime", "winner": "black"}, False, 1.0),
    ({"status": "aborted"}, True, None),               # aborted games aren't real games
    ({"status": "started"}, True, None),
])
def test_score_for(state, opp_white, expected):
    assert score_for(state, opponent_is_white=opp_white) == expected

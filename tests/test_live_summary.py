from odyssey.live_summary import summarise


def test_summarise_counts_players_returns_and_scores():
    games = [
        {"identity": "a", "source": "human", "policy": "adaptive", "score": 0.0},
        {"identity": "a", "source": "human", "policy": "adaptive", "score": 0.5},
        {"identity": "b", "source": "human", "policy": "fixed", "score": 1.0},
        {"identity": "x", "source": "bot", "policy": "humanlike", "score": 1.0},
    ]
    sessions = {"a": {"returned": True}, "b": {"returned": False}, "x": {"returned": False}}
    s = summarise(games, sessions)
    assert s["human"] == {
        "games": 3, "players": 2, "came_back": 1,
        "by_arm": {
            "fixed": {"games": 1, "players": 1, "opponent_avg_score": 1.0, "came_back": 0},
            "adaptive": {"games": 2, "players": 1, "opponent_avg_score": 0.25, "came_back": 1},
            "humanlike": {"games": 0, "players": 0, "opponent_avg_score": None, "came_back": 0},
        },
    }
    assert s["bot"]["by_arm"]["humanlike"]["opponent_avg_score"] == 1.0

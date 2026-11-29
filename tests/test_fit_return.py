import numpy as np
import pytest

from odyssey.fit_return import build_rows, evaluate, fit_logistic, iter_games


def pgn(white, black, result, time, event="Rated Rapid game", tc="600+0",
        termination="Normal", white_title=None, clocks=("0:10:00", "0:10:00", "0:09:00", "0:08:00")):
    headers = [
        f'[Event "{event}"]', f'[White "{white}"]', f'[Black "{black}"]', f'[Result "{result}"]',
        '[UTCDate "2026.10.01"]', f'[UTCTime "{time}"]', '[WhiteElo "1500"]', '[BlackElo "1600"]',
        f'[TimeControl "{tc}"]', f'[Termination "{termination}"]',
    ]
    if white_title:
        headers.append(f'[WhiteTitle "{white_title}"]')
    moves = " ".join(f"{i}. e4 {{ [%clk {c}] }}" for i, c in enumerate(clocks, 1))
    return "\n".join(headers) + "\n\n" + moves + " " + result + "\n\n"


def games(*chunks):
    return list(iter_games("".join(chunks).splitlines()))


def test_parses_headers_clocks_and_duration():
    (g,) = games(pgn("a", "b", "1-0", "00:00:00"))
    assert g.plies == 4 and g.speed == "rapid" and g.usable
    # white used 600-540=60s, black 600-480=120s
    assert g.duration == pytest.approx(180)


def test_bot_and_abandoned_games_are_not_usable():
    bot, abandoned = games(pgn("bot", "b", "1-0", "00:00:00", white_title="BOT"),
                           pgn("a", "b", "1-0", "00:00:00", termination="Abandoned"))
    assert not bot.usable and not abandoned.usable


def test_labels_and_session_index():
    stream = games(
        pgn("a", "b", "1-0", "00:00:00"),       # ends ~00:03:00; a plays again at 00:05, b doesn't
        pgn("a", "c", "0-1", "00:05:00"),       # a's 2nd game in the session
        pgn("z", "y", "1-0", "06:00:00"),       # pushes the censoring window past the games above
    )
    rows, ratings = build_rows(stream)
    # Rows from the 06:00 game are censored (within 2 hours of the last start).
    assert len(rows.y) == 4
    labels = sorted(zip(rows.x[:, 5], rows.y))
    # a's first game -> played again; b's -> no; a's second game (index 1) -> no; c -> no
    assert sorted(rows.y.tolist()) == [0.0, 0.0, 0.0, 1.0]
    assert (1.0, 0.0) in labels  # a's 2nd game has games_before == 1
    assert len(ratings) >= 3


def test_blitz_games_link_sessions_but_are_not_rows():
    stream = games(
        pgn("a", "b", "1-0", "00:00:00"),
        pgn("a", "d", "1-0", "00:04:00", event="Rated Blitz game", tc="180+0"),
        pgn("z", "y", "1-0", "06:00:00"),
    )
    rows, _ = build_rows(stream)
    assert len(rows.y) == 2                     # only the rapid game's two players
    assert sorted(rows.y.tolist()) == [0.0, 1.0]  # a went on to play blitz


def test_logistic_fit_recovers_known_weights():
    rng = np.random.default_rng(0)
    n = 20000
    x = np.column_stack([np.ones(n), rng.integers(0, 2, n), np.zeros(n), rng.normal(size=n),
                         rng.normal(3.5, 0.5, n), rng.integers(0, 4, n)])
    true_w = np.array([-0.5, 0.8, 0.0, -0.4, 0.1, 0.3])
    y = (rng.random(n) < 1 / (1 + np.exp(-(x @ true_w)))).astype(float)
    w = fit_logistic(x, y)
    for k in (0, 1, 3, 5):
        assert w[k] == pytest.approx(true_w[k], abs=0.12)
    report = evaluate(w, x, y)
    assert report["log_loss"] < report["log_loss_constant_model"]
    assert 0.5 < report["auc"] <= 1.0

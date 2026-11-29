import numpy as np
import pytest

from odyssey.calibration import PLACEHOLDER, BlunderMapping, fit


def test_placeholder_blunder_rate_falls_as_rating_rises():
    assert PLACEHOLDER.blunder_rate_for(1200) == pytest.approx(0.6)
    assert PLACEHOLDER.blunder_rate_for(1800) == pytest.approx(0.4)
    assert PLACEHOLDER.blunder_rate_for(2400) == pytest.approx(0.2)


def test_even_game_point_has_fifty_percent_score():
    for r in (1200, 1800, 2400):
        assert PLACEHOLDER.maia_score(r, PLACEHOLDER.blunder_rate_for(r)) == pytest.approx(0.5)


def test_fit_recovers_known_mapping():
    rng = np.random.default_rng(5)
    true = BlunderMapping(-1.5, 0.9, 4.0, {})
    ratings = np.repeat([1200, 1500, 1800, 2100, 2400], 1200).astype(float)
    rates = np.tile(np.repeat([0.1, 0.25, 0.4, 0.55, 0.7, 0.85], 200), 5)
    p = np.array([true.maia_score(r, b) for r, b in zip(ratings, rates)])
    scores = (rng.random(len(p)) < p).astype(float)
    fitted = fit(ratings, rates, scores)
    for r in (1200, 1800, 2400):
        assert fitted.blunder_rate_for(r) == pytest.approx(true.blunder_rate_for(r), abs=0.04)


def test_fit_accepts_half_points_for_draws():
    fitted = fit(np.array([1800.0, 1800.0, 1800.0, 1800.0]), np.array([0.2, 0.2, 0.6, 0.6]),
                 np.array([0.5, 0.0, 0.5, 1.0]))
    assert fitted.c2 > 0  # more blunders -> Maia scores more


def test_mapping_round_trip(tmp_path):
    mapping = BlunderMapping(-1.0, 0.5, 3.0, {"cells": []})
    mapping.save(tmp_path / "c.json")
    assert BlunderMapping.load(tmp_path / "c.json") == mapping

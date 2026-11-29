import random

import pytest

from odyssey.datasim import opponent_rating, run_player, summarise
from odyssey.flags import PLAYED_AGAIN, RecordingExperiment
from odyssey.outcomes import OutcomeTable, bucket_of, collect
from odyssey.policies import Policy
from odyssey.returnmodel import FEATURES, LogisticReturnModel


def table(p_win_even=0.5):
    q = list(range(40, 81))  # 41 quantiles
    row = lambda w, d, l: {"n": 1000, "p": {"win": w, "draw": d, "loss": l},
                           "plies_quantiles": {"win": q, "draw": q, "loss": q}}
    return OutcomeTable({-500: row(0.8, 0.05, 0.15), 0: row(p_win_even, 0.0, 1 - p_win_even),
                         500: row(0.15, 0.05, 0.8)})


def always(p):
    import math
    return LogisticReturnModel((math.log(p / (1 - p)),) + (0.0,) * (len(FEATURES) - 1), {})


def test_bucketing_clips_and_rounds():
    assert [bucket_of(g) for g in (-1000, -149, -51, 49, 151, 2000)] == [-800, -100, -100, 0, 200, 800]
    # Exactly-half gaps round symmetrically (banker's rounding): +50 and -50 both land in 0.
    assert bucket_of(50) == bucket_of(-50) == 0


def test_nearest_bucket_is_used_for_missing_gaps():
    t = table()
    assert t.nearest(300) is t.buckets[500]
    assert t.nearest(-260) is t.buckets[-500]


def test_samples_follow_the_table():
    t, rng = table(), random.Random(0)
    wins = sum(t.sample(500, rng)[0] == 1.0 for _ in range(4000)) / 4000
    assert wins == pytest.approx(0.15, abs=0.03)
    plies = [t.sample(0, rng)[1] for _ in range(500)]
    assert 40 <= min(plies) and max(plies) <= 80


def test_opponent_strength_by_policy():
    assert opponent_rating(Policy.FIXED, 1100, 1500) == 1500
    assert opponent_rating(Policy.ADAPTIVE, 1100, 1500) == 1100
    assert opponent_rating(Policy.HUMANLIKE, 1100, 1500) == 1100  # same as adaptive in this layer


def test_run_player_sends_one_conversion_on_return():
    client = RecordingExperiment()
    row = run_player("sim-1", 1500, client, table(), always(1 - 1e-9), 1500, random.Random(1), max_games=3)
    assert row["games"] == 3 and row["played_again"]
    assert [e[0] for e in client.events].count(PLAYED_AGAIN) == 1


def test_summarise_by_band_and_policy():
    rows = [{"band": "<1200", "policy": "fixed", "played_again": True, "games": 2, "scores": [0.0, 1.0]},
            {"band": "<1200", "policy": "fixed", "played_again": False, "games": 1, "scores": [1.0]}]
    s = summarise(rows)
    assert s["all"]["fixed"]["played_again_rate"] == 0.5
    assert s["<1200"]["fixed"]["games_per_session"] == 1.5


def test_resume_finishes_only_missing_players(tmp_path, monkeypatch):
    import json as _json

    from odyssey import datasim

    data = tmp_path / "data"
    data.mkdir()
    q = list(range(40, 81))
    row = {"n": 1000, "p": {"win": 0.5, "draw": 0.0, "loss": 0.5},
           "plies_quantiles": {"win": q, "draw": q, "loss": q}}
    (data / "outcomes_by_gap.json").write_text(_json.dumps({"bucket": 100, "meta": {}, "buckets": {"0": row}}))
    always(0.5).save(data / "return_model.json")
    (data / "ratings.json").write_text(_json.dumps([1500]))
    out = tmp_path / "runs"
    args = ["--offline", "--players", "10", "--data", str(data), "--out", str(out), "--run-id", "r", "--workers", "2"]
    assert datasim.main(args) == 0
    lines = (out / "datasim-r.jsonl").read_text().splitlines()
    # Simulate an interruption: keep 6 of 10 players, then resume.
    (out / "datasim-r.jsonl").write_text("\n".join(lines[:6]) + "\n")
    assert datasim.main(args + ["--resume"]) == 0
    ids = [_json.loads(x)["identity"] for x in (out / "datasim-r.jsonl").read_text().splitlines() if x.strip()]
    assert len(ids) == 10 and len(set(ids)) == 10


def test_collect_counts_both_sides():
    class G:
        usable, speed, white_elo, black_elo, result, plies = True, "rapid", 1500, 1600, "1-0", 60
    c = collect([G()])
    assert c[100]["win"] == [60] and c[-100]["loss"] == [60]

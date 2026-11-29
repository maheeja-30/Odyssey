# Odyssey: build plan

**Question:** Does an opponent matched to your strength keep you playing longer than one with a fixed strength? Does it matter whether that opponent plays like a machine or like a person?

Hackathon: Toggle Wars (Flagsmith × WeMakeDevs). Track 01, plus Track 03 for the Flagsmith-powered Lichess bot.

The full design, hypotheses and decision rules are in [PREREGISTRATION.md](PREREGISTRATION.md).

## Layers
| Layer | Players | Flagsmith environment | Tests |
|---|---|---|---|
| 1. Data-driven simulation | 60,000 synthetic players built from real Lichess data | `simulation` | H1, H3, plus a built-in A/A check |
| 2. Lichess bots | Real engines, casual games | `lichess-bots` | Outcomes and the manipulation check |
| 3. Lichess humans | Real people, casual games | `lichess-humans` | H1, H2 on real behaviour |

## How Layer 1 is built (all from the Lichess open database, Oct 2026, first 300 MB)
| Piece | File | Source |
|---|---|---|
| Player ratings | `data/ratings.json` | 92,271 real rapid players |
| Results and game lengths by rating gap | `data/outcomes_by_gap.json` | Rated rapid games between humans, both sides |
| Whether a player plays again | `data/return_model.json` | Logistic model fitted on 927k games. Held-out AUC 0.63; log loss 0.667 vs 0.691 for a constant model. |

What the return model learned: wins (+0.14) and draws (+0.23) raise returning compared with losses; longer games lower it (−0.38 per log-ply); each game already played raises it (+0.15).

## What we learned on the way (README material)
1. **Stockfish can't play weak enough.** Even at UCI_Elo 1320, its minimum, it beat Maia-2 players rated 1200–2100 about 80–95% of the time (`data/calibration_uci_elo*.json*`). So the machine-like opponent plays Stockfish's move, except a random legal move with probability p.
2. **Maia-2's rating changes its style, not its strength.** Maia-2 at 2000 scored only 50–62% against Maia-2 at 1200, at every sampling temperature, where Elo predicts 99% (`data/separation.json`). So Maia-2 can't stand in for players of different strength, and Layer 1 uses real game outcomes instead of simulated games.
3. **Real Lichess rating gaps are less one-sided than Elo predicts.** At +800, the underdog still wins about 13%, where Elo says about 1%.

## Components
```
docker-compose.yml        self-hosted Flagsmith (pinned 2.295.2, Experimentation on)
src/odyssey/
  policies.py             fixed / adaptive / humanlike -> opponent spec
  flags.py                Flagsmith client: get_experiment_flag + track_event
  identity.py             hashed identities, rating bands, traits
  fit_return.py           fits the return model from a Lichess PGN stream
  outcomes.py             results and game lengths by rating gap from real games
  datasim.py              Layer 1 simulation (odyssey-datasim)
  players.py              Stockfish-with-blunders and Maia-2 move pickers
  game.py                 plays one game with python-chess
  lichess_bot.py          Layers 2-3: the Flagsmith-powered Lichess bot (odyssey-bot)
  calibration.py          blunder-rate calibration vs Maia-2 (odyssey-calibrate)
  separation.py           Maia-2 strength-by-rating check (odyssey-separation)
  simulate.py             engine-vs-engine simulator (superseded by datasim, kept for the bot's engines)
tests/                    unit tests, no engines or server needed
```

## Order of work
1. ✅ Scaffold, Flagsmith setup, experiment live
2. ✅ Return model, outcome table, ratings, all from real Lichess data
3. ✅ Engine findings (Stockfish floor, Maia-2 strength), blunder-based opponent
4. ✅ Data-driven simulator, offline pilot, power calculation
5. ⏳ Freeze the pre-registration, then commit
6. Confirmatory Layer 1 run (60k players, events to Flagsmith)
7. Lichess bot online (upgrade to BOT, casual only)
8. Analysis: Flagsmith result, segments, A/A, live results
9. README, demo video, make the repo public, submit

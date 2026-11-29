# Odyssey ♟️

**Should the bot let you win?** A Flagsmith Experimentation study of whether a chess opponent that adapts to you keeps you playing longer, and whether it matters if that opponent plays like a machine or like a person.

> Work in progress for Toggle Wars (Flagsmith × WeMakeDevs): Track 01, plus Track 03 for the reusable lichess-bot integration.

## The experiment
A multivariate Flagsmith flag, `opponent_policy`, decides who each player faces:

| Variant | Opponent |
|---|---|
| `fixed` (control) | Stockfish capped at one Elo for everyone |
| `adaptive` | Stockfish capped at the player's rating |
| `humanlike` | [Maia-2](https://github.com/CSSLab/maia2), a model trained on real human games, playing at the player's rating |

- **Primary metric:** `played_again` (the player starts another game in the session).
- **Segments:** rating band.

The full design is in [docs/PLAN.md](docs/PLAN.md). Hypotheses and decision rules are in [docs/PREREGISTRATION.md](docs/PREREGISTRATION.md), which gets frozen before any data is collected.

## Where the players come from
1. **Simulated:** Maia-2 "humans" with real Lichess ratings. Whether they play again comes from a model fitted on real Lichess games.
2. **Lichess bots:** real engines run by other people.
3. **Lichess humans:** strangers who challenge the bot (casual games only).

Each layer has its own Flagsmith environment and its own analysis.

## Run it
```powershell
copy .env.example .env          # then fill in the keys
docker compose up -d            # self-hosted Flagsmith on http://localhost:8000
uv sync --extra dev --extra sim
uv run pytest
uv run odyssey-sim --offline --smoke --players 5   # wiring test, no Flagsmith calls
```
You'll need [Stockfish](https://stockfishchess.org/download/) installed, with `STOCKFISH_PATH` set in `.env`.

## Status
- [x] Policies, Flagsmith wrapper, simulator, tests
- [ ] Return model fitted on real Lichess data
- [ ] Pre-registration frozen, A/A check, full simulated run
- [ ] lichess-bot integration (bots and humans)
- [ ] Analysis, demo video

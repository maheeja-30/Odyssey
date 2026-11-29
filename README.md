# Odyssey ♟️: Should the bot let you win?

**A Flagsmith Experimentation study of chess opponents.** Does an opponent matched to your strength keep you playing longer than one with a fixed strength? And does it matter whether that opponent plays like a machine or like a person?

Built for **Toggle Wars** (Flagsmith × WeMakeDevs): **Track 01, Test Something Real**, plus **Track 03**, because the live part is a reusable Flagsmith-powered Lichess bot on self-hosted Flagsmith.

> 🎥 **Demo video:** [youtube.com/watch?v=9U2LB_kUNkw](https://www.youtube.com/watch?v=9U2LB_kUNkw) (2:50)
> ♟️ **Play the bot:** [lichess.org/@/OdysseyBot](https://lichess.org/@/OdysseyBot) (casual games, 3+2 or slower)

---

## TL;DR
- We pre-registered the design in git, then ran a **60,000-player experiment through Flagsmith**, with players built entirely from **927,000 real Lichess games**.
- **Overall, matching the opponent to the player changed nothing** (−0.19 percentage points; the pre-registered decision is to keep the control).
- **But that null hides two opposite effects:**

| Rating band | Fixed-strength opponent | Matched opponent | Difference | Probability |
|---|---|---|---|---|
| **Beginners (<1200)** | 49.8% played again | **51.7%** | **+1.9 pts** | 97.3% that matched is better |
| **1600–1999** | **53.0%** | 51.1% | **−1.9 pts** | 98.2% that fixed is better |

- Beginners come back when the game is **fair**. Stronger players come back when they **win**. So the right setting differs by skill, and that's what **Flagsmith segments** are for.
- On the way, we found that **Stockfish can't play weak enough** for most players, and that the human-like AI **Maia-2 changes its style, not its strength**, with its rating setting.

---

## The question
Every game, quiz and learning app decides how hard to be. Too hard and people quit; too easy and they get bored. Chess is a clean place to test it: there's a rating, a result, and a clear "play again" moment.

## The experiment
One Flagsmith **multivariate flag**, `opponent_policy`, decides who each player faces:

| Value (variant key) | Opponent | What it isolates |
|---|---|---|
| `fixed` (`control`) | Plays like a 1500-rated player, for everyone | Baseline |
| `adaptive` | Plays at **the player's own rating** (machine-like: Stockfish with a calibrated rate of random blunders) | **Matching strength** (vs `fixed`) |
| `humanlike` | **Maia-2** at the player's rating: an AI trained on millions of human games | **Human-likeness** (vs `adaptive`) |

- **Unit:** one player = one Flagsmith **identity**, with traits `rating`, `rating_band`, `source` and `time_control`. Assignment is sticky.
- **Exposure:** `get_experiment_flag()` resolves the variant and records the exposure.
- **Primary metric:** `played_again`, an **Occurrence** metric. The player starts another game within 10 minutes of the previous game's end.
- **Secondary:** `game_completed` (the player's score), used for the manipulation check.
- **Split:** 34/33/33, 100% rollout, in three Flagsmith environments.

### Three layers, three environments
| Layer | Players | Environment | What it tests |
|---|---|---|---|
| **1. Simulation** | 60,000 players built from real Lichess data | `simulation` | H1 (matching), H3 (segments), A/A check |
| **2. Live vs bots** | Real Lichess bots, casual games | `lichess-bots` | Real games: manipulation check |
| **3. Live vs humans** | Real people who challenge OdysseyBot | `lichess-humans` | H1 and H2 on real behaviour (exploratory) |

### How Layer 1 is built: nothing invented
Everything comes from the [Lichess open database](https://database.lichess.org/) (October 2026, first 300 MB, **927k games parsed**). We used rated rapid games between humans only (no BOT accounts, no abandoned games).

| Piece | How | File |
|---|---|---|
| **Who the players are** | Ratings of 92,271 real rapid players | `data/ratings.json` |
| **What happens in their games** | Win, draw and loss rates and game-length distributions for every 100-point rating gap, from real games | `data/outcomes_by_gap.json` |
| **Whether they come back** | A logistic model fitted on real players: did they start another game within 10 minutes? Tested on **later games it never saw**: AUC 0.63, log loss 0.667 vs 0.691 for a constant model. | `data/return_model.json` |

What real players do (fitted weights, compared with a loss):
- a **win** raises returning by +0.14 log-odds, and a **draw** by +0.23
- **longer games** lower it (−0.38 per log-ply)
- **each game already played** raises it (+0.15), which is session momentum

> `humanlike` can't be modelled from game data, since style isn't in the database. So in Layer 1 it behaves **exactly like `adaptive`**, which turns it into a **built-in A/A check**. Human-likeness is tested on real opponents in Layers 2–3.

---

## Done properly
- **Pre-registered** in [`docs/PREREGISTRATION.md`](docs/PREREGISTRATION.md): hypotheses, metric, decision rule, sample size (20,000 per arm, which detects ≥1.4 points), and confirmatory seed. **Frozen by commit `d33ef68` before any confirmatory data.**
- **Pilot disclosed:** offline runs used to size the study are listed in the pre-registration.
- **Decision rule:** ship a variant only at **≥95% probability to beat control**. Otherwise keep `fixed`.
- **Deviations logged openly** in the pre-registration. Two happened:
  1. The Flagsmith Python SDK sends experiment events to **Flagsmith Cloud by default, even when the API points at a self-hosted server**. We caught it after 934 simulated players, fixed it (`events_api_url`), confirmed `202 Accepted` from our server, and reran. A test now guards against it.
  2. The confirmatory run was interrupted at 57,704 players. It was finished with `--resume`, which recreates exactly the same players.

---

## Results: Layer 1, confirmatory (60,000 players)
Run `confirmatory2`, seed 2026. Analysis: `runs/confirmatory2-analysis-summary.json`.

| Arm | Players | Played again | 95% CI | Games / session | First-game score |
|---|---|---|---|---|---|
| `fixed` (control) | 20,237 | **50.90%** | 50.21–51.59% | 2.235 | 0.479 |
| `adaptive` | 19,890 | **50.71%** | 50.01–51.40% | 2.209 | 0.496 |
| `humanlike` (= adaptive here) | 19,873 | **50.01%** | 49.31–50.70% | 2.205 | 0.500 |

| Check | Result |
|---|---|
| **Sample ratio** vs the 34/33/33 split | χ² = 1.98, p = 0.37 ✅ |
| **Manipulation check** | `fixed`: beginners score **0.21** and 2000+ score **0.81**; `adaptive`: **~0.50** in every band ✅ |
| **A/A** (humanlike vs adaptive, identical by design) | −0.70 pts, 95% CI −1.68 to +0.28, which includes 0 ✅ |
| **H1** adaptive vs fixed, everyone | **−0.19 pts** (95% CI −1.17 to +0.79), P(adaptive beats fixed) = 0.35, so **keep `fixed`** |

### The same result in Flagsmith's own dashboard
Flagsmith Experimentation independently reports the same picture:
- **59,747 players enrolled.** The 253-player gap is the events lost during the logged interruption: about 85 per arm, evenly spread.
- **Rates** of 50.9% / 50.7% / 50.0%.
- **Winning variation: Control**, with a 59% chance to be best, so no variant reaches the 95% bar.

Flagsmith shows *relative* differences (adaptive −0.3%), while the table above uses *percentage points*.

![Flagsmith results: 59,747 enrolled, winning variation Control](docs/images/flagsmith-simulation-results.png)
![Flagsmith per-variant exposures, rates, credible intervals and win probability](docs/images/flagsmith-simulation-variants.png)
![Flagsmith enrolment: 34% / 33% / 33%](docs/images/flagsmith-simulation-exposures.png)

### H3: the effect flips by skill
| Band | `fixed` | `adaptive` | Difference [95% CI] | P(adaptive > fixed) |
|---|---|---|---|---|
| <1200 | 49.79% (n = 5,097) | **51.72%** (n = 4,971) | **+1.93** [−0.03, +3.88] | **0.973** |
| 1200–1599 | 49.74% (n = 7,969) | 49.89% (n = 7,907) | +0.15 [−1.41, +1.71] | 0.576 |
| 1600–1999 | **52.96%** (n = 6,063) | 51.05% (n = 5,812) | **−1.91** [−3.71, −0.11] | **0.018** |
| 2000+ | 53.07% (n = 1,108) | 50.25% (n = 1,200) | −2.82 [−6.90, +1.26] | 0.089 |

**Reading it:** against a fixed 1500 opponent, beginners lose most games, while 1600+ players win most. Real Lichess players are a bit more likely to play again after a win. So a fixed opponent **helps strong players and hurts beginners**, and matching strength does the opposite. Averaged together, the two cancel.

**What a team would ship:** `adaptive` for the beginner segment (a Flagsmith segment override on `rating < 1200`) and `fixed` for everyone else.

**Caveats:**
- 4 band comparisons mean one could cross a threshold by chance.
- In Layer 1, returning comes from a model of real behaviour, not live people.
- These are the reasons for Layers 2–3.

## Results: Layers 2–3, live on Lichess
The bot played live on Lichess from 12:14 to 17:41 IST on 29 Nov 2026. Casual games only, with every opponent assigned by Flagsmith in its own environment. Summary: `runs/live-summary.json`. The live layers are **exploratory**, as pre-registered: the samples are small, so no ship decision rests on them.

**Layer 2: against real Lichess bots (26 games, 11 bots).** Bots don't "come back", so this layer checks the opponents themselves:

| Variant | Games | Opponent's average score | Reading |
|---|---|---|---|
| `fixed` | 13 | 0.58 | Near even, since many willing bots were close to 1500 |
| `adaptive` | 6 | **0.50** | **Exactly even.** The rating-to-blunder rule works on real opponents. |
| `humanlike` | 7 | **1.00** | **Lost every game.** This confirms live that Maia-2's rating changes its style, not its strength. |

**Layer 3: against real people (7 games, 4 players).**

| Player | Variant | Games | Came back on their own? |
|---|---|---|---|
| Player 1 (1137) | `adaptive` | lost → draw (108 moves) | ✅ within a minute |
| Player 2 (new account) | `fixed` | lost → won, via Rematch | ✅ |
| Player 3 (831) | `humanlike` | won | no |
| Player 4 (1657) | `fixed` | lost → won, via Rematch | ✅ |

**3 of 4 real players came back on their own.** Usernames are hashed before reaching Flagsmith or any file. The Flagsmith environment shows the same exposures: control 2, adaptive 1, humanlike 1.

![Flagsmith lichess-humans experiment: exposures by variant](docs/images/fs-humans-analysis.png)

**What went wrong live, and what we changed** (each is in the git history):
- **Two crashes from a slow Flagsmith.** The local server slowed while computing results. Assignment now retries with a 30 s timeout, and a game is aborted cleanly if no variant can be assigned.
- **Rate limiting.** Seeking bots too fast triggered Lichess's `429` limit, which crashed one human game. The bot now waits a minute after a 429, as the Lichess API rules ask, and seeking was turned off to protect human games.
- **Few willing bots.** Most Lichess bots refuse other bots, and the willing ones run out of their 100 bot games a day. That limited Layer 2 to 26 games.

---

## What we learned on the way
1. **Stockfish can't play weak enough.** Even at `UCI_Elo` 1320, its minimum, it beat Maia-2 players rated 1200–2100 **80–95%** of the time (`data/calibration_uci_elo*.json*`). So the machine-like opponent plays Stockfish's move, except a random legal move with probability *p*.
2. **Maia-2's rating setting changes its style, not its strength.** Maia-2 at 2000 scored only **50–62%** against Maia-2 at 1200, at every sampling temperature from 1.0 down to top-move only, where Elo predicts **99%** (`data/separation.json`). So Maia-2 can't stand in for players of different strength, and Layer 1 uses real game outcomes instead.
3. **Real rating gaps are less one-sided than Elo predicts.** At +800, the underdog still wins about **13%** on Lichess, where Elo says about 1%.
4. **The Flagsmith Python SDK defaults experiment events to Flagsmith Cloud** even when self-hosted. Set `EventProcessorConfig(events_api_url=...)` (see `src/odyssey/flags.py`).

---

## How Flagsmith is used
| Feature | Where |
|---|---|
| Self-hosted Flagsmith (Docker, Experimentation on) | `docker-compose.yml` |
| Multivariate flag `opponent_policy` with 3 variants | Dashboard |
| **Experimentation:** 3 experiments, one per environment | Dashboard |
| Identities and traits (`rating`, `rating_band`, `source`, `time_control`) | `src/odyssey/identity.py` |
| `get_experiment_flag()` for assignment and exposure | `src/odyssey/flags.py` |
| `track_event()` metrics: `played_again` (Occurrence), `game_completed` | `src/odyssey/flags.py` |
| Events to the self-hosted events API | `src/odyssey/flags.py` → `events_base_url()` |
| Segments: the recommended rollout | `rating_band` / `rating` trait |

## The bot (Track 03)
`odyssey-bot` is a small Lichess Bot API client, written from the [official API spec](https://github.com/lichess-org/api):
- **Casual games only:** it declines rated challenges and resigns any rated game. Standard chess, 3+2 or slower, at most 2 games at once.
- **Per opponent:** it hashes the username (HMAC with a secret salt), gets the variant from Flagsmith, and plays as Stockfish-with-blunders or Maia-2.
- **"Played again"** is counted the same way as in the return model, and a Lichess **rematch** counts too.
- **`--seek-bots`** challenges online bots while idle. It respects Lichess's 100-games-a-day limit for bot-vs-bot play, and keeps challenges open with `keepAliveStream`.
- **Swap the flag and policies** and it becomes an experiment harness for any chess-opponent idea.

---

## Reproduce it
```powershell
copy .env.example .env            # fill in secrets, keys, the Stockfish path
docker compose up -d              # self-hosted Flagsmith on http://localhost:8000
uv sync --extra dev --extra sim
uv run pytest                     # 67 tests, no engines or server needed

# Rebuild the data from a Lichess archive slice (optional; the outputs are committed in data/)
uv run python -m odyssey.fit_return --source "2026-10, first 300 MB" --out data < slice.pgn.zst
uv run python -m odyssey.outcomes --out data/outcomes_by_gap.json < slice.pgn.zst

# Layer 1
uv run --env-file .env odyssey-datasim --players 60000 --seed 2026 --run-id my-run
uv run python -m odyssey.analyze runs/datasim-my-run.jsonl

# Layers 2-3 (needs a Lichess BOT account token)
uv run --env-file .env odyssey-bot --seek-bots
```

## Repository map
```
docs/PREREGISTRATION.md   hypotheses, decision rule, pilot, deviations (frozen in git)
docs/PLAN.md              design notes
src/odyssey/
  flags.py                Flagsmith: assignment, events, self-hosted events URL
  policies.py             fixed / adaptive / humanlike -> opponent
  fit_return.py           "plays again" model from Lichess PGN
  outcomes.py             results and game lengths by rating gap
  datasim.py              Layer 1 simulation
  analyze.py              arm stats, A/A, sample ratio, bands, P(beat control)
  lichess_bot.py          Layers 2-3: OdysseyBot
  live_summary.py         live layers summary (games, players, came back, opponent score)
  players.py, game.py     Stockfish-with-blunders, Maia-2, game loop
  calibration.py, separation.py   engine findings
data/                     derived data and calibration results (small, reproducible)
runs/                     run summaries and analyses
tests/                    67 tests
video/                    the demo video, rendered from code (scenes, narration, music, build)
```

## Privacy
- **Lichess usernames** are turned into salted HMAC hashes before they reach Flagsmith or any file. Nothing else about players is stored.
- **The Lichess database** was streamed and reduced to aggregate tables. No usernames were written to disk.

## Credits
- [Flagsmith](https://github.com/Flagsmith/flagsmith)
- [Stockfish](https://github.com/official-stockfish/Stockfish) (not redistributed)
- [Maia-2](https://github.com/CSSLab/maia2) (CSSLab)
- [python-chess](https://github.com/niklasf/python-chess)
- [Lichess](https://lichess.org) and its open database

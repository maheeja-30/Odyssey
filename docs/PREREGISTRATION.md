# Pre-registration

> **Status: FROZEN on 2026-11-29**, before the confirmatory simulation run and before the live bot went online. The commit that made this change is the timestamped proof. From here on, changes go only in the dated "Deviations" section at the bottom.

## Question
Does an opponent matched to your strength keep you playing longer than one with a fixed strength? And does it matter whether that matched opponent plays like a machine or like a person?

## Variants (Flagsmith multivariate flag `opponent_policy`, even 3-way split)
| Value | Variant key | Opponent |
|---|---|---|
| `fixed` | `control` | As strong as a 1500-rated Lichess player, for everyone |
| `adaptive` | `adaptive` | As strong as the player's own Lichess rating, machine-like (Stockfish with random blunders) |
| `humanlike` | `humanlike` | Maia-2 playing at the player's rating |

## Hypotheses
- **H1 (matching strength):** `adaptive` has a higher `played_again` rate than `fixed`.
- **H2 (human-likeness):** `humanlike` has a higher `played_again` rate than `adaptive`. Tested only on real opponents (live layers).
- **H3 (segments):** the `fixed` vs `adaptive` difference varies by rating band (`<1200`, `1200-1599`, `1600-1999`, `2000+`), because a fixed 1500 opponent is badly mismatched at the extremes.

## Metrics
- **Primary:** `played_again`. The player starts another game within 10 minutes of the previous game's end. It's counted once per player.
- **Secondary:** games per session.
- **Manipulation check:** the player's first-game score. It should be near 0.5 under `adaptive` and `humanlike`, and far from 0.5 at the extreme rating bands under `fixed`.
- **Guardrail (live layers only):** share of games under 20 plies.

## Layers
1. **Simulation (`simulation` environment):** 60,000 players, 20,000 per arm.
   - **Ratings:** drawn from 92,271 real Lichess rapid players.
   - **Game results and lengths:** drawn from real rated rapid games at the same rating gap (October 2026, 927k games parsed).
   - **Playing again:** decided by a logistic model fitted on the same data (held-out AUC 0.63).
   - **Limits:** `humanlike` can't be modelled from game data, so here it behaves exactly like `adaptive`. That makes it a **built-in A/A check**. The return model's rating-gap input is 0 for every variant, because a Lichess bot shows one fixed rating to everyone.
2. **Lichess bots (`lichess-bots`):** real engines, casual games. Outcomes and the manipulation check only, since bots don't "come back".
3. **Lichess humans (`lichess-humans`):** real people, casual games only. H1 and H2 on real behaviour. Whatever sample arrives by the cut-off is reported, and small samples are labelled exploratory.

## Decision rule (per layer)
- **Ship** a variant over `fixed` if Flagsmith reports at least a 95% probability that it beats control on `played_again`, and (live layers) the guardrail is no worse by more than 2 percentage points.
- **Otherwise, keep `fixed`.** A null result is reported as a null result.

## Sample size and power (simulation)
- 20,000 per arm detects a difference of about **1.4 percentage points** at a base rate near 50%, with 80% power and a 5% two-sided test.
- **Expected effect is small:** in real data, a win raises the log-odds of playing again by only 0.14 compared with a loss, so H1 overall may well come out null. That's what the pilot suggested.

## Pilot (disclosed)
Offline runs used to size the study (not confirmatory, and no Flagsmith events): seeds 7, run ids `estimate30k` and `estimate60k`.
- **Overall:** within about 1 point between arms.
- **Manipulation check:** worked (`fixed`: 0.20 first-game score below 1200 and 0.83 at 2000+; `adaptive`: about 0.50).
- **Hint:** 2000+ players returned more under `fixed`, but that group is small.

The confirmatory run uses **seed 2026**, a new run id, and Flagsmith's own assignment.

## Sanity checks
- **A/A:** `humanlike` vs `adaptive` in the simulation should show no difference.
- **Sample ratio:** each arm gets 33.3% ± 1 point of identities.

## Known limits
- **Simulation:** returning comes from a model of real behaviour, not from people. The variant can only change returning through the game result and length.
- **Maia-2** changes its *style* with the rating setting much more than its *strength*. In 16-game tests, Maia at 2000 scored only 50–62% against Maia at 1200, at every sampling temperature, where Elo predicts 99%. So Maia isn't used to stand in for players of different strength.
- **Stockfish's** own strength limit (UCI_Elo 1320–3190) is too strong for most players. Even at 1320 it beat Maia players 80–95% of the time. So the machine-like opponent uses random blunders instead.
- **The live bot's `adaptive` blunder rate** comes from a documented starting rule, not a calibration against real humans. It logs each game's rating, blunder rate and result, so the rule can be checked afterwards.

## Deviations
- **2026-11-29, before any confirmatory data reached the experiment.**
  - **What happened:** the first confirmatory attempt (run id `confirmatory`) was stopped after 934 players. The Flagsmith Python SDK sends experiment events to Flagsmith Cloud (`https://events.api.flagsmith.com/`) by default, even when its API URL points to a self-hosted server. So that attempt's exposures and events never reached this experiment, and the SDK's buffer overflowed ("Event buffer was full").
  - **What left the machine:** synthetic identities, variant names and game lengths, plus the `simulation` environment key, which only works on the local server. No personal data.
  - **Fix:** events are now sent to the self-hosted server (`<api>/v1/events`). A test event was confirmed with `202 Accepted`. The event buffer was raised and the flush interval shortened.
  - **Rerun:** run id `confirmatory2`, same seed (2026), same design. The 934 identities from the stopped attempt have no exposures, so they're outside the experiment's analysis.
- **2026-11-29, during `confirmatory2`.**
  - **What happened:** the run was interrupted at 57,704 of 60,000 players when the controlling session ended. Docker Desktop also stopped, taking Flagsmith down.
  - **Lost events:** the SDK had one batch of 351 events mid-retry at that moment. Those events were never delivered, and which players they belonged to can't be recovered.
  - **Completion:** after Flagsmith restarted (data intact in its Postgres volume, all three experiments still enrolling), the remaining 2,296 players were simulated with `--resume`. Each player's identity, rating and random seed depend only on their index, so these are exactly the players the interrupted run would have produced.
  - **Final run:** 60,000 unique players, 0 events dropped by the SDK in either part.
  - **Analysis:** the local analysis (`odyssey.analyze`) uses the run's own per-player records, which are complete. Flagsmith's dashboard may be short those ≤351 events, at most about 0.2% of the run's events.

# Footage checklist for the demo video

Record everything at **1920×1080**, in a clean browser window (no bookmarks bar, zoom 100–125%). Short clips (5–10 s each) are enough, since the video tool zooms and crops. Save everything in a `video-footage/` folder with these file names.

| # | File | Scene | What to capture | How |
|---|---|---|---|---|
| 1 | `01-difficulty-picker.mp4` | 1 | Lichess **"Play with the computer"** dialog showing the strength levels | lichess.org → Play with the computer; hover over the levels |
| 2 | `02-odysseybot-profile.png` | 1 | **lichess.org/@/OdysseyBot** with the BOT tag and bio | Screenshot |
| 3 | `03-flag-variants.mp4` | 2 | Flagsmith → `simulation` → Features → **`opponent_policy`** → its 3 variants (`fixed`, `adaptive`, `humanlike`) | Screen recording, slow scroll |
| 4 | `04-identity-trait.png` | 2 | Flagsmith → Identities → any `sim-…` identity showing its **`rating`** and **`rating_band`** traits | Screenshot |
| 5 | `05-experiment-setup.png` | 2 | Flagsmith → Experiments → the experiment (34/33/33 split, primary metric `played_again`) | Screenshot |
| 6 | `06-prereg-frozen.png` | 3 | `docs/PREREGISTRATION.md` on GitHub showing **"Status: FROZEN"**, plus the **commit history** (freeze `d33ef68` before the results `28ad1d6`) | GitHub → Commits page screenshot (after the repo is public, or logged in) |
| 7 | `07-flagsmith-results.png` | 4 | ✅ **Already have:** `docs/images/flagsmith-simulation-results.png` and `-variants.png` | (done) |
| 8 | `08-band-flip.png` | 4 | The README **H3 table** (by rating band) | Screenshot of the README section |
| 9 | `09-bot-terminal.mp4` | 5–6 | The **OdysseyBot LIVE** terminal while a game runs (`accepted …` → `game … : adaptive` → `game over`) | Screen recording of the terminal tab during a live game |
| 10 | `10-bot-game.mp4` | 5 | A **bot-vs-bot game** on Lichess (open a recent one from OdysseyBot's profile → Games) | Screen recording of the replay |
| 11 | `11-human-game.mp4` | 6 | A **human game**: your own casual game vs OdysseyBot is perfect | Play casual 5+3 and record a minute of it |
| 12 | `12-env-lichess.png` | 5–6 | Flagsmith → **`lichess-bots`** and **`lichess-humans`** environment experiment pages | Screenshots (open briefly, then close: it slows the server) |
| 13 | `13-segment.mp4` | 7 | Flagsmith → Segments → **create a segment `rating < 1200`** and add a segment override on `opponent_policy` → `adaptive` | Screen recording. **Do it in a test environment or don't save it**, so the live experiment isn't changed. |
| 14 | `14-github-repo.png` | 8 | The GitHub repo README top (after making it public) | Screenshot |

## Numbers the video uses (all already in the README and pre-registration)
- 927,000 games · 92,271 ratings · AUC 0.63
- 60,000 simulated · **59,747 enrolled** · Control 59% · rates 50.9 / 50.7 / 50.0%
- <1200: adaptive **+1.9 pts (97%)** · 1600–1999: fixed **+1.9 pts (98%)**
- 26 bot games · adaptive opponent score **0.50** · humanlike **0 of 7 won**
- Humans: player 1 (1137, adaptive) lost → back in 1 min → 108-move draw; player 2 (fixed) lost → Rematch → won
- Freeze commit **d33ef68**

> If more humans play before 17:30, scene 6 can say "N players" instead of describing two. Tell me the final numbers and I'll update the prompt and transcript.

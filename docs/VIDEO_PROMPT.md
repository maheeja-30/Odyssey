Create a 3-minute demo video (2:50 to 3:00) for "Odyssey", a Flagsmith experiment that answers a question every game developer has: what should the computer opponent's default difficulty be, and how should it play against each player? It's for the Flagsmith Experimentation Hackathon (Track 01: Test Something Real). Use a 16:9, 1080p, clean developer-tool look in chessboard colours: a cream background (#EEEED2, with a faint chessboard pattern), board green (#769656) as the single accent, deep green text, small monospace uppercase labels above bold headlines, green pill tags on screenshots, burned-in captions, a calm confident voiceover, and light background music. Show "Flagsmith Experimentation Hackathon · Track 01" small in the top-right of every scene. Use the screen recordings and screenshots I provide as the footage wherever they exist.

FACTS
- Problem: every game with a computer opponent has to choose a default difficulty (easy, medium or hard) and how the bot should play. Most players never change the default. A beginner who keeps losing quits; a strong player who's never challenged gets bored. Developers usually guess.
- Odyssey puts the bot's behaviour behind one Flagsmith multivariate flag, `opponent_policy`, with three variants:
  - `fixed` (the control): the same 1500-strength opponent for everyone
  - `adaptive`: matched to the player's own rating
  - `humanlike`: Maia-2, an AI trained on millions of real human games, at the player's rating
- Every player is a Flagsmith identity with their rating as a trait. Flagsmith Experimentation assigns the variant (34/33/33, sticky per player) and records the exposure.
- The metric is `played_again`: the player starts another game within 10 minutes. It's sent as a Flagsmith event (Occurrence metric, higher is better). Lichess's Rematch counts too.
- Pre-registered: the hypotheses, metric, sample size and decision rule were committed to git and frozen (commit d33ef68) before any confirmatory data. The decision rule is: ship a variant only at a 95% or higher chance of beating control.
- Built from real data: 927,000 real Lichess games (October 2026). That gave 92,271 real player ratings; real win, draw and loss rates and game lengths at every rating gap; and a "plays again" model fitted on real players and tested on later games (AUC 0.63). No user behaviour was invented.
- Simulation: 60,000 players, each going through self-hosted Flagsmith. Flagsmith's own result: 59,747 enrolled, winning variation Control, 59% chance to be best. The rates were 50.9% (fixed), 50.7% (adaptive) and 50.0% (humanlike). Overall, matching the opponent changed nothing.
- The twist: split by rating, the effect flips.
  - Below 1200: adaptive brought players back 1.9 points more (97% probability), because beginners lose most games against a fixed 1500 opponent.
  - 1600–1999: fixed brought players back 1.9 points more (98% probability), because strong players win against it.
  - The two cancel out overall.
- A/A check: in the simulation, `humanlike` behaves exactly like `adaptive` by design. Flagsmith found no real difference between them (the interval includes zero), so the setup is unbiased.
- OdysseyBot: a real Lichess bot (Python, Lichess Bot API, python-chess, Stockfish 19, Maia-2) running on self-hosted Flagsmith in Docker.
  - For each opponent it hashes the username into an anonymous ID, asks Flagsmith for the variant, plays the game, and sends `game_completed` and `played_again` events.
  - It plays casual games only. Separate Flagsmith environments: `lichess-bots`, `lichess-humans`.
- Bot vs bot (26 live games):
  - `adaptive` gave exactly even games (opponent average score 0.50), so the matching works.
  - `humanlike` lost all 7 of its games. Maia-2's rating setting changes its style, not its strength: offline, Maia-2 at 2000 beat Maia-2 at 1200 only 50–62% of the time, where Elo predicts 99%.
- Engine findings:
  - Stockfish can't play weak enough. Even at its minimum (UCI_Elo 1320) it beat 1200–2100-rated Maia players 80–95% of the time, so the machine opponent plays Stockfish's move except a random move with a calibrated probability.
  - The Flagsmith Python SDK sends experiment events to Flagsmith Cloud by default, even when self-hosted. Odyssey caught and fixed that.
- Real humans: casual games against OdysseyBot.
  - The first player (rated 1137, adaptive) lost, came back within a minute on his own, and drew a 108-move game.
  - The second player (fixed) lost, clicked Rematch, and won.
  - Both came back. Live results are reported as exploratory.
- The answer for developers: there's no single right default. Give beginners a fair opponent and strong players a winnable one. In Flagsmith that's a segment on the rating trait: no code change, no redeploy.

SCENES AND NARRATION
1. 0:00–0:20. A chess "play with the computer" difficulty picker (easy / medium / hard), then OdysseyBot's Lichess profile. Label: "THE DEFAULT PROBLEM". Caption: "What should the default be?" Narration: "Every game with a computer opponent has to make one choice: what should the default be? Easy, medium, or hard? And how should the bot play against each player? Most players never change it, so developers usually just guess."

2. 0:20–0:45. Flagsmith dashboard: the `opponent_policy` feature with its three variants, then an identity with its `rating` trait, then the experiment page. Animated chips lighting up one by one: "Player → Flagsmith identity → opponent_policy → Game → played_again". Label: "ONE FLAG · THREE OPPONENTS". Caption: "One flag, three opponents." Narration: "Odyssey turns that guess into an experiment. One Flagsmith multivariate flag decides the opponent: a fixed medium bot for everyone, an adaptive bot that matches your rating, or a human-like AI trained on real games. Every player is a Flagsmith identity, and the metric is simple: did they start another game within ten minutes?"

3. 0:45–1:05. A counter rolling up to "927,000 real Lichess games", splitting into three cards: "92,271 real ratings", "Results at every rating gap", "Fitted return model · AUC 0.63". Then the PREREGISTRATION.md "FROZEN" line next to the git log showing the freeze commit before the results commit. Label: "BUILT FROM REAL GAMES". Caption: "Pre-registered before the first run." Narration: "We didn't invent any player behaviour. We streamed nine hundred twenty-seven thousand real Lichess games and built every simulated player from them: their ratings, how their games end at each rating gap, and whether real players come back after a win or a loss. And we froze our hypotheses and decision rule in git before running anything."

4. 1:05–1:35. Flagsmith experiment results (simulation environment): zoom on "59,747 enrolled", "Winning variation: Control", "59%". Pill tag: "Overall: no winner". Then an animated bar chart by rating band, with bars flipping direction: "<1200: adaptive +1.9" and "1600–1999: fixed +1.9". Label: "60,000 PLAYERS · SIMULATION". Captions: "Overall, nothing changed." then "Split by skill, it flips." Narration: "Sixty thousand players went through Flagsmith. Its verdict: Control wins. Matching the opponent changed nothing overall. But split by skill, the effect flips. Beginners came back more with a fair opponent. Players above sixteen hundred came back more with the fixed one, because they win against it. The two cancel out."

5. 1:35–2:00. OdysseyBot terminal log scrolling (challenge accepted → game vs bot: adaptive → game over), a bot game on Lichess, then the `lichess-bots` environment. Chips: "Challenge → Anonymous ID → Flagsmith variant → Moves → game_completed". Result cards: "adaptive · even games · 0.50" and "humanlike · 0 of 7 won". Label: "LIVE · REAL BOTS". Caption: "Real games check the dial." Narration: "Then we took it live. OdysseyBot is a real Lichess bot on self-hosted Flagsmith. For every opponent, it creates an anonymous identity, asks Flagsmith which opponent to be, and reports the result. Against other bots, the adaptive opponent gave perfectly even games, so the matching works. And the human-like AI lost every game. Its rating changes how it plays, not how strong it is. Only real games could show that."

6. 2:00–2:25. A human game on Lichess, the terminal showing "accepted … (rematch)", then the `lichess-humans` environment. Two player cards: "Player 1 · adaptive · lost → came back in 1 minute → 108-move draw" and "Player 2 · fixed · lost → Rematch → won". Label: "LIVE · REAL PEOPLE". Caption: "They came back on their own." Narration: "And then real people. Their usernames become anonymous codes, and Flagsmith picks their opponent. Our first player lost, came straight back within a minute, and fought to a hundred-and-eight-move draw. The second lost, hit rematch, and won. That's the metric, happening live."

7. 2:25–2:45. Flagsmith segments: a segment "rating < 1200" overriding `opponent_policy` to `adaptive`, everyone else on `fixed`. Label: "THE ANSWER". Caption: "No single right default." Narration: "So, easy, medium, or hard? There's no single right default. Give beginners a fair opponent and strong players a winnable one. In Flagsmith, that's one segment on the player's rating: no code change, no redeploy."

8. 2:45–2:58. Quick pill tags flashing: "Stockfish can't play weak enough", "Maia-2: style, not strength", "SDK events default to Cloud: fixed". Then the closing title. Caption: "Odyssey: should the bot let you win?" Small text: "Built on open-source Flagsmith · github.com/maheeja-30/Odyssey". Narration: "Along the way we found real gotchas: Stockfish can't play weak enough, the human-like AI doesn't get stronger with its rating, and the Flagsmith SDK quietly sends events to the cloud. We documented every one. Odyssey: should the bot let you win? Now you can find out."

Output: the finished video, plus a plain-text transcript, and a list of any scenes where you had to use a placeholder instead of real footage.

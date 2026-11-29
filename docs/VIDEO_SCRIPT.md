# Demo video script: Odyssey (about 3 minutes)

Read the **narration** naturally. You don't need to memorise it. The **screen** column says what to show. Total is about 430 words, roughly 3 minutes at a relaxed pace.

---

## 0:00–0:15 · Hook
**Screen:** OdysseyBot's Lichess profile (lichess.org/@/OdysseyBot), then a live game on screen.

> "Every game has to decide one thing: how hard should it be? Too hard and people quit, too easy and they're bored. We asked: **should the bot let you win?** And we tested it with Flagsmith on real chess."

## 0:15–0:40 · The experiment
**Screen:** Flagsmith dashboard → Features → `opponent_policy`, showing the three variants. Then the Experiments page.

> "One Flagsmith multivariate flag, `opponent_policy`, decides who you play against. **Fixed** is the same 1500-strength opponent for everyone. **Adaptive** plays at your own rating. **Humanlike** uses Maia-2, an AI trained on millions of human games. Every player is a Flagsmith identity with their rating as a trait. Flagsmith Experimentation assigns the variant, and our metric is simple: **did you start another game within 10 minutes?**"

## 0:40–1:05 · Built from real data, and done properly
**Screen:** README sections "How Layer 1 is built" and "Done properly", then `docs/PREREGISTRATION.md` with the FROZEN line visible.

> "We didn't invent any user behaviour. We streamed **927,000 real Lichess games** and built 60,000 simulated players from them: real ratings, real game results at each rating gap, and a model of whether real players come back. And we **pre-registered** the hypotheses and decision rule in git **before** running anything. You can see the freeze commit comes before the results."

## 1:05–1:45 · The result: the twist
**Screen:** Flagsmith experiment results (59,747 enrolled, Winning variation: Control). Then the README's H3 table (or show it on screen).

> "Here's Flagsmith's own result for the 60,000-player run. **Control wins. Matching the opponent changed nothing overall.** But that's not the real story. Split by skill, the effect **flips**. **Beginners came back about 2 points more with a fair opponent.** Players above 1600 came back about 2 points more with the **fixed** one, because they win against it. The two cancel out. So the right answer isn't one setting for everyone: it's **fair games for beginners, winnable games for strong players**. And that's exactly what a **Flagsmith segment** gives you."

## 1:45–2:25 · Live on Lichess
**Screen:** the bot's terminal log (game accepted → variant → game over), a game on Lichess, then the `lichess-humans` environment in Flagsmith.

> "Then we took it live. OdysseyBot is a Lichess bot running on **self-hosted Flagsmith**. For every opponent it hashes their username, asks Flagsmith for the variant, and plays. Against real bots, the **adaptive** opponent gave exactly **50/50 games**, so the matching works. And it caught something: the **human-like** Maia-2 lost every game. Maia's rating setting changes its **style, not its strength**, which we confirmed offline too. With real people, our first player lost, came straight back within a minute, and played again. That's our metric, happening live."

## 2:25–2:50 · What we learned
**Screen:** README "What we learned on the way".

> "We also found real gotchas. **Stockfish can't play weak enough** for most players, even at its minimum, so our machine opponent uses calibrated blunders. And the Flagsmith Python SDK sends experiment events to **Flagsmith Cloud by default**, even when self-hosted. We caught that, fixed it, and logged it openly."

## 2:50–3:00 · Close
**Screen:** README top, then the GitHub repo.

> "Odyssey: a real experiment, run properly, that ends in a decision a team could ship with Flagsmith. Code, data and pre-registration are all in the repo. Thanks for watching!"

---

## Recording tips
- **Open these tabs before you start:**
  1. Lichess OdysseyBot profile
  2. a live or recent OdysseyBot game
  3. the Flagsmith `opponent_policy` feature
  4. Flagsmith experiment results (`simulation` environment)
  5. the README on GitHub (after it's public), or in VS Code
  6. the bot's terminal
- **Flagsmith results page:** open it once and screenshot or record it. Don't leave it open, because it slows the local server.
- **Showing a live game:** challenge OdysseyBot from your own account (casual) just before recording, then show the game and the terminal line `game … vs … : adaptive`.
- **Use any recorder:** OBS, the Windows Snipping Tool's screen recording, or Loom. 1080p, and keep your mouse movements slow.
- **If you go over 3 minutes,** cut the "What we learned" section first.
- **Upload to YouTube as "Unlisted"** and paste the link into the README (`Demo video` line) before submitting.

# Demo video script: Odyssey (about 3½ minutes)

**Flow:** the problem → how we solve it with Flagsmith → how it works (simulation → bot vs bot → humans) → what we found → close.

Read the **narration** naturally. You don't need to memorise it. **Screen** says what to show.

---

## 1. The problem (0:00–0:30)
**Screen:** a chess bot difficulty menu (any Lichess "Play with the computer" level picker), then OdysseyBot's Lichess profile.

> "Every game with a computer opponent has the same problem. What should the **default** be: easy, medium or hard? And how should the bot play against each player?
>
> Most players never change the default. A beginner who keeps losing quits. A strong player who's never challenged gets bored. Game developers usually just **guess**, because testing it properly is hard.
>
> We built **Odyssey** to answer that question with a real experiment instead of a guess."

## 2. How we solve it, with Flagsmith (0:30–1:05)
**Screen:** Flagsmith dashboard → Features → `opponent_policy`, showing the three variants. Then Experiments, then Identities (an identity with its `rating` trait).

> "We put the bot's behaviour behind one **Flagsmith multivariate flag**, `opponent_policy`, with three variants:
> - **Fixed:** the same medium, 1500-strength opponent for everyone. That's our control.
> - **Adaptive:** the bot matches **your** strength, based on your rating.
> - **Humanlike:** an AI trained on millions of real human games, playing at your level.
>
> Every player becomes a Flagsmith **identity**, with their rating stored as a **trait**. Flagsmith Experimentation decides which variant each player gets, splits traffic evenly, and keeps it consistent per player.
>
> We measure one thing: **does the player start another game within 10 minutes?** That's sent to Flagsmith as the event `played_again`. And we wrote down our hypotheses and decision rule and committed them to git **before** running anything."

## 3. How it works: the simulation (1:05–1:45)
**Screen:** README "How Layer 1 is built" table, then the terminal running `odyssey-datasim` (or the run log), then the Flagsmith experiment results page (59,747 enrolled).

> "First, a large-scale test. We streamed **927,000 real games from Lichess** and built **60,000 simulated players** from them. Their ratings are real, how their games end at each rating gap is real, and whether they come back after a win or a loss comes from a model fitted on real players. **We didn't invent any behaviour.**
>
> Each simulated player goes through **Flagsmith**: it gets its variant, plays, and sends its events. Here's Flagsmith's own result: almost **60,000 players enrolled**, and **Control wins**. Overall, matching the opponent didn't change anything.
>
> But split by skill, it **flips**. **Beginners came back about 2 points more with a fair opponent.** Players above 1600 came back about 2 points more with the **fixed** one, because they win against it. The two effects cancel out."

## 4. How it works: against real bots (1:45–2:20)
**Screen:** the bot's terminal log (`challenge to bot … accepted` → `game … vs … (bot): adaptive` → `game over`), a bot game on Lichess, then the `lichess-bots` environment in Flagsmith.

> "Then we took it live. **OdysseyBot** is a real Lichess bot running on **self-hosted Flagsmith**. For every opponent it hashes their username, asks Flagsmith for the variant, and plays the game.
>
> First we played it against other Lichess bots, to check that our opponents really play the way we claim. The **adaptive** opponent gave exactly **50/50 games**, so the matching works. It also caught something: the **human-like AI lost every game**. Its rating setting changes how it plays, not **how strong** it is. We'd never have known without real games."

## 5. How it works: against real humans (2:20–2:50)
**Screen:** the terminal log (`accepted … from …` → `game … (human): adaptive` → two games), a human game on Lichess, then the `lichess-humans` environment in Flagsmith.

> "And then real people. Anyone can challenge OdysseyBot to a casual game. Their username becomes an anonymous code, and Flagsmith assigns their opponent.
>
> Here's our first real player. He lost his first game against the adaptive opponent, then **came straight back within a minute** and played again, this time a 108-move draw. That's exactly what we measure, happening live and recorded in Flagsmith."

## 6. What a game developer should do (2:50–3:15)
**Screen:** README TL;DR table, then Flagsmith Segments (or the `rating` trait).

> "So, back to the question: easy, medium or hard? Our answer is that **there isn't one right default for everyone.** Give beginners a **fair** opponent, and give strong players a **winnable** one. With Flagsmith, that's just a **segment** on the player's rating. No code change, no redeploy."

## 7. Close (3:15–3:30)
**Screen:** the GitHub repo README, then the "What we learned" section.

> "Along the way we found real gotchas, like Stockfish being too strong even at its weakest setting, and documented them all. Odyssey is a real experiment, run properly, ending in a decision a team can ship with Flagsmith. Everything's in the repo. Thanks for watching!"

---

## Recording tips
- **Open these tabs before you start:**
  1. Lichess "Play with the computer" level picker (for the problem shot)
  2. the OdysseyBot profile
  3. Flagsmith `opponent_policy` feature
  4. Flagsmith Identities
  5. Flagsmith experiment results (`simulation` environment)
  6. Flagsmith `lichess-bots` and `lichess-humans` environments
  7. the README
  8. the bot's terminal
- **Flagsmith results page:** record that part first, then close it, because it slows the local server the bot depends on.
- **For the live shots:** challenge OdysseyBot from your own account (casual 5+3) just before sections 4–5, so the terminal shows a fresh game.
- **Recorder:** OBS, the Windows Snipping Tool's screen recording, or Loom. 1080p, and keep your mouse movements slow.
- **If you run long,** shorten section 7 first, then section 4.
- **Upload to YouTube as Unlisted** and send the link, so it can go into the README before you submit.

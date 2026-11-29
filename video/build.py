"""Render the Odyssey demo video: scenes.html frame by frame, plus narration and soft music.

Inputs: video/out/narration/*.wav (make_narration.py), video/out/assets/game_*.json (fetch_games.py).
Output: video/out/odyssey-demo.mp4

    uv run --no-project --with playwright --with imageio-ffmpeg python video/build.py [--preview]
"""
import json
import pathlib
import re
import subprocess
import sys
import wave

import imageio_ffmpeg
from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
VID = ROOT / "video"
OUT = VID / "out"
FRAMES = OUT / "frames"
NARR = OUT / "narration"
FPS = 24
LEAD, TAIL = 0.8, 1.4          # silence before / after each scene's narration
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
PREVIEW = "--preview" in sys.argv  # every 12th frame only, for a quick look


def wav_seconds(path: pathlib.Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


# ---- timing ----
prompt = (ROOT / "docs" / "VIDEO_PROMPT.md").read_text(encoding="utf-8")
lines = [l for _, l in re.findall(r'^(\d)\. \d:\d\d\S\d:\d\d\..*?Narration: "([^"]+)"', prompt, re.S | re.M)]
def split_caption(s: str) -> list[str]:
    """Keep captions to about two lines: split long sentences right after a comma or colon near
    the middle, so a joining word ("and", "or") starts the next caption."""
    parts = []
    while len(s) > 100:
        cuts = [m.start() + 1 for m in re.finditer(r"[:,] ", s) if 30 < m.start() < len(s) - 20]
        if not cuts:
            break
        cut = min(cuts, key=lambda c: abs(c - len(s) / 2))
        parts.append(s[:cut].rstrip(" ,:") + ("…" if s[cut - 1] == ":" else ""))
        s = s[cut:].strip()
        s = s[0].upper() + s[1:]
    parts.append(s)
    return parts


# Sentence timings from make_narration_neural.py (exact start/end of each spoken sentence).
spoken = json.loads((NARR / "sentences.json").read_text(encoding="utf-8"))
scenes, captions, sentence_starts, t = [], [], [], 0.0
for i in range(1, len(lines) + 1):
    speech = wav_seconds(NARR / f"scene_{i}.wav")
    dur = LEAD + speech + TAIL
    scenes.append({"start": round(t, 3), "dur": round(dur, 3), "speech": round(speech, 3)})
    sentence_starts.append([round(LEAD + s["start"], 3) for s in spoken[str(i)]])
    for s in spoken[str(i)]:
        pieces = split_caption(s["text"])
        total_chars = sum(len(p) for p in pieces)
        c0, span = t + LEAD + s["start"], s["end"] - s["start"]
        for k, p in enumerate(pieces):
            c1 = c0 + span * len(p) / total_chars
            # Hold the caption through the pause after its sentence, so it doesn't flicker off.
            end = c1 + (0.6 if k == len(pieces) - 1 else 0)
            captions.append({"start": round(c0, 3), "end": round(end, 3), "text": p})
            c0 = c1
    t += dur
TOTAL = t
print(f"total length {TOTAL:.1f}s ({int(TOTAL // 60)}:{TOTAL % 60:04.1f})")

games = {k: json.loads((OUT / "assets" / f"game_{k}.json").read_text(encoding="utf-8")) for k in ("bot", "human")}

# Live human counts, from the bot's own records (hashed identities only).
live_games = [json.loads(l) for l in (ROOT / "data" / "lichess_games.jsonl").read_text(encoding="utf-8").splitlines()
              if l.strip()]
sessions = json.loads((ROOT / "data" / "lichess_sessions.json").read_text(encoding="utf-8"))
humans = sorted({g["identity"] for g in live_games if g["source"] == "human"})
LIVE = {"humans": len(humans), "returned": sum(1 for h in humans if sessions.get(h, {}).get("returned"))}
print("live humans:", LIVE)
init = ("window.TIMING=" + json.dumps({"scenes": scenes, "total": TOTAL}) + ";"
        "window.CAPTIONS=" + json.dumps(captions) + ";"
        "window.SENT=" + json.dumps(sentence_starts) + ";"
        "window.LIVE=" + json.dumps(LIVE) + ";"
        "window.GAMES=" + json.dumps(games) + ";")

# ---- frames ----
FRAMES.mkdir(parents=True, exist_ok=True)
for old in FRAMES.glob("*.jpg"):
    old.unlink()
n_frames = int(TOTAL * FPS)
step = 12 if PREVIEW else 1
with sync_playwright() as p:
    browser = p.chromium.launch(channel="msedge", headless=True)
    page = browser.new_page(viewport={"width": 1920, "height": 1080}, device_scale_factor=1)
    page.add_init_script(init)
    page.goto((VID / "scenes.html").as_uri())
    page.wait_for_timeout(800)
    for i in range(0, n_frames, step):
        page.evaluate(f"render({i / FPS:.4f})")
        page.screenshot(path=str(FRAMES / f"f_{i // step:05d}.jpg"), type="jpeg", quality=90)
        if i % (FPS * 10) == 0:
            print(f"  frame {i}/{n_frames}", flush=True)
    browser.close()

if PREVIEW:
    print("preview frames written to", FRAMES)
    sys.exit(0)

# ---- audio: narration placed at each scene start + soft music bed ----
inputs, filters = [], []
for i, s in enumerate(scenes, 1):
    inputs += ["-i", str(NARR / f"scene_{i}.wav")]
    delay = int((s["start"] + LEAD) * 1000)
    filters.append(f"[{i - 1}:a]aresample=44100,aformat=channel_layouts=stereo,adelay={delay}|{delay}[n{i}]")
mix = "".join(f"[n{i}]" for i in range(1, len(scenes) + 1))
filters.append(f"{mix}amix=inputs={len(scenes)}:normalize=0[voice]")
# Music: our own ambient track from music.py (Cmaj9 -> Am9 -> Fmaj9 -> Gsus at 84 BPM), sitting
# well under the voice.
music_wav = OUT / "music.wav"
subprocess.run([sys.executable, str(VID / "music.py"), f"{TOTAL:.2f}", str(music_wav)], check=True)
inputs += ["-i", str(music_wav)]
filters.append(f"[{len(scenes)}:a]volume=0.16[bed]")
filters.append("[voice][bed]amix=inputs=2:normalize=0,alimiter=limit=0.95[aout]")
audio = OUT / "audio.wav"
subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", *inputs,
                "-filter_complex", ";".join(filters), "-map", "[aout]", "-t", f"{TOTAL:.2f}", str(audio)], check=True)

# ---- mux ----
final = OUT / "odyssey-demo.mp4"
subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-framerate", str(FPS),
                "-i", str(FRAMES / "f_%05d.jpg"), "-i", str(audio),
                "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-preset", "medium",
                "-c:a", "aac", "-b:a", "192k", "-shortest", "-movflags", "+faststart", str(final)], check=True)
(OUT / "timing.json").write_text(json.dumps({"scenes": scenes, "captions": captions, "total": TOTAL}, indent=2),
                                 encoding="utf-8")
print("wrote", final)


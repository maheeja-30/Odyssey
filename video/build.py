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
LEAD, TAIL = 0.35, 0.45          # silence before / after each scene's narration
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()
PREVIEW = "--preview" in sys.argv  # every 12th frame only, for a quick look


def wav_seconds(path: pathlib.Path) -> float:
    with wave.open(str(path)) as w:
        return w.getnframes() / w.getframerate()


# ---- timing ----
prompt = (ROOT / "docs" / "VIDEO_PROMPT.md").read_text(encoding="utf-8")
lines = [l for _, l in re.findall(r'^(\d)\. \d:\d\d\S\d:\d\d\..*?Narration: "([^"]+)"', prompt, re.S | re.M)]
scenes, captions, t = [], [], 0.0
for i, line in enumerate(lines, 1):
    speech = wav_seconds(NARR / f"scene_{i}.wav")
    dur = LEAD + speech + TAIL
    scenes.append({"start": round(t, 3), "dur": round(dur, 3), "speech": round(speech, 3)})
    # One caption per sentence, timed by its share of the characters.
    sentences = []
    for s in (x.strip() for x in re.split(r"(?<=[.?!])\s+", line) if x.strip()):
        # Keep captions to about two lines: split long sentences at ": " or ", " near the middle.
        while len(s) > 100:
            # Cut right after the comma or colon, so a joining word ("and", "or") starts the next caption.
            cuts = [m.start() + 1 for m in re.finditer(r"[:,] ", s) if 30 < m.start() < len(s) - 20]
            if not cuts:
                break
            cut = min(cuts, key=lambda c: abs(c - len(s) / 2))
            sentences.append(s[:cut].rstrip(" ,:") + ("…" if s[cut - 1] == ":" else ""))
            s = s[cut:].strip()
            s = s[0].upper() + s[1:]
        sentences.append(s)
    total = sum(len(s) for s in sentences)
    c0 = t + LEAD
    for s in sentences:
        c1 = c0 + speech * len(s) / total
        captions.append({"start": round(c0, 3), "end": round(c1, 3), "text": s})
        c0 = c1
    t += dur
TOTAL = t
print(f"total length {TOTAL:.1f}s ({int(TOTAL // 60)}:{TOTAL % 60:04.1f})")

games = {k: json.loads((OUT / "assets" / f"game_{k}.json").read_text(encoding="utf-8")) for k in ("bot", "human")}
init = ("window.TIMING=" + json.dumps({"scenes": scenes, "total": TOTAL}) + ";"
        "window.CAPTIONS=" + json.dumps(captions) + ";"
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
# Music: a soft, slowly breathing A-major pad (sines), low-passed, about -24 dB under the voice.
music = (f"aevalsrc='0.06*sin(2*PI*110*t)+0.045*sin(2*PI*164.81*t)+0.04*sin(2*PI*220*t)"
         f"+0.03*sin(2*PI*277.18*t)+0.02*sin(2*PI*329.63*t)*(0.5+0.5*sin(2*PI*0.08*t))':"
         f"s=44100:d={TOTAL:.2f}:c=stereo")
inputs += ["-f", "lavfi", "-i", music]
filters.append(f"[{len(scenes)}:a]lowpass=f=900,volume=0.5,afade=t=in:d=2,afade=t=out:st={TOTAL - 3:.2f}:d=3[bed]")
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

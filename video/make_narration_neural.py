"""Narration with Microsoft's neural voice "Andrew" (en-US-AndrewNeural) via edge-tts, slowed 4%.

Each sentence is synthesised on its own and joined with a short pause, so the pace is calm and
every caption can be timed to the exact moment its sentence is spoken.

Writes video/out/narration/scene_N.wav and sentences.json (start/end of each sentence per scene).
edge-tts sends the narration text to Microsoft's online speech service.

    uv run --no-project --with edge-tts --with imageio-ffmpeg python video/make_narration_neural.py
"""
import asyncio
import json
import pathlib
import re
import subprocess
import wave

import edge_tts
import imageio_ffmpeg

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "video" / "out" / "narration"
PARTS = OUT / "parts"
PARTS.mkdir(parents=True, exist_ok=True)
VOICE, RATE = "en-US-AndrewNeural", "-4%"
PAUSE = 0.8  # seconds between sentences
SR = 44100
FFMPEG = imageio_ffmpeg.get_ffmpeg_exe()

text = (ROOT / "docs" / "VIDEO_PROMPT.md").read_text(encoding="utf-8")
scenes = re.findall(r'^(\d)\. \d:\d\d\S\d:\d\d\..*?Narration: "([^"]+)"', text, re.S | re.M)


def read_pcm(path: pathlib.Path) -> bytes:
    with wave.open(str(path)) as w:
        return w.readframes(w.getnframes())


async def main() -> None:
    timeline = {}
    for number, line in scenes:
        sentences = [s.strip() for s in re.split(r"(?<=[.?!])\s+", line) if s.strip()]
        pcm, t, spans = b"", 0.0, []
        for k, sentence in enumerate(sentences):
            mp3, wav = PARTS / f"s{number}_{k}.mp3", PARTS / f"s{number}_{k}.wav"
            await edge_tts.Communicate(sentence, VOICE, rate=RATE).save(str(mp3))
            # Trim the clip's leading/trailing silence so pauses are exactly PAUSE.
            subprocess.run([FFMPEG, "-y", "-hide_banner", "-loglevel", "error", "-i", str(mp3),
                            "-af", "silenceremove=start_periods=1:start_threshold=-50dB,"
                                   "areverse,silenceremove=start_periods=1:start_threshold=-50dB,areverse",
                            "-ar", str(SR), "-ac", "1", "-sample_fmt", "s16", str(wav)], check=True)
            clip = read_pcm(wav)
            if k:
                pcm += b"\x00\x00" * int(PAUSE * SR)
                t += PAUSE
            dur = len(clip) / 2 / SR
            spans.append({"start": round(t, 3), "end": round(t + dur, 3), "text": sentence})
            pcm += clip
            t += dur
        out = OUT / f"scene_{number}.wav"
        with wave.open(str(out), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(SR)
            w.writeframes(pcm)
        timeline[number] = spans
        print(f"scene {number}: {t:.1f}s ({len(sentences)} sentences)")
    (OUT / "sentences.json").write_text(json.dumps(timeline, indent=2), encoding="utf-8")
    total = sum(s[-1]["end"] for s in timeline.values())
    print("total speech incl. pauses:", round(total, 1), "s")


asyncio.run(main())


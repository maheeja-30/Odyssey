"""Generate one narration WAV per scene from docs/VIDEO_PROMPT.md, using a local Windows voice.

Writes video/out/narration/scene_N.wav and video/out/narration/durations.json.
Nothing leaves the machine: the voice is Windows' built-in speech synthesizer.
"""
import json
import pathlib
import re
import subprocess

ROOT = pathlib.Path(__file__).resolve().parent.parent
OUT = ROOT / "video" / "out" / "narration"
OUT.mkdir(parents=True, exist_ok=True)

text = (ROOT / "docs" / "VIDEO_PROMPT.md").read_text(encoding="utf-8")
scenes = re.findall(r'^(\d)\. \d:\d\d\S\d:\d\d\..*?Narration: "([^"]+)"', text, re.S | re.M)

PS = r"""
Add-Type -AssemblyName System.Speech
$s = New-Object System.Speech.Synthesis.SpeechSynthesizer
$s.SelectVoice('Microsoft David Desktop')
$s.Rate = 0
$s.SetOutputToWaveFile($args[1])
$s.Speak([System.IO.File]::ReadAllText($args[0]))
$s.Dispose()
"""
ps_path = OUT / "speak.ps1"
ps_path.write_text(PS, encoding="utf-8")

durations = {}
for number, line in scenes:
    txt = OUT / f"scene_{number}.txt"
    wav = OUT / f"scene_{number}.wav"
    # Small pauses after sentences read more calmly.
    txt.write_text(line, encoding="utf-8")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", str(ps_path), str(txt), str(wav)],
                   check=True)
    import wave
    with wave.open(str(wav)) as w:
        durations[number] = round(w.getnframes() / w.getframerate(), 2)
    print(f"scene {number}: {durations[number]:.1f}s")

(OUT / "durations.json").write_text(json.dumps(durations, indent=2), encoding="utf-8")
print("total speech:", round(sum(durations.values()), 1), "s")


"""An original, calm ambient background track for the demo video, synthesised in numpy.

- Chords: Cmaj9 -> Am9 -> Fmaj9 -> Gsus, 84 BPM, two bars per chord, looping
- Pad: warm, slightly detuned sustained tones under the chords
- Arpeggio: a gentle plucked pattern of short notes on top
- Bass: a soft low note under each chord
- Echo for space, fade in at the start and out at the end

    uv run --no-project --with numpy python video/music.py SECONDS [OUT.wav]
"""
import pathlib
import sys
import wave

import numpy as np

SR = 44100
BPM = 84
BEAT = 60 / BPM
CHORD_LEN = 8 * BEAT          # two bars of 4/4

# MIDI notes. Pad voicings sit around C3-D4; bass an octave or two below.
CHORDS = [
    {"name": "Cmaj9", "pad": [48, 52, 55, 59, 62], "bass": 36, "arp": [60, 64, 67, 71, 74, 71, 67, 64]},
    {"name": "Am9",   "pad": [45, 48, 52, 55, 59], "bass": 33, "arp": [57, 60, 64, 67, 71, 67, 64, 60]},
    {"name": "Fmaj9", "pad": [41, 45, 48, 52, 55], "bass": 29, "arp": [53, 57, 60, 64, 67, 64, 60, 57]},
    {"name": "Gsus",  "pad": [43, 48, 50, 55, 57], "bass": 31, "arp": [55, 60, 62, 67, 69, 67, 62, 60]},
]


def hz(midi: float) -> float:
    return 440.0 * 2 ** ((midi - 69) / 12)


def envelope(n: int, attack: float, release: float) -> np.ndarray:
    a, r = int(attack * SR), int(release * SR)
    env = np.ones(n)
    env[:a] = np.linspace(0, 1, a)
    env[-r:] = np.minimum(env[-r:], np.linspace(1, 0, r))
    return env


def render(seconds: float) -> np.ndarray:
    n_total = int(seconds * SR) + SR
    out = np.zeros((n_total, 2))
    t_chord = np.arange(int(CHORD_LEN * SR)) / SR
    step = BEAT / 2                                  # arpeggio: eighth notes
    pluck_n = int(1.4 * SR)
    t_pluck = np.arange(pluck_n) / SR
    i = 0
    start = 0.0
    while start < seconds:
        chord = CHORDS[i % len(CHORDS)]
        s0 = int(start * SR)
        n = min(len(t_chord), n_total - s0)
        t = t_chord[:n]
        # Pad: each note as two sines detuned by +-4 cents, panned slightly apart; long attack/release.
        pad = np.zeros((n, 2))
        for k, note in enumerate(chord["pad"]):
            f = hz(note)
            left = np.sin(2 * np.pi * f * 2 ** (-4 / 1200) * t)
            right = np.sin(2 * np.pi * f * 2 ** (4 / 1200) * t + 0.7 * k)
            pad[:, 0] += left * (0.9 if k % 2 else 1.0)
            pad[:, 1] += right * (1.0 if k % 2 else 0.9)
        # Overlap the release into the next chord so the change is smooth.
        pad *= (envelope(n, 1.6, 1.8) * 0.055)[:, None]
        # Bass: soft sine plus a little second harmonic.
        fb = hz(chord["bass"])
        bass = (np.sin(2 * np.pi * fb * t) + 0.25 * np.sin(2 * np.pi * 2 * fb * t)) * envelope(n, 0.4, 1.5) * 0.09
        out[s0:s0 + n] += pad + bass[:, None]
        # Arpeggio: plucked notes (fast attack, exponential decay), gently panned left-right.
        for j in range(int(CHORD_LEN / step)):
            p0 = s0 + int(j * step * SR)
            if p0 >= n_total:
                break
            m = min(pluck_n, n_total - p0)
            note = chord["arp"][j % len(chord["arp"])]
            f = hz(note)
            tone = np.sin(2 * np.pi * f * t_pluck[:m]) + 0.18 * np.sin(2 * np.pi * 2 * f * t_pluck[:m])
            env = np.minimum(1, t_pluck[:m] / 0.006) * np.exp(-t_pluck[:m] * 4.2)
            pan = 0.5 + 0.3 * np.sin(j * 0.9)
            pluck = tone * env * 0.035
            out[p0:p0 + m, 0] += pluck * (1 - pan) * 2
            out[p0:p0 + m, 1] += pluck * pan * 2
        start += CHORD_LEN
        i += 1
    # Echo: a dotted-eighth delay with feedback, mixed in lightly.
    d = int(BEAT * 0.75 * SR)
    wet = np.zeros_like(out)
    for tap, gain in enumerate((0.32, 0.18, 0.1), 1):
        wet[tap * d:] += out[:-tap * d] * gain
    out = out + wet
    out = out[: int(seconds * SR)]
    # Fades.
    fi, fo = int(3 * SR), int(4 * SR)
    out[:fi] *= np.linspace(0, 1, fi)[:, None]
    out[-fo:] *= np.linspace(1, 0, fo)[:, None]
    # Normalise to a -3 dBFS peak; build.py sets the level under the voice.
    out *= 10 ** (-3 / 20) / max(1e-9, np.abs(out).max())
    return out


def main() -> None:
    seconds = float(sys.argv[1]) if len(sys.argv) > 1 else 180
    path = pathlib.Path(sys.argv[2]) if len(sys.argv) > 2 else pathlib.Path(__file__).parent / "out" / "music.wav"
    path.parent.mkdir(parents=True, exist_ok=True)
    pcm = (render(seconds) * 32767).astype("<i2")
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())
    print(f"wrote {path} ({seconds:.1f}s)")


if __name__ == "__main__":
    main()

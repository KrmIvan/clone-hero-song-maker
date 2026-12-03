"""Genera una canción sintética con batería + guitarra distorsionada en tiempos exactos conocidos."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np

SR = 44100


def _env(n, attack=0.004, decay=0.25):
    t = np.arange(n) / SR
    return np.minimum(1, t / attack) * np.exp(-t / decay)


def kick(n=int(0.3 * SR)):
    t = np.arange(n) / SR
    f = 50 + 100 * np.exp(-t * 30)
    return np.sin(2 * np.pi * np.cumsum(f) / SR) * _env(n, 0.001, 0.12)


def snare(n=int(0.2 * SR), rng=np.random.default_rng(0)):
    return (rng.standard_normal(n) * 0.6 + np.sin(2 * np.pi * 190 * np.arange(n) / SR) * 0.4) * _env(n, 0.001, 0.07)


def hat(n=int(0.06 * SR), rng=np.random.default_rng(1)):
    x = rng.standard_normal(n)
    x = np.diff(x, prepend=0)
    return x * _env(n, 0.0005, 0.02) * 0.3


def guitar(midi, dur):
    n = int(dur * SR)
    t = np.arange(n) / SR
    f = 440 * 2 ** ((midi - 69) / 12)
    x = sum(np.sign(np.sin(2 * np.pi * f * h * t)) / h for h in (1, 1.5, 2))  # quinta = power chord
    x = np.tanh(2.5 * x) * _env(n, 0.003, max(0.3, dur * 0.8))
    rel = np.ones(n)
    r = min(n, int(0.02 * SR))
    rel[-r:] = np.linspace(1, 0, r)
    return x * rel * 0.35


def make(path: Path, bpm=128.0, offset=1.37, bars=24, seed=3, bpm_end=None):
    """bpm_end: si se indica, el tempo cambia linealmente de bpm a bpm_end (como un batería en vivo)."""
    rng = np.random.default_rng(seed)
    nb = bars * 4 + 1
    bpms = np.linspace(bpm, bpm_end or bpm, nb)
    beat_t = offset + np.concatenate([[0], np.cumsum(60 / bpms[:-1])])

    def at(pos):  # posición en pulsos -> segundos
        i = min(int(pos), nb - 2)
        return beat_t[i] + (pos - i) * (beat_t[i + 1] - beat_t[i])

    beat = 60 / bpm
    total = beat_t[-1] + 2
    y = np.zeros(int(total * SR) + SR)

    def add(sig, t):
        i = int(round(t * SR))
        y[i:i + len(sig)] += sig[: len(y) - i]

    for b in range(bars * 4):
        t = at(b)
        if b % 2 == 0:
            add(kick() * 0.9, t)
        else:
            add(snare() * 0.6, t)
        add(hat(), t)
        add(hat() * 0.6, at(b + 0.5))
    notes = []
    scale = [40, 43, 45, 47, 50, 52, 55, 57]
    patterns = [
        [0, 0.5, 1, 1.5, 2, 2.5, 3, 3.5],              # corcheas
        [0, 0.25, 0.5, 0.75, 1, 1.5, 2, 3],            # semicorcheas
        [0, 2],                                         # blancas (sustain)
        [0, 0.75, 1.5, 2, 2.5, 3, 3.25, 3.5],          # síncopas
    ]
    idx = 2
    for bar in range(bars):
        pat = patterns[(bar // 2) % len(patterns)]
        for k, pos in enumerate(pat):
            nxt = pat[k + 1] if k + 1 < len(pat) else 4
            t = at(bar * 4 + pos)
            dur = (at(bar * 4 + nxt) - t) * 0.95
            idx = int(np.clip(idx + rng.integers(-2, 3), 0, len(scale) - 1))
            add(guitar(scale[idx], dur), t)
            notes.append({"time": t, "midi": scale[idx], "dur": dur})
    y /= np.abs(y).max() * 1.1
    import soundfile as sf

    sf.write(str(path), y.astype(np.float32), SR)
    path.with_suffix(".json").write_text(json.dumps({"bpm": bpm, "offset": offset, "notes": notes}))
    return notes


if __name__ == "__main__":
    out = Path(sys.argv[1] if len(sys.argv) > 1 else "synth.wav")
    bpm = float(sys.argv[2]) if len(sys.argv) > 2 else 128.0
    make(out, bpm=bpm)
    print("ok", out)

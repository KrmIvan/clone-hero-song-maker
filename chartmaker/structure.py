"""Estructura de la canción: secciones, Star Power, solos y vista previa."""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from . import analysis as an
from .chart import RES, Note
from .i18n import tr

BAR = 4 * RES


@dataclass
class Segment:
    start_bar: int
    end_bar: int  # exclusivo
    label: int = 0
    name: str = ""
    energy: float = 0.0
    is_solo: bool = False
    kind: str = ""  # nombre base en español (no depende del idioma)


def _bar_times(grid: an.BeatGrid, n_bars: int) -> np.ndarray:
    return np.array([grid.tempo.time_at(m * BAR) - grid.pad for m in range(n_bars + 1)])


def find_segments(y_mix: np.ndarray, C: np.ndarray, grid: an.BeatGrid, song_dur: float) -> list[Segment]:
    """Segmenta por compases con características de timbre + armonía y agrupa partes repetidas."""
    end_bar = int(np.ceil(grid.tempo.tick_at(song_dur + grid.pad) / BAR))
    first_bar = max(0, int(grid.tempo.tick_at(grid.pad) // BAR))
    bt = _bar_times(grid, end_bar)
    n_frames = C.shape[1]
    chroma = np.zeros((12, n_frames))
    for k in range(an.CQT_BINS):
        chroma[k % 12] += C[k]
    mfcc = librosa.feature.mfcc(y=y_mix, sr=an.SR, hop_length=an.HOP, n_mfcc=14)[1:]
    rms = librosa.feature.rms(y=y_mix, hop_length=an.HOP)[0]
    n = min(n_frames, mfcc.shape[1], len(rms))
    feats, energy, bars = [], [], []
    for b in range(first_bar, end_bar):
        f0 = int(max(0.0, bt[b]) / an.FRAME_S)
        f1 = int(max(0.0, bt[b + 1]) / an.FRAME_S)
        f0, f1 = min(f0, n - 1), min(max(f1, f0 + 1), n)
        c = chroma[:, f0:f1].mean(axis=1)
        c = c / (np.linalg.norm(c) + 1e-9)
        m = mfcc[:, f0:f1].mean(axis=1)
        feats.append(np.concatenate([c * 2.0, m / 40.0]))
        energy.append(float(rms[f0:f1].mean()))
        bars.append(b)
    if len(bars) < 8:
        return [Segment(first_bar, end_bar, 0, tr("Canción"), 1.0)]
    X = np.array(feats).T
    k = int(np.clip(round(song_dur / 20.0), 3, 14))
    k = min(k, len(bars) // 4)
    bounds = librosa.segment.agglomerative(X, k)
    bounds = sorted(set([0, *bounds.tolist()]))
    # fusionar segmentos de menos de 4 compases
    merged = [bounds[0]]
    for bnd in bounds[1:]:
        if bnd - merged[-1] >= 4:
            merged.append(bnd)
    if len(bars) - merged[-1] < 4 and len(merged) > 1:
        merged.pop()
    # alinear a frases de 2 compases cuando sea posible
    merged = sorted({0, *[int(2 * round(b / 2)) for b in merged[1:] if 0 < 2 * round(b / 2) < len(bars)]})
    segs: list[Segment] = []
    E = np.array(energy)
    for i, s in enumerate(merged):
        e = merged[i + 1] if i + 1 < len(merged) else len(bars)
        segs.append(Segment(bars[s], bars[e - 1] + 1, energy=float(E[s:e].mean())))
    # agrupar segmentos parecidos (características estandarizadas para que las diferencias pesen)
    Z = (X - X.mean(axis=1, keepdims=True)) / (X.std(axis=1, keepdims=True) + 1e-9)
    means = [Z[:, s.start_bar - first_bar:s.end_bar - first_bar].mean(axis=1) for s in segs]
    labels = [-1] * len(segs)
    nxt = 0
    for i in range(len(segs)):
        if labels[i] >= 0:
            continue
        labels[i] = nxt
        for j in range(i + 1, len(segs)):
            if labels[j] < 0:
                a, b = means[i], means[j]
                sim = float(a @ b / (np.linalg.norm(a) * np.linalg.norm(b) + 1e-9))
                if sim > 0.6:
                    labels[j] = nxt
        nxt += 1
    for s, lab in zip(segs, labels):
        s.label = lab
    return segs


def name_segments(segs: list[Segment]) -> None:
    if len(segs) == 1:
        segs[0].name = segs[0].name or tr("Canción")
        return
    counts: dict[int, int] = {}
    for s in segs:
        counts[s.label] = counts.get(s.label, 0) + 1
    energy_by_label = {lab: np.mean([s.energy for s in segs if s.label == lab]) for lab in counts}
    repeated = [lab for lab, c in counts.items() if c >= 2]
    chorus = max(repeated, key=lambda lab: energy_by_label[lab]) if repeated else None
    verse = None
    for s in segs:
        if s.label in repeated and s.label != chorus:
            verse = s.label
            break
    med = float(np.median([s.energy for s in segs]))
    names: dict[str, int] = {}

    def label_name(i: int, s: Segment) -> str:
        if s.is_solo:
            return "Solo de guitarra"
        if i == 0 and (counts[s.label] == 1 or s.energy < 0.8 * med):
            return "Intro"
        if i == len(segs) - 1 and (counts[s.label] == 1 or s.energy < 0.8 * med):
            return "Outro"
        if s.label == chorus:
            return "Estribillo"
        if s.label == verse:
            return "Verso"
        if counts[s.label] >= 2:
            return "Pre-estribillo" if s.energy < energy_by_label.get(chorus, 0) else "Riff"
        return "Riff" if s.energy >= med else "Puente"

    base = [label_name(i, s) for i, s in enumerate(segs)]
    total = {b: base.count(b) for b in base}
    for s, b in zip(segs, base):
        if total[b] > 1:
            names[b] = names.get(b, 0) + 1
            s.name = f"{tr(b)} {names[b]}"
        else:
            s.name = tr(b)
        s.kind = b


def mark_solos(segs: list[Segment], grid: an.BeatGrid, notes: list[Note],
               vocals: np.ndarray, lead: np.ndarray) -> None:
    """Solo = parte larga sin voz, con guitarra fuerte y muchas notas (solo en modo IA)."""
    v_rms = librosa.feature.rms(y=vocals, hop_length=an.HOP)[0]
    g_rms = librosa.feature.rms(y=lead, hop_length=an.HOP)[0]
    v_ref = np.percentile(v_rms, 95) + 1e-9
    g_ref = np.percentile(g_rms, 95) + 1e-9
    for s in segs:
        t0 = grid.tempo.time_at(s.start_bar * BAR) - grid.pad
        t1 = grid.tempo.time_at(s.end_bar * BAR) - grid.pad
        if t1 - t0 < 6:
            continue
        f0, f1 = int(max(0, t0) / an.FRAME_S), int(max(0, t1) / an.FRAME_S)
        voc = v_rms[f0:f1].mean() / v_ref if f1 > f0 else 1
        gtr = g_rms[f0:f1].mean() / g_ref if f1 > f0 else 0
        nn = sum(1 for n in notes if s.start_bar * BAR <= n.tick < s.end_bar * BAR)
        if voc < 0.18 and gtr > 0.45 and nn / (t1 - t0) >= 3.0:
            s.is_solo = True


def solo_events(segs: list[Segment], notes: list[Note]) -> list[tuple[int, str]]:
    ev = []
    for s in segs:
        if not s.is_solo:
            continue
        inside = [n.tick for n in notes if s.start_bar * BAR <= n.tick < s.end_bar * BAR]
        if len(inside) >= 4:
            ev += [(inside[0], "solo"), (inside[-1], "soloend")]
    return ev


def star_power_ranges(notes: list[Note], song_end_tick: int) -> list[tuple[int, int]]:
    """Frases de Star Power de 1-2 compases cada ~8-12 compases (siempre con notas dentro)."""
    if not notes:
        return []
    ticks = np.array([n.tick for n in notes])
    ranges = []
    rng = np.random.default_rng(len(notes))
    bar = int(ticks[0] // BAR) + 4
    last_bar = int(song_end_tick // BAR)
    while bar < last_bar - 2:
        best = None
        for b in range(bar, min(bar + 4, last_bar - 1)):
            for span in (1, 2):
                lo, hi = b * BAR, (b + span) * BAR
                cnt = int(((ticks >= lo) & (ticks < hi)).sum())
                if 4 <= cnt <= 18 and (best is None or abs(cnt - 8) < abs(best[2] - 8)):
                    best = (lo, hi, cnt)
        if best:
            ranges.append((best[0], best[1]))
            bar = int(best[1] // BAR) + int(rng.integers(7, 11))
        else:
            bar += 2
    return ranges


def apply_star_power(notes: list[Note], ranges: list[tuple[int, int]]) -> list[tuple[int, int]]:
    out = []
    for lo, hi in ranges:
        inside = [n for n in notes if lo <= n.tick < hi]
        if len(inside) >= 2:
            start = inside[0].tick
            end = inside[-1].tick + max(1, inside[-1].length)
            out.append((start, end - start))
    return out


def preview_start(segs: list[Segment], grid: an.BeatGrid, y_mix: np.ndarray) -> float:
    """Inicio de la vista previa (s, línea temporal con silencio): primer estribillo o parte más intensa."""
    for s in segs:
        if s.kind == "Estribillo":
            return grid.tempo.time_at(s.start_bar * BAR)
    rms = librosa.feature.rms(y=y_mix, hop_length=an.HOP)[0]
    win = int(20 / an.FRAME_S)
    if len(rms) <= win:
        return grid.pad
    cs = np.convolve(rms, np.ones(win), mode="valid")
    return float(np.argmax(cs) * an.FRAME_S + grid.pad)

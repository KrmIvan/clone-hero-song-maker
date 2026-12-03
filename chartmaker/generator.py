"""Generación de notas: cuantización al ritmo, trastes, acordes, sustains y dificultades."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import analysis as an
from .chart import HOPO_TICKS, OPEN, RES, Note

# (divisiones por pulso, nivel métrico, tolerancia en s) de más grueso a más fino
GRIDS = [(1, 0, 0.025), (2, 1, 0.025), (4, 2, 0.025), (3, 2, 0.025), (6, 3, 0.014), (8, 3, 0.012)]
FINEST = {"relajada": 3, "normal": 6, "intensa": 8}  # subdivisión más fina permitida


@dataclass
class GenOptions:
    chords: bool = True
    sustains: bool = True
    hopos: bool = True
    taps: bool = False
    open_notes: bool = False
    density: str = "normal"


def quantize(pos: float, period: float, strength: float, density: str = "normal") -> tuple[float, int] | None:
    """Ajusta una posición (en pulsos) a la rejilla musical más simple que encaje.

    Si el ataque no encaja en ninguna rejilla y es débil, se descarta (suele ser ruido,
    reverberación o un rasgueo); si es fuerte se lleva a la semicorchea/tresillo más cercano.
    """
    finest = FINEST.get(density, 6)
    for div, level, tol in GRIDS:
        if div > finest and div not in (3,):
            continue
        q = round(pos * div) / div
        if abs(q - pos) * period <= tol:
            return q, level
    if strength < 0.45:
        return None
    q4, q3 = round(pos * 4) / 4, round(pos * 3) / 3
    return (q4, 2) if abs(q4 - pos) <= abs(q3 - pos) else (q3, 2)


def _min_gap_filter(notes: list[Note], min_ticks: int) -> list[Note]:
    """Elimina la más débil de cada par de notas demasiado juntas."""
    out: list[Note] = []
    for n in notes:
        if out and n.tick - out[-1].tick < min_ticks:
            if n.strength > out[-1].strength:
                out[-1] = n
            continue
        out.append(n)
    return out


def build_expert(onsets: an.Onsets, grid: an.BeatGrid, pitches_fn, C: np.ndarray, opts: GenOptions) -> list[Note]:
    pad = grid.pad
    dens = an.DENSITY.get(opts.density, an.DENSITY["normal"])

    # 1) Cuantizar cada ataque al pulso de la canción
    raw: list[Note] = []
    for t, s in zip(onsets.times, onsets.strength):
        tp = t + pad
        qz = quantize(grid.beat_pos(tp), grid.beat_period(tp), float(s), opts.density)
        if qz is None:
            continue
        q, level = qz
        raw.append(Note(tick=int(round(q * RES)), frets=[0], strength=float(s), level=level))
    raw.sort(key=lambda n: (n.tick, -n.strength))
    dedup: list[Note] = []
    for n in raw:
        if dedup and dedup[-1].tick == n.tick:
            continue
        dedup.append(n)
    notes = _min_gap_filter(dedup, max(1, int(round(dens["min_beat"] * RES))))
    if not notes:
        return []

    # 2) Altura de cada nota (en la línea temporal original)
    tempo = grid.tempo
    times = np.array([tempo.time_at(n.tick) - pad for n in notes])
    next_times = np.append(times[1:], times[-1] + 0.5)
    pinfo = pitches_fn(times, next_times)
    for n, p in zip(notes, pinfo.pitch):
        n.pitch = float(p)

    _assign_frets(notes, times)
    if opts.chords:
        _add_chords(notes, pinfo.n_pcs)
    if opts.open_notes:
        _add_opens(notes)
    if opts.sustains:
        _add_sustains(notes, times, C, grid)
    _apply_hopo_tap(notes, tempo, opts)
    return notes


def _assign_frets(notes: list[Note], times: np.ndarray) -> None:
    """Contorno melódico -> trastes: la altura relativa dentro de una ventana local decide el traste."""
    pitches = np.array([n.pitch for n in notes])
    g_lo, g_hi = np.percentile(pitches, [10, 90])
    prev: Note | None = None
    for i, n in enumerate(notes):
        win = np.abs(times - times[i]) <= 6.0
        if win.sum() >= 6:
            lo, hi = np.percentile(pitches[win], [10, 90])
        else:
            lo, hi = g_lo, g_hi
        if hi - lo < 7:
            mid = (hi + lo) / 2
            lo, hi = mid - 3.5, mid + 3.5
        fret = int(np.clip(round(4 * (n.pitch - lo) / (hi - lo)), 0, 4))
        if prev is not None:
            d = n.pitch - prev.pitch
            pf = prev.frets[0]
            if abs(d) < 0.5:
                fret = pf  # misma nota -> mismo traste
            elif fret == pf:
                step = 1 if d > 0 else -1
                fret = pf + step if 0 <= pf + step <= 4 else pf - step
            elif np.sign(fret - pf) != np.sign(d):
                fret = int(np.clip(pf + (1 if d > 0 else -1), 0, 4))
            gap = n.tick - prev.tick
            if gap <= RES // 4 and abs(fret - pf) > 2:  # pasajes rápidos: saltos tocables
                fret = pf + 2 * int(np.sign(fret - pf))
        n.frets = [fret]
        prev = n


def _add_chords(notes: list[Note], n_pcs: np.ndarray) -> None:
    strengths = np.array([n.strength for n in notes])
    thr = np.percentile(strengths, 72)
    big = np.percentile(strengths, 94)
    max_chords = int(0.3 * len(notes))
    count = 0
    prev_shape: tuple[float, list[int]] | None = None
    for i, n in enumerate(notes):
        gap_prev = n.tick - notes[i - 1].tick if i else RES * 4
        gap_next = notes[i + 1].tick - n.tick if i + 1 < len(notes) else RES * 4
        same_as_prev_chord = prev_shape is not None and abs(prev_shape[0] - n.pitch) < 0.5 and gap_prev <= RES
        candidate = (
            n.level <= 1 and n.strength >= thr and n_pcs[i] >= 2 and gap_prev >= RES // 2 and gap_next >= RES // 4
        )
        if same_as_prev_chord and gap_next >= RES // 4:
            shape = list(prev_shape[1])
            if len(shape) == 3 and min(gap_prev, gap_next) < RES // 2:
                shape = shape[:2]
            n.frets = shape
            count += 1
            continue
        if candidate and count < max_chords:
            f = n.frets[0]
            if n.strength >= big and n.level == 0 and n.tick % (4 * RES) == 0:
                shape = [f, f + 1, f + 2] if f <= 2 else [f - 2, f - 1, f]
            else:
                shape = [f, f + 1] if f <= 3 else [f - 1, f]
            n.frets = shape
            prev_shape = (n.pitch, shape)
            count += 1
        else:
            prev_shape = None


def _add_opens(notes: list[Note]) -> None:
    pitches = np.array([n.pitch for n in notes])
    low = np.percentile(pitches, 8)
    for i in range(1, len(notes)):
        n, p = notes[i], notes[i - 1]
        if (len(n.frets) == 1 and n.pitch <= low and abs(n.pitch - p.pitch) < 0.5
                and n.tick - p.tick <= RES // 2 and p.frets[0] == 0):
            n.frets = [OPEN]
            if len(p.frets) == 1:
                p.frets = [OPEN]


def _sustain_limit(next_tick: int, tempo) -> int:
    """Último tick en que puede acabar un sustain: hueco de >= 1/4 de pulso y >= 60 ms antes de la siguiente nota."""
    ms_gap = next_tick - int(tempo.tick_at(tempo.time_at(next_tick) - 0.06))
    return next_tick - max(RES // 4, ms_gap)


def _add_sustains(notes: list[Note], times: np.ndarray, C: np.ndarray, grid: an.BeatGrid) -> None:
    tempo = grid.tempo
    for i, n in enumerate(notes):
        if i + 1 >= len(notes):
            next_tick = n.tick + 8 * RES
        else:
            next_tick = notes[i + 1].tick
        gap = next_tick - n.tick
        if gap < RES * 3 // 4:
            continue
        t = times[i]
        t_next = tempo.time_at(next_tick) - grid.pad
        end_t = an.sustain_end(C, t, n.pitch, t_next)
        end_tick = tempo.tick_at(end_t + grid.pad)
        end_tick = int(np.floor(end_tick / (RES / 4)) * (RES / 4))  # rejilla de semicorchea
        end_tick = min(end_tick, _sustain_limit(next_tick, tempo))
        length = end_tick - n.tick
        dur = tempo.time_at(end_tick) - tempo.time_at(n.tick)
        if length >= RES // 2 and dur >= 0.25:
            n.length = int(length)


def _apply_hopo_tap(notes: list[Note], tempo, opts: GenOptions) -> None:
    # Notas rápidas consecutivas -> tapping (solo notas simples)
    if opts.taps:
        run: list[Note] = []

        def flush():
            if len(run) >= 6:
                for m in run[1:]:
                    m.tap = True
            run.clear()

        for i, n in enumerate(notes):
            fast = i > 0 and tempo.time_at(n.tick) - tempo.time_at(notes[i - 1].tick) <= 0.11
            if fast and len(n.frets) == 1 and n.frets[0] != OPEN and len(notes[i - 1].frets) == 1:
                if not run:
                    run.append(notes[i - 1])
                run.append(n)
            else:
                flush()
        flush()
    if not opts.hopos:
        mark_natural_hopos_as_strums(notes)


def is_natural_hopo(prev: Note | None, n: Note) -> bool:
    if prev is None or len(n.frets) != 1:
        return False
    if n.tick - prev.tick > HOPO_TICKS:
        return False
    return not (len(prev.frets) == 1 and prev.frets[0] == n.frets[0])


def mark_natural_hopos_as_strums(notes: list[Note]) -> None:
    for i, n in enumerate(notes):
        n.force = (not n.tap) and is_natural_hopo(notes[i - 1] if i else None, n)


# ------------------------------------------------------------------ dificultades

def _select(src: list[Note], min_gap: int, target: int) -> list[Note]:
    import bisect

    chosen: list[Note] = []
    ticks: list[int] = []
    for n in sorted(src, key=lambda m: (min(m.level, 2), -m.strength)):
        if len(chosen) >= target:
            break
        i = bisect.bisect_left(ticks, n.tick)
        if (i < len(ticks) and ticks[i] - n.tick < min_gap) or (i > 0 and n.tick - ticks[i - 1] < min_gap):
            continue
        ticks.insert(i, n.tick)
        chosen.append(n)
    return sorted(chosen, key=lambda m: m.tick)


def _squeeze(frets: list[int], top: int) -> list[int]:
    out = sorted({OPEN if f == OPEN else int(round(f * top / 4)) for f in frets})
    if len(out) < len(frets) and OPEN not in out:
        # mantener acordes de 2 notas distintas tras comprimir
        out = sorted({out[0], min(top, out[0] + 1)}) if out[0] < top else [top - 1, top]
    return out


def _fix_sustains(notes: list[Note], tempo) -> None:
    for i, n in enumerate(notes):
        if not n.length:
            continue
        nxt = notes[i + 1].tick if i + 1 < len(notes) else None
        if nxt is not None:
            n.length = max(0, min(n.length, _sustain_limit(nxt, tempo) - n.tick))
        if n.length < RES // 2 or tempo.time_at(n.tick + n.length) - tempo.time_at(n.tick) < 0.25:
            n.length = 0


def reduce_difficulty(expert: list[Note], diff: str, tempo, hopos: bool) -> list[Note]:
    if diff == "Expert":
        return expert
    import copy

    src = [copy.copy(n) for n in expert]
    for n in src:
        n.frets = list(n.frets)
        n.tap = False
    # Selección por prioridad: primero pulsos, luego corcheas, luego el resto; dentro de cada
    # nivel, los ataques más fuertes. Se añade respetando la separación mínima hasta el objetivo.
    min_gap, ratio = {"Hard": (RES // 3, 0.72), "Medium": (RES // 2, 0.48), "Easy": (RES, 0.28)}[diff]
    target = max(1, int(round(ratio * len(src))))
    out = _select(src, min_gap, target)
    if diff == "Hard":
        for n in out:
            if len(n.frets) > 2:
                n.frets = n.frets[:2]
    elif diff == "Medium":
        for n in out:
            n.frets = _squeeze(n.frets[:2], 3)
    else:  # Easy
        for n in out:
            n.frets = [OPEN] if OPEN in n.frets else [_squeeze([min(n.frets)], 2)[0]]
    # Recuperar contorno: notas distintas que quedaron en el mismo traste
    top = {"Hard": 4, "Medium": 3, "Easy": 2}[diff]
    for i in range(1, len(out)):
        p, n = out[i - 1], out[i]
        if len(n.frets) == 1 and len(p.frets) == 1 and n.frets == p.frets and abs(n.pitch - p.pitch) >= 1 \
                and n.frets[0] != OPEN:
            step = 1 if n.pitch > p.pitch else -1
            f = n.frets[0] + step
            if 0 <= f <= top:
                n.frets = [f]
    _fix_sustains(out, tempo)
    if hopos:
        for n in out:
            n.force = False
    else:
        mark_natural_hopos_as_strums(out)
    return out


def chart_difficulty_rating(notes: list[Note], tempo) -> int:
    if len(notes) < 2:
        return 1
    dur = tempo.time_at(notes[-1].tick) - tempo.time_at(notes[0].tick)
    nps = len(notes) / max(dur, 1.0)
    for lvl, lim in enumerate([1.5, 2.5, 3.5, 4.5, 5.5, 7.0], start=0):
        if nps < lim:
            return lvl
    return 6

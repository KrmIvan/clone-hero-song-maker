"""Análisis musical: pulso/tempo, ataques (onsets), altura y energía."""

from __future__ import annotations

from dataclasses import dataclass

import librosa
import numpy as np

from .chart import RES, TempoMap

SR = 22050
HOP = 256
FRAME_S = HOP / SR

# Preajustes de densidad de notas: umbral de pico, separación mínima (ms) y rejilla mínima (fracción de pulso)
DENSITY = {
    "relajada": dict(delta=0.11, min_ms=120, min_beat=1 / 2),
    "normal": dict(delta=0.065, min_ms=85, min_beat=1 / 4),
    "intensa": dict(delta=0.04, min_ms=65, min_beat=1 / 6),
}


# ------------------------------------------------------------------ precisión de ataques

ATTACK_HOP = 32
ATTACK_BIAS = 0.004  # s, sesgo medido con audio sintético (ventana de 256 muestras)


def attack_curve(y: np.ndarray) -> np.ndarray:
    """Derivada del log-RMS con resolución de ~1,5 ms: su máximo marca el inicio real del sonido."""
    rms = librosa.feature.rms(y=y, frame_length=256, hop_length=ATTACK_HOP)[0]
    d = np.diff(np.log(rms + 1e-5), prepend=np.log(rms[0] + 1e-5))
    return np.convolve(d, np.ones(3) / 3, mode="same")


def refine_times(times: np.ndarray, curve: np.ndarray, back: float = 0.07, fwd: float = 0.01) -> np.ndarray:
    """Mueve cada instante detectado al ataque real más cercano (la envolvente de librosa llega tarde)."""
    out = np.empty(len(times))
    step = ATTACK_HOP / SR
    for i, t in enumerate(times):
        c = int(t / step)
        lo, hi = max(0, c - int(back / step)), min(len(curve), c + int(fwd / step) + 1)
        out[i] = ((lo + int(np.argmax(curve[lo:hi]))) * step + ATTACK_BIAS) if hi > lo else t
    return out


# ------------------------------------------------------------------ pulso

@dataclass
class BeatGrid:
    tempo: TempoMap
    pad: float               # segundos de silencio añadidos al inicio del audio
    beat_times: np.ndarray   # tiempos de cada pulso (línea temporal con silencio) desde el tick 0
    bpm: float
    constant: bool

    def beat_pos(self, t_padded: float) -> float:
        """Posición en pulsos (float) de un instante de la línea temporal con silencio."""
        return self.tempo.tick_at(t_padded) / RES

    def beat_period(self, t_padded: float) -> float:
        return 60.0 / self.tempo.bpm_at(self.tempo.tick_at(t_padded))


def _refine_constant(env: np.ndarray, p0: float) -> tuple[float, float]:
    """Busca el periodo y la fase exactos que mejor alinean una rejilla constante con los ataques.

    El tracker de librosa cuantiza el periodo a frames (~1,5 % de error); esto lo corrige
    al microsegundo para canciones grabadas a tempo fijo.
    """
    env_t = librosa.frames_to_time(np.arange(len(env)), sr=SR, hop_length=HOP)
    dur = env_t[-1]
    e = env / (env.max() + 1e-9)

    def search(periods, n_phase):
        best = (-1.0, p0, 0.0)
        for P in periods:
            n = int(dur / P)
            phases = np.linspace(0, P, n_phase, endpoint=False)
            pts = phases[:, None] + P * np.arange(n)[None, :]
            sc = np.interp(pts, env_t, e).mean(axis=1)
            i = int(np.argmax(sc))
            if sc[i] > best[0]:
                best = (float(sc[i]), float(P), float(phases[i]))
        return best

    _, P, phi = search(p0 * (1 + np.linspace(-0.035, 0.035, 351)), 96)
    _, P, phi = search(P * (1 + np.linspace(-0.0006, 0.0006, 121)), 384)
    return P, phi


@dataclass
class BeatTrack:
    beats: np.ndarray
    constant: bool
    period: float
    phase0: float  # instante de un pulso de referencia (solo tempo constante)


def _normalize_octave(beats: np.ndarray) -> np.ndarray:
    """Lleva el tempo al rango 75-190 BPM duplicando o dividiendo los pulsos."""
    if len(beats) < 4:
        return beats
    bpm = 60.0 / np.median(np.diff(beats))
    while bpm < 75:
        mids = (beats[:-1] + beats[1:]) / 2
        beats = np.sort(np.concatenate([beats, mids]))
        bpm *= 2
    while bpm > 190:
        beats = beats[::2]
        bpm /= 2
    return beats


def _clean_beats(beats: np.ndarray) -> np.ndarray:
    """Inserta pulsos que el tracker se saltó y quita los duplicados (intervalos anómalos)."""
    from scipy.ndimage import median_filter

    if len(beats) < 4:
        return beats
    ibi = np.diff(beats)
    local = median_filter(ibi, size=min(9, len(ibi)), mode="nearest")
    out = [float(beats[0])]
    for b, m in zip(beats[1:], local):
        d = b - out[-1]
        if d < 0.6 * m:
            continue
        n_missing = int(round(d / m)) - 1
        if d > 1.6 * m and n_missing > 0:
            out += list(out[-1] + d * np.arange(1, n_missing + 1) / (n_missing + 1))
        out.append(float(b))
    return np.array(out)


def detect_beats(y_rhythm: np.ndarray, sr: int = SR) -> BeatTrack:
    env = librosa.onset.onset_strength(y=y_rhythm, sr=sr, hop_length=HOP, aggregate=np.median)
    _, beats = librosa.beat.beat_track(onset_envelope=env, sr=sr, hop_length=HOP, units="time")
    beats = _normalize_octave(np.asarray(beats, dtype=float))
    if len(beats) < 8:
        return BeatTrack(np.arange(0.5, len(y_rhythm) / sr, 0.5), True, 0.5, 0.5)
    p0 = float(np.median(np.diff(beats)))
    P, phi = _refine_constant(env, p0)
    # ¿Siguen los pulsos de librosa una rejilla constante? (dispersión circular de la desviación)
    theta = 2 * np.pi * ((beats - phi) / P)
    R = float(np.abs(np.mean(np.exp(1j * theta))))
    spread = np.sqrt(max(0.0, -2 * np.log(max(R, 1e-9)))) * P / (2 * np.pi)
    curve = attack_curve(y_rhythm)
    if spread < 0.03:
        # La envolvente llega tarde: corregir la fase con los ataques reales de los golpes del pulso.
        grid_pts = phi + P * np.arange(int((len(y_rhythm) / sr - phi) / P))
        grid_pts = grid_pts[grid_pts > 0.1]
        dev = refine_times(grid_pts + 0.03, curve, back=0.09, fwd=0.01) - grid_pts
        dev = dev[np.abs(dev) < 0.06]
        if len(dev) >= 8:
            phi += float(np.median(dev))
        return BeatTrack(beats, True, P, phi)
    # Tempo variable: reparar pulsos perdidos/duplicados, ajustar cada uno al ataque real y suavizar.
    beats = _clean_beats(beats)
    refined = np.maximum.accumulate(refine_times(beats + 0.03, curve, back=0.09, fwd=0.01))
    refined = _clean_beats(refined)
    ibi = np.diff(refined)
    ibi_s = np.convolve(np.pad(ibi, 2, mode="edge"), np.ones(5) / 5, mode="valid")
    refined = np.concatenate([[refined[0]], refined[0] + np.cumsum(ibi_s)])
    return BeatTrack(refined, False, float(np.median(ibi_s)), float(refined[0]))


def downbeat_phase(y_rhythm: np.ndarray, beats: np.ndarray, sr: int = SR) -> int:
    """Estima qué pulso (0..3) es el primer tiempo fuerte del compás usando energía grave y cambios armónicos."""
    if len(beats) < 8:
        return 0
    S = np.abs(librosa.stft(y_rhythm, n_fft=2048, hop_length=HOP))
    freqs = librosa.fft_frequencies(sr=sr, n_fft=2048)
    low = S[freqs < 150].sum(axis=0)
    low_flux = np.maximum(0, np.diff(low, prepend=low[0]))
    frames = np.clip(librosa.time_to_frames(beats, sr=sr, hop_length=HOP), 0, len(low_flux) - 1)
    vals = np.array([low_flux[max(0, f - 2):f + 3].max() for f in frames])
    chroma = librosa.feature.chroma_stft(S=S**2, sr=sr)
    cf = np.clip(frames, 0, chroma.shape[1] - 1)
    seg = np.array([chroma[:, cf[i]:cf[i + 1]].mean(axis=1) if cf[i + 1] > cf[i] else chroma[:, cf[i]]
                    for i in range(len(cf) - 1)])
    change = np.concatenate([[0], np.linalg.norm(np.diff(seg, axis=0), axis=1), [0]])[: len(beats)]
    vals = vals / (vals.max() + 1e-9) + 0.5 * change / (change.max() + 1e-9)
    scores = [vals[p::4].mean() for p in range(4)]
    return int(np.argmax(scores))


def build_grid(bt: BeatTrack, song_dur: float, first_event: float, phase: int,
               lead_in: float = 2.5) -> BeatGrid:
    """Crea el mapa de tempo y decide cuánto silencio añadir delante del audio.

    El silencio garantiza (1) margen antes de la primera nota y (2) que el primer
    tiempo fuerte caiga justo al inicio de un compás de 4/4. ``phase`` es el índice
    (0..3) del primer tiempo fuerte dentro de ``bt.beats``.
    """
    period = bt.period
    if bt.constant:
        # Rejilla ideal: un único BPM, como una grabación con metrónomo.
        ref_idx = int(np.round((bt.beats[phase] - bt.phase0) / period))  # índice del tiempo fuerte
        n0 = int(np.floor((first_event - bt.phase0) / period + 1e-9))
        beats = bt.phase0 + period * np.arange(n0, int(np.ceil((song_dur - bt.phase0) / period)) + 2)
        phase = (ref_idx - n0) % 4
    else:
        beats = bt.beats
        if first_event < beats[0]:
            n_pre = int(np.ceil((beats[0] - first_event) / (beats[1] - beats[0])))
            pre = beats[0] - (beats[1] - beats[0]) * np.arange(n_pre, 0, -1)
            beats = np.concatenate([pre, beats])
            phase = (phase + n_pre) % 4
        step_end = beats[-1] - beats[-2]
        tail = beats[-1] + step_end * np.arange(1, int(np.ceil((song_dur - beats[-1]) / step_end)) + 2)
        beats = np.concatenate([beats, tail])

    p_first = float(beats[1] - beats[0])
    b0 = float(beats[0])
    need = b0 + max(0.0, lead_in - first_event)  # el primer evento debe quedar en >= lead_in
    k = max(1, int(np.ceil(need / p_first - 1e-9)))
    k += (-(k + phase)) % 4  # el primer tiempo fuerte en inicio de compás
    pad = k * p_first - b0

    markers = [(0, int(round(60000.0 / p_first)))]
    for j in range(len(beats) - 1):
        ibi = beats[j + 1] - beats[j]
        markers.append(((k + j) * RES, int(round(60000.0 / ibi))))
    tempo = TempoMap(markers)
    total_beats = k + len(beats)
    beat_times = np.array([tempo.time_at(m * RES) for m in range(total_beats)])
    return BeatGrid(tempo=tempo, pad=pad, beat_times=beat_times, bpm=60.0 / period, constant=bt.constant)


# ------------------------------------------------------------------ ataques

@dataclass
class Onsets:
    times: np.ndarray      # segundos (línea temporal original)
    strength: np.ndarray   # 0..1


def onset_envelope(y: np.ndarray, sr: int = SR, fmax: float = 6000.0) -> np.ndarray:
    S = librosa.feature.melspectrogram(y=y, sr=sr, hop_length=HOP, n_mels=96, fmax=fmax)
    env = librosa.onset.onset_strength(S=librosa.power_to_db(S), sr=sr, hop_length=HOP, max_size=3)
    return env / (np.percentile(env, 99.5) + 1e-9)


def detect_onsets(env: np.ndarray, y: np.ndarray, density: str = "normal",
                  y_attack: np.ndarray | None = None) -> Onsets:
    p = DENSITY.get(density, DENSITY["normal"])
    wait = max(1, int(round(p["min_ms"] / 1000 / FRAME_S)))
    frames = librosa.onset.onset_detect(
        onset_envelope=env, sr=SR, hop_length=HOP, backtrack=False,
        pre_max=3, post_max=3, pre_avg=12, post_avg=12, delta=p["delta"], wait=wait, normalize=False,
    )
    rms = librosa.feature.rms(y=y, hop_length=HOP)[0]
    rms_db = librosa.amplitude_to_db(rms, ref=np.max)
    keep = [f for f in frames if rms_db[min(f + 2, len(rms_db) - 1)] > -38]
    frames = np.array(keep, dtype=int)
    times = librosa.frames_to_time(frames, sr=SR, hop_length=HOP)
    strength = np.clip(env[frames], 0, 1.5) / 1.5 if len(frames) else np.array([])
    if len(times):
        times = refine_times(times, attack_curve(y if y_attack is None else y_attack))
        order = np.argsort(times)
        times, strength = times[order], strength[order]
        keep = np.ones(len(times), bool)
        for i in range(1, len(times)):  # dos detecciones del mismo ataque
            if times[i] - times[i - 1] < 0.03:
                if strength[i] > strength[i - 1]:
                    keep[i - 1] = False
                else:
                    keep[i] = False
        times, strength = times[keep], strength[keep]
    return Onsets(times=times, strength=strength)


# ------------------------------------------------------------------ altura

@dataclass
class PitchInfo:
    pitch: np.ndarray       # MIDI estimado (float)
    confidence: np.ndarray
    n_pcs: np.ndarray       # número de clases de altura destacadas (acordes)


CQT_FMIN = librosa.note_to_hz("E2")
CQT_BINS = 60


def compute_cqt(y_harm: np.ndarray) -> np.ndarray:
    C = np.abs(librosa.cqt(y_harm, sr=SR, hop_length=HOP, fmin=CQT_FMIN, n_bins=CQT_BINS + 24, bins_per_octave=12))
    return C


def estimate_pitches(C: np.ndarray, times: np.ndarray, next_times: np.ndarray) -> PitchInfo:
    n = len(times)
    pitch = np.zeros(n)
    conf = np.zeros(n)
    npcs = np.zeros(n, dtype=int)
    last = C.shape[1] - 1
    midi0 = librosa.hz_to_midi(CQT_FMIN)
    for i, (t, tn) in enumerate(zip(times, next_times)):
        f0 = min(last, int((t + 0.02) / FRAME_S))
        f1 = min(last, max(f0 + 1, int((min(tn, t + 0.16)) / FRAME_S)))
        spec = C[:, f0:f1 + 1].mean(axis=1)
        sal = spec[:CQT_BINS].copy()
        for h, w in ((12, 0.5), (19, 0.33), (24, 0.25)):
            sal += w * spec[h:h + CQT_BINS]
        b = int(np.argmax(sal))
        pitch[i] = midi0 + b
        conf[i] = sal[b] / (sal.sum() + 1e-9)
        chroma = np.zeros(12)
        for k in range(CQT_BINS):
            chroma[k % 12] += spec[k]
        chroma /= chroma.max() + 1e-9
        npcs[i] = int((chroma > 0.55).sum())
    return PitchInfo(pitch=pitch, confidence=conf, n_pcs=npcs)


def sustain_end(C: np.ndarray, t: float, pitch: float, limit: float) -> float:
    """Momento en que se apaga la nota (energía en su banda < 30% del pico)."""
    last = C.shape[1] - 1
    b = int(round(pitch - librosa.hz_to_midi(CQT_FMIN)))
    lo, hi = max(0, b - 1), min(C.shape[0], b + 2)
    f0 = min(last, int(t / FRAME_S))
    f1 = min(last, int(limit / FRAME_S))
    if f1 <= f0 + 2:
        return t
    band = C[lo:hi, f0:f1 + 1].sum(axis=0)
    peak_i = int(np.argmax(band[: max(3, int(0.12 / FRAME_S))]))
    peak = band[peak_i]
    below = np.nonzero(band[peak_i:] < 0.3 * peak)[0]
    end_f = f0 + peak_i + (below[0] if len(below) else len(band) - 1 - peak_i)
    return end_f * FRAME_S

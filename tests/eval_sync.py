"""Lee un notes.chart generado y mide la sincronía de las notas frente a los tiempos reales."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from chartmaker.chart import TempoMap  # noqa: E402


def parse_chart(path: Path):
    text = path.read_text(encoding="utf-8")
    sections = dict(re.findall(r"\[(\w+)\]\s*\{(.*?)\}", text, re.S))
    markers = [(int(t), int(b)) for t, b in re.findall(r"(\d+) = B (\d+)", sections["SyncTrack"])]
    tempo = TempoMap(markers)
    tracks = {}
    for name, body in sections.items():
        if name.endswith("Single"):
            ticks = sorted({int(t) for t, f in re.findall(r"(\d+) = N (\d) ", body) if int(f) in (0, 1, 2, 3, 4, 7)})
            tracks[name] = ticks
    return tempo, tracks, sections


def evaluate(chart: Path, truth_json: Path, pad: float | None = None, tol=0.035):
    tempo, tracks, _ = parse_chart(chart)
    truth = np.array([n["time"] for n in json.loads(truth_json.read_text())["notes"]])
    ticks = tracks["ExpertSingle"]
    times = np.array([tempo.time_at(t) for t in ticks])
    if pad is None:  # el silencio añadido: se estima con la mejor alineación posible
        cands = np.arange(0, 8, 0.0005)
        pad = min(cands, key=lambda p: np.mean(np.min(np.abs((times - p)[:, None] - truth[None]), axis=1) < tol) * -1)
    times = times - pad
    d = (times[:, None] - truth[None])
    nearest = np.abs(d).min(axis=1)
    hits = nearest < tol
    recall = np.mean(np.abs(d).min(axis=0) < tol)
    errs = d[np.arange(len(times)), np.abs(d).argmin(axis=1)][hits] * 1000
    return {
        "notas_chart": len(times), "notas_reales": len(truth),
        "precision": round(float(hits.mean()), 3), "recall": round(float(recall), 3),
        "error_medio_ms": round(float(errs.mean()), 2), "error_abs_medio_ms": round(float(np.abs(errs).mean()), 2),
        "error_max_ms": round(float(np.abs(errs).max()), 2), "pad": pad,
    }


if __name__ == "__main__":
    print(evaluate(Path(sys.argv[1]), Path(sys.argv[2]), float(sys.argv[3]) if len(sys.argv) > 3 else None))

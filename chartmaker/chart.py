"""Modelo de chart, mapa de tempo y escritura de notes.chart / song.ini."""

from __future__ import annotations

import bisect
from dataclasses import dataclass, field
from pathlib import Path

RES = 192  # ticks por negra (estándar de Clone Hero)
HOPO_TICKS = (65 * RES) // 192  # umbral de HOPO natural en .chart

DIFFICULTIES = ["Expert", "Hard", "Medium", "Easy"]
OPEN = 7
FORCE = 5
TAP = 6


class TempoMap:
    """Conversión tick <-> segundos a partir de marcas de tempo (tick, milli-BPM).

    Usa exactamente los valores redondeados que se escriben en el .chart, de modo
    que los tiempos que calculamos coinciden con los que calcula Clone Hero.
    """

    def __init__(self, markers: list[tuple[int, int]]):
        markers = sorted(markers)
        if not markers or markers[0][0] != 0:
            raise ValueError("El mapa de tempo debe empezar en el tick 0")
        clean: list[tuple[int, int]] = []
        for tick, mbpm in markers:
            if clean and clean[-1][0] == tick:
                clean[-1] = (tick, mbpm)
            elif clean and clean[-1][1] == mbpm:
                continue
            else:
                clean.append((tick, mbpm))
        self.markers = clean
        self.ticks = [m[0] for m in clean]
        self.times = [0.0]
        for (t0, b0), (t1, _) in zip(clean, clean[1:]):
            self.times.append(self.times[-1] + (t1 - t0) * 60000.0 / (b0 * RES))

    def time_at(self, tick: float) -> float:
        i = max(0, bisect.bisect_right(self.ticks, tick) - 1)
        t0, b0 = self.markers[i]
        return self.times[i] + (tick - t0) * 60000.0 / (b0 * RES)

    def tick_at(self, time: float) -> float:
        i = max(0, bisect.bisect_right(self.times, time) - 1)
        t0, b0 = self.markers[i]
        return t0 + (time - self.times[i]) * b0 * RES / 60000.0

    def bpm_at(self, tick: float) -> float:
        i = max(0, bisect.bisect_right(self.ticks, tick) - 1)
        return self.markers[i][1] / 1000.0


@dataclass
class Note:
    tick: int
    frets: list[int]
    length: int = 0
    force: bool = False
    tap: bool = False
    # Datos de análisis (no se escriben)
    strength: float = 0.0
    pitch: float = 0.0
    level: int = 0  # nivel métrico: 0 negra, 1 corchea, 2 semicorchea/tresillo, 3 más fino


@dataclass
class Track:
    notes: list[Note] = field(default_factory=list)
    star_power: list[tuple[int, int]] = field(default_factory=list)
    events: list[tuple[int, str]] = field(default_factory=list)


@dataclass
class ChartMeta:
    name: str
    artist: str
    album: str = ""
    year: str = ""
    genre: str = ""
    charter: str = "Clone Hero Song Maker"
    music_stream: str = "song.ogg"
    preview_start: float = 0.0
    song_length_ms: int = 0
    difficulty: int = 3
    video_start_ms: int = 0
    has_video: bool = False
    loading_phrase: str = "Chart generado automáticamente con Clone Hero Song Maker"


def _q(s: str) -> str:
    return s.replace('"', "'").replace("\n", " ").strip()


def write_chart(path: Path, meta: ChartMeta, tempo: TempoMap, time_sigs: list[tuple[int, int]],
                sections: list[tuple[int, str]], tracks: dict[str, Track]) -> None:
    lines: list[str] = []
    a = lines.append
    a("[Song]")
    a("{")
    a(f'  Name = "{_q(meta.name)}"')
    a(f'  Artist = "{_q(meta.artist)}"')
    a(f'  Charter = "{_q(meta.charter)}"')
    if meta.album:
        a(f'  Album = "{_q(meta.album)}"')
    if meta.year:
        a(f'  Year = ", {_q(meta.year)}"')
    a("  Offset = 0")
    a(f"  Resolution = {RES}")
    a("  Player2 = bass")
    a(f"  Difficulty = {meta.difficulty}")
    a(f"  PreviewStart = {meta.preview_start:.3f}")
    a("  PreviewEnd = 0")
    a(f'  Genre = "{_q(meta.genre or "rock")}"')
    a('  MediaType = "cd"')
    a(f'  MusicStream = "{meta.music_stream}"')
    a("}")
    a("[SyncTrack]")
    a("{")
    sync = [(t, 0, f"TS {n}") for t, n in time_sigs] + [(t, 1, f"B {b}") for t, b in tempo.markers]
    for tick, _, txt in sorted(sync):
        a(f"  {tick} = {txt}")
    a("}")
    a("[Events]")
    a("{")
    for tick, name in sorted(sections):
        a(f'  {tick} = E "section {_q(name)}"')
    a("}")
    for diff in DIFFICULTIES:
        track = tracks.get(diff)
        if track is None or not track.notes:
            continue
        rows: list[tuple[int, int, str]] = []
        for n in track.notes:
            for f in sorted(set(n.frets)):
                rows.append((n.tick, 0, f"N {f} {n.length}"))
            if n.tap:
                rows.append((n.tick, 0, f"N {TAP} 0"))
            elif n.force:
                rows.append((n.tick, 0, f"N {FORCE} 0"))
        for tick, length in track.star_power:
            rows.append((tick, 1, f"S 2 {length}"))
        for tick, text in track.events:
            rows.append((tick, 2, f"E {text}"))
        a(f"[{diff}Single]")
        a("{")
        for tick, _, txt in sorted(rows, key=lambda r: (r[0], r[1])):
            a(f"  {tick} = {txt}")
        a("}")
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def write_song_ini(path: Path, meta: ChartMeta) -> None:
    fields = {
        "name": meta.name,
        "artist": meta.artist,
        "album": meta.album,
        "genre": meta.genre or "rock",
        "year": meta.year,
        "charter": meta.charter,
        "song_length": str(meta.song_length_ms),
        "diff_guitar": str(meta.difficulty),
        "diff_band": str(meta.difficulty),
        "preview_start_time": str(int(meta.preview_start * 1000)),
        "delay": "0",
        "loading_phrase": meta.loading_phrase,
    }
    if meta.has_video:
        fields["video_start_time"] = str(meta.video_start_ms)
    body = "[song]\n" + "".join(f"{k} = {_q(v)}\n" for k, v in fields.items() if v != "")
    path.write_text(body, encoding="utf-8")

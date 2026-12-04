"""Orquestador: de un enlace o archivo de audio a una carpeta de canción lista para Clone Hero."""

from __future__ import annotations

import re
import shutil
import tempfile
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import librosa
import numpy as np

from . import analysis as an
from . import media, structure
from .chart import ChartMeta, Track, write_chart, write_song_ini
from .generator import GenOptions, build_expert, chart_difficulty_rating, reduce_difficulty
from .i18n import tr

OUT_SR = 44100


@dataclass
class Options:
    source: str
    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    difficulties: list[str] = field(default_factory=lambda: ["Expert", "Hard", "Medium", "Easy"])
    star_power: bool = True
    sections: bool = True
    sustains: bool = True
    hopos: bool = True
    chords: bool = True
    solos: bool = True
    open_notes: bool = False
    taps: bool = False
    precise: bool = False
    density: str = "normal"
    background: str = "none"        # none | youtube | file
    background_file: str = ""
    cover_file: str = ""
    out_dir: str = ""


@dataclass
class Result:
    folder: Path
    bpm: float
    pad: float
    notes_per_diff: dict[str, int]
    sections: list[str]
    seconds: float
    warnings: list[str]


class Cancelled(Exception):
    pass


def safe_name(s: str) -> str:
    s = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", s).strip().rstrip(".")
    return s[:120] or "Cancion"


def _mono22(audio: np.ndarray) -> np.ndarray:
    return librosa.resample(audio.mean(axis=0), orig_sr=OUT_SR, target_sr=an.SR, res_type="soxr_hq")


def generate(opts: Options, progress: Callable[[float, str], None] | None = None,
             cancel: Callable[[], bool] | None = None) -> Result:
    t_start = time.time()
    warnings: list[str] = []

    def step(frac: float, msg: str):
        if cancel and cancel():
            raise Cancelled()
        if progress:
            progress(frac, msg)

    work = Path(tempfile.mkdtemp(prefix="chmake_"))
    try:
        # ---------------------------------------------------------- 1. audio
        video_src: Path | None = None
        src = opts.source.strip().strip('"')
        if media.is_url(src):
            step(0.01, tr("Descargando de YouTube…"))
            audio_path, info = media.download_youtube_audio(
                src, work, progress=lambda f: step(0.01 + 0.10 * f, tr("Descargando de YouTube… {pct}%", pct=int(f * 100))))
            if opts.background == "youtube":
                step(0.11, tr("Descargando el vídeo de fondo…"))
                try:
                    video_src = media.download_youtube_video(
                        src, work, progress=lambda f: step(0.11 + 0.03 * f, tr("Descargando el vídeo… {pct}%", pct=int(f * 100))))
                except Cancelled:
                    raise
                except Exception as e:
                    warnings.append(tr("No se pudo descargar el vídeo de fondo ({err}).", err=str(e)[:80]))
        else:
            audio_path = Path(src)
            if not audio_path.exists():
                raise FileNotFoundError(tr("No existe el archivo: {path}", path=audio_path))
            info = media.info_from_file(audio_path)
        title = opts.title or info.title or tr("Canción")
        artist = opts.artist or info.artist or tr("Desconocido")

        step(0.145, tr("Leyendo audio…"))
        audio = media.decode_audio(audio_path, sr=OUT_SR)
        song_dur = audio.shape[1] / OUT_SR
        if song_dur < 10:
            raise ValueError(tr("El audio dura menos de 10 segundos."))
        y_mix = _mono22(audio)

        # ---------------------------------------------------------- 2. fuentes
        vocals = None
        if opts.precise:
            from . import stems

            if not stems.available():
                raise RuntimeError(tr("El modo preciso necesita PyTorch y Demucs (vuelve a ejecutar el instalador)."))
            step(0.16, tr("Separando instrumentos con IA ({dev})… puede tardar", dev=stems.device_name()))
            st = stems.separate(audio, OUT_SR, progress=lambda f: step(0.16 + 0.42 * f,
                                tr("Separando instrumentos con IA… {pct}%", pct=int(f * 100))))
            step(0.59, tr("Preparando pistas separadas…"))
            g = _mono22(st["guitar"])
            other = _mono22(st["other"] + st["piano"])
            e_g, e_o = float(np.sqrt(np.mean(g ** 2))), float(np.sqrt(np.mean(other ** 2)))
            if e_g < 0.35 * e_o:
                lead = g + other
                warnings.append(tr("Poca guitarra detectada: se sigue también a teclados/sintetizadores."))
            else:
                lead = g
            y_rhythm = _mono22(st["drums"] + 0.5 * st["bass"])
            vocals = _mono22(st["vocals"])
            lead_harm = lead
            env = an.onset_envelope(lead)
        else:
            step(0.2, tr("Analizando el sonido…"))
            y_harm, y_perc = librosa.effects.hpss(y_mix, margin=1.5)
            lead, lead_harm, y_rhythm = y_mix, y_harm, y_perc
            env = 0.65 * an.onset_envelope(y_harm) + 0.35 * an.onset_envelope(y_perc, fmax=4000)
            env = env / (np.percentile(env, 99.5) + 1e-9)

        # ---------------------------------------------------------- 3. ritmo
        step(0.62, tr("Detectando el pulso y el tempo…"))
        bt = an.detect_beats(y_rhythm)
        onsets = an.detect_onsets(env, lead, opts.density)
        if len(onsets.times) < 8:
            raise ValueError(tr("No se han detectado suficientes notas en el audio."))
        phase = an.downbeat_phase(y_rhythm, bt.beats)
        grid = an.build_grid(bt, song_dur, float(onsets.times[0]), phase)

        # ---------------------------------------------------------- 4. notas
        step(0.7, tr("Calculando alturas y creando notas…"))
        C = an.compute_cqt(lead_harm)
        gen = GenOptions(chords=opts.chords, sustains=opts.sustains, hopos=opts.hopos,
                         taps=opts.taps, open_notes=opts.open_notes, density=opts.density)
        expert = build_expert(onsets, grid, lambda t, tn: an.estimate_pitches(C, t, tn), C, gen)
        if not expert:
            raise ValueError(tr("No se han podido generar notas."))

        diffs = [d for d in ["Expert", "Hard", "Medium", "Easy"] if d in opts.difficulties] or ["Expert"]
        tracks: dict[str, Track] = {d: Track(notes=reduce_difficulty(expert, d, grid.tempo, opts.hopos)) for d in diffs}

        # ---------------------------------------------------------- 5. estructura
        step(0.8, tr("Buscando secciones, solos y Star Power…"))
        segs = structure.find_segments(y_mix, C, grid, song_dur)
        if opts.precise and opts.solos and vocals is not None:
            structure.mark_solos(segs, grid, expert, vocals, lead)
        structure.name_segments(segs)
        sections = [(s.start_bar * structure.BAR, s.name) for s in segs] if opts.sections else []
        end_tick = int(grid.tempo.tick_at(song_dur + grid.pad))
        if opts.star_power:
            sp = structure.star_power_ranges(expert, end_tick)
            for track in tracks.values():
                track.star_power = structure.apply_star_power(track.notes, sp)
        if opts.precise and opts.solos:
            for track in tracks.values():
                track.events = structure.solo_events(segs, track.notes)
        prev_t = structure.preview_start(segs, grid, y_mix)

        # ---------------------------------------------------------- 6. escribir
        step(0.86, tr("Escribiendo la canción…"))
        out_root = Path(opts.out_dir or Path.home() / "CloneHeroSongs")
        out_root.mkdir(parents=True, exist_ok=True)
        final = out_root / safe_name(f"{artist} - {title}")
        if final.exists():
            i = 2
            while (out_root / f"{final.name} ({i})").exists():
                i += 1
            final = out_root / f"{final.name} ({i})"
        # Se escribe en una carpeta temporal y se renombra al final: si algo falla,
        # no queda una canción a medias dentro de la carpeta de Clone Hero.
        folder = work / "out"
        folder.mkdir()

        pad_samples = int(round(grid.pad * OUT_SR))
        padded = np.concatenate([np.zeros((audio.shape[0], pad_samples), dtype=np.float32), audio], axis=1)
        media.write_ogg(padded, OUT_SR, folder / "song.ogg")

        cover = opts.cover_file or info.cover_bytes
        media.make_album_png(folder / "album.png", cover, title, artist)

        has_video, video_start = False, 0
        try:
            if opts.background == "youtube" and video_src is not None:
                step(0.9, tr("Convirtiendo el vídeo de fondo… (puede tardar un poco)"))
                media.convert_video_webm(video_src, folder / "video.webm")
                has_video, video_start = True, -int(round(grid.pad * 1000))
            elif opts.background == "file" and opts.background_file:
                bg = Path(opts.background_file)
                if bg.suffix.lower() in media.IMAGE_EXTS:
                    media.make_background_image(bg, folder / "background.jpg")
                else:
                    step(0.9, tr("Convirtiendo el vídeo de fondo… (puede tardar un poco)"))
                    media.convert_video_webm(bg, folder / "video.webm")
                    has_video = True
            elif opts.background == "youtube" and not media.is_url(src):
                warnings.append(tr("El vídeo de fondo de YouTube solo está disponible con enlaces de YouTube."))
        except Cancelled:
            raise
        except Exception as e:
            (folder / "video.webm").unlink(missing_ok=True)
            has_video = False
            warnings.append(tr("No se pudo preparar el fondo ({err}). La canción se creó sin fondo.", err=str(e)[:80]))

        meta = ChartMeta(
            name=title, artist=artist, album=opts.album or info.album, year=opts.year or info.year,
            genre=opts.genre or info.genre, preview_start=prev_t,
            song_length_ms=int((song_dur + grid.pad) * 1000),
            difficulty=chart_difficulty_rating(tracks[diffs[0]].notes, grid.tempo),
            has_video=has_video, video_start_ms=video_start,
            loading_phrase=tr("Chart generado automáticamente con Clone Hero Song Maker"),
        )
        write_chart(folder / "notes.chart", meta, grid.tempo, [(0, 4)], sections, tracks)
        write_song_ini(folder / "song.ini", meta)
        step(0.99, tr("Guardando…"))
        shutil.move(str(folder), str(final))
        step(1.0, tr("¡Listo!"))
        return Result(
            folder=final, bpm=grid.bpm, pad=grid.pad,
            notes_per_diff={d: len(t.notes) for d, t in tracks.items()},
            sections=[name for _, name in sections], seconds=time.time() - t_start, warnings=warnings,
        )
    finally:
        shutil.rmtree(work, ignore_errors=True)

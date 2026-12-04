"""Entrada/salida de medios: ffmpeg, descarga de YouTube, metadatos y portadas."""

from __future__ import annotations

import io
import os
import re
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from .i18n import tr

AUDIO_EXTS = {".mp3", ".wav", ".ogg", ".opus", ".flac", ".m4a", ".aac", ".wma", ".webm", ".mp4", ".mkv"}
VIDEO_EXTS = {".mp4", ".webm", ".mkv", ".avi", ".mov", ".m4v", ".mpeg", ".mpg", ".ogv"}
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}

# En Windows, evita que se abra una consola negra por cada llamada a ffmpeg.
_NO_WINDOW = 0x08000000 if sys.platform == "win32" else 0


def ffmpeg_exe() -> str:
    import imageio_ffmpeg

    return imageio_ffmpeg.get_ffmpeg_exe()


def run_ffmpeg(args: list[str]) -> None:
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y", *args]
    proc = subprocess.run(cmd, capture_output=True, text=True, creationflags=_NO_WINDOW)
    if proc.returncode != 0:
        raise RuntimeError(tr("ffmpeg falló: {err}", err=proc.stderr.strip()[-800:]))


def is_url(text: str) -> bool:
    return bool(re.match(r"^https?://", text.strip(), re.I))


def decode_audio(path: str | Path, sr: int = 44100, mono: bool = False) -> np.ndarray:
    """Decodifica cualquier audio/vídeo a float32. Devuelve (canales, muestras)."""
    channels = 1 if mono else 2
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-i", str(path),
           "-vn", "-f", "f32le", "-acodec", "pcm_f32le", "-ac", str(channels), "-ar", str(sr), "-"]
    proc = subprocess.run(cmd, capture_output=True, creationflags=_NO_WINDOW)
    if proc.returncode != 0 or not proc.stdout:
        raise RuntimeError(tr("No se pudo leer el audio de {path}: {err}", path=path, err=proc.stderr.decode(errors="ignore")[-500:]))
    data = np.frombuffer(proc.stdout, dtype=np.float32)
    return data.reshape(-1, channels).T.copy()


def write_ogg(audio: np.ndarray, sr: int, out_path: str | Path, quality: int = 6) -> None:
    """Escribe audio (canales, muestras) como Ogg Vorbis."""
    audio = np.clip(audio, -1.0, 1.0).astype(np.float32)
    channels = audio.shape[0]
    cmd = [ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-y",
           "-f", "f32le", "-ar", str(sr), "-ac", str(channels), "-i", "-",
           "-c:a", "libvorbis", "-q:a", str(quality), str(out_path)]
    proc = subprocess.run(cmd, input=audio.T.tobytes(), capture_output=True, creationflags=_NO_WINDOW)
    if proc.returncode != 0:
        raise RuntimeError(tr("No se pudo escribir {path}: {err}", path=out_path, err=proc.stderr.decode(errors="ignore")[-500:]))


# ---------------------------------------------------------------- metadatos

@dataclass
class SongInfo:
    title: str = ""
    artist: str = ""
    album: str = ""
    year: str = ""
    genre: str = ""
    thumbnail_url: str = ""
    duration: float = 0.0
    cover_bytes: bytes | None = None
    extra: dict = field(default_factory=dict)


_JUNK = re.compile(
    r"\s*[\(\[][^\)\]]*(official|oficial|video|vídeo|audio|lyric|letra|hd|hq|4k|remaster|visualizer|mv|"
    r"copyright|royalty)[^\)\]]*[\)\]]",
    re.I,
)


_FILLER = re.compile(r"royalty|copyright|free music|no copyright|audio library|ncs|music for|background music|"
                     r"sin copyright|música libre|musica libre", re.I)


def clean_title(title: str) -> str:
    title = _JUNK.sub("", title)
    title = re.sub(r"\s+", " ", title)
    return title.strip(" -|·")


def split_artist_title(raw: str, uploader: str = "") -> tuple[str, str]:
    """Adivina (artista, título) a partir del título de un vídeo o del nombre de un archivo."""
    raw = clean_title(raw)
    parts = [p.strip() for p in re.split(r"\s+[-–—|]\s+", raw) if p.strip()]
    useful = [p for p in parts if not _FILLER.search(p)] or parts
    if len(useful) >= 2:
        return useful[0], useful[1]
    single = useful[0] if useful else raw
    m = re.match(r"^(.+?)\s+by\s+(.+)$", single, re.I)  # "Título by Artista"
    if m:
        return m.group(2).strip(), m.group(1).strip()
    uploader = re.sub(r"\s*-\s*Topic$|VEVO$|\s+Official$", "", uploader or "", flags=re.I).strip()
    return uploader, single


def info_from_youtube(info: dict) -> SongInfo:
    track = info.get("track")
    artist = info.get("artist") or info.get("creator")
    if track and artist:
        title, artist = clean_title(track), artist.split(",")[0].strip()
    else:
        artist, title = split_artist_title(info.get("title", ""), info.get("uploader") or info.get("channel", ""))
    year = ""
    if info.get("release_year"):
        year = str(info["release_year"])
    elif info.get("upload_date"):
        year = str(info["upload_date"])[:4]
    return SongInfo(
        title=title,
        artist=artist,
        album=info.get("album") or "",
        year=year,
        genre=(info.get("genre") or ""),
        thumbnail_url=info.get("thumbnail") or "",
        duration=float(info.get("duration") or 0),
    )


def _yt_base() -> dict:
    """Opciones comunes de yt-dlp. Usa el runtime de JavaScript (deno) incluido para que YouTube funcione."""
    opts: dict = {"quiet": True, "no_warnings": True, "noprogress": True, "noplaylist": True,
                  "ffmpeg_location": ffmpeg_exe()}
    try:
        import deno

        opts["js_runtimes"] = {"deno": {"path": deno.find_deno_bin()}}
    except Exception:
        pass
    return opts


def fetch_youtube_info(url: str) -> SongInfo:
    import yt_dlp

    opts = {**_yt_base(), "skip_download": True}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=False)
    return info_from_youtube(info)


def info_from_file(path: str | Path) -> SongInfo:
    path = Path(path)
    info = SongInfo()
    try:
        import mutagen

        mf = mutagen.File(str(path), easy=True)
        if mf is not None and mf.tags:
            def first(key: str) -> str:
                v = mf.tags.get(key)
                return str(v[0]) if v else ""

            info.title = first("title")
            info.artist = first("artist")
            info.album = first("album")
            info.year = first("date")[:4]
            info.genre = first("genre")
        if mf is not None and mf.info:
            info.duration = float(getattr(mf.info, "length", 0) or 0)
        info.cover_bytes = _embedded_cover(path)
    except Exception:
        pass
    if not info.title:
        info.artist, info.title = split_artist_title(path.stem)
    return info


def _embedded_cover(path: Path) -> bytes | None:
    import mutagen

    mf = mutagen.File(str(path))
    if mf is None:
        return None
    tags = getattr(mf, "tags", None)
    if tags is not None:
        for key in list(tags.keys()):
            if str(key).startswith("APIC"):
                return tags[key].data
        if "covr" in tags:
            return bytes(tags["covr"][0])
    pictures = getattr(mf, "pictures", None)
    if pictures:
        return pictures[0].data
    return None


# ---------------------------------------------------------------- YouTube

def _hooked_opts(progress) -> dict:
    def hook(d):
        if progress and d.get("status") == "downloading":
            total = d.get("total_bytes") or d.get("total_bytes_estimate") or 0
            if total:
                progress(min(1.0, d.get("downloaded_bytes", 0) / total))

    return {**_yt_base(), "progress_hooks": [hook]}


def download_youtube_audio(url: str, workdir: Path, progress=None) -> tuple[Path, SongInfo]:
    """Descarga el mejor audio disponible y la miniatura. Devuelve la ruta y la info de la canción."""
    import yt_dlp

    workdir.mkdir(parents=True, exist_ok=True)
    opts = {**_hooked_opts(progress), "format": "bestaudio/best", "outtmpl": str(workdir / "yt_audio.%(ext)s")}
    with yt_dlp.YoutubeDL(opts) as ydl:
        info = ydl.extract_info(url, download=True)
        audio_path = Path(ydl.prepare_filename(info))
    song = info_from_youtube(info)
    if song.thumbnail_url:
        try:
            import urllib.request

            with urllib.request.urlopen(song.thumbnail_url, timeout=20) as r:
                song.cover_bytes = r.read()
        except Exception:
            pass
    return audio_path, song


def download_youtube_video(url: str, workdir: Path, progress=None) -> Path:
    """Descarga solo la imagen del vídeo (sin audio), hasta 720p."""
    import yt_dlp

    fmt = "bv*[height<=720][vcodec!*=av01]/bv*[height<=720]/bv*/best"
    opts = {**_hooked_opts(progress), "format": fmt, "outtmpl": str(workdir / "yt_video.%(ext)s")}
    with yt_dlp.YoutubeDL(opts) as ydl:
        vinfo = ydl.extract_info(url, download=True)
        return Path(ydl.prepare_filename(vinfo))


# ---------------------------------------------------------------- imágenes y vídeo

def make_album_png(out_path: Path, cover: bytes | str | Path | None, title: str, artist: str) -> None:
    """Crea album.png de 512x512 (recorte cuadrado centrado) o una portada generada."""
    from PIL import Image, ImageDraw, ImageFont

    img = None
    if cover is not None:
        try:
            img = Image.open(io.BytesIO(cover)) if isinstance(cover, bytes) else Image.open(cover)
            img = img.convert("RGB")
            w, h = img.size
            s = min(w, h)
            img = img.crop(((w - s) // 2, (h - s) // 2, (w - s) // 2 + s, (h - s) // 2 + s))
            img = img.resize((512, 512), Image.LANCZOS)
        except Exception:
            img = None
    if img is None:
        img = Image.new("RGB", (512, 512))
        draw = ImageDraw.Draw(img)
        for y in range(512):
            t = y / 511
            draw.line([(0, y), (511, y)], fill=(int(30 + 120 * t), int(10 + 20 * t), int(80 - 40 * t)))
        try:
            font_big = ImageFont.truetype("DejaVuSans-Bold.ttf", 44)
            font_small = ImageFont.truetype("DejaVuSans.ttf", 30)
        except Exception:
            try:
                font_big = ImageFont.truetype("arialbd.ttf", 44)
                font_small = ImageFont.truetype("arial.ttf", 30)
            except Exception:
                font_big = font_small = ImageFont.load_default()
        draw.text((256, 230), title[:22], fill="white", font=font_big, anchor="mm")
        draw.text((256, 290), artist[:28], fill=(220, 220, 220), font=font_small, anchor="mm")
    img.save(out_path, "PNG")


def make_background_image(src: str | Path, out_path: Path) -> None:
    from PIL import Image

    img = Image.open(src).convert("RGB")
    img.thumbnail((1920, 1080), Image.LANCZOS)
    img.save(out_path, "JPEG", quality=92)


def convert_video_webm(src: str | Path, out_path: Path, max_height: int = 720) -> None:
    """Convierte a WebM VP8 sin audio, el formato más compatible con Clone Hero."""
    run_ffmpeg([
        "-i", str(src), "-an",
        "-vf", f"scale=-2:'min({max_height},ih)'",
        "-c:v", "libvpx", "-b:v", "1500k", "-crf", "10", "-deadline", "realtime", "-cpu-used", "8",
        "-threads", str(max(1, (os.cpu_count() or 2) - 1)),
        str(out_path),
    ])

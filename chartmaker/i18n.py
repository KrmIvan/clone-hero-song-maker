"""Idiomas de la app (español / inglés).

El texto en español es la clave: tr("Crear canción") devuelve "Create song" si el idioma es inglés.
Los textos con datos usan marcadores: tr("Descargando… {pct}%", pct=40).
"""

from __future__ import annotations

import locale
import os
import sys

LANGUAGES = {"es": "Español", "en": "English"}
_lang = "es"


def set_language(code: str) -> None:
    global _lang
    _lang = code if code in LANGUAGES else "en"


def get_language() -> str:
    return _lang


def system_language() -> str:
    """'es' si el sistema está en español; si no, 'en'."""
    if sys.platform == "win32":
        try:
            import ctypes

            return "es" if ctypes.windll.kernel32.GetUserDefaultUILanguage() & 0x3FF == 0x0A else "en"
        except Exception:
            pass
    for value in (os.environ.get("LC_ALL"), os.environ.get("LC_MESSAGES"), os.environ.get("LANG"),
                  locale.getlocale()[0]):
        if value and value not in ("C", "POSIX", "C.UTF-8"):
            return "es" if value.lower().startswith(("es", "spanish")) else "en"
    return "en"


def tr(text: str, **values) -> str:
    if _lang == "en":
        text = EN.get(text, text)
    return text.format(**values) if values else text


EN: dict[str, str] = {
    # ------------------------------------------------------------ ventana
    "Pega un enlace de YouTube o arrastra un audio. La app crea la canción lista para tocar.":
        "Paste a YouTube link or drop an audio file. The app creates a song ready to play.",
    "Idioma": "Language",
    "Crear canción": "Create song",
    "Creando…": "Creating…",
    "Cancelar": "Cancel",
    "Cancelando…": "Cancelling…",
    "Cancelado.": "Cancelled.",
    "📂 Abrir carpeta": "📂 Open folder",
    "1 · Canción": "1 · Song",
    "https://www.youtube.com/watch?v=…   o   arrastra aquí un .mp3":
        "https://www.youtube.com/watch?v=…   or   drop an .mp3 here",
    "Elegir archivo…": "Choose file…",
    "Se rellena solo": "Filled in automatically",
    "Intercambiar título y artista": "Swap title and artist",
    "Título": "Title",
    "Artista": "Artist",
    "Álbum": "Album",
    "Año": "Year",
    "Género": "Genre",
    "2 · Dificultades": "2 · Difficulties",
    "Fácil": "Easy",
    "Media": "Medium",
    "Difícil": "Hard",
    "Experto": "Expert",
    "Cantidad de notas:": "Number of notes:",
    "Relajada (menos notas, más fácil)": "Relaxed (fewer notes, easier)",
    "Normal (recomendado)": "Normal (recommended)",
    "Intensa (todas las notas detectadas)": "Intense (every detected note)",
    "3 · Extras": "3 · Extras",
    "⭐ Star Power": "⭐ Star Power",
    "📍 Secciones (Intro, Estribillo…)": "📍 Sections (Intro, Chorus…)",
    "〰 Notas largas (sustains)": "〰 Long notes (sustains)",
    "⚡ HOPOs (notas rápidas sin rasguear)": "⚡ HOPOs (fast notes without strumming)",
    "🎶 Acordes": "🎶 Chords",
    "🔥 Marcar solos de guitarra": "🔥 Mark guitar solos",
    "⬜ Notas abiertas (graves repetidos)": "⬜ Open notes (repeated low notes)",
    "👆 Tapping en partes muy rápidas": "👆 Tapping in very fast parts",
    "Frases brillantes que cargan el Star Power cada ~8-12 compases.":
        "Glowing phrases that charge Star Power every ~8-12 bars.",
    "Nombres de sección para el modo práctica de Clone Hero.": "Section names for Clone Hero's practice mode.",
    "Notas largas cuando el sonido se mantiene.": "Long notes when the sound is held.",
    "Las notas muy seguidas se tocan sin rasguear (comportamiento normal de Clone Hero).\n"
    "Desmárcalo para que todas las notas se rasgueen.":
        "Notes close together are played without strumming (normal Clone Hero behaviour).\n"
        "Untick it so every note must be strummed.",
    "Acordes de 2-3 trastes en los golpes fuertes.": "2-3 fret chords on strong hits.",
    "Detecta solos (partes sin voz con mucha guitarra). Requiere el modo preciso con IA.":
        "Detects solos (parts without vocals and lots of guitar). Requires precise AI mode.",
    "Usa la nota abierta (barra morada) para los graves repetidos.":
        "Uses the open note (purple bar) for repeated low notes.",
    "Rachas muy rápidas de notas como tapping.": "Very fast runs of notes as tapping.",
    "🤖 Modo preciso con IA: separa la guitarra del resto antes de crear las notas":
        "🤖 Precise AI mode: separates the guitar from the rest before creating notes",
    "4 · Fondo y portada": "4 · Background and cover",
    "Sin fondo": "No background",
    "Vídeo de YouTube": "YouTube video",
    "Imagen o vídeo propio": "My own image or video",
    "Imagen (.jpg/.png) o vídeo (.mp4/.webm…) para el fondo": "Image (.jpg/.png) or video (.mp4/.webm…) for the background",
    "Elegir…": "Choose…",
    "Portada:": "Cover:",
    "Automática (miniatura de YouTube o carátula del mp3)": "Automatic (YouTube thumbnail or mp3 cover art)",
    "Elegir imagen…": "Choose image…",
    "5 · Guardar en": "5 · Save to",
    "Cambiar…": "Change…",
    "Elige la carpeta «Songs» de Clone Hero. Después, en Clone Hero: Ajustes → Escanear canciones.":
        "Choose Clone Hero's “Songs” folder. Then, in Clone Hero: Settings → Scan Songs.",
    "Comprobando la IA y la tarjeta gráfica…": "Checking the AI and the graphics card…",
    "Usará {dev}. ": "It will use {dev}. ",
    "Tarda unos segundos por canción.": "It takes a few seconds per song.",
    "Sin GPU tarda varios minutos por canción.": "Without a GPU it takes several minutes per song.",
    " Las notas siguen solo a la guitarra (no a la voz ni a la batería).":
        " Notes follow only the guitar (not the vocals or drums).",
    "⚠ No está instalado el componente de IA. Ejecuta instalar.bat de nuevo.":
        "⚠ The AI component is not installed. Run install.bat again.",
    "Desactivado: más rápido (segundos). Las notas siguen el ritmo de toda la canción.":
        "Off: faster (seconds). Notes follow the rhythm of the whole song.",
    "🔗 Enlace detectado. Buscando información…": "🔗 Link detected. Looking up information…",
    "🎵 Archivo: {name}": "🎵 File: {name}",
    "Escribe un enlace (https://…) o elige un archivo de audio.": "Type a link (https://…) or choose an audio file.",
    "⚠ No se pudo leer el enlace. Comprueba que es un vídeo de YouTube.":
        "⚠ Could not read the link. Check that it is a YouTube video.",
    "revisa título y artista (⇄ si están al revés)": "check title and artist (⇄ if they are swapped)",
    "Elegir audio": "Choose audio",
    "Audio/Vídeo": "Audio/Video",
    "Todos": "All files",
    "Elegir fondo": "Choose background",
    "Imagen o vídeo": "Image or video",
    "Elegir portada": "Choose cover",
    "Imagen": "Image",
    "Carpeta Songs de Clone Hero": "Clone Hero Songs folder",
    "Falta la canción": "Song missing",
    "Pega un enlace de YouTube o elige un archivo de audio.": "Paste a YouTube link or choose an audio file.",
    "No encontrado": "Not found",
    "No encuentro ese archivo. Elige uno con «Elegir archivo…».":
        "That file does not exist. Pick one with “Choose file…”.",
    "Dificultades": "Difficulties",
    "Marca al menos una dificultad.": "Tick at least one difficulty.",
    "Fondo": "Background",
    "Elige la imagen o el vídeo de fondo, o marca «Sin fondo».":
        "Choose the background image or video, or select “No background”.",
    "✅ ¡Lista! «{name}»  ({secs} s)": "✅ Done! “{name}”  ({secs} s)",
    "Creando canción": "Creating song",
    "Todavía se está creando una canción. ¿Cancelarla y salir?": "A song is still being created. Cancel it and quit?",
    # ------------------------------------------------------------ errores
    "El enlace no es válido. Pega un enlace de YouTube (youtube.com o youtu.be).":
        "The link is not valid. Paste a YouTube link (youtube.com or youtu.be).",
    "El vídeo no está disponible (privado o eliminado).": "The video is not available (private or removed).",
    "YouTube pide verificación. Actualiza la app (ejecuta instalar.bat otra vez) o usa un archivo de audio.":
        "YouTube is asking for verification. Update the app (run install.bat again) or use an audio file.",
    "No hay conexión a internet o YouTube no responde.": "No internet connection, or YouTube is not responding.",
    # ------------------------------------------------------------ proceso
    "Descargando de YouTube…": "Downloading from YouTube…",
    "Descargando de YouTube… {pct}%": "Downloading from YouTube… {pct}%",
    "Descargando el vídeo de fondo…": "Downloading the background video…",
    "Descargando el vídeo… {pct}%": "Downloading the video… {pct}%",
    "No se pudo descargar el vídeo de fondo ({err}).": "Could not download the background video ({err}).",
    "No existe el archivo: {path}": "File not found: {path}",
    "Canción": "Song",
    "Desconocido": "Unknown",
    "Leyendo audio…": "Reading audio…",
    "El audio dura menos de 10 segundos.": "The audio is shorter than 10 seconds.",
    "El modo preciso necesita PyTorch y Demucs (vuelve a ejecutar el instalador).":
        "Precise mode needs PyTorch and Demucs (run the installer again).",
    "Separando instrumentos con IA ({dev})… puede tardar": "Separating instruments with AI ({dev})… this may take a while",
    "Separando instrumentos con IA… {pct}%": "Separating instruments with AI… {pct}%",
    "Preparando pistas separadas…": "Preparing separated tracks…",
    "Poca guitarra detectada: se sigue también a teclados/sintetizadores.":
        "Little guitar detected: keyboards/synths are followed too.",
    "Analizando el sonido…": "Analysing the sound…",
    "Detectando el pulso y el tempo…": "Detecting the beat and tempo…",
    "No se han detectado suficientes notas en el audio.": "Not enough notes were detected in the audio.",
    "Calculando alturas y creando notas…": "Working out pitches and creating notes…",
    "No se han podido generar notas.": "No notes could be generated.",
    "Buscando secciones, solos y Star Power…": "Finding sections, solos and Star Power…",
    "Escribiendo la canción…": "Writing the song…",
    "Convirtiendo el vídeo de fondo… (puede tardar un poco)": "Converting the background video… (this may take a moment)",
    "El vídeo de fondo de YouTube solo está disponible con enlaces de YouTube.":
        "The YouTube background video is only available with YouTube links.",
    "No se pudo preparar el fondo ({err}). La canción se creó sin fondo.":
        "Could not prepare the background ({err}). The song was created without one.",
    "Guardando…": "Saving…",
    "¡Listo!": "Done!",
    "Chart generado automáticamente con Clone Hero Song Maker": "Chart generated automatically by Clone Hero Song Maker",
    "No se pudo leer el audio de {path}: {err}": "Could not read the audio from {path}: {err}",
    "No se pudo escribir {path}: {err}": "Could not write {path}: {err}",
    "ffmpeg falló: {err}": "ffmpeg failed: {err}",
    # ------------------------------------------------------------ secciones del chart
    "Solo de guitarra": "Guitar Solo",
    "Intro": "Intro",
    "Outro": "Outro",
    "Estribillo": "Chorus",
    "Verso": "Verse",
    "Pre-estribillo": "Pre-Chorus",
    "Riff": "Riff",
    "Puente": "Bridge",
    # ------------------------------------------------------------ instalación
    "No se detecta GPU NVIDIA: el modo IA usará la CPU (más lento).":
        "No NVIDIA GPU detected: AI mode will use the CPU (slower).",
    "Tu GPU {name} ({arch}) necesita PyTorch con CUDA 12.8. Instalándolo...":
        "Your GPU {name} ({arch}) needs PyTorch with CUDA 12.8. Installing it...",
    "GPU NVIDIA lista: {name} (modo IA rápido)": "NVIDIA GPU ready: {name} (fast AI mode)",
    "La GPU no es compatible: el modo IA usará la CPU (más lento).":
        "The GPU is not compatible: AI mode will use the CPU (slower).",
    "Descargando el modelo de IA (unos 80 MB)...": "Downloading the AI model (about 80 MB)...",
    "AVISO: no se pudo descargar el modelo; se descargará al usar el modo IA por primera vez.":
        "WARNING: could not download the model; it will be downloaded the first time you use AI mode.",
    "deno (para YouTube)": "deno (for YouTube)",
    "Crea canciones de Clone Hero": "Create Clone Hero songs",
    "Acceso directo creado en el escritorio.": "Desktop shortcut created.",
    "No se pudo crear el acceso directo: usa «Clone Hero Song Maker.bat».":
        "Could not create the shortcut: use “Clone Hero Song Maker.bat”.",
}

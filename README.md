# Clone Hero Song Maker

**[🇬🇧 English version](README.en.md)** · 🇪🇸 Español

Crea canciones de **Clone Hero** listas para tocar a partir de un enlace de YouTube o de un archivo de audio (.mp3, .wav, .ogg, .flac, .m4a…).

## Instalación en Windows

1. Descarga **[CloneHeroSongMaker-Windows.zip](https://github.com/KrmIvan/clone-hero-song-maker/releases/latest/download/CloneHeroSongMaker-Windows.zip)** (desde [Releases](https://github.com/KrmIvan/clone-hero-song-maker/releases)). También sirve **Code → Download ZIP**.
2. Descomprímelo en una ruta corta, por ejemplo `C:\CloneHeroSongMaker`.
3. Haz doble clic en **`instalar.bat`**. Instala todo lo necesario: uv, Python, Microsoft Visual C++, las librerías, ffmpeg, PyTorch con soporte para NVIDIA y el modelo de IA (unos 3 GB). Al terminar, crea un acceso directo en el escritorio.
4. Abre **Clone Hero Song Maker** desde el escritorio (o con `Clone Hero Song Maker.bat`).

No hace falta instalar nada más a mano. La app y el instalador están en español e inglés: el idioma se elige solo según Windows y se puede cambiar con el selector 🌐 de la ventana. Para actualizar (por ejemplo, si YouTube deja de descargar), vuelve a ejecutar `instalar.bat`.

- Si Windows muestra «Windows protegió tu PC» al abrir `instalar.bat`, pulsa **Más información → Ejecutar de todas formas** (pasa con cualquier `.bat` descargado).
- El instalador detecta tu tarjeta NVIDIA. Si es muy nueva (por ejemplo, una RTX serie 50), instala automáticamente la versión de PyTorch con CUDA 12.8.
- Si la GPU falla durante el uso, el modo IA pasa solo a la CPU.

## Si algo falla

- Los errores se guardan en `registro.log`, dentro de la carpeta de la app.
- Si falla al descargar de YouTube, vuelve a ejecutar `instalar.bat` para actualizar el descargador, o usa un archivo de audio.
- Si falla el vídeo o la imagen de fondo, la canción se crea igualmente sin fondo y la app lo avisa.

## Uso

1. Pega un enlace de YouTube o arrastra un audio a la ventana. El título y el artista se rellenan solos (usa ⇄ si salen al revés).
2. Marca las dificultades que quieras (Fácil, Media, Difícil, Experto) y la cantidad de notas.
3. Elige extras: Star Power, secciones, notas largas, HOPOs, acordes, solos, notas abiertas y tapping.
4. Fondo: sin fondo, el propio vídeo de YouTube (sincronizado) o una imagen o vídeo tuyo. La portada se toma de la miniatura o de la carátula del mp3, o puedes elegir una imagen.
5. Elige la carpeta `Songs` de Clone Hero (normalmente `Documentos\Clone Hero\Songs`) y pulsa **Crear canción**.
6. En Clone Hero: **Ajustes → Escanear canciones**.

**Modo preciso con IA:** separa la guitarra del resto con Demucs (`htdemucs_6s`) antes de crear las notas, de modo que las notas siguen a la guitarra y no a la voz o la batería. Con una GPU NVIDIA tarda segundos; sin ella, varios minutos. Necesario para detectar solos.

## Qué genera

Cada canción es una carpeta `Artista - Título` con:

| Archivo | Contenido |
|---|---|
| `notes.chart` | Guitarra principal en 1–4 dificultades, mapa de tempo, secciones, Star Power y solos |
| `song.ini` | Metadatos, dificultad estimada, vista previa y sincronía del vídeo |
| `song.ogg` | Audio (con 2–4 s de silencio inicial para tener margen antes de la primera nota) |
| `album.png` | Portada de 512×512 |
| `video.webm` / `background.jpg` | Fondo opcional (vídeo en VP8, el formato más compatible) |

Los nombres de sección (Intro, Verso, Estribillo…) se escriben en el idioma de la app.

## Cómo sigue el ritmo

1. **Pulso y tempo:** librosa estima los pulsos; después, una búsqueda fina de periodo y fase sobre la envolvente de ataques fija el BPM exacto. Si la canción no tiene tempo constante, se usa un mapa de tempo variable pulso a pulso.
2. **Ataques:** se detectan los ataques (onsets) y se corrigen a su inicio real con una curva de energía de alta resolución (~1,5 ms), porque el detector estándar llega 20–45 ms tarde.
3. **Rejilla musical:** cada ataque se ajusta a la subdivisión más simple que encaje (negra, corchea, semicorchea o tresillo). Los ataques débiles que no encajan se descartan como ruido.
4. **Trastes:** la altura (CQT con suma de armónicos) define el contorno melódico. Si la nota sube, el traste sube; si se repite, el traste se repite.
5. **Dificultades:** se seleccionan por prioridad (pulsos, después corcheas y después los golpes más fuertes) con separación mínima y menos trastes en las dificultades fáciles.

Con audio sintético de prueba, el error medio de sincronía es de ~1 ms (`tests/run_synth.py`). Todos los charts pasan la validación de `scan-chart`, el parser que replica a Clone Hero.

## Desarrollo (Linux)

```bash
uv sync
./run.sh
```

Prueba de sincronía y comprobación de traducciones:

```bash
.venv/bin/python tests/run_synth.py /tmp/prueba
.venv/bin/python tests/check_i18n.py
```

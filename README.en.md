# Clone Hero Song Maker

🇬🇧 English · **[🇪🇸 Versión en español](README.md)**

Create ready-to-play **Clone Hero** songs from a YouTube link or an audio file (.mp3, .wav, .ogg, .flac, .m4a…).

The app and the installer are available in English and Spanish. The language follows your Windows language, and you can switch it any time with the 🌐 selector in the app window.

## Installing on Windows

1. Download **[CloneHeroSongMaker-Windows.zip](https://github.com/KrmIvan/clone-hero-song-maker/releases/latest/download/CloneHeroSongMaker-Windows.zip)** (from [Releases](https://github.com/KrmIvan/clone-hero-song-maker/releases)). **Code → Download ZIP** works too.
2. Extract it to a short path, for example `C:\CloneHeroSongMaker`.
3. Double-click **`install.bat`**. It installs everything you need: uv, Python, Microsoft Visual C++, the libraries, ffmpeg, PyTorch with NVIDIA support and the AI model (about 3 GB). When it finishes, it creates a desktop shortcut.
4. Open **Clone Hero Song Maker** from the desktop (or with `Clone Hero Song Maker.bat`).

You do not need to install anything else by hand. To update (for example, if YouTube downloads stop working), run `install.bat` again.

- If Windows shows “Windows protected your PC” when you open `install.bat`, click **More info → Run anyway** (this happens with any downloaded `.bat` file).
- The installer detects your NVIDIA card. If it is very new (for example, an RTX 50 series), it installs the PyTorch build with CUDA 12.8 automatically.
- If the GPU fails while the app is running, AI mode falls back to the CPU on its own.

## If something goes wrong

- Errors are saved to `registro.log` in the app folder.
- If YouTube downloads fail, run `install.bat` again to update the downloader, or use an audio file.
- If the background video or image fails, the song is still created without a background and the app tells you.

## How to use it

1. Paste a YouTube link or drop an audio file on the window. Title and artist are filled in automatically (use ⇄ if they come out swapped).
2. Tick the difficulties you want (Easy, Medium, Hard, Expert) and choose the number of notes.
3. Choose extras: Star Power, sections, long notes, HOPOs, chords, solos, open notes and tapping.
4. Background: none, the YouTube video itself (in sync), or your own image or video. The cover comes from the YouTube thumbnail or the mp3 cover art, or you can pick an image.
5. Choose Clone Hero's `Songs` folder (usually `Documents\Clone Hero\Songs`) and click **Create song**.
6. In Clone Hero: **Settings → Scan Songs**.

**Precise AI mode:** separates the guitar from the rest of the song with Demucs (`htdemucs_6s`) before creating the notes, so notes follow the guitar instead of the vocals or drums. With an NVIDIA GPU it takes seconds; without one, several minutes. Required for solo detection.

## What it creates

Each song is an `Artist - Title` folder containing:

| File | Contents |
|---|---|
| `notes.chart` | Lead guitar in 1–4 difficulties, tempo map, sections, Star Power and solos |
| `song.ini` | Metadata, estimated difficulty, preview start and video sync |
| `song.ogg` | Audio (with 2–4 s of leading silence so there is time before the first note) |
| `album.png` | 512×512 cover |
| `video.webm` / `background.jpg` | Optional background (video in VP8, the most compatible format) |

Section names (Intro, Verse, Chorus, Bridge…) are written in the app's language.

## How it follows the rhythm

1. **Beat and tempo:** librosa estimates the beats; then a fine period and phase search over the onset envelope pins down the exact BPM. If the song does not have a steady tempo, a beat-by-beat variable tempo map is used.
2. **Attacks:** note onsets are detected and moved to their true start with a high-resolution energy curve (~1.5 ms), because the standard detector lands 20–45 ms late.
3. **Musical grid:** each onset snaps to the simplest subdivision that fits (quarter, eighth, sixteenth or triplet). Weak onsets that do not fit are dropped as noise.
4. **Frets:** pitch (CQT with harmonic summation) defines the melodic contour. If the note goes up, the fret goes up; if it repeats, the fret repeats.
5. **Difficulties:** notes are picked by priority (beats, then eighths, then the strongest hits) with a minimum gap and fewer frets on easier difficulties.

With synthetic test audio, the average sync error is ~1 ms (`tests/run_synth.py`). Every chart passes validation with `scan-chart`, the parser that mirrors Clone Hero.

## Development (Linux)

```bash
uv sync
./run.sh
```

Sync test and translation check:

```bash
.venv/bin/python tests/run_synth.py /tmp/test
.venv/bin/python tests/check_i18n.py
```

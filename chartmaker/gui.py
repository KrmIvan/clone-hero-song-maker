"""Interfaz gráfica (PySide6) de Clone Hero Song Maker."""

from __future__ import annotations

import os
import sys
import traceback
from pathlib import Path

from PySide6.QtCore import QSettings, Qt, QThread, QTimer, QUrl, Signal
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
    QLabel, QLineEdit, QMainWindow, QMessageBox, QProgressBar, QPushButton, QRadioButton, QScrollArea,
    QSizePolicy, QVBoxLayout, QWidget,
)

from . import media
from .pipeline import Cancelled, Options, generate

ROOT = Path(__file__).resolve().parents[1]
ICON = ROOT / "assets" / "icon.png"
CHECK_SVG = (ROOT / "assets" / "check.svg").as_posix()

STYLE = """
* { font-family: 'Segoe UI', 'Noto Sans', 'DejaVu Sans', sans-serif; font-size: 10.5pt; color: #e8e6f0; }
QMainWindow, QScrollArea, #page { background: #14121c; }
QFrame#card { background: #1e1b2a; border: 1px solid #2c2840; border-radius: 12px; }
QLabel#title { font-size: 20pt; font-weight: 700; color: #ffffff; }
QLabel#subtitle { color: #a9a3c2; }
QLabel#cardTitle { font-size: 12pt; font-weight: 700; color: #ffb43c; }
QLabel#hint { color: #8d88a6; font-size: 9pt; }
QLabel#ok { color: #6ee7a0; }
QLabel#err { color: #ff7b7b; }
QLineEdit, QComboBox { background: #282438; border: 1px solid #3a3550; border-radius: 8px; padding: 7px 9px; }
QLineEdit:focus, QComboBox:focus { border: 1px solid #ffb43c; }
QLineEdit#source { font-size: 12pt; padding: 11px 12px; }
QComboBox QAbstractItemView { background: #282438; selection-background-color: #ff8a00; }
QPushButton { background: #2f2a44; border: 1px solid #423c5e; border-radius: 8px; padding: 7px 14px; }
QPushButton:hover { background: #3a3454; }
QPushButton:disabled { color: #6c6785; }
QPushButton#primary { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ff5f3c, stop:1 #ffb43c);
    color: #1a1020; font-size: 14pt; font-weight: 800; border: none; border-radius: 12px; padding: 14px; }
QPushButton#primary:hover { background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ff7656, stop:1 #ffc65e); }
QPushButton#primary:disabled { background: #3a3454; color: #807a9a; }
QCheckBox, QRadioButton { spacing: 8px; padding: 3px 0; }
QCheckBox::indicator, QRadioButton::indicator { width: 18px; height: 18px; }
QCheckBox::indicator { border-radius: 5px; border: 2px solid #5b5478; background: #282438; }
QCheckBox::indicator:checked { background: #ff8a00; border-color: #ff8a00; image: url(CHECK_SVG); }
QCheckBox:disabled, QRadioButton:disabled { color: #6c6785; }
QCheckBox::indicator:disabled { border-color: #3a3550; background: #1e1b2a; }
QRadioButton::indicator { border-radius: 10px; border: 2px solid #5b5478; background: #282438; }
QRadioButton::indicator:checked { background: #ff8a00; border-color: #ffb43c; }
QCheckBox#diff { font-weight: 700; padding: 8px 12px; border-radius: 8px; background: #282438; }
QProgressBar { background: #282438; border: none; border-radius: 7px; height: 14px; text-align: center; color: transparent; }
QProgressBar::chunk { border-radius: 7px; background: qlineargradient(x1:0,y1:0,x2:1,y2:0, stop:0 #ff5f3c, stop:1 #ffb43c); }
QToolTip { background: #282438; color: #e8e6f0; border: 1px solid #ff8a00; padding: 6px; }
"""

DIFFS = [("Easy", "Fácil", "#3ecf6e"), ("Medium", "Media", "#ff5757"), ("Hard", "Difícil", "#ffd23c"), ("Expert", "Experto", "#4aa3ff")]


def default_songs_dir() -> str:
    from PySide6.QtCore import QStandardPaths

    docs = Path(QStandardPaths.writableLocation(QStandardPaths.DocumentsLocation) or Path.home() / "Documents")
    for cand in (docs / "Clone Hero" / "Songs", Path.home() / "Clone Hero" / "Songs"):
        if cand.exists():
            return str(cand)
    return str(docs / "Clone Hero" / "Songs")


# ------------------------------------------------------------------ hilos

class GenerateWorker(QThread):
    progress = Signal(float, str)
    finished_ok = Signal(object)
    failed = Signal(str)

    def __init__(self, opts: Options):
        super().__init__()
        self.opts = opts
        self._cancel = False

    def cancel(self):
        self._cancel = True

    def run(self):
        try:
            res = generate(self.opts, progress=lambda f, m: self.progress.emit(f, m), cancel=lambda: self._cancel)
            self.finished_ok.emit(res)
        except Exception as e:  # mostrar el error al usuario sin cerrar la app
            if self._cancel or isinstance(e, Cancelled):
                self.failed.emit("Cancelado.")
                return
            traceback.print_exc()
            self.failed.emit(friendly_error(e))


class AIProbe(QThread):
    """Importar PyTorch tarda unos segundos: se comprueba la IA/GPU sin congelar la ventana."""
    done = Signal(bool, str)

    def run(self):
        from . import stems

        ok = stems.available()
        dev = ""
        if ok:
            try:
                dev = stems.device_name()
            except Exception:
                dev = "CPU"
        self.done.emit(ok, dev)


class InfoWorker(QThread):
    got = Signal(object, str)

    def __init__(self, source: str):
        super().__init__()
        self.source = source

    def run(self):
        try:
            info = media.fetch_youtube_info(self.source) if media.is_url(self.source) else media.info_from_file(self.source)
            self.got.emit(info, self.source)
        except Exception:
            self.got.emit(None, self.source)


def friendly_error(e: Exception) -> str:
    msg = str(e)
    low = msg.lower()
    if "unsupported url" in low or "is not a valid url" in low:
        return "El enlace no es válido. Pega un enlace de YouTube (youtube.com o youtu.be)."
    if "video unavailable" in low or "private video" in low:
        return "El vídeo no está disponible (privado o eliminado)."
    if "sign in to confirm" in low:
        return "YouTube pide verificación. Actualiza la app (ejecuta instalar.bat otra vez) o usa un archivo de audio."
    if "urlopen error" in low or "getaddrinfo" in low or "network" in low:
        return "No hay conexión a internet o YouTube no responde."
    return msg or e.__class__.__name__


# ------------------------------------------------------------------ ventana

class Card(QFrame):
    def __init__(self, title: str):
        super().__init__()
        self.setObjectName("card")
        self.lay = QVBoxLayout(self)
        self.lay.setContentsMargins(18, 14, 18, 16)
        self.lay.setSpacing(8)
        t = QLabel(title)
        t.setObjectName("cardTitle")
        self.lay.addWidget(t)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.settings = QSettings("CloneHeroMakeSongs", "CloneHeroMakeSongs")
        self.setWindowTitle("Clone Hero Song Maker")
        if ICON.exists():
            self.setWindowIcon(QIcon(str(ICON)))
        self.resize(820, 940)
        self.setAcceptDrops(True)
        self.worker: GenerateWorker | None = None
        self.info_worker: InfoWorker | None = None
        self.last_folder: Path | None = None
        self._filled_from = ""

        page = QWidget()
        page.setObjectName("page")
        root = QVBoxLayout(page)
        root.setContentsMargins(22, 18, 22, 18)
        root.setSpacing(14)

        title = QLabel("🎸 Clone Hero Song Maker")
        title.setObjectName("title")
        sub = QLabel("Pega un enlace de YouTube o arrastra un audio. La app crea la canción lista para tocar.")
        sub.setObjectName("subtitle")
        sub.setWordWrap(True)
        root.addWidget(title)
        root.addWidget(sub)

        root.addWidget(self._build_source())
        root.addWidget(self._build_difficulty())
        root.addWidget(self._build_extras())
        root.addWidget(self._build_background())
        root.addWidget(self._build_output())

        self.go = QPushButton("Crear canción")
        self.go.setObjectName("primary")
        self.go.setCursor(Qt.PointingHandCursor)
        self.go.clicked.connect(self.start)
        root.addWidget(self.go)

        self.progress = QProgressBar()
        self.progress.setRange(0, 1000)
        self.progress.setVisible(False)
        root.addWidget(self.progress)
        row = QHBoxLayout()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        self.status.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.cancel_btn = QPushButton("Cancelar")
        self.cancel_btn.setVisible(False)
        self.cancel_btn.clicked.connect(self.cancel)
        self.open_btn = QPushButton("📂 Abrir carpeta")
        self.open_btn.setVisible(False)
        self.open_btn.clicked.connect(self.open_folder)
        row.addWidget(self.status, 1)
        row.addWidget(self.cancel_btn)
        row.addWidget(self.open_btn)
        root.addLayout(row)
        root.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setWidget(page)
        self.setCentralWidget(scroll)

        self._info_timer = QTimer(self)
        self._info_timer.setSingleShot(True)
        self._info_timer.timeout.connect(self.fetch_info)
        self.ai_state: tuple[bool, str] | None = None  # (disponible, dispositivo) cuando se sepa
        self._auto_fields: dict[str, str] = {}
        self.load_settings()
        self.update_mode_widgets()
        self.ai_probe = AIProbe()
        self.ai_probe.done.connect(self.on_ai_probe)
        self.ai_probe.start()

    # ---------------------------------------------------------- secciones
    def _build_source(self) -> Card:
        c = Card("1 · Canción")
        row = QHBoxLayout()
        self.source = QLineEdit()
        self.source.setObjectName("source")
        self.source.setPlaceholderText("https://www.youtube.com/watch?v=…   o   arrastra aquí un .mp3")
        self.source.textChanged.connect(self.on_source_changed)
        browse = QPushButton("Elegir archivo…")
        browse.clicked.connect(self.browse_audio)
        row.addWidget(self.source, 1)
        row.addWidget(browse)
        c.lay.addLayout(row)
        self.source_hint = QLabel("")
        self.source_hint.setObjectName("hint")
        c.lay.addWidget(self.source_hint)

        g = QGridLayout()
        g.setHorizontalSpacing(10)
        self.f_title, self.f_artist = QLineEdit(), QLineEdit()
        self.f_album, self.f_year, self.f_genre = QLineEdit(), QLineEdit(), QLineEdit()
        self.f_title.setPlaceholderText("Se rellena solo")
        self.f_artist.setPlaceholderText("Se rellena solo")
        self.f_genre.setPlaceholderText("rock")
        self.f_year.setMaximumWidth(90)
        swap = QPushButton("⇄")
        swap.setToolTip("Intercambiar título y artista")
        swap.setFixedWidth(40)
        swap.clicked.connect(lambda: self._swap())
        for col, (lab, w) in enumerate([("Título", self.f_title), ("Artista", self.f_artist)]):
            g.addWidget(QLabel(lab), 0, col * 2)
            g.addWidget(w, 0, col * 2 + 1)
        g.addWidget(swap, 0, 4)
        g.addWidget(QLabel("Álbum"), 1, 0)
        g.addWidget(self.f_album, 1, 1)
        h = QHBoxLayout()
        h.addWidget(QLabel("Año"))
        h.addWidget(self.f_year)
        h.addWidget(QLabel("Género"))
        h.addWidget(self.f_genre)
        g.addLayout(h, 1, 2, 1, 3)
        c.lay.addLayout(g)
        return c

    def _swap(self):
        a, b = self.f_title.text(), self.f_artist.text()
        self.f_title.setText(b)
        self.f_artist.setText(a)

    def _build_difficulty(self) -> Card:
        c = Card("2 · Dificultades")
        row = QHBoxLayout()
        self.diff_boxes: dict[str, QCheckBox] = {}
        for key, label, color in DIFFS:
            cb = QCheckBox(label)
            cb.setObjectName("diff")
            cb.setStyleSheet(f"QCheckBox#diff:checked {{ color: {color}; border: 1px solid {color}; }}")
            cb.setChecked(True)
            self.diff_boxes[key] = cb
            row.addWidget(cb)
        row.addStretch(1)
        c.lay.addLayout(row)
        row2 = QHBoxLayout()
        row2.addWidget(QLabel("Cantidad de notas:"))
        self.density = QComboBox()
        self.density.addItem("Relajada (menos notas, más fácil)", "relajada")
        self.density.addItem("Normal (recomendado)", "normal")
        self.density.addItem("Intensa (todas las notas detectadas)", "intensa")
        self.density.setCurrentIndex(1)
        row2.addWidget(self.density)
        row2.addStretch(1)
        c.lay.addLayout(row2)
        return c

    def _build_extras(self) -> Card:
        c = Card("3 · Extras")
        g = QGridLayout()
        self.cb_sp = QCheckBox("⭐ Star Power")
        self.cb_sections = QCheckBox("📍 Secciones (Intro, Estribillo…)")
        self.cb_sustain = QCheckBox("〰 Notas largas (sustains)")
        self.cb_hopo = QCheckBox("⚡ HOPOs (notas rápidas sin rasguear)")
        self.cb_chords = QCheckBox("🎶 Acordes")
        self.cb_solos = QCheckBox("🔥 Marcar solos de guitarra")
        self.cb_open = QCheckBox("⬜ Notas abiertas (graves repetidos)")
        self.cb_tap = QCheckBox("👆 Tapping en partes muy rápidas")
        tips = {
            self.cb_sp: "Frases brillantes que cargan el Star Power cada ~8-12 compases.",
            self.cb_sections: "Nombres de sección para el modo práctica de Clone Hero.",
            self.cb_sustain: "Notas largas cuando el sonido se mantiene.",
            self.cb_hopo: "Las notas muy seguidas se tocan sin rasguear (comportamiento normal de Clone Hero).\n"
                          "Desmárcalo para que todas las notas se rasgueen.",
            self.cb_chords: "Acordes de 2-3 trastes en los golpes fuertes.",
            self.cb_solos: "Detecta solos (partes sin voz con mucha guitarra). Requiere el modo preciso con IA.",
            self.cb_open: "Usa la nota abierta (barra morada) para los graves repetidos.",
            self.cb_tap: "Rachas muy rápidas de notas como tapping.",
        }
        for i, (cb, default) in enumerate([(self.cb_sp, True), (self.cb_sections, True), (self.cb_sustain, True),
                                           (self.cb_hopo, True), (self.cb_chords, True), (self.cb_solos, True),
                                           (self.cb_open, False), (self.cb_tap, False)]):
            cb.setChecked(default)
            cb.setToolTip(tips[cb])
            g.addWidget(cb, i // 2, i % 2)
        c.lay.addLayout(g)

        line = QFrame()
        line.setFrameShape(QFrame.HLine)
        line.setStyleSheet("color: #2c2840;")
        c.lay.addWidget(line)
        self.cb_precise = QCheckBox("🤖 Modo preciso con IA: separa la guitarra del resto antes de crear las notas")
        self.cb_precise.setStyleSheet("font-weight: 700;")
        self.cb_precise.toggled.connect(self.update_mode_widgets)
        c.lay.addWidget(self.cb_precise)
        self.precise_hint = QLabel("")
        self.precise_hint.setObjectName("hint")
        self.precise_hint.setWordWrap(True)
        c.lay.addWidget(self.precise_hint)
        return c

    def _build_background(self) -> Card:
        c = Card("4 · Fondo y portada")
        row = QHBoxLayout()
        self.bg_group = QButtonGroup(self)
        self.rb_none = QRadioButton("Sin fondo")
        self.rb_yt = QRadioButton("Vídeo de YouTube")
        self.rb_file = QRadioButton("Imagen o vídeo propio")
        for i, rb in enumerate([self.rb_none, self.rb_yt, self.rb_file]):
            self.bg_group.addButton(rb, i)
            row.addWidget(rb)
        row.addStretch(1)
        self.rb_none.setChecked(True)
        c.lay.addLayout(row)
        row2 = QHBoxLayout()
        self.bg_file = QLineEdit()
        self.bg_file.setPlaceholderText("Imagen (.jpg/.png) o vídeo (.mp4/.webm…) para el fondo")
        bgb = QPushButton("Elegir…")
        bgb.clicked.connect(self.browse_bg)
        row2.addWidget(self.bg_file, 1)
        row2.addWidget(bgb)
        c.lay.addLayout(row2)
        self.bg_group.idToggled.connect(lambda *_: self.update_mode_widgets())
        self.bg_file_row = (self.bg_file, bgb)

        row3 = QHBoxLayout()
        row3.addWidget(QLabel("Portada:"))
        self.cover_file = QLineEdit()
        self.cover_file.setPlaceholderText("Automática (miniatura de YouTube o carátula del mp3)")
        cb = QPushButton("Elegir imagen…")
        cb.clicked.connect(self.browse_cover)
        row3.addWidget(self.cover_file, 1)
        row3.addWidget(cb)
        c.lay.addLayout(row3)
        return c

    def _build_output(self) -> Card:
        c = Card("5 · Guardar en")
        row = QHBoxLayout()
        self.out_dir = QLineEdit()
        b = QPushButton("Cambiar…")
        b.clicked.connect(self.browse_out)
        row.addWidget(self.out_dir, 1)
        row.addWidget(b)
        c.lay.addLayout(row)
        hint = QLabel("Elige la carpeta «Songs» de Clone Hero. Después, en Clone Hero: Ajustes → Escanear canciones.")
        hint.setObjectName("hint")
        hint.setWordWrap(True)
        c.lay.addWidget(hint)
        return c

    # ---------------------------------------------------------- comportamiento
    def on_ai_probe(self, ok: bool, dev: str):
        self.ai_state = (ok, dev)
        self.update_mode_widgets()

    def update_mode_widgets(self):
        is_url = media.is_url(self.source.text())
        self.rb_yt.setEnabled(is_url or not self.source.text().strip())
        if self.rb_yt.isChecked() and not is_url and self.source.text().strip():
            self.rb_none.setChecked(True)
        file_mode = self.rb_file.isChecked()
        for w in self.bg_file_row:
            w.setEnabled(file_mode)
        precise = self.cb_precise.isChecked()
        self.cb_solos.setEnabled(precise)
        if precise:
            if self.ai_state is None:
                self.precise_hint.setText("Comprobando la IA y la tarjeta gráfica…")
            elif self.ai_state[0]:
                dev = self.ai_state[1]
                fast = dev.startswith("GPU")
                self.precise_hint.setText(
                    f"Usará {dev}. " + ("Tarda unos segundos por canción." if fast else
                                        "Sin GPU tarda varios minutos por canción.")
                    + " Las notas siguen solo a la guitarra (no a la voz ni a la batería).")
            else:
                self.precise_hint.setText("⚠ No está instalado el componente de IA. Ejecuta instalar.bat de nuevo.")
        else:
            self.precise_hint.setText("Desactivado: más rápido (segundos). Las notas siguen el ritmo de toda la canción.")

    def on_source_changed(self, text: str):
        self.update_mode_widgets()
        text = text.strip().strip('"')
        if not text:
            self.source_hint.setText("")
            return
        if media.is_url(text):
            self.source_hint.setText("🔗 Enlace detectado. Buscando información…")
            self._info_timer.start(700)
        elif Path(text).is_file():
            self.source_hint.setText(f"🎵 Archivo: {Path(text).name}")
            self._info_timer.start(100)
        else:
            self.source_hint.setText("Escribe un enlace (https://…) o elige un archivo de audio.")

    def fetch_info(self):
        src = self.source.text().strip().strip('"')
        if not src or src == self._filled_from:
            return
        w = InfoWorker(src)
        w.got.connect(self.on_info)
        w.finished.connect(w.deleteLater)
        self.info_worker = w
        w.start()

    def on_info(self, info, src: str):
        if src != self.source.text().strip().strip('"'):
            return
        if info is None:
            if media.is_url(src):
                self.source_hint.setText("⚠ No se pudo leer el enlace. Comprueba que es un vídeo de YouTube.")
            return
        self._filled_from = src
        for key, widget, value in (("title", self.f_title, info.title), ("artist", self.f_artist, info.artist),
                                   ("album", self.f_album, info.album), ("year", self.f_year, info.year),
                                   ("genre", self.f_genre, info.genre)):
            current = widget.text().strip()
            if value and (not current or current == self._auto_fields.get(key)):
                widget.setText(value)
                self._auto_fields[key] = value
        dur = f" — {int(info.duration // 60)}:{int(info.duration % 60):02d}" if info.duration else ""
        kind = "🔗 YouTube" if media.is_url(src) else f"🎵 {Path(src).name}"
        self.source_hint.setText(f"{kind}{dur}  ·  revisa título y artista (⇄ si están al revés)")

    def browse_audio(self):
        f, _ = QFileDialog.getOpenFileName(self, "Elegir audio", self.settings.value("last_audio_dir", str(Path.home())),
                                           "Audio/Vídeo (*.mp3 *.wav *.ogg *.opus *.flac *.m4a *.aac *.webm *.mp4 *.mkv);;Todos (*)")
        if f:
            self.settings.setValue("last_audio_dir", str(Path(f).parent))
            self.source.setText(f)

    def browse_bg(self):
        f, _ = QFileDialog.getOpenFileName(self, "Elegir fondo", str(Path.home()),
                                           "Imagen o vídeo (*.png *.jpg *.jpeg *.webp *.mp4 *.webm *.mkv *.avi *.mov);;Todos (*)")
        if f:
            self.bg_file.setText(f)
            self.rb_file.setChecked(True)

    def browse_cover(self):
        f, _ = QFileDialog.getOpenFileName(self, "Elegir portada", str(Path.home()), "Imagen (*.png *.jpg *.jpeg *.webp)")
        if f:
            self.cover_file.setText(f)

    def browse_out(self):
        d = QFileDialog.getExistingDirectory(self, "Carpeta Songs de Clone Hero", self.out_dir.text() or str(Path.home()))
        if d:
            self.out_dir.setText(d)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls() or e.mimeData().hasText():
            e.acceptProposedAction()

    def dropEvent(self, e):
        md = e.mimeData()
        if md.hasUrls():
            u = md.urls()[0]
            path = u.toLocalFile() if u.isLocalFile() else u.toString()
            if u.isLocalFile() and Path(path).suffix.lower() in media.IMAGE_EXTS:
                self.bg_file.setText(path)
                self.rb_file.setChecked(True)
                return
            self.source.setText(path)
        elif md.hasText():
            self.source.setText(md.text().strip())

    # ---------------------------------------------------------- generar
    def collect(self) -> Options | None:
        src = self.source.text().strip().strip('"')
        if not src:
            QMessageBox.information(self, "Falta la canción", "Pega un enlace de YouTube o elige un archivo de audio.")
            return None
        if not media.is_url(src) and not Path(src).is_file():
            QMessageBox.warning(self, "No encontrado", "No encuentro ese archivo. Elige uno con «Elegir archivo…».")
            return None
        diffs = [k for k, cb in self.diff_boxes.items() if cb.isChecked()]
        if not diffs:
            QMessageBox.information(self, "Dificultades", "Marca al menos una dificultad.")
            return None
        bg = ["none", "youtube", "file"][self.bg_group.checkedId()]
        if bg == "file" and not Path(self.bg_file.text().strip()).is_file():
            QMessageBox.information(self, "Fondo", "Elige la imagen o el vídeo de fondo, o marca «Sin fondo».")
            return None
        out = self.out_dir.text().strip() or default_songs_dir()
        return Options(
            source=src, title=self.f_title.text().strip(), artist=self.f_artist.text().strip(),
            album=self.f_album.text().strip(), year=self.f_year.text().strip(), genre=self.f_genre.text().strip(),
            difficulties=diffs, star_power=self.cb_sp.isChecked(), sections=self.cb_sections.isChecked(),
            sustains=self.cb_sustain.isChecked(), hopos=self.cb_hopo.isChecked(), chords=self.cb_chords.isChecked(),
            solos=self.cb_solos.isChecked(), open_notes=self.cb_open.isChecked(), taps=self.cb_tap.isChecked(),
            precise=self.cb_precise.isChecked(), density=self.density.currentData(), background=bg,
            background_file=self.bg_file.text().strip(), cover_file=self.cover_file.text().strip(), out_dir=out,
        )

    def start(self):
        opts = self.collect()
        if not opts:
            return
        self.save_settings()
        self.go.setEnabled(False)
        self.go.setText("Creando…")
        self.progress.setVisible(True)
        self.progress.setValue(0)
        self.cancel_btn.setVisible(True)
        self.open_btn.setVisible(False)
        self.status.setObjectName("")
        self.status.setStyleSheet("")
        self.worker = GenerateWorker(opts)
        self.worker.progress.connect(self.on_progress)
        self.worker.finished_ok.connect(self.on_done)
        self.worker.failed.connect(self.on_failed)
        self.worker.start()

    def cancel(self):
        if self.worker:
            self.worker.cancel()
            self.status.setText("Cancelando…")

    def on_progress(self, f: float, msg: str):
        self.progress.setValue(int(f * 1000))
        self.status.setText(msg)

    def _reset_buttons(self):
        self.go.setEnabled(True)
        self.go.setText("Crear canción")
        self.cancel_btn.setVisible(False)

    def on_done(self, res):
        self._reset_buttons()
        self.last_folder = res.folder
        counts = " · ".join(f"{dict((k, l) for k, l, _ in DIFFS)[d]}: {n}" for d, n in res.notes_per_diff.items())
        txt = (f"✅ ¡Lista! «{res.folder.name}»  ({res.seconds:.0f} s)\n"
               f"Tempo {res.bpm:.1f} BPM · {counts}")
        if res.warnings:
            txt += "\n⚠ " + " ".join(res.warnings)
        self.status.setStyleSheet("color: #6ee7a0;")
        self.status.setText(txt)
        self.open_btn.setVisible(True)

    def on_failed(self, msg: str):
        self._reset_buttons()
        self.progress.setVisible(False)
        self.status.setStyleSheet("color: #ff7b7b;")
        self.status.setText(f"❌ {msg}")

    def open_folder(self):
        if self.last_folder:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.last_folder)))

    # ---------------------------------------------------------- ajustes
    def save_settings(self):
        s = self.settings
        s.setValue("out_dir", self.out_dir.text().strip())
        s.setValue("density", self.density.currentIndex())
        for k, cb in self.diff_boxes.items():
            s.setValue(f"diff_{k}", cb.isChecked())
        for name in ("cb_sp", "cb_sections", "cb_sustain", "cb_hopo", "cb_chords", "cb_solos", "cb_open", "cb_tap",
                     "cb_precise"):
            s.setValue(name, getattr(self, name).isChecked())
        s.setValue("bg_mode", self.bg_group.checkedId())

    def load_settings(self):
        s = self.settings
        self.out_dir.setText(s.value("out_dir", "") or default_songs_dir())
        self.density.setCurrentIndex(int(s.value("density", 1)))
        for k, cb in self.diff_boxes.items():
            cb.setChecked(s.value(f"diff_{k}", True, type=bool))
        for name in ("cb_sp", "cb_sections", "cb_sustain", "cb_hopo", "cb_chords", "cb_solos", "cb_open", "cb_tap",
                     "cb_precise"):
            cb = getattr(self, name)
            cb.setChecked(s.value(name, cb.isChecked(), type=bool))
        btn = self.bg_group.button(int(s.value("bg_mode", 0)))
        if btn:
            btn.setChecked(True)

    def closeEvent(self, e):
        if self.worker and self.worker.isRunning():
            r = QMessageBox.question(self, "Creando canción",
                                     "Todavía se está creando una canción. ¿Cancelarla y salir?")
            if r != QMessageBox.Yes:
                e.ignore()
                return
            self.worker.cancel()
            if not self.worker.wait(8000):
                self.save_settings()
                os._exit(0)  # ffmpeg/IA no se pueden interrumpir al instante
        self.save_settings()
        super().closeEvent(e)


def main():
    if sys.platform == "win32":
        try:  # icono propio en la barra de tareas
            import ctypes

            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("CloneHeroMakeSongs")
        except Exception:
            pass
    os.environ.setdefault("QT_ENABLE_HIGHDPI_SCALING", "1")
    app = QApplication(sys.argv)
    app.setApplicationName("Clone Hero Song Maker")
    app.setStyleSheet(STYLE.replace("CHECK_SVG", CHECK_SVG))
    if ICON.exists():
        app.setWindowIcon(QIcon(str(ICON)))
    w = MainWindow()
    w.show()
    sys.exit(app.exec())

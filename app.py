"""Lanzador de Clone Hero Song Maker."""
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

# Con pythonw.exe (sin consola) no hay stdout/stderr: guardar los mensajes en un log.
if sys.stdout is None or sys.stderr is None:
    log_path = ROOT / "registro.log"
    if log_path.exists() and log_path.stat().st_size > 1_000_000:
        log_path.unlink()
    log = open(log_path, "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stdout or log
    sys.stderr = sys.stderr or log
os.environ.setdefault("PYTHONIOENCODING", "utf-8")

from chartmaker.gui import main  # noqa: E402

if __name__ == "__main__":
    main()

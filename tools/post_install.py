"""Pasos finales de la instalación: herramientas, GPU, modelo de IA y acceso directo.

Este proceso nunca importa PyTorch: así, en Windows, puede reinstalarlo sin que sus DLL
estén bloqueadas. Todo lo que usa PyTorch se ejecuta en subprocesos.
"""

import json
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from chartmaker.i18n import set_language, system_language, tr  # noqa: E402  (no importa PyTorch)

set_language(system_language())

GPU_PROBE = """
import json, torch
r = {"cuda": torch.cuda.is_available()}
if r["cuda"]:
    major, minor = torch.cuda.get_device_capability(0)
    r["name"] = torch.cuda.get_device_name(0)
    r["arch"] = f"sm_{major}{minor}"
    r["supported"] = r["arch"] in torch.cuda.get_arch_list()
    if r["supported"]:
        try:
            (torch.ones(8, device="cuda") * 2).sum().item()
        except Exception:
            r["supported"] = False
print(json.dumps(r))
"""


def py(code: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, cwd=ROOT)


def gpu_info() -> dict:
    out = py(GPU_PROBE)
    try:
        return json.loads(out.stdout.strip().splitlines()[-1])
    except Exception:
        print(out.stderr[-500:])
        return {"cuda": False}


def check_tools():
    import imageio_ffmpeg

    print(f"   ffmpeg: {Path(imageio_ffmpeg.get_ffmpeg_exe()).name}")
    import deno

    print(f"   {tr('deno (para YouTube)')}: {Path(deno.find_deno_bin()).name}")


def install_cuda128() -> bool:
    """Las GPU más nuevas (p. ej. RTX 50) necesitan PyTorch compilado con CUDA 12.8."""
    uv = shutil.which("uv")
    if not uv:
        return False
    cmd = [uv, "pip", "install", "--python", sys.executable,
           "--reinstall-package", "torch", "--reinstall-package", "torchaudio",
           "torch==2.11.0", "torchaudio==2.11.0", "--index-url", "https://download.pytorch.org/whl/cu128"]
    return subprocess.run(cmd, cwd=ROOT).returncode == 0


def setup_gpu():
    info = gpu_info()
    if not info.get("cuda"):
        print("   " + tr("No se detecta GPU NVIDIA: el modo IA usará la CPU (más lento)."))
        return
    if not info.get("supported"):
        print("   " + tr("Tu GPU {name} ({arch}) necesita PyTorch con CUDA 12.8. Instalándolo...",
                         name=info["name"], arch=info["arch"]))
        if install_cuda128():
            info = gpu_info()
    if info.get("cuda") and info.get("supported"):
        print("   " + tr("GPU NVIDIA lista: {name} (modo IA rápido)", name=info["name"]))
    else:
        print("   " + tr("La GPU no es compatible: el modo IA usará la CPU (más lento)."))


def download_model():
    print("   " + tr("Descargando el modelo de IA (unos 80 MB)..."))
    out = py("from demucs.pretrained import get_model; get_model('htdemucs_6s'); print('ok')")
    if "ok" not in out.stdout:
        print("   " + tr("AVISO: no se pudo descargar el modelo; se descargará al usar el modo IA por primera vez."))
        print(out.stderr[-400:])


def _ps(value) -> str:
    """Texto como cadena de PowerShell entre comillas simples."""
    return "'" + str(value).replace("'", "''") + "'"


def make_shortcut():
    if sys.platform != "win32":
        return
    pyw = ROOT / ".venv" / "Scripts" / "pythonw.exe"
    ps = f"""
$d = [Environment]::GetFolderPath('Desktop')
$s = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $d 'Clone Hero Song Maker.lnk'))
$s.TargetPath = {_ps(pyw)}
$s.Arguments = {_ps(f'"{ROOT / "app.py"}"')}
$s.WorkingDirectory = {_ps(ROOT)}
$s.IconLocation = {_ps(ROOT / "assets" / "icon.ico")}
$s.Description = {_ps(tr('Crea canciones de Clone Hero'))}
$s.Save()
"""
    r = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", ps])
    if r.returncode == 0:
        print("   " + tr("Acceso directo creado en el escritorio."))
    else:
        print("   " + tr("No se pudo crear el acceso directo: usa «Clone Hero Song Maker.bat»."))


if __name__ == "__main__":
    check_tools()
    setup_gpu()
    download_model()
    make_shortcut()

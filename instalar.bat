@echo off
chcp 65001 >nul
cd /d "%~dp0"

rem Idioma de Windows: espanol o ingles / Windows language: Spanish or English
set "UILANG=en"
for /f %%L in ('powershell -NoProfile -Command "(Get-UICulture).TwoLetterISOLanguageName" 2^>nul') do set "UILANG=%%L"
if /i "%UILANG%"=="es" goto :lang_es

set "T_TITLE=Installer - Clone Hero Song Maker"
set "T_HEAD=Clone Hero Song Maker - Installer"
set "M_INTRO1=Everything needed will be downloaded (about 3 GB, includes the AI with NVIDIA support)."
set "M_INTRO2=It can take 5 to 20 minutes depending on your connection."
set "M_INTRO3=If it was already installed, this updates it."
set "M_UV_INSTALL=[1/5] Installing the uv package manager..."
set "M_UV_HAVE=[1/5] uv is already installed. Updating it..."
set "M_VC=[2/5] Checking Microsoft Visual C++ (needed by the AI)..."
set "M_VC_INSTALL=       Installing Microsoft Visual C++ Redistributable."
set "M_VC_ASK=       Windows will ask for permission: click Yes."
set "M_VC_WARN=       WARNING: could not install it. If AI mode fails, install vc_redist.x64.exe from Microsoft's website."
set "M_SYNC=[3/5] Installing Python and the libraries..."
set "M_YT=[4/5] Updating the YouTube downloader..."
set "M_POST=[5/5] Preparing the AI and the shortcut..."
set "M_DONE=Done. Open Clone Hero Song Maker from the desktop."
set "M_ERR=ERROR during installation. Check your internet connection and run install.bat again."
goto :lang_done

:lang_es
set "T_TITLE=Instalador - Clone Hero Song Maker"
set "T_HEAD=Clone Hero Song Maker - Instalador"
set "M_INTRO1=Se descargara todo lo necesario (unos 3 GB, incluye la IA con soporte NVIDIA)."
set "M_INTRO2=Puede tardar entre 5 y 20 minutos segun tu conexion."
set "M_INTRO3=Si ya estaba instalado, esto lo actualiza."
set "M_UV_INSTALL=[1/5] Instalando el gestor de paquetes uv..."
set "M_UV_HAVE=[1/5] uv ya esta instalado. Actualizandolo..."
set "M_VC=[2/5] Comprobando Microsoft Visual C++ (lo necesita la IA)..."
set "M_VC_INSTALL=       Instalando Microsoft Visual C++ Redistributable."
set "M_VC_ASK=       Windows pedira permiso: pulsa Si."
set "M_VC_WARN=       AVISO: no se pudo instalar. Si el modo IA falla, instala vc_redist.x64.exe desde la web de Microsoft."
set "M_SYNC=[3/5] Instalando Python y las librerias..."
set "M_YT=[4/5] Actualizando el descargador de YouTube..."
set "M_POST=[5/5] Preparando la IA y el acceso directo..."
set "M_DONE=Listo. Abre Clone Hero Song Maker desde el escritorio."
set "M_ERR=ERROR durante la instalacion. Revisa tu conexion a internet y vuelve a ejecutar instalar.bat."

:lang_done
title %T_TITLE%
echo.
echo  ============================================
echo    %T_HEAD%
echo  ============================================
echo.
echo  %M_INTRO1%
echo  %M_INTRO2%
echo  %M_INTRO3%
echo.

set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if not errorlevel 1 goto :have_uv
echo %M_UV_INSTALL%
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; irm https://astral.sh/uv/install.ps1 | iex"
if errorlevel 1 goto :error
where uv >nul 2>nul
if errorlevel 1 goto :error
goto :vcredist
:have_uv
echo %M_UV_HAVE%
uv self update >nul 2>nul

:vcredist
echo %M_VC%
reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Installed >nul 2>nul
if not errorlevel 1 goto :sync
echo %M_VC_INSTALL%
echo %M_VC_ASK%
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; $f = Join-Path $env:TEMP 'vc_redist.x64.exe'; Invoke-WebRequest 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $f -UseBasicParsing; $p = Start-Process $f -ArgumentList '/install','/passive','/norestart' -Verb RunAs -Wait -PassThru; if ($p.ExitCode -in 0,1638,3010) { exit 0 } else { exit 1 }"
if errorlevel 1 echo %M_VC_WARN%

:sync
echo %M_SYNC%
uv sync --frozen
if errorlevel 1 goto :error

echo %M_YT%
uv pip install --upgrade "yt-dlp[default]"

echo %M_POST%
".venv\Scripts\python.exe" tools\post_install.py
if errorlevel 1 goto :error

echo.
echo  %M_DONE%
echo.
pause
exit /b 0

:error
echo.
echo  %M_ERR%
pause
exit /b 1

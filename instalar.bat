@echo off
chcp 65001 >nul
title Instalador - Clone Hero Song Maker
cd /d "%~dp0"
echo.
echo  ============================================
echo    Clone Hero Song Maker - Instalador
echo  ============================================
echo.
echo  Se descargara todo lo necesario (unos 3 GB, incluye la IA con soporte NVIDIA).
echo  Puede tardar entre 5 y 20 minutos segun tu conexion.
echo  Si ya estaba instalado, esto lo actualiza.
echo.

set "PATH=%USERPROFILE%\.local\bin;%PATH%"
where uv >nul 2>nul
if not errorlevel 1 goto :have_uv
echo [1/5] Instalando el gestor de paquetes uv...
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; irm https://astral.sh/uv/install.ps1 | iex"
if errorlevel 1 goto :error
where uv >nul 2>nul
if errorlevel 1 goto :error
goto :vcredist
:have_uv
echo [1/5] uv ya esta instalado. Actualizandolo...
uv self update >nul 2>nul

:vcredist
echo [2/5] Comprobando Microsoft Visual C++ (lo necesita la IA)...
reg query "HKLM\SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64" /v Installed >nul 2>nul
if not errorlevel 1 goto :sync
echo        Instalando Microsoft Visual C++ Redistributable.
echo        Windows pedira permiso: pulsa "Si".
powershell -NoProfile -ExecutionPolicy Bypass -Command "[Net.ServicePointManager]::SecurityProtocol = 'Tls12'; $f = Join-Path $env:TEMP 'vc_redist.x64.exe'; Invoke-WebRequest 'https://aka.ms/vs/17/release/vc_redist.x64.exe' -OutFile $f -UseBasicParsing; $p = Start-Process $f -ArgumentList '/install','/passive','/norestart' -Verb RunAs -Wait -PassThru; if ($p.ExitCode -in 0,1638,3010) { exit 0 } else { exit 1 }"
if errorlevel 1 echo        AVISO: no se pudo instalar. Si el modo IA falla, instala "vc_redist.x64.exe" desde la web de Microsoft.

:sync
echo [3/5] Instalando Python y las librerias...
uv sync --frozen
if errorlevel 1 goto :error

echo [4/5] Actualizando el descargador de YouTube...
uv pip install --upgrade "yt-dlp[default]"

echo [5/5] Preparando la IA y el acceso directo...
".venv\Scripts\python.exe" tools\post_install.py
if errorlevel 1 goto :error

echo.
echo  Listo. Abre "Clone Hero Song Maker" desde el escritorio.
echo.
pause
exit /b 0

:error
echo.
echo  ERROR durante la instalacion. Revisa tu conexion a internet y vuelve a ejecutar instalar.bat.
pause
exit /b 1

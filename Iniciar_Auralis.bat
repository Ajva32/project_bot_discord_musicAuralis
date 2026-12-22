@echo off
setlocal
cd /d "%~dp0"
title Auralis - Discord Music Bot

echo ==========================================
echo            INICIANDO AURALIS
echo ==========================================

if not exist "main.py" (
    echo [ERROR] No encuentro main.py en esta carpeta.
    goto :error
)

if not exist "secret.env" (
    echo [ERROR] Falta secret.env con DISCORD_TOKEN.
    goto :error
)

if not exist ".venv\Scripts\python.exe" (
    echo [ERROR] No existe .venv\Scripts\python.exe
    echo Crea primero el entorno virtual e instala requirements.txt.
    goto :error
)

where ffmpeg >nul 2>&1
if errorlevel 1 (
    echo [AVISO] FFmpeg no esta disponible en PATH; la musica podria fallar.
)

echo Ejecutando Auralis con el Python del entorno virtual...
echo Para apagar el bot pulsa Ctrl+C en esta ventana.
echo.
".venv\Scripts\python.exe" -u "main.py"
set "EXITCODE=%ERRORLEVEL%"
echo.
echo [INFO] Auralis se ha detenido. Codigo de salida: %EXITCODE%
pause
exit /b %EXITCODE%

:error
echo.
pause
exit /b 1

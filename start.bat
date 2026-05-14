@echo off
setlocal
cd /d "%~dp0"

echo Starting Chat Company...

tasklist | find /I "ollama.exe" >nul
if errorlevel 1 (
    echo Ollama is not running. Starting Ollama...
    start "Ollama" cmd /c "ollama serve"
    timeout /t 3 /nobreak >nul
) else (
    echo Ollama is already running.
)

if not exist "backend\dist\chatcompany.exe" (
    echo Backend EXE was not found: backend\dist\chatcompany.exe
    echo First build the backend EXE with PyInstaller.
    pause
    exit /b 1
)

start "Chat Company Backend" "backend\dist\chatcompany.exe"

timeout /t 5 /nobreak >nul

start "" "http://127.0.0.1:8000"

echo System started.
pause

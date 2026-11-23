@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv ".venv" 2>nul
    if not exist ".venv\Scripts\python.exe" python -m venv ".venv"
)
if not exist ".venv\Scripts\python.exe" (
    echo No se pudo crear el entorno virtual.
    exit /b 1
)
if not exist ".venv\.orqobs-installed" (
    ".venv\Scripts\python.exe" -m pip install -e ".[dev]" || exit /b 1
    echo ok> ".venv\.orqobs-installed"
)
".venv\Scripts\python.exe" -m orqobs %*

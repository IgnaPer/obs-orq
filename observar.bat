@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
    py -3 -m venv ".venv" 2>nul
    if not exist ".venv\Scripts\python.exe" python -m venv ".venv"
)
if not exist ".venv\Scripts\python.exe" goto :novenv
if not exist ".venv\.orqobs-installed" (
    ".venv\Scripts\python.exe" -m pip install -e ".[dev]"
    if errorlevel 1 goto :fail
    echo ok> ".venv\.orqobs-installed"
)
rem Dashboard sin consola (pythonw); --tui, --once y --help se quedan en la consola.
echo %* | findstr /i /c:"--tui" /c:"--once" /c:"--help" >nul
if not errorlevel 1 goto :consola
start "" ".venv\Scripts\pythonw.exe" -m orqobs %*
exit /b 0

:consola
".venv\Scripts\python.exe" -m orqobs %*
exit /b %errorlevel%

:novenv
echo No se pudo crear el entorno virtual.
exit /b 1

:fail
rem exit /b dentro de un bloque con || no propaga el codigo cuando se invoca con cmd /c
exit /b 1

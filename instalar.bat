@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Obs.Orq (Observabilidad en orquestacion de IA) - instalacion

set "PY="
set "OLDV="
call :probar "py -3"
if not defined PY call :probar "python"
if not defined PY goto :nopython

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    call %PY% -m venv ".venv"
    if errorlevel 1 goto :fail
)
if not exist ".venv\.orqobs-installed" (
    echo Instalando dependencias...
    ".venv\Scripts\python.exe" -m pip install -e ".[dev]"
    if errorlevel 1 goto :fail
    echo ok> ".venv\.orqobs-installed"
)

echo Creando acceso directo en el Escritorio...
powershell -NoProfile -ExecutionPolicy Bypass -File "tools\crear_acceso_directo.ps1"
if errorlevel 1 goto :fail

echo.
echo Listo. Abri "Obs.Orq" desde el Escritorio.
exit /b 0

:probar
rem Si el interprete %~1 es 3.11 o superior lo elige (PY); si es mas viejo, guarda su version (OLDV).
call %~1 -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1
if not errorlevel 1 (
    set "PY=%~1"
    exit /b 0
)
for /f "delims=" %%v in ('call %~1 -c "import sys; print(sys.version.split()[0])" 2^>nul') do set "OLDV=%%v"
exit /b 0

:nopython
if defined OLDV (
    echo Encontre Python %OLDV%, se necesita 3.11 o superior.
) else (
    echo No encontre Python 3.11 o superior.
)
where winget >nul 2>&1
if errorlevel 1 (
    echo Instala Python 3.11 o superior desde https://www.python.org/downloads/ y volve a ejecutar este archivo.
    exit /b 1
)
echo Instalando Python con winget...
winget install -e --id Python.Python.3.12 --scope user --accept-package-agreements --accept-source-agreements
echo Cuando termine, cerra esta ventana y volve a ejecutar instalar.bat.
exit /b 1

:fail
echo La instalacion fallo. Revisa los mensajes de arriba.
exit /b 1

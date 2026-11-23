@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo Orquestador de Observabilidad - instalacion

set "PY="
py -3 --version >nul 2>&1 && set "PY=py -3"
if not defined PY python --version >nul 2>&1 && set "PY=python"
if not defined PY goto :nopython

if not exist ".venv\Scripts\python.exe" (
    echo Creando entorno virtual...
    %PY% -m venv ".venv"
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
echo Listo. Abri "Orquestador de Observabilidad" desde el Escritorio.
exit /b 0

:nopython
echo No encontre Python 3.11 o superior.
where winget >nul 2>&1
if errorlevel 1 (
    echo Instalalo desde https://www.python.org/downloads/ y volve a ejecutar este archivo.
    exit /b 1
)
echo Instalando Python con winget...
winget install -e --id Python.Python.3.12
echo Cuando termine, cerra esta ventana y volve a ejecutar instalar.bat.
exit /b 1

:fail
echo La instalacion fallo. Revisa los mensajes de arriba.
exit /b 1

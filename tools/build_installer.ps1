# Construye dist\ObsOrq-Setup-<version>.exe: PyInstaller (onedir) + arte del asistente + Inno Setup 6.
#   powershell -ExecutionPolicy Bypass -File tools\build_installer.ps1
$ErrorActionPreference = 'Stop'
$repo = Split-Path -Parent $PSScriptRoot
Set-Location $repo
$py = Join-Path $repo '.venv\Scripts\python.exe'
if (-not (Test-Path $py)) { throw 'Falta .venv: ejecuta instalar.bat primero.' }

$iscc = @("$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe", "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe") |
    Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) {
    throw 'Falta Inno Setup 6. Instalalo con: winget install -e --id JRSoftware.InnoSetup --scope user'
}

& $py -m pip install --quiet -e ".[build]"
$version = (& $py -c "import tomllib;print(tomllib.load(open('pyproject.toml','rb'))['project']['version'])").Trim()

& $py tools\make_installer_art.py
if (Test-Path build) { Remove-Item build -Recurse -Force }
& $py -m PyInstaller installer\obsorq.spec --noconfirm --distpath build\dist --workpath build\work
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller fallo' }

& $iscc "/DAppVersion=$version" installer\obsorq.iss
if ($LASTEXITCODE -ne 0) { throw 'ISCC fallo' }
$setup = Get-Item "dist\ObsOrq-Setup-$version.exe"
'{0}  ({1:N1} MB)' -f $setup.FullName, ($setup.Length / 1MB)

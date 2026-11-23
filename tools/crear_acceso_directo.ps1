# Crea un acceso directo "Orquestador de Observabilidad" en el Escritorio (o en la carpeta indicada).
#   powershell -ExecutionPolicy Bypass -File tools\crear_acceso_directo.ps1 [-Destino <carpeta>]
param([string]$Destino = [Environment]::GetFolderPath('Desktop'))

$repo = Split-Path -Parent $PSScriptRoot
$lnk = Join-Path $Destino 'Orquestador de Observabilidad.lnk'
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
$s.TargetPath = Join-Path $repo 'observar.bat'
$s.WorkingDirectory = $repo
$s.IconLocation = (Join-Path $repo 'assets\orqobs.ico') + ',0'
$s.Description = 'Monitor de sesiones locales de IA (solo lectura)'
$s.WindowStyle = 1
$s.Save()
Write-Output "Acceso directo creado: $lnk"

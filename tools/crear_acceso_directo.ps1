# Crea un acceso directo "Obs.Orq" en el Escritorio (o en la carpeta indicada).
#   powershell -ExecutionPolicy Bypass -File tools\crear_acceso_directo.ps1 [-Destino <carpeta>]
# Abre el dashboard sin dejar una consola: apunta a pythonw del entorno virtual (o, si todavia no existe,
# a observar.bat, que lo crea).
param([string]$Destino = [Environment]::GetFolderPath('Desktop'))

$repo = Split-Path -Parent $PSScriptRoot
$lnk = Join-Path $Destino 'Obs.Orq.lnk'
$pyw = Join-Path $repo '.venv\Scripts\pythonw.exe'
$sh = New-Object -ComObject WScript.Shell
$s = $sh.CreateShortcut($lnk)
if (Test-Path $pyw) {
    $s.TargetPath = $pyw
    $s.Arguments = '-m orqobs'
} else {
    $s.TargetPath = Join-Path $repo 'observar.bat'
    $s.Arguments = ''
}
$s.WorkingDirectory = $repo
$s.IconLocation = (Join-Path $repo 'assets\orqobs.ico') + ',0'
$s.Description = 'Obs.Orq - observabilidad de sesiones locales de IA (solo lectura)'
$s.WindowStyle = 1
$s.Save()
Write-Output "Acceso directo creado: $lnk"

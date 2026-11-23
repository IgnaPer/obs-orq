# Crea un acceso directo "Obs.Orq" en el Escritorio (o en la carpeta indicada).
#   powershell -ExecutionPolicy Bypass -File tools\crear_acceso_directo.ps1 [-Destino <carpeta>]
# Abre el dashboard sin dejar una consola: apunta a pythonw del entorno virtual (o, si todavia no existe,
# a observar.bat, que lo crea). Le fija el mismo AppUserModelID que usa la app (orqobs/gui.py, APP_ID), asi la
# barra de tareas muestra el icono de la luna y no el de Python, tambien al fijarlo.
param([string]$Destino = [Environment]::GetFolderPath('Desktop'))

$AppId = 'ObsOrq.Dashboard'

Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
public static class ShortcutAppId {
    [StructLayout(LayoutKind.Sequential, Pack = 4)]
    struct PROPERTYKEY { public Guid fmtid; public uint pid; }
    [StructLayout(LayoutKind.Explicit)]
    struct PROPVARIANT {
        [FieldOffset(0)] public ushort vt;
        [FieldOffset(8)] public IntPtr p;
        [FieldOffset(16)] public IntPtr pad;
    }
    [ComImport, Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
    interface IPropertyStore {
        void GetCount(out uint c);
        void GetAt(uint i, out PROPERTYKEY k);
        void GetValue(ref PROPERTYKEY k, out PROPVARIANT v);
        void SetValue(ref PROPERTYKEY k, ref PROPVARIANT v);
        void Commit();
    }
    [DllImport("shell32.dll", CharSet = CharSet.Unicode)]
    static extern int SHGetPropertyStoreFromParsingName(string path, IntPtr pbc, int flags, ref Guid riid, out IPropertyStore store);
    public static void Set(string lnk, string id) {
        Guid iid = new Guid("886D8EEB-8CF2-4446-8D02-CDBA1DBDCF99");
        IPropertyStore store;
        int hr = SHGetPropertyStoreFromParsingName(lnk, IntPtr.Zero, 2, ref iid, out store);   // GPS_READWRITE
        if (hr != 0) Marshal.ThrowExceptionForHR(hr);
        PROPERTYKEY key = new PROPERTYKEY();
        key.fmtid = new Guid("9F4C2855-9F79-4B39-A8D0-E1D42DE1D5F3");   // System.AppUserModel.ID
        key.pid = 5;
        PROPVARIANT v = new PROPVARIANT();
        v.vt = 31;                                                       // VT_LPWSTR
        v.p = Marshal.StringToCoTaskMemUni(id);
        store.SetValue(ref key, ref v);
        store.Commit();
        Marshal.FreeCoTaskMem(v.p);
        Marshal.ReleaseComObject(store);
    }
}
'@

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
try {
    [ShortcutAppId]::Set($lnk, $AppId)
} catch {
    Write-Warning "No pude fijar el AppUserModelID en el acceso directo: $($_.Exception.Message)"
}
Write-Output "Acceso directo creado: $lnk"

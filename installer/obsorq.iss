; Obs.Orq - instalador (Inno Setup 6). Compilar con tools\build_installer.ps1 (pasa /DAppVersion y /DSourceDir).
#ifndef AppVersion
  #define AppVersion "0.1.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\build\dist\Obs.Orq"
#endif

[Setup]
AppId={{6F3B2D1A-8C47-4E59-9A1D-3B7C5E02F4A6}
AppName=Obs.Orq
AppVersion={#AppVersion}
AppVerName=Obs.Orq {#AppVersion}
AppPublisher=Obs.Orq contributors
DefaultDirName={localappdata}\Programs\Obs.Orq
PrivilegesRequired=lowest
WizardStyle=modern
ShowLanguageDialog=auto
LanguageDetectionMethod=uilanguage
DisableProgramGroupPage=yes
DisableReadyPage=yes
DisableDirPage=no
DisableWelcomePage=no
AppMutex=Local\ObsOrq.Dashboard
SetupIconFile=..\assets\orqobs.ico
UninstallDisplayIcon={app}\Obs.Orq.exe
UninstallDisplayName=Obs.Orq
OutputDir=..\dist
OutputBaseFilename=ObsOrq-Setup-{#AppVersion}
Compression=lzma2/ultra64
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
WizardImageFile=art\wizard-100.bmp,art\wizard-125.bmp,art\wizard-150.bmp,art\wizard-175.bmp,art\wizard-200.bmp,art\wizard-225.bmp,art\wizard-250.bmp
WizardSmallImageFile=art\small-100.bmp,art\small-125.bmp,art\small-150.bmp,art\small-175.bmp,art\small-200.bmp,art\small-225.bmp,art\small-250.bmp

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[CustomMessages]
spanish.StartupTask=Iniciar Obs.Orq con Windows
english.StartupTask=Start Obs.Orq with Windows
spanish.LaunchApp=Abrir Obs.Orq
english.LaunchApp=Open Obs.Orq
spanish.NoWebView2=No se encontró Microsoft Edge WebView2 Runtime, que el dashboard necesita (Windows 11 lo trae). Puedes continuar e instalarlo después desde:%n%nhttps://developer.microsoft.com/microsoft-edge/webview2/
english.NoWebView2=Microsoft Edge WebView2 Runtime was not found; the dashboard needs it (Windows 11 includes it). You can continue and install it later from:%n%nhttps://developer.microsoft.com/microsoft-edge/webview2/

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"
Name: "startup"; Description: "{cm:StartupTask}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{autoprograms}\Obs.Orq"; Filename: "{app}\Obs.Orq.exe"; AppUserModelID: "ObsOrq.Dashboard"
Name: "{autodesktop}\Obs.Orq"; Filename: "{app}\Obs.Orq.exe"; AppUserModelID: "ObsOrq.Dashboard"; Tasks: desktopicon
Name: "{userstartup}\Obs.Orq"; Filename: "{app}\Obs.Orq.exe"; AppUserModelID: "ObsOrq.Dashboard"; Tasks: startup

[Run]
Filename: "{app}\Obs.Orq.exe"; Description: "{cm:LaunchApp}"; Flags: nowait postinstall skipifsilent

; La configuración y preferencias del usuario (%APPDATA%\orqobs) no se tocan al desinstalar.

[Code]
function WebView2Installed(): Boolean;
var
  v: String;
begin
  Result := RegQueryStringValue(HKLM, 'SOFTWARE\WOW6432Node\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v)
         or RegQueryStringValue(HKLM, 'SOFTWARE\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v)
         or RegQueryStringValue(HKCU, 'Software\Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}', 'pv', v);
  if Result then Result := (v <> '') and (v <> '0.0.0.0');
end;

function InitializeSetup(): Boolean;
begin
  Result := True;
  if not WebView2Installed() then
    SuppressibleMsgBox(CustomMessage('NoWebView2'), mbInformation, MB_OK, IDOK);
end;

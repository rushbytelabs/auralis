; Auralis — AI Voice Studio
; Inno Setup 6 script — compiles to ..\release\Auralis-Setup-1.0.0.exe
;
; Per-user install (no UAC): {localappdata}\Programs\Auralis
; User library + caches live in {localappdata}\Auralis\data and are kept on uninstall.

#define MyAppName "Auralis"
#define MyAppTitle "Auralis — AI Voice Studio"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "Auralis"
#define MyAppExeName "Auralis.exe"

[Setup]
AppId={{B2E7A1C4-6D3F-4A9B-9C1E-7F2A5D8B3E61}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppCopyright=Copyright (C) 2026 {#MyAppPublisher}
VersionInfoVersion=1.0.0.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppTitle} Setup
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}
VersionInfoTextVersion={#MyAppVersion}
VersionInfoOriginalFileName=Auralis-Setup-{#MyAppVersion}.exe
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\release
OutputBaseFilename=Auralis-Setup-{#MyAppVersion}
SetupIconFile=assets\auralis.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppTitle}
CloseApplications=yes
RestartApplications=no
WizardStyle=modern dynamic
DisableWelcomePage=no
WizardImageFile=assets\wizard-large-202x386.bmp,assets\wizard-large-269x515.bmp,assets\wizard-large-336x643.bmp,assets\wizard-large-403x772.bmp,assets\wizard-large-430x824.bmp,assets\wizard-large-498x953.bmp,assets\wizard-large-534x1022.bmp
WizardImageFileDynamicDark=assets\wizard-large-202x386.bmp,assets\wizard-large-269x515.bmp,assets\wizard-large-336x643.bmp,assets\wizard-large-403x772.bmp,assets\wizard-large-430x824.bmp,assets\wizard-large-498x953.bmp,assets\wizard-large-534x1022.bmp
WizardImageAlphaFormat=defined
WizardSmallImageFile=assets\wizard-small-58x58.bmp,assets\wizard-small-77x77.bmp,assets\wizard-small-97x97.bmp,assets\wizard-small-116x116.bmp,assets\wizard-small-124x124.bmp,assets\wizard-small-143x143.bmp,assets\wizard-small-159x159.bmp
WizardSmallImageFileDynamicDark=assets\wizard-small-58x58.bmp,assets\wizard-small-77x77.bmp,assets\wizard-small-97x97.bmp,assets\wizard-small-116x116.bmp,assets\wizard-small-124x124.bmp,assets\wizard-small-143x143.bmp,assets\wizard-small-159x159.bmp
WizardImageBackColor=#07080a
WizardImageBackColorDynamicDark=#07080a
WizardSmallImageBackColor=none
WizardSmallImageBackColorDynamicDark=none
Compression=lzma2/max
SolidCompression=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: checkedonce

[Files]
; Complete unpacked desktop app: Auralis.exe, Electron runtime, app.asar and the
; bundled Python engine (backend + FastAPI + frontend dist) in resources\engine.
Source: "..\build\app\Auralis\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Comment: "{#MyAppTitle}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; Comment: "{#MyAppTitle}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#MyAppTitle}}"; WorkingDir: "{app}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
; Remove only caches generated inside the install folder. User creations stay in
; %LOCALAPPDATA%\Auralis\data (library.json, audio, previews) by design.
Type: filesandordirs; Name: "{app}\resources\engine\backend\__pycache__"
Type: filesandordirs; Name: "{app}\resources\engine\backend\app\__pycache__"
Type: files; Name: "{app}\debug.log"

#define AppName "Kevin — личный помощник"
#define AppVersion "1.0.0"
#define AppExeName "Kevin.exe"

[Setup]
AppId={{8FBD7D23-5FD6-46D7-B3D9-56CC7C81B9AB}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=Progressor Studio
DefaultDirName={localappdata}\Programs\Kevin
DefaultGroupName=Kevin
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64
ArchitecturesAllowed=x64
OutputDir=dist\installer
OutputBaseFilename=Kevin-Setup-{#AppVersion}
SetupIconFile=assets\kevin.ico
UninstallDisplayIcon={app}\{#AppExeName}
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
DisableProgramGroupPage=yes
CloseApplications=yes
RestartApplications=no
Uninstallable=yes

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Дополнительные ярлыки:"

[Files]
Source: "dist\Kevin\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "dist\Kevin\_internal\commands.default.json"; DestDir: "{app}"; DestName: "commands.json"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{autoprograms}\Kevin"; Filename: "{app}\{#AppExeName}"
Name: "{autodesktop}\Kevin"; Filename: "{app}\{#AppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#AppExeName}"; Description: "Запустить Kevin"; Flags: nowait postinstall skipifsilent

#ifndef BuildVersion
  #define BuildVersion "0.5.3"
#endif
#ifndef PayloadDir
  #define PayloadDir "..\build\payload"
#endif
#ifndef InstallerDir
  #define InstallerDir "..\dist"
#endif

[Setup]
AppId={{B81E420F-B1BA-49F9-BC85-0C1C3F5142F3}
AppName=JARVIS Windows
AppVersion={#BuildVersion}
AppPublisher=ZEYROX
AppPublisherURL=https://github.com/erwwec/JARVIS-Clone
DefaultDirName={localappdata}\Programs\JARVIS Windows
DefaultGroupName=JARVIS Windows
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
OutputDir={#InstallerDir}
OutputBaseFilename=JARVIS-Setup-{#BuildVersion}-x64
Compression=lzma2/fast
SolidCompression=yes
SetupIconFile=..\app\assets\jarvis.ico
UninstallDisplayIcon={app}\app\assets\jarvis.ico
CloseApplications=yes
RestartApplications=no
DisableWelcomePage=no

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "Создать ярлык на рабочем столе"; GroupDescription: "Ярлыки:"

[Files]
Source: "{#PayloadDir}\app\*"; DestDir: "{app}\app"; Flags: recursesubdirs createallsubdirs ignoreversion
; The previous updater still holds its runtime DLLs until Setup returns.
Source: "{#PayloadDir}\python\*"; DestDir: "{app}\python-{#BuildVersion}"; Flags: recursesubdirs createallsubdirs ignoreversion

[Icons]
Name: "{group}\JARVIS Windows"; Filename: "{app}\python-{#BuildVersion}\pythonw.exe"; Parameters: """{app}\app\launch.pyw"""; IconFilename: "{app}\app\assets\jarvis.ico"; WorkingDir: "{app}\app"
Name: "{autodesktop}\JARVIS Windows"; Filename: "{app}\python-{#BuildVersion}\pythonw.exe"; Parameters: """{app}\app\launch.pyw"""; IconFilename: "{app}\app\assets\jarvis.ico"; WorkingDir: "{app}\app"; Tasks: desktopicon

[Run]
Filename: "{app}\python-{#BuildVersion}\pythonw.exe"; Parameters: """{app}\app\launch.pyw"""; WorkingDir: "{app}\app"; Description: "Запустить JARVIS"; Flags: nowait postinstall skipifsilent
Filename: "{app}\python-{#BuildVersion}\pythonw.exe"; Parameters: """{app}\app\launch.pyw"""; WorkingDir: "{app}\app"; Flags: nowait; Check: RestartRequested

[Code]
function RestartRequested: Boolean;
var
  I: Integer;
begin
  Result := False;
  for I := 1 to ParamCount do
    if CompareText(ParamStr(I), '/RESTARTJARVIS') = 0 then
      Result := True;
end;

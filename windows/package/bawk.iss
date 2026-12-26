; The installer. It needs no administrator: everything goes into the person's own folders.
; build.ps1 gives it Version.
#define Name "Bawk"
#define Guid "6D0C2F0B-52A3-4B7E-9C1D-0E8A5B7F3C21"

[Setup]
AppId={{{#Guid}}
AppName={#Name}
AppVersion={#Version}
AppVerName={#Name} {#Version}
AppPublisher=Dominic Salas
AppPublisherURL=https://github.com/dominic-salas/bawk
AppSupportURL=https://github.com/dominic-salas/bawk/issues
AppUpdatesURL=https://github.com/dominic-salas/bawk/releases
VersionInfoVersion={#Version}
DefaultDirName={localappdata}\Programs\{#Name}
DisableDirPage=auto
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
OutputDir=..\dist
OutputBaseFilename=Bawk-{#Version}-setup
SetupIconFile=..\bawk\bawk.ico
UninstallDisplayIcon={app}\Bawk.exe
UninstallDisplayName={#Name}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
CloseApplications=no

[Files]
Source: "..\dist\Bawk\*"; DestDir: "{app}"; Excludes: "BawkBackground.exe"; Flags: ignoreversion recursesubdirs

[InstallDelete]
; Program files of the version before. What the person made is somewhere else.
Type: filesandordirs; Name: "{app}\_internal"

[Icons]
Name: "{autoprograms}\{#Name}"; Filename: "{app}\Bawk.exe"
Name: "{autodesktop}\{#Name}"; Filename: "{app}\Bawk.exe"; Tasks: desktop

[Tasks]
Name: startup; Description: "Start Bawk when I sign in to Windows, so the shortcut always works"
Name: desktop; Description: "Put an icon on the desktop"; Flags: unchecked

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#Name}"; ValueData: """{app}\Bawk.exe"" --background"; Tasks: startup
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: none; ValueName: "{#Name}"; Flags: uninsdeletevalue

[Run]
Filename: "{app}\Bawk.exe"; Description: "Open Bawk"; Flags: nowait postinstall skipifsilent

[Code]
function EndBawk(): Boolean;
var
  Result1: Integer;
begin
  Result := True;
  if FileExists(ExpandConstant('{app}\Bawk.exe')) then
    Result := Exec(ExpandConstant('{app}\Bawk.exe'), '--quit', '', SW_HIDE, ewWaitUntilTerminated, Result1)
      and (Result1 = 0);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  Result := '';
  if not EndBawk() then
    Result := '{#Name} is still running. Quit it with the icon near the clock, then try again.';
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Data: String;
begin
  if Step = usUninstall then
    EndBawk();
  Data := ExpandConstant('{localappdata}\{#Name}');
  if (Step = usPostUninstall) and DirExists(Data) then
    if SuppressibleMsgBox('Also delete your settings, words, history and the speech model (650 MB)?' #13#10#13#10
      'Choose No to keep them for the next time you install Bawk.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
      DelTree(Data, True, True, True);
end;

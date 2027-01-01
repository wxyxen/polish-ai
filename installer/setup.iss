; Installs for the current user only, so no administrator password is needed.
[Setup]
AppId={{6B0F0C0E-52C1-4B60-9D5B-0C4B5E1E7A21}
AppName=Polish AI
AppVersion={#Version}
AppPublisher=wxyxen
AppPublisherURL=https://github.com/wxyxen/polish-ai
DefaultDirName={localappdata}\Programs\Polish AI
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0
LicenseFile=..\LICENSE
SetupIconFile=..\build\app.ico
UninstallDisplayIcon={app}\PolishAI.exe
OutputDir=..\dist
OutputBaseFilename=PolishAI-Setup-{#Version}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\PolishAI\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\Polish AI"; Filename: "{app}\PolishAI.exe"

[Run]
Filename: "{app}\PolishAI.exe"; Description: "Start Polish AI"; Flags: nowait postinstall skipifsilent

[Code]
function StopApp(): Boolean;
var
  Code: Integer;
begin
  // Only the installed copy, by its full path. The 32-bit PowerShell can't see those paths
  Result := Exec(ExpandConstant('{sysnative}\WindowsPowerShell\v1.0\powershell.exe'), '-NoProfile -Command "Get-Process PolishAI -ErrorAction SilentlyContinue | ' +
    'Where-Object Path -eq ''' + ExpandConstant('{app}\PolishAI.exe') + ''' | Stop-Process -Force; Start-Sleep 1"',
    '', SW_HIDE, ewWaitUntilTerminated, Code);
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  StopApp();
  Result := '';
end;

procedure CurUninstallStepChanged(Step: TUninstallStep);
var
  Command, Data: String;
begin
  if Step = usUninstall then
    StopApp();
  if Step = usPostUninstall then
  begin
    // "Start with Windows", but only if it starts the copy that was just removed
    if RegQueryStringValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'PolishAI', Command) and
       (Pos(Lowercase(ExpandConstant('{app}')), Lowercase(Command)) > 0) then
      RegDeleteValue(HKCU, 'Software\Microsoft\Windows\CurrentVersion\Run', 'PolishAI');
    Data := ExpandConstant('{userappdata}\PolishAI');
    if DirExists(Data) and not UninstallSilent() then
      if MsgBox('Also delete your settings, history and downloaded AI models? This cannot be undone.',
                mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
        DelTree(Data, True, True, True);
  end;
end;

; Inno Setup 6 script for Desktop Buddy (Phase 11 — Per-User Windows Installer)
; Builds an unsigned per-user Windows installer requiring zero admin privileges.
; Compile with Inno Setup 6 (ISCC.exe), passing SourceDir if custom:
;   ISCC.exe /DSourceDir="..\dist\onedir\Desktop Buddy" /DOutputDir="..\dist\installer" packaging\desktop_buddy.iss

#ifndef MyAppVersion
  #define MyAppVersion "2.0.0"
#endif
#ifndef SourceDir
  #define SourceDir "..\dist\onedir\Desktop Buddy"
#endif
#ifndef OutputDir
  #define OutputDir "..\dist\installer"
#endif

#define MyAppName "Desktop Buddy"
#define MyAppEdition "Christmas x Demon Slayer Edition"
#define MyAppPublisher "DesktopBuddy"
#define MyAppURL "https://github.com/Rishi-Dev-pro/Desktop-Buddy"
#define MyAppExeName "Desktop Buddy.exe"
#define MyAppUserModelID "com.desktopbuddy.desktop"

[Setup]
AppId={{A7F8E2C4-3D51-4F29-B8E1-7C64D9E2105B}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} v{#MyAppVersion} — {#MyAppEdition}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL={#MyAppURL}
AppUpdatesURL={#MyAppURL}
VersionInfoVersion={#MyAppVersion}.0
VersionInfoProductName={#MyAppName}
VersionInfoProductVersion={#MyAppVersion}.0
VersionInfoCompany={#MyAppPublisher}
VersionInfoDescription={#MyAppName} v{#MyAppVersion} — {#MyAppEdition} Setup
DefaultDirName={localappdata}\Programs\{#MyAppName}
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir={#OutputDir}
OutputBaseFilename=DesktopBuddy-Setup-{#MyAppVersion}-win64
SetupIconFile=..\assets\icons\desktop_buddy.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName}
Compression=lzma2/normal
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes
CloseApplicationsFilter={#MyAppExeName}
RestartApplications=no
AllowNoIcons=yes

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "autostart"; Description: "Start {#MyAppName} automatically when I sign in (applied only if Windows permissions allow)"; GroupDescription: "Startup options (depends on Windows security policy):"; Flags: unchecked

[Files]
; Bundle strictly the PyInstaller one-folder application payload.
; User data remains isolated in %LOCALAPPDATA%\DesktopBuddy and is never overwritten or deleted.
Source: "{#SourceDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelID}"
Name: "{group}\Uninstall {#MyAppName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; AppUserModelID: "{#MyAppUserModelID}"; Tasks: desktopicon

[Registry]
; Optional opt-in HKCU Run entry when user checks the startup task during install.
; Never writes HKLM; never removes unrelated registry entries.
; The ``noerror`` flag keeps this optional entry non-fatal: endpoint AV / OS policy can deny
; an unsigned setup.exe write to HKCU\...\Run, and that must not abort or roll back the
; whole installation. The in-app Settings > startup toggle remains the fallback and reports
; its own permission errors to the user.
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "{#MyAppName}"; ValueData: """{app}\{#MyAppExeName}"" --autostart"; Tasks: autostart; Flags: uninsdeletevalue noerror

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "{cm:LaunchProgram,{#StringChange(MyAppName, '&', '&&')}}"; Flags: nowait postinstall skipifsilent

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  ExistingVal: string;
  UserDataDir: string;
begin
  if CurUninstallStep = usUninstall then
  begin
    // Remove Desktop Buddy's HKCU Run startup value if the user later enabled it in Settings
    // after installing without the installer startup task, leaving all unrelated entries intact.
    if RegQueryStringValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#MyAppName}', ExistingVal) then
      RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', '{#MyAppName}');
    if RegQueryStringValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'DesktopBuddy', ExistingVal) then
      RegDeleteValue(HKEY_CURRENT_USER, 'Software\Microsoft\Windows\CurrentVersion\Run', 'DesktopBuddy');
  end
  else if CurUninstallStep = usPostUninstall then
  begin
    // Preserve %LOCALAPPDATA%\DesktopBuddy automatically during upgrades and silent uninstalls.
    // On interactive uninstall, ask explicitly before removing saved user settings/history.
    UserDataDir := ExpandConstant('{localappdata}\DesktopBuddy');
    if (not UninstallSilent) and DirExists(UserDataDir) then
    begin
      if MsgBox(
        'Do you also want to remove your saved Desktop Buddy settings, chat history, tasks, and custom companions stored in:' +
        Chr(13) + Chr(10) + UserDataDir + Chr(13) + Chr(10) + Chr(13) + Chr(10) +
        'Choose No to preserve your user data for future installs.',
        mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES then
      begin
        DelTree(UserDataDir, True, True, True);
      end;
    end;
  end;
end;

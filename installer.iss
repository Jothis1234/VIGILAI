; VIGIL AI — Universal Windows 10/11 Setup Wizard (Inno Setup 6)
; Produces single-file VIGILAI_Setup.exe with Welcome -> Browse -> Desktop Shortcut -> Progress -> Launch
; Installs --onedir bundle + MSVC runtime DLLs for fast, reliable startup across all Windows PCs.

#define MyAppName "VIGIL AI"
#define MyAppShortName "VIGIL AI"
#define MyAppVersion "1.0.0"
#define MyAppPublisher "VIGIL AI"
#define MyAppURL "https://vigilai-app.github.io/"
#define MyAppExeName "VIGILAI.exe"

[Setup]
AppId={{B7D2F8E4-41A9-4C8B-9D31-5E87B1F92026}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppVerName={#MyAppName} {#MyAppVersion}
AppPublisher={#MyAppPublisher}
AppPublisherURL={#MyAppURL}
AppSupportURL=https://github.com/vigilai-app/vigilai-app.github.io
AppUpdatesURL=https://github.com/vigilai-app/vigilai-app.github.io/releases
MinVersion=10.0
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
DefaultDirName={localappdata}\Programs\VIGIL-AI
DefaultGroupName={#MyAppShortName}
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
DisableReadyPage=no
DisableFinishedPage=no
WizardStyle=modern
SetupIconFile=C:\VIGIL AI\app_icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
UninstallDisplayName={#MyAppName} — Sleep & Drowsiness Detection System
OutputDir=C:\VIGIL AI\installer_output
OutputBaseFilename=VIGILAI_Setup
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Messages]
WelcomeLabel1=Welcome to the [name] Setup Wizard
WelcomeLabel2=This will install [name/ver] (AI Sleep & Drowsiness Detection System) on your computer.%n%nWorks on Windows 10 and Windows 11 (64-bit) without requiring Python or external setup.%n%nClick Next to continue, or Cancel to exit Setup.

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; GroupDescription: "Additional shortcuts:"

[Files]
Source: "C:\VIGIL AI\dist\VIGILAI\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "C:\VIGIL AI\app_icon.ico"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{autoprograms}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\app_icon.ico"; Comment: "Launch VIGIL AI Sleep & Drowsiness Detection System"
Name: "{autoprograms}\Uninstall {#MyAppShortName}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#MyAppShortName}"; Filename: "{app}\{#MyAppExeName}"; WorkingDir: "{app}"; IconFilename: "{app}\app_icon.ico"; Comment: "Launch VIGIL AI Sleep & Drowsiness Detection System"; Tasks: desktopicon

[Run]
Filename: "{sys}\compact.exe"; Parameters: "/c /s:""{app}"" /i /q /exe:lzx"; StatusMsg: "Compressing application files to save disk space..."; Flags: runhidden waituntilterminated
Filename: "{app}\{#MyAppExeName}"; Description: "&Launch {#MyAppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: files; Name: "{app}\desktop_app.log"
Type: files; Name: "{app}\setup_config.json"
Type: files; Name: "{userappdata}\VIGILAI\setup_config.json"

[Code]
procedure CurStepChanged(CurStep: TSetupStep);
var
  StoragePath, EscapedStorage, ShortcutFlag, JsonText: string;
  AppDataDir, AppDir: string;
begin
  if CurStep = ssPostInstall then
  begin
    AppDir := ExpandConstant('{app}');
    StoragePath := ExpandConstant('{localappdata}\VIGILAI\Data');
    ForceDirectories(StoragePath + '\database');
    ForceDirectories(StoragePath + '\sessions');

    EscapedStorage := StoragePath;
    StringChangeEx(EscapedStorage, '\', '\\', True);

    if WizardIsTaskSelected('desktopicon') then
      ShortcutFlag := 'true'
    else
      ShortcutFlag := 'false';

    JsonText :=
      '{' + #13#10 +
      '    "setup_completed": true,' + #13#10 +
      '    "storage_path": "' + EscapedStorage + '",' + #13#10 +
      '    "desktop_shortcut_created": ' + ShortcutFlag + ',' + #13#10 +
      '    "installed_via_wizard": true' + #13#10 +
      '}';

    AppDataDir := ExpandConstant('{userappdata}\VIGILAI');
    ForceDirectories(AppDataDir);
    SaveStringToFile(AppDataDir + '\setup_config.json', JsonText, False);
    SaveStringToFile(AppDir + '\setup_config.json', JsonText, False);
  end;
end;

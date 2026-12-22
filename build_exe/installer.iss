; Установщик WF Компаньон (Inno Setup). Версию задаёт автосборка: iscc /DMyAppVersion=1.0.0 build_exe\installer.iss
#ifndef MyAppVersion
  #define MyAppVersion "1.0.0"
#endif
#define MyAppName "WF Компаньон"
#define MyAppExe "WFCompanion.exe"

[Setup]
AppId={{6E0C5F0A-3B6E-4C57-9D55-5A1F3F6B7C21}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher=ZadrotBot
AppPublisherURL=https://github.com/ZadrotBot/wf-companion
; устанавливаем в папку пользователя: права администратора не нужны
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\WF Companion
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
OutputDir=..\installer_out
OutputBaseFilename=WF-Companion-Setup
SetupIconFile=..\wfc\data\cephalon.ico
UninstallDisplayIcon={app}\{#MyAppExe}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "russian"; MessagesFile: "compiler:Languages\Russian.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\WFCompanion\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExe}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExe}"; Description: "{cm:LaunchProgram,{#MyAppName}}"; Flags: nowait postinstall skipifsilent

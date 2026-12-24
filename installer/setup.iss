; Inno Setup: dist\SkydiveWakeKo 폴더를 설치 파일 하나로 묶는다
#define AppName "Skydive 한국어 호출"
#ifndef AppVersion
  #define AppVersion "0.0.0"
#endif

[Setup]
AppId={{6E0D5C1B-2C0E-4C7B-9B57-6C0D3B1B7A21}
AppName={#AppName}
AppVersion={#AppVersion}
AppPublisher=netsmendev
AppPublisherURL=https://github.com/netsmendev/skydive-wake-ko
DefaultDirName={autopf}\SkydiveWakeKo
DisableDirPage=yes
DisableProgramGroupPage=yes
PrivilegesRequired=admin
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.19041
OutputDir=..\dist
OutputBaseFilename=SkydiveWakeKo-Setup
SetupIconFile=..\build\app.ico
UninstallDisplayIcon={app}\SkydiveWakeKo.exe
UninstallDisplayName={#AppName}
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force

[Languages]
#if FileExists(CompilerPath + "\Languages\Korean.isl")
Name: "ko"; MessagesFile: "compiler:Languages\Korean.isl"
#else
Name: "en"; MessagesFile: "compiler:Default.isl"
#endif

[InstallDelete]
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\SkydiveWakeKo\*"; DestDir: "{app}"; Flags: recursesubdirs ignoreversion
Source: "..\LICENSE"; DestDir: "{app}"
Source: "..\THIRD_PARTY.md"; DestDir: "{app}"

[Icons]
Name: "{autoprograms}\{#AppName}"; Filename: "{app}\SkydiveWakeKo.exe"

[Run]
Filename: "{app}\SkydiveWakeKo.exe"; Description: "지금 실행"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "taskkill.exe"; Parameters: "/F /IM SkydiveWakeKo.exe"; Flags: runhidden; RunOnceId: "stop"
Filename: "schtasks.exe"; Parameters: "/Delete /F /TN SkydiveWakeKo"; Flags: runhidden; RunOnceId: "task"

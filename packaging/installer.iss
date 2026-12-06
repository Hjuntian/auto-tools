#define AppVersion "0.1.0"
[Setup]
AppId={{3C1F408B-5A9D-49BC-96EC-4A9A8A3E423F}
AppName=OzonHelper
AppVersion={#AppVersion}
DefaultDirName={localappdata}\Programs\OzonHelper
DefaultGroupName=OzonHelper
PrivilegesRequired=lowest
OutputDir=..\dist\installer
OutputBaseFilename=OzonHelper_Setup
SetupIconFile=..\assets\app_icon.ico
UninstallDisplayIcon={app}\OzonHelper.exe
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "chinesesimp"; MessagesFile: "compiler:Languages\ChineseSimplified.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "快捷方式："

[Files]
Source: "..\dist\OzonHelper\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\OzonHelper"; Filename: "{app}\OzonHelper.exe"
Name: "{autodesktop}\OzonHelper"; Filename: "{app}\OzonHelper.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\OzonHelper.exe"; Description: "启动 OzonHelper"; Flags: nowait postinstall skipifsilent

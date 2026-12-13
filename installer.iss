; Compile from the project root after building the PyInstaller one-folder bundle.
#define ProductName "Format Convert"
#define ProductVersion "2.0.0"
#define ProductExe "FormatConvert.exe"

[Setup]
AppId={{6610561D-C29D-4BF7-B6DC-46C07C6FBAE6}
AppName={#ProductName}
AppVersion={#ProductVersion}
AppPublisher=Format Convert Project
AppPublisherURL=https://github.com/jiutian303jeff/format-convert
DefaultDirName={localappdata}\Programs\Format Convert
PrivilegesRequired=lowest
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
DisableProgramGroupPage=yes
WizardStyle=modern
ShowLanguageDialog=no
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#ProductExe}
OutputDir=release
OutputBaseFilename=Setup
Compression=lzma2/fast
SolidCompression=yes
VersionInfoVersion=2.0.0.0
CloseApplications=yes
RestartApplications=no

[Languages]
Name: "english"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "dist\FormatConvert\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userdesktop}\{#ProductName}"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; IconFilename: "{app}\{#ProductExe}"
Name: "{userprograms}\Format Convert - File Format Converter"; Filename: "{app}\{#ProductExe}"; WorkingDir: "{app}"; IconFilename: "{app}\{#ProductExe}"


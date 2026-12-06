; Instalador de DrumMirror para Windows (Inno Setup). Lo arma .github/workflows/windows.yml
#define Version "1.0-beta"
[Setup]
AppId={{5F31DE27-0F2A-4948-BC7F-4799D6765EAE}
AppName=DrumMirror
AppVersion={#Version}
AppPublisher=TheDZ
AppPublisherURL=https://github.com/srdar0888-dz/DrumMirror
AppSupportURL=https://github.com/srdar0888-dz/DrumMirror
DefaultDirName={autopf}\DrumMirror
DisableDirPage=yes
DisableProgramGroupPage=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
PrivilegesRequired=admin
LicenseFile=terminos_win.txt
InfoBeforeFile=leeme_beta.txt
OutputBaseFilename=DrumMirror-{#Version}-Windows
OutputDir=..\..\..\salida
Compression=lzma2/max
SolidCompression=yes
UninstallDisplayName=DrumMirror
MinVersion=10.0

[Languages]
Name: "es"; MessagesFile: "compiler:Languages\Spanish.isl"
Name: "en"; MessagesFile: "compiler:Default.isl"

[Files]
Source: "..\..\..\stage\DrumMirror.vst3\*"; DestDir: "{commoncf64}\VST3\DrumMirror.vst3"; Flags: recursesubdirs ignoreversion
Source: "..\..\..\stage\DrumMirror.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "..\..\..\stage\app\*"; DestDir: "{app}\app"; Flags: recursesubdirs ignoreversion
Source: "..\..\..\stage\python\*"; DestDir: "{app}\python"; Flags: recursesubdirs ignoreversion

[Icons]
Name: "{autoprograms}\DrumMirror"; Filename: "{app}\DrumMirror.exe"

[InstallDelete]
Type: filesandordirs; Name: "{app}\app"

; The installer, RAATPack4-Setup.exe: the one file that people download. build_windows.ps1 makes it with Inno Setup 6.
;
; It installs for the person who opens it, so it asks for no administrator password. Their mixes are kept somewhere else, in %APPDATA%\RAATPack4,
; and neither a newer installer nor removing the program touches them.

#ifndef Version
  #error Use build_windows.ps1, which makes the program first and gives its version.
#endif

[Setup]
; Never change this. It is how Windows knows that a newer installer is for the same program.
AppId={{E3D71D48-4471-4814-87DE-DCA2B7B56AAF}
AppName=RAAT-Pack 4
AppVersion={#Version}
AppVerName=RAAT-Pack 4
AppPublisher=Rutgers Asphalt Pavement Laboratory
VersionInfoVersion={#Number}
VersionInfoDescription=RAAT-Pack 4 Setup

PrivilegesRequired=lowest
DefaultDirName={autopf}\RAATPack4
; Programs for x64 processors, which Windows 11 on Arm also runs.
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763

; Two clicks: Install, and Finish.
DisableWelcomePage=no
DisableDirPage=yes
DisableProgramGroupPage=yes
DisableReadyPage=yes
CloseApplications=yes
RestartApplications=no

WizardStyle=modern
WizardImageFile=setup-side.bmp
WizardSmallImageFile=setup-corner.bmp
SetupIconFile=..\icon.ico
UninstallDisplayIcon={app}\RAATPack4.exe
UninstallDisplayName=RAAT-Pack 4

SourceDir=.
OutputDir=..\dist
OutputBaseFilename=RAATPack4-Setup
Compression=lzma2/max
SolidCompression=yes

[Messages]
WelcomeLabel1=Install RAAT-Pack 4
WelcomeLabel2=This is version {#Version}. It takes about a minute, and it needs no Python, MATLAB, Excel or internet.%n%nIf you already have RAAT-Pack 4, this replaces the program. Your mixes and reports are kept.
ClickNext=Click Install to continue, or Cancel to stop.
FinishedHeadingLabel=RAAT-Pack 4 is installed
FinishedLabel=You can open it from the desktop or from the Start menu.
ConfirmUninstall=Do you want to remove %1 from this computer?%n%nYour mixes and reports are kept.

[InstallDelete]
; The parts of an older version, so that none of its calculation files stays beside the new ones.
Type: filesandordirs; Name: "{app}\_internal"

[Files]
Source: "..\dist\RAATPack4\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{autoprograms}\RAAT-Pack 4"; Filename: "{app}\RAATPack4.exe"
Name: "{autodesktop}\RAAT-Pack 4"; Filename: "{app}\RAATPack4.exe"

[Run]
Filename: "{app}\RAATPack4.exe"; Description: "Open RAAT-Pack 4 now"; Flags: nowait postinstall skipifsilent

[Code]
{ The first page is the last one before it installs, so its button says Install and not Next. }
procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpWelcome then
    WizardForm.NextButton.Caption := SetupMessage(msgButtonInstall);
end;

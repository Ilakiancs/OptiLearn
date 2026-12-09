; OptiLearn Windows installer (Inno Setup 6).
; Do not compile this directly: run build_installer.py, which prepares build\stage
; (bundled Python, packages, frontend, models) and then calls ISCC with the version.

#ifndef AppVersion
  #define AppVersion "0.0.0-dev"
#endif
#ifndef StageDir
  #define StageDir "build\stage"
#endif

[Setup]
; Never change AppId: it is how Windows recognises upgrades of the same app.
AppId={{81812327-F83D-448C-8149-B94329E2D056}
AppName=OptiLearn
AppVersion={#AppVersion}
AppVerName=OptiLearn {#AppVersion}
AppPublisher=Opti5 Labs
AppPublisherURL=https://opti-learn.com/
AppSupportURL=https://github.com/Ilakiancs/OptiLearn/issues
; Per-user install: no admin rights needed, and the app can write its database
; next to itself (desktop.py keeps data in {app}\data).
PrivilegesRequired=lowest
DefaultDirName={localappdata}\Programs\OptiLearn
DisableProgramGroupPage=yes
DisableDirPage=auto
OutputDir=dist
OutputBaseFilename=OptiLearn-Setup-{#AppVersion}
SetupIconFile=..\..\optilearn.ico
UninstallDisplayIcon={app}\optilearn.ico
UninstallDisplayName=OptiLearn
LicenseFile=..\..\..\LICENSE
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
MinVersion=10.0.17763
Compression=lzma2/max
SolidCompression=yes
LZMAUseSeparateProcess=yes
LZMANumBlockThreads=4
; desktop.py holds this mutex while running, so Setup asks to close OptiLearn first.
AppMutex=OptiLearn_SingleInstance_Mutex

[Tasks]
Name: "desktopicon"; Description: "Add an OptiLearn icon to the desktop"; GroupDescription: "Shortcuts:"
Name: "firewall"; Description: "Let student phones and tablets connect (adds a Windows Firewall rule; Windows will ask for permission)"; GroupDescription: "Classroom network:"

[InstallDelete]
; Remove the previous version's program files before an upgrade. Classroom data
; in {app}\data and settings in {app}\.env are kept.
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"
Type: filesandordirs; Name: "{app}\frontend"
Type: filesandordirs; Name: "{app}\models"

[Files]
Source: "{#StageDir}\*"; Excludes: "\data\*,\models\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
; Model weights barely compress (about 13%) but are slow to decompress, so storing
; them as-is makes the install much faster for a small increase in download size.
Source: "{#StageDir}\models\*"; DestDir: "{app}\models"; Flags: ignoreversion recursesubdirs createallsubdirs nocompression
Source: "{#StageDir}\data\fonts\*"; DestDir: "{app}\data\fonts"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "{#StageDir}\data\scripts\*"; DestDir: "{app}\data\scripts"; Flags: ignoreversion recursesubdirs createallsubdirs
; Starter curriculum and its search index. Teachers' uploads are added to the same
; index, so an upgrade never overwrites it and uninstall leaves it to the data prompt.
Source: "{#StageDir}\data\curriculum\*"; DestDir: "{app}\data\curriculum"; Flags: onlyifdoesntexist uninsneveruninstall recursesubdirs createallsubdirs
Source: "{#StageDir}\data\curriculum.index"; DestDir: "{app}\data"; Flags: onlyifdoesntexist uninsneveruninstall
Source: "{#StageDir}\data\curriculum_meta.json"; DestDir: "{app}\data"; Flags: onlyifdoesntexist uninsneveruninstall

[Icons]
Name: "{userprograms}\OptiLearn"; Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{app}\OptiLearn.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\optilearn.ico"; Comment: "OptiLearn classroom"
Name: "{userdesktop}\OptiLearn"; Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{app}\OptiLearn.vbs"""; WorkingDir: "{app}"; IconFilename: "{app}\optilearn.ico"; Comment: "OptiLearn classroom"; Tasks: desktopicon

[Run]
; One elevated step: allow the bundled Python (which serves the classroom on ports
; 8000 and 8443, plus DNS and mDNS for joining) through the firewall on any network.
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=""OptiLearn"" >nul & netsh advfirewall firewall add rule name=""OptiLearn"" dir=in action=allow program=""{app}\python\pythonw.exe"" enable=yes profile=any"; Flags: shellexec runhidden waituntilterminated; Verb: runas; Tasks: firewall; StatusMsg: "Allowing student devices through the firewall..."
Filename: "{sys}\wscript.exe"; Parameters: "//nologo ""{app}\OptiLearn.vbs"""; WorkingDir: "{app}"; Description: "Open OptiLearn now"; Flags: postinstall nowait skipifsilent

[UninstallRun]
Filename: "{cmd}"; Parameters: "/c netsh advfirewall firewall delete rule name=""OptiLearn"""; Flags: shellexec runhidden waituntilterminated; Verb: runas; RunOnceId: "RemoveFirewallRule"; Tasks: firewall

[UninstallDelete]
; Files Python and the app create at runtime (bytecode caches, logs, certificates).
Type: filesandordirs; Name: "{app}\python"
Type: filesandordirs; Name: "{app}\app"
Type: files; Name: "{app}\*.log"

[Code]
procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and DirExists(ExpandConstant('{app}\data')) then
  begin
    // SuppressibleMsgBox answers No (keep the data) during a silent uninstall.
    if SuppressibleMsgBox('Also delete classroom data (students, progress, uploaded materials and settings)?' + #13#10#13#10 +
              'Choose No to keep it for a later reinstall.',
              mbConfirmation, MB_YESNO or MB_DEFBUTTON2, IDNO) = IDYES then
    begin
      DelTree(ExpandConstant('{app}\data'), True, True, True);
      DeleteFile(ExpandConstant('{app}\.env'));
      RemoveDir(ExpandConstant('{app}'));
    end;
  end;
end;

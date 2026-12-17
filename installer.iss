#define AppName "SchreibmaschinePY"
#define AppVersion "4.2.4"
#define AppExeName "SchreibmaschinePY.exe"

; Version/URLs der optionalen Direkt-Downloads (bei neuen Pandoc-Releases einfach hier anpassen)
#define PandocVersion "3.14"
#define PandocUrl "https://github.com/jgm/pandoc/releases/download/" + PandocVersion + "/pandoc-" + PandocVersion + "-windows-x86_64.msi"
; Typst nutzt einen festen Dateinamen, daher zeigt /latest/download/ automatisch auf das aktuellste Release
#define TypstUrl "https://github.com/typst/typst/releases/latest/download/typst-x86_64-pc-windows-msvc.zip"

[Setup]
AppId={{8F4B2A1E-7C9D-4E5F-A1B2-3C4D5E6F7A8B}
AppName={#AppName}
AppVersion={#AppVersion}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
OutputDir=dist_installer
OutputBaseFilename=SchreibmaschinePY_Setup
Compression=lzma2
SolidCompression=yes
ArchitecturesInstallIn64BitMode=x64compatible
SetupIconFile=assets\app.ico
UninstallDisplayIcon={app}\{#AppExeName}

; Komplett ohne Administratorrechte (installiert in %LOCALAPPDATA%\Programs\SchreibmaschinePY)
PrivilegesRequired=lowest
ChangesAssociations=yes
ChangesEnvironment=yes

; Lizenzseite (mit Pflicht-Haekchen) und Readme-Anzeige nach der Installation
LicenseFile=LICENSE.txt
InfoAfterFile=README_INSTALL.txt

[Languages]
Name: "german"; MessagesFile: "compiler:Languages\German.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked
Name: "assoc_dj"; Description: "Djot-Dateien (.dj) mit {#AppName} verknuepfen"; GroupDescription: "Dateiverknuepfungen:"
Name: "assoc_djpr"; Description: "Projektdateien (.djpr) mit {#AppName} verknuepfen"; GroupDescription: "Dateiverknuepfungen:"

; Optionale Direkt-Downloads (erscheinen nur, wenn das jeweilige Werkzeug noch fehlt)
Name: "install_pandoc"; Description: "Pandoc {#PandocVersion} direkt herunterladen && installieren (Empfohlen: Word, ePub, HTML && Import)"; GroupDescription: "Optionale Export-Werkzeuge (Benutzerbereich, Internet erforderlich):"; Check: NeedsPandoc
Name: "install_typst"; Description: "Typst (aktuell) direkt herunterladen && installieren (Empfohlen: Buch-PDF && DIN-5008-Briefe)"; GroupDescription: "Optionale Export-Werkzeuge (Benutzerbereich, Internet erforderlich):"; Check: NeedsTypst

[Files]
Source: "build_nuitka\main.dist\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs
Source: "Zusatzprogramme_installieren.cmd"; DestDir: "{app}"; Flags: ignoreversion
Source: "LICENSE.txt"; DestDir: "{app}"; Flags: ignoreversion
Source: "THIRD_PARTY_LICENSES.txt"; DestDir: "{app}"; Flags: ignoreversion; Check: FileExists('THIRD_PARTY_LICENSES.txt')
Source: "README_INSTALL.txt"; DestDir: "{app}"; Flags: ignoreversion

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\assets\app.ico"
Name: "{group}\Zusatzprogramme einrichten (Pandoc, Typst, LaTeX)"; Filename: "{app}\Zusatzprogramme_installieren.cmd"
Name: "{group}\Hinweise && Lizenz (README)"; Filename: "{app}\README_INSTALL.txt"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#AppExeName}"; IconFilename: "{app}\assets\app.ico"; Tasks: desktopicon

[Registry]
; Benutzer-Dateiverknuepfung fuer .dj (HKA = HKCU bei PrivilegesRequired=lowest, keine Admin-Rechte noetig)
Root: HKA; Subkey: "Software\Classes\.dj"; ValueType: string; ValueName: ""; ValueData: "SchreibmaschinePY.DjotFile"; Flags: uninsdeletevalue; Tasks: assoc_dj
Root: HKA; Subkey: "Software\Classes\SchreibmaschinePY.DjotFile"; ValueType: string; ValueName: ""; ValueData: "Djot-Dokument ({#AppName})"; Flags: uninsdeletekey; Tasks: assoc_dj
Root: HKA; Subkey: "Software\Classes\SchreibmaschinePY.DjotFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\app.ico,0"; Tasks: assoc_dj
Root: HKA; Subkey: "Software\Classes\SchreibmaschinePY.DjotFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""; Tasks: assoc_dj

; Benutzer-Dateiverknuepfung fuer .djpr (Buchprojekt-Manifest)
Root: HKA; Subkey: "Software\Classes\.djpr"; ValueType: string; ValueName: ""; ValueData: "SchreibmaschinePY.ProjectFile"; Flags: uninsdeletevalue; Tasks: assoc_djpr
Root: HKA; Subkey: "Software\Classes\SchreibmaschinePY.ProjectFile"; ValueType: string; ValueName: ""; ValueData: "Buchprojekt ({#AppName})"; Flags: uninsdeletekey; Tasks: assoc_djpr
Root: HKA; Subkey: "Software\Classes\SchreibmaschinePY.ProjectFile\DefaultIcon"; ValueType: string; ValueName: ""; ValueData: "{app}\assets\app.ico,0"; Tasks: assoc_djpr
Root: HKA; Subkey: "Software\Classes\SchreibmaschinePY.ProjectFile\shell\open\command"; ValueType: string; ValueName: ""; ValueData: """{app}\{#AppExeName}"" ""%1"""; Tasks: assoc_djpr

[Run]
; 1. Heruntergeladenes Pandoc-MSI im Benutzerbereich installieren
Filename: "msiexec.exe"; Parameters: "/i ""{tmp}\pandoc-installer.msi"" /passive"; StatusMsg: "Installiere Pandoc im Benutzerbereich..."; Tasks: install_pandoc; Check: HasTempFile('pandoc-installer.msi'); Flags: waituntilterminated

; 2. Heruntergeladenes Typst-ZIP nach %LOCALAPPDATA%\Typst entpacken
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -Command ""Expand-Archive -Path '{tmp}\typst.zip' -DestinationPath '{tmp}\typst_extract' -Force; New-Item -ItemType Directory -Force -Path '{localappdata}\Typst' | Out-Null; Get-ChildItem -Path '{tmp}\typst_extract' -Filter 'typst.exe' -Recurse | Select-Object -First 1 | Copy-Item -Destination '{localappdata}\Typst\typst.exe' -Force"""; StatusMsg: "Entpacke Typst nach %LOCALAPPDATA%\Typst..."; Tasks: install_typst; Check: HasTempFile('typst.zip'); Flags: runhidden waituntilterminated

; 3. Hauptprogramm am Ende optional starten
Filename: "{app}\{#AppExeName}"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent

[Code]
var
  DownloadPage: TDownloadWizardPage;

function HasExeInPath(const ExeName: string): Boolean;
begin
  Result := FileSearch(ExeName, GetEnv('PATH')) <> '';
end;

function NeedsPandoc: Boolean;
begin
  Result := (not HasExeInPath('pandoc.exe')) and
            (not FileExists(ExpandConstant('{localappdata}\Pandoc\pandoc.exe')));
end;

function NeedsTypst: Boolean;
begin
  Result := (not HasExeInPath('typst.exe')) and
            (not FileExists(ExpandConstant('{localappdata}\Typst\typst.exe')));
end;

function HasTempFile(const FileName: string): Boolean;
begin
  Result := FileExists(ExpandConstant('{tmp}\' + FileName));
end;

function OnDownloadProgress(const Url, FileName: String; const Progress, ProgressMax: Int64): Boolean;
begin
  if Progress = ProgressMax then
    Log(Format('Download abgeschlossen: %s', [FileName]));
  Result := True;
end;

procedure InitializeWizard;
begin
  DownloadPage := CreateDownloadPage(
    SetupMessage(msgWizardPreparing),
    SetupMessage(msgPreparingDesc),
    @OnDownloadProgress
  );
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  NeedDownload: Boolean;
begin
  Result := True;
  if CurPageID = wpReady then
  begin
    DownloadPage.Clear;
    NeedDownload := False;

    if WizardIsTaskSelected('install_pandoc') then
    begin
      DownloadPage.Add('{#PandocUrl}', 'pandoc-installer.msi', '');
      NeedDownload := True;
    end;

    if WizardIsTaskSelected('install_typst') then
    begin
      DownloadPage.Add('{#TypstUrl}', 'typst.zip', '');
      NeedDownload := True;
    end;

    if NeedDownload then
    begin
      DownloadPage.Show;
      try
        try
          DownloadPage.Download;
          Result := True;
        except
          if DownloadPage.AbortedByUser then
            Log('Download vom Benutzer abgebrochen.')
          else
            SuppressibleMsgBox(
              'Der Download der Zusatzprogramme ist fehlgeschlagen:' + #13#10 +
              GetExceptionMessage + #13#10#13#10 +
              'Du kannst die Haekchen auf der vorherigen Seite abwaehlen und die Werkzeuge spaeter ueber das Startmenue nachinstallieren.',
              mbError, MB_OK, IDOK
            );
          Result := False;
        end;
      finally
        DownloadPage.Hide;
      end;
    end;
  end;
end;

procedure AddDirToUserPath(const DirPath: string);
var
  OrigPath, CheckPath: string;
begin
  if not RegQueryStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath) then
    OrigPath := '';

  CheckPath := ';' + Lowercase(OrigPath) + ';';
  if Pos(';' + Lowercase(DirPath) + ';', CheckPath) > 0 then
    Exit;

  if (OrigPath <> '') and (OrigPath[Length(OrigPath)] <> ';') then
    OrigPath := OrigPath + ';';

  RegWriteExpandStringValue(HKEY_CURRENT_USER, 'Environment', 'Path', OrigPath + DirPath);
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    if WizardIsTaskSelected('install_typst') and HasTempFile('typst.zip') then
      AddDirToUserPath(ExpandConstant('{localappdata}\Typst'));
  end;
end;
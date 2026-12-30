; Script Inno Setup 6 - Instalador do Espelho Financeiro (PT-BR)
#define MyAppName "Espelho Financeiro"
#define MyAppVersion "1.0.2"
#define MyAppPublisher "Espelho Financeiro Local"
#define MyAppExeName "EspelhoFinanceiro.exe"

[Setup]
AppId={{7E8A5E14-9F3B-4B7C-B65A-2F4A89D1C301}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\EspelhoFinanceiro
DefaultGroupName={#MyAppName}
DisableProgramGroupPage=yes
PrivilegesRequired=lowest
OutputDir=Output
OutputBaseFilename=EspelhoFinanceiro_Setup
Compression=lzma2
SolidCompression=yes
WizardStyle=modern
CloseApplications=force
RestartApplications=yes
SetupIconFile=..\app\static\icon.ico
UninstallDisplayIcon={app}\{#MyAppExeName}
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"

[Files]
Source: "..\dist\EspelhoFinanceiro\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"
Name: "{autodesktop}\{#MyAppName}"; Filename: "{app}\{#MyAppExeName}"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MyAppExeName}"; Description: "Iniciar {#MyAppName} agora"; Flags: nowait postinstall

[Code]
var
  DbPage: TInputFileWizardPage;

procedure InitializeWizard;
begin
  DbPage := CreateInputFilePage(
    wpSelectDir,
    'Banco de Dados do Clipp (CLIPP.FDB)',
    'Selecione o arquivo CLIPP.FDB do sistema da loja.',
    'O Espelho Financeiro trabalha somente em modo LEITURA sobre uma cópia local. O arquivo original nunca será alterado.'
  );
  DbPage.Add(
    'Caminho do arquivo CLIPP.FDB:',
    'Banco Firebird (*.FDB)|*.fdb|Todos os arquivos (*.*)|*.*',
    '.fdb'
  );
  DbPage.Values[0] := 'C:\Work\MT\Cliente\Clipp\Base\CLIPP.FDB';
end;

function JsonEscape(const S: String): String;
begin
  Result := S;
  StringChangeEx(Result, '\', '\\', True);
  StringChangeEx(Result, '"', '\"', True);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  CfgDir, CfgFile, DbPath, JsonContent: String;
begin
  if CurStep = ssPostInstall then
  begin
    DbPath := Trim(DbPage.Values[0]);
    if DbPath <> '' then
    begin
      CfgDir := ExpandConstant('{localappdata}\EspelhoFinanceiro\config');
      ForceDirectories(CfgDir);
      CfgFile := CfgDir + '\parametros.json';
      if not FileExists(CfgFile) then
      begin
        JsonContent := '{' + #13#10 + '  "db_original_path": "' + JsonEscape(DbPath) + '"' + #13#10 + '}' + #13#10;
        SaveStringToFile(CfgFile, JsonContent, False);
      end;
    end;
  end;
end;

@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

set "ORIGEM=C:\Work\MT\Cliente\Clipp\Base\CLIPP.FDB"
if not "%~1"=="" set "ORIGEM=%~1"

if not exist "data" mkdir data

if not exist "%ORIGEM%" (
    echo AVISO: Arquivo original nao encontrado em "%ORIGEM%".
    echo Passe o caminho como argumento: atualizar_copia_banco.bat "C:\caminho\CLIPP.FDB"
    exit /b 1
)

echo Copiando "%ORIGEM%" para "data\CLIPP_copy.FDB" (o original nunca e alterado)...
copy /Y "%ORIGEM%" "data\CLIPP_copy.FDB" >nul
if errorlevel 1 (
    echo ERRO ao copiar o banco de dados.
    exit /b 1
)
echo Copia atualizada com sucesso em data\CLIPP_copy.FDB.

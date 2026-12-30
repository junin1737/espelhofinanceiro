@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

echo ============================================================
echo   ESPELHO FINANCEIRO - INSTALACAO LOCAL (SOMENTE LEITURA)
echo ============================================================
echo.

set "PYTHON_BIN=python"
if exist "C:\Users\%USERNAME%\AppData\Local\Python\bin\python.exe" (
    set "PYTHON_BIN=C:\Users\%USERNAME%\AppData\Local\Python\bin\python.exe"
)

if not exist "venv\Scripts\python.exe" (
    echo [1/3] Criando ambiente virtual Python local...
    "%PYTHON_BIN%" -m venv --system-site-packages venv
    if errorlevel 1 (
        echo ERRO: Python 3 nao encontrado. Instale o Python 3.10+ e tente novamente.
        pause
        exit /b 1
    )
)

echo [2/3] Instalando dependencias locais...
venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
if errorlevel 1 (
    echo ERRO ao instalar dependencias. Verifique a conexao durante a instalacao.
    pause
    exit /b 1
)

echo [3/3] Criando copia local somente leitura do banco CLIPP.FDB...
call atualizar_copia_banco.bat

echo.
echo Instalacao concluida! Execute "iniciar.bat" para abrir o Espelho Financeiro.
pause

@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"

if not exist "venv\Scripts\python.exe" (
    echo Ambiente ainda nao instalado. Execute instalar.bat primeiro.
    pause
    exit /b 1
)

if not exist "data\CLIPP_copy.FDB" (
    call atualizar_copia_banco.bat
)

echo Iniciando Espelho Financeiro em http://127.0.0.1:8000 (somente localhost)...
echo Pressione CTRL+C nesta janela para encerrar.
start "" "http://127.0.0.1:8000"
venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --log-level warning

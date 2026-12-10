@echo off
cd /d "%~dp0"
echo ==============================================================================
echo Aethelwulf Quantitative Capital - Autonomous AI Hedge Fund System
echo Launching Autonomous Server on http://localhost:8000 ...
echo Logs streaming to server.log
echo ==============================================================================

if exist ".venv\Scripts\python.exe" (
    set "PYTHON_EXE=.venv\Scripts\python.exe"
) else if exist "venv\Scripts\python.exe" (
    set "PYTHON_EXE=venv\Scripts\python.exe"
) else if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" (
    set "PYTHON_EXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"
) else (
    set "PYTHON_EXE=py"
)

"%PYTHON_EXE%" main.py >> server.log 2>&1

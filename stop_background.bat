@echo off
cd /d "%~dp0"
echo Stopping Aethelwulf Autonomous AI Hedge Fund processes...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0stop_background.ps1"
pause

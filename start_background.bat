@echo off
cd /d "%~dp0"
echo Spawning Aethelwulf Autonomous AI Hedge Fund in background...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_background.ps1"
pause

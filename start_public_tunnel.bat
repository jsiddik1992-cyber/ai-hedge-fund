@echo off
cd /d "%~dp0"
echo Starting Cloudflare Public HTTPS Tunnel for Aethelwulf Hedge Fund...
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0start_public_tunnel.ps1"
pause

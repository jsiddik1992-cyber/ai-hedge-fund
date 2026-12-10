@echo off
cd /d "%~dp0"
echo Starting Cloudflare Tunnel...
cloudflared.exe tunnel --no-autoupdate --url http://127.0.0.1:8000 > tunnel.log 2>&1

# ==============================================================================
# Aethelwulf Quantitative Capital - Cloudflare Public HTTPS Tunnel Spawner
# Exposes http://localhost:8000 to a global secure public HTTPS URL for all browsers
# ==============================================================================
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -Path $ScriptDir
$Cloudflared = Join-Path $ScriptDir "cloudflared.exe"
# ==============================================================================
# Aethelwulf Quantitative Capital - 24/7 Cloudflare Public HTTPS Tunnel Spawner
# Spawns cloudflared via WMI Win32_Process beneath WmiPrvSE so it stays alive 24/7
# ==============================================================================
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -Path $ScriptDir

# Kill any existing cloudflared
Get-Process -Name "cloudflared" -ErrorAction SilentlyContinue | Stop-Process -Force

$BatFile = Join-Path $ScriptDir "run_tunnel.bat"
$LogFile = Join-Path $ScriptDir "tunnel.log"

if (Test-Path $LogFile) { Remove-Item $LogFile -Force -ErrorAction SilentlyContinue }

$CommandLine = "cmd.exe /c `"$BatFile`""
Write-Host "[PUBLIC TUNNEL] Spawning Cloudflare Tunnel as detached 24/7 background process..." -ForegroundColor Cyan

$Result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = $CommandLine
    CurrentDirectory = $ScriptDir
}

Write-Host "[PUBLIC TUNNEL] WMI Process Spawned: PID $($Result.ProcessId)" -ForegroundColor Green

# Wait for tunnel URL
$TunnelUrl = $null
for ($i = 0; $i -lt 25; $i++) {
    Start-Sleep -Seconds 1
    if (Test-Path $LogFile) {
        $content = Get-Content $LogFile -Raw -ErrorAction SilentlyContinue
        if ($content -match "https://[a-zA-Z0-9-]+\.trycloudflare\.com") {
            $TunnelUrl = $matches[0]
            break
        }
    }
}

if ($TunnelUrl) {
    Write-Host "==============================================================================" -ForegroundColor Green
    Write-Host "  AETHELWULF AUTONOMOUS AI HEDGE FUND - GLOBAL PUBLIC ACCESS" -ForegroundColor Green
    Write-Host "==============================================================================" -ForegroundColor Green
    Write-Host "  Public HTTPS URL: $TunnelUrl" -ForegroundColor Yellow
    Write-Host "  (Accessible from any mobile phone, tablet, or browser worldwide)" -ForegroundColor Gray
    Write-Host "==============================================================================" -ForegroundColor Green
    Set-Content -Path (Join-Path $ScriptDir "public_url.txt") -Value $TunnelUrl
} else {
    Write-Warning "[PUBLIC TUNNEL] Check tunnel.log for output details."
}

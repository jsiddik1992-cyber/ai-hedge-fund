# ==============================================================================
# Aethelwulf Quantitative Capital - 24/7 Detached Process Spawner
# Spawns the server via WMI Win32_Process beneath WmiPrvSE so it survives terminal closure
# ==============================================================================
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location -Path $ScriptDir

$BatFile = Join-Path $ScriptDir "run_server.bat"
if (-not (Test-Path $BatFile)) {
    Write-Error "[SYSTEM] Could not locate run_server.bat in $ScriptDir"
    exit 1
}

$CommandLine = "cmd.exe /c `"$BatFile`""
Write-Host "[SYSTEM] Spawning Aethelwulf Autonomous AI Hedge Fund as a detached 24/7 background process..." -ForegroundColor Cyan

$Result = Invoke-CimMethod -ClassName Win32_Process -MethodName Create -Arguments @{
    CommandLine = $CommandLine
    CurrentDirectory = $ScriptDir
}

if ($Result.ReturnValue -eq 0) {
    Write-Host "[SYSTEM] Process spawned successfully! Process ID (PID): $($Result.ProcessId)" -ForegroundColor Green
    Write-Host "[SYSTEM] Server will remain active 24/7 even after this window is closed." -ForegroundColor Yellow
    Write-Host "[SYSTEM] Web Dashboard: http://localhost:8000" -ForegroundColor Cyan
    Write-Host "[SYSTEM] Telemetry log file: $(Join-Path $ScriptDir 'server.log')" -ForegroundColor Gray
} else {
    Write-Error "[SYSTEM] Failed to spawn process. Return code: $($Result.ReturnValue)"
}

# ==============================================================================
# Aethelwulf Quantitative Capital - Background Process Terminator
# Gracefully identifies and terminates running server processes (port 8000 & main.py)
# ==============================================================================
Write-Host "[SYSTEM] Scanning for active Aethelwulf Hedge Fund server processes..." -ForegroundColor Cyan

# 1. Terminate by TCP Port 8000
$PortProcesses = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue | Select-Object -ExpandProperty OwningProcess -Unique
if ($PortProcesses) {
    foreach ($PidToKill in $PortProcesses) {
        try {
            $Proc = Get-Process -Id $PidToKill -ErrorAction SilentlyContinue
            if ($Proc) {
                Write-Host "[SYSTEM] Terminating process on Port 8000: PID $PidToKill ($($Proc.ProcessName))..." -ForegroundColor Yellow
                Stop-Process -Id $PidToKill -Force
            }
        } catch {
            Write-Warning "Could not stop PID $PidToKill : $_"
        }
    }
}

# 2. Terminate python processes running main.py
$PythonProcs = Get-CimInstance Win32_Process | Where-Object {
    $_.CommandLine -match "main\.py"
}

if ($PythonProcs) {
    foreach ($p in $PythonProcs) {
        Write-Host "[SYSTEM] Terminating Python main.py instance: PID $($p.ProcessId)..." -ForegroundColor Yellow
        Stop-Process -Id $p.ProcessId -Force -ErrorAction SilentlyContinue
    }
}

Write-Host "[SYSTEM] Aethelwulf Hedge Fund server stopped successfully." -ForegroundColor Green

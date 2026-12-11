# Box Hub stop script (Windows)
# Stops the backend process listening on the configured port.
param()

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path))
$EnvFile = Join-Path $Root ".env"

function Read-DotEnv {
    param([string]$Path)
    $map = @{}
    if (-not (Test-Path $Path)) { return $map }
    foreach ($line in Get-Content $Path) {
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith("#")) { continue }
        $idx = $trimmed.IndexOf("=")
        if ($idx -lt 1) { continue }
        $key = $trimmed.Substring(0, $idx).Trim()
        $val = $trimmed.Substring($idx + 1).Trim().Trim('"').Trim("'")
        $map[$key] = $val
    }
    return $map
}

$envMap = Read-DotEnv $EnvFile
$listenPort = if ($envMap.ContainsKey("BOX_HUB_PORT")) { [int]$envMap["BOX_HUB_PORT"] } else { 8000 }

Write-Host "[Box Hub] Backend port: $listenPort" -ForegroundColor Cyan

$conns = Get-NetTCPConnection -LocalPort $listenPort -State Listen -ErrorAction SilentlyContinue
if ($conns) {
    foreach ($c in $conns) {
        $proc = Get-Process -Id $c.OwningProcess -ErrorAction SilentlyContinue
        if ($proc) {
            Write-Host "[Box Hub] Stopping PID $($proc.Id) ($($proc.ProcessName))" -ForegroundColor Yellow
            Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue
        }
    }
    Write-Host "[Box Hub] Backend stopped." -ForegroundColor Green
} else {
    Write-Host "[Box Hub] No backend process found on port $listenPort." -ForegroundColor Gray
}

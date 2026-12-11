# Box Hub one-click update (Windows)
# 1) git pull  2) update deps  3) build frontend  4) restart backend
param(
    [switch]$SkipBuild
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path))
Set-Location $Root

Write-Host "==> [1/4] git pull" -ForegroundColor Cyan
git pull --ff-only
if ($LASTEXITCODE -ne 0) { throw "git pull failed" }

Write-Host "==> [2/4] update backend dependencies" -ForegroundColor Cyan
$PythonExe = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $PythonExe)) {
    throw "Python venv not found: $PythonExe. Run scripts\windows\install.ps1 first."
}
& $PythonExe -m pip install -q -r (Join-Path $Root "backend\requirements-runtime.txt")

if (-not $SkipBuild) {
    Write-Host "==> [3/4] build frontend" -ForegroundColor Cyan
    Push-Location (Join-Path $Root "frontend")
    try {
        npm ci --silent
        if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
        npm run build
        if ($LASTEXITCODE -ne 0) { throw "npm run build failed" }
    } finally {
        Pop-Location
    }
} else {
    Write-Host "==> [3/4] skip frontend build (-SkipBuild)" -ForegroundColor Gray
}

Write-Host "==> [4/4] restart backend" -ForegroundColor Cyan
& (Join-Path $Root "scripts\windows\stop-boxhub.ps1")
Start-Sleep -Seconds 1

$startScript = Join-Path $Root "scripts\windows\start-boxhub.ps1"
Start-Process -FilePath "powershell.exe" `
    -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "`"$startScript`"") `
    -WindowStyle Minimized

Write-Host "==> Done. Box Hub restarted." -ForegroundColor Green

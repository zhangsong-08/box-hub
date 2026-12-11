# Box Hub interactive installer (Windows)
# Binds to 127.0.0.1 by default; LAN/public access is opt-in.
#
# Usage:
#   powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1 -Public -Port 8000 -Yes
param(
    [switch]$Public,
    [int]$Port = 0,
    [switch]$Yes
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent (Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path))
Set-Location $Root

Write-Host "======================================" -ForegroundColor Cyan
Write-Host "  Box Hub Installer" -ForegroundColor Green
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

# ---- Requirements ----
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: python not found. Install Python 3.10+ and add it to PATH." -ForegroundColor Red
    exit 1
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: npm not found. Install Node.js 18+." -ForegroundColor Red
    exit 1
}

# ---- Bind scope ----
if ($Public) {
    $hostAddr = "0.0.0.0"
} elseif ($Yes) {
    $hostAddr = "127.0.0.1"
} else {
    Write-Host "Select access scope:"
    Write-Host "  1) Local only 127.0.0.1 (default, recommended)"
    Write-Host "  2) LAN / public 0.0.0.0 (firewall rule will be added)"
    $bindChoice = Read-Host "Enter [1/2, default 1]"
    $hostAddr = if ($bindChoice -eq "2") { "0.0.0.0" } else { "127.0.0.1" }
}

if ($Port -le 0) {
    if ($Yes) {
        $Port = 8000
    } else {
        $portInput = Read-Host "Listen port [default 8000]"
        $Port = if ($portInput) { [int]$portInput } else { 8000 }
    }
}

# ---- Backend ----
Write-Host ""
Write-Host "[1/3] Creating Python venv and installing dependencies..." -ForegroundColor Cyan
python -m venv backend\.venv
& backend\.venv\Scripts\python.exe -m pip install --upgrade pip
& backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

# ---- Frontend ----
Write-Host ""
Write-Host "[2/3] Installing frontend dependencies and building..." -ForegroundColor Cyan
Push-Location frontend
try {
    if (Test-Path package-lock.json) { npm ci } else { npm install }
    npm run build
} finally {
    Pop-Location
}

# ---- Config ----
Write-Host ""
Write-Host "[3/3] Writing configuration..." -ForegroundColor Cyan
$secret = -join ((1..64) | ForEach-Object { "{0:x}" -f (Get-Random -Maximum 16) })
$envLines = @(
    "BOX_HUB_HOST=$hostAddr",
    "BOX_HUB_PORT=$Port",
    "SECRET_KEY=$secret",
    "BOX_HUB_AUTH=none"
)
Set-Content -Path (Join-Path $Root ".env") -Value $envLines -Encoding ASCII

# Tell the frontend which backend port to use
$distDir = Join-Path $Root "frontend\dist"
if (Test-Path $distDir) {
    Set-Content -Path (Join-Path $distDir "backend-config.js") -Value "window.__BACKEND_PORT__ = $Port;" -Encoding ASCII
}

# ---- Firewall (public only, elevate via UAC) ----
if ($hostAddr -eq "0.0.0.0") {
    Write-Host ""
    Write-Host "Adding firewall rule (administrator required)..." -ForegroundColor Yellow
    $ruleName = "Box Hub Backend ($Port)"
    $cmd = "if (-not (Get-NetFirewallRule -DisplayName '$ruleName' -ErrorAction SilentlyContinue)) { New-NetFirewallRule -DisplayName '$ruleName' -Direction Inbound -Protocol TCP -LocalPort $Port -Action Allow | Out-Null }"
    try {
        Start-Process powershell.exe -Verb RunAs -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $cmd) -Wait
        Write-Host "Firewall rule added: TCP $Port" -ForegroundColor Green
    } catch {
        Write-Host "WARNING: firewall rule not added. Allow TCP $Port manually." -ForegroundColor Yellow
    }
    Write-Host "TIP: use an HTTPS reverse proxy (Caddy/Nginx) for public deployments." -ForegroundColor Yellow
}

Write-Host ""
Write-Host "Installation complete: http://${hostAddr}:$Port" -ForegroundColor Green
Write-Host "Start with: start-boxhub.bat (root) or scripts\windows\start-boxhub.ps1" -ForegroundColor White

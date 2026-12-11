# Box Hub 交互式安装脚本（Windows）
# 默认仅本机访问 127.0.0.1，可选择开启局域网/公网访问。
$ErrorActionPreference = "Stop"

$Root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $Root

Write-Host "======================================" -ForegroundColor Cyan
Write-Host "  Box Hub 安装向导" -ForegroundColor Green
Write-Host "======================================" -ForegroundColor Cyan
Write-Host ""

# ---- 依赖检查 ----
if (-not (Get-Command python -ErrorAction SilentlyContinue)) {
    Write-Host "错误：未找到 python，请先安装 Python 3.10+ 并加入 PATH" -ForegroundColor Red
    exit 1
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    Write-Host "错误：未找到 npm，请先安装 Node.js 18+" -ForegroundColor Red
    exit 1
}

# ---- 访问范围 ----
Write-Host "请选择服务访问范围："
Write-Host "  1) 仅本机访问 127.0.0.1（默认，推荐）"
Write-Host "  2) 局域网 / 公网访问 0.0.0.0（将自动添加防火墙规则）"
$bindChoice = Read-Host "请输入 [1/2，默认 1]"
$hostAddr = if ($bindChoice -eq "2") { "0.0.0.0" } else { "127.0.0.1" }

$portInput = Read-Host "监听端口 [默认 8000]"
$port = if ($portInput) { [int]$portInput } else { 8000 }

# ---- 安装后端 ----
Write-Host ""
Write-Host "[1/3] 创建 Python 虚拟环境并安装依赖…" -ForegroundColor Cyan
python -m venv backend\.venv
& backend\.venv\Scripts\python.exe -m pip install --upgrade pip
& backend\.venv\Scripts\pip.exe install -r backend\requirements.txt

# ---- 构建前端 ----
Write-Host ""
Write-Host "[2/3] 安装前端依赖并构建…" -ForegroundColor Cyan
Push-Location frontend
try {
    npm install
    npm run build
} finally {
    Pop-Location
}

# ---- 写入配置 ----
Write-Host ""
Write-Host "[3/3] 写入配置…" -ForegroundColor Cyan
$secret = -join ((1..64) | ForEach-Object { "{0:x}" -f (Get-Random -Maximum 16) })
$envLines = @(
    "BOX_HUB_HOST=$hostAddr",
    "BOX_HUB_PORT=$port",
    "SECRET_KEY=$secret",
    "BOX_HUB_AUTH=none"
)
Set-Content -Path (Join-Path $Root ".env") -Value $envLines -Encoding ASCII

# 告诉前端后端端口
$distDir = Join-Path $Root "frontend\dist"
if (Test-Path $distDir) {
    Set-Content -Path (Join-Path $distDir "backend-config.js") -Value "window.__BACKEND_PORT__ = $port;" -Encoding ASCII
}

# ---- 公网：添加防火墙规则（UAC 提权）----
if ($hostAddr -eq "0.0.0.0") {
    Write-Host ""
    Write-Host "正在添加防火墙规则（需要管理员权限）…" -ForegroundColor Yellow
    $ruleName = "Box Hub Backend ($port)"
    $cmd = "if (-not (Get-NetFirewallRule -DisplayName '$ruleName' -ErrorAction SilentlyContinue)) { New-NetFirewallRule -DisplayName '$ruleName' -Direction Inbound -Protocol TCP -LocalPort $port -Action Allow | Out-Null }"
    try {
        Start-Process powershell.exe -Verb RunAs -ArgumentList @("-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", $cmd) -Wait
        Write-Host "防火墙规则已添加：TCP $port" -ForegroundColor Green
    } catch {
        Write-Host "警告：防火墙规则未添加，请手动放行 TCP $port" -ForegroundColor Yellow
    }
    Write-Host "提示：公网环境强烈建议使用 HTTPS 反代（Caddy / Nginx）。" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "安装完成：http://${hostAddr}:$port" -ForegroundColor Green
Write-Host "启动方式：双击 start-boxhub.bat 或运行 start-boxhub.ps1" -ForegroundColor White

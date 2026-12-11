#!/usr/bin/env bash
# Box Hub 交互式安装脚本（Linux / macOS）
# 默认仅本机访问 127.0.0.1，可选择开启局域网/公网访问。
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT"

echo "======================================"
echo "  Box Hub 安装向导"
echo "======================================"
echo ""

# ---- 依赖检查 ----
if ! command -v python3 >/dev/null 2>&1; then
  echo "错误：未找到 python3，请先安装 Python 3.10+"
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "错误：未找到 npm，请先安装 Node.js 18+"
  exit 1
fi

# ---- 访问范围 ----
echo "请选择服务访问范围："
echo "  1) 仅本机访问 127.0.0.1（默认，推荐）"
echo "  2) 局域网 / 公网访问 0.0.0.0（需自行配置防火墙）"
read -rp "请输入 [1/2，默认 1]: " BIND_CHOICE
case "${BIND_CHOICE:-1}" in
  2) HOST="0.0.0.0" ;;
  *) HOST="127.0.0.1" ;;
esac

read -rp "监听端口 [默认 8000]: " PORT
PORT="${PORT:-8000}"

# ---- 安装后端 ----
echo ""
echo "[1/3] 创建 Python 虚拟环境并安装依赖…"
python3 -m venv backend/.venv
backend/.venv/bin/python -m pip install --upgrade pip
backend/.venv/bin/pip install -r backend/requirements.txt

# ---- 构建前端 ----
echo ""
echo "[2/3] 安装前端依赖并构建…"
(
  cd frontend
  npm install
  npm run build
)

# ---- 写入配置 ----
echo ""
echo "[3/3] 写入配置…"
SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
cat > .env <<EOF
BOX_HUB_HOST=$HOST
BOX_HUB_PORT=$PORT
SECRET_KEY=$SECRET
BOX_HUB_AUTH=none
EOF
chmod +x scripts/run-backend.sh

# ---- 可选 systemd ----
if command -v systemctl >/dev/null 2>&1; then
  read -rp "是否安装为 systemd 服务（开机自启）？[y/N]: " SYS
  if [[ "${SYS:-n}" =~ ^[Yy]$ ]]; then
    sudo tee /etc/systemd/system/boxhub.service >/dev/null <<EOF
[Unit]
Description=Box Hub
After=network.target

[Service]
Type=simple
WorkingDirectory=$ROOT/backend
ExecStart=$ROOT/scripts/run-backend.sh
Restart=on-failure
RestartSec=3
User=$USER
Environment=PYTHONUNBUFFERED=1

[Install]
WantedBy=multi-user.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl enable --now boxhub
    echo "已安装并启动 systemd 服务：sudo systemctl status boxhub"
  fi
fi

# ---- 公网提示 ----
if [ "$HOST" = "0.0.0.0" ]; then
  echo ""
  echo "⚠ 已开启局域网/公网访问："
  echo "  - 请确保防火墙放行 TCP $PORT"
  echo "  - 公网环境强烈建议使用 Caddy/Nginx 反代并启用 HTTPS"
fi

echo ""
echo "安装完成：http://$HOST:$PORT"
echo "手动启动：bash scripts/run-backend.sh"

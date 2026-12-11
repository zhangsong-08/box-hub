#!/usr/bin/env bash
# Box Hub 交互式安装脚本（Linux / macOS）
# 默认仅本机访问 127.0.0.1，可选择开启局域网/公网访问。
#
# 用法：
#   bash scripts/linux/install.sh                 # 交互式
#   bash scripts/linux/install.sh --local         # 仅本机
#   bash scripts/linux/install.sh --public        # 局域网/公网
#   bash scripts/linux/install.sh --public --port=8000 --yes
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

BIND_CHOICE=""
PORT_ARG=""
ASSUME_YES="n"

for arg in "$@"; do
  case "$arg" in
    --public) BIND_CHOICE="2" ;;
    --local) BIND_CHOICE="1" ;;
    --port=*) PORT_ARG="${arg#*=}" ;;
    --yes|-y) ASSUME_YES="y" ;;
    -h|--help)
      echo "用法: bash scripts/linux/install.sh [--local|--public] [--port=8000] [--yes]"
      exit 0
      ;;
    *)
      echo "未知参数: $arg（使用 --help 查看用法）"
      exit 1
      ;;
  esac
done

echo "======================================"
echo "  Box Hub 安装向导"
echo "======================================"
echo ""

# ---- 依赖检查 ----
if ! command -v python3 >/dev/null 2>&1; then
  echo "错误：未找到 python3，请先安装 Python 3.10+"
  exit 1
fi
if ! python3 -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)'; then
  echo "错误：Python 版本过低，需要 3.10+（当前 $(python3 -V 2>&1)）"
  exit 1
fi
if ! command -v npm >/dev/null 2>&1; then
  echo "错误：未找到 npm，请先安装 Node.js 18+"
  exit 1
fi

# ---- 访问范围 ----
if [ -z "$BIND_CHOICE" ]; then
  if [ -t 0 ]; then
    echo "请选择服务访问范围："
    echo "  1) 仅本机访问 127.0.0.1（默认，推荐）"
    echo "  2) 局域网 / 公网访问 0.0.0.0（需自行配置防火墙）"
    read -rp "请输入 [1/2，默认 1]: " BIND_CHOICE
  else
    BIND_CHOICE="1"
  fi
fi
case "${BIND_CHOICE:-1}" in
  2) HOST="0.0.0.0" ;;
  *) HOST="127.0.0.1" ;;
esac

# ---- 端口 ----
if [ -z "$PORT_ARG" ]; then
  if [ -t 0 ]; then
    read -rp "监听端口 [默认 8000]: " PORT_ARG
  fi
fi
PORT="${PORT_ARG:-8000}"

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
  if [ -f package-lock.json ]; then
    npm ci
  else
    npm install
  fi
  npm run build
)

# ---- 写入配置 ----
echo ""
echo "[3/3] 写入配置…"
SECRET="$(python3 -c 'import secrets; print(secrets.token_hex(32))')"
umask 077
cat > .env <<EOF
BOX_HUB_HOST=$HOST
BOX_HUB_PORT=$PORT
SECRET_KEY=$SECRET
BOX_HUB_AUTH=none
EOF
chmod +x scripts/linux/run-backend.sh

# ---- 可选 systemd ----
if command -v systemctl >/dev/null 2>&1; then
  INSTALL_SERVICE="n"
  if [ "$ASSUME_YES" = "y" ]; then
    INSTALL_SERVICE="n"
  elif [ -t 0 ]; then
    read -rp "是否安装为 systemd 服务（开机自启）？[y/N]: " INSTALL_SERVICE
  fi
  if [[ "${INSTALL_SERVICE:-n}" =~ ^[Yy]$ ]]; then
    sudo tee /etc/systemd/system/boxhub.service >/dev/null <<EOF
[Unit]
Description=Box Hub
After=network.target

[Service]
Type=simple
WorkingDirectory=$ROOT/backend
EnvironmentFile=$ROOT/.env
ExecStart=$ROOT/scripts/linux/run-backend.sh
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
  if command -v ufw >/dev/null 2>&1; then
    echo "  - Ubuntu/Debian 放行端口：sudo ufw allow $PORT/tcp"
  elif command -v firewall-cmd >/dev/null 2>&1; then
    echo "  - CentOS/RHEL 放行端口：sudo firewall-cmd --add-port=$PORT/tcp --permanent && sudo firewall-cmd --reload"
  else
    echo "  - 请确保防火墙放行 TCP $PORT"
  fi
  echo "  - 公网环境强烈建议使用 Caddy/Nginx 反代并启用 HTTPS"
fi

echo ""
echo "安装完成：http://$HOST:$PORT"
echo "手动启动：bash scripts/linux/run-backend.sh"

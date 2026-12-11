#!/usr/bin/env bash
# Box Hub 一键升级（Linux）
# 1) git pull 2) 更新依赖 3) 构建前端 4) 重启服务（Docker 或 systemd / 手动）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"

echo "==> [1/4] 拉取最新代码"
git pull --ff-only

if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
  echo "==> [2/4] Docker 部署：重新构建并重启"
  docker compose up -d --build
  echo "==> 完成：容器已更新"
  exit 0
fi

echo "==> [2/4] 更新后端依赖"
if [ ! -x "$ROOT/backend/.venv/bin/python" ]; then
  python3 -m venv "$ROOT/backend/.venv"
fi
"$ROOT/backend/.venv/bin/pip" install -q -r "$ROOT/backend/requirements-runtime.txt"

echo "==> [3/4] 构建前端"
if command -v npm >/dev/null 2>&1; then
  (cd "$ROOT/frontend" && npm ci --silent && npm run build)
else
  echo "!! 未找到 npm，跳过前端构建（将使用已有 frontend/dist）"
fi

echo "==> [4/4] 重启后端"
if systemctl list-unit-files 2>/dev/null | grep -q '^box-hub\.service'; then
  sudo systemctl restart box-hub
  echo "==> 完成：systemd 服务 box-hub 已重启"
else
  echo "!! 未检测到 box-hub systemd 服务。"
  echo "   请先停止旧进程，再运行：scripts/linux/run-backend.sh"
  echo "   或后台启动：nohup scripts/linux/run-backend.sh >/dev/null 2>&1 &"
fi

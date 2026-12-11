#!/usr/bin/env bash
# 启动 Box Hub 后端（读取根目录 .env 中的 BOX_HUB_HOST / BOX_HUB_PORT）
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"

set -a
# shellcheck disable=SC1091
[ -f "$ROOT/.env" ] && source "$ROOT/.env"
set +a

HOST="${BOX_HUB_HOST:-127.0.0.1}"
PORT="${BOX_HUB_PORT:-8000}"

cd "$ROOT/backend"
exec "$ROOT/backend/.venv/bin/python" -m uvicorn app.main:app --host "$HOST" --port "$PORT"

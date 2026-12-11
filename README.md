# Box Hub · 统一工具箱平台

> 作者：song08 | License: MIT
> 基于 React + TS + Tailwind + FastAPI + SQLite 的一体化 Web 工具箱，UI 参考 Box Hub All-in-One Toolbox 设计稿。

***

## ✨ 核心亮点

* **8 大工具模块**：文件 / PDF / 媒体 / 图片 / 压缩 / 系统 / 网络 / 开发，共 **18 个真实工具** + 占位卡片（可扩展）

* **异步任务 & SSE**：提交后立即返回任务 ID，服务端后台执行并通过 `/sse/tasks/{id}` 实时推送进度（线程/进程安全 emit）

* **SQLite 持久化**：任务、用户、设置、日志均落盘到 `data/app.db`，容器重启自动恢复

* **深浅双主题 + 响应式**：localStorage 记忆主题，移动端可用

* **单用户 Admin（可切换认证）**：`BOX_HUB_AUTH=none | local`，设置中心一键改密

* **Docker 一键启动**：Caddy 反代 + SPA 回退 + SSE 反代 + 静态 gzip，同时预装 `ffmpeg / LibreOffice / ImageMagick / iputils-ping / dnsutils`

* **Rust PYO3 可选加速**：`crates/hash-fast` 提供 SHA-256 / MD5；未编译时自动回退 Python hashlib

***

## 🧰 真实工具清单（18 个）

| 分类     | 真实工具                                  | 说明                  |
| ------ | ------------------------------------- | ------------------- |
| 📄 文件  | 文件编码转换 (iconv)、批量重命名                  | 上传 → 下载结果 zip       |
| 📕 PDF | 合并 PDF、拆分 PDF                         | 基于 pypdf，稳定无外部依赖    |
| 🎬 媒体  | 视频转码 (mp4/webm/mov/mp3/wav…)、音视频元数据查询 | 调用 FFmpeg           |
| 🖼️ 图片 | 格式转换 (jpg/png/webp/avif…)、图片缩放 / 批量压缩 | Pillow（无引擎也可用）      |
| 🗜️ 压缩 | 创建 zip、解压 zip                         | Python zipfile，可跨平台 |
| 🖥️ 系统 | 清理临时文件、进程 / 内存信息快照（psutil）            | 写日志 + 返回 JSON       |
| 🌐 网络  | ICMP ping、DNS A/MX/TXT 解析 (dnspython) | 系统 ping 回退          |
| 🔧 开发  | UUID 批量生成、Base64 / URL 编解码            | 纯 Python，秒返回        |

> 所有真实工具均通过 `/api/tools/capabilities` 对外暴露运行时可用性；引擎缺失不影响 UI，只显示黄色"引擎未配置"徽标。

***

## 🚀 一键安装（推荐）

安装脚本为交互式安装，会询问监听端口与访问范围。**默认仅允许 127.0.0.1 本机访问**，可选择开启局域网/公网访问。

### Linux / macOS

```bash
git clone https://github.com/zhangsong-08/box-hub.git
cd box-hub
bash scripts/linux/install.sh
```

安装完成后：

```bash
bash scripts/linux/run-backend.sh      # 前台启动
# 或在安装时选择安装为 systemd 服务（开机自启）
sudo systemctl status boxhub
```

打开 `http://127.0.0.1:8000`。

### Windows

```powershell
git clone https://github.com/zhangsong-08/box-hub.git
cd box-hub
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1
```

安装完成后双击 `start-boxhub.bat`，打开 `http://127.0.0.1:8000`。

### 访问范围说明

| 安装时选择 | 监听地址 | 说明 |
|-----------|---------|------|
| 1（默认） | `127.0.0.1` | 仅本机可访问，最安全 |
| 2 | `0.0.0.0` | 局域网/公网可访问，需防火墙放行端口 |

选择公网访问时，Windows 安装脚本会自动请求 UAC 添加防火墙规则；Linux 请自行放行端口（如 `sudo ufw allow 8000/tcp`），公网环境建议使用 Caddy/Nginx 反代并启用 HTTPS。

配置保存在根目录 `.env`（已被 `.gitignore` 排除，不会提交）。

### 无人值守安装

```bash
# Linux：仅本机 / 公网 + 自定义端口 + 跳过交互
bash scripts/linux/install.sh --local
bash scripts/linux/install.sh --public --port=8000 --yes

# Windows
powershell -ExecutionPolicy Bypass -File scripts\windows\install.ps1 -Public -Port 8000 -Yes
```

### 多端仓库说明

本仓库仅为 **Web 端**（前后端一体）。桌面端、移动端等其他端请使用各自独立的仓库，不要混入本仓库。

***

## 🚀 本地开发

前置：

* Node >= 20（推荐 `pnpm`，npm 也可用）

* Python >= 3.11

* 可选系统引擎：`ffmpeg` / `libreoffice` / `imagemagick` / `iputils-ping` / `dnsutils`

  * Debian 系：`sudo apt install -y ffmpeg libreoffice imagemagick iputils-ping dnsutils`

  * Windows：下载各自官方二进制并配置 `PATH`；LibreOffice 找不到可在设置中心指定 `soffice.exe` 绝对路径

### 前端

```bash
cd frontend
pnpm install     # 或 npm install
pnpm dev         # http://localhost:5173
```

> Vite 开发模式已内置 `/api`、`/sse` 反代到 `http://localhost:8000`。

### 后端

```bash
cd backend
python -m venv .venv
# Windows:
.venv\Scripts\activate
# Linux/Mac:
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --port 8000
# 文档: http://localhost:8000/docs
```

***

## 🐳 Docker 一键启动

```bash
docker compose up -d --build
# 打开 http://localhost:8080
```

可选环境变量（根目录 `.env`）：

```bash
# .env
HTTP_PORT=8080
HTTPS_PORT=8443
BACKEND_PORT=8000
BOX_HUB_AUTH=local         # 开启本地账号登录
ADMIN_PASSWORD=change-me
SECRET_KEY=please-change-to-64bytes-random
```

* 默认认证关闭（`BOX_HUB_AUTH=none`），直接访问 UI。

* 开启后默认账号：`admin` / `admin` → 登录后进入 **用户管理** 改密。

* 数据卷：`./data:/data`（上传 / 输出 / 任务 / 日志 / app.db 全在这里）。

* 健康检查：容器启动后 `docker compose ps` 可看到 backend `(healthy)`。

内部网络：

```
 浏览器 → Caddy (:8080) ┬─ /sse/* → backend:8000 (flush -1, 无缓冲)
                        ├─ /api/* → backend:8000
                        └─ 其它   → 静态资源 (SPA /index.html 回退 + gzip)
```

***

## 🔧 引擎 & 能力探测

```bash
curl http://localhost:8000/api/tools/capabilities | jq
```

返回结构：

```json
{
  "engines": { "ffmpeg": {"available": true, "version": "6.1"}, ... },
  "tools":   [ { "id": "pdf-merge", "category": "pdf", "engine_required": null, ... } ]
}
```

***

## 📁 目录结构

```
box-hub/
├─ frontend/        React 18 + TS + Vite + Tailwind + shadcn 风格
│  ├─ src/pages/    Home / Category / Tasks / Settings / Users / Logs
│  ├─ src/layouts/  Layout.tsx (侧栏 + 顶栏 + 主内容 + 右面板)
│  └─ Dockerfile    多阶段构建 → busybox static /srv 输出
├─ backend/         FastAPI + SQLModel + SQLite + SSE
│  ├─ app/
│  │  ├─ routers/   auth / files / tasks / tools / system
│  │  ├─ tasks/     queue.py（asyncio 工作池 + SQLite 持久化 + 进度 emit）
│  │  ├─ tools/     registry + 8× ops 模块（18 真实 handler）
│  │  ├─ engines.py 6× 引擎探测（ffmpeg/libreoffice/imagemagick/ping/dns/python）
│  │  ├─ rust_bridge.py （可选）hash-fast PYO3 桥
│  │  ├─ config.py  BOX_HUB_* 环境变量
│  │  └─ main.py    lifespan 顺序：目录→DB→设置→引擎→工具→恢复任务→workers
│  ├─ requirements.txt
│  ├─ pyproject.toml（authors=[song], license=MIT, ruff/mypy 配置）
│  └─ Dockerfile    python:3.11-slim + 多引擎 + HEALTHCHECK
├─ crates/hash-fast Rust PYO3 可选加速（SHA-256/MD5）
├─ deploy/Caddyfile Caddy 2 反代 + SPA 回退 + SSE 无缓冲 + gzip
├─ scripts/
│  ├─ linux/        install.sh / run-backend.sh
│  └─ windows/      install.ps1 / start-boxhub.ps1 / stop-boxhub.ps1
├─ data/            运行时数据 (uploads / outputs / tasks / logs / app.db)
├─ docker-compose.yml
├─ .env.example     部署配置示例
├─ .gitignore / backend/.dockerignore / frontend/.dockerignore
├─ LICENSE          MIT  Copyright (c) 2026 song08
└─ README.md
```

***

## 🧪 自检顺序（贡献者可照抄）

```bash
# 前端
cd frontend
pnpm install
pnpm lint       # tsc --noEmit
pnpm build      # tsc -b && vite build

# 后端
cd backend
source .venv/bin/activate
pip install -r requirements.txt ruff mypy
ruff check app
mypy app

# E2E 冒烟
curl http://localhost:8000/api/ping                   # → {"pong": true}
curl http://localhost:8000/api/tools/capabilities | head -c 400
curl http://localhost:8000/api/tasks                  # → []
```

***

## ⚙️ 设置中心可配置项

| 键                   | 默认值   | 说明                                 |
| ------------------- | ----- | ---------------------------------- |
| MAX\_UPLOAD\_MB     | 1024  | 单文件上传上限 (MB)                       |
| ALLOWED\_EXTS       | 见系统默认 | 允许上传的扩展名白名单（逗号分隔）                  |
| WORKER\_CONCURRENCY | 4     | 异步任务最大并发                           |
| LIBREOFFICE\_PATH   | 自动探测  | 指定 LibreOffice 可执行文件绝对路径           |
| FFMPEG\_PATH        | 自动探测  | 指定 ffmpeg 可执行文件绝对路径                |
| IMAGEMAGICK\_PATH   | 自动探测  | 指定 magick / convert 路径             |
| ADMIN\_PASSWORD     | admin | 管理员登录密码（仅 `BOX_HUB_AUTH=local` 生效） |

***

## 🆘 FAQ

* **首启动慢？** 首次 `pip install` 与引擎体积较大。生产用 Docker 构建后无需重复下载。

* **Windows 下 LibreOffice 找不到？** 设置中心 → `LIBREOFFICE_PATH` 填入 `C:\Program Files\LibreOffice\program\soffice.exe` 保存即可。

* **上传文件失败（413）？** 设置中心调大 `MAX_UPLOAD_MB`，默认 1024 MB；若走 Caddy 反代无需额外改，Caddy 默认无大小限制。

* **任务进度没实时推送？** 确认浏览器未禁用 SSE（扩展或 CSP），并检查 Caddy `/sse/*` 的 `flush_interval -1` 生效。

* **Rust 模块编译失败？** 不影响使用，`rust_bridge.py` 有纯 Python 回退。


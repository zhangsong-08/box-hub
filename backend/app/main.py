from __future__ import annotations

import os
from contextlib import asynccontextmanager

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session

from app.config import settings
from app.db import engine, init_db
from app.engines import GLOBAL_CAPS, probe_engines
from app.logging_config import log
from app.models import Setting
from app.routers import auth as auth_router
from app.routers.auth import require_local_auth
from app.routers import files as files_router
from app.routers import share as share_router
from app.routers import system as system_router
from app.routers import tasks as tasks_router
from app.routers import tools as tools_router
from app.tasks.cleaner import start_ttl_cleaner
from app.tasks.queue import recover_pending_tasks, start_workers
from app.tools import register_all_tools
from app.tools.registry import tool_registry  # noqa: F401 (force registry import)


def _ensure_default_admin_password() -> None:
    """若 Setting 表不存在 ADMIN_PASSWORD key，则写入默认值（来自 settings.ADMIN_PASSWORD）。"""
    with Session(engine) as session:
        rec = session.get(Setting, "ADMIN_PASSWORD")
        if rec is None:
            session.add(Setting(key="ADMIN_PASSWORD", value=settings.ADMIN_PASSWORD))
            try:
                session.commit()
            except Exception:  # noqa: BLE001
                session.rollback()


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    """应用启动/关闭生命周期。"""
    # 1. 目录
    settings.ensure_dirs()
    # 2. 初始化 DB
    init_db()
    # 3. 默认 admin 密码
    _ensure_default_admin_password()
    # 4. 引擎探测 -> GLOBAL_CAPS
    caps = await probe_engines()
    GLOBAL_CAPS.update(caps)
    log("INFO", f"引擎探测完成: { {k: v['available'] for k, v in caps.items()} }")
    # 5. 注册全部工具 handler（真实 + 占位）
    await register_all_tools()
    log("INFO", f"已注册 {len(tool_registry.list_all())} 个工具 handler")
    # 6. 恢复 pending/running 任务 + 启动 workers
    with Session(engine) as session:
        await recover_pending_tasks(session)
    await start_workers(app)
    # 7. 启动 TTL 自动清理后台任务（每 12 小时执行一次）
    cleaner_task = await start_ttl_cleaner()
    log("INFO", "TTL 文件清理器已启动（常规 T+3 / 视频 T+2）")
    # 8. 启动日志
    log("INFO", "Box Hub API 启动成功")
    yield
    # 关闭时取消清理任务
    cleaner_task.cancel()


app = FastAPI(
    title="Box Hub API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url=None,
    lifespan=lifespan,
    dependencies=[Depends(require_local_auth)],
)


@app.middleware("http")
async def security_headers(request, call_next):  # type: ignore[no-untyped-def]
    """统一安全响应头：禁止 MIME 嗅探 / 限制框架嵌套 / 收紧 Referrer 与设备权限。"""
    response = await call_next(request)
    response.headers.setdefault("X-Content-Type-Options", "nosniff")
    response.headers.setdefault("X-Frame-Options", "SAMEORIGIN")
    response.headers.setdefault("Referrer-Policy", "no-referrer")
    response.headers.setdefault(
        "Permissions-Policy", "camera=(), microphone=(), geolocation=()"
    )
    response.headers.setdefault("Cross-Origin-Opener-Policy", "same-origin")
    return response


# CORS：默认仅允许本机来源（localhost / 127.0.0.1 任意端口），
# 其它来源需通过 BOX_HUB_CORS_ORIGINS 显式放行，避免任意站点携带 Cookie 调用 API。
_LOCAL_ORIGIN_REGEX = r"https?://(localhost|127\.0\.0\.1)(:\d+)?"
_EXTRA_ORIGINS = [
    o.strip().rstrip("/") for o in settings.BOX_HUB_CORS_ORIGINS.split(",") if o.strip()
]

if "*" in _EXTRA_ORIGINS:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "Content-Length"],
    )
else:
    app.add_middleware(
        CORSMiddleware,
        allow_origins=_EXTRA_ORIGINS,
        allow_origin_regex=_LOCAL_ORIGIN_REGEX,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition", "Content-Length"],
    )


@app.get("/api/ping", tags=["health"])
async def ping() -> dict[str, bool]:
    """健康检查接口。"""
    return {"pong": True}


app.include_router(auth_router.router)
app.include_router(system_router.router)
app.include_router(tools_router.router)
app.include_router(tasks_router.router)
app.include_router(files_router.router)
app.include_router(share_router.router)


# ============================================================
# 前端静态文件（同源部署：直接访问后端端口即可打开 UI）
# 若 frontend/dist 不存在则跳过，不影响 API 使用。
# ============================================================
_DIST_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), "..", "..", "frontend", "dist")
)

if os.path.isdir(_DIST_DIR):
    _ASSETS_DIR = os.path.join(_DIST_DIR, "assets")
    if os.path.isdir(_ASSETS_DIR):
        app.mount("/assets", StaticFiles(directory=_ASSETS_DIR), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    async def spa_fallback(full_path: str) -> FileResponse:
        """SPA 回退：静态文件存在则返回，否则返回 index.html。"""
        if full_path.startswith(("api/", "docs", "redoc", "openapi.json")):
            raise HTTPException(status_code=404, detail="Not Found")
        candidate = os.path.abspath(os.path.join(_DIST_DIR, full_path))
        if full_path and candidate.startswith(_DIST_DIR) and os.path.isfile(candidate):
            # 入口配置与 index.html 不缓存，避免升级后仍加载旧的后端端口配置
            no_store = full_path in ("backend-config.js", "index.html")
            return FileResponse(
                candidate,
                headers={"Cache-Control": "no-store"} if no_store else None,
            )
        return FileResponse(
            os.path.join(_DIST_DIR, "index.html"),
            headers={"Cache-Control": "no-store"},
        )

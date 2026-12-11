from __future__ import annotations

import math
import os
import platform
import socket
import time
from datetime import datetime, timezone
from typing import Any, Literal

import psutil
from fastapi import APIRouter, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy import func
from sqlmodel import Session, select

from app.config import settings
from app.db import SessionDep
from app.engines import GLOBAL_CAPS
from app.logging_config import log
from app.models import AppLog, Setting, Task
from app.schemas import EngineInfo, SystemStats


router = APIRouter(prefix="/api/system", tags=["system"])


# ---------------------------------------------------------------------------
# 系统资源
# ---------------------------------------------------------------------------
@router.get("/stats", response_model=SystemStats)
async def get_stats() -> SystemStats:
    """返回系统资源使用情况。"""
    cpu_percent: float = psutil.cpu_percent(percpu=False, interval=0.1)

    mem = psutil.virtual_memory()
    memory_total: int = mem.total
    memory_used: int = mem.used
    memory_percent: float = float(mem.percent)

    data_dir: str = settings.DATA_DIR
    os.makedirs(data_dir, exist_ok=True)
    usage = psutil.disk_usage(data_dir)
    disk_total: int = usage.total
    disk_used: int = usage.used
    disk_free: int = usage.free

    if platform.system() == "Windows":
        cpu_count = os.cpu_count() or 1
        load_1min: float = round(cpu_percent / 100.0 * cpu_count, 2)
    else:
        load_1min = float(psutil.getloadavg()[0])

    return SystemStats(
        service_status="running",
        disk_total=disk_total,
        disk_used=disk_used,
        disk_free=disk_free,
        memory_total=memory_total,
        memory_used=memory_used,
        memory_percent=memory_percent,
        cpu_percent=float(cpu_percent),
        load_1min=load_1min,
    )


# ---------------------------------------------------------------------------
# 设置中心 CRUD
# ---------------------------------------------------------------------------
# 允许读取/写入的设置 key 白名单（防止任意注入）
_SETTING_KEYS_ALLOWED: dict[str, type] = {
    "ADMIN_PASSWORD": str,
    "MAX_UPLOAD_BYTES": int,
    "DEFAULT_TASK_PRIORITY": str,
    "UI_THEME_DEFAULT": str,
    "ENGINE_FFMPEG_PATH": str,
    "ENGINE_LIBREOFFICE_PATH": str,
    "ENGINE_IMAGEMAGICK_PATH": str,
    "AUTH_SESSION_DAYS": int,
    "APP_NAME": str,
    "APP_MOTD": str,
}


def _coerce_value(key: str, raw: str) -> Any:
    t = _SETTING_KEYS_ALLOWED.get(key, str)
    if t is int:
        return int(raw)
    return raw


def _allowed(key: str) -> bool:
    return key in _SETTING_KEYS_ALLOWED


@router.get("/settings")
async def list_settings(db: SessionDep) -> list[dict[str, Any]]:
    """列出全部允许的设置键值（含 DB 值或默认）。"""
    defaults: dict[str, Any] = {
        "ADMIN_PASSWORD": settings.ADMIN_PASSWORD,
        "MAX_UPLOAD_BYTES": 1024 * 1024 * 1024,
        "DEFAULT_TASK_PRIORITY": "auto",
        "UI_THEME_DEFAULT": "dark",
        "ENGINE_FFMPEG_PATH": "",
        "ENGINE_LIBREOFFICE_PATH": "",
        "ENGINE_IMAGEMAGICK_PATH": "",
        "AUTH_SESSION_DAYS": 7,
        "APP_NAME": "Box Hub",
        "APP_MOTD": "",
    }
    items: list[dict[str, Any]] = []
    for key in _SETTING_KEYS_ALLOWED:
        rec = db.get(Setting, key)  # type: ignore[arg-type]
        raw: str | None = rec.value if rec is not None else None
        try:
            value = _coerce_value(key, raw) if raw is not None else defaults.get(key)
        except Exception:  # noqa: BLE001
            value = defaults.get(key)
        items.append(
            {
                "key": key,
                "value": value,
                "raw": raw if raw is not None else "",
                "type": _SETTING_KEYS_ALLOWED[key].__name__,
            }
        )
    return items


@router.put("/settings", status_code=status.HTTP_200_OK)
async def upsert_setting(
    body: dict[str, Any],
    db: SessionDep,
) -> dict[str, Any]:
    """批量写入设置（key: str, value: 可序列化）。已取消登录，开放访问并记录审计日志。"""
    data: dict[str, Any] = body.get("items") if isinstance(body, dict) and "items" in body else body
    if not isinstance(data, dict):
        raise HTTPException(status_code=400, detail="请求体格式错误")

    applied: list[str] = []
    for key, raw_value in data.items():
        if not _allowed(key):
            continue
        if raw_value is None:
            continue
        # 转成存储字符串
        t = _SETTING_KEYS_ALLOWED[key]
        try:
            if t is int:
                parsed = int(raw_value)
                stored = str(parsed)
            else:
                stored = str(raw_value)
        except Exception as exc:  # noqa: BLE001
            raise HTTPException(status_code=400, detail=f"设置 {key} 值类型错误: {exc}") from exc
        rec = Setting(key=key, value=stored)
        db.merge(rec)  # type: ignore[arg-type]
        applied.append(key)

    try:
        db.commit()  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        db.rollback()  # type: ignore[attr-defined]
        raise HTTPException(status_code=500, detail=f"保存设置失败: {exc}") from exc

    log("INFO", f"设置已更新: {applied}")
    return {"applied": applied}


# ---------------------------------------------------------------------------
# 日志中心
# ---------------------------------------------------------------------------
@router.get("/logs")
async def list_logs(
    db: SessionDep,
    level_q: str | None = Query(None, alias="level"),
    keyword: str | None = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(50, ge=1, le=500),
) -> dict[str, Any]:
    """分页查询应用日志。"""
    stmt = select(AppLog)
    count_stmt = select(func.count()).select_from(AppLog)  # type: ignore[arg-type]

    if level_q:
        up = level_q.upper()
        if up in ("INFO", "WARN", "ERROR"):
            stmt = stmt.where(AppLog.level == up)  # type: ignore[attr-defined]
            count_stmt = count_stmt.where(AppLog.level == up)  # type: ignore[attr-defined]
    if keyword:
        like = f"%{keyword}%"
        stmt = stmt.where(AppLog.message.like(like))  # type: ignore[attr-defined,union-attr]
        count_stmt = count_stmt.where(AppLog.message.like(like))  # type: ignore[attr-defined,union-attr]

    total: int = db.exec(count_stmt).one()
    pages: int = max(1, math.ceil(total / per_page))
    if page > pages:
        page = pages
    offset = (page - 1) * per_page
    stmt = stmt.order_by(AppLog.created_at.desc()).offset(offset).limit(per_page)  # type: ignore[attr-defined]
    rows = db.exec(stmt).all()

    items = [
        {
            "id": r.id,
            "level": r.level,
            "message": r.message,
            "created_at": r.created_at.isoformat() if isinstance(r.created_at, datetime) else None,
        }
        for r in rows
    ]
    return {"items": items, "total": total, "page": page, "pages": pages}


@router.delete("/logs", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def clear_logs(
    db: SessionDep,
) -> None:
    """清空所有应用日志。"""
    try:
        # sqlmodel 暂不提供 delete with no where，直接用 connection
        with db.connection() as conn:  # type: ignore[attr-defined]
            conn.execute(AppLog.__table__.delete())  # type: ignore[attr-defined]
            conn.commit()
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"清空日志失败: {exc}") from exc


# ---------------------------------------------------------------------------
# 用户管理（MVP 单用户 admin）
# ---------------------------------------------------------------------------
@router.get("/users")
async def list_users() -> dict[str, Any]:
    """单用户 admin 清单（已取消登录：所有访问均视为管理员）。"""
    users = [
        {
            "username": "admin",
            "role": "admin",
            "created_at": None,
            "last_login": None,
            "status": "active",
        }
    ]
    return {"items": users, "total": len(users), "auth_mode": settings.BOX_HUB_AUTH}


@router.put("/users/admin/password")
async def change_admin_password(
    body: dict[str, Any],
    db: SessionDep,
) -> dict[str, bool]:
    """修改管理员密码（已取消登录）。AUTH=local 仅被设置中心使用时保存。"""
    new_pwd: Any = body.get("new_password")
    old_pwd: Any = body.get("old_password")
    if not isinstance(new_pwd, str) or len(new_pwd) < 4:
        raise HTTPException(status_code=400, detail="新密码最短 4 位")

    # AUTH=local 下校验旧密码（保护）
    if settings.BOX_HUB_AUTH == "local":
        rec = db.get(Setting, "ADMIN_PASSWORD")  # type: ignore[arg-type]
        current_pwd = rec.value if (rec is not None and rec.value) else settings.ADMIN_PASSWORD
        if not isinstance(old_pwd, str) or old_pwd != current_pwd:
            raise HTTPException(status_code=400, detail="旧密码不正确")

    # 写 Setting
    rec2 = Setting(key="ADMIN_PASSWORD", value=str(new_pwd))
    db.merge(rec2)  # type: ignore[arg-type]
    try:
        db.commit()  # type: ignore[attr-defined]
    except Exception as exc:  # noqa: BLE001
        db.rollback()  # type: ignore[attr-defined]
        raise HTTPException(status_code=500, detail=f"保存密码失败: {exc}") from exc

    log("INFO", "管理员密码已修改")
    return {"ok": True}


# ---------------------------------------------------------------------------
# 真实系统信息：OS / 主机 / 启动时长 / Python / 网络 / 磁盘分区 / 引擎
# ---------------------------------------------------------------------------
_BOOT_TS: float = getattr(time, "monotonic", lambda: 0.0)()
_PROC_START_TS: float = psutil.Process().create_time()


def _fmt_bytes(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    units = ["KB", "MB", "GB", "TB", "PB"]
    size = float(n) / 1024.0
    for u in units:
        if size < 1024 or u == units[-1]:
            return f"{size:.2f} {u}"
        size /= 1024.0
    return f"{n} B"


def _get_hostname() -> str:
    try:
        return socket.gethostname()
    except Exception:  # noqa: BLE001
        return "unknown"


def _get_primary_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
        finally:
            s.close()
        return ip or _get_hostname()
    except Exception:  # noqa: BLE001
        # 无网络时枚举接口的第一个非 loopback v4
        try:
            for addr_list in psutil.net_if_addrs().values():
                for addr in addr_list:
                    if (
                        getattr(addr, "family", None) == socket.AF_INET
                        and not addr.address.startswith("127.")
                    ):
                        return addr.address
        except Exception:  # noqa: BLE001
            pass
        return "127.0.0.1"


def _seconds_to_human(secs: float) -> str:
    s = int(max(0, secs))
    d, rem = divmod(s, 86400)
    h, rem = divmod(rem, 3600)
    m, s = divmod(rem, 60)
    parts: list[str] = []
    if d:
        parts.append(f"{d}天")
    if h:
        parts.append(f"{h}小时")
    if m:
        parts.append(f"{m}分")
    parts.append(f"{s}秒")
    return " ".join(parts)


@router.get("/info")
async def get_system_info() -> dict[str, Any]:
    """真实系统信息：硬件、OS、Python、网络、进程、启动时长、数据目录。"""
    proc = psutil.Process()
    os_release = platform.release() or ""
    os_version = platform.version() or ""
    os_name = platform.system() or "Unknown"
    if os_name == "Windows" and os_release:
        # platform.uname() on Windows gives correct release string
        nice_os = f"Windows {os_release}"
    elif os_name == "Linux":
        try:
            import platform as _pf

            name_ver = _pf.freedesktop_os_release()  # type: ignore[attr-defined]
            nice_os = name_ver.get("PRETTY_NAME", f"{os_name} {os_release}")
        except Exception:  # noqa: BLE001
            nice_os = f"{os_name} {os_release}"
    else:
        nice_os = f"{os_name} {os_release} {os_version}".strip()

    now_ts = time.time()
    sys_uptime_sec = now_ts - psutil.boot_time()
    proc_uptime_sec = max(0.0, now_ts - _PROC_START_TS)
    proc_mem = proc.memory_info()

    cpu_freq = psutil.cpu_freq()
    logical = os.cpu_count() or 0
    physical = psutil.cpu_count(logical=False) or 0

    mem = psutil.virtual_memory()
    data_dir: str = settings.DATA_DIR
    os.makedirs(data_dir, exist_ok=True)
    disk = psutil.disk_usage(data_dir)

    partitions: list[dict[str, Any]] = []
    seen: set[str] = set()
    for p in psutil.disk_partitions():
        mp = p.mountpoint or p.device
        if not mp or mp in seen:
            continue
        try:
            du = psutil.disk_usage(mp)
        except Exception:  # noqa: BLE001
            continue
        seen.add(mp)
        partitions.append(
            {
                "device": p.device,
                "mountpoint": mp,
                "fstype": p.fstype or "",
                "total": du.total,
                "used": du.used,
                "free": du.free,
                "percent": float(du.percent),
                "free_text": _fmt_bytes(du.free),
            }
        )

    engines_raw: dict[str, Any] = {k: dict(v) for k, v in GLOBAL_CAPS.items()}
    try:
        _engine_model = EngineInfo(**engines_raw)
        engines: dict[str, Any] = _engine_model.model_dump()
    except Exception:  # noqa: BLE001
        engines = engines_raw

    server_time_dt = datetime.now().astimezone()
    server_time_utc = datetime.now(timezone.utc)

    return {
        "server_time": server_time_dt.isoformat(),
        "server_time_utc": server_time_utc.isoformat(),
        "timezone": server_time_dt.tzname() or time.tzname[0],
        "os": {
            "name": os_name,
            "pretty": nice_os,
            "release": os_release,
            "version": os_version,
            "arch": platform.machine() or "",
            "platform": platform.platform(terse=True),
            "bits": "64-bit" if ("64" in (platform.machine() or "")) else "32-bit",
        },
        "host": {
            "hostname": _get_hostname(),
            "local_ip": _get_primary_ip(),
            "booted_at": datetime.fromtimestamp(psutil.boot_time()).astimezone().isoformat(),
            "uptime_sec": int(sys_uptime_sec),
            "uptime_text": _seconds_to_human(sys_uptime_sec),
        },
        "cpu": {
            "logical_count": logical,
            "physical_count": physical,
            "freq_mhz": int(round(cpu_freq.current)) if cpu_freq is not None else None,
            "freq_max_mhz": int(round(cpu_freq.max)) if (cpu_freq is not None and cpu_freq.max) else None,
            "vendor": (platform.processor() or "").strip(),
        },
        "memory": {
            "total": mem.total,
            "total_text": _fmt_bytes(mem.total),
            "available": mem.available,
            "available_text": _fmt_bytes(mem.available),
            "used": mem.used,
            "used_text": _fmt_bytes(mem.used),
            "percent": float(mem.percent),
        },
        "disk_data": {
            "path": os.path.abspath(data_dir),
            "total": disk.total,
            "total_text": _fmt_bytes(disk.total),
            "used": disk.used,
            "used_text": _fmt_bytes(disk.used),
            "free": disk.free,
            "free_text": _fmt_bytes(disk.free),
            "percent": float(disk.percent),
        },
        "partitions": partitions,
        "runtime": {
            "python_version": platform.python_version(),
            "python_implementation": platform.python_implementation(),
            "pid": proc.pid,
            "started_at": datetime.fromtimestamp(_PROC_START_TS).astimezone().isoformat(),
            "uptime_sec": int(proc_uptime_sec),
            "uptime_text": _seconds_to_human(proc_uptime_sec),
            "rss": proc_mem.rss,
            "rss_text": _fmt_bytes(proc_mem.rss),
            "vms": proc_mem.vms,
            "vms_text": _fmt_bytes(proc_mem.vms),
            "num_threads": int(proc.num_threads()),
            "work_dir": os.path.abspath(os.getcwd()),
        },
        "engines": engines,
        "app": {
            "name": "Box Hub",
            "version": "1.0.0",
            "auth_mode": settings.BOX_HUB_AUTH,
            "data_dir": os.path.abspath(settings.DATA_DIR),
            "db_path": os.path.abspath(settings.DB_PATH),
        },
    }


# ---------------------------------------------------------------------------
# 管理台总览：任务统计 + 日志计数（给 /admin 首页用）
# ---------------------------------------------------------------------------
@router.get("/overview")
async def get_overview(db: SessionDep) -> dict[str, Any]:
    """管理台概览统计：任务计数、日志计数。"""
    # 任务计数
    task_stmt = select(Task.status, func.count(Task.id)).group_by(Task.status)
    task_rows = db.exec(task_stmt).all()  # type: ignore[attr-defined]
    task_counts: dict[str, int] = {s: 0 for s in ("pending", "running", "success", "failed", "cancelled")}
    task_total = 0
    for s, c in task_rows:
        task_counts[s] = int(c or 0)
        task_total += int(c or 0)

    # 日志计数
    log_stmt = select(AppLog.level, func.count(AppLog.id)).group_by(AppLog.level)
    log_rows = db.exec(log_stmt).all()  # type: ignore[attr-defined]
    log_counts: dict[str, int] = {"INFO": 0, "WARN": 0, "ERROR": 0}
    log_total = 0
    for lvl, c in log_rows:
        log_counts[lvl] = int(c or 0)
        log_total += int(c or 0)

    return {
        "tasks": {
            "total": task_total,
            "by_status": task_counts,
        },
        "logs": {
            "total": log_total,
            "by_level": log_counts,
        },
    }


# ---------------------------------------------------------------------------
# 存储用量与清理：uploads / outputs 占用、过期文件清理
# ---------------------------------------------------------------------------
def _dir_usage(path: str) -> dict[str, Any]:
    """统计目录下的文件数与总字节数（不跟随符号链接）。"""
    files = 0
    total = 0
    if not os.path.isdir(path):
        return {"path": os.path.abspath(path), "files": 0, "bytes": 0, "bytes_text": "0 B"}
    for root, _dirs, names in os.walk(path):
        for name in names:
            fp = os.path.join(root, name)
            try:
                if os.path.islink(fp):
                    continue
                total += os.path.getsize(fp)
                files += 1
            except OSError:
                continue
    return {
        "path": os.path.abspath(path),
        "files": files,
        "bytes": total,
        "bytes_text": _fmt_bytes(total),
    }


@router.get("/storage")
async def get_storage(db: SessionDep) -> dict[str, Any]:
    """返回 uploads / outputs 占用情况与数据目录磁盘余量。"""
    uploads = _dir_usage(settings.UPLOAD_DIR)
    outputs = _dir_usage(settings.OUTPUT_DIR)
    tasks_dir = _dir_usage(settings.TASK_DIR)
    try:
        disk = psutil.disk_usage(settings.DATA_DIR)
        disk_info = {
            "total": disk.total,
            "used": disk.used,
            "free": disk.free,
            "percent": float(disk.percent),
            "total_text": _fmt_bytes(disk.total),
            "free_text": _fmt_bytes(disk.free),
        }
    except Exception:  # noqa: BLE001
        disk_info = {"total": 0, "used": 0, "free": 0, "percent": 0, "total_text": "—", "free_text": "—"}

    task_total: int = db.exec(select(func.count()).select_from(Task)).one()  # type: ignore[attr-defined]

    return {
        "uploads": uploads,
        "outputs": outputs,
        "tasks": tasks_dir,
        "total_bytes": uploads["bytes"] + outputs["bytes"] + tasks_dir["bytes"],
        "total_bytes_text": _fmt_bytes(uploads["bytes"] + outputs["bytes"] + tasks_dir["bytes"]),
        "disk": disk_info,
        "task_count": int(task_total),
    }


class StorageCleanupBody(BaseModel):
    """清理请求：目标目录、保留天数（0 表示全部）与试运行开关。"""

    target: Literal["uploads", "outputs", "all"] = "outputs"
    older_than_days: int = Field(default=3, ge=0, le=365)
    dry_run: bool = False


def _cleanup_dir(root: str, cutoff: float) -> tuple[int, int]:
    """删除 root 下 mtime 早于 cutoff 的文件，返回（文件数, 释放字节）。"""
    removed = 0
    freed = 0
    if not os.path.isdir(root):
        return removed, freed
    real_root = os.path.normcase(os.path.abspath(root))
    for cur, _dirs, names in os.walk(real_root, topdown=False):
        for name in names:
            fp = os.path.join(cur, name)
            try:
                if os.path.islink(fp) or not os.path.isfile(fp):
                    continue
                if os.path.getmtime(fp) >= cutoff:
                    continue
                size = os.path.getsize(fp)
                os.remove(fp)
                removed += 1
                freed += size
            except OSError:
                continue
        # 清理空目录（保留根目录）
        if os.path.normcase(os.path.abspath(cur)) != real_root:
            try:
                if not os.listdir(cur):
                    os.rmdir(cur)
            except OSError:
                pass
    return removed, freed


@router.post("/storage/cleanup")
async def cleanup_storage(body: StorageCleanupBody) -> dict[str, Any]:
    """清理过期上传/输出文件。older_than_days=0 表示清空整个目录。"""
    targets: list[str] = []
    if body.target in ("uploads", "all"):
        targets.append(settings.UPLOAD_DIR)
    if body.target in ("outputs", "all"):
        targets.append(settings.OUTPUT_DIR)

    cutoff = time.time() - body.older_than_days * 86400 if body.older_than_days > 0 else float("inf")

    if body.dry_run:
        removable = 0
        bytes_ = 0
        for root in targets:
            if not os.path.isdir(root):
                continue
            for cur, _dirs, names in os.walk(root):
                for name in names:
                    fp = os.path.join(cur, name)
                    try:
                        if os.path.islink(fp) or not os.path.isfile(fp):
                            continue
                        if os.path.getmtime(fp) >= cutoff:
                            continue
                        removable += 1
                        bytes_ += os.path.getsize(fp)
                    except OSError:
                        continue
        return {
            "dry_run": True,
            "target": body.target,
            "older_than_days": body.older_than_days,
            "removed_files": removable,
            "freed_bytes": bytes_,
            "freed_text": _fmt_bytes(bytes_),
        }

    removed = 0
    freed = 0
    for root in targets:
        r, f = _cleanup_dir(root, cutoff)
        removed += r
        freed += f

    log("INFO", f"存储清理完成：target={body.target} days={body.older_than_days} files={removed}")
    return {
        "dry_run": False,
        "target": body.target,
        "older_than_days": body.older_than_days,
        "removed_files": removed,
        "freed_bytes": freed,
        "freed_text": _fmt_bytes(freed),
    }

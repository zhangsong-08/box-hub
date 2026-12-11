from __future__ import annotations

import asyncio
import json
import os
import secrets
import uuid
from datetime import datetime, timedelta
from multiprocessing import cpu_count
from typing import Any

from fastapi import FastAPI
from sqlmodel import Session, select

from app.config import settings
from app.db import engine
from app.logging_config import log
from app.models import DownloadToken, Task
from app.tools.registry import TaskContext, ToolRunResult, tool_registry


# ---------- 优先级映射 ----------
# 0=最高（文本/开发）, 1=中（压缩/网络）, 2=最低（媒体/PDF）
TASK_PRIORITY_HIGH = 0
TASK_PRIORITY_MEDIUM = 1
TASK_PRIORITY_LOW = 2

# 按 task_type 前缀粗略映射优先级
TASK_PRIORITY_MAP: dict[str, int] = {}

# SSE 事件广播队列（单例）
TASK_EVENTS: asyncio.Queue[dict[str, Any]] = asyncio.Queue()


def _guess_priority(task_type: str) -> int:
    """根据 task_type 粗略估计优先级。"""
    if task_type in TASK_PRIORITY_MAP:
        return TASK_PRIORITY_MAP[task_type]

    t = task_type.lower()
    # 高优先级：哈希 / 开发工具 / 纯文本
    if any(k in t for k in ("hash", "dev", "code", "lint", "format", "json", "yaml", "xml", "csv", "text")):
        return TASK_PRIORITY_HIGH
    # 中优先级：压缩 / 网络
    if any(k in t for k in ("zip", "tar", "compress", "archive", "download", "upload", "network", "fetch")):
        return TASK_PRIORITY_MEDIUM
    # 低优先级：媒体 / PDF
    if any(k in t for k in ("pdf", "image", "video", "audio", "ffmpeg", "office", "convert", "imagemagick", "magick")):
        return TASK_PRIORITY_LOW
    return TASK_PRIORITY_MEDIUM


# ---------- WorkerPool ----------
class WorkerPool:
    """基于 asyncio.PriorityQueue 的工作池。"""

    def __init__(self, max_workers: int | None = None) -> None:
        if max_workers is None:
            max_workers = max(1, cpu_count() - 1)
        self.max_workers: int = min(max(1, max_workers), 8)
        self.queue: asyncio.PriorityQueue[tuple[int, int, uuid.UUID, str, dict, dict]] = (
            asyncio.PriorityQueue()
        )
        self._seq: int = 0
        # 记录正在运行的 asyncio.Task，便于取消
        self._running: dict[uuid.UUID, asyncio.Task[Any]] = {}

    def enqueue(self, task_id: uuid.UUID, task_type: str, params: dict, ctx: dict, priority: int | None = None) -> None:
        """加入任务到队列。"""
        p = priority if priority is not None else _guess_priority(task_type)
        self._seq += 1
        self.queue.put_nowait((p, self._seq, task_id, task_type, params, ctx))

    def cancel(self, task_id: uuid.UUID) -> bool:
        """取消正在运行的任务。"""
        t = self._running.get(task_id)
        if t is not None and not t.done():
            t.cancel()
            return True
        return False

    def register_running(self, task_id: uuid.UUID, at: asyncio.Task[Any]) -> None:
        self._running[task_id] = at

    def unregister_running(self, task_id: uuid.UUID) -> None:
        self._running.pop(task_id, None)


worker_pool: WorkerPool = WorkerPool()


def enqueue_task(
    task_id: uuid.UUID,
    task_type: str,
    params: dict,
    priority: int | None = None,
) -> None:
    """外部入队快捷函数。"""
    ctx: dict = {}
    worker_pool.enqueue(task_id, task_type, params, ctx, priority=priority)


# ---------- 事件广播 ----------
async def _emit_event(evt: dict[str, Any]) -> None:
    """向 TASK_EVENTS 广播事件。"""
    await TASK_EVENTS.put(evt)


def _task_to_dict(task: Task) -> dict[str, Any]:
    """把 Task 行转为可 JSON 化 dict。"""
    return {
        "id": str(task.id),
        "task_type": task.task_type,
        "status": task.status,
        "progress": task.progress,
        "error": task.error,
        "output": task.output,
        "result_path": task.result_path,
        "download_token": task.download_token,
        "created_at": task.created_at.isoformat() if task.created_at else None,
        "started_at": task.started_at.isoformat() if task.started_at else None,
        "finished_at": task.finished_at.isoformat() if task.finished_at else None,
    }


# ---------- 任务执行 ----------
async def run_task_in_pool(
    task_id: uuid.UUID,
    task_type: str,
    params: dict,
    ctx_extra: dict | None = None,
) -> None:
    """执行单个任务：DB 状态流转、进度、结果、下载 token、SSE 广播。"""

    main_loop = asyncio.get_running_loop()

    def _emit_progress_sync(p: int, speed: str | None = None, message: str | None = None) -> None:
        """在执行器线程中调用：写 DB + 以线程安全方式把 SSE 事件推回主 loop。"""
        progress_val = max(0, min(100, int(p)))
        try:
            with Session(engine) as s:
                t = s.get(Task, task_id)
                if t is not None:
                    t.progress = progress_val
                    if speed is not None:
                        t.speed = speed
                    s.add(t)
                    s.commit()
                    evt = {
                        "event": "progress",
                        "task_id": str(task_id),
                        "progress": t.progress,
                        "speed": t.speed,
                        "status": t.status,
                        "message": message,
                    }
                    # 关键修复：线程中不能 create_task；必须 call_soon_threadsafe 把 put 抛回主 event loop，
                    # 否则会报 “coroutine '_emit_event' was never awaited” 且 SSE 进度事件全部丢失（前端表现为“卡 20%”）。
                    try:
                        asyncio.run_coroutine_threadsafe(_emit_event(evt), main_loop)
                    except Exception as exc_sync:  # noqa: BLE001
                        log("WARN", f"进度 SSE 入队失败(task={task_id}): {exc_sync}")
        except Exception as exc_db:  # noqa: BLE001
            log("WARN", f"进度写入失败(task={task_id}): {exc_db}")

    # async emit_progress 供 ctx 使用
    async def emit_progress(p: int, speed: str | None = None, message: str | None = None) -> None:
        await main_loop.run_in_executor(None, _emit_progress_sync, p, speed, message)

    # ---- pending -> running ----
    with Session(engine) as session:
        task = session.get(Task, task_id)
        if task is None:
            log("ERROR", f"run_task_in_pool: 任务 {task_id} 不存在")
            return
        if task.status == "cancelled":
            return
        task.status = "running"
        task.started_at = datetime.utcnow()
        task.progress = 0
        session.add(task)
        try:
            session.commit()
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            log("ERROR", f"更新任务状态失败(task={task_id}): {exc}")
            return
        session.refresh(task)
        task_dict = _task_to_dict(task)

    await _emit_event({"event": "started", "task_id": str(task_id), "task": task_dict})

    # 取得 handler
    try:
        handler = tool_registry.get(task_type)
    except Exception as exc:  # noqa: BLE001
        msg = f"handler 不存在: {task_type} ({exc})"
        await _finalize_task(task_id, ok=False, error_message=msg)
        return

    # 构造 TaskContext
    db_session_for_ctx = Session(engine)
    try:
        ctx = TaskContext(
            task_id=task_id,
            uploads_dir=settings.UPLOAD_DIR,
            outputs_dir=settings.OUTPUT_DIR,
            db_session=db_session_for_ctx,
            emit_progress=emit_progress,
        )
        result: ToolRunResult = await handler.run(params, ctx)
    except asyncio.CancelledError:
        await _finalize_task(task_id, ok=False, error_message="任务被取消", status_override="cancelled")
        return
    except Exception as exc:  # noqa: BLE001
        await _finalize_task(task_id, ok=False, error_message=f"handler 执行异常: {exc}")
        return
    finally:
        try:
            db_session_for_ctx.close()
        except Exception:  # noqa: BLE001
            pass

    await _finalize_task(
        task_id,
        ok=result.ok,
        result_path=result.result_path,
        result_json=result.result_json,
        error_message=result.error_message,
    )


async def _finalize_task(
    task_id: uuid.UUID,
    ok: bool,
    result_path: str | None = None,
    result_json: dict | None = None,
    error_message: str | None = None,
    status_override: str | None = None,
) -> None:
    """把任务写入完成态（success/failed/cancelled），写 token，发 SSE。"""
    with Session(engine) as session:
        task = session.get(Task, task_id)
        if task is None:
            return
        if status_override == "cancelled":
            task.status = "cancelled"
        else:
            task.status = "success" if ok else "failed"
        task.progress = 100 if task.status == "success" else (task.progress or 0)
        if result_path is not None:
            task.result_path = result_path
        if result_json is not None:
            task.output = result_json
        if error_message is not None:
            task.error = error_message
        task.finished_at = datetime.utcnow()

        # 生成下载 token（如果存在可下载结果文件）：写入 Setting 表 key=dl_token:{token}
        if task.status == "success" and task.result_path:
            try:
                token_str = secrets.token_urlsafe(24)
                expires_at = datetime.utcnow() + timedelta(days=7)
                from app.models import Setting

                payload = json.dumps(
                    {
                        "path": task.result_path,
                        "expires_at": expires_at.isoformat(),
                        "used": False,
                    }
                )
                rec = Setting(key=f"dl_token:{token_str}", value=payload)
                session.merge(rec)
                task.download_token = token_str
                log("INFO", f"任务 {task_id} 生成下载 token={token_str[:12]}…  result_path={task.result_path}")
            except Exception as exc:  # noqa: BLE001
                log("ERROR", f"生成下载 token 失败(task={task_id}): {exc}")
                task.download_token = None

        session.add(task)
        try:
            session.commit()
            session.refresh(task)
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            log("ERROR", f"写入任务完成态失败(task={task_id}): {exc}")
            return

        task_dict = _task_to_dict(task)

    evt_name = {
        "success": "finished",
        "failed": "failed",
        "cancelled": "cancelled",
    }.get(task.status, "finished")
    await _emit_event(
        {
            "event": evt_name,
            "task_id": str(task_id),
            "task": task_dict,
            "result_json": result_json,
        }
    )
    log(
        "INFO",
        f"任务 {task_id} 完成: status={task.status}, result={result_path or result_json}",
    )


# ---------- 恢复 & worker ----------
async def recover_pending_tasks(db_session: Session) -> None:
    """启动时把 DB 中 pending/running 任务重置为 pending 按 id 顺序重入队列。"""
    stmt = (
        select(Task)
        .where(Task.status.in_(["pending", "running"]))  # type: ignore[attr-defined]
        .order_by(Task.id.asc())
    )
    rows = db_session.exec(stmt).all()
    count = 0
    for t in rows:
        # 重置为 pending
        t.status = "pending"
        t.progress = 0
        t.started_at = None
        t.finished_at = None
        db_session.add(t)
        enqueue_task(t.id, t.task_type, t.params or {})
        count += 1
    try:
        db_session.commit()
    except Exception as exc:  # noqa: BLE001
        db_session.rollback()
        log("WARN", f"recover_pending_tasks commit 失败: {exc}")
        return
    if count:
        log("INFO", f"已重新入队 {count} 个未完成任务")


async def _worker_loop(pool: WorkerPool) -> None:
    """单个 worker coroutine。"""
    while True:
        priority, _seq, task_id, task_type, params, _ctx = await pool.queue.get()
        _ = priority  # noqa: F841
        # 创建 asyncio.Task 并登记，便于 cancel
        coro = run_task_in_pool(task_id, task_type, params)
        at = asyncio.create_task(coro, name=f"task-{task_id}")
        pool.register_running(task_id, at)
        try:
            await at
        except asyncio.CancelledError:
            pass
        except Exception as exc:  # noqa: BLE001
            log("ERROR", f"worker loop 未捕获异常(task={task_id}): {exc}")
        finally:
            pool.unregister_running(task_id)
            pool.queue.task_done()


async def start_workers(app: FastAPI) -> None:  # noqa: ARG001
    """在 lifespan 中启动 N 个 worker coroutine。"""
    n = worker_pool.max_workers
    for i in range(n):
        asyncio.create_task(_worker_loop(worker_pool), name=f"worker-{i}")
    log("INFO", f"WorkerPool: 已启动 {n} 个 worker")


# ---------- DownloadToken 解析（供 download 路由使用） ----------
def resolve_download_token(token_str: str) -> DownloadToken | None:
    """解析 dl_token: 从 Setting 表反查并转为 DownloadToken-like 对象（这里直接返回实体到内存）。"""
    with Session(engine) as session:
        from app.models import Setting

        rec = session.get(Setting, f"dl_token:{token_str}")
        if rec is None:
            return None
        try:
            data = json.loads(rec.value)
        except Exception:  # noqa: BLE001
            return None
        path = data.get("path")
        expires_str = data.get("expires_at")
        used = bool(data.get("used", False))
        if not path or not expires_str:
            return None
        try:
            expires_at = datetime.fromisoformat(expires_str)
        except Exception:  # noqa: BLE001
            return None
        dt = DownloadToken(
            id=uuid.uuid4(),
            path=path,
            expires_at=expires_at,
            used=used,
        )
        # 挂接回 Setting key，供 mark_used 使用
        dt._src_key = f"dl_token:{token_str}"  # type: ignore[attr-defined]
        return dt


def mark_download_token_used(token_str: str) -> bool:
    """把 token 标记为已使用。成功返回 True。"""
    with Session(engine) as session:
        from app.models import Setting

        key = f"dl_token:{token_str}"
        rec = session.get(Setting, key)
        if rec is None:
            return False
        try:
            data = json.loads(rec.value)
        except Exception:  # noqa: BLE001
            return False
        data["used"] = True
        rec.value = json.dumps(data)
        session.add(rec)
        try:
            session.commit()
        except Exception:  # noqa: BLE001
            session.rollback()
            return False
    return True

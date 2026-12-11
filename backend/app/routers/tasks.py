from __future__ import annotations

import asyncio
import json
import math
import os
import uuid
from datetime import datetime, timedelta
from typing import Annotated, Any, AsyncIterator

from fastapi import (
    APIRouter,
    HTTPException,
    Query,
    Request,
    Response,
    status,
)
from fastapi.responses import FileResponse
from fastapi.security import APIKeyQuery
from pydantic import BaseModel
from sqlalchemy import func
from sqlmodel import Session, select

from app.config import settings
from app.db import SessionDep
from app.logging_config import log
from app.models import Task
from app.schemas import TaskCreate, TaskOut
from app.tasks.queue import (
    TASK_EVENTS,
    enqueue_task,
    mark_download_token_used,
    resolve_download_token,
    worker_pool,
)
from app.tools.registry import tool_registry


router = APIRouter(prefix="/api", tags=["tasks"])


# ---- helpers ----
def _task_to_out(t: Task) -> TaskOut:
    return TaskOut(
        id=t.id,
        task_type=t.task_type,
        params=t.params or {},
        status=t.status,
        progress=t.progress,
        speed=t.speed,
        error=t.error,
        output=t.output,
        result_path=t.result_path,
        download_token=t.download_token,
        owner_hash=t.owner_hash,
        created_at=t.created_at,
        started_at=t.started_at,
        finished_at=t.finished_at,
    )


def _compute_expires_at(owner_hash: str | None) -> datetime | None:
    """根据 owner_hash 推断过期时间：
    - UUID 格式（访客）→ 24 小时
    - 64 位十六进制（身份模式 SHA-256）→ 7 天
    - None → 不过期
    """
    if owner_hash is None:
        return None
    # SHA-256: 64 hex chars
    if len(owner_hash) == 64 and all(c in "0123456789abcdef" for c in owner_hash.lower()):
        return datetime.utcnow() + timedelta(days=7)
    # UUID (32 hex or 36 with dashes) → guest
    return datetime.utcnow() + timedelta(hours=24)


# ---- POST /tasks ----
@router.post("/tasks", status_code=status.HTTP_201_CREATED)
async def create_task(body: TaskCreate, db: SessionDep) -> dict[str, uuid.UUID]:
    """创建任务并立即入队。先校验 handler 存在（可抛 404）。"""
    # 校验：tool_registry.get 不存在则抛出 HTTPException(404)
    try:
        tool_registry.get(body.task_type)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=404, detail=str(exc)) from exc

    task = Task(
        id=uuid.uuid4(),
        task_type=body.task_type,
        params=body.params or {},
        status="pending",
        progress=0,
        owner_hash=body.owner_hash,
        expires_at=_compute_expires_at(body.owner_hash),
        created_at=datetime.utcnow(),
    )
    db.add(task)
    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"写入任务失败: {exc}") from exc
    db.refresh(task)

    enqueue_task(task.id, task.task_type, task.params)

    # SSE: created
    try:
        await TASK_EVENTS.put(
            {
                "event": "created",
                "task_id": str(task.id),
                "task": {
                    "id": str(task.id),
                    "task_type": task.task_type,
                    "status": task.status,
                    "created_at": task.created_at.isoformat() if task.created_at else None,
                },
            }
        )
    except Exception:  # noqa: BLE001
        pass

    return {"id": task.id}


# ---- GET /tasks ----
@router.get("/tasks")
async def list_tasks(
    db: SessionDep,
    status_q: Annotated[str | None, Query(alias="status")] = None,
    type_q: Annotated[str | None, Query(alias="type")] = None,
    owner_hash: Annotated[str | None, Query(alias="owner_hash")] = None,
    page: int = Query(1, ge=1),
    per_page: int = Query(20, ge=1, le=200),
) -> dict[str, Any]:
    """分页列出任务。若提供 owner_hash 则只返回该用户的未过期任务。"""
    now = datetime.utcnow()
    stmt = select(Task)
    count_stmt = select(func.count()).select_from(Task)  # type: ignore[arg-type]

    if owner_hash is not None:
        stmt = stmt.where(Task.owner_hash == owner_hash)  # type: ignore[attr-defined]
        count_stmt = count_stmt.where(Task.owner_hash == owner_hash)  # type: ignore[attr-defined]
        # 只显示未过期的任务
        stmt = stmt.where(
            (Task.expires_at.is_(None)) | (Task.expires_at > now)  # type: ignore[attr-defined]
        )
        count_stmt = count_stmt.where(
            (Task.expires_at.is_(None)) | (Task.expires_at > now)  # type: ignore[attr-defined]
        )
    if status_q:
        stmt = stmt.where(Task.status == status_q)  # type: ignore[attr-defined]
        count_stmt = count_stmt.where(Task.status == status_q)  # type: ignore[attr-defined]
    if type_q:
        stmt = stmt.where(Task.task_type == type_q)  # type: ignore[attr-defined]
        count_stmt = count_stmt.where(Task.task_type == type_q)  # type: ignore[attr-defined]

    total: int = db.exec(count_stmt).one()
    pages: int = max(1, math.ceil(total / per_page))
    if page > pages:
        page = pages

    offset = (page - 1) * per_page
    stmt = stmt.order_by(Task.created_at.desc()).offset(offset).limit(per_page)  # type: ignore[attr-defined]
    rows = db.exec(stmt).all()

    items = [_task_to_out(t) for t in rows]
    return {"items": items, "total": total, "page": page, "pages": pages}


# ---- SSE GET /tasks/stream ----
_query_token_scheme = APIKeyQuery(name="token", auto_error=False)


async def _sse_copy_queue(
    request: Request,
) -> AsyncIterator[str]:
    """从全局 TASK_EVENTS 读取，使用本地副本队列。"""
    # 使用简单的 fan-out：每次连接建立一个本地队列，由后台协程把 TASK_EVENTS 广播给它
    local_q: "asyncio.Queue[dict[str, Any]]" = asyncio.Queue()

    async def fan_out() -> None:
        try:
            while True:
                evt = await TASK_EVENTS.get()
                await local_q.put(evt)
        except asyncio.CancelledError:
            pass

    fan_task = asyncio.create_task(fan_out())
    try:
        # 心跳，避免反向代理断连
        yield "event: hello\ndata: {\"hi\":true}\n\n"
        heartbeat_interval = 15.0
        while True:
            if await request.is_disconnected():
                return
            try:
                evt = await asyncio.wait_for(local_q.get(), timeout=heartbeat_interval)
            except asyncio.TimeoutError:
                yield ": ping\n\n"
                continue
            evt_name = str(evt.get("event", "progress"))
            data = json.dumps(evt, ensure_ascii=False, default=str)
            yield f"event: {evt_name}\ndata: {data}\n\n"
    finally:
        fan_task.cancel()
        try:
            await fan_task
        except asyncio.CancelledError:
            pass


@router.get("/tasks/stream")
async def sse_stream(request: Request) -> Any:
    """SSE 任务事件流：created / progress / started / finished / failed / cancelled。"""
    from fastapi.responses import StreamingResponse

    return StreamingResponse(
        _sse_copy_queue(request),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


# ---- GET /tasks/{id} ----
@router.get("/tasks/{id}", response_model=TaskOut)
async def get_task(id: uuid.UUID, db: SessionDep) -> TaskOut:
    t = db.get(Task, id)
    if t is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    return _task_to_out(t)


# ---- DELETE /tasks/{id} ----
@router.delete("/tasks/{id}", status_code=status.HTTP_204_NO_CONTENT)
async def cancel_task(id: uuid.UUID, db: SessionDep) -> Response:
    """取消任务：标记 cancelled；若在运行则尝试 asyncio cancel。"""
    t = db.get(Task, id)
    if t is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    if t.status in ("success", "failed", "cancelled"):
        return Response(status_code=status.HTTP_204_NO_CONTENT)

    # 尝试取消正在运行的 asyncio.Task
    if t.status == "running":
        worker_pool.cancel(id)

    t.status = "cancelled"
    t.finished_at = datetime.utcnow()
    t.error = "任务被用户取消"
    db.add(t)
    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    try:
        db.refresh(t)
        await TASK_EVENTS.put(
            {
                "event": "cancelled",
                "task_id": str(id),
                "task": {
                    "id": str(t.id),
                    "status": t.status,
                    "finished_at": t.finished_at.isoformat() if t.finished_at else None,
                },
            }
        )
    except Exception:  # noqa: BLE001
        pass

    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- 批量操作：重试 / 删除 ----
class BatchIdsBody(BaseModel):
    """批量操作的任务 ID 列表。"""

    ids: list[uuid.UUID] = []


@router.post("/tasks/batch/retry")
async def batch_retry(body: BatchIdsBody, db: SessionDep) -> dict[str, Any]:
    """批量重试失败 / 已取消的任务，返回成功与失败明细。"""
    if not body.ids:
        raise HTTPException(status_code=400, detail="未选择任务")
    if len(body.ids) > 200:
        raise HTTPException(status_code=400, detail="单次最多操作 200 个任务")

    ok: list[str] = []
    failed: list[dict[str, str]] = []
    rows = db.exec(select(Task).where(Task.id.in_(body.ids))).all()  # type: ignore[attr-defined]
    by_id = {t.id: t for t in rows}

    for task_id in body.ids:
        t = by_id.get(task_id)
        if t is None:
            failed.append({"id": str(task_id), "error": "任务不存在"})
            continue
        if t.status not in ("failed", "cancelled"):
            failed.append({"id": str(task_id), "error": f"状态 {t.status} 不支持重试"})
            continue
        t.status = "pending"
        t.progress = 0
        t.error = None
        t.result_path = None
        t.download_token = None
        t.started_at = None
        t.finished_at = None
        db.add(t)
        ok.append(str(task_id))

    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"批量重试失败: {exc}") from exc

    for task_id in ok:
        t = by_id[uuid.UUID(task_id)]
        enqueue_task(t.id, t.task_type, t.params or {})

    return {"retried": len(ok), "ok": ok, "failed": failed}


@router.post("/tasks/batch/delete")
async def batch_delete(body: BatchIdsBody, db: SessionDep) -> dict[str, Any]:
    """批量删除：进行中的任务先取消，已结束的任务直接移除记录。"""
    if not body.ids:
        raise HTTPException(status_code=400, detail="未选择任务")
    if len(body.ids) > 200:
        raise HTTPException(status_code=400, detail="单次最多操作 200 个任务")

    rows = db.exec(select(Task).where(Task.id.in_(body.ids))).all()  # type: ignore[attr-defined]
    by_id = {t.id: t for t in rows}
    deleted: list[str] = []
    failed: list[dict[str, str]] = []

    for task_id in body.ids:
        t = by_id.get(task_id)
        if t is None:
            failed.append({"id": str(task_id), "error": "任务不存在"})
            continue
        if t.status in ("pending", "running"):
            if t.status == "running":
                worker_pool.cancel(t.id)
            t.status = "cancelled"
            t.finished_at = datetime.utcnow()
            t.error = "任务已被批量取消"
            db.add(t)
            deleted.append(str(task_id))
            continue
        db.delete(t)  # type: ignore[attr-defined]
        deleted.append(str(task_id))

    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"批量删除失败: {exc}") from exc

    return {"deleted": len(deleted), "ok": deleted, "failed": failed}


# ---- POST /tasks/{id}/retry ----
@router.post("/tasks/{id}/retry", status_code=status.HTTP_201_CREATED)
async def retry_task(id: uuid.UUID, db: SessionDep) -> dict[str, uuid.UUID]:
    """重试：把原任务重置为 pending 重新入队，返回原 id。"""
    t = db.get(Task, id)
    if t is None:
        raise HTTPException(status_code=404, detail="任务不存在")

    t.status = "pending"
    t.progress = 0
    t.error = None
    t.result_path = None
    t.download_token = None
    t.started_at = None
    t.finished_at = None
    db.add(t)
    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=str(exc)) from exc

    enqueue_task(t.id, t.task_type, t.params or {})
    return {"id": t.id}


# ---- GET /tasks/{id}/result/stream ----
@router.get("/tasks/{id}/result/stream")
async def stream_task_result(id: uuid.UUID, db: SessionDep) -> FileResponse:
    """流式下载结果。若有多文件 zip 则直接返回。"""
    t = db.get(Task, id)
    if t is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if t.status != "success":
        raise HTTPException(status_code=409, detail=f"任务状态 {t.status}，不可下载")
    if not t.result_path:
        raise HTTPException(status_code=404, detail="任务无结果文件")

    # 必须带有 download_token 查询参数（作为一次性授权）
    # 这里为与 GET /downloads/{token} 对齐，允许通过 token 下载：
    token = t.download_token
    if not token:
        raise HTTPException(status_code=403, detail="缺少下载授权")

    # 验证 token 有效性（不过期、未使用）
    dt = resolve_download_token(token)
    if dt is None:
        raise HTTPException(status_code=403, detail="下载 token 无效")
    if dt.used:
        raise HTTPException(status_code=403, detail="下载 token 已被使用")
    if datetime.utcnow() > dt.expires_at:
        raise HTTPException(status_code=403, detail="下载 token 已过期")

    # 路径穿越检查：必须在 OUTPUT_DIR 下（normcase 处理 Windows 盘符大小写）
    real_path = os.path.normcase(os.path.abspath(t.result_path))
    output_root = os.path.normcase(os.path.abspath(settings.OUTPUT_DIR))
    if os.path.commonprefix([real_path, output_root]) != output_root:
        raise HTTPException(status_code=403, detail="结果路径不在授权目录下")

    if not os.path.isfile(real_path):
        raise HTTPException(status_code=404, detail="结果文件不存在")

    # 标记 token 为已使用（一次性）
    mark_download_token_used(token)

    filename = os.path.basename(real_path)
    return FileResponse(
        path=real_path,
        filename=filename,
        media_type="application/octet-stream",
    )


# ---- GET /downloads/{token} ----
@router.get("/downloads/{token}")
async def download_by_token(token: str, db: SessionDep) -> FileResponse:
    """通过一次性下载 token 获取文件。路径穿越检查。"""
    dt = resolve_download_token(token)
    if dt is None:
        raise HTTPException(status_code=403, detail="下载 token 无效")
    if dt.used:
        raise HTTPException(status_code=403, detail="下载 token 已被使用")
    if datetime.utcnow() > dt.expires_at:
        raise HTTPException(status_code=403, detail="下载 token 已过期")

    real_path = os.path.normcase(os.path.abspath(dt.path))
    output_root = os.path.normcase(os.path.abspath(settings.OUTPUT_DIR))
    upload_root = os.path.normcase(os.path.abspath(settings.UPLOAD_DIR))
    # 允许在 OUTPUT_DIR 或 UPLOAD_DIR 内（normcase 处理 Windows 盘符大小写）
    if os.path.commonprefix([real_path, output_root]) != output_root and \
       os.path.commonprefix([real_path, upload_root]) != upload_root:
        raise HTTPException(status_code=403, detail="文件路径不在授权目录下")

    if not os.path.isfile(real_path):
        raise HTTPException(status_code=404, detail="文件不存在")

    mark_download_token_used(token)

    filename = os.path.basename(real_path)
    return FileResponse(
        path=real_path,
        filename=filename,
        media_type="application/octet-stream",
    )

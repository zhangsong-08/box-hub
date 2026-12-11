from __future__ import annotations

import os
import secrets
import uuid
from datetime import datetime, timedelta
from typing import Any

from fastapi import APIRouter, HTTPException, Query, status
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlmodel import select

from app.config import settings
from app.db import SessionDep
from app.models import ShareLink, Task
from app.routers.auth import _hash_password, _verify_password


router = APIRouter(prefix="/api", tags=["shares"])

PASSCODE_REQUIRED = "该分享需要提取码"


class ShareCreateBody(BaseModel):
    """创建分享链接的请求体。"""

    expires_hours: int = Field(default=24, ge=1, le=168)
    passcode: str | None = Field(default=None, max_length=16)
    owner_hash: str | None = None


class ShareDownloadBody(BaseModel):
    """提取文件时提交的提取码（可选）。"""

    passcode: str | None = None


def _share_meta(share: ShareLink, task: Task | None) -> dict[str, Any]:
    filename = os.path.basename(task.result_path) if (task and task.result_path) else None
    size = 0
    if task and task.result_path and os.path.isfile(task.result_path):
        try:
            size = os.path.getsize(task.result_path)
        except OSError:
            size = 0
    return {
        "token": share.token,
        "task_id": str(share.task_id),
        "task_type": task.task_type if task else None,
        "filename": filename,
        "size": size,
        "has_passcode": bool(share.passcode_hash),
        "downloads": share.downloads,
        "created_at": share.created_at.isoformat() if share.created_at else None,
        "expires_at": share.expires_at.isoformat() if share.expires_at else None,
    }


def _validate_passcode(passcode: str | None) -> str | None:
    if passcode is None:
        return None
    p = passcode.strip()
    if not p:
        return None
    if not (4 <= len(p) <= 16) or not p.isalnum():
        raise HTTPException(status_code=400, detail="提取码需为 4-16 位字母或数字")
    return p


def _load_valid_share(db: SessionDep, token: str) -> ShareLink:
    share = db.exec(select(ShareLink).where(ShareLink.token == token)).first()
    if share is None or share.revoked:
        raise HTTPException(status_code=404, detail="分享链接不存在或已失效")
    if share.expires_at <= datetime.utcnow():
        raise HTTPException(status_code=410, detail="分享链接已过期")
    return share


def _safe_result_path(task: Task) -> str:
    if not task.result_path:
        raise HTTPException(status_code=404, detail="任务无结果文件")
    real_path = os.path.normcase(os.path.abspath(task.result_path))
    output_root = os.path.normcase(os.path.abspath(settings.OUTPUT_DIR))
    if os.path.commonprefix([real_path, output_root]) != output_root:
        raise HTTPException(status_code=403, detail="结果路径不在授权目录下")
    if not os.path.isfile(real_path):
        raise HTTPException(status_code=404, detail="结果文件不存在")
    return real_path


@router.post("/tasks/{task_id}/share", status_code=status.HTTP_201_CREATED)
async def create_share(
    task_id: uuid.UUID,
    body: ShareCreateBody,
    db: SessionDep,
) -> dict[str, Any]:
    """把成功任务的结果文件生成公开分享链接（可设过期时间与提取码）。"""
    task = db.get(Task, task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="任务不存在")
    if task.status != "success":
        raise HTTPException(status_code=409, detail="仅成功任务可分享")
    if task.owner_hash and body.owner_hash and task.owner_hash != body.owner_hash:
        raise HTTPException(status_code=403, detail="只能分享自己名下的任务")

    _safe_result_path(task)
    passcode = _validate_passcode(body.passcode)

    # 同一任务复用一个有效分享，避免重复创建
    existing = db.exec(
        select(ShareLink).where(
            ShareLink.task_id == task.id,
            ShareLink.revoked == False,  # noqa: E712
            ShareLink.expires_at > datetime.utcnow(),
        )
    ).first()
    if existing is not None:
        return {
            **_share_meta(existing, task),
            "url_path": f"/s/{existing.token}",
        }

    share = ShareLink(
        token=secrets.token_hex(8),
        task_id=task.id,
        owner_hash=task.owner_hash,
        passcode_hash=_hash_password(passcode) if passcode else None,
        expires_at=datetime.utcnow() + timedelta(hours=body.expires_hours),
        created_at=datetime.utcnow(),
    )
    db.add(share)
    try:
        db.commit()
        db.refresh(share)
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"创建分享失败: {exc}") from exc

    return {**_share_meta(share, task), "url_path": f"/s/{share.token}"}


@router.get("/shares/{token}")
async def get_share(token: str, db: SessionDep) -> dict[str, Any]:
    """公开获取分享元信息（不返回文件内容）。"""
    share = _load_valid_share(db, token)
    task = db.get(Task, share.task_id)
    return _share_meta(share, task)


@router.post("/shares/{token}/download")
async def download_share(
    token: str,
    body: ShareDownloadBody,
    db: SessionDep,
) -> FileResponse:
    """校验提取码后下载分享文件。"""
    share = _load_valid_share(db, token)
    if share.passcode_hash:
        submitted = (body.passcode or "").strip()
        if not submitted or not _verify_password(submitted, share.passcode_hash):
            raise HTTPException(status_code=401, detail=PASSCODE_REQUIRED)

    task = db.get(Task, share.task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="分享的任务已不存在")
    real_path = _safe_result_path(task)

    share.downloads += 1
    db.add(share)
    try:
        db.commit()
    except Exception:  # noqa: BLE001
        db.rollback()

    return FileResponse(
        path=real_path,
        filename=os.path.basename(real_path),
        media_type="application/octet-stream",
    )


@router.delete("/shares/{token}", status_code=status.HTTP_204_NO_CONTENT, response_model=None)
async def revoke_share(
    token: str,
    db: SessionDep,
    owner_hash: str | None = Query(default=None),
) -> None:
    """撤销分享链接（需提供创建者 owner_hash）。"""
    share = db.exec(select(ShareLink).where(ShareLink.token == token)).first()
    if share is None:
        raise HTTPException(status_code=404, detail="分享链接不存在")
    if share.owner_hash and owner_hash and share.owner_hash != owner_hash:
        raise HTTPException(status_code=403, detail="只能撤销自己创建的分享")

    share.revoked = True
    db.add(share)
    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        raise HTTPException(status_code=500, detail=f"撤销失败: {exc}") from exc

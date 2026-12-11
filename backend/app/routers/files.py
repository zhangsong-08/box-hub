from __future__ import annotations

import os
import shutil
import uuid
from datetime import datetime
from typing import Any

import aiofiles
from fastapi import APIRouter, File, Form, HTTPException, UploadFile, status
from sqlmodel import Session, select

from app.config import settings
from app.db import SessionDep
from app.logging_config import log
from app.models import Setting


router = APIRouter(prefix="/api", tags=["files"])

# 上传默认 1GB 上限
DEFAULT_MAX_UPLOAD_BYTES = 1024 * 1024 * 1024
_CHUNK_SIZE = 8192

# 可执行扩展名黑名单
_BLOCKED_EXTS: set[str] = {
    ".exe", ".bat", ".ps1", ".sh", ".cmd",
    ".msi", ".com", ".pif", ".scr", ".vbs", ".js",
    ".jar", ".wsf", ".cpl", ".hta",
}


def _read_max_upload_bytes(db: Session) -> int:
    """从 Setting 表读取 MAX_UPLOAD_BYTES，不存在则返回默认值。"""
    rec = db.get(Setting, "MAX_UPLOAD_BYTES")
    if rec is not None and rec.value:
        try:
            return max(1, int(rec.value))
        except ValueError:
            pass
    return DEFAULT_MAX_UPLOAD_BYTES


def _sanitize_filename(raw: str | None) -> str:
    """使用 basename 收敛，拒绝空/路径穿越符/可执行扩展名。"""
    if not raw:
        raise HTTPException(status_code=400, detail="文件名为空")
    # 路径穿越收敛
    name = os.path.basename(raw.strip())
    if not name or name in (".", ".."):
        raise HTTPException(status_code=400, detail="非法文件名")
    # 显式拒绝包含 ../ 的模式
    if ".." in raw or "/" in raw or "\\" in raw:
        # 如果 basename 前后一致，则 raw 中含有的 .. 实际未穿越
        if os.path.basename(raw) != name:
            raise HTTPException(status_code=400, detail="文件名包含非法路径片段")
    # 扩展名黑名单
    ext = os.path.splitext(name)[1].lower()
    if ext in _BLOCKED_EXTS:
        raise HTTPException(
            status_code=400,
            detail=f"禁止上传可执行文件类型: {ext}",
        )
    return name


# ---- upload metadata storage (MVP: Setting 表，简化实现) ----
def _save_upload_meta(
    db: Session,
    save_id: str,
    original_name: str,
    size: int,
    saved_relative: str,
) -> None:
    """写 Setting 表：key=upload_meta:{save_id}"""
    payload: dict[str, Any] = {
        "id": save_id,
        "original_name": original_name,
        "size": size,
        "saved_path": saved_relative,
        "created_at": datetime.utcnow().isoformat(),
    }
    import json

    rec = Setting(key=f"upload_meta:{save_id}", value=json.dumps(payload))
    db.merge(rec)
    try:
        db.commit()
    except Exception as exc:  # noqa: BLE001
        db.rollback()
        log("ERROR", f"写入上传元数据失败: {exc}")


def _get_upload_meta(db: Session, save_id: str) -> dict[str, Any] | None:
    rec = db.get(Setting, f"upload_meta:{save_id}")
    if rec is None:
        return None
    try:
        import json

        return json.loads(rec.value)
    except Exception:  # noqa: BLE001
        return None


# ---- POST /uploads ----
@router.post("/uploads", status_code=status.HTTP_201_CREATED)
async def create_upload(
    db: SessionDep,
    file: UploadFile = File(...),
    note: str | None = Form(default=None),  # noqa: ARG001
) -> dict[str, Any]:
    """上传文件：8K 分块写入，basename 收敛安全检查。"""
    original_name = _sanitize_filename(file.filename)

    max_bytes = _read_max_upload_bytes(db)  # type: ignore[arg-type]

    save_id = uuid.uuid4().hex
    save_dir = os.path.join(settings.UPLOAD_DIR, save_id)
    os.makedirs(save_dir, exist_ok=True)
    save_path_abs = os.path.join(save_dir, original_name)

    # 路径穿越二次检查（normcase 处理 Windows 盘符大小写）
    upload_root = os.path.normcase(os.path.abspath(settings.UPLOAD_DIR))
    if os.path.commonprefix([os.path.normcase(os.path.abspath(save_path_abs)), upload_root]) != upload_root:
        raise HTTPException(status_code=400, detail="非法保存路径")

    written: int = 0
    try:
        async with aiofiles.open(save_path_abs, mode="wb") as f:
            while True:
                chunk = await file.read(_CHUNK_SIZE)
                if not chunk:
                    break
                written += len(chunk)
                if written > max_bytes:
                    # 删除半写文件
                    try:
                        await file.close()
                    except Exception:  # noqa: BLE001
                        pass
                    try:
                        os.remove(save_path_abs)
                    except OSError:
                        pass
                    raise HTTPException(
                        status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                        detail=f"文件超过上限 {max_bytes} bytes",
                    )
                await f.write(chunk)
    except HTTPException:
        raise
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(status_code=500, detail=f"写入文件失败: {exc}") from exc
    finally:
        try:
            await file.close()
        except Exception:  # noqa: BLE001
            pass

    # 生成相对 UPLOAD_DIR 的相对路径
    saved_rel = os.path.join(save_id, original_name).replace(os.sep, "/")
    _save_upload_meta(
        db,  # type: ignore[arg-type]
        save_id,
        original_name,
        written,
        saved_rel,
    )

    return {
        "id": save_id,
        "originalName": original_name,
        "size": written,
        "savedPath": saved_rel,
    }


# ---- GET /uploads/{id} ----
@router.get("/uploads/{id}")
async def get_upload_meta(id: str, db: SessionDep) -> dict[str, Any]:
    """只返回元数据，不下载。"""
    # 防止路径穿越到其他 Setting key
    if not id or ".." in id or "/" in id or "\\" in id or ":" in id:
        raise HTTPException(status_code=400, detail="非法上传 ID")

    meta = _get_upload_meta(db, id)  # type: ignore[arg-type]
    if meta is None:
        raise HTTPException(status_code=404, detail="上传记录不存在")
    return meta

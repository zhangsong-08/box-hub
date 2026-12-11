"""文件 TTL 自动清理器。

策略：
  - uploads/  上传的原始文件：T+3（3 天后删除）
  - outputs/  工具输出文件：
      视频类（mp4/mov/mkv/avi/webm/...）：T+2（2 天后删除）
      其他类（图片/音频/文档/压缩包...）：T+3
  - dl_token:*  下载令牌过期后删除 Setting 记录
  - upload_meta:*  对应文件目录已删除时清理残留元数据
  - data/tmp/   临时目录全量清理
"""
from __future__ import annotations

import asyncio
import json
import os
import shutil
import time
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from sqlmodel import Session, select

from app.config import settings
from app.db import engine
from app.logging_config import log
from app.models import Setting, Task

# ---- 配置 ----
_UPLOAD_TTL_DAYS = 3        # 上传文件保留 3 天
_OUTPUT_NORMAL_TTL_DAYS = 3 # 普通输出文件保留 3 天
_OUTPUT_VIDEO_TTL_DAYS = 2  # 视频输出文件保留 2 天
_CLEAN_INTERVAL_SECONDS = 12 * 60 * 60  # 每 12 小时执行一次

_VIDEO_EXTS: set[str] = {
    ".mp4", ".mov", ".mkv", ".avi", ".webm", ".flv",
    ".wmv", ".m4v", ".mpg", ".mpeg", ".ts", ".3gp", ".vob",
}


def _is_video(name: str) -> bool:
    return Path(name).suffix.lower() in _VIDEO_EXTS


def _clean_uploads(now_ts: float) -> tuple[int, int]:
    """清理 uploads/ 过期目录，返回 (删除目录数, 删除元记录数)。"""
    upload_dir = Path(settings.UPLOAD_DIR)
    if not upload_dir.exists():
        return 0, 0

    cutoff = now_ts - _UPLOAD_TTL_DAYS * 86400
    deleted_dirs = 0
    deleted_metas = 0
    save_ids_to_clean: list[str] = []

    for entry in upload_dir.iterdir():
        if not entry.is_dir():
            continue
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue
        if mtime < cutoff:
            try:
                shutil.rmtree(entry, ignore_errors=True)
                deleted_dirs += 1
                save_ids_to_clean.append(entry.name)
            except Exception as exc:  # noqa: BLE001
                log("WARN", f"清理 uploads/{entry.name} 失败: {exc}")

    # 同步删除 Setting 表中的 upload_meta 记录
    if save_ids_to_clean:
        with Session(engine) as session:
            for sid in save_ids_to_clean:
                key = f"upload_meta:{sid}"
                rec = session.get(Setting, key)
                if rec is not None:
                    session.delete(rec)
                    deleted_metas += 1
            try:
                session.commit()
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                log("ERROR", f"清理 upload_meta 记录失败: {exc}")

    return deleted_dirs, deleted_metas


def _clean_outputs(now_ts: float) -> tuple[int, int]:
    """清理 outputs/ 过期文件，返回 (删除普通文件数, 删除视频文件数)。"""
    output_dir = Path(settings.OUTPUT_DIR)
    if not output_dir.exists():
        return 0, 0

    normal_cutoff = now_ts - _OUTPUT_NORMAL_TTL_DAYS * 86400
    video_cutoff = now_ts - _OUTPUT_VIDEO_TTL_DAYS * 86400
    deleted_normal = 0
    deleted_video = 0

    for entry in output_dir.iterdir():
        if entry.is_dir():
            # outputs 下不应有子目录，但容错处理
            try:
                mtime = entry.stat().st_mtime
            except OSError:
                continue
            if mtime < normal_cutoff:
                shutil.rmtree(entry, ignore_errors=True)
                deleted_normal += 1
            continue
        if not entry.is_file():
            continue
        try:
            mtime = entry.stat().st_mtime
        except OSError:
            continue

        if _is_video(entry.name):
            if mtime < video_cutoff:
                try:
                    entry.unlink()
                    deleted_video += 1
                except OSError as exc:
                    log("WARN", f"清理 outputs/{entry.name} 失败: {exc}")
        else:
            if mtime < normal_cutoff:
                try:
                    entry.unlink()
                    deleted_normal += 1
                except OSError as exc:
                    log("WARN", f"清理 outputs/{entry.name} 失败: {exc}")

    return deleted_normal, deleted_video


def _clean_tokens() -> int:
    """清理已过期的 dl_token 记录，返回删除条数。"""
    now = datetime.utcnow()
    deleted = 0
    with Session(engine) as session:
        stmt = select(Setting).where(Setting.key.like("dl_token:%"))
        tokens = session.exec(stmt).all()
        for rec in tokens:
            try:
                payload: dict[str, Any] = json.loads(rec.value)
                expires_str = payload.get("expires_at")
                if not expires_str:
                    continue
                expires_at = datetime.fromisoformat(expires_str)
                if expires_at < now:
                    session.delete(rec)
                    deleted += 1
            except Exception:  # noqa: BLE001
                # 解析失败也删除（脏数据）
                session.delete(rec)
                deleted += 1
        if deleted > 0:
            try:
                session.commit()
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                log("ERROR", f"清理 dl_token 记录失败: {exc}")
                return 0
    return deleted


def _clean_expired_tasks() -> int:
    """清理已过期的任务记录（expires_at < now），返回删除条数。"""
    now = datetime.utcnow()
    deleted = 0
    with Session(engine) as session:
        stmt = select(Task).where(Task.expires_at.is_not(None), Task.expires_at < now)
        expired = session.exec(stmt).all()
        for t in expired:
            session.delete(t)
            deleted += 1
        if deleted > 0:
            try:
                session.commit()
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                log("ERROR", f"清理过期任务失败: {exc}")
                return 0
    return deleted


def _clean_tmp() -> int:
    """清理 data/tmp/ 目录，返回删除条数。"""
    tmp_dir = Path(settings.DATA_DIR) / "tmp"
    if not tmp_dir.exists():
        return 0
    count = 0
    for entry in tmp_dir.iterdir():
        try:
            if entry.is_dir():
                shutil.rmtree(entry, ignore_errors=True)
            else:
                entry.unlink()
            count += 1
        except OSError:
            pass
    return count


def _clean_orphan_upload_metas() -> int:
    """清理 upload_meta 记录中对应的文件目录已不存在的残留元数据。"""
    upload_dir = Path(settings.UPLOAD_DIR)
    deleted = 0
    with Session(engine) as session:
        stmt = select(Setting).where(Setting.key.like("upload_meta:%"))
        metas = session.exec(stmt).all()
        for rec in metas:
            try:
                payload: dict[str, Any] = json.loads(rec.value)
                save_id = payload.get("id", "")
                if not save_id:
                    continue
                target_dir = upload_dir / save_id
                if not target_dir.exists():
                    session.delete(rec)
                    deleted += 1
            except Exception:  # noqa: BLE001
                pass
        if deleted > 0:
            try:
                session.commit()
            except Exception as exc:  # noqa: BLE001
                session.rollback()
                log("ERROR", f"清理孤儿 upload_meta 失败: {exc}")
                return 0
    return deleted


async def run_clean_once() -> None:
    """执行一次完整清理。"""
    now_ts = time.time()
    log("INFO", "[TTL清理] 开始执行…")

    # 文件清理放在线程中避免阻塞事件循环
    d_dirs, d_metas = await asyncio.to_thread(_clean_uploads, now_ts)
    d_normal, d_video = await asyncio.to_thread(_clean_outputs, now_ts)
    d_tmp = await asyncio.to_thread(_clean_tmp)
    d_tokens = await asyncio.to_thread(_clean_tokens)
    d_orphan = await asyncio.to_thread(_clean_orphan_upload_metas)
    d_tasks = await asyncio.to_thread(_clean_expired_tasks)

    log(
        "INFO",
        f"[TTL清理] 完成: uploads 删除 {d_dirs} 目录/{d_metas} 元记录, "
        f"outputs 删除 {d_normal} 普通/{d_video} 视频, "
        f"tmp 清理 {d_tmp} 项, "
        f"dl_token 删除 {d_tokens} 条, "
        f"孤儿 upload_meta 删除 {d_orphan} 条, "
        f"过期任务删除 {d_tasks} 条",
    )


async def start_ttl_cleaner() -> asyncio.Task[None]:
    """启动后台 TTL 清理循环：启动时立即执行一次，之后每 12 小时一次。"""

    async def _loop() -> None:
        # 启动时先等 5 秒让服务初始化完成
        await asyncio.sleep(5)
        while True:
            try:
                await run_clean_once()
            except Exception as exc:  # noqa: BLE001
                log("ERROR", f"[TTL清理] 异常: {exc}")
            await asyncio.sleep(_CLEAN_INTERVAL_SECONDS)

    return asyncio.create_task(_loop())

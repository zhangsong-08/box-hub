from __future__ import annotations

import json
import uuid
from abc import ABC, abstractmethod
from collections.abc import Callable, Awaitable
from pathlib import Path
from typing import NamedTuple, Optional, TYPE_CHECKING

from fastapi import HTTPException

if TYPE_CHECKING:
    from sqlmodel import Session


class TaskContext(NamedTuple):
    """任务执行上下文，传给 ToolHandler.run。"""

    task_id: uuid.UUID
    uploads_dir: str
    outputs_dir: str
    db_session: "Session"
    emit_progress: Callable[[int, Optional[str], Optional[str]], Awaitable[None]]


def resolve_upload_path(ctx: TaskContext, file_id: str) -> Optional[Path]:
    """从 Setting 表查询 upload_meta:{file_id}，解析真实绝对文件路径。

    结构：UPLOAD_DIR / {save_id} / {original_name}
    返回 None 表示无此上传记录或路径非法。
    """
    if not file_id:
        return None
    try:
        from app.models import Setting
    except Exception:  # noqa: BLE001
        return None
    rec = ctx.db_session.get(Setting, f"upload_meta:{file_id}")
    if rec is None or not rec.value:
        return None
    try:
        data = json.loads(rec.value)
    except Exception:  # noqa: BLE001
        return None
    saved_rel: Optional[str] = data.get("saved_path")
    if not saved_rel:
        return None
    # 拒绝路径穿越片段与绝对路径
    if ".." in saved_rel or saved_rel.startswith("/") or saved_rel.startswith("\\"):
        return None
    # 使用 basename 级别的双重安全收敛
    parts = [p for p in saved_rel.replace("\\", "/").split("/") if p and p not in (".", "..")]
    if len(parts) < 2:
        # 期望 {save_id}/{original_name}，至少两层
        return None
    uploads_root = Path(ctx.uploads_dir).resolve()
    target = uploads_root.joinpath(*parts).resolve()
    # 路径穿越二次校验：target 必须在 uploads_root 下
    try:
        target.relative_to(uploads_root)
    except ValueError:
        return None
    return target


def resolve_upload_path_or_error(ctx: TaskContext, file_id: str) -> tuple[Optional[Path], Optional[str]]:
    """返回 (路径, 错误信息)；错误信息供 handler 直接作为 ToolRunResult.error_message。"""
    if not file_id:
        return None, "上传文件 ID 为空"
    p = resolve_upload_path(ctx, file_id)
    if p is None:
        return None, f"上传记录不存在: {file_id}（请重新上传）"
    if not p.is_file():
        return None, f"上传文件不存在于磁盘: {file_id}（文件可能已被清理，请重新上传）"
    return p, None


class ToolRunResult(NamedTuple):
    """工具执行结果。"""

    ok: bool
    result_path: Optional[str] = None
    result_json: Optional[dict] = None
    error_message: Optional[str] = None


class ToolHandler(ABC):
    """工具处理器基类。所有注册工具应继承此类并实现 run()。"""

    handler_id: str
    category: str
    title: str
    description: str
    scope: Optional[str] = None
    is_real: bool = True
    engine_required: Optional[str] = None

    @abstractmethod
    async def run(self, params: dict, ctx: TaskContext) -> ToolRunResult:
        """执行工具逻辑，返回结构化 ToolRunResult。"""
        raise NotImplementedError


class ToolRegistry:
    """工具处理器注册中心（单例）。"""

    _instance: Optional["ToolRegistry"] = None
    _handlers: dict[str, ToolHandler]

    def __new__(cls) -> "ToolRegistry":
        if cls._instance is None:
            cls._instance = super().__new__(cls)
            cls._instance._handlers = {}
        return cls._instance

    def register(self, handler: Optional[ToolHandler] = None, /):
        """注册一个工具处理器，支持直接调用或作为装饰器。

        用法：
            tool_registry.register(instance)
            或
            @tool_registry.register
            class Foo(ToolHandler): ...
            或
            @tool_registry.register()
            class Bar(ToolHandler): ...
        """
        if handler is not None and isinstance(handler, ToolHandler):
            self._do_register(handler)
            return handler

        # decorator 用法：register() 或 register (不带括号)
        def decorator(obj: ToolHandler | type[ToolHandler]) -> ToolHandler:
            if isinstance(obj, type):
                instance = obj()
            else:
                instance = obj
            self._do_register(instance)
            return instance

        return decorator

    def _do_register(self, handler: ToolHandler) -> None:
        if not getattr(handler, "handler_id", ""):
            raise ValueError("handler_id cannot be empty")
        self._handlers[handler.handler_id] = handler

    def list_all(self) -> list[ToolHandler]:
        """返回所有已注册的工具处理器列表。"""
        return list(self._handlers.values())

    def get(self, handler_id: str) -> ToolHandler:
        """根据 handler_id 获取工具处理器，不存在则抛出 HTTPException(404)。"""
        h = self._handlers.get(handler_id)
        if h is None:
            raise HTTPException(
                status_code=404,
                detail=f"Tool handler '{handler_id}' not found",
            )
        return h


tool_registry: ToolRegistry = ToolRegistry()

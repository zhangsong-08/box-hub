from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from app.engines import GLOBAL_CAPS, EngineAvailability, probe_engines
from app.schemas import ToolRegister
from app.tools.registry import tool_registry


router = APIRouter(prefix="/api/tools", tags=["tools"])


def _handler_to_meta(h: Any) -> ToolRegister:
    return ToolRegister(
        id=h.handler_id,
        category=h.category,
        title=h.title,
        description=h.description,
        scope=getattr(h, "scope", None),
        is_real=bool(getattr(h, "is_real", True)),
        engine_required=getattr(h, "engine_required", None),
    )


@router.get("", response_model=list[ToolRegister])
async def list_tools_root() -> list[ToolRegister]:
    """根路径：返回所有已注册工具的元信息（兼容前端首页调用）。"""
    return [_handler_to_meta(h) for h in tool_registry.list_all()]


@router.get("/capabilities")
async def get_capabilities() -> dict[str, Any]:
    """返回引擎可用性 + 已注册工具列表。"""
    engines: dict[str, EngineAvailability] = GLOBAL_CAPS or (await probe_engines())
    tools: list[ToolRegister] = [_handler_to_meta(h) for h in tool_registry.list_all()]
    return {"engines": engines, "tools": tools}


@router.get("/list", response_model=list[ToolRegister])
async def list_tools() -> list[ToolRegister]:
    """返回所有已注册工具的元信息。"""
    return [_handler_to_meta(h) for h in tool_registry.list_all()]


@router.get("/{handler_id}")
async def get_tool(handler_id: str) -> dict[str, Any]:
    """返回单个工具元信息 + enabled 状态（若有 engine_required 则检查引擎）。"""
    h = tool_registry.get(handler_id)
    meta = _handler_to_meta(h)

    enabled: bool = True
    reason: str | None = None

    engine_required = getattr(h, "engine_required", None)
    if engine_required:
        engines = GLOBAL_CAPS or (await probe_engines())
        eng = engines.get(engine_required)
        if eng is None:
            enabled = False
            reason = f"引擎 {engine_required} 信息缺失"
        elif not eng.get("available", False):
            enabled = False
            reason = eng.get("reason") or f"引擎 {engine_required} 不可用"

    return {"meta": meta, "enabled": enabled, "reason": reason}

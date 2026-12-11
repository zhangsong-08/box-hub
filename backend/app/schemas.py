from __future__ import annotations

import uuid
from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel


class SystemStats(BaseModel):
    """系统运行状态。"""

    service_status: str
    disk_total: int
    disk_used: int
    disk_free: int
    memory_total: int
    memory_used: int
    memory_percent: float
    cpu_percent: float
    load_1min: float


class Capability(BaseModel):
    """单个工具/引擎能力描述。"""

    name: str
    available: bool
    reason: Optional[str] = None


class EngineInfo(BaseModel):
    """可用外部引擎信息。"""

    ffmpeg: Capability
    libreoffice: Capability
    imagemagick: Capability
    zip: Capability
    tar: Capability
    pypdf: Capability


class ToolRegister(BaseModel):
    """注册工具的元信息。"""

    id: str
    category: str
    title: str
    description: str
    scope: Optional[str] = None
    is_real: bool
    engine_required: Optional[str] = None


class TaskCreate(BaseModel):
    """创建任务请求体。"""

    task_type: str
    params: dict
    owner_hash: Optional[str] = None


TaskStatus = Literal["pending", "running", "success", "failed", "cancelled"]


class TaskOut(BaseModel):
    """任务信息响应体。"""

    id: uuid.UUID
    task_type: str
    params: dict
    status: TaskStatus
    progress: int
    speed: Optional[str] = None
    error: Optional[str] = None
    output: Optional[dict] = None
    result_path: Optional[str] = None
    download_token: Optional[str] = None
    owner_hash: Optional[str] = None
    created_at: datetime
    started_at: Optional[datetime] = None
    finished_at: Optional[datetime] = None


class Message(BaseModel):
    """通用消息结构。"""

    level: str
    title: str
    content: str
    time: str
    link: Optional[str] = None


class SettingIn(BaseModel):
    """写入设置请求体。"""

    key: str
    value: str

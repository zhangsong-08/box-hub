import uuid
from datetime import datetime
from typing import Optional

from sqlmodel import Field, JSON, Column, SQLModel


# 类型别名仅供类型检查参考，SQLModel 列必须用 str（Literal 在 Py3.14 下不兼容）
TaskStatus = str  # "pending" | "running" | "success" | "failed" | "cancelled"
LogLevel = str    # "INFO" | "WARN" | "ERROR"


class Task(SQLModel, table=True):
    """任务记录表。"""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    task_type: str = Field(max_length=64, index=True)
    params: dict = Field(sa_column=Column(JSON, nullable=False), default={})
    status: TaskStatus = Field(default="pending", index=True)
    progress: int = Field(default=0, ge=0, le=100)
    speed: Optional[str] = Field(default=None, max_length=64)
    error: Optional[str] = Field(default=None)
    output: Optional[dict] = Field(sa_column=Column(JSON, nullable=True), default=None)
    result_path: Optional[str] = Field(default=None)
    download_token: Optional[str] = Field(default=None, max_length=64)
    owner_hash: Optional[str] = Field(default=None, max_length=64, index=True)
    expires_at: Optional[datetime] = Field(default=None, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    started_at: Optional[datetime] = Field(default=None)
    finished_at: Optional[datetime] = Field(default=None)


class User(SQLModel, table=True):
    """注册用户表（任务身份账户）。"""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    username: str = Field(max_length=12, unique=True, index=True)
    password_hash: str = Field(max_length=256)
    # 注册后随机生成的 11 位密钥，可用于字符串登录
    access_key: str = Field(max_length=11, unique=True, index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)


class DownloadToken(SQLModel, table=True):
    """下载凭证表。"""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    path: str = Field(max_length=512)
    expires_at: datetime = Field(index=True)
    used: bool = Field(default=False)


class Setting(SQLModel, table=True):
    """系统设置键值表。"""

    key: str = Field(primary_key=True, max_length=128)
    value: str = Field(default="")


class ShareLink(SQLModel, table=True):
    """文件分享链接：带过期时间与可选提取码，可撤销。"""

    id: uuid.UUID = Field(default_factory=uuid.uuid4, primary_key=True)
    token: str = Field(max_length=32, unique=True, index=True)
    task_id: uuid.UUID = Field(index=True)
    owner_hash: Optional[str] = Field(default=None, max_length=64, index=True)
    passcode_hash: Optional[str] = Field(default=None, max_length=256)
    expires_at: datetime = Field(index=True)
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)
    downloads: int = Field(default=0)
    revoked: bool = Field(default=False)


class AppLog(SQLModel, table=True):
    """应用日志表。"""

    id: Optional[int] = Field(default=None, primary_key=True)
    level: LogLevel = Field(default="INFO", index=True)
    message: str = Field(default="")
    created_at: datetime = Field(default_factory=datetime.utcnow, index=True)

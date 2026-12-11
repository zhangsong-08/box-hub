from __future__ import annotations

import os
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """应用全局配置。"""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    BOX_HUB_AUTH: Literal["none", "local"] = "none"
    ADMIN_PASSWORD: str = "admin"
    SECRET_KEY: str = "change-me-in-prod"

    # 允许跨域访问的来源，逗号分隔；默认空表示仅放行本机（localhost / 127.0.0.1）任意端口。
    # 通过 IIS / Nginx 反代或前端独立端口访问时，把来源写进来即可，例如：
    # BOX_HUB_CORS_ORIGINS=http://192.168.1.10:26101,https://box.example.com
    BOX_HUB_CORS_ORIGINS: str = ""

    DATA_DIR: str = Field(
        default_factory=lambda: os.path.abspath(
            os.path.join(os.path.dirname(__file__), "..", "..", "data")
        )
    )

    @property
    def UPLOAD_DIR(self) -> str:  # noqa: N802
        return os.path.join(self.DATA_DIR, "uploads")

    @property
    def OUTPUT_DIR(self) -> str:  # noqa: N802
        return os.path.join(self.DATA_DIR, "outputs")

    @property
    def TASK_DIR(self) -> str:  # noqa: N802
        return os.path.join(self.DATA_DIR, "tasks")

    @property
    def LOG_DIR(self) -> str:  # noqa: N802
        return os.path.join(self.DATA_DIR, "logs")

    @property
    def DB_PATH(self) -> str:  # noqa: N802
        return os.path.join(self.DATA_DIR, "app.db")

    def ensure_dirs(self) -> None:
        """确保运行所需的数据目录存在。"""
        for d in (
            self.DATA_DIR,
            self.UPLOAD_DIR,
            self.OUTPUT_DIR,
            self.TASK_DIR,
            self.LOG_DIR,
        ):
            os.makedirs(d, exist_ok=True)


settings = Settings()

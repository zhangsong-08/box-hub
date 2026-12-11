from __future__ import annotations

import logging
import sys
from typing import Literal

from sqlmodel import Session

from app.db import engine
from app.models import AppLog


LogLevel = Literal["INFO", "WARN", "ERROR"]

_STDOUT_LOGGER_NAME = "boxhub.stdout"


def _get_stdout_logger() -> logging.Logger:
    """初始化并返回标准输出 logger。"""
    logger = logging.getLogger(_STDOUT_LOGGER_NAME)
    if logger.handlers:
        return logger
    handler = logging.StreamHandler(sys.stdout)
    formatter = logging.Formatter(
        fmt="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )
    handler.setFormatter(formatter)
    logger.addHandler(handler)
    logger.setLevel(logging.INFO)
    return logger


def log(level: LogLevel, msg: str) -> None:
    """写入一条日志到数据库 AppLog 表，同时输出到 stdout。"""
    # stdout 输出
    stdout_logger = _get_stdout_logger()
    stdout_func = {
        "INFO": stdout_logger.info,
        "WARN": stdout_logger.warning,
        "ERROR": stdout_logger.error,
    }.get(level, stdout_logger.info)
    stdout_func(msg)

    # DB 写入
    try:
        with Session(engine) as session:
            record = AppLog(level=level, message=msg)
            session.add(record)
            session.commit()
    except Exception:  # noqa: BLE001
        # 日志写入失败不应影响主流程
        pass

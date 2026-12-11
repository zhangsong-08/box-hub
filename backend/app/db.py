from __future__ import annotations

from collections.abc import Generator
from typing import Annotated

from fastapi import Depends
from sqlmodel import Session, SQLModel, create_engine

from app.config import settings

engine = create_engine(
    f"sqlite:///{settings.DB_PATH}?check_same_thread=False",
    echo=False,
)


def init_db() -> None:
    """创建所有数据表，并对旧库做轻量迁移（补列）。"""
    # 导入模型以让 SQLModel 注册元数据
    from app import models  # noqa: F401

    SQLModel.metadata.create_all(engine)

    # ---- SQLite 补列迁移：避免老库少列时崩溃 ----
    migrations: list[tuple[str, str, str]] = [
        # (table, column_name, alter_table_add_sql)
        ("task", "output", "ALTER TABLE task ADD COLUMN output TEXT"),
        ("task", "owner_hash", "ALTER TABLE task ADD COLUMN owner_hash VARCHAR(64)"),
        ("task", "expires_at", "ALTER TABLE task ADD COLUMN expires_at DATETIME"),
    ]
    try:
        with engine.connect() as conn:
            for table, col, ddl in migrations:
                rows = conn.exec_driver_sql(f"PRAGMA table_info('{table}')").all()
                cols = {str(r[1]) for r in rows}
                if col not in cols:
                    conn.exec_driver_sql(ddl)
                    conn.commit()
    except Exception:  # noqa: BLE001
        # 迁移失败不影响启动（若表不存在 create_all 会建好）
        pass


def get_session() -> Generator[Session, None, None]:
    """FastAPI 依赖项：提供数据库会话。"""
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]

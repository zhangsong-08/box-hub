from __future__ import annotations

import hashlib
from typing import Any, Optional

_RUST_AVAILABLE: Optional[bool] = None
_hash_fast: Any = None


def try_import_rust() -> bool:
    """尝试导入 Rust 扩展模块 hash_fast。"""
    global _RUST_AVAILABLE, _hash_fast
    if _RUST_AVAILABLE is not None:
        return _RUST_AVAILABLE
    try:
        import hash_fast  # type: ignore[import-not-found]

        _hash_fast = hash_fast
        _RUST_AVAILABLE = True
    except Exception:  # noqa: BLE001
        _RUST_AVAILABLE = False
    return _RUST_AVAILABLE


def sha256_file(path: str) -> str:
    """计算文件的 SHA-256 哈希（优先使用 Rust 实现）。"""
    if try_import_rust():
        return _hash_fast.sha256_file(path)
    hasher = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()

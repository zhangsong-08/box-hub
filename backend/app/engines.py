from __future__ import annotations

import asyncio
import importlib.util
import shutil
import sys
from typing import NotRequired, Optional, TypedDict


class EngineAvailability(TypedDict):
    """外部引擎可用性信息。"""

    name: str
    available: bool
    path: Optional[str]
    version: Optional[str]
    reason: NotRequired[Optional[str]]


GLOBAL_CAPS: dict[str, EngineAvailability] = {}


def get_ffmpeg_path() -> Optional[str]:
    """优先用 PATH 中的 ffmpeg，fallback 到 imageio-ffmpeg 自带二进制。"""
    path = shutil.which("ffmpeg")
    if path:
        return path
    try:
        import imageio_ffmpeg  # type: ignore[import-not-found]

        return imageio_ffmpeg.get_ffmpeg_exe()
    except Exception:  # noqa: BLE001
        return None


async def _probe_version_ffmpeg(path: str) -> Optional[str]:
    """探测 ffmpeg 版本号。"""
    try:
        proc = await asyncio.create_subprocess_exec(
            path,
            "-version",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
        )
        stdout, _ = await proc.communicate()
        if proc.returncode == 0:
            first_line = stdout.decode("utf-8", errors="ignore").splitlines()[0].strip()
            # e.g. "ffmpeg version 6.1 Copyright (c) ..."
            parts = first_line.split()
            if len(parts) >= 3:
                return parts[2]
    except Exception:  # noqa: BLE001
        pass
    return None


def _find_soffice() -> Optional[str]:
    """跨平台查找 libreoffice 可执行文件。"""
    candidates = [
        "soffice",
        "libreoffice",
        "libreoffice7.6",
        "libreoffice7.5",
    ]
    if sys.platform == "win32":
        candidates += [
            r"C:\Program Files\LibreOffice\program\soffice.exe",
            r"C:\Program Files (x86)\LibreOffice\program\soffice.exe",
        ]
    for name in candidates:
        found = shutil.which(name)
        if found:
            return found
    # 最后尝试绝对路径 candidates
    for name in candidates:
        if "\\" in name or "/" in name:
            import os

            if os.path.isfile(name):
                return name
    return None


def _find_imagemagick() -> Optional[str]:
    """查找 ImageMagick 可执行文件。"""
    if sys.platform == "win32":
        for name in ("magick", "convert"):
            found = shutil.which(name)
            if found:
                return found
    else:
        for name in ("convert", "magick"):
            found = shutil.which(name)
            if found:
                return found
    return None


async def probe_engines() -> dict[str, EngineAvailability]:
    """探测所有 6 项外部引擎可用性。"""
    result: dict[str, EngineAvailability] = {}

    # 1. ffmpeg（PATH 优先，fallback imageio-ffmpeg）
    ffmpeg_path = get_ffmpeg_path()
    if ffmpeg_path:
        ffmpeg_version = await _probe_version_ffmpeg(ffmpeg_path)
        result["ffmpeg"] = {
            "name": "ffmpeg",
            "available": True,
            "path": ffmpeg_path,
            "version": ffmpeg_version,
        }
    else:
        result["ffmpeg"] = {
            "name": "ffmpeg",
            "available": False,
            "path": None,
            "version": None,
            "reason": "未在 PATH 中找到 ffmpeg 可执行文件",
        }

    # 2. libreoffice (soffice)
    soffice_path = _find_soffice()
    if soffice_path:
        result["libreoffice"] = {
            "name": "libreoffice",
            "available": True,
            "path": soffice_path,
            "version": None,
        }
    else:
        result["libreoffice"] = {
            "name": "libreoffice",
            "available": False,
            "path": None,
            "version": None,
            "reason": "未在 PATH/默认安装路径中找到 soffice/libreoffice 可执行文件",
        }

    # 3. imagemagick
    im_path = _find_imagemagick()
    if im_path:
        result["imagemagick"] = {
            "name": "imagemagick",
            "available": True,
            "path": im_path,
            "version": None,
        }
    else:
        result["imagemagick"] = {
            "name": "imagemagick",
            "available": False,
            "path": None,
            "version": None,
            "reason": "未在 PATH 中找到 magick/convert 可执行文件",
        }

    # 4. zip
    zip_path = shutil.which("zip")
    if zip_path:
        result["zip"] = {
            "name": "zip",
            "available": True,
            "path": zip_path,
            "version": None,
        }
    else:
        result["zip"] = {
            "name": "zip",
            "available": False,
            "path": None,
            "version": None,
            "reason": "未在 PATH 中找到 zip 可执行文件",
        }

    # 5. tar
    tar_path = shutil.which("tar")
    if tar_path:
        result["tar"] = {
            "name": "tar",
            "available": True,
            "path": tar_path,
            "version": None,
        }
    else:
        result["tar"] = {
            "name": "tar",
            "available": False,
            "path": None,
            "version": None,
            "reason": "未在 PATH 中找到 tar 可执行文件",
        }

    # 6. pypdf
    spec = importlib.util.find_spec("pypdf")
    if spec is not None:
        try:
            import pypdf  # type: ignore[import-not-found]

            version: Optional[str] = getattr(pypdf, "__version__", None)
        except Exception:  # noqa: BLE001
            version = None
        result["pypdf"] = {
            "name": "pypdf",
            "available": True,
            "path": str(spec.origin) if spec.origin else None,
            "version": version,
        }
    else:
        result["pypdf"] = {
            "name": "pypdf",
            "available": False,
            "path": None,
            "version": None,
            "reason": "Python 环境中未安装 pypdf 包",
        }

    return result

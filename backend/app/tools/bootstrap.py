from __future__ import annotations

from app.logging_config import log
from app.tools.compress_ops import register_compress_tools
from app.tools.dev import register_dev_tools
from app.tools.file_ops import register_file_tools
from app.tools.image_ops import register_image_tools
from app.tools.media_ops import register_media_tools
from app.tools.net_ops import register_net_tools
from app.tools.pdf_ops import register_pdf_tools
from app.tools.system_ops import register_system_tools


async def register_all_tools() -> None:
    """按类别依次将全部真实工具与占位工具注册到 tool_registry。

    各分类数量目标：
        - 文件工具 12 个（3 真 + 9 占位）
        - PDF 工具 18 个（2 真 + 16 占位）
        - 媒体工具 15 个（2 真 + 13 占位）
        - 图片工具 11 个（2 真 + 9 占位）
        - 压缩工具  8 个（2 真 + 6 占位）
        - 系统工具 14 个（2 真 + 12 占位）
        - 网络工具  9 个（2 真 + 7 占位）
        - 开发工具 13 个（3 真 + 10 占位）
    合计 100 个工具。
    """
    # 开发类优先：纯逻辑无依赖
    register_dev_tools()
    # 文件类：aiofiles / hashlib
    register_file_tools()
    # 媒体类：ffmpeg CLI
    register_media_tools()
    # 图片类：Pillow
    register_image_tools()
    # PDF 类：pypdf
    register_pdf_tools()
    # 压缩类：stdlib zipfile
    register_compress_tools()
    # 系统类：psutil + os/shutil
    register_system_tools()
    # 网络类：dnspython + subprocess ping
    register_net_tools()

    from app.tools.registry import tool_registry

    all_handlers = tool_registry.list_all()
    by_cat: dict[str, int] = {}
    real_count = 0
    for h in all_handlers:
        by_cat[h.category] = by_cat.get(h.category, 0) + 1
        if h.is_real:
            real_count += 1
    log(
        "INFO",
        f"工具注册完成：共 {len(all_handlers)} 个（其中真实工具 {real_count} 个），"
        f"按分类：{by_cat}",
    )

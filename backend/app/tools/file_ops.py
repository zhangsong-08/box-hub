from __future__ import annotations

import asyncio
import hashlib
import os
import shutil
import zipfile
from pathlib import Path
from typing import Any

import aiofiles

from app.tools.registry import (
    TaskContext,
    ToolHandler,
    ToolRunResult,
    resolve_upload_path_or_error,
    tool_registry,
)


# ---------------------------------------------------------------------------
# 占位工具元信息（文件工具 12 = 3 真 + 9 占位）
# ---------------------------------------------------------------------------
_PLACEHOLDERS: list[tuple[str, str, str]] = [
    ("file_rename", "批量重命名", "按规则批量修改文件名（前缀/后缀/序号）（占位）。"),
    ("file_copy", "批量复制", "将多份文件复制到目标目录（占位）。"),
    ("file_move", "批量移动", "将多份文件移动到目标目录（占位）。"),
    ("file_delete", "批量删除", "按列表或通配符批量删除文件（占位）。"),
    ("file_compare", "文件对比", "逐字节或逐行对比两个文件（占位）。"),
    ("file_search", "文件内搜索", "在文本文件中正则搜索关键字（占位）。"),
    ("file_chmod", "权限修改", "批量修改文件权限（Unix）或属性（Windows）（占位）。"),
    ("file_duplicates", "重复文件查找", "按 hash 识别重复文件并报告（占位）。"),
    ("file_text_replace", "文本替换", "在文本文件中批量替换字符串（占位）。"),
]


def _safe_output_path(ctx: TaskContext, name: str) -> Path:
    """将输出文件名 basename 化后拼接至 outputs_dir，防路径穿越。"""
    outputs_dir = Path(ctx.outputs_dir)
    safe_name = os.path.basename(str(name))
    return outputs_dir / safe_name


# ---------------------------------------------------------------------------
# 真实工具
# ---------------------------------------------------------------------------
class FileMergeHandler(ToolHandler):
    """按顺序按字节合并多份上传文件。"""

    handler_id: str = "file_merge"
    category: str = "file"
    title: str = "文件合并"
    description: str = "按顺序把多份上传文件以二进制方式拼接为一份文件。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = list(params.get("file_ids", []))
        output_name: str = str(params.get("output_name", "merged.bin"))

        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")

        emit_progress = ctx.emit_progress
        out_path = _safe_output_path(ctx, output_name)
        total = len(file_ids)

        # 1) 预校验所有上传记录
        await emit_progress(5, None, f"预校验 {total} 个上传文件元数据…")
        resolved_paths: list[Path] = []
        for fid in file_ids:
            src, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or src is None:
                return ToolRunResult(ok=False, error_message=err or f"第 {len(resolved_paths)+1} 个文件解析失败")
            resolved_paths.append(src)

        total_bytes = sum(p.stat().st_size for p in resolved_paths if p.is_file())
        await emit_progress(
            15,
            None,
            f"准备合并：{total} 个文件，合计 {total_bytes:,} bytes → {output_name}",
        )

        try:
            written_total = 0
            last_pct = 15
            async with aiofiles.open(out_path, "wb") as fout:
                for idx, src in enumerate(resolved_paths):
                    await emit_progress(
                        last_pct,
                        None,
                        f"合并第 {idx+1}/{total} 个文件：{src.name}（{src.stat().st_size:,} bytes）",
                    )
                    async with aiofiles.open(src, "rb") as fin:
                        while True:
                            chunk = await fin.read(1024 * 1024)
                            if not chunk:
                                break
                            await fout.write(chunk)
                            written_total += len(chunk)
                            if total_bytes > 0:
                                pct = 15 + int(written_total / total_bytes * 80)  # 15→95
                                if pct != last_pct:
                                    last_pct = pct
                                    await emit_progress(pct, None, f"写入中… 已处理 {written_total:,}/{total_bytes:,} bytes")
            await emit_progress(98, None, "校验输出文件…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            final_size = out_path.stat().st_size
            await emit_progress(100, None, f"合并完成。总大小 {final_size:,} bytes，共 {total} 个文件。")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"文件合并失败: {exc}")


class FileSplitHandler(ToolHandler):
    """按字节分块，并把分块打包成 zip 返回。"""

    handler_id: str = "file_split"
    category: str = "file"
    title: str = "文件分块"
    description: str = "将单个上传文件按字节切分成若干 part，再打包为 zip 返回。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        try:
            chunk_bytes = int(params.get("chunk_bytes", 10 * 1024 * 1024))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="chunk_bytes 必须是整数")

        if chunk_bytes < 1024:  # 最小 1 KB，防止过小生成百万分块
            return ToolRunResult(ok=False, error_message="chunk_bytes 必须 >= 1024（最小 1KB）")
        if chunk_bytes > 1024 * 1024 * 1024:  # 最大 1 GB
            return ToolRunResult(ok=False, error_message="chunk_bytes 必须 <= 1GB")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        emit_progress = ctx.emit_progress
        outputs_dir = Path(ctx.outputs_dir)
        stem = Path(os.path.basename(src.name)).stem
        file_size = src.stat().st_size

        await emit_progress(
            10,
            None,
            f"文件 {src.name}（{file_size:,} bytes），切分块大小 {chunk_bytes:,} bytes",
        )

        # 使用临时目录存放 part 文件
        tmp_dir = outputs_dir / f"_split_{stem}"
        await asyncio.to_thread(lambda d: os.makedirs(d, exist_ok=True), str(tmp_dir))

        try:
            part_index = 0
            bytes_processed = 0
            last_pct = 10
            async with aiofiles.open(src, "rb") as fin:
                while True:
                    buf = await fin.read(chunk_bytes)
                    if not buf:
                        break
                    part_index += 1
                    part_path = tmp_dir / f"{stem}.part{part_index}"
                    async with aiofiles.open(part_path, "wb") as fout:
                        await fout.write(buf)
                    bytes_processed += len(buf)
                    if file_size > 0:
                        pct = 10 + int(bytes_processed / file_size * 80)  # 10→90
                        if pct != last_pct:
                            last_pct = pct
                            await emit_progress(
                                pct,
                                None,
                                f"切分中：已写入 {part_index} 个 part，{bytes_processed:,}/{file_size:,} bytes",
                            )

            # 打包成 zip
            zip_path = _safe_output_path(ctx, f"{stem}_parts.zip")
            await emit_progress(92, None, f"共生成 {part_index} 个 part，开始打包为 zip…")

            def _pack_zip() -> int:
                count = 0
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in sorted(tmp_dir.iterdir()):
                        if p.is_file():
                            zf.write(p, arcname=p.name)
                            count += 1
                return count

            n = await asyncio.to_thread(_pack_zip)
            await emit_progress(98, None, "校验输出 zip…")
            if not zip_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 zip 未生成")
            await emit_progress(
                100,
                None,
                f"分块完成：{part_index} 个 part，打包 {n} 个文件，zip 大小 {zip_path.stat().st_size:,} bytes",
            )
            return ToolRunResult(ok=True, result_path=str(zip_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"文件分块失败: {exc}")
        finally:
            # 清理临时 part 文件目录
            await asyncio.to_thread(
                lambda d: shutil.rmtree(d, ignore_errors=True), str(tmp_dir)
            )


class FileHashHandler(ToolHandler):
    """计算上传文件的 MD5 / SHA1 / SHA256。"""

    handler_id: str = "file_hash"
    category: str = "file"
    title: str = "文件哈希"
    description: str = "为上传文件计算 MD5、SHA1 或 SHA256 摘要。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        algo: str = str(params.get("algo", "sha256")).lower()

        if algo not in {"md5", "sha1", "sha256"}:
            return ToolRunResult(ok=False, error_message="algo 必须是 md5/sha1/sha256")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        emit_progress = ctx.emit_progress
        file_size = src.stat().st_size
        hasher = hashlib.new(algo)
        processed = 0
        last_pct = 10

        await emit_progress(10, None, f"开始计算 {algo.upper()}，文件 {src.name}，{file_size:,} bytes")

        try:
            async with aiofiles.open(src, "rb") as fin:
                while True:
                    chunk = await fin.read(1024 * 1024)
                    if not chunk:
                        break
                    hasher.update(chunk)
                    processed += len(chunk)
                    if file_size > 0:
                        pct = 10 + int(processed / file_size * 88)  # 10→98
                        if pct != last_pct:
                            last_pct = pct
                            await emit_progress(
                                pct,
                                None,
                                f"读取中：{processed:,}/{file_size:,} bytes（{int(processed/file_size*100)}%）",
                            )
            digest = hasher.hexdigest()
            await emit_progress(100, None, f"哈希完成：{algo.upper()}={digest}")
            return ToolRunResult(
                ok=True,
                result_json={
                    "hash": digest,
                    "algo": algo,
                    "size": file_size,
                    "fileName": src.name,
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"哈希计算失败: {exc}")


# ---------------------------------------------------------------------------
# 占位工具（is_real=False）
# ---------------------------------------------------------------------------
class _FilePlaceholder(ToolHandler):
    is_real: bool = False
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        return ToolRunResult(
            ok=False,
            error_message=f"工具 {self.handler_id} 暂未实现（占位）",
        )


# ---------------------------------------------------------------------------
# 注册函数
# ---------------------------------------------------------------------------
def register_file_tools() -> None:
    """注册文件类全部工具（3 真 + 9 占位）。"""
    tool_registry.register(FileMergeHandler())
    tool_registry.register(FileSplitHandler())
    tool_registry.register(FileHashHandler())

    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_FilePlaceholder,),
            {
                "handler_id": pid,
                "category": "file",
                "title": title,
                "description": description,
            },
        )
        tool_registry.register(cls())

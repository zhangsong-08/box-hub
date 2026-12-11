from __future__ import annotations

import asyncio
import json
import os
import shutil
import zipfile
from pathlib import Path
from typing import Any

from pypdf import PdfReader, PdfWriter

from app.tools.registry import (
    TaskContext,
    ToolHandler,
    ToolRunResult,
    resolve_upload_path_or_error,
    tool_registry,
)

try:
    import fitz  # PyMuPDF
    HAS_FITZ = True
except ImportError:
    HAS_FITZ = False

try:
    import docx
    from docx.shared import Pt, Inches
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

try:
    from pptx import Presentation
    from pptx.util import Inches as PptxInches, Pt as PptxPt
    HAS_PPTX = True
except ImportError:
    HAS_PPTX = False

try:
    import openpyxl
    HAS_OPENPYXL = True
except ImportError:
    HAS_OPENPYXL = False

import zipfile
import io
from datetime import datetime


_PLACEHOLDERS: list[tuple[str, str, str]] = [
]


def _safe_output_path(ctx: TaskContext, name: str) -> Path:
    outputs_dir = Path(ctx.outputs_dir)
    safe_name = os.path.basename(str(name))
    return outputs_dir / safe_name


class PdfMergeHandler(ToolHandler):
    handler_id: str = "pdf_merge"
    category: str = "pdf"
    title: str = "PDF 合并"
    description: str = "按顺序将多份上传 PDF 合并为一份 PDF。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = list(params.get("file_ids", []))
        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        resolved_paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"第 {len(resolved_paths)+1} 份 PDF 解析失败")
            resolved_paths.append(p)

        out_path = _safe_output_path(ctx, "merged.pdf")
        total_pages_estimate = 0
        for p in resolved_paths:
            try:
                with PdfReader(str(p)) as r:
                    total_pages_estimate += len(r.pages)
            except Exception:
                pass

        await ctx.emit_progress(
            15, None,
            f"准备合并：{len(resolved_paths)} 份 PDF，预估 ~{total_pages_estimate} 页 → merged.pdf",
        )

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _thread_report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_merge() -> tuple[int, int]:
            writer = PdfWriter()
            total_files = len(resolved_paths)
            total_pages = 0
            for idx, src in enumerate(resolved_paths):
                with PdfReader(str(src)) as reader:
                    n = len(reader.pages)
                    for page in reader.pages:
                        writer.add_page(page)
                    total_pages += n
                pct = 15 + int((idx + 1) / max(1, total_files) * 80)
                _thread_report(pct, f"合并第 {idx+1}/{total_files} 份：{src.name}，{n} 页（累计 {total_pages} 页）")
            with open(out_path, "wb") as f:
                writer.write(f)
            return total_files, total_pages

        try:
            _thread_report(20, "启动 pypdf：读取并合并每一页…")
            n_files, n_pages = await asyncio.to_thread(_do_merge)
            await ctx.emit_progress(98, None, "写入并校验输出 merged.pdf…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 merged.pdf 未生成")
            await ctx.emit_progress(100, None, f"合并完成：{n_files} 份 PDF → 共 {n_pages} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 合并失败: {exc}")


class PdfSplitHandler(ToolHandler):
    handler_id: str = "pdf_split"
    category: str = "pdf"
    title: str = "PDF 拆分"
    description: str = "按每 N 页将单份 PDF 拆分为多个小 PDF，并打包为 zip 返回。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        per_page: int = int(params.get("per_page", 1))
        if per_page <= 0:
            return ToolRunResult(ok=False, error_message="per_page 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        outputs_dir = Path(ctx.outputs_dir)
        stem = Path(src.name).stem
        tmp_dir = outputs_dir / f"_pdfsplit_{stem}"
        zip_path = _safe_output_path(ctx, f"{stem}_split.zip")
        await asyncio.to_thread(lambda d: os.makedirs(d, exist_ok=True), str(tmp_dir))

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        # 先读取页数用于日志
        total_pages = 0
        try:
            with PdfReader(str(src)) as r:
                total_pages = len(r.pages)
        except Exception:
            pass
        total_parts_est = max(1, -(-total_pages // per_page)) if total_pages else "?"
        await ctx.emit_progress(12, None, f"源 PDF {src.name}，共 {total_pages} 页，每 {per_page} 页为 1 份 → 约 {total_parts_est} 份")

        def _do_split() -> int:
            with PdfReader(str(src)) as reader:
                tpages = len(reader.pages)
                part_idx = 0
                for start in range(0, tpages, per_page):
                    part_idx += 1
                    end = min(start + per_page, tpages)
                    writer = PdfWriter()
                    for i in range(start, end):
                        writer.add_page(reader.pages[i])
                    part_path = tmp_dir / f"{stem}_part{part_idx}.pdf"
                    with open(part_path, "wb") as f:
                        writer.write(f)
                    pct = 12 + int(end / max(1, tpages) * 80)
                    if start == 0 or end == tpages or part_idx % 5 == 0:
                        _report(pct, f"拆分进度：第 {part_idx} 份，页 {start+1}-{end} / 共 {tpages} 页")
                return part_idx

        try:
            part_idx = await asyncio.to_thread(_do_split)
            await ctx.emit_progress(94, None, f"共生成 {part_idx} 份 PDF，开始打包为 zip…")

            def _pack() -> int:
                n = 0
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in sorted(tmp_dir.iterdir()):
                        if p.is_file():
                            zf.write(p, arcname=p.name)
                            n += 1
                return n
            n = await asyncio.to_thread(_pack)
            await ctx.emit_progress(98, None, "校验输出 zip…")
            if not zip_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 zip 未生成")
            await ctx.emit_progress(100, None, f"拆分完成：{part_idx} 份 PDF，打包 {n} 个文件，结果 {zip_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(zip_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 拆分失败: {exc}")
        finally:
            await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(tmp_dir))


def _parse_pages(spec: str, total: int) -> list[int]:
    """解析页号字符串为 0-based 索引列表。

    支持格式："1,3,5-8,10" → [0,2,4,5,6,7,9]
    页号为 1-based；自动去重排序；越界页号被忽略。
    """
    if not spec or not spec.strip():
        return []
    result: set[int] = set()
    for part in spec.split(","):
        part = part.strip()
        if not part:
            continue
        if "-" in part:
            tokens = part.split("-")
            if len(tokens) != 2:
                continue
            try:
                lo = max(1, int(tokens[0].strip()))
                hi = min(total, int(tokens[1].strip()))
            except ValueError:
                continue
            if lo > hi:
                lo, hi = hi, lo
            for p in range(lo, hi + 1):
                result.add(p - 1)
        else:
            try:
                p = int(part)
            except ValueError:
                continue
            if 1 <= p <= total:
                result.add(p - 1)
    return sorted(result)


class PdfEncryptHandler(ToolHandler):
    handler_id: str = "pdf_encrypt"
    category: str = "pdf"
    title: str = "PDF 加密"
    description: str = "为 PDF 设置打开密码与权限密码（128 位 AES 兼容加密）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        user_password: str = str(params.get("user_password", ""))
        owner_password_raw: str = str(params.get("owner_password", ""))
        owner_password: str | None = owner_password_raw or None

        if not user_password and not owner_password:
            return ToolRunResult(ok=False, error_message="至少需要填写打开密码或权限密码之一")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_encrypted.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_encrypt() -> int:
            reader = PdfReader(str(src))
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            # 复制元数据
            if reader.metadata:
                writer.add_metadata(reader.metadata)
            _report(40, "页面已复制，开始执行 128 位加密…")
            writer.encrypt(
                user_password=user_password or None,
                owner_password=owner_password,
                use_128bit=True,
            )
            with open(out_path, "wb") as f:
                writer.write(f)
            return len(writer.pages)

        try:
            _report(15, f"读取源 PDF：{src.name}…")
            n_pages = await asyncio.to_thread(_do_encrypt)
            await ctx.emit_progress(98, None, "校验输出加密 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出加密 PDF 未生成")
            await ctx.emit_progress(100, None, f"加密完成：{n_pages} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 加密失败: {exc}")


class PdfDecryptHandler(ToolHandler):
    handler_id: str = "pdf_decrypt"
    category: str = "pdf"
    title: str = "PDF 解密"
    description: str = "移除 PDF 密码保护（需提供原密码），输出无密码版本。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        password: str = str(params.get("password", ""))

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_decrypted.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_decrypt() -> tuple[int, bool]:
            reader = PdfReader(str(src))
            was_encrypted = reader.is_encrypted
            if was_encrypted:
                ok = reader.decrypt(password)
                if not ok:
                    raise ValueError("密码错误或解密失败")
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            if reader.metadata:
                writer.add_metadata(reader.metadata)
            with open(out_path, "wb") as f:
                writer.write(f)
            return len(writer.pages), was_encrypted

        try:
            _report(15, f"读取源 PDF：{src.name}，尝试解密…")
            n_pages, was_encrypted = await asyncio.to_thread(_do_decrypt)
            if not was_encrypted:
                await ctx.emit_progress(100, None, "源 PDF 未加密，已直接复制输出")
            else:
                await ctx.emit_progress(98, None, "校验输出解密 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出解密 PDF 未生成")
            await ctx.emit_progress(100, None, f"解密完成：{n_pages} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 解密失败: {exc}")


class PdfRotateHandler(ToolHandler):
    handler_id: str = "pdf_rotate_page"
    category: str = "pdf"
    title: str = "PDF 旋转"
    description: str = "按页旋转 PDF 页面（支持 90/180/270 度，可指定页号范围）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        angle: int = int(params.get("angle", 90))
        pages_spec: str = str(params.get("pages", ""))

        if angle not in (90, 180, 270):
            return ToolRunResult(ok=False, error_message="angle 必须是 90 / 180 / 270")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_rotated.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_rotate() -> tuple[int, int]:
            reader = PdfReader(str(src))
            total = len(reader.pages)
            # pages_spec 为空则旋转全部页
            target_indices = _parse_pages(pages_spec, total) if pages_spec.strip() else list(range(total))
            if not target_indices:
                raise ValueError(f"无法从页号规格 '{pages_spec}' 解析出有效页号（PDF 共 {total} 页）")
            writer = PdfWriter()
            rotated = 0
            for i, page in enumerate(reader.pages):
                if i in target_indices:
                    page.rotate(angle)
                    rotated += 1
                writer.add_page(page)
            if reader.metadata:
                writer.add_metadata(reader.metadata)
            with open(out_path, "wb") as f:
                writer.write(f)
            return total, rotated

        try:
            _report(15, f"读取源 PDF：{src.name}，旋转角度 {angle}°…")
            total, rotated = await asyncio.to_thread(_do_rotate)
            _report(90, f"已旋转 {rotated}/{total} 页")
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            await ctx.emit_progress(100, None, f"旋转完成：{rotated}/{total} 页旋转 {angle}°，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 旋转失败: {exc}")


class PdfDeletePageHandler(ToolHandler):
    handler_id: str = "pdf_delete_page"
    category: str = "pdf"
    title: str = "PDF 删页"
    description: str = '删除 PDF 中指定页面编号（如 "1,3,5-8"），输出剩余页组成的新 PDF。'
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        pages_spec: str = str(params.get("pages", ""))

        if not pages_spec.strip():
            return ToolRunResult(ok=False, error_message="pages 不能为空，请指定要删除的页号")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_deleted.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_delete() -> tuple[int, int]:
            reader = PdfReader(str(src))
            total = len(reader.pages)
            del_indices = set(_parse_pages(pages_spec, total))
            if not del_indices:
                raise ValueError(f"无法从页号规格 '{pages_spec}' 解析出有效页号（PDF 共 {total} 页）")
            writer = PdfWriter()
            kept = 0
            for i, page in enumerate(reader.pages):
                if i in del_indices:
                    continue
                writer.add_page(page)
                kept += 1
            if reader.metadata:
                writer.add_metadata(reader.metadata)
            with open(out_path, "wb") as f:
                writer.write(f)
            return total, kept

        try:
            _report(15, f"读取源 PDF：{src.name}，待删除页号：{pages_spec}…")
            total, kept = await asyncio.to_thread(_do_delete)
            _report(90, f"删除 {total - kept} 页，保留 {kept} 页")
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            await ctx.emit_progress(100, None, f"删页完成：删除 {total - kept} 页 / 共 {total} 页，保留 {kept} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 删页失败: {exc}")


class PdfExtractPageHandler(ToolHandler):
    handler_id: str = "pdf_extract_page"
    category: str = "pdf"
    title: str = "PDF 抽页"
    description: str = '抽取 PDF 指定页号范围（如 "1,3,5-8"）为新 PDF。'
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        pages_spec: str = str(params.get("pages", ""))

        if not pages_spec.strip():
            return ToolRunResult(ok=False, error_message="pages 不能为空，请指定要抽取的页号")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_extracted.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_extract() -> tuple[int, int]:
            reader = PdfReader(str(src))
            total = len(reader.pages)
            keep_indices = _parse_pages(pages_spec, total)
            if not keep_indices:
                raise ValueError(f"无法从页号规格 '{pages_spec}' 解析出有效页号（PDF 共 {total} 页）")
            writer = PdfWriter()
            extracted = 0
            for i in keep_indices:
                writer.add_page(reader.pages[i])
                extracted += 1
            if reader.metadata:
                writer.add_metadata(reader.metadata)
            with open(out_path, "wb") as f:
                writer.write(f)
            return total, extracted

        try:
            _report(15, f"读取源 PDF：{src.name}，待抽取页号：{pages_spec}…")
            total, extracted = await asyncio.to_thread(_do_extract)
            _report(90, f"抽取 {extracted}/{total} 页")
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            await ctx.emit_progress(100, None, f"抽页完成：从 {total} 页中抽取 {extracted} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 抽页失败: {exc}")


class PdfCompressHandler(ToolHandler):
    handler_id: str = "pdf_compress"
    category: str = "pdf"
    title: str = "PDF 压缩"
    description: str = "通过重采样图像等方式减小 PDF 大小。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        image_quality: int = int(params.get("image_quality", 75))

        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法压缩")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_compressed.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_compress() -> tuple[int, int, int]:
            from PIL import Image
            doc = fitz.open(str(src))
            total = len(doc)
            orig_size = os.path.getsize(str(src))
            for i in range(total):
                page = doc[i]
                img_list = page.get_images(full=True)
                for img_info in img_list:
                    xref = img_info[0]
                    try:
                        base_img = doc.extract_image(xref)
                        img_bytes = base_img["image"]
                        ext = base_img.get("ext", "").lower()
                        if ext in ("jpg", "jpeg"):
                            save_format = "JPEG"
                        elif ext == "png":
                            save_format = "PNG"
                        else:
                            continue
                        img = Image.open(io.BytesIO(img_bytes))
                        if save_format == "JPEG" and img.mode != "RGB":
                            img = img.convert("RGB")
                        out_buf = io.BytesIO()
                        if save_format == "JPEG":
                            img.save(out_buf, format="JPEG", quality=image_quality, optimize=True)
                        else:
                            img.save(out_buf, format="PNG", optimize=True)
                        new_bytes = out_buf.getvalue()
                        if len(new_bytes) < len(img_bytes):
                            doc.update_stream(xref, new_bytes)
                    except Exception:
                        pass
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"压缩第 {i+1}/{total} 页")
            doc.save(str(out_path), deflate=True, garbage=3)
            doc.close()
            return total, orig_size, out_path.stat().st_size

        try:
            _report(15, f"读取源 PDF：{src.name}，质量等级 {image_quality}…")
            n_pages, orig_size, out_size = await asyncio.to_thread(_do_compress)
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出压缩 PDF 未生成")
            await ctx.emit_progress(100, None, f"压缩完成：{n_pages} 页，{orig_size:,} → {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 压缩失败: {exc}")


class PdfToImageHandler(ToolHandler):
    handler_id: str = "pdf_to_image"
    category: str = "pdf"
    title: str = "PDF 转图片"
    description: str = "将每页 PDF 渲染为图片，多页时打包为 ZIP。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        dpi: int = int(params.get("dpi", 150))
        fmt: str = str(params.get("format", "png")).lower()

        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法转图片")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        ext = "jpg" if fmt == "jpeg" else "png"

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        total_pages = 0
        try:
            with fitz.open(str(src)) as d:
                total_pages = len(d)
        except Exception:
            pass

        if total_pages <= 1:
            out_path = _safe_output_path(ctx, f"{stem}_page1.{ext}")
        else:
            out_path = _safe_output_path(ctx, f"{stem}_images.zip")

        def _do_render() -> list[tuple[str, bytes]]:
            results: list[tuple[str, bytes]] = []
            doc = fitz.open(str(src))
            zoom = dpi / 72.0
            mat = fitz.Matrix(zoom, zoom)
            total = len(doc)
            for i in range(total):
                page = doc[i]
                pix = page.get_pixmap(matrix=mat, alpha=False)
                if fmt == "jpeg":
                    img_bytes = pix.tobytes(output="jpg")
                else:
                    img_bytes = pix.tobytes(output="png")
                results.append((f"{stem}_page{i+1}.{ext}", img_bytes))
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"渲染第 {i+1}/{total} 页")
            doc.close()
            return results

        try:
            _report(15, f"读取源 PDF：{src.name}，共 {total_pages} 页，DPI={dpi}…")
            rendered = await asyncio.to_thread(_do_render)

            if not rendered:
                return ToolRunResult(ok=False, error_message="未渲染出任何图片")
            if len(rendered) == 1:
                name, img_bytes = rendered[0]
                with open(out_path, "wb") as f:
                    f.write(img_bytes)
                await ctx.emit_progress(100, None, f"转图片完成：1 页 → {out_path.name} ({out_path.stat().st_size:,} bytes)")
            else:
                def _pack_zip() -> int:
                    with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                        for name, img_bytes in rendered:
                            zf.writestr(name, img_bytes)
                    return out_path.stat().st_size
                zip_size = await asyncio.to_thread(_pack_zip)
                await ctx.emit_progress(100, None, f"转图片完成：{len(rendered)} 页 → {out_path.name} ({zip_size:,} bytes)")

            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出未生成")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 转图片失败: {exc}")


class PdfReorderHandler(ToolHandler):
    handler_id: str = "pdf_reorder"
    category: str = "pdf"
    title: str = "PDF 重排"
    description: str = "按新页面顺序（如 3,1,2,4）重新排列 PDF 页面。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        order_str: str = str(params.get("order", "")).strip()

        if not order_str:
            return ToolRunResult(ok=False, error_message="order 不能为空，请指定新页面顺序")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_reordered.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_reorder() -> tuple[int, int]:
            reader = PdfReader(str(src))
            total = len(reader.pages)
            try:
                order_nums = [int(x.strip()) for x in order_str.split(",") if x.strip()]
            except ValueError:
                raise ValueError(f"无法解析 order '{order_str}'：必须为逗号分隔的整数")
            if len(order_nums) != total:
                raise ValueError(f"页号数量 {len(order_nums)} 与 PDF 页数 {total} 不匹配")
            for n in order_nums:
                if n < 1 or n > total:
                    raise ValueError(f"页号 {n} 越界（PDF 共 {total} 页）")
            writer = PdfWriter()
            for n in order_nums:
                writer.add_page(reader.pages[n - 1])
            if reader.metadata:
                writer.add_metadata(reader.metadata)
            with open(out_path, "wb") as f:
                writer.write(f)
            return total, len(order_nums)

        try:
            _report(15, f"读取源 PDF：{src.name}，新顺序：{order_str}…")
            total, reordered = await asyncio.to_thread(_do_reorder)
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            await ctx.emit_progress(100, None, f"重排完成：{total} 页 → {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 重排失败: {exc}")


class PdfAddWatermarkHandler(ToolHandler):
    handler_id: str = "pdf_add_watermark"
    category: str = "pdf"
    title: str = "PDF 水印"
    description: str = "在每页中心添加半透明文字水印（45度对角）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        watermark_text: str = str(params.get("watermark_text", ""))
        font_size: int = int(params.get("font_size", 36))
        opacity: float = float(params.get("opacity", 0.15))

        if not watermark_text:
            return ToolRunResult(ok=False, error_message="watermark_text 不能为空")
        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法添加水印")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_watermarked.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_watermark() -> int:
            doc = fitz.open(str(src))
            total = len(doc)
            op = max(0.0, min(1.0, opacity))
            text_color = (0.0, 0.0, 0.0)
            bg_color = (1.0, 1.0, 1.0)
            color = (
                bg_color[0] * (1 - op) + text_color[0] * op,
                bg_color[1] * (1 - op) + text_color[1] * op,
                bg_color[2] * (1 - op) + text_color[2] * op,
            )
            for i in range(total):
                page = doc[i]
                rect = page.rect
                cx = rect.width / 2
                cy = rect.height / 2
                text_w = fitz.get_text_length(watermark_text, fontname="helv", fontsize=font_size)
                box_w = text_w + 20
                box_h = font_size + 20
                box_rect = fitz.Rect(cx - box_w / 2, cy - box_h / 2, cx + box_w / 2, cy + box_h / 2)
                try:
                    morph_matrix = fitz.Matrix(1, 1).prerotate(45)
                    morph = (fitz.Point(cx, cy), morph_matrix)
                    page.insert_textbox(
                        box_rect,
                        watermark_text,
                        fontsize=font_size,
                        fontname="helv",
                        color=color,
                        fill=True,
                        align=1,
                        morph=morph,
                    )
                except Exception:
                    page.insert_textbox(
                        box_rect,
                        watermark_text,
                        fontsize=font_size,
                        fontname="helv",
                        color=color,
                        fill=True,
                        align=1,
                    )
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"添加水印第 {i+1}/{total} 页")
            doc.save(str(out_path), deflate=True, garbage=3)
            doc.close()
            return total

        try:
            _report(15, f"读取源 PDF：{src.name}，水印：'{watermark_text}'…")
            total = await asyncio.to_thread(_do_watermark)
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            await ctx.emit_progress(100, None, f"水印完成：{total} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 水印失败: {exc}")


class PdfToWordHandler(ToolHandler):
    handler_id: str = "pdf_to_word"
    category: str = "pdf"
    title: str = "PDF 转 Word"
    description: str = "提取 PDF 文本写入 .docx 文件。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))

        if not HAS_FITZ or not HAS_DOCX:
            return ToolRunResult(ok=False, error_message="PyMuPDF 或 python-docx 未安装，无法转换")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}.docx")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_convert() -> tuple[int, int]:
            doc = fitz.open(str(src))
            total = len(doc)
            d = docx.Document()
            for i in range(total):
                page = doc[i]
                text = page.get_text("text")
                d.add_paragraph(text)
                if i < total - 1:
                    d.add_page_break()
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"提取第 {i+1}/{total} 页文本")
            doc.close()
            d.save(str(out_path))
            return total, out_path.stat().st_size

        try:
            _report(15, f"读取源 PDF：{src.name}…")
            n_pages, out_size = await asyncio.to_thread(_do_convert)
            await ctx.emit_progress(98, None, "校验输出 docx…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 docx 未生成")
            await ctx.emit_progress(100, None, f"转换完成：{n_pages} 页 → {out_path.name} ({out_size:,} bytes)")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 转 Word 失败: {exc}")


class PdfToPptHandler(ToolHandler):
    handler_id: str = "pdf_to_ppt"
    category: str = "pdf"
    title: str = "PDF 转 PPT"
    description: str = "提取 PDF 文本按页写入 .pptx 文件（每页一张幻灯片）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))

        if not HAS_FITZ or not HAS_PPTX:
            return ToolRunResult(ok=False, error_message="PyMuPDF 或 python-pptx 未安装，无法转换")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}.pptx")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_convert() -> tuple[int, int]:
            doc = fitz.open(str(src))
            total = len(doc)
            prs = Presentation()
            for i in range(total):
                page = doc[i]
                text = page.get_text("text")
                slide_layout = prs.slide_layouts[6]
                slide = prs.slides.add_slide(slide_layout)
                title_box = slide.shapes.add_textbox(PptxInches(0.5), PptxInches(0.5), PptxInches(9), PptxInches(1))
                title_tf = title_box.text_frame
                title_tf.text = f"Page {i+1}"
                body_box = slide.shapes.add_textbox(PptxInches(0.5), PptxInches(1.5), PptxInches(9), PptxInches(5))
                body_tf = body_box.text_frame
                body_tf.text = text
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"转换第 {i+1}/{total} 页")
            doc.close()
            prs.save(str(out_path))
            return total, out_path.stat().st_size

        try:
            _report(15, f"读取源 PDF：{src.name}…")
            n_pages, out_size = await asyncio.to_thread(_do_convert)
            await ctx.emit_progress(98, None, "校验输出 pptx…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 pptx 未生成")
            await ctx.emit_progress(100, None, f"转换完成：{n_pages} 页 → {out_path.name} ({out_size:,} bytes)")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 转 PPT 失败: {exc}")


class PdfSignHandler(ToolHandler):
    handler_id: str = "pdf_sign"
    category: str = "pdf"
    title: str = "PDF 数字签名"
    description: str = "在指定页面添加可见签名块（签名者+日期+理由，带边框）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        signer_name: str = str(params.get("signer_name", ""))
        reason: str = str(params.get("reason", ""))
        page_raw: str = str(params.get("page", "")).strip()

        if not signer_name:
            return ToolRunResult(ok=False, error_message="signer_name 不能为空")
        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法签名")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_signed.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_sign() -> tuple[int, int]:
            doc = fitz.open(str(src))
            total = len(doc)
            if page_raw:
                try:
                    page_num = int(page_raw)
                except ValueError:
                    raise ValueError(f"无效页号：'{page_raw}'")
                if page_num < 1 or page_num > total:
                    raise ValueError(f"页号 {page_num} 越界（PDF 共 {total} 页）")
            else:
                page_num = total
            page_idx = page_num - 1
            page = doc[page_idx]
            rect = page.rect
            box_w = 200
            box_h = 80
            margin = 30
            x0 = rect.width - box_w - margin
            y0 = rect.height - box_h - margin
            x1 = x0 + box_w
            y1 = y0 + box_h
            page.draw_rect(fitz.Rect(x0, y0, x1, y1), color=(0, 0, 0), fill=(1, 1, 1), width=1)
            now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            text_lines = [
                f"Digitally signed by {signer_name}",
                f"Date: {now}",
            ]
            if reason:
                text_lines.append(f"Reason: {reason}")
            text_x = x0 + 5
            text_y = y0 + 15
            for line in text_lines:
                page.insert_text(
                    fitz.Point(text_x, text_y),
                    line,
                    fontsize=9,
                    fontname="helv",
                    color=(0, 0, 0),
                )
                text_y += 15
            doc.save(str(out_path), deflate=True, garbage=3)
            doc.close()
            return total, page_num

        try:
            _report(15, f"读取源 PDF：{src.name}，签名者：'{signer_name}'…")
            total, signed_page = await asyncio.to_thread(_do_sign)
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            await ctx.emit_progress(100, None, f"签名完成：第 {signed_page}/{total} 页，输出 {out_path.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 签名失败: {exc}")


class PdfExtractTextHandler(ToolHandler):
    handler_id: str = "pdf_extract_text"
    category: str = "pdf"
    title: str = "PDF 文本提取"
    description: str = "提取 PDF 所有页面的文本内容，输出为 .txt 文件。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法提取文本")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}.txt")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_extract() -> tuple[int, int]:
            doc = fitz.open(str(src))
            total = len(doc)
            all_text = []
            for i in range(total):
                page = doc[i]
                text = page.get_text("text")
                all_text.append(f"===== Page {i + 1} =====\n{text}")
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"提取第 {i+1}/{total} 页文本")
            doc.close()
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n\n".join(all_text))
            return total, out_path.stat().st_size

        try:
            _report(15, f"读取源 PDF：{src.name}…")
            n_pages, out_size = await asyncio.to_thread(_do_extract)
            await ctx.emit_progress(98, None, "校验输出 txt…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 txt 未生成")
            await ctx.emit_progress(100, None, f"文本提取完成：{n_pages} 页 → {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 文本提取失败: {exc}")


class PdfOcrHandler(ToolHandler):
    handler_id: str = "pdf_ocr"
    category: str = "pdf"
    title: str = "PDF OCR"
    description: str = "提取 PDF 文本；若某页无文本则标记为扫描件（需安装 tesseract 进行 OCR）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法提取文本")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_ocr.txt")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_ocr() -> tuple[int, int, int]:
            doc = fitz.open(str(src))
            total = len(doc)
            all_text = []
            scanned_pages = 0
            for i in range(total):
                page = doc[i]
                text = page.get_text("text").strip()
                if text:
                    all_text.append(f"===== Page {i + 1} =====\n{text}")
                else:
                    scanned_pages += 1
                    all_text.append(f"===== Page {i + 1} =====\n该页为扫描件，需安装 tesseract 进行 OCR")
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"处理第 {i+1}/{total} 页")
            doc.close()
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n\n".join(all_text))
            return total, scanned_pages, out_path.stat().st_size

        try:
            _report(15, f"读取源 PDF：{src.name}…")
            n_pages, scanned, out_size = await asyncio.to_thread(_do_ocr)
            await ctx.emit_progress(98, None, "校验输出 txt…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 txt 未生成")
            await ctx.emit_progress(100, None, f"OCR 完成：{n_pages} 页（{scanned} 页为扫描件）→ {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF OCR 失败: {exc}")


class PdfToExcelHandler(ToolHandler):
    handler_id: str = "pdf_to_excel"
    category: str = "pdf"
    title: str = "PDF 转 Excel"
    description: str = "提取 PDF 每页文本，按页写入 Excel 工作表，每行文本为一行。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        if not HAS_FITZ:
            return ToolRunResult(ok=False, error_message="PyMuPDF 未安装，无法提取文本")
        if not HAS_OPENPYXL:
            return ToolRunResult(ok=False, error_message="openpyxl 未安装，无法写入 Excel")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}.xlsx")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_convert() -> tuple[int, int]:
            doc = fitz.open(str(src))
            total = len(doc)
            wb = openpyxl.Workbook()
            wb.remove(wb.active)
            for i in range(total):
                page = doc[i]
                text = page.get_text("text")
                ws = wb.create_sheet(title=f"Page{i+1}")
                lines = text.splitlines() or [""]
                for row_idx, line in enumerate(lines, start=1):
                    ws.cell(row=row_idx, column=1, value=line)
                pct = 15 + int((i + 1) / max(1, total) * 75)
                _report(pct, f"写入第 {i+1}/{total} 页到工作表")
            doc.close()
            wb.save(str(out_path))
            return total, out_path.stat().st_size

        try:
            _report(15, f"读取源 PDF：{src.name}…")
            n_pages, out_size = await asyncio.to_thread(_do_convert)
            await ctx.emit_progress(98, None, "校验输出 xlsx…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 xlsx 未生成")
            await ctx.emit_progress(100, None, f"转换完成：{n_pages} 页 → {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 转 Excel 失败: {exc}")


class PdfFillFormHandler(ToolHandler):
    handler_id: str = "pdf_fill_form"
    category: str = "pdf"
    title: str = "PDF 表单填充"
    description: str = "填写 PDF AcroForm 表单字段，输出填充后的 PDF。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        fields_json: str = str(params.get("fields_json", ""))

        if not fields_json.strip():
            return ToolRunResult(ok=False, error_message="fields_json 不能为空")
        try:
            fields: dict[str, Any] = json.loads(fields_json)
            if not isinstance(fields, dict):
                return ToolRunResult(ok=False, error_message="fields_json 必须是 JSON 对象")
        except json.JSONDecodeError as exc:
            return ToolRunResult(ok=False, error_message=f"fields_json 解析失败: {exc}")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_filled.pdf")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(ctx.emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_fill() -> tuple[int, list[str]]:
            reader = PdfReader(str(src))
            form_fields = reader.get_fields() or {}
            field_names = list(form_fields.keys())
            writer = PdfWriter()
            for page in reader.pages:
                writer.add_page(page)
            # 只填充存在的字段
            values_to_set: dict[str, Any] = {}
            for name, value in fields.items():
                if name in form_fields:
                    values_to_set[name] = value
            if values_to_set:
                writer.update_page_form_field_values(
                    writer.pages[0],
                    values_to_set,
                )
            with open(out_path, "wb") as f:
                writer.write(f)
            return len(values_to_set), field_names

        try:
            _report(15, f"读取源 PDF：{src.name}，{len(fields)} 个待填字段…")
            filled_count, field_names = await asyncio.to_thread(_do_fill)
            await ctx.emit_progress(98, None, "校验输出 PDF…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 PDF 未生成")
            msg = f"表单填充完成：成功填充 {filled_count} 个字段（表单共 {len(field_names)} 个字段）"
            await ctx.emit_progress(100, None, msg)
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"PDF 表单填充失败: {exc}")


class _PdfPlaceholder(ToolHandler):
    is_real: bool = False
    engine_required: str | None = None
    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        return ToolRunResult(ok=False, error_message=f"工具 {self.handler_id} 暂未实现（占位）")


def register_pdf_tools() -> None:
    tool_registry.register(PdfMergeHandler())
    tool_registry.register(PdfSplitHandler())
    tool_registry.register(PdfEncryptHandler())
    tool_registry.register(PdfDecryptHandler())
    tool_registry.register(PdfRotateHandler())
    tool_registry.register(PdfDeletePageHandler())
    tool_registry.register(PdfExtractPageHandler())
    tool_registry.register(PdfCompressHandler())
    tool_registry.register(PdfToImageHandler())
    tool_registry.register(PdfReorderHandler())
    tool_registry.register(PdfAddWatermarkHandler())
    tool_registry.register(PdfToWordHandler())
    tool_registry.register(PdfToPptHandler())
    tool_registry.register(PdfSignHandler())
    tool_registry.register(PdfExtractTextHandler())
    tool_registry.register(PdfOcrHandler())
    tool_registry.register(PdfToExcelHandler())
    tool_registry.register(PdfFillFormHandler())
    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_PdfPlaceholder,),
            {"handler_id": pid, "category": "pdf", "title": title, "description": description},
        )
        tool_registry.register(cls())

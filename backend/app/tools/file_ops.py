from __future__ import annotations

import asyncio
import difflib
import hashlib
import os
import re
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


def _safe_output_path(ctx: TaskContext, name: str) -> Path:
    """将输出文件名 basename 化后拼接至 outputs_dir，防路径穿越。"""
    outputs_dir = Path(ctx.outputs_dir)
    safe_name = os.path.basename(str(name))
    return outputs_dir / safe_name


def _to_int(value: Any, default: int, minimum: int, maximum: int) -> int:
    """宽松转整数并夹在 [minimum, maximum] 区间内。"""
    try:
        n = int(value)
    except (TypeError, ValueError):
        n = default
    return max(minimum, min(maximum, n))


def _to_bool(value: Any, default: bool = False) -> bool:
    """兼容前端传入的 1/0、"true"/"false" 与布尔值。"""
    if isinstance(value, bool):
        return value
    if value is None:
        return default
    text = str(value).strip().lower()
    if text in ("1", "true", "yes", "on"):
        return True
    if text in ("0", "false", "no", "off", ""):
        return False
    return default


_MAX_TEXT_BYTES = 50 * 1024 * 1024


def _decode_text(path: Path, limit: int = _MAX_TEXT_BYTES) -> tuple[str | None, str | None]:
    """按 UTF-8 → GB18030 顺序解码文本文件，拒绝二进制与超大文件。"""
    try:
        size = path.stat().st_size
    except OSError as exc:
        return None, f"读取文件失败: {exc}"
    if size > limit:
        return None, f"文件过大（{size:,} bytes），超过 {limit // (1024 * 1024)}MB 文本处理上限"
    try:
        raw = path.read_bytes()
    except OSError as exc:
        return None, f"读取文件失败: {exc}"
    if b"\x00" in raw[:8192]:
        return None, "疑似二进制文件，不支持文本处理"
    for enc in ("utf-8-sig", "utf-8", "gb18030"):
        try:
            return raw.decode(enc), None
        except UnicodeDecodeError:
            continue
    return None, "无法识别文本编码（支持 UTF-8 / GB18030）"


def _safe_stem(name: str) -> str:
    """把文件名主干收敛为安全的输出片段。"""
    stem = re.sub(r"[^\w\-\u4e00-\u9fff]+", "_", Path(name).stem).strip("_")
    return (stem or "file")[:60]


def _task_tag(ctx: TaskContext, length: int = 8) -> str:
    """取任务 ID 的短标记，用于输出文件名去重（UUID 或字符串均可）。"""
    return str(ctx.task_id).replace("-", "")[:length]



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


class FileRenameHandler(ToolHandler):
    """按规则批量重命名上传文件，结果打包为 ZIP。"""

    handler_id: str = "file_rename"
    category: str = "file"
    title: str = "批量重命名"
    description: str = "按前缀/后缀、文件名查找替换和序号规则批量重命名，结果打包为 ZIP。"
    scope: str = (
        "适用：同一批文件的统一改名——加前缀/后缀、替换文件名中的片段、按序号补齐（如 IMG_001）。\n"
        "不适用：跨目录移动或复制、修改文件内容、递归处理整个目录树。\n"
        "输入：一个或多个上传文件；输出：重命名后的文件打包为 ZIP（含新旧文件名对照）。"
    )
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = [str(x) for x in (params.get("file_ids") or []) if str(x).strip()]
        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")

        prefix = str(params.get("prefix") or "")
        suffix = str(params.get("suffix") or "")
        find = str(params.get("find") or "")
        replace = str(params.get("replace") or "")
        indexed = _to_bool(params.get("index"), True)
        start = _to_int(params.get("start"), 1, 0, 999999)
        digits = _to_int(params.get("digits"), 3, 1, 6)

        await ctx.emit_progress(5, None, "校验上传文件…")
        resolved: list[Path] = []
        for fid in file_ids:
            src, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or src is None:
                return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")
            resolved.append(src)

        # 生成改名计划（同名自动追加序号避免覆盖）
        used: set[str] = set()
        plan: list[tuple[Path, str]] = []
        for i, src in enumerate(resolved):
            stem = src.stem.replace(find, replace) if find else src.stem
            new_stem = f"{prefix}{stem}"
            if indexed:
                new_stem += f"_{str(start + i).zfill(digits)}"
            new_stem += suffix
            new_name = f"{new_stem}{src.suffix}"
            dup = 2
            while new_name.lower() in used:
                new_name = f"{new_stem}({dup}){src.suffix}"
                dup += 1
            used.add(new_name.lower())
            plan.append((src, new_name))

        await ctx.emit_progress(15, None, f"共 {len(plan)} 个文件待重命名，开始复制…")
        tmp_dir = Path(ctx.outputs_dir) / f"_rename_{_task_tag(ctx)}"
        zip_path = _safe_output_path(ctx, f"renamed_{_task_tag(ctx)}.zip")

        def _copy_and_zip() -> None:
            os.makedirs(tmp_dir, exist_ok=True)
            try:
                for src, new_name in plan:
                    shutil.copy2(src, tmp_dir / new_name)
                with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                    for f in sorted(tmp_dir.iterdir()):
                        if f.is_file():
                            zf.write(f, arcname=f.name)
            finally:
                shutil.rmtree(tmp_dir, ignore_errors=True)

        try:
            await ctx.emit_progress(30, None, "复制并打包中…")
            await asyncio.to_thread(_copy_and_zip)
            if not zip_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 ZIP 未生成")
            await ctx.emit_progress(
                100,
                None,
                f"重命名完成：{len(plan)} 个文件，ZIP 大小 {zip_path.stat().st_size:,} bytes",
            )
            return ToolRunResult(
                ok=True,
                result_path=str(zip_path),
                result_json={
                    "files": len(plan),
                    "mapping": [{"from": src.name, "to": new} for src, new in plan],
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"批量重命名失败: {exc}")


class FileTextReplaceHandler(ToolHandler):
    """在文本文件中查找并替换字符串，支持正则与忽略大小写。"""

    handler_id: str = "file_text_replace"
    category: str = "file"
    title: str = "文本替换"
    description: str = "在文本文件中批量查找并替换字符串，支持正则与忽略大小写。"
    scope: str = (
        "适用：UTF-8 / GB18030 纯文本文件（txt、md、csv、json、log、html、xml、配置等）的批量替换。\n"
        "不适用：Word/PDF/图片/音视频等二进制内容；编码无法识别或超过 50MB 的文件。\n"
        "输入：一个或多个文本文件；输出：替换后的新文件（单个直接输出，多个打包 ZIP），原文件不受影响。"
    )
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = [str(x) for x in (params.get("file_ids") or []) if str(x).strip()]
        find = str(params.get("find") or "")
        replace = str(params.get("replace") or "")
        use_regex = _to_bool(params.get("use_regex"), False)
        ignore_case = _to_bool(params.get("ignore_case"), False)

        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")
        if not find:
            return ToolRunResult(ok=False, error_message="查找内容不能为空")

        flags = re.MULTILINE | (re.IGNORECASE if ignore_case else 0)
        compiled: re.Pattern[str] | None = None
        if use_regex:
            try:
                compiled = re.compile(find, flags)
            except re.error as exc:
                return ToolRunResult(ok=False, error_message=f"正则表达式无效: {exc}")

        await ctx.emit_progress(5, None, "校验上传文件…")
        resolved: list[Path] = []
        for fid in file_ids:
            src, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or src is None:
                return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")
            resolved.append(src)

        total = len(resolved)
        single = total == 1
        tmp_dir = Path(ctx.outputs_dir) / f"_replace_{_task_tag(ctx)}"
        zip_path = _safe_output_path(ctx, f"replaced_{_task_tag(ctx)}.zip")
        details: list[dict[str, Any]] = []
        total_hits = 0

        try:
            if not single:
                os.makedirs(tmp_dir, exist_ok=True)
            for idx, src in enumerate(resolved):
                await ctx.emit_progress(
                    10 + int(idx / total * 80),
                    None,
                    f"处理 {idx + 1}/{total}：{src.name}",
                )
                text, err = _decode_text(src)
                if err is not None:
                    return ToolRunResult(ok=False, error_message=f"{src.name}：{err}")

                if compiled is not None:
                    hits = len(compiled.findall(text))
                    new_text = compiled.sub(replace, text)
                else:
                    literal = re.compile(re.escape(find), flags)
                    hits = len(literal.findall(text))
                    new_text = literal.sub(lambda _m: replace, text)

                total_hits += hits
                detail_name = src.name if single else src.name
                out_path = _safe_output_path(ctx, detail_name) if single else tmp_dir / detail_name
                out_path.write_text(new_text, encoding="utf-8")
                details.append({"file": src.name, "replacements": hits})

            if single:
                result_path = _safe_output_path(ctx, resolved[0].name)
            else:
                def _pack() -> None:
                    with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
                        for f in sorted(tmp_dir.iterdir()):
                            if f.is_file():
                                zf.write(f, arcname=f.name)

                await asyncio.to_thread(_pack)
                result_path = zip_path

            await ctx.emit_progress(
                100,
                None,
                f"替换完成：{total} 个文件，共替换 {total_hits} 处",
            )
            return ToolRunResult(
                ok=True,
                result_path=str(result_path),
                result_json={
                    "files": total,
                    "replacements": total_hits,
                    "details": details,
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"文本替换失败: {exc}")
        finally:
            if not single:
                await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(tmp_dir))


class FileCompareHandler(ToolHandler):
    """对比两个文件：文本逐行 diff 或二进制逐字节校验。"""

    handler_id: str = "file_compare"
    category: str = "file"
    title: str = "文件对比"
    description: str = "对比两个文件的差异：文本逐行 diff 或二进制哈希校验。"
    scope: str = (
        "适用：两个文本文件逐行对比（代码、配置、日志、文案），或两个二进制文件一致性校验。\n"
        "不适用：整个目录的差异对比；超过 50MB 的文本（建议先用“文件哈希”快速判断）。\n"
        "输入：两个上传文件（第 1 个为 A，第 2 个为 B）；输出：差异报告 .diff 或一致性结论。"
    )
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = [str(x) for x in (params.get("file_ids") or []) if str(x).strip()]
        mode = str(params.get("mode") or "text").lower()
        ignore_ws = _to_bool(params.get("ignore_whitespace"), False)

        if len(file_ids) != 2:
            return ToolRunResult(ok=False, error_message="请选择两个文件（第 1 个为 A，第 2 个为 B）")
        if mode not in ("text", "bytes"):
            return ToolRunResult(ok=False, error_message="mode 必须是 text 或 bytes")

        await ctx.emit_progress(5, None, "校验上传文件…")
        paths: list[Path] = []
        for fid in file_ids:
            src, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or src is None:
                return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")
            paths.append(src)

        path_a, path_b = paths
        try:
            if mode == "bytes":
                await ctx.emit_progress(20, None, "计算两个文件的 SHA256…")

                async def _sha256(p: Path) -> str:
                    h = hashlib.sha256()
                    async with aiofiles.open(p, "rb") as fin:
                        while True:
                            chunk = await fin.read(1024 * 1024)
                            if not chunk:
                                break
                            h.update(chunk)
                    return h.hexdigest()

                digest_a = await _sha256(path_a)
                await ctx.emit_progress(60, None, "已计算文件 A，继续计算文件 B…")
                digest_b = await _sha256(path_b)
                size_a, size_b = path_a.stat().st_size, path_b.stat().st_size
                equal = size_a == size_b and digest_a == digest_b
                await ctx.emit_progress(100, None, "对比完成" if equal else "两个文件不一致")
                return ToolRunResult(
                    ok=True,
                    result_json={
                        "equal": equal,
                        "mode": "bytes",
                        "fileA": {"name": path_a.name, "size": size_a, "sha256": digest_a},
                        "fileB": {"name": path_b.name, "size": size_b, "sha256": digest_b},
                    },
                )

            await ctx.emit_progress(20, None, "读取文本内容…")
            text_a, err_a = _decode_text(path_a, limit=50 * 1024 * 1024)
            if err_a is not None:
                return ToolRunResult(ok=False, error_message=f"A（{path_a.name}）：{err_a}")
            text_b, err_b = _decode_text(path_b, limit=50 * 1024 * 1024)
            if err_b is not None:
                return ToolRunResult(ok=False, error_message=f"B（{path_b.name}）：{err_b}")

            lines_a = text_a.splitlines()
            lines_b = text_b.splitlines()
            if ignore_ws:
                lines_a = [line.strip() for line in lines_a if line.strip()]
                lines_b = [line.strip() for line in lines_b if line.strip()]

            await ctx.emit_progress(60, None, "生成差异报告…")
            diff_lines = list(
                difflib.unified_diff(
                    lines_a,
                    lines_b,
                    fromfile=path_a.name,
                    tofile=path_b.name,
                    lineterm="",
                )
            )
            equal = not diff_lines
            added = sum(1 for line in diff_lines if line.startswith("+") and not line.startswith("+++"))
            removed = sum(1 for line in diff_lines if line.startswith("-") and not line.startswith("---"))

            result_path: str | None = None
            if not equal:
                report_name = f"diff_{_safe_stem(path_a.name)}_vs_{_safe_stem(path_b.name)}_{_task_tag(ctx, 6)}.diff"
                report_path = _safe_output_path(ctx, report_name)
                report_path.write_text("\n".join(diff_lines), encoding="utf-8")
                result_path = str(report_path)

            await ctx.emit_progress(
                100,
                None,
                "两个文件内容一致" if equal else f"发现差异：新增 {added} 行，删除 {removed} 行",
            )
            return ToolRunResult(
                ok=True,
                result_path=result_path,
                result_json={
                    "equal": equal,
                    "mode": "text",
                    "added": added,
                    "removed": removed,
                    "fileA": {"name": path_a.name, "lines": len(lines_a)},
                    "fileB": {"name": path_b.name, "lines": len(lines_b)},
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"文件对比失败: {exc}")


# ---------------------------------------------------------------------------
# 注册函数
# ---------------------------------------------------------------------------
def register_file_tools() -> None:
    """注册文件类全部工具（6 个真实工具）。"""
    tool_registry.register(FileMergeHandler())
    tool_registry.register(FileSplitHandler())
    tool_registry.register(FileHashHandler())
    tool_registry.register(FileRenameHandler())
    tool_registry.register(FileTextReplaceHandler())
    tool_registry.register(FileCompareHandler())

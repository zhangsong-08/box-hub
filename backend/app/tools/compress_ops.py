from __future__ import annotations

import asyncio
import os
import shutil
import subprocess
import tarfile
import zipfile
from pathlib import Path
from typing import Any

from app.tools.registry import (
    TaskContext,
    ToolHandler,
    ToolRunResult,
    resolve_upload_path_or_error,
    tool_registry,
)

try:
    import pyzipper
    HAS_PYZIPPER = True
except ImportError:
    HAS_PYZIPPER = False

try:
    import py7zr
    HAS_PY7ZR = True
except ImportError:
    HAS_PY7ZR = False

_7Z_PATH = r"C:\Program Files\7-Zip\7z.exe"


_PLACEHOLDERS: list[tuple[str, str, str]] = [
]


def _safe_output_path(ctx: TaskContext, name: str) -> Path:
    outputs_dir = Path(ctx.outputs_dir)
    safe_name = os.path.basename(str(name))
    return outputs_dir / safe_name


def _make_thread_reporter(emit_progress, main_loop):
    def _report(pct_value: int, message: str | None = None) -> None:
        if main_loop is None:
            return
        try:
            future = asyncio.run_coroutine_threadsafe(emit_progress(pct_value, None, message), main_loop)
            future.result(timeout=2)
        except Exception:
            pass
    return _report


class ZipCreateHandler(ToolHandler):
    handler_id: str = "zip_create"
    category: str = "compress"
    title: str = "ZIP 打包"
    description: str = "将多份上传文件按顺序打包为单个 ZIP 压缩包。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = list(params.get("file_ids", []))
        output_name: str = str(params.get("output_name", "archive.zip"))
        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, output_name)
        total_size = sum(p.stat().st_size for p in paths)
        total = len(paths)
        await ctx.emit_progress(15, None, f"准备打包：{total} 个文件，合计 {total_size:,} bytes → {output_name}")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None
        _thread_report = _make_thread_reporter(ctx.emit_progress, main_loop)

        def _do_pack() -> tuple[int, int]:
            count = 0
            with zipfile.ZipFile(out_path, "w", zipfile.ZIP_DEFLATED) as zf:
                for idx, p in enumerate(paths):
                    zf.write(p, arcname=p.name)
                    count += 1
                    pct = 15 + int((idx + 1) / max(1, total) * 80)
                    _thread_report(pct, f"打包第 {idx+1}/{total} 个：{p.name}（{p.stat().st_size:,} bytes）")
            return count, out_path.stat().st_size

        try:
            await ctx.emit_progress(20, None, "开始写入 ZIP（ZIP_DEFLATED 压缩）…")
            n, out_size = await asyncio.to_thread(_do_pack)
            ratio = (1 - out_size / total_size) * 100 if total_size > 0 else 0
            await ctx.emit_progress(98, None, "校验输出 zip…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 zip 未生成")
            await ctx.emit_progress(100, None, f"打包完成：{n} 个条目，{total_size:,} → {out_size:,} bytes，节省 {ratio:.1f}%")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"ZIP 打包失败: {exc}")


class ZipExtractHandler(ToolHandler):
    handler_id: str = "zip_extract"
    category: str = "compress"
    title: str = "ZIP 解压"
    description: str = "解压上传的 ZIP 包，并将解压后的文件重新打包为 ZIP 返回。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        outputs_dir = Path(ctx.outputs_dir)
        stem = Path(src.name).stem
        extract_dir = outputs_dir / f"_extract_{stem}"
        out_zip = _safe_output_path(ctx, f"{stem}_extracted.zip")
        src_size = src.stat().st_size

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None
        _thread_report = _make_thread_reporter(ctx.emit_progress, main_loop)

        def _clean_and_mkdir() -> None:
            shutil.rmtree(str(extract_dir), ignore_errors=True)
            extract_dir.mkdir(parents=True, exist_ok=True)

        await asyncio.to_thread(_clean_and_mkdir)
        await ctx.emit_progress(12, None, f"源 ZIP {src.name}（{src_size:,} bytes），读取条目清单并解压…")

        def _do_extract() -> tuple[int, int]:
            count = 0
            skipped = 0
            with zipfile.ZipFile(src, "r") as zf:
                names = zf.namelist()
                total_entries = len(names)
                for idx, name in enumerate(names, start=1):
                    target = (extract_dir / name).resolve()
                    if extract_dir.resolve() not in target.parents and target != extract_dir.resolve():
                        skipped += 1
                        continue
                    zf.extract(name, extract_dir)
                    count += 1
                    pct = 12 + int(idx / max(1, total_entries) * 75)
                    if idx == 1 or idx == total_entries or idx % max(1, total_entries // 5) == 0:
                        _thread_report(pct, f"解压进度 {idx}/{total_entries} 条目（已跳过 {skipped} 个非法路径）")
            return count, skipped

        try:
            count, skipped = await asyncio.to_thread(_do_extract)
            await ctx.emit_progress(90, None, f"解压完成：{count} 个文件（跳过 {skipped} 个非法路径），正在重新打包…")

            def _repack() -> int:
                n = 0
                with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in extract_dir.rglob("*"):
                        if p.is_file():
                            arcname = p.relative_to(extract_dir).as_posix()
                            zf.write(p, arcname=arcname)
                            n += 1
                return n
            n2 = await asyncio.to_thread(_repack)
            await ctx.emit_progress(98, None, "校验重新打包的 zip…")
            if not out_zip.is_file():
                return ToolRunResult(ok=False, error_message="重打包输出 zip 未生成")
            await ctx.emit_progress(100, None, f"ZIP 解压→重打包完成：共 {n2} 个文件，结果 {out_zip.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_zip))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"ZIP 解压失败: {exc}")
        finally:
            await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(extract_dir))


class ZipPasswordHandler(ToolHandler):
    handler_id: str = "zip_password"
    category: str = "compress"
    title: str = "加密压缩"
    description: str = "将多份上传文件打包为带密码的 AES 加密 ZIP 压缩包。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        if not HAS_PYZIPPER:
            return ToolRunResult(ok=False, error_message="pyzipper 库未安装，无法使用加密压缩功能")
        file_ids: list[str] = list(params.get("file_ids", []))
        password: str = str(params.get("password", ""))
        output_name: str = str(params.get("output_name", "encrypted.zip"))
        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")
        if not password:
            return ToolRunResult(ok=False, error_message="password 不能为空")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, output_name)
        total = len(paths)
        await ctx.emit_progress(15, None, f"准备加密打包：{total} 个文件 → {output_name}")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None
        _thread_report = _make_thread_reporter(ctx.emit_progress, main_loop)

        def _do_pack() -> tuple[int, int]:
            count = 0
            with pyzipper.AESZipFile(out_path, "w", compression=pyzipper.ZIP_DEFLATED, encryption=pyzipper.WZ_AES) as zf:
                zf.setpassword(password.encode())
                for idx, p in enumerate(paths):
                    zf.write(p, arcname=p.name)
                    count += 1
                    pct = 15 + int((idx + 1) / max(1, total) * 80)
                    _thread_report(pct, f"加密打包第 {idx+1}/{total} 个：{p.name}")
            return count, out_path.stat().st_size

        try:
            await ctx.emit_progress(20, None, "开始写入 AES 加密 ZIP…")
            n, out_size = await asyncio.to_thread(_do_pack)
            await ctx.emit_progress(98, None, "校验输出 zip…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 zip 未生成")
            await ctx.emit_progress(100, None, f"加密打包完成：{n} 个条目，输出 {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"加密压缩失败: {exc}")


class TarCreateHandler(ToolHandler):
    handler_id: str = "tar_create"
    category: str = "compress"
    title: str = "TAR 打包"
    description: str = "创建 .tar / .tar.gz / .tar.bz2 / .tar.xz 包。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = list(params.get("file_ids", []))
        compression: str = str(params.get("compression", "gz")).lower()
        output_name: str = str(params.get("output_name", "archive.tar.gz"))
        if not file_ids:
            return ToolRunResult(ok=False, error_message="file_ids 不能为空")
        mode_map = {"none": "w", "gz": "w:gz", "bz2": "w:bz2", "xz": "w:xz"}
        if compression not in mode_map:
            return ToolRunResult(ok=False, error_message=f"compression 必须是以下之一: {', '.join(mode_map.keys())}")
        mode = mode_map[compression]

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, output_name)
        total = len(paths)
        await ctx.emit_progress(15, None, f"准备 TAR 打包：{total} 个文件，压缩方式={compression} → {output_name}")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None
        _thread_report = _make_thread_reporter(ctx.emit_progress, main_loop)

        def _do_pack() -> tuple[int, int]:
            count = 0
            with tarfile.open(out_path, mode) as tf:
                for idx, p in enumerate(paths):
                    tf.add(p, arcname=p.name)
                    count += 1
                    pct = 15 + int((idx + 1) / max(1, total) * 80)
                    _thread_report(pct, f"打包第 {idx+1}/{total} 个：{p.name}")
            return count, out_path.stat().st_size

        try:
            await ctx.emit_progress(20, None, f"开始写入 TAR 包（mode={mode}）…")
            n, out_size = await asyncio.to_thread(_do_pack)
            await ctx.emit_progress(98, None, "校验输出 tar 包…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 tar 包未生成")
            await ctx.emit_progress(100, None, f"TAR 打包完成：{n} 个条目，输出 {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"TAR 打包失败: {exc}")


class RarExtractHandler(ToolHandler):
    handler_id: str = "rar_extract"
    category: str = "compress"
    title: str = "RAR 解压"
    description: str = "解压 RAR 压缩包，并将解压后的文件重新打包为 ZIP 返回。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        outputs_dir = Path(ctx.outputs_dir)
        stem = Path(src.name).stem
        extract_dir = outputs_dir / f"_extract_{stem}"
        out_zip = _safe_output_path(ctx, f"{stem}_extracted.zip")

        await ctx.emit_progress(10, None, f"源 RAR {src.name}，使用 7z.exe 解压…")

        def _clean_and_mkdir() -> None:
            shutil.rmtree(str(extract_dir), ignore_errors=True)
            extract_dir.mkdir(parents=True, exist_ok=True)

        await asyncio.to_thread(_clean_and_mkdir)

        def _do_extract() -> tuple[bool, str]:
            try:
                result = subprocess.run(
                    [_7Z_PATH, "x", str(src), f"-o{extract_dir}", "-y"],
                    capture_output=True,
                    text=True,
                    timeout=300,
                )
                if result.returncode != 0:
                    return False, f"7z 返回码 {result.returncode}: {result.stderr[-500:]}"
                return True, ""
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)

        try:
            await ctx.emit_progress(30, None, "调用 7z.exe 解压 RAR…")
            ok, msg = await asyncio.to_thread(_do_extract)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"RAR 解压失败: {msg}")

            await ctx.emit_progress(70, None, "解压完成，正在重新打包为 ZIP…")

            def _repack() -> int:
                n = 0
                with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in extract_dir.rglob("*"):
                        if p.is_file():
                            arcname = p.relative_to(extract_dir).as_posix()
                            zf.write(p, arcname=arcname)
                            n += 1
                return n
            n2 = await asyncio.to_thread(_repack)
            await ctx.emit_progress(95, None, "校验重新打包的 zip…")
            if not out_zip.is_file():
                return ToolRunResult(ok=False, error_message="重打包输出 zip 未生成")
            await ctx.emit_progress(100, None, f"RAR 解压→重打包完成：共 {n2} 个文件，结果 {out_zip.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_zip))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"RAR 解压失败: {exc}")
        finally:
            await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(extract_dir))


class SevenZExtractHandler(ToolHandler):
    handler_id: str = "7z_extract"
    category: str = "compress"
    title: str = "7Z 解压"
    description: str = "解压 7z 压缩包，并将解压后的文件重新打包为 ZIP 返回。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        outputs_dir = Path(ctx.outputs_dir)
        stem = Path(src.name).stem
        extract_dir = outputs_dir / f"_extract_{stem}"
        out_zip = _safe_output_path(ctx, f"{stem}_extracted.zip")

        def _clean_and_mkdir() -> None:
            shutil.rmtree(str(extract_dir), ignore_errors=True)
            extract_dir.mkdir(parents=True, exist_ok=True)

        await asyncio.to_thread(_clean_and_mkdir)

        try:
            await ctx.emit_progress(15, None, f"源 7z {src.name}，使用 py7zr 解压…")

            def _do_extract_py7zr() -> tuple[bool, str]:
                try:
                    with py7zr.SevenZipFile(src, mode="r") as z:
                        z.extractall(path=extract_dir)
                    return True, ""
                except Exception as exc:  # noqa: BLE001
                    return False, str(exc)

            def _do_extract_7z() -> tuple[bool, str]:
                try:
                    result = subprocess.run(
                        [_7Z_PATH, "x", str(src), f"-o{extract_dir}", "-y"],
                        capture_output=True,
                        text=True,
                        timeout=300,
                    )
                    if result.returncode != 0:
                        return False, f"7z 返回码 {result.returncode}: {result.stderr[-500:]}"
                    return True, ""
                except Exception as exc:  # noqa: BLE001
                    return False, str(exc)

            if HAS_PY7ZR:
                ok, msg = await asyncio.to_thread(_do_extract_py7zr)
                if not ok:
                    # 回退到 7z.exe
                    await ctx.emit_progress(30, None, "py7zr 解压失败，回退到 7z.exe…")
                    ok, msg = await asyncio.to_thread(_do_extract_7z)
            else:
                ok, msg = await asyncio.to_thread(_do_extract_7z)

            if not ok:
                return ToolRunResult(ok=False, error_message=f"7z 解压失败: {msg}")

            await ctx.emit_progress(70, None, "解压完成，正在重新打包为 ZIP…")

            def _repack() -> int:
                n = 0
                with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in extract_dir.rglob("*"):
                        if p.is_file():
                            arcname = p.relative_to(extract_dir).as_posix()
                            zf.write(p, arcname=arcname)
                            n += 1
                return n
            n2 = await asyncio.to_thread(_repack)
            await ctx.emit_progress(95, None, "校验重新打包的 zip…")
            if not out_zip.is_file():
                return ToolRunResult(ok=False, error_message="重打包输出 zip 未生成")
            await ctx.emit_progress(100, None, f"7z 解压→重打包完成：共 {n2} 个文件，结果 {out_zip.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_zip))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"7z 解压失败: {exc}")
        finally:
            await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(extract_dir))


class ZipListHandler(ToolHandler):
    handler_id: str = "zip_list"
    category: str = "compress"
    title: str = "压缩包列表"
    description: str = "列出 ZIP 压缩包内所有文件的名称、大小与压缩后大小。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        out_path = _safe_output_path(ctx, f"{stem}_list.txt")

        await ctx.emit_progress(10, None, f"源 ZIP {src.name}，读取条目清单…")

        def _do_list() -> tuple[int, int]:
            with zipfile.ZipFile(src, "r") as zf:
                infos = zf.infolist()
                lines = [
                    f"{'名称':<50} {'原始大小':>12} {'压缩大小':>12}",
                    "-" * 76,
                ]
                total_orig = 0
                total_comp = 0
                for info in infos:
                    name = info.filename
                    if len(name) > 48:
                        name = name[:45] + "..."
                    lines.append(f"{name:<50} {info.file_size:>12,} {info.compress_size:>12,}")
                    total_orig += info.file_size
                    total_comp += info.compress_size
                lines.append("-" * 76)
                lines.append(f"{'合计':<50} {total_orig:>12,} {total_comp:>12,}")
            with open(out_path, "w", encoding="utf-8") as f:
                f.write("\n".join(lines))
            return len(infos), out_path.stat().st_size

        try:
            n, out_size = await asyncio.to_thread(_do_list)
            await ctx.emit_progress(98, None, "校验输出 txt…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出 txt 未生成")
            await ctx.emit_progress(100, None, f"列表完成：{n} 个条目 → {out_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"ZIP 列表失败: {exc}")


class TarExtractHandler(ToolHandler):
    handler_id: str = "tar_extract"
    category: str = "compress"
    title: str = "TAR 解压"
    description: str = "解压 .tar / .tar.gz / .tar.bz2 包，并重新打包为 ZIP 返回。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        outputs_dir = Path(ctx.outputs_dir)
        stem = Path(src.name).stem
        extract_dir = outputs_dir / f"_extract_{stem}"
        out_zip = _safe_output_path(ctx, f"{stem}_extracted.zip")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None
        _thread_report = _make_thread_reporter(ctx.emit_progress, main_loop)

        def _clean_and_mkdir() -> None:
            shutil.rmtree(str(extract_dir), ignore_errors=True)
            extract_dir.mkdir(parents=True, exist_ok=True)

        await asyncio.to_thread(_clean_and_mkdir)
        await ctx.emit_progress(12, None, f"源 TAR {src.name}，解压…")

        def _do_extract() -> tuple[int, int]:
            count = 0
            skipped = 0
            with tarfile.open(src, "r:*") as tf:
                members = tf.getmembers()
                total = len(members)
                for idx, member in enumerate(members, start=1):
                    target = (extract_dir / member.name).resolve()
                    if extract_dir.resolve() not in target.parents and target != extract_dir.resolve():
                        skipped += 1
                        continue
                    try:
                        tf.extract(member, extract_dir)
                        if member.isfile():
                            count += 1
                    except Exception:
                        skipped += 1
                    pct = 12 + int(idx / max(1, total) * 75)
                    if idx == 1 or idx == total or idx % max(1, total // 5) == 0:
                        _thread_report(pct, f"解压进度 {idx}/{total} 条目（已跳过 {skipped} 个非法路径）")
            return count, skipped

        try:
            count, skipped = await asyncio.to_thread(_do_extract)
            await ctx.emit_progress(90, None, f"解压完成：{count} 个文件（跳过 {skipped} 个非法路径），正在重新打包…")

            def _repack() -> int:
                n = 0
                with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in extract_dir.rglob("*"):
                        if p.is_file():
                            arcname = p.relative_to(extract_dir).as_posix()
                            zf.write(p, arcname=arcname)
                            n += 1
                return n
            n2 = await asyncio.to_thread(_repack)
            await ctx.emit_progress(98, None, "校验重新打包的 zip…")
            if not out_zip.is_file():
                return ToolRunResult(ok=False, error_message="重打包输出 zip 未生成")
            await ctx.emit_progress(100, None, f"TAR 解压→重打包完成：共 {n2} 个文件，结果 {out_zip.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_zip))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"TAR 解压失败: {exc}")
        finally:
            await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(extract_dir))


class _CompressPlaceholder(ToolHandler):
    is_real: bool = False
    engine_required: str | None = None
    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        return ToolRunResult(ok=False, error_message=f"工具 {self.handler_id} 暂未实现（占位）")


def register_compress_tools() -> None:
    tool_registry.register(ZipCreateHandler())
    tool_registry.register(ZipExtractHandler())
    tool_registry.register(ZipPasswordHandler())
    tool_registry.register(TarCreateHandler())
    tool_registry.register(RarExtractHandler())
    tool_registry.register(SevenZExtractHandler())
    tool_registry.register(ZipListHandler())
    tool_registry.register(TarExtractHandler())
    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_CompressPlaceholder,),
            {"handler_id": pid, "category": "compress", "title": title, "description": description},
        )
        tool_registry.register(cls())

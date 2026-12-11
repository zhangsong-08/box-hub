from __future__ import annotations

import asyncio
import os
import shutil
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from app.engines import get_ffmpeg_path
from app.tools.registry import (
    TaskContext,
    ToolHandler,
    ToolRunResult,
    resolve_upload_path_or_error,
    tool_registry,
)


_PLACEHOLDERS: list[tuple[str, str, str]] = [
]


_AUDIO_FORMATS: dict[str, tuple[str, str, int, str | None]] = {
    "mp3": ("libmp3lame", ".mp3", 192, None),
    "wav": ("pcm_s16le", ".wav", 0, None),
    "ogg": ("libvorbis", ".ogg", 192, None),
    "flac": ("flac", ".flac", 0, None),
    "aac": ("aac", ".aac", 192, None),
    "m4a": ("aac", ".m4a", 192, "ipod"),
}


def _safe_output_path(ctx: TaskContext, name: str) -> Path:
    outputs_dir = Path(ctx.outputs_dir)
    safe_name = os.path.basename(str(name))
    return outputs_dir / safe_name


async def _engine_available(name: str) -> bool:
    if name == "ffmpeg":
        return bool(get_ffmpeg_path())
    return bool(await asyncio.to_thread(shutil.which, name))


def _fmt_size(n: int) -> str:
    return f"{n:,} bytes"


# ---------------------------------------------------------------------------
class MediaMp4ToMp3Handler(ToolHandler):
    handler_id: str = "media_mp4_to_mp3"
    category: str = "media"
    title: str = "MP4 转 MP3"
    description: str = "从 MP4 视频中抽取音轨，编码为 libmp3lame 输出 MP3。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_id: str = str(params.get("file_id", ""))
        try:
            bitrate_kbps = int(params.get("bitrate_kbps", 192))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="bitrate_kbps 必须是整数")
        if bitrate_kbps < 32 or bitrate_kbps > 512:
            return ToolRunResult(ok=False, error_message="bitrate_kbps 必须在 32-512 之间（kbps）")
        output_name: str | None = params.get("output_name")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        if output_name:
            out_path = _safe_output_path(ctx, output_name)
        else:
            out_path = _safe_output_path(ctx, f"{Path(src.name).stem}.mp3")

        await ctx.emit_progress(15, None, f"源文件 {src.name}（{_fmt_size(src.stat().st_size)}），目标码率 {bitrate_kbps}kbps")

        args = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-vn", "-acodec", "libmp3lame", "-b:a", f"{bitrate_kbps}k",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(25, None, "启动 ffmpeg 子进程（MP4 音轨抽取+MP3 编码）…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await ctx.emit_progress(50, None, "ffmpeg 编码中，请等待…（长时间任务属正常现象）")
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-500:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 执行失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(90, None, "编码完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"MP3 生成成功，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（MP4 转 MP3）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"MP4 转 MP3 失败: {exc}")


class MediaVideoCompressHandler(ToolHandler):
    handler_id: str = "media_video_compress"
    category: str = "media"
    title: str = "视频压缩"
    description: str = "使用 libx264 CRF 模式压缩 MP4 视频。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_id: str = str(params.get("file_id", ""))
        try:
            crf = int(params.get("crf", 24))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="crf 必须是整数")
        output_name: str | None = params.get("output_name")
        if not (18 <= crf <= 32):
            return ToolRunResult(ok=False, error_message="crf 必须在 18-32 之间（数字越小画质越好）")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        src_size = src.stat().st_size
        if output_name:
            out_path = _safe_output_path(ctx, output_name)
        else:
            stem = Path(src.name).stem
            suffix = Path(src.name).suffix or ".mp4"
            out_path = _safe_output_path(ctx, f"{stem}_compressed{suffix}")

        await ctx.emit_progress(15, None, f"源文件 {src.name}（{_fmt_size(src_size)}），CRF={crf}，音频 AAC 128kbps")
        args = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-c:v", "libx264", "-crf", str(crf),
            "-c:a", "aac", "-b:a", "128k",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(25, None, "启动 ffmpeg：libx264 转码中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await ctx.emit_progress(55, None, "ffmpeg 视频编码中，请等待…（大文件可能耗时数分钟）")
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-500:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 执行失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "编码完成，校验输出并计算压缩率…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            out_size = out_path.stat().st_size
            ratio = (1 - out_size / src_size) * 100 if src_size > 0 else 0
            await ctx.emit_progress(100, None, f"压缩完成：{_fmt_size(src_size)} → {_fmt_size(out_size)}，节省 {ratio:.1f}%")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（视频压缩）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"视频压缩失败: {exc}")


class MediaAudioConvertHandler(ToolHandler):
    handler_id: str = "media_audio_convert"
    category: str = "media"
    title: str = "音频格式转换"
    description: str = "MP3 / WAV / OGG / FLAC / AAC / M4A 等常见音频格式互相转换，可自定义码率。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_id: str = str(params.get("file_id", ""))
        to_format: str = str(params.get("to_format", "")).lower()
        bitrate_kbps_raw = params.get("bitrate_kbps")
        if to_format not in _AUDIO_FORMATS:
            return ToolRunResult(ok=False, error_message=f"to_format 必须是以下之一: {', '.join(sorted(_AUDIO_FORMATS.keys()))}")
        codec, suffix, default_br, force_fmt = _AUDIO_FORMATS[to_format]
        try:
            bitrate_kbps: int = int(bitrate_kbps_raw) if bitrate_kbps_raw not in (None, "", 0) else default_br
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="bitrate_kbps 必须是整数")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        src_size = src.stat().st_size
        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}{suffix}")
        br_text = f"{bitrate_kbps}kbps" if bitrate_kbps > 0 else "无损/默认"
        await ctx.emit_progress(15, None, f"源格式 {Path(src.name).suffix[1:].upper() or 'AUTO'} → 目标 {to_format.upper()}，codec={codec}，码率 {br_text}")

        args: list[str] = [ffmpeg_bin, "-y", "-i", str(src), "-acodec", codec]
        if bitrate_kbps > 0:
            args += ["-b:a", f"{bitrate_kbps}k"]
        if force_fmt:
            args += ["-f", force_fmt]
        args.append(str(out_path))

        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(25, None, "启动 ffmpeg：音频重编码中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await ctx.emit_progress(60, None, "ffmpeg 编码中，请等待…")
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 执行失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "编码完成，校验输出…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="转换后文件为空，请检查输入音频或格式兼容性。")
            out_size = out_path.stat().st_size
            await ctx.emit_progress(100, None, f"转换完成：{_fmt_size(src_size)} → {_fmt_size(out_size)}，输出 {out_path.name}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（音频转换）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"音频格式转换失败: {exc}")


class MediaAddWatermarkHandler(ToolHandler):
    handler_id: str = "media_add_watermark"
    category: str = "media"
    title: str = "视频水印"
    description: str = "为视频添加文字水印，支持自定义位置、字号与颜色。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_id: str = str(params.get("file_id", ""))
        watermark_text: str = str(params.get("watermark_text", ""))
        position: str = str(params.get("position", "center"))
        try:
            font_size = int(params.get("font_size", 24))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="font_size 必须是整数")
        font_color: str = str(params.get("font_color", "white"))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if not watermark_text:
            return ToolRunResult(ok=False, error_message="watermark_text 不能为空")

        pos_map = {
            "center": "x=(w-text_w)/2:y=(h-text_h)/2",
            "top-left": "x=10:y=10",
            "top-right": "x=w-text_w-10:y=10",
            "bottom-left": "x=10:y=h-text_h-10",
            "bottom-right": "x=w-text_w-10:y=h-text_h-10",
        }
        if position not in pos_map:
            return ToolRunResult(ok=False, error_message=f"position 必须是以下之一: {', '.join(pos_map.keys())}")
        pos = pos_map[position]

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".mp4"
        out_path = _safe_output_path(ctx, f"{stem}_watermarked{suffix}")

        # 转义 watermark_text 以适配 ffmpeg drawtext
        escaped = watermark_text.replace("\\", "\\\\").replace(":", "\\:").replace("'", "\\'")

        await ctx.emit_progress(15, None, f"源文件 {src.name}，水印文字：{watermark_text}，位置：{position}")
        args = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-vf", f"drawtext=text='{escaped}':fontsize={font_size}:fontcolor={font_color}:{pos}",
            "-c:a", "copy",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(25, None, "启动 ffmpeg：drawtext 滤镜添加水印…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await ctx.emit_progress(55, None, "ffmpeg 处理中，请等待…")
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 执行失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "编码完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"水印添加完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（视频水印）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"视频水印失败: {exc}")


class MediaAudioMixHandler(ToolHandler):
    handler_id: str = "media_audio_mix"
    category: str = "media"
    title: str = "音频混流"
    description: str = "将多路音频文件混合为一路输出（MP3）。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_ids: list[str] = list(params.get("file_ids", []))
        if len(file_ids) < 2:
            return ToolRunResult(ok=False, error_message="file_ids 至少需要 2 个音频文件")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, "mixed.mp3")
        n = len(paths)
        await ctx.emit_progress(15, None, f"准备混流：{n} 个音频 → mixed.mp3")

        args: list[str] = [ffmpeg_bin, "-y"]
        for p in paths:
            args += ["-i", str(p)]
        args += ["-filter_complex", f"amix=inputs={n}:duration=longest", str(out_path)]

        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, "启动 ffmpeg：amix 混流中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            await ctx.emit_progress(60, None, "ffmpeg 混流处理中，请等待…")
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 执行失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "混流完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"音频混流完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（音频混流）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"音频混流失败: {exc}")


class MediaVideoToGifHandler(ToolHandler):
    handler_id: str = "media_video_to_gif"
    category: str = "media"
    title: str = "视频转GIF"
    description: str = "将视频转为高质量 GIF，使用 palettegen+paletteuse 双 pass 优化。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_id: str = str(params.get("file_id", ""))
        try:
            fps = int(params.get("fps", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="fps 必须是整数")
        try:
            scale = int(params.get("scale", 480))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="scale 必须是整数")
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if fps <= 0:
            return ToolRunResult(ok=False, error_message="fps 必须大于 0")
        if scale <= 0:
            return ToolRunResult(ok=False, error_message="scale 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        out_path = _safe_output_path(ctx, f"{stem}.gif")
        palette_path = _safe_output_path(ctx, f"{stem}_palette.png")

        await ctx.emit_progress(10, None, f"源文件 {src.name}，fps={fps}，宽度={scale}px")

        # Step 1: 生成调色板
        args1 = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-vf", f"fps={fps},scale={scale}:-1:flags=lanczos,palettegen",
            str(palette_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(20, None, "Step 1/2：生成调色板（palettegen）…")
            proc = await asyncio.create_subprocess_exec(
                *args1, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg palettegen 失败(rc={proc.returncode}): {err_tail}")

            # Step 2: 使用调色板生成 GIF
            args2 = [
                ffmpeg_bin, "-y", "-i", str(src), "-i", str(palette_path),
                "-lavfi", f"fps={fps},scale={scale}:-1:flags=lanczos[x];[x][1:v]paletteuse",
                str(out_path),
            ]
            await ctx.emit_progress(60, None, "Step 2/2：应用调色板生成 GIF（paletteuse）…")
            proc = await asyncio.create_subprocess_exec(
                *args2, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg paletteuse 失败(rc={proc.returncode}): {err_tail}")

            await ctx.emit_progress(92, None, "GIF 生成完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            # 清理调色板临时文件
            try:
                palette_path.unlink(missing_ok=True)
            except Exception:
                pass
            await ctx.emit_progress(100, None, f"GIF 转换完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（视频转 GIF）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"视频转 GIF 失败: {exc}")


class MediaVideoCutHandler(ToolHandler):
    handler_id: str = "media_video_cut"
    category: str = "media"
    title: str = "视频剪辑"
    description: str = "按起止时间截取视频片段，优先 stream copy，失败则转码。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用（请先安装 ffmpeg 并加入 PATH）")
        file_id: str = str(params.get("file_id", ""))
        start_time: str = str(params.get("start_time", ""))
        end_time: str = str(params.get("end_time", ""))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if not start_time or not end_time:
            return ToolRunResult(ok=False, error_message="start_time 和 end_time 不能为空")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".mp4"
        out_path = _safe_output_path(ctx, f"{stem}_cut{suffix}")

        await ctx.emit_progress(15, None, f"源文件 {src.name}，截取 {start_time} → {end_time}")

        async def _run_ffmpeg(args: list[str]) -> tuple[int, str]:
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            return proc.returncode or 0, stderr.decode("utf-8", errors="replace")

        try:
            await ctx.emit_progress(30, None, "尝试 stream copy 截取…")
            copy_args = [
                ffmpeg_bin, "-y",
                "-ss", start_time, "-to", end_time,
                "-i", str(src),
                "-c", "copy",
                str(out_path),
            ]
            rc, stderr = await _run_ffmpeg(copy_args)
            if rc != 0 or not out_path.is_file() or out_path.stat().st_size <= 0:
                await ctx.emit_progress(50, None, "stream copy 失败，回退转码（libx264/aac）…")
                if out_path.is_file():
                    try:
                        out_path.unlink()
                    except Exception:
                        pass
                transcode_args = [
                    ffmpeg_bin, "-y",
                    "-ss", start_time, "-to", end_time,
                    "-i", str(src),
                    "-c:v", "libx264", "-c:a", "aac",
                    str(out_path),
                ]
                rc, stderr = await _run_ffmpeg(transcode_args)
                if rc != 0:
                    err_tail = stderr[-600:]
                    return ToolRunResult(ok=False, error_message=f"ffmpeg 剪辑失败(rc={rc}): {err_tail}")

            await ctx.emit_progress(92, None, "剪辑完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"视频剪辑完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（视频剪辑）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"视频剪辑失败: {exc}")


class MediaVideoConcatHandler(ToolHandler):
    handler_id: str = "media_video_concat"
    category: str = "media"
    title: str = "视频拼接"
    description: str = "将多段视频按顺序拼接为单个 MP4（concat demuxer）。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_ids: list[str] = list(params.get("file_ids", []))
        if len(file_ids) < 2:
            return ToolRunResult(ok=False, error_message="file_ids 至少需要 2 个视频文件")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, "concatenated.mp4")
        n = len(paths)

        # 创建 concat 列表文件
        list_path = Path(tempfile.mktemp(suffix=".txt"))
        try:
            with open(list_path, "w", encoding="utf-8") as f:
                for p in paths:
                    # concat demuxer 需要正斜杠路径
                    f.write(f"file '{str(p).replace(chr(92), '/')}'\n")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"创建 concat 列表失败: {exc}")

        await ctx.emit_progress(15, None, f"准备拼接：{n} 个视频 → concatenated.mp4")
        args = [
            ffmpeg_bin, "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(list_path),
            "-c", "copy",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, "启动 ffmpeg：concat demuxer 拼接中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 拼接失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "拼接完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"视频拼接完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（视频拼接）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"视频拼接失败: {exc}")
        finally:
            try:
                list_path.unlink(missing_ok=True)
            except Exception:
                pass


class MediaVideoRotateHandler(ToolHandler):
    handler_id: str = "media_video_rotate"
    category: str = "media"
    title: str = "视频旋转"
    description: str = "旋转或翻转视频画面（顺时针90/逆时针90/水平翻转/垂直翻转）。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_id: str = str(params.get("file_id", ""))
        mode: str = str(params.get("mode", "clockwise90"))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        mode_map = {
            "clockwise90": "transpose=1",
            "counterclockwise90": "transpose=2",
            "horizontal_flip": "hflip",
            "vertical_flip": "vflip",
        }
        if mode not in mode_map:
            return ToolRunResult(ok=False, error_message=f"mode 必须是以下之一: {', '.join(mode_map.keys())}")
        vf = mode_map[mode]

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".mp4"
        out_path = _safe_output_path(ctx, f"{stem}_rotated{suffix}")

        await ctx.emit_progress(15, None, f"源文件 {src.name}，模式={mode}")
        args = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-vf", vf,
            "-c:a", "copy",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, f"启动 ffmpeg：{vf} 滤镜处理中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 旋转失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "旋转完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"视频旋转完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（视频旋转）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"视频旋转失败: {exc}")


class MediaGifMakeHandler(ToolHandler):
    handler_id: str = "media_gif_make"
    category: str = "media"
    title: str = "GIF 生成"
    description: str = "从视频指定时间段生成高质量 GIF（palettegen+paletteuse）。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_id: str = str(params.get("file_id", ""))
        start_time: str = str(params.get("start_time", "0"))
        duration: str = str(params.get("duration", "5"))
        try:
            fps = int(params.get("fps", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="fps 必须是整数")
        try:
            scale = int(params.get("scale", 480))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="scale 必须是整数")
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if fps <= 0:
            return ToolRunResult(ok=False, error_message="fps 必须大于 0")
        if scale <= 0:
            return ToolRunResult(ok=False, error_message="scale 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        out_path = _safe_output_path(ctx, f"{stem}.gif")
        palette_path = _safe_output_path(ctx, f"{stem}_palette.png")

        await ctx.emit_progress(10, None, f"源文件 {src.name}，{start_time} 起持续 {duration}s，fps={fps}，宽度={scale}px")

        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(20, None, "Step 1/2：生成调色板（palettegen）…")
            args1 = [
                ffmpeg_bin, "-y",
                "-ss", start_time, "-t", duration,
                "-i", str(src),
                "-vf", f"fps={fps},scale={scale}:-1:flags=lanczos,palettegen",
                str(palette_path),
            ]
            proc = await asyncio.create_subprocess_exec(
                *args1, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg palettegen 失败(rc={proc.returncode}): {err_tail}")

            await ctx.emit_progress(60, None, "Step 2/2：应用调色板生成 GIF（paletteuse）…")
            args2 = [
                ffmpeg_bin, "-y",
                "-ss", start_time, "-t", duration,
                "-i", str(src), "-i", str(palette_path),
                "-lavfi", f"fps={fps},scale={scale}:-1:flags=lanczos[x];[x][1:v]paletteuse",
                str(out_path),
            ]
            proc = await asyncio.create_subprocess_exec(
                *args2, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg paletteuse 失败(rc={proc.returncode}): {err_tail}")

            await ctx.emit_progress(92, None, "GIF 生成完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            try:
                palette_path.unlink(missing_ok=True)
            except Exception:
                pass
            await ctx.emit_progress(100, None, f"GIF 生成完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（GIF 生成）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"GIF 生成失败: {exc}")


class MediaAudioCutHandler(ToolHandler):
    handler_id: str = "media_audio_cut"
    category: str = "media"
    title: str = "音频剪辑"
    description: str = "按起止时间截取音频片段（stream copy）。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_id: str = str(params.get("file_id", ""))
        start_time: str = str(params.get("start_time", ""))
        end_time: str = str(params.get("end_time", ""))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if not start_time or not end_time:
            return ToolRunResult(ok=False, error_message="start_time 和 end_time 不能为空")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".mp3"
        out_path = _safe_output_path(ctx, f"{stem}_cut{suffix}")

        await ctx.emit_progress(15, None, f"源文件 {src.name}，截取 {start_time} → {end_time}")
        args = [
            ffmpeg_bin, "-y",
            "-ss", start_time, "-to", end_time,
            "-i", str(src),
            "-c", "copy",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, "启动 ffmpeg：音频截取中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 剪辑失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "剪辑完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"音频剪辑完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（音频剪辑）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"音频剪辑失败: {exc}")


class MediaAudioConcatHandler(ToolHandler):
    handler_id: str = "media_audio_concat"
    category: str = "media"
    title: str = "音频拼接"
    description: str = "将多段音频按顺序拼接为单个 MP3（concat demuxer）。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_ids: list[str] = list(params.get("file_ids", []))
        if len(file_ids) < 2:
            return ToolRunResult(ok=False, error_message="file_ids 至少需要 2 个音频文件")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, "concatenated.mp3")
        n = len(paths)

        list_path = Path(tempfile.mktemp(suffix=".txt"))
        try:
            with open(list_path, "w", encoding="utf-8") as f:
                for p in paths:
                    f.write(f"file '{str(p).replace(chr(92), '/')}'\n")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"创建 concat 列表失败: {exc}")

        await ctx.emit_progress(15, None, f"准备拼接：{n} 个音频 → concatenated.mp3")
        args = [
            ffmpeg_bin, "-y",
            "-f", "concat", "-safe", "0",
            "-i", str(list_path),
            "-c", "copy",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, "启动 ffmpeg：音频拼接中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 拼接失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "拼接完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"音频拼接完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（音频拼接）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"音频拼接失败: {exc}")
        finally:
            try:
                list_path.unlink(missing_ok=True)
            except Exception:
                pass


class MediaSubtitleBurnHandler(ToolHandler):
    handler_id: str = "media_subtitle_burn"
    category: str = "media"
    title: str = "字幕烧录"
    description: str = "将 SRT 字幕烧录到视频画面，支持自定义字号。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_id: str = str(params.get("file_id", ""))
        subtitle_file_id: str = str(params.get("subtitle_file_id", ""))
        try:
            font_size = int(params.get("font_size", 24))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="font_size 必须是整数")
        if not file_id or not subtitle_file_id:
            return ToolRunResult(ok=False, error_message="file_id 和 subtitle_file_id 不能为空")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "视频文件解析失败")
        srt, err = resolve_upload_path_or_error(ctx, subtitle_file_id)
        if err is not None or srt is None:
            return ToolRunResult(ok=False, error_message=err or "字幕文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".mp4"
        out_path = _safe_output_path(ctx, f"{stem}_subtitled{suffix}")

        # Windows 路径转义：反斜杠 → 正斜杠，冒号 → \:
        srt_escaped = str(srt).replace("\\", "/").replace(":", r"\:")
        vf = f"subtitles={srt_escaped}:force_style='FontSize={font_size}'"

        await ctx.emit_progress(15, None, f"源文件 {src.name}，字幕 {srt.name}，字号 {font_size}")
        args = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-vf", vf,
            "-c:a", "copy",
            str(out_path),
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, "启动 ffmpeg：字幕烧录中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 字幕烧录失败(rc={proc.returncode}): {err_tail}")
            await ctx.emit_progress(92, None, "字幕烧录完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"字幕烧录完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（字幕烧录）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"字幕烧录失败: {exc}")


class MediaFormatConvertHandler(ToolHandler):
    handler_id: str = "media_format_convert"
    category: str = "media"
    title: str = "容器转换"
    description: str = "mp4 / mov / mkv / avi / webm 容器互转，优先 stream copy。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_id: str = str(params.get("file_id", ""))
        to_format: str = str(params.get("to_format", "")).lower()
        valid_formats = {"mp4", "mov", "mkv", "avi", "webm"}
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if to_format not in valid_formats:
            return ToolRunResult(ok=False, error_message=f"to_format 必须是以下之一: {', '.join(sorted(valid_formats))}")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        out_path = _safe_output_path(ctx, f"{stem}.{to_format}")

        await ctx.emit_progress(15, None, f"源文件 {src.name} → {to_format.upper()}")

        async def _run_ffmpeg(args: list[str]) -> tuple[int, str]:
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            return proc.returncode or 0, stderr.decode("utf-8", errors="replace")

        try:
            await ctx.emit_progress(30, None, "尝试 stream copy 转换容器…")
            copy_args = [
                ffmpeg_bin, "-y", "-i", str(src),
                "-c", "copy",
                str(out_path),
            ]
            rc, stderr = await _run_ffmpeg(copy_args)
            if rc != 0 or not out_path.is_file() or out_path.stat().st_size <= 0:
                await ctx.emit_progress(50, None, "stream copy 失败，回退转码（libx264/aac）…")
                if out_path.is_file():
                    try:
                        out_path.unlink()
                    except Exception:
                        pass
                transcode_args = [
                    ffmpeg_bin, "-y", "-i", str(src),
                    "-c:v", "libx264", "-c:a", "aac",
                    str(out_path),
                ]
                rc, stderr = await _run_ffmpeg(transcode_args)
                if rc != 0:
                    err_tail = stderr[-600:]
                    return ToolRunResult(ok=False, error_message=f"ffmpeg 转换失败(rc={rc}): {err_tail}")

            await ctx.emit_progress(92, None, "转换完成，校验输出文件…")
            if not out_path.is_file() or out_path.stat().st_size <= 0:
                return ToolRunResult(ok=False, error_message="ffmpeg 返回成功但输出文件为空")
            await ctx.emit_progress(100, None, f"容器转换完成，输出 {_fmt_size(out_path.stat().st_size)}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except asyncio.TimeoutError:
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（容器转换）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"容器转换失败: {exc}")


class MediaExtractFrameHandler(ToolHandler):
    handler_id: str = "media_extract_frame"
    category: str = "media"
    title: str = "抽帧"
    description: str = "按时间间隔抽取视频帧为 PNG，并打包为 ZIP 返回。"
    is_real: bool = True
    engine_required: str = "ffmpeg"

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        ffmpeg_bin = get_ffmpeg_path()
        if not ffmpeg_bin:
            return ToolRunResult(ok=False, error_message="引擎 ffmpeg 不可用")
        file_id: str = str(params.get("file_id", ""))
        try:
            interval = float(params.get("interval", 1))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="interval 必须是数字")
        try:
            max_frames = int(params.get("max_frames", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="max_frames 必须是整数")
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if interval <= 0:
            return ToolRunResult(ok=False, error_message="interval 必须大于 0")
        if max_frames <= 0:
            return ToolRunResult(ok=False, error_message="max_frames 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        outputs_dir = Path(ctx.outputs_dir)
        frame_dir = outputs_dir / f"_frames_{stem}"
        out_zip = _safe_output_path(ctx, f"{stem}_frames.zip")

        await asyncio.to_thread(lambda d: os.makedirs(d, exist_ok=True), str(frame_dir))
        frame_pattern = str(frame_dir / "frame_%04d.png")

        await ctx.emit_progress(15, None, f"源文件 {src.name}，每 {interval}s 抽 1 帧，最多 {max_frames} 帧")
        args = [
            ffmpeg_bin, "-y", "-i", str(src),
            "-vf", f"fps=1/{interval}",
            "-frames:v", str(max_frames),
            frame_pattern,
        ]
        proc: asyncio.subprocess.Process | None = None
        try:
            await ctx.emit_progress(30, None, "启动 ffmpeg：抽帧中…")
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _stdout, stderr = await proc.communicate()
            if proc.returncode != 0:
                err_tail = stderr.decode("utf-8", errors="replace")[-600:]
                return ToolRunResult(ok=False, error_message=f"ffmpeg 抽帧失败(rc={proc.returncode}): {err_tail}")

            await ctx.emit_progress(70, None, "抽帧完成，打包为 ZIP…")

            def _pack() -> int:
                n = 0
                with zipfile.ZipFile(out_zip, "w", zipfile.ZIP_DEFLATED) as zf:
                    for p in sorted(frame_dir.glob("frame_*.png")):
                        zf.write(p, arcname=p.name)
                        n += 1
                return n

            n_frames = await asyncio.to_thread(_pack)
            if n_frames == 0:
                return ToolRunResult(ok=False, error_message="未抽取到任何帧")
            await ctx.emit_progress(92, None, "校验输出 ZIP…")
            if not out_zip.is_file():
                return ToolRunResult(ok=False, error_message="输出 zip 未生成")
            await ctx.emit_progress(100, None, f"抽帧完成：{n_frames} 帧 → {out_zip.stat().st_size:,} bytes")
            return ToolRunResult(ok=True, result_path=str(out_zip))
        except asyncio.TimeoutError:
            if proc is not None and proc.returncode is None:
                try: proc.kill()
                except Exception: pass
            return ToolRunResult(ok=False, error_message="ffmpeg 执行超时（抽帧）")
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"抽帧失败: {exc}")
        finally:
            await asyncio.to_thread(lambda d: shutil.rmtree(d, ignore_errors=True), str(frame_dir))


# ---------------------------------------------------------------------------
# 网易云音乐 NCM 解密
# ---------------------------------------------------------------------------
_NCM_CORE_KEY = bytes.fromhex("687a4852416d736f356b496e62617857")  # hzHRAmso5kInbaxW
_NCM_META_KEY = bytes.fromhex("2331346C6A6B5F215C5D2630553C2728")  # #14ljk_!\]&0U<'(
_NCM_MAGIC = b"CTENFDAM"


def _pkcs7_unpad(data: bytes) -> bytes:
    if not data:
        return data
    pad_len = data[-1]
    if 1 <= pad_len <= 16 and data[-pad_len:] == bytes([pad_len]) * pad_len:
        return data[:-pad_len]
    return data


def _aes_ecb_decrypt(key: bytes, data: bytes) -> bytes:
    from Crypto.Cipher import AES
    cipher = AES.new(key, AES.MODE_ECB)
    return _pkcs7_unpad(cipher.decrypt(data))


def _sniff_audio_ext(data: bytes) -> str:
    if data[:3] == b"ID3" or (len(data) >= 2 and data[0] == 0xFF and (data[1] & 0xE0) == 0xE0):
        return "mp3"
    if data[:4] == b"fLaC":
        return "flac"
    if data[:4] == b"OggS":
        return "ogg"
    if data[:4] == b"RIFF" and data[8:12] == b"WAVE":
        return "wav"
    return "mp3"


class MediaNcmDecryptHandler(ToolHandler):
    handler_id: str = "media_ncm_decrypt"
    category: str = "media"
    title: str = "网易云音乐解密"
    description: str = "将网易云加密音乐文件 (.ncm) 解密为原始 MP3/FLAC。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        output_name: str | None = params.get("output_name")

        await ctx.emit_progress(5, None, "读取加密文件…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        raw = await asyncio.to_thread(src.read_bytes)
        if len(raw) < 10 or raw[:8] != _NCM_MAGIC:
            return ToolRunResult(ok=False, error_message="不是有效的 NCM 文件（魔术头不匹配）")

        try:
            await ctx.emit_progress(20, None, "解密中（使用 libtakiyasha）…")
            from libtakiyasha import NCM
            ncm = NCM.open(str(src), core_key=_NCM_CORE_KEY)
            audio = await asyncio.to_thread(ncm.read)
            ncm.close()
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"NCM 解密失败: {exc}")

        fmt = _sniff_audio_ext(audio[:16])
        out_path = _safe_output_path(ctx, output_name or f"{Path(src.name).stem}.{fmt}")
        await asyncio.to_thread(out_path.write_bytes, audio)
        await ctx.emit_progress(100, None, f"解密完成 → {out_path.name}（{out_path.stat().st_size:,} bytes）")
        return ToolRunResult(ok=True, result_path=str(out_path))


# ---------------------------------------------------------------------------
# 酷狗音乐 KGM/KGMA/VPR 解密
# ---------------------------------------------------------------------------
_KGM_HEADER = bytes([
    0x7C, 0xD5, 0x32, 0xEB, 0x86, 0x02, 0x7F, 0x4B,
    0xA8, 0xAF, 0xA6, 0x8E, 0x0F, 0xFF, 0x99, 0x14,
])
_VPR_HEADER = bytes([
    0x05, 0x28, 0xBC, 0x96, 0xE9, 0xE4, 0x5A, 0x43,
    0x91, 0xAA, 0xBD, 0xD0, 0x7A, 0xF5, 0x36, 0x31,
])
_VPR_MASK_DIFF = bytes([
    0x25, 0xDF, 0xE8, 0xA6, 0x75, 0x1E, 0x75, 0x0E,
    0x2F, 0x80, 0xF3, 0x2D, 0xB8, 0xB6, 0xE3, 0x11,
    0x00,
])
_MASK_V2_PREDEF = bytes([
    0xB8, 0xD5, 0x3D, 0xB2, 0xE9, 0xAF, 0x78, 0x8C,
    0x83, 0x33, 0x71, 0x51, 0x76, 0xA0, 0xCD, 0x37,
    0x2F, 0x3E, 0x35, 0x8D, 0xA9, 0xBE, 0x98, 0xB7,
    0xE7, 0x8C, 0x22, 0xCE, 0x5A, 0x61, 0xDF, 0x68,
    0x69, 0x89, 0xFE, 0xA5, 0xB6, 0xDE, 0xA9, 0x77,
    0xFC, 0xC8, 0xBD, 0xBD, 0xE5, 0x6D, 0x3E, 0x5A,
    0x36, 0xEF, 0x69, 0x4E, 0xBE, 0xE1, 0xE9, 0x66,
    0x1C, 0xF3, 0xD9, 0x02, 0xB6, 0xF2, 0x12, 0x9B,
    0x44, 0xD0, 0x6F, 0xB9, 0x35, 0x89, 0xB6, 0x46,
    0x6D, 0x73, 0x82, 0x06, 0x69, 0xC1, 0xED, 0xD7,
    0x85, 0xC2, 0x30, 0xDF, 0xA2, 0x62, 0xBE, 0x79,
    0x2D, 0x62, 0x62, 0x3D, 0x0D, 0x7E, 0xBE, 0x48,
    0x89, 0x23, 0x02, 0xA0, 0xE4, 0xD5, 0x75, 0x51,
    0x32, 0x02, 0x53, 0xFD, 0x16, 0x3A, 0x21, 0x3B,
    0x16, 0x0F, 0xC3, 0xB2, 0xBB, 0xB3, 0xE2, 0xBA,
    0x3A, 0x3D, 0x13, 0xEC, 0xF6, 0x01, 0x45, 0x84,
    0xA5, 0x70, 0x0F, 0x93, 0x49, 0x0C, 0x64, 0xCD,
    0x31, 0xD5, 0xCC, 0x4C, 0x07, 0x01, 0x9E, 0x00,
    0x1A, 0x23, 0x90, 0xBF, 0x88, 0x1E, 0x3B, 0xAB,
    0xA6, 0x3E, 0xC4, 0x73, 0x47, 0x10, 0x7E, 0x3B,
    0x5E, 0xBC, 0xE3, 0x00, 0x84, 0xFF, 0x09, 0xD4,
    0xE0, 0x89, 0x0F, 0x5B, 0x58, 0x70, 0x4F, 0xFB,
    0x65, 0xD8, 0x5C, 0x53, 0x1B, 0xD3, 0xC8, 0xC6,
    0xBF, 0xEF, 0x98, 0xB0, 0x50, 0x4F, 0x0F, 0xEA,
    0xE5, 0x83, 0x58, 0x8C, 0x28, 0x2C, 0x84, 0x67,
    0xCD, 0xD0, 0x9E, 0x47, 0xDB, 0x27, 0x50, 0xCA,
    0xF4, 0x63, 0x63, 0xE8, 0x97, 0x7F, 0x1B, 0x4B,
    0x0C, 0xC2, 0xC1, 0x21, 0x4C, 0xCC, 0x58, 0xF5,
    0x94, 0x52, 0xA3, 0xF3, 0xD3, 0xE0, 0x68, 0xF4,
    0x00, 0x23, 0xF3, 0x5E, 0x0A, 0x7B, 0x93, 0xDD,
    0xAB, 0x12, 0xB2, 0x13, 0xE8, 0x84, 0xD7, 0xA7,
    0x9F, 0x0F, 0x32, 0x4C, 0x55, 0x1D, 0x04, 0x36,
    0x52, 0xDC, 0x03, 0xF3, 0xF9, 0x4E, 0x42, 0xE9,
    0x3D, 0x61, 0xEF, 0x7C, 0xB6, 0xB3, 0x93, 0x50,
])

# unlock-music V2 hardcoded tables (from src/KgmWasm/kgm.hpp)
_KGM_TABLE1 = bytes([
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x01, 0x21, 0x01, 0x61, 0x01, 0x21, 0x01, 0xe1, 0x01, 0x21, 0x01, 0x61, 0x01, 0x21, 0x01,
    0xd2, 0x23, 0x02, 0x02, 0x42, 0x42, 0x02, 0x02, 0xc2, 0xc2, 0x02, 0x02, 0x42, 0x42, 0x02, 0x02,
    0xd3, 0xd3, 0x02, 0x03, 0x63, 0x43, 0x63, 0x03, 0xe3, 0xc3, 0xe3, 0x03, 0x63, 0x43, 0x63, 0x03,
    0x94, 0xb4, 0x94, 0x65, 0x04, 0x04, 0x04, 0x04, 0x84, 0x84, 0x84, 0x84, 0x04, 0x04, 0x04, 0x04,
    0x95, 0x95, 0x95, 0x95, 0x04, 0x05, 0x25, 0x05, 0xe5, 0x85, 0xa5, 0x85, 0xe5, 0x05, 0x25, 0x05,
    0xd6, 0xb6, 0x96, 0xb6, 0xd6, 0x27, 0x06, 0x06, 0xc6, 0xc6, 0x86, 0x86, 0xc6, 0xc6, 0x06, 0x06,
    0xd7, 0xd7, 0x97, 0x97, 0xd7, 0xd7, 0x06, 0x07, 0xe7, 0xc7, 0xe7, 0x87, 0xe7, 0xc7, 0xe7, 0x07,
    0x18, 0x38, 0x18, 0x78, 0x18, 0x38, 0x18, 0xe9, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08,
    0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x19, 0x08, 0x09, 0x29, 0x09, 0x69, 0x09, 0x29, 0x09,
    0xda, 0x3a, 0x1a, 0x3a, 0x5a, 0x3a, 0x1a, 0x3a, 0xda, 0x2b, 0x0a, 0x0a, 0x4a, 0x4a, 0x0a, 0x0a,
    0xdb, 0xdb, 0x1b, 0x1b, 0x5b, 0x5b, 0x1b, 0x1b, 0xdb, 0xdb, 0x0a, 0x0b, 0x6b, 0x4b, 0x6b, 0x0b,
    0x9c, 0xbc, 0x9c, 0x7c, 0x1c, 0x3c, 0x1c, 0x7c, 0x9c, 0xbc, 0x9c, 0x6d, 0x0c, 0x0c, 0x0c, 0x0c,
    0x9d, 0x9d, 0x9d, 0x9d, 0x1d, 0x1d, 0x1d, 0x1d, 0x9d, 0x9d, 0x9d, 0x9d, 0x0c, 0x0d, 0x2d, 0x0d,
    0xde, 0xbe, 0x9e, 0xbe, 0xde, 0x3e, 0x1e, 0x3e, 0xde, 0xbe, 0x9e, 0xbe, 0xde, 0x2f, 0x0e, 0x0e,
    0xdf, 0xdf, 0x9f, 0x9f, 0xdf, 0xdf, 0x1f, 0x1f, 0xdf, 0xdf, 0x9f, 0x9f, 0xdf, 0xdf, 0x0e, 0x0f,
    0x00, 0x20, 0x00, 0x60, 0x00, 0x20, 0x00, 0xe0, 0x00, 0x20, 0x00, 0x60, 0x00, 0x20, 0x00, 0xf1,
])

_KGM_TABLE2 = bytes([
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x01, 0x23, 0x01, 0x67, 0x01, 0x23, 0x01, 0xef, 0x01, 0x23, 0x01, 0x67, 0x01, 0x23, 0x01,
    0xdf, 0x21, 0x02, 0x02, 0x46, 0x46, 0x02, 0x02, 0xce, 0xce, 0x02, 0x02, 0x46, 0x46, 0x02, 0x02,
    0xde, 0xde, 0x02, 0x03, 0x65, 0x47, 0x65, 0x03, 0xed, 0xcf, 0xed, 0x03, 0x65, 0x47, 0x65, 0x03,
    0x9d, 0xbf, 0x9d, 0x63, 0x04, 0x04, 0x04, 0x04, 0x8c, 0x8c, 0x8c, 0x8c, 0x04, 0x04, 0x04, 0x04,
    0x9c, 0x9c, 0x9c, 0x9c, 0x04, 0x05, 0x27, 0x05, 0xeb, 0x8d, 0xaf, 0x8d, 0xeb, 0x05, 0x27, 0x05,
    0xdb, 0xbd, 0x9f, 0xbd, 0xdb, 0x25, 0x06, 0x06, 0xca, 0xca, 0x8e, 0x8e, 0xca, 0xca, 0x06, 0x06,
    0xda, 0xda, 0x9e, 0x9e, 0xda, 0xda, 0x06, 0x07, 0xe9, 0xcb, 0xe9, 0x8f, 0xe9, 0xcb, 0xe9, 0x07,
    0x19, 0x3b, 0x19, 0x7f, 0x19, 0x3b, 0x19, 0xe7, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08, 0x08,
    0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x18, 0x08, 0x09, 0x2b, 0x09, 0x6f, 0x09, 0x2b, 0x09,
    0xd7, 0x39, 0x1b, 0x39, 0x5f, 0x39, 0x1b, 0x39, 0xd7, 0x29, 0x0a, 0x0a, 0x4e, 0x4e, 0x0a, 0x0a,
    0xd6, 0xd6, 0x1a, 0x1a, 0x5e, 0x5e, 0x1a, 0x1a, 0xd6, 0xd6, 0x0a, 0x0b, 0x6d, 0x4f, 0x6d, 0x0b,
    0x95, 0xb7, 0x95, 0x7b, 0x1d, 0x3f, 0x1d, 0x7b, 0x95, 0xb7, 0x95, 0x6b, 0x0c, 0x0c, 0x0c, 0x0c,
    0x94, 0x94, 0x94, 0x94, 0x1c, 0x1c, 0x1c, 0x1c, 0x94, 0x94, 0x94, 0x94, 0x0c, 0x0d, 0x2f, 0x0d,
    0xd3, 0xb5, 0x97, 0xb5, 0xd3, 0x3d, 0x1f, 0x3d, 0xd3, 0xb5, 0x97, 0xb5, 0xd3, 0x2d, 0x0e, 0x0e,
    0xd2, 0xd2, 0x96, 0x96, 0xd2, 0xd2, 0x1e, 0x1e, 0xd2, 0xd2, 0x96, 0x96, 0xd2, 0xd2, 0x0e, 0x0f,
    0x00, 0x22, 0x00, 0x66, 0x00, 0x22, 0x00, 0xee, 0x00, 0x22, 0x00, 0x66, 0x00, 0x22, 0x00, 0xfe,
])

_KGM_MASK_V2_PREDEF = bytes([
    0xB8, 0xD5, 0x3D, 0xB2, 0xE9, 0xAF, 0x78, 0x8C, 0x83, 0x33, 0x71, 0x51, 0x76, 0xA0, 0xCD, 0x37,
    0x2F, 0x3E, 0x35, 0x8D, 0xA9, 0xBE, 0x98, 0xB7, 0xE7, 0x8C, 0x22, 0xCE, 0x5A, 0x61, 0xDF, 0x68,
    0x69, 0x89, 0xFE, 0xA5, 0xB6, 0xDE, 0xA9, 0x77, 0xFC, 0xC8, 0xBD, 0xBD, 0xE5, 0x6D, 0x3E, 0x5A,
    0x36, 0xEF, 0x69, 0x4E, 0xBE, 0xE1, 0xE9, 0x66, 0x1C, 0xF3, 0xD9, 0x02, 0xB6, 0xF2, 0x12, 0x9B,
    0x44, 0xD0, 0x6F, 0xB9, 0x35, 0x89, 0xB6, 0x46, 0x6D, 0x73, 0x82, 0x06, 0x69, 0xC1, 0xED, 0xD7,
    0x85, 0xC2, 0x30, 0xDF, 0xA2, 0x62, 0xBE, 0x79, 0x2D, 0x62, 0x62, 0x3D, 0x0D, 0x7E, 0xBE, 0x48,
    0x89, 0x23, 0x02, 0xA0, 0xE4, 0xD5, 0x75, 0x51, 0x32, 0x02, 0x53, 0xFD, 0x16, 0x3A, 0x21, 0x3B,
    0x16, 0x0F, 0xC3, 0xB2, 0xBB, 0xB3, 0xE2, 0xBA, 0x3A, 0x3D, 0x13, 0xEC, 0xF6, 0x01, 0x45, 0x84,
    0xA5, 0x70, 0x0F, 0x93, 0x49, 0x0C, 0x64, 0xCD, 0x31, 0xD5, 0xCC, 0x4C, 0x07, 0x01, 0x9E, 0x00,
    0x1A, 0x23, 0x90, 0xBF, 0x88, 0x1E, 0x3B, 0xAB, 0xA6, 0x3E, 0xC4, 0x73, 0x47, 0x10, 0x7E, 0x3B,
    0x5E, 0xBC, 0xE3, 0x00, 0x84, 0xFF, 0x09, 0xD4, 0xE0, 0x89, 0x0F, 0x5B, 0x58, 0x70, 0x4F, 0xFB,
    0x65, 0xD8, 0x5C, 0x53, 0x1B, 0xD3, 0xC8, 0xC6, 0xBF, 0xEF, 0x98, 0xB0, 0x50, 0x4F, 0x0F, 0xEA,
    0xE5, 0x83, 0x58, 0x8C, 0x28, 0x2C, 0x84, 0x67, 0xCD, 0xD0, 0x9E, 0x47, 0xDB, 0x27, 0x50, 0xCA,
    0xF4, 0x63, 0x63, 0xE8, 0x97, 0x7F, 0x1B, 0x4B, 0x0C, 0xC2, 0xC1, 0x21, 0x4C, 0xCC, 0x58, 0xF5,
    0x94, 0x52, 0xA3, 0xF3, 0xD3, 0xE0, 0x68, 0xF4, 0x00, 0x23, 0xF3, 0x5E, 0x0A, 0x7B, 0x93, 0xDD,
    0xAB, 0x12, 0xB2, 0x13, 0xE8, 0x84, 0xD7, 0xA7, 0x9F, 0x0F, 0x32, 0x4C, 0x55, 0x1D, 0x04, 0x36,
    0x52, 0xDC, 0x03, 0xF3, 0xF9, 0x4E, 0x42, 0xE9, 0x3D, 0x61, 0xEF, 0x7C, 0xB6, 0xB3, 0x93, 0x50,
])


def _kgm_get_mask(pos: int) -> int:
    """unlock-music V2 getMask (from kgm.hpp)."""
    offset = pos >> 4
    value = 0
    while offset >= 0x11:
        value ^= _KGM_TABLE1[offset % 272]
        offset >>= 4
        value ^= _KGM_TABLE2[offset % 272]
        offset >>= 4
    return _KGM_MASK_V2_PREDEF[pos % 272] ^ value


class MediaKgmDecryptHandler(ToolHandler):
    handler_id: str = "media_kgm_decrypt"
    category: str = "media"
    title: str = "酷狗音乐解密"
    description: str = "将酷狗加密音乐文件 (.kgm / .kgma / .vpr) 解密为原始音频。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        output_name: str | None = params.get("output_name")

        await ctx.emit_progress(5, None, "读取加密文件…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        raw = await asyncio.to_thread(src.read_bytes)
        if len(raw) < 0x2C:
            return ToolRunResult(ok=False, error_message="文件过小，不是有效的 KGM/VPR 文件")

        is_vpr = raw[:16] == _VPR_HEADER
        if not is_vpr and raw[:16] != _KGM_HEADER:
            return ToolRunResult(ok=False, error_message="不是有效的 KGM/KGMA/VPR 文件（魔术头不匹配）")

        import struct
        header_len = struct.unpack_from("<I", raw, 0x10)[0]

        # key1 = 16 bytes from file 0x1C + 0x00 => 17 bytes
        key1 = bytearray(raw[0x1C:0x1C + 16])
        key1.append(0)

        audio = bytearray(raw[header_len:])
        data_len = len(audio)

        await ctx.emit_progress(30, None, f"解密音频数据（{data_len:,} bytes）…")
        for i in range(data_len):
            med8 = key1[i % 17] ^ audio[i]
            med8 ^= (med8 & 0x0F) << 4
            msk8 = _kgm_get_mask(i)
            msk8 ^= (msk8 & 0x0F) << 4
            audio[i] = med8 ^ msk8
            if is_vpr:
                audio[i] ^= _VPR_MASK_DIFF[i % 17]

        fmt = _sniff_audio_ext(bytes(audio[:16]))
        out_path = _safe_output_path(ctx, output_name or f"{Path(src.name).stem}.{fmt}")
        await asyncio.to_thread(out_path.write_bytes, bytes(audio))
        await ctx.emit_progress(100, None, f"解密完成 → {out_path.name}（{out_path.stat().st_size:,} bytes）")
        return ToolRunResult(ok=True, result_path=str(out_path))


class _MediaPlaceholder(ToolHandler):
    is_real: bool = False
    engine_required: str | None = None
    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        return ToolRunResult(ok=False, error_message=f"工具 {self.handler_id} 暂未实现（占位）")


def register_media_tools() -> None:
    tool_registry.register(MediaMp4ToMp3Handler())
    tool_registry.register(MediaVideoCompressHandler())
    tool_registry.register(MediaAudioConvertHandler())
    tool_registry.register(MediaAddWatermarkHandler())
    tool_registry.register(MediaAudioMixHandler())
    tool_registry.register(MediaVideoToGifHandler())
    tool_registry.register(MediaVideoCutHandler())
    tool_registry.register(MediaVideoConcatHandler())
    tool_registry.register(MediaVideoRotateHandler())
    tool_registry.register(MediaGifMakeHandler())
    tool_registry.register(MediaAudioCutHandler())
    tool_registry.register(MediaAudioConcatHandler())
    tool_registry.register(MediaSubtitleBurnHandler())
    tool_registry.register(MediaFormatConvertHandler())
    tool_registry.register(MediaExtractFrameHandler())
    tool_registry.register(MediaNcmDecryptHandler())
    tool_registry.register(MediaKgmDecryptHandler())
    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_MediaPlaceholder,),
            {"handler_id": pid, "category": "media", "title": title, "description": description},
        )
        tool_registry.register(cls())

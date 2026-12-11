from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont, ImageOps

from app.tools.registry import (
    TaskContext,
    ToolHandler,
    ToolRunResult,
    resolve_upload_path_or_error,
    tool_registry,
)


# ---------------------------------------------------------------------------
# 占位工具元信息
# ---------------------------------------------------------------------------
_PLACEHOLDERS: list[tuple[str, str, str]] = [
]


def _safe_output_path(ctx: TaskContext, name: str) -> Path:
    outputs_dir = Path(ctx.outputs_dir)
    safe_name = os.path.basename(str(name))
    return outputs_dir / safe_name


# ---------------------------------------------------------------------------
# 真实工具
# ---------------------------------------------------------------------------

# 支持的图片格式列表（Pillow 原生支持，无需额外引擎）
# key: 用户输入的 to_format (小写)；value: (pil_format, suffix, supports_alpha, supports_quality)
_IMG_FORMATS: dict[str, tuple[str, str, bool, bool]] = {
    "jpg": ("JPEG", ".jpg", False, True),
    "jpeg": ("JPEG", ".jpg", False, True),
    "png": ("PNG", ".png", True, False),
    "webp": ("WebP", ".webp", True, True),
    "gif": ("GIF", ".gif", True, False),
    "bmp": ("BMP", ".bmp", False, False),
    "tif": ("TIFF", ".tif", True, False),
    "tiff": ("TIFF", ".tiff", True, False),
    "ico": ("ICO", ".ico", True, False),
}

# 不支持透明度的格式 -> 保存前合并到白底
_NO_ALPHA_FMTS: set[str] = {f for f, (_p, _s, a, _q) in _IMG_FORMATS.items() if not a}


class ImgConvertHandler(ToolHandler):
    """使用 Pillow 在多种位图格式间互转（PNG/JPG/WebP/GIF/BMP/TIFF/ICO）。"""

    handler_id: str = "img_convert"
    category: str = "image"
    title: str = "图片格式转换"
    description: str = "PNG / JPG / WebP / GIF / BMP / TIFF / ICO 格式互相转换，可自定义压缩质量。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        to_format: str = str(params.get("to_format", "")).lower()
        quality: int = int(params.get("quality", 85))

        if to_format not in _IMG_FORMATS:
            return ToolRunResult(
                ok=False,
                error_message=f"to_format 必须是以下之一: {', '.join(sorted(_IMG_FORMATS.keys()))}",
            )
        if not (0 <= quality <= 100):
            return ToolRunResult(ok=False, error_message="quality 必须在 0-100 之间")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        pil_format, suffix, _has_alpha, supports_quality = _IMG_FORMATS[to_format]
        out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_converted{suffix}")

        await ctx.emit_progress(15, None, f"准备转换：{Path(src.name).suffix[1:].upper()} → {pil_format}（quality={quality if supports_quality else 'N/A'}）")

        def _do_convert() -> tuple[bool, str, int]:
            """返回 (成功, 说明, 进度值)。内部按阶段汇报无法直接调用 await，由外部解析。"""
            try:
                with Image.open(src) as im:
                    img = im
                    orig_mode = img.mode
                    orig_size = img.size
                    save_kwargs: dict[str, Any] = {}

                    # 1) 不支持透明度的格式：RGBA/P -> 贴白底
                    if to_format in _NO_ALPHA_FMTS and img.mode in ("RGBA", "LA", "P", "PA"):
                        if img.mode == "P":
                            img = img.convert("RGBA")
                        background = Image.new("RGB", img.size, (255, 255, 255))
                        alpha = img.split()[-1] if img.mode == "RGBA" else img.convert("RGBA").split()[-1]
                        background.paste(img, mask=alpha)
                        img = background
                    # 2) GIF 透明色处理
                    elif to_format == "gif" and img.mode not in ("P", "L", "1"):
                        img = img.convert("RGBA")
                        alpha = img.split()[-1]
                        bg = Image.new("RGBA", img.size, (0, 0, 0, 0))
                        bg.paste(img, mask=alpha)
                        img = bg.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
                    # 3) ICO 推荐 RGBA
                    elif to_format == "ico" and img.mode != "RGBA":
                        img = img.convert("RGBA")
                    # 4) JPEG 只支持 RGB
                    elif pil_format == "JPEG" and img.mode != "RGB":
                        img = img.convert("RGB")

                    if supports_quality:
                        save_kwargs["quality"] = quality
                        save_kwargs["optimize"] = True
                    if to_format == "ico":
                        sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
                        valid_sizes = [s for s in sizes if s[0] <= img.size[0] and s[1] <= img.size[1]]
                        if valid_sizes:
                            save_kwargs["sizes"] = valid_sizes

                    img.save(out_path, format=pil_format, **save_kwargs)
                    out_size = out_path.stat().st_size
                    return (
                        True,
                        f"模式 {orig_mode}→{img.mode}，尺寸 {orig_size[0]}x{orig_size[1]}，输出 {out_size:,} bytes",
                        out_size,
                    )
            except Exception as exc:  # noqa: BLE001
                return False, str(exc), 0

        try:
            await ctx.emit_progress(35, None, "读取图像并进行模式适配…")
            ok, info, out_size = await asyncio.to_thread(_do_convert)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片格式转换失败: {info}")
            await ctx.emit_progress(85, None, f"已写入输出文件（{out_size:,} bytes），正在收尾…")
            # 校验输出
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"转换完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"图片格式转换失败: {exc}")


class ImgResizeHandler(ToolHandler):
    """使用 Pillow 调整图片尺寸，可按比例缩放并同时转换格式。"""

    handler_id: str = "img_resize"
    category: str = "image"
    title: str = "图片尺寸调整"
    description: str = "按宽高或比例缩放图片，可在缩放后同时转换为 PNG/JPG/WebP/GIF/BMP/TIFF/ICO。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        width: int = int(params.get("width", 0))
        height: int = int(params.get("height", 0))
        keep_ratio: bool = bool(params.get("keep_ratio", True))
        to_format: str | None = params.get("to_format")

        if width <= 0 or height <= 0:
            return ToolRunResult(ok=False, error_message="width 和 height 必须大于 0")
        if to_format:
            fmt_lower = str(to_format).lower()
            if fmt_lower not in _IMG_FORMATS:
                return ToolRunResult(
                    ok=False,
                    error_message=f"to_format 必须是以下之一或留空: {', '.join(sorted(_IMG_FORMATS.keys()))}",
                )

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        # 决定输出路径与格式
        if to_format:
            fmt_lower = str(to_format).lower()
            pil_format: str | None
            suffix: str
            pil_format, suffix, _ha, _hq = _IMG_FORMATS[fmt_lower]
            out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_resized{suffix}")
        else:
            pil_format = None
            fmt_lower = ""
            suffix = Path(src.name).suffix or ".png"
            out_path = _safe_output_path(ctx, f"{Path(src.name).stem}_resized{suffix}")

        ratio_text = "（保持比例）" if keep_ratio else ""
        await ctx.emit_progress(20, None, f"目标尺寸 {width}x{height}{ratio_text}，目标格式 {pil_format or suffix[1:].upper()}")

        def _do_resize() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    orig_w, orig_h = im.size
                    target_w, target_h = width, height
                    if keep_ratio:
                        ratio = min(width / orig_w, height / orig_h)
                        target_w = max(1, int(round(orig_w * ratio)))
                        target_h = max(1, int(round(orig_h * ratio)))

                    resized = im.resize((target_w, target_h), Image.Resampling.LANCZOS)

                    save_kwargs: dict[str, Any] = {}
                    if pil_format is not None:
                        # 透明度适配（同 ImgConvertHandler）
                        if fmt_lower in _NO_ALPHA_FMTS and resized.mode in ("RGBA", "LA", "P", "PA"):
                            if resized.mode == "P":
                                resized = resized.convert("RGBA")
                            background = Image.new("RGB", resized.size, (255, 255, 255))
                            alpha = resized.split()[-1] if resized.mode == "RGBA" else resized.convert("RGBA").split()[-1]
                            background.paste(resized, mask=alpha)
                            resized = background
                        elif fmt_lower == "gif" and resized.mode not in ("P", "L", "1"):
                            resized = resized.convert("RGBA")
                            bg = Image.new("RGBA", resized.size, (0, 0, 0, 0))
                            bg.paste(resized, mask=resized.split()[-1])
                            resized = bg.convert("P", palette=Image.Palette.ADAPTIVE, colors=256)
                        elif fmt_lower == "ico" and resized.mode != "RGBA":
                            resized = resized.convert("RGBA")
                        elif pil_format == "JPEG" and resized.mode != "RGB":
                            resized = resized.convert("RGB")

                        if fmt_lower in {"jpg", "jpeg", "webp"}:
                            save_kwargs["quality"] = 85
                            save_kwargs["optimize"] = True
                        if fmt_lower == "ico":
                            sizes = [(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)]
                            valid_sizes = [s for s in sizes if s[0] <= resized.size[0] and s[1] <= resized.size[1]]
                            if valid_sizes:
                                save_kwargs["sizes"] = valid_sizes
                        resized.save(out_path, format=pil_format, **save_kwargs)
                    else:
                        resized.save(out_path)

                    out_size = out_path.stat().st_size
                    return True, f"{orig_w}x{orig_h} → {target_w}x{target_h}，输出 {out_size:,} bytes"
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行缩放（LANCZOS 重采样）与格式适配…")
            ok, info = await asyncio.to_thread(_do_resize)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片尺寸调整失败: {info}")
            await ctx.emit_progress(90, None, "写入输出文件并校验…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"缩放完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"图片尺寸调整失败: {exc}")


class ImgWatermarkHandler(ToolHandler):
    handler_id: str = "img_watermark"
    category: str = "image"
    title: str = "图片水印"
    description: str = "为图片添加文字水印，支持自定义位置、字号与不透明度。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        watermark_text: str = str(params.get("watermark_text", ""))
        position: str = str(params.get("position", "bottom-right"))
        try:
            font_size = int(params.get("font_size", 36))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="font_size 必须是整数")
        try:
            opacity = float(params.get("opacity", 0.5))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="opacity 必须是数字")
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if not watermark_text:
            return ToolRunResult(ok=False, error_message="watermark_text 不能为空")
        if not (0.0 <= opacity <= 1.0):
            return ToolRunResult(ok=False, error_message="opacity 必须在 0-1 之间")

        pos_options = {"center", "top-left", "top-right", "bottom-left", "bottom-right"}
        if position not in pos_options:
            return ToolRunResult(ok=False, error_message=f"position 必须是以下之一: {', '.join(sorted(pos_options))}")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_watermarked{suffix}")

        await ctx.emit_progress(20, None, f"准备添加水印：位置={position}，字号={font_size}，不透明度={opacity}")

        def _do_watermark() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    base = im.convert("RGBA") if im.mode != "RGBA" else im.copy()
                    overlay = Image.new("RGBA", base.size, (0, 0, 0, 0))
                    draw = ImageDraw.Draw(overlay)

                    # 尝试加载默认字体，失败则使用 bitmap 字体
                    try:
                        font = ImageFont.truetype("arial.ttf", font_size)
                    except Exception:
                        try:
                            font = ImageFont.truetype("DejaVuSans.ttf", font_size)
                        except Exception:
                            font = ImageFont.load_default()

                    # 计算文字尺寸
                    try:
                        bbox = draw.textbbox((0, 0), watermark_text, font=font)
                        text_w = bbox[2] - bbox[0]
                        text_h = bbox[3] - bbox[1]
                    except Exception:
                        text_w, text_h = draw.textsize(watermark_text, font=font)

                    margin = 10
                    W, H = base.size
                    if position == "center":
                        x = (W - text_w) // 2
                        y = (H - text_h) // 2
                    elif position == "top-left":
                        x = margin
                        y = margin
                    elif position == "top-right":
                        x = W - text_w - margin
                        y = margin
                    elif position == "bottom-left":
                        x = margin
                        y = H - text_h - margin
                    else:  # bottom-right
                        x = W - text_w - margin
                        y = H - text_h - margin

                    alpha = int(opacity * 255)
                    draw.text((x, y), watermark_text, font=font, fill=(255, 255, 255, alpha))
                    # 添加黑色描边以提高可读性
                    draw.text((x + 1, y + 1), watermark_text, font=font, fill=(0, 0, 0, alpha // 2))
                    draw.text((x, y), watermark_text, font=font, fill=(255, 255, 255, alpha))

                    out = Image.alpha_composite(base, overlay)
                    # 保存：如果是 JPEG 不支持 alpha，转 RGB
                    save_format = out_path.suffix.lower().lstrip(".")
                    if save_format in ("jpg", "jpeg"):
                        out = out.convert("RGB")
                    out.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"输出 {out_size:,} bytes，尺寸 {base.size[0]}x{base.size[1]}"
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)

        try:
            await ctx.emit_progress(40, None, "绘制水印并合成图像…")
            ok, info = await asyncio.to_thread(_do_watermark)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片水印失败: {info}")
            await ctx.emit_progress(90, None, "写入输出文件并校验…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"水印添加完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"图片水印失败: {exc}")


class ImgCompressHandler(ToolHandler):
    handler_id: str = "img_compress"
    category: str = "image"
    title: str = "图片压缩"
    description: str = "通过调整 quality 压缩 JPEG/WebP 图片。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        try:
            quality = int(params.get("quality", 75))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="quality 必须是整数")
        fmt: str = str(params.get("format", "jpeg")).lower()
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if not (1 <= quality <= 100):
            return ToolRunResult(ok=False, error_message="quality 必须在 1-100 之间")
        if fmt not in ("jpeg", "webp"):
            return ToolRunResult(ok=False, error_message="format 必须是 jpeg 或 webp")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        ext = ".jpg" if fmt == "jpeg" else ".webp"
        out_path = _safe_output_path(ctx, f"{stem}_compressed{ext}")
        pil_format = "JPEG" if fmt == "jpeg" else "WebP"

        await ctx.emit_progress(20, None, f"源文件 {src.name}，目标格式 {pil_format}，quality={quality}")

        def _do_compress() -> tuple[bool, str, int]:
            try:
                with Image.open(src) as im:
                    img = im
                    # JPEG 不支持 alpha，需要扁平化到白底
                    if pil_format == "JPEG":
                        if img.mode in ("RGBA", "LA", "P", "PA"):
                            if img.mode == "P":
                                img = img.convert("RGBA")
                            background = Image.new("RGB", img.size, (255, 255, 255))
                            alpha = img.split()[-1] if img.mode == "RGBA" else img.convert("RGBA").split()[-1]
                            background.paste(img, mask=alpha)
                            img = background
                        elif img.mode != "RGB":
                            img = img.convert("RGB")
                    else:
                        if img.mode not in ("RGB", "RGBA"):
                            img = img.convert("RGBA")
                    img.save(out_path, format=pil_format, quality=quality, optimize=True)
                    out_size = out_path.stat().st_size
                    return True, f"输出 {out_size:,} bytes", out_size
            except Exception as exc:  # noqa: BLE001
                return False, str(exc), 0

        try:
            await ctx.emit_progress(45, None, "执行压缩（quality 调整）…")
            ok, info, out_size = await asyncio.to_thread(_do_compress)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片压缩失败: {info}")
            await ctx.emit_progress(90, None, "写入输出文件并校验…")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"压缩完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"图片压缩失败: {exc}")


class ImgRotateHandler(ToolHandler):
    handler_id: str = "img_rotate"
    category: str = "image"
    title: str = "图片旋转"
    description: str = "按任意角度旋转图片，BICUBIC 重采样。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        try:
            angle = float(params.get("angle", 90))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="angle 必须是数字")
        expand = bool(params.get("expand", True))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_rotated{suffix}")

        await ctx.emit_progress(20, None, f"源文件 {src.name}，旋转 {angle}°，expand={expand}")

        def _do_rotate() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    rotated = im.rotate(angle, expand=expand, resample=Image.Resampling.BICUBIC)
                    rotated.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"尺寸 {rotated.size[0]}x{rotated.size[1]}，输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行旋转（BICUBIC）…")
            ok, info = await asyncio.to_thread(_do_rotate)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片旋转失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"旋转完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"图片旋转失败: {exc}")


class ImgCropHandler(ToolHandler):
    handler_id: str = "img_crop"
    category: str = "image"
    title: str = "图片裁剪"
    description: str = "按坐标 (x, y) 与宽高裁剪图片区域。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        try:
            x = int(params.get("x", 0))
            y = int(params.get("y", 0))
            width = int(params.get("width", 100))
            height = int(params.get("height", 100))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="x/y/width/height 必须是整数")
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if width <= 0 or height <= 0:
            return ToolRunResult(ok=False, error_message="width 和 height 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_cropped{suffix}")

        await ctx.emit_progress(20, None, f"源文件 {src.name}，裁剪区域 ({x},{y}) {width}x{height}")

        def _do_crop() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    w, h = im.size
                    x0 = max(0, min(x, w))
                    y0 = max(0, min(y, h))
                    x1 = min(x0 + width, w)
                    y1 = min(y0 + height, h)
                    if x1 <= x0 or y1 <= y0:
                        return False, "裁剪区域超出图片范围"
                    cropped = im.crop((x0, y0, x1, y1))
                    cropped.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"尺寸 {cropped.size[0]}x{cropped.size[1]}，输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行裁剪…")
            ok, info = await asyncio.to_thread(_do_crop)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片裁剪失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"裁剪完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"图片裁剪失败: {exc}")


class ImgGrayscaleHandler(ToolHandler):
    handler_id: str = "img_grayscale"
    category: str = "image"
    title: str = "灰度图"
    description: str = "将彩色图像转为灰度图。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_gray{suffix}")

        await ctx.emit_progress(20, None, f"源文件 {src.name}，转灰度图")

        def _do_gray() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    gray = im.convert("L")
                    gray.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行灰度转换…")
            ok, info = await asyncio.to_thread(_do_gray)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"灰度转换失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"灰度转换完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"灰度转换失败: {exc}")


class ImgInvertHandler(ToolHandler):
    handler_id: str = "img_invert"
    category: str = "image"
    title: str = "颜色反转"
    description: str = "反相处理图像颜色。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_inverted{suffix}")

        await ctx.emit_progress(20, None, f"源文件 {src.name}，颜色反转")

        def _do_invert() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    rgb = im.convert("RGB")
                    inverted = ImageOps.invert(rgb)
                    inverted.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行颜色反转…")
            ok, info = await asyncio.to_thread(_do_invert)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"颜色反转失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"颜色反转完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"颜色反转失败: {exc}")


class ImgMosaicHandler(ToolHandler):
    handler_id: str = "img_mosaic"
    category: str = "image"
    title: str = "马赛克"
    description: str = "对整张图片打马赛克（缩小后放大，NEAREST）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        try:
            block_size = int(params.get("block_size", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="block_size 必须是整数")
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if block_size <= 0:
            return ToolRunResult(ok=False, error_message="block_size 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_mosaic{suffix}")

        await ctx.emit_progress(20, None, f"源文件 {src.name}，马赛克块大小 {block_size}")

        def _do_mosaic() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    w, h = im.size
                    small_w = max(1, w // block_size)
                    small_h = max(1, h // block_size)
                    small = im.resize((small_w, small_h), Image.Resampling.NEAREST)
                    mosaic = small.resize((w, h), Image.Resampling.NEAREST)
                    mosaic.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"尺寸 {w}x{h}，输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行马赛克处理…")
            ok, info = await asyncio.to_thread(_do_mosaic)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"马赛克处理失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"马赛克处理完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"马赛克处理失败: {exc}")


class ImgBorderHandler(ToolHandler):
    handler_id: str = "img_border"
    category: str = "image"
    title: str = "边框"
    description: str = "为图片添加边框，可选择圆角。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_id: str = str(params.get("file_id", ""))
        try:
            border_width = int(params.get("border_width", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="border_width 必须是整数")
        color: str = str(params.get("color", "white"))
        rounded = bool(params.get("rounded", False))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")
        if border_width <= 0:
            return ToolRunResult(ok=False, error_message="border_width 必须大于 0")

        await ctx.emit_progress(5, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        stem = Path(src.name).stem
        suffix = Path(src.name).suffix or ".png"
        out_path = _safe_output_path(ctx, f"{stem}_bordered{suffix}")

        await ctx.emit_progress(20, None, f"源文件 {src.name}，边框宽度 {border_width}，颜色 {color}，圆角={rounded}")

        def _do_border() -> tuple[bool, str]:
            try:
                with Image.open(src) as im:
                    img = im.convert("RGBA")
                    bordered = ImageOps.expand(img, border=border_width, fill=color)
                    if rounded:
                        w, h = bordered.size
                        radius = min(w, h) // 10
                        mask = Image.new("L", (w, h), 0)
                        draw = ImageDraw.Draw(mask)
                        draw.rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
                        bordered.putalpha(mask)
                    bordered.save(out_path)
                    out_size = out_path.stat().st_size
                    return True, f"尺寸 {bordered.size[0]}x{bordered.size[1]}，输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "添加边框…")
            ok, info = await asyncio.to_thread(_do_border)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"添加边框失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"边框添加完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"添加边框失败: {exc}")


class ImgStitchHandler(ToolHandler):
    handler_id: str = "img_stitch"
    category: str = "image"
    title: str = "图片拼接"
    description: str = "横向或纵向拼接多张图片。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:
        file_ids: list[str] = list(params.get("file_ids", []))
        direction: str = str(params.get("direction", "horizontal"))
        if len(file_ids) < 2:
            return ToolRunResult(ok=False, error_message="file_ids 至少需要 2 张图片")
        if direction not in ("horizontal", "vertical"):
            return ToolRunResult(ok=False, error_message="direction 必须是 horizontal 或 vertical")

        await ctx.emit_progress(5, None, f"预校验 {len(file_ids)} 个上传文件元数据…")
        paths: list[Path] = []
        for fid in file_ids:
            p, err = resolve_upload_path_or_error(ctx, fid)
            if err is not None or p is None:
                return ToolRunResult(ok=False, error_message=err or f"文件 {fid} 解析失败")
            paths.append(p)

        out_path = _safe_output_path(ctx, f"stitched{Path(paths[0].name).suffix or '.png'}")

        await ctx.emit_progress(15, None, f"准备拼接：{len(paths)} 张图片，方向={direction}")

        def _do_stitch() -> tuple[bool, str]:
            try:
                images = []
                for p in paths:
                    images.append(Image.open(p).convert("RGBA"))
                if direction == "horizontal":
                    total_width = sum(im.width for im in images)
                    max_height = max(im.height for im in images)
                    stitched = Image.new("RGBA", (total_width, max_height), (0, 0, 0, 0))
                    x = 0
                    for im in images:
                        stitched.paste(im, (x, 0), im)
                        x += im.width
                else:
                    max_width = max(im.width for im in images)
                    total_height = sum(im.height for im in images)
                    stitched = Image.new("RGBA", (max_width, total_height), (0, 0, 0, 0))
                    y = 0
                    for im in images:
                        stitched.paste(im, (0, y), im)
                        y += im.height
                stitched.save(out_path)
                for im in images:
                    im.close()
                out_size = out_path.stat().st_size
                return True, f"尺寸 {stitched.size[0]}x{stitched.size[1]}，输出 {out_size:,} bytes"
            except Exception as exc:
                return False, str(exc)

        try:
            await ctx.emit_progress(45, None, "执行图片拼接…")
            ok, info = await asyncio.to_thread(_do_stitch)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"图片拼接失败: {info}")
            if not out_path.is_file():
                return ToolRunResult(ok=False, error_message="输出文件未生成")
            await ctx.emit_progress(100, None, f"图片拼接完成。{info}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:
            return ToolRunResult(ok=False, error_message=f"图片拼接失败: {exc}")


# ---------------------------------------------------------------------------
# 占位工具（is_real=False）
# ---------------------------------------------------------------------------
class _ImagePlaceholder(ToolHandler):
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
def register_image_tools() -> None:
    """注册图片类全部工具。"""
    tool_registry.register(ImgConvertHandler())
    tool_registry.register(ImgResizeHandler())
    tool_registry.register(ImgWatermarkHandler())
    tool_registry.register(ImgCompressHandler())
    tool_registry.register(ImgRotateHandler())
    tool_registry.register(ImgCropHandler())
    tool_registry.register(ImgGrayscaleHandler())
    tool_registry.register(ImgInvertHandler())
    tool_registry.register(ImgMosaicHandler())
    tool_registry.register(ImgBorderHandler())
    tool_registry.register(ImgStitchHandler())

    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_ImagePlaceholder,),
            {
                "handler_id": pid,
                "category": "image",
                "title": title,
                "description": description,
            },
        )
        tool_registry.register(cls())

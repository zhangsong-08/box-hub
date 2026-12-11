from __future__ import annotations

import asyncio
import base64
import binascii
import hashlib
import json
import re
import secrets
import string
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import unquote, quote
from zoneinfo import ZoneInfo

from app.tools.registry import TaskContext, ToolHandler, ToolRunResult, resolve_upload_path_or_error, tool_registry

try:
    import qrcode
    HAS_QRCODE = True
except ImportError:
    HAS_QRCODE = False

try:
    import cv2
    HAS_CV2 = True
except ImportError:
    HAS_CV2 = False

try:
    from croniter import croniter
    HAS_CRONITER = True
except ImportError:
    HAS_CRONITER = False


# ---------------------------------------------------------------------------
# 占位工具元信息
# ---------------------------------------------------------------------------
_PLACEHOLDERS: list[tuple[str, str, str]] = [
]


# ---------------------------------------------------------------------------
# 真实工具
# ---------------------------------------------------------------------------
class DevBase64Handler(ToolHandler):
    """Base64 编码 / 解码工具。"""

    handler_id: str = "dev_base64"
    category: str = "dev"
    title: str = "Base64 编解码"
    description: str = "对输入文本进行 Base64 编码或解码。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        mode: str = str(params.get("mode", "encode")).lower()
        input_text: str = str(params.get("input_text", ""))

        await ctx.emit_progress(20, None, f"Base64：模式={mode}，输入 {len(input_text)} 字符")

        try:
            if mode == "encode":
                await ctx.emit_progress(50, None, "执行 UTF-8 → Base64 编码…")
                encoded = base64.b64encode(input_text.encode("utf-8")).decode("utf-8")
                await ctx.emit_progress(100, None, f"编码完成，输出 {len(encoded)} 字符")
                return ToolRunResult(ok=True, result_json={"output_text": encoded})
            if mode == "decode":
                await ctx.emit_progress(50, None, "执行 Base64 → UTF-8 解码…")
                decoded = base64.b64decode(input_text.encode("utf-8")).decode("utf-8")
                await ctx.emit_progress(100, None, f"解码完成，输出 {len(decoded)} 字符")
                return ToolRunResult(ok=True, result_json={"output_text": decoded})
            return ToolRunResult(
                ok=False,
                error_message="mode 必须是 encode 或 decode",
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"Base64 处理失败: {exc}")


class DevJsonFmtHandler(ToolHandler):
    """JSON 格式化工具。"""

    handler_id: str = "dev_jsonfmt"
    category: str = "dev"
    title: str = "JSON 格式化"
    description: str = "压缩或美化 JSON 字符串。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        input_text: str = str(params.get("input_text", ""))
        indent: int = int(params.get("indent", 2))

        await ctx.emit_progress(25, None, f"JSON：输入 {len(input_text)} 字符，目标缩进 {indent} 空格")

        try:
            await ctx.emit_progress(55, None, "解析 JSON 到对象树…")
            data = json.loads(input_text)
            await ctx.emit_progress(80, None, "按目标缩进序列化 JSON…")
            output_text = json.dumps(data, ensure_ascii=False, indent=indent)
            await ctx.emit_progress(100, None, f"格式化完成，输出 {len(output_text)} 字符")
            return ToolRunResult(ok=True, result_json={"output_text": output_text})
        except json.JSONDecodeError as exc:
            return ToolRunResult(ok=False, error_message=f"JSON 解析失败: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"JSON 格式化失败: {exc}")


class DevUrlCodecHandler(ToolHandler):
    """URL 编码 / 解码工具。"""

    handler_id: str = "dev_urlcodec"
    category: str = "dev"
    title: str = "URL 编解码"
    description: str = "对输入文本进行 URL 百分号编码或解码。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        mode: str = str(params.get("mode", "encode")).lower()
        input_text: str = str(params.get("input_text", ""))

        await ctx.emit_progress(20, None, f"URL：模式={mode}，输入 {len(input_text)} 字符")

        try:
            if mode == "encode":
                await ctx.emit_progress(55, None, "执行百分号编码（safe=''，全量编码）…")
                encoded = quote(input_text, safe="")
                await ctx.emit_progress(100, None, f"编码完成，输出 {len(encoded)} 字符")
                return ToolRunResult(ok=True, result_json={"output_text": encoded})
            if mode == "decode":
                await ctx.emit_progress(55, None, "执行百分号解码（unquote）…")
                decoded = unquote(input_text)
                await ctx.emit_progress(100, None, f"解码完成，输出 {len(decoded)} 字符")
                return ToolRunResult(ok=True, result_json={"output_text": decoded})
            return ToolRunResult(
                ok=False,
                error_message="mode 必须是 encode 或 decode",
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"URL 处理失败: {exc}")


class DevTimestampHandler(ToolHandler):
    handler_id: str = "dev_timestamp"
    category: str = "dev"
    title: str = "时间戳转换"
    description: str = "Unix 时间戳与可读日期相互转换。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        mode: str = str(params.get("mode", "ts_to_date")).lower()
        input_value: str = str(params.get("input_value", "")).strip()
        tz_name: str = str(params.get("timezone", "Asia/Shanghai"))
        if not input_value:
            return ToolRunResult(ok=False, error_message="input_value 不能为空")
        if mode not in ("ts_to_date", "date_to_ts"):
            return ToolRunResult(ok=False, error_message="mode 必须是 ts_to_date 或 date_to_ts")

        await ctx.emit_progress(20, None, f"时间戳转换：模式={mode}，时区={tz_name}")
        try:
            tz = ZoneInfo(tz_name)
        except Exception:
            return ToolRunResult(ok=False, error_message=f"无效的时区: {tz_name}")

        try:
            if mode == "ts_to_date":
                ts_str = input_value.strip()
                try:
                    ts = int(ts_str)
                except ValueError:
                    try:
                        ts = int(float(ts_str))
                    except ValueError:
                        return ToolRunResult(ok=False, error_message="input_value 必须是有效的数字时间戳")
                # 毫秒转秒
                if abs(ts) > 10**12:
                    ts = ts / 1000
                dt = datetime.fromtimestamp(ts, tz=tz)
                output = dt.isoformat()
                await ctx.emit_progress(100, None, f"转换完成：{ts} → {output}")
                return ToolRunResult(ok=True, result_json={"output_text": output})
            else:
                # date_to_ts
                dt = datetime.fromisoformat(input_value)
                if dt.tzinfo is None:
                    dt = dt.replace(tzinfo=tz)
                ts = int(dt.timestamp())
                output = str(ts)
                await ctx.emit_progress(100, None, f"转换完成：{input_value} → {output}")
                return ToolRunResult(ok=True, result_json={"output_text": output})
        except ValueError as exc:
            return ToolRunResult(ok=False, error_message=f"输入值解析失败: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"时间戳转换异常: {exc}")


class DevQrcodeGenHandler(ToolHandler):
    handler_id: str = "dev_qrcode_gen"
    category: str = "dev"
    title: str = "二维码生成"
    description: str = "将文本或链接生成二维码图片。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        if not HAS_QRCODE:
            return ToolRunResult(ok=False, error_message="qrcode 库未安装，无法使用二维码生成功能")
        text: str = str(params.get("text", ""))
        try:
            box_size = int(params.get("box_size", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="box_size 必须是整数")
        try:
            border = int(params.get("border", 4))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="border 必须是整数")
        fill_color: str = str(params.get("fill_color", "black"))
        back_color: str = str(params.get("back_color", "white"))
        if not text:
            return ToolRunResult(ok=False, error_message="text 不能为空")

        out_path = Path(ctx.outputs_dir) / "qrcode.png"

        await ctx.emit_progress(30, None, f"生成二维码：box_size={box_size}，border={border}")

        def _do_gen() -> tuple[bool, str]:
            try:
                qr = qrcode.QRCode(version=None, box_size=box_size, border=border)
                qr.add_data(text)
                qr.make(fit=True)
                img = qr.make_image(fill_color=fill_color, back_color=back_color)
                img.save(out_path)
                return True, ""
            except Exception as exc:  # noqa: BLE001
                return False, str(exc)

        try:
            ok, msg = await asyncio.to_thread(_do_gen)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"二维码生成失败: {msg}")
            await ctx.emit_progress(100, None, f"二维码生成完成：{out_path.name}")
            return ToolRunResult(ok=True, result_path=str(out_path))
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"二维码生成异常: {exc}")


class DevQrcodeParseHandler(ToolHandler):
    handler_id: str = "dev_qrcode_parse"
    category: str = "dev"
    title: str = "二维码解析"
    description: str = "从二维码图片中解析出文本内容。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        if not HAS_CV2:
            return ToolRunResult(ok=False, error_message="opencv-python 库未安装，无法使用二维码解析功能")
        file_id: str = str(params.get("file_id", ""))
        if not file_id:
            return ToolRunResult(ok=False, error_message="file_id 不能为空")

        await ctx.emit_progress(10, None, "校验上传文件元数据…")
        src, err = resolve_upload_path_or_error(ctx, file_id)
        if err is not None or src is None:
            return ToolRunResult(ok=False, error_message=err or "上传文件解析失败")

        await ctx.emit_progress(30, None, f"读取图片并检测二维码：{src.name}")

        def _do_parse() -> tuple[bool, str, str]:
            try:
                img = cv2.imread(str(src))
                if img is None:
                    return False, "", "无法读取图片"
                detector = cv2.QRCodeDetector()
                data, points, straight_qrcode = detector.detectAndDecode(img)
                if not data:
                    return False, "", "未能识别出二维码内容"
                return True, data, ""
            except Exception as exc:  # noqa: BLE001
                return False, "", str(exc)

        try:
            ok, data, msg = await asyncio.to_thread(_do_parse)
            if not ok:
                return ToolRunResult(ok=False, error_message=msg or "二维码解析失败")
            await ctx.emit_progress(100, None, f"二维码解析完成：{len(data)} 字符")
            return ToolRunResult(ok=True, result_json={"decoded_text": data})
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"二维码解析异常: {exc}")


class DevRandstrHandler(ToolHandler):
    handler_id: str = "dev_randstr"
    category: str = "dev"
    title: str = "随机字符串"
    description: str = "按长度与字符集生成随机密码或字符串。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        try:
            length = int(params.get("length", 16))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="length 必须是整数")
        charset: str = str(params.get("charset", "alphanumeric")).lower()
        try:
            count = int(params.get("count", 1))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="count 必须是整数")
        if length <= 0 or length > 10000:
            return ToolRunResult(ok=False, error_message="length 必须在 1-10000 之间")
        if count <= 0 or count > 1000:
            return ToolRunResult(ok=False, error_message="count 必须在 1-1000 之间")

        charset_map = {
            "alphanumeric": string.ascii_letters + string.digits,
            "alphabetic": string.ascii_letters,
            "numeric": string.digits,
            "all": string.ascii_letters + string.digits + string.punctuation,
        }
        if charset not in charset_map:
            return ToolRunResult(ok=False, error_message=f"charset 必须是以下之一: {', '.join(charset_map.keys())}")
        chars = charset_map[charset]

        await ctx.emit_progress(30, None, f"生成 {count} 个长度 {length} 的随机字符串（字符集={charset}）")

        def _do_gen() -> list[str]:
            return ["".join(secrets.choice(chars) for _ in range(length)) for _ in range(count)]

        result = await asyncio.to_thread(_do_gen)
        await ctx.emit_progress(100, None, f"随机字符串生成完成：{count} 个")
        return ToolRunResult(ok=True, result_json={"strings": result})


class DevHexHandler(ToolHandler):
    """十六进制编解码工具。"""

    handler_id: str = "dev_hex"
    category: str = "dev"
    title: str = "十六进制编解码"
    description: str = "字符串与十六进制表示相互转换。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        mode: str = str(params.get("mode", "encode")).lower()
        input_text: str = str(params.get("input_text", ""))

        await ctx.emit_progress(20, None, f"Hex：模式={mode}，输入 {len(input_text)} 字符")

        try:
            if mode == "encode":
                await ctx.emit_progress(50, None, "执行 UTF-8 → Hex 编码…")
                encoded = binascii.hexlify(input_text.encode("utf-8")).decode("utf-8")
                await ctx.emit_progress(100, None, f"编码完成，输出 {len(encoded)} 字符")
                return ToolRunResult(ok=True, result_json={"output_text": encoded})
            if mode == "decode":
                await ctx.emit_progress(50, None, "执行 Hex → UTF-8 解码…")
                cleaned = re.sub(r"\s+", "", input_text)
                decoded = binascii.unhexlify(cleaned).decode("utf-8")
                await ctx.emit_progress(100, None, f"解码完成，输出 {len(decoded)} 字符")
                return ToolRunResult(ok=True, result_json={"output_text": decoded})
            return ToolRunResult(ok=False, error_message="mode 必须是 encode 或 decode")
        except (binascii.Error, ValueError) as exc:
            return ToolRunResult(ok=False, error_message=f"Hex 处理失败: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"Hex 处理失败: {exc}")


class DevMd5Handler(ToolHandler):
    """MD5 摘要计算工具。"""

    handler_id: str = "dev_md5"
    category: str = "dev"
    title: str = "MD5 计算"
    description: str = "对文本快速计算 MD5 摘要。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        input_text: str = str(params.get("input_text", ""))

        await ctx.emit_progress(30, None, f"MD5：输入 {len(input_text)} 字符")

        try:
            await ctx.emit_progress(60, None, "计算 MD5 摘要…")
            md5_hex = hashlib.md5(input_text.encode("utf-8")).hexdigest()
            await ctx.emit_progress(100, None, f"MD5 计算完成：{md5_hex}")
            return ToolRunResult(ok=True, result_json={"output_text": md5_hex})
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"MD5 计算失败: {exc}")


class DevUuidHandler(ToolHandler):
    """UUID 生成器。"""

    handler_id: str = "dev_uuid"
    category: str = "dev"
    title: str = "UUID 生成器"
    description: str = "批量生成 UUID v1 / v4 字符串。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        version: str = str(params.get("version", "4"))
        try:
            count = int(params.get("count", 1))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="count 必须是整数")
        if version not in ("1", "4"):
            return ToolRunResult(ok=False, error_message="version 必须是 1 或 4")
        if count <= 0 or count > 1000:
            return ToolRunResult(ok=False, error_message="count 必须在 1-1000 之间")

        await ctx.emit_progress(30, None, f"生成 {count} 个 UUID v{version}…")

        def _do_gen() -> list[str]:
            result: list[str] = []
            for _ in range(count):
                if version == "1":
                    result.append(str(uuid.uuid1()))
                else:
                    result.append(str(uuid.uuid4()))
            return result

        try:
            uuids = await asyncio.to_thread(_do_gen)
            await ctx.emit_progress(100, None, f"UUID 生成完成：{count} 个")
            return ToolRunResult(ok=True, result_json={"uuids": uuids})
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"UUID 生成失败: {exc}")


class DevRegexTestHandler(ToolHandler):
    """正则表达式测试工具。"""

    handler_id: str = "dev_regex_test"
    category: str = "dev"
    title: str = "正则测试"
    description: str = "输入正则与目标字符串，返回匹配结果。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        pattern: str = str(params.get("pattern", ""))
        input_text: str = str(params.get("input_text", ""))
        flags_str: str = str(params.get("flags", "")).strip()

        if not pattern:
            return ToolRunResult(ok=False, error_message="pattern 不能为空")

        await ctx.emit_progress(20, None, f"正则：{pattern}，flags={flags_str or '无'}")

        flag_map = {"i": re.IGNORECASE, "m": re.MULTILINE, "s": re.DOTALL, "x": re.VERBOSE}
        flags = 0
        invalid_flags = []
        for ch in flags_str.split(","):
            ch = ch.strip().lower()
            if not ch:
                continue
            if ch in flag_map:
                flags |= flag_map[ch]
            else:
                invalid_flags.append(ch)
        if invalid_flags:
            return ToolRunResult(ok=False, error_message=f"无效的 flags: {', '.join(invalid_flags)}（支持: i,m,s,x）")

        try:
            await ctx.emit_progress(50, None, "编译正则表达式…")
            compiled = re.compile(pattern, flags)
        except re.error as exc:
            return ToolRunResult(ok=False, error_message=f"正则表达式编译失败: {exc}")

        try:
            await ctx.emit_progress(70, None, "执行 findall 匹配…")
            matches = compiled.findall(input_text)
            # 统一为字符串列表
            str_matches: list[str] = []
            for m in matches:
                if isinstance(m, tuple):
                    str_matches.append(", ".join(str(x) for x in m))
                else:
                    str_matches.append(str(m))
            match_count = len(str_matches)
            await ctx.emit_progress(100, None, f"匹配完成：{match_count} 个匹配")
            return ToolRunResult(
                ok=True,
                result_json={"matches": str_matches, "match_count": match_count},
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"正则测试失败: {exc}")


class DevJwtDecodeHandler(ToolHandler):
    """JWT 解码工具（无需密钥）。"""

    handler_id: str = "dev_jwt_decode"
    category: str = "dev"
    title: str = "JWT 解码"
    description: str = "无需密钥解析 JWT Header 与 Payload。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        token: str = str(params.get("token", "")).strip()
        if not token:
            return ToolRunResult(ok=False, error_message="token 不能为空")

        await ctx.emit_progress(30, None, "解析 JWT 结构…")

        def _b64url_decode(s: str) -> bytes:
            # 补齐 base64url 填充
            padding = 4 - len(s) % 4
            if padding != 4:
                s += "=" * padding
            return base64.urlsafe_b64decode(s)

        try:
            parts = token.split(".")
            if len(parts) < 2:
                return ToolRunResult(ok=False, error_message="无效的 JWT：格式应为 header.payload.signature")
            header_b64, payload_b64 = parts[0], parts[1]
            await ctx.emit_progress(50, None, "base64url 解码 Header…")
            header_bytes = _b64url_decode(header_b64)
            header = json.loads(header_bytes.decode("utf-8"))
            await ctx.emit_progress(70, None, "base64url 解码 Payload…")
            payload_bytes = _b64url_decode(payload_b64)
            payload = json.loads(payload_bytes.decode("utf-8"))
            await ctx.emit_progress(100, None, "JWT 解码完成")
            return ToolRunResult(
                ok=True,
                result_json={"header": header, "payload": payload},
            )
        except (json.JSONDecodeError, ValueError, binascii.Error) as exc:
            return ToolRunResult(ok=False, error_message=f"JWT 解码失败: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"JWT 解码异常: {exc}")


class DevCronParseHandler(ToolHandler):
    """Cron 表达式解析工具。"""

    handler_id: str = "dev_cron_parse"
    category: str = "dev"
    title: str = "Cron 解析"
    description: str = "解释 cron 表达式并给出下 N 次执行时间。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        if not HAS_CRONITER:
            return ToolRunResult(ok=False, error_message="croniter 库未安装，无法解析 cron 表达式")
        expression: str = str(params.get("expression", "")).strip()
        try:
            count = int(params.get("count", 5))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="count 必须是整数")
        if not expression:
            return ToolRunResult(ok=False, error_message="expression 不能为空")
        if count <= 0 or count > 100:
            return ToolRunResult(ok=False, error_message="count 必须在 1-100 之间")

        await ctx.emit_progress(30, None, f"解析 cron 表达式：{expression}，返回下 {count} 次执行时间…")

        try:
            base = datetime.now()
            cron = croniter(expression, base)
            next_runs: list[str] = []
            for _ in range(count):
                nxt = cron.get_next(datetime)
                next_runs.append(nxt.isoformat())
            await ctx.emit_progress(100, None, f"Cron 解析完成：{count} 次执行时间")
            return ToolRunResult(
                ok=True,
                result_json={"next_runs": next_runs, "expression": expression},
            )
        except (KeyError, ValueError) as exc:
            return ToolRunResult(ok=False, error_message=f"Cron 表达式无效: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"Cron 解析异常: {exc}")


# ---------------------------------------------------------------------------
# 占位工具（is_real=False）
# ---------------------------------------------------------------------------
class _DevPlaceholder(ToolHandler):
    """通用占位工具：run() 必失败。"""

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
def register_dev_tools() -> None:
    """注册开发类全部工具。"""
    tool_registry.register(DevBase64Handler())
    tool_registry.register(DevJsonFmtHandler())
    tool_registry.register(DevUrlCodecHandler())
    tool_registry.register(DevTimestampHandler())
    tool_registry.register(DevQrcodeGenHandler())
    tool_registry.register(DevQrcodeParseHandler())
    tool_registry.register(DevRandstrHandler())
    tool_registry.register(DevHexHandler())
    tool_registry.register(DevMd5Handler())
    tool_registry.register(DevUuidHandler())
    tool_registry.register(DevRegexTestHandler())
    tool_registry.register(DevJwtDecodeHandler())
    tool_registry.register(DevCronParseHandler())

    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_DevPlaceholder,),
            {
                "handler_id": pid,
                "category": "dev",
                "title": title,
                "description": description,
            },
        )
        tool_registry.register(cls())

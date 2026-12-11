from __future__ import annotations

import asyncio
import json
import os
import re
import socket
import ssl
import subprocess
import time
from datetime import datetime, timezone
from typing import Any

import dns.asyncresolver
import dns.exception

from app.tools.registry import TaskContext, ToolHandler, ToolRunResult, tool_registry

try:
    import httpx
    HAS_HTTPX = True
except ImportError:
    HAS_HTTPX = False

try:
    import whois
    HAS_WHOIS = True
except ImportError:
    HAS_WHOIS = False


# ---------------------------------------------------------------------------
# 占位工具元信息（网络工具 9 = 2 真 + 7 占位）
# ---------------------------------------------------------------------------
_PLACEHOLDERS: list[tuple[str, str, str]] = [
    ("net_mtr", "MTR 诊断", "综合 traceroute + ping 的持续丢包测试（占位）。"),
]


# ---------------------------------------------------------------------------
# 真实工具
# ---------------------------------------------------------------------------
_VALID_DNS_RECORD_TYPES: frozenset[str] = frozenset({
    "A", "AAAA", "CNAME", "MX", "TXT", "NS", "SOA", "PTR", "SRV", "CAA", "NAPTR",
})


class NetPingHandler(ToolHandler):
    """跨平台调用 ping（Windows 用 -n，Unix 用 -c），shell=False。"""

    handler_id: str = "net_ping"
    category: str = "net"
    title: str = "Ping 测试"
    description: str = "对指定主机进行 Ping，返回最小/最大/平均延迟与丢包率。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        host: str = str(params.get("host", "")).strip()
        try:
            count = int(params.get("count", 4))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="count 必须是正整数")

        if not host:
            return ToolRunResult(ok=False, error_message="host 不能为空")
        if len(host) > 255:
            return ToolRunResult(ok=False, error_message="host 太长（>255）")
        if count <= 0 or count > 100:
            return ToolRunResult(ok=False, error_message="count 必须在 1-100 之间")

        emit_progress = ctx.emit_progress
        flag = "-n" if os.name == "nt" else "-c"
        args = ["ping", flag, str(count), host]

        await emit_progress(10, None, f"启动 ping {host}（{count} 次）…")
        try:
            proc = await asyncio.create_subprocess_exec(
                *args,
                shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            await emit_progress(90, None, "ping 返回，开始解析延迟与丢包率…")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"ping 执行失败: {exc}")

        raw = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")
        combined = raw or err

        # 解析最小/最大/平均 ms
        min_ms: float | None = None
        max_ms: float | None = None
        avg_ms: float | None = None
        loss_pct: float | None = None
        success = proc.returncode == 0

        # 通用丢包正则
        loss_match = re.search(r"(\d+(?:\.\d+)?)\s*%", combined)
        if loss_match:
            try:
                loss_pct = float(loss_match.group(1))
            except ValueError:
                loss_pct = None

        # 平均值（unix: min/avg/max/stddev = ...）
        m1 = re.search(r"=\s*([\d.]+)/([\d.]+)/([\d.]+)/([\d.]+)\s*ms", combined)
        if m1:
            try:
                min_ms = float(m1.group(1))
                avg_ms = float(m1.group(2))
                max_ms = float(m1.group(3))
            except ValueError:
                pass

        # Windows 风格: Minimum = 23ms, Maximum = 25ms, Average = 24ms
        m2_min = re.search(r"Minimum\s*=\s*(\d+)\s*ms", combined, re.IGNORECASE)
        m2_max = re.search(r"Maximum\s*=\s*(\d+)\s*ms", combined, re.IGNORECASE)
        m2_avg = re.search(r"Average\s*=\s*(\d+)\s*ms", combined, re.IGNORECASE)
        if m2_min and min_ms is None:
            min_ms = float(m2_min.group(1))
        if m2_max and max_ms is None:
            max_ms = float(m2_max.group(1))
        if m2_avg and avg_ms is None:
            avg_ms = float(m2_avg.group(1))

        raw_tail = combined[-500:]
        await emit_progress(
            100,
            None,
            f"解析完成：丢包率 {loss_pct if loss_pct is not None else 'N/A'}%，平均 {avg_ms if avg_ms is not None else 'N/A'} ms",
        )
        return ToolRunResult(
            ok=True,
            result_json={
                "host": host,
                "success": success,
                "min_ms": min_ms,
                "max_ms": max_ms,
                "avg_ms": avg_ms,
                "loss_pct": loss_pct,
                "raw_output_tail": raw_tail,
            },
        )


class NetDnsQueryHandler(ToolHandler):
    """使用 dnspython 异步解析器查询 DNS 记录。"""

    handler_id: str = "net_dns_query"
    category: str = "net"
    title: str = "DNS 查询"
    description: str = "按记录类型（A/AAAA/CNAME/MX/TXT/NS 等）查询 DNS 解析结果。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        name: str = str(params.get("name", "")).strip()
        try:
            record_type: str = str(params.get("record_type", "A")).strip().upper()
        except Exception:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message="record_type 必须是字符串")

        if not name:
            return ToolRunResult(ok=False, error_message="name 不能为空")
        if len(name) > 255:
            return ToolRunResult(ok=False, error_message="name 太长（>255）")
        if not _VALID_DNS_RECORD_TYPES.__contains__(record_type):
            return ToolRunResult(
                ok=False,
                error_message=f"record_type 必须是以下之一：{', '.join(sorted(_VALID_DNS_RECORD_TYPES))}",
            )

        emit_progress = ctx.emit_progress
        await emit_progress(15, None, f"准备 DNS 查询：{name} / {record_type}（使用系统默认 Resolver）")

        try:
            resolver = dns.asyncresolver.Resolver()
            answer = await resolver.resolve(name, record_type)
            await emit_progress(75, None, f"收到应答：解析 RR 集并格式化…")

            records: list[str] = []
            ttl: int | None = None
            for rr in answer.rrset or []:
                txt = rr.to_text()
                records.append(txt)
                if ttl is None:
                    ttl = int(rr.ttl) if hasattr(rr, "ttl") else None

            await emit_progress(100, None, f"解析完成：{len(records)} 条记录，TTL={ttl if ttl is not None else 'N/A'}")
            return ToolRunResult(
                ok=True,
                result_json={
                    "name": name,
                    "type": record_type,
                    "records": records,
                    "ttl": ttl,
                },
            )
        except dns.exception.DNSException as exc:
            return ToolRunResult(
                ok=False,
                error_message=f"DNS 查询失败: {type(exc).__name__}: {exc}",
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"DNS 查询异常: {exc}")


class NetHttpTestHandler(ToolHandler):
    handler_id: str = "net_http_test"
    category: str = "net"
    title: str = "HTTP 测试"
    description: str = "发起 HTTP 请求并返回状态码、响应头与响应体。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        if not HAS_HTTPX:
            return ToolRunResult(ok=False, error_message="httpx 库未安装，无法使用 HTTP 测试功能")
        url: str = str(params.get("url", "")).strip()
        method: str = str(params.get("method", "GET")).upper()
        headers_json: str | None = params.get("headers_json")
        body: str | None = params.get("body")
        try:
            timeout = float(params.get("timeout", 10))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="timeout 必须是数字")

        if not url:
            return ToolRunResult(ok=False, error_message="url 不能为空")
        if not (url.startswith("http://") or url.startswith("https://")):
            return ToolRunResult(ok=False, error_message="url 必须以 http:// 或 https:// 开头")
        valid_methods = {"GET", "POST", "PUT", "DELETE", "HEAD"}
        if method not in valid_methods:
            return ToolRunResult(ok=False, error_message=f"method 必须是以下之一: {', '.join(sorted(valid_methods))}")

        headers: dict[str, str] = {}
        if headers_json:
            try:
                parsed = json.loads(str(headers_json))
                if isinstance(parsed, dict):
                    headers = {str(k): str(v) for k, v in parsed.items()}
                else:
                    return ToolRunResult(ok=False, error_message="headers_json 必须是 JSON 对象")
            except json.JSONDecodeError as exc:
                return ToolRunResult(ok=False, error_message=f"headers_json 解析失败: {exc}")

        await ctx.emit_progress(10, None, f"准备 {method} 请求：{url}（超时 {timeout}s）")
        try:
            async with httpx.AsyncClient() as client:
                start = datetime.now(timezone.utc)
                resp = await client.request(
                    method, url, headers=headers or None, content=body, timeout=timeout,
                )
                elapsed_ms = int((datetime.now(timezone.utc) - start).total_seconds() * 1000)
                resp_headers = {k: v for k, v in resp.headers.items()}
                body_text = resp.text[:2000] if resp.text else ""
                await ctx.emit_progress(100, None, f"请求完成：状态 {resp.status_code}，耗时 {elapsed_ms}ms")
                return ToolRunResult(
                    ok=True,
                    result_json={
                        "status_code": resp.status_code,
                        "headers": resp_headers,
                        "body": body_text,
                        "elapsed_ms": elapsed_ms,
                    },
                )
        except httpx.TimeoutException:
            return ToolRunResult(ok=False, error_message=f"请求超时（{timeout}s）")
        except httpx.RequestError as exc:
            return ToolRunResult(ok=False, error_message=f"HTTP 请求失败: {exc}")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"HTTP 测试异常: {exc}")


class NetTracerouteHandler(ToolHandler):
    handler_id: str = "net_traceroute"
    category: str = "net"
    title: str = "路由追踪"
    description: str = "到目标主机的路由跳数信息。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        host: str = str(params.get("host", "")).strip()
        try:
            max_hops = int(params.get("max_hops", 20))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="max_hops 必须是整数")
        if not host:
            return ToolRunResult(ok=False, error_message="host 不能为空")
        if max_hops <= 0 or max_hops > 64:
            return ToolRunResult(ok=False, error_message="max_hops 必须在 1-64 之间")

        if os.name == "nt":
            args = ["tracert", "-h", str(max_hops), "-d", host]
        else:
            args = ["traceroute", "-m", str(max_hops), "-n", host]

        await ctx.emit_progress(10, None, f"启动 {'tracert' if os.name == 'nt' else 'traceroute'} {host}（最大 {max_hops} 跳）…")
        try:
            proc = await asyncio.create_subprocess_exec(
                *args, shell=False,
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            stdout, stderr = await proc.communicate()
            await ctx.emit_progress(90, None, "路由追踪返回，开始解析…")
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"traceroute 执行失败: {exc}")

        raw = stdout.decode("utf-8", errors="replace")
        err = stderr.decode("utf-8", errors="replace")
        combined = raw or err

        # 解析跳数：匹配行首的数字
        hop_count = 0
        for line in combined.splitlines():
            line_stripped = line.strip()
            if line_stripped and re.match(r"^\d+", line_stripped):
                hop_count += 1

        await ctx.emit_progress(100, None, f"解析完成：共 {hop_count} 跳")
        return ToolRunResult(
            ok=True,
            result_json={
                "raw_output": combined,
                "hop_count": hop_count,
            },
        )


class NetWhoisHandler(ToolHandler):
    handler_id: str = "net_whois"
    category: str = "net"
    title: str = "WHOIS 查询"
    description: str = "查询域名注册信息。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        if not HAS_WHOIS:
            return ToolRunResult(ok=False, error_message="python-whois 库未安装，无法使用 WHOIS 查询功能")
        domain: str = str(params.get("domain", "")).strip()
        if not domain:
            return ToolRunResult(ok=False, error_message="domain 不能为空")

        await ctx.emit_progress(20, None, f"查询 WHOIS：{domain}…")

        def _do_whois() -> tuple[bool, Any, str]:
            try:
                w = whois.whois(domain)
                return True, w, ""
            except Exception as exc:  # noqa: BLE001
                return False, None, str(exc)

        try:
            ok, w, msg = await asyncio.to_thread(_do_whois)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"WHOIS 查询失败: {msg}")

            def _to_iso(value: Any) -> Any:
                if value is None:
                    return None
                if isinstance(value, list):
                    return [_to_iso(v) for v in value]
                if isinstance(value, datetime):
                    return value.isoformat()
                return value

            result = {
                "domain_name": w.domain_name,
                "registrar": w.registrar,
                "creation_date": _to_iso(w.creation_date),
                "expiration_date": _to_iso(w.expiration_date),
                "name_servers": w.name_servers,
                "status": w.status,
                "emails": w.emails,
            }
            await ctx.emit_progress(100, None, f"WHOIS 查询完成：{w.domain_name}")
            return ToolRunResult(ok=True, result_json=result)
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"WHOIS 查询异常: {exc}")


class NetSslCheckHandler(ToolHandler):
    handler_id: str = "net_ssl_check"
    category: str = "net"
    title: str = "SSL 证书检查"
    description: str = "检查域名 HTTPS 证书信息与过期时间。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        host: str = str(params.get("host", "")).strip()
        try:
            port = int(params.get("port", 443))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="port 必须是整数")
        if not host:
            return ToolRunResult(ok=False, error_message="host 不能为空")
        if port <= 0 or port > 65535:
            return ToolRunResult(ok=False, error_message="port 必须在 1-65535 之间")

        await ctx.emit_progress(15, None, f"连接 {host}:{port} 获取 SSL 证书…")

        def _do_ssl_check() -> tuple[bool, Any, str]:
            try:
                context = ssl.create_default_context()
                with socket.create_connection((host, port), timeout=10) as sock:
                    with context.wrap_socket(sock, server_hostname=host) as ssock:
                        cert = ssock.getpeercert()
                return True, cert, ""
            except Exception as exc:  # noqa: BLE001
                return False, None, str(exc)

        try:
            ok, cert, msg = await asyncio.to_thread(_do_ssl_check)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"SSL 证书检查失败: {msg}")

            def _format_subject_issuer(field: list[tuple[tuple[str, str], ...]]) -> list[dict[str, str]]:
                result_list: list[dict[str, str]] = []
                for item in field:
                    d: dict[str, str] = {}
                    for pair in item:
                        d[pair[0]] = pair[1]
                    result_list.append(d)
                return result_list

            not_after_str = cert.get("notAfter")
            days_until_expiry: int | None = None
            is_valid = False
            if not_after_str:
                try:
                    not_after_dt = datetime.strptime(not_after_str, "%b %d %H:%M:%S %Y %Z")
                    not_after_dt = not_after_dt.replace(tzinfo=timezone.utc)
                    days_until_expiry = (not_after_dt - datetime.now(timezone.utc)).days
                    is_valid = days_until_expiry > 0
                except ValueError:
                    pass

            result = {
                "subject": _format_subject_issuer(cert.get("subject", [])),
                "issuer": _format_subject_issuer(cert.get("issuer", [])),
                "notBefore": cert.get("notBefore"),
                "notAfter": not_after_str,
                "serialNumber": cert.get("serialNumber"),
                "version": cert.get("version"),
                "subjectAltName": cert.get("subjectAltName"),
                "days_until_expiry": days_until_expiry,
                "is_valid": is_valid,
            }
            await ctx.emit_progress(100, None, f"SSL 证书检查完成：剩余 {days_until_expiry if days_until_expiry is not None else 'N/A'} 天")
            return ToolRunResult(ok=True, result_json=result)
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"SSL 证书检查异常: {exc}")


class NetTcpPingHandler(ToolHandler):
    handler_id: str = "net_tcp_ping"
    category: str = "net"
    title: str = "TCP 连通性"
    description: str = "探测指定 host:port 的 TCP 连通性与 RTT。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        host: str = str(params.get("host", "")).strip()
        try:
            port = int(params.get("port", 80))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="port 必须是整数")
        try:
            count = int(params.get("count", 4))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="count 必须是整数")
        try:
            timeout = float(params.get("timeout", 2))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="timeout 必须是数字")
        if not host:
            return ToolRunResult(ok=False, error_message="host 不能为空")
        if port <= 0 or port > 65535:
            return ToolRunResult(ok=False, error_message="port 必须在 1-65535 之间")
        if count <= 0 or count > 100:
            return ToolRunResult(ok=False, error_message="count 必须在 1-100 之间")
        if timeout <= 0 or timeout > 60:
            return ToolRunResult(ok=False, error_message="timeout 必须在 0-60 之间")

        await ctx.emit_progress(10, None, f"TCP ping {host}:{port}，共 {count} 次，超时 {timeout}s…")

        def _do_ping() -> list[dict[str, Any]]:
            results: list[dict[str, Any]] = []
            for _ in range(count):
                start = time.perf_counter()
                try:
                    with socket.create_connection((host, port), timeout=timeout):
                        rtt = (time.perf_counter() - start) * 1000
                        results.append({"success": True, "rtt_ms": round(rtt, 2)})
                except Exception:
                    results.append({"success": False, "rtt_ms": None})
            return results

        try:
            results = await asyncio.to_thread(_do_ping)
            success_results = [r for r in results if r["success"]]
            avg_rtt = round(sum(r["rtt_ms"] for r in success_results) / len(success_results), 2) if success_results else None
            loss_pct = round((1 - len(success_results) / count) * 100, 1)
            await ctx.emit_progress(100, None, f"TCP ping 完成：成功 {len(success_results)}/{count}，平均 {avg_rtt if avg_rtt is not None else 'N/A'} ms，丢包 {loss_pct}%")
            return ToolRunResult(
                ok=True,
                result_json={
                    "host": host,
                    "port": port,
                    "results": results,
                    "avg_rtt": avg_rtt,
                    "loss_pct": loss_pct,
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"TCP ping 失败: {exc}")


class NetSpeedtestHandler(ToolHandler):
    handler_id: str = "net_speedtest"
    category: str = "net"
    title: str = "网速测试"
    description: str = "下载测试文件测量下行带宽（Mbps）。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        if not HAS_HTTPX:
            return ToolRunResult(ok=False, error_message="httpx 库未安装，无法使用网速测试功能")
        url: str = str(params.get("url", "")).strip()
        try:
            timeout = float(params.get("timeout", 15))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="timeout 必须是数字")
        if not url:
            url = "https://speed.cloudflare.com/__down?bytes=10000000"
        if not (url.startswith("http://") or url.startswith("https://")):
            return ToolRunResult(ok=False, error_message="url 必须以 http:// 或 https:// 开头")

        await ctx.emit_progress(10, None, f"开始下载测速：{url}（超时 {timeout}s）…")

        def _do_download() -> tuple[bool, int, float, str]:
            try:
                start = time.perf_counter()
                with httpx.Client(timeout=timeout) as client:
                    resp = client.get(url)
                    size_bytes = len(resp.content)
                elapsed_ms = (time.perf_counter() - start) * 1000
                return True, size_bytes, elapsed_ms, ""
            except Exception as exc:  # noqa: BLE001
                return False, 0, 0, str(exc)

        try:
            ok, size_bytes, elapsed_ms, msg = await asyncio.to_thread(_do_download)
            if not ok:
                return ToolRunResult(ok=False, error_message=f"网速测试失败: {msg}")
            speed_mbps = round((size_bytes * 8) / (elapsed_ms / 1000) / 1_000_000, 2) if elapsed_ms > 0 else 0
            await ctx.emit_progress(100, None, f"测速完成：{speed_mbps} Mbps，下载 {size_bytes:,} bytes，耗时 {elapsed_ms:.0f} ms")
            return ToolRunResult(
                ok=True,
                result_json={
                    "speed_mbps": speed_mbps,
                    "size_bytes": size_bytes,
                    "elapsed_ms": round(elapsed_ms, 2),
                },
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"网速测试异常: {exc}")


# ---------------------------------------------------------------------------
# 占位工具（is_real=False）
# ---------------------------------------------------------------------------
class _NetPlaceholder(ToolHandler):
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
def register_net_tools() -> None:
    """注册网络类全部工具。"""
    tool_registry.register(NetPingHandler())
    tool_registry.register(NetDnsQueryHandler())
    tool_registry.register(NetHttpTestHandler())
    tool_registry.register(NetTracerouteHandler())
    tool_registry.register(NetWhoisHandler())
    tool_registry.register(NetSslCheckHandler())
    tool_registry.register(NetTcpPingHandler())
    tool_registry.register(NetSpeedtestHandler())

    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_NetPlaceholder,),
            {
                "handler_id": pid,
                "category": "net",
                "title": title,
                "description": description,
            },
        )
        tool_registry.register(cls())

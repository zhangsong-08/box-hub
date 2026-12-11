from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

import psutil

from app.tools.registry import TaskContext, ToolHandler, ToolRunResult, tool_registry


# ---------------------------------------------------------------------------
# 占位工具元信息（系统工具 14 = 2 真 + 12 占位）
# ---------------------------------------------------------------------------
_PLACEHOLDERS: list[tuple[str, str, str]] = [
    ("sys_disk_info", "磁盘信息", "列出挂载点及空间使用情况（占位）。"),
    ("sys_mem_info", "内存信息", "物理/虚拟内存详细信息（占位）。"),
    ("sys_cpu_info", "CPU 信息", "CPU 型号、核心数、频率等（占位）。"),
    ("sys_net_info", "网络接口", "网卡、IP、流量统计（占位）。"),
    ("sys_env_list", "环境变量", "列出进程的环境变量（占位）。"),
    ("sys_service_ctrl", "服务控制", "启停/查看系统服务（占位）。"),
    ("sys_scheduled_task", "定时任务", "查看/管理 cron 或计划任务（占位）。"),
    ("sys_boot_time", "开机时长", "显示系统启动时间与运行时长（占位）。"),
    ("sys_kill_process", "终止进程", "按 PID 或名称结束进程（占位）。"),
    ("sys_open_ports", "开放端口", "列出监听的 TCP/UDP 端口（占位）。"),
    ("sys_user_list", "用户列表", "列出系统用户及登录状态（占位）。"),
    ("sys_event_log", "事件日志", "读取系统日志 / Windows 事件（占位）。"),
]


# ---------------------------------------------------------------------------
# 真实工具
# ---------------------------------------------------------------------------
class SysCleanTmpHandler(ToolHandler):
    """清理 DATA_DIR/tmp/* 下的所有文件与子目录。"""

    handler_id: str = "sys_clean_tmp"
    category: str = "system"
    title: str = "清理临时目录"
    description: str = "删除 data/tmp 目录下全部文件与子目录，返回删除数量与释放字节数。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        force: bool = bool(params.get("force", False))

        # 临时目录位置：从 settings DATA_DIR / tmp 获取
        from app.config import settings  # 延迟导入，避免循环
        import shutil

        tmp_dir = Path(settings.DATA_DIR) / "tmp"
        emit_progress = ctx.emit_progress

        if not tmp_dir.exists():
            await emit_progress(100, None, "临时目录不存在，无需清理。")
            return ToolRunResult(
                ok=True,
                result_json={"deleted_count": 0, "freed_bytes": 0},
            )

        # 为了安全，非 force 模式下做个简单校验（仅删除非系统敏感路径）
        safe_parent = Path(settings.DATA_DIR).resolve()
        tmp_resolved = tmp_dir.resolve()
        if safe_parent not in tmp_resolved.parents and tmp_resolved != safe_parent:
            return ToolRunResult(ok=False, error_message="临时目录位置不合法，已取消清理")

        deleted_count: dict[str, int] = {"n": 0}
        freed_bytes: dict[str, int] = {"b": 0}

        # 先扫描条目数量用于进度条
        try:
            all_entries: list[Path] = list(tmp_dir.iterdir())
        except OSError as exc:
            return ToolRunResult(ok=False, error_message=f"无法扫描临时目录: {exc}")
        total_entries = len(all_entries)

        await emit_progress(10, None, f"扫描完成：共 {total_entries} 项，开始清理（force={force}）…")

        try:
            main_loop = asyncio.get_running_loop()
        except RuntimeError:
            main_loop = None

        def _report(pct_value: int, message: str | None = None) -> None:
            if main_loop is None:
                return
            try:
                future = asyncio.run_coroutine_threadsafe(emit_progress(pct_value, None, message), main_loop)
                future.result(timeout=2)
            except Exception:
                pass

        def _do_clean() -> None:
            for idx, entry in enumerate(all_entries, start=1):
                try:
                    if entry.is_file() or entry.is_symlink():
                        try:
                            size = entry.stat().st_size
                        except OSError:
                            size = 0
                        entry.unlink()
                        deleted_count["n"] += 1
                        freed_bytes["b"] += size
                    elif entry.is_dir():
                        # 先统计目录大小
                        for p in entry.rglob("*"):
                            if p.is_file():
                                try:
                                    freed_bytes["b"] += p.stat().st_size
                                except OSError:
                                    pass
                        shutil.rmtree(entry, ignore_errors=force)
                        deleted_count["n"] += 1
                except OSError as exc:
                    if force:
                        continue
                    raise RuntimeError(f"清理 {entry.name} 失败: {exc}") from exc
                if total_entries > 0:
                    pct = 10 + int(idx / total_entries * 88)  # 10 → 98
                    if idx == 1 or idx == total_entries or idx % max(1, total_entries // 10) == 0:
                        _report(
                            pct,
                            f"已清理 {idx}/{total_entries} 项（已删 {deleted_count['n']}，释放 {freed_bytes['b']:,} bytes）…",
                        )

        try:
            await asyncio.to_thread(_do_clean)
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(
                ok=False,
                error_message=f"清理临时目录失败（已清理 {deleted_count['n']} 项）: {exc}",
            )

        await emit_progress(
            100,
            None,
            f"清理完成：删除 {deleted_count['n']} 项，释放 {freed_bytes['b']:,} bytes",
        )
        return ToolRunResult(
            ok=True,
            result_json={
                "deleted_count": deleted_count["n"],
                "freed_bytes": freed_bytes["b"],
            },
        )


class SysPsInfoHandler(ToolHandler):
    """使用 psutil 获取进程列表（按内存降序取前 N 个）。"""

    handler_id: str = "sys_ps_info"
    category: str = "system"
    title: str = "进程列表"
    description: str = "返回系统进程列表，默认按内存占用降序取前 20。"
    is_real: bool = True
    engine_required: str | None = None

    async def run(self, params: dict[str, Any], ctx: TaskContext) -> ToolRunResult:  # noqa: ARG002
        try:
            top_n = int(params.get("top_n", 20))
        except (TypeError, ValueError):
            return ToolRunResult(ok=False, error_message="top_n 必须是正整数")
        if top_n <= 0 or top_n > 500:
            return ToolRunResult(ok=False, error_message="top_n 必须在 1-500 之间")

        emit_progress = ctx.emit_progress
        await emit_progress(10, None, f"psutil：刷新采样（top_n={top_n}），间隔后采集快照…")

        def _do_fetch() -> list[dict[str, Any]]:
            # 先调用一次 cpu_percent(interval=0.2) 做间隔刷新，否则 cpu_percent 首次返回 0.0 无意义
            try:
                psutil.cpu_percent(interval=None)
            except Exception:
                pass

            processes: list[psutil.Process] = list(
                psutil.process_iter(["pid", "name", "cpu_percent", "memory_percent"])
            )

            # 间隔一小段后再读取以获得合理的 CPU 采样
            import time

            time.sleep(0.2)

            results: list[dict[str, Any]] = []
            for proc in processes:
                try:
                    info = proc.info
                    results.append(
                        {
                            "pid": info.get("pid"),
                            "name": info.get("name"),
                            "cpu_percent": info.get("cpu_percent"),
                            "memory_percent": info.get("memory_percent"),
                        }
                    )
                except (psutil.NoSuchProcess, psutil.AccessDenied):
                    continue
            # 按 memory_percent 降序
            results.sort(key=lambda x: float(x.get("memory_percent") or 0.0), reverse=True)
            return results[:top_n]

        try:
            await emit_progress(50, None, "psutil：按内存%降序整理进程列表…")
            processes = await asyncio.to_thread(_do_fetch)
            await emit_progress(100, None, f"扫描完成：返回前 {len(processes)} 个进程（按 memory% 降序）")
            return ToolRunResult(
                ok=True,
                result_json={"processes": processes, "count": len(processes)},
            )
        except Exception as exc:  # noqa: BLE001
            return ToolRunResult(ok=False, error_message=f"获取进程列表失败: {exc}")


# ---------------------------------------------------------------------------
# 占位工具（is_real=False）
# ---------------------------------------------------------------------------
class _SystemPlaceholder(ToolHandler):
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
def register_system_tools() -> None:
    """注册系统类全部工具（2 真 + 12 占位）。"""
    tool_registry.register(SysCleanTmpHandler())
    tool_registry.register(SysPsInfoHandler())

    for pid, title, description in _PLACEHOLDERS:
        cls = type(
            f"{pid.title().replace('_', '')}Placeholder",
            (_SystemPlaceholder,),
            {
                "handler_id": pid,
                "category": "system",
                "title": title,
                "description": description,
            },
        )
        tool_registry.register(cls())

import { Fragment, useCallback, useEffect, useRef, useState } from "react";
import { useLocation } from "react-router-dom";
import { useI18n } from "@/hooks/useI18n";
import { useOwnerHash } from "@/hooks/useOwnerHash";

type TaskItem = {
  id: string;
  task_type: string;
  status: "pending" | "running" | "success" | "failed" | "cancelled";
  progress: number;
  speed?: string | null;
  error?: string | null;
  params?: Record<string, unknown> | null;
  output?: Record<string, unknown> | null;
  result_path?: string | null;
  download_token?: string | null;
  created_at: string;
  started_at?: string | null;
  finished_at?: string | null;
};

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");
export const BH_TASKS_UPDATED_EVENT = "boxhub-tasks-updated";

const statusStyles: Record<string, string> = {
  pending: "bg-slate-500/15 text-slate-700 dark:text-slate-300 border-slate-500/30",
  running: "bg-blue-500/15 text-blue-700 dark:text-blue-300 border-blue-500/30",
  success: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  failed: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
  cancelled: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
};

/**
 * 订阅 SSE 任务全局流。注意：后端广播使用命名事件：created / started / finished / failed / cancelled / progress
 * 不能仅用 es.onmessage（只接收无 event: 头的消息），必须用 addEventListener 分别订阅。
 */
function useTasksStream(onEvent: () => void) {
  useEffect(() => {
    let alive = true;
    let es: EventSource | null = null;
    try {
      es = new EventSource(`${API}/api/tasks/stream`, { withCredentials: false });
      const trigger = (): void => { if (alive) onEvent(); };
      es.addEventListener("hello", trigger);
      es.addEventListener("created", trigger);
      es.addEventListener("started", trigger);
      es.addEventListener("finished", trigger);
      es.addEventListener("failed", trigger);
      es.addEventListener("cancelled", trigger);
      es.addEventListener("progress", trigger);
    } catch {
      es = null;
    }
    return () => {
      alive = false;
      if (es) try { es.close(); } catch { /* ignore */ }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);
}

/**
 * 跨页面任务刷新：Category 页面提交任务后会派发 BH_TASKS_UPDATED_EVENT 自定义事件。
 * 同时监听 visibilitychange（切回页面时拉一次）以保证用户切回任务中心时数据是最新的。
 * 注意：使用 ref 存储回调，避免依赖 refresh 导致每次 re-render 重新注册监听器或触发 useEffect 死循环。
 */
function useTasksExternalRefresh(getRefresh: () => (() => Promise<void>)) {
  const location = useLocation();
  const refreshRef = useRef<() => Promise<void>>(getRefresh());
  useEffect(() => { refreshRef.current = getRefresh(); });

  // 路由 pathname 变化时（含首次 mount 进入 /tasks）刷新一次
  const firstPathRef = useRef<string | null>(null);
  useEffect(() => {
    const path = location.pathname;
    if (firstPathRef.current !== path) {
      firstPathRef.current = path;
      void refreshRef.current();
    }
  }, [location.pathname]);

  // 自定义事件 + 页面可见性
  useEffect(() => {
    const onCustom = (): void => { void refreshRef.current(); };
    const onVis = (): void => { if (document.visibilityState === "visible") void refreshRef.current(); };
    window.addEventListener(BH_TASKS_UPDATED_EVENT, onCustom);
    document.addEventListener("visibilitychange", onVis);
    return () => {
      window.removeEventListener(BH_TASKS_UPDATED_EVENT, onCustom);
      document.removeEventListener("visibilitychange", onVis);
    };
  }, []);
}

export default function TasksPage() {
  const { t } = useI18n();
  const { identity, ownerHash, signOut } = useOwnerHash();
  const [items, setItems] = useState<TaskItem[]>([]);
  const [filter, setFilter] = useState<string>("all");
  const [keyword, setKeyword] = useState("");
  const [stats, setStats] = useState({ total: 0, running: 0, success: 0, failed: 0 });
  const [loading, setLoading] = useState<boolean>(true);
  const [expandedId, setExpandedId] = useState<string | null>(null);

  const refresh = useCallback(async (): Promise<void> => {
    setLoading(true);
    try {
      const r = await fetch(`${API}/api/tasks?page=1&per_page=200&owner_hash=${encodeURIComponent(ownerHash)}`);
      if (!r.ok) return;
      const j = await r.json() as { items?: TaskItem[]; total?: number };
      const arr: TaskItem[] = j.items ?? [];
      setItems(arr);
      setStats({
        total: typeof j.total === "number" ? j.total : arr.length,
        running: arr.filter((t) => t.status === "running").length,
        success: arr.filter((t) => t.status === "success").length,
        failed: arr.filter((t) => t.status === "failed").length,
      });
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
    }
  }, [ownerHash]);

  useTasksExternalRefresh(() => refresh);
  useTasksStream(refresh);

  // 登录 / 退出后自动切换为对应身份的任务列表
  useEffect(() => {
    void refresh();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ownerHash]);

  const filtered = items.filter((t) => {
    if (filter !== "all" && t.status !== filter) return false;
    if (keyword && !t.task_type.toLowerCase().includes(keyword.toLowerCase()) && !t.id.includes(keyword)) return false;
    return true;
  });

  const cancel = async (id: string) => {
    try {
      await fetch(`${API}/api/tasks/${id}`, { method: "DELETE" });
      refresh();
    } catch {}
  };
  const retry = async (id: string) => {
    try {
      setExpandedId((cur) => (cur === null ? id : cur)); // 点击重试同时展开该行，方便看参数与新状态
      await fetch(`${API}/api/tasks/${id}/retry`, { method: "POST" });
      refresh();
    } catch {}
  };

  const fmtDate = (s: string | null | undefined): string => {
    if (!s) return "—";
    try {
      return new Date(s).toLocaleString();
    } catch {
      return String(s);
    }
  };
  const fmtJSON = (v: unknown): string => {
    if (v == null) return "—";
    try {
      return JSON.stringify(v, null, 2);
    } catch {
      return String(v);
    }
  };

  // 程序化下载：fetch+blob 避免触发 beforeunload 弹窗，同时正确保存文件名
  const [downloadMsg, setDownloadMsg] = useState<{ level: "ok" | "err"; text: string } | null>(null);
  const download = async (task: TaskItem): Promise<void> => {
    if (!task.download_token) return;
    setDownloadMsg(null);
    const url = `${API}/api/downloads/${task.download_token}`;
    try {
      const resp = await fetch(url, { method: "GET" });
      if (!resp.ok) {
        let msg = `${t("task.downloadFailed")}（HTTP ${resp.status}）`;
        try {
          const j = await resp.json();
          if (j?.detail) msg = `${msg}：${String(j.detail)}`;
        } catch { /* ignore */ }
        setDownloadMsg({ level: "err", text: msg });
        return;
      }
      const ct = resp.headers.get("content-type") ?? "";
      if (ct.includes("application/json")) {
        const j = await resp.json();
        setDownloadMsg({ level: "err", text: `${t("task.downloadFailed")}：${j?.detail ?? "返回了 JSON 错误"}` });
        return;
      }
      const blob = await resp.blob();
      const cd = resp.headers.get("content-disposition") ?? "";
      let filename = `boxhub_task_${task.id}`;
      const m = cd.match(/filename\*?=(?:UTF-8''|")?([^";]+)/i);
      if (m && m[1]) filename = decodeURIComponent(m[1].replace(/^UTF-8''/i, ""));
      const blobUrl = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = blobUrl;
      a.download = filename;
      a.rel = "noopener";
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      window.setTimeout(() => {
        document.body.removeChild(a);
        window.URL.revokeObjectURL(blobUrl);
      }, 0);
      setDownloadMsg({ level: "ok", text: `${t("task.downloadStarted")}${filename}` });
    } catch (e) {
      const msg = `${t("task.downloadException")}${e instanceof Error ? e.message : String(e)}`;
      setDownloadMsg({ level: "err", text: msg });
    }
  };

  return (
    <div className="p-4 md:p-6 space-y-6 text-[var(--text)]">
      <div className="flex items-center justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{t("tasks.title")}</h1>
          <p className="text-sm mt-1" style={{ color: "var(--text-muted)" }}>{t("tasks.subtitle")}</p>
        </div>
        <button
          onClick={refresh}
          className="px-3 py-1.5 rounded-lg border text-sm transition hover:opacity-90"
          style={{ background: "var(--panel-subtle)", borderColor: "var(--panel-border)" }}
        >
          {t("tasks.refresh")}
        </button>
      </div>

      {/* 当前账户信息（登录入口在右侧面板） */}
      <div className="rounded-xl border p-3 flex flex-col sm:flex-row sm:items-center gap-3" style={{ background: "var(--panel-subtle)", borderColor: "var(--panel-border)" }}>
        <div className="flex items-center gap-2 text-sm min-w-0">
          <span className={`inline-flex items-center justify-center w-6 h-6 shrink-0 rounded-full text-xs font-semibold ${
            identity.kind !== "guest"
              ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/30"
              : "bg-slate-500/15 text-slate-500 dark:text-slate-400 border border-slate-500/30"
          }`}>
            {identity.kind !== "guest" ? "ID" : "G"}
          </span>
          <span className="truncate" style={{ color: "var(--text-muted)" }}>
            当前账户：
            <span className="font-medium text-[var(--text)]">{identity.display}</span>
            {identity.kind !== "guest" && (
              <span className="ml-2 rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] text-emerald-600 dark:text-emerald-400">
                {identity.kind === "account" ? "账号 · 保留 7 天" : "字符串 · 保留 7 天"}
              </span>
            )}
            {identity.kind === "guest" && (
              <span className="ml-2 text-[11px]">（访客 · 刷新后消失，可在右侧面板登录）</span>
            )}
          </span>
        </div>
        {identity.kind !== "guest" && (
          <button
            onClick={signOut}
            className="px-3 py-1.5 rounded-lg border text-sm transition hover:opacity-90 ml-auto shrink-0"
            style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}
          >
            退出登录
          </button>
        )}
      </div>

      {/* 概览卡片 — 颜色通过 CSS 变量自动适配亮/暗 */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
        {[
          { label: t("tasks.stat.total"), value: stats.total, tone: "text-slate-700 dark:text-slate-200" },
          { label: t("tasks.stat.running"), value: stats.running, tone: "text-blue-600 dark:text-blue-300" },
          { label: t("tasks.stat.success"), value: stats.success, tone: "text-emerald-600 dark:text-emerald-300" },
          { label: t("tasks.stat.failed"), value: stats.failed, tone: "text-rose-600 dark:text-rose-300" },
        ].map((c) => (
          <div
            key={c.label}
            className="rounded-xl border p-4 shadow-sm"
            style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}
          >
            <div className="text-xs uppercase tracking-wider" style={{ color: "var(--text-muted)" }}>{c.label}</div>
            <div className={`text-3xl font-semibold mt-2 tabular-nums ${c.tone}`}>{c.value}</div>
          </div>
        ))}
      </div>

      {/* 下载提示条 */}
      {downloadMsg && (
        <div className={`rounded-lg border p-3 text-sm ${
          downloadMsg.level === "ok"
            ? "border-emerald-500/40 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200"
            : "border-rose-500/40 bg-rose-500/10 text-rose-700 dark:text-rose-200"
        }`}>
          {downloadMsg.text}
        </div>
      )}

      {/* 筛选栏 — 颜色通过 CSS 变量自适应亮/暗主题 */}
      <div className="flex flex-col md:flex-row md:items-center gap-3 rounded-xl border p-3" style={{ background: "var(--panel-subtle)", borderColor: "var(--panel-border)" }}>
        <div className="flex flex-wrap gap-2">
          {[
            ["all", t("tasks.filter.all")],
            ["pending", t("tasks.filter.pending")],
            ["running", t("tasks.filter.running")],
            ["success", t("tasks.filter.success")],
            ["failed", t("tasks.filter.failed")],
            ["cancelled", t("tasks.filter.cancelled")],
          ].map(([k, v]) => (
            <button
              key={k}
              onClick={() => setFilter(k)}
              className={`px-3 py-1 rounded-lg text-sm border transition ${
                filter === k
                  ? "bg-indigo-500/15 border-indigo-400/50 text-indigo-600 dark:text-indigo-200"
                  : "text-slate-600 dark:text-slate-300 hover:bg-slate-200/60 dark:hover:bg-white/10"
              }`}
              style={filter !== k ? { background: "var(--panel-subtle)", borderColor: "var(--panel-border)" } : {}}
            >
              {v}
            </button>
          ))}
        </div>
        <div className="md:ml-auto w-full md:w-64">
          <input
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder={t("tasks.searchPlaceholder")}
            className="w-full px-3 py-1.5 rounded-lg border text-sm outline-none placeholder:text-slate-400 dark:placeholder:text-slate-500 focus:border-indigo-400/60 text-[var(--text)]"
            style={{ background: "var(--panel-subtle)", borderColor: "var(--panel-border)" }}
          />
        </div>
      </div>

      {/* 任务列表 */}
      <div className="rounded-xl border overflow-hidden" style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}>
        <div className="overflow-x-auto">
          <table className="w-full text-sm text-[var(--text)]">
            <thead
              className="text-xs uppercase tracking-wider"
              style={{ background: "var(--panel-subtle)", color: "var(--text-muted)" }}
            >
              <tr>
                <th className="text-left px-4 py-3 font-medium">{t("tasks.th.id")}</th>
                <th className="text-left px-4 py-3 font-medium">{t("tasks.th.type")}</th>
                <th className="text-left px-4 py-3 font-medium">{t("tasks.th.status")}</th>
                <th className="text-left px-4 py-3 font-medium w-56">{t("tasks.th.progress")}</th>
                <th className="text-left px-4 py-3 font-medium">{t("tasks.th.createdAt")}</th>
                <th className="text-right px-4 py-3 font-medium">{t("tasks.th.actions")}</th>
              </tr>
            </thead>
            <tbody style={{ borderColor: "var(--divider)" }} className="divide-y">
              {loading && filtered.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                    {t("tasks.loading")}
                  </td>
                </tr>
              )}
              {!loading && filtered.length === 0 && (
                <tr>
                  <td colSpan={6} className="px-4 py-12 text-center text-slate-500">
                    {items.length === 0
                      ? t("tasks.empty")
                      : t("tasks.noMatch")}
                  </td>
                </tr>
              )}
              {filtered.map((task) => {
                const expanded = expandedId === task.id;
                return (
                  <Fragment key={task.id}>
                    <tr
                      onClick={() => setExpandedId(expanded ? null : task.id)}
                      className={`cursor-pointer transition hover:bg-slate-100 dark:hover:bg-white/5 ${
                        expanded ? "bg-slate-100 dark:bg-white/[0.04]" : ""
                      }`}
                    >
                      <td className="px-4 py-3 align-middle">
                        <div className="flex items-center gap-2">
                          <svg
                            viewBox="0 0 24 24"
                            fill="none"
                            stroke="currentColor"
                            strokeWidth={2}
                            strokeLinecap="round"
                            strokeLinejoin="round"
                            className={`h-3.5 w-3.5 shrink-0 transition-transform duration-200 ${expanded ? "rotate-90" : ""}`}
                            style={{ color: "var(--text-muted)" }}
                          >
                            <polyline points="9 18 15 12 9 6" />
                          </svg>
                          <span className="font-mono text-xs max-w-[120px] truncate" style={{ color: "var(--text-muted)" }}>
                            {task.id.slice(0, 8)}…{task.id.slice(-4)}
                          </span>
                        </div>
                      </td>
                      <td className="px-4 py-3 align-middle">
                        <div className="font-medium text-[var(--text)]">{task.task_type}</div>
                        {task.error && <div className="text-xs text-rose-500 mt-1 max-w-xs truncate">{task.error}</div>}
                      </td>
                      <td className="px-4 py-3 align-middle">
                        <span
                          className={`inline-flex px-2 py-0.5 rounded-md text-xs border ${
                            statusStyles[task.status]
                          }`}
                        >
                          {t(`task.status.${task.status}`)}
                        </span>
                      </td>
                      <td className="px-4 py-3 align-middle w-56">
                        <div className="flex items-center gap-2">
                          <div className="flex-1 h-1.5 rounded-full overflow-hidden" style={{ background: "var(--panel-subtle)" }}>
                            <div
                              className={`h-full rounded-full ${
                                task.status === "failed"
                                  ? "bg-rose-500"
                                  : task.status === "cancelled"
                                  ? "bg-amber-500"
                                  : "bg-gradient-to-r from-indigo-400 to-sky-400"
                              }`}
                              style={{ width: `${task.progress ?? 0}%` }}
                            />
                          </div>
                          <span className="text-xs tabular-nums w-10 text-right" style={{ color: "var(--text-muted)" }}>
                            {task.progress ?? 0}%
                          </span>
                        </div>
                        {task.speed && <div className="text-[11px] mt-1" style={{ color: "var(--tag-muted)" }}>{task.speed}</div>}
                      </td>
                      <td className="px-4 py-3 align-middle text-xs tabular-nums" style={{ color: "var(--text-muted)" }}>
                        {new Date(task.created_at).toLocaleString()}
                      </td>
                      <td className="px-4 py-3 align-middle text-right">
                        <div
                          className="inline-flex gap-1"
                          onClick={(e) => e.stopPropagation()}
                        >
                          {task.status === "success" && task.download_token && (
                            <button
                              onClick={(): void => { void download(task); }}
                              className="px-2 py-1 rounded-md text-xs bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border border-emerald-500/30 hover:bg-emerald-500/25 active:bg-emerald-500/35 transition"
                            >
                              {t("tasks.download")}
                            </button>
                          )}
                          {(task.status === "failed" || task.status === "cancelled") && (
                            <button
                              onClick={() => retry(task.id)}
                              className="px-2 py-1 rounded-md text-xs bg-indigo-500/15 text-indigo-600 dark:text-indigo-300 border border-indigo-500/30 hover:bg-indigo-500/25 transition"
                            >
                              {t("tasks.retry")}
                            </button>
                          )}
                          {(task.status === "pending" || task.status === "running") && (
                            <button
                              onClick={() => cancel(task.id)}
                              className="px-2 py-1 rounded-md text-xs bg-rose-500/15 text-rose-600 dark:text-rose-300 border border-rose-500/30 hover:bg-rose-500/25 transition"
                            >
                              {t("tasks.cancel")}
                            </button>
                          )}
                        </div>
                      </td>
                    </tr>
                    {expanded && (
                      <tr style={{ background: "var(--panel-subtle)" }}>
                        <td colSpan={6} className="px-4 py-4">
                          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4 text-sm">
                            <div
                              className="rounded-lg border p-3"
                              style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}
                            >
                              <div className="text-[11px] font-semibold uppercase tracking-wider mb-2" style={{ color: "var(--tag-muted)" }}>
                                {t("tasks.timeInfo")}
                              </div>
                              <dl className="space-y-1.5 text-xs">
                                <div className="flex justify-between gap-2">
                                  <dt style={{ color: "var(--text-muted)" }}>{t("tasks.createdAt")}</dt>
                                  <dd className="tabular-nums text-[var(--text)]">{fmtDate(task.created_at)}</dd>
                                </div>
                                <div className="flex justify-between gap-2">
                                  <dt style={{ color: "var(--text-muted)" }}>{t("tasks.startedAt")}</dt>
                                  <dd className="tabular-nums text-[var(--text)]">{fmtDate(task.started_at)}</dd>
                                </div>
                                <div className="flex justify-between gap-2">
                                  <dt style={{ color: "var(--text-muted)" }}>{t("tasks.finishedAt")}</dt>
                                  <dd className="tabular-nums text-[var(--text)]">{fmtDate(task.finished_at)}</dd>
                                </div>
                                <div className="flex justify-between gap-2">
                                  <dt style={{ color: "var(--text-muted)" }}>{t("tasks.fullId")}</dt>
                                  <dd className="font-mono truncate max-w-[180px] text-[var(--text)]" title={task.id}>
                                    {task.id}
                                  </dd>
                                </div>
                              </dl>
                            </div>

                            <div
                              className="rounded-lg border p-3 md:col-span-1 lg:col-span-2"
                              style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}
                            >
                              <div className="flex items-center justify-between mb-2">
                                <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--tag-muted)" }}>
                                  {t("tasks.params")}
                                </div>
                                <span className="text-[10px]" style={{ color: "var(--text-muted)" }}>task_type: {task.task_type}</span>
                              </div>
                              <pre
                                className="whitespace-pre-wrap break-words font-mono text-[11.5px] leading-5 rounded-md p-2.5 max-h-48 overflow-auto text-[var(--text)]"
                                style={{ background: "var(--code-bg)", border: "1px solid var(--code-border)" }}
                              >
{fmtJSON(task.params)}
                              </pre>
                            </div>

                            {task.error && (
                              <div className="rounded-lg border border-rose-500/20 bg-rose-500/5 p-3 md:col-span-2 lg:col-span-2">
                                <div className="text-[11px] font-semibold uppercase tracking-wider text-rose-500 dark:text-rose-400 mb-2">
                                  {t("tasks.error")}
                                </div>
                                <pre className="whitespace-pre-wrap break-words text-[12px] leading-5 text-rose-700 dark:text-rose-200 max-h-40 overflow-auto">
{task.error}
                                </pre>
                              </div>
                            )}

                            <div
                              className="rounded-lg border p-3 md:col-span-2 lg:col-span-3"
                              style={{ background: "var(--panel-bg)", borderColor: "var(--panel-border)" }}
                            >
                              <div className="flex items-center justify-between mb-2">
                                <div className="text-[11px] font-semibold uppercase tracking-wider" style={{ color: "var(--tag-muted)" }}>
                                  {t("tasks.output")}
                                </div>
                                <div className="flex items-center gap-2 text-[10px]" style={{ color: "var(--text-muted)" }}>
                                  {task.result_path && <span>📁 {String(task.result_path).split(/[\\/]/).slice(-1)[0]}</span>}
                                  {task.download_token ? <span className="text-emerald-600 dark:text-emerald-400">● {t("tasks.downloadable")}</span> : null}
                                </div>
                              </div>
                              {task.output == null && !task.download_token ? (
                                <p className="text-xs italic" style={{ color: "var(--text-muted)" }}>{t("tasks.noOutput")}</p>
                              ) : (
                                <pre
                                  className="whitespace-pre-wrap break-words font-mono text-[11.5px] leading-5 rounded-md p-2.5 max-h-64 overflow-auto text-[var(--text)]"
                                  style={{ background: "var(--code-bg)", border: "1px solid var(--code-border)" }}
                                >
{fmtJSON(task.output)}
                                </pre>
                              )}
                            </div>
                          </div>
                        </td>
                      </tr>
                    )}
                  </Fragment>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  );
}

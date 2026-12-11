import { useEffect, useMemo, useRef, useState } from "react";
import { Link, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useI18n } from "@/hooks/useI18n";
import { useOwnerHash } from "@/hooks/useOwnerHash";
import { useToolPrefs } from "@/hooks/useToolPrefs";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

type ToolMeta = {
  id: string;
  category: string;
  title: string;
  description: string;
  scope?: string | null;
  is_real: boolean;
  engine_required: string | null;
};

const CAT_LABELS: Record<string, { emoji: string; accent: string }> = {
  files: { emoji: "📁", accent: "from-sky-500/30 to-blue-500/10" },
  file: { emoji: "📁", accent: "from-sky-500/30 to-blue-500/10" },
  pdf: { emoji: "📄", accent: "from-rose-500/30 to-red-500/10" },
  media: { emoji: "🎬", accent: "from-fuchsia-500/30 to-purple-500/10" },
  images: { emoji: "🖼️", accent: "from-emerald-500/30 to-teal-500/10" },
  image: { emoji: "🖼️", accent: "from-emerald-500/30 to-teal-500/10" },
  compress: { emoji: "🗜️", accent: "from-amber-500/30 to-orange-500/10" },
  system: { emoji: "⚙️", accent: "from-slate-500/30 to-zinc-500/10" },
  network: { emoji: "🌐", accent: "from-cyan-500/30 to-sky-500/10" },
  net: { emoji: "🌐", accent: "from-cyan-500/30 to-sky-500/10" },
  dev: { emoji: "🛠️", accent: "from-indigo-500/30 to-violet-500/10" },
};

const CATEGORY_KEY_ALIAS: Record<string, string> = {
  files: "file",
  images: "image",
  network: "net",
};

function normalizeCategory(raw: string | undefined): string {
  if (!raw) return "dev";
  return CATEGORY_KEY_ALIAS[raw] ?? raw;
}

export default function Category() {
  const { t } = useI18n();
  const { ownerHash } = useOwnerHash();
  const { category, toolId } = useParams();
  const navigate = useNavigate();
  const [searchParams, setSearchParams] = useSearchParams();
  const cat = normalizeCategory(category);
  const base = CAT_LABELS[cat] ?? {
    emoji: "🧰",
    accent: "from-indigo-500/30 to-violet-500/10",
  };
  const meta = {
    title: t(`cat.${cat}`),
    desc: t(`cat.${cat}.desc`),
    emoji: base.emoji,
    accent: base.accent,
  };

  const [allTools, setAllTools] = useState<ToolMeta[]>([]);
  const [engines, setEngines] = useState<Record<string, { available: boolean; reason?: string } | null>>({});
  const [keyword, setKeyword] = useState<string>(() => searchParams.get("search") ?? "");
  const [selectedId, setSelectedId] = useState<string | null>(toolId ?? null);

  // 顶栏全局搜索跳转后，同步 keyword 输入框与 URL
  useEffect(() => {
    const q = searchParams.get("search");
    if (q != null) setKeyword(q);
  }, [searchParams]);

  // 当用户在分类页本地搜索框修改时，同步 URL 以便顶栏搜索后显示结果
  const setKeywordAndUrl = (v: string): void => {
    setKeyword(v);
    if (v) {
      searchParams.set("search", v);
    } else {
      searchParams.delete("search");
    }
    setSearchParams(searchParams, { replace: true });
  };

  const load = async () => {
    try {
      const r = await fetch(`${API}/api/tools/capabilities`);
      const j = await r.json();
      setAllTools(j.tools ?? []);
      setEngines(j.engines ?? {});
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    load();
  }, []);

  useEffect(() => {
    setSelectedId(toolId ?? null);
  }, [toolId]);

  const toolsInCat = useMemo(
    () => allTools.filter((t) => t.category === cat),
    [allTools, cat],
  );

  const filtered = useMemo(() => {
    if (!keyword) return toolsInCat;
    const k = keyword.toLowerCase();
    return toolsInCat.filter(
      (t) => t.title.toLowerCase().includes(k) || t.description.toLowerCase().includes(k) || t.id.includes(k),
    );
  }, [toolsInCat, keyword]);

  const realCount = toolsInCat.filter((t) => t.is_real).length;
  const selected = allTools.find((t) => t.id === selectedId);

  const isToolEnabled = (tool: ToolMeta) => {
    if (!tool.engine_required) return { ok: true, reason: null as string | null };
    const eng = engines[tool.engine_required];
    if (!eng) return { ok: false, reason: t("cat.engineInfoMissing") };
    if (!eng.available) return { ok: false, reason: eng.reason ?? t("cat.engineUnavailable") };
    return { ok: true, reason: null };
  };

  return (
    <div className="p-6 space-y-6 text-[var(--text)]">
      {/* 头部横幅 */}
      <div className={`rounded-2xl bg-gradient-to-br ${meta.accent} border border-[var(--card-border)] p-6 relative overflow-hidden`}>
        <div className="absolute -right-8 -bottom-8 text-[140px] opacity-[0.07] pointer-events-none">{meta.emoji}</div>
        <div className="relative flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <div className="flex items-center gap-3">
              <span className="text-4xl">{meta.emoji}</span>
              <div>
                <h1 className="text-2xl font-semibold tracking-tight">{meta.title}</h1>
                <p className="text-sm text-[var(--text-muted)] mt-1">{meta.desc}</p>
              </div>
            </div>
            <div className="mt-3 flex items-center gap-2 text-xs text-[var(--text-muted)]">
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-[var(--surface-muted)] border border-[var(--card-border)]">
                {t("common.total", { n: toolsInCat.length })}
              </span>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-emerald-500/15 border border-emerald-500/30 text-emerald-600 dark:text-emerald-300">
                {t("cat.available", { n: realCount })}
              </span>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-md bg-slate-500/15 border border-slate-500/30 text-slate-600 dark:text-slate-300">
                {t("cat.placeholder", { n: toolsInCat.length - realCount })}
              </span>
            </div>
          </div>

          <div className="w-full md:w-72">
            <input
              value={keyword}
              onChange={(e) => setKeywordAndUrl(e.target.value)}
              placeholder={t("cat.searchPlaceholder")}
              className="w-full px-3 py-2 rounded-lg bg-[var(--surface-muted)] border border-[var(--card-border)] text-sm outline-none focus:border-[var(--brand)] placeholder:text-[var(--text-muted)]"
            />
          </div>
        </div>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* 工具卡片网格 */}
        <div className="lg:col-span-2 grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-3 gap-4 content-start">
          {filtered.length === 0 && (
            <div className="col-span-full rounded-xl bg-[var(--surface-muted)] border border-[var(--card-border)] p-12 text-center text-[var(--text-muted)] text-sm">
              {t("cat.empty")}
            </div>
          )}
          {filtered.map((tool) => {
            const en = isToolEnabled(tool);
            const isSel = selectedId === tool.id;
            return (
              <Link
                key={tool.id}
                to={`/${cat}/${tool.id}`}
                onClick={() => setSelectedId(tool.id)}
                className={`group relative overflow-hidden rounded-xl border p-4 transition hover:-translate-y-0.5 ${
                  isSel
                    ? "bg-indigo-500/10 border-indigo-400/50 shadow-lg shadow-indigo-500/10"
                    : "bg-[var(--surface)] border-[var(--card-border)] hover:bg-[var(--surface-muted)] hover:border-[var(--brand)]/40"
                }`}
              >
                <div className="flex items-start justify-between gap-2">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className="font-medium text-[var(--text)] truncate">{tool.title}</span>
                      {tool.is_real ? (
                        en.ok ? (
                          <span className="shrink-0 inline-flex items-center w-2 h-2 rounded-full bg-emerald-400" title={t("cat.statusReady")} />
                        ) : (
                          <span className="shrink-0 inline-flex items-center w-2 h-2 rounded-full bg-amber-400" title={t("cat.statusEngineMissing")} />
                        )
                      ) : (
                        <span className="shrink-0 inline-flex px-1.5 py-0.5 rounded text-[10px] border border-slate-500/40 text-slate-500 dark:text-slate-400">
                          {t("cat.placeholderTag")}
                        </span>
                      )}
                    </div>
                    <div className="mt-1 text-xs text-[var(--text-muted)] leading-relaxed line-clamp-2">{tool.description}</div>
                  </div>
                </div>
                <div className="mt-3 flex items-center justify-between">
                  <code className="text-[11px] text-slate-500 dark:text-slate-400 font-mono truncate max-w-[70%]">{tool.id}</code>
                  <span className="text-xs text-[var(--brand)] group-hover:text-[var(--brand-hover)]">{t("cat.use")}</span>
                </div>
              </Link>
            );
          })}
        </div>

        {/* 右侧：工具详情 / 默认引导 */}
        <div className="lg:col-span-1">
          <div className="sticky top-4 rounded-xl bg-[var(--surface)] border border-[var(--card-border)] overflow-hidden">
            {selected ? (
              <ToolDetailPanel
                tool={selected}
                enabled={isToolEnabled(selected)}
                onBack={() => {
                  setSelectedId(null);
                  navigate(`/${cat}`);
                }}
              />
            ) : (
              <div className="p-6 text-[var(--text-muted)] text-sm">
                <div className="text-[var(--text)] font-medium text-lg mb-2">{t("cat.selectTool")}</div>
                <p>{t("cat.selectToolHint")}</p>
                <ul className="mt-4 space-y-2 text-xs">
                  <li className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-emerald-400" /> {t("cat.legendReady")}
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="w-2 h-2 rounded-full bg-amber-400" /> {t("cat.legendMissing")}
                  </li>
                  <li className="flex items-center gap-2">
                    <span className="px-1.5 py-0.5 rounded text-[10px] border border-slate-500/40 text-slate-500 dark:text-slate-400">{t("cat.placeholderTag")}</span> {t("cat.legendPlaceholder")}
                  </li>
                </ul>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 文件拖放上传组件：虚线框 + 图标，支持拖入和点击选择文件
// ---------------------------------------------------------------------------
type UploadedFileMeta = { id: string; originalName: string; size: number };

function fmtBytes(n: number): string {
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  if (n < 1024 * 1024 * 1024) return `${(n / 1024 / 1024).toFixed(1)} MB`;
  return `${(n / 1024 / 1024 / 1024).toFixed(2)} GB`;
}

function FileDropZone({
  mode,
  value,
  onChange,
  hint,
}: {
  mode: "single" | "multiple";
  value: string;
  onChange: (next: string) => void;
  hint?: string;
}) {
  const inputRef = useRef<HTMLInputElement>(null);
  const { t } = useI18n();
  const [dragOver, setDragOver] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [err, setErr] = useState<string>("");
  const [items, setItems] = useState<UploadedFileMeta[]>([]);

  // value（逗号分隔的 id 列表）<-> items 同步：简单起见，上传成功后直接维护本地 items
  // 如果 value 里有 id 但本地没有 meta，尝试请求一次元数据（懒加载，MVP 省略）

  const ids = value
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);

  const uploadOne = async (file: File): Promise<UploadedFileMeta | null> => {
    const fd = new FormData();
    fd.append("file", file);
    try {
      const r = await fetch(`${API}/api/uploads`, { method: "POST", body: fd });
      if (!r.ok) {
        const j = await r.json().catch(() => null);
        throw new Error(j?.detail ?? r.statusText);
      }
      const j = (await r.json()) as { id: string; originalName: string; size: number };
      return { id: j.id, originalName: j.originalName, size: j.size };
    } catch (e: any) {
      setErr(`${t("cat.uploadFailed")}${e?.message ?? String(e)}`);
      return null;
    }
  };

  const handleFiles = async (fileList: FileList | null) => {
    if (!fileList || fileList.length === 0) return;
    setUploading(true);
    setErr("");
    try {
      const incoming: File[] = Array.from(fileList);
      const results: UploadedFileMeta[] = [];
      for (const f of incoming) {
        const m = await uploadOne(f);
        if (m) results.push(m);
      }
      if (results.length === 0) return;
      if (mode === "single") {
        const first = results[0];
        setItems([first]);
        onChange(first.id);
      } else {
        const merged = [...items, ...results];
        setItems(merged);
        onChange(merged.map((m) => m.id).join(","));
      }
    } finally {
      setUploading(false);
    }
  };

  const removeAt = (index: number) => {
    if (mode === "single") {
      setItems([]);
      onChange("");
      return;
    }
    const next = items.filter((_, i) => i !== index);
    setItems(next);
    onChange(next.map((m) => m.id).join(","));
  };

  return (
    <div className="space-y-2">
      {/* 虚线框主体 */}
      <label
        onDragOver={(e) => {
          e.preventDefault();
          setDragOver(true);
        }}
        onDragLeave={() => setDragOver(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragOver(false);
          void handleFiles(e.dataTransfer.files);
        }}
        className={[
          "flex flex-col items-center justify-center gap-2 rounded-xl border-2 border-dashed px-4 py-6 text-center cursor-pointer transition",
          dragOver
            ? "border-indigo-400 bg-indigo-500/10 text-indigo-600 dark:text-indigo-200"
            : "border-[var(--card-border)] bg-[var(--surface-muted)] hover:border-[var(--brand)]/50 hover:bg-[var(--panel-subtle)] text-[var(--text-muted)]",
        ].join(" ")}
      >
        <svg
          className="h-9 w-9 opacity-80"
          viewBox="0 0 24 24"
          fill="none"
          stroke="currentColor"
          strokeWidth={1.6}
          strokeLinecap="round"
          strokeLinejoin="round"
        >
          <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
          <polyline points="17 8 12 3 7 8" />
          <line x1="12" y1="3" x2="12" y2="15" />
        </svg>
        <div className="text-sm">
          <span className="font-medium">{dragOver ? t("cat.dropToUpload") : t("cat.dragDropHere")}</span>
          <span className="mx-1 opacity-60">{t("cat.or")}</span>
          <span className="text-[var(--brand)] underline-offset-2 hover:underline">{t("cat.clickSelect")}</span>
        </div>
        {hint ? <div className="text-[11px] text-[var(--text-muted)]">{hint}</div> : null}
        {uploading && (
          <div className="text-xs text-[var(--brand)] animate-pulse">{t("cat.uploading")}</div>
        )}
        <input
          ref={inputRef}
          type="file"
          multiple={mode === "multiple"}
          className="hidden"
          onChange={(e) => void handleFiles(e.target.files)}
          onClick={() => {
            if (inputRef.current) inputRef.current.value = "";
          }}
        />
      </label>

      {/* 已上传文件列表 */}
      {items.length > 0 && (
        <ul className="space-y-1.5">
          {items.map((it, idx) => (
            <li
              key={`${it.id}-${idx}`}
              className="flex items-center justify-between gap-2 rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-2"
            >
              <div className="min-w-0 flex-1">
                <div className="truncate text-sm text-[var(--text)]">{it.originalName}</div>
                <div className="text-[11px] text-[var(--text-muted)] font-mono">{fmtBytes(it.size)} · {it.id.slice(0, 8)}…</div>
              </div>
              <button
                type="button"
                onClick={() => removeAt(idx)}
                className="shrink-0 rounded-md px-2 py-1 text-xs text-[var(--text-muted)] hover:text-rose-500 dark:hover:text-rose-300 hover:bg-rose-500/10"
              >
                {t("cat.remove")}
              </button>
            </li>
          ))}
        </ul>
      )}

      {/* 回填已有的 id（可能是手动输入的老数据）显示占位 */}
      {items.length === 0 && ids.length > 0 && (
        <div className="text-[11px] text-[var(--text-muted)]">
          {t("cat.referencedIds", { n: ids.length })} {ids.map((i) => i.slice(0, 8)).join(", ")}…
        </div>
      )}

      {err ? (
        <div className="rounded-md bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-200 px-3 py-1.5 text-xs">
          {err}
        </div>
      ) : null}
    </div>
  );
}

type TaskLogLine = { t: string; level: "info" | "ok" | "warn" | "err"; text: string };

type TaskRunState = {
  taskId: string;
  status: "pending" | "running" | "success" | "failed" | "cancelled";
  progress: number;
  speed?: string | null;
  error?: string | null;
  output?: Record<string, unknown> | null;
  downloadToken?: string | null;
  startedAt?: string | null;
  finishedAt?: string | null;
  logs: TaskLogLine[];
};

function _tsNow(): string {
  const d = new Date();
  const pad = (n: number, w = 2) => String(n).padStart(w, "0");
  return `${pad(d.getHours())}:${pad(d.getMinutes())}:${pad(d.getSeconds())}.${pad(d.getMilliseconds(), 3)}`;
}

function _levelOfStatus(next: TaskRunState["status"]): TaskLogLine["level"] {
  if (next === "success") return "ok";
  if (next === "failed" || next === "cancelled") return "err";
  return "info";
}

function _statusTextKey(s: TaskRunState["status"]): string {
  switch (s) {
    case "pending": return "cat.status.pending";
    case "running": return "cat.status.running";
    case "success": return "cat.status.success";
    case "failed": return "cat.status.failed";
    case "cancelled": return "cat.status.cancelled";
  }
}

function _elapsedText(startedAt: string | null | undefined, finishedAt: string | null | undefined): string {
  const s = startedAt ? Date.parse(startedAt) : NaN;
  const e = finishedAt ? Date.parse(finishedAt) : Date.now();
  if (!Number.isFinite(s)) return "—";
  const ms = Math.max(0, e - s);
  if (ms < 1000) return `${ms} ms`;
  if (ms < 60_000) return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1)} s`;
  const m = Math.floor(ms / 60_000);
  const sec = Math.floor((ms % 60_000) / 1000);
  return `${m}m ${sec}s`;
}

function ToolDetailPanel({
  tool,
  enabled,
  onBack,
}: {
  tool: ToolMeta;
  enabled: { ok: boolean; reason: string | null };
  onBack: () => void;
}) {
  const { t } = useI18n();
  const { ownerHash } = useOwnerHash();
  const { isFavorite, toggleFavorite, recordRecent } = useToolPrefs();
  const navigate = useNavigate();
  const [params, setParams] = useState<Record<string, string>>({});
  const [submitting, setSubmitting] = useState(false);
  const [tip, setTip] = useState<string>("");
  const [tipKind, setTipKind] = useState<"ok" | "warn" | "err">("err");
  const [run, setRun] = useState<TaskRunState | null>(null);
  const [, setTick] = useState(0); // 用于计时器刷新 UI
  const logsBoxRef = useRef<HTMLDivElement | null>(null);

  // 有新日志时自动滚到底部
  useEffect(() => {
    if (logsBoxRef.current) {
      logsBoxRef.current.scrollTop = logsBoxRef.current.scrollHeight;
    }
  }, [run?.logs]);

  // 打开工具详情即记入「最近使用」
  useEffect(() => {
    recordRecent({ id: tool.id, title: tool.title, category: tool.category });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [tool.id]);

  // 程序化下载：用 fetch + blob，避免 <a href> 导航触发 beforeunload 弹窗
  const handleDownload = async (): Promise<void> => {
    if (!run?.downloadToken) return;
    const url = `${API}/api/downloads/${run.downloadToken}`;
    try {
      const resp = await fetch(url, { method: "GET" });
      if (!resp.ok) {
        let msg = t("cat.downloadFailedHttp", { status: resp.status });
        try {
          const j = await resp.json();
          if (j?.detail) msg = `${msg}: ${String(j.detail)}`;
        } catch { /* ignore */ }
        setRun((prev) => prev ? { ...prev, logs: [...prev.logs, { t: _tsNow(), level: "err", text: msg }] } : prev);
        return;
      }
      const ct = resp.headers.get("content-type") ?? "";
      if (ct.includes("application/json")) {
        const j = await resp.json();
        const msg = t("cat.downloadFailedJson", { detail: j?.detail ?? t("cat.returnsJson") });
        setRun((prev) => prev ? { ...prev, logs: [...prev.logs, { t: _tsNow(), level: "err", text: msg }] } : prev);
        return;
      }
      const blob = await resp.blob();
      // 从 Content-Disposition 中取文件名，兜底用 token
      const cd = resp.headers.get("content-disposition") ?? "";
      let filename = `boxhub_${run.downloadToken}`;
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
      setRun((prev) => prev ? { ...prev, logs: [...prev.logs, { t: _tsNow(), level: "ok", text: `${t("cat.downloadStarted")}${filename}` }] } : prev);
    } catch (e) {
      const msg = `${t("cat.downloadException")}${e instanceof Error ? e.message : String(e)}`;
      setRun((prev) => prev ? { ...prev, logs: [...prev.logs, { t: _tsNow(), level: "err", text: msg }] } : prev);
    }
  };

  const schema = TOOL_PARAM_SCHEMAS[tool.id] ?? [];

  useEffect(() => {
    const init: Record<string, string> = {};
    schema.forEach((f) => (init[f.key] = f.default ?? ""));
    setParams(init);
    setRun(null);
    setTip("");
    setTipKind("err");
  }, [tool.id]);

  // 刷新耗时计时器（任务未结束时每秒）
  useEffect(() => {
    if (!run || run.finishedAt) return;
    if (!run.startedAt) return;
    const timer = window.setInterval(() => setTick((v) => v + 1), 500);
    return () => window.clearInterval(timer);
  }, [run?.taskId, run?.startedAt, run?.finishedAt]);

  // SSE + 轮询订阅
  useEffect(() => {
    if (!run) return;
    let alive = true;
    let es: EventSource | null = null;
    let pollTimer: number | null = null;

    const apply = (partial: Partial<TaskRunState> & { _appendLogs?: TaskLogLine[] }): void => {
      if (!alive) return;
      setRun((prev) => {
        if (!prev) return prev;
        const next: TaskRunState = { ...prev, ...partial };
        // 处理状态变化追加日志
        const add: TaskLogLine[] = partial._appendLogs ? [...partial._appendLogs] : [];
        if (partial.status && partial.status !== prev.status) {
          add.push({ t: _tsNow(), level: _levelOfStatus(partial.status), text: t(_statusTextKey(partial.status)) });
        }
        if (add.length > 0) {
          next.logs = [...prev.logs, ...add];
        } else {
          next.logs = prev.logs;
        }
        delete (next as Partial<TaskRunState> & { _appendLogs?: unknown })._appendLogs;
        return next;
      });
    };

    const fetchOnce = async (): Promise<void> => {
      try {
        const r = await fetch(`${API}/api/tasks/${run.taskId}`);
        if (!r.ok) return;
        // 后端返回 snake_case（download_token / started_at / finished_at），这里做一次字段映射
        const d = (await r.json()) as Record<string, any>;
        apply({
          status: d.status,
          progress: typeof d.progress === "number" ? d.progress : undefined,
          speed: d.speed ?? undefined,
          error: d.error ?? undefined,
          output: d.output ?? undefined,
          downloadToken: d.download_token ?? undefined,
          startedAt: d.started_at ?? undefined,
          finishedAt: d.finished_at ?? undefined,
        });
      } catch {
        /* ignore */
      }
    };

    try {
      es = new EventSource(`${API}/api/tasks/stream`, { withCredentials: false });
      let sseWarnedOnce = false;
      es.onopen = () => {
        apply({ _appendLogs: [{ t: _tsNow(), level: "info", text: t("cat.sseConnected") }] });
      };
      es.onerror = () => {
        if (!sseWarnedOnce) {
          sseWarnedOnce = true;
          apply({ _appendLogs: [{ t: _tsNow(), level: "warn", text: t("cat.sseError") }] });
        }
      };
      es.addEventListener("progress", (ev: MessageEvent<string>) => {
        try {
          const d = JSON.parse(ev.data) as { task_id?: string; progress?: number; speed?: string; status?: TaskRunState["status"]; message?: string };
          if (d.task_id !== run.taskId) return;
          const patch: Partial<TaskRunState> & { _appendLogs?: TaskLogLine[] } = {
            progress: typeof d.progress === "number" ? d.progress : 0,
            speed: d.speed ?? null,
            status: d.status ?? undefined,
          };
          if (typeof d.message === "string" && d.message.length > 0) {
            patch._appendLogs = [{ t: _tsNow(), level: "info", text: d.message }];
          }
          apply(patch);
        } catch {
          /* ignore */
        }
      });
      const onTaskEvent = (ev: MessageEvent<string>): void => {
        try {
          const d = JSON.parse(ev.data) as {
            task_id?: string;
            // 后端广播使用 snake_case：download_token / started_at / finished_at
            task?: Record<string, any>;
          };
          if (!d.task || (d.task_id ?? d.task?.id ?? d.task?.task_id) !== run.taskId) return;
          const taskData = d.task;
          apply({
            status: (taskData.status as TaskRunState["status"]) ?? undefined,
            progress: typeof taskData.progress === "number" ? taskData.progress : undefined,
            error: taskData.error ?? undefined,
            output: taskData.output ?? undefined,
            downloadToken: taskData.download_token ?? undefined,
            startedAt: taskData.started_at ?? undefined,
            finishedAt: taskData.finished_at ?? undefined,
          });
          // 完成后再拉一次，确保 download_token / output 完整
          if (taskData.status && taskData.status !== "pending" && taskData.status !== "running") {
            void fetchOnce();
          }
        } catch {
          /* ignore */
        }
      };
      ["created", "started", "finished", "failed", "cancelled"].forEach((ev) => {
        es?.addEventListener(ev, onTaskEvent);
      });
    } catch {
      es = null;
    }

    // 兜底轮询（首包 1s 一次，终态后停止）
    pollTimer = window.setInterval(() => {
      setRun((cur) => {
        if (!cur) return cur;
        if (cur.status && cur.status !== "pending" && cur.status !== "running") {
          if (pollTimer != null) {
            window.clearInterval(pollTimer);
            pollTimer = null;
          }
          return cur;
        }
        void fetchOnce();
        return cur;
      });
    }, 1200);

    // 启动即拉一次，防止订阅之前就已完成（毫秒级任务）
    void fetchOnce();

    return () => {
      alive = false;
      try {
        es?.close();
      } catch {
        /* ignore */
      }
      if (pollTimer != null) window.clearInterval(pollTimer);
    };
  }, [run?.taskId]);

  const submit = async (): Promise<void> => {
    setSubmitting(true);
    setTip("");
    try {
      const parsed: Record<string, unknown> = {};
      for (const f of schema) {
        const v = params[f.key];
        if (f.required && !v) {
          setTip(t("cat.requiredField", { label: f.label }));
          setTipKind("warn");
          setSubmitting(false);
          return;
        }
        if (v === "" || v == null) {
          parsed[f.key] = null;
        } else if (f.kind === "number") {
          const n = Number(v);
          if (Number.isNaN(n)) {
            setTip(t("cat.invalidNumber", { label: f.label }));
            setTipKind("warn");
            setSubmitting(false);
            return;
          }
          parsed[f.key] = n;
        } else if (f.kind === "boolean") {
          parsed[f.key] = v === "true";
        } else if (f.kind === "files") {
          parsed[f.key] = String(v).split(",").map((s) => s.trim()).filter(Boolean);
        } else if (f.kind === "select" && f.options?.length) {
          const allowed = new Set(f.options.map((o: any) => String(typeof o === "object" ? o.value : o)));
          if (!allowed.has(String(v))) {
            setTip(t("cat.invalidSelect", { label: f.label }));
            setTipKind("warn");
            setSubmitting(false);
            return;
          }
          parsed[f.key] = v;
        } else {
          parsed[f.key] = v;
        }
      }
      let r: Response;
      try {
        r = await fetch(`${API}/api/tasks`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ task_type: tool.id, params: parsed, owner_hash: ownerHash }),
        });
      } catch (e) {
        setTip(t("cat.connectFailed", { msg: e instanceof Error ? e.message : t("cat.networkError"), api: API }));
        setTipKind("err");
        return;
      }
      if (!r.ok) {
        const j: any = await r.json().catch(() => null);
        let msg = j?.detail ?? r.statusText ?? `HTTP ${r.status}`;
        if (typeof j?.detail === "object" && j.detail?.msg) msg = String(j.detail.msg);
        setTip(t("cat.submitFailed", { msg }));
        setTipKind("err");
        return;
      }
      const j = (await r.json()) as { id: string };
      setRun({
        taskId: j.id,
        status: "pending",
        progress: 0,
        startedAt: new Date().toISOString(),
        finishedAt: null,
        logs: [{ t: _tsNow(), level: "info", text: t("cat.taskSubmitted") }],
      });
      setTip(t("cat.taskQueued"));
      setTipKind("ok");
      try {
        // 通知任务中心跨页面刷新（无需路由跳转也能看到刚提交的任务）
        window.dispatchEvent(new CustomEvent("boxhub-tasks-updated"));
      } catch { /* ignore */ }
    } catch (e) {
      setTip(t("cat.submitError", { msg: e instanceof Error ? e.message : String(e) }));
      setTipKind("err");
    } finally {
      setSubmitting(false);
    }
  };

  const statusTone = (s: TaskRunState["status"]): { label: string; cls: string; progress: string } => {
    switch (s) {
      case "pending":
        return { label: t("status.pending"), cls: "bg-slate-500/15 text-slate-600 dark:text-slate-200 border-slate-500/30", progress: "bg-slate-400" };
      case "running":
        return { label: t("status.running"), cls: "bg-sky-500/15 text-sky-600 dark:text-sky-200 border-sky-500/30", progress: "bg-sky-500" };
      case "success":
        return { label: t("status.success"), cls: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-200 border-emerald-500/30", progress: "bg-emerald-500" };
      case "failed":
        return { label: t("status.failed"), cls: "bg-rose-500/15 text-rose-600 dark:text-rose-200 border-rose-500/30", progress: "bg-rose-500" };
      case "cancelled":
        return { label: t("status.cancelled"), cls: "bg-amber-500/15 text-amber-600 dark:text-amber-200 border-amber-500/30", progress: "bg-amber-500" };
    }
  };

  const prettyOutput = (obj: Record<string, unknown>): JSX.Element[] => {
    // 如果是 {encoded: "..."} / {decoded: "..."} / {plain: "..."} / {ciphertext: "..."} 这种单行结果，单独高亮
    const prioritized: Array<[string, string]> = [];
    const otherKeys: Array<[string, unknown]> = [];
    Object.entries(obj).forEach(([k, v]) => {
      if (typeof v === "string" && v.length > 0 && /^(encoded|decoded|plain|ciphertext|hash|md5|sha1|sha256|result|content|addresses|ips|whois|output|summary|text|data)$/i.test(k)) {
        prioritized.push([k, v]);
      } else {
        otherKeys.push([k, v]);
      }
    });
    const els: JSX.Element[] = [];
    prioritized.forEach(([k, v], i) => {
      const isLong = v.length > 80;
      els.push(
        <div key={`pri-${i}`} className="rounded-lg border border-emerald-500/20 bg-emerald-500/5 p-3 space-y-1">
          <div className="flex items-center gap-2">
            <span className="text-[11px] font-semibold uppercase tracking-wider text-emerald-600/90 dark:text-emerald-300/80">{k}</span>
            <button
              type="button"
              onClick={() => void navigator.clipboard?.writeText(v)}
              className="ml-auto text-[11px] rounded-md border border-emerald-500/30 px-2 py-0.5 text-emerald-600 dark:text-emerald-200 hover:bg-emerald-500/10"
            >
              {t("cat.copy")}
            </button>
          </div>
          <pre className={`whitespace-pre-wrap break-all font-mono text-xs text-[var(--text)] ${isLong ? "max-h-48 overflow-auto" : ""}`}>{v}</pre>
        </div>,
      );
    });
    if (otherKeys.length > 0) {
      const rest: Record<string, unknown> = {};
      otherKeys.forEach(([k, v]) => (rest[k] = v));
      els.push(
        <pre key="other" className="whitespace-pre-wrap break-all font-mono text-[12px] text-[var(--text)] rounded-lg bg-[var(--code-bg)] border border-[var(--card-border)] p-3 max-h-64 overflow-auto">
{JSON.stringify(rest, null, 2)}
        </pre>,
      );
    }
    return els;
  };

  return (
    <div>
      <div className="px-5 py-4 border-b border-[var(--card-border)] flex items-center gap-3">
        <button onClick={onBack} className="text-[var(--text-muted)] hover:text-[var(--text)] text-xs">
          {t("cat.back")}
        </button>
        <div className="font-semibold text-[var(--text)] truncate">{tool.title}</div>
        <button
          type="button"
          onClick={() => toggleFavorite({ id: tool.id, title: tool.title, category: tool.category })}
          title={isFavorite(tool.id) ? t("cat.unfavorite") : t("cat.favorite")}
          aria-label={isFavorite(tool.id) ? t("cat.unfavorite") : t("cat.favorite")}
          className={`ml-auto shrink-0 rounded-lg border px-2.5 py-1 text-sm transition ${
            isFavorite(tool.id)
              ? "border-amber-400/50 bg-amber-400/15 text-amber-500"
              : "border-[var(--card-border)] text-[var(--text-muted)] hover:text-amber-500"
          }`}
        >
          {isFavorite(tool.id) ? "★" : "☆"}
        </button>
      </div>
      <div className="p-5 space-y-4">
        <div className="flex flex-wrap items-center gap-2 text-xs">
          {tool.is_real ? (
            enabled.ok ? (
              <span className="px-2 py-0.5 rounded-md bg-emerald-500/15 text-emerald-600 dark:text-emerald-200 border border-emerald-500/30">{t("cat.runnable")}</span>
            ) : (
              <span className="px-2 py-0.5 rounded-md bg-amber-500/15 text-amber-600 dark:text-amber-200 border border-amber-500/30">
                {t("cat.engineNotReady")}: {enabled.reason ?? ""}
              </span>
            )
          ) : (
            <span className="px-2 py-0.5 rounded-md bg-slate-500/15 text-slate-600 dark:text-slate-300 border border-slate-500/30">{t("cat.notImplemented")}</span>
          )}
          {tool.engine_required && (
            <span className="px-2 py-0.5 rounded-md bg-[var(--surface-muted)] text-slate-600 dark:text-slate-300 border border-[var(--card-border)] font-mono">
              engine: {tool.engine_required}
            </span>
          )}
        </div>

        <p className="text-sm text-[var(--text-muted)] leading-relaxed">{tool.description}</p>

        {tool.scope && (
          <div className="rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-2.5">
            <p className="text-[11px] font-semibold uppercase tracking-wider text-[var(--text-muted)]">
              {t("cat.scope")}
            </p>
            <p className="mt-1 whitespace-pre-line text-xs leading-relaxed text-[var(--text-muted)]">
              {tool.scope}
            </p>
          </div>
        )}

        {schema.length === 0 && tool.is_real ? (
          <div className="text-xs text-[var(--text-muted)] italic">{t("cat.noParams")}</div>
        ) : null}

        {!tool.is_real && (
          <div className="text-xs text-[var(--text-muted)] italic">{t("cat.placeholderNoParams")}</div>
        )}

        {schema.length > 0 && tool.is_real && (
          <div className="space-y-3">
            {schema.map((f) => {
              const isFileField: boolean =
                f.kind === "files" || f.key === "file_id" || f.key === "file_ids";
              const fileMode: "single" | "multiple" =
                f.kind === "files" || f.key === "file_ids" ? "multiple" : "single";

              return (
                <div key={f.key}>
                  <label className="flex items-center gap-1 text-xs text-[var(--text-muted)] mb-1">
                    <span>{f.label}</span>
                    {f.required && <span className="text-rose-500 dark:text-rose-400">*</span>}
                    {!isFileField && f.hint && <span className="text-slate-500 ml-auto">{f.hint}</span>}
                  </label>
                  {isFileField ? (
                    <FileDropZone
                      mode={fileMode}
                      value={params[f.key] ?? ""}
                      onChange={(v) => setParams({ ...params, [f.key]: v })}
                      hint={f.hint}
                    />
                  ) : f.kind === "select" ? (
                    <select
                      value={params[f.key] ?? ""}
                      onChange={(e) => setParams({ ...params, [f.key]: e.target.value })}
                      className="w-full px-3 py-2 rounded-lg bg-[var(--surface-muted)] border border-[var(--card-border)] text-sm text-[var(--text)] outline-none focus:border-[var(--brand)]/60"
                    >
                      {(f.options ?? []).map((o) => (
                        <option key={o.value} value={o.value}>
                          {o.label}
                        </option>
                      ))}
                    </select>
                  ) : f.kind === "textarea" ? (
                    <textarea
                      rows={4}
                      value={params[f.key] ?? ""}
                      onChange={(e) => setParams({ ...params, [f.key]: e.target.value })}
                      placeholder={f.placeholder}
                      className="w-full px-3 py-2 rounded-lg bg-[var(--surface-muted)] border border-[var(--card-border)] text-sm text-[var(--text)] placeholder:text-slate-400 outline-none focus:border-[var(--brand)]/60 resize-y font-mono"
                    />
                  ) : (
                    <input
                      type={f.kind === "number" ? "number" : "text"}
                      value={params[f.key] ?? ""}
                      onChange={(e) => setParams({ ...params, [f.key]: e.target.value })}
                      placeholder={f.placeholder}
                      className="w-full px-3 py-2 rounded-lg bg-[var(--surface-muted)] border border-[var(--card-border)] text-sm text-[var(--text)] placeholder:text-slate-400 outline-none focus:border-[var(--brand)]/60"
                    />
                  )}
                </div>
              );
            })}
          </div>
        )}

        {tip && (
          <div
            className={`rounded-lg border px-3 py-2 text-sm ${
              tipKind === "ok"
                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-600 dark:text-emerald-200"
                : tipKind === "warn"
                ? "bg-amber-500/10 border-amber-500/30 text-amber-600 dark:text-amber-200"
                : "bg-rose-500/10 border-rose-500/30 text-rose-600 dark:text-rose-200"
            }`}
          >
            {tip}
          </div>
        )}

        <div className="pt-2">
          <button
            disabled={!tool.is_real || !enabled.ok || submitting}
            onClick={submit}
            className="w-full px-4 py-2.5 rounded-lg bg-[var(--brand)] hover:bg-[var(--brand-hover)] disabled:opacity-50 disabled:cursor-not-allowed text-white text-sm font-medium shadow-sm shadow-indigo-500/20 transition"
          >
            {submitting ? t("cat.submitting") : tool.is_real ? t("cat.submitRun") : t("cat.notYetImplemented")}
          </button>
        </div>

        {/* 执行结果就地显示 */}
        {run && (
          <section className="mt-2 rounded-xl border border-[var(--card-border)] bg-[var(--surface-muted)] p-4 space-y-3">
            <header className="flex flex-wrap items-center gap-2 text-xs">
              <span className={`px-2 py-0.5 rounded-md border ${statusTone(run.status).cls}`}>
                {statusTone(run.status).label}
              </span>
              <span className="text-slate-500">
                {t("cat.taskLabel")} <code className="font-mono text-slate-600 dark:text-slate-400 mx-1">{run.taskId.slice(0, 8)}</code>
              </span>
              <span className="ml-auto text-[var(--text-muted)] tabular-nums">
                {t("cat.elapsed")} {_elapsedText(run.startedAt, run.finishedAt)}
              </span>
            </header>

            {/* 进度条 */}
            <div className="w-full h-2 rounded-full bg-slate-200 dark:bg-white/5 overflow-hidden">
              <div
                className={`h-full transition-all duration-300 ${statusTone(run.status).progress}`}
                style={{ width: `${Math.max(0, Math.min(100, run.progress))}%` }}
              />
            </div>

            <div className="flex flex-wrap items-center justify-between gap-2 text-[11px] text-[var(--text-muted)]">
              <span>{t("cat.progress")} {run.progress ?? 0}%</span>
              {typeof run.speed === "string" && run.speed ? <span>{t("cat.speed")} {run.speed}</span> : null}
              <a
                href="/tasks"
                onClick={(e) => {
                  e.preventDefault();
                  navigate("/tasks");
                }}
                className="text-[var(--brand)] hover:text-[var(--brand-hover)] underline-offset-2 hover:underline"
              >
                {t("cat.viewInTasks")}
              </a>
            </div>

            {/* 处理日志实时输出区 */}
            <div className="rounded-lg border border-[var(--card-border)] bg-[var(--code-bg)] p-3">
              <div className="flex items-center gap-2 mb-2">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">{t("cat.logs")}</div>
                {run.status === "running" && (
                  <span className="inline-flex items-center gap-1.5 text-[10px] text-sky-600 dark:text-sky-300">
                    <span className="relative flex h-2 w-2">
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-sky-400 opacity-75"></span>
                      <span className="relative inline-flex rounded-full h-2 w-2 bg-sky-500"></span>
                    </span>
                    {t("cat.running")}
                  </span>
                )}
                <span className="ml-auto text-[10px] text-[var(--text-muted)]">{t("common.total", { n: run.logs.length })}</span>
              </div>
              <div
                ref={logsBoxRef}
                className="space-y-1 max-h-48 overflow-y-auto rounded-md bg-black/5 dark:bg-black/40 border border-[var(--card-border)] p-2 font-mono text-[11px] leading-relaxed"
              >
                {run.logs.length === 0 ? (
                  <div className="text-[var(--text-muted)] italic">{t("cat.waitingEvents")}</div>
                ) : (
                  run.logs.map((log, idx) => (
                    <div
                      key={idx}
                      className={`flex items-start gap-2 ${
                        log.level === "ok"
                          ? "text-emerald-600 dark:text-emerald-300"
                          : log.level === "err"
                          ? "text-rose-600 dark:text-rose-300"
                          : log.level === "warn"
                          ? "text-amber-600 dark:text-amber-300"
                          : "text-slate-600 dark:text-slate-300"
                      }`}
                    >
                      <span className="text-slate-400 min-w-[84px] shrink-0 tabular-nums select-none">{log.t}</span>
                      <span className="min-w-0 break-all whitespace-pre-wrap">{log.text}</span>
                    </div>
                  ))
                )}
              </div>
            </div>

            {/* 成功：输出结果卡片 */}
            {run.status === "success" && run.output && Object.keys(run.output).length > 0 && (
              <div className="space-y-2 pt-1 border-t border-[var(--card-border)]">
                <div className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">{t("cat.result")}</div>
                {prettyOutput(run.output)}
              </div>
            )}

            {/* 成功：下载文件 */}
            {run.status === "success" && run.downloadToken && (
              <div className="rounded-lg border border-indigo-500/20 bg-indigo-500/5 p-3 flex items-center gap-3">
                <span className="inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-md bg-[var(--brand)]/30 text-white">
                  <svg viewBox="0 0 24 24" className="h-4 w-4" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                    <polyline points="7 10 12 15 17 10" />
                    <line x1="12" y1="15" x2="12" y2="3" />
                  </svg>
                </span>
                <div className="min-w-0 flex-1 text-sm">
                  <div className="text-[var(--text)] font-medium">{t("cat.fileGenerated")}</div>
                  <div className="text-[11px] text-[var(--text-muted)] truncate">{t("cat.clickDownload")}</div>
                </div>
                <button
                  type="button"
                  onClick={handleDownload}
                  className="px-3 py-1.5 rounded-md bg-[var(--brand)] hover:bg-[var(--brand-hover)] active:bg-indigo-600 text-white text-xs font-medium transition"
                >
                  {t("cat.downloadResult")}
                </button>
              </div>
            )}

            {/* 失败：错误提示 */}
            {(run.status === "failed" || run.status === "cancelled") && run.error && (
              <div className="rounded-lg border border-rose-500/30 bg-rose-500/10 p-3 text-xs text-rose-600 dark:text-rose-200 break-words whitespace-pre-wrap">
                <div className="font-semibold mb-1 text-rose-700 dark:text-rose-100">
                  {run.status === "cancelled" ? t("status.cancelled") : t("cat.errorInfo")}
                </div>
                <div className="font-mono">{run.error}</div>
              </div>
            )}
          </section>
        )}

        <div className="pt-3 border-t border-[var(--card-border)] text-[11px] text-[var(--text-muted)]">
          <div>
            ID: <code className="font-mono text-slate-600 dark:text-slate-400">{tool.id}</code>
          </div>
          <div>
            Category: <code className="font-mono text-slate-600 dark:text-slate-400">{tool.category}</code>
          </div>
        </div>
      </div>
    </div>
  );
}

// ---------------------------------------------------------------------------
// 参数字段声明（MVP） —— 仅列出真实工具；占位工具为空即可
// ---------------------------------------------------------------------------
type ParamField = {
  key: string;
  label: string;
  required?: boolean;
  kind?: "text" | "number" | "textarea" | "select" | "boolean" | "files";
  default?: string;
  placeholder?: string;
  hint?: string;
  options?: { label: string; value: string }[];
};

const TOOL_PARAM_SCHEMAS: Record<string, ParamField[]> = {
  // dev
  dev_base64: [
    { key: "mode", label: "模式", kind: "select", default: "encode", options: [
      { label: "编码 (Encode)", value: "encode" },
      { label: "解码 (Decode)", value: "decode" },
    ]},
    { key: "input_text", label: "输入文本", required: true, kind: "textarea", placeholder: "请输入文本..." },
  ],
  dev_jsonfmt: [
    { key: "indent", label: "缩进空格数", kind: "number", default: "2" },
    { key: "input_text", label: "JSON 字符串", required: true, kind: "textarea", placeholder: '{"name":"box"}' },
  ],
  dev_urlcodec: [
    { key: "mode", label: "模式", kind: "select", default: "encode", options: [
      { label: "百分号编码", value: "encode" },
      { label: "百分号解码", value: "decode" },
    ]},
    { key: "input_text", label: "输入文本", required: true, kind: "textarea", placeholder: "请输入文本..." },
  ],
  dev_timestamp: [
    { key: "mode", label: "转换方向", required: true, kind: "select", default: "ts_to_date", options: [
      { label: "时间戳 → 日期", value: "ts_to_date" },
      { label: "日期 → 时间戳", value: "date_to_ts" },
    ]},
    { key: "input_value", label: "输入值", required: true, placeholder: "如 1700000000 或 2024-01-01T00:00:00" },
    { key: "timezone", label: "时区", required: true, default: "Asia/Shanghai" },
  ],
  dev_qrcode_gen: [
    { key: "text", label: "二维码内容", required: true, placeholder: "https://example.com" },
    { key: "box_size", label: "模块大小", required: true, kind: "number", default: "10" },
    { key: "border", label: "边框", required: true, kind: "number", default: "4" },
    { key: "fill_color", label: "前景色", required: true, default: "black" },
    { key: "back_color", label: "背景色", required: true, default: "white" },
  ],
  dev_qrcode_parse: [
    { key: "file_id", label: "选择二维码图片", required: true },
  ],
  dev_randstr: [
    { key: "length", label: "字符串长度", required: true, kind: "number", default: "16" },
    { key: "charset", label: "字符集", required: true, kind: "select", default: "alphanumeric", options: [
      { label: "字母+数字", value: "alphanumeric" },
      { label: "仅字母", value: "alphabetic" },
      { label: "仅数字", value: "numeric" },
      { label: "全部可打印", value: "all" },
    ]},
    { key: "count", label: "生成数量", required: true, kind: "number", default: "1" },
  ],
  dev_hex: [
    { key: "mode", label: "模式", required: true, kind: "select", default: "encode", options: [
      { label: "编码", value: "encode" },
      { label: "解码", value: "decode" },
    ]},
    { key: "input_text", label: "输入文本", required: true },
  ],
  dev_md5: [
    { key: "input_text", label: "输入文本", required: true },
  ],
  dev_uuid: [
    { key: "version", label: "UUID 版本", required: true, kind: "select", default: "4", options: [
      { label: "v1 (基于时间)", value: "1" },
      { label: "v4 (随机)", value: "4" },
    ]},
    { key: "count", label: "生成数量", required: true, kind: "number", default: "1" },
  ],
  dev_regex_test: [
    { key: "pattern", label: "正则表达式", required: true },
    { key: "input_text", label: "目标文本", required: true },
    { key: "flags", label: "标志 (可选)", placeholder: "如 i,m,s" },
  ],
  dev_jwt_decode: [
    { key: "token", label: "JWT Token", required: true },
  ],
  dev_cron_parse: [
    { key: "expression", label: "Cron 表达式", required: true, placeholder: "*/5 * * * *" },
    { key: "count", label: "返回次数", required: true, kind: "number", default: "5" },
  ],
  // file
  file_rename: [
    { key: "file_ids", label: "选择要重命名的文件", required: true, kind: "files", hint: "支持多选；结果会打包为 ZIP" },
    { key: "prefix", label: "文件名前缀（可选）", placeholder: "如 2026_" },
    { key: "suffix", label: "文件名后缀（可选）", placeholder: "如 _final" },
    { key: "find", label: "文件名查找（可选）", placeholder: "文件名中要替换的片段" },
    { key: "replace", label: "替换为（可选）", placeholder: "留空表示删除匹配片段" },
    { key: "index", label: "追加序号", kind: "select", default: "1", options: [
      { label: "是（_001）", value: "1" },
      { label: "否", value: "0" },
    ]},
    { key: "start", label: "序号起始", kind: "number", default: "1" },
    { key: "digits", label: "序号位数", kind: "number", default: "3", hint: "1-6 位，如 3 → 001" },
  ],
  file_text_replace: [
    { key: "file_ids", label: "选择文本文件", required: true, kind: "files", hint: "支持多选；仅处理 UTF-8 / GB18030 文本" },
    { key: "find", label: "查找内容", required: true, kind: "textarea", placeholder: "要查找的字符串或正则表达式" },
    { key: "replace", label: "替换为", kind: "textarea", placeholder: "留空表示删除匹配内容" },
    { key: "use_regex", label: "使用正则", kind: "select", default: "0", options: [
      { label: "否（普通文本）", value: "0" },
      { label: "是（正则表达式）", value: "1" },
    ]},
    { key: "ignore_case", label: "忽略大小写", kind: "select", default: "0", options: [
      { label: "否", value: "0" },
      { label: "是", value: "1" },
    ]},
  ],
  file_compare: [
    { key: "file_ids", label: "选择两个文件", required: true, kind: "files", hint: "第 1 个为文件 A，第 2 个为文件 B" },
    { key: "mode", label: "对比方式", kind: "select", default: "text", options: [
      { label: "文本逐行", value: "text" },
      { label: "二进制逐字节", value: "bytes" },
    ]},
    { key: "ignore_whitespace", label: "忽略空白差异", kind: "select", default: "0", options: [
      { label: "否", value: "0" },
      { label: "是", value: "1" },
    ]},
  ],
  file_merge: [
    { key: "file_ids", label: "选择要合并的文件", required: true, kind: "files", hint: "支持多选；按上传顺序拼接" },
    { key: "output_name", label: "输出文件名", default: "merged.bin" },
  ],
  file_split: [
    { key: "file_id", label: "选择要切分的文件", required: true },
    { key: "chunk_bytes", label: "分块大小 (字节)", kind: "number", default: String(10 * 1024 * 1024) },
  ],
  file_hash: [
    { key: "file_id", label: "选择要计算哈希的文件", required: true },
    { key: "algo", label: "算法", kind: "select", default: "sha256", options: [
      { label: "SHA-256", value: "sha256" },
      { label: "SHA-1", value: "sha1" },
      { label: "MD5", value: "md5" },
    ]},
  ],
  // pdf
  pdf_merge: [
    { key: "file_ids", label: "选择要合并的 PDF（按顺序）", required: true, kind: "files", hint: "多个 PDF 按上传顺序依次合并" },
  ],
  pdf_split: [
    { key: "file_id", label: "选择要拆分的 PDF", required: true },
    { key: "per_page", label: "每份页数", required: true, kind: "number", default: "1" },
  ],
  pdf_encrypt: [
    { key: "file_id", label: "选择要加密的 PDF", required: true },
    { key: "user_password", label: "打开密码", required: true, placeholder: "用户打开 PDF 时需要输入", hint: "至少 4 位" },
    { key: "owner_password", label: "权限密码", placeholder: "可留空（仅限制编辑/打印权限）" },
  ],
  pdf_decrypt: [
    { key: "file_id", label: "选择要解密的 PDF", required: true },
    { key: "password", label: "原密码", required: true, placeholder: "PDF 当前的打开密码", hint: "若未加密可任意填" },
  ],
  pdf_rotate_page: [
    { key: "file_id", label: "选择要旋转的 PDF", required: true },
    { key: "angle", label: "旋转角度", required: true, kind: "select", default: "90", options: [
      { label: "顺时针 90°", value: "90" },
      { label: "旋转 180°", value: "180" },
      { label: "顺时针 270°（=逆时针 90°）", value: "270" },
    ]},
    { key: "pages", label: "页号（可选）", placeholder: "如 1,3,5-8", hint: "留空则旋转全部页" },
  ],
  pdf_delete_page: [
    { key: "file_id", label: "选择要删页的 PDF", required: true },
    { key: "pages", label: "要删除的页号", required: true, placeholder: "如 1,3,5-8", hint: "1-based 页号，支持逗号与范围" },
  ],
  pdf_extract_page: [
    { key: "file_id", label: "选择要抽页的 PDF", required: true },
    { key: "pages", label: "要抽取的页号", required: true, placeholder: "如 1,3,5-8", hint: "1-based 页号，支持逗号与范围" },
  ],
  pdf_compress: [
    { key: "file_id", label: "选择要压缩的 PDF", required: true },
    { key: "image_quality", label: "图像质量", required: true, kind: "select", default: "75", options: [
      { label: "高压缩 (50%)", value: "50" },
      { label: "中等 (75%)", value: "75" },
      { label: "高质量 (90%)", value: "90" },
    ]},
  ],
  pdf_to_image: [
    { key: "file_id", label: "选择要转图片的 PDF", required: true },
    { key: "dpi", label: "DPI 分辨率", required: true, kind: "number", default: "150" },
    { key: "format", label: "图片格式", required: true, kind: "select", default: "png", options: [
      { label: "PNG（无损）", value: "png" },
      { label: "JPEG（压缩）", value: "jpeg" },
    ]},
  ],
  pdf_reorder: [
    { key: "file_id", label: "选择要重排的 PDF", required: true },
    { key: "order", label: "新页面顺序", required: true, placeholder: "如 3,1,2,4", hint: "1-based 页号，逗号分隔，必须包含所有页" },
  ],
  pdf_add_watermark: [
    { key: "file_id", label: "选择要加水印的 PDF", required: true },
    { key: "watermark_text", label: "水印文字", required: true, placeholder: "如 CONFIDENTIAL" },
    { key: "font_size", label: "字号", required: true, kind: "number", default: "36" },
    { key: "opacity", label: "不透明度 (0-1)", required: true, kind: "number", default: "0.15" },
  ],
  pdf_to_word: [
    { key: "file_id", label: "选择要转 Word 的 PDF", required: true },
  ],
  pdf_to_ppt: [
    { key: "file_id", label: "选择要转 PPT 的 PDF", required: true },
  ],
  pdf_sign: [
    { key: "file_id", label: "选择要签名的 PDF", required: true },
    { key: "signer_name", label: "签名者姓名", required: true },
    { key: "reason", label: "签名理由", placeholder: "如：审批通过" },
    { key: "page", label: "签名页号（可选）", placeholder: "留空则签在最后一页", hint: "1-based" },
  ],
  pdf_extract_text: [
    { key: "file_id", label: "选择 PDF", required: true },
  ],
  pdf_ocr: [
    { key: "file_id", label: "选择 PDF", required: true },
  ],
  pdf_to_excel: [
    { key: "file_id", label: "选择 PDF", required: true },
  ],
  pdf_fill_form: [
    { key: "file_id", label: "选择 PDF", required: true },
    { key: "fields_json", label: "表单字段 JSON", required: true, placeholder: '{"field_name": "value"}' },
  ],
  // media
  media_mp4_to_mp3: [
    { key: "file_id", label: "上传视频文件", required: true },
    { key: "bitrate_kbps", label: "码率 (kbps)", kind: "number", default: "192" },
    { key: "output_name", label: "输出文件名", hint: "可留空" },
  ],
  media_video_compress: [
    { key: "file_id", label: "上传视频文件", required: true },
    { key: "crf", label: "CRF 质量 (18-32)", kind: "number", default: "24", hint: "越低越清晰" },
    { key: "output_name", label: "输出文件名", hint: "可留空" },
  ],
  media_audio_convert: [
    { key: "file_id", label: "上传音频文件", required: true },
    { key: "to_format", label: "目标格式", required: true, kind: "select", default: "wav", options: [
      { label: "MP3 (MPEG 音频)", value: "mp3" },
      { label: "WAV (无损波形)", value: "wav" },
      { label: "OGG (Vorbis)", value: "ogg" },
      { label: "FLAC (无损压缩)", value: "flac" },
      { label: "AAC", value: "aac" },
      { label: "M4A (AAC 封装)", value: "m4a" },
    ]},
    { key: "bitrate_kbps", label: "码率 (kbps, WAV/FLAC 忽略)", kind: "number", default: "192" },
  ],
  media_add_watermark: [
    { key: "file_id", label: "选择视频文件", required: true },
    { key: "watermark_text", label: "水印文字", required: true, placeholder: "如 版权所有" },
    { key: "position", label: "位置", required: true, kind: "select", default: "center", options: [
      { label: "居中", value: "center" },
      { label: "左上角", value: "top-left" },
      { label: "右上角", value: "top-right" },
      { label: "左下角", value: "bottom-left" },
      { label: "右下角", value: "bottom-right" },
    ]},
    { key: "font_size", label: "字号", required: true, kind: "number", default: "24" },
    { key: "font_color", label: "文字颜色", required: true, default: "white", placeholder: "如 white / #FF0000" },
  ],
  media_audio_mix: [
    { key: "file_ids", label: "选择多个音频文件", required: true, kind: "files" },
  ],
  media_video_to_gif: [
    { key: "file_id", label: "选择视频文件", required: true },
    { key: "fps", label: "帧率 FPS", required: true, kind: "number", default: "10" },
    { key: "scale", label: "输出宽度(px)", required: true, kind: "number", default: "480" },
  ],
  media_video_cut: [
    { key: "file_id", label: "选择视频", required: true },
    { key: "start_time", label: "开始时间", required: true, default: "00:00:00" },
    { key: "end_time", label: "结束时间", required: true, default: "00:00:10" },
  ],
  media_video_concat: [
    { key: "file_ids", label: "选择多个视频", required: true, kind: "files" },
  ],
  media_video_rotate: [
    { key: "file_id", label: "选择视频", required: true },
    { key: "mode", label: "旋转模式", required: true, kind: "select", default: "clockwise90", options: [
      { label: "顺时针90°", value: "clockwise90" },
      { label: "逆时针90°", value: "counterclockwise90" },
      { label: "水平翻转", value: "horizontal_flip" },
      { label: "垂直翻转", value: "vertical_flip" },
    ]},
  ],
  media_gif_make: [
    { key: "file_id", label: "选择视频", required: true },
    { key: "start_time", label: "开始时间", default: "0" },
    { key: "duration", label: "持续时长(秒)", required: true, kind: "number", default: "5" },
    { key: "fps", label: "帧率", required: true, kind: "number", default: "10" },
    { key: "scale", label: "宽度(px)", required: true, kind: "number", default: "480" },
  ],
  media_audio_cut: [
    { key: "file_id", label: "选择音频", required: true },
    { key: "start_time", label: "开始时间", required: true, default: "0" },
    { key: "end_time", label: "结束时间", required: true, default: "10" },
  ],
  media_audio_concat: [
    { key: "file_ids", label: "选择多个音频", required: true, kind: "files" },
  ],
  media_subtitle_burn: [
    { key: "file_id", label: "选择视频", required: true },
    { key: "subtitle_file_id", label: "选择 SRT 字幕文件", required: true },
    { key: "font_size", label: "字幕字号", required: true, kind: "number", default: "24" },
  ],
  media_format_convert: [
    { key: "file_id", label: "选择视频", required: true },
    { key: "to_format", label: "目标格式", required: true, kind: "select", default: "mp4", options: [
      { label: "MP4", value: "mp4" },
      { label: "MOV", value: "mov" },
      { label: "MKV", value: "mkv" },
      { label: "AVI", value: "avi" },
      { label: "WebM", value: "webm" },
    ]},
  ],
  media_extract_frame: [
    { key: "file_id", label: "选择视频", required: true },
    { key: "interval", label: "间隔(秒)", required: true, kind: "number", default: "1" },
    { key: "max_frames", label: "最大帧数", required: true, kind: "number", default: "10" },
  ],
  media_ncm_decrypt: [
    { key: "file_id", label: "选择 NCM 文件", required: true, hint: "网易云加密音乐 (.ncm)" },
    { key: "output_name", label: "输出文件名", hint: "可留空，自动按原格式命名" },
  ],
  media_kgm_decrypt: [
    { key: "file_id", label: "选择 KGM/VPR 文件", required: true, hint: "酷狗加密音乐 (.kgm / .kgma / .vpr)" },
    { key: "output_name", label: "输出文件名", hint: "可留空，自动按原格式命名" },
  ],
  // image
  img_convert: [
    { key: "file_id", label: "上传图片", required: true },
    { key: "to_format", label: "目标格式", required: true, kind: "select", default: "jpg", options: [
      { label: "JPG", value: "jpg" },
      { label: "JPEG", value: "jpeg" },
      { label: "PNG", value: "png" },
      { label: "WebP", value: "webp" },
      { label: "GIF", value: "gif" },
      { label: "BMP", value: "bmp" },
      { label: "TIFF (.tif)", value: "tif" },
      { label: "TIFF (.tiff)", value: "tiff" },
      { label: "ICO (图标)", value: "ico" },
    ]},
    { key: "quality", label: "质量 0-100 (仅 JPG/WebP)", kind: "number", default: "85" },
  ],
  img_resize: [
    { key: "file_id", label: "上传图片", required: true },
    { key: "width", label: "宽 (像素)", kind: "number", default: "1920" },
    { key: "height", label: "高 (像素)", kind: "number", default: "1080" },
    { key: "keep_ratio", label: "保持比例", kind: "select", default: "true", options: [
      { label: "是", value: "true" },
      { label: "否", value: "false" },
    ]},
    { key: "to_format", label: "同时转换格式", kind: "select", options: [
      { label: "(保持原格式)", value: "" },
      { label: "JPG", value: "jpg" },
      { label: "JPEG", value: "jpeg" },
      { label: "PNG", value: "png" },
      { label: "WebP", value: "webp" },
      { label: "GIF", value: "gif" },
      { label: "BMP", value: "bmp" },
      { label: "TIFF (.tif)", value: "tif" },
      { label: "TIFF (.tiff)", value: "tiff" },
      { label: "ICO (图标)", value: "ico" },
    ]},
  ],
  img_watermark: [
    { key: "file_id", label: "选择图片文件", required: true },
    { key: "watermark_text", label: "水印文字", required: true, placeholder: "如 CONFIDENTIAL" },
    { key: "position", label: "位置", required: true, kind: "select", default: "bottom-right", options: [
      { label: "居中", value: "center" },
      { label: "左上角", value: "top-left" },
      { label: "右上角", value: "top-right" },
      { label: "左下角", value: "bottom-left" },
      { label: "右下角", value: "bottom-right" },
    ]},
    { key: "font_size", label: "字号", required: true, kind: "number", default: "36" },
    { key: "opacity", label: "不透明度 (0-1)", required: true, kind: "number", default: "0.5" },
  ],
  img_compress: [
    { key: "file_id", label: "选择图片文件", required: true },
    { key: "quality", label: "压缩质量 (1-100)", required: true, kind: "number", default: "75" },
    { key: "format", label: "输出格式", required: true, kind: "select", default: "jpeg", options: [
      { label: "JPEG", value: "jpeg" },
      { label: "WebP", value: "webp" },
    ]},
  ],
  img_rotate: [
    { key: "file_id", label: "选择图片", required: true },
    { key: "angle", label: "旋转角度", required: true, kind: "number", default: "90" },
  ],
  img_crop: [
    { key: "file_id", label: "选择图片", required: true },
    { key: "x", label: "X 坐标", required: true, kind: "number", default: "0" },
    { key: "y", label: "Y 坐标", required: true, kind: "number", default: "0" },
    { key: "width", label: "宽度", required: true, kind: "number", default: "100" },
    { key: "height", label: "高度", required: true, kind: "number", default: "100" },
  ],
  img_grayscale: [
    { key: "file_id", label: "选择图片", required: true },
  ],
  img_invert: [
    { key: "file_id", label: "选择图片", required: true },
  ],
  img_mosaic: [
    { key: "file_id", label: "选择图片", required: true },
    { key: "block_size", label: "马赛克块大小", required: true, kind: "number", default: "10" },
  ],
  img_border: [
    { key: "file_id", label: "选择图片", required: true },
    { key: "border_width", label: "边框宽度", required: true, kind: "number", default: "10" },
    { key: "color", label: "边框颜色", required: true, default: "white" },
  ],
  img_stitch: [
    { key: "file_ids", label: "选择多张图片", required: true, kind: "files" },
    { key: "direction", label: "拼接方向", required: true, kind: "select", default: "horizontal", options: [
      { label: "横向", value: "horizontal" },
      { label: "纵向", value: "vertical" },
    ]},
  ],
  // compress
  zip_create: [
    { key: "file_ids", label: "选择要打包的文件", required: true, kind: "files", hint: "支持多选，所有文件一起打包为 ZIP" },
    { key: "output_name", label: "输出 zip 名称", default: "archive.zip" },
  ],
  zip_extract: [
    { key: "file_id", label: "选择要解压的 ZIP 文件", required: true },
  ],
  zip_password: [
    { key: "file_ids", label: "选择多个文件", required: true, kind: "files" },
    { key: "password", label: "压缩密码", required: true, placeholder: "至少 1 位" },
    { key: "output_name", label: "输出文件名", default: "encrypted.zip" },
  ],
  tar_create: [
    { key: "file_ids", label: "选择多个文件", required: true, kind: "files" },
    { key: "compression", label: "压缩方式", required: true, kind: "select", default: "gz", options: [
      { label: "不压缩 (.tar)", value: "none" },
      { label: "GZIP (.tar.gz)", value: "gz" },
      { label: "BZIP2 (.tar.bz2)", value: "bz2" },
      { label: "XZ (.tar.xz)", value: "xz" },
    ]},
    { key: "output_name", label: "输出文件名", default: "archive.tar.gz" },
  ],
  rar_extract: [
    { key: "file_id", label: "选择 RAR 文件", required: true },
  ],
  "7z_extract": [
    { key: "file_id", label: "选择 7Z 文件", required: true },
  ],
  zip_list: [
    { key: "file_id", label: "选择 ZIP 文件", required: true },
  ],
  tar_extract: [
    { key: "file_id", label: "选择 TAR 文件", required: true },
  ],
  // system
  sys_clean_tmp: [
    { key: "force", label: "Force 模式", kind: "select", default: "false", options: [
      { label: "否", value: "false" },
      { label: "是 (忽略单项错误)", value: "true" },
    ]},
  ],
  sys_ps_info: [
    { key: "top_n", label: "前 N 个 (按内存降序)", kind: "number", default: "20" },
  ],
  // net
  net_ping: [
    { key: "host", label: "目标主机", required: true, placeholder: "example.com 或 1.1.1.1" },
    { key: "count", label: "Ping 次数", kind: "number", default: "4" },
  ],
  net_dns_query: [
    { key: "name", label: "域名 / 目标", required: true, placeholder: "example.com" },
    { key: "record_type", label: "记录类型", kind: "select", default: "A", options: [
      { label: "A (IPv4)", value: "A" },
      { label: "AAAA (IPv6)", value: "AAAA" },
      { label: "CNAME", value: "CNAME" },
      { label: "MX", value: "MX" },
      { label: "TXT", value: "TXT" },
      { label: "NS", value: "NS" },
      { label: "SOA", value: "SOA" },
    ]},
  ],
  net_http_test: [
    { key: "url", label: "目标 URL", required: true, placeholder: "https://example.com" },
    { key: "method", label: "请求方法", required: true, kind: "select", default: "GET", options: [
      { label: "GET", value: "GET" },
      { label: "POST", value: "POST" },
      { label: "PUT", value: "PUT" },
      { label: "DELETE", value: "DELETE" },
      { label: "HEAD", value: "HEAD" },
    ]},
    { key: "headers_json", label: "请求头 (JSON, 可选)", placeholder: '{"Authorization": "Bearer xxx"}' },
    { key: "body", label: "请求体 (可选)", placeholder: "POST/PUT 时的请求体内容" },
    { key: "timeout", label: "超时(秒)", required: true, kind: "number", default: "10" },
  ],
  net_traceroute: [
    { key: "host", label: "目标主机", required: true, placeholder: "example.com" },
    { key: "max_hops", label: "最大跳数", required: true, kind: "number", default: "20" },
  ],
  net_whois: [
    { key: "domain", label: "域名", required: true, placeholder: "example.com" },
  ],
  net_ssl_check: [
    { key: "host", label: "域名/主机", required: true, placeholder: "example.com" },
    { key: "port", label: "端口", required: true, kind: "number", default: "443" },
  ],
  net_tcp_ping: [
    { key: "host", label: "主机", required: true, placeholder: "example.com" },
    { key: "port", label: "端口", required: true, kind: "number", default: "80" },
    { key: "count", label: "次数", required: true, kind: "number", default: "4" },
    { key: "timeout", label: "超时(秒)", required: true, kind: "number", default: "2" },
  ],
  net_speedtest: [
    { key: "url", label: "测试下载 URL", placeholder: "留空使用默认" },
    { key: "timeout", label: "超时(秒)", required: true, kind: "number", default: "15" },
  ],
};

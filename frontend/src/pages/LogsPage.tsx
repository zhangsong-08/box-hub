import { useEffect, useState } from "react";
import { useI18n } from "@/hooks/useI18n";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

type LogRow = {
  id: number;
  level: "INFO" | "WARN" | "ERROR";
  message: string;
  created_at: string | null;
};

const levelStyles: Record<string, string> = {
  INFO: "bg-sky-500/15 text-sky-300 border-sky-500/30",
  WARN: "bg-amber-500/15 text-amber-300 border-amber-500/30",
  ERROR: "bg-rose-500/15 text-rose-300 border-rose-500/30",
};

export default function LogsPage() {
  const { t } = useI18n();
  const [items, setItems] = useState<LogRow[]>([]);
  const [level, setLevel] = useState<string>("all");
  const [keyword, setKeyword] = useState("");
  const [page, setPage] = useState(1);
  const [pages, setPages] = useState(1);
  const [total, setTotal] = useState(0);
  const [tip, setTip] = useState("");

  const load = async () => {
    try {
      const qs = new URLSearchParams({
        page: String(page),
        per_page: "50",
      });
      if (level !== "all") qs.set("level", level);
      if (keyword) qs.set("keyword", keyword);
      const r = await fetch(`${API}/api/system/logs?${qs.toString()}`);
      const j = await r.json();
      setItems(j.items ?? []);
      setPages(j.pages ?? 1);
      setTotal(j.total ?? 0);
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    setPage(1);
  }, [level, keyword]);

  useEffect(() => {
    load();
  }, [level, keyword, page]);

  const clearLogs = async () => {
    if (!confirm(t("logs.clearConfirm"))) return;
    try {
      await fetch(`${API}/api/system/logs`, { method: "DELETE" });
      setTip(t("logs.cleared"));
      setTimeout(() => setTip(""), 2500);
      load();
    } catch {
      setTip(t("logs.clearFailed"));
      setTimeout(() => setTip(""), 2500);
    }
  };

  return (
    <div className="p-6 space-y-6 text-slate-100">
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">{t("logs.title")}</h1>
          <p className="text-sm text-slate-400 mt-1">
            {t("logs.subtitle")}
          </p>
        </div>
        <div className="flex gap-2">
          <button
            onClick={load}
            className="px-3 py-1.5 rounded-lg bg-white/5 hover:bg-white/10 border border-white/10 text-sm transition"
          >
            {t("logs.refresh")}
          </button>
          <button
            onClick={clearLogs}
            className="px-3 py-1.5 rounded-lg bg-rose-500/15 hover:bg-rose-500/25 border border-rose-500/30 text-rose-200 text-sm transition"
          >
            {t("logs.clear")}
          </button>
        </div>
      </div>

      {tip && (
        <div
          className={`rounded-lg border px-3 py-2 text-sm ${
            tip.startsWith("✓")
              ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-200"
              : "bg-rose-500/10 border-rose-500/30 text-rose-200"
          }`}
        >
          {tip}
        </div>
      )}

      {/* 筛选栏 */}
      <div className="flex flex-col md:flex-row md:items-center gap-3 rounded-xl bg-white/[0.03] border border-white/10 p-3">
        <div className="flex flex-wrap gap-2">
          {[
            ["all", t("logs.filter.all")],
            ["INFO", "INFO"],
            ["WARN", "WARN"],
            ["ERROR", "ERROR"],
          ].map(([k, v]) => (
            <button
              key={k}
              onClick={() => setLevel(k)}
              className={`px-3 py-1 rounded-lg text-sm border transition ${
                level === k
                  ? "bg-indigo-500/20 border-indigo-400/50 text-indigo-200"
                  : "bg-white/5 border-white/10 text-slate-300 hover:bg-white/10"
              }`}
            >
              {v}
            </button>
          ))}
        </div>
        <div className="md:ml-auto w-full md:w-72">
          <input
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            placeholder={t("logs.searchPlaceholder")}
            className="w-full px-3 py-1.5 rounded-lg bg-white/5 border border-white/10 text-sm outline-none focus:border-indigo-400/60 placeholder:text-slate-500"
          />
        </div>
        <div className="text-xs text-slate-400 tabular-nums">{t("common.total", { n: total })}</div>
      </div>

      {/* 日志列表 */}
      <div className="rounded-xl bg-white/[0.03] border border-white/10 overflow-hidden">
        <div className="max-h-[60vh] overflow-auto">
          <div className="divide-y divide-white/[0.06]">
            {items.length === 0 && (
              <div className="px-4 py-16 text-center text-slate-500 text-sm">{t("logs.empty")}</div>
            )}
            {items.map((r) => (
              <div key={r.id} className="px-4 py-3 flex items-start gap-3 hover:bg-white/[0.02]">
                <span
                  className={`shrink-0 mt-0.5 inline-flex px-2 py-0.5 rounded-md text-[11px] font-medium border ${levelStyles[r.level]}`}
                >
                  {r.level}
                </span>
                <div className="flex-1 min-w-0">
                  <pre className="whitespace-pre-wrap break-words text-sm text-slate-200 font-sans">{r.message}</pre>
                </div>
                <div className="shrink-0 text-xs text-slate-500 tabular-nums">
                  {r.created_at ? new Date(r.created_at).toLocaleString() : "—"}
                </div>
              </div>
            ))}
          </div>
        </div>

        {/* 分页 */}
        <div className="flex items-center justify-between px-4 py-3 border-t border-white/[0.06] text-sm text-slate-400">
          <div>
            {t("common.page", { cur: page, total: pages })}
          </div>
          <div className="flex gap-2">
            <button
              disabled={page <= 1}
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              className="px-3 py-1 rounded-md bg-white/5 border border-white/10 disabled:opacity-40 hover:bg-white/10 transition"
            >
              {t("common.prev")}
            </button>
            <button
              disabled={page >= pages}
              onClick={() => setPage((p) => Math.min(pages, p + 1))}
              className="px-3 py-1 rounded-md bg-white/5 border border-white/10 disabled:opacity-40 hover:bg-white/10 transition"
            >
              {t("common.next")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

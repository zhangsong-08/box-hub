import { useCallback, useEffect, useState, type JSX } from "react";
import { useTheme } from "@/hooks/useTheme";
import { useI18n, type Lang } from "@/hooks/useI18n";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

interface DirUsage {
  path: string;
  files: number;
  bytes: number;
  bytes_text: string;
}

interface StorageInfo {
  uploads: DirUsage;
  outputs: DirUsage;
  tasks: DirUsage;
  total_bytes: number;
  total_bytes_text: string;
  disk: { free_text: string; total_text: string; percent: number };
  task_count: number;
}

/* ========= 存储用量卡片：uploads / outputs 统计 + 过期清理 ========= */
function StorageCard(): JSX.Element {
  const { t } = useI18n();
  const [info, setInfo] = useState<StorageInfo | null>(null);
  const [msg, setMsg] = useState<string>("");
  const [busy, setBusy] = useState<boolean>(false);

  const load = useCallback(async (): Promise<void> => {
    try {
      const r = await fetch(`${API}/api/system/storage`);
      if (!r.ok) return;
      setInfo((await r.json()) as StorageInfo);
    } catch {
      /* ignore */
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const cleanup = async (target: "outputs" | "uploads", days: number, confirmText?: string): Promise<void> => {
    if (confirmText && !window.confirm(confirmText)) return;
    setBusy(true);
    setMsg("");
    try {
      const r = await fetch(`${API}/api/system/storage/cleanup`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ target, older_than_days: days }),
      });
      const j = (await r.json().catch(() => ({}))) as {
        detail?: string;
        removed_files?: number;
        freed_text?: string;
      };
      if (!r.ok) throw new Error(j.detail ?? `HTTP ${r.status}`);
      setMsg(
        t("settings.storage.cleaned", {
          n: j.removed_files ?? 0,
          size: j.freed_text ?? "0 B",
        })
      );
      void load();
    } catch (e) {
      setMsg(t("settings.storage.failed", { msg: e instanceof Error ? e.message : String(e) }));
    } finally {
      setBusy(false);
    }
  };

  const rows: Array<{ key: string; label: string; usage: DirUsage }> = info
    ? [
        { key: "uploads", label: t("settings.storage.uploads"), usage: info.uploads },
        { key: "outputs", label: t("settings.storage.outputs"), usage: info.outputs },
        { key: "tasks", label: t("settings.storage.tasks"), usage: info.tasks },
      ]
    : [];

  return (
    <section className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-5 md:p-6">
      <h2 className="text-base font-semibold">{t("settings.storage")}</h2>
      <p className="mt-1 max-w-2xl text-sm text-[var(--text-muted)]">{t("settings.storageDesc")}</p>

      {!info ? (
        <p className="mt-4 text-sm text-[var(--text-muted)]">{t("common.loading")}</p>
      ) : (
        <>
          <div className="mt-4 grid grid-cols-1 gap-3 sm:grid-cols-3">
            {rows.map(({ key, label, usage }) => (
              <div
                key={key}
                className="rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-3"
              >
                <p className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">{label}</p>
                <p className="mt-1 text-lg font-semibold tabular-nums text-[var(--text)]">
                  {usage.bytes_text}
                </p>
                <p className="mt-0.5 text-[11px] text-[var(--text-muted)]">
                  {t("settings.storage.files", { n: usage.files })}
                </p>
              </div>
            ))}
          </div>

          <div className="mt-3 flex flex-wrap items-center gap-x-4 gap-y-1 text-xs text-[var(--text-muted)]">
            <span>{t("settings.storage.total", { size: info.total_bytes_text })}</span>
            <span>
              {t("settings.storage.disk", {
                free: info.disk.free_text,
                total: info.disk.total_text,
              })}
            </span>
            <span>{t("settings.storage.taskCount", { n: info.task_count })}</span>
          </div>

          <div className="mt-4 flex flex-wrap gap-2">
            <button
              type="button"
              disabled={busy}
              onClick={(): void => { void cleanup("outputs", 3); }}
              className="rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-1.5 text-xs text-[var(--text)] transition hover:opacity-90 disabled:opacity-60"
            >
              {t("settings.storage.clean3d")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={(): void => { void cleanup("outputs", 0, t("settings.storage.confirmClearOutputs")); }}
              className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-1.5 text-xs text-rose-600 transition hover:bg-rose-500/20 disabled:opacity-60 dark:text-rose-300"
            >
              {t("settings.storage.clearOutputs")}
            </button>
            <button
              type="button"
              disabled={busy}
              onClick={(): void => { void cleanup("uploads", 0, t("settings.storage.confirmClearUploads")); }}
              className="rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-1.5 text-xs text-amber-600 transition hover:bg-amber-500/20 disabled:opacity-60 dark:text-amber-300"
            >
              {t("settings.storage.clearUploads")}
            </button>
          </div>

          {msg && (
            <p className="mt-3 rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-2 text-xs text-[var(--text)]">
              {msg}
            </p>
          )}
        </>
      )}
    </section>
  );
}

/* ========= 设置中心页面：主题切换 + 语言切换 ========= */
export default function SettingsPage(): JSX.Element {
  const { mode, setMode } = useTheme();
  const { lang, setLang, t } = useI18n();
  const [tip, setTip] = useState<string>("");

  useEffect(() => {
    if (!tip) return;
    const id = window.setTimeout(() => setTip(""), 1600);
    return () => window.clearTimeout(id);
  }, [tip]);

  const applyTheme = (next: "light" | "dark") => {
    setMode(next);
    setTip(t("settings.saved"));
  };
  const applyLang = (next: Lang) => {
    setLang(next);
    setTip(t("settings.saved"));
  };

  return (
    <div className="p-2 md:p-6 space-y-6 text-[var(--text)]">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{t("settings.title")}</h1>
        <p className="text-sm text-[var(--text-muted)] mt-1">{t("settings.subtitle")}</p>
      </div>

      {tip && (
        <div className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-200 px-3 py-2 text-sm">
          {tip}
        </div>
      )}

      {/* 主题切换卡 */}
      <section className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-5 md:p-6">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold">
              {t("settings.appearance")} — {t("settings.theme")}
            </h2>
            <p className="mt-1 text-sm text-[var(--text-muted)] max-w-2xl">{t("settings.themeDesc")}</p>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
          <button
            type="button"
            onClick={() => applyTheme("light")}
            className={`group relative text-left rounded-xl border-2 p-4 transition ${
              mode === "light"
                ? "border-blue-500/70 ring-2 ring-blue-500/30 bg-white"
                : "border-[var(--card-border)] bg-[var(--surface-muted)] hover:border-slate-300 dark:hover:border-slate-500/50"
            }`}
          >
            <div className="h-28 rounded-lg mb-3 bg-gradient-to-br from-slate-50 to-slate-100 border border-slate-200 shadow-sm overflow-hidden">
              <div className="h-full grid grid-cols-12 gap-1 p-2">
                <div className="col-span-3 rounded-md bg-white border border-slate-200" />
                <div className="col-span-9 space-y-2 p-1">
                  <div className="h-2 rounded bg-slate-200 w-1/2" />
                  <div className="h-2 rounded bg-slate-200 w-3/4" />
                  <div className="h-16 rounded bg-slate-100 border border-slate-200" />
                </div>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <div>
                <div className="font-medium text-slate-800">{t("settings.light")}</div>
                <div className="text-xs text-slate-500">Light Theme</div>
              </div>
              {mode === "light" && (
                <span className="inline-flex items-center rounded-full bg-blue-500/15 text-blue-600 text-xs px-2 py-0.5 border border-blue-500/30">
                  ✓ Active
                </span>
              )}
            </div>
          </button>

          <button
            type="button"
            onClick={() => applyTheme("dark")}
            className={`group relative text-left rounded-xl border-2 p-4 transition ${
              mode === "dark"
                ? "border-blue-500/60 ring-2 ring-blue-500/30 bg-[#0b1220]"
                : "border-[var(--card-border)] bg-[var(--surface-muted)] hover:border-slate-300 dark:hover:border-slate-500/50"
            }`}
          >
            <div className="h-28 rounded-lg mb-3 bg-gradient-to-br from-slate-900 to-[#0b1220] border border-slate-700 overflow-hidden">
              <div className="h-full grid grid-cols-12 gap-1 p-2">
                <div className="col-span-3 rounded-md bg-[#131b2e] border border-slate-700" />
                <div className="col-span-9 space-y-2 p-1">
                  <div className="h-2 rounded bg-slate-700 w-1/2" />
                  <div className="h-2 rounded bg-slate-700 w-3/4" />
                  <div className="h-16 rounded bg-[#131b2e] border border-slate-700" />
                </div>
              </div>
            </div>
            <div className="flex items-center justify-between">
              <div>
                <div className="font-medium">{t("settings.dark")}</div>
                <div className="text-xs text-slate-400">Dark Theme</div>
              </div>
              {mode === "dark" && (
                <span className="inline-flex items-center rounded-full bg-blue-500/15 text-blue-300 text-xs px-2 py-0.5 border border-blue-500/30">
                  ✓ Active
                </span>
              )}
            </div>
          </button>
        </div>
      </section>

      {/* 语言切换卡 */}
      <section className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-5 md:p-6">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0">
            <h2 className="text-base font-semibold">{t("settings.language")}</h2>
            <p className="mt-1 text-sm text-[var(--text-muted)] max-w-2xl">{t("settings.languageDesc")}</p>
          </div>
        </div>

        <div className="mt-5 grid grid-cols-1 sm:grid-cols-2 gap-4">
          {(["zh-CN", "en-US"] as Lang[]).map((l) => {
            const active = lang === l;
            const label = l === "zh-CN" ? "简体中文" : "English";
            const sub = l === "zh-CN" ? "Chinese (Simplified)" : "English (US)";
            return (
              <button
                key={l}
                type="button"
                onClick={() => applyLang(l)}
                className={`text-left rounded-xl border-2 p-4 transition ${
                  active
                    ? "border-blue-500/70 ring-2 ring-blue-500/30 bg-blue-50 dark:bg-blue-500/5"
                    : "border-[var(--card-border)] bg-[var(--surface-muted)] hover:border-slate-300 dark:hover:border-slate-500/50"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-medium">{label}</div>
                    <div className="text-xs text-[var(--text-muted)]">{sub}</div>
                  </div>
                  {active && (
                    <span className="inline-flex items-center rounded-full bg-blue-500/15 text-blue-600 dark:text-blue-300 text-xs px-2 py-0.5 border border-blue-500/30">
                      ✓ Active
                    </span>
                  )}
                </div>
              </button>
            );
          })}
        </div>
      </section>

      {/* 存储用量 */}
      <StorageCard />
    </div>
  );
}

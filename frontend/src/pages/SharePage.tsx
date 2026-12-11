import { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { useI18n } from "@/hooks/useI18n";

const API =
  import.meta.env.VITE_API_BASE ??
  (typeof window !== "undefined"
    ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}`
    : "");

interface ShareMeta {
  token: string;
  task_type: string | null;
  filename: string | null;
  size: number;
  has_passcode: boolean;
  downloads: number;
  created_at: string | null;
  expires_at: string | null;
}

function fmtBytes(n: number): string {
  if (!Number.isFinite(n) || n <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 2)} ${units[i]}`;
}

/** 公开分享落地页：/s/:token，无需登录，凭提取码下载。 */
export default function SharePage(): JSX.Element {
  const { token = "" } = useParams();
  const { t } = useI18n();
  const [meta, setMeta] = useState<ShareMeta | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [passcode, setPasscode] = useState("");
  const [busy, setBusy] = useState(false);
  const [done, setDone] = useState(false);

  const loadMeta = useCallback(async (): Promise<void> => {
    setLoading(true);
    setError("");
    try {
      const r = await fetch(`${API}/api/shares/${encodeURIComponent(token)}`);
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j?.detail ?? `HTTP ${r.status}`);
      setMeta(j as ShareMeta);
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setLoading(false);
    }
  }, [token]);

  useEffect(() => {
    void loadMeta();
  }, [loadMeta]);

  const download = async (): Promise<void> => {
    setBusy(true);
    setError("");
    try {
      const r = await fetch(`${API}/api/shares/${encodeURIComponent(token)}/download`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ passcode: passcode.trim() || null }),
      });
      if (!r.ok) {
        const j = await r.json().catch(() => ({}));
        throw new Error(j?.detail ?? `HTTP ${r.status}`);
      }
      const blob = await r.blob();
      const cd = r.headers.get("content-disposition") ?? "";
      let filename = meta?.filename ?? `boxhub-${token}`;
      const m = cd.match(/filename\*?=(?:UTF-8''|")?([^";]+)/i);
      if (m && m[1]) filename = decodeURIComponent(m[1].replace(/^UTF-8''/i, ""));

      const url = window.URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      a.rel = "noopener";
      a.style.display = "none";
      document.body.appendChild(a);
      a.click();
      window.setTimeout(() => {
        document.body.removeChild(a);
        window.URL.revokeObjectURL(url);
      }, 0);
      setDone(true);
      void loadMeta();
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="flex min-h-screen items-center justify-center bg-slate-100 px-4 py-10 dark:bg-slate-950">
      <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3">
          <span className="inline-flex h-10 w-10 items-center justify-center rounded-xl bg-indigo-500/15 text-lg text-indigo-500">
            📦
          </span>
          <div>
            <p className="text-base font-semibold text-slate-900 dark:text-slate-100">
              {t("share.pageTitle")}
            </p>
            <p className="text-xs text-slate-500 dark:text-slate-400">{t("share.pageSubtitle")}</p>
          </div>
        </div>

        {loading && (
          <p className="mt-6 text-sm text-slate-500 dark:text-slate-400">{t("common.loading")}</p>
        )}

        {!loading && !meta && (
          <div className="mt-6 rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-3 text-sm text-rose-600 dark:text-rose-300">
            {error || t("share.invalid")}
          </div>
        )}

        {!loading && meta && (
          <div className="mt-5 space-y-4">
            <div className="rounded-xl border border-slate-200 bg-slate-50 px-4 py-3 dark:border-slate-800 dark:bg-slate-950/40">
              <p className="truncate font-mono text-sm font-medium text-slate-800 dark:text-slate-100" title={meta.filename ?? ""}>
                {meta.filename ?? t("share.unknownFile")}
              </p>
              <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
                {fmtBytes(meta.size)}
                {meta.task_type ? ` · ${meta.task_type}` : ""}
                {` · ${t("share.downloadCount", { n: meta.downloads })}`}
              </p>
              {meta.expires_at && (
                <p className="mt-1 text-[11px] text-slate-400 dark:text-slate-500">
                  {t("share.expiresAt", { time: new Date(meta.expires_at).toLocaleString() })}
                </p>
              )}
            </div>

            {meta.has_passcode && (
              <label className="block text-xs text-slate-500 dark:text-slate-400">
                {t("share.passcode")}
                <input
                  value={passcode}
                  onChange={(e) => setPasscode(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 16))}
                  maxLength={16}
                  placeholder={t("share.passcodePlaceholder")}
                  className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-3 py-2 font-mono text-sm tracking-wider text-slate-800 outline-none focus:border-indigo-400 dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
                />
              </label>
            )}

            {error && (
              <p className="rounded-lg border border-rose-500/30 bg-rose-500/10 px-3 py-2 text-xs text-rose-600 dark:text-rose-300">
                {error}
              </p>
            )}
            {done && !error && (
              <p className="rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs text-emerald-600 dark:text-emerald-300">
                {t("share.downloadStarted")}
              </p>
            )}

            <button
              type="button"
              onClick={(): void => { void download(); }}
              disabled={busy}
              className="w-full rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-indigo-500 disabled:cursor-not-allowed disabled:opacity-60"
            >
              {busy ? t("common.loading") : t("share.download")}
            </button>
          </div>
        )}

        <div className="mt-6 flex items-center justify-between border-t border-slate-200 pt-4 text-[11px] text-slate-400 dark:border-slate-800 dark:text-slate-500">
          <span>Box Hub · song08</span>
          <Link to="/" className="hover:text-indigo-500">
            {t("standalone.backHome")}
          </Link>
        </div>
      </div>
    </div>
  );
}

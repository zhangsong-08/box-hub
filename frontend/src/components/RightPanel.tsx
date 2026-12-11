import { useEffect, useState } from "react";
import type { FormEvent } from "react";
import { useI18n } from "@/hooks/useI18n";
import { useOwnerHash } from "@/hooks/useOwnerHash";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

/* ============== 图标 ============== */
const base = {
  viewBox: "0 0 24 24",
  fill: "none",
  stroke: "currentColor",
  strokeWidth: 2,
  strokeLinecap: "round" as const,
  strokeLinejoin: "round" as const,
};

interface IconProps {
  className?: string;
}

function HddIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <line x1="22" y1="12" x2="2" y2="12" />
      <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
      <line x1="6" y1="16" x2="6.01" y2="16" />
      <line x1="10" y1="16" x2="10.01" y2="16" />
    </svg>
  );
}

function MemoryIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <rect x="2" y="6" width="20" height="12" rx="2" />
      <line x1="6" y1="10" x2="6" y2="14" />
      <line x1="10" y1="10" x2="10" y2="14" />
      <line x1="14" y1="10" x2="14" y2="14" />
      <line x1="18" y1="10" x2="18" y2="14" />
    </svg>
  );
}

function CpuIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <rect x="4" y="4" width="16" height="16" rx="2" />
      <rect x="9" y="9" width="6" height="6" />
      <line x1="9" y1="1" x2="9" y2="4" />
      <line x1="15" y1="1" x2="15" y2="4" />
      <line x1="9" y1="20" x2="9" y2="23" />
      <line x1="15" y1="20" x2="15" y2="23" />
      <line x1="20" y1="9" x2="23" y2="9" />
      <line x1="20" y1="14" x2="23" y2="14" />
      <line x1="1" y1="9" x2="4" y2="9" />
      <line x1="1" y1="14" x2="4" y2="14" />
    </svg>
  );
}

function ZapIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2" />
    </svg>
  );
}

function InfoIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <circle cx="12" cy="12" r="10" />
      <line x1="12" y1="16" x2="12" y2="12" />
      <line x1="12" y1="8" x2="12.01" y2="8" />
    </svg>
  );
}

function MusicIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" />
      <circle cx="18" cy="16" r="3" />
    </svg>
  );
}

function FolderIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function ChevronRightIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <polyline points="9 18 15 12 9 6" />
    </svg>
  );
}

function ListIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M3 4h18v16H3z" />
      <line x1="7" y1="8" x2="21" y2="8" />
      <line x1="7" y1="12" x2="21" y2="12" />
      <line x1="7" y1="16" x2="13" y2="16" />
    </svg>
  );
}

function SettingsIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.46 11.94 15.2 7.68a1 1 0 0 0-1.41 0l-4.24 4.24a1 1 0 0 0 0 1.41l4.25 4.25a1 1 0 0 0 1.41 0l4.25-4.25a1 1 0 0 0 0-1.41z" />
    </svg>
  );
}

function FileTextIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="9" y1="15" x2="7" y2="13" />
      <line x1="12" y1="15" x2="10" y2="13" />
    </svg>
  );
}

/* ============== 进度条 ============== */
function ProgressBar({
  value,
  className,
}: {
  value: number;
  className?: string;
}): JSX.Element {
  const v = Math.min(100, Math.max(0, value));
  return (
    <div
      className={`h-1.5 w-full rounded-full bg-slate-200 dark:bg-slate-700/60 overflow-hidden ${
        className ?? ""
      }`}
    >
      <div
        className="h-full rounded-full bg-[var(--brand)] transition-all"
        style={{ width: `${v}%` }}
      />
    </div>
  );
}

/* ============== 类型：对齐 /api/system/stats 后端字段（字节整数）============== */
export interface RawSystemStats {
  service_status: string;
  disk_total: number;
  disk_used: number;
  disk_free: number;
  memory_total: number;
  memory_used: number;
  memory_percent: number;
  cpu_percent: number;
  load_1min: number;
}

export interface SystemStats {
  diskFree: string;
  diskTotal: string;
  diskPercent: number;
  memUsed: string;
  memTotal: string;
  memPercent: number;
  cpuPercent: number;
  load: number;
  serviceStatus: string;
}

const DEFAULT_STATS: SystemStats = {
  diskFree: "256 GB",
  diskTotal: "512 GB",
  diskPercent: 50,
  memUsed: "2.1 GB",
  memTotal: "8 GB",
  memPercent: 26,
  cpuPercent: 12,
  load: 0.45,
  serviceStatus: "running",
};

function fmtBytes(n: number): string {
  if (!isFinite(n) || n <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB", "PB"];
  let v = n;
  let i = 0;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v.toFixed(v >= 10 || i === 0 ? 0 : 2)} ${units[i]}`;
}

async function fetchStats(): Promise<SystemStats> {
  try {
    const res = await fetch(`${API}/api/system/stats`);
    if (!res.ok) throw new Error("bad status");
    const d = (await res.json()) as Partial<RawSystemStats>;
    const diskTotal = d.disk_total ?? 0;
    const diskUsed = d.disk_used ?? 0;
    const diskPercent = diskTotal > 0 ? (diskUsed / diskTotal) * 100 : 0;
    return {
      diskFree: fmtBytes(d.disk_free ?? 0),
      diskTotal: fmtBytes(diskTotal),
      diskPercent,
      memUsed: fmtBytes(d.memory_used ?? 0),
      memTotal: fmtBytes(d.memory_total ?? 0),
      memPercent:
        typeof d.memory_percent === "number"
          ? d.memory_percent
          : DEFAULT_STATS.memPercent,
      cpuPercent:
        typeof d.cpu_percent === "number"
          ? d.cpu_percent
          : DEFAULT_STATS.cpuPercent,
      load:
        typeof d.load_1min === "number" ? d.load_1min : DEFAULT_STATS.load,
      serviceStatus: d.service_status ?? DEFAULT_STATS.serviceStatus,
    };
  } catch {
    return DEFAULT_STATS;
  }
}

/* ============== 卡片 1：系统状态 ============== */
interface StatRowProps {
  icon: JSX.Element;
  label: string;
  value: string | JSX.Element;
  progress?: number;
}

function StatRow({ icon, label, value, progress }: StatRowProps): JSX.Element {
  return (
    <div className="grid grid-cols-12 items-center gap-2 py-2">
      <div className="col-span-1 flex items-center justify-start text-[var(--text-muted)]">
        {icon}
      </div>
      <div className="col-span-5 text-sm text-[var(--text-muted)]">{label}</div>
      <div className="col-span-6 flex flex-col items-end gap-1">
        <div className="text-sm text-[var(--text)]">{value}</div>
        {typeof progress === "number" && (
          <div className="w-full max-w-[120px]">
            <ProgressBar value={progress} />
          </div>
        )}
      </div>
    </div>
  );
}

function SystemStatusCard(): JSX.Element {
  const { t } = useI18n();
  const [stats, setStats] = useState<SystemStats>(DEFAULT_STATS);

  useEffect(() => {
    let canceled = false;
    const load = (): void => {
      fetchStats().then((s) => {
        if (!canceled) setStats(s);
      });
    };
    load();
    const intervalId = window.setInterval(load, 5000);
    return () => {
      canceled = true;
      window.clearInterval(intervalId);
    };
  }, []);

  return (
    <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
      <h3 className="mb-3 font-semibold text-[var(--text)]">{t("rp.systemStatus")}</h3>
      <div className="divide-y divide-[var(--card-border)]">
        <StatRow
          icon={<span className="h-2 w-2 rounded-full bg-emerald-500 shadow-[0_0_0_3px_rgba(16,185,129,0.15)]" />}
          label={t("rp.serviceStatus")}
          value={
            <span className="text-emerald-600 dark:text-emerald-400">
              {stats.serviceStatus === "running" ? t("rp.running") : stats.serviceStatus}
            </span>
          }
        />
        <StatRow
          icon={<HddIcon className="h-4 w-4" />}
          label={t("rp.disk")}
          value={<span>{stats.diskFree} {t("rp.diskAvailable")}</span>}
          progress={stats.diskPercent}
        />
        <StatRow
          icon={<MemoryIcon className="h-4 w-4" />}
          label={t("rp.memory")}
          value={
            <span>
              {stats.memUsed} / {stats.memTotal}
            </span>
          }
          progress={stats.memPercent}
        />
        <StatRow
          icon={<CpuIcon className="h-4 w-4" />}
          label={t("rp.cpu")}
          value={<span>{stats.cpuPercent.toFixed(1)}%</span>}
          progress={stats.cpuPercent}
        />
        <StatRow
          icon={<ZapIcon className="h-4 w-4" />}
          label={t("rp.load")}
          value={
            <span className="text-[var(--text-muted)]">
              {stats.load.toFixed(2)}（{stats.load < 2 ? t("rp.loadGood") : stats.load < 4 ? t("rp.loadBusy") : t("rp.loadHeavy")}）
            </span>
          }
        />
      </div>
    </div>
  );
}

/* ============== 卡片 2：消息中心（无"查看全部"按钮） ============== */

function MessageCenterCard(): JSX.Element {
  const { t } = useI18n();
  return (
    <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
      <h3 className="mb-3 font-semibold text-[var(--text)]">{t("rp.messageCenter")}</h3>
      <ul className="space-y-3">
        {/* 无"查看全部"按钮 */}
      </ul>
    </div>
  );
}

/* ============== 卡片：账户 / 身份登录 ============== */
function IdentityCard(): JSX.Element {
  const { t } = useI18n();
  const { identity, register, signInAccount, signInToken, signOut } = useOwnerHash();
  const [tab, setTab] = useState<"account" | "token" | "register">("account");
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [token, setToken] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [copied, setCopied] = useState(false);
  const [qrSvg, setQrSvg] = useState<string | null>(null);
  const [qrLoading, setQrLoading] = useState(false);
  const [qrError, setQrError] = useState("");

  /** 复制密钥（http 局域网下 navigator.clipboard 不可用时回退 execCommand） */
  const copyKey = async (): Promise<void> => {
    if (!identity.key) return;
    let ok = false;
    try {
      await navigator.clipboard.writeText(identity.key);
      ok = true;
    } catch {
      const ta = document.createElement("textarea");
      ta.value = identity.key;
      ta.style.position = "fixed";
      ta.style.opacity = "0";
      document.body.appendChild(ta);
      ta.select();
      try {
        ok = document.execCommand("copy");
      } catch {
        ok = false;
      }
      document.body.removeChild(ta);
    }
    if (ok) {
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    }
  };

  /** 展示 / 收起密钥二维码 */
  const toggleQr = async (): Promise<void> => {
    if (qrSvg) {
      setQrSvg(null);
      return;
    }
    if (!identity.key) return;
    setQrLoading(true);
    setQrError("");
    try {
      const r = await fetch(`${API}/api/auth/key-qr`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ key: identity.key }),
      });
      if (!r.ok) throw new Error(`HTTP ${r.status}`);
      const j = (await r.json()) as { svg?: string };
      if (!j.svg) throw new Error("empty svg");
      setQrSvg(j.svg);
    } catch {
      setQrError(t("rp.qrFailed"));
    } finally {
      setQrLoading(false);
    }
  };

  /** 下载密钥为 txt 文件 */
  const downloadKey = (): void => {
    if (!identity.key) return;
    const content = [
      "Box Hub 身份密钥",
      "========================",
      `用户名：${identity.display}`,
      `密钥：${identity.key}`,
      `生成时间：${new Date().toLocaleString()}`,
      "",
      "说明：",
      "1. 该密钥可用于「字符串登录」，登录后可见同一批历史任务。",
      "2. 历史任务保留 7 天。",
      "3. 请妥善保管，丢失后无法找回。",
    ].join("\n");
    const blob = new Blob([content], { type: "text/plain;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = `boxhub-key-${identity.display}.txt`;
    a.rel = "noopener";
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  // 已登录：显示当前账户信息 + 密钥下载
  if (identity.kind !== "guest") {
    return (
      <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
        <div className="mb-3 flex items-center justify-between">
          <h3 className="font-semibold text-[var(--text)]">{t("rp.identity")}</h3>
          <span className="rounded-full border border-emerald-500/30 bg-emerald-500/10 px-2 py-0.5 text-[10px] font-medium text-emerald-600 dark:text-emerald-400">
            {identity.kind === "account" ? t("rp.kindAccount") : t("rp.kindToken")}
          </span>
        </div>
        <div className="rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-2.5">
          <p className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">
            {t("rp.currentAccount")}
          </p>
          <p className="mt-0.5 truncate text-sm font-medium text-[var(--text)]" title={identity.display}>
            {identity.display}
          </p>
        </div>

        {identity.key && (
          <div className="mt-2 rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-2.5">
            <p className="text-[11px] uppercase tracking-wider text-[var(--text-muted)]">{t("rp.key")}</p>
            <p className="mt-0.5 font-mono text-sm font-semibold tracking-[0.18em] text-[var(--text)]">
              {identity.key}
            </p>
            <div className="mt-2 grid grid-cols-2 gap-2">
              <button
                type="button"
                onClick={copyKey}
                className="rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2 py-1.5 text-xs font-medium text-[var(--text)] transition hover:opacity-90"
              >
                {copied ? `✓ ${t("rp.copied")}` : t("rp.copyKey")}
              </button>
              <button
                type="button"
                onClick={toggleQr}
                disabled={qrLoading}
                className="rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-2 py-1.5 text-xs font-medium text-[var(--text)] transition hover:opacity-90 disabled:opacity-60"
              >
                {qrLoading ? "..." : qrSvg ? t("rp.hideQr") : t("rp.showQr")}
              </button>
            </div>
            <button
              type="button"
              onClick={downloadKey}
              className="mt-2 w-full rounded-lg border border-[var(--card-border)] bg-[var(--surface)] px-3 py-1.5 text-xs font-medium text-[var(--text)] transition hover:opacity-90"
            >
              ⬇ {t("rp.downloadKey")}
            </button>
            {qrSvg && (
              <div className="mt-2 flex flex-col items-center gap-1 rounded-lg border border-[var(--card-border)] bg-white p-2">
                {/* 二维码由后端生成（仅含密钥文本），此处内联渲染 */}
                <div
                  className="h-32 w-32 [&>svg]:h-full [&>svg]:w-full"
                  dangerouslySetInnerHTML={{ __html: qrSvg }}
                />
                <p className="text-[10px] text-slate-500">{t("rp.qrHint")}</p>
              </div>
            )}
            {qrError && (
              <p className="mt-1 text-[11px] text-rose-600 dark:text-rose-400">{qrError}</p>
            )}
          </div>
        )}

        <button
          type="button"
          onClick={signOut}
          className="mt-3 w-full rounded-lg border border-[var(--card-border)] px-3 py-1.5 text-sm text-[var(--text)] transition hover:bg-[var(--surface-muted)]"
        >
          {t("rp.logout")}
        </button>
      </div>
    );
  }

  const onSubmit = async (e: FormEvent): Promise<void> => {
    e.preventDefault();
    setError("");
    setBusy(true);
    try {
      if (tab === "account") {
        await signInAccount(username, password);
      } else if (tab === "token") {
        await signInToken(token);
      } else {
        await register(username, password);
      }
      setPassword("");
      setToken("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "操作失败");
    } finally {
      setBusy(false);
    }
  };

  const inputCls =
    "w-full rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-2 text-sm text-[var(--text)] outline-none transition focus:ring-1 focus:ring-blue-500/40";

  const tabs: Array<{ k: "account" | "token" | "register"; label: string }> = [
    { k: "account", label: t("rp.identityAccount") },
    { k: "token", label: t("rp.identityToken") },
    { k: "register", label: t("rp.identityRegister") },
  ];

  return (
    <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
      <h3 className="mb-3 font-semibold text-[var(--text)]">{t("rp.identity")}</h3>

      {/* 登录 / 注册方式切换 */}
      <div className="mb-3 grid grid-cols-3 gap-1 rounded-lg bg-[var(--surface-muted)] p-1">
        {tabs.map(({ k, label }) => (
          <button
            key={k}
            type="button"
            onClick={() => { setTab(k); setError(""); }}
            className={`rounded-md px-1 py-1.5 text-[11px] transition ${
              tab === k
                ? "bg-[var(--surface)] font-medium text-[var(--text)] shadow-sm"
                : "text-[var(--text-muted)] hover:text-[var(--text)]"
            }`}
          >
            {label}
          </button>
        ))}
      </div>

      <form onSubmit={onSubmit} className="space-y-2.5">
        {tab === "token" ? (
          <div>
            <label className="mb-1 block text-[11px] text-[var(--text-muted)]">{t("rp.token")}</label>
            <input
              type="text"
              value={token}
              onChange={(e) => setToken(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 11))}
              maxLength={11}
              autoComplete="off"
              placeholder={t("rp.tokenPlaceholder")}
              className={`${inputCls} font-mono tracking-wider`}
            />
            <p className="mt-1 text-right text-[10px] text-[var(--text-muted)]">{token.length}/11</p>
          </div>
        ) : (
          <>
            <div>
              <label className="mb-1 block text-[11px] text-[var(--text-muted)]">{t("rp.username")}</label>
              <input
                type="text"
                value={username}
                onChange={(e) => setUsername(e.target.value.replace(/[^A-Za-z]/g, "").slice(0, 12))}
                maxLength={12}
                autoComplete="username"
                placeholder={t("rp.usernamePlaceholder")}
                className={inputCls}
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-[var(--text-muted)]">{t("rp.password")}</label>
              <input
                type="password"
                value={password}
                onChange={(e) => setPassword(e.target.value.replace(/[^A-Za-z0-9]/g, "").slice(0, 32))}
                maxLength={32}
                autoComplete={tab === "register" ? "new-password" : "current-password"}
                placeholder={t("rp.passwordPlaceholder")}
                className={inputCls}
              />
            </div>
          </>
        )}

        {error && (
          <p className="rounded-md border border-rose-500/30 bg-rose-500/10 px-2 py-1.5 text-[11px] text-rose-600 dark:text-rose-400">
            {error}
          </p>
        )}

        <button
          type="submit"
          disabled={busy}
          className="w-full rounded-lg bg-[var(--brand)] px-3 py-2 text-sm font-medium text-white transition hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-60"
        >
          {busy ? "..." : tab === "register" ? t("rp.register") : t("rp.login")}
        </button>
      </form>

      <p className="mt-2.5 text-[10px] leading-relaxed text-[var(--text-muted)]">
        {tab === "register" ? t("rp.registerHint") : t("rp.guestHint")}
      </p>
    </div>
  );
}

/* ============== 导出组件 ============== */
function RightPanel(): JSX.Element {
  return (
    <aside className="flex flex-col gap-4">
      <SystemStatusCard />
      <IdentityCard />
      {/* 已删除"快速导航"模块 */}
    </aside>
  );
}

export default RightPanel;

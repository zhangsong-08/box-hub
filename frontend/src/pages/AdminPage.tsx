import { useEffect, useState, type ReactNode } from "react";
import { Link, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import UsersPage from "@/pages/UsersPage";
import SettingsPage from "@/pages/SettingsPage";
import LogsPage from "@/pages/LogsPage";
import TasksPage from "@/pages/TasksPage";
import { useI18n } from "@/hooks/useI18n";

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

function ShieldIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M12 22s8-4 8-10V5l-8-3-8 3v7c0 6 8 10 8 10z" />
    </svg>
  );
}
function ListIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <line x1="8" y1="6" x2="21" y2="6" />
      <line x1="8" y1="12" x2="21" y2="12" />
      <line x1="8" y1="18" x2="21" y2="18" />
      <line x1="3" y1="6" x2="3.01" y2="6" />
      <line x1="3" y1="12" x2="3.01" y2="12" />
      <line x1="3" y1="18" x2="3.01" y2="18" />
    </svg>
  );
}
function SettingsIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}
function FileTextIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
      <polyline points="10 9 9 9 8 9" />
    </svg>
  );
}
function UsersIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  );
}
function HomeIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <polyline points="9 22 9 12 15 12 15 22" />
    </svg>
  );
}
function ActivityIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <polyline points="22 12 18 12 15 21 9 3 6 12 2 12" />
    </svg>
  );
}
function CheckIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <polyline points="20 6 9 17 4 12" />
    </svg>
  );
}
function XIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <line x1="18" y1="6" x2="6" y2="18" />
      <line x1="6" y1="6" x2="18" y2="18" />
    </svg>
  );
}
function AlertIcon({ className }: { className?: string }): JSX.Element {
  return (
    <svg {...base} className={className}>
      <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
      <line x1="12" y1="9" x2="12" y2="13" />
      <line x1="12" y1="17" x2="12.01" y2="17" />
    </svg>
  );
}

/* ============== 真实系统信息接口类型 ============== */
interface SysInfoResponse {
  server_time: string;
  timezone: string;
  os: { pretty: string; name: string; arch: string; bits: string; platform: string };
  host: { hostname: string; local_ip: string; uptime_text: string; booted_at: string };
  cpu: {
    logical_count: number;
    physical_count: number;
    freq_mhz: number | null;
    vendor: string;
  };
  memory: { total_text: string; used_text: string; percent: number; available_text: string };
  disk_data: {
    path: string;
    total_text: string;
    used_text: string;
    free_text: string;
    percent: number;
  };
  runtime: {
    python_version: string;
    python_implementation: string;
    pid: number;
    uptime_text: string;
    rss_text: string;
    num_threads: number;
    work_dir: string;
  };
  engines: Record<
    string,
    { name: string; available: boolean; reason: string | null }
  >;
  app: { name: string; version: string; auth_mode: string; data_dir: string; db_path: string };
}

interface OverviewResponse {
  tasks: { total: number; by_status: Record<string, number> };
  logs: { total: number; by_level: Record<string, number> };
}

/* ============== 首页总览卡片 ============== */
interface StatCardProps {
  label: string;
  value: string | number;
  hint?: string;
  icon: JSX.Element;
  tint: string;
  textTint: string;
}

function StatCard({ label, value, hint, icon, tint, textTint }: StatCardProps): JSX.Element {
  return (
    <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
      <div className="flex items-start gap-3">
        <span className={`inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl ${tint} ${textTint}`}>
          {icon}
        </span>
        <div className="min-w-0 flex-1">
          <p className="text-xs font-medium text-[var(--text-muted)]">{label}</p>
          <p className="mt-1 text-2xl font-semibold tabular-nums text-[var(--text)]">{value}</p>
          {hint && <p className="mt-1 text-[11px] text-[var(--text-muted)]">{hint}</p>}
        </div>
      </div>
    </div>
  );
}

function SectionTitle({
  children,
  extra,
}: {
  children: ReactNode;
  extra?: ReactNode;
}): JSX.Element {
  return (
    <div className="mb-3 flex items-center justify-between">
      <h3 className="text-sm font-semibold tracking-wide text-[var(--text)]">{children}</h3>
      {extra}
    </div>
  );
}

/* ============== 进度条 ============== */
function MiniProgress({
  value,
  tone = "brand",
}: {
  value: number;
  tone?: "brand" | "warn" | "danger";
}): JSX.Element {
  const v = Math.min(100, Math.max(0, value));
  const color =
    tone === "warn"
      ? "bg-amber-500"
      : tone === "danger"
      ? "bg-rose-500"
      : "bg-[var(--brand)]";
  return (
    <div className="h-1.5 w-full overflow-hidden rounded-full bg-slate-200/70 dark:bg-slate-700/50">
      <div className={`h-full rounded-full transition-all ${color}`} style={{ width: `${v}%` }} />
    </div>
  );
}

function toneOf(p: number): "brand" | "warn" | "danger" {
  if (p >= 85) return "danger";
  if (p >= 65) return "warn";
  return "brand";
}

/* ============== 总览 Dashboard ============== */
function AdminDashboard(): JSX.Element {
  const { t } = useI18n();
  const [info, setInfo] = useState<SysInfoResponse | null>(null);
  const [overview, setOverview] = useState<OverviewResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [refreshing, setRefreshing] = useState(false);

  const load = async (withSpin = false) => {
    if (withSpin) setRefreshing(true);
    try {
      const [i, o] = await Promise.all([
        fetch(`${API}/api/system/info`).then((r) => r.json()),
        fetch(`${API}/api/system/overview`).then((r) => r.json()),
      ]);
      setInfo(i as SysInfoResponse);
      setOverview(o as OverviewResponse);
    } catch (e) {
      console.error(e);
    } finally {
      setLoading(false);
      if (withSpin) setRefreshing(false);
    }
  };

  useEffect(() => {
    load();
    const t = window.setInterval(() => load(), 10000);
    return () => window.clearInterval(t);
  }, []);

  const tasks = overview?.tasks.by_status ?? {};
  const logs = overview?.logs.by_level ?? {};

  const engineEntries = info
    ? Object.values(info.engines)
    : [];
  const engineReady = engineEntries.filter((e) => e.available).length;
  const engineTotal = engineEntries.length || 6;

  return (
    <div className="space-y-6">
      {/* 顶部：系统信息块 */}
      <div className="rounded-2xl border border-[var(--card-border)] bg-[var(--surface)] p-5 md:p-6">
        <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
          <div>
            <h2 className="text-lg font-semibold text-[var(--text)]">{t("admin.sysInfo")}</h2>
            <p className="text-xs text-[var(--text-muted)]">
              {loading
                ? t("admin.collecting")
                : `${t("admin.serverTime")}${info?.server_time ? new Date(info.server_time).toLocaleString() : "—"} · ${t("admin.timezone")}${info?.timezone ?? "—"}`}
            </p>
          </div>
          <button
            onClick={() => load(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-3 py-1.5 text-xs font-medium text-[var(--text)] transition hover:bg-[var(--surface-muted)]/80"
          >
            <ActivityIcon className={`h-3.5 w-3.5 ${refreshing ? "animate-spin" : ""}`} />
            {refreshing ? t("admin.refreshing") : t("admin.refresh")}
          </button>
        </div>

        {loading ? (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            {Array.from({ length: 6 }).map((_, i) => (
              <div key={i} className="h-24 animate-pulse rounded-xl bg-white/5 dark:bg-white/[0.03]" />
            ))}
          </div>
        ) : (
          <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
            <StatCard
              label={t("admin.os")}
              value={info?.os.pretty ?? "—"}
              hint={`${info?.os.arch ?? ""} · ${info?.os.bits ?? ""} · ${info?.os.platform ?? ""}`}
              icon={<ShieldIcon className="h-5 w-5" />}
              tint="bg-blue-50 dark:bg-blue-950/40"
              textTint="text-blue-600 dark:text-blue-400"
            />
            <StatCard
              label={t("admin.host")}
              value={info?.host.hostname ?? "—"}
              hint={info?.host.local_ip}
              icon={<HomeIcon className="h-5 w-5" />}
              tint="bg-emerald-50 dark:bg-emerald-950/40"
              textTint="text-emerald-600 dark:text-emerald-400"
            />
            <StatCard
              label={t("admin.cpu")}
              value={info ? t("admin.cpuLogical", { l: info.cpu.logical_count, p: info.cpu.physical_count || "?" }) : "—"}
              hint={
                info?.cpu.vendor
                  ? `${info.cpu.vendor}${info.cpu.freq_mhz ? ` · ${info.cpu.freq_mhz} MHz` : ""}`
                  : info?.cpu.freq_mhz
                  ? `${info.cpu.freq_mhz} MHz`
                  : "—"
              }
              icon={<ActivityIcon className="h-5 w-5" />}
              tint="bg-violet-50 dark:bg-violet-950/40"
              textTint="text-violet-600 dark:text-violet-400"
            />
            <StatCard
              label={t("admin.memory")}
              value={info ? `${info.memory.used_text} / ${info.memory.total_text}` : "—"}
              hint={`${t("admin.memoryAvailable")} ${info?.memory.available_text ?? "—"}`}
              icon={<ActivityIcon className="h-5 w-5" />}
              tint="bg-sky-50 dark:bg-sky-950/40"
              textTint="text-sky-600 dark:text-sky-400"
            />
            <StatCard
              label={t("admin.disk")}
              value={info ? `${info.disk_data.free_text} ${t("rp.diskAvailable")}` : "—"}
              hint={info?.disk_data.path}
              icon={<ShieldIcon className="h-5 w-5" />}
              tint="bg-amber-50 dark:bg-amber-950/30"
              textTint="text-amber-600 dark:text-amber-400"
            />
            <StatCard
              label={t("admin.uptime")}
              value={info?.runtime.uptime_text ?? "—"}
              hint={`${t("admin.pid")} ${info?.runtime.pid ?? "—"} · ${info?.runtime.num_threads ?? 0} ${t("admin.threads")} · ${t("admin.rss")} ${info?.runtime.rss_text ?? "—"}`}
              icon={<ListIcon className="h-5 w-5" />}
              tint="bg-slate-100 dark:bg-slate-800/60"
              textTint="text-slate-600 dark:text-slate-300"
            />
          </div>
        )}

        {/* 内存 / 磁盘 条 */}
        {!loading && info && (
          <div className="mt-5 grid grid-cols-1 gap-4 md:grid-cols-3">
            <div>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="text-[var(--text-muted)]">{t("admin.memoryBar")}</span>
                <span className="font-medium tabular-nums text-[var(--text)]">{info.memory.percent.toFixed(1)}%</span>
              </div>
              <MiniProgress value={info.memory.percent} tone={toneOf(info.memory.percent)} />
            </div>
            <div>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="text-[var(--text-muted)]">{t("admin.diskBar")}</span>
                <span className="font-medium tabular-nums text-[var(--text)]">{info.disk_data.percent.toFixed(1)}%</span>
              </div>
              <MiniProgress value={info.disk_data.percent} tone={toneOf(info.disk_data.percent)} />
            </div>
            <div>
              <div className="mb-1 flex items-center justify-between text-xs">
                <span className="text-[var(--text-muted)]">{t("admin.engineBar")}</span>
                <span className="font-medium tabular-nums text-[var(--text)]">
                  {engineReady} / {engineTotal}
                </span>
              </div>
              <MiniProgress
                value={engineTotal ? (engineReady / engineTotal) * 100 : 0}
                tone={engineReady === engineTotal ? "brand" : "warn"}
              />
            </div>
          </div>
        )}

        {/* 引擎明细 */}
        {!loading && info && (
          <div className="mt-6 grid grid-cols-2 gap-2 md:grid-cols-3 xl:grid-cols-6">
            {engineEntries.map((e) => (
              <div
                key={e.name}
                className={`rounded-lg border px-3 py-2.5 ${
                  e.available
                    ? "border-emerald-500/30 bg-emerald-500/[0.05]"
                    : "border-rose-500/20 bg-rose-500/[0.04]"
                }`}
                title={e.reason ?? ""}
              >
                <div className="flex items-center gap-2">
                  {e.available ? (
                    <CheckIcon className="h-3.5 w-3.5 shrink-0 text-emerald-500" />
                  ) : (
                    <XIcon className="h-3.5 w-3.5 shrink-0 text-rose-500" />
                  )}
                  <span className="truncate text-xs font-semibold capitalize text-[var(--text)]">{e.name}</span>
                </div>
                <p className="mt-1 truncate text-[11px] text-[var(--text-muted)]">
                  {e.available ? t("admin.engineReady") : e.reason ?? t("admin.engineMissing")}
                </p>
              </div>
            ))}
          </div>
        )}
      </div>

      {/* 业务数据总览 */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        <div className="rounded-2xl border border-[var(--card-border)] bg-[var(--surface)] p-5">
          <SectionTitle>{t("admin.taskDistribution")}</SectionTitle>
          <div className="grid grid-cols-2 gap-3 md:grid-cols-5">
            {(["pending", "running", "success", "failed", "cancelled"] as const).map((s) => {
              type Cfg = { label: string; tint: string; textTint: string };
              const all: Record<"pending" | "running" | "success" | "failed" | "cancelled", Cfg> = {
                pending: { label: t("status.pending"), tint: "bg-slate-100 dark:bg-slate-800/50", textTint: "text-slate-600 dark:text-slate-300" },
                running: { label: t("status.running"), tint: "bg-sky-50 dark:bg-sky-950/40", textTint: "text-sky-600 dark:text-sky-400" },
                success: { label: t("status.success"), tint: "bg-emerald-50 dark:bg-emerald-950/40", textTint: "text-emerald-600 dark:text-emerald-400" },
                failed: { label: t("status.failed"), tint: "bg-rose-50 dark:bg-rose-950/30", textTint: "text-rose-600 dark:text-rose-400" },
                cancelled: { label: t("status.cancelled"), tint: "bg-amber-50 dark:bg-amber-950/30", textTint: "text-amber-600 dark:text-amber-400" },
              };
              const cfg: Cfg = all[s];
              return (
                <StatCard
                  key={s}
                  label={cfg.label}
                  value={tasks[s] ?? 0}
                  icon={<ListIcon className="h-4 w-4" />}
                  tint={cfg.tint}
                  textTint={cfg.textTint}
                />
              );
            })}
          </div>
          <div className="mt-4 rounded-lg bg-[var(--surface-muted)] p-3 text-xs text-[var(--text-muted)]">
            {t("admin.tasksTotal")}
            <span className="ml-1 font-semibold tabular-nums text-[var(--text)]">
              {overview?.tasks.total ?? 0}
            </span>
          </div>
        </div>

        <div className="rounded-2xl border border-[var(--card-border)] bg-[var(--surface)] p-5">
          <SectionTitle>{t("admin.logDistribution")}</SectionTitle>
          <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
            <StatCard
              label="INFO"
              value={logs.INFO ?? 0}
              hint={t("admin.logInfoHint")}
              icon={<CheckIcon className="h-4 w-4" />}
              tint="bg-sky-50 dark:bg-sky-950/40"
              textTint="text-sky-600 dark:text-sky-400"
            />
            <StatCard
              label="WARN"
              value={logs.WARN ?? 0}
              hint={t("admin.logWarnHint")}
              icon={<AlertIcon className="h-4 w-4" />}
              tint="bg-amber-50 dark:bg-amber-950/30"
              textTint="text-amber-600 dark:text-amber-400"
            />
            <StatCard
              label="ERROR"
              value={logs.ERROR ?? 0}
              hint={t("admin.logErrorHint")}
              icon={<XIcon className="h-4 w-4" />}
              tint="bg-rose-50 dark:bg-rose-950/30"
              textTint="text-rose-600 dark:text-rose-400"
            />
          </div>
          <div className="mt-4 rounded-lg bg-[var(--surface-muted)] p-3 text-xs text-[var(--text-muted)]">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span>
                {t("admin.logsTotal")}
                <span className="ml-1 font-semibold tabular-nums text-[var(--text)]">
                  {overview?.logs.total ?? 0}
                </span>
              </span>
              <span>
                Python {info?.runtime.python_version ?? ""}（{info?.runtime.python_implementation ?? ""}）· {t("home.runtime")}{" "}
                <code className="truncate rounded bg-white/5 px-1.5 py-[1px] text-[11px] text-[var(--text)]">
                  {info?.runtime.work_dir ?? "—"}
                </code>
              </span>
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}

/* ============== 管理台容器：左侧 Tabs ============== */
interface NavTabDef {
  to: string;
  labelKey: string;
  hintKey: string;
  Icon: (p: { className?: string }) => JSX.Element;
}

const TABS: NavTabDef[] = [
  { to: "/admin", labelKey: "admin.tab.overview", hintKey: "admin.tab.overviewHint", Icon: ActivityIcon },
  { to: "/admin/tasks", labelKey: "admin.tab.tasks", hintKey: "admin.tab.tasksHint", Icon: ListIcon },
  { to: "/admin/settings", labelKey: "admin.tab.settings", hintKey: "admin.tab.settingsHint", Icon: SettingsIcon },
  { to: "/admin/users", labelKey: "admin.tab.users", hintKey: "admin.tab.usersHint", Icon: UsersIcon },
  { to: "/admin/logs", labelKey: "admin.tab.logs", hintKey: "admin.tab.logsHint", Icon: FileTextIcon },
];

export default function AdminPage(): JSX.Element {
  const { t } = useI18n();
  const loc = useLocation();
  const nav = useNavigate();

  // 如果 url 是 /admin/tasks 这种，激活对应 tab
  const active = (to: string): boolean => {
    if (to === "/admin") return loc.pathname === "/admin";
    return loc.pathname.startsWith(to);
  };

  return (
    <div className="grid grid-cols-1 gap-5 lg:grid-cols-[220px_1fr]">
      {/* 左 Tabs */}
      <aside className="rounded-2xl border border-[var(--card-border)] bg-[var(--surface)] p-2 lg:sticky lg:top-20 lg:self-start">
        <div className="flex items-center gap-2 rounded-xl bg-gradient-to-br from-indigo-500/20 to-violet-500/20 p-3">
          <span className="inline-flex h-9 w-9 items-center justify-center rounded-lg bg-indigo-500 text-white shadow-sm">
            <ShieldIcon className="h-5 w-5" />
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-[var(--text)]">{t("admin.title")}</p>
            <p className="truncate text-[11px] text-[var(--text-muted)]">{t("admin.subtitle")}</p>
          </div>
        </div>
        <nav className="mt-2 space-y-1">
          {TABS.map((tab) => {
            const Icon = tab.Icon;
            const isActive = active(tab.to);
            return (
              <button
                key={tab.to}
                onClick={() => nav(tab.to)}
                className={[
                  "w-full flex items-start gap-3 rounded-lg px-3 py-2 text-left transition",
                  isActive
                    ? "bg-[var(--brand)]/10 text-[var(--text)] ring-1 ring-[var(--brand)]/20"
                    : "text-[var(--text-muted)] hover:bg-[var(--surface-muted)] hover:text-[var(--text)]",
                ].join(" ")}
              >
                <Icon className={`mt-0.5 h-4 w-4 shrink-0 ${isActive ? "text-[var(--brand)]" : ""}`} />
                <div className="min-w-0 flex-1">
                  <p className="text-sm font-medium leading-5">{t(tab.labelKey)}</p>
                  {tab.hintKey && (
                    <p className="mt-0.5 truncate text-[11px] text-[var(--text-muted)]">{t(tab.hintKey)}</p>
                  )}
                </div>
              </button>
            );
          })}
        </nav>
        <div className="mt-2 border-t border-[var(--card-border)] pt-3 px-2 pb-1">
          <Link
            to="/"
            className="flex items-center justify-between rounded-lg px-2 py-2 text-xs text-[var(--text-muted)] hover:text-[var(--text)] hover:bg-[var(--surface-muted)]"
          >
            <span>{t("admin.backHome")}</span>
          </Link>
        </div>
      </aside>

      {/* 右内容 */}
      <section className="min-w-0">
        <Routes>
          <Route index element={<AdminDashboard />} />
          <Route path="tasks" element={<TasksPage />} />
          <Route path="settings" element={<SettingsPage />} />
          <Route path="users" element={<UsersPage />} />
          <Route path="logs" element={<LogsPage />} />
        </Routes>
      </section>
    </div>
  );
}

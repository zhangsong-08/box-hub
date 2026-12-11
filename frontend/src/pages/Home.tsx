import { Link } from "react-router-dom";
import { useEffect, useMemo, useState, type ReactNode } from "react";
import { useI18n } from "@/hooks/useI18n";
import { useToolPrefs, type ToolRef } from "@/hooks/useToolPrefs";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

/** 后端分类名 → 前端路由段 */
const CAT_ROUTE_ALIAS: Record<string, string> = {
  file: "files",
  image: "images",
  net: "network",
};

/* ============== 图标基础 ============== */
const baseIcon = {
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

function FolderIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function PdfIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <rect x="6.5" y="12" width="11" height="7" rx="1" fill="currentColor" opacity="0.08" stroke="none" />
      <text x="12" y="17.2" fontSize="3.4" fontWeight="700" textAnchor="middle" fill="currentColor" stroke="none" fontFamily="Inter, Arial, sans-serif">PDF</text>
    </svg>
  );
}

function MusicIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" />
      <circle cx="18" cy="16" r="3" />
    </svg>
  );
}

function ImageIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <circle cx="8.5" cy="8.5" r="1.5" />
      <polyline points="21 15 16 10 5 21" />
    </svg>
  );
}

function ArchiveIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <polyline points="21 8 21 21 3 21 3 8" />
      <rect x="1" y="3" width="22" height="5" />
      <line x1="10" y1="12" x2="14" y2="12" />
    </svg>
  );
}

function SettingsIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}

function GlobeIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  );
}

function CodeIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <polyline points="16 18 22 12 16 6" />
      <polyline points="8 6 2 12 8 18" />
    </svg>
  );
}

function ArrowRightIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <line x1="5" y1="12" x2="19" y2="12" />
      <polyline points="12 5 19 12 12 19" />
    </svg>
  );
}

function SparklesIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <path d="M12 3v3M12 18v3M3 12h3M18 12h3M5.6 5.6l2.1 2.1M16.3 16.3l2.1 2.1M5.6 18.4l2.1-2.1M16.3 7.7l2.1-2.1" />
    </svg>
  );
}

function CpuIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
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

function MemoryIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <rect x="2" y="6" width="20" height="12" rx="2" />
      <line x1="6" y1="10" x2="6" y2="14" />
      <line x1="10" y1="10" x2="10" y2="14" />
      <line x1="14" y1="10" x2="14" y2="14" />
      <line x1="18" y1="10" x2="18" y2="14" />
    </svg>
  );
}

function HddIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <line x1="22" y1="12" x2="2" y2="12" />
      <path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z" />
      <line x1="6" y1="16" x2="6.01" y2="16" />
      <line x1="10" y1="16" x2="10.01" y2="16" />
    </svg>
  );
}

function TimerIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIcon} className={className}>
      <circle cx="12" cy="13" r="8" />
      <path d="M12 9v4l2 2" />
      <path d="M9 2h6" />
    </svg>
  );
}

/* ============== 工具函数 ============== */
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

function getGreetingKey(): string {
  const h = new Date().getHours();
  if (h < 5) return "home.greeting.night";
  if (h < 11) return "home.greeting.morning";
  if (h < 13) return "home.greeting.noon";
  if (h < 18) return "home.greeting.afternoon";
  if (h < 22) return "home.greeting.evening";
  return "home.greeting.late";
}

type IconComp = (p: IconProps) => JSX.Element;

/* ============== 8 张模块卡片配置 ============== */
interface ModuleCardDef {
  key: string;
  titleKey: string;
  descKey: string;
  href: string;
  Icon: IconComp;
  tintBg: string;
  iconColor: string;
  pillBg: string;
  pillColor: string;
}

const MODULES_BASE: ModuleCardDef[] = [
  {
    key: "files",
    titleKey: "cat.files",
    descKey: "cat.files.desc",
    href: "/files",
    Icon: FolderIcon,
    tintBg: "bg-blue-50 dark:bg-blue-950/40",
    iconColor: "text-blue-500",
    pillBg: "bg-blue-50/60 dark:bg-blue-950/30",
    pillColor: "text-blue-600 dark:text-blue-300",
  },
  {
    key: "pdf",
    titleKey: "cat.pdf",
    descKey: "cat.pdf.desc",
    href: "/pdf",
    Icon: PdfIcon,
    tintBg: "bg-red-50 dark:bg-red-950/40",
    iconColor: "text-red-500",
    pillBg: "bg-red-50/60 dark:bg-red-950/30",
    pillColor: "text-red-600 dark:text-red-300",
  },
  {
    key: "media",
    titleKey: "cat.media",
    descKey: "cat.media.desc",
    href: "/media",
    Icon: MusicIcon,
    tintBg: "bg-purple-50 dark:bg-purple-950/40",
    iconColor: "text-purple-500",
    pillBg: "bg-purple-50/60 dark:bg-purple-950/30",
    pillColor: "text-purple-600 dark:text-purple-300",
  },
  {
    key: "images",
    titleKey: "cat.images",
    descKey: "cat.images.desc",
    href: "/images",
    Icon: ImageIcon,
    tintBg: "bg-emerald-50 dark:bg-emerald-950/40",
    iconColor: "text-emerald-500",
    pillBg: "bg-emerald-50/60 dark:bg-emerald-950/30",
    pillColor: "text-emerald-600 dark:text-emerald-300",
  },
  {
    key: "compress",
    titleKey: "cat.compress",
    descKey: "cat.compress.desc",
    href: "/compress",
    Icon: ArchiveIcon,
    tintBg: "bg-amber-50 dark:bg-amber-950/30",
    iconColor: "text-amber-500",
    pillBg: "bg-amber-50/60 dark:bg-amber-950/20",
    pillColor: "text-amber-600 dark:text-amber-300",
  },
  {
    key: "system",
    titleKey: "cat.system",
    descKey: "cat.system.desc",
    href: "/system",
    Icon: SettingsIcon,
    tintBg: "bg-slate-50 dark:bg-slate-800/40",
    iconColor: "text-slate-500 dark:text-slate-300",
    pillBg: "bg-slate-100/80 dark:bg-slate-800/30",
    pillColor: "text-slate-600 dark:text-slate-300",
  },
  {
    key: "network",
    titleKey: "cat.network",
    descKey: "cat.network.desc",
    href: "/network",
    Icon: GlobeIcon,
    tintBg: "bg-sky-50 dark:bg-sky-950/30",
    iconColor: "text-sky-500",
    pillBg: "bg-sky-50/60 dark:bg-sky-950/20",
    pillColor: "text-sky-600 dark:text-sky-300",
  },
  {
    key: "dev",
    titleKey: "cat.dev",
    descKey: "cat.dev.desc",
    href: "/dev",
    Icon: CodeIcon,
    tintBg: "bg-violet-50 dark:bg-violet-950/40",
    iconColor: "text-violet-500",
    pillBg: "bg-violet-50/60 dark:bg-violet-950/30",
    pillColor: "text-violet-600 dark:text-violet-300",
  },
];

/* ============== 真实数据接口 ============== */
interface SysInfoBannerData {
  osPretty: string;
  hostname: string;
  localIp: string;
  cpuLogical: number;
  cpuPct: number;
  memUsedText: string;
  memTotalText: string;
  memPct: number;
  diskFreeText: string;
  diskPct: number;
  runtimeUptimeText: string;
  pythonVersion: string;
}

const DEFAULT_INFO: SysInfoBannerData = {
  osPretty: "—",
  hostname: "—",
  localIp: "—",
  cpuLogical: 0,
  cpuPct: 0,
  memUsedText: "—",
  memTotalText: "—",
  memPct: 0,
  diskFreeText: "—",
  diskPct: 0,
  runtimeUptimeText: "—",
  pythonVersion: "—",
};

/* ============== 模块卡片 ============== */
function ModuleCard({
  def,
  count,
}: {
  def: ModuleCardDef;
  count: number;
}): JSX.Element {
  const { t } = useI18n();
  const { Icon } = def;
  return (
    <Link
      to={def.href}
      className="group relative flex flex-col overflow-hidden rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-5 transition hover:-translate-y-0.5 hover:shadow-lg"
    >
      {/* 背景光晕 */}
      <div
        aria-hidden
        className={`pointer-events-none absolute -right-10 -top-10 h-32 w-32 rounded-full blur-3xl opacity-40 transition group-hover:opacity-70 ${def.tintBg}`}
      />
      <div className="relative z-10 flex items-start justify-between">
        <span
          className={`inline-flex h-12 w-12 items-center justify-center rounded-xl ${def.tintBg} ${def.iconColor}`}
        >
          <Icon className="h-6 w-6" />
        </span>
        <span className="inline-flex h-8 w-8 items-center justify-center rounded-lg text-slate-400 opacity-60 transition group-hover:opacity-100 group-hover:text-[var(--brand)]">
          <ArrowRightIcon className="h-4 w-4" />
        </span>
      </div>
      <h3 className="relative z-10 mt-3 text-[15px] font-semibold text-[var(--text)]">
        {t(def.titleKey)}
      </h3>
      <p className="relative z-10 mt-1 text-sm text-[var(--text-muted)] line-clamp-2">
        {t(def.descKey)}
      </p>
      <div className="relative z-10 mt-4 flex items-end justify-between">
        <span
          className={`inline-flex items-center rounded-full px-2.5 py-0.5 text-[11px] font-medium ${def.pillBg} ${def.pillColor}`}
        >
          {t("home.toolsCount", { n: count })}
        </span>
      </div>
    </Link>
  );
}

/* ============== banner 右侧 4 个实时指标 Tile ============== */
function MetricTile({
  Icon,
  label,
  value,
  sub,
  value2,
  tone,
  progress,
}: {
  Icon: IconComp;
  label: string;
  value: string;
  sub?: string;
  value2?: string;
  tone: "blue" | "violet" | "emerald" | "amber";
  progress: number;
}): JSX.Element {
  const toneMap = {
    blue: {
      bg: "bg-blue-500/10",
      border: "border-blue-400/20",
      iconBg: "bg-blue-500/15 text-blue-600 dark:text-blue-400",
      bar: "bg-blue-500",
      accent: "text-blue-700 dark:text-blue-200",
    },
    violet: {
      bg: "bg-violet-500/10",
      border: "border-violet-400/20",
      iconBg: "bg-violet-500/15 text-violet-600 dark:text-violet-400",
      bar: "bg-violet-500",
      accent: "text-violet-700 dark:text-violet-200",
    },
    emerald: {
      bg: "bg-emerald-500/10",
      border: "border-emerald-400/20",
      iconBg: "bg-emerald-500/15 text-emerald-600 dark:text-emerald-400",
      bar: "bg-emerald-500",
      accent: "text-emerald-700 dark:text-emerald-200",
    },
    amber: {
      bg: "bg-amber-500/10",
      border: "border-amber-400/20",
      iconBg: "bg-amber-500/15 text-amber-600 dark:text-amber-400",
      bar: "bg-amber-500",
      accent: "text-amber-700 dark:text-amber-200",
    },
  }[tone];
  const pct = Math.min(100, Math.max(0, progress));
  return (
    <div
      className={`relative overflow-hidden rounded-xl border ${toneMap.border} ${toneMap.bg} p-3`}
    >
      <div className="flex items-center gap-2">
        <span className={`inline-flex h-8 w-8 shrink-0 items-center justify-center rounded-lg ${toneMap.iconBg}`}>
          <Icon className="h-4 w-4" />
        </span>
        <p className="text-[11px] font-medium uppercase tracking-wider text-[var(--text-muted)]">{label}</p>
      </div>
      <div className="mt-2 flex items-baseline gap-1.5">
        <p className={`text-xl font-bold tabular-nums ${toneMap.accent}`}>{value}</p>
        {value2 && <p className="text-[11px] text-[var(--text-muted)]">/ {value2}</p>}
      </div>
      {sub && <p className="mt-0.5 truncate text-[11px] text-[var(--text-muted)]">{sub}</p>}
      <div className="mt-2 h-1 w-full overflow-hidden rounded-full bg-black/5 dark:bg-white/10">
        <div className={`h-full rounded-full transition-all ${toneMap.bar}`} style={{ width: `${pct}%` }} />
      </div>
    </div>
  );
}

/* ============== 欢迎横幅（重做） ============== */
function WelcomeBanner({ info }: { info: SysInfoBannerData }): JSX.Element {
  const { t } = useI18n();
  const greeting = useMemo(() => t(getGreetingKey()), [t]);
  return (
    <section className="relative overflow-hidden rounded-2xl border border-[var(--card-border)]">
      {/* 背景层：亮色渐变 + 暗色调 + 装饰圆 */}
      <div
        aria-hidden
        className="absolute inset-0"
        style={{
          background:
            "linear-gradient(135deg, #E0E7FF 0%, #DBEAFE 45%, #CFFAFE 100%)",
        }}
      />
      <div
        aria-hidden
        className="absolute inset-0 hidden dark:block"
        style={{
          background:
            "linear-gradient(135deg, #1E1B4B 0%, #172554 50%, #083344 100%)",
        }}
      />
      <div
        aria-hidden
        className="pointer-events-none absolute -top-24 -left-20 h-64 w-64 rounded-full bg-[#6366F1]/20 blur-3xl"
      />
      <div
        aria-hidden
        className="pointer-events-none absolute -bottom-24 -right-24 h-72 w-72 rounded-full bg-[#06B6D4]/20 blur-3xl"
      />

      <div className="relative z-10 grid grid-cols-1 gap-5 p-5 md:p-7 lg:grid-cols-[1.25fr_1fr]">
        {/* 左：欢迎语 + 关键信息胶囊 */}
        <div className="flex flex-col justify-between">
          <div>
            <div className="mb-3 inline-flex items-center gap-1.5 rounded-full border border-white/40 bg-white/60 px-3 py-1 text-[11px] font-medium text-indigo-700 backdrop-blur dark:border-white/10 dark:bg-white/5 dark:text-indigo-200">
              <SparklesIcon className="h-3.5 w-3.5" />
              {t("home.bannerTag")}
            </div>
            <h2 className="text-xl font-bold leading-snug text-indigo-950 dark:text-white md:text-2xl">
              {greeting}
            </h2>
            <p className="mt-1 text-sm text-indigo-900/80 dark:text-indigo-100/90">
              {t("home.bannerDesc")}
            </p>
          </div>

          {/* 系统信息胶囊组 */}
          <div className="mt-5 grid grid-cols-2 gap-2 md:grid-cols-4">
            <InfoPill
              label={t("home.os")}
              value={info.osPretty}
              tone="indigo"
            />
            <InfoPill
              label={t("home.host")}
              value={info.hostname}
              sub={info.localIp}
              tone="emerald"
            />
            <InfoPill
              label={t("home.cpuCores")}
              value={`${info.cpuLogical || "?"} ${t("home.logical")}`}
              sub={`${t("home.used")} ${info.cpuPct.toFixed(1)}%`}
              tone="blue"
            />
            <InfoPill
              label={t("home.runtime")}
              value={`Python ${info.pythonVersion}`}
              sub={info.runtimeUptimeText}
              tone="violet"
            />
          </div>

          {/* CTA */}
          <div className="mt-5 flex flex-wrap items-center gap-2">
            <Link
              to="/files"
              className="inline-flex items-center gap-1.5 rounded-xl bg-indigo-600 px-4 py-2 text-sm font-semibold text-white shadow-sm shadow-indigo-600/30 transition hover:bg-indigo-500 dark:bg-indigo-500 dark:hover:bg-indigo-400"
            >
              {t("home.quickStart")}
              <ArrowRightIcon className="h-4 w-4" />
            </Link>
            <Link
              to="/dev"
              className="inline-flex items-center gap-1.5 rounded-xl border border-indigo-300/40 bg-white/60 px-4 py-2 text-sm font-semibold text-indigo-900 backdrop-blur transition hover:bg-white/80 dark:border-white/10 dark:bg-white/5 dark:text-indigo-100 dark:hover:bg-white/10"
            >
              {t("home.openDevTools")}
            </Link>
          </div>
        </div>

        {/* 右：2x2 指标 */}
        <div className="grid grid-cols-2 gap-3">
          <MetricTile
            Icon={CpuIcon}
            label={t("home.metric.cpu")}
            value={`${info.cpuPct.toFixed(1)}%`}
            sub={t("home.logicalCores", { n: info.cpuLogical })}
            tone="blue"
            progress={info.cpuPct}
          />
          <MetricTile
            Icon={MemoryIcon}
            label={t("home.metric.mem")}
            value={info.memUsedText}
            value2={info.memTotalText}
            sub={`${info.memPct.toFixed(1)}%`}
            tone="violet"
            progress={info.memPct}
          />
          <MetricTile
            Icon={HddIcon}
            label={t("home.metric.disk")}
            value={info.diskFreeText}
            sub={t("home.usedPercent", { pct: info.diskPct.toFixed(1) })}
            tone="emerald"
            progress={info.diskPct}
          />
          <MetricTile
            Icon={TimerIcon}
            label={t("home.metric.uptime")}
            value={info.runtimeUptimeText.includes(" ")
              ? info.runtimeUptimeText.split(" ")[0]
              : info.runtimeUptimeText}
            sub={info.runtimeUptimeText.includes(" ")
              ? info.runtimeUptimeText.split(" ").slice(1).join(" ")
              : `Python ${info.pythonVersion}`}
            tone="amber"
            progress={Math.min(100, (info.runtimeUptimeText.length / 18) * 100)}
          />
        </div>
      </div>
    </section>
  );
}

function InfoPill({
  label,
  value,
  sub,
  tone,
}: {
  label: string;
  value: string;
  sub?: string;
  tone: "indigo" | "emerald" | "blue" | "violet";
}): JSX.Element {
  const cfg = {
    indigo:
      "bg-white/70 border-indigo-200/60 text-indigo-950 dark:bg-white/5 dark:border-white/10 dark:text-indigo-100",
    emerald:
      "bg-white/70 border-emerald-200/60 text-emerald-900 dark:bg-white/5 dark:border-white/10 dark:text-emerald-100",
    blue: "bg-white/70 border-sky-200/60 text-sky-900 dark:bg-white/5 dark:border-white/10 dark:text-sky-100",
    violet:
      "bg-white/70 border-violet-200/60 text-violet-900 dark:bg-white/5 dark:border-white/10 dark:text-violet-100",
  }[tone];
  return (
    <div className={`rounded-xl border px-3 py-2 ${cfg}`}>
      <p className="text-[10px] font-medium uppercase tracking-wider opacity-70">
        {label}
      </p>
      <p className="mt-0.5 truncate text-[13px] font-semibold leading-tight" title={value}>
        {value}
      </p>
      {sub && (
        <p className="mt-0.5 truncate text-[11px] opacity-75" title={sub}>
          {sub}
        </p>
      )}
    </div>
  );
}

/* ============== 组件容器：Page ============== */
interface PageHeaderProps {
  title: string;
  subtitle: string;
}

function PageHeader({ title, subtitle }: PageHeaderProps): JSX.Element {
  return (
    <div className="mb-5">
      <h1 className="text-[22px] font-semibold text-[var(--text)]">{title}</h1>
      <p className="mt-1 text-sm text-[var(--text-muted)]">{subtitle}</p>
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
    <div className="mb-4 flex items-center justify-between">
      <h2 className="text-[16px] font-semibold text-[var(--text)]">{children}</h2>
      {extra}
    </div>
  );
}

/* ============== 主组件 ============== */
function Home(): JSX.Element {
  const { t } = useI18n();
  const { favorites, recent, toggleFavorite, clearRecent } = useToolPrefs();
  const [info, setInfo] = useState<SysInfoBannerData>(DEFAULT_INFO);
  const [catCounts, setCatCounts] = useState<Record<string, number>>(() =>
    Object.fromEntries(MODULES_BASE.map((m) => [m.key, 0]))
  );
  const [loadingCats, setLoadingCats] = useState(true);

  // 收藏优先，其次最近使用，去重后最多展示 8 个
  const quickTools = useMemo<ToolRef[]>(() => {
    const map = new Map<string, ToolRef>();
    favorites.forEach((f) => map.set(f.id, f));
    recent.forEach((r) => {
      if (!map.has(r.id)) map.set(r.id, r);
    });
    return Array.from(map.values()).slice(0, 8);
  }, [favorites, recent]);

  useEffect(() => {
    let canceled = false;

    const loadInfo = async (): Promise<void> => {
      try {
        const [r1, r2] = await Promise.all([
          fetch(`${API}/api/system/info`),
          fetch(`${API}/api/system/stats`),
        ]);
        if (!r1.ok || !r2.ok) return;
        const d1 = (await r1.json()) as any;
        const d2 = (await r2.json()) as any;
        if (canceled) return;
        const diskPct =
          d1?.disk_data?.total > 0
            ? (d1.disk_data.used / d1.disk_data.total) * 100
            : (d2?.disk_free != null && d2?.disk_total != null
                ? ((d2.disk_total - d2.disk_free) / d2.disk_total) * 100
                : 0);
        setInfo({
          osPretty: d1?.os?.pretty ?? platformOrFallback(),
          hostname: d1?.host?.hostname ?? "—",
          localIp: d1?.host?.local_ip ?? "—",
          cpuLogical: d1?.cpu?.logical_count ?? 0,
          cpuPct:
            typeof d2?.cpu_percent === "number"
              ? d2.cpu_percent
              : 0,
          memUsedText:
            d1?.memory?.used_text ??
            (typeof d2?.memory_used === "number" ? fmtBytes(d2.memory_used) : "—"),
          memTotalText:
            d1?.memory?.total_text ??
            (typeof d2?.memory_total === "number" ? fmtBytes(d2.memory_total) : "—"),
          memPct:
            typeof d1?.memory?.percent === "number"
              ? d1.memory.percent
              : typeof d2?.memory_percent === "number"
              ? d2.memory_percent
              : 0,
          diskFreeText:
            d1?.disk_data?.free_text ??
            (typeof d2?.disk_free === "number" ? fmtBytes(d2.disk_free) : "—"),
          diskPct,
          runtimeUptimeText: d1?.runtime?.uptime_text ?? "—",
          pythonVersion: d1?.runtime?.python_version ?? "—",
        });
      } catch (e) {
        console.error(e);
      }
    };

    // 后端 category -> 前端模块 key 的反向别名
    const CAT_ALIAS_REV: Record<string, string> = {
      file: "files",
      image: "images",
      net: "network",
    };
    const loadCategories = async (): Promise<void> => {
      try {
        const r = await fetch(`${API}/api/tools`);
        if (!r.ok) return;
        const tools = (await r.json()) as Array<{
          category?: string;
          categories?: string;
        }>;
        if (canceled) return;
        const counts: Record<string, number> = {};
        tools.forEach((t) => {
          const raw = t.category ?? t.categories ?? "dev";
          const c = CAT_ALIAS_REV[raw] ?? raw;
          counts[c] = (counts[c] ?? 0) + 1;
        });
        setCatCounts(counts);
      } catch (e) {
        console.error(e);
      } finally {
        if (!canceled) setLoadingCats(false);
      }
    };

    void loadInfo();
    void loadCategories();
    const t = window.setInterval(loadInfo, 6000);
    return () => {
      canceled = true;
      window.clearInterval(t);
    };
  }, []);

  return (
    <div>
      <PageHeader
        title={t("home.title")}
        subtitle={t("home.subtitle")}
      />

      {/* 欢迎横幅 */}
      <div className="mb-6">
        <WelcomeBanner info={info} />
      </div>

      {/* 我的工具：收藏 + 最近使用 */}
      <SectionTitle
        extra={
          recent.length > 0 ? (
            <button
              type="button"
              onClick={clearRecent}
              className="text-xs text-[var(--text-muted)] transition hover:text-[var(--text)]"
            >
              {t("home.clearRecent")}
            </button>
          ) : null
        }
      >
        {t("home.myTools")}
      </SectionTitle>
      {quickTools.length === 0 ? (
        <p className="mb-8 rounded-xl border border-dashed border-[var(--card-border)] px-4 py-5 text-sm text-[var(--text-muted)]">
          {t("home.myToolsEmpty")}
        </p>
      ) : (
        <section className="mb-8 grid grid-cols-1 gap-3 sm:grid-cols-2 xl:grid-cols-4">
          {quickTools.map((tool) => {
            const fav = favorites.some((f) => f.id === tool.id);
            const route = CAT_ROUTE_ALIAS[tool.category] ?? tool.category;
            return (
              <div
                key={tool.id}
                className="group relative rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4 pr-10 transition hover:border-[var(--brand)]/50"
              >
                <Link to={`/${route}/${tool.id}`} className="block">
                  <p className="truncate text-sm font-medium text-[var(--text)]" title={tool.title}>
                    {tool.title}
                  </p>
                  <p className="mt-1 truncate text-[11px] text-[var(--text-muted)]">
                    {t(`cat.${tool.category}`)} · <span className="font-mono">{tool.id}</span>
                  </p>
                </Link>
                <button
                  type="button"
                  onClick={() => toggleFavorite(tool)}
                  aria-label={fav ? t("cat.unfavorite") : t("cat.favorite")}
                  title={fav ? t("cat.unfavorite") : t("cat.favorite")}
                  className={`absolute right-2 top-2 rounded-md px-1.5 py-0.5 text-sm transition ${
                    fav ? "text-amber-500" : "text-[var(--text-muted)] hover:text-amber-500"
                  }`}
                >
                  {fav ? "★" : "☆"}
                </button>
              </div>
            );
          })}
        </section>
      )}

      {/* 工具模块 */}
      <SectionTitle
        extra={
          loadingCats ? (
            <span className="text-xs text-[var(--text-muted)]">{t("home.syncing")}</span>
          ) : null
        }
      >
        {t("home.moduleTools")}
      </SectionTitle>
      <section className="mb-8 grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-4">
        {MODULES_BASE.map((m) => (
          <ModuleCard
            key={m.key}
            def={m}
            count={catCounts[m.key] ?? 0}
          />
        ))}
      </section>
    </div>
  );
}

function platformOrFallback(): string {
  if (typeof navigator === "undefined") return "Unknown";
  const ua = navigator.userAgent;
  if (/Windows/i.test(ua)) {
    const m = ua.match(/Windows NT ([\d.]+)/);
    if (m) return `Windows NT ${m[1]}`;
    return "Windows";
  }
  if (/Mac OS X/i.test(ua)) return "macOS";
  if (/Linux/i.test(ua)) return "Linux";
  if (/Android/i.test(ua)) return "Android";
  if (/iPhone|iPad|iPod/i.test(ua)) return "iOS";
  return "Unknown";
}

export default Home;

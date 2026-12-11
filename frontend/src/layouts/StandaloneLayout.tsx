import { Outlet, useLocation, useNavigate } from "react-router-dom";
import { useTheme } from "@/hooks/useTheme";
import { useI18n } from "@/hooks/useI18n";

/* 简洁图标 */
const baseIconProps = {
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

function CubeIcon({ className }: IconProps) {
  return (
    <svg {...baseIconProps} className={className ?? "h-6 w-6"}>
      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
      <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
      <line x1="12" y1="22.08" x2="12" y2="12" />
    </svg>
  );
}

function ArrowLeftIcon({ className }: IconProps) {
  return (
    <svg {...baseIconProps} className={className ?? "h-5 w-5"}>
      <line x1="19" y1="12" x2="5" y2="12" />
      <polyline points="12 19 5 12 12 5" />
    </svg>
  );
}

function SunIcon({ className }: IconProps) {
  return (
    <svg {...baseIconProps} className={className ?? "h-5 w-5"}>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  );
}

function MoonIcon({ className }: IconProps) {
  return (
    <svg {...baseIconProps} className={className ?? "h-5 w-5"}>
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </svg>
  );
}

const TITLE_MAP: Record<string, string> = {
  files: "cat.files",
  system: "cat.system",
};

export default function StandaloneLayout() {
  const { t } = useI18n();
  const { mode, toggle } = useTheme();
  const location = useLocation();
  const navigate = useNavigate();

  // 从路径推导标题：/standalone/files → 文件工具
  const seg = location.pathname.split("/").filter(Boolean)[1] ?? "";
  const title = t(TITLE_MAP[seg] ?? "brand.name");

  const goHome = () => navigate("/");

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      {/* 顶栏：仅保留品牌 + 返回 + 主题切换，无侧栏导航 */}
      <header className="sticky top-0 z-30 flex h-16 items-center gap-3 border-b border-[var(--border)] bg-[var(--surface)] px-4 md:px-6">
        <button
          type="button"
          onClick={goHome}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[var(--text-muted)] transition hover:bg-[var(--surface-muted)] hover:text-[var(--text)]"
          title={t("standalone.backHome")}
        >
          <ArrowLeftIcon />
        </button>

        <div className="flex items-center gap-3">
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#3B82F6]/15 text-[#3B82F6]">
            <CubeIcon />
          </span>
          <div>
            <p className="text-[15px] font-semibold leading-tight">{t("brand.name")}</p>
            <p className="text-[11px] text-slate-400">{title} · {t("standalone.standalone")}</p>
          </div>
        </div>

        <div className="flex-1" />

        <button
          type="button"
          onClick={toggle}
          className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] text-[var(--text)] transition hover:bg-[var(--surface-muted)]/80"
          aria-label="切换主题"
        >
          {mode === "dark" ? (
            <SunIcon className="text-amber-400" />
          ) : (
            <MoonIcon className="text-slate-500" />
          )}
        </button>
      </header>

      {/* 内容区：居中，最大宽度约束 */}
      <main className="mx-auto max-w-5xl p-4 md:p-6 xl:p-8">
        <Outlet />
      </main>

      <footer className="mt-8 border-t border-[var(--border)] py-6 text-center text-xs text-[var(--text-muted)]">
        {t("footer.text")}
      </footer>
    </div>
  );
}

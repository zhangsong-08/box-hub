import { NavLink, Outlet, useLocation, useNavigate, Link } from "react-router-dom";
import { useEffect, useRef, useState, type ReactNode } from "react";
import RightPanel from "@/components/RightPanel";
import { useTheme } from "@/hooks/useTheme";
import { useI18n } from "@/hooks/useI18n";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

/* ============== 图标基础配置 ============== */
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

type ToolMeta = {
  id: string;
  category: string;
  title: string;
  description: string;
  is_real: boolean;
  engine_required: string | null;
};

function CubeIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M21 16V8a2 2 0 0 0-1-1.73l-7-4a2 2 0 0 0-2 0l-7 4A2 2 0 0 0 3 8v8a2 2 0 0 0 1 1.73l7 4a2 2 0 0 0 2 0l7-4A2 2 0 0 0 21 16z" />
      <polyline points="3.27 6.96 12 12.01 20.73 6.96" />
      <line x1="12" y1="22.08" x2="12" y2="12" />
    </svg>
  );
}

function HomeIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M3 9l9-7 9 7v11a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2z" />
      <polyline points="9 22 9 12 15 12 15 22" />
    </svg>
  );
}

function FolderIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M22 19a2 2 0 0 1-2 2H4a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h5l2 3h9a2 2 0 0 1 2 2z" />
    </svg>
  );
}

function PdfIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <rect x="6.5" y="12" width="11" height="7" rx="1" fill="currentColor" opacity="0.08" stroke="none" />
      <text x="12" y="17.2" fontSize="3.4" fontWeight="700" textAnchor="middle" fill="currentColor" stroke="none" fontFamily="Inter, Arial, sans-serif">PDF</text>
    </svg>
  );
}

function MusicIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M9 18V5l12-2v13" />
      <circle cx="6" cy="18" r="3" />
      <circle cx="18" cy="16" r="3" />
    </svg>
  );
}

function ImageIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <rect x="3" y="3" width="18" height="18" rx="2" />
      <circle cx="8.5" cy="8.5" r="1.5" />
      <polyline points="21 15 16 10 5 21" />
    </svg>
  );
}

function ArchiveIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <polyline points="21 8 21 21 3 21 3 8" />
      <rect x="1" y="3" width="22" height="5" />
      <line x1="10" y1="12" x2="14" y2="12" />
    </svg>
  );
}

function SettingsIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <circle cx="12" cy="12" r="3" />
      <path d="M19.4 15a1.65 1.65 0 0 0 .33 1.82l.06.06a2 2 0 1 1-2.83 2.83l-.06-.06a1.65 1.65 0 0 0-1.82-.33 1.65 1.65 0 0 0-1 1.51V21a2 2 0 0 1-4 0v-.09A1.65 1.65 0 0 0 9 19.4a1.65 1.65 0 0 0-1.82.33l-.06.06a2 2 0 1 1-2.83-2.83l.06-.06a1.65 1.65 0 0 0 .33-1.82 1.65 1.65 0 0 0-1.51-1H3a2 2 0 0 1 0-4h.09A1.65 1.65 0 0 0 4.6 9a1.65 1.65 0 0 0-.33-1.82l-.06-.06a2 2 0 1 1 2.83-2.83l.06.06a1.65 1.65 0 0 0 1.82.33H9a1.65 1.65 0 0 0 1-1.51V3a2 2 0 0 1 4 0v.09a1.65 1.65 0 0 0 1 1.51 1.65 1.65 0 0 0 1.82-.33l.06-.06a2 2 0 1 1 2.83 2.83l-.06.06a1.65 1.65 0 0 0-.33 1.82V9a1.65 1.65 0 0 0 1.51 1H21a2 2 0 0 1 0 4h-.09a1.65 1.65 0 0 0-1.51 1z" />
    </svg>
  );
}

function GlobeIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <circle cx="12" cy="12" r="10" />
      <line x1="2" y1="12" x2="22" y2="12" />
      <path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z" />
    </svg>
  );
}

function CodeIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <polyline points="16 18 22 12 16 6" />
      <polyline points="8 6 2 12 8 18" />
    </svg>
  );
}

function ListIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <line x1="8" y1="6" x2="21" y2="6" />
      <line x1="8" y1="12" x2="21" y2="12" />
      <line x1="8" y1="18" x2="21" y2="18" />
      <line x1="3" y1="6" x2="3.01" y2="6" />
      <line x1="3" y1="12" x2="3.01" y2="12" />
      <line x1="3" y1="18" x2="3.01" y2="18" />
    </svg>
  );
}

function UsersIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M17 21v-2a4 4 0 0 0-4-4H5a4 4 0 0 0-4 4v2" />
      <circle cx="9" cy="7" r="4" />
      <path d="M23 21v-2a4 4 0 0 0-3-3.87" />
      <path d="M16 3.13a4 4 0 0 1 0 7.75" />
    </svg>
  );
}

function FileTextIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z" />
      <polyline points="14 2 14 8 20 8" />
      <line x1="16" y1="13" x2="8" y2="13" />
      <line x1="16" y1="17" x2="8" y2="17" />
      <polyline points="10 9 9 9 8 9" />
    </svg>
  );
}

function ChevronDownIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <polyline points="6 9 12 15 18 9" />
    </svg>
  );
}

function MenuIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <line x1="3" y1="6" x2="21" y2="6" />
      <line x1="3" y1="12" x2="21" y2="12" />
      <line x1="3" y1="18" x2="21" y2="18" />
    </svg>
  );
}

function SearchIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <circle cx="11" cy="11" r="8" />
      <line x1="21" y1="21" x2="16.65" y2="16.65" />
    </svg>
  );
}

function MoonIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
    </svg>
  );
}

function SunIcon({ className }: IconProps): JSX.Element {
  return (
    <svg {...baseIconProps} className={className}>
      <circle cx="12" cy="12" r="4" />
      <path d="M12 2v2M12 20v2M4.93 4.93l1.41 1.41M17.66 17.66l1.41 1.41M2 12h2M20 12h2M4.93 19.07l1.41-1.41M17.66 6.34l1.41-1.41" />
    </svg>
  );
}

/* ============== 导航配置 ============== */
interface NavItemDef {
  to: string;
  labelKey: string;
  icon: (p: IconProps) => JSX.Element;
  end?: boolean;
}

const GENERAL: NavItemDef[] = [
  { to: "/", labelKey: "nav.home", icon: HomeIcon, end: true },
  { to: "/tasks", labelKey: "nav.tasks", icon: ListIcon },
  { to: "/settings", labelKey: "nav.settings", icon: SettingsIcon },
  { to: "/docs", labelKey: "nav.docs", icon: FileTextIcon },
];

const TOOLS: NavItemDef[] = [
  { to: "/pdf", labelKey: "nav.pdf", icon: PdfIcon },
  { to: "/media", labelKey: "nav.media", icon: MusicIcon },
  { to: "/images", labelKey: "nav.images", icon: ImageIcon },
  { to: "/compress", labelKey: "nav.compress", icon: ArchiveIcon },
  { to: "/network", labelKey: "nav.network", icon: GlobeIcon },
  { to: "/dev", labelKey: "nav.dev", icon: CodeIcon },
];

/* ============== 侧栏导航项 ============== */
interface NavLinkWrapperProps {
  item: NavItemDef;
  onClick?: () => void;
}

function NavLinkWrapper({ item, onClick, collapsed }: NavLinkWrapperProps & { collapsed?: boolean }): JSX.Element {
  const { t } = useI18n();
  const Icon = item.icon;
  const label = t(item.labelKey);
  return (
    <NavLink
      to={item.to}
      end={item.end}
      onClick={onClick}
      title={collapsed ? label : undefined}
      className={({ isActive }): string =>
        [
          "group mx-2 flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm transition",
          "text-slate-300 hover:bg-white/5 hover:text-white",
          collapsed ? "justify-center md:px-2 md:mx-3" : "",
          isActive ? "bg-white/10 text-white font-medium" : "",
        ].join(" ")
      }
    >
      <span className="shrink-0 text-[15px]">
        <Icon className="h-[18px] w-[18px]" />
      </span>
      <span className={`truncate ${collapsed ? "md:hidden" : ""}`}>{label}</span>
    </NavLink>
  );
}

interface SectionTitleProps {
  children: ReactNode;
  className?: string;
}

function SectionTitle({ children, className = "" }: SectionTitleProps): JSX.Element {
  return (
    <div
      className={[
        "mt-5 mb-2 px-5 text-[11px] font-semibold uppercase tracking-wider text-slate-500",
        className,
      ].join(" ")}
    >
      {children}
    </div>
  );
}

/* 底部迷你系统状态卡 */
function SidebarFooterCard(): JSX.Element {
  const { t } = useI18n();
  const navigate = useNavigate();
  const [cpu, setCpu] = useState<number | null>(null);
  const [mem, setMem] = useState<number | null>(null);
  const [free, setFree] = useState<string>("—");

  useEffect(() => {
    let canceled = false;
    const refresh = async (): Promise<void> => {
      try {
        const r = await fetch(`${API}/api/system/stats`);
        if (!r.ok) return;
        const d = (await r.json()) as {
          cpu_percent?: number;
          memory_percent?: number;
          disk_free?: number;
        };
        if (canceled) return;
        setCpu(typeof d.cpu_percent === "number" ? d.cpu_percent : null);
        setMem(typeof d.memory_percent === "number" ? d.memory_percent : null);
        if (typeof d.disk_free === "number") {
          // 后端 disk_free 返回的是「字节」，必须从 B 开始除，否则会多一个量级（90GB → 显示成 89TB 就是因为之前从 KB 起步）
          const units = ["B", "KB", "MB", "GB", "TB", "PB"];
          let v = d.disk_free;
          let i = 0;
          while (v >= 1024 && i < units.length - 1) {
            v /= 1024;
            i += 1;
          }
          setFree(`${v.toFixed(v >= 10 ? 0 : 1)} ${units[i]}`);
        }
      } catch {
        /* ignore */
      }
    };
    void refresh();
    const t = window.setInterval(refresh, 5000);
    return () => {
      canceled = true;
      window.clearInterval(t);
    };
  }, []);

  const dot = (v: number | null): string => {
    if (v == null) return "bg-slate-500";
    if (v >= 85) return "bg-rose-500";
    if (v >= 65) return "bg-amber-400";
    return "bg-emerald-400";
  };

  return (
    <div className="mx-4 mb-4 rounded-xl border border-white/5 bg-white/5 p-3">
      <div className="grid grid-cols-3 gap-2 text-center text-[10px] text-slate-400">
        <div>
          <div className="flex items-center justify-center gap-1">
            <span className={`h-1.5 w-1.5 rounded-full ${dot(cpu)}`} />
            <span className="font-medium text-slate-200 tabular-nums">
              {cpu == null ? "—" : `${cpu.toFixed(0)}%`}
            </span>
          </div>
          <p className="mt-0.5 uppercase tracking-wider">{t("system.cpu")}</p>
        </div>
        <div>
          <div className="flex items-center justify-center gap-1">
            <span className={`h-1.5 w-1.5 rounded-full ${dot(mem)}`} />
            <span className="font-medium text-slate-200 tabular-nums">
              {mem == null ? "—" : `${mem.toFixed(0)}%`}
            </span>
          </div>
          <p className="mt-0.5 uppercase tracking-wider">{t("system.mem")}</p>
        </div>
        <div>
          <div className="font-medium text-slate-200 tabular-nums truncate">{free}</div>
          <p className="mt-0.5 uppercase tracking-wider">{t("system.disk")}</p>
        </div>
      </div>
    </div>
  );
}

/* ============== 布局 ============== */
function Layout(): JSX.Element {
  const { mode, toggle } = useTheme();
  const { t } = useI18n();
  const location = useLocation();
  const navigate = useNavigate();
  const [mobileOpen, setMobileOpen] = useState<boolean>(false);
  const [sidebarCollapsed, setSidebarCollapsed] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem("box-hub-sidebar-collapsed") === "1";
    } catch {
      return false;
    }
  });
  const [search, setSearch] = useState<string>("");
  const [toolsIndex, setToolsIndex] = useState<ToolMeta[]>([]);
  const searchRef = useRef<HTMLInputElement | null>(null);

  // 快捷键：Ctrl/Cmd + K 聚焦顶栏搜索，Esc 失焦
  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") {
        e.preventDefault();
        searchRef.current?.focus();
        searchRef.current?.select();
        return;
      }
      if (e.key === "Escape") {
        setMobileOpen(false);
        searchRef.current?.blur();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  // 持久化桌面侧边栏折叠状态
  useEffect(() => {
    try {
      window.localStorage.setItem(
        "box-hub-sidebar-collapsed",
        sidebarCollapsed ? "1" : "0"
      );
    } catch {
      /* ignore */
    }
  }, [sidebarCollapsed]);

  // 三条杠：移动端切换弹出侧栏；桌面端真正折叠/展开侧边栏宽度（终于有实际用处了）
  const onToggleSidebar = (): void => {
    if (window.matchMedia("(max-width: 767px)").matches) {
      setMobileOpen((v) => !v);
    } else {
      setSidebarCollapsed((v) => !v);
    }
  };

  // 拉取全局工具索引，顶栏搜索时能按工具 id / 标题 / 描述精准跳转
  useEffect(() => {
    let canceled = false;
    void (async (): Promise<void> => {
      try {
        const r = await fetch(`${API}/api/tools/capabilities`);
        if (!r.ok || canceled) return;
        const j = (await r.json()) as { tools?: ToolMeta[] };
        if (canceled) return;
        setToolsIndex(j.tools ?? []);
      } catch { /* ignore */ }
    })();
    return () => { canceled = true; };
  }, []);

  // 路由变化时关闭移动端侧栏
  useEffect(() => {
    setMobileOpen(false);
  }, [location.pathname]);

  const headerTitle = t(computeHeaderTitle(location.pathname));

  const CAT_ROUTE_ALIAS: Record<string, string> = {
    file: "files",
    image: "images",
    net: "network",
  };

  const onSubmitGlobalSearch = (e: React.FormEvent<HTMLFormElement>): void => {
    e.preventDefault();
    const q = search.trim();
    if (!q) return;
    const k = q.toLowerCase();
    // 1. 优先：工具 id 完全匹配 → 直接打开工具详情
    let hit = toolsIndex.find((t) => t.id.toLowerCase() === k);
    // 2. 其次：标题包含匹配
    if (!hit) hit = toolsIndex.find((t) => t.title.toLowerCase().includes(k));
    // 3. 兜底：描述包含匹配
    if (!hit) hit = toolsIndex.find((t) => t.description.toLowerCase().includes(k));
    if (hit) {
      const catPrefix = CAT_ROUTE_ALIAS[hit.category] ?? hit.category;
      navigate(`/${catPrefix}/${hit.id}?search=${encodeURIComponent(q)}`);
      return;
    }
    // 没有匹配到具体工具 → 去开发工具页，带上搜索词过滤
    navigate(`/dev?search=${encodeURIComponent(q)}`);
  };

  return (
    <div className="min-h-screen bg-[var(--bg)] text-[var(--text)]">
      {/* ========== 左侧栏 ========== */}
      <aside
        id="sidebar"
        className={[
          "fixed inset-y-0 left-0 z-50 flex flex-col transition-[width] duration-200 ease-out",
          sidebarCollapsed ? "md:w-16" : "md:w-60",
          "w-60",
          "bg-[var(--sidebar)] text-[var(--text-invert)]",
          "max-md:hidden", // <768px 默认隐藏（移动端由 mobileOpen 控制）
          mobileOpen ? "max-md:flex" : "",
        ].join(" ")}
      >
        {/* 品牌区 */}
        <div className={`flex items-center gap-3 border-b border-white/5 ${sidebarCollapsed ? "md:px-2 md:justify-center" : "px-5"} py-5`}>
          <span className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-[#3B82F6]/15 text-[#3B82F6]">
            <CubeIcon className="h-6 w-6" />
          </span>
          <div className={`min-w-0 ${sidebarCollapsed ? "md:hidden" : ""}`}>
            <p className="text-[16px] font-semibold leading-tight text-white">
              {t("brand.name")}
            </p>
            <p className="mt-0.5 truncate text-[12px] text-slate-400">
              {t("brand.tagline")}
            </p>
          </div>
        </div>

        {/* 导航列表 */}
        <nav className="flex-1 overflow-y-auto py-2 no-scrollbar">
          <SectionTitle className={sidebarCollapsed ? "md:hidden" : ""}>{t("nav.general")}</SectionTitle>
          {GENERAL.map((n) => (
            <NavLinkWrapper
              key={n.to}
              item={n}
              collapsed={sidebarCollapsed}
              onClick={(): void => setMobileOpen(false)}
            />
          ))}

          <SectionTitle className={sidebarCollapsed ? "md:hidden" : ""}>{t("nav.tools")}</SectionTitle>
          {TOOLS.map((n) => (
            <NavLinkWrapper
              key={n.to}
              item={n}
              collapsed={sidebarCollapsed}
              onClick={(): void => setMobileOpen(false)}
            />
          ))}
        </nav>

        {/* 底部实时状态条：侧栏折叠时在桌面端隐藏，避免 16 宽无法容下 3 列 */}
        <div className={sidebarCollapsed ? "md:hidden" : ""}>
          <SidebarFooterCard />
        </div>
      </aside>

      {/* 移动端遮罩 */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 md:hidden"
          onClick={(): void => setMobileOpen(false)}
          aria-hidden
        />
      )}

      {/* ========== 主内容区 ========== */}
      <div className={sidebarCollapsed ? "md:ml-16" : "md:ml-60"}>
        {/* 顶栏 */}
        <header
          className="sticky top-0 z-30 flex h-16 items-center gap-4 border-b border-[var(--border)] bg-[var(--surface)] px-4 md:px-6"
        >
          <button
            type="button"
            onClick={onToggleSidebar}
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-[var(--text-muted)] transition hover:bg-[var(--surface-muted)] hover:text-[var(--text)]"
            aria-label="切换菜单"
            title={sidebarCollapsed ? t("sidebar.expand") : t("sidebar.collapse")}
          >
            <MenuIcon className="h-5 w-5" />
          </button>

          <form onSubmit={onSubmitGlobalSearch} className="hidden md:block flex-1">
            <div className="w-full max-w-xl">
              <div className="flex h-10 items-center gap-2 rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] px-4 transition focus-within:ring-1 focus-within:ring-blue-500/40">
                <SearchIcon className="h-4 w-4 shrink-0 text-[var(--text-muted)]" />
                <input
                  ref={searchRef}
                  type="text"
                  value={search}
                  onChange={(e): void => setSearch(e.target.value)}
                  placeholder={t("search.placeholder")}
                  className="w-full flex-1 bg-transparent text-sm text-[var(--text)] placeholder:text-[var(--text-muted)] focus:outline-none"
                />
                <kbd
                  title={t("search.shortcutHint")}
                  className="hidden shrink-0 rounded border border-[var(--card-border)] px-1.5 py-0.5 text-[10px] text-[var(--text-muted)] lg:inline-block"
                >
                  Ctrl K
                </kbd>
                <button
                  type="submit"
                  className="shrink-0 rounded-md px-2.5 py-1 text-[11px] font-medium text-[var(--text-muted)] border border-white/5 hover:bg-white/5 hover:text-[var(--text)] transition"
                  title={t("search.submitHint")}
                >
                  {t("search.button")}
                </button>
              </div>
            </div>
          </form>

          {/* 移动端占位 */}
          <div className="flex-1 truncate text-sm font-semibold md:hidden">
            {headerTitle}
          </div>

          <button
            type="button"
            onClick={toggle}
            className="inline-flex h-10 w-10 shrink-0 items-center justify-center rounded-lg border border-[var(--card-border)] bg-[var(--surface-muted)] text-[var(--text)] transition hover:bg-[var(--surface-muted)]/80"
            aria-label="切换主题"
            title={mode === "dark" ? t("theme.toggleLight") : t("theme.toggleDark")}
          >
            {mode === "dark" ? (
              <SunIcon className="h-5 w-5 text-amber-400" />
            ) : (
              <MoonIcon className="h-5 w-5 text-slate-500" />
            )}
          </button>
        </header>

        {/* 内容网格 */}
        <main className="p-4 md:p-6 xl:p-8">
          {/* <768: 单列；768-1280: 单列（主+底部右面板）；>=1280: 2fr 1fr */}
          <div className="grid grid-cols-1 gap-6 xl:grid-cols-[2fr_1fr]">
            <div className="min-w-0">
              <Outlet />
            </div>
            <div className="min-w-0">
              <RightPanel />
            </div>
          </div>

          {/* 页脚 */}
          <footer className="mt-8 border-t border-[var(--border)] py-6 text-center text-xs text-[var(--text-muted)]">
            {t("footer.text")}
          </footer>
        </main>
      </div>
    </div>
  );
}

/* 根据路径推导移动端标题（返回翻译 key） */
function computeHeaderTitle(path: string): string {
  if (path === "/admin" || path.startsWith("/admin/")) return "nav.admin";
  const all: Array<[string, string]> = [
    ["/", "nav.home"],
    ["/tasks", "nav.tasks"],
    ["/settings", "nav.settings"],
    ["/docs", "nav.docs"],
    ["/files", "cat.files"],
    ["/pdf", "cat.pdf"],
    ["/media", "cat.media"],
    ["/images", "cat.images"],
    ["/compress", "cat.compress"],
    ["/system", "cat.system"],
    ["/network", "cat.network"],
    ["/dev", "cat.dev"],
  ];
  const hit = all.find(([p]) => p === path);
  return hit ? hit[1] : "brand.name";
}

export default Layout;

import { useEffect, useState } from "react";

/**
 * 刷新/关闭拦截（简化版 · 不再干扰 SPA 路由栈）
 *
 * 之前的实现里用 history.replaceState + pushState 占栈 + popstate 再推一个，
 * 会和 BrowserRouter 内部 history 管理冲突 → 结果是：Link 点了不跳、URL 不动、
 * 进入 /:category/:toolId 后出现空白页。这里去掉占栈 hack，只保留必要拦截：
 *
 *  1) keydown：捕获 F5 / Ctrl+R / Ctrl+Shift+R（浏览器默认行为完全阻止不了，但能
 *     阻止一部分并计数，提示用户避免手动刷新）。
 *  2) beforeunload：仅浏览器原生关闭/刷新才会弹系统确认框；React Router 的 SPA 内
 *     部 <Link>/navigate/NavLink 不会触发，因此也不会出现「离开此站点？」的误弹。
 *  3) 顶部警示条：点「知道了」后写入 localStorage，本次会话 + 后续会话永久记住，
 *     不再 60s 自动复现、也不在 visibilitychange 时硬弹回来打扰用户。
 */

const DISMISS_KEY = "box-hub-norefresh-dismissed";
const ATTEMPTS_KEY = "bh_refresh_attempts";

export default function NoRefreshGuard(): JSX.Element {
  const [showBanner, setShowBanner] = useState<boolean>(() => {
    try {
      return window.localStorage.getItem(DISMISS_KEY) !== "1";
    } catch {
      return true;
    }
  });
  const [refreshAttempts, setRefreshAttempts] = useState<number>(() => {
    try {
      const v = Number(window.sessionStorage.getItem(ATTEMPTS_KEY) ?? "0");
      return Number.isFinite(v) ? v : 0;
    } catch {
      return 0;
    }
  });

  // 1) 拦截 F5 / Ctrl+R / Ctrl+Shift+R 等刷新快捷键
  useEffect(() => {
    const onKey = (e: KeyboardEvent): void => {
      const k = e.key;
      const meta = e.ctrlKey || e.metaKey;
      if (k === "F5" || (meta && (k === "r" || k === "R"))) {
        e.preventDefault();
        e.stopPropagation();
        setRefreshAttempts((v) => {
          const n = v + 1;
          try {
            window.sessionStorage.setItem(ATTEMPTS_KEY, String(n));
          } catch {
            /* ignore */
          }
          return n;
        });
      }
    };
    window.addEventListener("keydown", onKey, { capture: true });
    return () => window.removeEventListener("keydown", onKey, { capture: true });
  }, []);

  // 2) beforeunload：仅浏览器原生离开（刷新/关闭/跳其他域名）时弹窗，
  //    React Router SPA 内部导航不会触发此事件，因此不会误弹。
  useEffect(() => {
    const onBefore = (e: BeforeUnloadEvent): void => {
      e.preventDefault();
      // 标准：必须同时写入 returnValue，Chrome/Safari 才会弹系统确认
      e.returnValue = "Box Hub 有正在执行的任务，离开页面会中断进度与上传。";
    };
    window.addEventListener("beforeunload", onBefore);
    return () => window.removeEventListener("beforeunload", onBefore);
  }, []);

  // （不再占栈、不再 60s 重弹、不再 visibilitychange 强弹，避免干扰正常导航）

  if (!showBanner) return <></>;

  const dismiss = (): void => {
    setShowBanner(false);
    try {
      window.localStorage.setItem(DISMISS_KEY, "1");
    } catch {
      /* ignore */
    }
  };

  return (
    <div
      role="alert"
      aria-live="polite"
      className="fixed left-0 right-0 top-0 z-[9999] mx-auto max-w-full px-3 pt-2"
    >
      <div className="mx-auto flex max-w-5xl items-start gap-3 rounded-xl border border-amber-400/40 bg-gradient-to-r from-amber-50/95 to-orange-50/95 px-3.5 py-2 shadow-[0_8px_30px_rgba(251,191,36,0.15)] backdrop-blur dark:from-amber-500/15 dark:to-orange-500/10 dark:border-amber-500/40 dark:bg-amber-500/10">
        <div className="mt-0.5 shrink-0">
          <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-amber-500/20 text-amber-600 dark:text-amber-300">
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              strokeWidth={2.2}
              strokeLinecap="round"
              strokeLinejoin="round"
              className="h-3.5 w-3.5"
            >
              <path d="M10.29 3.86 1.82 18a2 2 0 0 0 1.71 3h16.94a2 2 0 0 0 1.71-3L13.71 3.86a2 2 0 0 0-3.42 0z" />
              <line x1="12" y1="9" x2="12" y2="13" />
              <line x1="12" y1="17" x2="12.01" y2="17" />
            </svg>
          </span>
        </div>

        <div className="min-w-0 flex-1 text-[12.5px] leading-5 text-amber-900 dark:text-amber-100">
          <div className="font-semibold">
            请勿手动刷新页面（F5 / Ctrl+R），也不要关闭或跳转标签页
          </div>
          <p className="mt-0.5 text-amber-800/90 dark:text-amber-200/90">
            手动刷新会中断正在运行的任务、清空页面临时状态（任务队列 / SSE 进度 / 上传缓存）。如需重启，请通过页面内的「重新提交」或「立即刷新」按钮。
            {refreshAttempts > 0 && (
              <span className="ml-2 inline-flex items-center rounded-md bg-amber-500/20 px-1.5 py-[1px] font-semibold text-amber-700 dark:text-amber-200">
                已拦截 {refreshAttempts} 次
              </span>
            )}
          </p>
        </div>

        <div className="shrink-0 flex items-center gap-1.5 self-center">
          <button
            type="button"
            onClick={dismiss}
            className="rounded-md border border-amber-400/30 bg-white/70 px-2.5 py-1 text-[11px] font-medium text-amber-800 transition hover:bg-white dark:bg-white/5 dark:text-amber-200 dark:border-amber-500/30 dark:hover:bg-white/10"
          >
            知道了
          </button>
        </div>
      </div>
    </div>
  );
}

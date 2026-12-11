import { useCallback, useEffect, useState } from "react";

/**
 * 工具偏好：收藏 + 最近使用。
 * 全部存 localStorage，跨组件通过自定义事件同步，不依赖后端。
 */
export interface ToolRef {
  id: string;
  title: string;
  category: string;
}

const FAV_KEY = "boxhub.favorite-tools";
const RECENT_KEY = "boxhub.recent-tools";
const MAX_RECENT = 12;
export const TOOL_PREFS_EVENT = "boxhub-tool-prefs-changed";

function readList(key: string): ToolRef[] {
  try {
    const raw = window.localStorage.getItem(key);
    if (!raw) return [];
    const parsed = JSON.parse(raw) as unknown;
    if (!Array.isArray(parsed)) return [];
    return parsed
      .filter((v): v is ToolRef => {
        const o = v as Partial<ToolRef> | null;
        return !!o && typeof o.id === "string" && typeof o.title === "string" && typeof o.category === "string";
      })
      .slice(0, 50);
  } catch {
    return [];
  }
}

function writeList(key: string, list: ToolRef[]): void {
  try {
    window.localStorage.setItem(key, JSON.stringify(list));
  } catch {
    /* ignore */
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(TOOL_PREFS_EVENT));
  }
}

export function useToolPrefs() {
  const [favorites, setFavorites] = useState<ToolRef[]>(() => readList(FAV_KEY));
  const [recent, setRecent] = useState<ToolRef[]>(() => readList(RECENT_KEY));

  useEffect(() => {
    const sync = (): void => {
      setFavorites(readList(FAV_KEY));
      setRecent(readList(RECENT_KEY));
    };
    window.addEventListener(TOOL_PREFS_EVENT, sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener(TOOL_PREFS_EVENT, sync);
      window.removeEventListener("storage", sync);
    };
  }, []);

  const isFavorite = useCallback(
    (id: string): boolean => favorites.some((f) => f.id === id),
    [favorites]
  );

  const toggleFavorite = useCallback((tool: ToolRef): void => {
    const list = readList(FAV_KEY);
    const exists = list.some((f) => f.id === tool.id);
    const next = exists
      ? list.filter((f) => f.id !== tool.id)
      : [{ id: tool.id, title: tool.title, category: tool.category }, ...list];
    writeList(FAV_KEY, next);
    setFavorites(next);
  }, []);

  const recordRecent = useCallback((tool: ToolRef): void => {
    const list = readList(RECENT_KEY);
    const next = [
      { id: tool.id, title: tool.title, category: tool.category },
      ...list.filter((r) => r.id !== tool.id),
    ].slice(0, MAX_RECENT);
    writeList(RECENT_KEY, next);
    setRecent(next);
  }, []);

  const clearRecent = useCallback((): void => {
    writeList(RECENT_KEY, []);
    setRecent([]);
  }, []);

  return { favorites, recent, isFavorite, toggleFavorite, recordRecent, clearRecent };
}

import { useCallback, useEffect, useState } from "react";

/**
 * 身份标识 hook（任务归属 + 历史保留）
 *
 * 三种模式：
 * 1. 访客模式（默认）：生成随机 UUID，仅存内存，刷新即失效。任务 24h 后过期。
 * 2. 账号模式：注册后使用用户名 + 密码登录，任务保留 7 天。
 * 3. 字符串模式：使用注册时生成的 11 位密钥登录，任务保留 7 天。
 *
 * 注册时后端随机生成 11 位密钥，可用于字符串登录与手动下载保存。
 * 明文密码不会上传到任务记录，服务端只存 PBKDF2 哈希。
 */

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

const HASH_KEY = "boxhub.owner_hash";
const IDENTITY_KEY = "boxhub.identity";
export const IDENTITY_CHANGED_EVENT = "boxhub-identity-changed";

// 模块级缓存：保证多个组件读到同一份身份状态
let _cachedGuestId: string | null = null;
let _cachedIdentity: Identity | null = null;
let _loaded = false;

export type IdentityKind = "guest" | "account" | "token";

export interface Identity {
  kind: IdentityKind;
  /** 显示名：账号名 / 11 位字符串 / 访客标识 */
  display: string;
  /** 任务归属哈希（SHA-256），guest 模式下为随机 UUID */
  hash: string;
  /** 注册时生成的 11 位密钥（用于下载与字符串登录） */
  key?: string;
}

/* ============== 校验规则 ============== */
/** 用户名：英文 4-12 位 */
export const ACCOUNT_NAME_RE = /^[A-Za-z]{4,12}$/;
/** 密码：仅字母数字，禁止特殊字符 */
export const ACCOUNT_PWD_RE = /^[A-Za-z0-9]{4,32}$/;
/** 字符串：固定 11 位字母数字（防脚本/注入） */
export const TOKEN_RE = /^[A-Za-z0-9]{11}$/;

/** 生成随机 UUID（RFC4122 v4 简化版） */
function genUuid(): string {
  if (_cachedGuestId) return _cachedGuestId;
  let id: string;
  if (typeof crypto !== "undefined" && "randomUUID" in crypto) {
    id = crypto.randomUUID();
  } else {
    id = "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
      const r = (Math.random() * 16) | 0;
      const v = c === "x" ? r : (r & 0x3) | 0x8;
      return v.toString(16);
    });
  }
  _cachedGuestId = id;
  return id;
}

/** SHA-256 哈希字符串，返回 64 位十六进制 */
async function sha256(text: string): Promise<string> {
  const data = new TextEncoder().encode(text);
  const buf = await crypto.subtle.digest("SHA-256", data);
  return Array.from(new Uint8Array(buf))
    .map((b) => b.toString(16).padStart(2, "0"))
    .join("");
}

function guestIdentity(): Identity {
  return { kind: "guest", display: "访客", hash: genUuid() };
}

/** 从 localStorage + 模块缓存读取当前身份 */
function readIdentity(): Identity {
  if (_loaded && _cachedIdentity) return _cachedIdentity;

  // 1. 优先读完整身份信息
  try {
    const raw = localStorage.getItem(IDENTITY_KEY);
    if (raw) {
      const parsed = JSON.parse(raw) as Partial<Identity>;
      if (parsed.kind && parsed.display && parsed.hash) {
        _cachedIdentity = {
          kind: parsed.kind as IdentityKind,
          display: String(parsed.display),
          hash: String(parsed.hash),
          key: parsed.key ? String(parsed.key) : undefined,
        };
        _loaded = true;
        return _cachedIdentity;
      }
    }
  } catch {
    /* ignore */
  }

  // 2. 兼容旧版本：只有 owner_hash
  try {
    const legacyHash = localStorage.getItem(HASH_KEY);
    if (legacyHash) {
      _cachedIdentity = {
        kind: "token",
        display: "历史身份",
        hash: legacyHash,
      };
      _loaded = true;
      return _cachedIdentity;
    }
  } catch {
    /* ignore */
  }

  _cachedIdentity = guestIdentity();
  _loaded = true;
  return _cachedIdentity;
}

/** 持久化身份并广播变更 */
function saveIdentity(next: Identity | null): void {
  _cachedIdentity = next ?? guestIdentity();
  _loaded = true;
  try {
    if (next) {
      localStorage.setItem(IDENTITY_KEY, JSON.stringify(next));
      localStorage.setItem(HASH_KEY, next.hash);
    } else {
      localStorage.removeItem(IDENTITY_KEY);
      localStorage.removeItem(HASH_KEY);
    }
  } catch {
    /* ignore */
  }
  if (typeof window !== "undefined") {
    window.dispatchEvent(new CustomEvent(IDENTITY_CHANGED_EVENT));
  }
}

/** 统一解析后端错误信息 */
async function readError(res: Response, fallback: string): Promise<string> {
  try {
    const j = (await res.json()) as { detail?: unknown };
    if (typeof j.detail === "string") return j.detail;
  } catch {
    /* ignore */
  }
  return fallback;
}

interface AuthPayload {
  username: string;
  key: string;
  owner_hash: string;
}

async function postJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) {
    throw new Error(await readError(res, `请求失败（HTTP ${res.status}）`));
  }
  return (await res.json()) as T;
}

export function useOwnerHash() {
  const [identity, setIdentityState] = useState<Identity>(() => readIdentity());

  // 跨组件同步：右侧面板登录后，任务中心能立即刷新
  useEffect(() => {
    const onChange = (): void => setIdentityState(readIdentity());
    window.addEventListener(IDENTITY_CHANGED_EVENT, onChange);
    return () => window.removeEventListener(IDENTITY_CHANGED_EVENT, onChange);
  }, []);

  const ownerHash: string = identity.hash;
  const mode: "guest" | "identified" = identity.kind === "guest" ? "guest" : "identified";

  /** 注册账号，成功后保存身份并返回生成的密钥 */
  const register = useCallback(
    async (username: string, password: string): Promise<AuthPayload> => {
      const u = username.trim();
      if (!ACCOUNT_NAME_RE.test(u)) {
        throw new Error("用户名需为 4-12 位英文");
      }
      if (!ACCOUNT_PWD_RE.test(password)) {
        throw new Error("密码只能包含字母和数字（4-32 位，禁止特殊字符）");
      }
      const data = await postJson<AuthPayload>(`${API}/api/auth/register`, { username: u, password });
      saveIdentity({ kind: "account", display: data.username, hash: data.owner_hash, key: data.key });
      return data;
    },
    []
  );

  /** 账号登录：用户名 + 密码 */
  const signInAccount = useCallback(
    async (username: string, password: string): Promise<void> => {
      const u = username.trim();
      if (!ACCOUNT_NAME_RE.test(u)) {
        throw new Error("用户名需为 4-12 位英文");
      }
      if (!ACCOUNT_PWD_RE.test(password)) {
        throw new Error("密码只能包含字母和数字（禁止特殊字符）");
      }
      const data = await postJson<AuthPayload>(`${API}/api/auth/account-login`, { username: u, password });
      saveIdentity({ kind: "account", display: data.username, hash: data.owner_hash, key: data.key });
    },
    []
  );

  /** 字符串登录：注册时生成的 11 位密钥 */
  const signInToken = useCallback(async (token: string): Promise<void> => {
    const tk = token.trim();
    if (!TOKEN_RE.test(tk)) {
      throw new Error("字符串需为 11 位字母或数字");
    }
    const data = await postJson<AuthPayload>(`${API}/api/auth/key-login`, { key: tk });
    saveIdentity({ kind: "token", display: data.key, hash: data.owner_hash, key: data.key });
  }, []);

  /** 退出登录，回到访客模式 */
  const signOut = useCallback((): void => {
    saveIdentity(null);
  }, []);

  /** 兼容旧 API：任意字符串设置身份（本地哈希，不校验注册表） */
  const setIdentity = useCallback(async (raw: string): Promise<void> => {
    const trimmed = raw.trim();
    if (!trimmed) return;
    const hash = await sha256(`boxhub:${trimmed}`);
    saveIdentity({ kind: "token", display: trimmed, hash });
  }, []);

  /** 兼容旧 API：清除身份 */
  const clearIdentity = signOut;

  return {
    identity,
    ownerHash,
    mode,
    register,
    signInAccount,
    signInToken,
    signOut,
    setIdentity,
    clearIdentity,
  };
}

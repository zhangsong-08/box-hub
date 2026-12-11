import { useEffect, useState } from "react";
import { useI18n } from "@/hooks/useI18n";

const API = import.meta.env.VITE_API_BASE ?? (typeof window !== "undefined" ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}` : "");

type UserRow = {
  username: string;
  role: string;
  created_at: string | null;
  last_login: string | null;
  status: string;
};

export default function UsersPage() {
  const { t } = useI18n();
  const [users, setUsers] = useState<UserRow[]>([]);
  const [authMode, setAuthMode] = useState<string>("none");
  const [oldPwd, setOldPwd] = useState("");
  const [newPwd, setNewPwd] = useState("");
  const [confirmPwd, setConfirmPwd] = useState("");
  const [tip, setTip] = useState("");
  const [tipOk, setTipOk] = useState(false);
  const [loading, setLoading] = useState(false);

  const load = async () => {
    try {
      const r = await fetch(`${API}/api/system/users`);
      const j = await r.json();
      setUsers(j.items ?? []);
      setAuthMode(j.auth_mode ?? "none");
    } catch (e) {
      console.error(e);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const changePwd = async () => {
    setTip("");
    setTipOk(false);
    if (newPwd.length < 4) {
      setTip(t("users.pwdTooShort"));
      return;
    }
    if (newPwd !== confirmPwd) {
      setTip(t("users.pwdMismatch"));
      return;
    }
    setLoading(true);
    try {
      const r = await fetch(`${API}/api/system/users/admin/password`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          old_password: oldPwd,
          new_password: newPwd,
        }),
      });
      const j = await r.json();
      if (j.ok) {
        setTipOk(true);
        setTip(t("users.pwdChanged"));
        setOldPwd("");
        setNewPwd("");
        setConfirmPwd("");
      } else {
        setTip(j.detail ?? t("users.changeFailed"));
      }
    } catch {
      setTip(t("users.changeFailed"));
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="p-6 space-y-6 text-slate-100">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{t("users.title")}</h1>
        <p className="text-sm text-slate-400 mt-1">
          {t("users.subtitle")}{" "}
          <code className="font-mono text-indigo-300">admin</code>，{t("users.subtitleMore")}
        </p>
      </div>

      {/* 模式提示 */}
      <div className="rounded-xl bg-indigo-500/10 border border-indigo-500/30 p-4 text-sm">
        <div className="flex items-start gap-3">
          <div className="text-indigo-300 font-semibold mt-0.5">{t("users.authMode")}</div>
          <div className="flex-1">
            <div className="inline-flex items-center gap-2">
              <code className="font-mono px-2 py-0.5 rounded-md bg-white/5 border border-white/10 text-indigo-200">
                BOX_HUB_AUTH = {authMode}
              </code>
              <span className="text-slate-400 text-xs">
                {authMode === "none"
                  ? t("users.authNoneHint")
                  : t("users.authLocalHint")}
              </span>
            </div>
          </div>
        </div>
      </div>

      {/* 用户表 */}
      <div className="rounded-xl bg-white/[0.03] border border-white/10 overflow-hidden">
        <table className="w-full text-sm">
          <thead className="bg-white/[0.03] text-slate-400 text-xs uppercase tracking-wider">
            <tr>
              <th className="text-left px-4 py-3 font-medium">{t("users.col.username")}</th>
              <th className="text-left px-4 py-3 font-medium">{t("users.col.role")}</th>
              <th className="text-left px-4 py-3 font-medium">{t("users.col.status")}</th>
              <th className="text-left px-4 py-3 font-medium">{t("users.col.createdAt")}</th>
              <th className="text-left px-4 py-3 font-medium">{t("users.col.lastLogin")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-white/[0.06]">
            {users.map((u) => (
              <tr key={u.username}>
                <td className="px-4 py-3 font-medium">{u.username}</td>
                <td className="px-4 py-3">
                  <span className="inline-flex px-2 py-0.5 rounded-md text-xs border bg-indigo-500/15 text-indigo-300 border-indigo-500/30">
                    {u.role}
                  </span>
                </td>
                <td className="px-4 py-3">
                  <span className="inline-flex items-center gap-1.5">
                    <span className="w-2 h-2 rounded-full bg-emerald-400" />
                    <span className="text-slate-300 text-xs">{u.status}</span>
                  </span>
                </td>
                <td className="px-4 py-3 text-slate-400 text-xs">{u.created_at ?? "—"}</td>
                <td className="px-4 py-3 text-slate-400 text-xs">{u.last_login ?? "—"}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      {/* 修改密码 */}
      <div className="rounded-xl bg-white/[0.03] border border-white/10 p-5 max-w-2xl">
        <div className="flex items-center justify-between mb-4">
          <div>
            <div className="font-semibold">{t("users.changePwd")}</div>
            <div className="text-xs text-slate-400 mt-1">
              {authMode === "local" ? t("users.changePwdLocal") : t("users.changePwdNone")}
            </div>
          </div>
        </div>
        {tip && (
          <div
            className={`rounded-lg border px-3 py-2 text-sm mb-4 ${
              tipOk
                ? "bg-emerald-500/10 border-emerald-500/30 text-emerald-200"
                : "bg-rose-500/10 border-rose-500/30 text-rose-200"
            }`}
          >
            {tip}
          </div>
        )}
        <div className="space-y-3">
          {authMode === "local" && (
            <div>
              <label className="block text-xs text-slate-400 mb-1">{t("users.oldPwd")}</label>
              <input
                type="password"
                value={oldPwd}
                onChange={(e) => setOldPwd(e.target.value)}
                className="w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 outline-none focus:border-indigo-400/60 text-sm"
              />
            </div>
          )}
          <div>
            <label className="block text-xs text-slate-400 mb-1">{t("users.newPwd")}</label>
            <input
              type="password"
              value={newPwd}
              onChange={(e) => setNewPwd(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 outline-none focus:border-indigo-400/60 text-sm"
            />
          </div>
          <div>
            <label className="block text-xs text-slate-400 mb-1">{t("users.confirmPwd")}</label>
            <input
              type="password"
              value={confirmPwd}
              onChange={(e) => setConfirmPwd(e.target.value)}
              className="w-full px-3 py-2 rounded-lg bg-white/5 border border-white/10 outline-none focus:border-indigo-400/60 text-sm"
            />
          </div>
          <div className="pt-2">
            <button
              onClick={changePwd}
              disabled={loading}
              className="px-5 py-2 rounded-lg bg-indigo-500 hover:bg-indigo-400 disabled:opacity-50 text-white text-sm font-medium shadow-sm shadow-indigo-500/20 transition"
            >
              {loading ? t("common.submitting") : t("users.submitChange")}
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}

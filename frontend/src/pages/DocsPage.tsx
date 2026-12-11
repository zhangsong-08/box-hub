import { useState } from "react";
import { useI18n } from "@/hooks/useI18n";

/* 动态 Base URL：优先读环境变量，否则用当前主机名 + 8000（适配局域网访问） */
const API_BASE =
  import.meta.env.VITE_API_BASE ??
  (typeof window !== "undefined"
    ? `${window.location.protocol}//${window.location.hostname}:${window.__BACKEND_PORT__ ?? 8765}`
    : "${API_BASE}");

/* ===================== 接口定义数据 ===================== */

interface Endpoint {
  method: "GET" | "POST" | "PUT" | "DELETE";
  path: string;
  title: string;
  desc: string;
  params?: { name: string; type: string; required: boolean; desc: string }[];
  body?: string;
  response?: string;
  curl?: string;
}

interface Section {
  id: string;
  title: string;
  endpoints: Endpoint[];
}

const SECTIONS: Section[] = [
  {
    id: "health",
    title: "健康检查 / Health",
    endpoints: [
      {
        method: "GET",
        path: "/api/ping",
        title: "健康检查",
        desc: "检查 API 服务是否在线。无需鉴权。",
        response: `{ "pong": true }`,
        curl: `curl ${API_BASE}/api/ping`,
      },
    ],
  },
  {
    id: "auth",
    title: "认证 / Auth",
    endpoints: [
      {
        method: "POST",
        path: "/api/auth/login",
        title: "登录",
        desc: "管理员登录。BOX_HUB_AUTH=none 时任意用户名均可登录；local 时需校验 admin 密码。成功后设置 HttpOnly Cookie bh_session。",
        body: `表单字段 (application/x-www-form-urlencoded):
  username: string  (admin)
  password: string`,
        response: `{
  "username": "admin",
  "role": "admin",
  "auth_mode": "none" | "local"
}`,
        curl: `curl -X POST ${API_BASE}/api/auth/login \\
  -d "username=admin&password=admin"`,
      },
      {
        method: "POST",
        path: "/api/auth/logout",
        title: "登出",
        desc: "清除会话 Cookie。",
        response: `{ "ok": true }`,
        curl: `curl -X POST ${API_BASE}/api/auth/logout`,
      },
      {
        method: "GET",
        path: "/api/auth/me",
        title: "当前用户",
        desc: "返回当前登录用户信息。AUTH=none 时即使无 session 也返回 admin 身份。",
        response: `{
  "username": "admin",
  "role": "admin",
  "auth_mode": "none"
}`,
        curl: `curl ${API_BASE}/api/auth/me`,
      },
    ],
  },
  {
    id: "system",
    title: "系统 / System",
    endpoints: [
      {
        method: "GET",
        path: "/api/system/stats",
        title: "系统资源统计",
        desc: "返回 CPU / 内存 / 磁盘使用情况，用于侧栏状态卡。",
        response: `{
  "service_status": "running",
  "disk_total": 512110190592,
  "disk_used": 123456789012,
  "disk_free": 388653401580,
  "memory_total": 17179869184,
  "memory_used": 8589934592,
  "memory_percent": 50.0,
  "cpu_percent": 12.5,
  "load_1min": 1.2
}`,
        curl: `curl ${API_BASE}/api/system/stats`,
      },
      {
        method: "GET",
        path: "/api/system/info",
        title: "详细系统信息",
        desc: "返回 OS、主机、CPU、内存、磁盘分区、运行时、引擎等完整信息。",
        curl: `curl ${API_BASE}/api/system/info`,
      },
      {
        method: "GET",
        path: "/api/system/overview",
        title: "管理台概览",
        desc: "任务计数（按状态）+ 日志计数（按级别）。",
        response: `{
  "tasks": { "total": 42, "by_status": { "pending": 0, "running": 1, "success": 40, "failed": 1, "cancelled": 0 } },
  "logs": { "total": 120, "by_level": { "INFO": 100, "WARN": 15, "ERROR": 5 } }
}`,
        curl: `curl ${API_BASE}/api/system/overview`,
      },
      {
        method: "GET",
        path: "/api/system/settings",
        title: "读取设置",
        desc: "列出全部允许的设置键值（含 DB 值或默认值）。",
        curl: `curl ${API_BASE}/api/system/settings`,
      },
      {
        method: "PUT",
        path: "/api/system/settings",
        title: "更新设置",
        desc: "批量写入设置。仅白名单内的 key 会被接受。",
        body: `{
  "items": {
    "MAX_UPLOAD_BYTES": 2147483648,
    "APP_MOTD": "欢迎使用 Box Hub"
  }
}`,
        response: `{ "applied": ["MAX_UPLOAD_BYTES", "APP_MOTD"] }`,
        curl: `curl -X PUT ${API_BASE}/api/system/settings \\
  -H "Content-Type: application/json" \\
  -d '{"items":{"MAX_UPLOAD_BYTES":2147483648}}'`,
      },
      {
        method: "GET",
        path: "/api/system/logs",
        title: "查询日志",
        desc: "分页查询应用日志，可按级别和关键词过滤。",
        params: [
          { name: "level", type: "string", required: false, desc: "INFO / WARN / ERROR" },
          { name: "keyword", type: "string", required: false, desc: "消息内容模糊匹配" },
          { name: "page", type: "int", required: false, desc: "页码，默认 1" },
          { name: "per_page", type: "int", required: false, desc: "每页条数 1-500，默认 50" },
        ],
        response: `{
  "items": [{ "id": 1, "level": "INFO", "message": "...", "created_at": "2026-10-01T00:00:00" }],
  "total": 120, "page": 1, "pages": 3
}`,
        curl: `curl "${API_BASE}/api/system/logs?level=ERROR&page=1&per_page=20"`,
      },
      {
        method: "DELETE",
        path: "/api/system/logs",
        title: "清空日志",
        desc: "删除全部应用日志。",
        curl: `curl -X DELETE ${API_BASE}/api/system/logs`,
      },
      {
        method: "GET",
        path: "/api/system/users",
        title: "用户列表",
        desc: "单用户 admin 清单（MVP）。",
        curl: `curl ${API_BASE}/api/system/users`,
      },
      {
        method: "PUT",
        path: "/api/system/users/admin/password",
        title: "修改管理员密码",
        desc: "AUTH=local 时需校验旧密码。",
        body: `{
  "old_password": "admin",
  "new_password": "new_password"
}`,
        response: `{ "ok": true }`,
        curl: `curl -X PUT ${API_BASE}/api/system/users/admin/password \\
  -H "Content-Type: application/json" \\
  -d '{"old_password":"admin","new_password":"newpass"}'`,
      },
    ],
  },
  {
    id: "tools",
    title: "工具 / Tools",
    endpoints: [
      {
        method: "GET",
        path: "/api/tools",
        title: "工具列表",
        desc: "返回所有已注册工具的元信息。",
        curl: `curl ${API_BASE}/api/tools`,
      },
      {
        method: "GET",
        path: "/api/tools/capabilities",
        title: "能力清单",
        desc: "返回引擎可用性 + 已注册工具列表。前端启动时调用。",
        response: `{
  "engines": {
    "ffmpeg": { "available": true, "reason": null },
    "libreoffice": { "available": false, "reason": "未找到" }
  },
  "tools": [
    { "id": "pdf_merge", "category": "pdf", "title": "PDF 合并", "is_real": true, "engine_required": null }
  ]
}`,
        curl: `curl ${API_BASE}/api/tools/capabilities`,
      },
      {
        method: "GET",
        path: "/api/tools/{handler_id}",
        title: "工具详情",
        desc: "返回单个工具元信息 + enabled 状态（检查引擎依赖）。",
        params: [
          { name: "handler_id", type: "string", required: true, desc: "工具 ID，如 pdf_merge" },
        ],
        curl: `curl ${API_BASE}/api/tools/pdf_merge`,
      },
    ],
  },
  {
    id: "tasks",
    title: "任务 / Tasks",
    endpoints: [
      {
        method: "POST",
        path: "/api/tasks",
        title: "创建任务",
        desc: "创建并入队一个工具任务。",
        body: `{
  "task_type": "pdf_merge",
  "params": { "file_ids": ["upload_id_1", "upload_id_2"] }
}`,
        response: `{ "id": "550e8400-e29b-41d4-a716-446655440000" }`,
        curl: `curl -X POST ${API_BASE}/api/tasks \\
  -H "Content-Type: application/json" \\
  -d '{"task_type":"pdf_merge","params":{"file_ids":["abc123"]}}'`,
      },
      {
        method: "GET",
        path: "/api/tasks",
        title: "任务列表",
        desc: "分页列出任务，可按状态和类型过滤。",
        params: [
          { name: "status", type: "string", required: false, desc: "pending/running/success/failed/cancelled" },
          { name: "type", type: "string", required: false, desc: "任务类型，如 pdf_merge" },
          { name: "page", type: "int", required: false, desc: "默认 1" },
          { name: "per_page", type: "int", required: false, desc: "1-200，默认 20" },
        ],
        curl: `curl "${API_BASE}/api/tasks?status=success&page=1&per_page=10"`,
      },
      {
        method: "GET",
        path: "/api/tasks/stream",
        title: "SSE 任务事件流",
        desc: "Server-Sent Events 实时推送任务状态变更。事件类型：created / started / progress / finished / failed / cancelled。每 15 秒发送心跳。",
        curl: `curl -N ${API_BASE}/api/tasks/stream`,
      },
      {
        method: "GET",
        path: "/api/tasks/{id}",
        title: "任务详情",
        desc: "获取单个任务的完整信息。",
        params: [
          { name: "id", type: "uuid", required: true, desc: "任务 UUID" },
        ],
        curl: `curl ${API_BASE}/api/tasks/550e8400-e29b-41d4-a716-446655440000`,
      },
      {
        method: "DELETE",
        path: "/api/tasks/{id}",
        title: "取消任务",
        desc: "取消任务。运行中的任务会尝试 asyncio cancel。",
        curl: `curl -X DELETE ${API_BASE}/api/tasks/{id}`,
      },
      {
        method: "POST",
        path: "/api/tasks/{id}/retry",
        title: "重试任务",
        desc: "重置任务为 pending 重新入队，返回原 id。",
        curl: `curl -X POST ${API_BASE}/api/tasks/{id}/retry`,
      },
      {
        method: "GET",
        path: "/api/tasks/{id}/result/stream",
        title: "下载任务结果",
        desc: "流式下载任务结果文件。需携带有效 download_token（一次性）。",
        params: [
          { name: "id", type: "uuid", required: true, desc: "任务 UUID" },
        ],
        curl: `curl -O "${API_BASE}/api/tasks/{id}/result/stream"`,
      },
      {
        method: "GET",
        path: "/api/downloads/{token}",
        title: "通过 Token 下载",
        desc: "通过一次性下载 token 获取文件（输出或上传文件）。",
        params: [
          { name: "token", type: "string", required: true, desc: "一次性下载令牌" },
        ],
        curl: `curl -O "${API_BASE}/api/downloads/{token}"`,
      },
    ],
  },
  {
    id: "files",
    title: "文件 / Files",
    endpoints: [
      {
        method: "POST",
        path: "/api/uploads",
        title: "上传文件",
        desc: "multipart/form-data 上传。8K 分块写入，安全检查（basename 收敛、路径穿越、可执行扩展名黑名单）。默认上限 1GB。",
        body: `multipart/form-data:
  file: <binary>   (必填)
  note: string     (可选)`,
        response: `{
  "id": "5f9a3c...",
  "originalName": "document.pdf",
  "size": 102400,
  "savedPath": "5f9a3c.../document.pdf"
}`,
        curl: `curl -X POST ${API_BASE}/api/uploads \\
  -F "file=@/path/to/document.pdf"`,
      },
      {
        method: "GET",
        path: "/api/uploads/{id}",
        title: "上传元数据",
        desc: "查询上传文件的元数据（不返回文件内容）。",
        params: [
          { name: "id", type: "string", required: true, desc: "上传 ID" },
        ],
        curl: `curl ${API_BASE}/api/uploads/{id}`,
      },
    ],
  },
];

const METHOD_COLORS: Record<string, string> = {
  GET: "bg-emerald-500/15 text-emerald-400 border-emerald-500/30",
  POST: "bg-blue-500/15 text-blue-400 border-blue-500/30",
  PUT: "bg-amber-500/15 text-amber-400 border-amber-500/30",
  DELETE: "bg-rose-500/15 text-rose-400 border-rose-500/30",
};

/* ===================== 组件 ===================== */

function MethodBadge({ method }: { method: string }): JSX.Element {
  return (
    <span
      className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[11px] font-bold font-mono ${METHOD_COLORS[method] ?? ""}`}
    >
      {method}
    </span>
  );
}

function EndpointCard({ ep }: { ep: Endpoint }): JSX.Element {
  const [expanded, setExpanded] = useState(false);
  return (
    <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] overflow-hidden">
      <button
        type="button"
        onClick={() => setExpanded((v) => !v)}
        className="w-full flex items-center gap-3 px-4 py-3 text-left hover:bg-[var(--surface-muted)] transition"
      >
        <MethodBadge method={ep.method} />
        <code className="text-sm font-mono text-[var(--text)] truncate flex-1">{ep.path}</code>
        <span className="text-sm text-[var(--text-muted)] hidden md:block">{ep.title}</span>
        <svg
          className={`h-4 w-4 shrink-0 text-[var(--text-muted)] transition-transform ${expanded ? "rotate-180" : ""}`}
          viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2}
        >
          <polyline points="6 9 12 15 18 9" />
        </svg>
      </button>

      {expanded && (
        <div className="border-t border-[var(--card-border)] p-4 space-y-4">
          <p className="text-sm text-[var(--text-muted)] leading-relaxed">{ep.desc}</p>

          {ep.params && ep.params.length > 0 && (
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-2">参数</div>
              <div className="overflow-x-auto">
                <table className="w-full text-sm">
                  <thead>
                    <tr className="text-left text-[var(--text-muted)] border-b border-[var(--card-border)]">
                      <th className="py-2 pr-4 font-medium">名称</th>
                      <th className="py-2 pr-4 font-medium">类型</th>
                      <th className="py-2 pr-4 font-medium">必填</th>
                      <th className="py-2 font-medium">说明</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ep.params.map((p) => (
                      <tr key={p.name} className="border-b border-[var(--card-border)]/50">
                        <td className="py-2 pr-4 font-mono text-[var(--text)]">{p.name}</td>
                        <td className="py-2 pr-4 text-[var(--text-muted)]">{p.type}</td>
                        <td className="py-2 pr-4">
                          {p.required ? (
                            <span className="text-rose-400">是</span>
                          ) : (
                            <span className="text-slate-500">否</span>
                          )}
                        </td>
                        <td className="py-2 text-[var(--text-muted)]">{p.desc}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {ep.body && (
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-2">请求体</div>
              <pre className="rounded-lg bg-[var(--surface-muted)] p-3 text-xs font-mono overflow-x-auto text-[var(--text)] whitespace-pre-wrap">
{ep.body}
              </pre>
            </div>
          )}

          {ep.response && (
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-2">响应示例</div>
              <pre className="rounded-lg bg-[var(--surface-muted)] p-3 text-xs font-mono overflow-x-auto text-[var(--text)] whitespace-pre-wrap">
{ep.response}
              </pre>
            </div>
          )}

          {ep.curl && (
            <div>
              <div className="text-xs font-semibold uppercase tracking-wider text-[var(--text-muted)] mb-2">cURL 示例</div>
              <pre className="rounded-lg bg-[var(--surface-muted)] p-3 text-xs font-mono overflow-x-auto text-[var(--text)] whitespace-pre-wrap">
{ep.curl}
              </pre>
            </div>
          )}
        </div>
      )}
    </div>
  );
}

export default function DocsPage(): JSX.Element {
  const { lang } = useI18n();
  const isEn = lang === "en-US";

  return (
    <div className="p-4 md:p-6 lg:p-8">
      <div className="mx-auto max-w-5xl">
        {/* 标题区 */}
        <div className="mb-6">
          <h1 className="text-2xl md:text-3xl font-bold text-[var(--text)]">
            {isEn ? "API Documentation" : "API 文档"}
          </h1>
          <p className="mt-2 text-sm text-[var(--text-muted)]">
            {isEn
              ? `Box Hub RESTful API reference. Base URL: ${API_BASE}`
              : `Box Hub RESTful API 接口文档。基础地址：${API_BASE}`}
          </p>
        </div>

        {/* 概览信息卡 */}
        <div className="mb-8 grid grid-cols-1 md:grid-cols-2 gap-4">
          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
            <h2 className="text-sm font-semibold text-[var(--text)] mb-2">
              {isEn ? "Base URL" : "基础地址"}
            </h2>
            <code className="text-sm text-emerald-400">{API_BASE}</code>
            <p className="mt-2 text-xs text-[var(--text-muted)]">
              {isEn
                ? "All endpoints are prefixed with /api"
                : "所有接口以 /api 为前缀"}
            </p>
          </div>
          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
            <h2 className="text-sm font-semibold text-[var(--text)] mb-2">
              {isEn ? "Authentication" : "鉴权"}
            </h2>
            <p className="text-xs text-[var(--text-muted)] leading-relaxed">
              {isEn
                ? "BOX_HUB_AUTH=none: open access. local: login via /api/auth/login, cookie-based session (bh_session)."
                : "BOX_HUB_AUTH=none：开放访问。local：通过 /api/auth/login 登录，基于 Cookie 会话（bh_session）。"}
            </p>
          </div>
          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
            <h2 className="text-sm font-semibold text-[var(--text)] mb-2">
              {isEn ? "Content Type" : "内容类型"}
            </h2>
            <code className="text-sm text-emerald-400">application/json</code>
            <p className="mt-2 text-xs text-[var(--text-muted)]">
              {isEn
                ? "File upload uses multipart/form-data"
                : "文件上传使用 multipart/form-data"}
            </p>
          </div>
          <div className="rounded-xl border border-[var(--card-border)] bg-[var(--surface)] p-4">
            <h2 className="text-sm font-semibold text-[var(--text)] mb-2">
              {isEn ? "Interactive Docs" : "在线调试"}
            </h2>
            <code className="text-sm text-emerald-400">/docs</code>
            <p className="mt-2 text-xs text-[var(--text-muted)]">
              {isEn
                ? "Swagger UI auto-generated by FastAPI"
                : "FastAPI 自动生成的 Swagger UI"}
            </p>
          </div>
        </div>

        {/* 接口分组 */}
        {SECTIONS.map((section) => (
          <div key={section.id} className="mb-8">
            <h2 className="text-lg font-semibold text-[var(--text)] mb-3 flex items-center gap-2">
              <span className="inline-block h-5 w-1 rounded-full bg-[var(--brand)]" />
              {section.title}
            </h2>
            <div className="space-y-2">
              {section.endpoints.map((ep) => (
                <EndpointCard key={`${ep.method}-${ep.path}`} ep={ep} />
              ))}
            </div>
          </div>
        ))}

        {/* 页脚 */}
        <footer className="mt-8 border-t border-[var(--border)] py-6 text-center text-xs text-[var(--text-muted)]">
          Box Hub · song · 2026 · MIT License · v1.0
        </footer>
      </div>
    </div>
  );
}

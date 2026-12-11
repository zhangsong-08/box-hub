import { defineConfig } from "vite";
import react from "@vitejs/plugin-react";
import path from "node:path";

// https://vitejs.dev/config/
export default defineConfig({
  plugins: [react()],
  resolve: {
    alias: {
      "@": path.resolve(__dirname, "./src"),
    },
  },
  server: {
    port: 5173,
    proxy: {
      "/api": {
        // 必须用 127.0.0.1（IPv4），避免 localhost 解析到 IPv6 [::1] 导致 uvicorn 拒绝连接
        target: "http://127.0.0.1:8000",
        changeOrigin: true,
        ws: false,
        configure: (proxy, _options) => {
          // SSE / 长连接禁用压缩与缓冲，确保事件实时推送
          proxy.on("proxyReq", (proxyReq, _req, _res) => {
            proxyReq.setHeader("Accept-Encoding", "identity");
          });
          proxy.on("proxyRes", (proxyRes, req, res) => {
            if (typeof req.url === "string" && /\/(stream|sse)\b/.test(req.url)) {
              // EventSource 规范强制要求 Content-Type: text/event-stream，
              // Vite/http-proxy 偶尔会丢失该头（导致浏览器 net::ERR_ABORTED），这里强制兜底
              if (proxyRes.headers["content-type"]) {
                res.setHeader("Content-Type", proxyRes.headers["content-type"]);
              } else {
                res.setHeader("Content-Type", "text/event-stream; charset=utf-8");
              }
              res.setHeader("Cache-Control", "no-cache, no-transform");
              res.setHeader("Connection", "keep-alive");
              res.setHeader("X-Accel-Buffering", "no");
              if (typeof res.flushHeaders === "function") res.flushHeaders();
            }
          });
          (proxy as any).on("open", (proxySocket: any) => {
            try { proxySocket.setNoDelay(true); } catch { /* noop */ }
          });
        },
      },
    },
  },
});

FROM node:20-alpine AS builder
LABEL authors="song <box-hub@local>"

WORKDIR /app

RUN corepack enable 2>/dev/null || true

COPY package.json ./
RUN --mount=type=cache,target=/root/.local/share/pnpm,sharing=locked \
    (pnpm install --prefer-offline 2>/dev/null || npm install --no-audit --no-fund)

COPY tsconfig.json tsconfig.node.json vite.config.ts postcss.config.js tailwind.config.js index.html ./
COPY src ./src

RUN (pnpm build 2>/dev/null || npm run build)

# 最小运行镜像：仅保留 dist 目录，默认 serve 静态文件（供 caddy / nginx 挂载）
FROM busybox:1.36-musl AS static
WORKDIR /srv
COPY --from=builder /app/dist ./
CMD ["sh", "-c", "echo 'Box Hub static assets ready at /srv'; sleep infinity"]

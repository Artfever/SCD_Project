# M1 Web UI
# Node 24.22.3
FROM node:24-alpine@sha256:116b800c3754b440ee0aa3ed2f20f5bf3d99a554bfd9adeea09ea8017f6e85f5 AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY index.html tsconfig.json vite.config.ts ./
COPY public/ ./public/
COPY src/ ./src/
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.29-alpine@sha256:0c79d56aee561a1d81c63f00eee5fb5fe29279560cdc55e91425133104c7fbe6
# Base image ships brotli 1.2.0 (CVE-2026-111497). Remove once the pinned base includes the fix.
USER root
RUN apk add --no-cache --upgrade "brotli-libs>=1.2.1-r0"
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist/ /usr/share/nginx/html/
COPY docker/40-runtime-config.sh /docker-entrypoint.d/
# A checkout on Windows may carry CRLF endings and no executable bit
RUN sed -i 's/\r$//' /docker-entrypoint.d/40-runtime-config.sh \
    && chmod 0755 /docker-entrypoint.d/40-runtime-config.sh
USER 101
# Where the browser reaches the gateway: a path behind the ingress, or a full URL
ENV API_URL=/api
EXPOSE 8080

# Multi-stage build for @oyivolt/onsite or @oyivolt/central React Router v7 PWA
ARG NODE_VERSION=26
FROM node:${NODE_VERSION}-alpine AS build

ARG APP_NAME=central
WORKDIR /app
RUN corepack enable

COPY package.json pnpm-lock.yaml pnpm-workspace.yaml ./
COPY packages/shared/package.json ./packages/shared/
COPY apps/onsite/package.json ./apps/onsite/
COPY apps/central/package.json ./apps/central/
RUN pnpm install --frozen-lockfile

COPY packages/shared ./packages/shared
COPY apps/${APP_NAME} ./apps/${APP_NAME}
RUN pnpm --filter @oyivolt/${APP_NAME} build

FROM nginx:1.27-alpine AS runtime

ARG APP_NAME=central
ENV API_UPSTREAM=http://external-service:8080
ENV NGINX_ENVSUBST_FILTER=API_UPSTREAM

COPY nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=build /app/apps/${APP_NAME}/build/client /usr/share/nginx/html

EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1

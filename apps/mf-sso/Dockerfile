# syntax=docker/dockerfile:1.7
# Contexto: apps/mf-sso. Los paquetes compartidos entran por el contexto con nombre `packages`
# (.github/unidades.json, docker-compose.ci.yml):
#   docker build --build-context packages=packages apps/mf-sso
FROM node:22.24.0-slim AS deps
# Misma ruta relativa que en el repositorio, para que `file:../../packages/<paquete>` resuelva.
WORKDIR /repo/apps/mf-sso
COPY --from=packages shell-contract/package.json /repo/packages/shell-contract/
COPY --from=packages shell-contract/src /repo/packages/shell-contract/src
COPY package*.json ./
RUN npm ci

FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/*
COPY . .
CMD ["make", "ci"]

FROM deps AS build
COPY . .
RUN npm run build          # salida en dist/ con nombres con hash (inmutables)

FROM nginxinc/nginx-unprivileged:1.31.7-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /repo/apps/mf-sso/dist /usr/share/nginx/html
USER 101
HEALTHCHECK CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1

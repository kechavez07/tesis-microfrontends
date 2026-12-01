# syntax=docker/dockerfile:1.7
FROM node:22.23.5-slim AS deps
WORKDIR /app
COPY package*.json ./
RUN npm ci

FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/*
COPY . .
CMD ["make", "ci"]

FROM deps AS build
COPY . .
RUN npm run build          # salida en dist/ con nombres con hash (inmutables)

FROM nginxinc/nginx-unprivileged:1.31-alpine AS runtime
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
USER 101
HEALTHCHECK CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1

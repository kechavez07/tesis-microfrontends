# syntax=docker/dockerfile:1.7
FROM node:22.23.5-slim AS deps
WORKDIR /app
COPY package*.json ./
RUN npm ci

FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/*
COPY . .
# Solo aquí se admite DB_PASSWORD en claro (contenedor de pruebas del CI).
ENV NODE_ENV=test
CMD ["make", "ci"]

FROM deps AS build
COPY . .
RUN npm run build && npm prune --omit=dev

FROM node:22.23.5-slim AS runtime
WORKDIR /app
ENV NODE_ENV=production
COPY --from=build /app/node_modules ./node_modules
COPY --from=build /app/dist ./dist
COPY --from=build /app/migrations ./migrations
COPY --from=build /app/schemas ./schemas
USER node
HEALTHCHECK CMD node -e "fetch('http://127.0.0.1:3000/health').then(r=>process.exit(r.ok?0:1)).catch(()=>process.exit(1))"
CMD ["node", "dist/main.js"]

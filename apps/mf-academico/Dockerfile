# syntax=docker/dockerfile:1.7
# Context: apps/mf-academico. Shared packages come in through the named context `packages`
# (.github/unidades.json, docker-compose.ci.yml):
#   docker build --build-context packages=packages apps/mf-academico
FROM node:22.24.0-slim AS deps
# Same relative path as in the repository, so `file:../../packages/<package>` resolves.
WORKDIR /repo/apps/mf-academico
COPY --from=packages shell-contract/package.json /repo/packages/shell-contract/
COPY --from=packages shell-contract/src /repo/packages/shell-contract/src
COPY --from=packages graphql-client/package.json /repo/packages/graphql-client/
COPY --from=packages graphql-client/src /repo/packages/graphql-client/src
COPY package*.json ./
RUN npm ci

FROM deps AS test
RUN apt-get update && apt-get install -y --no-install-recommends make && rm -rf /var/lib/apt/lists/*
COPY . .
CMD ["make", "ci"]

FROM deps AS build
COPY . .
RUN npm run build          # salida en dist/ con nombres con hash (inmutables)

# manifest.json (contracts/manifiesto.md): the single built JS is renamed after its own SHA-384, so the
# name always changes with the content, whatever the compiler called it. Same script in both modules.
FROM node:22.24.0-slim AS manifest
COPY --from=build /repo/apps/mf-academico/dist /dist
COPY <<'EOF' /manifest.mjs
import { createHash } from 'crypto';
import { readdirSync, readFileSync, renameSync, rmSync, writeFileSync } from 'fs';
import { join } from 'path';

const [nombre, dist] = process.argv.slice(2);
const files = readdirSync(dist, { recursive: true });
const scripts = files.filter((file) => file.endsWith('.js'));
if (scripts.length !== 1) {
  throw new Error(`expected exactly one .js in ${dist}, found: ${scripts.join(', ') || 'none'}`);
}
const code = readFileSync(join(dist, scripts[0]));
// What import() loads carries no integrity (R15).
if (/\bimport\s*\(/.test(code.toString())) {
  throw new Error(`dynamic import() is not allowed in ${scripts[0]}`);
}
const digest = createHash('sha384').update(code).digest();
const elemento = `mf-${nombre}`;
const file = `${elemento}.${digest.toString('hex').slice(0, 16)}.js`;
renameSync(join(dist, scripts[0]), join(dist, file));
// Assets only: an HTML page must never answer under /mf/<nombre>/.
for (const page of files.filter((f) => f.endsWith('.html'))) rmSync(join(dist, page));
const manifest = {
  nombre,
  elemento,
  entry: `/mf/${nombre}/${file}`,
  integrity: `sha384-${digest.toString('base64')}`,
};
writeFileSync(join(dist, 'manifest.json'), JSON.stringify(manifest));
EOF
RUN node /manifest.mjs academico /dist

FROM nginxinc/nginx-unprivileged:1.31.7-alpine AS runtime
# The base image ships its own index.html and 50x.html.
USER root
RUN rm -rf /usr/share/nginx/html/*
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=manifest /dist /usr/share/nginx/html
USER 101
HEALTHCHECK CMD wget -qO- http://127.0.0.1:8080/healthz || exit 1

# mf-biblioteca — catálogo, préstamos y reservas

**Stack:** Angular 21+ (standalone, zoneless) + apollo-angular + `HttpInterceptor` funcional. Pruebas con Vitest + jsdom (runner por defecto desde Angular 21), sin navegador.
**Subagente:** `frontend-angular`. **Contratos:** `contracts/shell-api.md`, `contracts/graphql/biblioteca.graphql`.

## Responsabilidad
Catálogo, préstamos, devoluciones y reservas para `ESTUDIANTE`, `DOCENTE` y `BIBLIOTECARIO`.

## Reglas locales
- El interceptor añade `withCredentials: true` y `X-CSRF-Token` (de `window.__shell.getCsrfToken()`); ante 401 emite `session:ended`.
- Ningún token en servicios Angular, `localStorage` ni `sessionStorage`.
- Limpiar la caché de Apollo con `session:ended`.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npx ng serve` y luego `npx ng test` (Vitest en modo watch). En CI: `npx ng test --no-watch`.

Ruta pública: `/biblioteca/`. El proxy quita el prefijo antes de llegar a nginx, así que compila con base `/biblioteca/` (Vite: `base: '/biblioteca/'`; Angular: `--base-href /biblioteca/`). Healthcheck de nginx en `/healthz`.

## Tests obligatorios
El interceptor añade cabecera y credenciales · 401 emite `session:ended` · no hay acceso a `localStorage` para credenciales.

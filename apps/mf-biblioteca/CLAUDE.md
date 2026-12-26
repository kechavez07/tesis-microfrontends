# mf-biblioteca — catálogo, préstamos y reservas

**Stack:** Angular 21+ (standalone, zoneless) + apollo-angular + `HttpInterceptor` funcional. Pruebas con Vitest + jsdom (runner por defecto desde Angular 21), sin navegador.
**Subagente:** `frontend-angular`. **Contratos:** `contracts/shell-api.md`, `contracts/graphql/biblioteca.graphql`.

## Responsabilidad
Catálogo, préstamos, devoluciones y reservas para `ESTUDIANTE` y `DOCENTE`.

## Reglas locales
- El interceptor añade `withCredentials: true` y `X-CSRF-Token` (de `window.__shell.getCsrfToken()`); ante 401 emite `session:ended`.
- Ningún token en servicios Angular, `localStorage` ni `sessionStorage`.
- Limpiar la caché de Apollo con `session:ended`.
- `session:ended` por 401 se publica en `BroadcastChannel('auth')` con `reason: 'expired'`, sin llamar a `logout()`.
- Custom element `<mf-biblioteca>` (Angular Elements, zoneless, Shadow DOM) que lee `window.__shell`; sin CSS global ni `import()`, para que salga un solo JS.
- Prohibido `bypassSecurityTrust*` (lint). Al añadir estilos o capas, comprueba que nada cae en `document.head` ni `document.body` (FE-022).

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI, desde la raíz del repositorio (el `Dockerfile` exige el contexto con nombre `packages`): `docker build --build-context packages=packages --target test -t t apps/mf-biblioteca && docker run --rm t make ci`.

Ciclo TDD rápido (local): `npm ci && npx ng serve` y luego `npx ng test` (Vitest en modo watch). En CI: `npx ng test --no-watch`.

Activos en `/mf/biblioteca/` (Angular Elements, un solo JS con hash, `deployUrl` `/mf/biblioteca/`) y `manifest.json` según `contracts/manifiesto.md`. `/biblioteca` y sus subrutas las sirve el shell; el router usa `APP_BASE_HREF` `/`, rutas desde `/` con prefijo `biblioteca` y comodín `**` vacío. Healthcheck de nginx en `/healthz`.

## Tests obligatorios
El interceptor añade cabecera y credenciales · 401 emite `session:ended` · no hay acceso a `localStorage` para credenciales.

# admin-svc — servicio GraphQL de administración

**Stack:** NestJS + GraphQL (esquema propio, sin federación) + PostgreSQL (`admin-db`).
**Subagente:** `node-backend`. **Contratos:** `contracts/graphql/admin.graphql`, `contracts/token-interno/contrato.md` (`aud=admin-svc`).
**Redes:** `net-app`, `net-data-admin`.

## Responsabilidad
Lógica administrativa. No guarda usuarios en `admin-db`: viven en `auth-svc` (D12, ADR-0020).

Para administrar usuarios y roles (ADR-0020):
1. Pide al `bff` (`POST /internal/token/intercambio`) un token `aud=auth-svc` con `act.sub=admin-svc`, presentando el token recibido.
2. Llama **directamente** a `auth-svc` (`/admin/usuarios*`) con ese token; la petición no pasa por el `bff`.
3. Tras desactivar o cambiar el rol, pide la revocación al `bff` (`POST /internal/sesiones/revocacion`) con el token recibido. Orden fijo: primero `auth-svc`.

Contratos: `contracts/openapi/bff-interno.yaml` y `contracts/openapi/auth-svc.yaml`.

## Reglas locales
- El token interno se valida en un middleware de `/graphql` antes de leer el cuerpo (401); fallo cerrado.
- Toda operación exige rol `ADMIN` (`AdminGuard`); si no, `FORBIDDEN`.
- Los errores GraphQL salen según `contracts/graphql/errores.json` (ADR-0023) y con HTTP 200: el `bff` trata otro estado como servicio caído. Solo los fallos previos a GraphQL usan otro estado (401 por token, 400 por JSON roto).
- `schemas/` es copia de `contracts/graphql/` (la imagen no ve el repositorio); una prueba la mantiene idéntica.
- `BFF_URL` y `AUTH_SVC_URL` son obligatorias para la app; la migración no las usa. `AUTH_SVC_URL` no se quita del compose (#181): el `bff` solo intercambia el token y la llamada a `/admin/usuarios*` es directa (ADR-0020); R6 rige el camino navegador → `/graphql/<módulo>`, no esta llamada interna.
- Solo accede a `admin-db`, con usuario de BD sin privilegios DDL.
- Introspección desactivada en producción.

## Migraciones
node-pg-migrate en `migrations/`. La imagen `runtime` incluye `dist/migrate.js`, que arma la conexión con `DB_*` y ejecuta las migraciones (lo usa `admin-migrate`; sin `npx` en producción).

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npm run start:dev` y luego `npm test -- --watch`.

## Configuración de base de datos
Lee `DB_HOST`, `DB_PORT`, `DB_NAME`, `DB_USER` y la contraseña de `DB_PASSWORD_FILE` (en el CI llegan también `DB_PASSWORD` y `DATABASE_URL`). Lo mismo para la app y para su migración (`<svc>-migrate`). Nunca un valor por defecto.

## Tests obligatorios
Los nueve casos de `contracts/token-interno/contrato.md` · rol distinto de `ADMIN` → `FORBIDDEN`.

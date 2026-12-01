# admin-svc — servicio GraphQL de administración

**Stack:** NestJS + GraphQL (esquema propio, sin federación) + PostgreSQL (`admin-db`).
**Subagente:** `node-backend`. **Contratos:** `contracts/graphql/admin.graphql`, `contracts/token-interno/contrato.md` (`aud=admin-svc`).
**Redes:** `net-app`, `net-data-admin`.

## Responsabilidad
Lógica administrativa. Para cambios de usuarios y roles consume `auth-svc` **a través del `bff`**, nunca directo.

## Reglas locales
- Guard global que valida el token interno según el contrato; fallo cerrado.
- Toda operación exige rol `ADMIN`.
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

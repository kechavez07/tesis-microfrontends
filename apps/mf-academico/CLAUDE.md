# mf-academico — gestión académica

**Stack:** React + Vite + TypeScript + Apollo Client.
**Subagente:** `frontend-react`. **Contratos:** `contracts/shell-api.md`, `contracts/graphql/academico.graphql`.

## Responsabilidad
Cursos, matrículas y calificaciones para `ESTUDIANTE` y `DOCENTE`.

## Reglas locales
- Todas las operaciones por `/graphql/academico` con el cliente del shell. Nunca llamadas directas a `academico-svc`.
- La UI oculta acciones por rol, pero la autorización real es de `academico-svc`.
- Limpiar la caché de Apollo con `session:ended`.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npm run dev` y luego `npm test -- --run`.

Ruta pública: `/academico/`. El proxy quita el prefijo antes de llegar a nginx, así que compila con base `/academico/` (Vite: `base: '/academico/'`; Angular: `--base-href /academico/`). Healthcheck de nginx en `/healthz`.


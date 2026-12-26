# mf-admin — administración

**Stack:** Next.js (App Router) con Multi-Zones bajo `basePath: '/admin'`.
**Subagente:** `frontend-react`. **Contratos:** `contracts/shell-api.md`, `contracts/graphql/admin.graphql`.

## Responsabilidad
Usuarios, roles, estado de cuentas, revocación de sesiones, aprobación de reenrolamiento y revisión de casos de unicidad biométrica.

## Reglas locales
- En el cliente, mismo contrato que React.
- En SSR/Route Handlers, el servidor reenvía la cookie entrante al `bff` por `http://bff:<puerto>` en `net-app`. Nunca la guarda, la registra ni la pasa a otro servicio.
- Sin rutas API propias que accedan a datos: todo pasa por el `bff`.
- Ninguna vista muestra embeddings, puntajes por usuario ni la cuenta que coincidió en unicidad más allá del caso de revisión.
- Página visible solo con rol `ADMIN` (verificado también en el servidor).

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npm run dev` y luego `npm test -- --run`.

Ruta pública: `/admin` (`basePath: '/admin'`, `output: 'standalone'`). El proxy no quita el prefijo. La CSP con nonce la genera el middleware de Next (el proxy no pisa una CSP existente). Healthcheck en `/admin/api/health`.


# shell — host de composición

**Stack:** React + Vite + TypeScript. Carga de remotos: Module Federation (propuesta, pendiente de S2).
**Subagente:** `frontend-react`. **Contrato que implementa:** `contracts/shell-api.md`.

## Responsabilidad
- Router de nivel superior por prefijo (`/sso`, `/admin`, `/academico`, `/biblioteca`).
- Cargar solo los MFE permitidos por los roles de `GET /bff/session`.
- Exponer `authFetch`, `getCsrfToken`, `getSession`, `onSessionEvent`, `logout` y el cliente GraphQL configurado.
- Publicar `session:started` / `session:ended` por `BroadcastChannel('auth')`.

## Reglas locales
- Perfil y `csrfToken` solo en memoria (estado de módulo o contexto). Nunca `localStorage`/`sessionStorage`.
- Un 401 en cualquier llamada → `session:ended` y redirección a `/sso`.
- Sin dependencias de CDN; remotos servidos desde el mismo origen.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npm run dev` y luego `npm test -- --run`.

## Tests obligatorios
`authFetch` añade `X-CSRF-Token` y `credentials:'include'` · 401 emite `session:ended` · un rol sin permiso no carga el remoto · evento recibido desde otra pestaña limpia el estado.

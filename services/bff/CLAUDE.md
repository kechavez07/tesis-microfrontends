# bff — sesión, CSRF, tokens internos y gateway GraphQL

**Stack:** NestJS + TypeScript + Hive Gateway + Redis (`session-store`) + `jose` para JWS.
**Subagente:** `node-backend`. **Contratos:** todos los de `contracts/`; es el emisor de `token-interno/contrato.md`.
**Redes:** `net-edge`, `net-app`.

## Responsabilidad
- Endpoints `/bff/auth/password`, `/bff/auth/totp`, `/bff/auth/face/{challenge,verify,enroll}`, `/bff/auth/logout`, `/bff/session`.
- Sesiones en Redis: `presess:*` (300 s) y `sess:*` (inactividad 900 s deslizante, absoluto 8 h); `user_sessions:{usuario_id}` para revocación masiva.
- CSRF: token sincronizador por sesión + verificación de `Origin` + solo `POST` con `Content-Type: application/json` en `/graphql`.
- Emisión de JWT interno por `aud` en el hook de salida del gateway; JWKS en `/internal/jwks.json`.
- Límites de profundidad y complejidad; introspección desactivada en producción.

## Reglas locales
- Cookies: `__Host-sid` y `__Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/`, sin `Domain`.
- **Regenerar el identificador** al pasar de pendiente a activa. Guardar en Redis solo el hash del `sid`.
- Una sesión pendiente nunca da acceso a `/graphql` ni a `/bff/session`.
- Nunca reenviar la cookie ni el JWT del usuario a los subgrafos: siempre un token nuevo con el `aud` del destino.
- 401 HTTP real cuando la sesión no es válida (no 200 con `UNAUTHENTICATED`).
- Un token rechazado por un subgrafo → 502 genérico y auditoría; nunca reintentar con otra `aud`.
- Límite de tamaño de `multipart` también aquí (además del `edge-proxy`).
- Clave privada ES256 solo desde Docker secret; arranque falla si falta.
- Logs con `X-Request-Id`; nunca cookies, cabeceras `Authorization`, cuerpos de login ni fotogramas.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npm run start:dev` y luego `npm test -- --watch`.

## Tests obligatorios
Fijación de sesión (el `sid` cambia) · presesión no accede a `/graphql` · CSRF ausente/incorrecto → 403 · `Origin` ajeno → 403 · `aud` correcto por subgrafo · expiración por inactividad y absoluta · logout revoca en todas las pestañas.

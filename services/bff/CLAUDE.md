# bff — sesión, CSRF, tokens internos y enrutador GraphQL por módulo

**Stack:** NestJS + TypeScript + `graphql` (parseo y validación contra SDL) + Redis (`session-store`) + `jose` para JWS.
**Subagente:** `node-backend`. **Contratos:** todos los de `contracts/`; es el emisor de `token-interno/contrato.md`.
**Redes:** `net-edge`, `net-app`.

## Responsabilidad
- Endpoints `/bff/auth/password`, `/bff/auth/totp`, `/bff/auth/face/{challenge,verify,enroll}`, `/bff/auth/logout`, `/bff/session`.
- Sesiones en Redis: `presess:*` (300 s) y `sess:*` (inactividad 900 s deslizante, absoluto 8 h); `user_sessions:{usuario_id}` para revocación masiva.
- CSRF: token sincronizador por sesión + verificación de `Origin` + solo `POST` con `Content-Type: application/json` en `/graphql/*`.
- Enrutador GraphQL por módulo (ADR-0011): `POST /graphql/{admin,academico,biblioteca}`; módulo desconocido → 404. Sin supergrafo ni federación.
- Orden por petición: `Origin`, método y `Content-Type` → sesión y CSRF → módulo por la ruta → límites de tamaño (cadena de variable o literal y `operationName` ≤ 1000 caracteres, `query` ≤ 10 000; si no, 413 sin emitir token, BIO-008) → validar la operación contra `contracts/graphql/<módulo>.graphql` (empaquetado en la imagen), límites de profundidad y complejidad, introspección rechazada en producción → JWT interno con el `aud` del servicio destino → reenviar solo `query`, `variables` y `operationName` con `Authorization: Bearer` y `X-Request-Id`.
- JWKS en `/internal/jwks.json`.

## Reglas locales
- Cookies: `__Host-sid` y `__Host-presid` con `HttpOnly; Secure; SameSite=Strict; Path=/`, sin `Domain`.
- **Regenerar el identificador** al pasar de pendiente a activa. Guardar en Redis solo el hash del `sid`.
- Dos «pendientes» distintos, no los confundas:
  - **Presesión** (`__Host-presid`, factores aún sin completar): nunca da acceso a `/graphql/*` ni a `/bff/session`.
  - **Sesión `PENDIENTE_ENROLAMIENTO`** (`__Host-sid`, ya con `pwd` + `otp`; máximo 15 min): `GET /bff/session` responde 200 con ese `estado`. Solo alcanza la lista blanca de `contracts/openapi/bff-auth.yaml`; lo demás, `/graphql/*` incluido, responde 403, no 401 (`session/pending-enrolment.gate.ts`, SES-015 a SES-017). Pasa a `ACTIVA` al registrar el rostro, con `sid` y secreto CSRF nuevos (SES-018).
- Nunca reenviar `Cookie`, `X-CSRF-Token` ni otras cabeceras del navegador a los servicios GraphQL de dominio: siempre un token nuevo con el `aud` del destino.
- 401 HTTP real cuando la sesión no es válida (no 200 con `UNAUTHENTICATED`).
- Un token rechazado por un servicio de dominio → 502 genérico y auditoría; nunca reintentar con otra `aud`.
- Límite de tamaño de `multipart` también aquí (además del `edge-proxy`).
- Clave privada ES256 solo desde Docker secret; arranque falla si falta.
- Logs con `X-Request-Id`; nunca cookies, cabeceras `Authorization`, cuerpos de login ni fotogramas.

## Comandos
Contrato común (no cambies los nombres de los objetivos: el CI los llama):
`make lint` · `make test-unit` · `make migrate` · `make test-integration` · `make test-contract` · `make ci`.
Verificación igual al CI: `docker build --target test -t t . && docker run --rm --network host -e DATABASE_URL=… t make ci`.

Ciclo TDD rápido (local): `npm ci && npm run start:dev` y luego `npm test -- --watch`.

## Tests obligatorios
Fijación de sesión (el `sid` cambia) · presesión no accede a `/graphql/*` · CSRF ausente/incorrecto → 403 · `Origin` ajeno → 403 · `aud` correcto por servicio · módulo desconocido → 404 · operación inválida contra el SDL no llega al servicio · el reenvío no lleva `Cookie` ni `X-CSRF-Token` · expiración por inactividad y absoluta · logout revoca en todas las pestañas.

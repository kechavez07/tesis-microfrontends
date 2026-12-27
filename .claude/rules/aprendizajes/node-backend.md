---
paths:
  - "services/bff/**"
  - "services/admin-svc/**"
---

# Aprendizajes del rol node-backend

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-10 · #95 · `validate` de graphql 16 acepta una `subscription` aunque el esquema no tenga ese tipo raíz: compruébalo con `schema.getRootType(operation)`.
- 2026-12-10 · #94 · `@nestjs/graphql` 13.4.5 arrastra `ws` y `@graphql-tools/utils` vulnerables: se corrigen con `overrides` en `package.json`; compruébalo con `npm audit --omit=dev`.
- 2026-12-12 · #99 · Apollo Server 5 responde 400 a variables inválidas y el `bff` convierte todo estado distinto de 200 en 502: fija `response.http.status = 200` en `willSendResponse`.
- 2026-12-12 · #99 · Bajo Jest, el error de `response.json()` viene de otro realm y GraphQL lo envuelve como `NonErrorThrown`: usa `JSON.parse(await response.text())`.

- 2026-12-15 · #234 · El CSRF del bff exige `Origin` a todo POST: las rutas `/internal/*` de admin-svc (solo Bearer, sin cookie) necesitan estar en la lista exacta `INTERNAL_PATHS` de `csrf.middleware.ts`; y la tolerancia de reloj del contrato (≤ 30 s) hace que un token vencido hace 1 s siga válido.
- 2026-12-20 · #239 · `user_sessions:{id}` toma el TTL de la sesión más nueva: una sesión corta (PENDIENTE_ENROLAMIENTO, 15 min) acortaría el índice de una de 8 h; extiéndelo solo si el TTL actual es menor. Un middleware que lee `sess:*` debe ir tras la validación de `Origin`/`Content-Type` (SES-005: "nunca llega al session-store").
- 2026-12-21 · #181 · `make test-integration` de `admin-svc` necesita un PostgreSQL y `DB_*` (con `DB_PASSWORD_FILE`); sin ellos solo falla `health.spec` con `DB_HOST is required`.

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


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


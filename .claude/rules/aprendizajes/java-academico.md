---
paths:
  - "services/academico-svc/**"
---

# Aprendizajes del rol java-academico

Memoria de este rol: solo la cargan las sesiones que trabajan en su zona. Se versiona y se revisa en el PR.
Añade únicamente lo verificado y reutilizable, una línea por aprendizaje:
`- AAAA-MM-DD · #issue · aprendizaje`

- 2026-12-10 · #92 · Sin `unzip`, `mvnw` descarga el `.tar.gz` y falla el `distributionSha256Sum` del `.zip`: la imagen instala `unzip`.
- 2026-12-10 · #92 · `google-java-format` 1.37.0 falla con `InvocationTargetException` en Spotless 3.12.0 sobre JDK 21; fijado 1.35.0.
- 2026-12-10 · #92 · `DB_PASSWORD` en claro solo se acepta con `ACADEMICO_ALLOW_PLAIN_DB_PASSWORD=true`, que define únicamente la etapa `test` del Dockerfile.


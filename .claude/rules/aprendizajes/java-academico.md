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
- 2026-12-21 · #176 · El código solo lee `DB_PASSWORD_FILE`; el `Makefile` convierte el `DB_PASSWORD` del CI en un fichero temporal. No vuelvas a admitir el valor en claro con una bandera.
- 2026-12-12 · #96 · La observabilidad de Spring GraphQL exige `getErrorType()` no nulo; para emitir solo las claves del catálogo se sobrescribe `toSpecification()`.
- 2026-12-12 · #96 · Con Spring Security activo hay que permitir `DispatcherType.ERROR`, o los 404 pasan a 401.
- 2026-12-12 · #96 · `scripts/trazabilidad.py` solo lee `openspec/specs/`: un ID de un cambio sin archivar va sin corchetes en la prueba.
- 2026-12-12 · #96 · Si el Java local no es 21, ejecuta Maven dentro de la etapa `deps` del Dockerfile contra un PostgreSQL desechable.

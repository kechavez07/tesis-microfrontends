# Aceptación de académico, biblioteca y administración (#91)

## Actualización del 2026-12-24 (issue #72)

Con el comparador de prueba (#346) ya se llega a `ACTIVA`. Sobre `029a187`, dos ejecuciones con base nueva: **ACA-001, ACA-002, ACA-003, ACA-005, ADM-001, ADM-003 y ADM-006 pasan**. ACA-001 y ACA-002 necesitaron corregir selectores de la prueba.

BIB-001, BIB-003, BIB-006 y BIB-007 siguen en `test.fixme` por un defecto de `biblioteca-svc`: el `bff` llama a `POST /graphql` y el servicio solo sirve `/graphql/biblioteca`. Lo que sigue describe la ejecución de #91 y queda como historial.

Fecha: 2026-12-21. Base: `origin/develop` en `82ec562`.

## Estado

Los 11 escenarios tienen sus pasos reales en Playwright y **siguen en `test.fixme`**: ACA-001, ACA-002, ACA-003, ACA-005, BIB-001, BIB-003, BIB-006, BIB-007, ADM-001, ADM-003 y ADM-006.

Los escenarios de IDOR (ACA-007 a ACA-009 y BIB-008) son de nivel `servicio`: no tienen prueba de aceptación. De propiedad, aquí solo se cubre BIB-006.

## Bloqueo

Todos necesitan una sesión `ACTIVA`, que solo se alcanza enrolando o verificando un rostro. `bio-svc` arranca sin modelos y `services/bio-svc/tests/fakes/` no tiene el comparador de prueba que espera la etapa `runtime-ci`.

## Verificación

Stack aislado (compose base + `docker-compose.ci.yml`, base de datos nueva), con `.fixme` retirado solo durante la ejecución:

- Cambio de contraseña, alta de TOTP, consentimiento y reto de enrolamiento: responden lo esperado.
- `POST /bff/auth/face/enroll`: **502** en lugar de 201. Los 11 escenarios fallan en `support/session.ts`, unos ahí y el resto porque la cuenta quedó a medio enrolar.

Lo posterior al enrolamiento **no se ha ejecutado**: los selectores, las respuestas de negocio y los textos pueden necesitar ajustes al activarlos. Las 14 operaciones GraphQL escritas como literal validan contra `contracts/graphql/` y los tres archivos pasan `tsc --strict`.

## Para activarlos

| Falta | Zona |
|---|---|
| Comparador de prueba: acepta JPEG sintéticos, iguala bytes idénticos y distingue los distintos (unicidad 1:N) | `biometria` |
| El job `aceptacion` de CI no ejecuta `crear_admin` ni define `ADMIN_PASSWORD_INICIAL_FILE` | `infra` |
| Pantalla de Académico (#100). ACA-001 a ACA-003 buscan los textos del escenario | `frontend-react` |
| Orden de ejecución: estas pruebas cambian la contraseña de `docente.primero` y `estudiante.primero.a`, que `autenticacion.spec.ts` espera sin tocar, y ADM-006 suspende a `docente.primero`. Hay que separarlas en un proyecto de Playwright posterior, con ADM-006 al final | `qa-aceptacion` |

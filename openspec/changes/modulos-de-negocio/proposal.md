# Propuesta: módulos de negocio (académico, biblioteca y administración)

- **Issues:** #84 (capacidades y escenarios), #85 (SDL); alineación de #154 (rol bibliotecario) y #158 (τ)
- **ADR:** ADR-0020 (administración de usuarios y semestre), ADR-0021 (τ como distancia coseno), ADR-0022 (tres roles)
- **Decisiones que toca:** D5 (intercambio de token `admin-svc` → `auth-svc` y claim `act`; `roles` sin `BIBLIOTECARIO`), D7 (un SDL por módulo, sin consultas entre módulos), D8 (sin cambios: las imágenes siguen fuera de GraphQL), D9 (semántica de τ), D12 (`academico-db` y `biblioteca-db`, referencias por UUID lógico)
- **Reglas:** R4, R6, R10, R11, R12, R14, R15

## Problema

`docs/arquitectura/alcance-funcional.md` (§3–5 y «Datos de semillas») fija el comportamiento de los tres módulos de negocio, pero no hay escenarios con ID ni SDL. Sin ellos, `academico-svc`, `biblioteca-svc`, `admin-svc` y sus MFE no pueden empezar (sin escenario no hay código) y el `bff` no puede validar operaciones contra `contracts/graphql/<módulo>.graphql` (TOK-013).

Además hay tres huecos de diseño y dos discrepancias:

1. Los usuarios viven en `auth-svc` y el semestre en `academico-svc` (D12). Falta decidir quién orquesta el alta con semestre y qué UUID se comparte.
2. `admin-svc` no puede llamar a `auth-svc` con su token (`aud=admin-svc`), y desactivar a un usuario en `auth-db` no invalida su sesión en Redis, cuyo dueño es el `bff`.
3. `BIBLIOTECARIO` sigue en contratos, diagramas y [FE-003], aunque el alcance solo tiene tres roles (#154).
4. τ se define como «distancia ≤ τ» en el alcance y como «similitud ≥ τ» en ADR-0013, [BIO-004] y los contratos (#158).

## Alcance

1. Capacidades nuevas con escenarios: `academico` (ACA-001 a ACA-013), `biblioteca` (BIB-001 a BIB-011) y `administracion` (ADM-001 a ADM-009), con IDOR explícitos y semillas.
2. Escenarios nuevos en `autorizacion-interna`: TOK-019 (intercambio), TOK-020 (actor `admin-svc` en `auth-svc`) y TOK-021 (revocación interna de sesiones).
3. SDL `contracts/graphql/academico.graphql`, `biblioteca.graphql` y `admin.graphql` con solo las operaciones de los escenarios; asignación de semestre en `/graphql/academico`, solo para `ADMIN`, por UUID lógico.
4. `contracts/token-interno/contrato.md`: sección «Intercambio y revocación a petición de `admin-svc`» y claim `act`.
5. Alineación de roles y τ en contratos, documentos y escenarios (ver «Escenarios»).
6. `contracts/README.md` con las convenciones de los SDL.

## Fuera de alcance

- Resolvers, enrutador del `bff`, pantallas y cualquier código (tareas en `tasks.md`).
- Las rutas OpenAPI `/admin/usuarios*` de `auth-svc` y el contrato `bff-interno.yaml`: los decide ADR-0020 y los escribe el `arquitecto` en la tarea 2, antes de su implementación.
- Préstamos, devoluciones, gestión del catálogo y el rol `BIBLIOTECARIO` (ADR-0022).
- Reactivar usuarios, renombrarlos, borrar notas, más de dos semestres, vencimiento de reservas.
- Impedir que el administrador se desactive a sí mismo: el comando `crear_admin` ([AUT-024]) recupera el acceso.

## Escenarios

**Nuevos:** ACA-001 a ACA-013, BIB-001 a BIB-011, ADM-001 a ADM-009 (capacidades nuevas en `specs/`), TOK-019 a TOK-021 (delta de `autorizacion-interna`). Ningún ID se reutiliza.

**Modificados sin cambio de sentido**, aplicados directamente en `openspec/specs/` en este mismo cambio (igual que hizo `graphql-sin-supergrafo`):

| ID | Capacidad | Cambio | Motivo |
|---|---|---|---|
| FE-003 | composicion-frontend | «un ESTUDIANTE, un DOCENTE, un BIBLIOTECARIO y un ADMIN» → «un ESTUDIANTE, un DOCENTE y un ADMIN» | ADR-0022 (#154). También en la copia del cambio `composicion-web-components` |
| BIO-004 | biometria | «similitud ≥ τ» → «distancia coseno ArcFace ≤ τ» | ADR-0021 (#158) |

## Documentos y contratos que acompañan el cambio

`contracts/graphql/*.graphql`, `contracts/README.md`, `contracts/token-interno/contrato.md`, `contracts/shell-api.md`, `contracts/openapi/bff-auth.yaml` (0.3.0), `contracts/openapi/auth-svc.yaml` (0.2.1), `contracts/openapi/auth-bio.yaml` (0.2.1), diagramas 1, 3 y 6 de `docs/arquitectura/arquitectura_diagramas_tesis.md`, ADR-0013 (nota de aclaración).

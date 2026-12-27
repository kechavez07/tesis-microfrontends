# Propuesta: GraphQL sin supergrafo (endpoint por módulo en el `bff`)

- **Issue:** #21
- **ADR:** `docs/adr/ADR-0011-graphql-sin-supergrafo.md` (aceptada)
- **Decisiones que toca:** D2 (rutas de mismo origen), D7 (GraphQL sin supergrafo). D5 no cambia: el `bff` sigue emitiendo un token interno por `aud`.

## Problema

D7 preveía que el `bff` integrara Hive Gateway y compusiera un supergrafo federado. El alcance escrito de la tesis excluye expresamente la federación de esquemas, así que la implementación prometía más de lo que el trabajo evalúa. Los escenarios vigentes citaban un único `/graphql`, «subgrafos» y un «gateway» que resolvía operaciones entre módulos.

## Alcance

1. El `bff` expone `POST /graphql/admin`, `POST /graphql/academico` y `POST /graphql/biblioteca`; un módulo desconocido devuelve 404.
2. El `bff` valida cada operación contra `contracts/graphql/<módulo>.graphql`, aplica límites de profundidad y complejidad, rechaza la introspección en producción y reenvía solo `query`, `variables` y `operationName`.
3. `packages/graphql-client` recibe el módulo como parámetro y construye la URI; cada MFE usa solo el endpoint de su módulo.
4. `edge-proxy` envía `/graphql/*` al `bff`.
5. Terminología: «subgrafo» pasa a ser «servicio GraphQL de dominio».

## Fuera de alcance

- Consultas que crucen módulos (no existen; si una pantalla necesita dos módulos, hace dos peticiones).
- Directivas de federación (`@key`, `@shareable`, `_entities`).
- Cambios en sesión, CSRF, formato del token interno o convención de errores (D1, D3, D5 y la tabla de errores de ADR-0011 quedan igual).
- Escribir los SDL de `contracts/graphql/` (cambio aparte, uno por módulo).

## Escenarios

**Nuevos** (delta en `specs/autorizacion-interna/spec.md`): `TOK-012` a `TOK-015`, nivel `servicio`.
Van en `autorizacion-interna` porque los cuatro describen el salto `bff` → servicio de dominio (diagrama 4 y flujo F14 del diagrama 5): qué se reenvía, con qué token y cuándo no se reenvía nada; `sesion` cubre la cookie y el CSRF del navegador, y `plataforma` la exposición pública.

**Modificados sin cambio de sentido** (aplicados directamente en `openspec/specs/` en este mismo cambio, solo ruta y terminología):

| ID | Capacidad | Cambio |
|---|---|---|
| AUT-002 | autenticacion | `POST /graphql` → `POST /graphql/<módulo>` |
| TOK-001 | autorizacion-interna | «subgrafo» → «servicio»; el WHEN deja de suponer una operación que toca dos servicios (ya no existe) y pasa a dos operaciones, una por módulo, más una segunda llamada al mismo módulo; el THEN exige `aud` como cadena y `jti` distintos entre llamadas. Se recoge también en el delta. |
| TOK-011 | autorizacion-interna | «subgrafo» → «servicio GraphQL de dominio» |
| BIO-008 | biometria | `/graphql` → `/graphql/*`; «subgrafo» → «servicio» |
| FE (requisito de mismo origen), FE-005 | composicion-frontend | `/graphql` → `/graphql/*` |
| PLT-009 | plataforma | `/graphql` → cualquier `/graphql/<módulo>` |
| SES (requisito CSRF), SES-004 | sesion | `/graphql` → `/graphql/*` y `/graphql/<módulo>`; «subgrafo» → «servicio» |

Ningún ID cambia ni se reutiliza.

## Documentos y contratos que acompañan el cambio

`contracts/shell-api.md`, `contracts/README.md`, `docs/arquitectura/repositorio-y-cicd.md` y D2/D7 en `docs/arquitectura/arquitectura_diagramas_tesis.md`.

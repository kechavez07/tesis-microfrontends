# Propuesta: errores GraphQL de dominio con catálogo cerrado y normalización en el `bff`

- **Issue:** #165
- **ADR:** `docs/adr/ADR-0023-errores-graphql-de-dominio.md` (propuesto)
- **Decisiones que toca:** D7 (enrutador GraphQL por módulo del `bff`, ADR-0011) y D12 (logs con `correlation_id`). Aplica R6, R11 y R14. D8 no cambia.
- **Bloquea:** los andamios de `academico-svc` (#92), `biblioteca-svc` (#93) y `admin-svc` (#94), que deben nacer cumpliendo `ACA-014`, `BIB-012` y `ADM-010`.

## Problema

`services/bff/src/graphql/graphql.controller.ts` (PR #160) reenvía al navegador, sin tocarla, la respuesta del servicio de dominio cuando trae `data` o `errors`. Si un servicio devuelve el texto de una excepción, `debugMessage` o `extensions.stacktrace`, esa información llega al cliente y rompe R14. Además, `contracts/README.md` exige un «mensaje fijo por código», pero no dice qué mensaje corresponde a cada código ni qué códigos admite cada módulo.

## Alcance

1. Catálogo cerrado `contracts/graphql/errores.json` con un mensaje por código y la lista de códigos de cada módulo (contenido exacto en `design.md`).
2. Cada servicio GraphQL de dominio responde los errores con la forma y los mensajes del catálogo y registra el detalle con `correlation_id` (`ACA-014`, `BIB-012`, `ADM-010`).
3. El `bff` normaliza toda respuesta GraphQL de dominio: lista blanca de códigos por módulo, mensaje del catálogo, descarte de las claves que no están en la lista y registro saneado (`TOK-022` a `TOK-025`).
4. Los errores GraphQL propios del `bff` usan el mismo catálogo.
5. D7, el diagrama 4 (paso 15 y fragmentos `alt`) y la guía STRIDE del diagrama 5 citan la normalización.

## Fuera de alcance

- Los códigos HTTP del `bff` (401, 403, 404, 502) de ADR-0011 §Decisión 6: no cambian.
- Los errores de `/bff/auth/*` y de `/bff/auth/face/*` (D8): ya siguen el esquema `Error` de `contracts/openapi/bff-auth.yaml`.
- Textos de interfaz por código en los MFE.
- Validar la forma de `data` contra el SDL en la respuesta.

## Escenarios

**Nuevos**, todos de nivel `servicio`:

| ID | Capacidad | Qué fija |
|---|---|---|
| TOK-022 | autorizacion-interna | Un código fuera de la lista del módulo, o la falta de código, se convierte en `INTERNAL_SERVER_ERROR`; se conserva `data` y se registra un evento saneado |
| TOK-023 | autorizacion-interna | Un código de la lista se conserva con el mensaje del catálogo, y se descarta todo lo demás |
| TOK-024 | autorizacion-interna | El código de negocio de otro módulo no pasa |
| TOK-025 | autorizacion-interna | Un `errors` mal formado se responde con 502 genérico |
| ACA-014 | academico | `academico-svc` responde una excepción no controlada y un error de negocio según el catálogo |
| BIB-012 | biblioteca | Lo mismo para `biblioteca-svc` |
| ADM-010 | administracion | Lo mismo para `admin-svc` |

Los escenarios TOK van en `autorizacion-interna` por la misma razón que `TOK-012` a `TOK-015`: describen el salto `bff` ↔ servicio de dominio (diagrama 4 y flujo F14). Los de cada servicio van en su capacidad de negocio, para que cada andamio tenga su escenario.

**Sin cambio de sentido:** TOK-010, TOK-011 y TOK-013. Su mensaje genérico es ahora el del catálogo. Ningún ID cambia ni se reutiliza.

## Documentos y contratos que acompañan el cambio

`contracts/graphql/errores.json` (nuevo) y `contracts/README.md` (fila de la tabla y convención de errores), en la tarea 1. ADR-0011 (línea «Complementado por»), D7 y el diagrama 4 en `docs/arquitectura/arquitectura_diagramas_tesis.md` se actualizan en este mismo cambio.

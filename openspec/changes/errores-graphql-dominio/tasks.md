# Tareas: errores GraphQL de dominio

Todos los escenarios son de nivel `servicio`: no hay prueba de aceptación pendiente que dejar en `tests/acceptance`. Cada tarea de servicio sigue TDD (`strict_tdd: true`) con la prueba que falla primero y cita su ID.

| # | Tarea | Área | Rol | Escenarios | Depende de |
|---|---|---|---|---|---|
| 1 | Crear `contracts/graphql/errores.json` 1.0.0 con el contenido exacto de `design.md` y actualizar `contracts/README.md` (fila de la tabla y viñeta «Errores genéricos (R14)»). Esta sesión no pudo escribir en `contracts/` porque el hook de zona la ejecutó con el rol `coordinador` | `contracts/` | `arquitecto` | TOK-022, TOK-023, TOK-024, ACA-014, BIB-012, ADM-010 | — |
| 2 | Empaquetar `errores.json` en `services/bff/schemas/` y ampliar la prueba de igualdad con `contracts/graphql/` (`graphql.schemas.spec.ts`); `REJECTED` toma el mensaje de `BAD_USER_INPUT` del catálogo | `services/bff` | `node-backend` | TOK-013 (sin cambio de sentido), TOK-023 | 1 |
| 3 | Normalizador de respuestas en `graphql.controller.ts`: `data` sin cambios, errores reconstruidos con la lista del módulo y el mensaje del catálogo, `path` saneado, descarte de `locations`, extensiones y claves de nivel superior; `INTERNAL_SERVER_ERROR` por defecto; evento `domain_error_normalized` con códigos saneados y sin mensaje; `errors` mal formado → 502 y `domain_service_failed` | `services/bff` | `node-backend` | TOK-022, TOK-023, TOK-024, TOK-025 | 2 |
| 4 | Interacción de error por servicio en las pruebas de consumidor (`contracts/pact/bff-{admin,academico,biblioteca}-svc.json`): un `FORBIDDEN` con el mensaje del catálogo | `services/bff` | `node-backend` | TOK-023 | 3 |
| 5 | Andamio de `academico-svc` (#92): `DataFetcherExceptionResolver` con el catálogo, `INTERNAL_SERVER_ERROR` por defecto, log con `correlation_id` del `X-Request-Id`; prueba de que cada código emitido está en la lista `academico` con su mensaje; verificar la interacción de Pact de la tarea 4 | `services/academico-svc` | `java-academico` | ACA-014 | 1 |
| 6 | Andamio de `biblioteca-svc` (#93): `error_handlers` de Lighthouse con el catálogo, `debug` desactivado y sin `debugMessage`, log con `correlation_id`; misma prueba de catálogo y verificación de Pact | `services/biblioteca-svc` | `php-biblioteca` | BIB-012 | 1 |
| 7 | Andamio de `admin-svc` (#94): `formatError` de NestJS GraphQL con el catálogo, sin `stacktrace` en ningún entorno, log con `correlation_id`; misma prueba de catálogo y verificación de Pact | `services/admin-svc` | `node-backend` | ADM-010 | 1 |
| 8 | Al archivar el cambio: copiar los requisitos y escenarios de `specs/` a `openspec/specs/{autorizacion-interna,academico,biblioteca,administracion}/spec.md` y pasar ADR-0023 a «Aceptado». El requisito de ADM-010 ya se adelantó a `openspec/specs/administracion/spec.md` para que `trazabilidad.py` reconozca las pruebas de #185; al archivar, comprobar que sigue igual al delta | `openspec/`, `docs/adr` | `arquitecto` | Todos | 3, 5, 6, 7 |

Las tareas 5, 6 y 7 son independientes entre sí y de la 3: cada servicio cumple el catálogo aunque el `bff` todavía no normalice (ADR-0011 §Decisión 5).

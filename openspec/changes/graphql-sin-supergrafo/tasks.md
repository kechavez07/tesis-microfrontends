# Tareas: GraphQL sin supergrafo

| # | Tarea | Área | Rol | Escenarios | Depende de |
|---|---|---|---|---|---|
| 1 | Pruebas pendientes (`test.fixme`) para los escenarios de aceptación afectados por la ruta | `tests/acceptance` | `qa-aceptacion` | AUT-002, BIO-008, FE-001, FE-005, PLT-009, SES-004 | — |
| 2 | Controlador `POST /graphql/:modulo` con lista cerrada y 404; retirar Hive Gateway | `services/bff` | `node-backend` | TOK-012 | — |
| 3 | Validación contra el SDL del módulo, límites de profundidad/complejidad, introspección cerrada en producción | `services/bff` | `node-backend` | TOK-013, TOK-014, PLT-009 | 2 |
| 4 | Reenvío al servicio con token por llamada (`aud` cadena, `jti` nuevo), solo `query`/`variables`/`operationName`, cabeceras en lista blanca (`Authorization` del `bff`, `X-Request-Id`, `Content-Type`) | `services/bff` | `node-backend` | TOK-001, TOK-011, TOK-015, SES-004 | 2 |
| 5 | `packages/graphql-client` con el módulo como parámetro; adoptar en `mf-admin`, `mf-academico` (React) | `packages/`, `apps/` | `frontend-react` | FE-005 | — |
| 6 | Adoptar el endpoint `/graphql/biblioteca` en `mf-biblioteca` (apollo-angular) | `apps/mf-biblioteca` | `frontend-angular` | FE-005 | — |
| 7 | `edge-proxy`: `/graphql/*` → `bff`; revisar diagramas 2, 4, 5, 8, 9 y 10 por rutas o «subgrafo» residuales | `infra/`, `docs/arquitectura` | `infra`, `arquitecto` | FE-001 | — |
| 8 | Esquema sin directivas de federación, límites e introspección cerrada en cada servicio de dominio (`admin-svc`, `academico-svc`, `biblioteca-svc`), una tarea por servicio | `services/*-svc` | `node-backend`, `java-academico`, `php-biblioteca` | TOK-014 (defensa en profundidad) | SDL del módulo escrito |

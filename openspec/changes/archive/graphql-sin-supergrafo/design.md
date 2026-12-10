# Diseño: GraphQL sin supergrafo

La decisión, sus alternativas y consecuencias están en `docs/adr/ADR-0011-graphql-sin-supergrafo.md`. Este diseño solo fija lo que cada pieza tiene que hacer.

## Servicios afectados

| Pieza | Qué cambia |
|---|---|
| `services/bff` | Sin Hive Gateway. Controlador `POST /graphql/:modulo` con lista cerrada `admin`, `academico`, `biblioteca` (resto → 404). Empaqueta los SDL de `contracts/graphql/` en la imagen. |
| `packages/graphql-client` | Recibe el módulo como parámetro y construye `/graphql/<módulo>`; credenciales, `X-CSRF-Token` y manejo de 401 sin cambios. |
| `apps/mf-admin`, `apps/mf-academico`, `apps/mf-biblioteca` | Cada uno usa el cliente con su módulo. |
| `admin-svc`, `academico-svc`, `biblioteca-svc` | Esquema propio sin directivas de federación; límites de profundidad y complejidad e introspección deshabilitada en producción (defensa en profundidad). |
| `infra/edge/Caddyfile` | `/graphql/*` → `bff`. |

## Flujo en el `bff` (orden obligatorio, ADR-0011 §Decisión 3)

1. `Origin`, método POST y `Content-Type: application/json`.
2. Sesión y CSRF (D1, D3).
3. Módulo por la ruta; desconocido → 404 (`TOK-012`).
4. Parseo y validación contra el SDL del módulo; límites; introspección rechazada en producción (`TOK-013`, `TOK-014`).
5. Token interno por llamada con `aud` del servicio destino como cadena (no arreglo) y `jti` nuevo en cada llamada (D5; `TOK-001`, `TOK-002`).
6. Reenvío de `query`, `variables`, `operationName` con cabeceras de lista blanca: `Authorization: Bearer` emitido por el `bff`, `X-Request-Id` y `Content-Type`; se descarta todo lo demás que envíe el navegador (`Cookie`, `X-CSRF-Token`, `Authorization`, `X-User-Id`…) (`TOK-015`).

## Contratos

- `contracts/shell-api.md`: endpoint por módulo y parámetro del cliente (actualizado en este cambio).
- `contracts/graphql/<módulo>.graphql`: siguen «Por escribir»; el `bff` los usa en ejecución, además de Pact.
- `contracts/token-interno/contrato.md`: sin cambios.

## Diagramas afectados

2 (contenedores y rutas), 4 (propagación de sesión), 5 (DFD, proceso P3 y flujo F14), 8 (ciclo de sesión, rutas citadas), 9 (antes/después) y 10 (despliegue: el `bff` ya no incluye Hive Gateway). D2 y D7 ya están corregidos en el documento de arquitectura; el resto de diagramas se revisa en la tarea 7.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| El SDL empaquetado en el `bff` diverge del que sirve el servicio | `contracts/**` dispara en CI el `bff` y el servicio; Pact por servicio. |
| El `bff` filtra mal y una operación abusiva llega al servicio | Cada servicio repite límites, introspección cerrada y autorización por rol y propiedad (ADR-0011 §Decisión 5). |
| Un error de validación revela el esquema (sugerencias de campos) | Errores genéricos al cliente (`TOK-013`). |
| Una pantalla necesita datos de dos módulos | Dos peticiones desde el MFE, o el servicio dueño expone lo necesario. |

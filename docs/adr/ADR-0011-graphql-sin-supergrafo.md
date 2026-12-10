# ADR-0011 — GraphQL sin supergrafo: el BFF enruta a un endpoint por módulo

- **Estado:** Aceptada
- **Fecha:** 2026-11-30
- **Sustituye:** la opción principal de D7 (Hive Gateway con supergrafo). El plan B pasa a ser la decisión base.
- **Complementado por:** ADR-0023 (catálogo cerrado de errores GraphQL de dominio y normalización en el `bff`; los códigos HTTP del punto 6 no cambian).
- **Afecta a:** D2, D7; diagramas 2, 4, 5, 8, 9 y 10; `services/bff`, `contracts/graphql/`, `packages/graphql-client`, `infra/edge/Caddyfile`, `CLAUDE.md` raíz y del BFF, agente `node-backend`.

## Contexto

D7 proponía que el BFF integrara Hive Gateway y compusiera los esquemas de `admin-svc`, `academico-svc` y `biblioteca-svc` en un supergrafo federado. El plan B era un BFF sin supergrafo que enrutara a un endpoint GraphQL por módulo, y la elección quedaba para el spike S1/S2.

El trabajo escrito (Capítulo I, «Alcance y limitaciones») excluye expresamente «la federación de los esquemas GraphQL en un supergrafo común». También promete «contratos de comunicación GraphQL entre cada microfrontend y su backend de dominio, expuestos a través del BFF». En el marco teórico, los esquemas independientes se presentan como la opción que preserva la autonomía de cada módulo.

Si se mantuviera el supergrafo, la implementación prometería más de lo que la tesis declara y evalúa.

## Decisión

1. **No hay federación ni gateway de composición.** Cada servicio de dominio expone su propio esquema GraphQL, sin directivas de federación (`@key`, `@shareable`, `_entities`…) y sin consultas que crucen módulos.
2. **Un endpoint por módulo, en el mismo origen:** `POST /graphql/admin`, `POST /graphql/academico` y `POST /graphql/biblioteca`. El `edge-proxy` envía `/graphql/*` al `bff`. Un módulo desconocido devuelve 404.
3. **El `bff` hace, en este orden:**
   1. verificar `Origin`, método POST y `Content-Type: application/json`;
   2. validar la sesión y el CSRF (sin cambios: D1 y D3);
   3. resolver el módulo por la ruta;
   4. parsear y validar la operación contra `contracts/graphql/<módulo>.graphql`; aplicar límites de profundidad y de complejidad; rechazar la introspección en producción;
   5. emitir el token interno con el `aud` del servicio destino (D5);
   6. reenviar solo `query`, `variables` y `operationName`, con `Authorization: Bearer` y `X-Request-Id`; no reenviar cookies ni cabeceras del navegador.
4. **Cada MFE usa un solo endpoint, el de su módulo.** `packages/graphql-client` recibe el módulo como parámetro y construye la URI. La configuración de credenciales, `X-CSRF-Token` y 401 se mantiene igual que hoy.
5. **Defensa en profundidad.** Cada servicio de dominio mantiene sus propios límites de profundidad y complejidad, tiene la introspección deshabilitada en producción y autoriza por rol y por propiedad (D5). La seguridad nunca depende de que el `bff` haya filtrado bien.
6. **Convención de errores sin cambios:** sesión inválida → 401 HTTP; CSRF u `Origin` → 403; token interno rechazado → 502/500 genérico; rol insuficiente → error GraphQL `FORBIDDEN`.
7. **Terminología.** En documentos y diagramas, «subgrafo» pasa a ser «servicio GraphQL de dominio».

## Alternativas consideradas

| Opción | Por qué no |
|---|---|
| Hive Gateway con supergrafo (D7 original) | Contradice el alcance de la tesis; añade composición, directivas de federación y una dependencia que el trabajo no evalúa. |
| BFF como proxy GraphQL «ciego» (sin validar contra el SDL) | Una operación inválida o abusiva llegaría al servicio. Validar en el BFF detecta el desajuste de contrato pronto y reparte los límites en dos capas. |
| Un único `/graphql` con el módulo en una cabecera o en el nombre de la operación | Es menos explícito, más difícil de limitar en el borde y de auditar, y no aporta nada frente a una ruta por módulo. |

## Consecuencias

**Positivas**
- La tesis y la implementación dicen lo mismo.
- Cada módulo es autónomo: cambia su esquema sin coordinar una composición.
- Menos piezas en el BFF. La propagación del token (D5) no cambia.
- La validación contra el SDL del contrato convierte `contracts/graphql/*.graphql` en una fuente de verdad que se comprueba en ejecución, además de en Pact.

**Negativas o aceptadas**
- No hay consultas entre módulos. Si una pantalla necesita datos de dos módulos, el MFE hace dos peticiones o el servicio dueño expone lo necesario.
- El `bff` debe empaquetar los SDL de `contracts/graphql/` en su imagen. Un cambio de contrato obliga a reconstruir el `bff`, cosa que el CI ya hace porque `contracts/**` dispara las unidades afectadas.

**Sin cambios:** D1, D3, D4, D5, D6, D8–D12, el CI/CD, las redes Docker y los escenarios de seguridad del token interno.

## Verificación

- Escenarios afectados: los que citen `/graphql` en `openspec/specs/` (capacidades `sesion`, `autorizacion-interna` y `composicion-frontend`) se actualizan a `/graphql/<módulo>` en el mismo cambio SDD.
- Escenarios nuevos que propone el `arquitecto`:
  - módulo desconocido → 404;
  - operación que no valida contra el SDL → error sin llamada al servicio;
  - introspección rechazada en producción;
  - la petición reenviada no contiene `Cookie` ni `X-CSRF-Token`.
- Pact: un contrato consumidor (`bff`) por cada servicio, igual que hoy.

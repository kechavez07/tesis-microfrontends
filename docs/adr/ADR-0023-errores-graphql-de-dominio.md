# ADR-0023: Errores GraphQL de dominio con catálogo cerrado y normalización en el `bff`

- **Estado:** Propuesto
- **Situación en `develop` (2026-12-21):** aplicado en parte. El catálogo y los tres servicios de dominio ya cumplen el punto 1; el `bff` todavía reenvía la respuesta sin normalizarla (punto 2). Pasa a «Aceptado» al archivar `openspec/changes/errores-graphql-dominio/`, según la tarea 8 de su `tasks.md`.
- **Fecha:** 2026-12-10
- **Decisiones afectadas:** D7 (el `bff` como enrutador GraphQL por módulo, ADR-0011) y D12 (logs con `correlation_id`). Aplica R6, R11 y R14. Complementa ADR-0011 §Decisión 6 sin cambiar sus códigos HTTP. D8 no cambia: `/bff/auth/face/*` ya responde con el esquema `Error` de `contracts/openapi/bff-auth.yaml`.
- **Diagramas afectados:** 4 (propagación de sesión, paso 15 y fragmentos `alt`), 5 (DFD: flujo de vuelta P6 → P3 → P1 y guía STRIDE de P3/P6)
- **Issue:** #165

## Contexto

En el PR #160, `services/bff/src/graphql/graphql.controller.ts` reenvía al navegador, sin tocarla, cualquier respuesta 200 del servicio de dominio que traiga `data` o `errors`. Los tres servicios usan pilas distintas (NestJS en `admin-svc`, Spring Boot en `academico-svc`, Laravel + Lighthouse en `biblioteca-svc`), y cada una tiene su propio formateador de errores por defecto. Algunas añaden `extensions.stacktrace`, `debugMessage` o el texto de la excepción (`str(e)`, mensajes del controlador de la base de datos) cuando están en modo de depuración o mal configuradas. Con el reenvío literal, basta que un servicio se configure mal para que una traza llegue al navegador y se rompa R14.

`contracts/README.md` ya pide «errores genéricos con `extensions.code` y un mensaje fijo por código», pero no fija los mensajes ni qué códigos admite cada módulo, y nada lo comprueba en el borde.

Restricciones:

- **R6 / D7 / ADR-0011:** `/graphql/<módulo>` es el único camino de los datos de negocio, y el `bff` ya valida cada operación contra el SDL del módulo. Por ese punto pasa toda respuesta de negocio.
- **ADR-0011 §Decisión 5:** la seguridad de cada servicio nunca depende de que el `bff` haya filtrado bien, y a la inversa: el `bff` no debe confiar en que cada servicio esté bien configurado.
- **R11:** el `bff` no puede registrar el mensaje original, porque puede contener valores de la consulta, SQL o datos personales.
- **R14:** el cliente solo recibe errores genéricos, sin enumeración.

## Decisión

Se combinan las dos opciones: **(a) es el contrato y (b) es la defensa**.

1. **Contrato (a).** `contracts/graphql/errores.json` es el catálogo cerrado de errores GraphQL de dominio. Fija el mensaje de cada `extensions.code` y la lista de códigos que admite cada módulo. Cada servicio GraphQL de dominio DEBE responder sus errores solo con `message` (el del catálogo), `path` y `extensions.code` (un código de su lista), y nada más. Toda excepción no controlada se convierte en `INTERNAL_SERVER_ERROR`. El servicio registra el detalle (clase de excepción y traza) en su log con el `correlation_id` del `X-Request-Id` recibido y respeta R11.
2. **Defensa (b).** El `bff` normaliza toda respuesta GraphQL de dominio antes de devolverla:
   1. conserva `data` sin cambios y descarta las demás claves de nivel superior (por ejemplo, `extensions`);
   2. cada elemento de `errors` se reconstruye como `{message, path?, extensions: {code}}`. `message` sale siempre del catálogo; `path` solo se conserva si cada segmento es un nombre GraphQL o un entero no negativo; `locations` y cualquier otra extensión se descartan;
   3. si un error no trae código, o trae uno que no está en la lista del módulo (incluido un código de negocio de otro módulo), se reemplaza por `INTERNAL_SERVER_ERROR`. El `bff` registra un evento `domain_error_normalized` con `module`, `correlation_id` y el código original saneado (`^[A-Z][A-Z0-9_]{0,63}$`, si no, `INVALIDO`; si falta, `AUSENTE`), sin mensaje, `path`, extensiones, datos, consulta ni variables;
   4. si `errors` no es un arreglo de objetos, la respuesta se trata como una respuesta que no es GraphQL: 502 genérico y evento `domain_service_failed` (ADR-0011 §Decisión 6).
3. **Los errores GraphQL propios del `bff`** (operación rechazada, TOK-013 y TOK-014) usan el mismo catálogo.
4. **Versionado.** El catálogo tiene versión semántica propia en `contracts/README.md`. Añadir un código a un módulo es un cambio menor que exige actualizar el catálogo antes que el servicio. Quitar un código o cambiar un mensaje es un cambio mayor y lleva cambio SDD.

## Alternativas consideradas

| Alternativa | Por qué no |
|---|---|
| Solo (a): exigir errores genéricos a cada servicio y reenviar tal cual | R14 dependería de que tres pilas distintas estén bien configuradas en todo momento; un modo de depuración olvidado o una dependencia actualizada filtran trazas. No hay un punto único que se pueda probar una vez. Contradice el espíritu de ADR-0011 §Decisión 5. |
| Solo (b): normalizar en el `bff` sin contrato para los servicios | El `bff` no puede distinguir un `NOT_FOUND` legítimo de un error mal clasificado si los servicios no comparten los códigos; los mensajes divergirían por servicio, y las pruebas de contrato (Pact) no tendrían qué verificar. Los servicios seguirían exponiendo trazas en la red interna y en sus pruebas. |
| (b) reemplazando todo error por `INTERNAL_SERVER_ERROR` | Se pierden los códigos de negocio (`SIN_EJEMPLARES`, `LIMITE_RESERVAS`, `EMAIL_EN_USO`, `FORBIDDEN`) que los escenarios ACA, BIB y ADM exigen al cliente. |
| (b) con respuesta `{"error": "internal_error"}` en lugar de un error GraphQL | Rompe el formato GraphQL que esperan los clientes (`packages/graphql-client`, apollo-angular) y descarta `data` parcial válido. ADR-0011 reserva las respuestas HTTP no GraphQL para fallos de sesión, CSRF o del servicio. |
| Que el `bff` registre el mensaje original para depurar | Rompe R11: el mensaje puede llevar SQL, valores de las variables o datos personales. El detalle lo registra el servicio que lo produjo, y se correlaciona por `correlation_id`. |

## Consecuencias

- **Contratos:** nuevo `contracts/graphql/errores.json` (1.0.0). `contracts/README.md` lo enlaza desde «Convenciones de los SDL de dominio». Los encabezados de los tres SDL ya enumeran los mismos códigos.
- **Escenarios:** nuevos `TOK-022` a `TOK-025` (`bff`), `ACA-014`, `BIB-012` y `ADM-010` (servicios), en el cambio `openspec/changes/errores-graphql-dominio/`. TOK-010, TOK-011 y TOK-013 no cambian de sentido.
- **Código:** el `bff` empaqueta `errores.json` junto a los SDL (`services/bff/schemas/`) con la misma prueba de igualdad, y sustituye el reenvío literal por el normalizador. Cada servicio configura su formateador de errores con el catálogo desde su andamio (#92, #93, #94).
- **Diagramas:** D7 y el paso 15 del diagrama 4 citan la normalización; la guía STRIDE del diagrama 5 añade **I** (divulgación de información por errores) a P3/P6.
- **Riesgos residuales:** un servicio puede emitir un código de su lista en un caso que no le corresponde (clasificación errónea). El `bff` no lo detecta; lo cubren las pruebas de cada escenario y Pact. El mensaje fijo por código reduce la información útil para el usuario; los MFE muestran textos propios por código cuando haga falta.

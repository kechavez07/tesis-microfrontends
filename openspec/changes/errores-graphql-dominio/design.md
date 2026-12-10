# Diseño: errores GraphQL de dominio

La decisión, sus alternativas y sus consecuencias están en `docs/adr/ADR-0023-errores-graphql-de-dominio.md`. Este diseño fija qué hace cada pieza y el contenido exacto del contrato.

## Servicios afectados

| Pieza | Qué cambia |
|---|---|
| `contracts/graphql/errores.json` | Nuevo catálogo cerrado (contenido abajo; lo crea la tarea 1). |
| `contracts/README.md` | Fila nueva en la tabla; la viñeta «Errores genéricos (R14)» remite al catálogo. |
| `services/bff` | Empaqueta `errores.json` en `schemas/` (con la misma prueba de igualdad que los SDL). Sustituye el reenvío literal de `graphql.controller.ts` por un normalizador. `REJECTED` toma el mensaje del catálogo. |
| `services/admin-svc` | Formateador de errores de NestJS GraphQL con el catálogo; sin `stacktrace` en ningún entorno. |
| `services/academico-svc` | `DataFetcherExceptionResolver` (Spring for GraphQL) con el catálogo; nunca `ErrorType` ni mensaje de la excepción. |
| `services/biblioteca-svc` | `error_handlers` de Lighthouse con el catálogo, `debug` desactivado fuera de las pruebas locales y sin `debugMessage`. |

## Contrato: `contracts/graphql/errores.json` 1.0.0

Contenido exacto que debe crearse (tarea 1):

```json
{
  "version": "1.0.0",
  "adr": "docs/adr/ADR-0023-errores-graphql-de-dominio.md",
  "forma": {
    "claves_de_error": ["message", "path", "extensions"],
    "claves_de_extensions": ["code"],
    "codigo_por_defecto": "INTERNAL_SERVER_ERROR"
  },
  "mensajes": {
    "BAD_USER_INPUT": "Solicitud no válida",
    "FORBIDDEN": "Operación no permitida",
    "INTERNAL_SERVER_ERROR": "Error interno",
    "NOT_FOUND": "Recurso no encontrado",
    "EMAIL_EN_USO": "El correo ya está registrado",
    "SIN_EJEMPLARES": "No hay ejemplares disponibles",
    "LIMITE_RESERVAS": "Se alcanzó el límite de reservas"
  },
  "modulos": {
    "admin": ["BAD_USER_INPUT", "FORBIDDEN", "INTERNAL_SERVER_ERROR", "NOT_FOUND", "EMAIL_EN_USO"],
    "academico": ["BAD_USER_INPUT", "FORBIDDEN", "INTERNAL_SERVER_ERROR"],
    "biblioteca": ["BAD_USER_INPUT", "FORBIDDEN", "INTERNAL_SERVER_ERROR", "SIN_EJEMPLARES", "LIMITE_RESERVAS"]
  }
}
```

- Las listas de módulos coinciden con los encabezados de `contracts/graphql/{admin,academico,biblioteca}.graphql`.
- `BAD_USER_INPUT` conserva el texto que ya usa el `bff` en `REJECTED` («Solicitud no válida»), así que TOK-013 y TOK-014 no cambian.
- `EMAIL_EN_USO` y `NOT_FOUND` solo existen en `admin`, que exige `ADMIN` (sin enumeración para el resto de roles, R14).

Fila nueva de `contracts/README.md`:

| Archivo | Contenido | Estado |
|---|---|---|
| `graphql/errores.json` | Catálogo cerrado de errores GraphQL de dominio: mensaje fijo por `extensions.code` y códigos admitidos por módulo; el `bff` normaliza contra él (ADR-0023) | 1.0.0 (cambio `errores-graphql-dominio`) |

La viñeta «Errores genéricos (R14)» de «Convenciones de los SDL de dominio» termina con: «Los mensajes y los códigos de cada módulo están en `graphql/errores.json`; el `bff` sustituye cualquier otro código por `INTERNAL_SERVER_ERROR` (ADR-0023).»

## Flujo en el `bff` (después del paso 6 de ADR-0011 §Decisión 3)

1. Si el servicio no es alcanzable, responde con un estado distinto de 200 o un cuerpo que no es JSON con `data` o `errors`: 502 genérico (sin cambios; TOK-011).
2. Si existe `errors` y no es un arreglo de objetos: 502 genérico y evento `domain_service_failed` (`TOK-025`).
3. Respuesta al navegador: `{data?, errors?}`. `data` se copia sin cambios. Se descarta cualquier otra clave de nivel superior.
4. Para cada error de entrada se construye uno nuevo:
   - `code` = `extensions.code` si es una cadena de la lista del módulo; si no, `INTERNAL_SERVER_ERROR` (`TOK-022`, `TOK-024`);
   - `message` = `mensajes[code]`, nunca el original (`TOK-023`);
   - `path` se copia solo si es un arreglo cuyos segmentos son nombres GraphQL (`^[_A-Za-z][_0-9A-Za-z]*$`) o enteros ≥ 0; si no, se omite;
   - no se copian `locations` ni otras extensiones.
5. Si al menos un error se reemplazó, el `bff` escribe una línea `level=error`, `event=domain_error_normalized`, con `module`, `correlation_id` y `codigos` (los códigos originales saneados: los que cumplen `^[A-Z][A-Z0-9_]{0,63}$` se copian, los demás se registran como `INVALIDO` y la falta de código como `AUSENTE`). No registra mensajes, `path`, extensiones, `data`, consulta ni variables (R11).
6. Se responde 200 con `Cache-Control: no-store` y el cuerpo nuevo.

## Flujo en cada servicio de dominio

- Toda excepción no controlada en un resolver se responde como `{message: "Error interno", extensions: {code: "INTERNAL_SERVER_ERROR"}}`, con `path` si el marco lo da. No incluye `stacktrace`, `exception`, `debugMessage`, `classification` ni el texto de la excepción, en ningún entorno.
- Los errores de negocio usan el código de su escenario y el mensaje del catálogo.
- El servicio registra la clase de la excepción y la traza con `correlation_id` igual al `X-Request-Id` recibido. Nunca registra `Authorization`, las variables de la operación ni los datos sensibles de R11.
- Una prueba unitaria del servicio lee `contracts/graphql/errores.json` (o la copia empaquetada, con prueba de igualdad) y comprueba que cada código que emite el servicio está en su lista con el mensaje del catálogo.

## Contratos

- `contracts/graphql/errores.json`: nuevo (1.0.0).
- `contracts/graphql/*.graphql`: sin cambios; sus encabezados ya enumeran los mismos códigos.
- `contracts/pact/bff-<svc>.json`: el `bff` añade una interacción de error por servicio (un `FORBIDDEN` con el mensaje del catálogo), que cada proveedor verifica.
- `contracts/token-interno/contrato.md` y `contracts/openapi/*`: sin cambios.

## Diagramas afectados

- **4 (propagación de sesión):** el paso 15 pasa por la normalización del `bff`, y la tabla `alt` añade la fila «error de dominio fuera del catálogo». Se actualizan el texto en `docs/arquitectura/arquitectura_diagramas_tesis.md` (en este cambio) y la nota de la flecha `bff` → `edge-proxy` en `docs/arquitectura/diagramas/04-propagacion-sesion/04b-token-interno.json`, ambos en este cambio.
- **5 (DFD STRIDE):** la fila P3 añade **I** «divulgación por errores de dominio», con el control «catálogo cerrado y normalización (ADR-0023)». Se actualizan el texto y el bloque «STRIDE · P3» de `docs/arquitectura/diagramas/05-dfd-stride/candidate-05a.json`, ambos en este cambio.
- D7 cita la normalización.

## Riesgos y mitigaciones

| Riesgo | Mitigación |
|---|---|
| Un servicio clasifica mal un error con un código de su lista | Pruebas de cada escenario de negocio y Pact; el `bff` no puede detectarlo y no lo intenta. |
| El catálogo empaquetado en el `bff` o en un servicio diverge de `contracts/` | Prueba de igualdad con `contracts/graphql/errores.json`; `contracts/**` dispara en CI el `bff` y los servicios. |
| El registro del `bff` filtra datos a través del código original | Solo se copia un código que cumple `^[A-Z][A-Z0-9_]{0,63}$`; el resto se registra como `INVALIDO` (`TOK-022`). |
| Se pierde el detalle necesario para depurar | El servicio registra clase y traza con el mismo `correlation_id`, que el `bff` también registra. |
| Una respuesta enorme de `errors` cuesta CPU en el `bff` | Los límites de profundidad y complejidad ya acotan la operación; si hace falta un tope de errores, se añade en un cambio aparte. |

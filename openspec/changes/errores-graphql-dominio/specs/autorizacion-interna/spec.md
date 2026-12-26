# autorizacion-interna — Delta del cambio `errores-graphql-dominio`

Fuente: ADR-0023 y ADR-0011; decisiones D7 y D12; reglas R6, R11 y R14; diagrama 4 (paso 15) y diagrama 5 (P3).

Convenciones: «catálogo» es `contracts/graphql/errores.json` 1.0.0. En cada escenario hay una sesión ACTIVA con cookie y `X-CSRF-Token` válidos, una operación que valida contra el SDL del módulo, y un servicio de dominio simulado que responde HTTP 200 con el cuerpo indicado. «La línea de log» es la que escribe el `bff` para esa petición.

## ADDED Requirements

### Requisito: Normalización de los errores GraphQL de dominio en el `bff`
El `bff` DEBE devolver al navegador solo `data` (sin cambios) y `errors`. Cada error DEBE tener únicamente `message`, `path` (si es válido) y `extensions.code`. `extensions.code` DEBE pertenecer a la lista del módulo en el catálogo y `message` DEBE ser el del catálogo para ese código. Cualquier otro error DEBE convertirse en `INTERNAL_SERVER_ERROR` y registrarse con `correlation_id`, sin el mensaje ni otros datos de la respuesta (R11, R14).

#### Scenario: [TOK-022] Un error sin código de la lista del módulo se vuelve INTERNAL_SERVER_ERROR y se registra saneado
- **Nivel**: servicio
- **GIVEN** `academico-svc` responde a `POST /graphql/academico` `{"data": {"miSemestre": null}, "errors": [{"message": "psycopg.errors.UndefinedTable: relation \"nota\" SECRETO-PRUEBA", "path": ["miSemestre"], "extensions": {"code": "DB_ERROR", "stacktrace": ["at Repo.find (SECRETO-PRUEBA)"]}}, {"message": "fallo sin código SECRETO-PRUEBA"}]}`
- **WHEN** el navegador recibe la respuesta del `bff`
- **THEN** el estado es 200 y `data` es `{"miSemestre": null}`
- **AND** `errors` tiene dos elementos, ambos con `extensions` igual a `{"code": "INTERNAL_SERVER_ERROR"}` y `message` igual a «Error interno»
- **AND** el primero conserva `path` `["miSemestre"]`
- **AND** el cuerpo no contiene `SECRETO-PRUEBA`, `stacktrace`, `DB_ERROR` ni `psycopg`
- **AND** la línea de log tiene `level=error`, `event=domain_error_normalized`, `module=academico`, el `correlation_id` de la petición y `codigos` igual a `["DB_ERROR", "AUSENTE"]`
- **AND** la línea de log no contiene `SECRETO-PRUEBA`, `miSemestre`, la consulta, las variables ni el token interno

#### Scenario: [TOK-023] Un código de la lista se conserva con el mensaje del catálogo y se descarta todo lo demás
- **Nivel**: servicio
- **GIVEN** `biblioteca-svc` responde a `POST /graphql/biblioteca` `{"data": {"reservar": null}, "errors": [{"message": "No quedan ejemplares del libro 42 en tabla ejemplar", "locations": [{"line": 1, "column": 3}], "path": ["reservar"], "extensions": {"code": "SIN_EJEMPLARES", "debugMessage": "SQLSTATE[23000]"}}], "extensions": {"tracing": {"duracion": 12}}}`
- **WHEN** el navegador recibe la respuesta del `bff`
- **THEN** el cuerpo es exactamente `{"data": {"reservar": null}, "errors": [{"message": "No hay ejemplares disponibles", "path": ["reservar"], "extensions": {"code": "SIN_EJEMPLARES"}}]}`
- **AND** el `bff` no escribe ninguna línea `domain_error_normalized`

#### Scenario: [TOK-024] Un código de negocio de otro módulo no pasa
- **Nivel**: servicio
- **GIVEN** `academico-svc` responde a `POST /graphql/academico` con un error cuyo `extensions.code` es `SIN_EJEMPLARES`
- **AND** `biblioteca-svc` responde a `POST /graphql/biblioteca` con un error cuyo `extensions.code` es `EMAIL_EN_USO`
- **WHEN** el navegador recibe cada respuesta del `bff`
- **THEN** en las dos el error tiene `extensions.code` `INTERNAL_SERVER_ERROR` y `message` «Error interno»
- **AND** cada una produce una línea `domain_error_normalized` con su `module` y el código original en `codigos`

#### Scenario: [TOK-025] Un `errors` mal formado se responde con 502 genérico
- **Nivel**: servicio
- **GIVEN** `admin-svc` responde a `POST /graphql/admin` con `{"errors": "Traceback (most recent call last): SECRETO-PRUEBA"}` y, en una segunda petición, con `{"data": null, "errors": [42]}`
- **WHEN** el navegador recibe cada respuesta del `bff`
- **THEN** las dos son 502 con el cuerpo genérico del `bff`, sin `SECRETO-PRUEBA`
- **AND** cada una produce una línea `event=domain_service_failed` con `module=admin` y `correlation_id`, sin el cuerpo de la respuesta

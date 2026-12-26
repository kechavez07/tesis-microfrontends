# biblioteca — Delta del cambio `errores-graphql-dominio`

Fuente: ADR-0023 y ADR-0011 §Decisión 5 (defensa en profundidad); reglas R11 y R14. «Catálogo» es `contracts/graphql/errores.json` 1.0.0.

## ADDED Requirements

### Requisito: `biblioteca-svc` responde los errores según el catálogo
`biblioteca-svc` DEBE responder cada error GraphQL solo con `message`, `path` y `extensions.code`, donde `extensions.code` pertenece a la lista `biblioteca` del catálogo y `message` es el del catálogo para ese código, en cualquier entorno. Una excepción no controlada DEBE responderse como `INTERNAL_SERVER_ERROR`. El servicio DEBE registrar la clase de la excepción y la traza con `correlation_id` igual al `X-Request-Id` recibido, sin `Authorization`, las variables de la operación ni los datos sensibles de R11.

#### Scenario: [BIB-012] Una excepción no controlada y un error de negocio salen con la forma y el mensaje del catálogo
- **Nivel**: servicio
- **GIVEN** `biblioteca-svc` recibe peticiones directas (sin pasar por el `bff`) con un token interno válido `aud=biblioteca-svc`, rol ESTUDIANTE y `X-Request-Id: 7f1c0a52-0000-4000-8000-000000000001`
- **AND** la dependencia (repositorio o cliente) que usa el resolver de `misReservas` falla en la prueba con una excepción no controlada cuyo mensaje contiene `SECRETO-PRUEBA` (por ejemplo, resolver el repositorio de reservas lanza `RuntimeException('SECRETO-PRUEBA')`)
- **WHEN** se ejecuta una operación que pide `misReservas`
- **THEN** la respuesta es 200 y su único error tiene `message` «Error interno» y `extensions` igual a `{"code": "INTERNAL_SERVER_ERROR"}`
- **AND** el cuerpo no contiene `SECRETO-PRUEBA`, el nombre de la clase de la excepción, `stacktrace`, `exception`, `debugMessage` ni `locations`
- **AND** el servicio escribe una línea de log con `correlation_id` `7f1c0a52-0000-4000-8000-000000000001` y la clase de la excepción, que no contiene el token interno
- **WHEN** un ESTUDIANTE ejecuta `reservar` sobre un libro con `disponibles = 0`
- **THEN** el error tiene `extensions` igual a `{"code": "SIN_EJEMPLARES"}` y `message` «No hay ejemplares disponibles», exactamente como en el catálogo
